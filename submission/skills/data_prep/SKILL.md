# Skill: `data_prep`

## 1. Mục tiêu
Chuẩn hóa, khử trùng, cách ly dữ liệu lỗi, phát hiện ngoại lai (giữ lại nếu hợp lệ), tính doanh thu/giá vốn/lợi nhuận gộp bằng `decimal.Decimal` (`ROUND_HALF_UP`), nối danh mục `n:1` và tổng hợp sự kiện `events.csv` về cấp `record_id`, đồng thời xuất đầy đủ bảng đối soát và báo cáo chất lượng trước/sau cho dữ liệu lịch sử Đề 06 (Chuỗi thời trang Sắc Việt).

## 2. Input (`raw_dir`)
Thư mục dữ liệu chỉ đọc (mặc định `data/raw/`) chứa:
- `schema_mapping.json`: ánh xạ tên cột cho `source_A.csv` (12 cột chuẩn) và `source_B.csv` (12 cột tiền tố `src_*`).
- `source_A.csv`, `source_B.csv`: hai phần bảng giao dịch (UTF-8 BOM, dấu phẩy ngăn cột).
- `units.csv` (`store_id`, `unit_name`, `region`), `items.csv` (`sku_id`, `item_name`, `category`, `standard_price`), `parties.csv` (`customer_id`, `segment`).
- `events.csv` (`event_id`, `record_id`, `event_type`, `event_date`, `event_score`).

> Lưu ý: Không đọc hoặc cộng `replay_batch.csv` vào lịch sử 2025.

## 3. Output (`out_dir`)
Thư mục đầu ra (mặc định `outputs/`):
- `clean.csv`: bảng giao dịch sạch giữ đủ `COMPLETED`, `CANCELLED`, `RETURNED`, đã nối `region`, `category`, `segment`, `event_count`, `event_score_mean`, tính `revenue`, `cost`, `gross_profit`, `gross_margin_txn`, `month`, `quarter`, và cờ `is_outlier`.
- `quarantine.csv`: bản ghi lỗi sau khử trùng kèm `source_file`, `source_row`, `record_id`, toàn bộ trường gốc và `reason` (nhiều lý do nối bằng `";"`).
- `duplicates.csv`: bản ghi xuất lặp theo `record_id` sau chuẩn hóa kèm `source_file`, `source_row`, `record_id`, `kept_source_file`, `kept_source_row`, `reason`.
- `outliers.csv`: các bản ghi sạch vượt ngưỡng IQR (`Q3 + 3*IQR`) hoặc `P99` trên `quantity`, `unit_price`, `revenue`, kèm `check_reason = "trong miền hợp lệ, giữ lại"`.
- `quality_report.md` và `quality_report.csv`: báo cáo chất lượng dữ liệu trước/sau làm sạch.
- `reconciliation.json`: đối soát số dòng, tổng doanh thu trước/sau nối và thống kê chi tiết.
- Ghi thêm 1 dòng log vào `logs/run_log.jsonl`.

## 4. Cách gọi

### Từ Python
```python
from skills.data_prep import run_data_prep

stats = run_data_prep("data/raw", "outputs")
```

### Từ dòng lệnh
```powershell
.venv\Scripts\python.exe skills/data_prep.py
```

## 5. Điều kiện kiểm tra & ngoại lệ bắt buộc
1. **Schema guard (`SchemaError`)**: Thiếu tệp hoặc thiếu bất kỳ cột bắt buộc nào trong `source_A.csv` / `source_B.csv` / danh mục -> raise `SchemaError`, tuyệt đối không ghi đè `outputs/` hiện có và không đụng `state/`.
2. **Conflicting duplicate guard (`ConflictingDuplicateError`)**: Nếu cùng `record_id` sau chuẩn hóa nhưng nội dung nghiệp vụ khác nhau -> xuất toàn bộ nhóm mã lỗi ra `quarantine_conflicts.csv` với `reason="CONFLICTING_DUPLICATE"`, dừng ở trạng thái cảnh báo yêu cầu con người kiểm tra, không tự ý chọn bản ghi và không ghi đè `clean.csv`.
3. **Đối soát phân hoạch (`ReconciliationError`)**: Bắt buộc `raw_rows == clean_rows + quarantine_rows + duplicate_rows`; mỗi dòng đầu vào chỉ thuộc đúng 1 tập.
4. **Tính toán chính xác**: Doanh thu `COMPLETED` làm tròn `ROUND_HALF_UP` bằng `decimal.Decimal` (`10.5 -> 11`), cấm dùng `round()` mặc định; `CANCELLED`/`RETURNED` có `revenue = cost = gross_profit = 0`.
5. **Bất biến khi nối**: Khóa `units`/`items`/`parties` duy nhất (`validate="many_to_one"`); `events` gộp 1 dòng/`record_id` và chỉ nối cho `record_id` thuộc bảng sạch (`event_count=0`, `event_score_mean` để trống khi không có sự kiện); số dòng và `SUM(revenue)` trước/sau nối phải khớp tuyệt đối.
