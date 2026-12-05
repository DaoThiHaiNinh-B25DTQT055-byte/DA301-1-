"""KPI calculation skill for DA301 De 06 (Sac Viet Fashion).

Computes 5 standard KPIs + 1 domain-specific KPI strictly from exact Decimal sums
(never averaging rates or ratios), aggregates clean transactions to (month, store_id)
BEFORE joining targets and context, enforces pre/post-join invariants, handles missing
targets (e.g. 2026-01 replay) as NA rather than 0/unmet, and generates kpi_definitions.md
from saved CSV artifacts.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd


class KPIIntegrityError(Exception):
    """Raised when master/target uniqueness or pre/post-join invariants fail."""


def safe_div(a: Any, b: Any) -> float | None:
    """Safely divide a by b using Decimal precision.

    Returns None (NA) when numerator or denominator is missing/NA or denominator == 0.
    """
    if a is None or b is None or pd.isna(a) or pd.isna(b):
        return None
    sa = str(a).strip()
    sb = str(b).strip()
    if not sa or not sb:
        return None
    da = Decimal(sa)
    db = Decimal(sb)
    if db == 0:
        return None
    return float(da / db)


def _append_run_log(log_path: Path, entry: dict[str, Any]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _sum_decimal_col(series: pd.Series) -> Decimal:
    total = Decimal("0")
    for val in series.tolist():
        s = str(val).strip()
        if s:
            total += Decimal(s)
    return total


def _format_decimal_int(dec: Decimal) -> int:
    return int(dec.to_integral_value())


def _aggregate_group_kpis(
    df: pd.DataFrame, group_cols: list[str]
) -> pd.DataFrame:
    """Aggregate clean transactions by group_cols using exact Decimal totals."""
    records: list[dict[str, Any]] = []

    if not group_cols:
        groups = [((), df)]
    else:
        groups = list(df.groupby(group_cols, sort=True, dropna=False))

    for key, grp in groups:
        row: dict[str, Any] = {}
        if group_cols:
            if len(group_cols) == 1:
                row[group_cols[0]] = key[0] if isinstance(key, tuple) else key
            else:
                for col, val in zip(group_cols, key):
                    row[col] = val

        total_txns = int(len(grp))
        comp_mask = grp["status"] == "COMPLETED"
        canc_mask = grp["status"] == "CANCELLED"
        ret_mask = grp["status"] == "RETURNED"

        comp_grp = grp[comp_mask]
        completed_txns = int(len(comp_grp))
        cancelled_txns = int(canc_mask.sum())
        returned_txns = int(ret_mask.sum())

        rev_sum = _sum_decimal_col(grp["revenue"])
        cost_sum = _sum_decimal_col(grp["cost"])
        gp_sum = _sum_decimal_col(grp["gross_profit"])

        # Exact gross revenue before discount & discount amount on COMPLETED txns
        gross_rev_before_disc = Decimal("0")
        disc_amount_sum = Decimal("0")
        qty_completed_sum = 0
        for item in comp_grp.itertuples(index=False):
            q = Decimal(item.quantity)
            p = Decimal(item.unit_price)
            d = Decimal(item.discount_rate)
            gr = q * p
            gross_rev_before_disc += gr
            disc_amount_sum += gr * d
            qty_completed_sum += int(q)

        # Exchange request KPI: COMPLETED txns with event_count >= 1 / COMPLETED txns
        exch_completed = int((comp_grp["event_count_int"] >= 1).sum())

        row.update(
            {
                "total_transactions": total_txns,
                "completed_transactions": completed_txns,
                "cancelled_transactions": cancelled_txns,
                "returned_transactions": returned_txns,
                "completed_quantity": qty_completed_sum,
                "gross_revenue_before_discount": _format_decimal_int(gross_rev_before_disc),
                "total_revenue": _format_decimal_int(rev_sum),
                "total_cost": _format_decimal_int(cost_sum),
                "total_gross_profit": _format_decimal_int(gp_sum),
                "gross_margin": safe_div(gp_sum, rev_sum),
                "avg_completed_order_value": safe_div(rev_sum, completed_txns),
                "weighted_discount_rate": safe_div(disc_amount_sum, gross_rev_before_disc),
                "completed_with_exchange_request": exch_completed,
                "exchange_request_rate": safe_div(exch_completed, completed_txns),
            }
        )
        records.append(row)

    return pd.DataFrame(records)


def _rollup_targets_from_month_store(
    ms_df: pd.DataFrame, group_cols: list[str]
) -> pd.DataFrame:
    """Roll up target metrics from (month, store_id) without inflating or treating missing targets as 0."""
    records: list[dict[str, Any]] = []
    if not group_cols:
        groups = [((), ms_df)]
    else:
        groups = list(ms_df.groupby(group_cols, sort=True, dropna=False))

    for key, grp in groups:
        row: dict[str, Any] = {}
        if group_cols:
            if len(group_cols) == 1:
                row[group_cols[0]] = key[0] if isinstance(key, tuple) else key
            else:
                for col, val in zip(group_cols, key):
                    row[col] = val

        has_target = grp["revenue_target_str"].str.strip() != ""
        n_cells = int(len(grp))
        n_with_target = int(has_target.sum())

        if n_with_target == 0:
            row["revenue_with_target"] = None
            row["revenue_target"] = None
            row["target_attainment_rate"] = None
            row["target_cells_covered"] = f"0/{n_cells}"
            row["target_status"] = "NO_TARGET"
        else:
            sub = grp[has_target]
            rev_w_tgt = sum((Decimal(str(v)) for v in sub["total_revenue"].tolist()), Decimal("0"))
            tgt_sum = sum((Decimal(v) for v in sub["revenue_target_str"].tolist()), Decimal("0"))
            att = safe_div(rev_w_tgt, tgt_sum)
            row["revenue_with_target"] = _format_decimal_int(rev_w_tgt)
            row["revenue_target"] = _format_decimal_int(tgt_sum)
            row["target_attainment_rate"] = att
            row["target_cells_covered"] = f"{n_with_target}/{n_cells}"
            if att is None:
                row["target_status"] = "NA_ZERO_TARGET"
            elif att >= 1.0:
                row["target_status"] = "MET"
            else:
                row["target_status"] = "BELOW_TARGET"

        # Context rollups (weighted/mean promo_index & operating_days where present)
        promo_num = pd.to_numeric(grp["promo_index"], errors="coerce").dropna()
        op_num = pd.to_numeric(grp["operating_days"], errors="coerce").dropna()
        row["promo_index_mean"] = round(float(promo_num.mean()), 4) if len(promo_num) else None
        row["operating_days_sum"] = int(op_num.sum()) if len(op_num) else None
        records.append(row)

    return pd.DataFrame(records)


def _fmt_vnd(val: Any, decimals: int = 0) -> str:
    if val is None or pd.isna(val):
        return "NA"
    if decimals == 0:
        return f"{float(val):,.0f}"
    return f"{float(val):,.{decimals}f}"


def _fmt_pct(val: Any, decimals: int = 2) -> str:
    if val is None or pd.isna(val):
        return "NA"
    return f"{float(val) * 100:.{decimals}f}%"


def _render_kpi_definitions(out_dir: Path, join_checks: dict[str, Any]) -> str:
    """Step 5: Generate outputs/kpi_definitions.md reading all numbers from saved KPI CSVs."""
    overall = pd.read_csv(out_dir / "kpi_overall.csv", encoding="utf-8-sig").iloc[0]
    by_ms = pd.read_csv(out_dir / "kpi_by_month_store.csv", encoding="utf-8-sig")
    by_month = pd.read_csv(out_dir / "kpi_by_month.csv", encoding="utf-8-sig")
    by_cat = pd.read_csv(out_dir / "kpi_by_category.csv", encoding="utf-8-sig")
    by_ch = pd.read_csv(out_dir / "kpi_by_channel.csv", encoding="utf-8-sig")
    by_reg = pd.read_csv(out_dir / "kpi_by_region.csv", encoding="utf-8-sig")

    ms_valid_att = by_ms["target_attainment_rate"].dropna()
    ms_met_cnt = int((ms_valid_att >= 1.0).sum())
    ms_total_with_tgt = int(len(ms_valid_att))
    ms_no_tgt = int(by_ms["target_attainment_rate"].isna().sum())

    lines: list[str] = [
        "# Từ điển & Kết quả KPI Chuẩn — Đề 06 (Chuỗi Sắc Việt)",
        "",
        f"> Nguồn truy vết: `outputs/kpi_overall.csv`, `outputs/kpi_by_month_store.csv`, `outputs/kpi_by_month.csv`, `outputs/kpi_by_category.csv`, `outputs/kpi_by_channel.csv`, `outputs/kpi_by_region.csv`. Đối soát trước/sau nối `targets` & `context`: số dòng `(month, store_id)` = `{join_checks['pre_join_month_store_rows']:,} -> {join_checks['post_join_month_store_rows']:,}`, tổng giao dịch = `{join_checks['pre_join_total_txns']:,} -> {join_checks['post_join_total_txns']:,}`, `SUM(revenue)` = `{int(join_checks['pre_join_total_revenue']):,} -> {int(join_checks['post_join_total_revenue']):,}` VNĐ (KHỚP TUYỆT ĐỐI).",
        "",
        "## 1. Bảng định nghĩa 6 KPI bắt buộc & giá trị thực tế (toàn kỳ)",
        "",
        "### KPI 1: Tổng doanh thu (`total_revenue`)",
        "- **Công thức**: `SUM(r)` với `r = ROUND_HALF_UP(quantity × unit_price × (1 - discount_rate))` trên giao dịch `COMPLETED`, ngược lại `r = 0`.",
        "- **Đơn vị**: VNĐ (chưa gồm VAT).",
        "- **Cấp dữ liệu**: Toàn kỳ, tháng–cửa hàng `(month, store_id)`, tháng, nhóm hàng (`category`), kênh bán (`channel`), vùng miền (`region`).",
        "- **Tử số / Mẫu số**: Chỉ số tổng tích lũy (`SUM(r)`), không có mẫu số.",
        "- **Xử lý mẫu số 0**: Không áp dụng (tập rỗng trả về `0`).",
        "- **Ý nghĩa với doanh nghiệp**: Phản ánh quy mô doanh thu thực ghi nhận sau chiết khấu từ các giao dịch hoàn tất; loại trừ hoàn toàn doanh thu ảo từ đơn hủy (`CANCELLED`) và trả hàng (`RETURNED`).",
        f"- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **{_fmt_vnd(overall['total_revenue'])} VNĐ** (trên `{int(overall['completed_transactions']):,}` đơn `COMPLETED` / `{int(overall['total_transactions']):,}` giao dịch sạch).",
        "",
        "### KPI 2: Tổng lợi nhuận gộp (`total_gross_profit`)",
        "- **Công thức**: `SUM(g)` với `g = r - c` (`c = quantity × unit_cost` trên `COMPLETED`, ngược lại `c = 0`).",
        "- **Đơn vị**: VNĐ (chưa trừ chi phí cố định và chưa gồm VAT).",
        "- **Cấp dữ liệu**: Toàn kỳ, `(month, store_id)`, tháng, `category`, `channel`, `region`.",
        "- **Tử số / Mẫu số**: Chỉ số tổng tích lũy (`SUM(g)`), không có mẫu số.",
        "- **Xử lý mẫu số 0**: Không áp dụng (tập rỗng trả về `0`).",
        "- **Ý nghĩa với doanh nghiệp**: Đo lường giá trị thặng dư trực tiếp còn lại sau giá vốn hàng bán để bù đắp chi phí vận hành và tạo lợi nhuận; là biến mục tiêu trọng tâm khi đánh giá tác động của chính sách giảm giá giữa Q3 và Q4/2025.",
        f"- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **{_fmt_vnd(overall['total_gross_profit'])} VNĐ** (tổng giá vốn = `{_fmt_vnd(overall['total_cost'])}` VNĐ).",
        "",
        "### KPI 3: Biên lợi nhuận gộp (`gross_margin`)",
        "- **Công thức**: `safe_div(SUM(g), SUM(r))` (tính từ tỷ lệ của hai tổng, tuyệt đối **không** lấy trung bình các biên từng dòng hoặc từng nhóm).",
        "- **Đơn vị**: Tỷ lệ (hiển thị `%`).",
        "- **Cấp dữ liệu**: Toàn kỳ, `(month, store_id)`, tháng, `category`, `channel`, `region`.",
        "- **Tử số**: Tổng lợi nhuận gộp `SUM(g)` (VNĐ).",
        "- **Mẫu số**: Tổng doanh thu `SUM(r)` (VNĐ).",
        "- **Xử lý mẫu số 0**: Khi `SUM(r) == 0` -> `safe_div` trả về `NA` kèm lý do không phát sinh doanh thu ghi nhận.",
        "- **Ý nghĩa với doanh nghiệp**: Cho biết mỗi 100 VNĐ doanh thu ghi nhận tạo ra bao nhiêu VNĐ lợi nhuận gộp; phản ánh trực tiếp áp lực bào mòn biên do tăng chiết khấu hoặc dịch chuyển cơ cấu sản phẩm/kênh bán.",
        f"- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **{_fmt_pct(overall['gross_margin'])}** (`{_fmt_vnd(overall['total_gross_profit'])} / {_fmt_vnd(overall['total_revenue'])}`).",
        "",
        "### KPI 4: Giá trị giao dịch hoàn tất bình quân (`avg_completed_order_value`)",
        "- **Công thức**: `safe_div(SUM(r), COUNT(COMPLETED))`.",
        "- **Đơn vị**: VNĐ / giao dịch hoàn tất.",
        "- **Cấp dữ liệu**: Toàn kỳ, `(month, store_id)`, tháng, `category`, `channel`, `region`.",
        "- **Tử số**: Tổng doanh thu `SUM(r)` (VNĐ).",
        "- **Mẫu số**: Tổng số giao dịch `COMPLETED` (`COUNT(COMPLETED)`).",
        "- **Xử lý mẫu số 0**: Khi `COUNT(COMPLETED) == 0` -> `safe_div` trả về `NA` (không ép về `0`).",
        "- **Ý nghĩa với doanh nghiệp**: Phản ánh giá trị giỏ hàng trung bình của một đơn hoàn tất; giúp tách biệt tăng trưởng doanh thu do tăng số đơn hàng với tăng/giảm giá trị mỗi đơn (số lượng, đơn giá, mức giảm giá).",
        f"- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **{_fmt_vnd(overall['avg_completed_order_value'], 2)} VNĐ/đơn** (`{_fmt_vnd(overall['total_revenue'])} / {int(overall['completed_transactions']):,}`).",
        "",
        "### KPI 5: Tỷ lệ hoàn thành chỉ tiêu doanh thu (`target_attainment_rate`)",
        "- **Công thức**: `safe_div(SUM(r), SUM(revenue_target))` tính tại cùng cấp `(month, store_id)` (tổng hợp giao dịch về `(month, store_id)` trước khi nối `targets.csv`, không nhân chỉ tiêu theo số giao dịch; khi gộp lên `month`, `region`, `overall` chỉ đối chiếu các ô `(month, store_id)` có chỉ tiêu).",
        "- **Đơn vị**: Tỷ lệ (hiển thị `%`).",
        "- **Cấp dữ liệu**: `(month, store_id)`, `month`, `region`, `overall` (không gán cho `category`/`channel` vì chỉ tiêu giao ở cấp cửa hàng–tháng).",
        "- **Tử số**: Tổng doanh thu ghi nhận `SUM(r)` trên các ô `(month, store_id)` có chỉ tiêu (VNĐ).",
        "- **Mẫu số**: Tổng chỉ tiêu doanh thu `SUM(revenue_target)` tương ứng (VNĐ).",
        "- **Xử lý mẫu số 0 / thiếu chỉ tiêu**: Khi `revenue_target` bị khuyết (ví dụ tháng `01/2026` trong `replay_batch.csv`) hoặc `SUM(revenue_target) == 0` -> trả về `NA` và gắn cờ `NO_TARGET`/`NA_ZERO_TARGET`, tuyệt đối không điền `0` hay kết luận không đạt.",
        "- **Ý nghĩa với doanh nghiệp**: Đánh giá mức độ đạt kế hoạch doanh thu của từng cửa hàng/tháng/vùng và toàn chuỗi, làm cơ sở đối chiếu giữa mục tiêu tăng trưởng doanh thu và chi phí hy sinh biên lợi nhuận qua khuyến mại.",
        f"- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **{_fmt_pct(overall['target_attainment_rate'])}** (`{_fmt_vnd(overall['revenue_with_target'])} / {_fmt_vnd(overall['revenue_target'])}`, độ phủ chỉ tiêu `{overall['target_cells_covered']}` ô tháng–cửa hàng; tại cấp tháng–cửa hàng có `{ms_met_cnt:,}/{ms_total_with_tgt:,}` ô đạt ≥ 100%, `{ms_no_tgt:,}` ô không có chỉ tiêu).",
        "",
        "### KPI 6 (KPI riêng Đề 06): Tỷ lệ giao dịch đề nghị đổi hàng (`exchange_request_rate`)",
        "- **Công thức**: `safe_div(COUNT(COMPLETED có event_count >= 1), COUNT(COMPLETED))` (toàn bộ sự kiện trong `events.csv` thuộc loại `EXCHANGE_REQUEST`).",
        "- **Đơn vị**: Tỷ lệ (hiển thị `%`).",
        "- **Cấp dữ liệu**: Toàn kỳ, `(month, store_id)`, tháng, `category`, `channel`, `region`.",
        "- **Tử số**: Số giao dịch `COMPLETED` có ít nhất một sự kiện `EXCHANGE_REQUEST` (`event_count >= 1`).",
        "- **Mẫu số**: Tổng số giao dịch `COMPLETED`.",
        "- **Xử lý mẫu số 0**: Khi `COUNT(COMPLETED) == 0` -> `safe_div` trả về `NA`.",
        "- **Ý nghĩa với doanh nghiệp**: Đo lường tỷ lệ phát sinh yêu cầu đổi hàng sau bán trên các đơn hoàn tất (phản ánh rủi ro sai kích cỡ/mẫu mã, áp lực chi phí xử lý đổi hàng và trải nghiệm khách hàng theo từng kênh/nhóm hàng).",
        f"- **Giá trị thực tế toàn kỳ (`kpi_overall.csv`)**: **{_fmt_pct(overall['exchange_request_rate'])}** (`{int(overall['completed_with_exchange_request']):,} / {int(overall['completed_transactions']):,}` giao dịch `COMPLETED`).",
        "",
        "## 2. Tóm tắt KPI theo các chiều phân tích chính",
        "",
        "### Theo Nhóm hàng (`kpi_by_category.csv`)",
        "",
        "| Nhóm hàng | Số đơn `COMPLETED` | Doanh thu (VNĐ) | Lợi nhuận gộp (VNĐ) | Biên gộp | Giá trị đơn BQ (VNĐ) | Giảm giá gia quyền | Tỷ lệ đổi hàng |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for _, r in by_cat.iterrows():
        lines.append(
            f"| `{r['category']}` | {int(r['completed_transactions']):,} | {_fmt_vnd(r['total_revenue'])} "
            f"| {_fmt_vnd(r['total_gross_profit'])} | {_fmt_pct(r['gross_margin'])} "
            f"| {_fmt_vnd(r['avg_completed_order_value'], 0)} | {_fmt_pct(r['weighted_discount_rate'])} "
            f"| {_fmt_pct(r['exchange_request_rate'])} |"
        )

    lines.extend(
        [
            "",
            "### Theo Kênh bán (`kpi_by_channel.csv`)",
            "",
            "| Kênh bán | Số đơn `COMPLETED` | Doanh thu (VNĐ) | Lợi nhuận gộp (VNĐ) | Biên gộp | Giá trị đơn BQ (VNĐ) | Giảm giá gia quyền | Tỷ lệ đổi hàng |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _, r in by_ch.iterrows():
        lines.append(
            f"| `{r['channel']}` | {int(r['completed_transactions']):,} | {_fmt_vnd(r['total_revenue'])} "
            f"| {_fmt_vnd(r['total_gross_profit'])} | {_fmt_pct(r['gross_margin'])} "
            f"| {_fmt_vnd(r['avg_completed_order_value'], 0)} | {_fmt_pct(r['weighted_discount_rate'])} "
            f"| {_fmt_pct(r['exchange_request_rate'])} |"
        )

    lines.extend(
        [
            "",
            "### Theo Vùng miền (`kpi_by_region.csv`)",
            "",
            "| Vùng | Số đơn `COMPLETED` | Doanh thu (VNĐ) | Lợi nhuận gộp (VNĐ) | Biên gộp | Chỉ tiêu doanh thu (VNĐ) | Hoàn thành chỉ tiêu | Tỷ lệ đổi hàng |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _, r in by_reg.iterrows():
        lines.append(
            f"| `{r['region']}` | {int(r['completed_transactions']):,} | {_fmt_vnd(r['total_revenue'])} "
            f"| {_fmt_vnd(r['total_gross_profit'])} | {_fmt_pct(r['gross_margin'])} "
            f"| {_fmt_vnd(r['revenue_target'])} | {_fmt_pct(r['target_attainment_rate'])} "
            f"| {_fmt_pct(r['exchange_request_rate'])} |"
        )

    lines.extend(
        [
            "",
            "### Theo Tháng (`kpi_by_month.csv`)",
            "",
            "| Tháng | Số đơn `COMPLETED` | Doanh thu (VNĐ) | Lợi nhuận gộp (VNĐ) | Biên gộp | Chỉ tiêu (VNĐ) | Hoàn thành chỉ tiêu | Giảm giá gia quyền | Tỷ lệ đổi hàng |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _, r in by_month.iterrows():
        lines.append(
            f"| `{r['month']}` | {int(r['completed_transactions']):,} | {_fmt_vnd(r['total_revenue'])} "
            f"| {_fmt_vnd(r['total_gross_profit'])} | {_fmt_pct(r['gross_margin'])} "
            f"| {_fmt_vnd(r['revenue_target'])} | {_fmt_pct(r['target_attainment_rate'])} "
            f"| {_fmt_pct(r['weighted_discount_rate'])} | {_fmt_pct(r['exchange_request_rate'])} |"
        )

    md_text = "\n".join(lines) + "\n"
    (out_dir / "kpi_definitions.md").write_text(md_text, encoding="utf-8")
    return md_text


def run_kpi(
    clean_path: str | Path,
    targets_path: str | Path,
    context_path: str | Path,
    out_dir: str | Path,
    log_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run the full KPI pipeline for DA301 De 06.

    Aggregates clean.csv to (month, store_id) BEFORE joining targets.csv and context.csv,
    asserts uniqueness and pre/post-join revenue & row invariants, and writes all KPI outputs.
    """
    t0 = time.perf_counter()
    c_path = Path(clean_path)
    t_path = Path(targets_path)
    ctx_path = Path(context_path)
    o_path = Path(out_dir)
    resolved_log = (
        Path(log_path)
        if log_path is not None
        else Path(__file__).resolve().parent.parent / "logs" / "run_log.jsonl"
    )

    rows_in = 0
    rows_out_ms = 0
    status_str = "FAILED"
    message = ""

    try:
        for req_p in (c_path, t_path, ctx_path):
            if not req_p.exists():
                raise FileNotFoundError(f"Missing required input file: {req_p}")

        clean_df = pd.read_csv(c_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        targets_df = pd.read_csv(t_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        context_df = pd.read_csv(ctx_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        rows_in = len(clean_df)

        # Normalize join keys
        clean_df["month"] = clean_df["month"].str.strip()
        clean_df["store_id"] = clean_df["store_id"].str.strip().str.upper()
        clean_df["event_count_int"] = pd.to_numeric(
            clean_df["event_count"], errors="coerce"
        ).fillna(0).astype(int)

        targets_df["month"] = targets_df["month"].str.strip()
        targets_df["store_id"] = targets_df["store_id"].str.strip().str.upper()
        targets_df["revenue_target_str"] = targets_df["revenue_target"].str.strip().str.replace(",", "", regex=False)

        context_df["month"] = context_df["month"].str.strip()
        context_df["store_id"] = context_df["store_id"].str.strip().str.upper()
        context_df["promo_index"] = context_df["promo_index"].str.strip()
        context_df["operating_days"] = context_df["operating_days"].str.strip()

        # Assert uniqueness of targets and context on (month, store_id)
        if targets_df.duplicated(subset=["month", "store_id"]).any():
            raise KPIIntegrityError("targets.csv has duplicate (month, store_id) keys.")
        if context_df.duplicated(subset=["month", "store_id"]).any():
            raise KPIIntegrityError("context.csv has duplicate (month, store_id) keys.")

        # Capture store -> region mapping from clean_df (deterministic n:1)
        store_region = (
            clean_df[["store_id", "region"]]
            .drop_duplicates()
            .reset_index(drop=True)
        )
        if not store_region["store_id"].is_unique:
            raise KPIIntegrityError("Inconsistent store_id -> region mapping in clean.csv.")

        # Step 3: Aggregate to (month, store_id) BEFORE joining targets & context
        pre_join_total_txns = int(len(clean_df))
        pre_join_total_revenue = _sum_decimal_col(clean_df["revenue"])
        pre_join_total_gp = _sum_decimal_col(clean_df["gross_profit"])

        ms_agg = _aggregate_group_kpis(clean_df, ["month", "store_id"])
        pre_join_ms_rows = int(len(ms_agg))

        if int(ms_agg["total_transactions"].sum()) != pre_join_total_txns:
            raise KPIIntegrityError("Transaction count mismatch after (month, store_id) aggregation.")
        ms_rev_pre = sum((Decimal(str(v)) for v in ms_agg["total_revenue"].tolist()), Decimal("0"))
        if ms_rev_pre != pre_join_total_revenue:
            raise KPIIntegrityError("Revenue sum mismatch after (month, store_id) aggregation.")

        # Left join region, targets, context onto aggregated (month, store_id)
        ms_joined = ms_agg.merge(store_region, on="store_id", how="left", validate="many_to_one")
        ms_joined = ms_joined.merge(
            targets_df[["month", "store_id", "revenue_target_str"]],
            on=["month", "store_id"],
            how="left",
            validate="one_to_one",
        )
        ms_joined = ms_joined.merge(
            context_df[["month", "store_id", "promo_index", "operating_days"]],
            on=["month", "store_id"],
            how="left",
            validate="one_to_one",
        )
        ms_joined["revenue_target_str"] = ms_joined["revenue_target_str"].fillna("")

        # Post-join invariant assertions
        post_join_ms_rows = int(len(ms_joined))
        post_join_total_txns = int(ms_joined["total_transactions"].sum())
        post_join_total_revenue = sum(
            (Decimal(str(v)) for v in ms_joined["total_revenue"].tolist()), Decimal("0")
        )
        post_join_total_gp = sum(
            (Decimal(str(v)) for v in ms_joined["total_gross_profit"].tolist()), Decimal("0")
        )

        if post_join_ms_rows != pre_join_ms_rows:
            raise KPIIntegrityError(
                f"Join changed (month, store_id) row count: {pre_join_ms_rows} -> {post_join_ms_rows}"
            )
        if post_join_total_txns != pre_join_total_txns:
            raise KPIIntegrityError(
                f"Join changed total transactions: {pre_join_total_txns} -> {post_join_total_txns}"
            )
        if post_join_total_revenue != pre_join_total_revenue:
            raise KPIIntegrityError(
                f"Join changed SUM(revenue): {pre_join_total_revenue} -> {post_join_total_revenue}"
            )
        if post_join_total_gp != pre_join_total_gp:
            raise KPIIntegrityError(
                f"Join changed SUM(gross_profit): {pre_join_total_gp} -> {post_join_total_gp}"
            )

        # Compute target_attainment_rate at (month, store_id) with NA for missing targets
        rev_targets_out: list[int | None] = []
        att_rates_out: list[float | None] = []
        target_statuses_out: list[str] = []
        for row in ms_joined.itertuples(index=False):
            t_str = str(row.revenue_target_str).strip()
            if not t_str:
                rev_targets_out.append(None)
                att_rates_out.append(None)
                target_statuses_out.append("NO_TARGET")
            else:
                t_dec = Decimal(t_str)
                rev_targets_out.append(_format_decimal_int(t_dec))
                att = safe_div(row.total_revenue, t_dec)
                att_rates_out.append(att)
                if att is None:
                    target_statuses_out.append("NA_ZERO_TARGET")
                elif att >= 1.0:
                    target_statuses_out.append("MET")
                else:
                    target_statuses_out.append("BELOW_TARGET")

        ms_joined["revenue_target"] = pd.array(rev_targets_out, dtype="Int64")
        ms_joined["target_attainment_rate"] = att_rates_out
        ms_joined["target_status"] = target_statuses_out

        # Compute other grain aggregations directly from clean_df + target rollups from ms_joined
        overall_df = _aggregate_group_kpis(clean_df, [])
        overall_tgt = _rollup_targets_from_month_store(ms_joined, [])
        overall_df = pd.concat([overall_df, overall_tgt], axis=1)

        by_month_df = _aggregate_group_kpis(clean_df, ["month"])
        by_month_tgt = _rollup_targets_from_month_store(ms_joined, ["month"])
        by_month_df = by_month_df.merge(by_month_tgt, on="month", how="left", validate="one_to_one")

        by_region_df = _aggregate_group_kpis(clean_df, ["region"])
        by_region_tgt = _rollup_targets_from_month_store(ms_joined, ["region"])
        by_region_df = by_region_df.merge(by_region_tgt, on="region", how="left", validate="one_to_one")

        by_category_df = _aggregate_group_kpis(clean_df, ["category"])
        by_channel_df = _aggregate_group_kpis(clean_df, ["channel"])

        # Prepare final columns for kpi_by_month_store.csv
        ms_export = ms_joined[
            [
                "month",
                "store_id",
                "region",
                "total_transactions",
                "completed_transactions",
                "cancelled_transactions",
                "returned_transactions",
                "completed_quantity",
                "gross_revenue_before_discount",
                "total_revenue",
                "total_cost",
                "total_gross_profit",
                "gross_margin",
                "avg_completed_order_value",
                "weighted_discount_rate",
                "completed_with_exchange_request",
                "exchange_request_rate",
                "revenue_target",
                "target_attainment_rate",
                "target_status",
                "promo_index",
                "operating_days",
            ]
        ].sort_values(["month", "store_id"]).reset_index(drop=True)
        rows_out_ms = len(ms_export)

        o_path.mkdir(parents=True, exist_ok=True)
        overall_df.to_csv(o_path / "kpi_overall.csv", index=False, encoding="utf-8-sig")
        ms_export.to_csv(o_path / "kpi_by_month_store.csv", index=False, encoding="utf-8-sig")
        by_month_df.to_csv(o_path / "kpi_by_month.csv", index=False, encoding="utf-8-sig")
        by_category_df.to_csv(o_path / "kpi_by_category.csv", index=False, encoding="utf-8-sig")
        by_channel_df.to_csv(o_path / "kpi_by_channel.csv", index=False, encoding="utf-8-sig")
        by_region_df.to_csv(o_path / "kpi_by_region.csv", index=False, encoding="utf-8-sig")

        join_checks = {
            "pre_join_month_store_rows": pre_join_ms_rows,
            "post_join_month_store_rows": post_join_ms_rows,
            "pre_join_total_txns": pre_join_total_txns,
            "post_join_total_txns": post_join_total_txns,
            "pre_join_total_revenue": str(pre_join_total_revenue),
            "post_join_total_revenue": str(post_join_total_revenue),
            "pre_join_total_gp": str(pre_join_total_gp),
            "post_join_total_gp": str(post_join_total_gp),
        }
        _render_kpi_definitions(o_path, join_checks)

        ov_row = overall_df.iloc[0]
        status_str = "SUCCESS"
        message = (
            f"Computed 6 KPIs across {rows_out_ms} (month, store_id) cells; "
            f"SUM(r)={ov_row['total_revenue']:,}, SUM(g)={ov_row['total_gross_profit']:,}, "
            f"attainment={_fmt_pct(ov_row['target_attainment_rate'])}."
        )
        print(f"[kpi] {message}")

        return {
            "status": "OK",
            "rows_in": rows_in,
            "month_store_rows": rows_out_ms,
            "join_checks": join_checks,
            "overall": {
                "total_revenue": int(ov_row["total_revenue"]),
                "total_gross_profit": int(ov_row["total_gross_profit"]),
                "gross_margin": None if pd.isna(ov_row["gross_margin"]) else float(ov_row["gross_margin"]),
                "avg_completed_order_value": None
                if pd.isna(ov_row["avg_completed_order_value"])
                else float(ov_row["avg_completed_order_value"]),
                "revenue_target": None
                if pd.isna(ov_row["revenue_target"])
                else int(ov_row["revenue_target"]),
                "target_attainment_rate": None
                if pd.isna(ov_row["target_attainment_rate"])
                else float(ov_row["target_attainment_rate"]),
                "exchange_request_rate": None
                if pd.isna(ov_row["exchange_request_rate"])
                else float(ov_row["exchange_request_rate"]),
            },
            "outputs": {
                "kpi_overall": str(o_path / "kpi_overall.csv"),
                "kpi_by_month_store": str(o_path / "kpi_by_month_store.csv"),
                "kpi_by_month": str(o_path / "kpi_by_month.csv"),
                "kpi_by_category": str(o_path / "kpi_by_category.csv"),
                "kpi_by_channel": str(o_path / "kpi_by_channel.csv"),
                "kpi_by_region": str(o_path / "kpi_by_region.csv"),
                "kpi_definitions": str(o_path / "kpi_definitions.md"),
            },
        }
    except KPIIntegrityError as exc:
        status_str = "FAILED_INTEGRITY"
        message = str(exc)
        raise
    except Exception as exc:
        status_str = "FAILED"
        message = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        duration_sec = round(time.perf_counter() - t0, 4)
        _append_run_log(
            resolved_log,
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "step": "kpi",
                "clean_path": str(c_path),
                "targets_path": str(t_path),
                "context_path": str(ctx_path),
                "out_dir": str(o_path),
                "rows_in": rows_in,
                "rows_out": rows_out_ms,
                "duration_sec": duration_sec,
                "status": status_str,
                "message": message,
            },
        )


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    run_kpi(
        root / "outputs" / "clean.csv",
        root / "data" / "raw" / "targets.csv",
        root / "data" / "raw" / "context.csv",
        root / "outputs",
    )
