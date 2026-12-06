# DA301 — Đề 06: Data Analytics Agent phân tích giảm giá & cơ cấu doanh thu thời trang (Sắc Việt)

> **Lưu ý**: Chuỗi thời trang **Sắc Việt** và toàn bộ dữ liệu trong đồ án đều là dữ liệu giả lập phục vụ học tập và đánh giá. Mọi phép tính số liệu đều thực thi trực tiếp bằng Python 3.11 + `Decimal (ROUND_HALF_UP)`, không dùng số liệu tĩnh làm sẵn.

- **Giao diện trực tuyến (Vercel)**: https://da3011.vercel.app
- **API Backend (Render)**: https://da301-de06-sac-viet-api.onrender.com (kiểm tra trạng thái: https://da301-de06-sac-viet-api.onrender.com/api/health)
- **Mã nguồn (GitHub)**: https://github.com/DaoThiHaiNinh-B25DTQT055-byte/DA301-1-

**Câu hỏi nghiệp vụ**: *"Các nhóm hàng và kênh bán đóng góp thế nào vào thay đổi lợi nhuận gộp giữa quý III và quý IV/2025 khi mức giảm giá thay đổi?"*

---

## 1. Hướng dẫn 4 bước cho giảng viên đánh giá trực tuyến

> **Lưu ý thời gian chờ lần đầu**: Mỗi lần chạy xử lý toàn bộ **48.480 dòng** mất khoảng **1–2 phút**. Vì API backend chạy trên gói miễn phí của Render, **lần đầu mở hoặc sau thời gian nghỉ máy chủ có thể cần thêm khoảng 1 phút để khởi động**. Trong lúc chạy, giao diện hiển thị bộ đếm thời gian, khóa nút bấm và tự động gọi `/api/health` tối đa 3 lần (cách nhau 20 giây) để đánh thức máy chủ trước khi báo lỗi mạng.

1. **Bước 1 — Chọn dữ liệu**: Mở https://da3011.vercel.app. Chọn **(a) Dùng bộ dữ liệu De_06 có sẵn** (`data/raw/`) hoặc **(b) Tải lên các tệp CSV/JSON** từ máy. Hệ thống tự kiểm tra danh sách tệp và **Chốt G1 (Schema 12 cột)** ngay lập tức; nếu tải tệp thiếu cột, hệ thống báo rõ tên cột thiếu và giữ nguyên kết quả hợp lệ trước đó.
2. **Bước 2 — Chạy Agent**: Bấm **"Chạy Agent"** để thực thi toàn trình `data_prep → G1/G2 → eda → kpi → G3 → diagnose → G4` trực tiếp trên backend Python. Theo dõi trạng thái từng bước và 4 chốt kiểm tra (`Đạt / Dừng / Cần kiểm tra`).
3. **Bước 3 — Xem kết quả**: Chuyển giữa các thẻ:
   - **Tổng quan & KPI**: đối soát `48.480 = 45.120 + 2.880 + 480`, 6 KPI chuẩn toàn kỳ 2025 và bảng so sánh `Q3 vs Q4/2025`.
   - **Phân rã Q3 → Q4**: bảng phân rã `ΔGP` theo `category` và `channel` (đơn vị `điểm %`, kèm chú thích dấu `% đóng góp Δ`) và bảng so sánh tuổi bộ sưu tập `≤ 90` vs `> 90 ngày`.
   - **Biểu đồ**: 9 biểu đồ PNG (`160 dpi`).
   - **Insights & Báo cáo**: đọc trực tiếp `insights.md`, `quality_report.md`, `eda_narrative.md`, `kpi_definitions.md`, `test_report.md`.
   - **Replay (2 lần)** & **Nhật ký chạy**: bấm **"Chạy Replay"** để xác minh nạp lặp 2 lần với `replay_batch.csv` không tăng trùng khóa và kiểm tra `run_log.jsonl`.
4. **Bước 4 — Tải ZIP**: Bấm **"Tải toàn bộ kết quả (.ZIP)"** (hoặc tải lẻ từng tệp ở thẻ **Tải kết quả**) để lưu toàn bộ CSV sạch/cách ly/trùng/KPI/phân rã, 9 biểu đồ PNG, báo cáo Markdown, `test_report.md` và `run_log.jsonl`.

