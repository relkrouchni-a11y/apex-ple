# Copyright 2026 Mohamed Reda Elkrouchni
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

"""APEX-PLE v2.0: Hard-Gate-First Multi-Phase Physical Engineering Harness.

Built on the PLE streaming/MCP/compaction engine (`engine.py`), APEX-PLE v2.0:
1. Multimodal Drawing & Visual Inspection (`inspect_image`) for rendered PDF
   engineering sheets, CAD layouts, and Matplotlib verification plots.
2. Zero-Token Deterministic Pre-Finish Gate Hook (`gate_verifier.py`): runs
   inside `/tmp/_apex_gate.py` at 0 LLM tokens to catch corrupt .xlsx/.docx/
   .pdf/.ifc/.json/.csv files, Excel formula errors (#REF!, #DIV/0!, #VALUE!,
   #NAME?, #N/A), and placeholder leaks (TBD/TODO/FIXME) BEFORE Stage 3 QA.
3. Revision Authority Hierarchy enforced across Planner, Worker, and Verifier:
   AHJ_Letter > Addendum > RFI_Response > Field_Directive > IFC > Bid > Permit.
4. KV-Cache-Locked Prefix: immutable system prompt & tool schemas (zero dynamic
   counters in prefix) for >92% prefix cache hit rates.
5. Adaptive Complexity Routing: fast single-pass mode for short/smoke tasks
   (agent_timeout_sec <= 900s), and a 3-stage + Zero-Token Gate pipeline for
   full physical engineering tasks.
"""

from __future__ import annotations

import base64
import json
import os
import pathlib
import posixpath
import shlex
import sys
import time
from typing import Any

import engine
import taskbridge

MAX_IMAGE_BYTES = 4 * 1024 * 1024  # 4 MiB cap per inspected image
MAX_FIX_ROUNDS = int(os.environ.get("APEX_MAX_FIX_ROUNDS", "2"))
ENABLE_VISION = os.environ.get("APEX_ENABLE_VISION", "1") != "0"
FAST_PATH_MAX_SEC = int(os.environ.get("APEX_FAST_PATH_MAX_SEC", "900"))
GATE_SCRIPT_PATH = pathlib.Path(__file__).resolve().parent / "gate_verifier.py"

PLAN_BUDGET_SHARE = 0.10
VERIFY_RESERVE_SHARE = 0.25
MIN_STEP_SEC = 180
FINAL_WRAP_UP_SEC = 240

IMAGE_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

INSPECT_IMAGE_TOOL = engine.tool(
    "inspect_image",
    "Visually inspect a PNG/JPEG/WEBP image file in the task container "
    "(e.g., a PDF engineering drawing rendered via `pdftoppm -png -r 180`, "
    "a CAD plot, or a Matplotlib verification chart). Returns the image for "
    "direct visual inspection on the next turn.",
    ["path"],
    path={"type": "string", "description": "Path to the image file."},
    note={
        "type": "string",
        "description": "Optional brief label describing what this image shows.",
    },
)

FAST_SYSTEM = """You are an expert engineer working in a Linux container with no internet access.
Your tools act inside it: bash (starts in {workdir}), read_file, write_file, edit_file{vision_note}.{mcp}

Follow the task instructions exactly. Write deliverables to the exact paths and formats requested, verify them before finishing, and reply without calling a tool with a concise summary of what you delivered.
You have about {minutes} minutes total; remaining time is shown after tool outputs."""

PLANNER_SYSTEM = """You are a Principal Engineering Reviewer performing Stage 1 Reconnaissance in a Linux container (no internet access).
Your tools are READ-ONLY: bash (starts in {workdir}; DO NOT create, modify, or delete any project files), read_file{vision_note}.{mcp}

Inspect the task prompt, directory tree, project files, and available MCP tools, then output a crisp **Engineering Specification & Hard-Gate Register**:
1. **Deliverables Manifest**: Exact file paths, required formats (.ifc, .xlsx, .docx, .pdf, .md, .csv), and required sections/schemas.
2. **Revision Authority Ledger**: Identify ALL revisions, Addenda, RFIs, Field Directives, AHJ Letters, and superseded drawings. Governing authority order: `AHJ_Letter > Addendum > RFI_Response > Field_Directive > IFC > Bid > Permit > Preliminary` (break ties by latest date). Flag any superseded values the engineer MUST NOT use.
3. **Hard Safety & Feasibility Gates (G = 1)**: Every binding code clause, safety factor, clearance/clash tolerance, voltage/settlement/load limit, and regulatory requirement. Remember: violating EVEN ONE hard gate zeroes 60% of the score.
4. **Design Objective (O')**: Cost, weight, efficiency, or completeness objective and governing units/standards.
5. **Input Data & Drawing Inventory**: Exact filenames of drawings/PDFs, spreadsheets, CAD/IFC models, and MCP services. Note which PDFs/drawings must be rendered to PNG and visually inspected.
6. **Programmatic Verification Plan**: Concrete Python checks the engineer must run before finishing.

Be thorough, factual, and cite exact filenames and numbers observed in the workspace. Do NOT write deliverables yet."""

