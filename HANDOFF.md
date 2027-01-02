# HANDOFF — APEX-HERMES v12.0 (Kaggle PLE Competition)

**Last Updated:** 2026-12-25 (Morocco)  
**Target Stage 2 Model:** `google-cloud/gemini-4-neon` (`REASONING_EFFORT: "high"`, `MAX_OUTPUT_TOKENS: "65536"`, `APEX_ENABLE_REDTEAM: "1"`)  
**Deadline:** **January 5, 2027**

## Status Snapshot
- **v12.0 Task-Container Reality Fix:** 29-task trajectory audit uncovered 22 `exit_code=127` `/opt/harness/venv/bin/python` / missing-lib errors + 346 Python tracebacks. Removed ~240 MiB unreachable venv bloat from `submission.yaml`, added `_build_env_probe_py()` (`TASK_ENV`), stdlib helpers (`convert_unit`, `polygon_area_2d`, `point_in_polygon_2d`, `aabb_overlap_mm`, `steel_aisc_query`), `/tmp/aisc-shapes.csv` copy for Structural tasks, and IFC4 `RelatedObjects` tuple rule.
- **v10.0 CI Proof (`51800484502`):** `success` (`APEX_MICRO_SKILL`, `APEX_GATE_PASS files=4`, `APEX_CKPT_SAVED files=4`, `REPETITION_LOOP` -> `OK`, `kit check` + `kit artifacts` PASS). Telemetry: `758` reqs, `55.87M` in (`97.86%` cached), `405k` out (`$17.88` est. at Neon pricing `$3/$0.15/$15`).
- **v11.0/v11.1 Upgrades (research-backed):**
  - `submission.yaml`: `MAX_OUTPUT_TOKENS: "65536"` (official Gemini 4 Neon cap).
  - `gate_verifier.py`: `build_metadata_db` (`WORKSPACE_INDEX.sqlite`, `arXiv:2611.12122v1`) + `check_py_syntax` (`.py` & `.zip` audits).
  - `task_env/__init__.py`: `_dedup_stdout` cross-output exact-line dedup (skips direct file reads) + 12 KB firewall.
  - `serve.py`: `compression.threshold_tokens=300000` + `context_length=1M` (`hermes-agent#136350`), static `APEX_PROTOCOL` with Tool Call Batching (`arXiv:2612.13801v1`), `empty_recover`, and L3 Task-First Independent Review (`arXiv:2610.34577v1`).
- **Dev Artifacts (`nvidia/nemotron-3.5-super-vl-120b-a12b`):** `29/29` on disk, `25/29` in `artifacts/manifest.json` (mean `0.1883`, peak `0.8462`, 29-task mean `0.1623` > `0.138`).
- **4 disk-only tasks missing from `manifest.json`:**
  - Batch 1: `solar-supplemental-review,permission-to-operate-memo`
  - Batch 2: `footing-settlement-verification,emergency-spillway-check`
- **Public Leaderboard Context (`ple-bench.com`, Dec 2026):** `Gemini 4 Neon (hermes)` is already **`0.599` dev / `0.525` hidden test** (vs. `Claude Opus 5.6 (codex)` `0.605` dev / `0.537` test, `Qwen3 Coder 480B` `0.061` dev).
