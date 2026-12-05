# Từ điển & Kết quả KPI Chuẩn — Đề 06 (Chuỗi Sắc Việt)

> Nguồn truy vết: `outputs/kpi_overall.csv`, `outputs/kpi_by_month_store.csv`, `outputs/kpi_by_month.csv`, `outputs/kpi_by_category.csv`, `outputs/kpi_by_channel.csv`, `outputs/kpi_by_region.csv`. Đối soát trước/sau nối `targets` & `context`: số dòng `(month, store_id)` = `360 -> 360`, tổng giao dịch = `45,120 -> 45,120`, `SUM(revenue)` = `77,115,552,503 -> 77,115,552,503` VNĐ (KHỚP TUYỆT ĐỐI).

## 1. Bảng định nghĩa 6 KPI bắt buộc & giá trị thực tế (toàn kỳ)

### KPI 1: Tổng doanh thu (`total_revenue`)
- **Công thức**: `SUM(r)` với `r = ROUND_HALF_UP(quantity × unit_price × (1 - discount_rate))` trên giao dịch `COMPLETED`, ngược lại `r = 0`.
- **Đơn vị**: VNĐ (chưa gồm VAT).
- **Cấp dữ liệu**: Toàn kỳ, tháng–cửa hàng `(month, store_id)`, tháng, nhóm hàng (`category`), kênh bán (`channel`), vùng miền (`region`).
- **Tử số / Mẫu số**: Chỉ số tổng tích lũy (`SUM(r)`), không có mẫu số.
- **Xử lý mẫu số 0**: Không áp dụng (tập rỗng trả về `0`).
- **Ý nghĩa với doanh nghiệp**: Phản ánh quy mô doanh thu thực ghi nhận sau chiết khấu từ các giao dịch hoàn tất; loại trừ hoàn toàn doanh thu ảo từ đơn hủy (`CANCELLED`) và trả hàng (`RETURNED`).
- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **77,115,552,503 VNĐ** (trên `39,780` đơn `COMPLETED` / `45,120` giao dịch sạch).

### KPI 2: Tổng lợi nhuận gộp (`total_gross_profit`)
- **Công thức**: `SUM(g)` với `g = r - c` (`c = quantity × unit_cost` trên `COMPLETED`, ngược lại `c = 0`).
- **Đơn vị**: VNĐ (chưa trừ chi phí cố định và chưa gồm VAT).
- **Cấp dữ liệu**: Toàn kỳ, `(month, store_id)`, tháng, `category`, `channel`, `region`.
- **Tử số / Mẫu số**: Chỉ số tổng tích lũy (`SUM(g)`), không có mẫu số.
- **Xử lý mẫu số 0**: Không áp dụng (tập rỗng trả về `0`).
- **Ý nghĩa với doanh nghiệp**: Đo lường giá trị thặng dư trực tiếp còn lại sau giá vốn hàng bán để bù đắp chi phí vận hành và tạo lợi nhuận; là biến mục tiêu trọng tâm khi đánh giá tác động của chính sách giảm giá giữa Q3 và Q4/2025.
- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **36,679,788,679 VNĐ** (tổng giá vốn = `40,435,763,824` VNĐ).

### KPI 3: Biên lợi nhuận gộp (`gross_margin`)
- **Công thức**: `safe_div(SUM(g), SUM(r))` (tính từ tỷ lệ của hai tổng, tuyệt đối **không** lấy trung bình các biên từng dòng hoặc từng nhóm).
- **Đơn vị**: Tỷ lệ (hiển thị `%`).
- **Cấp dữ liệu**: Toàn kỳ, `(month, store_id)`, tháng, `category`, `channel`, `region`.
- **Tử số**: Tổng lợi nhuận gộp `SUM(g)` (VNĐ).
- **Mẫu số**: Tổng doanh thu `SUM(r)` (VNĐ).
- **Xử lý mẫu số 0**: Khi `SUM(r) == 0` -> `safe_div` trả về `NA` kèm lý do không phát sinh doanh thu ghi nhận.
- **Ý nghĩa với doanh nghiệp**: Cho biết mỗi 100 VNĐ doanh thu ghi nhận tạo ra bao nhiêu VNĐ lợi nhuận gộp; phản ánh trực tiếp áp lực bào mòn biên do tăng chiết khấu hoặc dịch chuyển cơ cấu sản phẩm/kênh bán.
- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **47.56%** (`36,679,788,679 / 77,115,552,503`).

