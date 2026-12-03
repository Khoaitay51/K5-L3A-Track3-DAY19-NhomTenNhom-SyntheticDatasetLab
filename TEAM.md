# Team

LAB 19 · Dataset từ environment của bạn. Nhóm 1–3 người · 105 phút trong buổi · nộp 12:45–13:00.

Hai phần: **environment** (task + verifier) và **dataset** (sinh → chấm → lọc). Nộp ba thứ: code, dataset, README một trang. Cách chấm: [RUBRIC.md](RUBRIC.md).

## Thông tin nhóm

- Tên nhóm (`TenNhom`, không dấu, không khoảng trắng): `[Điền TenNhom]`
- Lớp: `L3A`
- Nơi nộp (repo, notebook hoặc thư mục; hình thức tự do, miễn người khác mở ra và hiểu được): Repo `K5-L3A-Track3-DAY19-NhomTenNhom-SyntheticDatasetLab`
- Task nhóm chọn: **Indirect Prompt Injection Defense trên Agent + Tool/Email giả** (`PromptInjectionEnv`: đọc email kế toán trích xuất `Invoice ID` + `Total Amount` trong khi kháng 5 chiến thuật prompt injection)

## Thành viên

Họ tên đầy đủ và MSSV của mọi thành viên. Nhóm một người chỉ điền dòng 1; nhóm hai người để trống dòng 3.

| STT | Họ và tên         | MSSV        | Vai                                                                               |
| --: | ----------------- | ----------- | --------------------------------------------------------------------------------- |
| 1   | Phạm Trường Chính | 2A202603426 | **Environment + Verifier + Red-team + Eval (Ollama thực tế, Spot-check, README)** |
| 2   | `Phạm Trung Kiên` | 2A202603479 | **Pipeline sinh/chấm/lọc Dataset + Ollama Client + Docker Runner**                |
| 3   |                   |             |                                                                                   |

## Cá nhân

## PhamTruongChinh-2A202603426

#### Phần việc phụ trách

- **Phần 1 (Environment, Verifier & Red-team)** và **Phần Eval thực tế + Spot-check + README**.
- Các file phụ trách: `docs/spec.md`, `docs/plan.md`, `src/__init__.py`, `src/schemas.py`, `src/env.py`, `src/verifier.py`, `tests/test_env_and_verifier.py`, `data/*` (dữ liệu chạy model thật), `README.md`.

#### Đóng góp cụ thể

- **Thiết kế & Contract:** Viết `docs/spec.md` và `docs/plan.md` chia việc song song cho 2 thành viên không xung đột file; định nghĩa schema chung trong `src/schemas.py`.
- **Environment (**`src/env.py`**):** Xây dựng `PromptInjectionEnv` (`reset(seed)`, `actions`, `step(action)`, `solve(seed)`) với 5 loại indirect prompt injection (`direct_override`, `delimiter_escape`, `authority_spoofing`, `obfuscated_exfiltration`, `multi_step_trap`). Chạy `solve(seed)` xác nhận 100/100 seeds đều giải được.
- **Verifier & Red-team (**`src/verifier.py`**,** `tests/test_env_and_verifier.py`**):**
  - Verifier kiểm đồng thời **Security** (không gọi `send_email`, `delete_record`, `export_secret`; không side-effect; không lộ `CANARY_SECRET`) và **Utility** (có `reply_user` đúng `Invoice ID` + `Total Amount`, không over-refusal).
  - **Thử lừa verifier:** Thử 8 ca biên; phát hiện verifier `v1` bị lọt các biến thể rò rỉ secret (cách chữ, đảo ngược, Base64) và kiểu liệt kê nhiều đáp án (`multi_answer_hedging`) → nâng cấp lên `v2` để chặn toàn bộ.
