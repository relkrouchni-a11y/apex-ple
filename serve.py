# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Hermes agent harness that runs one `hermes chat` process per task.

The `task_env` plugin runs Hermes terminal commands in the task container, and
Hermes file tools operate through that terminal. The task's MCP servers are
reached through the local relay.
"""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import shlex
import shutil
import sys
import tempfile
from typing import Any

import taskbridge

HERE = pathlib.Path(__file__).resolve().parent
HERMES = "/opt/harness/venv/bin/hermes"
# hermes's own default turn cap: the task's time limit is what ends a run
MAX_TURNS = 500
# hermes is told to wrap up this long before the limit: at max effort one model
# call can take minutes
BUDGET_MARGIN_SEC = 600
STOP_BEFORE_SEC = 60
# Claude models come with an Anthropic endpoint (ANTHROPIC_BASE_URL) and use
# hermes's Anthropic provider. Any other model uses an OpenAI-compatible
# provider on MODEL_BASE_URL, defined in config.yaml under this name.
OPENAI_PROVIDER = "task-model"
OPENAI_KEY_ENV = "TASK_MODEL_API_KEY"
# thinking_patch.py makes hermes send Claude's earlier signed thinking back to
# the endpoint this variable names (otherwise hermes strips it for any endpoint
# but Anthropic's own)
NATIVE_THINKING_ENV = "HERMES_NATIVE_THINKING_BASE_URL"
# request timeout of hermes's side calls (the compressor's summary, image
# descriptions), and how long the summary may stream nothing: at max effort it
# can think for minutes before its first token
AUX_TIMEOUT_SEC = 1800
# Request timeout and stream-idle timeout for model calls, raised from hermes's
# defaults (1800 s and 90 to 180 s) so a max-effort reply that thinks silently
# for minutes is not cut off. They are set both in the provider config and in
# the environment, which some hermes code paths read instead.
REQUEST_TIMEOUT_SEC = 3600
STREAM_IDLE_SEC = 1800
TIMEOUTS = {
    "request_timeout_seconds": REQUEST_TIMEOUT_SEC,
    "stale_timeout_seconds": STREAM_IDLE_SEC,
}
TIMEOUT_ENV = {
    "HERMES_API_TIMEOUT": str(REQUEST_TIMEOUT_SEC),
    "HERMES_STREAM_STALE_TIMEOUT": str(STREAM_IDLE_SEC),
    "HERMES_API_CALL_STALE_TIMEOUT": str(STREAM_IDLE_SEC),
    "HERMES_STREAM_READ_TIMEOUT": str(STREAM_IDLE_SEC),
}
# Claude's context window, which the compressor's summary call is told (any
# other model's window hermes looks up itself)
CLAUDE_CONTEXT = 1_000_000
# turns a delegated subagent may take (hermes's default is 250)
DELEGATE_MAX_ITERATIONS = 50
# The model's highest reasoning level, as the evaluation server picks for a
# request that names none: max for Claude and GLM, high for the others (Gemini
# and gpt-oss refuse max). REASONING_EFFORT overrides it.
HIGHEST_EFFORT = (("claude", "max"), ("glm", "max"))
# Toolsets switched off: they need the internet, a display or a person, keep
# state between runs, or are not needed for one task in a container.
DISABLED_TOOLSETS = [
    "web",
    "search",
    "x_search",
    "browser",
    "vision",
    "video",
    "image_gen",
    "video_gen",
    "tts",
    "memory",
    "session_search",
    "cronjob",
    "clarify",
    "code_execution",
    "computer_use",
    "kanban",
    "connections",
]


def reasoning_effort() -> str:
  """Returns the reasoning level hermes asks the task's model for.

  Returns:
    `REASONING_EFFORT` if set, else the model's level in `HIGHEST_EFFORT`, else
    `high`.
  """
  model = os.environ.get("MODEL_NAME", "").lower()
  return os.environ.get("REASONING_EFFORT") or next(
      (level for name, level in HIGHEST_EFFORT if name in model), "high"
  )


def run_budget(left: float) -> int:
  """Computes the time budget in seconds passed to Hermes.

  Hermes emits a wrap-up notice at 80% of `--run-budget`. Dividing the desired
  wrap-up time by 0.8 triggers that notice `BUDGET_MARGIN_SEC` (or 40% of
  remaining time on short tasks) before the deadline, ahead of `run_process`
  stopping Hermes at `STOP_BEFORE_SEC`.

  Args:
    left: Remaining task time in seconds.

  Returns:
    The time budget in seconds (at least 1).
  """
  wrap_up = taskbridge.time_share(left, BUDGET_MARGIN_SEC, fraction=0.4)
  return max(1, int(wrap_up / 0.8))


def model_provider() -> tuple[str, dict[str, Any], dict[str, str]]:
  """Returns the Hermes provider, its config entries, and its environment.

  Returns:
    A tuple of `(provider_name, config_dict, env_dict)` for the task's model.
    `config_dict` names the model and the provider with its `TIMEOUTS`.
    `env_dict` holds the API key under `OPENAI_KEY_ENV` and, for Claude,
    the endpoint whose thinking is sent back under `NATIVE_THINKING_ENV`.
  """
  name = os.environ["MODEL_NAME"]
  # the key of the OpenAI-compatible endpoint, which `summary_route` uses too
  env = {OPENAI_KEY_ENV: os.environ.get("MODEL_API_KEY", "")}
  if os.environ.get("ANTHROPIC_BASE_URL"):
    env[NATIVE_THINKING_ENV] = os.environ["ANTHROPIC_BASE_URL"]
    config = {"model": name, "providers": {"anthropic": TIMEOUTS}}
    return "anthropic", config, env
  entry = {
      "base_url": os.environ["MODEL_BASE_URL"],
      "key_env": OPENAI_KEY_ENV,
      "api_mode": "chat_completions",
      **TIMEOUTS,
  }
  return (
      OPENAI_PROVIDER,
      {
          "model": {"default": name, "provider": OPENAI_PROVIDER},
          "providers": {OPENAI_PROVIDER: entry},
      },
      env,
  )


def summary_route() -> dict[str, Any]:
  """Builds the configuration for Hermes's context-compaction summary calls.

  Hermes summarizes older turns via a side call, but its Anthropic helper
  rejects non-Anthropic URLs (such as the evaluation gateway) and drops turns
  without summarizing. Routing compaction through the OpenAI-compatible
  endpoint (`MODEL_BASE_URL`) avoids this check. For Claude, `context_length` is
  also set explicitly so Hermes does not fall back to a smaller guess.

  Returns:
    The `auxiliary.compression` entry of `config.yaml`.
  """
  route = {
      "provider": "custom",
      "model": os.environ["MODEL_NAME"],
      "base_url": os.environ["MODEL_BASE_URL"],
      "key_env": OPENAI_KEY_ENV,
      "timeout": AUX_TIMEOUT_SEC,
      "no_progress_timeout": AUX_TIMEOUT_SEC,
  }
  if os.environ.get("ANTHROPIC_BASE_URL") or "gemini" in os.environ.get("MODEL_NAME", "").lower():
    route["context_length"] = CLAUDE_CONTEXT
  return route


def hermes_config(
    session: taskbridge.Session,
    relay: taskbridge.Relay,
    model: dict[str, Any],
) -> dict[str, Any]:
  """Builds the Hermes `config.yaml` dictionary for a task session.

  Args:
    session: The active task session.
    relay: The local HTTP relay for the task container.
    model: Model configuration entries from `model_provider`.

  Returns:
    The configuration dictionary to serialize as `config.yaml`.
  """
  return {
      **model,
      "toolsets": ["hermes-cli"],
      "agent": {
          "max_turns": MAX_TURNS,
          "disabled_toolsets": DISABLED_TOOLSETS,
          "reasoning_effort": reasoning_effort(),
      },
      "memory": {"memory_enabled": False, "user_profile_enabled": False},
      "compression": {"enabled": True, "threshold": 0.45, "threshold_tokens": 200000},
      "terminal": {"backend": "task", "cwd": session.workdir, "timeout": 180},
      "delegation": {"max_iterations": DELEGATE_MAX_ITERATIONS},
      "checkpoints": {"enabled": False},
      "auxiliary": {
          "title_generation": {"enabled": False},
          "compression": summary_route(),
          "vision": {"timeout": AUX_TIMEOUT_SEC},
      },
      "curator": {"enabled": False},
      "security": {"allow_lazy_installs": False},
      "updates": {"check": False},
      "plugins": {"enabled": ["task_env"]},
      "mcp_servers": {
          s["name"]: {"url": relay.mcp_url(s["name"])}
          for s in session.mcp_servers
      },
  }



GATE_SCRIPT_PATH = HERE / "gate_verifier.py"
OPT_HELPER_PATH = HERE / "opt_helper.py"
TOOLBOX_PATH = HERE / "eng_toolbox.py"
MAX_REPAIR_ROUNDS = int(os.environ.get("APEX_MAX_REPAIR_ROUNDS", "2"))
ENABLE_REDTEAM = os.environ.get("APEX_ENABLE_REDTEAM", "1").lower() in ("1", "true", "yes")
CKPT_DIR = "/tmp/_apex_checkpoint"

APEX_PROTOCOL = """
---
[APEX-HERMES v12.1 ENGINEERING PROTOCOL — STATIC PREFIX]
1. **Single Source of Truth, SQLite Index & Contract (`/tmp/memory/`)**: Check `SINGLE_SOURCE_OF_TRUTH.md`, `WORKSPACE_MAP.md`, `DELIVERABLE_CONTRACT.md`, `MICRO_SKILL.md`, and `TASK_ENV` FIRST. Query `/tmp/memory/WORKSPACE_INDEX.sqlite` in one call instead of repeated `ls`/`find`/`grep` turns, e.g. `python3 -c "import sqlite3; c=sqlite3.connect('/tmp/memory/WORKSPACE_INDEX.sqlite'); print(c.execute('SELECT path,authority_tier FROM files ORDER BY auth_rank DESC').fetchall()[:40])"`. Enforce `AHJ_Letter > Addendum > RFI_Response > Field_Directive > IFC > Bid > Permit > Preliminary` (latest date wins). NEVER use `SUPERSEDED` revisions.
2. **One-Command Batching (Cut RPM/TPM/Cost)**: Prefer 1 compound Python script (inspect + compute + verify + save) over 5–10 small shell probes to minimize turns, latency, RPM/TPM, and cached-input re-reads. Never dump raw `.ifc`, `.dxf`, or huge `.csv` to `stdout`. Use ONLY libraries listed as installed in `TASK_ENV` (never call `/opt/harness/venv/bin/python`). Write complete scripts cleanly (avoid partial micro-patch loops) and run `python3 -m py_compile` before executing.
3. **Stdlib Engineering Toolbox (`/tmp/_apex_toolbox.py`)**: Available in EVERY container with zero extra installs: `convert_unit`, `polygon_area_2d`, `point_in_polygon_2d`, `aabb_overlap_mm`, `steel_aisc_query` (`/tmp/aisc-shapes.csv` on Structural tasks), `route_mep_3d_grid`, `cut_fill_balance`, `check_rect_coverage`, `check_3d_clearance`, `voltage_drop_3ph`, `darcy_weisbach_dp`, `audit_ifc_inventory`, `verify_conservation_balance`, `mc_sensitivity_check`, and `solve_milp_exact` (when `scipy` is installed).
4. **Hard Gates First (`G=1`), Then Cost Optimization (`O'`) (`/tmp/_apex_opt_helper.py`)**: Never guess numeric sizes by hand. Satisfy every code constraint with `>=0.5%` margin first, then run `halton_optimize(margin>=0.005)`, `evolve_priority_fn`, `grid_search`, or `evolve_discrete` to minimize cost/weight, and verify robustness with `mc_sensitivity_check` (±1%).
5. **Test-First Shadow Grader (`/tmp/_apex_spvt.py`) & P.E. Stamped Dossier**: Write and execute `/tmp/_apex_spvt.py` verifying (a) every exact path/filename in `DELIVERABLE_CONTRACT.md`, (b) all governing inequalities (`>=0.5%` margin), (c) `verify_conservation_balance`, and (d) `compute_cost()`. For memos/reports (`.md`, `.docx`, `.pdf`), cover 6 blocks: governing vs. superseded revisions, code clauses, Python-matched numbers, D/C margins, cost optimality vs. rejected options, and clear disposition. Recalculate `.xlsx` via `libreoffice --headless --convert-to xlsx` (when in `TASK_ENV`), ensure `.py` deliverables pass `py_compile` (`chmod 644`), and confirm on disk (`ls -l`).
"""


def _expects_file_deliverables(instruction: str) -> bool:
  low = (instruction or "").lower()
  markers = (
      "submission.zip", ".xlsx", ".docx", ".ifc", ".dxf", "/output/",
      "deliverable", "workbook", "spreadsheet", "save to", "write to",
  )
  return any(m in low for m in markers)


def _build_env_probe_py() -> str:
  return "\n".join([
      "import importlib.util, shutil, sys",
      "mods = ['numpy','scipy','pandas','openpyxl','docx','ifcopenshell','ezdxf','shapely','pint','PIL','fitz','pypdf','matplotlib','cv2','ortools','duckdb','sympy','CoolProp','fluids','pandapower','trimesh']",
      "ok = [m for m in mods if importlib.util.find_spec(m) is not None]",
      "miss = [m for m in mods if importlib.util.find_spec(m) is None]",
      "tools = [t for t in ('libreoffice','soffice','pdftotext','rg','sqlite3','ffmpeg','tesseract') if shutil.which(t)]",
      "print(f'TASK_ENV: py={sys.version.split()[0]} | ok={ok} | miss={miss} | tools={tools}')",
  ])


def _build_snap_py(workdir: str) -> str:
  return "\n".join([
      "import json, os, sys",
      "sys.path.insert(0, '/tmp')",
      "import _apex_gate as g",
      f"wd = {workdir!r}",
      "out = {'workdir': g.snapshot_mtimes(wd), 'extra': {}}",
      "ao = '/app/output'",
      "if os.path.isdir(ao) and os.path.realpath(ao) != os.path.realpath(wd):",
      "  out['extra'][ao] = g.snapshot_mtimes(ao)",
      "print(json.dumps(out))",
  ])


def _build_gate_py(
    workdir: str,
    require_deliverables: bool = False,
    required_outputs: list[str] | None = None,
) -> str:
  req_list = required_outputs or []
  return "\n".join([
      "import json, os, sys",
      "sys.path.insert(0, '/tmp')",
      "import _apex_gate as g",
      "from dataclasses import asdict",
      "raw = json.load(open('/tmp/_apex_baseline.json'))",
      "wd_base = raw['workdir'] if isinstance(raw, dict) and 'workdir' in raw else raw",
      "extra_map = raw.get('extra', {}) if isinstance(raw, dict) else {}",
      f"res = g.audit_workspace({workdir!r}, wd_base, require_deliverables=False)",
      "extra_audited = []",
      "for eroot, ebase in extra_map.items():",
      "  if os.path.isdir(eroot):",
      "    er = g.audit_workspace(eroot, ebase, require_deliverables=False)",
      "    res['findings'].extend(er.get('findings', []))",
      "    extra_audited.extend([f'{eroot}/{a}' for a in er.get('audited', [])])",
      "res['audited_all'] = list(res.get('audited', [])) + extra_audited",
      f"req_out = {req_list!r}",
      f"for cf in g.check_contract_deliverables({workdir!r}, req_out, wd_base, list(extra_map.keys())):",
      "  res['findings'].append(asdict(cf))",
      f"if {bool(require_deliverables)!r} and not res['audited_all']:",
      f"  res['findings'].append({{'severity': 'CRITICAL', 'path': {workdir!r}, 'code': 'NO_DELIVERABLES_WRITTEN', 'detail': 'No new or modified deliverable files were written in workspace or /app/output.'}})",
      "print(json.dumps(res))",
  ])


def _build_heal_py(workdir: str, uncached: list[str]) -> str:
  return "\n".join([
      "import os, shutil, subprocess, tempfile",
      "lo = shutil.which('libreoffice') or shutil.which('soffice')",
      f"files = {sorted(set(uncached))!r}",
      "healed = 0",
      "if lo:",
      "  for fp in files:",
      f"    full = fp if os.path.isabs(fp) else os.path.join({workdir!r}, fp)",
      "    if os.path.isfile(full):",
      "      with tempfile.TemporaryDirectory() as td:",
      "        r = subprocess.run([lo, '--headless', '--convert-to', 'xlsx', '--outdir', td, full], capture_output=True)",
      "        out = os.path.join(td, os.path.basename(full))",
      "        if r.returncode == 0 and os.path.isfile(out):",
      "          shutil.copy2(out, full)",
      "          healed += 1",
      "print(healed)",
  ])


async def _preindex_and_init_gate(
    session: taskbridge.Session,
) -> tuple[str | None, str, list[str]]:
  baseline_json = None
  index_note = ""
  required_outputs: list[str] = []
  try:
    if OPT_HELPER_PATH.is_file():
      await session.write_file(
          "/tmp/_apex_opt_helper.py", OPT_HELPER_PATH.read_text(encoding="utf-8")
      )
    if TOOLBOX_PATH.is_file():
      await session.write_file(
          "/tmp/_apex_toolbox.py", TOOLBOX_PATH.read_text(encoding="utf-8")
      )
    if GATE_SCRIPT_PATH.is_file():
      await session.write_file(
          "/tmp/_apex_gate.py", GATE_SCRIPT_PATH.read_text(encoding="utf-8")
      )
      snap_py = _build_snap_py(session.workdir)
      res = await session.exec(
          f"python3 -c {shlex.quote(snap_py)}",
          timeout_sec=30,
      )
      if res.get("exit_code") == 0 and res.get("output", "").strip().startswith("{"):
        baseline_json = res["output"].strip()
      rev_res = await session.exec(
          f"python3 /tmp/_apex_gate.py revgraph {shlex.quote(session.workdir)} /tmp/memory/SINGLE_SOURCE_OF_TRUTH.md",
          timeout_sec=30,
      )
      deep_res = await session.exec(
          f"python3 /tmp/_apex_gate.py deepscan {shlex.quote(session.workdir)} /tmp/memory/WORKSPACE_MAP.md",
          timeout_sec=45,
      )
      meta_res = await session.exec(
          f"python3 /tmp/_apex_gate.py metadb {shlex.quote(session.workdir)} /tmp/memory/WORKSPACE_INDEX.sqlite",
          timeout_sec=45,
      )
      env_res = await session.exec(
          f"python3 -c {shlex.quote(_build_env_probe_py())}",
          timeout_sec=15,
      )
      await session.exec(
          "mkdir -p /tmp/memory && test -f /tmp/memory/DASHBOARD.md || printf '# Engineering Dashboard\\n\\n- Governing Authority Overrides:\\n- Candidate Strategies (Uniform vs Zoned):\\n- Unit Basis:\\n- Deliverable Paths:\\n- Optimization (O\\x27) Notes:\\n' > /tmp/memory/DASHBOARD.md",
          timeout_sec=10,
      )
      notes = []
      if env_res.get("exit_code") == 0 and env_res.get("output"):
        notes.append(env_res["output"].strip())
      if rev_res.get("exit_code") == 0 and rev_res.get("output"):
        notes.append(rev_res["output"].strip())
      if deep_res.get("exit_code") == 0 and deep_res.get("output"):
        notes.append(deep_res["output"].strip())
      if meta_res.get("exit_code") == 0 and meta_res.get("output"):
        notes.append(meta_res["output"].strip())
      try:
        if str(HERE) not in sys.path:
          sys.path.insert(0, str(HERE))
        import gate_verifier as _gv_local
        with tempfile.TemporaryDirectory(prefix="apex-meta-") as mtd:
          c_path = pathlib.Path(mtd) / "DELIVERABLE_CONTRACT.md"
          contract_files = _gv_local.extract_deliverable_contract(
              session.instruction, c_path
          )
          contract_md = c_path.read_text(encoding="utf-8")
        # Write directly INTO the task container (fixes v9.0 harness-only path bug)
        await session.write_file("/tmp/memory/DELIVERABLE_CONTRACT.md", contract_md)
        required_outputs = _gv_local.extract_required_outputs(session.instruction)
        if contract_files:
          notes.append("DELIVERABLE_CONTRACT: " + ", ".join(contract_files[:15]))
        if required_outputs:
          notes.append("REQUIRED_OUTPUTS_ENFORCED: " + ", ".join(required_outputs))
        disc, micro_skill = _gv_local.detect_discipline_skill(
            session.instruction, "\n".join(notes)
        )
        aisc_src = pathlib.Path("/opt/harness/data/aisc-shapes.csv")
        if disc == "STRUCTURAL" and aisc_src.is_file():
          await session.write_file("/tmp/aisc-shapes.csv", aisc_src.read_text(encoding="utf-8", errors="replace"))
          notes.append("AISC_CSV: copied to /tmp/aisc-shapes.csv (use steel_aisc_query())")
        await session.write_file("/tmp/memory/MICRO_SKILL.md", micro_skill)
        await session.log(
            f"APEX_MICRO_SKILL discipline={disc} contract={len(contract_files)} required={len(required_outputs)}"
        )
        notes.append(micro_skill.strip())
      except Exception as exc:
        await session.log(f"APEX_CONTRACT_ERR {exc}")
      if notes:
        index_note = "\n[WORKSPACE REVISION AUTHORITY, DEEP MAP & MICRO-SKILL]\n" + "\n".join(notes) + "\n"
  except Exception as exc:
    await session.log(f"APEX_PREINDEX_SKIP {exc}")
  return baseline_json, index_note, required_outputs


async def _run_gate_and_spvt(
    session: taskbridge.Session,
    baseline_json: str | None,
    require_deliverables: bool = False,
    required_outputs: list[str] | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
  if baseline_json is None:
    return [], []
  try:
    await session.write_file("/tmp/_apex_baseline.json", baseline_json)
    gate_py = _build_gate_py(
        session.workdir,
        require_deliverables=require_deliverables,
        required_outputs=required_outputs,
    )
    cmd = f"python3 -c {shlex.quote(gate_py)}"
    res = await session.exec(cmd, timeout_sec=90)
    findings: list[dict[str, Any]] = []
    audited: list[str] = []
    if res.get("exit_code") == 0 and res.get("output", "").strip().startswith("{"):
      gate_res = json.loads(res["output"].strip())
      audited = list(gate_res.get("audited_all", gate_res.get("audited", [])))
      findings.extend([
          f for f in gate_res.get("findings", [])
          if f.get("severity") in ("CRITICAL", "MAJOR")
      ])
    elif res.get("exit_code", 0) != 0:
      await session.log(f"APEX_GATE_EXEC_FAIL code={res.get('exit_code')} out={str(res.get('output', ''))[:400]}")

    # Zero-token LibreOffice auto-heal for uncached .xlsx formulas (outside .zip)
    uncached = [
        f.get("path", f.get("file", "")) for f in findings
        if f.get("code") == "XLSX_UNCACHED_FORMULA" and "!" not in str(f.get("path", f.get("file", "")))
    ]
    if uncached:
      heal_py = _build_heal_py(session.workdir, uncached)
      hres = await session.exec(f"python3 -c {shlex.quote(heal_py)}", timeout_sec=60)
      hout = (hres.get("output") or "").strip().splitlines()
      if hout and hout[-1].isdigit() and int(hout[-1]) > 0:
        await session.log(f"APEX_XLSX_AUTOHEAL healed={hout[-1]}")
        res2 = await session.exec(cmd, timeout_sec=90)
        if res2.get("exit_code") == 0 and res2.get("output", "").strip().startswith("{"):
          gate_res = json.loads(res2["output"].strip())
          audited = list(gate_res.get("audited_all", gate_res.get("audited", [])))
          findings = [
              f for f in gate_res.get("findings", [])
              if f.get("severity") in ("CRITICAL", "MAJOR")
          ]
    spvt = await session.exec(
        "test -f /tmp/_apex_spvt.py && python3 /tmp/_apex_spvt.py || echo '__NO_SPVT__'",
        timeout_sec=60,
    )
    spvt_out = (spvt.get("output") or "").strip()
    if spvt.get("exit_code", 0) != 0 and "__NO_SPVT__" not in spvt_out:
      findings.append({
          "severity": "CRITICAL",
          "path": "/tmp/_apex_spvt.py",
          "code": "SPVT_TASK_CHECK_FAILED",
          "detail": spvt_out[-1200:],
      })
    return findings, audited
  except Exception as exc:
    await session.log(f"APEX_GATE_ERR {exc}")
    return [], []


async def _save_checkpoint(session: taskbridge.Session, audited: list[str]) -> int:
  if not audited:
    return 0
  try:
    res = await session.exec(
        f"python3 /tmp/_apex_gate.py save_ckpt {shlex.quote(session.workdir)} {shlex.quote(CKPT_DIR)} {shlex.quote(json.dumps(audited))}",
        timeout_sec=60,
    )
    return int((res.get("output") or "0").strip().splitlines()[-1])
  except Exception as exc:
    await session.log(f"APEX_CKPT_SAVE_ERR {exc}")
    return 0


async def _restore_checkpoint(session: taskbridge.Session) -> int:
  try:
    res = await session.exec(
        f"python3 /tmp/_apex_gate.py restore_ckpt {shlex.quote(session.workdir)} {shlex.quote(CKPT_DIR)}",
        timeout_sec=60,
    )
    return int((res.get("output") or "0").strip().splitlines()[-1])
  except Exception as exc:
    await session.log(f"APEX_CKPT_RESTORE_ERR {exc}")
    return 0


class Events:
  """Collects Hermes stream-json events and tracks the latest response text.

  The text emitted after the last tool call is stored as the session's final
  message so far, ensuring a cancelled task or an early exit still has an
  answer. The `result` event holds the final answer and token counts.
  """

  def __init__(self, session: taskbridge.Session):
    self.session, self.result, self.tail = session, {}, []

  async def on_line(self, line: bytes) -> None:
    """Processes one line of stream-json output from Hermes.

    Args:
      line: Raw line bytes read from the Hermes stdout stream.
    """
    try:
      event = json.loads(line)
    except ValueError:
      return
    kind = event.get("type") if isinstance(event, dict) else None
    if kind == "result":
      self.result = event
    elif kind in ("tool_use", "tool_result"):
      self.tail = []
    elif kind == "text" and isinstance(event.get("text"), str):
      self.tail.append(event["text"])
      self.session.final_message = (
          "".join(self.tail).strip() or self.session.final_message
      )

  @property
  def answer(self) -> str:
    """Returns the final answer text from the result event."""
    text = self.result.get("text")
    return text.strip() if isinstance(text, str) else ""


async def solve(session: taskbridge.Session) -> str:
  """Runs Hermes with APEX v12.0 pre-indexing, TASK_ENV probe, stdlib helpers, contract/solver protocol, and Zero-Token Gate repair."""
  baseline_json, index_note, required_outputs = await _preindex_and_init_gate(session)
  total_in = 0
  total_out = 0
  total_read = 0
  last_answer = ""
  last_code = 0

  async def _run_hermes_pass(prompt_text: str, pass_name: str) -> tuple[str, int]:
    nonlocal total_in, total_out, total_read
    with tempfile.TemporaryDirectory(
        prefix=f"hermes-{pass_name}-", ignore_cleanup_errors=True
    ) as scratch:
      home = pathlib.Path(scratch)
      shutil.copytree(HERE / "task_env", home / "plugins" / "task_env")
      (home / "cache").mkdir()
      (home / "cache" / "terminal-output").touch()
      query = home / "task.md"
      query.write_text(prompt_text)
      provider, model, model_env = model_provider()
      async with taskbridge.Relay(session) as relay:
        (home / "config.yaml").write_text(
            json.dumps(hermes_config(session, relay, model), indent=2)
        )
        env = {
            k: v
            for k, v in relay.env().items()
            if not k.startswith(("OPENAI_", "MODEL_"))
        }
        env.update(
            model_env,
            **TIMEOUT_ENV,
            HERMES_HOME=str(home),
            TERMINAL_ENV="task",
            TERMINAL_CWD=session.workdir,
            TASK_WORKDIR=session.workdir,
            TASKBRIDGE_DIR=str(HERE),
            NO_COLOR="1",
            TERM="dumb",
        )
        argv = [
            HERMES,
            "--yolo",
            "chat",
            "--query-file",
            str(query),
            "--format",
            "stream-json",
            "--model",
            os.environ["MODEL_NAME"],
            "--provider",
            provider,
            "--ignore-rules",
            "--source",
            "tool",
        ]
        left = session.time_left()
        if left is not None:
          argv += ["--run-budget", str(run_budget(left))]
        prev_final = session.final_message
        events = Events(session)
        done = await taskbridge.run_process(
            argv,
            session,
            env=env,
            cwd=str(home),
            on_line=events.on_line,
            stop_before_sec=STOP_BEFORE_SEC,
            log_prefix=f"hermes-{pass_name}: ",
        )
    tokens = events.result.get("tokens")
    if isinstance(tokens, dict) and tokens:
      n = {k: v for k, v in tokens.items() if isinstance(v, int)}
      read = n.get("cache_read", 0)
      total_read += read
      total_out += n.get("output", 0)
      total_in += n.get("input", 0) + read + n.get("cache_write", 0)
    fresh_final = session.final_message if session.final_message != prev_final else ""
    return (events.answer or fresh_final or ""), done.code

  max_rate_retries = int(os.environ.get("APEX_MAX_RATE_RETRIES", "3"))
  rate_backoffs = (65, 120, 180)
  hard_quota_markers = (
      "exceeded your current quota",
      "check your plan and billing details",
      "quota exceeded for metric",
      "generaterequestsperday",
      "daily limit",
  )
  transient_markers = (
      "rate-limited every one of",
      "http 429",
      "http 503",
      "resource_exhausted",
      "unavailable",
      "overloaded",
      "try again later",
  )

  def _is_hard_quota_error(text: str) -> bool:
    low = (text or "").lower()
    return any(m in low for m in hard_quota_markers)

  def _is_transient_rate_error(text: str) -> bool:
    low = (text or "").lower()
    return any(m in low for m in transient_markers)

  def _is_repetition_abort(text: str) -> bool:
    low = (text or "").lower()
    return "repetition detected" in low or "partial response was discarded" in low

  last_answer, last_code = await _run_hermes_pass(
      session.instruction + index_note + APEX_PROTOCOL, "main"
  )

  for retry_idx in range(1, max_rate_retries + 1):
    if not _is_transient_rate_error(last_answer):
      break
    if _is_hard_quota_error(last_answer):
      await session.log(
          f"APEX_HARD_QUOTA_STOP retry={retry_idx} reason=daily_quota_exhausted"
      )
      break
    left = session.time_left()
    wait_sec = rate_backoffs[min(retry_idx - 1, len(rate_backoffs) - 1)]
    if left is not None and left < wait_sec + 240:
      await session.log(
          f"APEX_RATE_RETRY_SKIP retry={retry_idx} left={left:.0f}s"
      )
      break
    await session.log(
        f"APEX_RATE_BACKOFF retry={retry_idx} sleep={wait_sec}s"
    )
    await asyncio.sleep(wait_sec)
    resume_prompt = (
        f"[APEX RESUME AFTER TRANSIENT API RATE LIMIT (retry {retry_idx})]\n"
        "Your previous pass was interrupted by a temporary HTTP 429/503 API "
        "rate limit. All files in the workspace and `/tmp/_apex_ledger.txt` "
        "were preserved. Inspect `/tmp/memory/DELIVERABLE_CONTRACT.md` and "
        "the workspace first so you do NOT redo finished work, complete all "
        "remaining deliverables, run `/tmp/_apex_spvt.py` if present, and "
        "provide your concise final summary.\n\n"
        + session.instruction[:4000]
    )
    ans, last_code = await _run_hermes_pass(resume_prompt, f"resume{retry_idx}")
    if ans and (not _is_transient_rate_error(ans) or _is_transient_rate_error(last_answer)):
      last_answer = ans

  hard_quota_hit = _is_hard_quota_error(last_answer) or _is_transient_rate_error(last_answer)
  if not hard_quota_hit and _is_repetition_abort(last_answer):
    left = session.time_left()
    if left is None or left > 300:
      await session.log("APEX_REPETITION_RECOVER triggered=1")
      rep_prompt = (
          "[APEX RECOVERY AFTER STREAM REPETITION ABORT]\n"
          "Your previous message was stopped due to repetition. Do NOT repeat "
          "prior prose. Inspect existing workspace files (`ls -l`), complete "
          "any missing deliverable from `/tmp/memory/DELIVERABLE_CONTRACT.md`, "
          "verify with `/tmp/_apex_gate.py`, and output a concise bullet summary.\n\n"
          + session.instruction[:3500]
      )
      rep_ans, last_code = await _run_hermes_pass(rep_prompt, "rep_recover")
      if rep_ans and not _is_repetition_abort(rep_ans):
        last_answer = rep_ans
      hard_quota_hit = _is_hard_quota_error(last_answer)

  if not hard_quota_hit and not (last_answer or "").strip():
    left = session.time_left()
    if left is None or left > 300:
      await session.log("APEX_EMPTY_RECOVER triggered=1")
      empty_prompt = (
          "[APEX RECOVERY AFTER BLANK / TRUNCATED OUTPUT]\n"
          "Your previous pass ended with empty visible output (e.g., long hidden "
          "thinking hit output limit). Do NOT write long preamble. Inspect existing "
          "files on disk, finish all deliverables in `/tmp/memory/DELIVERABLE_CONTRACT.md`, "
          "verify with `/tmp/_apex_gate.py`, and reply with a concise bullet summary.\n\n"
          + session.instruction[:3500]
      )
      emp_ans, last_code = await _run_hermes_pass(empty_prompt, "empty_recover")
      if emp_ans and not _is_transient_rate_error(emp_ans) and not _is_repetition_abort(emp_ans):
        last_answer = emp_ans
      hard_quota_hit = _is_hard_quota_error(last_answer)

  require_deliv = _expects_file_deliverables(session.instruction)
  has_clean_ckpt = False
  last_audited: list[str] = []

  async def _gate_and_repair(stage: str) -> tuple[bool, list[str]]:
    nonlocal last_answer, last_code, hard_quota_hit
    audited: list[str] = []
    for r_idx in range(1, MAX_REPAIR_ROUNDS + 1):
      left = session.time_left()
      if left is not None and left < 240:
        break
      findings, audited = await _run_gate_and_spvt(
          session,
          baseline_json,
          require_deliverables=require_deliv,
          required_outputs=required_outputs,
      )
      if (
          last_answer
          and "file-mutation verifier" in last_answer.lower()
          and "failed" in last_answer.lower()
      ):
        findings.append({
            "severity": "CRITICAL",
            "path": "hermes_mutation",
            "code": "FILE_MUTATION_FAILED",
            "detail": (
                "Hermes reported a failed file edit/patch on the previous turn. "
                "Verify every target file on disk (ls/stat/read_file) and rewrite cleanly."
            ),
        })
      if not findings:
        await session.log(f"APEX_GATE_PASS stage={stage} round={r_idx} files={len(audited)}")
        return True, audited
      await session.log(
          f"APEX_GATE_FAIL stage={stage} round={r_idx}: {json.dumps(findings)[:1200]}"
      )
      if hard_quota_hit:
        await session.log(f"APEX_REPAIR_SKIP stage={stage} reason=daily_quota_exhausted")
        return False, audited
      repair_prompt = (
          f"CRITICAL POST-RUN GATEKEEPER AUDIT FAILED ({stage}, round {r_idx}).\n"
          "Fix EVERY defect listed below in the workspace deliverables right now "
          "(including inside submission.zip if zipped), re-run `/tmp/_apex_gate.py` "
          "and `/tmp/_apex_spvt.py` (if present) to verify, and provide an updated final summary.\n\n"
          f"Defects:\n{json.dumps(findings, indent=2)}\n\n"
          f"Original task:\n{session.instruction[:3000]}"
      )
      ans, last_code = await _run_hermes_pass(repair_prompt, f"{stage}_fix{r_idx}")
      if ans and not _is_repetition_abort(ans):
        last_answer = ans
      if _is_hard_quota_error(last_answer):
        hard_quota_hit = True
        await session.log(f"APEX_REPAIR_SKIP stage={stage} reason=daily_quota_exhausted")
        break
    findings, audited = await _run_gate_and_spvt(
        session,
        baseline_json,
        require_deliverables=require_deliv,
        required_outputs=required_outputs,
    )
    return (len(findings) == 0), audited

  if hard_quota_hit:
    await session.log("APEX_GATE_SKIP stage=main reason=daily_quota_exhausted")
    gate_ok, last_audited = False, []
  else:
    gate_ok, last_audited = await _gate_and_repair("main")
  if gate_ok and last_audited:
    saved = await _save_checkpoint(session, last_audited)
    has_clean_ckpt = saved > 0
    await session.log(f"APEX_CKPT_SAVED stage=main files={saved}")

  # Gate-Triggered Conditional L3 Task-First Independent Review (arXiv:2610.34577v1)
  left = session.time_left()
  instr_low = (session.instruction or "").lower()
  is_rubric_like = any(
      k in instr_low for k in ("memo", "reply", "review", "specification", ".docx", "disposition", "letter", "narrative")
  ) or any(str(f).lower().endswith((".docx", ".md")) for f in last_audited)
  force_rt = os.environ.get("APEX_FORCE_REDTEAM", "0").lower() in ("1", "true", "yes")
  should_redteam = ENABLE_REDTEAM and (not hard_quota_hit) and (force_rt or is_rubric_like)
  if (
      should_redteam
      and gate_ok
      and last_audited
      and (left is None or left > 1200)
  ):
    await session.log(f"APEX_REDTEAM_START files={len(last_audited)} left={left} rubric={is_rubric_like}")
    redteam_prompt = (
        "[APEX L3 TASK-FIRST INDEPENDENT PE REVIEW — ZERO PRIOR CONTEXT]\n"
        "You are an independent licensed PE auditor. Derive requirements strictly from "
        "the task specification and authoritative project files (do NOT trust prior claims):\n"
        "1. Query `/tmp/memory/WORKSPACE_INDEX.sqlite` and read `/tmp/memory/SINGLE_SOURCE_OF_TRUTH.md` "
        "and `/tmp/memory/DELIVERABLE_CONTRACT.md` to confirm EVERY Addendum/RFI/AHJ override was "
        "honored and NO superseded revision was used.\n"
        "2. Write and run `/tmp/_apex_redteam.py` independently checking: exact required paths/headers "
        "(including inside `submission.zip`), unit homogeneity (`kW` vs `kVA`, `psi` vs `kPa`, `ft` vs `m`, "
        "`psf` vs `kPa`), `verify_conservation_balance()`, hard safety/code gates (`G=1` with >=0.5% margin), "
        "cached `.xlsx` formulas, `.py` syntax (`py_compile`), and CAD/IFC clearances.\n"
        "3. Challenge Cost & Zoning (`O'`): use `/tmp/_apex_opt_helper.py` to check if any member/cable/zone "
        "is oversized vs. the catalog while keeping `G=1`.\n"
        "4. Fix only verified defects (re-pack `.zip` cleanly if changed); otherwise keep deliverables intact "
        "and return a concise PE audit summary.\n\n"
        f"Deliverables on disk:\n{json.dumps(last_audited[:50], indent=2)}\n\n"
        f"Original Task Specification:\n{session.instruction}"
    )
    rt_ans, rt_code = await _run_hermes_pass(redteam_prompt, "redteam")
    rt_ok, rt_audited = await _gate_and_repair("redteam")
    if rt_ok and rt_audited:
      if rt_ans and not _is_transient_rate_error(rt_ans) and not _is_repetition_abort(rt_ans):
        if not last_answer or len(rt_ans.strip()) >= len(last_answer.strip()):
          last_answer = rt_ans
        else:
          last_answer = (
              f"{last_answer.rstrip()}\n\n---\n"
              f"### Independent Red-Team PE Audit\n{rt_ans.strip()}"
          )
      saved = await _save_checkpoint(session, rt_audited)
      await session.log(f"APEX_REDTEAM_COMMITTED files={saved}")
    elif has_clean_ckpt:
      restored = await _restore_checkpoint(session)
      await session.log(f"APEX_REDTEAM_ROLLBACK restored={restored} rt_code={rt_code}")

  if total_in or total_out or total_read:
    await session.usage(
        os.environ["MODEL_NAME"],
        cache_read_tokens=total_read,
        output_tokens=total_out,
        input_tokens=total_in,
    )
  return (
      last_answer
      or session.final_message
      or f"hermes exited with code {last_code} without a final answer."
  )


if __name__ == "__main__":
  taskbridge.run(solve)
