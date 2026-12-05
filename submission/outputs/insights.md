# Chẩn đoán Thay đổi Lợi nhuận gộp Q3 vs Q4/2025 & Khuyến nghị Hành động — Sắc Việt (Đề 06)

> Nguồn truy vết 100% từ mã: `outputs/diag_q3_q4_overall.csv`, `outputs/diag_decomp_category.csv`, `outputs/diag_decomp_channel.csv`, `outputs/diag_decomp_region.csv`, `outputs/diag_decomp_segment.csv`, `outputs/diag_collection_age.csv`, `outputs/diag_hypotheses_q3_q4.json` và 3 biểu đồ trong `outputs/charts/`.

## 1. Trả lời trực tiếp câu hỏi nghiệp vụ (So sánh Q3 vs Q4/2025 — cùng phạm vi 30 cửa hàng)

Trên cùng phạm vi **30 cửa hàng** giữa Quý III (`07–09/2025`) và Quý IV (`10–12/2025`), tổng lợi nhuận gộp của Sắc Việt thay đổi **-910,733,495 VNĐ** (-9.55%, từ **9,537,329,070** xuống **8,626,595,575 VNĐ**), trong khi doanh thu chỉ giảm **-433,655,047 VNĐ** (-2.20%, từ 19,677,736,686 xuống 19,244,081,639 VNĐ) dù tổng sản lượng bán hoàn tất tăng **+774 sản phẩm** (+2.38%, từ 32,534 lên 33,308 sản phẩm; số đơn `COMPLETED` thay đổi -448 đơn, -4.44%).

Động lực chính của cú sụt giảm lợi nhuận gộp là **mức giảm giá bình quân gia quyền tăng mạnh +3.56 điểm %** (từ **6.89%** lên **10.45%**), kéo biên lợi nhuận gộp giảm **-3.64 điểm %** (từ **48.47%** xuống **44.83%**). Tỷ lệ giao dịch đề nghị đổi hàng biến động nhẹ **-0.03 điểm %** (từ 74.59% xuống 74.56%).

> **Lưu ý nguyên tắc phân rã**: Mỗi chiều (`category`, `channel`, `region`, `segment`) là một phân hoạch rời nhau độc lập có tổng đóng góp đúng bằng **100,00%** của `ΔGP` (`-910,733,495 VNĐ`). Tuyệt đối **không cộng đóng góp giữa hai chiều khác nhau**.

## 2. Phân rã đóng góp và cơ chế theo Nhóm hàng (`category`) và Kênh bán (`channel`)

### Công thức phân rã cơ chế từng nhóm `k` (khớp tuyệt đối tới từng VNĐ)
- `ΔGP_k = Volume_k + Discount_k + PriceCostMix_k`, trong đó:
  - `Volume_k = (Q4_k - Q3_k) × m3_k = ScaleVolume_k + ShareMix_k` (tách tăng trưởng sản lượng chung và dịch chuyển tỷ trọng giữa các nhóm).
  - `Discount_k = -Q4_k × p4_k × (d4_k - d3_k)` (tác động trực tiếp của thay đổi tỷ lệ giảm giá gia quyền lên doanh thu gốc Q4).
  - `PriceCostMix_k = Q4_k × [(p4_k - p3_k)(1 - d3_k) - (c4_k - c3_k)] + Rounding_k` (tác động cơ cấu giá niêm yết/SKU, giá vốn đơn vị và làm tròn).

### Chiều 1: Theo Nhóm hàng (`diag_decomp_category.csv` — xem `outputs/charts/waterfall_category.png`)

