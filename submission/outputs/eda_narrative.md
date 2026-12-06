# Báo cáo Phân tích Khám phá Dữ liệu (EDA) — Đề 06 (Chuỗi Sắc Việt)

> Nguồn truy vết: `outputs/reconciliation.json` (khớp tuyệt đối `48,480 = 45,120 clean + 2,880 quarantine + 480 duplicate`), `outputs/eda_revenue_stats.csv`, `outputs/eda_correlation.json`, `outputs/eda_outliers_cases.csv`, `outputs/eda_hypotheses.json`.

## 1. Thống kê mô tả doanh thu mỗi giao dịch (`COMPLETED`)

- **Phạm vi quan sát**: Toàn bộ **39,780** giao dịch có trạng thái `COMPLETED` năm 2025 (trong tổng số `45,120` dòng sạch; `3,055` đơn `CANCELLED` và `2,285` đơn `RETURNED` có doanh thu ghi nhận `0` VNĐ nên không đưa vào phân phối giá trị đơn hoàn tất). Đơn vị tiền tệ: **VNĐ** (chưa gồm VAT, làm tròn `ROUND_HALF_UP`).
- **Tổng doanh thu / Tổng lợi nhuận gộp năm 2025**: **77,115,552,503 VNĐ** / **36,679,788,679 VNĐ** (biên lợi nhuận gộp tổng = **47.56%**).

| Chỉ số (`eda_revenue_stats.csv`) | Giá trị | Ý nghĩa cụ thể trên dữ liệu Sắc Việt |
|---|---:|---|
| Số giao dịch (`n`) | 39,780 giao dịch | Tổng số đơn hoàn tất phát sinh doanh thu năm 2025 |
| Trung bình (`mean`) | 1,938,550.84 VNĐ | Doanh thu bình quân trên mỗi giao dịch hoàn tất (`SUM(r)/n`) |
| Trung vị (`median`) | 1,668,960.00 VNĐ | 50% đơn hoàn tất có doanh thu ≤ 1,668,960 VNĐ và 50% ≥ mức này |
| Độ lệch chuẩn mẫu (`std`, `sample (ddof=1)`) | 2,869,419.60 VNĐ | Mức phân tán quanh trung bình, hệ số biến thiên `CV = std/mean = 1.48` (148.0%) |
| Nhỏ nhất (`min`) – Lớn nhất (`max`) | 263,530 – 154,424,970 VNĐ | Biên độ rất rộng: đơn lớn nhất gấp **92.5 lần** trung vị |
| Tứ phân vị `P25` – `P75` (`IQR`) | 930,240 – 2,510,280 VNĐ (`IQR = 1,580,040` VNĐ) | 50% giao dịch lõi nằm gọn trong khoảng 930,240 đến 2,510,280 VNĐ |
| Phân vị cao `P90` – `P99` | 3,379,050 – 4,636,000 VNĐ | Chỉ 1% đơn hoàn tất vượt quá 4,636,000 VNĐ |

### Diễn giải sự chênh lệch giữa Mean và Median, và ý nghĩa của Std từ số liệu thật

