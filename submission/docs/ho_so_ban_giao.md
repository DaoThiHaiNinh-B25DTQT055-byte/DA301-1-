# Hồ sơ Bàn giao Đồ án DA301 — Đề 06 (Chuỗi Sắc Việt)

> Ngày lập hồ sơ tự động: `2026-12-05T17:47:27.718664+00:00`.

## 1. Trạng thái URL triển khai & Hướng dẫn truy cập

- **Trạng thái hiện tại (báo cáo trung thực)**: **CHƯA TRIỂN KHAI LÊN URL PRODUCTION** tại thời điểm đóng gói do máy phát triển chưa cài `Node.js`/`npm`/`vercel` CLI và chưa đăng nhập tài khoản Render/Vercel của nhóm.
- **Kiến trúc triển khai đã sẵn sàng mã nguồn 100%**:
  - **Frontend Next.js (`web/` + `vercel.json`) trên Vercel**: `[ĐIỀN_URL_VERCEL_SAU_KHI_DEPLOY]` (ví dụ `https://da301-de06-sac-viet.vercel.app`).
  - **Backend Python FastAPI (`api/index.py` + `render.yaml`) trên Render/Railway**: `[ĐIỀN_URL_RENDER_SAU_KHI_DEPLOY]` (tách riêng do tổng dung lượng thư viện Python giải nén là `310,58 MB` > trần `250 MB` của Vercel Serverless).
- **Cách chạy cục bộ để giảng viên kiểm tra ngay**:
  1. Backend FastAPI: `.venv\Scripts\uvicorn.exe api.index:app --reload --port 8000` (kiểm tra `http://127.0.0.1:8000/api/health`).
  2. Frontend Next.js: `cd web && npm install && npm run dev` (mở `http://localhost:3000`).
  3. Quy trình kiểm tra trên giao diện: Chọn *(a) Bộ dữ liệu De_06 có sẵn* hoặc *(b) Tải tệp CSV/JSON* → Kiểm tra Schema G1 → Bấm **Chạy Agent** → Xem Đối soát, 6 KPI, Phân rã Q3→Q4, 9 biểu đồ PNG, `insights.md`, Nhật ký chạy → Bấm **Chạy Replay** → Tải từng tệp hoặc **ZIP toàn bộ**.
- **Tài khoản thử**: Ứng dụng mở trực tiếp không yêu cầu đăng nhập tài khoản người dùng.

## 2. Danh sách tệp bàn giao trong `submission/`

Tổng số tệp trong gói `submission/`: **105 tệp** (dữ liệu gốc giữ nguyên trong `submission/data/raw/` khớp 100% SHA-256 theo `manifest.json`; toàn bộ kết quả tách riêng trong `submission/outputs/`).

- `submission/report/Bao_cao_DA301_De06.docx` — Báo cáo Word đầy đủ mục (a)–(j), chèn đầy đủ 9 biểu đồ PNG từ `outputs/charts/`.
- `submission/slides/Slide_DA301_De06.pptx` — Bộ 11 slide thuyết trình 16:9 chèn 4 biểu đồ trọng tâm.
- `submission/docs/phan_cong.md` — Bảng phân công 5 thành viên + phần việc chung.
- `submission/docs/ho_so_ban_giao.md` — Tài liệu hồ sơ bàn giao này.
- `submission/docs/{agent_design.md, test_report.md, bug_log.md}` — Tài liệu kiến trúc, báo cáo kiểm thử tự động 12/12 và nhật ký lỗi trước/sau.
- `submission/agent/orchestrator.py` — Bộ điều phối pipeline 4 bước & 4 chốt kiểm tra.
- `submission/skills/{data_prep,eda,kpi,diagnose,replay}.py` và `SKILL.md` tương ứng.
- `submission/api/index.py` & `submission/web/` — Mã nguồn Python FastAPI & Next.js TypeScript.
- `submission/tests/{test_pipeline.py, test_api.py, independent_kpi_check.py, conftest.py}`.
- `submission/data/raw/` — Bản sao chỉ đọc dữ liệu gốc (9 CSV + `DATA_DICTIONARY.md`, `schema_mapping.json`, `manifest.json`).
- `submission/outputs/` — Toàn bộ bảng CSV, JSON, Markdown và 9 biểu đồ PNG (`outputs/charts/`).
- `submission/state/` — Bản chụp trạng thái hợp lệ gần nhất.
- `submission/logs/{run_log.jsonl, pytest_output.txt}` — Nhật ký chạy và nhật ký pytest.
- `submission/{README.md, requirements.txt, vercel.json, render.yaml}`.