WORKER_SYSTEM = """You are a Licensed Principal Engineer executing a physical engineering project in a Linux container (no internet access).
Your tools act inside it: bash (starts in {workdir}), read_file, write_file, edit_file{vision_note}.{mcp}

PLE Engineering Protocol (MANDATORY):
1. **Verify All Inputs & Revision Authority First**: Cross-check the Stage 1 Hard-Gate Register against the actual files. Strictly follow governing authority (`AHJ_Letter > Addendum > RFI_Response > Field_Directive > IFC > Bid > Permit > Preliminary`). Never use values from a superseded revision.
2. **Visual Drawing Inspection**: For PDF drawings, plans, details, or schedules where layout/callouts matter, render pages with `pdftoppm -png -r 180 <file.pdf> /tmp/page` and call `inspect_image` to visually verify callouts, dimensions, and legends—do not rely solely on `pdftotext`.
3. **Zero Hand Calculations**: Perform ALL engineering calculations, unit conversions, load combinations, cable/duct sizing, and geometry checks in Python scripts under `/tmp/calc_*.py` with explicit unit assertions and sanity checks.
4. **Hard Gates First (G = 1), Then Optimize (O')**:
   - First produce a 100% compliant, clash-free, code-compliant working deliverable EARLY (before 50% of your budget) so a valid submission is always on disk.
   - Then iteratively optimize cost/performance (O') while re-running your full hard-gate checker after every change.
5. **Production-Grade Deliverables (Zero Errors / Zero Placeholders)**: Generate native `.xlsx` (zero `#REF!`/`#DIV/0!`/`#VALUE!`/`#NAME?`/`#N/A` errors), `.docx` (`python-docx`), `.pdf` (clean layout, visually verify pages with `inspect_image`), `.ifc` (`ifcopenshell`), etc. Never leave `TBD`/`TODO` placeholders or scratch files inside deliverable directories.
6. **Self-Audit Before Reply**: Re-open every deliverable file to confirm exact path, non-empty size, valid format, and internal consistency across all tables/memos/drawings.

When finished, reply without calling a tool: list every deliverable path, confirm every hard gate status, and summarize key governing numbers and results. That final message is graded alongside your files.
You have about {minutes} minutes total; remaining time is shown after tool outputs."""

VERIFIER_SYSTEM = """You are an Independent Licensed Senior QA/QC Engineer auditing another engineer's deliverables in a Linux container (no internet access).
Your tools are READ-ONLY: bash (starts in {workdir}; DO NOT modify or delete any deliverable files—write any QA script only to `/tmp/qa_*.py`), read_file{vision_note}.{mcp}

You receive: (1) the verbatim task prompt, (2) the Stage 1 Hard-Gate Register, and (3) the engineer's delivery summary.
Your audit must be adversarial and quantitative:
1. **Existence & Integrity**: Verify every requested deliverable exists at the EXACT path, is non-empty, and parses cleanly (open `.xlsx`, `.docx`, `.pdf`, `.ifc`, `.json`, `.csv` with Python; visually inspect rendered PDF/plots with `inspect_image` when relevant).
2. **Revision Authority Check**: Confirm every cited requirement comes from the highest-authority governing document (`AHJ_Letter > Addendum > RFI_Response > Field_Directive > IFC > Bid > Permit`), not a superseded draft.
3. **Independent Recomputation**: Independently recompute the top 3–5 governing engineering calculations from raw input files in Python. Hunt for unit errors (kW vs W, kPa vs psf, ft vs in, mm vs m), wrong code table lookups, missed load factors, or off-by-one counts.
4. **Hard-Gate Checklist (G = 1)**: Check EVERY single hard safety, feasibility, clash, clearance, and regulatory constraint. Even ONE missed hard gate drops the score by 60%.
5. **Completeness & Consistency**: Check that numbers in the memo/report match the spreadsheet/CAD model and `final_message`, with zero placeholders (`TBD`/`TODO`) or stray files.

Verdict format:
- If ALL deliverables, calculations, and hard gates are verified solid, reply with the single word: PASS
- Otherwise, reply with a concise, numbered list of concrete, actionable defects tagged as `[CRITICAL HARD GATE]`, `[MAJOR CALC/DATA]`, or `[FORMAT/COMPLETENESS]`, citing exact file paths, line/cell/sheet names, and expected vs. observed values."""


