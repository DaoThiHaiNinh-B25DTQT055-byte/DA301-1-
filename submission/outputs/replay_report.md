# Báo cáo Kiểm thử Chạy lại & Tính Bất biến (`replay_batch.csv`)

> Nguồn truy vết: `outputs/replay_result.json` (thời điểm chạy: `2026-12-05T17:28:46.534157+00:00`). Dữ liệu replay được làm sạch bằng chính hàm `skills.data_prep.run_data_prep` (không khai báo ngưỡng riêng) và kiểm thử trên các bản sao tạm của `state/` — tuyệt đối **không** ghi đè `state/` và **không** đưa tháng `01/2026` vào KPI lịch sử 2025.

## 1. So sánh Trước / Sau khi nạp `replay_batch.csv` (2 lần chạy độc lập từ cùng `state/` gốc)

| Chỉ số kiểm chứng | Trước replay (`state/` gốc) | Lần chạy 1 (Bản sao tạm 1) | Lần chạy 2 (Bản sao tạm 2) | Chạy nạp tiếp lần 2 trên Bản sao 1 (`state+replay+replay`) |
|---|---:|---:|---:|---:|
| Tổng số dòng sạch | 45,120 | 46,120 | 46,120 | 46,120 |
| Số khóa `record_id` duy nhất | 45,120 | 46,120 | 46,120 | 46,120 |
| Giao dịch mới được thêm | — | +1,000 | +1,000 | +0 |
| Mã đã có (upsert, không nhân đôi) | — | 50 | 50 | 1,050 |
| Tổng doanh thu `SUM(r)` (VNĐ) | 77,115,552,503 | 78,807,994,740 | 78,807,994,740 | 78,807,994,740 |
| Tổng lợi nhuận gộp `SUM(g)` (VNĐ) | 36,679,788,679 | 37,486,479,188 | 37,486,479,188 | 37,486,479,188 |
| SHA-256 tập khóa `record_id` | — | `e135e00a132ccb8f...` | `e135e00a132ccb8f...` | `e135e00a132ccb8f...` |
| Thời gian thực thi (giây) | — | 4.3886s | 3.9346s | 4.1152s |

## 2. Kết quả kiểm định bất biến (Assertions)

- **Tập `record_id` hợp lệ giữa Lần 1, Lần 2 và nạp lặp liên tiếp khớp tuyệt đối**: `True` (`SHA-256 = e135e00a132ccb8f15b123d07ae3011a702871287e0b416b66ebeb912b7257cb`).
- **Không tồn tại bất kỳ `record_id` trùng lặp nào sau upsert**: `True`.
- **Tổng doanh thu `SUM(r)` giữa các lần chạy khớp tuyệt đối**: `True` (`78,807,994,740` VNĐ; phần tăng từ 1.000 giao dịch mới = `+1,692,442,237` VNĐ).
- **Đúng 1.000 giao dịch mới được thêm và 50 mã đã có không bị nhân đôi**: `True` (`45,120 + 1,000 = 46,120`).
- **Xử lý tháng `2026-01` không có chỉ tiêu và sự kiện**: `True`.
- **Không làm thay đổi `state/` gốc và KPI lịch sử 2025 trong `outputs/`**: `True`.

## 3. Chi tiết kiểm tra tháng `2026-01` (tách riêng khỏi lịch sử 2025)

- Số dòng giao dịch tháng `2026-01`: **1,000** (`884` đơn `COMPLETED`).
- Doanh thu / Lợi nhuận gộp tháng `2026-01`: **1,692,442,237 VNĐ** / **806,690,509 VNĐ**.
- Chỉ tiêu doanh thu (`revenue_target`): **NA** (`None`); Tỷ lệ hoàn thành chỉ tiêu (`target_attainment_rate`): **NA** (`None`); Trạng thái chỉ tiêu: **`NO_TARGET`** (không gán `0`, không coi là không đạt).
- Sự kiện `events.csv` tháng `2026-01`: `0` dòng có sự kiện, `0` dòng có `event_score_mean` khác rỗng (`event_count=0`, `event_score_mean=NA`).
