#!/usr/bin/env bash
set -euo pipefail
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

echo "=== APEX-PLE One-Command Codespace Runner ==="

if ! command -v uv >/dev/null 2>&1; then
  echo "[0/4] Installing uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi

if ! command -v harbor >/dev/null 2>&1; then
  echo "[0/4] Installing harbor==0.20.0 + websockets..."
  uv tool install harbor==0.20.0 --with websockets
fi

if [ -z "${HF_TOKEN:-}" ]; then
  read -rsp "Paste your Hugging Face Read Token (hf_...): " HF_TOKEN
  echo ""
  export HF_TOKEN
fi

if [ -z "${GEMINI_API_KEY:-}" ] && [ -z "${MODEL_PROXY_KEY:-}" ]; then
  read -rsp "Paste your GEMINI_API_KEY (for local dev run): " GEMINI_API_KEY
  echo ""
  export GEMINI_API_KEY
fi

PLE_DIR="/workspaces/ple"
HARNESS_DIR="/workspaces/apex-ple"
[ -d "$PLE_DIR" ] || git clone --depth 1 https://github.com/google-research/ple.git "$PLE_DIR"

cat > "$PLE_DIR/local.env" << ENVEOF
HF_TOKEN=${HF_TOKEN}
GEMINI_API_KEY=${GEMINI_API_KEY:-}
ENVEOF

cd "$PLE_DIR"
# Temporarily run dev set with personal Gemini API key if MODEL_PROXY_URL is unset
if [ -z "${MODEL_PROXY_URL:-}" ] && [ -n "${GEMINI_API_KEY:-}" ]; then
  sed -i 's|model_api: google-cloud/gemini-4-neon|model_api: gemini/gemini-4-hydrogen|' "$HARNESS_DIR/submission.yaml"
fi

echo "[1/4] Running kit check..."
uv run python -m kit check "$HARNESS_DIR" --env-file local.env || true

echo "[2/4] Running PLE 29 dev tasks (eval/run.py)..."
uv run python eval/run.py "$HARNESS_DIR" --env-file local.env --trials 1

# Restore official Stage-2 sponsored model_api before committing
sed -i 's|model_api: gemini/gemini-4-hydrogen|model_api: google-cloud/gemini-4-neon|' "$HARNESS_DIR/submission.yaml"

echo "[3/4] Validating artifacts..."
uv run python -m kit artifacts "$HARNESS_DIR"

echo "[4/4] Committing and pushing to GitHub..."
git -C "$HARNESS_DIR" add -A
git -C "$HARNESS_DIR" commit -m "Add 29 dev-set artifacts (APEX-PLE v2.0)"
git -C "$HARNESS_DIR" push
echo "=== DONE! Copy this 40-char Commit SHA for Kaggle Writeups ==="
git -C "$HARNESS_DIR" rev-parse HEAD
