# Chẩn đoán Thay đổi Lợi nhuận gộp Q3 vs Q4/2025 & Khuyến nghị Hành động — Sắc Việt (Đề 06)

> Nguồn truy vết 100% từ mã: `outputs/diag_q3_q4_overall.csv`, `outputs/diag_decomp_category.csv`, `outputs/diag_decomp_channel.csv`, `outputs/diag_decomp_region.csv`, `outputs/diag_decomp_segment.csv`, `outputs/diag_collection_age.csv`, `outputs/diag_hypotheses_q3_q4.json` và 3 biểu đồ trong `outputs/charts/`.

## 1. Trả lời trực tiếp câu hỏi nghiệp vụ (So sánh Q3 vs Q4/2025 — cùng phạm vi 30 cửa hàng)

Trên cùng phạm vi **30 cửa hàng** giữa Quý III (`07–09/2025`) và Quý IV (`10–12/2025`), tổng lợi nhuận gộp của Sắc Việt thay đổi **-910,733,495 VNĐ** (-9.55%, từ **9,537,329,070** xuống **8,626,595,575 VNĐ**), trong khi doanh thu thay đổi **-433,655,047 VNĐ** (-2.20%, từ 19,677,736,686 xuống 19,244,081,639 VNĐ) dù tổng sản lượng bán hoàn tất tăng **+774 sản phẩm** (+2.38%, từ 32,534 lên 33,308 sản phẩm; số đơn `COMPLETED` thay đổi -448 đơn, -4.44%).

Trong phép phân rã kế toán theo nhóm hàng, **phần lớn biến động lợi nhuận gộp được giải thích bởi hiệu ứng giảm giá (-764.44 triệu VNĐ trên tổng -910.73 triệu VNĐ, tương đương 83.9% quy mô |ΔGP|)**, đi cùng với mức giảm giá bình quân gia quyền tăng **+3.56 điểm %** (từ **6.89%** lên **10.45%**) và biên lợi nhuận gộp giảm **-3.64 điểm %** (từ **48.47%** xuống **44.83%**). Tỷ lệ giao dịch đề nghị đổi hàng biến động nhẹ **-0.03 điểm %** (từ 74.59% xuống 74.56%).

> **Lưu ý nguyên tắc phân rã**: Mỗi chiều (`category`, `channel`, `region`, `segment`) là một phân hoạch rời nhau độc lập có tổng đóng góp đúng bằng **100,00%** của `ΔGP` (`-910,733,495 VNĐ`). Tuyệt đối **không cộng đóng góp giữa hai chiều khác nhau**.

## 2. Phân rã đóng góp và cơ chế theo Nhóm hàng (`category`) và Kênh bán (`channel`)

### Công thức phân rã cơ chế từng nhóm `k` (phép phân rã kế toán khớp tuyệt đối tới từng VNĐ)
- `ΔGP_k = Volume_k + Discount_k + PriceCostMix_k`, trong đó:
  - `Volume_k = (Q4_k - Q3_k) × m3_k = ScaleVolume_k + ShareMix_k` (tách thành phần quy mô sản lượng chung và dịch chuyển tỷ trọng giữa các nhóm).
  - `Discount_k = -Q4_k × p4_k × (d4_k - d3_k)` (thành phần thay đổi tỷ lệ giảm giá gia quyền tính trên doanh thu gốc Q4).
  - `PriceCostMix_k = Q4_k × [(p4_k - p3_k)(1 - d3_k) - (c4_k - c3_k)] + Rounding_k` (thành phần cơ cấu giá niêm yết/SKU, giá vốn đơn vị và làm tròn).

### Chiều 1: Theo Nhóm hàng (`diag_decomp_category.csv` — xem `outputs/charts/waterfall_category.png`)

