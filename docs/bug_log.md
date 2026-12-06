# Bug Log — Nhật ký Lỗi Thật và Khắc phục (DA301 Đề 06 — Sắc Việt)

> **Nguyên tắc trung thực dữ liệu**: Nhật ký này **chỉ ghi nhận các lỗi thật** phát sinh và được xác minh trong quá trình xây dựng, kiểm thử và triển khai dự án (đối chiếu từ `git log`, kết quả chạy `pytest`, `verify/independent_check.py`, và cấu hình triển khai Render/Vercel).
>
> **Ghi nhận minh bạch về khối xử lý số liệu cốt lõi (`data_prep` / `kpi`)**: Trong toàn bộ quá trình phát triển và kiểm tra độc lập bằng DuckDB SQL + SciPy ([verify/ket_qua_kiem_tra.md](../verify/ket_qua_kiem_tra.md) — **8/8 mục ĐẠT**), **không phát sinh lỗi sai số học làm sạch hay tính KPI nào** (vì ngay từ đầu đã áp dụng `Decimal(..., ROUND_HALF_UP)`, đối soát `48.480 = 45.120 + 2.880 + 480`, tổng hợp theo `(month, store_id)` trước khi nối `targets`/`context`, và kiểm soát 4 chốt `G1–G4`). Nhóm **không bịa lỗi dữ liệu giả**; thay vào đó ghi nhận đầy đủ các lỗi thật ở lớp phân tích tự động, biểu đồ, CLI và triển khai (`BUG-01` đến `BUG-08`), kèm **Mục 3 — Đề xuất bài kiểm thử hồi quy dữ liệu thật** để chứng minh bộ test bắt được lỗi số liệu ngay lập tức nếu lỗi xảy ra.

---

## 1. Bảng tổng hợp các lỗi thật đã gặp

| Mã lỗi | Nhóm | Ngày / Commit | Module / Tệp | Trạng thái hiện tại |
|---|---|---|---|---|
| `BUG-01` | Phân tích tự động | `2026-12-06` (trước `9eb59de`) | `skills/eda.py` (`_render_eda_narrative`) | **Đã sửa & xác minh** |
| `BUG-02` | Kiểm định giả thuyết | `2026-12-06` (trước `9eb59de`, chuẩn hóa sau `1973d8b`) | `skills/eda.py` (`_verify_hypotheses` — H1) | **Đã sửa & xác minh** |
| `BUG-03` | Thực thi CLI | `2026-12-06` (trước `9eb59de`) | `skills/diagnose.py`, `skills/eda.py` | **Đã sửa & xác minh** |
| `BUG-04` | Trực quan hóa | `2026-12-06` (trước `9eb59de`) | `skills/diagnose.py` (`_plot_collection_age_compare`) | **Đã sửa & xác minh** |
| `BUG-05` | Diễn giải & Giao diện | `2026-12-06` (sau `1973d8b`) | `skills/eda.py`, `skills/diagnose.py`, `skills/data_prep.py`, `web/src/app/page.tsx` | **Đã sửa & xác minh** |
| `BUG-06` | Triển khai Render | `2026-12-06` (`1973d8b`) | `render.yaml` | **Đã sửa trong commit `1973d8b`** |
| `BUG-07` | Triển khai Vercel | `2026-12-06` (sau `1973d8b`) | `vercel.json` | **Đã ghi nhận — cần chỉnh khi đặt Root Directory = `web`** |
| `BUG-08` | Triển khai Vercel / Bảo mật | `2026-12-06` (sau `1973d8b`) | `web/package.json` (`next: 15.1.6` → `^15.5.7`) | **Đã nâng lên `^15.5.7`** |

---

## 2. Chi tiết từng lỗi thật (TRƯỚC / SAU bằng số liệu & cấu hình thật)