| Nhóm hàng | `GP Q3` (VNĐ) | `GP Q4` (VNĐ) | `ΔGP` (VNĐ) | Tỷ trọng đóng góp `ΔGP` | `Δ` Giảm giá | Hiệu ứng Khối lượng (VNĐ) | Hiệu ứng Giảm giá (VNĐ) | Hiệu ứng Giá/Vốn/Mix SKU (VNĐ) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `DRESS` | 2,405,100,692 | 1,937,867,656 | **-467,233,036** | +51.3% | +3.54 điểm % | -231,448,232 | -169,738,595 | -66,046,209 |
| `BOTTOM` | 2,409,171,550 | 2,062,835,611 | **-346,335,939** | +38.0% | +3.62 điểm % | -103,721,671 | -186,920,625 | -55,693,643 |
| `ACCESSORY` | 2,295,351,296 | 1,966,320,800 | **-329,030,496** | +36.1% | +3.57 điểm % | -60,233,873 | -175,307,627 | -93,488,996 |
| `TOP` | 2,427,705,532 | 2,659,571,508 | **+231,865,976** | -25.5% | +3.51 điểm % | +606,136,395 | -232,471,740 | -141,798,679 |
| **Tổng chiều `category` (ASSERT KHỚP)** | **9,537,329,070** | **8,626,595,575** | **-910,733,495** | **100.0%** | **+3.56 điểm %** | **+210,732,618** (Scale +226,897,790 + Mix -16,165,172) | **-764,438,587** | **-357,027,526** |

### Chiều 2: Theo Kênh bán (`diag_decomp_channel.csv` — xem `outputs/charts/waterfall_channel.png`)

| Kênh bán | `GP Q3` (VNĐ) | `GP Q4` (VNĐ) | `ΔGP` (VNĐ) | Tỷ trọng đóng góp `ΔGP` | `Δ` Giảm giá | Hiệu ứng Khối lượng (VNĐ) | Hiệu ứng Giảm giá (VNĐ) | Hiệu ứng Giá/Vốn/Mix SKU (VNĐ) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `LIVE` | 3,125,796,090 | 2,105,471,057 | **-1,020,325,033** | +112.0% | +11.98 điểm % | -114,508,780 | -794,732,415 | -111,083,838 |
| `STORE` | 3,235,648,136 | 3,095,338,675 | **-140,309,461** | +15.4% | -0.27 điểm % | +6,767,907 | +18,817,624 | -165,894,992 |
| `WEB` | 3,175,884,844 | 3,425,785,843 | **+249,900,999** | -27.4% | -0.13 điểm % | +332,692,307 | +9,745,406 | -92,536,714 |
| **Tổng chiều `channel` (ASSERT KHỚP)** | **9,537,329,070** | **8,626,595,575** | **-910,733,495** | **100.0%** | **+3.56 điểm %** | **+224,951,434** (Scale +226,897,790 + Mix -1,946,356) | **-766,169,384** | **-369,515,545** |

### Chiều bổ sung: Vùng miền (`diag_decomp_region.csv`) & Phân khúc khách hàng (`diag_decomp_segment.csv`)

- **Theo vùng (`region`, tổng khớp 100% `ΔGP`)**: `BAC`: -353,038,716 VNĐ (+38.8%, ΔGG +3.52 điểm %); `NAM`: -320,556,914 VNĐ (+35.2%, ΔGG +3.83 điểm %); `TRUNG`: -237,137,865 VNĐ (+26.0%, ΔGG +3.34 điểm %).
- **Theo phân khúc (`segment`, tổng khớp 100% `ΔGP`)**: `PRIORITY`: -502,415,230 VNĐ (+55.2%, ΔGG +3.50 điểm %); `REGULAR`: -274,634,575 VNĐ (+30.2%, ΔGG +3.50 điểm %); `NEW`: -133,683,690 VNĐ (+14.7%, ΔGG +3.69 điểm %).

## 3. Kiểm chứng H1, H2 ở cấp Q3 vs Q4 & So sánh Tuổi bộ sưu tập (`<= 90` vs `> 90` ngày)

