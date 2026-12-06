# Báo cáo Kiểm thử Tự động (`pytest`) — DA301 Đề 06 (Sắc Việt)

> Sinh tự động từ hook `pytest_sessionfinish` trong `tests/conftest.py` lúc `2026-12-06T09:45:00.274098+00:00`. Nhật ký đầy đủ lưu tại `logs/pytest_output.txt`.

- **Tổng số ca kiểm thử**: `14`
- **Số ca Đạt**: `14/14` (`exitstatus = 0`)

## 1. Bảng kết quả từng ca kiểm thử

| Mã | Tên test | Đầu vào | Kết quả kỳ vọng | Kết quả thực tế | Thời gian (s) | Kết luận | Bằng chứng (file / log) |
|---|---|---|---|---|---:|---|---|
| `TC-01` | `01_normalization` | store_id=" u012 ", channel="web ", unit_price="1,234,500", ngày "15/08/2025" & "2025-08-20" | Chuẩn hóa -> U012, WEB, 1234500, 2025-08-15 & 2025-08-20; clean=2 | store=U012, ch=WEB, price=1234500, dates=2025-08-15/2025-08-20 | 0.040 | **Đạt** | `tests/test_pipeline.py::test_01_normalization`, `logs/pytest_output.txt` |
| `TC-02` | `02_exact_duplicates` | 3 dòng cùng record_id=T-DUP-01 nội dung nghiệp vụ tương đương (khác định dạng chuỗi/ngày) | Giữ 1 bản đầu vào clean.csv, 2 bản sau vào duplicates.csv | raw=3, clean=1, duplicates=2 | 0.036 | **Đạt** | `tests/test_pipeline.py::test_02_exact_duplicates`, `logs/pytest_output.txt` |
| `TC-03` | `03_conflicting_duplicates` | 2 dòng cùng record_id=T-CONF-01 nhưng quantity khác nhau (2 vs 9) | Cách ly cả 2 dòng với CONFLICTING_DUPLICATE; orchestrator trả NEEDS_HUMAN_REVIEW và giữ outputs/state cũ | status=NEEDS_HUMAN_REVIEW, gate=G2, isolated=2 dòng | 0.040 | **Đạt** | `tests/test_pipeline.py::test_03_conflicting_duplicates`, `logs/pytest_output.txt` |
| `TC-04` | `04_quarantine_all_error_types` | 1 dòng hợp lệ + 16 dòng lỗi phủ đủ mọi quy tắc (thiếu khóa, 3 FK, ngày 2025-02-30/rỗng, not_available, qty=0/2.5, giá/vốn âm, disc=1.2, status/channel lạ, tuổi âm) | clean=1, quarantine=16; mỗi dòng cách ly có đủ source_file, source_row và đúng mã reason | clean=1, quarantine=16, đủ 16/16 mã reason & dấu vết nguồn | 0.038 | **Đạt** | `tests/test_pipeline.py::test_04_quarantine_all_error_types`, `logs/pytest_output.txt` |
| `TC-05` | `05_valid_outliers_retained` | 30 giao dịch thường (qty 1..3) + 1 giao dịch lớn hợp lệ T-BIG-VALID (qty=120, rev=108.000.000) | Không xóa T-BIG-VALID; giữ đủ 31 dòng sạch, gắn is_outlier=True và xuất outliers.csv | clean=31, T-BIG-VALID is_outlier=True, outliers_csv=1 | 0.044 | **Đạt** | `tests/test_pipeline.py::test_05_valid_outliers_retained`, `outputs/outliers.csv` |
| `TC-06` | `06_events_join_invariants` | 1 đơn sạch có 3 events, 1 đơn sạch 0 events, 1 đơn cách ly có 1 event | clean=2, SUM(rev)=1.500.000 bất biến; event_count=0 -> mean rỗng; không kéo đơn cách ly lại | rows=2, rev=1500000, none_mean='', quar_in_clean=False | 0.044 | **Đạt** | `tests/test_pipeline.py::test_06_events_join_invariants`, `logs/pytest_output.txt` |
| `TC-07` | `07_kpi_rounding_status_safediv_margin` | 10.5 & 0.5 VND, CANCELLED/RETURNED, safe_div(100,0), 3 đơn biên khác nhau (SUM(g)/SUM(r) vs mean) | 10.5->11, 0.5->1, CANC/RET r=c=0, safe_div=None, gross_margin=207/1012=20.45% | r1=11, r2=1, CANC/RET=0, margin=20.45% | 0.115 | **Đạt** | `tests/test_pipeline.py::test_07_kpi_rounding_status_safediv_margin`, `logs/pytest_output.txt` |
| `TC-08` | `08_replay_idempotency` | state/ hợp lệ (45.120 dòng) + replay_batch.csv (1.050 dòng) chạy 2 lần độc lập + nạp lặp liên tiếp | Khớp SHA-256 tập khóa & SUM(r), +1.000 mới, 50 cũ không nhân đôi, 2026-01 target=NA | after=46,120, rev=78,807,994,740 (L1==L2==seq), 2026-01=NO_TARGET | 12.380 | **Đạt** | `outputs/replay_result.json`, `outputs/replay_report.md` |
| `TC-09` | `09_missing_column_schema_guard` | source_A.csv bị xóa cột bắt buộc discount_rate | Ném SchemaError, orchestrator dừng tại G1, hash toàn bộ outputs/ & state/ cũ không đổi | SchemaError=True, gate=G1, hashes_identical=True (7 files) | 0.079 | **Đạt** | `tests/test_pipeline.py::test_09_missing_column_preserves_outputs_and_state`, `logs/pytest_output.txt` |
| `TC-10` | `10_real_data_reconciliation_48480` | Toàn bộ dữ liệu thật De_06 (source_A 24.000 + source_B 24.480 = 48.480 dòng) | raw(48.480) == clean + quarantine + duplicate, 3 tập rời nhau hoàn toàn | 48,480 == 45,120 + 2,880 + 480 (giao nhau = 0) | 0.112 | **Đạt** | `outputs/reconciliation.json`, `verify/ket_qua_kiem_tra.md` (Mục 1) |
| `TC-11` | `11_decomposition_sums_match_delta` | outputs/diag_decomp_{category,channel,region,segment}.csv trên Q3 vs Q4/2025 | Tổng ΔGP từng chiều == ΔGP tổng (-910,733,495 VNĐ) và tổng cơ chế khớp từng nhóm | category=-910,733,495, channel=-910,733,495, region=-910,733,495, segment=-910,733,495 | 0.009 | **Đạt** | `outputs/diag_decomp_{category,channel}.csv`, `verify/ket_qua_kiem_tra.md` (Mục 6) |
| `TC-12` | `12_independent_kpi_check` | outputs/clean.csv + data/raw/targets.csv tính độc lập bằng csv+Decimal & DuckDB SQL | 3 KPI (SUM(r), SUM(g), target_attainment_rate) và 360 ô (month,store) khớp lệch 0 | SUM(r)=77,115,552,503, SUM(g)=36,679,788,679, att=0.9641063723 (diff=0) | 0.423 | **Đạt** | `tests/independent_kpi_check.py`, `verify/ket_qua_kiem_tra.md` (Mục 5) |
| `TC-13` | `13_kpi_join_targets_and_na_handling` | 2 đơn cùng (2025-08,U012) nối target 5M; (2025-08,U001) target=0; (2026-01,U012) không có target | Không nhân đôi target (5M giữ nguyên), target=0 -> NA, thiếu target 2026-01 -> NO_TARGET, SUM(r)=4M bất biến | U012_tgt=5,000,000 (att=50%), U001=NA_ZERO_TARGET, 2026-01=NO_TARGET, SUM(r)=4,000,000 | 0.100 | **Đạt** | `tests/test_pipeline.py::test_13_kpi_join_targets_and_missing_target_na`, `logs/pytest_output.txt` |
| `TC-14` | `test_api_end_to_end_flow` | FastAPI TestClient gọi đủ 8 luồng: /api/health, /api/validate-builtin, /api/run (De_06), /api/upload (thiếu cột discount_rate) -> /api/run lỗi G1, /api/replay, /api/download & /api/download-zip, /api/logs | Chạy thật qua agent/orchestrator & skills; G1-G4 Đạt (45.120 dòng sạch, 9 biểu đồ PNG); upload thiếu cột dừng ở G1 và bảo toàn kết quả hợp lệ cũ; replay OK không trùng khóa; ZIP đủ artifact & logs | status=SUCCESS (45,120 clean, 9 charts); thiếu cột failed_gate=G1 & preserved=True; replay=OK; ZIP hợp lệ; logs=7 dòng | 25.998 | **Đạt** | `tests/test_api.py::test_api_end_to_end_flow`, `api/index.py`, `logs/pytest_output.txt` |