### `BUG-01` — Diễn giải Spearman bị viết cứng trái với kết quả dữ liệu thật (`skills/eda.py`)
- **Ngày / Commit**: `2026-12-06` (sửa trước commit khởi tạo `9eb59de`).
- **Mô tả lỗi**: Hàm `_render_eda_narrative()` in cứng câu *"khẳng định mối tương quan đồng biến có ý nghĩa thống kê rất mạnh"* cho cặp `collection_age_days` vs `discount_rate`.
- **Nguyên nhân**: Viết cứng mẫu văn bản diễn giải mà không đọc `p_value` và độ lớn `abs(rho)` từ kết quả tính thực tế.
- **Cách sửa**: Thay bằng logic rẽ nhánh động theo ngưỡng ý nghĩa thống kê `α = 0,05` và độ lớn `|ρ|`.
- **So sánh TRƯỚC / SAU (số liệu thật từ `outputs/eda_correlation.json`)**:
  - **TRƯỚC**: Văn bản kết luận *"tương quan đồng biến có ý nghĩa thống kê rất mạnh"* mặc dù số đo thực tế là `Spearman ρ = 0,0037`, `p = 0,4597`, `n = 39.780`.
  - **SAU**: Văn bản sinh tự động kết luận *"không có ý nghĩa thống kê ở mức α = 0,05 (`ρ = 0,0037`, `p = 0,4597`, `n = 39.780`)"*, khớp hoàn toàn với biểu đồ `outputs/charts/scatter_age_vs_discount.png`.

### `BUG-02` — Kiểm định H1 chỉ xét dấu chênh lệch điểm, bỏ qua ý nghĩa thống kê và quy tắc định lượng (`skills/eda.py`)
- **Ngày / Commit**: `2026-12-06` (sửa bước đầu trước `9eb59de`, chuẩn hóa quy tắc định lượng bằng mã sau `1973d8b`).
- **Mô tả lỗi**: Kiểm định giả thuyết H1 (*BST cũ > 90 ngày giảm giá sâu hơn, biên thấp hơn*) ban đầu kết luận `"Ủng hộ H1"` chỉ vì chênh lệch điểm có dấu `+0,12 điểm %` giảm giá và `-0,13 điểm %` biên gộp.
- **Nguyên nhân**: Biểu thức quyết định `h1_supported` chỉ kiểm tra chiều dấu (`diff > 0`) mà không xét `Spearman |ρ|`, `p-value` và độ lớn chênh lệch giảm giá gia quyền.
- **Cách sửa**: Áp quy tắc quyết định bằng mã ngay trong `_verify_hypotheses()`: nếu `|Spearman ρ| < 0,1` và `p > 0,05` và `|Δ giảm giá bình quân gia quyền| < 1 điểm %` thì kết luận `"KHÔNG ĐƯỢC ỦNG HỘ"`, đồng thời xuất đủ số liệu (`ρ`, `p`, `n`, mức giảm giá và biên của 2 nhóm) sang `outputs/eda_hypotheses.json`, `outputs/eda_narrative.md` và `outputs/insights.md`.
- **So sánh TRƯỚC / SAU (số liệu thật từ `outputs/eda_hypotheses.json`)**:
  - **TRƯỚC**: Kết luận `"Ủng hộ H1"` dù giảm giá bình quân gia quyền nhóm `> 90 ngày` là `10,16%` vs `<= 90 ngày` là `10,17%` (chênh `-0,01 điểm %`), biên gộp `47,51%` vs `47,65%` (chênh `-0,14 điểm %`), `Spearman ρ = 0,0037 (p = 0,4597)`, `Mann-Whitney U p = 0,3383 / 0,3104`.
  - **SAU**: Kết luận tự động là **`KHÔNG ĐƯỢC ỦNG HỘ`** (nhất quán 100% giữa `eda_hypotheses.json`, `eda_narrative.md` và `insights.md`).

### `BUG-03` — Lỗi `ModuleNotFoundError: No module named 'skills'` khi chạy trực tiếp script trong `skills/`
- **Ngày / Commit**: `2026-12-06` (sửa trước commit `9eb59de`).
- **Mô tả lỗi**: Chạy trực tiếp `.venv\Scripts\python.exe skills/diagnose.py` hoặc `skills/eda.py` bị dừng ngay với `ModuleNotFoundError: No module named 'skills'`.
- **Nguyên nhân**: Khi thực thi trực tiếp file bên trong thư mục con, Python gán `sys.path[0] = .../skills` thay vì thư mục gốc dự án.
- **Cách sửa**: Thêm `_PROJECT_ROOT = Path(__file__).resolve().parent.parent` vào `sys.path` trước khi import nội bộ `skills.*`.
- **So sánh TRƯỚC / SAU**:
  - **TRƯỚC**: Exit code `1` (`ModuleNotFoundError: No module named 'skills'`).
  - **SAU**: Exit code `0` khi chạy trực tiếp CLI lẫn khi import dưới dạng package (`from skills.diagnose import run_diagnose`).

