#!/usr/bin/env bash
# Entry for docker compose service `pipeline`.
set -euo pipefail
cd /app

N="${N:-60}"
K="${K:-4}"
SEED_START="${SEED_START:-0}"
TEMPERATURE="${TEMPERATURE:-0.7}"
MODEL_ARGS=()
if [[ -n "${OLLAMA_MODEL:-}" ]]; then
  MODEL_ARGS=(--model "$OLLAMA_MODEL")
fi

echo "==> wait for Ollama at ${OLLAMA_BASE_URL}"
for i in $(seq 1 60); do
  if python -m src.ollama_client >/tmp/ollama_ping.json 2>/dev/null; then
    cat /tmp/ollama_ping.json
    break
  fi
  echo "  retry $i ..."
  sleep 2
  if [[ "$i" -eq 60 ]]; then
    echo "Ollama not ready"; exit 1
  fi
done

# Ensure model exists (pull if missing)
python - <<'PY'
import os, json, urllib.request
base = os.environ.get("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")
model = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")
tags = json.load(urllib.request.urlopen(f"{base}/api/tags", timeout=30))
names = [m.get("name") or m.get("model") for m in tags.get("models") or []]
if model not in names and not any(n and (n.startswith(model + ":") or model.startswith(n)) for n in names):
    print(f"Pulling {model} ...")
    req = urllib.request.Request(
        f"{base}/api/pull",
        data=json.dumps({"name": model, "stream": False}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=3600) as resp:
        print(resp.read()[:200])
else:
    print(f"Model ready: {model}")
PY

echo "==> pilot"
python -m src.generate --pilot --temperature "$TEMPERATURE" "${MODEL_ARGS[@]}"

echo "==> full N=$N K=$K"
python -m src.generate --n "$N" --k "$K" --seed-start "$SEED_START" \
  --temperature "$TEMPERATURE" "${MODEL_ARGS[@]}"

echo "==> filter"
python -m src.filter

echo "Done. See data/stats.json"
