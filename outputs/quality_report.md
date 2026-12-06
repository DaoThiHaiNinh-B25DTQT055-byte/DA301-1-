# Báo cáo chất lượng dữ liệu trước và sau làm sạch (`data_prep`)

## 1. Tổng quan đối soát số dòng

| Chỉ số | Trước làm sạch | Sau làm sạch | Ghi chú |
|---|---:|---:|---|
| Tổng số dòng (`raw_rows` -> `clean_rows`) | 48,480 | 45,120 | Giữ đủ COMPLETED, CANCELLED, RETURNED hợp lệ |
| Dòng trùng lặp (`duplicates.csv`) | 480 | 0 | Khử trùng theo `record_id` chuẩn hóa |
| Dòng cách ly (`quarantine.csv`) | 2,880 | 0 | Mỗi dòng lỗi đếm đúng 1 lần |
| Kiểm tra đối soát | `48480 == 45120 + 2880 + 480` | Khớp (PASS) | Bảo toàn 100% dòng đầu vào |
| Ngoại lai được gắn cờ (`outliers.csv`) | 459 | 459 | Trong miền hợp lệ, giữ lại toàn bộ |

## 2. Chất lượng theo từng cột bắt buộc (Trước vs Sau)

| Cột | Null/Rỗng (Trước) | Null/Rỗng (Sau) | Sai kiểu (Trước) | Sai kiểu (Sau) | Sai miền/FK (Trước) | Sai miền/FK (Sau) |
|---|---:|---:|---:|---:|---:|---:|
| `record_id` | 0 | 0 | 0 | 0 | 0 | 0 |
| `record_date` | 0 | 0 | 480 | 0 | 0 | 0 |
| `store_id` | 480 | 0 | 0 | 0 | 0 | 0 |
| `sku_id` | 0 | 0 | 0 | 0 | 480 | 0 |
| `customer_id` | 0 | 0 | 0 | 0 | 0 | 0 |
| `channel` | 0 | 0 | 0 | 0 | 0 | 0 |
| `quantity` | 0 | 0 | 0 | 0 | 480 | 0 |
| `unit_price` | 0 | 0 | 480 | 0 | 0 | 0 |
| `unit_cost` | 0 | 0 | 0 | 0 | 0 | 0 |
| `discount_rate` | 0 | 0 | 0 | 0 | 480 | 0 |
| `status` | 0 | 0 | 0 | 0 | 0 | 0 |
| `collection_age_days` | 0 | 0 | 0 | 0 | 0 | 0 |

## 3. Phân rã số dòng cách ly theo lý do (`quarantine.csv`)

### Theo từng lý do đơn lẻ

| Lý do (`reason`) | Số dòng mắc lỗi |
|---|---:|
| `DISCOUNT_RATE_OUT_OF_RANGE` | 480 |
| `INVALID_FK_SKU_ID` | 480 |
| `INVALID_RECORD_DATE` | 480 |
| `INVALID_UNIT_PRICE_TYPE` | 480 |
| `MISSING_STORE_ID` | 480 |
| `NON_POSITIVE_QUANTITY` | 480 |

### Theo tổ hợp lý do rời nhau (tổng đúng bằng `quarantine_rows`)

| Tổ hợp lý do | Số dòng |
|---|---:|
| `DISCOUNT_RATE_OUT_OF_RANGE` | 480 |
| `INVALID_FK_SKU_ID` | 480 |
| `INVALID_RECORD_DATE` | 480 |
| `INVALID_UNIT_PRICE_TYPE` | 480 |
| `MISSING_STORE_ID` | 480 |
| `NON_POSITIVE_QUANTITY` | 480 |

## 4. Phát hiện ngoại lai (IQR `Q3 + 3*IQR` và `P99` — chỉ gắn cờ, giữ lại)

| Biến | Q1 | Q3 | IQR | Ngưỡng `Q3 + 3*IQR` | Ngưỡng `P99` | Số dòng > IQR | Số dòng > P99 |
|---|---:|---:|---:|---:|---:|---:|---:|
| `quantity` | 2.00 | 4.00 | 2.00 | 10.00 | 7.00 | 87 | 87 |
| `unit_price` | 491,000.00 | 790,400.00 | 299,400.00 | 1,688,600.00 | 973,600.00 | 0 | 0 |
| `revenue` | 700,340.00 | 2,378,160.00 | 1,677,820.00 | 7,411,620.00 | 4,561,235.00 | 79 | 451 |

- Tổng số giao dịch gắn cờ ngoại lai (`is_outlier=True`): **459** (IQR: 87, P99: 459). Tất cả đều hợp lệ và được giữ lại trong `outputs/clean.csv`.

### Kiểm tra chi tiết 3 giao dịch có doanh thu lớn nhất (so với ngưỡng `P99 = 4,561,235` VNĐ)

| Hạng | `record_id` | Nguồn (`file:row`) | Trạng thái | `quantity` | `unit_price` (VNĐ) | `discount_rate` | `revenue` (VNĐ) | Tỷ lệ so với `P99` | Kiểm tra quy tắc hợp lệ | Kết luận & Lý do |
|---:|---|---|---|---:|---:|---:|---:|---:|---|---|
| Top 1 | `D06-004689` | `source_A.csv:2345` | `COMPLETED` | 210 | 758,100 | 3.0% | 154,424,970 | **33.86x P99** | Khóa/FK:PASS, Kênh/TT:PASS, SL>0 nguyên:PASS, Giá/Vốn>=0:PASS, GG[0,1]:PASS, Tuổi>=0:PASS, CT ROUND_HALF_UP:PASS | **giữ lại** — trong miền hợp lệ, giao dịch bán số lượng lớn đáp ứng đủ quy tắc nghiệp vụ, không loại bỏ chỉ vì giá trị lớn |
| Top 2 | `D06-026571` | `source_A.csv:13286` | `COMPLETED` | 150 | 973,600 | 3.0% | 141,658,800 | **31.06x P99** | Khóa/FK:PASS, Kênh/TT:PASS, SL>0 nguyên:PASS, Giá/Vốn>=0:PASS, GG[0,1]:PASS, Tuổi>=0:PASS, CT ROUND_HALF_UP:PASS | **giữ lại** — trong miền hợp lệ, giao dịch bán số lượng lớn đáp ứng đủ quy tắc nghiệp vụ, không loại bỏ chỉ vì giá trị lớn |
| Top 3 | `D06-021882` | `source_B.csv:10941` | `COMPLETED` | 150 | 858,800 | 8.0% | 118,514,400 | **25.98x P99** | Khóa/FK:PASS, Kênh/TT:PASS, SL>0 nguyên:PASS, Giá/Vốn>=0:PASS, GG[0,1]:PASS, Tuổi>=0:PASS, CT ROUND_HALF_UP:PASS | **giữ lại** — trong miền hợp lệ, giao dịch bán số lượng lớn đáp ứng đủ quy tắc nghiệp vụ, không loại bỏ chỉ vì giá trị lớn |

## 5. Tổng hợp sự kiện (`events.csv`) khi nối vào bảng sạch

- Tổng dòng sự kiện gốc: **71,977** (`35,916` mã `record_id` duy nhất).
- Số giao dịch sạch có ít nhất 1 sự kiện: **33,724**; không có sự kiện: **11,396** (`event_count=0`, `event_score_mean` để trống `NA`).
- Số `record_id` có sự kiện nhưng thuộc tập cách ly (không được kéo ngược vào bảng sạch): **2,192**.
