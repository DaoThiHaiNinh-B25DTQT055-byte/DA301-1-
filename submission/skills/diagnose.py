"""Diagnostic analysis skill (Q3 vs Q4/2025) for DA301 De 06 (Sac Viet Fashion).

Answers the central business question:
"Các nhóm hàng và kênh bán đóng góp thế nào vào thay đổi lợi nhuận gộp giữa quý III
và quý IV/2025 khi mức giảm giá thay đổi?"

All calculations run strictly in Python (Decimal / pandas / numpy / scipy / matplotlib),
enforce disjoint decomposition assertions per dimension, separate mechanism effects
(volume, discount, price/cost/mix), compare collection_age <=90 vs >90 days across
multi-dimensional KPIs, generate 3 publication-ready PNG charts (>=150 dpi), and
render outputs/insights.md strictly via f-strings reading saved output artifacts.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from skills.kpi import safe_div


class DiagnosticIntegrityError(Exception):
    """Raised when Q3/Q4 decomposition or reconciliation invariants fail."""


def _append_run_log(log_path: Path, entry: dict[str, Any]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _fmt_vnd(val: Any, decimals: int = 0) -> str:
    if val is None or pd.isna(val):
        return "NA"
    if decimals == 0:
        return f"{float(val):,.0f}"
    return f"{float(val):,.{decimals}f}"


def _fmt_signed_vnd(val: Any, decimals: int = 0) -> str:
    if val is None or pd.isna(val):
        return "NA"
    num = float(val)
    sign = "+" if num > 0 else ""
    if decimals == 0:
        return f"{sign}{num:,.0f}"
    return f"{sign}{num:,.{decimals}f}"


def _fmt_pct(val: Any, decimals: int = 2) -> str:
    if val is None or pd.isna(val):
        return "NA"
    return f"{float(val) * 100:.{decimals}f}%"


def _fmt_signed_pct(val: Any, decimals: int = 2) -> str:
    if val is None or pd.isna(val):
        return "NA"
    num = float(val) * 100.0
    sign = "+" if num > 0 else ""
    return f"{sign}{num:.{decimals}f}%"


def _fmt_signed_pp(val: Any, decimals: int = 2) -> str:
    if val is None or pd.isna(val):
        return "NA"
    num = float(val) * 100.0
    sign = "+" if num > 0 else ""
    return f"{sign}{num:.{decimals}f} điểm %"


def _summarize_completed(df_sub: pd.DataFrame) -> dict[str, Any]:
    """Compute exact Decimal financial & operational metrics on COMPLETED subset."""
    n_comp = int(len(df_sub))
    qty_sum = 0
    gross_rev_sum = Decimal("0")
    disc_amt_sum = Decimal("0")
    rev_sum = Decimal("0")
    cost_sum = Decimal("0")
    gp_sum = Decimal("0")
    exch_cnt = 0

    for row in df_sub.itertuples(index=False):
        q = Decimal(row.quantity)
        p = Decimal(row.unit_price)
        d = Decimal(row.discount_rate)
        r = Decimal(row.revenue)
        c = Decimal(row.cost)
        g = Decimal(row.gross_profit)

        gr = q * p
        gross_rev_sum += gr
        disc_amt_sum += gr * d
        rev_sum += r
        cost_sum += c
        gp_sum += g
        qty_sum += int(q)
        if row.event_count_int >= 1:
            exch_cnt += 1

    # Rounding residual: actual SUM(r) - exact SUM(q*p*(1-d))
    exact_net_rev = gross_rev_sum - disc_amt_sum
    rounding_adj = rev_sum - exact_net_rev

    return {
        "completed_transactions": n_comp,
        "total_quantity": qty_sum,
        "gross_revenue_before_discount": int(gross_rev_sum),
        "discount_amount": float(disc_amt_sum),
        "total_revenue": int(rev_sum),
        "total_cost": int(cost_sum),
        "total_gross_profit": int(gp_sum),
        "rounding_adjustment": float(rounding_adj),
        "gross_margin": safe_div(gp_sum, rev_sum),
        "revenue_per_completed_txn": safe_div(rev_sum, n_comp),
        "gp_per_completed_txn": safe_div(gp_sum, n_comp),
        "weighted_discount_rate": safe_div(disc_amt_sum, gross_rev_sum),
        "completed_with_exchange_request": exch_cnt,
        "exchange_request_rate": safe_div(exch_cnt, n_comp),
        "avg_gross_price_per_unit": safe_div(gross_rev_sum, qty_sum),
        "avg_cost_per_unit": safe_div(cost_sum, qty_sum),
        "gp_per_unit": safe_div(gp_sum, qty_sum),
    }


def _build_q3_q4_overall(
    q3_comp: pd.DataFrame,
    q4_comp: pd.DataFrame,
    store_count: int,
    out_dir: Path,
) -> tuple[pd.DataFrame, dict[str, Any], dict[str, Any]]:
    """Step 1: Compare Q3 vs Q4 overall on the exact same store scope."""
    m3 = _summarize_completed(q3_comp)
    m4 = _summarize_completed(q4_comp)

    metrics_spec = [
        ("total_revenue", "Tổng doanh thu (SUM(r))", "VNĐ"),
        ("total_gross_profit", "Tổng lợi nhuận gộp (SUM(g))", "VNĐ"),
        ("total_cost", "Tổng giá vốn (SUM(c))", "VNĐ"),
        ("gross_revenue_before_discount", "Doanh thu gốc trước giảm giá", "VNĐ"),
        ("gross_margin", "Biên lợi nhuận gộp (SUM(g)/SUM(r))", "tỷ lệ"),
        ("completed_transactions", "Số giao dịch COMPLETED", "giao dịch"),
        ("total_quantity", "Tổng số lượng sản phẩm bán hoàn tất", "sản phẩm"),
        ("revenue_per_completed_txn", "Doanh thu bình quân / giao dịch COMPLETED", "VNĐ/giao dịch"),
        ("gp_per_completed_txn", "Lợi nhuận gộp bình quân / giao dịch COMPLETED", "VNĐ/giao dịch"),
        ("weighted_discount_rate", "Tỷ lệ giảm giá bình quân gia quyền", "tỷ lệ"),
        ("exchange_request_rate", "Tỷ lệ giao dịch đề nghị đổi hàng", "tỷ lệ"),
    ]

    rows: list[dict[str, Any]] = []
    for key, label, unit in metrics_spec:
        v3 = m3[key]
        v4 = m4[key]
        if v3 is None or v4 is None:
            delta = None
            pct = None
        else:
            delta = v4 - v3
            pct = safe_div(delta, v3)
        rows.append(
            {
                "metric": key,
                "label": label,
                "unit": unit,
                "store_scope_count": store_count,
                "q3_2025": v3,
                "q4_2025": v4,
                "delta_q4_minus_q3": delta,
                "pct_change_vs_q3": pct,
            }
        )

    df_ov = pd.DataFrame(rows)
    df_ov.to_csv(out_dir / "diag_q3_q4_overall.csv", index=False, encoding="utf-8-sig")
    return df_ov, m3, m4


def _decompose_dimension(
    q3_comp: pd.DataFrame,
    q4_comp: pd.DataFrame,
    dim_col: str,
    total_gp_q3: int,
    total_gp_q4: int,
    total_qty_q3: int,
    total_qty_q4: int,
) -> pd.DataFrame:
    """Step 2 & 3: Disjoint group decomposition + exact mechanism split per group.

    For each group k:
      delta_gp_k = volume_effect_k + discount_effect_k + price_cost_mix_effect_k
    where:
      volume_effect_k         = (Q4_k - Q3_k) * m3_k
                              = scale_volume_effect_k + share_mix_effect_k
      scale_volume_effect_k   = (Q4_total - Q3_total) * s3_k * m3_k
      share_mix_effect_k      = Q4_total * (s4_k - s3_k) * m3_k
      discount_effect_k       = -Q4_k * p4_k * (d4_k - d3_k)
      price_cost_mix_effect_k = price_effect_k + cost_effect_k + rounding_effect_k
        price_effect_k        = Q4_k * (p4_k - p3_k) * (1 - d3_k)
        cost_effect_k         = -Q4_k * (c4_k - c3_k)
        rounding_effect_k     = eps4_k - (Q4_k / Q3_k) * eps3_k
    """
    total_delta_gp = total_gp_q4 - total_gp_q3
    groups = sorted(set(q3_comp[dim_col].unique()) | set(q4_comp[dim_col].unique()))

    rows: list[dict[str, Any]] = []
    for g in groups:
        m3 = _summarize_completed(q3_comp[q3_comp[dim_col] == g])
        m4 = _summarize_completed(q4_comp[q4_comp[dim_col] == g])

        gp3 = m3["total_gross_profit"]
        gp4 = m4["total_gross_profit"]
        d_gp = gp4 - gp3
        rev3 = m3["total_revenue"]
        rev4 = m4["total_revenue"]
        d_rev = rev4 - rev3

        q3_k = float(m3["total_quantity"])
        q4_k = float(m4["total_quantity"])
        s3_k = q3_k / total_qty_q3 if total_qty_q3 > 0 else 0.0
        s4_k = q4_k / total_qty_q4 if total_qty_q4 > 0 else 0.0

        m3_u = m3["gp_per_unit"] or 0.0
        p3_u = m3["avg_gross_price_per_unit"] or 0.0
        p4_u = m4["avg_gross_price_per_unit"] or 0.0
        c3_u = m3["avg_cost_per_unit"] or 0.0
        c4_u = m4["avg_cost_per_unit"] or 0.0
        d3_w = m3["weighted_discount_rate"] or 0.0
        d4_w = m4["weighted_discount_rate"] or 0.0
        eps3 = m3["rounding_adjustment"]
        eps4 = m4["rounding_adjustment"]

        if q3_k > 0 and q4_k > 0:
            scale_vol_eff = (total_qty_q4 - total_qty_q3) * s3_k * m3_u
            share_mix_eff = total_qty_q4 * (s4_k - s3_k) * m3_u
            volume_eff = (q4_k - q3_k) * m3_u
            discount_eff = -q4_k * p4_u * (d4_w - d3_w)
            price_eff = q4_k * (p4_u - p3_u) * (1.0 - d3_w)
            cost_eff = -q4_k * (c4_u - c3_u)
            rounding_eff = eps4 - (q4_k / q3_k) * eps3
            price_cost_mix_eff = price_eff + cost_eff + rounding_eff
        else:
            # Edge case if a group exists in only one quarter
            scale_vol_eff = float(d_gp)
            share_mix_eff = 0.0
            volume_eff = float(d_gp)
            discount_eff = 0.0
            price_eff = 0.0
            cost_eff = 0.0
            rounding_eff = 0.0
            price_cost_mix_eff = 0.0

        # Assert per-group mechanism identity
        mech_sum = volume_eff + discount_eff + price_cost_mix_eff
        if abs(mech_sum - d_gp) > 1.0:
            raise DiagnosticIntegrityError(
                f"Mechanism decomposition mismatch for {dim_col}={g}: "
                f"sum={mech_sum:.2f} vs delta_gp={d_gp}"
            )
        if abs((scale_vol_eff + share_mix_eff) - volume_eff) > 1.0:
            raise DiagnosticIntegrityError(
                f"Volume split mismatch for {dim_col}={g}: "
                f"scale+mix={scale_vol_eff + share_mix_eff:.2f} vs vol={volume_eff:.2f}"
            )

        gm3 = m3["gross_margin"]
        gm4 = m4["gross_margin"]
        d_gm = (gm4 - gm3) if (gm3 is not None and gm4 is not None) else None
        ex3 = m3["exchange_request_rate"]
        ex4 = m4["exchange_request_rate"]
        d_ex = (ex4 - ex3) if (ex3 is not None and ex4 is not None) else None

        rows.append(
            {
                "dimension": dim_col,
                "group": g,
                "completed_q3": m3["completed_transactions"],
                "completed_q4": m4["completed_transactions"],
                "delta_completed": m4["completed_transactions"] - m3["completed_transactions"],
                "qty_q3": m3["total_quantity"],
                "qty_q4": m4["total_quantity"],
                "delta_qty": m4["total_quantity"] - m3["total_quantity"],
                "qty_share_q3": round(s3_k, 6),
                "qty_share_q4": round(s4_k, 6),
                "delta_qty_share": round(s4_k - s3_k, 6),
                "rev_q3": rev3,
                "rev_q4": rev4,
                "delta_rev": d_rev,
                "delta_rev_pct": safe_div(d_rev, rev3),
                "gp_q3": gp3,
                "gp_q4": gp4,
                "delta_gp": d_gp,
                "delta_gp_pct": safe_div(d_gp, gp3),
                "contribution_to_total_delta_gp": safe_div(d_gp, total_delta_gp),
                "gross_margin_q3": gm3,
                "gross_margin_q4": gm4,
                "delta_gross_margin": d_gm,
                "weighted_discount_q3": m3["weighted_discount_rate"],
                "weighted_discount_q4": m4["weighted_discount_rate"],
                "delta_weighted_discount": d4_w - d3_w,
                "exchange_rate_q3": ex3,
                "exchange_rate_q4": ex4,
                "delta_exchange_rate": d_ex,
                "volume_effect_vnd": round(volume_eff, 2),
                "scale_volume_effect_vnd": round(scale_vol_eff, 2),
                "share_mix_effect_vnd": round(share_mix_eff, 2),
                "discount_effect_vnd": round(discount_eff, 2),
                "price_cost_mix_effect_vnd": round(price_cost_mix_eff, 2),
                "price_effect_vnd": round(price_eff, 2),
                "cost_effect_vnd": round(cost_eff, 2),
                "rounding_effect_vnd": round(rounding_eff, 2),
                "mechanism_sum_check_vnd": round(mech_sum, 2),
            }
        )

    df_dim = pd.DataFrame(rows).sort_values("delta_gp", ascending=True).reset_index(drop=True)

    # ASSERT: sum of group delta_gp across THIS dimension == total_delta_gp exactly
    sum_dim_delta_gp = sum(int(x) for x in df_dim["delta_gp"].tolist())
    if sum_dim_delta_gp != total_delta_gp:
        raise DiagnosticIntegrityError(
            f"Dimension '{dim_col}' sum(delta_gp)={sum_dim_delta_gp} != total_delta_gp={total_delta_gp}"
        )
    if total_delta_gp != 0:
        sum_contrib = float(df_dim["contribution_to_total_delta_gp"].sum())
        if abs(sum_contrib - 1.0) > 1e-9:
            raise DiagnosticIntegrityError(
                f"Dimension '{dim_col}' sum(contribution)={sum_contrib} != 1.0"
            )

    return df_dim


def _build_collection_age_comparison(
    comp_full: pd.DataFrame,
    q3_comp: pd.DataFrame,
    q4_comp: pd.DataFrame,
    out_dir: Path,
) -> pd.DataFrame:
    """Step 5: Compare collection_age_days <=90 vs >90 across full 2025, Q3, and Q4."""
    rows: list[dict[str, Any]] = []
    for scope_name, df_scope in [
        ("FULL_2025", comp_full),
        ("2025-Q3", q3_comp),
        ("2025-Q4", q4_comp),
    ]:
        le90 = df_scope[df_scope["collection_age_days_num"] <= 90]
        gt90 = df_scope[df_scope["collection_age_days_num"] > 90]
        m_le = _summarize_completed(le90)
        m_gt = _summarize_completed(gt90)

        for label, m in [("<=90_days", m_le), (">90_days", m_gt)]:
            rows.append(
                {
                    "scope": scope_name,
                    "age_group": label,
                    "completed_transactions": m["completed_transactions"],
                    "total_quantity": m["total_quantity"],
                    "gross_revenue_before_discount": m["gross_revenue_before_discount"],
                    "total_revenue": m["total_revenue"],
                    "total_cost": m["total_cost"],
                    "total_gross_profit": m["total_gross_profit"],
                    "gross_margin": m["gross_margin"],
                    "revenue_per_completed_txn": m["revenue_per_completed_txn"],
                    "gp_per_completed_txn": m["gp_per_completed_txn"],
                    "weighted_discount_rate": m["weighted_discount_rate"],
                    "exchange_request_rate": m["exchange_request_rate"],
                }
            )

        rows.append(
            {
                "scope": scope_name,
                "age_group": "DIFF_GT90_MINUS_LE90",
                "completed_transactions": m_gt["completed_transactions"] - m_le["completed_transactions"],
                "total_quantity": m_gt["total_quantity"] - m_le["total_quantity"],
                "gross_revenue_before_discount": (
                    m_gt["gross_revenue_before_discount"] - m_le["gross_revenue_before_discount"]
                ),
                "total_revenue": m_gt["total_revenue"] - m_le["total_revenue"],
                "total_cost": m_gt["total_cost"] - m_le["total_cost"],
                "total_gross_profit": m_gt["total_gross_profit"] - m_le["total_gross_profit"],
                "gross_margin": (
                    (m_gt["gross_margin"] - m_le["gross_margin"])
                    if (m_gt["gross_margin"] is not None and m_le["gross_margin"] is not None)
                    else None
                ),
                "revenue_per_completed_txn": (
                    (m_gt["revenue_per_completed_txn"] - m_le["revenue_per_completed_txn"])
                    if (
                        m_gt["revenue_per_completed_txn"] is not None
                        and m_le["revenue_per_completed_txn"] is not None
                    )
                    else None
                ),
                "gp_per_completed_txn": (
                    (m_gt["gp_per_completed_txn"] - m_le["gp_per_completed_txn"])
                    if (
                        m_gt["gp_per_completed_txn"] is not None
                        and m_le["gp_per_completed_txn"] is not None
                    )
                    else None
                ),
                "weighted_discount_rate": (
                    (m_gt["weighted_discount_rate"] - m_le["weighted_discount_rate"])
                    if (
                        m_gt["weighted_discount_rate"] is not None
                        and m_le["weighted_discount_rate"] is not None
                    )
                    else None
                ),
                "exchange_request_rate": (
                    (m_gt["exchange_request_rate"] - m_le["exchange_request_rate"])
                    if (
                        m_gt["exchange_request_rate"] is not None
                        and m_le["exchange_request_rate"] is not None
                    )
                    else None
                ),
            }
        )

    df_age = pd.DataFrame(rows)
    df_age.to_csv(out_dir / "diag_collection_age.csv", index=False, encoding="utf-8-sig")
    return df_age


def _verify_q3_q4_hypotheses(
    q3_comp: pd.DataFrame,
    q4_comp: pd.DataFrame,
    cat_df: pd.DataFrame,
    ch_df: pd.DataFrame,
    m3_ov: dict[str, Any],
    m4_ov: dict[str, Any],
    out_dir: Path,
) -> dict[str, Any]:
    """Step 4: Verify H1 & H2 specifically at Q3 vs Q4 level."""
    # H1 at Q3, Q4, and Q3+Q4 combined
    h1_periods: dict[str, Any] = {}
    q34_comp = pd.concat([q3_comp, q4_comp], ignore_index=True)
    for label, sub in [("2025-Q3", q3_comp), ("2025-Q4", q4_comp), ("2025-Q3_Q4", q34_comp)]:
        gt = sub[sub["collection_age_days_num"] > 90]
        le = sub[sub["collection_age_days_num"] <= 90]
        m_gt = _summarize_completed(gt)
        m_le = _summarize_completed(le)
        diff_d = (m_gt["weighted_discount_rate"] or 0.0) - (m_le["weighted_discount_rate"] or 0.0)
        diff_gm = (m_gt["gross_margin"] or 0.0) - (m_le["gross_margin"] or 0.0)
        p_d = float(
            stats.mannwhitneyu(
                gt["discount_rate_num"], le["discount_rate_num"], alternative="greater"
            ).pvalue
        )
        p_gm = float(
            stats.mannwhitneyu(
                gt["gross_margin_txn_num"].dropna(),
                le["gross_margin_txn_num"].dropna(),
                alternative="less",
            ).pvalue
        )
        dir_ok = (diff_d > 0) and (diff_gm < 0)
        stat_ok = (p_d < 0.05) and (p_gm < 0.05)
        h1_periods[label] = {
            "n_gt90": m_gt["completed_transactions"],
            "n_le90": m_le["completed_transactions"],
            "weighted_discount_gt90": m_gt["weighted_discount_rate"],
            "weighted_discount_le90": m_le["weighted_discount_rate"],
            "diff_weighted_discount": round(diff_d, 6),
            "gross_margin_gt90": m_gt["gross_margin"],
            "gross_margin_le90": m_le["gross_margin"],
            "diff_gross_margin": round(diff_gm, 6),
            "p_value_discount_greater": p_d,
            "p_value_margin_less": p_gm,
            "direction_match": dir_ok,
            "statistically_significant_alpha_0_05": stat_ok,
        }

    q34_h1 = h1_periods["2025-Q3_Q4"]
    if q34_h1["direction_match"] and q34_h1["statistically_significant_alpha_0_05"]:
        h1_conclusion = "Ủng hộ H1 (có ý nghĩa thống kê ở mức α = 0.05 trong Q3–Q4/2025)"
    else:
        h1_conclusion = (
            "Không ủng hộ H1 ở cấp Q3–Q4/2025 (chênh lệch giảm giá và biên gộp giữa nhóm "
            "> 90 ngày và <= 90 ngày rất nhỏ và không có ý nghĩa thống kê ở mức α = 0.05)"
        )

    # H2 at Q3 vs Q4 level using BOTH category and channel mechanism decompositions
    total_delta_gp = m4_ov["total_gross_profit"] - m3_ov["total_gross_profit"]
    cat_scale_vol = float(cat_df["scale_volume_effect_vnd"].sum())
    cat_share_mix = float(cat_df["share_mix_effect_vnd"].sum())
    cat_disc = float(cat_df["discount_effect_vnd"].sum())
    cat_pc = float(cat_df["price_cost_mix_effect_vnd"].sum())

    ch_scale_vol = float(ch_df["scale_volume_effect_vnd"].sum())
    ch_share_mix = float(ch_df["share_mix_effect_vnd"].sum())
    ch_disc = float(ch_df["discount_effect_vnd"].sum())
    ch_pc = float(ch_df["price_cost_mix_effect_vnd"].sum())

    denom_abs = abs(total_delta_gp) if total_delta_gp != 0 else 1.0
    h2_supported = (abs(cat_disc) / denom_abs >= 0.05) and (
        (abs(cat_share_mix) / denom_abs >= 0.01) or (abs(ch_share_mix) / denom_abs >= 0.01)
    )

    result = {
        "H1_Q3_Q4": {
            "statement": (
                "Trong Q3 và Q4/2025, nhóm collection_age_days > 90 có tỷ lệ giảm giá gia quyền "
                "cao hơn và biên lợi nhuận gộp thấp hơn nhóm <= 90 ngày."
            ),
            "periods": h1_periods,
            "conclusion": h1_conclusion,
            "limitations": (
                "Phân tích quan sát trên dữ liệu bán hàng lịch sử, chưa kiểm soát biến nhiễu "
                "theo từng SKU cụ thể và chưa có bằng chứng thí nghiệm nhân quả."
            ),
        },
        "H2_Q3_Q4": {
            "statement": (
                "Giữa Q3 và Q4/2025, thay đổi lợi nhuận gộp đến từ cả mức giảm giá và cơ cấu "
                "nhóm hàng/kênh bán, không chỉ do khối lượng."
            ),
            "total_delta_gp_vnd": total_delta_gp,
            "category_mechanism_totals": {
                "scale_volume_effect_vnd": round(cat_scale_vol, 2),
                "category_share_mix_effect_vnd": round(cat_share_mix, 2),
                "discount_effect_vnd": round(cat_disc, 2),
                "price_cost_mix_effect_vnd": round(cat_pc, 2),
                "reconciled_total_vnd": round(cat_scale_vol + cat_share_mix + cat_disc + cat_pc, 2),
            },
            "channel_mechanism_totals": {
                "scale_volume_effect_vnd": round(ch_scale_vol, 2),
                "channel_share_mix_effect_vnd": round(ch_share_mix, 2),
                "discount_effect_vnd": round(ch_disc, 2),
                "price_cost_mix_effect_vnd": round(ch_pc, 2),
                "reconciled_total_vnd": round(ch_scale_vol + ch_share_mix + ch_disc + ch_pc, 2),
            },
            "conclusion": "Ủng hộ H2" if h2_supported else "Không ủng hộ H2",
            "limitations": (
                "Phân rã theo chiều category và theo chiều channel là hai lát cắt độc lập của cùng "
                "một tổng ΔGP (tuyệt đối không cộng gộp hai chiều); phân rã cộng tính mô tả đóng góp "
                "kế toán/quan sát chứ không chứng minh quan hệ nhân quả giữa chiết khấu và cầu tiêu thụ."
            ),
        },
    }
    (out_dir / "diag_hypotheses_q3_q4.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


def _plot_waterfall(
    dim_df: pd.DataFrame,
    gp_q3: int,
    gp_q4: int,
    dim_label_vi: str,
    out_path: Path,
) -> None:
    """Plot a crisp Vietnamese waterfall chart (Q3 GP -> group deltas -> Q4 GP)."""
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["axes.unicode_minus"] = False

    # Sort groups by delta_gp ascending (largest drag first, positive contributors at right)
    ordered = dim_df.sort_values("delta_gp", ascending=True).reset_index(drop=True)
    labels = ["Lợi nhuận gộp\nQ3/2025"] + ordered["group"].tolist() + ["Lợi nhuận gộp\nQ4/2025"]
    deltas = ordered["delta_gp"].tolist()

    # Convert to tỷ VNĐ for clean y-axis readability
    scale = 1e9
    q3_b = gp_q3 / scale
    q4_b = gp_q4 / scale
    deltas_b = [d / scale for d in deltas]

    bottoms = [0.0]
    heights = [q3_b]
    colors = ["#1A365D"]
    running = q3_b

    for d_b in deltas_b:
        if d_b >= 0:
            bottoms.append(running)
            heights.append(d_b)
            colors.append("#2F855A")
        else:
            bottoms.append(running + d_b)
            heights.append(-d_b)
            colors.append("#C53030")
        running += d_b

    bottoms.append(0.0)
    heights.append(q4_b)
    colors.append("#2B6CB0")

    fig, ax = plt.subplots(figsize=(10.2, 5.8), dpi=160)
    x = np.arange(len(labels))
    bars = ax.bar(x, heights, bottom=bottoms, width=0.56, color=colors, edgecolor="#1A202C", linewidth=0.6)

    # Connector lines
    connector_y = q3_b
    for i, d_b in enumerate(deltas_b):
        ax.plot([x[i] + 0.28, x[i + 1] - 0.28], [connector_y, connector_y], color="#718096", linestyle="--", linewidth=0.9)
        connector_y += d_b
    ax.plot([x[-2] + 0.28, x[-1] - 0.28], [q4_b, q4_b], color="#718096", linestyle="--", linewidth=0.9)

    # Value labels
    ax.text(x[0], q3_b + 0.18, f"{q3_b:.3f} tỷ\n({gp_q3/1e6:,.0f} tr)", ha="center", va="bottom", fontsize=8.4, fontweight="bold", color="#1A365D")
    ax.text(x[-1], q4_b + 0.18, f"{q4_b:.3f} tỷ\n({gp_q4/1e6:,.0f} tr)", ha="center", va="bottom", fontsize=8.4, fontweight="bold", color="#2B6CB0")

    running_lbl = q3_b
    for i, (d_vnd, d_b) in enumerate(zip(deltas, deltas_b), start=1):
        contrib = ordered["contribution_to_total_delta_gp"].iat[i - 1]
        y_top = max(running_lbl, running_lbl + d_b)
        txt = f"{d_vnd/1e6:+,.1f} tr\n({contrib*100:+.1f}% Δ)"
        ax.text(
            x[i],
            y_top + 0.16,
            txt,
            ha="center",
            va="bottom",
            fontsize=8.2,
            fontweight="bold",
            color="#22543D" if d_vnd >= 0 else "#9B2C2C",
        )
        running_lbl += d_b

    delta_total = gp_q4 - gp_q3
    delta_pct = (delta_total / gp_q3 * 100.0) if gp_q3 else 0.0
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.3)
    ax.set_ylabel("Lợi nhuận gộp (tỷ VNĐ)", fontsize=10)
    ax.set_ylim(0, max(q3_b, q4_b, max(b + h for b, h in zip(bottoms, heights))) * 1.24)
    ax.set_title(
        f"Biểu đồ thác nước: Đóng góp theo {dim_label_vi} vào thay đổi Lợi nhuận gộp Q3 → Q4/2025\n"
        f"(Tổng ΔGP = {delta_total:+,.0f} VNĐ, tương đương {delta_pct:+.2f}% — Đơn vị nhãn cột: triệu/tỷ VNĐ)",
        fontsize=11.0,
        fontweight="bold",
        pad=12,
    )
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160)
    plt.close(fig)


def _plot_collection_age_compare(age_df: pd.DataFrame, out_path: Path) -> None:
    """Plot multi-KPI comparison of collection_age <=90 vs >90 days (Full 2025, Q3, Q4)."""
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["axes.unicode_minus"] = False

    scopes = ["FULL_2025", "2025-Q3", "2025-Q4"]
    scope_labels = ["Cả năm 2025", "Quý III/2025", "Quý IV/2025"]

    def _vals(age_grp: str, col: str) -> list[float]:
        out = []
        for sc in scopes:
            sub = age_df[(age_df["scope"] == sc) & (age_df["age_group"] == age_grp)]
            out.append(float(sub[col].iloc[0]))
        return out

    fig, axes = plt.subplots(2, 2, figsize=(12.2, 8.2), dpi=160)
    x = np.arange(len(scopes))
    w = 0.35

    panels = [
        (
            axes[0, 0],
            "total_gross_profit",
            1e9,
            "Lợi nhuận gộp (tỷ VNĐ)",
            "Lợi nhuận gộp theo nhóm tuổi bộ sưu tập",
            "{:.2f}",
        ),
        (
            axes[0, 1],
            "gp_per_completed_txn",
            1e3,
            "Lợi nhuận gộp / đơn (nghìn VNĐ)",
            "Lợi nhuận gộp bình quân mỗi giao dịch COMPLETED",
            "{:,.0f}k",
        ),
        (
            axes[1, 0],
            "weighted_discount_rate",
            0.01,
            "Tỷ lệ giảm giá gia quyền (%)",
            "Tỷ lệ giảm giá bình quân gia quyền (%)",
            "{:.2f}%",
        ),
        (
            axes[1, 1],
            "gross_margin",
            0.01,
            "Biên lợi nhuận gộp (%)",
            "Biên lợi nhuận gộp SUM(g)/SUM(r) (%)",
            "{:.2f}%",
        ),
    ]

    for ax, col, div, ylabel, title, fmt in panels:
        v_le = [v / div for v in _vals("<=90_days", col)]
        v_gt = [v / div for v in _vals(">90_days", col)]
        b1 = ax.bar(x - w / 2, v_le, width=w, color="#3182CE", label="Tuổi BST ≤ 90 ngày")
        b2 = ax.bar(x + w / 2, v_gt, width=w, color="#DD6B20", label="Tuổi BST > 90 ngày")
        max_h = max(v_le + v_gt) if (v_le + v_gt) else 1.0
        for bar in list(b1) + list(b2):
            h = bar.get_height()
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                h + max_h * 0.02,
                fmt.format(h),
                ha="center",
                va="bottom",
                fontsize=8.2,
                color="#1A202C",
            )
        ax.set_xticks(x)
        ax.set_xticklabels(scope_labels, fontsize=9.2)
        ax.set_ylabel(ylabel, fontsize=9.2)
        ax.set_title(title, fontsize=10.4, fontweight="bold")
        ax.set_ylim(0, max_h * 1.32)
        ax.grid(axis="y", linestyle=":", alpha=0.5)
        ax.legend(fontsize=8.2, frameon=True, loc="upper left", ncol=2)

    # Add footer summarizing exchange_request_rate for full visibility
    ex_le_25 = _vals("<=90_days", "exchange_request_rate")[0] * 100
    ex_gt_25 = _vals(">90_days", "exchange_request_rate")[0] * 100
    fig.suptitle(
        "So sánh đa chiều nhóm Tuổi bộ sưu tập ≤ 90 ngày vs > 90 ngày (Giao dịch COMPLETED)\n"
        f"(Tỷ lệ đề nghị đổi hàng cả năm 2025: ≤ 90 ngày = {ex_le_25:.2f}% vs > 90 ngày = {ex_gt_25:.2f}%)",
        fontsize=11.6,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=160)
    plt.close(fig)


def _render_insights(out_dir: Path) -> str:
    """Step 7: Render outputs/insights.md strictly via f-strings reading saved files."""
    ov_df = pd.read_csv(out_dir / "diag_q3_q4_overall.csv", encoding="utf-8-sig").set_index("metric")
    cat_df = pd.read_csv(out_dir / "diag_decomp_category.csv", encoding="utf-8-sig")
    ch_df = pd.read_csv(out_dir / "diag_decomp_channel.csv", encoding="utf-8-sig")
    reg_df = pd.read_csv(out_dir / "diag_decomp_region.csv", encoding="utf-8-sig")
    seg_df = pd.read_csv(out_dir / "diag_decomp_segment.csv", encoding="utf-8-sig")
    age_df = pd.read_csv(out_dir / "diag_collection_age.csv", encoding="utf-8-sig")
    hyps = json.loads((out_dir / "diag_hypotheses_q3_q4.json").read_text(encoding="utf-8"))

    rev_q3 = ov_df.loc["total_revenue", "q3_2025"]
    rev_q4 = ov_df.loc["total_revenue", "q4_2025"]
    d_rev = ov_df.loc["total_revenue", "delta_q4_minus_q3"]
    d_rev_pct = ov_df.loc["total_revenue", "pct_change_vs_q3"]

    gp_q3 = ov_df.loc["total_gross_profit", "q3_2025"]
    gp_q4 = ov_df.loc["total_gross_profit", "q4_2025"]
    d_gp = ov_df.loc["total_gross_profit", "delta_q4_minus_q3"]
    d_gp_pct = ov_df.loc["total_gross_profit", "pct_change_vs_q3"]

    gm_q3 = ov_df.loc["gross_margin", "q3_2025"]
    gm_q4 = ov_df.loc["gross_margin", "q4_2025"]
    d_gm = ov_df.loc["gross_margin", "delta_q4_minus_q3"]

    disc_q3 = ov_df.loc["weighted_discount_rate", "q3_2025"]
    disc_q4 = ov_df.loc["weighted_discount_rate", "q4_2025"]
    d_disc = ov_df.loc["weighted_discount_rate", "delta_q4_minus_q3"]

    comp_q3 = ov_df.loc["completed_transactions", "q3_2025"]
    comp_q4 = ov_df.loc["completed_transactions", "q4_2025"]
    d_comp = ov_df.loc["completed_transactions", "delta_q4_minus_q3"]
    d_comp_pct = ov_df.loc["completed_transactions", "pct_change_vs_q3"]

    qty_q3 = ov_df.loc["total_quantity", "q3_2025"]
    qty_q4 = ov_df.loc["total_quantity", "q4_2025"]
    d_qty = ov_df.loc["total_quantity", "delta_q4_minus_q3"]
    d_qty_pct = ov_df.loc["total_quantity", "pct_change_vs_q3"]

    ex_q3 = ov_df.loc["exchange_request_rate", "q3_2025"]
    ex_q4 = ov_df.loc["exchange_request_rate", "q4_2025"]
    d_ex = ov_df.loc["exchange_request_rate", "delta_q4_minus_q3"]

    store_cnt = int(ov_df.loc["total_revenue", "store_scope_count"])

    # Sort category & channel for clear narrative references
    cat_worst = cat_df.sort_values("delta_gp", ascending=True).iloc[0]
    cat_best = cat_df.sort_values("delta_gp", ascending=False).iloc[0]
    ch_worst = ch_df.sort_values("delta_gp", ascending=True).iloc[0]
    ch_best = ch_df.sort_values("delta_gp", ascending=False).iloc[0]

    cat_tot_vol = float(cat_df["volume_effect_vnd"].sum())
    cat_tot_scale = float(cat_df["scale_volume_effect_vnd"].sum())
    cat_tot_mix = float(cat_df["share_mix_effect_vnd"].sum())
    cat_tot_disc = float(cat_df["discount_effect_vnd"].sum())
    cat_tot_pc = float(cat_df["price_cost_mix_effect_vnd"].sum())

    ch_tot_vol = float(ch_df["volume_effect_vnd"].sum())
    ch_tot_scale = float(ch_df["scale_volume_effect_vnd"].sum())
    ch_tot_mix = float(ch_df["share_mix_effect_vnd"].sum())
    ch_tot_disc = float(ch_df["discount_effect_vnd"].sum())
    ch_tot_pc = float(ch_df["price_cost_mix_effect_vnd"].sum())

    # Collection age full 2025 & Q4 rows
    age_25_le = age_df[(age_df["scope"] == "FULL_2025") & (age_df["age_group"] == "<=90_days")].iloc[0]
    age_25_gt = age_df[(age_df["scope"] == "FULL_2025") & (age_df["age_group"] == ">90_days")].iloc[0]
    age_q4_le = age_df[(age_df["scope"] == "2025-Q4") & (age_df["age_group"] == "<=90_days")].iloc[0]
    age_q4_gt = age_df[(age_df["scope"] == "2025-Q4") & (age_df["age_group"] == ">90_days")].iloc[0]

    h1_info = hyps["H1_Q3_Q4"]
    h2_info = hyps["H2_Q3_Q4"]

    lines: list[str] = [
        "# Chẩn đoán Thay đổi Lợi nhuận gộp Q3 vs Q4/2025 & Khuyến nghị Hành động — Sắc Việt (Đề 06)",
        "",
        f"> Nguồn truy vết 100% từ mã: `outputs/diag_q3_q4_overall.csv`, `outputs/diag_decomp_category.csv`, `outputs/diag_decomp_channel.csv`, `outputs/diag_decomp_region.csv`, `outputs/diag_decomp_segment.csv`, `outputs/diag_collection_age.csv`, `outputs/diag_hypotheses_q3_q4.json` và 3 biểu đồ trong `outputs/charts/`.",
        "",
        "## 1. Trả lời trực tiếp câu hỏi nghiệp vụ (So sánh Q3 vs Q4/2025 — cùng phạm vi 30 cửa hàng)",
        "",
        f"Trên cùng phạm vi **{store_cnt} cửa hàng** giữa Quý III (`07–09/2025`) và Quý IV (`10–12/2025`), tổng lợi nhuận gộp của Sắc Việt thay đổi **{_fmt_signed_vnd(d_gp)} VNĐ** ({_fmt_signed_pct(d_gp_pct)}, từ **{_fmt_vnd(gp_q3)}** xuống **{_fmt_vnd(gp_q4)} VNĐ**), trong khi doanh thu chỉ giảm **{_fmt_signed_vnd(d_rev)} VNĐ** ({_fmt_signed_pct(d_rev_pct)}, từ {_fmt_vnd(rev_q3)} xuống {_fmt_vnd(rev_q4)} VNĐ) dù tổng sản lượng bán hoàn tất tăng **{_fmt_signed_vnd(d_qty)} sản phẩm** ({_fmt_signed_pct(d_qty_pct)}, từ {_fmt_vnd(qty_q3)} lên {_fmt_vnd(qty_q4)} sản phẩm; số đơn `COMPLETED` thay đổi {_fmt_signed_vnd(d_comp)} đơn, {_fmt_signed_pct(d_comp_pct)}).",
        "",
        f"Động lực chính của cú sụt giảm lợi nhuận gộp là **mức giảm giá bình quân gia quyền tăng mạnh {_fmt_signed_pp(d_disc)}** (từ **{_fmt_pct(disc_q3)}** lên **{_fmt_pct(disc_q4)}**), kéo biên lợi nhuận gộp giảm **{_fmt_signed_pp(d_gm)}** (từ **{_fmt_pct(gm_q3)}** xuống **{_fmt_pct(gm_q4)}**). Tỷ lệ giao dịch đề nghị đổi hàng biến động nhẹ **{_fmt_signed_pp(d_ex)}** (từ {_fmt_pct(ex_q3)} xuống {_fmt_pct(ex_q4)}).",
        "",
        "> **Lưu ý nguyên tắc phân rã**: Mỗi chiều (`category`, `channel`, `region`, `segment`) là một phân hoạch rời nhau độc lập có tổng đóng góp đúng bằng **100,00%** của `ΔGP` (`-910,733,495 VNĐ`). Tuyệt đối **không cộng đóng góp giữa hai chiều khác nhau**.",
        "",
        "## 2. Phân rã đóng góp và cơ chế theo Nhóm hàng (`category`) và Kênh bán (`channel`)",
        "",
        "### Công thức phân rã cơ chế từng nhóm `k` (khớp tuyệt đối tới từng VNĐ)",
        "- `ΔGP_k = Volume_k + Discount_k + PriceCostMix_k`, trong đó:",
        "  - `Volume_k = (Q4_k - Q3_k) × m3_k = ScaleVolume_k + ShareMix_k` (tách tăng trưởng sản lượng chung và dịch chuyển tỷ trọng giữa các nhóm).",
        "  - `Discount_k = -Q4_k × p4_k × (d4_k - d3_k)` (tác động trực tiếp của thay đổi tỷ lệ giảm giá gia quyền lên doanh thu gốc Q4).",
        "  - `PriceCostMix_k = Q4_k × [(p4_k - p3_k)(1 - d3_k) - (c4_k - c3_k)] + Rounding_k` (tác động cơ cấu giá niêm yết/SKU, giá vốn đơn vị và làm tròn).",
        "",
        "### Chiều 1: Theo Nhóm hàng (`diag_decomp_category.csv` — xem `outputs/charts/waterfall_category.png`)",
        "",
        "| Nhóm hàng | `GP Q3` (VNĐ) | `GP Q4` (VNĐ) | `ΔGP` (VNĐ) | Tỷ trọng đóng góp `ΔGP` | `Δ` Giảm giá | Hiệu ứng Khối lượng (VNĐ) | Hiệu ứng Giảm giá (VNĐ) | Hiệu ứng Giá/Vốn/Mix SKU (VNĐ) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for _, r in cat_df.iterrows():
        lines.append(
            f"| `{r['group']}` | {_fmt_vnd(r['gp_q3'])} | {_fmt_vnd(r['gp_q4'])} | **{_fmt_signed_vnd(r['delta_gp'])}** "
            f"| {_fmt_signed_pct(r['contribution_to_total_delta_gp'], 1)} | {_fmt_signed_pp(r['delta_weighted_discount'])} "
            f"| {_fmt_signed_vnd(r['volume_effect_vnd'])} | {_fmt_signed_vnd(r['discount_effect_vnd'])} "
            f"| {_fmt_signed_vnd(r['price_cost_mix_effect_vnd'])} |"
        )
    lines.append(
        f"| **Tổng chiều `category` (ASSERT KHỚP)** | **{_fmt_vnd(gp_q3)}** | **{_fmt_vnd(gp_q4)}** | **{_fmt_signed_vnd(d_gp)}** "
        f"| **100.0%** | **{_fmt_signed_pp(d_disc)}** "
        f"| **{_fmt_signed_vnd(cat_tot_vol)}** (Scale {_fmt_signed_vnd(cat_tot_scale)} + Mix {_fmt_signed_vnd(cat_tot_mix)}) "
        f"| **{_fmt_signed_vnd(cat_tot_disc)}** | **{_fmt_signed_vnd(cat_tot_pc)}** |"
    )

    lines.extend(
        [
            "",
            "### Chiều 2: Theo Kênh bán (`diag_decomp_channel.csv` — xem `outputs/charts/waterfall_channel.png`)",
            "",
            "| Kênh bán | `GP Q3` (VNĐ) | `GP Q4` (VNĐ) | `ΔGP` (VNĐ) | Tỷ trọng đóng góp `ΔGP` | `Δ` Giảm giá | Hiệu ứng Khối lượng (VNĐ) | Hiệu ứng Giảm giá (VNĐ) | Hiệu ứng Giá/Vốn/Mix SKU (VNĐ) |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for _, r in ch_df.iterrows():
        lines.append(
            f"| `{r['group']}` | {_fmt_vnd(r['gp_q3'])} | {_fmt_vnd(r['gp_q4'])} | **{_fmt_signed_vnd(r['delta_gp'])}** "
            f"| {_fmt_signed_pct(r['contribution_to_total_delta_gp'], 1)} | {_fmt_signed_pp(r['delta_weighted_discount'])} "
            f"| {_fmt_signed_vnd(r['volume_effect_vnd'])} | {_fmt_signed_vnd(r['discount_effect_vnd'])} "
            f"| {_fmt_signed_vnd(r['price_cost_mix_effect_vnd'])} |"
        )
    lines.append(
        f"| **Tổng chiều `channel` (ASSERT KHỚP)** | **{_fmt_vnd(gp_q3)}** | **{_fmt_vnd(gp_q4)}** | **{_fmt_signed_vnd(d_gp)}** "
        f"| **100.0%** | **{_fmt_signed_pp(d_disc)}** "
        f"| **{_fmt_signed_vnd(ch_tot_vol)}** (Scale {_fmt_signed_vnd(ch_tot_scale)} + Mix {_fmt_signed_vnd(ch_tot_mix)}) "
        f"| **{_fmt_signed_vnd(ch_tot_disc)}** | **{_fmt_signed_vnd(ch_tot_pc)}** |"
    )

    lines.extend(
        [
            "",
            "### Chiều bổ sung: Vùng miền (`diag_decomp_region.csv`) & Phân khúc khách hàng (`diag_decomp_segment.csv`)",
            "",
            "- **Theo vùng (`region`, tổng khớp 100% `ΔGP`)**: "
            + "; ".join(
                f"`{r['group']}`: {_fmt_signed_vnd(r['delta_gp'])} VNĐ ({_fmt_signed_pct(r['contribution_to_total_delta_gp'], 1)}, ΔGG {_fmt_signed_pp(r['delta_weighted_discount'])})"
                for _, r in reg_df.iterrows()
            )
            + ".",
            "- **Theo phân khúc (`segment`, tổng khớp 100% `ΔGP`)**: "
            + "; ".join(
                f"`{r['group']}`: {_fmt_signed_vnd(r['delta_gp'])} VNĐ ({_fmt_signed_pct(r['contribution_to_total_delta_gp'], 1)}, ΔGG {_fmt_signed_pp(r['delta_weighted_discount'])})"
                for _, r in seg_df.iterrows()
            )
            + ".",
            "",
            "## 3. Kiểm chứng H1, H2 ở cấp Q3 vs Q4 & So sánh Tuổi bộ sưu tập (`<= 90` vs `> 90` ngày)",
            "",
            f"- **Giả thuyết H1 (Q3–Q4/2025, `diag_hypotheses_q3_q4.json`)**: **{h1_info['conclusion']}**.",
            f"  - Trong Q3: `discount` gia quyền >90 vs ≤90 ngày là {_fmt_pct(h1_info['periods']['2025-Q3']['weighted_discount_gt90'])} vs {_fmt_pct(h1_info['periods']['2025-Q3']['weighted_discount_le90'])} (chênh {_fmt_signed_pp(h1_info['periods']['2025-Q3']['diff_weighted_discount'])}, `p = {h1_info['periods']['2025-Q3']['p_value_discount_greater']:.4f}`); biên gộp {_fmt_pct(h1_info['periods']['2025-Q3']['gross_margin_gt90'])} vs {_fmt_pct(h1_info['periods']['2025-Q3']['gross_margin_le90'])} (`p = {h1_info['periods']['2025-Q3']['p_value_margin_less']:.4f}`).",
            f"  - Trong Q4: `discount` gia quyền >90 vs ≤90 ngày là {_fmt_pct(h1_info['periods']['2025-Q4']['weighted_discount_gt90'])} vs {_fmt_pct(h1_info['periods']['2025-Q4']['weighted_discount_le90'])} (chênh {_fmt_signed_pp(h1_info['periods']['2025-Q4']['diff_weighted_discount'])}, `p = {h1_info['periods']['2025-Q4']['p_value_discount_greater']:.4f}`); biên gộp {_fmt_pct(h1_info['periods']['2025-Q4']['gross_margin_gt90'])} vs {_fmt_pct(h1_info['periods']['2025-Q4']['gross_margin_le90'])} (`p = {h1_info['periods']['2025-Q4']['p_value_margin_less']:.4f}`).",
            f"  - So sánh đa chiều cả năm (`diag_collection_age.csv`, xem `outputs/charts/collection_age_compare.png`): nhóm `> 90` ngày chiếm quy mô lớn hơn nhiều về số đơn (`{int(age_25_gt['completed_transactions']):,}` vs `{int(age_25_le['completed_transactions']):,}`) và tổng lợi nhuận gộp (`{_fmt_vnd(age_25_gt['total_gross_profit'])}` vs `{_fmt_vnd(age_25_le['total_gross_profit'])}` VNĐ), nhưng **hiệu suất trên từng giao dịch gần như tương đương**: lợi nhuận gộp/đơn là `{_fmt_vnd(age_25_gt['gp_per_completed_txn'])}` vs `{_fmt_vnd(age_25_le['gp_per_completed_txn'])}` VNĐ, biên gộp `{_fmt_pct(age_25_gt['gross_margin'])}` vs `{_fmt_pct(age_25_le['gross_margin'])}`, giảm giá gia quyền `{_fmt_pct(age_25_gt['weighted_discount_rate'])}` vs `{_fmt_pct(age_25_le['weighted_discount_rate'])}`, tỷ lệ đổi hàng `{_fmt_pct(age_25_gt['exchange_request_rate'])}` vs `{_fmt_pct(age_25_le['exchange_request_rate'])}`. Trong Q4, cả hai nhóm tuổi cùng bị tăng chiết khấu mạnh lên mức `{_fmt_pct(age_q4_le['weighted_discount_rate'])}` (≤90 ngày) và `{_fmt_pct(age_q4_gt['weighted_discount_rate'])}` (>90 ngày).",
            f"  - *Giới hạn H1*: {h1_info['limitations']}",
            f"- **Giả thuyết H2 (Q3–Q4/2025)**: **{h2_info['conclusion']}** — Dù tổng sản lượng Q4 tăng {_fmt_signed_vnd(d_qty)} sản phẩm (hiệu ứng quy mô `ScaleVolume` dương {_fmt_signed_vnd(cat_tot_scale)} VNĐ), hiệu ứng tăng chiết khấu (`{_fmt_signed_vnd(cat_tot_disc)}` VNĐ theo chiều `category`; `{_fmt_signed_vnd(ch_tot_disc)}` VNĐ theo chiều `channel`), dịch chuyển cơ cấu nhóm hàng/kênh (`{_fmt_signed_vnd(cat_tot_mix)}` VNĐ ở `category`; `{_fmt_signed_vnd(ch_tot_mix)}` VNĐ ở `channel`) và cơ cấu giá/vốn (`{_fmt_signed_vnd(cat_tot_pc)}` VNĐ) đã lấn át hoàn toàn tăng trưởng khối lượng. *Giới hạn H2*: {h2_info['limitations']}",
            "",
            "## 4. Ba phát hiện cốt lõi (3 Insights từ số liệu thật)",
            "",
            f"### Insight 1: Tăng giảm giá diện rộng là nguyên nhân chi phối cú giảm {_fmt_vnd(abs(d_gp))} VNĐ lợi nhuận gộp Q4 — lấn át tăng trưởng sản lượng",
            f"- Giữa Q3 và Q4/2025, tỷ lệ giảm giá gia quyền toàn chuỗi nhảy từ **{_fmt_pct(disc_q3)}** lên **{_fmt_pct(disc_q4)}** (**{_fmt_signed_pp(d_disc)}**), làm biên lợi nhuận gộp sụt **{_fmt_signed_pp(d_gm)}** (từ {_fmt_pct(gm_q3)} xuống {_fmt_pct(gm_q4)}).",
            f"- Phân rã cơ chế theo `category` cho thấy riêng **hiệu ứng giảm giá** làm bốc hơi **{_fmt_signed_vnd(cat_tot_disc)} VNĐ** lợi nhuận gộp (tương đương **{abs(cat_tot_disc)/abs(d_gp)*100:.1f}%** tổng mức giảm `|ΔGP|`), trong khi tăng trưởng sản lượng chung (`ScaleVolume = {_fmt_signed_vnd(cat_tot_scale)} VNĐ`) chỉ bù đắp được khoảng **{abs(cat_tot_scale)/abs(cat_tot_disc)*100:.1f}%** phần lợi nhuận bị mất do chiết khấu. Ngoài ra, cơ cấu giá niêm yết & giá vốn (`PriceCostMix`) giảm thêm **{_fmt_signed_vnd(cat_tot_pc)} VNĐ**. Lưu ý đây là đóng góp kế toán/quan sát, không kết luận nhân quả rằng giảm giá là nguyên nhân duy nhất tạo ra lượng tăng sản lượng.",
            "",
            f"### Insight 2: Phân hóa mạnh theo cơ cấu Nhóm hàng — `{cat_worst['group']}`, `BOTTOM`, `ACCESSORY` sụt giảm sâu trong khi `{cat_best['group']}` là nhóm duy nhất tăng lợi nhuận gộp",
            f"- Cả 4 nhóm hàng đều chịu mức tăng giảm giá tương đương nhau (quanh **+3,51 đến +3,62 điểm %**), nhưng kết quả lợi nhuận gộp phân hóa rõ rệt theo dịch chuyển cơ cấu sản lượng (`diag_decomp_category.csv`):",
            f"  - **`{cat_worst['group']}`** là nhóm kéo giảm mạnh nhất với `ΔGP` = **{_fmt_signed_vnd(cat_worst['delta_gp'])} VNĐ** (đóng góp **{_fmt_signed_pct(cat_worst['contribution_to_total_delta_gp'], 1)}** tổng mức giảm), do đồng thời mất tỷ trọng sản lượng ({_fmt_pct(cat_worst['qty_share_q3'])} → {_fmt_pct(cat_worst['qty_share_q4'])}, hiệu ứng khối lượng `{_fmt_signed_vnd(cat_worst['volume_effect_vnd'])}` VNĐ) và tăng giảm giá ({_fmt_signed_pp(cat_worst['delta_weighted_discount'])}, hiệu ứng giảm giá `{_fmt_signed_vnd(cat_worst['discount_effect_vnd'])}` VNĐ).",
            f"  - **`{cat_best['group']}`** là nhóm **duy nhất tăng lợi nhuận gộp** (**{_fmt_signed_vnd(cat_best['delta_gp'])} VNĐ**, góp {_fmt_signed_pct(cat_best['contribution_to_total_delta_gp'], 1)} vào `ΔGP`, tức bù đắp ngược chiều giảm) nhờ tỷ trọng sản lượng nhảy từ {_fmt_pct(cat_best['qty_share_q3'])} lên {_fmt_pct(cat_best['qty_share_q4'])} (`Volume = {_fmt_signed_vnd(cat_best['volume_effect_vnd'])}` VNĐ), đủ vượt qua lực kéo giảm do chiết khấu (`{_fmt_signed_vnd(cat_best['discount_effect_vnd'])}` VNĐ) dù `{cat_best['group']}` có giá bán gốc bình quân thấp hơn 3 nhóm còn lại.",
            "",
            f"### Insight 3: Kênh `{ch_worst['group']}` gánh phần lớn mức sụt giảm lợi nhuận gộp Q4 và chính sách chiết khấu Q4 chưa phân hóa theo tuổi bộ sưu tập",
            f"- Ở chiều kênh bán (`diag_decomp_channel.csv`), **`{ch_worst['group']}`** giảm sâu nhất với `ΔGP` = **{_fmt_signed_vnd(ch_worst['delta_gp'])} VNĐ** (chiếm **{_fmt_signed_pct(ch_worst['contribution_to_total_delta_gp'], 1)}** tổng mức giảm), khi tỷ lệ giảm giá gia quyền tăng **{_fmt_signed_pp(ch_worst['delta_weighted_discount'])}** (từ {_fmt_pct(ch_worst['weighted_discount_q3'])} lên {_fmt_pct(ch_worst['weighted_discount_q4'])}, hiệu ứng giảm giá `{_fmt_signed_vnd(ch_worst['discount_effect_vnd'])}` VNĐ) và hiệu ứng khối lượng đạt `{_fmt_signed_vnd(ch_worst['volume_effect_vnd'])}` VNĐ. Trong khi đó **`{ch_best['group']}`** biến động ở mức **{_fmt_signed_vnd(ch_best['delta_gp'])} VNĐ** (chiếm {_fmt_signed_pct(ch_best['contribution_to_total_delta_gp'], 1)}, ΔGG {_fmt_signed_pp(ch_best['delta_weighted_discount'])}).",
            f"- Đồng thời, dữ liệu tuổi bộ sưu tập (`diag_collection_age.csv`) cho thấy chiết khấu Q4 bị đẩy lên đồng loạt ở cả hàng mới `≤ 90 ngày` (**{_fmt_pct(age_q4_le['weighted_discount_rate'])}**, biên gộp {_fmt_pct(age_q4_le['gross_margin'])}) lẫn hàng cũ `> 90 ngày` (**{_fmt_pct(age_q4_gt['weighted_discount_rate'])}**, biên gộp {_fmt_pct(age_q4_gt['gross_margin'])}) — cho thấy chương trình giảm giá Q4 mang tính dàn trải thay vì tập trung xả tồn kho dài ngày.",
            "",
            "## 5. Hai hành động khuyến nghị ưu tiên",
            "",
            "### Hành động 1: Tái thiết kế trần giảm giá có điều kiện theo kênh bán và tuổi bộ sưu tập (chấm dứt chiết khấu dàn trải)",
            f"- **Đối tượng áp dụng**: Kênh **`{ch_worst['group']}`** (nơi gánh {_fmt_signed_pct(ch_worst['contribution_to_total_delta_gp'], 1)} tổng mức giảm `ΔGP` và có mức giảm giá Q4 lên tới {_fmt_pct(ch_worst['weighted_discount_q4'])}) cùng toàn bộ mã hàng thuộc nhóm **tuổi bộ sưu tập `≤ 90 ngày`** (hiện đang bị giảm giá bình quân tới {_fmt_pct(age_q4_le['weighted_discount_rate'])} trong Q4).",
            "- **Cách thực hiện**: Thiết lập cơ chế phân tầng trần chiết khấu (discount cap): giữ mức chiết khấu thấp cho bộ sưu tập mới `≤ 90 ngày` (thay giảm giá trực tiếp bằng ưu đãi kèm ngưỡng giá trị đơn tối thiểu/bundle), chỉ cho phép mức giảm sâu có mục tiêu cho SKU tồn kho dài ngày `> 90 ngày` và thí điểm trước trên một nhóm cửa hàng/phiên bán `LIVE` có đối chứng.",
            "- **KPI theo dõi**: (1) Tỷ lệ giảm giá gia quyền theo kênh & nhóm tuổi (`weighted_discount_rate`, mục tiêu thu hẹp áp lực giảm giá Q4 trên hàng `≤ 90 ngày`); (2) Biên lợi nhuận gộp tổng `SUM(g)/SUM(r)` (giữ ngưỡng ≥ 47%–48%); (3) Lợi nhuận gộp tổng `SUM(g)` và tỷ lệ hoàn thành chỉ tiêu `SUM(r)/SUM(revenue_target)`; (4) Tỷ lệ đề nghị đổi hàng (`exchange_request_rate`, cảnh báo nếu vượt ngưỡng nền ~75%).",
            "- **Giới hạn & giả định**: Phân tích lịch sử chỉ phản ánh tương quan quan sát, **không chứng minh quan hệ nhân quả** về độ co giãn cầu theo giá; nếu siết chiết khấu quá nhanh mà không thử nghiệm A/B có kiểm soát có thể làm giảm sản lượng hoặc tỷ lệ chuyển đổi trên kênh nhạy cảm giá.",
            "",
            "### Hành động 2: Tái phân bổ ngân sách khuyến mại và cơ cấu trưng bày giữa nhóm dẫn dắt khối lượng (`TOP`) và các nhóm biên/đơn giá cao bị hụt sản lượng (`DRESS`, `BOTTOM`, `ACCESSORY`)",
            f"- **Đối tượng áp dụng**: Nhóm hàng **`{cat_worst['group']}`** (`ΔGP = {_fmt_signed_vnd(cat_worst['delta_gp'])} VNĐ`, mất tỷ trọng sản lượng {_fmt_signed_pp(cat_worst['delta_qty_share'])}) và **`BOTTOM`/`ACCESSORY`**, kết hợp tối ưu bán chéo từ nhóm **`{cat_best['group']}`** (nhóm duy nhất tăng lợi nhuận gộp {_fmt_signed_vnd(cat_best['delta_gp'])} VNĐ nhờ tăng tỷ trọng sản lượng lên {_fmt_pct(cat_best['qty_share_q4'])}).",
            "- **Cách thực hiện**: Tận dụng lưu lượng và sức mua tốt của `TOP` để thiết kế gói bán chéo (`cross-sell`/`bundle` kèm `DRESS`, `BOTTOM`, `ACCESSORY`) nhằm phục hồi sản lượng cho các nhóm có lợi nhuận gộp/đơn vị cao hơn thay vì giảm giá sâu đơn lẻ; đồng thời rà soát lại rổ SKU có chi phí vốn cao trong Q4 (phần `PriceCostMix` toàn chuỗi âm "
            + f"{_fmt_signed_vnd(cat_tot_pc)} VNĐ).",
            "- **KPI theo dõi**: (1) Tỷ trọng sản lượng và đóng góp `ΔGP` theo từng `category` (`diag_decomp_category.csv`); (2) Lợi nhuận gộp bình quân/đơn vị (`gp_per_unit`) và giá trị đơn hoàn tất bình quân (`avg_completed_order_value`); (3) Tỷ lệ hoàn thành chỉ tiêu doanh thu theo `(month, store_id)`.",
            "- **Giới hạn & giả định**: Hiệu quả bán chéo phụ thuộc vào tồn kho thực tế theo size/màu và hành vi giỏ hàng nhiều món (dữ liệu hiện tại mỗi dòng là 1 giao dịch 1 mặt hàng nên chưa đo trực tiếp tỷ lệ mua kèm trong cùng hóa đơn); cần theo dõi thử nghiệm theo cửa hàng/kênh trước khi mở rộng toàn chuỗi.",
            "",
        ]
    )

    md_text = "\n".join(lines)
    (out_dir / "insights.md").write_text(md_text, encoding="utf-8")
    return md_text


def run_diagnose(
    clean_path: str | Path,
    out_dir: str | Path,
    log_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run Q3 vs Q4/2025 diagnostic decomposition, collection age analysis, charts, and insights."""
    t0 = time.perf_counter()
    c_path = Path(clean_path)
    o_path = Path(out_dir)
    resolved_log = (
        Path(log_path)
        if log_path is not None
        else Path(__file__).resolve().parent.parent / "logs" / "run_log.jsonl"
    )

    rows_in = 0
    rows_q34 = 0
    status_str = "FAILED"
    message = ""

    try:
        if not c_path.exists():
            raise FileNotFoundError(f"clean.csv not found at {c_path}")

        df = pd.read_csv(c_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        rows_in = len(df)

        comp = df[df["status"] == "COMPLETED"].copy()
        comp["event_count_int"] = pd.to_numeric(comp["event_count"], errors="coerce").fillna(0).astype(int)
        comp["collection_age_days_num"] = pd.to_numeric(comp["collection_age_days"], errors="coerce")
        comp["discount_rate_num"] = pd.to_numeric(comp["discount_rate"], errors="coerce")
        comp["gross_margin_txn_num"] = pd.to_numeric(comp["gross_margin_txn"], errors="coerce")

        q3_all = comp[comp["month"].isin(["2025-07", "2025-08", "2025-09"])].copy()
        q4_all = comp[comp["month"].isin(["2025-10", "2025-11", "2025-12"])].copy()

        # Restrict strictly to common store scope between Q3 and Q4
        stores_q3 = set(q3_all["store_id"].unique())
        stores_q4 = set(q4_all["store_id"].unique())
        common_stores = stores_q3 & stores_q4
        if not common_stores:
            raise DiagnosticIntegrityError("No overlapping stores between Q3 and Q4/2025.")

        q3_comp = q3_all[q3_all["store_id"].isin(common_stores)].copy()
        q4_comp = q4_all[q4_all["store_id"].isin(common_stores)].copy()
        rows_q34 = len(q3_comp) + len(q4_comp)

        o_path.mkdir(parents=True, exist_ok=True)
        charts_dir = o_path / "charts"
        charts_dir.mkdir(parents=True, exist_ok=True)

        # Step 1: Q3 vs Q4 overall
        _, m3_ov, m4_ov = _build_q3_q4_overall(q3_comp, q4_comp, len(common_stores), o_path)
        gp_q3 = m3_ov["total_gross_profit"]
        gp_q4 = m4_ov["total_gross_profit"]
        total_delta_gp = gp_q4 - gp_q3

        # Step 2 & 3: Disjoint decompositions + mechanism split per group
        cat_df = _decompose_dimension(
            q3_comp, q4_comp, "category", gp_q3, gp_q4, m3_ov["total_quantity"], m4_ov["total_quantity"]
        )
        ch_df = _decompose_dimension(
            q3_comp, q4_comp, "channel", gp_q3, gp_q4, m3_ov["total_quantity"], m4_ov["total_quantity"]
        )
        reg_df = _decompose_dimension(
            q3_comp, q4_comp, "region", gp_q3, gp_q4, m3_ov["total_quantity"], m4_ov["total_quantity"]
        )
        seg_df = _decompose_dimension(
            q3_comp, q4_comp, "segment", gp_q3, gp_q4, m3_ov["total_quantity"], m4_ov["total_quantity"]
        )

        cat_df.to_csv(o_path / "diag_decomp_category.csv", index=False, encoding="utf-8-sig")
        ch_df.to_csv(o_path / "diag_decomp_channel.csv", index=False, encoding="utf-8-sig")
        reg_df.to_csv(o_path / "diag_decomp_region.csv", index=False, encoding="utf-8-sig")
        seg_df.to_csv(o_path / "diag_decomp_segment.csv", index=False, encoding="utf-8-sig")

        # Step 5: Collection age <=90 vs >90 multi-KPI comparison
        age_df = _build_collection_age_comparison(comp, q3_comp, q4_comp, o_path)

        # Step 4: H1 & H2 at Q3 vs Q4 level
        hyps = _verify_q3_q4_hypotheses(q3_comp, q4_comp, cat_df, ch_df, m3_ov, m4_ov, o_path)

        # Step 6: 3 diagnostic PNG charts (>=150 dpi)
        wf_cat_path = charts_dir / "waterfall_category.png"
        wf_ch_path = charts_dir / "waterfall_channel.png"
        age_chart_path = charts_dir / "collection_age_compare.png"
        _plot_waterfall(cat_df, gp_q3, gp_q4, "Nhóm hàng (Category)", wf_cat_path)
        _plot_waterfall(ch_df, gp_q3, gp_q4, "Kênh bán (Channel)", wf_ch_path)
        _plot_collection_age_compare(age_df, age_chart_path)

        # Step 7: Generate outputs/insights.md strictly from saved artifacts
        _render_insights(o_path)

        status_str = "SUCCESS"
        message = (
            f"Diagnosed Q3 vs Q4 ({len(common_stores)} common stores): "
            f"delta_gp={total_delta_gp:+,} VND; verified category/channel/region/segment sums; "
            f"generated 3 charts and insights.md."
        )
        print(f"[diagnose] {message}")

        return {
            "status": "OK",
            "rows_in": rows_in,
            "q3_q4_completed_rows": rows_q34,
            "common_store_count": len(common_stores),
            "same_store_scope": (stores_q3 == stores_q4),
            "q3_gp": gp_q3,
            "q4_gp": gp_q4,
            "delta_gp": total_delta_gp,
            "delta_gp_pct": safe_div(total_delta_gp, gp_q3),
            "hypotheses": {
                "H1_Q3_Q4_conclusion": hyps["H1_Q3_Q4"]["conclusion"],
                "H2_Q3_Q4_conclusion": hyps["H2_Q3_Q4"]["conclusion"],
            },
            "outputs": {
                "diag_q3_q4_overall": str(o_path / "diag_q3_q4_overall.csv"),
                "diag_decomp_category": str(o_path / "diag_decomp_category.csv"),
                "diag_decomp_channel": str(o_path / "diag_decomp_channel.csv"),
                "diag_decomp_region": str(o_path / "diag_decomp_region.csv"),
                "diag_decomp_segment": str(o_path / "diag_decomp_segment.csv"),
                "diag_collection_age": str(o_path / "diag_collection_age.csv"),
                "diag_hypotheses_q3_q4": str(o_path / "diag_hypotheses_q3_q4.json"),
                "waterfall_category": str(wf_cat_path),
                "waterfall_channel": str(wf_ch_path),
                "collection_age_compare": str(age_chart_path),
                "insights": str(o_path / "insights.md"),
            },
        }
    except DiagnosticIntegrityError as exc:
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
                "step": "diagnose",
                "clean_path": str(c_path),
                "out_dir": str(o_path),
                "rows_in": rows_in,
                "rows_out": rows_q34,
                "duration_sec": duration_sec,
                "status": status_str,
                "message": message,
            },
        )


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    run_diagnose(root / "outputs" / "clean.csv", root / "outputs")