| Nhóm hàng | `GP Q3` (VNĐ) | `GP Q4` (VNĐ) | `ΔGP` (VNĐ) | `% đóng góp Δ` | `Δ` Giảm giá | Hiệu ứng Khối lượng (VNĐ) | Hiệu ứng Giảm giá (VNĐ) | Hiệu ứng Giá/Vốn/Mix SKU (VNĐ) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `DRESS` | 2,405,100,692 | 1,937,867,656 | **-467,233,036** | +51.3% | +3.54 điểm % | -231,448,232 | -169,738,595 | -66,046,209 |
| `BOTTOM` | 2,409,171,550 | 2,062,835,611 | **-346,335,939** | +38.0% | +3.62 điểm % | -103,721,671 | -186,920,625 | -55,693,643 |
| `ACCESSORY` | 2,295,351,296 | 1,966,320,800 | **-329,030,496** | +36.1% | +3.57 điểm % | -60,233,873 | -175,307,627 | -93,488,996 |
| `TOP` | 2,427,705,532 | 2,659,571,508 | **+231,865,976** | -25.5% | +3.51 điểm % | +606,136,395 | -232,471,740 | -141,798,679 |
| **Tổng chiều `category` (ASSERT KHỚP)** | **9,537,329,070** | **8,626,595,575** | **-910,733,495** | **100.0%** | **+3.56 điểm %** | **+210,732,618** (Scale +226,897,790 + Mix -16,165,172) | **-764,438,587** | **-357,027,526** |

> **Chú thích dấu**: `% đóng góp Δ` dương nghĩa là nhóm đó góp vào mức **GIẢM** của lợi nhuận gộp; âm nghĩa là bù lại.

### Chiều 2: Theo Kênh bán (`diag_decomp_channel.csv` — xem `outputs/charts/waterfall_channel.png`)

| Kênh bán | `GP Q3` (VNĐ) | `GP Q4` (VNĐ) | `ΔGP` (VNĐ) | `% đóng góp Δ` | `Δ` Giảm giá | Hiệu ứng Khối lượng (VNĐ) | Hiệu ứng Giảm giá (VNĐ) | Hiệu ứng Giá/Vốn/Mix SKU (VNĐ) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `LIVE` | 3,125,796,090 | 2,105,471,057 | **-1,020,325,033** | +112.0% | +11.98 điểm % | -114,508,780 | -794,732,415 | -111,083,838 |
| `STORE` | 3,235,648,136 | 3,095,338,675 | **-140,309,461** | +15.4% | -0.27 điểm % | +6,767,907 | +18,817,624 | -165,894,992 |
| `WEB` | 3,175,884,844 | 3,425,785,843 | **+249,900,999** | -27.4% | -0.13 điểm % | +332,692,307 | +9,745,406 | -92,536,714 |
| **Tổng chiều `channel` (ASSERT KHỚP)** | **9,537,329,070** | **8,626,595,575** | **-910,733,495** | **100.0%** | **+3.56 điểm %** | **+224,951,434** (Scale +226,897,790 + Mix -1,946,356) | **-766,169,384** | **-369,515,545** |

> **Chú thích dấu**: `% đóng góp Δ` dương nghĩa là nhóm đó góp vào mức **GIẢM** của lợi nhuận gộp; âm nghĩa là bù lại.

### Chiều bổ sung: Vùng miền (`diag_decomp_region.csv`) & Phân khúc khách hàng (`diag_decomp_segment.csv`)

- **Theo vùng (`region`, tổng khớp 100% `ΔGP`)**: `BAC`: -353,038,716 VNĐ (+38.8%, ΔGG +3.52 điểm %); `NAM`: -320,556,914 VNĐ (+35.2%, ΔGG +3.83 điểm %); `TRUNG`: -237,137,865 VNĐ (+26.0%, ΔGG +3.34 điểm %).
- **Theo phân khúc (`segment`, tổng khớp 100% `ΔGP`)**: `PRIORITY`: -502,415,230 VNĐ (+55.2%, ΔGG +3.50 điểm %); `REGULAR`: -274,634,575 VNĐ (+30.2%, ΔGG +3.50 điểm %); `NEW`: -133,683,690 VNĐ (+14.7%, ΔGG +3.69 điểm %).

## 3. Kiểm chứng H1, H2 ở cấp Q3 vs Q4 (kết luận do mã quyết định) & So sánh Tuổi bộ sưu tập (`<= 90` vs `> 90` ngày)