- **Giả thuyết H1 (Q3–Q4/2025, `diag_hypotheses_q3_q4.json`)**: **Không ủng hộ H1 ở cấp Q3–Q4/2025 (chênh lệch giảm giá và biên gộp giữa nhóm > 90 ngày và <= 90 ngày rất nhỏ và không có ý nghĩa thống kê ở mức α = 0.05)**.
  - Trong Q3: `discount` gia quyền >90 vs ≤90 ngày là 6.92% vs 6.79% (chênh +0.13 điểm %, `p = 0.1597`); biên gộp 48.45% vs 48.52% (`p = 0.3355`).
  - Trong Q4: `discount` gia quyền >90 vs ≤90 ngày là 10.47% vs 10.37% (chênh +0.10 điểm %, `p = 0.1810`); biên gộp 44.81% vs 44.89% (`p = 0.1411`).
  - So sánh đa chiều cả năm (`diag_collection_age.csv`, xem `outputs/charts/collection_age_compare.png`): nhóm `> 90` ngày chiếm quy mô lớn hơn nhiều về số đơn (`30,694` vs `9,086`) và tổng lợi nhuận gộp (`28,243,020,107` vs `8,436,768,572` VNĐ), nhưng **hiệu suất trên từng giao dịch gần như tương đương**: lợi nhuận gộp/đơn là `920,148` vs `928,546` VNĐ, biên gộp `47.54%` vs `47.66%`, giảm giá gia quyền `7.80%` vs `7.69%`, tỷ lệ đổi hàng `74.85%` vs `74.36%`. Trong Q4, cả hai nhóm tuổi cùng bị tăng chiết khấu mạnh lên mức `10.37%` (≤90 ngày) và `10.47%` (>90 ngày).
  - *Giới hạn H1*: Phân tích quan sát trên dữ liệu bán hàng lịch sử, chưa kiểm soát biến nhiễu theo từng SKU cụ thể và chưa có bằng chứng thí nghiệm nhân quả.
- **Giả thuyết H2 (Q3–Q4/2025)**: **Ủng hộ H2** — Dù tổng sản lượng Q4 tăng +774 sản phẩm (hiệu ứng quy mô `ScaleVolume` dương +226,897,790 VNĐ), hiệu ứng tăng chiết khấu (`-764,438,587` VNĐ theo chiều `category`; `-766,169,384` VNĐ theo chiều `channel`), dịch chuyển cơ cấu nhóm hàng/kênh (`-16,165,172` VNĐ ở `category`; `-1,946,356` VNĐ ở `channel`) và cơ cấu giá/vốn (`-357,027,526` VNĐ) đã lấn át hoàn toàn tăng trưởng khối lượng. *Giới hạn H2*: Phân rã theo chiều category và theo chiều channel là hai lát cắt độc lập của cùng một tổng ΔGP (tuyệt đối không cộng gộp hai chiều); phân rã cộng tính mô tả đóng góp kế toán/quan sát chứ không chứng minh quan hệ nhân quả giữa chiết khấu và cầu tiêu thụ.

## 4. Ba phát hiện cốt lõi (3 Insights từ số liệu thật)

### Insight 1: Tăng giảm giá diện rộng là nguyên nhân chi phối cú giảm 910,733,495 VNĐ lợi nhuận gộp Q4 — lấn át tăng trưởng sản lượng
- Giữa Q3 và Q4/2025, tỷ lệ giảm giá gia quyền toàn chuỗi nhảy từ **6.89%** lên **10.45%** (**+3.56 điểm %**), làm biên lợi nhuận gộp sụt **-3.64 điểm %** (từ 48.47% xuống 44.83%).
- Phân rã cơ chế theo `category` cho thấy riêng **hiệu ứng giảm giá** làm bốc hơi **-764,438,587 VNĐ** lợi nhuận gộp (tương đương **83.9%** tổng mức giảm `|ΔGP|`), trong khi tăng trưởng sản lượng chung (`ScaleVolume = +226,897,790 VNĐ`) chỉ bù đắp được khoảng **29.7%** phần lợi nhuận bị mất do chiết khấu. Ngoài ra, cơ cấu giá niêm yết & giá vốn (`PriceCostMix`) giảm thêm **-357,027,526 VNĐ**. Lưu ý đây là đóng góp kế toán/quan sát, không kết luận nhân quả rằng giảm giá là nguyên nhân duy nhất tạo ra lượng tăng sản lượng.

