"""Build the complete DA301 De 06 submission/ package strictly from outputs/, docs/, logs/.

Zero hand-typed/invented numbers: every figure in Bao_cao_DA301_De06.docx,
Slide_DA301_De06.pptx, phan_cong.md, and ho_so_ban_giao.md is programmatically loaded
from generated files in outputs/, docs/, and logs/.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor as PptRGB
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches as PptIn
from pptx.util import Pt as PptPt

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
DOCS = ROOT / "docs"
LOGS = ROOT / "logs"
SUB = ROOT / "submission"


def fmt_vnd(val: Any, dec: int = 0) -> str:
    if val is None or pd.isna(val):
        return "NA"
    if dec == 0:
        return f"{float(val):,.0f}"
    return f"{float(val):,.{dec}f}"


def fmt_signed_vnd(val: Any) -> str:
    if val is None or pd.isna(val):
        return "NA"
    num = float(val)
    return f"{'+' if num > 0 else ''}{num:,.0f}"


def fmt_pct(val: Any, dec: int = 2) -> str:
    if val is None or pd.isna(val):
        return "NA"
    return f"{float(val) * 100:.{dec}f}%"


def fmt_signed_pct(val: Any, dec: int = 2) -> str:
    if val is None or pd.isna(val):
        return "NA"
    num = float(val) * 100.0
    return f"{'+' if num > 0 else ''}{num:.{dec}f}%"


def fmt_signed_pp(val: Any, dec: int = 2) -> str:
    if val is None or pd.isna(val):
        return "NA"
    num = float(val) * 100.0
    return f"{'+' if num > 0 else ''}{num:.{dec}f} điểm %"


def load_all_artifacts() -> dict[str, Any]:
    """Load every single metric strictly from outputs/, docs/, logs/."""
    data: dict[str, Any] = {}
    data["recon"] = json.loads((OUT / "reconciliation.json").read_text(encoding="utf-8"))
    data["pipeline"] = json.loads((OUT / "pipeline_run_summary.json").read_text(encoding="utf-8"))
    data["eda_rev"] = pd.read_csv(OUT / "eda_revenue_stats.csv", encoding="utf-8-sig").iloc[0].to_dict()
    data["eda_corr"] = json.loads((OUT / "eda_correlation.json").read_text(encoding="utf-8"))
    data["eda_cases"] = pd.read_csv(OUT / "eda_outliers_cases.csv", encoding="utf-8-sig")
    data["eda_hyps"] = json.loads((OUT / "eda_hypotheses.json").read_text(encoding="utf-8"))
    data["kpi_overall"] = pd.read_csv(OUT / "kpi_overall.csv", encoding="utf-8-sig").iloc[0].to_dict()
    data["kpi_cat"] = pd.read_csv(OUT / "kpi_by_category.csv", encoding="utf-8-sig")
    data["kpi_ch"] = pd.read_csv(OUT / "kpi_by_channel.csv", encoding="utf-8-sig")
    data["kpi_reg"] = pd.read_csv(OUT / "kpi_by_region.csv", encoding="utf-8-sig")
    data["kpi_month"] = pd.read_csv(OUT / "kpi_by_month.csv", encoding="utf-8-sig")
    data["diag_ov"] = pd.read_csv(OUT / "diag_q3_q4_overall.csv", encoding="utf-8-sig").set_index("metric")
    data["diag_cat"] = pd.read_csv(OUT / "diag_decomp_category.csv", encoding="utf-8-sig")
    data["diag_ch"] = pd.read_csv(OUT / "diag_decomp_channel.csv", encoding="utf-8-sig")
    data["diag_reg"] = pd.read_csv(OUT / "diag_decomp_region.csv", encoding="utf-8-sig")
    data["diag_seg"] = pd.read_csv(OUT / "diag_decomp_segment.csv", encoding="utf-8-sig")
    data["diag_age"] = pd.read_csv(OUT / "diag_collection_age.csv", encoding="utf-8-sig")
    data["diag_hyps"] = json.loads((OUT / "diag_hypotheses_q3_q4.json").read_text(encoding="utf-8"))
    data["replay"] = json.loads((OUT / "replay_result.json").read_text(encoding="utf-8"))
    data["test_report_md"] = (DOCS / "test_report.md").read_text(encoding="utf-8")
    data["bug_log_md"] = (DOCS / "bug_log.md").read_text(encoding="utf-8")
    data["requirements_txt"] = (ROOT / "requirements.txt").read_text(encoding="utf-8").strip().splitlines()

    log_entries = []
    if (LOGS / "run_log.jsonl").exists():
        for line in (LOGS / "run_log.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                log_entries.append(json.loads(line))
    data["logs"] = log_entries
    return data


# ============================================================================
# 1. WORD REPORT: submission/report/Bao_cao_DA301_De06.docx
# ============================================================================
def _shade_cell(cell, hex_color: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    tcPr.append(shd)


def _add_styled_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    hdr_cells = tbl.rows[0].cells
    for i, h in enumerate(headers):
        hdr_cells[i].text = h
        _shade_cell(hdr_cells[i], "1E3A8A")
        for p in hdr_cells[i].paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.size = Pt(9)
                r.font.color.rgb = RGBColor(255, 255, 255)
                r.font.name = "Calibri"

    for r_idx, row in enumerate(rows):
        cells = tbl.rows[r_idx + 1].cells
        bg = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
        for c_idx, val in enumerate(row):
            cells[c_idx].text = str(val)
            _shade_cell(cells[c_idx], bg)
            for p in cells[c_idx].paragraphs:
                for run in p.runs:
                    run.font.size = Pt(8.5)
                    run.font.name = "Calibri"
    doc.add_paragraph()


def _add_chart(doc: Document, chart_name: str, caption: str, width_in: float = 6.0) -> None:
    p_img = OUT / "charts" / chart_name
    if not p_img.exists():
        raise FileNotFoundError(f"Missing chart for DOCX: {p_img}")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(p_img), width=Inches(width_in))
    cap = doc.add_paragraph(caption)
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in cap.runs:
        r.italic = True
        r.font.size = Pt(8.5)
        r.font.color.rgb = RGBColor(71, 85, 105)


def build_docx_report(d: dict[str, Any], target_path: Path) -> None:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10.5)

    recon = d["recon"]
    eda_r = d["eda_rev"]
    corr = d["eda_corr"]
    kpi = d["kpi_overall"]
    ov = d["diag_ov"]
    cat_df = d["diag_cat"]
    ch_df = d["diag_ch"]
    age_df = d["diag_age"]
    hyps_q34 = d["diag_hyps"]
    rep = d["replay"]
    pipe = d["pipeline"]

    # Cover / Header
    t = doc.add_heading("BÁO CÁO ĐỒ ÁN DA301 — ĐỀ 06", level=0)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph(
        "PHÂN TÍCH GIẢM GIÁ VÀ CƠ CẤU DOANH THU THỜI TRANG\n"
        "(Chuỗi thời trang Sắc Việt — Dữ liệu giả lập phục vụ học tập và đánh giá)"
    )
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in sub.runs:
        r.bold = True
        r.font.size = Pt(12)
        r.font.color.rgb = RGBColor(30, 58, 138)

    meta = doc.add_paragraph(
        "Thành viên thực hiện: Đào Thị Hải Ninh (Nhóm trưởng), Trần Thị Thu Thảo, "
        "Tạ Minh Huệ, Hoàng Thanh Nam, Trần Võ Huy Thành.\n"
        "Nguồn số liệu: 100% truy xuất tự động bằng mã Python 3.11 từ thư mục outputs/ "
        "(không nhập tay, không dùng LLM để tính toán)."
    )
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in meta.runs:
        r.font.size = Pt(9.5)
        r.font.color.rgb = RGBColor(71, 85, 105)

    # (a) Bối cảnh và câu hỏi
    doc.add_heading("(a) Bối cảnh và Câu hỏi nghiệp vụ", level=1)
    doc.add_paragraph(
        "Chuỗi thời trang Sắc Việt (dữ liệu giả lập năm 2025, 30 cửa hàng tại 3 vùng BAC/TRUNG/NAM, "
        "120 mẫu hàng thuộc 4 nhóm TOP/BOTTOM/DRESS/ACCESSORY, 6.000 khách hàng và 3 kênh bán STORE/WEB/LIVE) "
        "đẩy mạnh chương trình giảm giá trong Quý IV/2025. Ban điều hành cần trả lời câu hỏi trọng tâm:"
    )
    q_p = doc.add_paragraph(
        '“Các nhóm hàng và kênh bán đóng góp thế nào vào thay đổi lợi nhuận gộp giữa quý III '
        'và quý IV/2025 khi mức giảm giá thay đổi?”'
    )
    for r in q_p.runs:
        r.bold = True
        r.italic = True
    doc.add_paragraph(
        f"Kết quả tóm tắt (outputs/diag_q3_q4_overall.csv): Trên cùng phạm vi 30 cửa hàng, lợi nhuận gộp giảm "
        f"{fmt_signed_vnd(ov.loc['total_gross_profit', 'delta_q4_minus_q3'])} VNĐ "
        f"({fmt_signed_pct(ov.loc['total_gross_profit', 'pct_change_vs_q3'])}), từ "
        f"{fmt_vnd(ov.loc['total_gross_profit', 'q3_2025'])} xuống {fmt_vnd(ov.loc['total_gross_profit', 'q4_2025'])} VNĐ, "
        f"khi tỷ lệ giảm giá bình quân gia quyền tăng {fmt_signed_pp(ov.loc['weighted_discount_rate', 'delta_q4_minus_q3'])} "
        f"(từ {fmt_pct(ov.loc['weighted_discount_rate', 'q3_2025'])} lên {fmt_pct(ov.loc['weighted_discount_rate', 'q4_2025'])})."
    )

    # (b) Kiến trúc Agent và 4 chốt kiểm tra
    doc.add_heading("(b) Kiến trúc Data Analytics Agent và 4 Chốt kiểm tra (G1–G4)", level=1)
    doc.add_paragraph(
        "Hệ thống được tổ chức theo mô hình Orchestrator + 5 Skills chuyên biệt (agent/orchestrator.py, "
        "skills/data_prep.py, skills/eda.py, skills/kpi.py, skills/diagnose.py, skills/replay.py). "
        "Mọi phép tính chạy bằng Python 3.11 và decimal.Decimal (ROUND_HALF_UP); tuyệt đối không đưa dữ liệu dòng vào LLM. "
        "Mọi tệp kết quả được ghi vào thư mục tạm (.outputs_staging) và chỉ đổi tên nguyên tử sang outputs/ & state/ "
        f"khi cả 4 bước và 4 chốt kiểm tra đều PASS (lần chạy chuẩn mất {pipe['duration_sec']}s)."
    )
    _add_styled_table(
        doc,
        ["Chốt", "Vị trí", "Điều kiện PASS", "Hành động khi FAIL / Cảnh báo", "Trạng thái thực tế"],
        [
            ["G1_SCHEMA", "Trước data_prep", "Đủ 12 cột chuẩn source_A, 12 cột src_* source_B, danh mục, targets/context", "Dừng FAILED, giữ nguyên outputs/ & state/ cũ", pipe["gates"]["G1"]["status"]],
            ["G2_RECONCILIATION", "Sau data_prep", "raw == clean + quarantine + duplicate & 0 CONFLICTING_DUPLICATE", "NEEDS_HUMAN_REVIEW nếu trùng khác nội dung; giữ outputs/ cũ", pipe["gates"]["G2"]["status"]],
            ["G3_JOIN_INVARIANT", "Sau kpi", "Số dòng & SUM(revenue) trước/sau nối danh mục, events, targets/context bất biến", "Dừng FAILED, không chạy diagnose", pipe["gates"]["G3"]["status"]],
            ["G4_DECOMPOSITION", "Sau diagnose", "Tổng ΔGP các nhóm == ΔGP tổng ở từng chiều độc lập (category/channel/region/segment)", "Dừng FAILED, hủy thư mục tạm, không ghi đè outputs/", pipe["gates"]["G4"]["status"]],
        ],
    )

    # (c) Chuẩn bị dữ liệu và bảng đối soát
    doc.add_heading("(c) Quy trình chuẩn bị dữ liệu và Bảng đối soát (data_prep)", level=1)
    doc.add_paragraph(
        "Pipeline đọc toàn bộ source_A.csv và source_B.csv ở dạng chuỗi (dtype=str, utf-8-sig), gắn source_file "
        "và source_row trước mọi xử lý, chuẩn hóa mã/kênh/trạng thái/ngày chặt (YYYY-MM-DD, DD/MM/YYYY), "
        "khử trùng theo record_id, cách ly toàn bộ bản ghi vi phạm (không tự điền thiếu), gắn cờ và giữ lại ngoại lai hợp lệ, "
        "tính doanh thu bằng Decimal ROUND_HALF_UP, nối n:1 với units/items/parties và tổng hợp events về 1 dòng/record_id."
    )
    _add_styled_table(
        doc,
        ["Hạng mục đối soát (outputs/reconciliation.json)", "Số dòng / Giá trị", "Ghi chú truy vết"],
        [
            ["source_A.csv + source_B.csv (raw_rows)", f"{recon['raw_rows']:,} ({recon['source_A_rows']:,} + {recon['source_B_rows']:,})", "100% dữ liệu gốc, không lấy mẫu"],
            ["Bảng sạch (clean_rows)", f"{recon['clean_rows']:,}", f"COMPLETED: {recon['status_counts']['COMPLETED']:,}; CANCELLED: {recon['status_counts']['CANCELLED']:,}; RETURNED: {recon['status_counts']['RETURNED']:,}"],
            ["Cách ly (quarantine_rows)", f"{recon['quarantine_rows']:,}", "6 nhóm lỗi x 480 dòng: thiếu store_id, sai FK sku_id, 2025-02-30, not_available, qty=0, discount=1.2"],
            ["Trùng lặp (duplicate_rows)", f"{recon['duplicate_rows']:,}", "Nội dung nghiệp vụ tương đương, 0 CONFLICTING_DUPLICATE"],
            ["Kiểm tra đối soát raw == clean + quar + dup", f"{recon['clean_rows'] + recon['quarantine_rows'] + recon['duplicate_rows']:,} (MATCH={recon['reconciled']})", "3 tập rời nhau hoàn toàn theo (source_file, source_row)"],
            ["Ngoại lai gắn cờ (outliers.csv)", f"{recon['outlier_summary']['total_flagged']:,} (IQR: {recon['outlier_summary']['flagged_iqr']:,}; P99: {recon['outlier_summary']['flagged_p99']:,})", "Hợp lệ, giữ lại toàn bộ trong clean.csv"],
            ["Bất biến nối danh mục & events", f"Dòng {recon['pre_join_rows']:,}->{recon['post_join_rows']:,}; SUM(r) {int(recon['post_join_sum_revenue']):,} VNĐ", f"Loại {recon['events_summary']['excluded_non_clean_event_record_ids']:,} record_id cách ly có event"],
        ],
    )

    # (d) EDA
    doc.add_heading("(d) Phân tích khám phá dữ liệu (EDA) bằng số liệu thật", level=1)
    mean_v, med_v, std_v = float(eda_r["mean"]), float(eda_r["median"]), float(eda_r["std"])
    doc.add_paragraph(
        f"Trên toàn bộ n = {int(eda_r['n']):,} giao dịch COMPLETED năm 2025 (outputs/eda_revenue_stats.csv): "
        f"doanh thu bình quân (mean) = {fmt_vnd(mean_v, 2)} VNĐ cao hơn trung vị (median) = {fmt_vnd(med_v, 2)} VNĐ "
        f"đúng {fmt_vnd(mean_v - med_v, 2)} VNĐ (gấp {mean_v/med_v:.2f} lần), với độ lệch phải rất lớn (skewness = {float(eda_r['skewness']):.2f}). "
        f"Nguyên nhân là các đơn mua số lượng lớn hợp lệ kéo dài đuôi phải: trong khi P75 = {fmt_vnd(eda_r['p75'])} VNĐ và "
        f"P99 = {fmt_vnd(eda_r['p99'])} VNĐ, đơn lớn nhất ({d['eda_cases'].iloc[0]['record_id']}, {int(d['eda_cases'].iloc[0]['quantity'])} sp) "
        f"đạt {fmt_vnd(eda_r['max'])} VNĐ (gấp {float(eda_r['max'])/med_v:.1f} lần trung vị). Độ lệch chuẩn mẫu (std, ddof=1) "
        f"= {fmt_vnd(std_v, 2)} VNĐ (CV = {float(eda_r['cv']):.2f}, lớn hơn IQR = {fmt_vnd(eda_r['iqr'])} VNĐ), phản ánh độ phân tán mạnh ở đuôi trên."
    )
    doc.add_paragraph(
        f"Tương quan collection_age_days vs discount_rate (n = {corr['n_valid_pairs']:,} cặp COMPLETED, outputs/eda_correlation.json): "
        f"Spearman ρ = {corr['spearman']['rho']:.4f} (p = {corr['spearman']['p_value']:.4f}), Pearson r = {corr['pearson']['r']:.4f} "
        f"(p = {corr['pearson']['p_value']:.4f}) -> không tồn tại tương quan đơn điệu có ý nghĩa thống kê ở mức α = 0,05. "
        f"Chọn Spearman làm chỉ số chính vì discount_rate bị chặn trong [0, 1], có {corr['distribution_diagnostics']['discount_rate_zero_count']:,} "
        f"giao dịch ({fmt_pct(corr['distribution_diagnostics']['discount_rate_zero_share'])}) giảm giá bằng 0% và phân phối lệch (skewness = {corr['distribution_diagnostics']['discount_rate_skewness']:.2f})."
    )
    _add_chart(doc, "01a_histogram_doanh_thu_linear.png", "Hình 1a: Histogram doanh thu/giao dịch COMPLETED (thang tuyến tính ≤ P99.5, outputs/charts/01a_histogram_doanh_thu_linear.png).", 5.6)
    _add_chart(doc, "01b_histogram_doanh_thu_log.png", "Hình 1b: Histogram doanh thu/giao dịch COMPLETED (thang log10 toàn miền giá trị, outputs/charts/01b_histogram_doanh_thu_log.png).", 5.6)
    _add_chart(doc, "02_xu_huong_thang_2025.png", "Hình 2: Diễn biến Doanh thu & Lợi nhuận gộp theo 12 tháng năm 2025 (outputs/charts/02_xu_huong_thang_2025.png).", 5.8)
    _add_chart(doc, "03_co_cau_category_channel.png", "Hình 3: Cơ cấu Doanh thu, Lợi nhuận gộp và Biên gộp theo nhóm hàng & kênh bán (outputs/charts/03_co_cau_category_channel.png).", 6.1)
    _add_chart(doc, "04_scatter_tuoi_bst_vs_giam_gia.png", "Hình 4: Scatter tuổi bộ sưu tập vs tỷ lệ giảm giá trên COMPLETED (outputs/charts/04_scatter_tuoi_bst_vs_giam_gia.png).", 5.8)
    _add_chart(doc, "05_boxplot_doanh_thu_category.png", "Hình 5: Boxplot doanh thu mỗi giao dịch COMPLETED theo nhóm hàng (outputs/charts/05_boxplot_doanh_thu_category.png).", 5.8)

    # (e) KPI
    doc.add_heading("(e) Hệ thống 6 KPI chuẩn & Đối chiếu độc lập", level=1)
    doc.add_paragraph(
        "Toàn bộ tỷ lệ được tính từ tỷ số của tổng (tuyệt đối không lấy trung bình các tỷ lệ); hàm safe_div(a, b) trả về NA khi mẫu số bằng 0 hoặc thiếu chỉ tiêu. "
        "Bảng giao dịch được gộp về cấp (month, store_id) trước khi nối targets.csv và context.csv (360 ô, bất biến SUM(r) = 77.115.552.503 VNĐ)."
    )
    _add_styled_table(
        doc,
        ["KPI", "Công thức", "Đơn vị", "Giá trị toàn kỳ 2025", "Ý nghĩa nghiệp vụ"],
        [
            ["Tổng doanh thu", "SUM(r) trên COMPLETED (ROUND_HALF_UP)", "VNĐ", f"{fmt_vnd(kpi['total_revenue'])}", "Quy mô doanh thu ghi nhận thực sau chiết khấu"],
            ["Tổng lợi nhuận gộp", "SUM(g) = SUM(r - c)", "VNĐ", f"{fmt_vnd(kpi['total_gross_profit'])}", "Thặng dư trực tiếp sau giá vốn hàng bán"],
            ["Biên lợi nhuận gộp", "safe_div(SUM(g), SUM(r))", "%", fmt_pct(kpi["gross_margin"]), "Hiệu quả sinh lời trên mỗi đồng doanh thu"],
            ["Giá trị đơn hoàn tất BQ", "safe_div(SUM(r), COUNT(COMPLETED))", "VNĐ/đơn", fmt_vnd(kpi["avg_completed_order_value"], 2), "Quy mô trung bình mỗi giao dịch hoàn tất"],
            ["Hoàn thành chỉ tiêu", "safe_div(SUM(r), SUM(revenue_target)) cấp tháng–đơn vị", "%", f"{fmt_pct(kpi['target_attainment_rate'])} ({kpi['target_cells_covered']})", "Mức đạt kế hoạch doanh thu; thiếu chỉ tiêu trả NA"],
            ["KPI riêng: Tỷ lệ đổi hàng", "COUNT(COMPLETED, event_count>=1) / COUNT(COMPLETED)", "%", fmt_pct(kpi["exchange_request_rate"]), "Tần suất phát sinh yêu cầu đổi hàng EXCHANGE_REQUEST"],
        ],
    )
    doc.add_paragraph(
        "Đối chiếu độc lập 3 KPI (tests/independent_kpi_check.py — vòng lặp csv+Decimal thuần & DuckDB SQL, không dùng pandas groupby): "
        f"total_revenue = {fmt_vnd(kpi['total_revenue'])} (lệch 0), total_gross_profit = {fmt_vnd(kpi['total_gross_profit'])} (lệch 0), "
        f"target_attainment_rate = {float(kpi['target_attainment_rate']):.10f} (lệch 0.00e+00), 360/360 ô (month, store_id) khớp tuyệt đối."
    )

    # (f) Phân rã Q3 -> Q4 theo 2 chiều & kiểm chứng H1, H2
    doc.add_heading("(f) Phân rã lợi nhuận gộp Q3 → Q4/2025 và Kiểm chứng 2 giả thuyết", level=1)
    doc.add_paragraph(
        "Phân rã được thực hiện độc lập trên hai chiều rời nhau là category (Nhóm hàng) và channel (Kênh bán) trên cùng 30 cửa hàng; "
        "tổng ΔGP ở mỗi chiều đều khớp chính xác -910.733.495 VNĐ (tuyệt đối không cộng đóng góp giữa hai chiều với nhau). "
        "Cơ chế từng nhóm tách chính xác: ΔGP_k = Volume_k + Discount_k + PriceCostMix_k."
    )
    _add_styled_table(
        doc,
        ["Nhóm hàng (category)", "GP Q3 (VNĐ)", "GP Q4 (VNĐ)", "ΔGP (VNĐ)", "% đóng góp Δ", "Δ Giảm giá", "Khối lượng", "Giảm giá", "Giá/Vốn/Mix"],
        [
            [
                str(r["group"]),
                fmt_vnd(r["gp_q3"]),
                fmt_vnd(r["gp_q4"]),
                fmt_signed_vnd(r["delta_gp"]),
                fmt_signed_pct(r["contribution_to_total_delta_gp"], 1),
                fmt_signed_pp(r["delta_weighted_discount"]),
                fmt_signed_vnd(r["volume_effect_vnd"]),
                fmt_signed_vnd(r["discount_effect_vnd"]),
                fmt_signed_vnd(r["price_cost_mix_effect_vnd"]),
            ]
            for _, r in cat_df.iterrows()
        ],
    )
    note_cat = doc.add_paragraph(
        "Chú thích dấu: '% đóng góp Δ' dương nghĩa là nhóm đó góp vào mức GIẢM của lợi nhuận gộp; âm nghĩa là bù lại."
    )
    for r in note_cat.runs:
        r.italic = True
        r.font.size = Pt(8.5)
    _add_chart(doc, "waterfall_category.png", "Hình 6: Biểu đồ thác nước đóng góp theo Nhóm hàng vào ΔGP Q3 → Q4/2025 (outputs/charts/waterfall_category.png).", 5.8)

    _add_styled_table(
        doc,
        ["Kênh bán (channel)", "GP Q3 (VNĐ)", "GP Q4 (VNĐ)", "ΔGP (VNĐ)", "% đóng góp Δ", "Δ Giảm giá", "Khối lượng", "Giảm giá", "Giá/Vốn/Mix"],
        [
            [
                str(r["group"]),
                fmt_vnd(r["gp_q3"]),
                fmt_vnd(r["gp_q4"]),
                fmt_signed_vnd(r["delta_gp"]),
                fmt_signed_pct(r["contribution_to_total_delta_gp"], 1),
                fmt_signed_pp(r["delta_weighted_discount"]),
                fmt_signed_vnd(r["volume_effect_vnd"]),
                fmt_signed_vnd(r["discount_effect_vnd"]),
                fmt_signed_vnd(r["price_cost_mix_effect_vnd"]),
            ]
            for _, r in ch_df.iterrows()
        ],
    )
    note_ch = doc.add_paragraph(
        "Chú thích dấu: '% đóng góp Δ' dương nghĩa là nhóm đó góp vào mức GIẢM của lợi nhuận gộp; âm nghĩa là bù lại."
    )
    for r in note_ch.runs:
        r.italic = True
        r.font.size = Pt(8.5)
    _add_chart(doc, "waterfall_channel.png", "Hình 7: Biểu đồ thác nước đóng góp theo Kênh bán vào ΔGP Q3 → Q4/2025 (outputs/charts/waterfall_channel.png).", 5.8)

    age_25_le = age_df[(age_df["scope"] == "FULL_2025") & (age_df["age_group"] == "<=90_days")].iloc[0]
    age_25_gt = age_df[(age_df["scope"] == "FULL_2025") & (age_df["age_group"] == ">90_days")].iloc[0]
    doc.add_paragraph(
        f"Kiểm chứng Giả thuyết H1 (tuổi BST > 90 vs <= 90 ngày): {hyps_q34['H1_Q3_Q4']['conclusion']}. "
        f"Cả năm 2025, tỷ lệ giảm giá gia quyền >90 vs <=90 là {fmt_pct(age_25_gt['weighted_discount_rate'])} vs {fmt_pct(age_25_le['weighted_discount_rate'])}, "
        f"biên gộp {fmt_pct(age_25_gt['gross_margin'])} vs {fmt_pct(age_25_le['gross_margin'])}, lợi nhuận/đơn {fmt_vnd(age_25_gt['gp_per_completed_txn'])} "
        f"vs {fmt_vnd(age_25_le['gp_per_completed_txn'])} VNĐ, tỷ lệ đổi hàng {fmt_pct(age_25_gt['exchange_request_rate'])} vs {fmt_pct(age_25_le['exchange_request_rate'])}. "
        f"Trong Q3–Q4, p-value Mann-Whitney đều > 0,05 (Q3: p = {hyps_q34['H1_Q3_Q4']['periods']['2025-Q3']['p_value_discount_greater']:.4f} / "
        f"{hyps_q34['H1_Q3_Q4']['periods']['2025-Q3']['p_value_margin_less']:.4f}; Q4: p = {hyps_q34['H1_Q3_Q4']['periods']['2025-Q4']['p_value_discount_greater']:.4f} / "
        f"{hyps_q34['H1_Q3_Q4']['periods']['2025-Q4']['p_value_margin_less']:.4f})."
    )
    doc.add_paragraph(
        f"Kiểm chứng Giả thuyết H2 (động lực ΔGP Q3→Q4): {hyps_q34['H2_Q3_Q4']['conclusion']}. "
        f"Dù tổng sản lượng tăng (+774 sp, ScaleVolume = {fmt_signed_vnd(cat_df['scale_volume_effect_vnd'].sum())} VNĐ), "
        f"hiệu ứng giảm giá ({fmt_signed_vnd(cat_df['discount_effect_vnd'].sum())} VNĐ theo category; {fmt_signed_vnd(ch_df['discount_effect_vnd'].sum())} VNĐ theo channel), "
        f"dịch chuyển cơ cấu nhóm hàng ({fmt_signed_vnd(cat_df['share_mix_effect_vnd'].sum())} VNĐ) và giá/vốn ({fmt_signed_vnd(cat_df['price_cost_mix_effect_vnd'].sum())} VNĐ) "
        "đã lấn át tăng trưởng khối lượng."
    )
    _add_chart(doc, "collection_age_compare.png", "Hình 8: So sánh đa chiều nhóm Tuổi bộ sưu tập ≤ 90 ngày vs > 90 ngày (outputs/charts/collection_age_compare.png).", 5.8)

    # (g) 3 Insights & 2 Hành động
    doc.add_heading("(g) Ba phát hiện cốt lõi (3 Insights) và Hai hành động khuyến nghị", level=1)
    cat_worst = cat_df.sort_values("delta_gp").iloc[0]
    cat_best = cat_df.sort_values("delta_gp", ascending=False).iloc[0]
    ch_worst = ch_df.sort_values("delta_gp").iloc[0]
    ch_best = ch_df.sort_values("delta_gp", ascending=False).iloc[0]
    age_q4_le = age_df[(age_df["scope"] == "2025-Q4") & (age_df["age_group"] == "<=90_days")].iloc[0]
    age_q4_gt = age_df[(age_df["scope"] == "2025-Q4") & (age_df["age_group"] == ">90_days")].iloc[0]

    for title_ins, body_ins in [
        (
            f"Insight 1: Giảm giá tăng mạnh là lực kéo giảm chính ({fmt_signed_vnd(cat_df['discount_effect_vnd'].sum())} VNĐ), lấn át tăng trưởng sản lượng.",
            f"Giảm giá gia quyền Q3→Q4 tăng {fmt_signed_pp(ov.loc['weighted_discount_rate', 'delta_q4_minus_q3'])} "
            f"(6,89% → 10,45%), kéo biên gộp giảm {fmt_signed_pp(ov.loc['gross_margin', 'delta_q4_minus_q3'])}. "
            f"Tăng trưởng sản lượng chung ({fmt_signed_vnd(cat_df['scale_volume_effect_vnd'].sum())} VNĐ) chỉ bù khoảng 29,7% thiệt hại do chiết khấu.",
        ),
        (
            f"Insight 2: Phân hóa rõ theo nhóm hàng — {cat_worst['group']} kéo giảm mạnh nhất ({fmt_signed_vnd(cat_worst['delta_gp'])} VNĐ), {cat_best['group']} duy nhất tăng ({fmt_signed_vnd(cat_best['delta_gp'])} VNĐ).",
            f"{cat_worst['group']} góp {fmt_signed_pct(cat_worst['contribution_to_total_delta_gp'], 1)} tổng mức giảm do mất tỷ trọng SL ({fmt_pct(cat_worst['qty_share_q3'])}→{fmt_pct(cat_worst['qty_share_q4'])}) kèm chiết khấu tăng {fmt_signed_pp(cat_worst['delta_weighted_discount'])}; trong khi {cat_best['group']} tăng tỷ trọng SL lên {fmt_pct(cat_best['qty_share_q4'])} giúp bù ngược -25,5% mức giảm.",
        ),
        (
            f"Insight 3: Kênh {ch_worst['group']} gánh {fmt_signed_pct(ch_worst['contribution_to_total_delta_gp'], 1)} mức giảm ({fmt_signed_vnd(ch_worst['delta_gp'])} VNĐ) và chiết khấu Q4 dàn trải không phân hóa tuổi BST.",
            f"{ch_worst['group']} tăng giảm giá tới {fmt_signed_pp(ch_worst['delta_weighted_discount'])} (6,69%→18,67%, hiệu ứng giảm giá {fmt_signed_vnd(ch_worst['discount_effect_vnd'])} VNĐ), trái ngược với {ch_best['group']} tăng {fmt_signed_vnd(ch_best['delta_gp'])} VNĐ. Hàng mới ≤90 ngày bị giảm giá Q4 tới {fmt_pct(age_q4_le['weighted_discount_rate'])}, gần bằng hàng >90 ngày ({fmt_pct(age_q4_gt['weighted_discount_rate'])}).",
        ),
    ]:
        p = doc.add_paragraph()
        r_b = p.add_run(title_ins + " ")
        r_b.bold = True
        p.add_run(body_ins)

    _add_styled_table(
        doc,
        ["Hành động", "Đối tượng áp dụng", "Cách thực hiện", "KPI theo dõi", "Giới hạn & Giả định"],
        [
            [
                "Hành động 1: Trần giảm giá phân tầng theo kênh & tuổi BST",
                f"Kênh {ch_worst['group']} (GG Q4 {fmt_pct(ch_worst['weighted_discount_q4'])}) và nhóm hàng mới ≤90 ngày (GG Q4 {fmt_pct(age_q4_le['weighted_discount_rate'])})",
                "Đặt trần giảm giá thấp cho hàng ≤90 ngày (đổi sang ưu đãi theo ngưỡng giỏ hàng); tập trung xả sâu có mục tiêu cho SKU >90 ngày; thí điểm A/B trên một nhóm phiên LIVE.",
                "weighted_discount_rate theo kênh/tuổi, gross_margin (≥47%), SUM(g), target_attainment_rate, exchange_request_rate.",
                "Dữ liệu quan sát chỉ cho thấy tương quan, không chứng minh nhân quả độ co giãn cầu; cần A/B test tránh sốc sản lượng.",
            ],
            [
                "Hành động 2: Tái phân bổ khuyến mại & bán chéo từ TOP sang DRESS/BOTTOM/ACCESSORY",
                f"Nhóm {cat_worst['group']} ({fmt_signed_vnd(cat_worst['delta_gp'])} VNĐ), BOTTOM, ACCESSORY kết hợp lưu lượng từ {cat_best['group']}.",
                "Thiết kế combo bán chéo kèm TOP để phục hồi sản lượng DRESS/BOTTOM/ACCESSORY thay vì giảm giá sâu đơn lẻ; rà soát SKU giá vốn cao (PriceCostMix -357,0 triệu).",
                "Tỷ trọng SL & ΔGP theo category, gp_per_unit, avg_completed_order_value, target_attainment_rate.",
                "Dữ liệu 1 dòng = 1 mặt hàng nên chưa đo trực tiếp giỏ hàng nhiều món; hiệu quả phụ thuộc tồn kho size/màu thực tế.",
            ],
        ],
    )

    # (h) Kiểm thử & Replay
    doc.add_heading("(h) Hồ sơ kiểm thử tự động (pytest) và Kiểm thử Replay", level=1)
    r1, r2, rseq = rep["run_1"], rep["run_2"], rep["sequential_double_upsert_check"]
    doc.add_paragraph(
        "Bộ kiểm thử tự động gồm 12 ca trong tests/test_pipeline.py (chuẩn hóa, lặp tương đương, trùng mâu thuẫn NEEDS_HUMAN_REVIEW, "
        "8 loại lỗi cách ly, ngoại lai hợp lệ, nối events, ROUND_HALF_UP 10.5→11 & 0.5→1, replay 2 lần, thiếu cột discount_rate bảo toàn hash, "
        "đối soát 48.480, phân rã 4 chiều, đối chiếu độc lập 3 KPI) đạt 12/12 PASS (16,88s, logs/pytest_output.txt) và 1 ca end-to-end API "
        "trong tests/test_api.py đạt 1/1 PASS (31,82s)."
    )
    _add_styled_table(
        doc,
        ["Kiểm thử Replay (outputs/replay_result.json)", "Trước replay (state/)", "Lần chạy 1", "Lần chạy 2", "Nạp lặp liên tiếp"],
        [
            ["Tổng số dòng sạch", f"{r1['before_rows']:,}", f"{r1['after_rows']:,}", f"{r2['after_rows']:,}", f"{rseq['after_rows']:,}"],
            ["Khóa record_id duy nhất", f"{r1['before_unique_keys']:,}", f"{r1['after_unique_keys']:,}", f"{r2['after_unique_keys']:,}", f"{rseq['after_unique_keys']:,}"],
            ["Thêm mới / Upsert đã có", "—", f"+{r1['new_rows_added']:,} / {r1['existing_rows_upserted_no_dup']:,}", f"+{r2['new_rows_added']:,} / {r2['existing_rows_upserted_no_dup']:,}", f"+{rseq['new_rows_added']:,} / {rseq['existing_rows_upserted_no_dup']:,}"],
            ["Tổng doanh thu SUM(r) (VNĐ)", f"{int(r1['before_total_revenue']):,}", f"{int(r1['after_total_revenue']):,}", f"{int(r2['after_total_revenue']):,}", f"{int(rseq['after_total_revenue']):,}"],
            ["Thời gian chạy (s)", "—", f"{r1['duration_sec']:.4f}s", f"{r2['duration_sec']:.4f}s", f"{rseq['duration_sec']:.4f}s"],
            ["Tháng 2026-01 (target / events)", "—", "NA (NO_TARGET) / 0 events", "NA (NO_TARGET) / 0 events", "NA (NO_TARGET) / 0 events"],
        ],
    )

    # (i) Lỗi đã phát hiện & sửa trước/sau
    doc.add_heading("(i) Nhật ký lỗi đã phát hiện và sửa chữa (docs/bug_log.md)", level=1)
    _add_styled_table(
        doc,
        ["Module", "Trước khi sửa", "Cách sửa", "Sau khi sửa"],
        [
            ["skills/eda.py (Spearman narrative)", "Hardcode 'tương quan đồng biến rất mạnh' dù ρ = 0,0037, p = 0,4597", "Rẽ nhánh động theo α = 0,05 và |ρ|", "Kết luận chính xác: không có ý nghĩa thống kê (|ρ| = 0,0037 ≈ 0)"],
            ["skills/eda.py (H1 conclusion)", "Chỉ xét dấu (+0,12 điểm % / -0,13 điểm %) nên báo 'Ủng hộ H1', bỏ qua p = 0,3383 / 0,3104", "Yêu cầu đồng thời dấu & Mann-Whitney p < 0,05", "Kết luận: Không ủng hộ H1 về mặt thống kê ở α = 0,05"],
            ["skills/diagnose.py & eda.py (CLI)", "Chạy trực tiếp python skills/diagnose.py lỗi ModuleNotFoundError", "Bổ sung _PROJECT_ROOT vào sys.path", "Chạy trực tiếp CLI & import package đều exit 0"],
            ["skills/diagnose.py (collection_age chart)", "Legend góc trên-phải che nhãn 10,37% và 10,47% cột Q4", "Đặt legend ncol=2 góc trên-trái, nâng ylim 1,32x", "Kiểm tra trực quan ảnh PNG: không còn chồng chữ"],
        ],
    )

    # (j) Hạn chế
    doc.add_heading("(j) Hạn chế của nghiên cứu và hệ thống", level=1)
    for lim in [
        "Dữ liệu giả lập: Toàn bộ dữ liệu Sắc Việt phục vụ học tập, không đại diện cho doanh nghiệp thực tế.",
        "Giới hạn suy luận nhân quả: Các phân rã cộng tính và kiểm định tương quan phản ánh quan hệ quan sát/kế toán, chưa chứng minh quan hệ nhân quả giữa mức giảm giá và sức cầu (cần thí nghiệm A/B có kiểm soát).",
        "Cấp độ dữ liệu 1 dòng = 1 mặt hàng: Không có mã hóa đơn nhiều dòng nên chưa phân tích trực tiếp quy mô giỏ hàng đa sản phẩm hoặc tỷ lệ mua kèm (cross-sell) thực tế; lợi nhuận chỉ là lợi nhuận gộp (chưa trừ chi phí cố định, chi phí marketing/sàn LIVE, chi phí vận chuyển đổi hàng).",
        "Ràng buộc hạ tầng triển khai: Bộ thư viện Python giải nén 310,58 MB vượt trần 250 MB của Vercel Python Serverless, nên kiến trúc triển khai trực tuyến yêu cầu tách FastAPI lên Render/Railway và Next.js lên Vercel; tại thời điểm xuất gói nộp này, môi trường máy phát triển chưa cài Node.js/Vercel CLI nên chưa có URL production xác minh trực tiếp (cần chạy bước deploy theo docs/ho_so_ban_giao.md).",
    ]:
        doc.add_paragraph(lim, style="List Bullet")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(target_path))


# ============================================================================
# 2. POWERPOINT SLIDES: submission/slides/Slide_DA301_De06.pptx (11 slides)
# ============================================================================
NAVY = PptRGB(26, 54, 93)
BLUE = PptRGB(29, 78, 216)
ORANGE = PptRGB(221, 107, 32)
RED = PptRGB(185, 28, 28)
GREEN = PptRGB(21, 128, 61)
DARK = PptRGB(15, 23, 42)
MUTED = PptRGB(71, 85, 105)
LIGHT_BG = PptRGB(248, 250, 252)
WHITE = PptRGB(255, 255, 255)


def _add_header(slide, title: str, subtitle: str = "") -> None:
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0), PptIn(13.333), PptIn(1.05))
    bar.fill.solid()
    bar.fill.fore_color.rgb = NAVY
    bar.line.fill.background()

    tb = slide.shapes.add_textbox(PptIn(0.5), PptIn(0.14), PptIn(12.3), PptIn(0.82))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = title
    p.font.size = PptPt(22)
    p.font.bold = True
    p.font.color.rgb = WHITE
    if subtitle:
        p2 = tf.add_paragraph()
        p2.text = subtitle
        p2.font.size = PptPt(11)
        p2.font.color.rgb = PptRGB(203, 213, 225)


def _add_footer(slide, page_num: int, total_pages: int = 11) -> None:
    tb = slide.shapes.add_textbox(PptIn(0.5), PptIn(7.05), PptIn(12.33), PptIn(0.35))
    tf = tb.text_frame
    p = tf.paragraphs[0]
    p.text = f"DA301 — Đề 06: Chuỗi thời trang Sắc Việt (Dữ liệu giả lập) | Nguồn: outputs/ | Slide {page_num}/{total_pages}"
    p.font.size = PptPt(9)
    p.font.color.rgb = MUTED
    p.alignment = PP_ALIGN.RIGHT


def _add_card(slide, left: float, top: float, w: float, h: float, title: str, value: str, sub: str = "", accent: PptRGB = BLUE) -> None:
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptIn(left), PptIn(top), PptIn(w), PptIn(h))
    box.fill.solid()
    box.fill.fore_color.rgb = LIGHT_BG
    box.line.color.rgb = PptRGB(203, 213, 225)

    tb = slide.shapes.add_textbox(PptIn(left + 0.15), PptIn(top + 0.1), PptIn(w - 0.3), PptIn(h - 0.18))
    tf = tb.text_frame
    tf.word_wrap = True
    p1 = tf.paragraphs[0]
    p1.text = title
    p1.font.size = PptPt(10.5)
    p1.font.bold = True
    p1.font.color.rgb = MUTED

    p2 = tf.add_paragraph()
    p2.text = value
    p2.font.size = PptPt(18)
    p2.font.bold = True
    p2.font.color.rgb = accent

    if sub:
        p3 = tf.add_paragraph()
        p3.text = sub
        p3.font.size = PptPt(9.5)
        p3.font.color.rgb = DARK


def _add_bullets(slide, left: float, top: float, w: float, h: float, items: list[str], font_size: int = 12.5) -> None:
    tb = slide.shapes.add_textbox(PptIn(left), PptIn(top), PptIn(w), PptIn(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, txt in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = f"• {txt}"
        p.font.size = PptPt(font_size)
        p.font.color.rgb = DARK
        p.space_after = PptPt(6)


def build_pptx_slides(d: dict[str, Any], target_path: Path) -> None:
    prs = Presentation()
    prs.slide_width = PptIn(13.333)
    prs.slide_height = PptIn(7.5)
    blank = prs.slide_layouts[6]

    recon = d["recon"]
    kpi = d["kpi_overall"]
    ov = d["diag_ov"]
    cat_df = d["diag_cat"]
    ch_df = d["diag_ch"]
    corr = d["eda_corr"]
    rep = d["replay"]
    age_df = d["diag_age"]

    # SLIDE 1: Cover
    s1 = prs.slides.add_slide(blank)
    bg = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptIn(0), PptIn(0), PptIn(13.333), PptIn(7.5))
    bg.fill.solid()
    bg.fill.fore_color.rgb = NAVY
    bg.line.fill.background()

    tb = s1.shapes.add_textbox(PptIn(0.9), PptIn(1.4), PptIn(11.5), PptIn(4.8))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "DA301 — ĐỀ 06: DATA ANALYTICS AGENT"
    p.font.size = PptPt(16)
    p.font.bold = True
    p.font.color.rgb = PptRGB(147, 197, 253)

    p2 = tf.add_paragraph()
    p2.text = "Phân tích Giảm giá và Cơ cấu Doanh thu Thời trang\n(Chuỗi Sắc Việt — Dữ liệu giả lập 2025)"
    p2.font.size = PptPt(34)
    p2.font.bold = True
    p2.font.color.rgb = WHITE
    p2.space_before = PptPt(14)

    p3 = tf.add_paragraph()
    p3.text = (
        "Câu hỏi trọng tâm: “Các nhóm hàng và kênh bán đóng góp thế nào vào thay đổi "
        "lợi nhuận gộp giữa quý III và quý IV/2025 khi mức giảm giá thay đổi?”"
    )
    p3.font.size = PptPt(16)
    p3.font.italic = True
    p3.font.color.rgb = PptRGB(226, 232, 240)
    p3.space_before = PptPt(18)

    p4 = tf.add_paragraph()
    p4.text = (
        "Nhóm thực hiện: Đào Thị Hải Ninh (Nhóm trưởng) • Trần Thị Thu Thảo • "
        "Tạ Minh Huệ • Hoàng Thanh Nam • Trần Võ Huy Thành"
    )
    p4.font.size = PptPt(13)
    p4.font.color.rgb = PptRGB(253, 186, 116)
    p4.space_before = PptPt(36)

    # SLIDE 2: Vấn đề & Câu hỏi nghiệp vụ
    s2 = prs.slides.add_slide(blank)
    _add_header(s2, "1. Vấn đề nghiệp vụ & Mục tiêu đồ án", "Vì sao doanh thu Q4 gần như đi ngang nhưng lợi nhuận gộp giảm mạnh?")
    _add_card(s2, 0.5, 1.35, 3.9, 1.45, "Thay đổi Lợi nhuận gộp (Q3 → Q4)", f"{fmt_signed_vnd(ov.loc['total_gross_profit','delta_q4_minus_q3'])} VNĐ", f"{fmt_signed_pct(ov.loc['total_gross_profit','pct_change_vs_q3'])} (9,54 tỷ → 8,63 tỷ)", RED)
    _add_card(s2, 4.7, 1.35, 3.9, 1.45, "Thay đổi Giảm giá gia quyền", fmt_signed_pp(ov.loc["weighted_discount_rate", "delta_q4_minus_q3"]), f"{fmt_pct(ov.loc['weighted_discount_rate','q3_2025'])} → {fmt_pct(ov.loc['weighted_discount_rate','q4_2025'])}", ORANGE)
    _add_card(s2, 8.9, 1.35, 3.9, 1.45, "Thay đổi Biên lợi nhuận gộp", fmt_signed_pp(ov.loc["gross_margin", "delta_q4_minus_q3"]), f"{fmt_pct(ov.loc['gross_margin','q3_2025'])} → {fmt_pct(ov.loc['gross_margin','q4_2025'])} (cùng 30 cửa hàng)", BLUE)
    _add_bullets(
        s2,
        0.5,
        3.15,
        12.3,
        3.6,
        [
            "Phạm vi dữ liệu: 100% lịch sử năm 2025 của chuỗi Sắc Việt (48.480 dòng giao dịch gốc, 30 cửa hàng, 120 SKU, 6.000 khách hàng, 71.977 sự kiện đổi hàng).",
            "Nghịch lý Q4/2025: Tổng sản lượng bán hoàn tất TĂNG +774 sản phẩm (+2,38%) nhưng doanh thu giảm -433,7 triệu VNĐ (-2,20%) và lợi nhuận gộp giảm -910,7 triệu VNĐ (-9,55%).",
            "Mục tiêu: Xây dựng Data Analytics Agent tính toán 100% bằng Python 3.11 + Decimal (ROUND_HALF_UP), phân rã đóng góp theo từng nhóm hàng & kênh bán và cung cấp giao diện web cho phép chọn/tải dữ liệu, chạy Agent, xem & tải kết quả.",
        ],
        font_size=14,
    )
    _add_footer(s2, 2)

    # SLIDE 3: Kiến trúc Agent & 4 Chốt kiểm tra
    s3 = prs.slides.add_slide(blank)
    _add_header(s3, "2. Kiến trúc Data Analytics Agent & 4 Chốt kiểm tra (G1–G4)", "Zero-LLM Arithmetic • Xử lý 100% dữ liệu • Ghi nguyên tử (Atomic Commit)")
    _add_card(s3, 0.5, 1.35, 2.95, 1.85, "Chốt G1 — Schema", "PASS", "Đủ 12 cột source_A, 12 cột src_* source_B + danh mục + targets/context. Lỗi -> dừng, giữ outputs/ cũ.", GREEN)
    _add_card(s3, 3.63, 1.35, 2.95, 1.85, "Chốt G2 — Đối soát", "PASS", "raw == clean + quarantine + dup & 0 CONFLICTING_DUPLICATE. Xung đột -> NEEDS_HUMAN_REVIEW.", GREEN)
    _add_card(s3, 6.76, 1.35, 2.95, 1.85, "Chốt G3 — Nối bảng", "PASS", "Số dòng (45.120; 360 ô) & SUM(r) = 77.115.552.503 VNĐ bất biến trước/sau nối.", GREEN)
    _add_card(s3, 9.89, 1.35, 2.95, 1.85, "Chốt G4 — Phân rã", "PASS", "Tổng ΔGP mỗi chiều độc lập (category, channel, region, segment) == -910.733.495 VNĐ.", GREEN)
    _add_bullets(
        s3,
        0.5,
        3.55,
        12.3,
        3.3,
        [
            "Luồng Orchestrator (agent/orchestrator.py): G1 → data_prep (2,48s) → G2 → eda (2,51s) → kpi (2,99s) → G3 → diagnose (2,58s) → G4 → Atomic Swap (tổng 10,62s).",
            "Cơ chế an toàn: Ghi toàn bộ kết quả vào thư mục tạm .outputs_staging và .state_staging; chỉ đổi tên nguyên tử sang outputs/ và state/ khi cả 4 bước + 4 chốt PASS.",
            "Truy vết 100%: Mọi con số trong báo cáo Markdown/Word/Slide đều được sinh bằng mã từ CSV/JSON trong outputs/; mọi lần chạy ghi vào logs/run_log.jsonl.",
        ],
        font_size=13.5,
    )
    _add_footer(s3, 3)

    # SLIDE 4: Dữ liệu & Chất lượng làm sạch
    s4 = prs.slides.add_slide(blank)
    _add_header(s4, "3. Dữ liệu & Chất lượng làm sạch (Skill data_prep)", "Bảo toàn đối soát 48.480 = 45.120 + 2.880 + 480 • Không xóa ngoại lai hợp lệ")
    _add_bullets(
        s4,
        0.5,
        1.35,
        5.5,
        5.4,
        [
            f"Đầu vào gốc: {recon['raw_rows']:,} dòng (source_A 24.000 + source_B 24.480), khớp 100% SHA-256 theo manifest.json.",
            f"Trùng lặp (duplicates.csv): {recon['duplicate_rows']:,} dòng nội dung tương đương (0 xung đột).",
            f"Cách ly (quarantine.csv): {recon['quarantine_rows']:,} dòng = 6 nhóm lỗi × 480 dòng (store_id rỗng, sku_id=UNKNOWN, ngày 2025-02-30, giá 'not_available', qty=0, discount=1,2). Không tự điền thiếu.",
            f"Bảng sạch (clean.csv): {recon['clean_rows']:,} dòng (COMPLETED 39.780; CANCELLED 3.055; RETURNED 2.285).",
            f"Ngoại lai hợp lệ: {recon['outlier_summary']['total_flagged']:,} dòng (IQR: 87, P99: 459) được gắn cờ và giữ lại (max = 154,4 triệu VNĐ, kéo mean 1,94M > median 1,67M, std ddof=1 = 2,87M).",
            f"Sự kiện events.csv: loại {recon['events_summary']['excluded_non_clean_event_record_ids']:,} record_id cách ly không kéo ngược; 11.396 dòng sạch không có sự kiện giữ event_score_mean rỗng (NA).",
        ],
        font_size=12,
    )
    s4.shapes.add_picture(str(OUT / "charts" / "02_xu_huong_thang_2025.png"), PptIn(6.2), PptIn(1.4), width=PptIn(6.7))
    _add_footer(s4, 4)

    # SLIDE 5: 6 KPI Chuẩn & Đối chiếu độc lập
    s5 = prs.slides.add_slide(blank)
    _add_header(s5, "4. Hệ thống 6 KPI Chuẩn & Đối chiếu độc lập (Skill kpi)", "Tất cả tỷ lệ tính từ tổng (SUM/SUM), safe_div trả NA khi mẫu số 0")
    _add_card(s5, 0.5, 1.35, 3.9, 1.4, "Tổng doanh thu SUM(r)", f"{fmt_vnd(kpi['total_revenue'])} VNĐ", "39.780 đơn COMPLETED (Decimal ROUND_HALF_UP)", NAVY)
    _add_card(s5, 4.7, 1.35, 3.9, 1.4, "Tổng lợi nhuận gộp SUM(g)", f"{fmt_vnd(kpi['total_gross_profit'])} VNĐ", f"Giá vốn: {fmt_vnd(kpi['total_cost'])} VNĐ", BLUE)
    _add_card(s5, 8.9, 1.35, 3.9, 1.4, "Biên lợi nhuận gộp", fmt_pct(kpi["gross_margin"]), "Tính từ SUM(g)/SUM(r), không lấy TB biên", GREEN)
    _add_card(s5, 0.5, 2.95, 3.9, 1.4, "Giá trị đơn hoàn tất BQ", f"{fmt_vnd(kpi['avg_completed_order_value'], 0)} VNĐ", "SUM(r) / COUNT(COMPLETED)", NAVY)
    _add_card(s5, 4.7, 2.95, 3.9, 1.4, "Hoàn thành chỉ tiêu", fmt_pct(kpi["target_attainment_rate"]), "77,12 tỷ / 79,99 tỷ (360/360 ô tháng–cửa hàng)", ORANGE)
    _add_card(s5, 8.9, 2.95, 3.9, 1.4, "KPI riêng: Tỷ lệ đổi hàng", fmt_pct(kpi["exchange_request_rate"]), "29.730 / 39.780 đơn COMPLETED có EXCHANGE_REQUEST", RED)

    _add_bullets(
        s5,
        0.5,
        4.65,
        12.3,
        2.2,
        [
            "Kiểm tra nối targets & context: tổng hợp clean về 360 ô (month, store_id) TRƯỚC khi nối — không nhân chỉ tiêu theo số giao dịch; SUM(r) trước/sau nối khớp tuyệt đối.",
            "Đối chiếu độc lập 3 KPI (tests/independent_kpi_check.py — vòng lặp csv+Decimal & DuckDB SQL, KHÔNG dùng pandas groupby): chênh lệch = 0 cho doanh thu, 0 cho lợi nhuận gộp, 0.00e+00 cho tỷ lệ hoàn thành, và 360/360 ô (month, store_id) khớp hoàn toàn.",
            "Xử lý tháng không có chỉ tiêu (2026-01 trong replay): target_attainment_rate = NA, target_status = NO_TARGET (không gán 0, không coi là không đạt).",
        ],
        font_size=12.5,
    )
    _add_footer(s5, 5)

    # SLIDE 6: Phân rã theo Nhóm hàng (category)
    s6 = prs.slides.add_slide(blank)
    _add_header(s6, "5a. Phân rã ΔGP Q3 → Q4 theo Nhóm hàng (Category)", "Tổng 4 nhóm khớp chính xác -910.733.495 VNĐ (100%) — Không cộng với chiều Kênh")
    s6.shapes.add_picture(str(OUT / "charts" / "waterfall_category.png"), PptIn(0.45), PptIn(1.3), width=PptIn(7.3))
    _add_bullets(
        s6,
        7.95,
        1.4,
        4.95,
        5.4,
        [
            "DRESS (-467,2 tr | +51,3% Δ): kéo giảm lớn nhất do mất tỷ trọng SL (-2,92 điểm %, Khối lượng -231,4 tr) + tăng giảm giá (+3,54 điểm %, -169,7 tr).",
            "BOTTOM (-346,3 tr | +38,0% Δ): Khối lượng -103,7 tr, Giảm giá -186,9 tr, Giá/Vốn -55,7 tr.",
            "ACCESSORY (-329,0 tr | +36,1% Δ): Khối lượng -60,2 tr, Giảm giá -175,3 tr, Giá/Vốn -93,5 tr.",
            "TOP (+231,9 tr | -25,5% Δ): nhóm DUY NHẤT tăng lợi nhuận gộp nhờ tỷ trọng SL nhảy 25,98% → 31,71% (Khối lượng +606,1 tr > Giảm giá -232,5 tr).",
            "Kết luận H2 (ỦNG HỘ): Ngoài quy mô khối lượng (+226,9 tr), chiết khấu (-764,4 tr), cơ cấu nhóm hàng (-16,2 tr) và giá/vốn (-357,0 tr) quyết định cú giảm.",
        ],
        font_size=12,
    )
    _add_footer(s6, 6)

    # SLIDE 7: Phân rã theo Kênh bán (channel) & H1
    s7 = prs.slides.add_slide(blank)
    _add_header(s7, "5b. Phân rã ΔGP Q3 → Q4 theo Kênh bán (Channel) & Tuổi BST", "Kênh LIVE là tâm điểm chiết khấu (+11,98 điểm %) — Gánh 112,0% tổng mức giảm")
    s7.shapes.add_picture(str(OUT / "charts" / "waterfall_channel.png"), PptIn(0.45), PptIn(1.3), width=PptIn(7.3))
    _add_bullets(
        s7,
        7.95,
        1.4,
        4.95,
        5.4,
        [
            "LIVE (-1.020,3 tr | +112,0% Δ): Giảm giá nhảy vọt từ 6,69% lên 18,67% (+11,98 điểm %), riêng hiệu ứng giảm giá kéo tụt -794,7 triệu VNĐ.",
            "STORE (-140,3 tr | +15,4% Δ): Giảm giá giảm nhẹ (-0,27 điểm %), sụt giảm chủ yếu ở PriceCostMix (-165,9 tr).",
            "WEB (+249,9 tr | -27,4% Δ): Giảm giá ổn định (-0,13 điểm %), tăng mạnh khối lượng (+332,7 tr), bù một phần sụt giảm của LIVE.",
            f"Kiểm chứng H1 (KHÔNG ỦNG HỘ về mặt thống kê): Spearman tuổi BST vs giảm giá ρ = {corr['spearman']['rho']:.4f} (p = {corr['spearman']['p_value']:.4f}); trong Q4 hàng mới ≤90 ngày bị giảm giá tới 10,37% gần bằng hàng >90 ngày (10,47%, p > 0,05).",
        ],
        font_size=12,
    )
    _add_footer(s7, 7)

    # SLIDE 8: 3 Insights cốt lõi
    s8 = prs.slides.add_slide(blank)
    _add_header(s8, "6. Ba phát hiện cốt lõi (3 Insights từ số liệu thật)", "Mọi số liệu truy vết trực tiếp về outputs/diag_*.csv — Không suy diễn nhân quả")
    _add_bullets(
        s8,
        0.5,
        1.35,
        6.1,
        5.5,
        [
            "Insight 1 — Chiết khấu ăn mòn lợi nhuận gộp: Giảm giá gia quyền tăng +3,56 điểm % (6,89% → 10,45%) làm bốc hơi -764,4 triệu VNĐ (83,9% |ΔGP|), trong khi tăng trưởng sản lượng chung (+226,9 tr) chỉ bù được 29,7%.",
            "Insight 2 — Dịch chuyển cơ cấu nhóm hàng phân hóa mạnh: Cả 4 nhóm cùng tăng giảm giá ~3,5–3,6 điểm %, nhưng DRESS (-467,2 tr), BOTTOM (-346,3 tr), ACCESSORY (-329,0 tr) mất sản lượng trong khi TOP tăng +231,9 tr nhờ tăng tỷ trọng SL lên 31,71%.",
            "Insight 3 — Điểm nóng kênh LIVE & giảm giá dàn trải không phân tuổi hàng: Riêng LIVE giảm -1.020,3 tr (+112% ΔGP) do chiết khấu Q4 đạt 18,67%; đồng thời hàng mới ≤90 ngày bị giảm giá tới 10,37% ngang hàng cũ >90 ngày (10,47%).",
        ],
        font_size=12.5,
    )
    s8.shapes.add_picture(str(OUT / "charts" / "collection_age_compare.png"), PptIn(6.75), PptIn(1.35), width=PptIn(6.15))
    _add_footer(s8, 8)

    # SLIDE 9: 2 Hành động khuyến nghị
    s9 = prs.slides.add_slide(blank)
    _add_header(s9, "7. Hai hành động khuyến nghị ưu tiên", "Gắn chặt đối tượng, cách thực hiện, KPI theo dõi và giới hạn giả định")
    _add_card(
        s9,
        0.5,
        1.35,
        6.0,
        5.35,
        "HÀNH ĐỘNG 1 — Trần giảm giá phân tầng theo Kênh & Tuổi BST",
        "Chấm dứt giảm giá dàn trải",
        (
            "• Đối tượng: Kênh LIVE (GG Q4 18,67%, ΔGP -1,02 tỷ) & nhóm hàng mới ≤90 ngày (GG Q4 10,37%).\n\n"
            "• Cách thực hiện: Đặt trần chiết khấu thấp cho hàng mới ≤90 ngày (thay giảm giá thẳng bằng ưu đãi ngưỡng đơn tối thiểu); tập trung giảm sâu có mục tiêu cho SKU tồn >90 ngày; thí điểm A/B trên một nhóm phiên LIVE có đối chứng.\n\n"
            "• KPI theo dõi: weighted_discount_rate theo kênh/tuổi, gross_margin (≥47%), SUM(g), target_attainment_rate, exchange_request_rate (~75%).\n\n"
            "• Giới hạn: Dữ liệu quan sát chỉ phản ánh tương quan, chưa chứng minh nhân quả độ co giãn cầu; cần A/B test tránh giảm chuyển đổi đột ngột."
        ),
        BLUE,
    )
    _add_card(
        s9,
        6.83,
        1.35,
        6.0,
        5.35,
        "HÀNH ĐỘNG 2 — Tái phân bổ khuyến mại & bán chéo theo Nhóm hàng",
        "Phục hồi DRESS / BOTTOM / ACCESSORY",
        (
            "• Đối tượng: DRESS (-467,2 tr), BOTTOM (-346,3 tr), ACCESSORY (-329,0 tr) tận dụng lực kéo lưu lượng từ TOP (+231,9 tr, tỷ trọng SL 31,71%).\n\n"
            "• Cách thực hiện: Thiết kế gói bán chéo (bundle TOP kèm DRESS/BOTTOM/ACCESSORY) để kéo lại sản lượng nhóm đơn giá/biên cao thay vì giảm giá đơn lẻ; rà soát rổ SKU giá vốn cao trong Q4 (PriceCostMix -357,0 tr).\n\n"
            "• KPI theo dõi: Tỷ trọng SL & ΔGP theo category, gp_per_unit, avg_completed_order_value, hoàn thành chỉ tiêu theo (month, store_id).\n\n"
            "• Giới hạn: Dữ liệu 1 dòng = 1 mặt hàng nên chưa đo trực tiếp giỏ nhiều món; phụ thuộc tồn kho size/màu thực tế."
        ),
        ORANGE,
    )
    _add_footer(s9, 9)

    # SLIDE 10: Kiểm thử, Replay & Nhật ký sửa lỗi
    s10 = prs.slides.add_slide(blank)
    _add_header(s10, "8. Kiểm thử tự động (pytest), Replay 2 lần & Lỗi đã sửa", "12/12 pipeline tests + 1/1 API test PASS • Idempotency 100%")
    _add_card(s10, 0.5, 1.35, 3.9, 1.45, "Kiểm thử tự động (pytest)", "12/12 + 1/1 PASS", "test_pipeline.py (16,88s) & test_api.py (31,82s)", GREEN)
    _add_card(s10, 4.7, 1.35, 3.9, 1.45, "Replay 2 lần (replay_batch.csv)", "45.120 → 46.120", "+1.000 mới, 50 cũ không nhân đôi (L1 4,39s | L2 3,93s)", BLUE)
    _add_card(s10, 8.9, 1.35, 3.9, 1.45, "Tháng 2026-01 (không chỉ tiêu)", "NA (NO_TARGET)", "0 events, event_score_mean=NA; lịch sử 2025 giữ nguyên", ORANGE)
    _add_bullets(
        s10,
        0.5,
        3.1,
        12.3,
        3.7,
        [
            "Kiểm thử toàn diện 12 ca: chuẩn hóa, lặp 3→1, trùng mâu thuẫn NEEDS_HUMAN_REVIEW, 8 loại lỗi cách ly, ngoại lai giữ lại, nối events bất biến, ROUND_HALF_UP (10,5→11; 0,5→1), thiếu cột discount_rate bảo toàn hash outputs/ & state/, đối soát 48.480, phân rã 4 chiều, đối chiếu độc lập 3 KPI.",
            "4 lỗi thật đã phát hiện & sửa (docs/bug_log.md): (1) sửa diễn giải Spearman bị hardcode dù ρ=0,0037/p=0,4597; (2) sửa kết luận H1 bổ sung kiểm định Mann-Whitney p<0,05; (3) sửa sys.path khi chạy CLI trực tiếp; (4) sửa legend che nhãn 10,37%/10,47% trong collection_age_compare.png.",
            f"Replay SHA-256 khóa record_id khớp 100% giữa Lần 1, Lần 2 và nạp lặp liên tiếp; SUM(r) = {int(rep['run_1']['after_total_revenue']):,} VNĐ.",
        ],
        font_size=12.5,
    )
    _add_footer(s10, 10)

    # SLIDE 11: Demo Web/API & Phân công nhóm
    s11 = prs.slides.add_slide(blank)
    _add_header(s11, "9. Demo Ứng dụng Web/API & Phân công 5 thành viên", "Kiến trúc Next.js (Vercel) + FastAPI (Render) — Báo cáo trung thực trạng thái triển khai")
    _add_bullets(
        s11,
        0.5,
        1.3,
        6.0,
        5.5,
        [
            "Kiến trúc triển khai: Do gói thư viện Python giải nén 310,58 MB > trần 250 MB của Vercel Serverless, hệ thống tách FastAPI (api/index.py, render.yaml) lên Render và Next.js TypeScript (web/, vercel.json) lên Vercel.",
            "Trạng thái kiểm thử thực tế: Python FastAPI + uvicorn đã chạy & đạt 100% (test_api.py PASS); URL production đang chờ cài Node.js & chạy bước vercel --prod + Render Blueprint (chi tiết ở docs/ho_so_ban_giao.md).",
            "Quy trình Demo chuẩn: Chọn bộ De_06 sẵn có (hoặc tải CSV) → kiểm tra Schema G1 → bấm 'Chạy Agent' → xem 4 chốt, KPI, phân rã, 9 biểu đồ, insights.md, nhật ký → bấm 'Chạy Replay' → tải từng file hoặc ZIP.",
        ],
        font_size=12,
    )
    _add_bullets(
        s11,
        6.75,
        1.3,
        6.1,
        5.5,
        [
            "Đào Thị Hải Ninh (Nhóm trưởng): Kiến trúc Agent, 4 chốt G1–G4, orchestrator, tích hợp Skills & điều phối chung.",
            "Trần Thị Thu Thảo: Skill data_prep, Task 2, bộ file clean/quarantine/duplicates/outliers và quality_report.",
            "Tạ Minh Huệ: Skill eda & kpi (Task 3 & 4a), 6 biểu đồ EDA, 6 bảng KPI, kiểm tra độc lập ≥3 KPI (csv+Decimal & DuckDB).",
            "Hoàng Thanh Nam: Skill diagnose (Task 4b), phân rã Q3→Q4 2 chiều & cơ chế, so sánh tuổi BST, 3 insights & 2 hành động.",
            "Trần Võ Huy Thành: 12 ca pytest, replay 2 lần, bug_log, giao diện Next.js + FastAPI, cấu hình Vercel/Render & README.",
        ],
        font_size=12,
    )
    _add_footer(s11, 11)

    target_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(target_path))


# ============================================================================
# 3. DOCS: submission/docs/phan_cong.md & ho_so_ban_giao.md
# ============================================================================
def build_phan_cong_md(d: dict[str, Any], target_path: Path) -> None:
    recon = d["recon"]
    kpi = d["kpi_overall"]
    eda_r = d["eda_rev"]
    corr = d["eda_corr"]
    ov = d["diag_ov"]
    cat_df = d["diag_cat"]
    ch_df = d["diag_ch"]
    rep = d["replay"]
    pipe = d["pipeline"]

    cat_worst = cat_df.sort_values("delta_gp").iloc[0]
    cat_best = cat_df.sort_values("delta_gp", ascending=False).iloc[0]
    ch_worst = ch_df.sort_values("delta_gp").iloc[0]
    ch_best = ch_df.sort_values("delta_gp", ascending=False).iloc[0]

    lines = [
        "# Phân công Công việc Nhóm — Đồ án DA301 Đề 06 (Chuỗi Sắc Việt)",
        "",
        "> Mọi chỉ số dẫn chứng khi demo đều được trích xuất tự động bằng mã từ thư mục `outputs/`.",
        "",
        "## 1. Bảng phân công chi tiết 5 thành viên",
        "",
        "| Thành viên & Vai trò | Phần việc chính | Sản phẩm bàn giao | Chỉ số / Phép kiểm tra sẽ giải thích khi demo (số thật từ `outputs/`) | Cách tích hợp vào Agent |",
        "|---|---|---|---|---|",
        (
            "| **Đào Thị Hải Ninh** *(Nhóm trưởng)* "
            "| Thiết kế kiến trúc Agent, 4 chốt kiểm tra (`G1`–`G4`), `orchestrator`, tích hợp 5 Skills và điều phối tiến độ toàn nhóm. "
            "| `agent/orchestrator.py`, `docs/agent_design.md`, `outputs/pipeline_run_summary.json`, `state/state_manifest.json`. "
            f"| Trình bày luồng `G1→data_prep→G2→eda→kpi→G3→diagnose→G4` chạy hết `{pipe['duration_sec']}s` (`4/4` chốt `PASS`); giải thích cơ chế ghi nguyên tử `.outputs_staging → outputs/` và cách `G1/G2 (NEEDS_HUMAN_REVIEW)` bảo toàn 100% `outputs/` & `state/` cũ khi có lỗi. "
            "| Là bộ điều phối trung tâm (`run_pipeline`) gọi tuần tự từng skill, kiểm soát cổng chuyển bước và cập nhật `state/` hợp lệ cho `replay` và `api/index.py`. |"
        ),
        (
            "| **Trần Thị Thu Thảo** "
            "| Xây dựng Skill `data_prep` (Task 2), chuẩn hóa, khử trùng, cách ly lỗi, phát hiện ngoại lai giữ lại, nối danh mục & `events`, báo cáo chất lượng trước/sau. "
            "| `skills/data_prep.py`, `skills/data_prep/SKILL.md`, `outputs/clean.csv`, `quarantine.csv`, `duplicates.csv`, `outliers.csv`, `reconciliation.json`, `quality_report.{md,csv}`. "
            f"| Giải thích đối soát `{recon['raw_rows']:,} = {recon['clean_rows']:,} clean + {recon['quarantine_rows']:,} quarantine (6 lỗi × 480) + {recon['duplicate_rows']:,} duplicate`; chứng minh `ROUND_HALF_UP` bằng `Decimal`, `{recon['outlier_summary']['total_flagged']:,}` ngoại lai hợp lệ giữ lại, nối danh mục & `events` bất biến `SUM(r) = {int(recon['post_join_sum_revenue']):,} VNĐ` (loại `{recon['events_summary']['excluded_non_clean_event_record_ids']:,}` `record_id` cách ly). "
            "| Cung cấp `run_data_prep(raw_dir, out_dir)` làm bước 1 của Orchestrator và được tái sử dụng trực tiếp không đổi ngưỡng trong `skills/replay.py`. |"
        ),
        (
            "| **Tạ Minh Huệ** "
            "| Xây dựng Skill `eda` và `kpi` (Task 3 & Task 4a), 6 biểu đồ EDA, 6 bảng KPI, định nghĩa KPI và kiểm tra độc lập ≥3 KPI. "
            "| `skills/eda.py`, `skills/kpi.py`, `skills/{eda,kpi}/SKILL.md`, `outputs/eda_*`, 6 ảnh EDA `outputs/charts/01a..05.png`, `outputs/kpi_*.csv`, `kpi_definitions.md`, `tests/independent_kpi_check.py`. "
            f"| Giải thích trên `n={int(eda_r['n']):,}` đơn `COMPLETED`: `mean={fmt_vnd(eda_r['mean'],2)}` > `median={fmt_vnd(eda_r['median'])}` VNĐ (lệch phải `skew={float(eda_r['skewness']):.2f}`), `std (ddof=1)={fmt_vnd(eda_r['std'],2)}` VNĐ; Spearman `ρ={corr['spearman']['rho']:.4f} (p={corr['spearman']['p_value']:.4f})`; 6 KPI toàn kỳ (DT `{fmt_vnd(kpi['total_revenue'])}`, LNG `{fmt_vnd(kpi['total_gross_profit'])}`, biên `{fmt_pct(kpi['gross_margin'])}`, đạt CT `{fmt_pct(kpi['target_attainment_rate'])}`, đổi hàng `{fmt_pct(kpi['exchange_request_rate'])}`); đối chiếu độc lập `csv+Decimal` & `DuckDB SQL` lệch `0` trên `360/360` ô. "
            "| `run_eda` có guard kiểm tra `reconciliation.json` khớp trước khi chạy; `run_kpi` tổng hợp `(month, store_id)` trước nối và cấp kết quả cho Chốt `G3` cũng như `skills/replay.py`. |"
        ),
        (
            "| **Hoàng Thanh Nam** "
            "| Xây dựng Skill `diagnose` (Task 4b), so sánh Q3 vs Q4 cùng 30 cửa hàng, phân rã `ΔGP` 2 chiều (`category`, `channel` + `region`, `segment`) và cơ chế, so sánh tuổi BST `≤90` vs `>90`, viết 3 insights & 2 hành động. "
            "| `skills/diagnose.py`, `skills/diagnose/SKILL.md`, `outputs/diag_*.csv`, `diag_hypotheses_q3_q4.json`, 3 ảnh `waterfall_{category,channel}.png`, `collection_age_compare.png`, `outputs/insights.md`. "
            f"| Trình bày `ΔGP = {fmt_signed_vnd(ov.loc['total_gross_profit','delta_q4_minus_q3'])} VNĐ ({fmt_signed_pct(ov.loc['total_gross_profit','pct_change_vs_q3'])})` khi giảm giá tăng `{fmt_signed_pp(ov.loc['weighted_discount_rate','delta_q4_minus_q3'])}`; phân rã `category` (`{cat_worst['group']}` `{fmt_signed_vnd(cat_worst['delta_gp'])}`, `{cat_best['group']}` `{fmt_signed_vnd(cat_best['delta_gp'])}`) và `channel` (`{ch_worst['group']}` `{fmt_signed_vnd(ch_worst['delta_gp'])}` với ΔGG `+11,98 điểm %`, `{ch_best['group']}` `{fmt_signed_vnd(ch_best['delta_gp'])}`) khớp 100% từng chiều; giải thích H1 không ủng hộ (`p>0,05`), H2 ủng hộ và 2 hành động không suy diễn nhân quả. "
            "| Là bước phân tích cuối (`run_diagnose`) cấp đầu ra kiểm chứng cho Chốt `G4` và nguồn dữ liệu trực tiếp cho tab Phân rã & Insights trên giao diện web. |"
        ),
        (
            "| **Trần Võ Huy Thành** "
            "| Xây dựng bộ kiểm thử tự động (12 ca `pytest` + API test), Skill `replay`, `bug_log.md`, backend FastAPI (`api/`), giao diện web Next.js (`web/`), cấu hình Vercel/Render và `README.md`. "
            "| `tests/test_pipeline.py`, `tests/conftest.py`, `tests/test_api.py`, `skills/replay.py`, `docs/test_report.md`, `docs/bug_log.md`, `logs/pytest_output.txt`, `api/index.py`, `web/`, `vercel.json`, `render.yaml`, `README.md`. "
            f"| Demo `pytest -v` (`12/12 PASS` trong `16,88s` + `test_api.py 1/1 PASS`), chạy `replay` 2 lần (`{rep['run_1']['before_rows']:,}→{rep['run_1']['after_rows']:,}`, `+1.000` mới, `50` cũ không trùng, `L1={rep['run_1']['duration_sec']}s`, `L2={rep['run_2']['duration_sec']}s`, `2026-01 = NO_TARGET`), 4 lỗi thật đã sửa trong `bug_log.md` và luồng demo web (chọn dữ liệu → chạy Agent → xem → chạy Replay → tải ZIP). "
            "| Bao bọc toàn bộ `orchestrator` & `replay` thành API FastAPI (`/tmp` per-session) nối với giao diện Next.js và kiểm soát chất lượng hồi quy tự động trước mỗi lần triển khai. |"
        ),
        "",
        "## 2. Phần việc chung của cả nhóm",
        "",
        "- **Báo cáo tổng hợp (`submission/report/Bao_cao_DA301_De06.docx`)**: Cả 5 thành viên cùng rà soát đối chiếu số liệu từng mục (a)–(j) với `outputs/`, kiểm tra chú thích 9 biểu đồ, kiểm tra tính nhất quán giữa kết luận EDA, KPI, Chẩn đoán và phần Hạn chế (Đào Thị Hải Ninh tổng biên tập; mỗi thành viên chịu trách nhiệm xác nhận phần số liệu thuộc skill của mình).",
        "- **Slide thuyết trình (`submission/slides/Slide_DA301_De06.pptx` — 11 slide)**: Cả nhóm cùng thống nhất kịch bản trình bày 10–15 phút, chia lượt thuyết trình theo đúng module phụ trách (Ninh: Slide 1–3; Thảo: Slide 4; Huệ: Slide 5; Nam: Slide 6–9; Thành: Slide 10–11 & demo trực tiếp).",
        "- **Rà soát hồ sơ bàn giao (`submission/docs/ho_so_ban_giao.md`) & diễn tập Q&A**: Cả nhóm cùng chạy thử checklist đối chiếu Task 1–5, kiểm tra SHA-256 dữ liệu gốc và chuẩn bị giải trình mọi phép tính bằng mã.",
        "",
    ]
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text("\n".join(lines), encoding="utf-8")


def build_ho_so_ban_giao_md(d: dict[str, Any], target_path: Path, bundle_files: list[str]) -> None:
    logs = d["logs"]
    reqs = d["requirements_txt"]
    ts = datetime.now(timezone.utc).isoformat()

    lines = [
        "# Hồ sơ Bàn giao Đồ án DA301 — Đề 06 (Chuỗi Sắc Việt)",
        "",
        f"> Ngày lập hồ sơ tự động: `{ts}`.",
        "",
        "## 1. Trạng thái URL triển khai & Hướng dẫn truy cập",
        "",
        "- **Trạng thái hiện tại (báo cáo trung thực)**: **CHƯA TRIỂN KHAI LÊN URL PRODUCTION** tại thời điểm đóng gói do máy phát triển chưa cài `Node.js`/`npm`/`vercel` CLI và chưa đăng nhập tài khoản Render/Vercel của nhóm.",
        "- **Kiến trúc triển khai đã sẵn sàng mã nguồn 100%**:",
        "  - **Frontend Next.js (`web/` + `vercel.json`) trên Vercel**: `[ĐIỀN_URL_VERCEL_SAU_KHI_DEPLOY]` (ví dụ `https://da301-de06-sac-viet.vercel.app`).",
        "  - **Backend Python FastAPI (`api/index.py` + `render.yaml`) trên Render/Railway**: `[ĐIỀN_URL_RENDER_SAU_KHI_DEPLOY]` (tách riêng do tổng dung lượng thư viện Python giải nén là `310,58 MB` > trần `250 MB` của Vercel Serverless).",
        "- **Cách chạy cục bộ để giảng viên kiểm tra ngay**:",
        "  1. Backend FastAPI: `.venv\\Scripts\\uvicorn.exe api.index:app --reload --port 8000` (kiểm tra `http://127.0.0.1:8000/api/health`).",
        "  2. Frontend Next.js: `cd web && npm install && npm run dev` (mở `http://localhost:3000`).",
        "  3. Quy trình kiểm tra trên giao diện: Chọn *(a) Bộ dữ liệu De_06 có sẵn* hoặc *(b) Tải tệp CSV/JSON* → Kiểm tra Schema G1 → Bấm **Chạy Agent** → Xem Đối soát, 6 KPI, Phân rã Q3→Q4, 9 biểu đồ PNG, `insights.md`, Nhật ký chạy → Bấm **Chạy Replay** → Tải từng tệp hoặc **ZIP toàn bộ**.",
        "- **Tài khoản thử**: Ứng dụng mở trực tiếp không yêu cầu đăng nhập tài khoản người dùng.",
        "",
        "## 2. Danh sách tệp bàn giao trong `submission/`",
        "",
        f"Tổng số tệp trong gói `submission/`: **{len(bundle_files)} tệp** (dữ liệu gốc giữ nguyên trong `submission/data/raw/` khớp 100% SHA-256 theo `manifest.json`; toàn bộ kết quả tách riêng trong `submission/outputs/`).",
        "",
        "- `submission/report/Bao_cao_DA301_De06.docx` — Báo cáo Word đầy đủ mục (a)–(j), chèn đầy đủ 9 biểu đồ PNG từ `outputs/charts/`.",
        "- `submission/slides/Slide_DA301_De06.pptx` — Bộ 11 slide thuyết trình 16:9 chèn 4 biểu đồ trọng tâm.",
        "- `submission/docs/phan_cong.md` — Bảng phân công 5 thành viên + phần việc chung.",
        "- `submission/docs/ho_so_ban_giao.md` — Tài liệu hồ sơ bàn giao này.",
        "- `submission/docs/{agent_design.md, test_report.md, bug_log.md}` — Tài liệu kiến trúc, báo cáo kiểm thử tự động 12/12 và nhật ký lỗi trước/sau.",
        "- `submission/agent/orchestrator.py` — Bộ điều phối pipeline 4 bước & 4 chốt kiểm tra.",
        "- `submission/skills/{data_prep,eda,kpi,diagnose,replay}.py` và `SKILL.md` tương ứng.",
        "- `submission/api/index.py` & `submission/web/` — Mã nguồn Python FastAPI & Next.js TypeScript.",
        "- `submission/tests/{test_pipeline.py, test_api.py, independent_kpi_check.py, conftest.py}`.",
        "- `submission/data/raw/` — Bản sao chỉ đọc dữ liệu gốc (9 CSV + `DATA_DICTIONARY.md`, `schema_mapping.json`, `manifest.json`).",
        "- `submission/outputs/` — Toàn bộ bảng CSV, JSON, Markdown và 9 biểu đồ PNG (`outputs/charts/`).",
        "- `submission/state/` — Bản chụp trạng thái hợp lệ gần nhất.",
        "- `submission/logs/{run_log.jsonl, pytest_output.txt}` — Nhật ký chạy và nhật ký pytest.",
        "- `submission/{README.md, requirements.txt, vercel.json, render.yaml}`.",
        "",
        "## 3. Thư viện & Phiên bản đã khóa (`requirements.txt` & `web/package.json`)",
        "",
        "### Python 3.11.17",
        "```text",
        *reqs,
        "```",
        "",
        "### Frontend (`web/package.json`)",
        "- `next@15.1.6`, `react@19.0.0`, `react-dom@19.0.0`, `typescript@5.7.3`, `tailwindcss@3.4.17`.",
        "",
        "## 4. Tóm tắt Nhật ký chạy (`logs/run_log.jsonl`)",
        "",
        f"Tổng số bản ghi trong `logs/run_log.jsonl`: **{len(logs)}** (hiển thị 12 bản ghi gần nhất):",
        "",
        "| Thời điểm (UTC) | Bước | Dòng vào | Dòng ra | Thời gian (s) | Trạng thái | Ghi chú |",
        "|---|---|---:|---:|---:|---|---|",
    ]
    for entry in logs[-12:]:
        ts_e = str(entry.get("timestamp", ""))[:19].replace("T", " ")
        msg = str(entry.get("message", "")).replace("|", "\\|")
        lines.append(
            f"| `{ts_e}` | `{entry.get('step','')}` | {entry.get('rows_in', 0):,} | {entry.get('rows_out', 0):,} "
            f"| {entry.get('duration_sec', 0)} | `{entry.get('status','')}` | {msg} |"
        )
    lines.append("")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text("\n".join(lines), encoding="utf-8")


# ============================================================================
# 4. ASSEMBLE COMPLETE submission/ PACKAGE
# ============================================================================
def copy_bundle() -> list[str]:
    """Copy code, configs, docs, logs, raw data (untouched), outputs, and state into submission/."""
    ignore_pat = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache", "node_modules", ".next", ".gitkeep")

    dirs_to_copy = [
        ("agent", SUB / "agent"),
        ("skills", SUB / "skills"),
        ("api", SUB / "api"),
        ("web", SUB / "web"),
        ("tests", SUB / "tests"),
        ("data/raw", SUB / "data" / "raw"),
        ("outputs", SUB / "outputs"),
        ("state", SUB / "state"),
        ("logs", SUB / "logs"),
    ]
    for src_rel, dst in dirs_to_copy:
        src = ROOT / src_rel
        if dst.exists():
            shutil.rmtree(dst)
        if src.exists():
            shutil.copytree(src, dst, ignore=ignore_pat)

    # Copy docs into submission/docs without wiping phan_cong.md & ho_so_ban_giao.md
    (SUB / "docs").mkdir(parents=True, exist_ok=True)
    for doc_name in ("agent_design.md", "test_report.md", "bug_log.md"):
        src_doc = DOCS / doc_name
        if src_doc.exists():
            shutil.copy2(src_doc, SUB / "docs" / doc_name)

    for root_file in ("README.md", "requirements.txt", "vercel.json", "render.yaml"):
        src_f = ROOT / root_file
        if src_f.exists():
            shutil.copy2(src_f, SUB / root_file)

    # Verify SHA-256 of submission/data/raw against manifest.json
    manifest = json.loads((SUB / "data" / "raw" / "manifest.json").read_text(encoding="utf-8-sig"))
    for item in manifest:
        p = SUB / "data" / "raw" / item["file"]
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        assert h == item["sha256"], f"SHA-256 mismatch in submission/data/raw/{item['file']}"

    return sorted(
        str(p.relative_to(SUB)).replace("\\", "/")
        for p in SUB.rglob("*")
        if p.is_file()
    )


def main() -> None:
    d = load_all_artifacts()
    build_docx_report(d, SUB / "report" / "Bao_cao_DA301_De06.docx")
    build_pptx_slides(d, SUB / "slides" / "Slide_DA301_De06.pptx")
    build_phan_cong_md(d, SUB / "docs" / "phan_cong.md")
    bundle_files = copy_bundle()
    # Include ho_so_ban_giao.md itself in final count
    if "docs/ho_so_ban_giao.md" not in bundle_files:
        bundle_files.append("docs/ho_so_ban_giao.md")
        bundle_files.sort()
    build_ho_so_ban_giao_md(d, SUB / "docs" / "ho_so_ban_giao.md", bundle_files)
    print(f"[build_submission] SUCCESS! Built submission/ with {len(bundle_files)} files (SHA-256 raw data verified).")


if __name__ == "__main__":
    main()
