#!/usr/bin/env python3
"""APEX Unified CLI — Fuses Hermes, Agy, Jules, Claude Code, and Codex.

Single low-cost orchestrator for REDA-android/apex-ple:
  python3 apex.py status                 # 29-task coverage, discipline scores & CI runs
  python3 apex.py check                  # Pre-flight rules, unit self-tests & secret scan
  python3 apex.py doctor                 # Detect installed CLIs & free-tier API providers
  python3 apex.py audit <path>           # Run zero-token gate_verifier + revgraph locally
  python3 apex.py agent "<prompt>"       # Route a task to Hermes / Agy / Claude / Codex
  python3 apex.py run                    # Dispatch missing dev tasks to Jules GitHub Actions
  python3 apex.py submit                 # Print ready-to-paste Kaggle Stage 1 card + SHA
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from typing import Any

REPO_DIR = pathlib.Path(__file__).resolve().parent
DEFAULT_GH_REPO = "REDA-android/apex-ple"
WORKFLOW_FILE = "run_ple.yml"

DISCIPLINE_TASKS: dict[str, list[str]] = {
    "Structural": [
        "roof-deck-design",
        "wind-diaphragm-shear",
        "seismic-diaphragm-shear",
        "eor-review-corrections",
    ],
    "Mechanical": [
        "data-hall-mep-routing",
        "data-hall-mep-routing-offset",
        "heat-rejection-life-cycle-cost",
        "cooling-water-flush-plan",
        "fire-test-validation-memo",
        "fire-solve-convergence",
        "les-mesh-resolution",
    ],
    "Electrical": [
        "lv-cable-sizing",
        "mv-conveyance-study",
        "data-hall-device-takeoff",
        "division-26-specifications",
        "solar-supplemental-review",
        "solar-witness-test-package",
        "pre-application-capacity-response",
        "permission-to-operate-memo",
        "backfeed-energization-reply",
    ],
    "Civil": [
        "data-center-site-model",
        "frame-extension-method",
        "foundation-strategy",
        "landscape-sheet-revision",
        "engineers-estimate-check",
        "footing-settlement-verification",
        "fill-compaction-acceptance",
        "shoring-design-verification",
        "emergency-spillway-check",
    ],
}

DEV_TASKS_29 = [t for tasks in DISCIPLINE_TASKS.values() for t in tasks]

CLI_ENGINES: dict[str, dict[str, Any]] = {
    "hermes": {
        "bin": "hermes",
        "role": "Execution & PLE container harness (NousResearch)",
        "build_cmd": lambda prompt: ["hermes", "chat", "--query", prompt],
    },
    "agy": {
        "bin": "agy",
        "role": "Planning, memory & Antigravity CLI",
        "build_cmd": lambda prompt: ["agy", "chat", prompt],
    },
    "claude": {
        "bin": "claude",
        "role": "Claude Code CLI (Anthropic)",
        "build_cmd": lambda prompt: ["claude", "-p", prompt],
    },
    "codex": {
        "bin": "codex",
        "role": "Codex CLI (OpenAI)",
        "build_cmd": lambda prompt: ["codex", "exec", prompt],
    },
    "gemini": {
        "bin": "gemini",
        "role": "Gemini CLI (google-gemini/gemini-cli)",
        "build_cmd": lambda prompt: ["gemini", "-p", prompt],
    },
    "qwen": {
        "bin": "qwen",
        "role": "Qwen Code CLI (QwenLM/qwen-code)",
        "build_cmd": lambda prompt: ["qwen", "-p", prompt],
    },
    "goose": {
        "bin": "goose",
        "role": "Goose MCP Agent (aaif-goose/goose)",
        "build_cmd": lambda prompt: ["goose", "run", "-t", prompt],
    },
}

FREE_PROVIDERS: list[tuple[str, str, str]] = [
    ("NVIDIA_API_KEY", "NVIDIA NIM", "40 RPM, no daily cap (nvidia/nemotron-3.5-super-vl-120b-a12b)"),
    ("GEMINI_API_KEY", "Google AI Studio", "Free tier (gemini-4-hydrogen / gemma-4-31b)"),
    ("GROQ_API_KEY", "Groq", "30 RPM free, OpenAI-compatible"),
    ("OPENROUTER_API_KEY", "OpenRouter", "50 RPD free (:free models)"),
]


def _run(cmd: list[str], *, check: bool = False) -> subprocess.CompletedProcess[str]:
  return subprocess.run(cmd, cwd=REPO_DIR, text=True, capture_output=True, check=check)


def _load_manifest() -> dict[str, Any]:
  mf = REPO_DIR / "artifacts" / "manifest.json"
  if not mf.is_file():
    return {}
  try:
    return json.loads(mf.read_text(encoding="utf-8"))
  except Exception:
    return {}


def _completed_tasks(manifest: dict[str, Any]) -> set[str]:
  done: set[str] = set()
  for tid, info in manifest.get("tasks", {}).items():
    files = info.get("files") or {}
    reward = float(info.get("reward", 0.0) or 0.0)
    if files or reward > 0:
      done.add(tid)
  return done


def _head_sha() -> str:
  r = _run(["git", "rev-parse", "HEAD"])
  return r.stdout.strip() if r.returncode == 0 else "unknown"


def _gh_repo() -> str:
  r = _run(["git", "remote", "get-url", "origin"])
  m = re.search(r"github\.com[:/]([^/]+/[^/.]+)", r.stdout.strip())
  return m.group(1) if m else DEFAULT_GH_REPO


def cmd_status(_args: argparse.Namespace) -> int:
  manifest = _load_manifest()
  done = _completed_tasks(manifest)
  missing = [t for t in DEV_TASKS_29 if t not in done]
  tasks_map = manifest.get("tasks", {})
  scores = [float((tasks_map.get(t) or {}).get("reward", 0.0) or 0.0) for t in DEV_TASKS_29]
  mean_29 = sum(scores) / len(DEV_TASKS_29)

  print(f"APEX-HERMES v12.0 Unified CLI | Repo: {_gh_repo()} | HEAD: {_head_sha()}")
  print(f"Artifacts Coverage: {len(done)}/{len(DEV_TASKS_29)} tasks | 29-Task Mean: {mean_29:.4f}")
  for disc, tlist in DISCIPLINE_TASKS.items():
    d_done = sum(1 for t in tlist if t in done)
    d_mean = sum(float((tasks_map.get(t) or {}).get("reward", 0.0) or 0.0) for t in tlist) / len(tlist)
    print(f"  - {disc:10s}: {d_done}/{len(tlist)} exported | mean={d_mean:.4f}")

  if missing:
    print(f"Next missing tasks ({len(missing)}): {', '.join(missing[:6])}" + (" ..." if len(missing) > 6 else ""))
  else:
    print("All 29 dev tasks are covered in artifacts/manifest.json!")

  runs = _run([
      "gh", "run", "list", "-R", _gh_repo(), "--limit", "5",
      "--json", "databaseId,status,conclusion,createdAt,url",
  ])
  if runs.returncode == 0 and runs.stdout.strip():
    print("\nRecent GitHub Actions (Jules cloud worker):")
    for row in json.loads(runs.stdout):
      state = row.get("conclusion") or row.get("status")
      print(f"  - {row['databaseId']} | {state:11s} | {row['createdAt']} | {row['url']}")
  return 0


def _run_unit_self_tests() -> tuple[bool, str]:
  sys.path.insert(0, str(REPO_DIR))
  import gate_verifier as gv
  import opt_helper as oh

  with tempfile.TemporaryDirectory() as td:
    root = pathlib.Path(td)
    (root / "01_Preliminary_Plan.pdf").write_bytes(b"%PDF-1.4\n%%EOF")
    (root / "02_AHJ_Letter_Rev2.pdf").write_bytes(b"%PDF-1.4\n%%EOF")
    gv.build_revision_graph(root, root / "ssot.md")
    if "AHJ_Letter" not in (root / "ssot.md").read_text(encoding="utf-8"):
      return False, "revgraph failed to rank AHJ_Letter"

    tpl_dir = root / "templates"
    tpl_dir.mkdir()
    with zipfile.ZipFile(tpl_dir / "Design_Schedule_TEMPLATE.xlsx", "w") as zf:
      zf.writestr("[Content_Types].xml", "<Types/>")
      zf.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Summary"/><sheet name="Zones"/></sheets></workbook>')
      zf.writestr("xl/worksheets/sheet1.xml", '<worksheet><sheetData><row r="1"><c r="A1"><v>1</v></c></row></sheetData></worksheet>')

    base = gv.snapshot_mtimes(root)
    with zipfile.ZipFile(root / "Design_Schedule.xlsx", "w") as zf:
      zf.writestr("[Content_Types].xml", "<Types/>")
      zf.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Summary"/></sheets></workbook>')
      zf.writestr("xl/worksheets/sheet1.xml", '<worksheet><sheetData><row r="1"><c r="A1"><f>SUM(B1:B5)</f></c><c r="A2"><v>NaN</v></c></row></sheetData></worksheet>')
    with zipfile.ZipFile(root / "submission.zip", "w") as zf:
      zf.writestr("notes.txt", "Design value: TBD")

    res = gv.audit_workspace(root, base, require_deliverables=True)
    codes = {f["code"] for f in res["findings"]}
    expected = {"XLSX_UNCACHED_FORMULA", "XLSX_NAN_INF", "XLSX_TEMPLATE_SHEET_MISMATCH", "PLACEHOLDER_LEAK"}
    if not expected.issubset(codes) or res["ok"]:
      return False, f"gate_verifier missed findings: got {sorted(codes)}"

    opt = oh.grid_search({"x": [1, 2, 3]}, lambda c: (c["x"] >= 2, float(c["x"]), "ok"), log_path=root / "exp.md")
    if not opt["best"] or opt["best"]["params"]["x"] != 2:
      return False, f"opt_helper failed grid_search: {opt}"

    ds = gv.deep_scan(root, root / "map.md")
    if "XLSX=2" not in ds or "Zones" not in (root / "map.md").read_text(encoding="utf-8"):
      return False, f"deep_scan failed: {ds}"

    import eng_toolbox as et
    cov = et.check_rect_coverage((0, 0, 10, 10), [(0, 0, 5, 10), (5, 0, 10, 10)])
    if not cov["ok"]:
      return False, f"eng_toolbox check_rect_coverage failed: {cov}"
    cl = et.check_3d_clearance([("pipe", 0, 0, 0, 1, 1, 1)], [("beam", 2, 0, 0, 3, 1, 1)], min_clearance=0.5)
    if not cl["ok"]:
      return False, f"eng_toolbox check_3d_clearance failed: {cl}"
    vd = et.voltage_drop_3ph(100, 100, 0.2, 0.1, 0.9, 480)
    dp = et.darcy_weisbach_dp(0.01, 0.1, 50)
    if vd["vd_percent"] <= 0 or dp["dp_pa"] <= 0:
      return False, "eng_toolbox physics check failed"

    rt = et.route_mep_3d_grid([(1.5, -1.0, -1.0, 2.5, 1.0, 1.0)], (0.0, 0.0, 0.0), (4.0, 0.0, 0.0), clearance=0.1, step=0.5)
    if not rt["ok"] or rt["length"] <= 4.0:
      return False, f"route_mep_3d_grid failed: {rt}"
    cf = et.cut_fill_balance([10.0, 12.0, 14.0], cell_area=1.0)
    if abs(cf["pad_elevation"] - 12.0) > 1e-4:
      return False, f"cut_fill_balance failed: {cf}"
    req = gv.extract_deliverable_contract("Write /app/output/routing.ifc and summary.xlsx", root / "contract.md")
    if "/app/output/routing.ifc" not in req or "summary.xlsx" not in req:
      return False, f"extract_deliverable_contract failed: {req}"
    disc, skill_txt = gv.detect_discipline_skill("Design data hall MEP duct routing")
    if disc != "MEP_ROUTING" or "route_mep_3d_grid" not in skill_txt:
      return False, f"detect_discipline_skill failed: {disc}"
    h_res = oh.halton_optimize(
        {"x": (0.0, 10.0)},
        lambda p: (p["x"] >= 3.0, (p["x"] - 3.0) / 10.0, p["x"] * 2.0, "ok"),
        n_samples=200,
        safety_margin=0.01,
        log_path=root / "halton.md",
    )
    if not h_res["best"] or h_res["best"]["params"]["x"] < 3.09:
      return False, f"halton_optimize failed: {h_res}"

    # v10.0 tests: abs-path checkpoint, required output contract, deep_scan CSV headers,
    # conservation balance, MC sensitivity, FunSearch priority evolution, stdout firewall
    abs_f = root / "abs_out" / "result.txt"
    abs_f.parent.mkdir(parents=True, exist_ok=True)
    abs_f.write_text("clean-v1", encoding="utf-8")
    ckpt_d = root / "ckpt"
    if gv.save_checkpoint(root, [str(abs_f)], ckpt_d) != 1:
      return False, "save_checkpoint failed for absolute path"
    abs_f.write_text("corrupted-v2", encoding="utf-8")
    if gv.restore_checkpoint(root, ckpt_d) != 1 or abs_f.read_text(encoding="utf-8") != "clean-v1":
      return False, "restore_checkpoint failed for absolute path"

    (root / "loads.csv").write_text("panel,load_kva,status\nM1,120,ACTIVE\n", encoding="utf-8")
    ds_csv = gv.deep_scan(root, root / "map2.md")
    if "CSV=1" not in ds_csv or "load_kva" not in (root / "map2.md").read_text(encoding="utf-8"):
      return False, f"deep_scan CSV header failed: {ds_csv}"

    req_out = gv.extract_required_outputs("Save deliverable to /app/output/final_design.xlsx and pack submission.zip")
    if not any("final_design.xlsx" in r for r in req_out) or "submission.zip" not in req_out:
      return False, f"extract_required_outputs failed: {req_out}"
    missing_f = gv.check_contract_deliverables(root, ["nonexistent_required.xlsx"], baseline_mtimes={})
    if not any(f.code == "MISSING_REQUIRED_DELIVERABLE" for f in missing_f):
      return False, f"check_contract_deliverables missed absent file: {missing_f}"

    cb = et.verify_conservation_balance(100.0, 96.0, losses=3.9, tol_frac=0.005)
    cb_bad = et.verify_conservation_balance(100.0, 80.0, losses=0.0, tol_frac=0.005)
    if not cb["ok"] or cb_bad["ok"]:
      return False, f"verify_conservation_balance failed: {cb} / {cb_bad}"

    mc = et.mc_sensitivity_check({"dc": 0.85}, lambda p: p["dc"] <= 0.99, rel_jitter=0.02, n_trials=50)
    if not mc["ok"]:
      return False, f"mc_sensitivity_check failed: {mc}"

    fs = oh.evolve_priority_fn(
        [(10, 1.0), (5, 2.0), (2, 4.0)],
        lambda order: (True, float(order[0][0]), "first-cost"),
        lambda item: [float(item[0]), item[1]],
        n_weights=12,
        log_path=root / "funsearch.md",
    )
    if not fs["best"] or fs["best"]["obj"] != 2.0:
      return False, f"evolve_priority_fn failed: {fs}"

    import ast
    te_src = (REPO_DIR / "task_env" / "__init__.py").read_text(encoding="utf-8")
    ns: dict[str, Any] = {}
    for node in ast.parse(te_src).body:
      if isinstance(node, ast.FunctionDef) and node.name == "_truncate_stdout":
        exec(compile(ast.Module([node], type_ignores=[]), "<truncate>", "exec"), ns)
    big_out = "\n".join(f"row-{i}-" + ("x" * 70) for i in range(260))
    cut_out = ns["_truncate_stdout"](big_out)
    if "APEX STDOUT FIREWALL" not in cut_out or len(cut_out) >= len(big_out):
      return False, "task_env stdout firewall test failed"

    # Verify serve.py imports cleanly and its embedded container scripts compile + run
    import ast as _ast
    s_src = (REPO_DIR / "serve.py").read_text(encoding="utf-8")
    s_mod: dict[str, Any] = {}
    for node in _ast.parse(s_src).body:
      if isinstance(node, _ast.FunctionDef) and node.name in ("_build_snap_py", "_build_gate_py", "_build_heal_py"):
        exec(compile(_ast.Module([node], type_ignores=[]), f"<serve.{node.name}>", "exec"), s_mod)
    if "import sys" not in s_src.splitlines()[:40]:
      return False, "serve.py is missing top-level `import sys`"
    snap_code = s_mod["_build_snap_py"](str(root))
    gate_code = s_mod["_build_gate_py"](str(root), require_deliverables=True, required_outputs=["missing_x.xlsx"])
    heal_code = s_mod["_build_heal_py"](str(root), ["a.xlsx"])
    for nm, code in (("snap_py", snap_code), ("gate_py", gate_code), ("heal_py", heal_code)):
      compile(code, f"<{nm}>", "exec")
    # Also execute snap_py + gate_py end-to-end using a real temp /tmp/_apex_gate.py symlink/copy
    fake_tmp = root / "tmp_exec"
    fake_tmp.mkdir()
    (fake_tmp / "_apex_gate.py").write_text((REPO_DIR / "gate_verifier.py").read_text(encoding="utf-8"), encoding="utf-8")
    snap_run = snap_code.replace("'/tmp'", repr(str(fake_tmp)))
    r_snap = _run([sys.executable, "-c", snap_run])
    if r_snap.returncode != 0 or not r_snap.stdout.strip().startswith("{"):
      return False, f"snap_py runtime failed: {r_snap.stderr or r_snap.stdout}"
    (fake_tmp / "_apex_baseline.json").write_text(r_snap.stdout.strip(), encoding="utf-8")
    gate_run = gate_code.replace("'/tmp'", repr(str(fake_tmp))).replace("'/tmp/_apex_baseline.json'", repr(str(fake_tmp / "_apex_baseline.json")))
    r_gate = _run([sys.executable, "-c", gate_run])
    if r_gate.returncode != 0 or "MISSING_REQUIRED_DELIVERABLE" not in r_gate.stdout:
      return False, f"gate_py runtime failed: rc={r_gate.returncode} err={r_gate.stderr} out={r_gate.stdout[:300]}"

    # v11.0 tests: Python deliverable syntax check, SQLite metadata index, cross-output dedup
    bad_py = root / "broken_solution.py"
    bad_py.write_text("def f(:\n  pass\n", encoding="utf-8")
    if not any(f.code == "PY_SYNTAX_ERROR" for f in gv.check_py_syntax(bad_py)):
      return False, "check_py_syntax missed SyntaxError"
    good_py = root / "clean_solution.py"
    good_py.write_text("def compute_area(w, h):\n  return w * h\n", encoding="utf-8")
    if gv.check_py_syntax(good_py):
      return False, "check_py_syntax flagged valid Python"

    db_path = root / "idx.sqlite"
    mdb = gv.build_metadata_db(root, db_path)
    if "METADB:" not in mdb or not db_path.is_file():
      return False, f"build_metadata_db failed: {mdb}"
    import sqlite3
    conn = sqlite3.connect(str(db_path))
    rows = conn.execute("SELECT kind, preview FROM entries WHERE preview LIKE '%compute_area%'").fetchall()
    conn.close()
    if not rows:
      return False, "build_metadata_db failed to index py_symbol compute_area"

    te_ns: dict[str, Any] = {"_SEEN_LINES": {}, "_SEEN_MAX": 4000}
    for node in ast.parse(te_src).body:
      if isinstance(node, ast.FunctionDef) and node.name == "_dedup_stdout":
        exec(compile(ast.Module([node], type_ignores=[]), "<dedup>", "exec"), te_ns)
    rep_lines = "\n".join(f"DUP-ROW-{i:02d}-" + ("A" * 64) for i in range(40))
    _ = te_ns["_dedup_stdout"](rep_lines)
    deduped = te_ns["_dedup_stdout"](rep_lines)
    if "APEX DEDUP" not in deduped or len(deduped) >= len(rep_lines):
      return False, "task_env _dedup_stdout failed to collapse repeated lines"

    # Regression tests for CI 51824890048 discipline routing false positives
    d_struct, _ = gv.detect_discipline_skill(
        "Review structural roof deck product sheet and composite diaphragm shear",
        "DEEP_SCAN: XLSX=6 CSV=1 DXF=5 IFC=1",
    )
    if d_struct != "STRUCTURAL":
      return False, f"detect_discipline_skill misrouted roof-deck-design as {d_struct}"
    d_mech, _ = gv.detect_discipline_skill(
        "Execute CFD LES mesh resolution verification for cooling tower fire test"
    )
    if d_mech != "MECHANICAL_THERMAL":
      return False, f"detect_discipline_skill misrouted CFD task as {d_mech}"
    d_mep, _ = gv.detect_discipline_skill(
        "Route chilled water pipe and HVAC duct in data hall avoiding beams"
    )
    if d_mep != "MEP_ROUTING":
      return False, f"detect_discipline_skill misrouted MEP task as {d_mep}"

    # v12.0 tests: stdlib unit converter, 2D polygon ops, 3D AABB overlap, AISC CSV query, env probe
    if abs(et.convert_unit(1.0, "ft", "mm") - 304.8) > 1e-6:
      return False, "convert_unit ft->mm failed"
    if abs(et.convert_unit(100.0, "C", "F") - 212.0) > 1e-6:
      return False, "convert_unit C->F failed"
    if abs(et.convert_unit(1.0, "psi", "kPa") - 6.894757293168) > 1e-4:
      return False, "convert_unit psi->kPa failed"
    sq = [(0.0, 0.0), (10.0, 0.0), (10.0, 5.0), (0.0, 5.0)]
    if abs(et.polygon_area_2d(sq) - 50.0) > 1e-6 or not et.point_in_polygon_2d((5.0, 2.0), sq) or et.point_in_polygon_2d((20.0, 2.0), sq):
      return False, "polygon_area_2d / point_in_polygon_2d failed"
    ov = et.aabb_overlap_mm((0, 0, 0, 100, 100, 100), (90, 0, 0, 200, 100, 100), tol=2.0)
    if not ov["clash"] or abs(ov["dx"] - 10.0) > 1e-6:
      return False, f"aabb_overlap_mm failed: {ov}"
    aisc_p = root / "aisc.csv"
    aisc_p.write_text("Type,AISC_Manual_Label,W,A,d,Ix,Sx,Zx,ry\nW,W16X31,31,9.13,15.9,375,47.2,54.0,1.17\nW,W14X22,22,6.49,13.7,199,29.0,33.2,1.04\n", encoding="utf-8")
    q_res = et.steel_aisc_query(str(aisc_p), family="W", min_zx=30.0)
    if not q_res or q_res[0]["label"] != "W14X22":
      return False, f"steel_aisc_query failed: {q_res}"
    env_mod: dict[str, Any] = {}
    for node in _ast.parse(s_src).body:
      if isinstance(node, _ast.FunctionDef) and node.name == "_build_env_probe_py":
        exec(compile(_ast.Module([node], type_ignores=[]), "<serve._build_env_probe_py>", "exec"), env_mod)
    probe_code = env_mod["_build_env_probe_py"]()
    compile(probe_code, "<env_probe>", "exec")
    r_env = _run([sys.executable, "-c", probe_code])
    if r_env.returncode != 0 or "TASK_ENV:" not in r_env.stdout:
      return False, f"_build_env_probe_py failed: {r_env.stderr or r_env.stdout}"
    # Verify _is_direct_read_cmd skips Hermes preamble lines
    te_src = (REPO_DIR / "task_env" / "__init__.py").read_text(encoding="utf-8")
    te_mod: dict[str, Any] = {}
    for node in _ast.parse(te_src).body:
      if isinstance(node, _ast.FunctionDef) and node.name == "_is_direct_read_cmd":
        exec(compile(_ast.Module([node], type_ignores=[]), "<task_env._is_direct_read_cmd>", "exec"), te_mod)
    _idr = te_mod["_is_direct_read_cmd"]
    wrapped_cat = "source /tmp/hermes-snap-abc.sh >/dev/null 2>&1 || true\nexport GIT_PAGER=\"cat\"\ncat foo.py"
    wrapped_py = "source /tmp/hermes-snap-abc.sh >/dev/null 2>&1 || true\nexport GIT_PAGER=\"cat\"\npython3 solve.py"
    if not _idr(wrapped_cat) or _idr(wrapped_py):
      return False, "_is_direct_read_cmd preamble check failed"

  return True, "v12.0 suite (revgraph+deep_scan+metadb+env_probe+contract+abs_ckpt+py_syntax+micro-skill-wb+convert_unit+poly2d+aabb+aisc+3D-A*+cut_fill+conservation+MC+halton+FunSearch+dedup+direct_read+firewall+serve-scripts)"


def cmd_check(_args: argparse.Namespace) -> int:
  ok = True
  for py in ("serve.py", "gate_verifier.py", "opt_helper.py", "eng_toolbox.py", "task_env/__init__.py", "apex.py"):
    p = REPO_DIR / py
    if p.is_file():
      r = _run([sys.executable, "-m", "py_compile", str(p)])
      if r.returncode != 0:
        print(f"[FAIL] py_compile {py}: {r.stderr.strip()}")
        ok = False
      else:
        print(f"[PASS] py_compile {py}")

  ut_ok, ut_msg = _run_unit_self_tests()
  if ut_ok:
    print(f"[PASS] unit self-tests ({ut_msg})")
  else:
    print(f"[FAIL] unit self-tests: {ut_msg}")
    ok = False

  sub = (REPO_DIR / "submission.yaml").read_text(encoding="utf-8")
  if "model_api: google-cloud/gemini-4-neon" in sub:
    print("[PASS] submission.yaml model_api = google-cloud/gemini-4-neon")
  else:
    print("[FAIL] submission.yaml must end on model_api: google-cloud/gemini-4-neon")
    ok = False

  if 'MAX_OUTPUT_TOKENS: "65536"' in sub:
    print('[PASS] submission.yaml MAX_OUTPUT_TOKENS = "65536"')
  else:
    print('[WARN] submission.yaml MAX_OUTPUT_TOKENS is not "65536" (Neon cap)')

  if 'APEX_ENABLE_REDTEAM: "1"' in sub:
    print('[PASS] submission.yaml APEX_ENABLE_REDTEAM = "1"')
  else:
    print('[WARN] submission.yaml APEX_ENABLE_REDTEAM is not "1"')

  secret_re = re.compile(r"(hf_[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_-]{20,}|AIza[A-Za-z0-9_-]{20,}|AQ\.[A-Za-z0-9_-]{20,})")
  leaked = []
  for f in REPO_DIR.rglob("*"):
    if not f.is_file() or ".git" in f.parts or f.suffix in (".png", ".jpg", ".zip"):
      continue
    if secret_re.search(f.read_text(encoding="utf-8", errors="ignore")):
      leaked.append(str(f.relative_to(REPO_DIR)))
  if leaked:
    print(f"[FAIL] Possible secret in files: {leaked}")
    ok = False
  else:
    print("[PASS] Zero API keys in repository")

  done = _completed_tasks(_load_manifest())
  if not done:
    print("[WARN] artifacts/ has 0 usable tasks (run `python3 apex.py run` to export dev tasks)")
  else:
    print(f"[PASS] artifacts/ has {len(done)}/29 usable tasks")

  return 0 if ok else 1


def cmd_doctor(_args: argparse.Namespace) -> int:
  print("=== APEX-HERMES v7.0 UNIFIED CLI DOCTOR ===")
  print("\n[1] Agent & Infrastructure CLIs:")
  for name, spec in CLI_ENGINES.items():
    path = shutil.which(spec["bin"])
    state = path if path else "not installed"
    print(f"  - {name:8s}: {state:30s} ({spec['role']})")
  for tool in ("gh", "uv", "docker", "rg", "rga", "duckdb", "qsv", "pdftotext", "pdftoppm", "libreoffice"):
    path = shutil.which(tool)
    print(f"  - {tool:11s}: {path if path else 'not installed'}")

  print("\n[2] Low-Cost / Free-Tier Provider Keys (values never printed):")
  for env_var, label, note in FREE_PROVIDERS:
    present = "CONFIGURED" if os.environ.get(env_var) else "missing"
    print(f"  - {label:18s} ({env_var:18s}): {present:10s} | {note}")
  return 0


def cmd_audit(args: argparse.Namespace) -> int:
  sys.path.insert(0, str(REPO_DIR))
  import gate_verifier as gv

  target = pathlib.Path(args.path).resolve()
  if not target.exists():
    print(f"[FAIL] Path not found: {target}")
    return 1

  ssot_out = pathlib.Path(args.ssot)
  rev_summary = gv.build_revision_graph(target, ssot_out)
  res = gv.audit_workspace(target, baseline_mtimes=None, require_deliverables=False)
  print("=== APEX-HERMES v7.0 LOCAL AUDIT ===")
  print(rev_summary)
  print(f"\nAudited files: {res['audited_count']} | Gate OK: {res['ok']}")
  for f in res.get("findings", []):
    print(f"  [{f['severity']}] {f['code']} -> {f['file']}: {f['detail']}")
  return 0 if res["ok"] else 1


def cmd_agent(args: argparse.Namespace) -> int:
  order = [args.engine] if args.engine != "auto" else ["hermes", "agy", "gemini", "claude", "codex", "qwen", "goose"]
  for eng in order:
    spec = CLI_ENGINES[eng]
    if shutil.which(spec["bin"]):
      cmd = spec["build_cmd"](args.prompt)
      print(f"Routing to [{eng}] ({spec['role']}): {' '.join(cmd[:2])} ...")
      if args.dry_run:
        print("DRY RUN:", cmd)
        return 0
      return subprocess.run(cmd, cwd=REPO_DIR).returncode
  print("[FAIL] None of the requested CLIs (hermes, agy, claude, codex) are installed locally.")
  print("Tip: Run `python3 apex.py run` to dispatch via Jules GitHub Actions without local install.")
  return 1


def cmd_run(args: argparse.Namespace) -> int:
  repo = _gh_repo()
  if args.tasks == "auto":
    done = _completed_tasks(_load_manifest())
    missing = [t for t in DEV_TASKS_29 if t not in done]
    if not missing:
      print("All 29 dev tasks are already in artifacts/manifest.json!")
      return 0
    selected = missing[: args.batch_size]
  else:
    selected = [t.strip() for t in args.tasks.split(",") if t.strip()]

  task_str = ",".join(selected)
  cmd = [
      "gh", "workflow", "run", WORKFLOW_FILE,
      "-R", repo, "--ref", "main",
      "-f", f"provider_mode={args.mode}",
      "-f", f"tasks={task_str}",
      "-f", f"attempts={args.attempts}",
      "-f", f"enable_redteam={args.redteam}",
  ]
  if args.mode == "gemini_official":
    cmd += ["-f", f"gemini_model={args.gemini_model}"]
  else:
    cmd += ["-f", f"nvidia_model={args.nvidia_model}"]

  print(f"Dispatching Jules CI ({args.mode}) on: {task_str}")
  r = _run(cmd)
  if r.returncode != 0:
    print(r.stderr.strip() or r.stdout.strip())
    return r.returncode
  print(r.stdout.strip())

  if args.watch:
    time.sleep(5)
    latest = _run(["gh", "run", "list", "-R", repo, "--limit", "1", "--json", "databaseId", "--jq", ".[0].databaseId"])
    run_id = latest.stdout.strip()
    if run_id:
      print(f"Watching run {run_id} ...")
      subprocess.run(["gh", "run", "watch", run_id, "-R", repo, "--interval", "30"], cwd=REPO_DIR)
      if args.mode == "gemini_official":
        _run(["git", "pull", "--rebase"])
        print(f"Synced repo. Current HEAD: {_head_sha()}")
  return 0


def cmd_diag(_args: argparse.Namespace) -> int:
  manifest = _load_manifest()
  tasks_map = manifest.get("tasks", {})
  arts = {p.name for p in (REPO_DIR / "artifacts").iterdir() if p.is_dir()} if (REPO_DIR / "artifacts").is_dir() else set()
  print(f"=== APEX-HERMES v12.0 — 29-TASK DIAGNOSTIC TABLE ===")
  for disc, tlist in DISCIPLINE_TASKS.items():
    print(f"\n[{disc}]")
    for t in tlist:
      info = tasks_map.get(t) or {}
      rew = info.get("reward")
      rstr = f"{float(rew):.4f}" if rew is not None else "  NONE"
      fm = REPO_DIR / "artifacts" / t / "final_message.md"
      flags: list[str] = []
      if t not in arts:
        flags.append("NO_DIR")
      if not info:
        flags.append("NO_MANIFEST")
      if fm.is_file():
        low = fm.read_text(encoding="utf-8", errors="replace").lower()
        if "repetition detected" in low:
          flags.append("REPETITION_LOOP")
        if "file-mutation verifier" in low and "failed" in low:
          flags.append("FILE_MUTATION_FAILED")
        if "rate-limited every one of" in low or "exceeded your current quota" in low:
          flags.append("HTTP_429")
      print(f"  {rstr} | {' '.join(flags) or 'OK':24s} | {t}")
  rec = [float(v.get("reward", 0) or 0) for v in tasks_map.values()]
  mean_29 = sum(float((tasks_map.get(t) or {}).get("reward", 0) or 0) for t in DEV_TASKS_29) / len(DEV_TASKS_29)
  print(f"\nDisk: {len(arts)}/29 | Manifest: {len(tasks_map)}/29 | Recorded Mean: {sum(rec)/max(1,len(rec)):.4f} | 29-Task Mean: {mean_29:.4f}")
  return 0


def cmd_submit(_args: argparse.Namespace) -> int:
  done = _completed_tasks(_load_manifest())
  print("=== KAGGLE STAGE 1 SUBMISSION CARD ===")
  print("Title:          APEX-HERMES v12.0: Metadata-Indexed, Solver-Augmented & Pareto-Optimized Agent for PLE")
  print("Subtitle:       Zero-token revision-authority graphs, deep XLSX/CSV/DXF/IFC pre-scans, 3D A*/Halton/MILP/FunSearch solvers, stdout firewall & Gate-Triggered Red-Team.")
  print(f"GitHub URL:     https://github.com/{_gh_repo()}")
  print(f"Commit SHA:     {_head_sha()}")
  print("Writeup Body:   WRITEUP.md")
  print("Gallery Images: figures/figure1_architecture.png, figures/figure2_pareto.png, figures/figure3_breakdown.png")
  print(f"Readiness:      {len(done)}/29 dev tasks in manifest.json (Stage 2 target: google-cloud/gemini-4-neon)")
  return 0


def main() -> int:
  ap = argparse.ArgumentParser(description="APEX Unified CLI (Hermes + Agy + Jules + Claude + Codex)")
  sub = ap.add_subparsers(dest="cmd", required=True)

  p_status = sub.add_parser("status", help="Show 29-task coverage, discipline scores, HEAD SHA & CI runs")
  p_status.set_defaults(func=cmd_status)

  p_diag = sub.add_parser("diag", help="Print full 29-task diagnostic table (scores, missing manifest, error flags)")
  p_diag.set_defaults(func=cmd_diag)

  p_check = sub.add_parser("check", help="Run syntax, unit self-tests, rules & secret checks")
  p_check.set_defaults(func=cmd_check)

  p_doc = sub.add_parser("doctor", help="Inspect installed CLIs & free-tier API provider readiness")
  p_doc.set_defaults(func=cmd_doctor)

  p_aud = sub.add_parser("audit", help="Run zero-token revgraph + gate_verifier on a local directory")
  p_aud.add_argument("path", nargs="?", default=".", help="Target workspace directory to audit")
  p_aud.add_argument("--ssot", default="/tmp/SINGLE_SOURCE_OF_TRUTH.md", help="Output path for revision graph")
  p_aud.set_defaults(func=cmd_audit)

  p_ag = sub.add_parser("agent", help="Route a prompt to Hermes, Agy, Claude Code, or Codex CLI")
  p_ag.add_argument("prompt", help="Task or question to send to the agent CLI")
  p_ag.add_argument("--engine", choices=["auto", "hermes", "agy", "claude", "codex", "gemini", "qwen", "goose"], default="auto")
  p_ag.add_argument("--dry-run", action="store_true", help="Print resolved command without executing")
  p_ag.set_defaults(func=cmd_agent)

  p_run = sub.add_parser("run", help="Dispatch missing dev tasks (or custom list) to Jules CI")
  p_run.add_argument("--mode", choices=["gemini_official", "nvidia_test"], default="gemini_official")
  p_run.add_argument("--tasks", default="auto", help="'auto' for next missing tasks, or comma-separated IDs")
  p_run.add_argument("--batch-size", type=int, default=1, help="Number of auto-selected tasks per run")
  p_run.add_argument("--attempts", type=int, default=1)
  p_run.add_argument("--redteam", choices=["0", "1"], default="0")
  p_run.add_argument("--gemini-model", default="gemini/gemini-helium")
  p_run.add_argument("--nvidia-model", default="openai-compatible/nvidia/nemotron-3.5-super-vl-120b-a12b")
  p_run.add_argument("--watch", action="store_true", help="Watch CI run and auto-pull artifacts when done")
  p_run.set_defaults(func=cmd_run)

  p_sub = sub.add_parser("submit", help="Print ready-to-paste Kaggle Writeup fields and Commit SHA")
  p_sub.set_defaults(func=cmd_submit)

  args = ap.parse_args()
  return args.func(args)


if __name__ == "__main__":
  raise SystemExit(main())
