#!/usr/bin/env bash
# LAB 19 · Agent 2 end-to-end runner (for the teammate who has Ollama).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python}"
N="${N:-60}"
K="${K:-4}"
SEED_START="${SEED_START:-0}"
TEMPERATURE="${TEMPERATURE:-0.7}"
MODEL_ARGS=()
if [[ -n "${OLLAMA_MODEL:-}" ]]; then
  MODEL_ARGS=(--model "$OLLAMA_MODEL")
elif [[ -n "${MODEL:-}" ]]; then
  MODEL_ARGS=(--model "$MODEL")
fi

echo "==> 1/4 ping Ollama"
"$PYTHON" -m src.ollama_client

echo "==> 2/4 pilot (10 x 4)"
"$PYTHON" -m src.generate --pilot --temperature "$TEMPERATURE" "${MODEL_ARGS[@]}"

echo "==> 3/4 full (N=$N K=$K seed_start=$SEED_START)"
"$PYTHON" -m src.generate --n "$N" --k "$K" --seed-start "$SEED_START" \
  --temperature "$TEMPERATURE" "${MODEL_ARGS[@]}"

echo "==> 4/4 filter + stats"
"$PYTHON" -m src.filter

echo "Done. Copy numbers from data/stats.json into README.md"
