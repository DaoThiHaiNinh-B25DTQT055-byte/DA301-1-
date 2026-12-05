# Skill: `diagnose`

## 1. Mục tiêu
Chẩn đoán chuyên sâu thay đổi lợi nhuận gộp giữa Quý III (`07–09/2025`) và Quý IV (`10–12/2025`) của Chuỗi Sắc Việt trên cùng phạm vi cửa hàng, trả lời trực tiếp câu hỏi trọng tâm về vai trò của từng **nhóm hàng (`category`)**, **kênh bán (`channel`)**, **mức giảm giá (`discount_rate`)** và **tuổi bộ sưu tập (`<= 90` vs `> 90` ngày)**, kèm 3 biểu đồ PNG và báo cáo `outputs/insights.md` (3 insight số liệu thật + 2 hành động khuyến nghị).

## 2. Input
- `clean_path`: đường dẫn tới `outputs/clean.csv`.
- `out_dir`: thư mục ghi kết quả (mặc định `outputs/`).

## 3. Output
- `outputs/diag_q3_q4_overall.csv`: so sánh Q3 vs Q4 (`Δ = Q4 - Q3`, `% = safe_div(Δ, Q3)`) cho doanh thu, lợi nhuận gộp, biên gộp, số giao dịch `COMPLETED`, `discount_rate` bình quân gia quyền, tỷ lệ đổi hàng.
- `outputs/diag_decomp_category.csv`, `outputs/diag_decomp_channel.csv` (bắt buộc), cùng `outputs/diag_decomp_region.csv`, `outputs/diag_decomp_segment.csv` (bổ sung): phân rã `ΔGP` từng chiều không giao nhau kèm phân tách cơ chế `Volume` (`ScaleVolume + ShareMix`), `Discount`, `PriceCostMix` (`Price + Cost + Rounding`).
- `outputs/diag_collection_age.csv`: so sánh đa chiều `<= 90` vs `> 90` ngày (cả năm 2025, Q3 và Q4) trên số đơn, doanh thu, lợi nhuận gộp, biên gộp, lợi nhuận/đơn, giảm giá gia quyền và tỷ lệ đổi hàng.
- `outputs/diag_hypotheses_q3_q4.json`: kiểm chứng H1 & H2 ở cấp Q3 vs Q4 kèm kết luận và giới hạn.
- Biểu đồ PNG (`160 dpi`, tiếng Việt, đơn vị VNĐ):
  - `outputs/charts/waterfall_category.png`
  - `outputs/charts/waterfall_channel.png`
  - `outputs/charts/collection_age_compare.png`
- `outputs/insights.md`: 3 insight dẫn số thật bằng `f-string` từ tệp kết quả + 2 hành động khuyến nghị (đối tượng, cách thực hiện, KPI theo dõi, giới hạn; không suy diễn nhân quả từ tương quan).
- Ghi log vào `logs/run_log.jsonl`.

## 4. Cách gọi

### Từ Python
```python
from skills.diagnose import run_diagnose

res = run_diagnose("outputs/clean.csv", "outputs")
```

### Từ dòng lệnh
```powershell
.venv\Scripts\python.exe skills/diagnose.py
```

## 5. Điều kiện kiểm tra
1. So sánh Q3 và Q4 thực hiện trên tập cửa hàng giao nhau (`common_stores`, đủ 30/30 cửa hàng năm 2025).
2. Với **từng chiều độc lập** (`category`, `channel`, `region`, `segment`), `SUM(delta_gp) == total_delta_gp` tuyệt đối (tới từng VNĐ) và tổng tỷ trọng đóng góp = `100%`; tuyệt đối không cộng đóng góp giữa hai chiều khác nhau.
3. Với **từng nhóm `k`**, tổng 3 hiệu ứng cơ chế (`volume_effect + discount_effect + price_cost_mix_effect`) khớp `delta_gp_k` (sai số < 1 VNĐ).
4. Mọi số trong `outputs/insights.md` đều được đọc tự động từ các tệp CSV/JSON trong `outputs/`.