---

## 2. Cấu trúc thư mục

```text
.
├── agent/
│   └── orchestrator.py          # Điều phối pipeline tuần tự, 4 chốt kiểm tra (G1–G4), ghi nguyên tử outputs/ & state/
├── skills/
│   ├── data_prep.py             # Skill 1: Làm sạch, chuẩn hóa, khử trùng, cách ly, ngoại lai, nối danh mục & events
│   ├── eda.py                   # Skill 2: EDA (ddof=1), 6 biểu đồ PNG, Spearman/Pearson, kiểm định H1/H2
│   ├── kpi.py                   # Skill 3: 5 KPI chung + 1 KPI riêng, safe_div, tổng hợp (month, store_id) trước nối
│   ├── diagnose.py              # Skill 4: Q3 vs Q4 (30 cửa hàng chung), phân rã 2+ chiều & cơ chế, 3 biểu đồ, insights.md
│   ├── replay.py                # Skill 5: Chạy lại 2 lần trên bản sao state/ tái sử dụng data_prep
│   └── {skill}/SKILL.md         # Đặc tả đầu vào, đầu ra, cách gọi và điều kiện kiểm tra từng skill
├── api/
│   └── index.py                 # FastAPI backend gọi trực tiếp agent/ và skills/, lưu phiên chạy vào /tmp
├── web/                         # Frontend Next.js (^15.5.7) + TypeScript + Tailwind CSS (giao diện tiếng Việt)
├── tests/
│   ├── test_pipeline.py         # 13 ca kiểm thử pipeline (TC-01..TC-13)
│   ├── test_api.py              # Kiểm thử end-to-end API (TC-14)
│   ├── conftest.py              # Hook pytest tự động sinh docs/test_report.md
│   └── independent_kpi_check.py # Kiểm tra độc lập 3 KPI bằng csv + Decimal & DuckDB SQL
├── verify/
│   ├── independent_check.py     # Kiểm tra độc lập 8 mục (không import skills/ hoặc agent/)
│   └── ket_qua_kiem_tra.md      # Kết quả đối chiếu độc lập 8/8 ĐẠT
├── data/raw/                    # Bản sao chỉ đọc dữ liệu gốc De_06 (khớp SHA-256 theo manifest.json)
├── outputs/                     # Kết quả phân tích chuẩn (CSV, JSON, MD, charts/*.png)
├── state/                       # Bản chụp trạng thái hợp lệ gần nhất
├── logs/                        # run_log.jsonl và pytest_output.txt
├── docs/                        # agent_design.md, test_report.md, bug_log.md
├── submission/                  # Hồ sơ nộp bài (report/*.docx, slides/*.pptx, docs/phan_cong.md, ...)
├── requirements.txt             # Thư viện runtime Python (Render)
├── requirements-dev.txt         # Thư viện kiểm thử, kiểm tra độc lập và xuất báo cáo/slide
├── render.yaml                  # Render Blueprint cho Python FastAPI backend
└── README.md
```

---

## 3. Tổng quan 5 Skills