- **Vì sao `mean` cao hơn `median`**: Trung bình (1,938,550.84 VNĐ) cao hơn trung vị (1,668,960.00 VNĐ) đúng **269,590.84 VNĐ** (gấp **1.16 lần**), đi kèm hệ số lệch phải rất lớn (`skewness = 26.63`). Nguyên nhân trực tiếp nằm ở đuôi phải kéo dài do một nhóm nhỏ đơn mua số lượng lớn hợp lệ: trong khi 75% giao dịch có doanh thu ≤ 2,510,280 VNĐ và 99% ≤ 4,636,000 VNĐ, các đơn lớn nhất như `D06-004689` (210 sản phẩm, 154,424,970 VNĐ) và `D06-026571` (150 sản phẩm, 141,658,800 VNĐ) đạt gấp tới **92.5 lần** trung vị và kéo mạnh `mean` lên trên.
- **Ý nghĩa mức phân tán qua `std` (`ddof=1`)**: Độ lệch chuẩn mẫu đạt **2,869,419.60 VNĐ**, vượt cả giá trị trung bình (`CV = 1.48`) và lớn hơn cả khoảng tứ phân vị `IQR` (1,580,040 VNĐ). Điều này cho thấy giá trị mỗi giao dịch hoàn tất phân tán rất mạnh ở phần đuôi trên; nếu chỉ báo cáo `mean` sẽ phóng đại quy mô của một giao dịch mua lẻ điển hình, nên cần đọc song song `median` (1,668,960 VNĐ) và `IQR` cùng biểu đồ thang log (`outputs/charts/01b_histogram_doanh_thu_log.png`).

## 2. Danh mục biểu đồ EDA (`outputs/charts/`, 160 dpi)

1. `outputs/charts/01a_histogram_doanh_thu_linear.png` — Histogram doanh thu/giao dịch `COMPLETED` (thang tuyến tính ≤ P99.5, kèm Mean và Median).
2. `outputs/charts/01b_histogram_doanh_thu_log.png` — Histogram doanh thu/giao dịch `COMPLETED` (thang log10 toàn bộ miền giá trị).
3. `outputs/charts/02_xu_huong_thang_2025.png` — Diễn biến Doanh thu và Lợi nhuận gộp theo 12 tháng năm 2025 (đánh dấu Q3 và Q4).
4. `outputs/charts/03_co_cau_category_channel.png` — So sánh Doanh thu, Lợi nhuận gộp và Biên gộp theo `category` và theo `channel`.
5. `outputs/charts/04_scatter_tuoi_bst_vs_giam_gia.png` — Scatter `collection_age_days` vs `discount_rate` (alpha thấp, đường xu hướng tuyến tính & trung bình theo nhóm 30 ngày).
6. `outputs/charts/05_boxplot_doanh_thu_category.png` — Boxplot doanh thu/giao dịch theo `category` (thang log VNĐ).

## 3. Tương quan giữa Tuổi bộ sưu tập (`collection_age_days`) và Tỷ lệ giảm giá (`discount_rate`)

- **Tập quan sát (`eda_correlation.json`)**: Toàn bộ **39,780** cặp giá trị hợp lệ trên giao dịch `COMPLETED` (0 giá trị khuyết).
- **Hệ số chính — Spearman**: `ρ = 0.0037` (`p-value = 0.4597`), cho thấy không có ý nghĩa thống kê ở mức α = 0.05 (|ρ| = 0.0037 ≈ 0): trong bộ dữ liệu 2025, không tồn tại mối tương quan đơn điệu rõ rệt giữa tuổi bộ sưu tập và tỷ lệ giảm giá.
- **Hệ số đối chiếu — Pearson**: `r = 0.0038` (`p-value = 0.4543`).
- **Lý do chọn Spearman làm chỉ số chính**: Chọn hệ số tương quan hạng Spearman làm thước đo chính vì biến discount_rate bị chặn trong đoạn [0, 1], có tỷ lệ lớn giá trị bằng 0 (không giảm giá), phân phối lệch không chuẩn và quan hệ giữa tuổi bộ sưu tập với tỷ lệ giảm giá có thể đơn điệu phi tuyến thay vì tuyến tính đều. Hệ số Pearson được tính kèm để đối chiếu. Trên thực tế dữ liệu, `discount_rate` nằm trong đoạn `[0.00, 0.27]`, có tới **6,141** giao dịch (15.44%) giảm giá đúng `0%` và độ lệch phân phối `skewness = 0.68`.
- **Giới hạn diễn giải tương quan (giá trị trùng / ties)**: Biến `discount_rate` chỉ có **11 mức giá trị rời rạc** trên `39,780` giao dịch `COMPLETED`, dẫn tới **39,780/39,780** bản ghi (100.00%) nằm trong các nhóm giá trị trùng và tỷ lệ cặp trùng đạt **14.74%**. Do hệ số Spearman gặp nhiều giá trị trùng (ties), việc `ρ = 0.0037` gần 0 (`p = 0.4597`) **chỉ có nghĩa là không có liên hệ đơn điệu đáng kể** giữa hai biến, **không phủ nhận mọi dạng quan hệ khác** (phi đơn điệu, theo ngưỡng hoặc quan hệ có điều kiện theo từng kênh/nhóm hàng).