### Insight 2: Phân hóa mạnh theo cơ cấu Nhóm hàng — `DRESS`, `BOTTOM`, `ACCESSORY` sụt giảm sâu trong khi `TOP` là nhóm duy nhất tăng lợi nhuận gộp
- Cả 4 nhóm hàng đều chịu mức tăng giảm giá tương đương nhau (quanh **+3,51 đến +3,62 điểm %**), nhưng kết quả lợi nhuận gộp phân hóa rõ rệt theo dịch chuyển cơ cấu sản lượng (`diag_decomp_category.csv`):
  - **`DRESS`** là nhóm kéo giảm mạnh nhất với `ΔGP` = **-467,233,036 VNĐ** (đóng góp **+51.3%** tổng mức giảm), do đồng thời mất tỷ trọng sản lượng (24.88% → 21.96%, hiệu ứng khối lượng `-231,448,232` VNĐ) và tăng giảm giá (+3.54 điểm %, hiệu ứng giảm giá `-169,738,595` VNĐ).
  - **`TOP`** là nhóm **duy nhất tăng lợi nhuận gộp** (**+231,865,976 VNĐ**, góp -25.5% vào `ΔGP`, tức bù đắp ngược chiều giảm) nhờ tỷ trọng sản lượng nhảy từ 25.98% lên 31.71% (`Volume = +606,136,395` VNĐ), đủ vượt qua lực kéo giảm do chiết khấu (`-232,471,740` VNĐ) dù `TOP` có giá bán gốc bình quân thấp hơn 3 nhóm còn lại.

### Insight 3: Kênh `LIVE` gánh phần lớn mức sụt giảm lợi nhuận gộp Q4 và chính sách chiết khấu Q4 chưa phân hóa theo tuổi bộ sưu tập
- Ở chiều kênh bán (`diag_decomp_channel.csv`), **`LIVE`** giảm sâu nhất với `ΔGP` = **-1,020,325,033 VNĐ** (chiếm **+112.0%** tổng mức giảm), khi tỷ lệ giảm giá gia quyền tăng **+11.98 điểm %** (từ 6.69% lên 18.67%, hiệu ứng giảm giá `-794,732,415` VNĐ) và hiệu ứng khối lượng đạt `-114,508,780` VNĐ. Trong khi đó **`WEB`** biến động ở mức **+249,900,999 VNĐ** (chiếm -27.4%, ΔGG -0.13 điểm %).
- Đồng thời, dữ liệu tuổi bộ sưu tập (`diag_collection_age.csv`) cho thấy chiết khấu Q4 bị đẩy lên đồng loạt ở cả hàng mới `≤ 90 ngày` (**10.37%**, biên gộp 44.89%) lẫn hàng cũ `> 90 ngày` (**10.47%**, biên gộp 44.81%) — cho thấy chương trình giảm giá Q4 mang tính dàn trải thay vì tập trung xả tồn kho dài ngày.

## 5. Hai hành động khuyến nghị ưu tiên

