# Skill: `kpi`

## 1. Mục tiêu
Tính 5 KPI chuẩn bắt buộc và 1 KPI riêng của Đề 06 (Chuỗi Sắc Việt) hoàn toàn bằng mã Python với tổng `decimal.Decimal` (không lấy trung bình các tỷ lệ), tổng hợp về cấp `(month, store_id)` trước khi nối `targets.csv` và `context.csv`, kiểm chứng bất biến số dòng và tổng doanh thu trước/sau nối, xử lý an toàn mẫu số `0` và tháng thiếu chỉ tiêu (`NA`), đồng thời xuất 6 bảng KPI CSV và tài liệu định nghĩa `kpi_definitions.md`.

## 2. Input
- `clean_path`: đường dẫn `outputs/clean.csv`.
- `targets_path`: đường dẫn `data/raw/targets.csv` (`month`, `store_id`, `revenue_target`).
- `context_path`: đường dẫn `data/raw/context.csv` (`month`, `store_id`, `promo_index`, `operating_days`).
- `out_dir`: thư mục đầu ra (mặc định `outputs/`).

## 3. Output
- `outputs/kpi_overall.csv`: 6 KPI toàn kỳ kèm tổng doanh thu, giá vốn, lợi nhuận gộp, chỉ tiêu, độ phủ chỉ tiêu.
- `outputs/kpi_by_month_store.csv`: KPI theo `(month, store_id)` đã nối `targets` & `context`.
- `outputs/kpi_by_month.csv`: KPI theo từng tháng (`YYYY-MM`).
- `outputs/kpi_by_category.csv`: KPI theo nhóm hàng (`TOP`, `BOTTOM`, `DRESS`, `ACCESSORY`).
- `outputs/kpi_by_channel.csv`: KPI theo kênh bán (`STORE`, `WEB`, `LIVE`).
- `outputs/kpi_by_region.csv`: KPI theo vùng miền (`BAC`, `TRUNG`, `NAM`) kèm tổng hợp chỉ tiêu từ cấp cửa hàng–tháng.
- `outputs/kpi_definitions.md`: định nghĩa chuẩn 6 KPI (công thức, đơn vị, cấp dữ liệu, tử số, mẫu số, xử lý mẫu số 0, ý nghĩa nghiệp vụ) cùng giá trị tính được lấy từ mã.
- Ghi log chạy vào `logs/run_log.jsonl`.

## 4. 6 KPI bắt buộc
1. `total_revenue`: `SUM(r)` (VNĐ).
2. `total_gross_profit`: `SUM(g)` (VNĐ).
3. `gross_margin`: `safe_div(SUM(g), SUM(r))`.
4. `avg_completed_order_value`: `safe_div(SUM(r), COUNT(COMPLETED))`.
5. `target_attainment_rate`: `safe_div(SUM(r), SUM(revenue_target))` tại cấp `(month, store_id)` (tháng thiếu chỉ tiêu như `2026-01` trả về `NA`, trạng thái `NO_TARGET`, không gán `0`).
6. `exchange_request_rate` (KPI riêng): `safe_div(COUNT(COMPLETED với event_count >= 1), COUNT(COMPLETED))`.

## 5. Cách gọi

### Từ Python
```python
from skills.kpi import run_kpi

stats = run_kpi(
    "outputs/clean.csv",
    "data/raw/targets.csv",
    "data/raw/context.csv",
    "outputs",
)
```

### Từ dòng lệnh
```powershell
.venv\Scripts\python.exe skills/kpi.py
```

## 6. Điều kiện kiểm tra
1. `targets.csv` và `context.csv` phải duy nhất theo `(month, store_id)` (`KPIIntegrityError` nếu trùng).
2. Tổng hợp về `(month, store_id)` trước khi nối; `SUM(revenue)` và số giao dịch trước/sau nối phải khớp tuyệt đối.
3. `safe_div(a, 0)` và `safe_div(a, None)` trả về `None` (`NA`).
4. Đối chiếu độc lập qua `tests/independent_kpi_check.py` (không dùng pandas groupby) khớp chênh lệch bằng `0`.
