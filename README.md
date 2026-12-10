# APEX-PLE: Hard-Gate-First Multi-Phase Physical Engineering Agent Harness

An autonomous agent harness for **Google – Physical-Engineering's Last Exam (PLE)** built for `google-cloud/gemini-4-neon` (cross-model compatible with `google-cloud/claude-opus-5-5`, `google-cloud/gemini-4-carbon`, and OpenAI-compatible local/API models).

## Architecture

PLE's constraint-and-objective scoring formula $s = 0.4\,p + 0.6\,G\,O'$ applies a binary hard safety/feasibility gate $G \in \{0,1\}$: violating even a single hard constraint zeroes 60% of the score. APEX-PLE is engineered around this gate:

1. **Adaptive Complexity Routing**: Short/smoke tasks (`agent_timeout_sec <= 900s`) use a fast single-pass loop; full engineering tasks execute the 3-stage pipeline.
2. **Stage 1 — Recon & Hard-Gate Extractor (Read-Only, 10% budget)**: Enumerates workspace files, drawings, and MCP tools, producing a structured **Deliverables Manifest**, **Hard-Gate Register ($G = 1$)**, **Design Objective ($O'$)**, and **Programmatic Verification Plan**.
3. **Stage 2 — Principal Engineer Solver (Full Tools + Multimodal Vision + MCP)**:
   - **`inspect_image(path)`**: Reads rendered PDF engineering drawings (`pdftoppm -png -r 180`), CAD plots, and Matplotlib verification charts directly into multimodal vision turns (with automatic old-image stripping during context compaction).
   - **Zero hand calculations**: Enforces reproducible Python calculation scripts with explicit unit checks.
   - **Hard Gates First, Then Optimize**: Writes a compliant early deliverable first, then optimizes $O'$ while holding $G = 1$.
4. **Stage 3 — Independent Adversarial QA Verifier & Fix Loop (Fresh Context, up to 2 fix rounds)**:
   - Fresh read-only Senior QA/QC agent opens every deliverable, independently recomputes critical governing checks from raw inputs, audits every hard gate, and emits `PASS` or severity-tagged defects (`[CRITICAL HARD GATE]`, `[MAJOR CALC/DATA]`, `[FORMAT/COMPLETENESS]`).
5. **Battle-Tested Streaming Engine (`engine.py`)**: Streaming SSE, Gemini thought-signature (`extra_content`) preservation, Claude `cache_control: ephemeral` breakpoints, full Streamable-HTTP MCP support (direct + catalog `mcp_find`/`mcp_call`), retry/backoff, and automatic context compaction.
6. **Structured Telemetry**: Logs `APEX_TELEMETRY {...}` per phase for Stage 1 Writeup ablations and score-vs-cost plots.

## Quick Start (Requires Docker + `uv`)

```bash
# 1. Clone the official competition kit
git clone https://github.com/google-research/ple.git
cd ple

# 2. Install Harbor 0.20.0 with websockets
uv tool install harbor==0.20.0 --with websockets

# 3. Accept dataset terms on Hugging Face (google/physical-engineerings-last-exam)
export HF_TOKEN=<your_hf_read_token>

# 4. Validate harness (build, smoke, MCP, cancel)
uv run python -m kit check ../apex-ple --env-file local.env

# 5. Run all 29 public dev tasks and export artifacts/
uv run python eval/run.py ../apex-ple --env-file local.env

# 6. Verify artifacts & commit for Kaggle submission
uv run python -m kit artifacts ../apex-ple
git -C ../apex-ple add -A && git -C ../apex-ple commit -m "APEX-PLE harness + dev artifacts"
uv run python -m kit check ../apex-ple --env-file local.env
```

## License

Apache License 2.0 (see `LICENSE`).