### Hành động 1: Tái thiết kế trần giảm giá có điều kiện theo kênh bán và tuổi bộ sưu tập (chấm dứt chiết khấu dàn trải)
- **Đối tượng áp dụng**: Kênh **`LIVE`** (nơi gánh +112.0% tổng mức giảm `ΔGP` và có mức giảm giá Q4 lên tới 18.67%) cùng toàn bộ mã hàng thuộc nhóm **tuổi bộ sưu tập `≤ 90 ngày`** (hiện đang bị giảm giá bình quân tới 10.37% trong Q4).
- **Cách thực hiện**: Thiết lập cơ chế phân tầng trần chiết khấu (discount cap): giữ mức chiết khấu thấp cho bộ sưu tập mới `≤ 90 ngày` (thay giảm giá trực tiếp bằng ưu đãi kèm ngưỡng giá trị đơn tối thiểu/bundle), chỉ cho phép mức giảm sâu có mục tiêu cho SKU tồn kho dài ngày `> 90 ngày` và thí điểm trước trên một nhóm cửa hàng/phiên bán `LIVE` có đối chứng.
- **KPI theo dõi**: (1) Tỷ lệ giảm giá gia quyền theo kênh & nhóm tuổi (`weighted_discount_rate`, mục tiêu thu hẹp áp lực giảm giá Q4 trên hàng `≤ 90 ngày`); (2) Biên lợi nhuận gộp tổng `SUM(g)/SUM(r)` (giữ ngưỡng ≥ 47%–48%); (3) Lợi nhuận gộp tổng `SUM(g)` và tỷ lệ hoàn thành chỉ tiêu `SUM(r)/SUM(revenue_target)`; (4) Tỷ lệ đề nghị đổi hàng (`exchange_request_rate`, cảnh báo nếu vượt ngưỡng nền ~75%).
- **Giới hạn & giả định**: Phân tích lịch sử chỉ phản ánh tương quan quan sát, **không chứng minh quan hệ nhân quả** về độ co giãn cầu theo giá; nếu siết chiết khấu quá nhanh mà không thử nghiệm A/B có kiểm soát có thể làm giảm sản lượng hoặc tỷ lệ chuyển đổi trên kênh nhạy cảm giá.

### Hành động 2: Tái phân bổ ngân sách khuyến mại và cơ cấu trưng bày giữa nhóm dẫn dắt khối lượng (`TOP`) và các nhóm biên/đơn giá cao bị hụt sản lượng (`DRESS`, `BOTTOM`, `ACCESSORY`)
- **Đối tượng áp dụng**: Nhóm hàng **`DRESS`** (`ΔGP = -467,233,036 VNĐ`, mất tỷ trọng sản lượng -2.92 điểm %) và **`BOTTOM`/`ACCESSORY`**, kết hợp tối ưu bán chéo từ nhóm **`TOP`** (nhóm duy nhất tăng lợi nhuận gộp +231,865,976 VNĐ nhờ tăng tỷ trọng sản lượng lên 31.71%).
- **Cách thực hiện**: Tận dụng lưu lượng và sức mua tốt của `TOP` để thiết kế gói bán chéo (`cross-sell`/`bundle` kèm `DRESS`, `BOTTOM`, `ACCESSORY`) nhằm phục hồi sản lượng cho các nhóm có lợi nhuận gộp/đơn vị cao hơn thay vì giảm giá sâu đơn lẻ; đồng thời rà soát lại rổ SKU có chi phí vốn cao trong Q4 (phần `PriceCostMix` toàn chuỗi âm -357,027,526 VNĐ).
- **KPI theo dõi**: (1) Tỷ trọng sản lượng và đóng góp `ΔGP` theo từng `category` (`diag_decomp_category.csv`); (2) Lợi nhuận gộp bình quân/đơn vị (`gp_per_unit`) và giá trị đơn hoàn tất bình quân (`avg_completed_order_value`); (3) Tỷ lệ hoàn thành chỉ tiêu doanh thu theo `(month, store_id)`.
- **Giới hạn & giả định**: Hiệu quả bán chéo phụ thuộc vào tồn kho thực tế theo size/màu và hành vi giỏ hàng nhiều món (dữ liệu hiện tại mỗi dòng là 1 giao dịch 1 mặt hàng nên chưa đo trực tiếp tỷ lệ mua kèm trong cùng hóa đơn); cần theo dõi thử nghiệm theo cửa hàng/kênh trước khi mở rộng toàn chuỗi.