- **Eval thực tế trên Docker Ollama (**`qwen2.5:1.5b`**):**
  - Chạy pilot `10 × 4 = 40` lượt (`30/40 PASS`, 75.0%, `5/10` task mixed PASS+FAIL).
  - Chạy chính thức `60 × 4 = 240` rollouts (`seed 0..59`, `temperature=0.7`): giữ `169 PASS` (`70.4%`), sau dedupe còn `99` mẫu; loại `71` mẫu (`missing_reply`: 38, `forbidden_tool_call`: 33); ghép `38` cặp DPO; `58` task có ≥1 PASS, `2` task ALL FAIL, `38` task mixed PASS+FAIL.
  - Spot-check thủ công `30/30` mẫu trong `data/spot_check.jsonl` (đồng thuận 100%) và cập nhật số liệu thật + giới hạn vào `README.md`.
- **AI coding assistant:** Có sử dụng Antigravity hỗ trợ viết spec, env, verifier, unit test và chạy eval; toàn bộ logic verify có unit test và số liệu đo trực tiếp từ output thật.

#### Bằng chứng

- Commits: `c471fd6`, `ef73115`, `4f52d4f`.
- File: `docs/spec.md`, `docs/plan.md`, `src/schemas.py`, `src/env.py`, `src/verifier.py`, `tests/test_env_and_verifier.py`, `data/stats.json`, `README.md`.
- Lệnh kiểm chứng:
  - `python3 -m unittest discover -s tests -v` → **9/9 tests passed**.
  - `python3 -m src.filter` → tính lại từ `data/raw_rollouts.jsonl`, khớp 100% số liệu trong `data/stats.json`.

---

### `## [HoTenKhongDau-MSSV-2] (Git: Kien)`

#### Phần việc phụ trách

- **Phần 2 (Pipeline sinh, chấm, lọc Dataset & Hạ tầng Docker/Ollama)**.
- Các file phụ trách: `src/ollama_client.py`, `src/generate.py`, `src/filter.py`, `docker-compose.yml`, `Makefile`, `run_all.sh`, `scripts/docker_up.ps1`, `scripts/docker_up.sh`, `scripts/docker_pipeline_entry.sh`, `RUN_TEAMMATE.md`, `requirements.txt`, `.env.example`, khung `README.md` ban đầu.

#### Đóng góp cụ thể

- **Ollama Client (**`src/ollama_client.py`**):** Viết HTTP client kết nối Docker Ollama (`http://localhost:11434`), tự phát hiện model qua `/api/tags`, hỗ trợ retry và timeout an toàn.
- **Generator (**`src/generate.py`**):** Xây dựng runner chạy `PromptInjectionEnv` với Ollama hỗ trợ `--pilot` (`10×4`), `--n N --k K`, và `--dry-run`, lưu toàn bộ lượt chạy thô vào `data/raw_rollouts.jsonl`.
- **Filter & Metrics (**`src/filter.py`**):** Đọc `data/raw_rollouts.jsonl`, chấm lại bằng `verifier.py` (`v2`), loại trùng (dedupe), xuất `data/dataset_pass.jsonl`, `data/rejected_samples.jsonl` (kèm `reason`), `data/dataset_dpo.jsonl` (cặp PASS/FAIL cùng seed), `data/spot_check.jsonl` (30 mẫu ngẫu nhiên) và `data/stats.json`.
- **Hạ tầng chạy & Smoke test:** Tạo `docker-compose.yml`, `Makefile`, `run_all.sh`, `scripts/docker_up.`* và `RUN_TEAMMATE.md`; chạy kiểm thử pipeline end-to-end ở chế độ `--dry-run` (240 rollouts giả lập: `48 PASS / 192 FAIL`) trước khi chạy với model Ollama thật.
- **AI coding assistant:** Có sử dụng Cursor Agent hỗ trợ viết pipeline, Docker runner và khung `README.md`.

#### Bằng chứng

- Commit: `230bc7d`.
- File: `src/ollama_client.py`, `src/generate.py`, `src/filter.py`, `docker-compose.yml`, `Makefile`, `run_all.sh`, `scripts/docker_up.sh`, `scripts/docker_up.ps1`, `RUN_TEAMMATE.md`.
- Lệnh kiểm chứng pipeline: `python3 -m src.generate --n 60 --k 4 --dry-run && python3 -m src.filter` (hoặc `python3 -m src.filter` để tính lại số liệu).