## 4. Kiểm tra chi tiết 3 giao dịch doanh thu lớn nhất và ngoại lai điển hình (`eda_outliers_cases.csv`)

Toàn bộ `459` ngoại lai gắn cờ ở bước `data_prep` đều nằm trong miền nghiệp vụ hợp lệ. Bảng dưới đây kiểm tra từng quy tắc hợp lệ và so sánh với ngưỡng **`P99 = 4,636,000 VNĐ`** cho **3 giao dịch có doanh thu lớn nhất** (kèm 1 ví dụ `quantity` lớn khác biệt):

| Vai trò | `record_id` | Nguồn (`file:row`) | Trạng thái | `quantity` | `unit_price` (VNĐ) | `discount_rate` | `revenue` (VNĐ) | So với `P99` | Kiểm tra từng quy tắc hợp lệ | Kết luận & Lý do |
|---|---|---|---|---:|---:|---:|---:|---:|---|---|
| Top 1 doanh thu lớn nhất | `D06-004689` | `source_A.csv:2345` | `COMPLETED` | 210 | 758,100 | 3.0% | 154,424,970 | **33.31x P99** | Khóa/FK:PASS, Kênh/TT:PASS, SL>0 nguyên:PASS, Giá/Vốn>=0:PASS, GG[0,1]:PASS, Tuổi>=0:PASS, CT ROUND_HALF_UP:PASS | **giữ lại** — trong miền hợp lệ, giao dịch bán số lượng lớn đáp ứng mọi quy tắc nghiệp vụ, không loại ngoại lai chỉ vì lớn |
| Top 2 doanh thu lớn nhất | `D06-026571` | `source_A.csv:13286` | `COMPLETED` | 150 | 973,600 | 3.0% | 141,658,800 | **30.56x P99** | Khóa/FK:PASS, Kênh/TT:PASS, SL>0 nguyên:PASS, Giá/Vốn>=0:PASS, GG[0,1]:PASS, Tuổi>=0:PASS, CT ROUND_HALF_UP:PASS | **giữ lại** — trong miền hợp lệ, giao dịch bán số lượng lớn đáp ứng mọi quy tắc nghiệp vụ, không loại ngoại lai chỉ vì lớn |
| Top 3 doanh thu lớn nhất | `D06-021882` | `source_B.csv:10941` | `COMPLETED` | 150 | 858,800 | 8.0% | 118,514,400 | **25.56x P99** | Khóa/FK:PASS, Kênh/TT:PASS, SL>0 nguyên:PASS, Giá/Vốn>=0:PASS, GG[0,1]:PASS, Tuổi>=0:PASS, CT ROUND_HALF_UP:PASS | **giữ lại** — trong miền hợp lệ, giao dịch bán số lượng lớn đáp ứng mọi quy tắc nghiệp vụ, không loại ngoại lai chỉ vì lớn |
| Ví dụ quantity lớn (khác Top 3 doanh thu) | `D06-041159` | `source_A.csv:20580` | `COMPLETED` | 210 | 380,000 | 5.0% | 75,810,000 | **16.35x P99** | Khóa/FK:PASS, Kênh/TT:PASS, SL>0 nguyên:PASS, Giá/Vốn>=0:PASS, GG[0,1]:PASS, Tuổi>=0:PASS, CT ROUND_HALF_UP:PASS | **giữ lại** — trong miền hợp lệ, giao dịch bán số lượng lớn đáp ứng mọi quy tắc nghiệp vụ, không loại ngoại lai chỉ vì lớn |