## 2. Bảng đối chiếu Chính vs Kiểm tra độc lập (6 KPI — trích từ `verify/ket_qua_kiem_tra.md`)

> Nguồn độc lập không import `skills/` hoặc `agent/`: `verify/independent_check.py`, `verify/ket_qua_kiem_tra.md`, `verify/independent_check_output.txt`.

| KPI | Chính (`outputs/kpi_overall.csv`) | Độc lập (DuckDB SQL) | Chênh lệch | Kết luận |
|---|---:|---:|---:|---|
| `total_revenue` | `77,115,552,503` | `77,115,552,503` | `0` | **ĐẠT** |
| `total_gross_profit` | `36,679,788,679` | `36,679,788,679` | `0` | **ĐẠT** |
| `gross_margin` | `0.4756470970` | `0.4756470970` | `0.00e+00` | **ĐẠT** |
| `avg_completed_order_value` | `1938550.8422071394` | `1938550.8422071394` | `0.00e+00` | **ĐẠT** |
| `target_attainment_rate` | `0.9641063723` | `0.9641063723` | `0.00e+00` | **ĐẠT** |
| `exchange_request_rate` | `0.7473604827` | `0.7473604827` | `0.00e+00` | **ĐẠT** |

## 3. Bảng thời gian 2 lần chạy Replay & Bằng chứng không tăng trùng khóa

