# DA301 — Đề 06: Data Analytics Agent phân tích giảm giá & cơ cấu doanh thu thời trang (Sắc Việt)

> Lưu ý: Chuỗi thời trang **Sắc Việt** và toàn bộ dữ liệu trong đồ án đều là dữ liệu giả lập phục vụ học tập và đánh giá.

## 1. Mục tiêu & Câu hỏi nghiệp vụ

Xây dựng **Data Analytics Agent** chạy trực tuyến trả lời câu hỏi:

> **"Các nhóm hàng và kênh bán đóng góp thế nào vào thay đổi lợi nhuận gộp giữa quý III và quý IV/2025 khi mức giảm giá thay đổi?"**

Người dùng (giảng viên) mở URL ứng dụng có thể:
1. Chọn bộ dữ liệu **De_06 có sẵn** (`data/raw/`) hoặc **tải lên các tệp CSV/JSON** và xem kiểm tra Schema (Chốt G1) ngay lập tức.
2. Bấm **"Chạy Agent"** để thực thi toàn trình `data_prep → G1/G2 → eda → kpi → G3 → diagnose → G4` trực tiếp bằng Python 3.11 (không dùng số liệu tĩnh làm sẵn).
3. Xem kết quả đối soát, 6 KPI chuẩn, phân rã `ΔGP` Q3 → Q4 theo nhóm hàng/kênh bán, 9 biểu đồ PNG (`160 dpi`), báo cáo `insights.md`, nhật ký chạy `run_log.jsonl`.
4. Bấm **"Chạy Replay"** kiểm chứng tính bất biến 2 lần chạy với `replay_batch.csv` và tải về từng tệp hoặc **ZIP toàn bộ kết quả**.

---

## 2. Cấu trúc dự án

```text
.
├── agent/
│   └── orchestrator.py         # Điều phối pipeline tuần tự, 4 chốt kiểm tra (G1–G4), ghi nguyên tử outputs/ & state/
├── skills/
│   ├── data_prep.py            # Chuẩn hóa, khử trùng, cách ly, Decimal ROUND_HALF_UP, ngoại lai, nối danh mục & events
│   ├── eda.py                  # Thống kê ddof=1, 6 biểu đồ PNG, Spearman/Pearson, ngoại lai, H1/H2, eda_narrative.md
│   ├── kpi.py                  # 5 KPI chung + 1 KPI riêng, safe_div, tổng hợp (month, store_id) trước khi nối targets/context
│   ├── diagnose.py             # Q3 vs Q4 (30 cửa hàng chung), phân rã category/channel/region/segment, 3 biểu đồ PNG, insights.md
│   ├── replay.py               # Kiểm thử chạy lại 2 lần trên bản sao state/ tái dùng data_prep
│   └── {skill}/SKILL.md        # Đặc tả mục tiêu, input, output, cách gọi, điều kiện kiểm tra cho từng skill
├── api/
│   └── index.py                # Python FastAPI backend gọi trực tiếp agent/ và skills/, ghi phiên chạy vào /tmp
├── web/                        # Giao diện Next.js 15 + TypeScript + Tailwind CSS (tiếng Việt)
├── tests/
│   ├── conftest.py             # Hook pytest tự động sinh docs/test_report.md
│   ├── independent_kpi_check.py# Kiểm tra độc lập 3 KPI bằng csv+Decimal & DuckDB SQL (không dùng pandas groupby)
│   └── test_pipeline.py        # 12 ca kiểm thử tự động (pytest)
├── data/raw/                   # Bản sao chỉ đọc dữ liệu gốc De_06 (khớp SHA-256 theo manifest.json)
├── outputs/                    # Kết quả phân tích chuẩn (CSV, JSON, MD, charts/*.png)
├── state/                      # Bản chụp trạng thái hợp lệ gần nhất
├── logs/                       # Nhật ký chạy (run_log.jsonl) và kết quả pytest (pytest_output.txt)
├── docs/                       # agent_design.md, test_report.md, bug_log.md
├── requirements.txt            # Thư viện Python đã khóa phiên bản
├── vercel.json                 # Cấu hình triển khai frontend Next.js trên Vercel
├── render.yaml                 # Cấu hình triển khai Python FastAPI backend trên Render
└── README.md
```

---

## 3. Thư viện & Môi trường (đã khóa phiên bản)

- **Python**: `3.11.17` (quản lý bằng `.venv` / `uv`), thư viện trong `requirements.txt`:
  - `pandas==3.1.2`, `numpy==2.4.6`, `scipy==1.17.1`, `matplotlib==3.11.2`, `duckdb==2.0.1`, `pytest==9.2.0`
  - `fastapi==0.165.2`, `uvicorn==0.55.0`, `python-multipart==0.0.34`, `httpx==0.29.0`
- **Frontend**: Node.js `>= 20 LTS`, `next@15.1.6`, `react@19.0.0`, `typescript@5.7.3`, `tailwindcss@3.4.17`.

---

## 4. Lưu ý kỹ thuật về giới hạn Vercel Serverless & Kiến trúc triển khai

