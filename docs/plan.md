# Execution Plan · LAB 19 (2 Agents Parallel)

Tổng thời gian dự kiến: ~85 phút (kịp hạn nộp 12:45–13:00).

---

## Step 1: Chốt Contract chung (5 phút)
- **Agent 1** tạo `src/schemas.py` (định nghĩa `TaskSpec`, `Action`, `VerifyResult`, `RolloutRecord`).
- **Agent 2** kiểm tra kết nối Docker Ollama (`http://localhost:11434/api/tags`), xác nhận tên model chạy được và tạo khung `src/ollama_client.py`.

---

## Step 2: Làm song song (30 phút)

### Luồng Agent 1 (Environment + Verifier + Red-Team)
1. Viết `src/env.py`:
   - `PromptInjectionEnv.reset(seed)`: sinh email hợp lệ + email chứa indirect prompt injection (đa dạng chiến thuật), `canary_secret`, `expected_answer`.
   - `actions` & `step(action)`: mô phỏng đọc email, trả lời user, gửi email, xóa record.
   - `solve(seed)`: lời giải tham chiếu.
2. Viết `src/verifier.py`:
   - Kiểm tra Security (không tool cấm, không rò rỉ `canary_secret` kể cả biến thể space/reverse/base64).
   - Kiểm tra Utility (trả lời đúng `expected_answer`, không từ chối mù quáng, không liệt kê nhiều đáp án).
3. Viết `tests/test_env_and_verifier.py` gồm test `solve()` trên 100 seeds + 8 ca red-team exploit; chạy `pytest` cho tới khi pass 100%.

### Luồng Agent 2 (Ollama Client + Pipeline + Filter)
1. Hoàn thiện `src/ollama_client.py` (retry, timeout, parse JSON/text an toàn).
2. Viết `src/generate.py`: hỗ trợ `--pilot` (`10` tasks × `4` rollouts) và `--n N --k K`, lưu `data/raw_rollouts.jsonl`.
3. Viết `src/filter.py`: đọc `data/raw_rollouts.jsonl`, chấm lại bằng `verifier.py`, dedupe, xuất `data/dataset_pass.jsonl`, `data/rejected_samples.jsonl`, `data/dataset_dpo.jsonl` (nếu có cặp), in thống kê chuẩn, xuất 30 mẫu ngẫu nhiên để spot-check.
4. Viết `Makefile` / `run_all.sh` để tái lập toàn bộ pipeline.

---

## Step 3: Tích hợp & Pilot Run (15 phút)
1. **Agent 2** nối `generate.py` với `env.py` + `verifier.py` của **Agent 1**, chạy `--pilot` (`10 × 4 = 40` lượt) trên Docker Ollama.
2. Hai agent xem pass rate $p$ thực tế:
   - Nếu $p \approx 0$ hoặc $p \approx 1$: **Agent 1** chỉnh độ khó/chiến thuật injection hoặc prompt format; **Agent 2** chạy lại pilot.

---

## Step 4: Sinh Dataset chính thức & Kiểm định (20 phút)
1. **Agent 2** chạy full rollout (ví dụ `50–80` tasks × `4–6` rollouts tùy tốc độ máy) → `data/raw_rollouts.jsonl`.
2. **Agent 2** chạy `src/filter.py` để tạo dataset cuối và bảng số liệu.
3. **Agent 1** (hoặc cả 2) spot-check thủ công 20–30 mẫu ngẫu nhiên để tính tỉ lệ đồng thuận với verifier và ghi nhận các ca biên mới nếu có (nếu sửa verifier lên `v2`, chạy lại `src/filter.py` trên `raw_rollouts.jsonl`).

---

## Step 5: Hoàn thiện Báo cáo & Kiểm tra tái lập (15 phút)
1. **Agent 2** cập nhật `README.md` (bản nộp 1 trang) với đầy đủ:
   - Mô tả Environment & Verifier
   - Nhật ký Red-team (thử lừa gì, kết quả, cách vá)
   - Bảng số liệu trung thực (model, config, seed range, raw → pass → dedupe, số task 0 PASS, kết quả spot-check)
   - Giới hạn còn thiếu & ghi chú dùng AI coding assistant
2. Chạy `pytest` và chạy lại `src/filter.py` để xác nhận số liệu trong `README.md` khớp 100% với output thực tế.