## 5. Kiểm chứng 2 giả thuyết nghiệp vụ (`eda_hypotheses.json` — kết luận tính tự động bằng mã)

### Giả thuyết H1: Nhóm collection_age_days > 90 có discount_rate bình quân gia quyền theo doanh thu gốc cao hơn và biên lợi nhuận gộp thấp hơn nhóm <= 90.

| Nhóm `collection_age_days` | Số đơn `COMPLETED` | Doanh thu gốc (VNĐ) | Doanh thu ghi nhận (VNĐ) | Lợi nhuận gộp (VNĐ) | `discount_rate` bình quân gia quyền | Biên lợi nhuận gộp `SUM(g)/SUM(r)` |
|---|---:|---:|---:|---:|---:|---:|
| `> 90 ngày` | 30,694 | 64,443,209,400 | 59,414,926,267 | 28,243,020,107 | 7.80% | 47.54% |
| `<= 90 ngày` | 9,086 | 19,174,532,200 | 17,700,626,236 | 8,436,768,572 | 7.69% | 47.66% |
| **Chênh lệch (`>90` − `<=90`)** | +21,608 | +45,268,677,200 | +41,714,300,031 | +19,806,251,535 | **+0.12 điểm %** | **-0.13 điểm %** |

- **Số liệu kiểm chứng tổng hợp**: `n = 39,780`, `Spearman ρ = 0.0037` (`p = 0.4597`), giảm giá gia quyền `>90` vs `<=90` = `7.80%` vs `7.69%` (chênh **+0.12 điểm %**, `< 1 điểm %`), biên gộp `47.54%` vs `47.66%` (chênh **-0.13 điểm %**); kiểm định Mann-Whitney U: `p_discount = 0.3383`, `p_margin = 0.3104`.
- **Quy tắc ra quyết định bằng mã**: Nếu |Spearman rho| < 0.1 và p > 0.05 và |chênh lệch giảm giá bình quân gia quyền| < 1 điểm % -> KHÔNG ĐƯỢC ỦNG HỘ; nếu chênh lệch >= 1 điểm %, biên giảm và có ý nghĩa thống kê (p < 0.05) -> ĐƯỢC ỦNG HỘ.
- **Kết luận H1**: **KHÔNG ĐƯỢC ỦNG HỘ**.
- **Giới hạn H1**: So sánh hai nhóm chỉ phản ánh mối liên hệ quan sát trên dữ liệu lịch sử năm 2025 (dữ liệu giả lập), chưa kiểm soát đồng thời các yếu tố gây nhiễu như cơ cấu nhóm hàng (category), kênh bán (channel), mùa vụ Q3/Q4 và phân khúc khách hàng; tương quan không phải nhân quả.

### Giả thuyết H2: Giữa Q3 và Q4/2025, sự thay đổi lợi nhuận gộp đến từ cả mức giảm giá và cơ cấu nhóm hàng, không chỉ do khối lượng.

- **Phạm vi đối chiếu**: Cùng phạm vi **30 cửa hàng** ở cả Q3 và Q4/2025 (`same_store_scope=True`).
- **Tổng quan Q3 -> Q4/2025**: Doanh thu thay đổi **-433,655,047 VNĐ** (-2.20%, từ 19,677,736,686 lên 19,244,081,639 VNĐ); Lợi nhuận gộp thay đổi **-910,733,495 VNĐ** (-9.55%, từ 9,537,329,070 lên 8,626,595,575 VNĐ); Tỷ lệ giảm giá gia quyền thay đổi **+3.56 điểm %** (từ 6.89% lên 10.45%); Biên gộp tổng thay đổi **-3.64 điểm %** (từ 48.47% xuống 44.83%).

