# Skill: `replay`

## 1. Mục tiêu
Kiểm thử khả năng chạy lại và tính bất biến (idempotency) của hệ thống bằng lô `replay_batch.csv` (1.000 giao dịch mới tháng `01/2026` + 50 giao dịch đã có) trên bản sao tạm của `state/`, tái sử dụng trực tiếp `skills.data_prep.run_data_prep` (không khai báo ngưỡng làm sạch riêng) và chứng minh không làm biến đổi KPI lịch sử 2025.

## 2. Input
- `state_dir`: thư mục trạng thái hợp lệ gần nhất (`state/`, chứa `clean.csv`, `schema_mapping.json`, `units.csv`, `items.csv`, `parties.csv`, `events.csv`, `targets.csv`, `context.csv`).
- `replay_path`: đường dẫn tới `data/raw/replay_batch.csv`.
- `out_dir`: thư mục xuất báo cáo replay (mặc định `outputs/`).

## 3. Output
- `outputs/replay_result.json`: số dòng trước/sau, số khóa duy nhất, SHA-256 tập `record_id`, tổng doanh thu trước/sau, thời gian chạy 2 lần độc lập + kiểm tra nạp lặp liên tiếp (`state + replay + replay`), và kết quả kiểm tra tháng `2026-01`.
- `outputs/replay_report.md`: báo cáo đối chiếu tự động tạo bằng `f-string` đọc từ `replay_result.json`.
- Ghi log vào `logs/run_log.jsonl`.

## 4. Cách gọi

### Từ Python
```python
from skills.replay import run_replay

res = run_replay("state", "data/raw/replay_batch.csv")
```

### Từ dòng lệnh
```powershell
.venv\Scripts\python.exe skills/replay.py
```

## 5. Điều kiện kiểm tra
1. Tập `record_id` hợp lệ (SHA-256) và tổng doanh thu `SUM(r)` của Lần chạy 1, Lần chạy 2 và lần nạp lặp liên tiếp phải khớp tuyệt đối.
2. Không có `record_id` trùng sau upsert (`is_unique == True`).
3. Thêm đúng `1.000` dòng mới và `50` mã đã có không bị nhân đôi (`45.120 -> 46.120`).
4. Tháng `2026-01` không có chỉ tiêu và sự kiện -> `target_attainment_rate = NA`, `target_status = NO_TARGET`, `event_count = 0`, `event_score_mean = NA`.
5. `state/` gốc và KPI lịch sử 2025 trong `outputs/` giữ nguyên SHA-256 trước/sau khi chạy replay.