### KPI 4: Giá trị giao dịch hoàn tất bình quân (`avg_completed_order_value`)
- **Công thức**: `safe_div(SUM(r), COUNT(COMPLETED))`.
- **Đơn vị**: VNĐ / giao dịch hoàn tất.
- **Cấp dữ liệu**: Toàn kỳ, `(month, store_id)`, tháng, `category`, `channel`, `region`.
- **Tử số**: Tổng doanh thu `SUM(r)` (VNĐ).
- **Mẫu số**: Tổng số giao dịch `COMPLETED` (`COUNT(COMPLETED)`).
- **Xử lý mẫu số 0**: Khi `COUNT(COMPLETED) == 0` -> `safe_div` trả về `NA` (không ép về `0`).
- **Ý nghĩa với doanh nghiệp**: Phản ánh giá trị giỏ hàng trung bình của một đơn hoàn tất; giúp tách biệt tăng trưởng doanh thu do tăng số đơn hàng với tăng/giảm giá trị mỗi đơn (số lượng, đơn giá, mức giảm giá).
- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **1,938,550.84 VNĐ/đơn** (`77,115,552,503 / 39,780`).

### KPI 5: Tỷ lệ hoàn thành chỉ tiêu doanh thu (`target_attainment_rate`)
- **Công thức**: `safe_div(SUM(r), SUM(revenue_target))` tính tại cùng cấp `(month, store_id)` (tổng hợp giao dịch về `(month, store_id)` trước khi nối `targets.csv`, không nhân chỉ tiêu theo số giao dịch; khi gộp lên `month`, `region`, `overall` chỉ đối chiếu các ô `(month, store_id)` có chỉ tiêu).
- **Đơn vị**: Tỷ lệ (hiển thị `%`).
- **Cấp dữ liệu**: `(month, store_id)`, `month`, `region`, `overall` (không gán cho `category`/`channel` vì chỉ tiêu giao ở cấp cửa hàng–tháng).
- **Tử số**: Tổng doanh thu ghi nhận `SUM(r)` trên các ô `(month, store_id)` có chỉ tiêu (VNĐ).
- **Mẫu số**: Tổng chỉ tiêu doanh thu `SUM(revenue_target)` tương ứng (VNĐ).
- **Xử lý mẫu số 0 / thiếu chỉ tiêu**: Khi `revenue_target` bị khuyết (ví dụ tháng `01/2026` trong `replay_batch.csv`) hoặc `SUM(revenue_target) == 0` -> trả về `NA` và gắn cờ `NO_TARGET`/`NA_ZERO_TARGET`, tuyệt đối không điền `0` hay kết luận không đạt.
- **Ý nghĩa với doanh nghiệp**: Đánh giá mức độ đạt kế hoạch doanh thu của từng cửa hàng/tháng/vùng và toàn chuỗi, làm cơ sở đối chiếu giữa mục tiêu tăng trưởng doanh thu và chi phí hy sinh biên lợi nhuận qua khuyến mại.
- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **96.41%** (`77,115,552,503 / 79,986,560,316`, độ phủ chỉ tiêu `360/360` ô tháng–cửa hàng; tại cấp tháng–cửa hàng có `112/360` ô đạt ≥ 100%, `0` ô không có chỉ tiêu).

### KPI 6 (KPI riêng Đề 06): Tỷ lệ giao dịch đề nghị đổi hàng (`exchange_request_rate`)
- **Công thức**: `safe_div(COUNT(COMPLETED có event_count >= 1), COUNT(COMPLETED))` (toàn bộ sự kiện trong `events.csv` thuộc loại `EXCHANGE_REQUEST`).
- **Đơn vị**: Tỷ lệ (hiển thị `%`).
- **Cấp dữ liệu**: Toàn kỳ, `(month, store_id)`, tháng, `category`, `channel`, `region`.
- **Tử số**: Số giao dịch `COMPLETED` có ít nhất một sự kiện `EXCHANGE_REQUEST` (`event_count >= 1`).
- **Mẫu số**: Tổng số giao dịch `COMPLETED`.
- **Xử lý mẫu số 0**: Khi `COUNT(COMPLETED) == 0` -> `safe_div` trả về `NA`.
- **Ý nghĩa với doanh nghiệp**: Đo lường tỷ lệ phát sinh yêu cầu đổi hàng sau bán trên các đơn hoàn tất (phản ánh rủi ro sai kích cỡ/mẫu mã, áp lực chi phí xử lý đổi hàng và trải nghiệm khách hàng theo từng kênh/nhóm hàng).
- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **74.74%** (`29,730 / 39,780` giao dịch `COMPLETED`).

## 2. Tóm tắt KPI theo các chiều phân tích chính

### Theo Nhóm hàng (`kpi_by_category.csv`)