Khi đo thực tế dung lượng thư viện Python trong `.venv/Lib/site-packages`, tổng dung lượng giải nén đạt **`310.58 MB`** (`scipy 115.1 MB`, `matplotlib+PIL+fontTools 48.6 MB`, `pandas 46.2 MB`, `duckdb 44.7 MB`, `numpy 43.6 MB`), **vượt giới hạn 250 MB giải nén của Vercel Python Serverless Function**; đồng thời gói Vercel Hobby có timeout mặc định 10s và `/tmp` không chia sẻ giữa các container khi người dùng tải file/ZIP hoặc chạy Replay ở request kế tiếp.

Do đó, kiến trúc triển khai trực tuyến chuẩn được tách thành **2 service cùng trực tuyến**:
1. **Backend Python FastAPI (`api/index.py`) trên Render** (dùng sẵn `render.yaml`) hoặc **Railway**: chạy toàn bộ `agent/orchestrator.py` + `skills/*` với Python 3.11, không giới hạn 250 MB, lưu kết quả từng phiên trong `/tmp/da301_agent/` để tải từng tệp, tải ZIP và chạy Replay mượt mà.
2. **Frontend Next.js (`web/`) trên Vercel** (dùng sẵn `vercel.json`): kết nối tới backend qua biến môi trường `NEXT_PUBLIC_API_BASE_URL`.

---

## 5. Hướng dẫn chạy Local

### Bước 1: Chạy Python Backend & Kiểm thử
```powershell
# Tạo môi trường Python 3.11 và cài thư viện đã khóa phiên bản
uv venv --python 3.11 .venv
uv pip install -r requirements.txt

# Chạy toàn bộ bộ kiểm thử (12/12 PASS + tự sinh docs/test_report.md)
.venv\Scripts\pytest.exe -v

# Khởi động Python FastAPI backend tại http://127.0.0.1:8000
.venv\Scripts\uvicorn.exe api.index:app --reload --port 8000
```

### Bước 2: Chạy Frontend Next.js (yêu cầu Node.js >= 20 LTS)
```powershell
# Nếu máy chưa có Node.js, cài đặt bằng winget:
# winget install OpenJS.NodeJS.LTS

cd web
npm install
npm run dev
# Mở trình duyệt tại http://localhost:3000
# (Next.js tự chuyển tiếp /api/* sang http://127.0.0.1:8000 nhờ web/next.config.mjs)
```

---

## 6. Hướng dẫn triển khai trực tuyến (Render + Vercel)

### Bước A: Đưa mã nguồn lên GitHub & triển khai Python FastAPI trên Render
1. Tạo repo GitHub và đẩy mã nguồn:
   ```powershell
   git add .
   git commit -m "DA301 De 06 Data Analytics Agent"
   git push -u origin main
   ```
2. Vào [render.com](https://render.com) → **New + → Blueprint** (hoặc **Web Service**), chọn repo GitHub (Render tự nhận `render.yaml`, chạy `uvicorn api.index:app --host 0.0.0.0 --port $PORT`).
3. Sau khi deploy xong, kiểm tra health endpoint:
   `https://<ten-service-cua-ban>.onrender.com/api/health` → trả về `{"status": "ok", ...}`.

### Bước B: Triển khai Frontend Next.js trên Vercel
```powershell
npm install -g vercel
vercel login
# Thiết lập biến môi trường trỏ tới Render FastAPI URL:
vercel env add NEXT_PUBLIC_API_BASE_URL production
# Nhập: https://<ten-service-cua-ban>.onrender.com

# Triển khai production:
vercel --prod
```

### Bước C: Quy trình kiểm tra trên URL thật
1. **Chọn dữ liệu**: Mở URL Vercel → xác nhận chế độ *(a) Dùng bộ dữ liệu De_06 có sẵn* hiển thị đủ checklist 9 tệp bắt buộc và **Schema (G1): HỢP LỆ**; thử tải lên 1 tệp `source_A.csv` thiếu cột `discount_rate` để xác nhận báo lỗi schema rõ ràng và giữ nguyên kết quả hợp lệ cũ.
2. **Chạy Agent**: Bấm **"Chạy Agent"** → xác nhận cả 4 bước (`data_prep`, `eda`, `kpi`, `diagnose`) và 4 chốt (`G1`–`G4`) báo **Đạt**; kiểm tra tab **Nhật ký chạy** xuất hiện bản ghi mới từ `run_log.jsonl`.
3. **Xem kết quả**: Kiểm tra bảng đối soát (`48.480 = 45.120 + 2.880 + 480`), 6 KPI chuẩn, bảng phân rã `ΔGP` Q3→Q4 theo `category` và `channel`, 9 biểu đồ PNG và `insights.md`; bấm **"Chạy Replay"** xác nhận 2 lần chạy khớp tổng doanh thu và tháng `2026-01` báo `NO_TARGET` (`NA`).
4. **Tải kết quả**: Tải thử `clean.csv`, `insights.md`, một biểu đồ PNG và bấm **"Tải toàn bộ kết quả (.ZIP)"**, mở file ZIP xác nhận đủ bảng, ảnh và báo cáo.