- **Giả thuyết H1 (Q3–Q4/2025, `diag_hypotheses_q3_q4.json`) — Kết luận: `KHÔNG ĐƯỢC ỦNG HỘ`**.
  - *Quy tắc kiểm định bằng mã*: Nếu |Spearman rho| < 0.1 và p > 0.05 và |chênh lệch giảm giá gia quyền| < 1 điểm % -> KHÔNG ĐƯỢC ỦNG HỘ; nếu chênh lệch >= 1 điểm %, biên giảm và có ý nghĩa thống kê (p < 0.05) -> ĐƯỢC ỦNG HỘ.
  - *Số liệu kiểm chứng Q3+Q4 gộp (`n = 19,716`)*: `Spearman ρ = 0.0125` (`p = 0.0792`), giảm giá gia quyền `>90` vs `<=90` = `8.72%` vs `8.57%` (chênh **+0.15 điểm %**, `< 1 điểm %`), biên gộp `46.64%` vs `46.75%` (chênh **-0.11 điểm %**).
  - *Chi tiết từng quý*: Q3 (`n = 10,082`, `ρ = 0.0067`, `p = 0.5007`): giảm giá >90 vs ≤90 là `6.92%` vs `6.79%` (+0.13 điểm %), biên gộp `48.45%` vs `48.52%`; Q4 (`n = 9,634`, `ρ = 0.0145`, `p = 0.1546`): giảm giá >90 vs ≤90 là `10.47%` vs `10.37%` (+0.10 điểm %), biên gộp `44.81%` vs `44.89%`.
  - *So sánh đa chiều cả năm (`diag_collection_age.csv`, xem `outputs/charts/collection_age_compare.png`)*: nhóm `> 90` ngày có quy mô lớn hơn về số đơn (`30,694` vs `9,086`) và tổng lợi nhuận gộp (`28,243,020,107` vs `8,436,768,572` VNĐ), nhưng **hiệu suất trên từng giao dịch gần như tương đương**: lợi nhuận gộp/đơn là `920,148` vs `928,546` VNĐ, biên gộp `47.54%` vs `47.66%`, giảm giá gia quyền `7.80%` vs `7.69%`, tỷ lệ đổi hàng `74.85%` vs `74.36%`. Trong Q4, cả hai nhóm tuổi cùng ghi nhận mức giảm giá cao (`10.37%` ở ≤90 ngày và `10.47%` ở >90 ngày).
- **Giả thuyết H2 (Q3–Q4/2025) — Kết luận: `ĐƯỢC ỦNG HỘ`**: Nếu |hiệu ứng giảm giá| / |ΔGP| >= 5% và (|hiệu ứng cơ cấu nhóm hàng| hoặc |hiệu ứng cơ cấu kênh|) / |ΔGP| >= 1% -> ĐƯỢC ỦNG HỘ; ngược lại -> KHÔNG ĐƯỢC ỦNG HỘ. Trong phép phân rã kế toán cho tổng `ΔGP = -910,733,495 VNĐ`, hiệu ứng giảm giá là `-764,438,587 VNĐ` (83.9% `|ΔGP|` theo chiều `category`; `-766,169,384 VNĐ` theo chiều `channel`), hiệu ứng dịch chuyển cơ cấu nhóm hàng là `-16,165,172 VNĐ` (và cơ cấu kênh `-1,946,356 VNĐ`), hiệu ứng giá/vốn là `-357,027,526 VNĐ`, đối nghịch với hiệu ứng quy mô khối lượng dương `+226,897,790 VNĐ`.

## 4. Ba phát hiện cốt lõi (3 Insights từ số liệu thật)

### Insight 1: Phần lớn biến động lợi nhuận gộp Q3→Q4 (-910.73 triệu VNĐ) được giải thích bởi hiệu ứng giảm giá trong phép phân rã kế toán
- Giữa Q3 và Q4/2025, tỷ lệ giảm giá gia quyền toàn chuỗi tăng từ **6.89%** lên **10.45%** (**+3.56 điểm %**), đi cùng mức giảm biên lợi nhuận gộp **-3.64 điểm %** (từ 48.47% xuống 44.83%).
- Trong phép phân rã kế toán theo `category`, **phần lớn biến động được giải thích bởi hiệu ứng giảm giá (-764.44 triệu VNĐ trên tổng -910.73 triệu VNĐ, tương đương 83.9% quy mô |ΔGP|)**, trong khi hiệu ứng tăng trưởng sản lượng chung (`ScaleVolume = +226,897,790 VNĐ`) chỉ tương đương **29.7%** quy mô hiệu ứng giảm giá. Thành phần cơ cấu giá niêm yết & giá vốn (`PriceCostMix`) đóng góp thêm **-357,027,526 VNĐ** vào mức giảm.