| Nhân tố phân rã cộng tính (`ΔGP = Q4 - Q3`) | Tác động (VNĐ) | Tỷ lệ so với `ΔGP` |
|---|---:|---:|
| 1. Hiệu ứng tổng khối lượng (`Volume`) | +226,897,790 | -24.91% |
| 2. Hiệu ứng cơ cấu nhóm hàng (`Category Mix`) | -16,165,172 | +1.77% |
| 3. Hiệu ứng thay đổi mức giảm giá (`Discount`) | -764,433,716 | +83.94% |
| 4. Hiệu ứng đơn giá gốc, giá vốn & làm tròn (`Price/Cost Residual`) | -357,032,397 | +39.20% |
| **Tổng đối soát (`1 + 2 + 3 + 4`)** | **-910,733,495** | **100.00%** |

#### Chi tiết Q3 vs Q4/2025 theo từng nhóm hàng (`category`)

| Nhóm hàng | Tỷ trọng SL Q3 -> Q4 | Giảm giá gia quyền Q3 -> Q4 | Biên gộp Q3 -> Q4 | Lợi nhuận gộp Q3 (VNĐ) | Lợi nhuận gộp Q4 (VNĐ) | `ΔGP` (VNĐ) |
|---|---:|---:|---:|---:|---:|---:|
| `ACCESSORY` | 24.01% -> 22.84% (-1.17 điểm %) | 6.99% -> 10.56% (+3.57 điểm %) | 48.46% -> 44.82% (-3.63 điểm %) | 2,295,351,296 | 1,966,320,800 | -329,030,496 |
| `BOTTOM` | 25.13% -> 23.49% (-1.64 điểm %) | 6.84% -> 10.47% (+3.62 điểm %) | 48.55% -> 44.67% (-3.88 điểm %) | 2,409,171,550 | 2,062,835,611 | -346,335,939 |
| `DRESS` | 24.88% -> 21.96% (-2.92 điểm %) | 6.75% -> 10.29% (+3.54 điểm %) | 48.46% -> 45.04% (-3.42 điểm %) | 2,405,100,692 | 1,937,867,656 | -467,233,036 |
| `TOP` | 25.98% -> 31.71% (+5.73 điểm %) | 6.97% -> 10.48% (+3.51 điểm %) | 48.40% -> 44.80% (-3.61 điểm %) | 2,427,705,532 | 2,659,571,508 | +231,865,976 |

- **Quy tắc ra quyết định bằng mã**: Nếu tỷ trọng |hiệu ứng giảm giá| / |ΔGP| >= 5% và |hiệu ứng cơ cấu nhóm hàng| / |ΔGP| >= 1% -> ĐƯỢC ỦNG HỘ; ngược lại -> KHÔNG ĐƯỢC ỦNG HỘ.
- **Kết luận H2**: **ĐƯỢC ỦNG HỘ** — Trong phép phân rã kế toán cho tổng biến động lợi nhuận gộp **-910,733,495 VNĐ**, phần lớn biến động được giải thích bởi hiệu ứng giảm giá (**-764,433,716 VNĐ**, tương đương `83.9%` quy mô `|ΔGP|`) cùng hiệu ứng cơ cấu nhóm hàng (**-16,165,172 VNĐ**, `1.8%` quy mô `|ΔGP|`) và giá/vốn (**-357,032,397 VNĐ**), trong khi hiệu ứng khối lượng ở chiều ngược lại (`+226,897,790 VNĐ`).
- **Giới hạn H2**: Phân rã cộng tính là phép kế toán theo thứ tự (khối lượng -> cơ cấu -> đơn giá/giảm giá), không chứng minh quan hệ nhân quả; chỉ có dữ liệu năm 2025 (dữ liệu giả lập), chưa ước lượng độ co giãn cầu theo giá và chưa tách đồng thời tương tác với kênh bán (channel).