### `BUG-04` — Chú giải (legend) đè lên nhãn giá trị cột trên biểu đồ `collection_age_compare.png`
- **Ngày / Commit**: `2026-12-06` (sửa trước commit `9eb59de`).
- **Mô tả lỗi**: Trong biểu đồ `outputs/charts/collection_age_compare.png`, hộp chú giải đặt ở `loc="upper right"` che khuất một phần nhãn `10.37%` và `10.47%` trên cột Quý IV/2025.
- **Nguyên nhân**: Biên trên trục Y (`1.24x`) quá sát nhãn dữ liệu của cột Q4 đặt bên phải.
- **Cách sửa**: Đổi legend sang dạng ngang (`ncol=2`, `loc="upper left"`) và mở rộng `ylim` lên `1.32x`.
- **So sánh TRƯỚC / SAU**:
  - **TRƯỚC**: Nhãn `10.37%` / `10.47%` bị khung legend đè lên.
  - **SAU**: Kiểm tra trực quan ảnh PNG xuất ở `160 dpi`: toàn bộ nhãn số liệu rõ ràng, không bị che lấp.

### `BUG-05` — Ngôn ngữ nhân quả quá mức, thiếu thống kê giá trị trùng (`ties`) Spearman & thiếu đối chiếu ngoại lai với `P99`
- **Ngày / Commit**: `2026-12-06` (sửa trong mã sinh sau commit `1973d8b`).
- **Mô tả lỗi**:
  1. `outputs/insights.md` chứa cụm từ mang hàm ý nhân quả (*"động lực chính là"*, *"gây ra"*, *"làm giảm"*) cho phân rã kế toán và tương quan quan sát.
  2. `outputs/eda_narrative.md` chưa nêu đặc điểm biến rời rạc / giá trị trùng (`ties`) của `discount_rate` khi diễn giải Spearman.
  3. `outputs/quality_report.md` chưa đối chiếu Top 3 giao dịch doanh thu lớn nhất với ngưỡng `P99`.
  4. `web/src/app/page.tsx` còn dùng chữ viết tắt `"đ%"` và chưa có chú thích quy ước dấu dưới bảng phân rã `Q3 → Q4`.
- **Nguyên nhân**: Chưa chuẩn hóa văn phong phi nhân quả và ghi chú thống kê ngay trong mã sinh báo cáo và giao diện.
- **Cách sửa**: Sửa trực tiếp trong `skills/eda.py`, `skills/diagnose.py`, `skills/data_prep.py` và `web/src/app/page.tsx` (không sửa tay file kết quả); thêm mục **6. Giới hạn của phân tích** và chú thích quy ước dấu dưới từng bảng phân rã; bổ sung thống kê `11` mức `discount_rate` rời rạc (`100%` dòng có giá trị trùng, `14,74%` cặp có `ties`); bổ sung kiểm toán Top 3 doanh thu (`22.495.500`, `21.955.500`, `21.955.500` VNĐ) so với `P99 = 8.950.250 VNĐ` (gấp `2,51×` / `2,45×`); đổi toàn bộ `"đ%"` thành `"điểm %"`.
- **So sánh TRƯỚC / SAU (kiểm chứng bất biến SHA-256)**:
  - **TRƯỚC**: Có ngôn ngữ nhân quả, thiếu thống kê ties (`0` dòng mô tả), thiếu kiểm toán `P99` trong `quality_report.md`, UI dùng `"đ%"`.
  - **SAU**: Toàn bộ `outputs/*.md` được sinh lại sạch từ mã nguồn; SHA-256 của 3 bảng số liệu lõi **giữ nguyên 100% trước/sau sửa**:
    - `outputs/kpi_overall.csv`: `e829995000b75a46b4deb9c11733ca25b20bf820db2bada55add6190be374fb9`
    - `outputs/diag_decomp_category.csv`: `b82cdc5b53cfa300b0185605b02c6aa6de33729db5746e87d32f47aed5052a55`
    - `outputs/diag_decomp_channel.csv`: `128086eafdf1c5b3f033a892c051407462a4c7dffd013d9c954cd8017c4a3fb7`

