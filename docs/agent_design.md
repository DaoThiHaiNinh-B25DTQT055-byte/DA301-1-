# Thiết kế Kiến trúc Data Analytics Agent — DA301 Đề 06 (Chuỗi Sắc Việt)

## 1. Mục tiêu & Nguyên tắc vận hành

Data Analytics Agent được thiết kế để trả lời câu hỏi nghiệp vụ cốt lõi:

> **"Các nhóm hàng và kênh bán đóng góp thế nào vào thay đổi lợi nhuận gộp giữa quý III và quý IV/2025 khi mức giảm giá thay đổi?"**

Nguyên tắc cứng trong toàn bộ hệ thống:
- **Zero-LLM Arithmetic**: 100% phép tính chạy bằng mã Python 3.11 (`decimal.Decimal` với `ROUND_HALF_UP`, `pandas`, `numpy`, `scipy`, `matplotlib`, `duckdb`). Tuyệt đối không đưa dữ liệu dòng vào prompt LLM để tính.
- **Full-Data Processing**: Xử lý toàn bộ `48.480` dòng lịch sử (không lấy mẫu).
- **Atomic Staging & Commit**: Toàn bộ đầu ra chạy trong thư mục tạm `.outputs_staging_<run_id>` và `.state_staging_<run_id>`; chỉ đổi tên nguyên tử sang `outputs/` và `state/` khi tất cả 4 bước và 4 chốt kiểm tra (`G1`–`G4`) đều `PASS`. Nếu bất kỳ chốt nào dừng hoặc lỗi, kết quả hợp lệ trước đó trong `outputs/` và `state/` được bảo toàn nguyên vẹn.
- **Traceability & Auditability**: Mọi con số trong báo cáo Markdown đều được tạo tự động bằng mã (`f-string`) đọc từ CSV/JSON trong `outputs/`, và mọi lần chạy đều ghi vào `logs/run_log.jsonl`.

---

## 2. Sơ đồ kiến trúc tổng thể (Mermaid)

```mermaid
flowchart TD
    IN["Dữ liệu đầu vào chỉ đọc (data/raw/: source_A, source_B, schema_mapping, units, items, parties, events, targets, context)"]
    ORCH["Orchestrator (agent/orchestrator.py: run_pipeline)"]
    G1{"Chốt G1: Kiểm tra Schema (12 cột source_A/B + danh mục + targets/context)"}
    PREP["Skill 1: skills/data_prep.py (Đọc CSV, chuẩn hóa, khử trùng, cách ly, Decimal ROUND_HALF_UP, ngoại lai, nối danh mục & events)"]
    G2{"Chốt G2: Đối soát raw = clean + quarantine + duplicate & 0 CONFLICTING_DUPLICATE"}
    EDA["Skill 2: skills/eda.py (Thống kê ddof=1, 6 biểu đồ PNG, Spearman/Pearson, kiểm toán ngoại lai, H1/H2, eda_narrative.md)"]
    KPI["Skill 3: skills/kpi.py (Tổng hợp month+store trước khi nối targets/context, 6 KPI chuẩn, safe_div, kpi_definitions.md)"]
    G3{"Chốt G3: Bất biến số dòng & SUM(revenue) trước/sau nối ở data_prep và kpi"}
    DIAG["Skill 4: skills/diagnose.py (Q3 vs Q4 cùng 30 cửa hàng, phân rã category/channel/region/segment, cơ chế, 3 biểu đồ PNG, insights.md)"]
    G4{"Chốt G4: Tổng ΔGP các nhóm == ΔGP tổng ở mỗi chiều độc lập"}
    STAGE["Thư mục tạm (.outputs_staging & .state_staging)"]
    COMMIT["Đổi tên nguyên tử (Atomic Swap)"]
    OUT["outputs/ (CSV, JSON, MD, charts/*.png, pipeline_run_summary.json)"]
    STATE["state/ (Bản chụp trạng thái hợp lệ gần nhất)"]
    REPLAY["Skill 5: skills/replay.py (Chạy 2 lần trên bản sao tạm của state/ với replay_batch.csv -> replay_report.md & replay_result.json)"]
    WEB["Giao diện Web Next.js + API Serverless (Vercel) (Chọn/tải dữ liệu, chạy Agent, xem & tải kết quả)"]
    STOP_FAIL["Dừng pipeline (FAILED) — Giữ nguyên outputs/ & state/ cũ, ghi logs/run_log.jsonl"]
    STOP_HUMAN["Dừng cảnh báo (NEEDS_HUMAN_REVIEW) — Xuất conflict CSV ra logs/, giữ nguyên outputs/ & state/ cũ"]

    IN --> ORCH
    ORCH --> G1
    G1 -- "FAIL (Thiếu file/cột)" --> STOP_FAIL
    G1 -- "PASS" --> PREP
    PREP --> G2
    G2 -- "CONFLICTING_DUPLICATE" --> STOP_HUMAN
    G2 -- "FAIL (Lệch đối soát)" --> STOP_FAIL
    G2 -- "PASS" --> EDA
    EDA --> KPI
    KPI --> G3
    G3 -- "FAIL (Lệch dòng/doanh thu)" --> STOP_FAIL
    G3 -- "PASS" --> DIAG
    DIAG --> G4
    G4 -- "FAIL (Lệch tổng ΔGP)" --> STOP_FAIL
    G4 -- "PASS" --> STAGE
    STAGE --> COMMIT
    COMMIT --> OUT
    COMMIT --> STATE
    STATE --> REPLAY
    REPLAY --> OUT
    OUT --> WEB
```

