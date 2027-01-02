# APEX-HERMES v12.0 — Metadata-Indexed, Solver-Augmented & Pareto-Optimized Harness for PLE

**APEX-HERMES v12.0** is an autonomous engineering agent harness built on pinned [`hermes-agent v0.22.2`](https://github.com/NousResearch/hermes-agent) and Harbor (`taskbridge.py`) for **Google — Agent Harness on Physical-Engineering's Last Exam (PLE)**.

- **Target Stage 2 Model:** `google-cloud/gemini-4-neon` (`REASONING_EFFORT: "high"`, `MAX_OUTPUT_TOKENS: "65536"`, `APEX_ENABLE_REDTEAM: "1"`)
- **Stage 1 Technical Report:** [`WRITEUP.md`](WRITEUP.md)
- **Workspace Rules:** [`AGENTS.md`](AGENTS.md)

---

## Why `Gemini 4 Neon + hermes`
Live public `ple-bench.com` data (25 Dec 2026) shows **`Gemini 4 Neon + hermes` ranks #1 in score among all 11 Google-sponsored PLE models** (`0.525` hidden test / `0.599` dev), ahead of `Claude Opus 5.5` (`0.486`). However, vanilla `hermes` costs **`$18.13`/task** vs. **`$10.71`/task** for `Neon + claude-code` (`0.519`). **APEX-HERMES v12.0** keeps `hermes`'s accuracy while cutting wasted turns, stdout bloat, and failed edits to dominate the Stage 2 Pareto frontier.

## Key Upgrades in v12.0
1. **Task-Container Reality Fix & Stdlib Helpers (`submission.yaml`, `serve.py`, `eng_toolbox.py`)**: Fixes 22 `exit_code=127` `/opt/harness/venv/bin/python` / missing-library errors found in the 29-task trajectory audit; removes ~240 MiB unreachable venv bloat; adds live `TASK_ENV` probe, copies `aisc-shapes.csv` to `/tmp/aisc-shapes.csv` for Structural tasks, and adds stdlib `convert_unit`, `polygon_area_2d`, `point_in_polygon_2d`, `aabb_overlap_mm`, and `steel_aisc_query`.
2. **Word-Boundary Discipline Micro-Skill Router (`gate_verifier.py`)**: Fixes CI `51824890048` misclassification (`roof-deck-design` -> `MEP_ROUTING`), adds `MECHANICAL_THERMAL`, and adds IFC4 `RelatedObjects` tuple-safety rules.
3. **Gemini 4 Neon 65K Cap & Safe Recovery (`submission.yaml`, `serve.py`)**: `MAX_OUTPUT_TOKENS: "65536"`, `rep_recover`, `empty_recover`, and `hard_quota_hit` short-circuit (stops wasted `main_fix1`/`main_fix2` calls on dead daily quota).
4. **Zero-Token SQLite Metadata Index (`gate_verifier.py metadb`)**: Pre-indexes files, authority tiers, `.xlsx`/`.csv` headers, `.dxf` layers, `.ifc` entity counts, headings, and `.py` symbols (`arXiv:2611.12122v1`).
5. **Cross-Output Dedup + 12 KB Firewall (`task_env/__init__.py`)**: Collapses repeated long boilerplate lines across turns while protecting direct file reads (`cat`/`sed -n`/`nl`/`head`/`tail`).
6. **Static Prefix Freeze, 300k/1M Compaction & L3 Task-First Review (`serve.py`)**: Tool Call Batching (`arXiv:2612.13801v1`), `compression.threshold_tokens=300000` (`hermes-agent#136350`), abs-path checkpoints, LibreOffice Excel auto-heal, `.py` AST syntax checks, and Task-First PE audit (`arXiv:2610.34577v1`).

## Commands
```bash
python3 apex.py check    # Compile, full v12.0 test suite (+ snap_py/gate_py/env_probe runtime), secret scan
python3 apex.py diag     # 29-task diagnostic table (scores + failure flags)
python3 apex.py status   # Coverage & CI summary
```

## Compliance & Transparency
- Zero API keys/tokens in repo; zero access to hidden graders or reference solutions.
- `artifacts/` holds **29/29** directories (**25/29** in `artifacts/manifest.json`, mean **`0.1883`**, peak **`0.8462`**, 29-task mean **`0.1623`** > `0.138`), exported on free `nvidia/nemotron-3.5-super-vl-120b-a12b`. `submission.yaml` targets `google-cloud/gemini-4-neon` for Stage 2.
