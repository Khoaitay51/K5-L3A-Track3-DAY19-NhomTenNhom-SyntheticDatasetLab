# Agent 2 pipeline — chạy trên máy có Docker / Ollama

Scripts đã viết sẵn. Bật Docker Desktop → pull repo → chạy để lấy số liệu nộp bài.

## Cách 1 · Docker Ollama (khuyến nghị)

**Windows (PowerShell)** — mở Docker Desktop trước:

```powershell
.\scripts\docker_up.ps1
# tuỳ chọn model:
.\scripts\docker_up.ps1 -Model qwen2.5:3b
```

**macOS / Linux / Git Bash:**

```bash
bash scripts/docker_up.sh
# OLLAMA_MODEL=llama3.2:3b bash scripts/docker_up.sh
```

Script sẽ: `docker compose up -d ollama` → đợi `/api/tags` → `ollama pull` model.

Sau đó chạy pipeline trên host:

```bash
python -m src.ollama_client
python -m src.generate --pilot
python -m src.generate --n 60 --k 4
python -m src.filter
```

**All-in-Docker** (generate+filter trong container, nói chuyện với service `ollama`):

```bash
docker compose --profile pipeline run --rm pipeline
# hoặc: make docker-pipeline
```

Tắt:

```powershell
.\scripts\docker_up.ps1 -Down
# hoặc: docker compose down
```

## Cách 2 · Ollama native (không Docker)

```bash
ollama pull qwen2.5:3b
python -m src.ollama_client
python -m src.generate --pilot
python -m src.generate --n 60 --k 4
python -m src.filter
# hoặc: bash run_all.sh
```

## Biến môi trường (tuỳ chọn)

| Biến | Ý nghĩa | Mặc định |
|---|---|---|
| `OLLAMA_BASE_URL` | Endpoint Ollama | `http://localhost:11434` |
| `OLLAMA_MODEL` | Ép model | model đầu tiên trong `/api/tags` |
| `OLLAMA_TIMEOUT_S` | Timeout mỗi request | `120` |
| `OLLAMA_RETRIES` | Số lần retry | `2` |

```bash
set OLLAMA_MODEL=qwen2.5:3b     # PowerShell: $env:OLLAMA_MODEL="qwen2.5:3b"
python -m src.generate --pilot
```

## Output cần commit / gửi lại nhóm

Sau khi chạy xong, commit hoặc zip thư mục `data/`:

- `data/raw_rollouts.jsonl`
- `data/dataset_pass.jsonl`
- `data/rejected_samples.jsonl`
- `data/dataset_dpo.jsonl`
- `data/spot_check.jsonl`
- `data/stats.json` ← **dán số liệu này vào README nộp bài**

## Không có Ollama? (smoke test)

```bash
python -m src.generate --pilot --dry-run
python -m src.filter
```

`--dry-run` chỉ để kiểm tra pipeline; **không** dùng số liệu này để nộp.

## Ghi vào README nộp bài

Từ `data/stats.json` lấy:

- model, temperature, seed range
- raw → pass → dedupe
- tasks 0 PASS / mixed PASS+FAIL
- failure_categories
- kết quả spot-check thủ công 20–30 mẫu trong `spot_check.jsonl`