| # | Skill | Tệp mã & Đặc tả | Chức năng & Đầu ra chính |
|---|---|---|---|
| 1 | `data_prep` | `skills/data_prep.py`, `skills/data_prep/SKILL.md` | Kiểm tra schema (G1), chuẩn hóa chuỗi/số/ngày, khử trùng chính xác & chặn trùng mâu thuẫn (G2), cách ly đủ loại lỗi kèm nguồn, tính tiền bằng `Decimal ROUND_HALF_UP`, giữ ngoại lai hợp lệ, nối danh mục & `events`. Xuất `clean.csv`, `quarantine.csv`, `duplicates.csv`, `outliers.csv`, `reconciliation.json`, `quality_report.{md,csv}`. |
| 2 | `eda` | `skills/eda.py`, `skills/eda/SKILL.md` | Chỉ chạy khi `reconciliation.json` khớp. Thống kê mô tả doanh thu (`ddof=1`), 6 biểu đồ PNG (`160 dpi`), tương quan Spearman/Pearson kèm thống kê `ties`, kiểm toán ngoại lai với `P99`, kiểm định H1/H2 bằng mã. Xuất `eda_revenue_stats.csv`, `eda_correlation.json`, `eda_hypotheses.json`, `eda_narrative.md`. |
| 3 | `kpi` | `skills/kpi.py`, `skills/kpi/SKILL.md` | Tính 5 KPI chung + 1 KPI riêng (`exchange_request_rate`) bằng `safe_div` (mẫu số 0 → `NA`), tổng hợp về `(month, store_id)` trước khi nối `targets` & `context` (G3). Xuất `kpi_overall.csv`, `kpi_by_{month_store,month,category,channel,region}.csv`, `kpi_definitions.md`. |
| 4 | `diagnose` | `skills/diagnose.py`, `skills/diagnose/SKILL.md` | So sánh `Q3` vs `Q4/2025` trên 30 cửa hàng chung; phân rã `ΔGP` theo `category`, `channel`, `region`, `segment` (G4) và 3 hiệu ứng cơ chế (Khối lượng, Giảm giá, Giá/Vốn/Mix); so sánh tuổi BST `≤90` vs `>90`; xuất 3 biểu đồ PNG và `insights.md` (3 insight + 2 hành động, không suy diễn nhân quả). |
| 5 | `replay` | `skills/replay.py`, `skills/replay/SKILL.md` | Tái sử dụng trực tiếp `skills/data_prep.py` trên bản sao tạm `state/` + `replay_batch.csv` (chạy 2 lần độc lập + nạp lặp liên tiếp), xác minh bất biến khóa `record_id`, tổng doanh thu, giữ nguyên KPI 2025 và xử lý tháng `2026-01` → `NO_TARGET` (`NA`). Xuất `replay_result.json`, `replay_report.md`. |

---

## 4. Thư viện sử dụng

- **Python `3.11`** — Runtime API (`requirements.txt`, dùng cho Render):
  - `pandas==3.1.2`, `numpy==2.4.6`, `scipy==1.17.1`, `matplotlib==3.11.2`, `fastapi==0.165.2`, `uvicorn==0.55.0`, `python-multipart==0.0.34`
- **Python Dev / Kiểm thử & Kiểm tra độc lập** (`requirements-dev.txt`):
  - `duckdb==2.0.1`, `scipy==1.17.1`, `pytest==9.2.0`, `httpx==0.29.0`, `python-docx==1.2.0`, `python-pptx==1.0.2`
- **Frontend (`web/package.json`)**:
  - Node.js `>= 20 LTS`, `next@^15.5.7`, `react@19.0.0`, `react-dom@19.0.0`, `typescript@5.7.3`, `tailwindcss@3.4.17`

---

## 5. Hướng dẫn chạy Local

### Backend Python & Kiểm thử
```powershell
# Tạo môi trường Python 3.11 và cài thư viện
uv venv --python 3.11 .venv
uv pip install -r requirements.txt -r requirements-dev.txt

# Chạy toàn bộ 14 ca kiểm thử (tự sinh docs/test_report.md)
.venv\Scripts\pytest.exe tests -v

# Chạy kiểm tra độc lập 8 mục (DuckDB SQL + SciPy)
.venv\Scripts\python.exe verify\independent_check.py

# Khởi động FastAPI backend tại http://127.0.0.1:8000
.venv\Scripts\uvicorn.exe api.index:app --reload --port 8000
```

### Frontend Next.js (`web/`)
```powershell
cd web
npm install
npm run dev
# Mở http://localhost:3000 (web/next.config.mjs tự proxy /api/* sang http://127.0.0.1:8000 khi NEXT_PUBLIC_API_BASE_URL để trống)
```

---

## 6. Hướng dẫn triển khai (Render + Vercel)