---

## 3. Đầu vào, Đầu ra và Bộ công cụ

| Thành phần | Mô tả chi tiết |
|---|---|
| **Đầu vào (`data/raw/`)** | `source_A.csv` (24.000 dòng), `source_B.csv` (24.480 dòng), `schema_mapping.json`, `manifest.json`, `units.csv` (30), `items.csv` (120), `parties.csv` (6.000), `events.csv` (71.977), `targets.csv` (360), `context.csv` (360), và `replay_batch.csv` (1.050, tách riêng khỏi lịch sử 2025). |
| **Đầu ra chính (`outputs/`)** | `clean.csv`, `quarantine.csv`, `duplicates.csv`, `outliers.csv`, `reconciliation.json`, `quality_report.{md,csv}`, `eda_revenue_stats.csv`, `eda_correlation.json`, `eda_outliers_cases.csv`, `eda_hypotheses.json`, `eda_narrative.md`, `kpi_{overall,by_month_store,by_month,by_category,by_channel,by_region}.csv`, `kpi_definitions.md`, `diag_q3_q4_overall.csv`, `diag_decomp_{category,channel,region,segment}.csv`, `diag_collection_age.csv`, `diag_hypotheses_q3_q4.json`, `insights.md`, `replay_result.json`, `replay_report.md`, `pipeline_run_summary.json`, và 9 biểu đồ PNG (`outputs/charts/`). |
| **Trạng thái (`state/`)** | Bản chụp nguyên tử của lần chạy hợp lệ gần nhất (`clean.csv`, `reconciliation.json`, `kpi_overall.csv`, `state_manifest.json`, cùng các bảng danh mục/bối cảnh chuẩn dùng cho replay). |
| **Nhật ký & Kiểm lỗi** | `logs/run_log.jsonl` (mỗi bước ghi `timestamp`, `step`, `rows_in`, `rows_out`, `duration_sec`, `status`, `message`) và `docs/bug_log.md`. |
| **Công cụ tính toán** | Python 3.11, `decimal.Decimal` (`ROUND_HALF_UP`), `pandas`, `numpy`, `scipy`, `matplotlib` (160 dpi, `Agg`), `duckdb` (đối chiếu KPI độc lập), `pytest`. |

---

## 4. Cơ chế 4 Chốt kiểm tra (Quality Gates: Tiếp tục vs Dừng)

| Chốt | Vị trí | Điều kiện `PASS` (Agent tiếp tục) | Khi `FAIL` / Cảnh báo (Agent dừng) | Bảo toàn dữ liệu |
|---|---|---|---|---|
| **G1 — Schema** | Trước `data_prep` | Đủ tệp và đủ 12 cột chuẩn `source_A.csv`, 12 cột `src_*` `source_B.csv` theo `schema_mapping.json`, cùng khóa bắt buộc của `units`, `items`, `parties`, `events`, `targets`, `context`. | Trả về `status = "FAILED"`, `failed_gate = "G1"`, báo rõ tệp/cột bị thiếu và dừng ngay. | Không tạo/sửa `outputs/` và `state/`. |
| **G2 — Đối soát & Xung đột** | Sau `data_prep`, trước `eda` | `raw_rows == clean_rows + quarantine_rows + duplicate_rows`, `reconciled == True` và `conflicting_duplicate_rows == 0`. | Nếu có `CONFLICTING_DUPLICATE` -> trả về `status = "NEEDS_HUMAN_REVIEW"`, `failed_gate = "G2"`, xuất tệp xung đột ra `logs/conflicting_duplicates_<run_id>.csv` và dừng để con người kiểm tra (không tự chọn). Nếu lệch tổng dòng -> `status = "FAILED"`. | Xóa thư mục tạm, giữ nguyên `outputs/` và `state/` hợp lệ trước đó. |
| **G3 — Bất biến nối bảng** | Sau `kpi`, trước `diagnose` | Số dòng và tổng `SUM(revenue)` (kiểu `Decimal`) trước/sau nối danh mục & `events` (trong `data_prep`) và trước/sau nối `targets` & `context` cấp `(month, store_id)` (trong `kpi`) khớp tuyệt đối; `SUM(revenue)` nhất quán giữa `data_prep` và `kpi`. | Trả về `status = "FAILED"`, `failed_gate = "G3"`, dừng ngay trước bước chẩn đoán. | Xóa thư mục tạm, giữ nguyên `outputs/` và `state/` hợp lệ trước đó. |
| **G4 — Khớp tổng phân rã** | Sau `diagnose`, trước Commit | Với **từng chiều độc lập** (`category`, `channel`, `region`, `segment`), `SUM(delta_gp) == delta_gp_tong` chính xác tới từng VNĐ và tổng 3 hiệu ứng cơ chế (`Volume + Discount + PriceCostMix`) của từng nhóm khớp `delta_gp` của nhóm. | Trả về `status = "FAILED"`, `failed_gate = "G4"`, không cho phép ghi đè báo cáo đầu ra. | Xóa thư mục tạm, giữ nguyên `outputs/` và `state/` hợp lệ trước đó. |