### Insight 2: Phân hóa rõ rệt theo cơ cấu Nhóm hàng — `DRESS`, `BOTTOM`, `ACCESSORY` giảm lợi nhuận gộp trong khi `TOP` là nhóm duy nhất tăng
- Cả 4 nhóm hàng đều có mức tăng giảm giá gia quyền tương đồng (khoảng **+3,51 đến +3,62 điểm %**), nhưng đóng góp vào `ΔGP` phân hóa mạnh theo dịch chuyển cơ cấu sản lượng (`diag_decomp_category.csv`):
  - **`DRESS`** đóng góp mức giảm lớn nhất với `ΔGP` = **-467,233,036 VNĐ** (**+51.3%** tổng `ΔGP`), tương ứng với sự thu hẹp tỷ trọng sản lượng (24.88% → 21.96%, hiệu ứng khối lượng `-231,448,232` VNĐ) và mức tăng giảm giá (+3.54 điểm %, hiệu ứng giảm giá `-169,738,595` VNĐ).
  - **`TOP`** là nhóm **duy nhất ghi nhận lợi nhuận gộp tăng** (**+231,865,976 VNĐ**, `-25.5%` vào `ΔGP` — dấu âm tức bù lại một phần mức giảm tổng), gắn với tỷ trọng sản lượng tăng từ 25.98% lên 31.71% (`Volume = +606,136,395` VNĐ) vượt trên phần hiệu ứng giảm giá (`-232,471,740` VNĐ).

### Insight 3: Biến động tập trung ở kênh `LIVE` và mức giảm giá Q4 dàn trải đều giữa hai nhóm tuổi bộ sưu tập
- Ở chiều kênh bán (`diag_decomp_channel.csv`), **`LIVE`** có `ΔGP` = **-1,020,325,033 VNĐ** (**+112.0%** tổng `ΔGP`), trong đó hiệu ứng giảm giá giải thích **-794.73 triệu VNĐ trên tổng -1,020.33 triệu VNĐ của kênh (77.9%)** khi tỷ lệ giảm giá gia quyền tăng **+11.98 điểm %** (từ 6.69% lên 18.67%), cùng hiệu ứng khối lượng `-114,508,780` VNĐ. Ngược lại, **`WEB`** tăng **+249,900,999 VNĐ** (`-27.4%` — bù lại một phần mức giảm tổng, ΔGG -0.13 điểm %).
- Song song đó, bảng tuổi bộ sưu tập (`diag_collection_age.csv`) cho thấy trong Q4 mức giảm giá tăng đồng loạt ở cả hàng mới `≤ 90 ngày` (**10.37%**, biên gộp 44.89%) lẫn hàng cũ `> 90 ngày` (**10.47%**, biên gộp 44.81%), phản ánh mức chiết khấu Q4 chưa phân tách theo tuổi bộ sưu tập.

## 5. Hai hành động khuyến nghị ưu tiên

### Hành động 1: Thí điểm cơ chế trần giảm giá phân tầng theo kênh bán và tuổi bộ sưu tập
- **Đối tượng áp dụng**: Kênh **`LIVE`** (mức giảm giá Q4 đạt 18.67%, đóng góp +112.0% tổng `ΔGP`) và nhóm hàng **tuổi bộ sưu tập `≤ 90 ngày`** (mức giảm giá Q4 đạt 10.37%).
- **Cách thực hiện**: Thiết kế thử nghiệm A/B có đối chứng trên một nhóm phiên bán `LIVE`/cửa hàng trước khi nhân rộng: áp trần chiết khấu thấp hơn cho bộ sưu tập mới `≤ 90 ngày` (chuyển một phần ưu đãi sang ngưỡng giá trị đơn tối thiểu), đồng thời tập trung mức giảm sâu có mục tiêu cho SKU tồn kho dài ngày `> 90 ngày`.
- **KPI theo dõi**: (1) Tỷ lệ giảm giá gia quyền theo kênh & nhóm tuổi (`weighted_discount_rate`); (2) Biên lợi nhuận gộp tổng `SUM(g)/SUM(r)` (mục tiêu theo dõi vùng 47%–48%); (3) Lợi nhuận gộp tổng `SUM(g)` và tỷ lệ hoàn thành chỉ tiêu `SUM(r)/SUM(revenue_target)`; (4) Tỷ lệ đề nghị đổi hàng (`exchange_request_rate`, ngưỡng tham chiếu ~75%).
- **Giới hạn & giả định**: Chưa ước lượng độ co giãn cầu theo giá; cần đánh giá tác động thực tế lên sản lượng và tỷ lệ chuyển đổi trong thí nghiệm A/B trước khi điều chỉnh đồng loạt.