1. **Backend Python FastAPI trên Render (Blueprint dùng `render.yaml`)**:
   - Tạo dịch vụ mới trên [render.com](https://render.com) → **New + → Blueprint** → kết nối repo GitHub `DA301-1-`.
   - Render tự đọc `render.yaml` (`runtime: python`, biến môi trường `PYTHON_VERSION=3.11.11`, `ALLOWED_ORIGINS=*`, lệnh build `pip install -r requirements.txt`, lệnh start `uvicorn api.index:app --host 0.0.0.0 --port $PORT`).
   - Xác nhận triển khai thành công tại: `https://da301-de06-sac-viet-api.onrender.com/api/health`.
2. **Frontend Next.js trên Vercel**:
   - Import repo GitHub `DA301-1-` trên [vercel.com](https://vercel.com).
   - Trong **Project Settings → General**, đặt **Root Directory = `web`**, Framework Preset = **Next.js**.
   - Trong **Settings → Environment Variables**, thêm biến:
     - `NEXT_PUBLIC_API_BASE_URL` = `https://da301-de06-sac-viet-api.onrender.com`
   - Bấm **Deploy** và kiểm tra giao diện tại `https://da3011.vercel.app`.

---

## 7. Bảng phân công 5 thành viên (theo `submission/docs/phan_cong.md`)

| Thành viên | Vai trò | Phần việc chính | Sản phẩm bàn giao |
|---|---|---|---|
| **Đào Thị Hải Ninh** | **Nhóm trưởng** | Thiết kế kiến trúc Agent, 4 chốt kiểm tra (`G1`–`G4`), bộ điều phối `orchestrator`, tích hợp 5 Skills, tổng biên tập báo cáo và điều phối tiến độ toàn nhóm. | `agent/orchestrator.py`, `docs/agent_design.md`, `outputs/pipeline_run_summary.json`, `state/state_manifest.json`, tổng biên tập `Bao_cao_DA301_De06.docx`. |
| **Trần Thị Thu Thảo** | Thành viên | Xây dựng Skill `data_prep` (chuẩn hóa, khử trùng, cách ly đủ loại lỗi, `Decimal ROUND_HALF_UP`, ngoại lai giữ lại, nối danh mục & `events`, báo cáo chất lượng). | `skills/data_prep.py`, `skills/data_prep/SKILL.md`, `outputs/{clean,quarantine,duplicates,outliers}.csv`, `reconciliation.json`, `quality_report.{md,csv}`. |
| **Tạ Minh Huệ** | Thành viên | Xây dựng Skill `eda` và Skill `kpi` (thống kê `ddof=1`, 6 biểu đồ EDA, Spearman/Pearson & H1/H2, 6 KPI chuẩn, `safe_div`, định nghĩa KPI và kiểm tra độc lập KPI). | `skills/eda.py`, `skills/kpi.py`, `skills/{eda,kpi}/SKILL.md`, `outputs/eda_*`, 6 ảnh EDA `01a..05.png`, `outputs/kpi_*.csv`, `kpi_definitions.md`, `tests/independent_kpi_check.py`. |
| **Hoàng Thanh Nam** | Thành viên | Xây dựng Skill `diagnose` (so sánh `Q3` vs `Q4` trên 30 cửa hàng chung, phân rã `ΔGP` theo `category`, `channel`, `region`, `segment` & 3 hiệu ứng cơ chế, so sánh tuổi BST `≤90` vs `>90`, 3 biểu đồ & `insights.md`). | `skills/diagnose.py`, `skills/diagnose/SKILL.md`, `outputs/diag_*.csv`, `diag_hypotheses_q3_q4.json`, 3 ảnh `waterfall_{category,channel}.png`, `collection_age_compare.png`, `outputs/insights.md`. |
| **Trần Võ Huy Thành** | Thành viên | Xây dựng bộ kiểm thử tự động (`pytest` + API test), Skill `replay`, `bug_log.md`, backend FastAPI (`api/`), giao diện web Next.js (`web/`), cấu hình Render/Vercel và `README.md`. | `tests/test_pipeline.py`, `tests/conftest.py`, `tests/test_api.py`, `skills/replay.py`, `docs/{test_report,bug_log}.md`, `logs/pytest_output.txt`, `api/index.py`, `web/`, `render.yaml`, `README.md`. |
