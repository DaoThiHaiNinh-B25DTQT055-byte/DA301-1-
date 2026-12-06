# Kết quả Kiểm tra Độc lập — DA301 Đề 06 (Chuỗi Sắc Việt)

> Thực thi tự động bởi `verify/independent_check.py` lúc `2026-12-06T09:35:59.844964+00:00` (TUYỆT ĐỐI KHÔNG import `skills/` hay `agent/`; chỉ dùng `csv`, `decimal`, `duckdb`, `scipy`). Log terminal lưu tại `verify/independent_check_output.txt`.

- **Tổng số mục kiểm tra**: `8`
- **Số mục ĐẠT**: `8/8`

| Mục | Kiểm tra | Kỳ vọng | Thực tế | Kết luận |
|---:|---|---|---|---|
| 1 | Đối soát phân hoạch 48.480 và đếm record_id trùng độc lập | raw=48.480 == clean+quarantine+duplicates, giao nhau=0, hợp==raw, trùng độc lập==len(duplicates) | raw=48,480; clean=45,120 + quar=2,880 + dup=480 = 48,480; giao=(cq:0, cd:0, qd:0); union==raw:True; trùng độc lập=480 vs duplicates.csv=480 | **ĐẠT** |
| 2 | Kiểm tra 0 vi phạm quy tắc trên toàn bộ clean.csv | 0 vi phạm (khóa rỗng, FK, quantity, tiền âm, discount, ngày, status/channel, trùng record_id) | Tổng vi phạm = 0 trên 45,120 dòng sạch (chi tiết: {}) | **ĐẠT** |
| 3 | Đối chiếu mẫu ngẫu nhiên 30 dòng quarantine.csv (seed=202506) với dữ liệu gốc | 30/30 dòng (100,0%) có lý do cách ly khớp hoàn toàn với quy tắc kiểm tra độc lập | Khớp 30/30 (100.0%) | **ĐẠT** |
| 4 | Tính lại revenue bằng Decimal ROUND_HALF_UP toàn bộ COMPLETED và kiểm tra biên 0,5 | 0 dòng lệch, tổng khớp kpi_overall.csv (77,115,552,503 VNĐ), mọi ca 0,5 làm tròn LÊN | Tổng độc lập = 77,115,552,503 VNĐ (lệch = 0); dòng lệch = 0; non-COMPLETED != 0 = 0; số dòng phần thập phân đúng 0,5 = 0 (số dòng có phần thập phân khác 0 = 0; vì toàn bộ unit_price là bội số 100 VNĐ và discount_rate tối đa 2 chữ số thập phân nên tích luôn nguyên VNĐ) | **ĐẠT** |
| 5 | Tính lại 6 KPI bằng DuckDB SQL (Chính vs Độc lập vs Chênh lệch) | Cả 6 KPI khớp tuyệt đối (tiền lệch 0; tỷ lệ lệch <= 1e-12) | 6/6 KPI khớp hoàn toàn qua DuckDB SQL | **ĐẠT** |
| 6 | Q3 vs Q4: tính lại GP từng quý, Δ và tổng Δ theo 4 chiều (category, channel, region, segment) | GP_Q3=9,537,329,070, GP_Q4=8,626,595,575, Δ=-910,733,495; 4 chiều khớp từng nhóm & khớp Δ tổng | Độc lập: GP_Q3=9,537,329,070, GP_Q4=8,626,595,575, Δ=-910,733,495 (30 CH); category: sum=-910,733,495 (match_groups=True); channel: sum=-910,733,495 (match_groups=True); region: sum=-910,733,495 (match_groups=True); segment: sum=-910,733,495 (match_groups=True) | **ĐẠT** |
| 7 | EDA: tính lại n, mean, median, std (ddof=1), min, max, P25, P75 & Spearman, Pearson, n cặp | 13/13 chỉ số EDA khớp outputs/eda_revenue_stats.csv & eda_correlation.json | 13/13 khớp \| n=39,780, mean=1,938,550.84, median=1,668,960.00, std=2,869,419.60, P25=930,240, P75=2,510,280, Spearman ρ=0.003707 (p=0.4597), Pearson r=0.003751 | **ĐẠT** |
| 8 | Bảng chất lượng trước/sau (quality_report.csv) khớp với reconciliation.json | 11/11 điều kiện đối chiếu giữa quality_report.csv và reconciliation.json khớp | 11/11 khớp (raw=48,480, clean=45,120, quar=2,880, dup=480, outliers=459) | **ĐẠT** |

## Chi tiết Mục 5: Đối chiếu 6 KPI bằng DuckDB SQL

| KPI | Chính (`outputs/kpi_overall.csv`) | Độc lập (DuckDB SQL) | Chênh lệch | Kết luận |
|---|---:|---:|---:|---|
| `total_revenue` | `77,115,552,503` | `77,115,552,503` | `0` | **ĐẠT** |
| `total_gross_profit` | `36,679,788,679` | `36,679,788,679` | `0` | **ĐẠT** |
| `gross_margin` | `0.4756470970` | `0.4756470970` | `0.00e+00` | **ĐẠT** |
| `avg_completed_order_value` | `1938550.8422071394` | `1938550.8422071394` | `0.00e+00` | **ĐẠT** |
| `target_attainment_rate` | `0.9641063723` | `0.9641063723` | `0.00e+00` | **ĐẠT** |
| `exchange_request_rate` | `0.7473604827` | `0.7473604827` | `0.00e+00` | **ĐẠT** |