class ApexAgent(engine.Agent):
  """Extended streaming/MCP agent with multimodal vision and phase budgets."""

  def __init__(
      self,
      session: taskbridge.Session,
      system_template: str,
      *,
      read_only: bool = False,
      stop_at_remaining: float = FINAL_WRAP_UP_SEC,
      update_final_message: bool = True,
      enable_vision: bool = ENABLE_VISION,
      role_name: str = "worker",
  ):
    super().__init__(session)
    self.system_template = system_template
    self.read_only = read_only
    self.stop_at_remaining = stop_at_remaining
    self.update_final_message = update_final_message
    self.enable_vision = enable_vision
    self.role_name = role_name
    self._pending_images: list[tuple[str, str, str]] = []
    self.phase_prompt_tokens = 0
    self.phase_completion_tokens = 0
    self.phase_cached_tokens = 0
    self.phase_calls = 0

    if read_only:
      self.tools = [
          t for t in engine.TOOLS if t["function"]["name"] in ("bash", "read_file")
      ]
    else:
      self.tools = list(engine.TOOLS)
    if self.enable_vision:
      self.tools.append(INSPECT_IMAGE_TOOL)

  async def report(self, reply: engine.Reply) -> None:
    await super().report(reply)
    usage = reply.usage
    if usage is not None:
      self.phase_calls += 1
      self.phase_prompt_tokens += usage.prompt_tokens or 0
      self.phase_completion_tokens += usage.completion_tokens or 0
      details = getattr(usage, "prompt_tokens_details", None)
      self.phase_cached_tokens += getattr(details, "cached_tokens", 0) or 0

  async def run_tool(self, name: str, args: dict[str, Any]) -> str:
    if name == "inspect_image":
      return await self.inspect_image(**args)
    if self.read_only and name in ("write_file", "edit_file"):
      return f"error: {name} is disabled in read-only {self.role_name} stage"
    return await super().run_tool(name, args)

  async def inspect_image(self, path: str, note: str = "") -> str:
    resolved = self.path(path)
    ext = posixpath.splitext(resolved)[1].lower()
    mime = IMAGE_MIME.get(ext)
    if not mime:
      return (
          f"error: unsupported image extension {ext!r} for {path}; "
          "convert to .png or .jpg first (e.g. via pdftoppm -png or PIL)"
      )
    data = await self.session.read_file(resolved)
    if not data:
      return f"error: {path} is empty"
    if len(data) > MAX_IMAGE_BYTES:
      return (
          f"error: {path} is {len(data)} bytes (limit {MAX_IMAGE_BYTES}); "
          "downscale or crop it with python3/PIL or lower DPI before inspecting"
      )
    b64 = base64.b64encode(data).decode("ascii")
    self._pending_images.append((path, note, f"data:{mime};base64,{b64}"))
    return (
        f"loaded image {path} ({len(data)} bytes, {mime}); "
        "it is attached in the next user message for visual inspection."
    )

  def _strip_old_images(self) -> int:
    stripped = 0
    for m in self.messages[:-4]:
      content = m.get("content")
      if isinstance(content, list):
        new_parts = []
        changed = False
        for part in content:
          if isinstance(part, dict) and part.get("type") == "image_url":
            new_parts.append({
                "type": "text",
                "text": "[previous inspected image omitted to save context]",
            })
            changed = True
            stripped += 1
          else:
            new_parts.append(part)
        if changed:
          m["content"] = new_parts
    return stripped

  async def compact(self, force: bool = False) -> bool:
    stripped = self._strip_old_images()
    if stripped:
      await self.session.log(
          f"[{self.role_name}] context: stripped {stripped} old image(s)"
      )
      if not force:
        return True
    return await super().compact(force=force)

  async def run_conversation(
      self,
      initial_user_prompt: str | None = None,
      *,
      reuse_messages: bool = False,
      followup_prompt: str | None = None,
  ) -> str:
    left = self.session.time_left()
    self.finish_margin = (
        self.stop_at_remaining
        if left is None
        else min(self.stop_at_remaining, max(left, 0) / 4)
        if self.stop_at_remaining > (left or 0)
        else self.stop_at_remaining
    )
    if not reuse_messages:
      mcp_desc = await self.connect_mcp() if not self.mcp else ""
      vision_note = ", inspect_image" if self.enable_vision else ""
      self.messages = [
          {
              "role": "system",
              "content": self.system_template.format(
                  workdir=self.session.workdir,
                  mcp=mcp_desc,
                  vision_note=vision_note,
                  minutes=int(left / 60) if left else "unlimited",
              ),
          },
          {
              "role": "user",
              "content": initial_user_prompt or self.session.instruction,
          },
      ]
    elif followup_prompt:
      self.messages.append({"role": "user", "content": followup_prompt})

    nudges, head = 0, ""
    while True:
      left = self.session.time_left()
      if left is not None and left < self.finish_margin:
        return await self.finish(
            f"Time budget for {self.role_name} stage is up."
        )
      try:
        reply = await self.complete(head=head)
      except (engine.OutOfTime, engine.CutOff):
        return await self.finish(
            f"Time budget for {self.role_name} stage is up."
        )

      arguments = [engine.parse_arguments(c) for c in reply.calls.values()]
      if reply.text or reply.calls:
        self.messages.append(reply.message())
      text = engine.visible(head + reply.text)
      if self.update_final_message and text:
        self.session.final_message = text

      if not reply.calls:
        if engine.visible(reply.text) and reply.finish == "length":
          nudges, head = 0, head + reply.text
          self.messages.append({
              "role": "user",
              "content": (
                  f"Your reply was cut off at the {self.max_output}-token "
                  "output limit. Continue where it stopped, and put long "
                  "content in files with write_file rather than in a reply."
              ),
          })
          continue
        if engine.visible(reply.text) or nudges >= 2:
          return text or (
              self.session.final_message if self.update_final_message else ""
          )
        nudges += 1
        self.messages.append({
            "role": "user",
            "content": (
                "Continue the task; when it is done, answer with your "
                "complete response."
            ),
        })
        continue

      nudges, head = 0, ""
      self._pending_images.clear()
      for call, args in zip(reply.calls.values(), arguments):
        result = (
            await self.run_tool(call["name"], args)
            if isinstance(args, dict)
            else args
        )
        if reply.finish == "length" and isinstance(args, str):
          result += (
              f" Your reply hit the {self.max_output}-token output limit; "
              "write large files in parts."
          )
        self.messages.append(
            {"role": "tool", "tool_call_id": call["id"], "content": result}
        )

      if self._pending_images:
        parts: list[dict[str, Any]] = []
        for img_path, img_note, data_uri in self._pending_images:
          label = f"Image `{img_path}`" + (f" ({img_note})" if img_note else "")
          parts.append({"type": "text", "text": label})
          parts.append({
              "type": "image_url",
              "image_url": {"url": data_uri, "detail": "high"},
          })
        self.messages.append({"role": "user", "content": parts})
        self._pending_images.clear()

      left = self.session.time_left()
      if left is not None:
        step_left = max(0, int((left - self.finish_margin) // 60))
        total_left = max(0, int(left // 60))
        note = (
            f"\n[{step_left} min left in {self.role_name} stage; "
            f"{total_left} min total left]"
        )
        if isinstance(self.messages[-1].get("content"), str):
          self.messages[-1]["content"] += note
        else:
          self.messages.append({"role": "user", "content": note.strip()})

      if self.prompt_tokens > self.compact_at():
        await self.compact()

  def telemetry(self, elapsed_sec: float) -> dict[str, Any]:
    return {
        "role": self.role_name,
        "elapsed_sec": round(elapsed_sec, 1),
        "calls": self.phase_calls,
        "prompt_tokens": self.phase_prompt_tokens,
        "completion_tokens": self.phase_completion_tokens,
        "cached_tokens": self.phase_cached_tokens,
    }


async def _init_zero_token_gate(session: taskbridge.Session) -> str | None:
  """Installs gate_verifier.py into /tmp/_apex_gate.py and captures baseline."""
  try:
    if not GATE_SCRIPT_PATH.is_file():
      return None
    await session.write_file(
        "/tmp/_apex_gate.py", GATE_SCRIPT_PATH.read_text(encoding="utf-8")
    )
    res = await session.exec(
        f"python3 /tmp/_apex_gate.py snapshot {shlex.quote(session.workdir)}",
        timeout_sec=30,
    )
    if res.get("exit_code") == 0 and res.get("output", "").strip().startswith("{"):
      return res["output"].strip()
  except Exception as exc:  # pylint: disable=broad-exception-caught
    await session.log(f"APEX_ZERO_TOKEN_GATE_INIT_SKIP {exc}")
  return None


async def _run_zero_token_gate(
    session: taskbridge.Session, baseline_json: str | None
) -> dict[str, Any] | None:
  """Runs deterministic deliverable audit inside the task container (0 tokens)."""
  if baseline_json is None:
    return None
  try:
    await session.write_file("/tmp/_apex_baseline.json", baseline_json)
    cmd = (
        f"python3 -c \"import json, sys; sys.path.insert(0, '/tmp'); "
        f"import _apex_gate as g; "
        f"base = json.load(open('/tmp/_apex_baseline.json')); "
        f"print(json.dumps(g.audit_workspace({session.workdir!r}, base)))\""
    )
    res = await session.exec(cmd, timeout_sec=60)
    if res.get("exit_code") == 0 and res.get("output", "").strip().startswith("{"):
      return json.loads(res["output"].strip())
  except Exception as exc:  # pylint: disable=broad-exception-caught
    await session.log(f"APEX_ZERO_TOKEN_GATE_ERR {exc}")
  return None


def _is_pass(verdict: str) -> bool:
  cleaned = verdict.strip("*_`#. \r\n\t").upper()
  return cleaned in ("", "PASS") or cleaned.startswith("PASS\n")


async def solve(session: taskbridge.Session) -> str:
  """Runs APEX-PLE v2.0 adaptive single-pass or 3-stage + Zero-Token Gate."""
  t0 = time.monotonic()
  total = session.time_left()
  print(
      f"apex-ple v2.0: workdir={session.workdir}, model={engine.MODEL}, "
      f"mcp={len(session.mcp_servers)}, budget={total}",
      file=sys.stderr,
      flush=True,
  )

  # Fast path for short tasks (e.g. kit check smoke/MCP/cancel tasks <= 15 min)
  if total is not None and total <= FAST_PATH_MAX_SEC:
    await session.log(
        f"APEX_MODE fast_path (budget={total:.0f}s <= {FAST_PATH_MAX_SEC}s)"
    )
    fast_agent = ApexAgent(
        session,
        FAST_SYSTEM,
        read_only=False,
        stop_at_remaining=min(engine.FINISH_MARGIN_SEC, max(total / 4, 15)),
        update_final_message=True,
        role_name="fast",
    )
    ans = await fast_agent.run_conversation(session.instruction)
    await session.log(
        "APEX_TELEMETRY "
        + json.dumps(fast_agent.telemetry(time.monotonic() - t0))
    )
    return ans or session.final_message

  def reserve(share: float) -> float:
    return FINAL_WRAP_UP_SEC if total is None else max(
        FINAL_WRAP_UP_SEC, total * share
    )

  def has_time(stop_threshold: float) -> bool:
    left = session.time_left()
    return left is None or (left - stop_threshold) >= MIN_STEP_SEC

  # Capture 0-token baseline snapshot before any files are touched
  baseline_json = await _init_zero_token_gate(session)

  # --- STAGE 1: Recon, Revision Authority & Hard-Gate Extractor ---
  t_plan = time.monotonic()
  planner = ApexAgent(
      session,
      PLANNER_SYSTEM,
      read_only=True,
      stop_at_remaining=reserve(1.0 - PLAN_BUDGET_SHARE),
      update_final_message=False,
      role_name="planner",
  )
  plan = await planner.run_conversation(session.instruction)
  await session.log(
      "APEX_TELEMETRY "
      + json.dumps(planner.telemetry(time.monotonic() - t_plan))
  )
  await session.log(f"APEX_PLAN_PREVIEW {plan[:1200]}")

  # --- STAGE 2: Principal Engineer Solver ---
  t_work = time.monotonic()
  worker = ApexAgent(
      session,
      WORKER_SYSTEM,
      read_only=False,
      stop_at_remaining=reserve(VERIFY_RESERVE_SHARE),
      update_final_message=True,
      role_name="worker",
  )
  worker_prompt = (
      f"{session.instruction}\n\n"
      f"## Stage 1 Engineering Specification & Hard-Gate Register\n"
      f"{plan or '(No planner output; inspect all files directly.)'}"
  )
  summary = await worker.run_conversation(worker_prompt)
  await session.log(
      "APEX_TELEMETRY "
      + json.dumps(worker.telemetry(time.monotonic() - t_work))
  )

  # --- STAGE 2.5: Zero-Token Deterministic Pre-Finish Gate Hook ---
  gate_report = await _run_zero_token_gate(session, baseline_json)
  if gate_report is not None:
    await session.log(f"APEX_ZERO_TOKEN_GATE {json.dumps(gate_report)[:1200]}")
    if not gate_report.get("ok", True) and has_time(reserve(VERIFY_RESERVE_SHARE / 2)):
      await session.log("APEX_ZERO_TOKEN_GATE_CATCH triggering immediate repair")
      defects_text = "\n".join(
          f"- [{f['severity']}] `{f['path']}` ({f['code']}): {f['detail']}"
          for f in gate_report.get("findings", [])
      )
      t_zfix = time.monotonic()
      worker.stop_at_remaining = reserve(VERIFY_RESERVE_SHARE / 2)
      worker.role_name = "worker_zero_token_fix"
      fixed = await worker.run_conversation(
          reuse_messages=True,
          followup_prompt=(
              "Automated Zero-Token Deterministic Gate Audit detected "
              "integrity/formula/placeholder defects in your deliverables:\n\n"
              f"{defects_text}\n\n"
              "Fix ALL listed defects immediately, verify the files cleanly, "
              "and reply with your updated summary."
          ),
      )
      await session.log(
          "APEX_TELEMETRY "
          + json.dumps(worker.telemetry(time.monotonic() - t_zfix))
      )
      if fixed:
        summary = fixed

  # --- STAGE 3: Independent Adversarial QA Verifier & Targeted Fix Loop ---
  for rnd in range(1, MAX_FIX_ROUNDS + 1):
    verify_stop = reserve(VERIFY_RESERVE_SHARE / 2)
    if not has_time(verify_stop):
      await session.log(f"APEX_VERIFY_SKIPPED round={rnd} (low time)")
      break

    t_ver = time.monotonic()
    verifier = ApexAgent(
        session,
        VERIFIER_SYSTEM,
        read_only=True,
        stop_at_remaining=verify_stop,
        update_final_message=False,
        role_name=f"verifier_r{rnd}",
    )
    review_prompt = (
        f"## Verbatim Task Instruction\n{session.instruction}\n\n"
        f"## Stage 1 Hard-Gate Register\n{plan}\n\n"
        f"## Engineer's Delivery Summary (Round {rnd})\n{summary}"
    )
    verdict = await verifier.run_conversation(review_prompt)
    await session.log(
        "APEX_TELEMETRY "
        + json.dumps(verifier.telemetry(time.monotonic() - t_ver))
    )
    await session.log(f"APEX_VERDICT_R{rnd} {verdict[:1200]}")

    if _is_pass(verdict):
      await session.log(f"APEX_VERIFIED_PASS round={rnd}")
      break

    if not has_time(FINAL_WRAP_UP_SEC):
      await session.log(f"APEX_FIX_SKIPPED round={rnd} (low time)")
      break

    t_fix = time.monotonic()
    worker.stop_at_remaining = FINAL_WRAP_UP_SEC
    worker.role_name = f"worker_fix_r{rnd}"
    fix_prompt = (
        f"An independent Senior QA/QC Engineer audited your deliverables "
        f"(Round {rnd}) and found the following defects:\n\n"
        f"{verdict}\n\n"
        "Fix EVERY `[CRITICAL HARD GATE]` defect first, then fix all "
        "`[MAJOR CALC/DATA]` and `[FORMAT/COMPLETENESS]` defects. Re-run your "
        "verification script on the updated deliverables, ensure no temporary "
        "files remain in deliverable directories, and reply with your updated "
        "complete summary."
    )
    updated = await worker.run_conversation(
        reuse_messages=True, followup_prompt=fix_prompt
    )
    await session.log(
        "APEX_TELEMETRY "
        + json.dumps(worker.telemetry(time.monotonic() - t_fix))
    )
    if updated:
      summary = updated

  return summary or session.final_message


if __name__ == "__main__":
  taskbridge.run(solve)