---

## 5. Danh mục Skills (Mục tiêu – Input – Output – Cách gọi – Điều kiện kiểm tra)

| Skill | Mục tiêu | Input | Output chính | Cách gọi | Điều kiện kiểm tra |
|---|---|---|---|---|---|
| `data_prep` ([SKILL.md](../skills/data_prep/SKILL.md)) | Chuẩn hóa, khử trùng, cách ly lỗi, gắn cờ ngoại lai (giữ lại), tính doanh thu `Decimal ROUND_HALF_UP`, nối danh mục & tổng hợp `events`. | `raw_dir` (`source_A`, `source_B`, `schema_mapping.json`, danh mục, `events`). | `clean.csv`, `quarantine.csv`, `duplicates.csv`, `outliers.csv`, `quality_report.{md,csv}`, `reconciliation.json`. | `run_data_prep(raw_dir, out_dir)` | `SchemaError`, `ConflictingDuplicateError`, `raw == clean + quarantine + duplicate`, bất biến nối `SUM(revenue)` & số dòng. |
| `eda` ([SKILL.md](../skills/eda/SKILL.md)) | Mô tả phân phối doanh thu `COMPLETED` (`ddof=1`), sinh 6 biểu đồ PNG, tương quan Spearman/Pearson, kiểm toán ngoại lai, kiểm chứng H1/H2. | `outputs/clean.csv` (kèm `reconciliation.json` đã khớp). | `eda_revenue_stats.csv`, `eda_correlation.json`, `eda_outliers_cases.csv`, `eda_hypotheses.json`, `eda_narrative.md`, 6 biểu đồ `charts/*.png`. | `run_eda(clean_path, out_dir)` | Guard `ReconciliationGuardError` nếu chưa đối soát; `ddof=1` ghi rõ; 100% số trong narrative đọc từ tệp bằng `f-string`. |
| `kpi` ([SKILL.md](../skills/kpi/SKILL.md)) | Tính 5 KPI chuẩn + 1 KPI riêng (`exchange_request_rate`) bằng tổng `Decimal`, tổng hợp `(month, store_id)` trước khi nối `targets`/`context`. | `outputs/clean.csv`, `targets.csv`, `context.csv`. | `kpi_{overall,by_month_store,by_month,by_category,by_channel,by_region}.csv`, `kpi_definitions.md`. | `run_kpi(clean_path, targets_path, context_path, out_dir)` | `safe_div` trả `NA` khi mẫu số `0`/thiếu chỉ tiêu; khóa `targets`/`context` duy nhất; đối chiếu độc lập bằng `tests/independent_kpi_check.py` lệch `0`. |
| `diagnose` ([SKILL.md](../skills/diagnose/SKILL.md)) | Chẩn đoán `ΔGP` Q3 vs Q4/2025 trên cùng phạm vi cửa hàng theo các chiều rời nhau, tách cơ chế (khối lượng, giảm giá, giá/vốn/mix), so sánh tuổi BST `≤90` vs `>90`. | `outputs/clean.csv`. | `diag_q3_q4_overall.csv`, `diag_decomp_{category,channel,region,segment}.csv`, `diag_collection_age.csv`, `diag_hypotheses_q3_q4.json`, 3 biểu đồ PNG, `insights.md`. | `run_diagnose(clean_path, out_dir)` | Tổng `ΔGP` từng chiều khớp `ΔGP` tổng (không cộng 2 chiều); cơ chế từng nhóm khớp `ΔGP_k`; không suy diễn nhân quả từ tương quan. |
| `replay` ([SKILL.md](../skills/replay/SKILL.md)) | Kiểm thử chạy lại và tính bất biến bằng `replay_batch.csv` (1.000 dòng `2026-01` + 50 dòng đã có) trên bản sao tạm của `state/`. | `state_dir`, `replay_batch.csv`. | `replay_result.json`, `replay_report.md`. | `run_replay(state_dir, replay_path)` | Tái dùng `data_prep` không khai báo ngưỡng riêng; 2 lần chạy + nạp lặp khớp SHA-256 khóa & `SUM(revenue)`; `2026-01` có `target_attainment_rate = NA`; `state/` & KPI 2025 không đổi. |