### Hành động 2: Tái phân bổ ngân sách khuyến mại và thử nghiệm gói bán chéo giữa `TOP` và `DRESS`, `BOTTOM`, `ACCESSORY`
- **Đối tượng áp dụng**: Các nhóm có lợi nhuận gộp Q4 suy giảm mạnh là **`DRESS`** (`ΔGP = -467,233,036 VNĐ`, tỷ trọng sản lượng -2.92 điểm %), **`BOTTOM`** và **`ACCESSORY`**, kết hợp lưu lượng từ nhóm **`TOP`** (`ΔGP = +231,865,976 VNĐ`, tỷ trọng sản lượng Q4 đạt 31.71%).
- **Cách thực hiện**: Thử nghiệm gói bán chéo (`bundle`) gắn `TOP` với `DRESS`/`BOTTOM`/`ACCESSORY` thay vì chiết khấu đơn lẻ sâu trên toàn bộ rổ hàng; đồng thời rà soát cơ cấu SKU có giá vốn cao trong Q4 (thành phần `PriceCostMix` toàn chuỗi là -357,027,526 VNĐ).
- **KPI theo dõi**: (1) Tỷ trọng sản lượng và đóng góp `ΔGP` theo từng `category` (`diag_decomp_category.csv`); (2) Lợi nhuận gộp bình quân/đơn vị (`gp_per_unit`) và giá trị đơn hoàn tất bình quân (`avg_completed_order_value`); (3) Tỷ lệ hoàn thành chỉ tiêu doanh thu theo `(month, store_id)`.
- **Giới hạn & giả định**: Dữ liệu hiện tại ở mức `1 dòng = 1 mặt hàng` nên chưa quan sát trực tiếp hành vi giỏ hàng nhiều món trong cùng hóa đơn; hiệu quả bán chéo phụ thuộc tồn kho size/màu thực tế và cần kiểm chứng bằng thí nghiệm có kiểm soát.

## 6. Giới hạn của phân tích

1. **Phân rã là phép kế toán, không chứng minh nhân quả**: Phép phân rã cộng tính (`ΔGP = Volume + Discount + PriceCostMix`) chỉ phân tách đóng góp thành phần về mặt số học từ dữ liệu đã xảy ra; không chứng minh rằng thay đổi giảm giá là nguyên nhân nhân quả duy nhất của biến động khối lượng hay lợi nhuận.
2. **Chỉ có dữ liệu năm 2025 và là dữ liệu giả lập**: Toàn bộ dữ liệu chuỗi Sắc Việt là dữ liệu giả lập phục vụ học tập và chỉ bao phủ năm 2025 (chưa có dữ liệu nhiều năm để tách riêng yếu tố mùa vụ cuối năm).
3. **Chưa ước lượng độ co giãn cầu theo giá (price elasticity)**: Dữ liệu quan sát không đủ để định lượng chính xác sản lượng sẽ thay đổi bao nhiêu % khi tăng/giảm tỷ lệ chiết khấu, nên mọi điều chỉnh giá/chiết khấu cần thí nghiệm A/B có đối chứng.
4. **Tương quan không phải nhân quả & phạm vi chi phí**: Tương quan quan sát có thể chịu nhiễu bởi các biến chưa đo lường (tồn kho, ngân sách quảng cáo/sàn LIVE, chương trình tiếp thị); ngoài ra, lợi nhuận trong bài chỉ là **lợi nhuận gộp** (chưa trừ chi phí cố định, hoa hồng sàn và chi phí xử lý đổi hàng) và mỗi dòng giao dịch chỉ ghi nhận một mặt hàng.