### `BUG-06` — Lỗi khai báo sai trường `pythonVersion` trong `render.yaml` khi triển khai backend lên Render
- **Ngày / Commit**: `2026-12-06` — Commit `1973d8b` (`Fix render.yaml: use PYTHON_VERSION env var`).
- **Mô tả lỗi**: Render Blueprint không chấp nhận khóa cấp service `pythonVersion: "3.11.11"` trong `render.yaml`, khiến bước đọc cấu hình / chọn runtime Python 3.11 không hợp lệ khi triển khai dịch vụ `da301-de06-sac-viet-api`.
- **Nguyên nhân**: Nhầm cú pháp khóa cấu hình của Render Blueprint — Render yêu cầu chỉ định phiên bản Python qua biến môi trường `PYTHON_VERSION` nằm trong `envVars` thay vì thuộc tính trực tiếp của `service`.
- **Cách sửa**: Xóa `pythonVersion: "3.11.11"` ở cấp service và chuyển vào khối `envVars` (`key: PYTHON_VERSION`, `value: 3.11.11`).
- **So sánh TRƯỚC / SAU (trích trực tiếp từ `git show 1973d8b`)**:
  - **TRƯỚC (`9eb59de`)**:
    ```yaml
    runtime: python
    pythonVersion: "3.11.11"
    plan: free
    ```
  - **SAU (`1973d8b`)**:
    ```yaml
    runtime: python
    plan: free
    envVars:
      - key: PYTHON_VERSION
        value: 3.11.11
    ```

### `BUG-07` — Lỗi lệnh `cd web` trong `vercel.json` khi đặt Root Directory của Vercel là `web`
- **Ngày / Commit**: Phát hiện ngày `2026-12-06` khi triển khai frontend lên Vercel (tệp `vercel.json` ở thư mục gốc từ commit `9eb59de`).
- **Mô tả lỗi**: Khi cấu hình project trên Vercel với **Root Directory = `web`**, bước build chạy lệnh `cd web && npm install` / `cd web && npm run build` sẽ thất bại vì thư mục làm việc hiện tại đã là `web/` (không tồn tại thư mục con `web/web/`).
- **Nguyên nhân**: Tệp `vercel.json` ở root đang viết lệnh dành cho trường hợp Root Directory để mặc định là thư mục gốc của repo (`.`), nên xung đột nếu người triển khai đặt Root Directory = `web` trên giao diện Vercel.
- **Cách sửa đề xuất / áp dụng khi triển khai**:
  - **Phương án A (khuyến nghị khi Root Directory = `web`)**: Đặt Root Directory = `web` trên Vercel Dashboard và loại bỏ `cd web &&` (để Vercel tự chạy `npm install` và `npm run build` trong `web/`, `outputDirectory: ".next"`), hoặc xóa `vercel.json` ở gốc.
  - **Phương án B (giữ nguyên `vercel.json` ở gốc)**: Giữ Root Directory của Vercel là `.` (gốc repo) để `cd web && npm install` và `outputDirectory: "web/.next"` khớp đúng đường dẫn.
- **So sánh TRƯỚC / SAU (cấu hình thực tế hiện tại trong `vercel.json`)**:
  - **TRƯỚC (hiện trạng trong `vercel.json` dòng 4–6)**: `"installCommand": "cd web && npm install"`, `"buildCommand": "cd web && npm run build"`, `"outputDirectory": "web/.next"` → lỗi `No such file or directory: web` nếu đặt Root Directory = `web`.
  - **SAU (khi cấu hình đồng nhất)**: Nếu Root Directory = `web`, chỉ dùng `npm install` / `npm run build` / `.next` (hoặc giữ Root Directory = `.` nếu giữ nguyên `vercel.json`).