| Nhóm hàng | Số đơn `COMPLETED` | Doanh thu (VNĐ) | Lợi nhuận gộp (VNĐ) | Biên gộp | Giá trị đơn BQ (VNĐ) | Giảm giá gia quyền | Tỷ lệ đổi hàng |
|---|---:|---:|---:|---:|---:|---:|---:|
| `ACCESSORY` | 9,895 | 18,577,898,724 | 8,847,390,724 | 47.62% | 1,877,504 | 7.76% | 74.83% |
| `BOTTOM` | 10,002 | 19,156,332,274 | 9,113,323,522 | 47.57% | 1,915,250 | 7.74% | 74.88% |
| `DRESS` | 9,952 | 19,099,896,714 | 9,113,850,570 | 47.72% | 1,919,202 | 7.57% | 74.31% |
| `TOP` | 9,931 | 20,281,424,791 | 9,605,223,863 | 47.36% | 2,042,234 | 8.01% | 74.94% |

### Theo Kênh bán (`kpi_by_channel.csv`)

| Kênh bán | Số đơn `COMPLETED` | Doanh thu (VNĐ) | Lợi nhuận gộp (VNĐ) | Biên gộp | Giá trị đơn BQ (VNĐ) | Giảm giá gia quyền | Tỷ lệ đổi hàng |
|---|---:|---:|---:|---:|---:|---:|---:|
| `LIVE` | 12,965 | 24,423,336,855 | 11,333,872,359 | 46.41% | 1,883,790 | 9.72% | 74.44% |
| `STORE` | 13,456 | 26,340,815,274 | 12,653,708,362 | 48.04% | 1,957,552 | 6.93% | 75.13% |
| `WEB` | 13,359 | 26,351,400,374 | 12,692,207,958 | 48.17% | 1,972,558 | 6.76% | 74.62% |

### Theo Vùng miền (`kpi_by_region.csv`)

| Vùng | Số đơn `COMPLETED` | Doanh thu (VNĐ) | Lợi nhuận gộp (VNĐ) | Biên gộp | Chỉ tiêu doanh thu (VNĐ) | Hoàn thành chỉ tiêu | Tỷ lệ đổi hàng |
|---|---:|---:|---:|---:|---:|---:|---:|
| `BAC` | 13,232 | 26,066,250,373 | 12,511,467,973 | 48.00% | 27,001,115,128 | 96.54% | 74.97% |
| `NAM` | 13,414 | 25,761,177,285 | 12,047,750,357 | 46.77% | 26,859,300,253 | 95.91% | 74.62% |
| `TRUNG` | 13,134 | 25,288,124,845 | 12,120,570,349 | 47.93% | 26,126,144,935 | 96.79% | 74.62% |

### Theo Tháng (`kpi_by_month.csv`)

| Tháng | Số đơn `COMPLETED` | Doanh thu (VNĐ) | Lợi nhuận gộp (VNĐ) | Biên gộp | Chỉ tiêu (VNĐ) | Hoàn thành chỉ tiêu | Giảm giá gia quyền | Tỷ lệ đổi hàng |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `2025-01` | 3,476 | 6,697,501,741 | 3,238,409,773 | 48.35% | 6,940,929,184 | 96.49% | 6.92% | 74.68% |
| `2025-02` | 3,067 | 5,523,666,456 | 2,676,176,280 | 48.45% | 5,661,498,687 | 97.57% | 6.97% | 73.82% |
| `2025-03` | 3,351 | 6,180,129,282 | 2,993,666,946 | 48.44% | 6,356,341,574 | 97.23% | 6.95% | 75.62% |
| `2025-04` | 3,383 | 6,450,867,137 | 3,120,272,321 | 48.37% | 6,703,626,937 | 96.23% | 6.91% | 75.73% |
| `2025-05` | 3,441 | 6,554,432,255 | 3,183,826,175 | 48.58% | 6,816,513,144 | 96.16% | 6.64% | 74.51% |
| `2025-06` | 3,346 | 6,787,137,307 | 3,303,512,539 | 48.67% | 7,064,186,083 | 96.08% | 6.63% | 74.93% |
| `2025-07` | 3,352 | 6,458,682,213 | 3,121,159,845 | 48.33% | 6,651,034,926 | 97.11% | 7.07% | 74.94% |
| `2025-08` | 3,450 | 6,911,941,063 | 3,357,851,527 | 48.58% | 7,156,191,725 | 96.59% | 6.78% | 74.38% |
| `2025-09` | 3,280 | 6,307,113,410 | 3,058,317,698 | 48.49% | 6,551,359,685 | 96.27% | 6.81% | 74.45% |
| `2025-10` | 3,217 | 6,552,574,254 | 2,956,846,142 | 45.12% | 6,775,300,231 | 96.71% | 10.05% | 74.88% |
| `2025-11` | 3,216 | 6,296,811,317 | 2,818,043,253 | 44.75% | 6,566,661,710 | 95.89% | 10.52% | 75.50% |
| `2025-12` | 3,201 | 6,394,696,068 | 2,851,706,180 | 44.59% | 6,742,916,430 | 94.84% | 10.79% | 73.29% |