> Nguồn dữ liệu tự động: `outputs/replay_result.json` & `outputs/replay_report.md` (tái sử dụng `skills.data_prep.run_data_prep (zero separate thresholds)`).

| Lần chạy (trên cùng dữ liệu `state/` gốc + `replay_batch.csv`) | Thời gian (s) | Số dòng trước → sau | Số khóa `record_id` duy nhất | Có trùng khóa sau upsert? | Thêm mới / Upsert đã có | Tổng doanh thu `SUM(r)` (VNĐ) | SHA-256 tập khóa `record_id` |
|---|---:|---:|---:|---|---|---:|---|
| **Lần chạy 1** (Bản sao tạm 1) | `4.3034s` | 45,120 → 46,120 | 46,120 | `KHÔNG` | `+1,000` / `50` | `78,807,994,740` | `e135e00a132ccb8f...` |
| **Lần chạy 2** (Bản sao tạm 2) | `3.8981s` | 45,120 → 46,120 | 46,120 | `KHÔNG` | `+1,000` / `50` | `78,807,994,740` | `e135e00a132ccb8f...` |
| **Nạp lặp liên tiếp** (`state + replay + replay`) | `4.1060s` | 46,120 → 46,120 | 46,120 | `KHÔNG` | `+0` / `1,050` | `78,807,994,740` | `e135e00a132ccb8f...` |

- **Bằng chứng không tăng trùng khóa & bất biến**: `same_record_id_set = True`, `zero_duplicate_keys = True`, `same_total_revenue = True`, `exact_1000_new_and_50_existing = True`, `historical_state_and_kpis_untouched = True`.
- **Kiểm tra tháng `2026-01` (không có chỉ tiêu & sự kiện)**: `target_attainment_rate = NA` (`target_status = NO_TARGET`), `events_count_nonzero_rows = 0`, `event_score_mean_nonempty_rows = 0`.