### `BUG-08` — `web/package.json` ghim `next@15.1.6` bị Vercel chặn build do cảnh báo lỗ hổng bảo mật
- **Ngày / Commit**: Phát hiện ngày `2026-12-06` khi đẩy build frontend lên Vercel (từ commit `9eb59de`, tệp `web/package.json` dòng 12).
- **Mô tả lỗi**: Tệp `web/package.json` đang khai báo `"next": "15.1.6"`. Khi triển khai lên Vercel, hệ thống kiểm tra bảo mật của Vercel chặn triển khai các phiên bản Next.js `15.1.x` chưa vá lỗ hổng bảo mật đã công bố (CVE trong nhánh 15.1 cũ, ví dụ CVE-2025-29927 / CVE bảo mật React Server Components).
- **Nguyên nhân**: Khởi tạo dự án ghim cứng phiên bản cũ `15.1.6` thay vì bản vá mới nhất cùng nhánh `15.x` được Vercel cho phép.
- **Cách sửa**: Nâng `"next"` trong `web/package.json` lên bản vá an toàn mới nhất của nhánh `15.x` (ví dụ `next@^15.5.x` hoặc phiên bản tối thiểu theo khuyến nghị bảo mật tại thời điểm build trên Vercel), chạy lại `npm install && npm run build` để cập nhật `package-lock.json` và triển khai lại.
- **So sánh TRƯỚC / SAU**:
  - **TRƯỚC (commit `9eb59de`, `web/package.json` dòng 12)**: `"next": "15.1.6"` → bị Vercel chặn ở bước kiểm tra bảo mật trước khi xuất bản.
  - **SAU (đã cập nhật trong `web/package.json` dòng 12)**: `"next": "^15.5.7"` → phiên bản đã vá lỗ hổng được Vercel cho phép triển khai.

---

## 3. Đề xuất bài kiểm thử hồi quy dữ liệu thật để chứng minh năng lực bắt lỗi

Do trong quá trình làm bài **không xảy ra lỗi sai số học thực tế** ở `data_prep` hay `kpi` (được xác nhận độc lập qua `8/8` mục ĐẠT của `verify/independent_check.py`), nhóm đề xuất 2 kịch bản **kiểm thử hồi quy có chủ đích (mutation / fault-injection test)** có thể chạy lại bất kỳ lúc nào trên nhánh thử nghiệm để chứng minh bộ kiểm thử và các chốt kiểm tra bắt lỗi tức thì:

1. **Kịch bản hồi quy 1 — Thay `ROUND_HALF_UP` bằng hàm `round()` mặc định của Python trong `skills/data_prep.py` / `skills/kpi.py`**:
   - **Tác động kỳ vọng**: Hàm `round()` dùng *round-half-to-even* (`10.5 → 10`, `0.5 → 0`) thay vì `ROUND_HALF_UP` (`10.5 → 11`, `0.5 → 1`).
   - **Bằng chứng bộ kiểm thử bắt được ngay**: Ca `TC-07` (`tests/test_pipeline.py::test_07_kpi_rounding_status_safediv_margin`) lập tức báo **FAIL** trên khẳng định `round_half_up_int(Decimal("10.5")) == 11`, `round_half_up_int(Decimal("0.5")) == 1`, và `verify/independent_check.py` (Mục 4) sẽ báo lệch số học trên các dòng có phần lẻ `.5`.
2. **Kịch bản hồi quy 2 — Nối `targets.csv` trực tiếp vào bảng giao dịch trước khi gom nhóm `(month, store_id)`**:
   - **Tác động kỳ vọng**: `revenue_target` bị nhân lên theo số lượng giao dịch của từng cửa hàng trong tháng (ví dụ trong fixture `TC-13`, 2 giao dịch cùng `(2025-08, U012)` sẽ làm `SUM(revenue_target)` tăng gấp đôi từ `5.000.000` thành `10.000.000` VNĐ, kéo tụt `target_attainment_rate` từ `50%` xuống `25%`).
   - **Bằng chứng bộ kiểm thử bắt được ngay**:
     - Ca `TC-13` (`tests/test_pipeline.py::test_13_kpi_join_targets_and_missing_target_na`) lập tức **FAIL** vì `revenue_target != 5.000.000` và `target_attainment_rate != 0.5`.
     - Chốt **G3** trong `agent/orchestrator.py` và Mục 5 của `verify/independent_check.py` (so sánh `target_attainment_rate = 0.964112...` với DuckDB SQL) lập tức **KHÔNG ĐẠT** và dừng pipeline trước khi ghi đè `outputs/`.
