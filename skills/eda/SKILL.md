# Skill: `eda`

## 1. Mục tiêu
Thực hiện phân tích khám phá dữ liệu (EDA) hoàn toàn bằng mã Python (`Decimal`, `pandas`, `numpy`, `scipy`, `matplotlib`) trên bảng sạch `outputs/clean.csv` của Đề 06 (Chuỗi Sắc Việt): thống kê mô tả doanh thu/giao dịch `COMPLETED` (`ddof=1`), sinh 6 biểu đồ PNG chuẩn tiếng Việt (160 dpi), kiểm định tương quan `collection_age_days` vs `discount_rate` (Spearman + Pearson), kiểm toán chi tiết ngoại lai lớn nhất, kiểm chứng 2 giả thuyết H1 & H2 và xuất báo cáo `outputs/eda_narrative.md` bằng f-string truy xuất trực tiếp từ tệp kết quả.

## 2. Điều kiện tiên quyết (Precondition Guard)
- **Chỉ chạy khi `reconciliation.json` tồn tại và xác nhận khớp tuyệt đối** (`status == "OK"`, `reconciled == True`, và `raw_rows == clean_rows + quarantine_rows + duplicate_rows`).
- Nếu không đạt -> raise `ReconciliationGuardError`, ghi log `FAILED_PRECONDITION` vào `logs/run_log.jsonl` và dừng ngay.

## 3. Input
- `clean_path`: đường dẫn tới `outputs/clean.csv` (kèm `reconciliation.json` trong cùng thư mục hoặc trong `out_dir`).
- `out_dir`: thư mục ghi kết quả (mặc định `outputs/`).

## 4. Output
- `outputs/eda_revenue_stats.csv`: `n`, `mean`, `median`, `std` (`sample, ddof=1`), `cv`, `skewness`, `min`, `p25`, `p75`, `iqr`, `p90`, `p99`, `max`, `sum_revenue`, `sum_gross_profit` trên tập `COMPLETED`.
- `outputs/eda_correlation.json`: Spearman `rho`/`p_value`, Pearson `r`/`p_value`, `n_valid_pairs`, chẩn đoán phân phối và lý do chọn Spearman.
- `outputs/eda_outliers_cases.csv`: 2 giao dịch doanh thu lớn nhất + 1 ví dụ `quantity` lớn khác biệt, kiểm tra đầy đủ từng quy tắc hợp lệ và kết luận `"giữ lại"`.
- `outputs/eda_hypotheses.json`: số liệu kiểm chứng, kiểm định, phân rã cộng tính `ΔGP` Q3→Q4, kết luận và giới hạn cho H1 và H2.
- `outputs/charts/` (6 tệp PNG, 160 dpi, tiêu đề tiếng Việt, đơn vị VNĐ):
  1. `01a_histogram_doanh_thu_linear.png`
  2. `01b_histogram_doanh_thu_log.png`
  3. `02_xu_huong_thang_2025.png`
  4. `03_co_cau_category_channel.png`
  5. `04_scatter_tuoi_bst_vs_giam_gia.png`
  6. `05_boxplot_doanh_thu_category.png`
- `outputs/eda_narrative.md`: báo cáo diễn giải số liệu thật tạo hoàn toàn bằng code (`f-string`) đọc từ các tệp kết quả ở trên.
- Ghi thêm 1 dòng log vào `logs/run_log.jsonl`.

## 5. Cách gọi

### Từ Python
```python
from skills.eda import run_eda

res = run_eda("outputs/clean.csv", "outputs")
```

### Từ dòng lệnh
```powershell
.venv\Scripts\python.exe skills/eda.py
```

## 6. Điều kiện kiểm tra
1. `ReconciliationGuardError` được kích hoạt khi `reconciliation.json` thiếu hoặc `reconciled=False`.
2. `std` dùng `ddof=1` và ghi rõ trong cả `eda_revenue_stats.csv` lẫn `eda_narrative.md`.
3. Phân rã cộng tính H2 (`volume + category_mix + discount + price_cost_residual`) và tổng `delta_gp` theo `category` đều khớp chính xác `GP_Q4 - GP_Q3`.
4. Tất cả ≥ 5 tệp PNG trong `outputs/charts/` tồn tại, không lỗi font tiếng Việt và đạt `>= 150 dpi`.
5. Mọi con số trong `outputs/eda_narrative.md` đều được đọc tự động từ các tệp JSON/CSV trong `outputs/`.
