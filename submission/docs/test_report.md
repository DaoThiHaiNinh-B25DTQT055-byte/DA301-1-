# Báo cáo Kiểm thử Tự động (`pytest`) — DA301 Đề 06 (Sắc Việt)

> Sinh tự động từ hook `pytest_sessionfinish` trong `tests/conftest.py` lúc `2026-12-05T17:32:34.119268+00:00`. Nhật ký đầy đủ lưu tại `logs/pytest_output.txt`.

- **Tổng số ca kiểm thử**: `12`
- **Số ca Đạt**: `12/12` (`exitstatus = 0`)

| STT | Test | Đầu vào | Kết quả kỳ vọng | Kết quả thực tế | Thời gian (s) | Kết luận |
|---:|---|---|---|---|---:|---|
| 1 | `01_normalization` | store_id=" u012 ", channel="web ", unit_price="1,234,500", ngày "15/08/2025" & "2025-08-20" | Chuẩn hóa -> U012, WEB, 1234500, 2025-08-15 & 2025-08-20; clean=2 | store=U012, ch=WEB, price=1234500, dates=2025-08-15/2025-08-20 | 0.190 | **Đạt** |
| 2 | `02_exact_duplicates` | 3 dòng cùng record_id=T-DUP-01 nội dung nghiệp vụ tương đương (khác định dạng chuỗi/ngày) | Giữ 1 bản đầu vào clean.csv, 2 bản sau vào duplicates.csv | raw=3, clean=1, duplicates=2 | 0.123 | **Đạt** |
| 3 | `03_conflicting_duplicates` | 2 dòng cùng record_id=T-CONF-01 nhưng quantity khác nhau (2 vs 9) | Cách ly cả 2 dòng với CONFLICTING_DUPLICATE; orchestrator trả NEEDS_HUMAN_REVIEW và giữ outputs/state cũ | status=NEEDS_HUMAN_REVIEW, gate=G2, isolated=2 dòng | 0.188 | **Đạt** |
| 4 | `04_quarantine_all_error_types` | 1 dòng hợp lệ + 8 dòng lỗi (thiếu khóa, sai FK, 2025-02-30, not_available, qty=0, tiền âm, disc=1.2, status lạ) | clean=1, quarantine=8; mỗi dòng cách ly có đủ source_file, source_row và reason chính xác | clean=1, quarantine=8, đủ 8/8 mã reason và dấu vết | 0.110 | **Đạt** |
| 5 | `05_valid_outliers_retained` | 30 giao dịch thường (qty 1..3) + 1 giao dịch lớn hợp lệ T-BIG-VALID (qty=120, rev=108.000.000) | Không xóa T-BIG-VALID; giữ đủ 31 dòng sạch, gắn is_outlier=True và xuất outliers.csv | clean=31, T-BIG-VALID is_outlier=True, outliers_csv=1 | 0.122 | **Đạt** |
| 6 | `06_events_join_invariants` | 1 đơn sạch có 3 events, 1 đơn sạch 0 events, 1 đơn cách ly có 1 event | clean=2, SUM(rev)=1.500.000 bất biến; event_count=0 -> mean rỗng; không kéo đơn cách ly lại | rows=2, rev=1500000, none_mean='', quar_in_clean=False | 0.127 | **Đạt** |
| 7 | `07_kpi_rounding_status_safediv_margin` | 10.5 & 0.5 VND, CANCELLED/RETURNED, safe_div(100,0), 3 đơn biên khác nhau (SUM(g)/SUM(r) vs mean) | 10.5->11, 0.5->1, CANC/RET r=c=0, safe_div=None, gross_margin=207/1012=20.45% | r1=11, r2=1, CANC/RET=0, margin=20.45% | 0.335 | **Đạt** |
| 8 | `08_replay_idempotency` | state/ hợp lệ (45.120 dòng) + replay_batch.csv (1.050 dòng) chạy 2 lần độc lập + nạp lặp liên tiếp | Khớp SHA-256 tập khóa & SUM(r), +1.000 mới, 50 cũ không nhân đôi, 2026-01 target=NA | after=46,120, rev=78,807,994,740 (L1==L2==seq), 2026-01=NO_TARGET | 12.352 | **Đạt** |
| 9 | `09_missing_column_schema_guard` | source_A.csv bị xóa cột bắt buộc discount_rate | Ném SchemaError, orchestrator dừng tại G1, hash toàn bộ outputs/ & state/ cũ không đổi | SchemaError=True, gate=G1, hashes_identical=True (7 files) | 0.323 | **Đạt** |
| 10 | `10_real_data_reconciliation_48480` | Toàn bộ dữ liệu thật De_06 (source_A 24.000 + source_B 24.480 = 48.480 dòng) | raw(48.480) == clean + quarantine + duplicate, 3 tập rời nhau hoàn toàn | 48,480 == 45,120 + 2,880 + 480 (giao nhau = 0) | 0.165 | **Đạt** |
| 11 | `11_decomposition_sums_match_delta` | outputs/diag_decomp_{category,channel,region,segment}.csv trên Q3 vs Q4/2025 | Tổng ΔGP từng chiều == ΔGP tổng (-910,733,495 VNĐ) và tổng cơ chế khớp từng nhóm | category=-910,733,495, channel=-910,733,495, region=-910,733,495, segment=-910,733,495 | 0.011 | **Đạt** |
| 12 | `12_independent_kpi_check` | outputs/clean.csv + data/raw/targets.csv tính độc lập bằng csv+Decimal & DuckDB SQL | 3 KPI (SUM(r), SUM(g), target_attainment_rate) và 360 ô (month,store) khớp lệch 0 | SUM(r)=77,115,552,503, SUM(g)=36,679,788,679, att=0.9641063723 (diff=0) | 0.432 | **Đạt** |