## 3. Thư viện & Phiên bản đã khóa (`requirements.txt` & `web/package.json`)

### Python 3.11.17
```text
pandas==3.1.2
numpy==2.4.6
scipy==1.17.1
matplotlib==3.11.2
pytest==9.2.0
duckdb==2.0.1
fastapi==0.165.2
uvicorn==0.55.0
python-multipart==0.0.34
httpx==0.29.0
```

### Frontend (`web/package.json`)
- `next@15.1.6`, `react@19.0.0`, `react-dom@19.0.0`, `typescript@5.7.3`, `tailwindcss@3.4.17`.

## 4. Tóm tắt Nhật ký chạy (`logs/run_log.jsonl`)

Tổng số bản ghi trong `logs/run_log.jsonl`: **12** (hiển thị 12 bản ghi gần nhất):

| Thời điểm (UTC) | Bước | Dòng vào | Dòng ra | Thời gian (s) | Trạng thái | Ghi chú |
|---|---|---:|---:|---:|---|---|
| `2026-12-05 17:06:34` | `data_prep` | 48,480 | 45,120 | 2.4196 | `SUCCESS` | Reconciled 48480 = 45120 clean + 2880 quarantine + 480 duplicate. |
| `2026-12-05 17:11:37` | `eda` | 45,120 | 39,780 | 2.5443 | `SUCCESS` | Completed EDA on 39,780 COMPLETED txns (of 45,120 clean rows); generated 6 charts and eda_narrative.md. |
| `2026-12-05 17:12:49` | `eda` | 45,120 | 39,780 | 2.2484 | `SUCCESS` | Completed EDA on 39,780 COMPLETED txns (of 45,120 clean rows); generated 6 charts and eda_narrative.md. |
| `2026-12-05 17:16:49` | `kpi` | 45,120 | 360 | 2.7706 | `SUCCESS` | Computed 6 KPIs across 360 (month, store_id) cells; SUM(r)=77,115,552,503, SUM(g)=36,679,788,679, attainment=96.41%. |
| `2026-12-05 17:22:16` | `diagnose` | 45,120 | 19,716 | 2.5106 | `SUCCESS` | Diagnosed Q3 vs Q4 (30 common stores): delta_gp=-910,733,495 VND; verified category/channel/region/segment sums; generated 3 charts and insights.md. |
| `2026-12-05 17:22:59` | `diagnose` | 45,120 | 19,716 | 2.321 | `SUCCESS` | Diagnosed Q3 vs Q4 (30 common stores): delta_gp=-910,733,495 VND; verified category/channel/region/segment sums; generated 3 charts and insights.md. |
| `2026-12-05 17:28:24` | `data_prep` | 48,480 | 45,120 | 2.3986 | `SUCCESS` | Reconciled 48480 = 45120 clean + 2880 quarantine + 480 duplicate. |
| `2026-12-05 17:28:27` | `eda` | 45,120 | 39,780 | 2.5008 | `SUCCESS` | Completed EDA on 39,780 COMPLETED txns (of 45,120 clean rows); generated 6 charts and eda_narrative.md. |
| `2026-12-05 17:28:30` | `kpi` | 45,120 | 360 | 2.9767 | `SUCCESS` | Computed 6 KPIs across 360 (month, store_id) cells; SUM(r)=77,115,552,503, SUM(g)=36,679,788,679, attainment=96.41%. |
| `2026-12-05 17:28:32` | `diagnose` | 45,120 | 19,716 | 2.568 | `SUCCESS` | Diagnosed Q3 vs Q4 (30 common stores): delta_gp=-910,733,495 VND; verified category/channel/region/segment sums; generated 3 charts and insights.md. |
| `2026-12-05 17:28:32` | `orchestrator` | 48,480 | 45,120 | 10.6378 | `SUCCESS` | All 4 steps and 4 gates passed; outputs & state committed atomically. |
| `2026-12-05 17:28:46` | `replay` | 1,050 | 46,120 | 12.5907 | `SUCCESS` | Replay idempotency PASS: before=45,120 -> after=46,120 (+1000 new, 50 existing); run1=4.3886s, run2=3.9346s; 2026-01 target=NA. |
