#!/usr/bin/env bash
# LAB 19 · Start Ollama via Docker
# Usage:
#   bash scripts/docker_up.sh
#   OLLAMA_MODEL=llama3.2:3b bash scripts/docker_up.sh
#   bash scripts/docker_up.sh --down

set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

MODEL="${OLLAMA_MODEL:-qwen2.5:3b}"
PORT="${OLLAMA_PORT:-11434}"

if [[ "${1:-}" == "--down" ]]; then
  echo "==> docker compose down"
  docker compose down
  exit 0
fi

if ! docker info >/dev/null 2>&1; then
  echo "ERROR: Docker daemon not running. Start Docker Desktop / dockerd first."
  exit 1
fi

export OLLAMA_PORT="$PORT"
export OLLAMA_MODEL="$MODEL"

echo "==> docker compose up -d ollama (port $PORT)"
docker compose up -d ollama

echo "==> waiting for Ollama ..."
for i in $(seq 1 60); do
  if curl -fsS "http://localhost:${PORT}/api/tags" >/dev/null 2>&1; then
    echo "Ollama is up"
    curl -fsS "http://localhost:${PORT}/api/tags" | head -c 400 || true
    echo
    break
  fi
  echo "  retry $i/60"
  sleep 2
  if [[ "$i" -eq 60 ]]; then
    echo "ERROR: Ollama not ready"
    exit 1
  fi
done

echo "==> pulling model: $MODEL"
docker compose exec -T ollama ollama pull "$MODEL"

cat <<EOF

Ready. Next (host Python):
  export OLLAMA_BASE_URL=http://localhost:${PORT}
  export OLLAMA_MODEL=${MODEL}
  python -m src.ollama_client
  python -m src.generate --pilot
  python -m src.generate --n 60 --k 4
  python -m src.filter

Or all-in-Docker:
  docker compose --profile pipeline run --rm pipeline
EOF
