# APEX-PLE Workspace Rules

## 1. Competition Compliance (Hard Invariants)
- Keep `submission.yaml` on `model_api: google-cloud/gemini-4-neon`, `REASONING_EFFORT: "high"` (do not use `xhigh` unless verified on the official PLE proxy), `MAX_OUTPUT_TOKENS: "65536"`, and `APEX_ENABLE_REDTEAM: "1"`.
- Never commit API keys, tokens, or `.env` files.
- Never hand-edit `artifacts/manifest.json`, and never inspect or leak dev/test grader scripts or reference solutions.
- Keep `WRITEUP.md` strictly under 2,000 words and transparently state which model exported `artifacts/`.

## 2. Verification Before Every Push
- Run `python3 apex.py check && python3 apex.py diag` before committing changes to `serve.py`, `gate_verifier.py`, `eng_toolbox.py`, `opt_helper.py`, `task_env/__init__.py`, or `apex.py`.
- Any Python snippet embedded in `serve.py` for remote execution inside the task container must live in a newline-delimited builder function (`_build_*_py`) and be both compiled and runtime-tested in `apex.py check`.
- Remove `__pycache__` before `git add -A`.

## 3. CI Export Safety (`artifacts/`)
- Run `artifacts/`-mutating workflows **sequentially** (never parallel shards touching `manifest.json` simultaneously, because `-X ours` rebases drop manifest entries).
- Always keep the `HTTP 429` poisoned-artifact guard active before committing `artifacts/` (`rate-limited every one of|You exceeded your current quota`).
- Never skip direct-read commands (`cat`, `sed -n`, `nl`, `head`, `tail`) when changing stdout dedup logic in `task_env/__init__.py`.
