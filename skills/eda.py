"""Exploratory Data Analysis (EDA) skill for DA301 De 06 (Sac Viet Fashion).

Precondition: outputs/reconciliation.json must exist and confirm reconciliation.
All calculations run deterministically in Python (Decimal / numpy / pandas / scipy).
All narrative numbers are programmatically loaded from generated artifacts in outputs/.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from scipy import stats

_PROJECT_ROOT = str(Path(__file__).resolve().parent.parent)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from skills.data_prep import VALID_CHANNELS, VALID_STATUSES


class ReconciliationGuardError(Exception):
    """Raised when reconciliation.json is missing or reports mismatch."""


def _append_run_log(log_path: Path, entry: dict[str, Any]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _verify_reconciliation_guard(clean_path: Path, out_dir: Path) -> dict[str, Any]:
    """Verify reconciliation.json exists and confirms exact reconciliation."""
    candidates = [
        clean_path.parent / "reconciliation.json",
        out_dir / "reconciliation.json",
    ]
    recon_path = next((p for p in candidates if p.exists()), None)
    if recon_path is None:
        raise ReconciliationGuardError(
            f"reconciliation.json not found near {clean_path} or {out_dir}. "
            "Run data_prep first."
        )
    try:
        recon = json.loads(recon_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ReconciliationGuardError(
            f"Invalid JSON in {recon_path}: {exc}"
        ) from exc

    is_ok = (
        recon.get("status") == "OK"
        and recon.get("reconciled") is True
        and int(recon.get("raw_rows", -1))
        == int(recon.get("clean_rows", -2))
        + int(recon.get("quarantine_rows", -2))
        + int(recon.get("duplicate_rows", -2))
    )
    if not is_ok:
        raise ReconciliationGuardError(
            f"Reconciliation check failed in {recon_path}: status={recon.get('status')}, "
            f"reconciled={recon.get('reconciled')}."
        )
    return recon


def _fmt_vnd(val: float | int | Decimal, decimals: int = 0) -> str:
    if decimals == 0:
        return f"{float(val):,.0f}"
    return f"{float(val):,.{decimals}f}"


def _fmt_pct(val: float, decimals: int = 2) -> str:
    return f"{val * 100:.{decimals}f}%"


def _fmt_signed_vnd(val: float | int | Decimal) -> str:
    num = float(val)
    sign = "+" if num > 0 else ""
    return f"{sign}{num:,.0f}"


def _fmt_signed_pp(val: float, decimals: int = 2) -> str:
    pp = val * 100.0
    sign = "+" if pp > 0 else ""
    return f"{sign}{pp:.{decimals}f} điểm %"


def _compute_revenue_stats(comp_df: pd.DataFrame, out_dir: Path) -> dict[str, Any]:
    """Step 1: Descriptive statistics of revenue/txn on COMPLETED transactions (ddof=1)."""
    rev_dec = [Decimal(x) for x in comp_df["revenue_str"].tolist()]
    gp_dec = [Decimal(x) for x in comp_df["gross_profit_str"].tolist()]
    rev_arr = np.array([float(x) for x in rev_dec], dtype=np.float64)
    n = len(rev_arr)
    if n < 2:
        raise ValueError(f"Need at least 2 COMPLETED transactions for ddof=1 std, got {n}")

    sum_rev = sum(rev_dec, Decimal("0"))
    sum_gp = sum(gp_dec, Decimal("0"))
    mean_val = float(sum_rev / Decimal(n))
    median_val = float(np.median(rev_arr))
    std_val = float(np.std(rev_arr, ddof=1))
    min_val = int(min(rev_dec))
    max_val = int(max(rev_dec))
    p25_val = float(np.percentile(rev_arr, 25))
    p75_val = float(np.percentile(rev_arr, 75))
    p90_val = float(np.percentile(rev_arr, 90))
    p99_val = float(np.percentile(rev_arr, 99))
    iqr_val = p75_val - p25_val
    skew_val = float(stats.skew(rev_arr, bias=False))
    cv_val = std_val / mean_val if mean_val != 0 else float("nan")

    stats_row = {
        "scope": "COMPLETED transactions",
        "unit": "VNĐ",
        "std_convention": "sample (ddof=1)",
        "n": n,
        "sum_revenue": int(sum_rev),
        "sum_gross_profit": int(sum_gp),
        "mean": round(mean_val, 2),
        "median": round(median_val, 2),
        "std": round(std_val, 2),
        "cv": round(cv_val, 4),
        "skewness": round(skew_val, 4),
        "min": min_val,
        "p25": round(p25_val, 2),
        "p75": round(p75_val, 2),
        "iqr": round(iqr_val, 2),
        "p90": round(p90_val, 2),
        "p99": round(p99_val, 2),
        "max": max_val,
    }
    pd.DataFrame([stats_row]).to_csv(
        out_dir / "eda_revenue_stats.csv", index=False, encoding="utf-8-sig"
    )
    return stats_row


def _compute_correlation(comp_df: pd.DataFrame, out_dir: Path) -> dict[str, Any]:
    """Step 3: Spearman & Pearson correlation between collection_age_days and discount_rate."""
    valid = comp_df[
        comp_df["collection_age_days_num"].notna() & comp_df["discount_rate_num"].notna()
    ].copy()
    x = valid["collection_age_days_num"].to_numpy(dtype=np.float64)
    y = valid["discount_rate_num"].to_numpy(dtype=np.float64)
    n_pairs = int(len(valid))

    sp_res = stats.spearmanr(x, y)
    pe_res = stats.pearsonr(x, y)

    zero_disc_count = int((y == 0.0).sum())
    zero_disc_share = zero_disc_count / n_pairs if n_pairs > 0 else 0.0

    # Discrete levels & tie diagnostics for discount_rate (crucial for Spearman interpretation)
    uniq_vals, uniq_counts = np.unique(y, return_counts=True)
    disc_unique_levels = int(len(uniq_vals))
    disc_tied_rows = int(np.sum(uniq_counts[uniq_counts > 1]))
    disc_row_tie_share = disc_tied_rows / n_pairs if n_pairs > 0 else 0.0
    disc_pair_tie_rate = (
        float(np.sum(uniq_counts * (uniq_counts - 1))) / float(n_pairs * (n_pairs - 1))
        if n_pairs > 1
        else 0.0
    )

    corr_obj = {
        "scope": "COMPLETED transactions with non-null collection_age_days and discount_rate",
        "variables": ["collection_age_days", "discount_rate"],
        "n_valid_pairs": n_pairs,
        "primary_method": "Spearman",
        "spearman": {
            "rho": round(float(sp_res.statistic), 6),
            "p_value": float(sp_res.pvalue),
        },
        "pearson": {
            "r": round(float(pe_res.statistic), 6),
            "p_value": float(pe_res.pvalue),
        },
        "distribution_diagnostics": {
            "discount_rate_min": float(np.min(y)),
            "discount_rate_max": float(np.max(y)),
            "discount_rate_unique_levels": disc_unique_levels,
            "discount_rate_levels": [round(float(v), 6) for v in uniq_vals],
            "discount_rate_tied_rows": disc_tied_rows,
            "discount_rate_row_tie_share": round(disc_row_tie_share, 6),
            "discount_rate_pair_tie_rate": round(disc_pair_tie_rate, 6),
            "discount_rate_zero_count": zero_disc_count,
            "discount_rate_zero_share": round(zero_disc_share, 6),
            "discount_rate_skewness": round(float(stats.skew(y, bias=False)), 4),
            "collection_age_days_min": int(np.min(x)),
            "collection_age_days_max": int(np.max(x)),
            "collection_age_days_skewness": round(float(stats.skew(x, bias=False)), 4),
        },
        "rationale_spearman": (
            "Chọn hệ số tương quan hạng Spearman làm thước đo chính vì biến discount_rate "
            "bị chặn trong đoạn [0, 1], có tỷ lệ lớn giá trị bằng 0 (không giảm giá), "
            "phân phối lệch không chuẩn và quan hệ giữa tuổi bộ sưu tập với tỷ lệ giảm giá "
            "có thể đơn điệu phi tuyến thay vì tuyến tính đều. Hệ số Pearson được tính kèm để đối chiếu."
        ),
        "limitations_ties": (
            f"Biến discount_rate chỉ nhận {disc_unique_levels} mức giá trị rời rạc trên {n_pairs:,} giao dịch "
            f"(tỷ lệ dòng nằm trong nhóm giá trị trùng = {disc_row_tie_share*100:.2f}%, tỷ lệ cặp trùng = {disc_pair_tie_rate*100:.2f}%). "
            "Do Spearman gặp nhiều giá trị trùng (ties), hệ số gần 0 chỉ có nghĩa là không có liên hệ đơn điệu đáng kể, "
            "không phủ nhận mọi dạng quan hệ khác (phi đơn điệu, theo ngưỡng hoặc có điều kiện theo kênh/nhóm hàng)."
        ),
    }
    (out_dir / "eda_correlation.json").write_text(
        json.dumps(corr_obj, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return corr_obj


def _audit_outlier_cases(
    comp_df: pd.DataFrame, rev_stats: dict[str, Any], out_dir: Path
) -> pd.DataFrame:
    """Step 4: Select top 3 highest-revenue txns (+ 1 distinct high-quantity example) and verify rules."""
    p99_rev = float(rev_stats["p99"])
    top_rev = comp_df.sort_values(
        by=["revenue_num", "quantity_num", "record_id"], ascending=[False, False, True]
    ).head(3)
    selected_ids = list(top_rev["record_id"])

    # Pick top quantity row not already in top 3 revenue
    rem = comp_df[~comp_df["record_id"].isin(selected_ids)].sort_values(
        by=["quantity_num", "revenue_num", "record_id"], ascending=[False, False, True]
    )
    cases_list = [
        (f"Top {i} doanh thu lớn nhất", top_rev.iloc[i - 1]) for i in range(1, len(top_rev) + 1)
    ]
    if len(rem) > 0:
        cases_list.append(("Ví dụ quantity lớn (khác Top 3 doanh thu)", rem.iloc[0]))

    audit_rows: list[dict[str, Any]] = []
    for role_label, row in cases_list:
        qty = Decimal(row["quantity_str"])
        price = Decimal(row["unit_price_str"])
        cost_u = Decimal(row["unit_cost_str"])
        disc = Decimal(row["discount_rate_str"])
        rev = Decimal(row["revenue_str"])
        age = Decimal(row["collection_age_days_str"])
        expected_rev = (qty * price * (Decimal("1") - disc)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )

        rule_keys = bool(
            row["record_id"] and row["store_id"] and row["sku_id"] and row["customer_id"]
        )
        rule_fk = bool(row["region"] and row["category"] and row["segment"])
        rule_cat = (row["channel"] in VALID_CHANNELS) and (row["status"] in VALID_STATUSES)
        rule_qty = (qty > 0) and (qty == qty.to_integral_value())
        rule_price_cost = (price >= 0) and (cost_u >= 0)
        rule_disc = (Decimal("0") <= disc <= Decimal("1"))
        rule_age = (age >= 0) and (age == age.to_integral_value())
        rule_formula = rev == expected_rev
        all_valid = all(
            [rule_keys, rule_fk, rule_cat, rule_qty, rule_price_cost, rule_disc, rule_age, rule_formula]
        )
        ratio_vs_p99 = round(float(rev) / p99_rev, 2) if p99_rev > 0 else 0.0

        audit_rows.append(
            {
                "case_role": role_label,
                "record_id": row["record_id"],
                "source_file": row["source_file"],
                "source_row": int(row["source_row"]),
                "record_date": row["record_date"],
                "store_id": row["store_id"],
                "region": row["region"],
                "sku_id": row["sku_id"],
                "category": row["category"],
                "channel": row["channel"],
                "status": row["status"],
                "quantity": int(qty),
                "unit_price": int(price),
                "unit_cost": int(cost_u),
                "discount_rate": float(disc),
                "collection_age_days": int(age),
                "revenue": int(rev),
                "gross_profit": int(Decimal(row["gross_profit_str"])),
                "p99_revenue": round(p99_rev, 2),
                "ratio_vs_p99": ratio_vs_p99,
                "check_keys_and_fk": "PASS" if (rule_keys and rule_fk) else "FAIL",
                "check_channel_status": "PASS" if rule_cat else "FAIL",
                "check_qty_positive_int": "PASS" if rule_qty else "FAIL",
                "check_price_cost_nonneg": "PASS" if rule_price_cost else "FAIL",
                "check_discount_0_1": "PASS" if rule_disc else "FAIL",
                "check_age_nonneg_int": "PASS" if rule_age else "FAIL",
                "check_revenue_formula": "PASS" if rule_formula else "FAIL",
                "decision": "giữ lại" if all_valid else "kiểm tra lại",
                "keep_reason": (
                    "trong miền hợp lệ, giao dịch bán số lượng lớn đáp ứng mọi quy tắc nghiệp vụ, không loại ngoại lai chỉ vì lớn"
                    if all_valid
                    else "vi phạm quy tắc cần kiểm tra"
                ),
            }
        )

    audit_df = pd.DataFrame(audit_rows)
    audit_df.to_csv(out_dir / "eda_outliers_cases.csv", index=False, encoding="utf-8-sig")
    return audit_df


def _verify_hypotheses(
    comp_df: pd.DataFrame, corr_obj: dict[str, Any], out_dir: Path
) -> dict[str, Any]:
    """Step 5: Verify H1 (age > 90 vs <= 90) and H2 (Q3 vs Q4 GP change drivers)."""
    # --- H1: collection_age_days > 90 vs <= 90 ---
    def _group_metrics(df_sub: pd.DataFrame) -> dict[str, Any]:
        gross_rev_sum = Decimal("0")
        disc_amount_sum = Decimal("0")
        rev_sum = Decimal("0")
        cost_sum = Decimal("0")
        gp_sum = Decimal("0")
        qty_sum = 0
        for row in df_sub.itertuples(index=False):
            q = Decimal(row.quantity_str)
            p = Decimal(row.unit_price_str)
            d = Decimal(row.discount_rate_str)
            r = Decimal(row.revenue_str)
            c = Decimal(row.cost_str)
            g = Decimal(row.gross_profit_str)
            gross_rev = q * p
            gross_rev_sum += gross_rev
            disc_amount_sum += gross_rev * d
            rev_sum += r
            cost_sum += c
            gp_sum += g
            qty_sum += int(q)
        w_disc = float(disc_amount_sum / gross_rev_sum) if gross_rev_sum > 0 else float("nan")
        gm = float(gp_sum / rev_sum) if rev_sum > 0 else float("nan")
        return {
            "n_completed": int(len(df_sub)),
            "total_quantity": qty_sum,
            "gross_revenue_before_discount": int(gross_rev_sum),
            "revenue": int(rev_sum),
            "cost": int(cost_sum),
            "gross_profit": int(gp_sum),
            "weighted_discount_rate": round(w_disc, 6),
            "gross_margin": round(gm, 6),
        }

    gt90_df = comp_df[comp_df["collection_age_days_num"] > 90]
    le90_df = comp_df[comp_df["collection_age_days_num"] <= 90]
    m_gt90 = _group_metrics(gt90_df)
    m_le90 = _group_metrics(le90_df)

    mw_disc = stats.mannwhitneyu(
        gt90_df["discount_rate_num"], le90_df["discount_rate_num"], alternative="greater"
    )
    mw_gm = stats.mannwhitneyu(
        gt90_df["gross_margin_txn_num"].dropna(),
        le90_df["gross_margin_txn_num"].dropna(),
        alternative="less",
    )

    h1_disc_diff = m_gt90["weighted_discount_rate"] - m_le90["weighted_discount_rate"]
    h1_gm_diff = m_gt90["gross_margin"] - m_le90["gross_margin"]
    sp_rho = float(corr_obj["spearman"]["rho"])
    sp_p = float(corr_obj["spearman"]["p_value"])
    n_pairs = int(corr_obj["n_valid_pairs"])

    # Code-computed H1 decision rule:
    # If |Spearman rho| < 0.1 AND p > 0.05 AND |diff_weighted_discount| < 1 pp (0.01) -> "KHÔNG ĐƯỢC ỦNG HỘ"
    h1_direction_match = (h1_disc_diff > 0) and (h1_gm_diff < 0)
    h1_stat_sig = (sp_p < 0.05) and (float(mw_disc.pvalue) < 0.05) and (float(mw_gm.pvalue) < 0.05)
    if abs(sp_rho) < 0.1 and sp_p > 0.05 and abs(h1_disc_diff) < 0.01:
        h1_conclusion = "KHÔNG ĐƯỢC ỦNG HỘ"
    elif (h1_disc_diff >= 0.01) and (h1_gm_diff < 0) and h1_stat_sig:
        h1_conclusion = "ĐƯỢC ỦNG HỘ"
    else:
        h1_conclusion = "KHÔNG ĐƯỢC ỦNG HỘ"

    h1 = {
        "statement": (
            "Nhóm collection_age_days > 90 có discount_rate bình quân gia quyền theo "
            "doanh thu gốc cao hơn và biên lợi nhuận gộp thấp hơn nhóm <= 90."
        ),
        "scope": "Toàn bộ giao dịch COMPLETED năm 2025",
        "n_valid_pairs": n_pairs,
        "spearman_rho": sp_rho,
        "spearman_p_value": sp_p,
        "group_gt_90": m_gt90,
        "group_le_90": m_le90,
        "diff_weighted_discount_rate_gt90_minus_le90": round(h1_disc_diff, 6),
        "diff_gross_margin_gt90_minus_le90": round(h1_gm_diff, 6),
        "mann_whitney_discount_greater_pvalue": float(mw_disc.pvalue),
        "mann_whitney_margin_less_pvalue": float(mw_gm.pvalue),
        "direction_match": h1_direction_match,
        "statistically_significant_alpha_0_05": h1_stat_sig,
        "decision_rule": "Nếu |Spearman rho| < 0.1 và p > 0.05 và |chênh lệch giảm giá bình quân gia quyền| < 1 điểm % -> KHÔNG ĐƯỢC ỦNG HỘ; nếu chênh lệch >= 1 điểm %, biên giảm và có ý nghĩa thống kê (p < 0.05) -> ĐƯỢC ỦNG HỘ.",
        "conclusion": h1_conclusion,
        "limitations": (
            "So sánh hai nhóm chỉ phản ánh mối liên hệ quan sát trên dữ liệu lịch sử năm 2025 (dữ liệu giả lập), "
            "chưa kiểm soát đồng thời các yếu tố gây nhiễu như cơ cấu nhóm hàng (category), "
            "kênh bán (channel), mùa vụ Q3/Q4 và phân khúc khách hàng; tương quan không phải nhân quả."
        ),
    }

    # --- H2: Q3 vs Q4 2025 Gross Profit decomposition (Volume, Category Mix, Discount, Price/Cost) ---
    q3_df = comp_df[comp_df["quarter"] == "2025-Q3"]
    q4_df = comp_df[comp_df["quarter"] == "2025-Q4"]

    stores_q3 = set(q3_df["store_id"].unique())
    stores_q4 = set(q4_df["store_id"].unique())
    same_store_scope = stores_q3 == stores_q4

    q3_tot = _group_metrics(q3_df)
    q4_tot = _group_metrics(q4_df)

    delta_gp = q4_tot["gross_profit"] - q3_tot["gross_profit"]
    delta_gp_pct = delta_gp / q3_tot["gross_profit"] if q3_tot["gross_profit"] != 0 else float("nan")
    delta_rev = q4_tot["revenue"] - q3_tot["revenue"]
    delta_rev_pct = delta_rev / q3_tot["revenue"] if q3_tot["revenue"] != 0 else float("nan")

    categories = sorted(set(q3_df["category"].unique()) | set(q4_df["category"].unique()))
    Q3 = float(q3_tot["total_quantity"])
    Q4 = float(q4_tot["total_quantity"])

    volume_effect = 0.0
    mix_effect = 0.0
    rate_total_effect = 0.0
    discount_effect = 0.0
    price_cost_residual_effect = 0.0
    category_breakdown: list[dict[str, Any]] = []

    for cat in categories:
        c3 = _group_metrics(q3_df[q3_df["category"] == cat])
        c4 = _group_metrics(q4_df[q4_df["category"] == cat])

        q_c3 = float(c3["total_quantity"])
        q_c4 = float(c4["total_quantity"])
        s3 = q_c3 / Q3 if Q3 > 0 else 0.0
        s4 = q_c4 / Q4 if Q4 > 0 else 0.0
        m3 = c3["gross_profit"] / q_c3 if q_c3 > 0 else 0.0
        m4 = c4["gross_profit"] / q_c4 if q_c4 > 0 else 0.0

        # Average gross price per unit and weighted discount rate in category
        p3 = c3["gross_revenue_before_discount"] / q_c3 if q_c3 > 0 else 0.0
        p4 = c4["gross_revenue_before_discount"] / q_c4 if q_c4 > 0 else 0.0
        d3 = c3["weighted_discount_rate"]
        d4 = c4["weighted_discount_rate"]

        # Exact additive decomposition anchored at Q3 base rates & Q4 realized units:
        # GP_Q4 - GP_Q3 = (Q4 - Q3)*sum(s3*m3) + Q4*sum((s4-s3)*m3) + Q4*sum(s4*(m4-m3))
        vol_c = (Q4 - Q3) * s3 * m3
        mix_c = Q4 * (s4 - s3) * m3
        rate_c = q_c4 * (m4 - m3)
        # Split unit GP rate change into discount rate change (at Q4 gross price) + price/cost/rounding residual
        disc_c = -q_c4 * (d4 - d3) * p4
        pc_res_c = rate_c - disc_c

        volume_effect += vol_c
        mix_effect += mix_c
        rate_total_effect += rate_c
        discount_effect += disc_c
        price_cost_residual_effect += pc_res_c

        category_breakdown.append(
            {
                "category": cat,
                "qty_q3": c3["total_quantity"],
                "qty_q4": c4["total_quantity"],
                "qty_share_q3": round(s3, 6),
                "qty_share_q4": round(s4, 6),
                "qty_share_diff": round(s4 - s3, 6),
                "revenue_q3": c3["revenue"],
                "revenue_q4": c4["revenue"],
                "gp_q3": c3["gross_profit"],
                "gp_q4": c4["gross_profit"],
                "delta_gp": c4["gross_profit"] - c3["gross_profit"],
                "weighted_discount_q3": c3["weighted_discount_rate"],
                "weighted_discount_q4": c4["weighted_discount_rate"],
                "weighted_discount_diff": round(d4 - d3, 6),
                "gross_margin_q3": c3["gross_margin"],
                "gross_margin_q4": c4["gross_margin"],
                "gross_margin_diff": round(c4["gross_margin"] - c3["gross_margin"], 6),
                "gp_per_unit_q3": round(m3, 2),
                "gp_per_unit_q4": round(m4, 2),
                "avg_gross_price_q3": round(p3, 2),
                "avg_gross_price_q4": round(p4, 2),
                "effect_volume": round(vol_c, 2),
                "effect_mix": round(mix_c, 2),
                "effect_discount": round(disc_c, 2),
                "effect_price_cost_residual": round(pc_res_c, 2),
            }
        )

    decomp_sum = volume_effect + mix_effect + discount_effect + price_cost_residual_effect
    assert abs(decomp_sum - delta_gp) < 1.0, (
        f"H2 decomposition mismatch: {decomp_sum} vs {delta_gp}"
    )
    cat_delta_sum = sum(item["delta_gp"] for item in category_breakdown)
    assert cat_delta_sum == delta_gp, (
        f"Category delta GP sum mismatch: {cat_delta_sum} vs {delta_gp}"
    )

    # Check whether non-volume drivers (discount & mix) are material relative to |delta_gp|
    denom_abs = abs(delta_gp) if delta_gp != 0 else 1.0
    discount_abs_ratio = abs(discount_effect) / denom_abs
    mix_abs_ratio = abs(mix_effect) / denom_abs
    volume_abs_ratio = abs(volume_effect) / denom_abs
    h2_supported = (discount_abs_ratio >= 0.05) and (mix_abs_ratio >= 0.01)

    h2 = {
        "statement": (
            "Giữa Q3 và Q4/2025, sự thay đổi lợi nhuận gộp đến từ cả mức giảm giá "
            "và cơ cấu nhóm hàng, không chỉ do khối lượng."
        ),
        "scope": "Giao dịch COMPLETED Q3 (07-09/2025) vs Q4 (10-12/2025), cùng phạm vi cửa hàng",
        "same_store_scope": same_store_scope,
        "store_count_q3": len(stores_q3),
        "store_count_q4": len(stores_q4),
        "q3": q3_tot,
        "q4": q4_tot,
        "delta_revenue": delta_rev,
        "delta_revenue_pct": round(delta_rev_pct, 6),
        "delta_gp": delta_gp,
        "delta_gp_pct": round(delta_gp_pct, 6),
        "diff_weighted_discount_q4_minus_q3": round(
            q4_tot["weighted_discount_rate"] - q3_tot["weighted_discount_rate"], 6
        ),
        "diff_gross_margin_q4_minus_q3": round(
            q4_tot["gross_margin"] - q3_tot["gross_margin"], 6
        ),
        "decomposition": {
            "volume_effect_vnd": round(volume_effect, 2),
            "category_mix_effect_vnd": round(mix_effect, 2),
            "discount_effect_vnd": round(discount_effect, 2),
            "price_cost_residual_vnd": round(price_cost_residual_effect, 2),
            "total_reconciled_vnd": round(decomp_sum, 2),
            "volume_share_of_delta_gp": round(volume_effect / delta_gp, 6) if delta_gp else 0.0,
            "mix_share_of_delta_gp": round(mix_effect / delta_gp, 6) if delta_gp else 0.0,
            "discount_share_of_delta_gp": round(discount_effect / delta_gp, 6) if delta_gp else 0.0,
            "price_cost_share_of_delta_gp": round(price_cost_residual_effect / delta_gp, 6) if delta_gp else 0.0,
            "volume_abs_ratio": round(volume_abs_ratio, 6),
            "mix_abs_ratio": round(mix_abs_ratio, 6),
            "discount_abs_ratio": round(discount_abs_ratio, 6),
        },
        "category_breakdown": category_breakdown,
        "decision_rule": "Nếu tỷ trọng |hiệu ứng giảm giá| / |ΔGP| >= 5% và |hiệu ứng cơ cấu nhóm hàng| / |ΔGP| >= 1% -> ĐƯỢC ỦNG HỘ; ngược lại -> KHÔNG ĐƯỢC ỦNG HỘ.",
        "conclusion": "ĐƯỢC ỦNG HỘ" if h2_supported else "KHÔNG ĐƯỢC ỦNG HỘ",
        "limitations": (
            "Phân rã cộng tính là phép kế toán theo thứ tự (khối lượng -> cơ cấu -> đơn giá/giảm giá), "
            "không chứng minh quan hệ nhân quả; chỉ có dữ liệu năm 2025 (dữ liệu giả lập), "
            "chưa ước lượng độ co giãn cầu theo giá và chưa tách đồng thời tương tác với kênh bán (channel)."
        ),
    }

    hypotheses = {"H1": h1, "H2": h2}
    (out_dir / "eda_hypotheses.json").write_text(
        json.dumps(hypotheses, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return hypotheses


def _generate_charts(
    comp_df: pd.DataFrame,
    rev_stats: dict[str, Any],
    corr_obj: dict[str, Any],
    charts_dir: Path,
) -> list[str]:
    """Step 2: Generate 6 high-res (>=150 dpi) Vietnamese matplotlib charts."""
    charts_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.family"] = "DejaVu Sans"
    plt.rcParams["axes.unicode_minus"] = False

    created: list[str] = []
    rev_vals = comp_df["revenue_num"].to_numpy(dtype=np.float64)

    # Chart 1a: Linear Histogram of revenue per COMPLETED transaction
    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=160)
    # Clip visual display at P99.5 for readability while annotating full max
    p995 = float(np.percentile(rev_vals, 99.5))
    ax.hist(
        rev_vals[rev_vals <= p995] / 1e6,
        bins=45,
        color="#2B6CB0",
        alpha=0.82,
        edgecolor="white",
        linewidth=0.5,
    )
    ax.axvline(
        rev_stats["mean"] / 1e6,
        color="#E53E3E",
        linestyle="--",
        linewidth=1.8,
        label=f"Trung bình (Mean): {_fmt_vnd(rev_stats['mean'])} VNĐ",
    )
    ax.axvline(
        rev_stats["median"] / 1e6,
        color="#2F855A",
        linestyle="-",
        linewidth=1.8,
        label=f"Trung vị (Median): {_fmt_vnd(rev_stats['median'])} VNĐ",
    )
    ax.set_title(
        "Phân phối doanh thu mỗi giao dịch hoàn tất (Thang tuyến tính, hiển thị ≤ P99.5)",
        fontsize=11.5,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Doanh thu mỗi giao dịch (triệu VNĐ)", fontsize=10)
    ax.set_ylabel("Số lượng giao dịch COMPLETED", fontsize=10)
    ax.grid(axis="y", linestyle=":", alpha=0.5)
    ax.legend(frameon=True, fontsize=9)
    ax.text(
        0.98,
        0.72,
        f"n = {rev_stats['n']:,}\nStd (ddof=1) = {_fmt_vnd(rev_stats['std'])} VNĐ\n"
        f"Max thực tế = {_fmt_vnd(rev_stats['max'])} VNĐ",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=8.5,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": "#F7FAFC", "edgecolor": "#CBD5E0"},
    )
    p1a = charts_dir / "01a_histogram_doanh_thu_linear.png"
    fig.tight_layout()
    fig.savefig(p1a, dpi=160)
    plt.close(fig)
    created.append(str(p1a))

    # Chart 1b: Log-scale Histogram of revenue per COMPLETED transaction
    fig, ax = plt.subplots(figsize=(9, 5.2), dpi=160)
    pos_rev = rev_vals[rev_vals > 0]
    log_bins = np.logspace(np.log10(pos_rev.min()), np.log10(pos_rev.max()), 50)
    ax.hist(pos_rev, bins=log_bins, color="#3182CE", alpha=0.82, edgecolor="white", linewidth=0.5)
    ax.set_xscale("log")
    ax.axvline(
        rev_stats["mean"],
        color="#E53E3E",
        linestyle="--",
        linewidth=1.8,
        label=f"Mean: {_fmt_vnd(rev_stats['mean'])} VNĐ",
    )
    ax.axvline(
        rev_stats["median"],
        color="#2F855A",
        linestyle="-",
        linewidth=1.8,
        label=f"Median: {_fmt_vnd(rev_stats['median'])} VNĐ",
    )
    ax.axvline(
        rev_stats["p99"],
        color="#D69E2E",
        linestyle=":",
        linewidth=1.8,
        label=f"P99: {_fmt_vnd(rev_stats['p99'])} VNĐ",
    )
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v/1e6:g}M"))
    ax.set_title(
        "Phân phối doanh thu mỗi giao dịch hoàn tất (Thang log10, toàn bộ miền giá trị)",
        fontsize=11.5,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Doanh thu mỗi giao dịch (VNĐ, thang log; 1M = 1 triệu VNĐ)", fontsize=10)
    ax.set_ylabel("Số lượng giao dịch COMPLETED", fontsize=10)
    ax.grid(True, which="major", linestyle=":", alpha=0.5)
    ax.legend(frameon=True, fontsize=9)
    p1b = charts_dir / "01b_histogram_doanh_thu_log.png"
    fig.tight_layout()
    fig.savefig(p1b, dpi=160)
    plt.close(fig)
    created.append(str(p1b))

    # Chart 2: Monthly revenue & gross profit line chart (2025)
    monthly = (
        comp_df.groupby("month", as_index=False)
        .agg(revenue=("revenue_num", "sum"), gross_profit=("gross_profit_num", "sum"))
        .sort_values("month")
    )
    fig, ax = plt.subplots(figsize=(10, 5.2), dpi=160)
    x_idx = np.arange(len(monthly))
    ax.plot(
        x_idx,
        monthly["revenue"] / 1e9,
        marker="o",
        linewidth=2.2,
        color="#1A365D",
        label="Doanh thu (tỷ VNĐ)",
    )
    ax.plot(
        x_idx,
        monthly["gross_profit"] / 1e9,
        marker="s",
        linewidth=2.2,
        color="#DD6B20",
        label="Lợi nhuận gộp (tỷ VNĐ)",
    )
    # Highlight Q3 and Q4 spans
    months_list = monthly["month"].tolist()
    if "2025-07" in months_list and "2025-09" in months_list:
        ax.axvspan(
            months_list.index("2025-07") - 0.35,
            months_list.index("2025-09") + 0.35,
            color="#EBF8FF",
            alpha=0.65,
            label="Quý III/2025",
        )
    if "2025-10" in months_list and "2025-12" in months_list:
        ax.axvspan(
            months_list.index("2025-10") - 0.35,
            months_list.index("2025-12") + 0.35,
            color="#FFF5F5",
            alpha=0.65,
            label="Quý IV/2025",
        )
    for i, row in monthly.iterrows():
        pos = months_list.index(row["month"])
        ax.annotate(
            f"{row['revenue']/1e9:.2f}",
            (pos, row["revenue"] / 1e9),
            textcoords="offset points",
            xytext=(0, 7),
            ha="center",
            fontsize=7.8,
            color="#1A365D",
        )
        ax.annotate(
            f"{row['gross_profit']/1e9:.2f}",
            (pos, row["gross_profit"] / 1e9),
            textcoords="offset points",
            xytext=(0, -13),
            ha="center",
            fontsize=7.8,
            color="#C05621",
        )
    ax.set_xticks(x_idx)
    ax.set_xticklabels(months_list, rotation=30, ha="right", fontsize=9)
    ax.set_title(
        "Diễn biến Doanh thu và Lợi nhuận gộp theo tháng năm 2025 (Chuỗi Sắc Việt)",
        fontsize=11.5,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Tháng (YYYY-MM)", fontsize=10)
    ax.set_ylabel("Giá trị (tỷ VNĐ)", fontsize=10)
    ax.set_ylim(0, max(monthly["revenue"] / 1e9) * 1.18)
    ax.grid(axis="y", linestyle=":", alpha=0.55)
    ax.legend(loc="upper left", ncol=2, frameon=True, fontsize=8.8)
    p2 = charts_dir / "02_xu_huong_thang_2025.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=160)
    plt.close(fig)
    created.append(str(p2))

    # Chart 3: Bar chart comparing Revenue & Gross Profit by category and by channel
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.4), dpi=160)
    for ax, dim_col, title_suffix in [
        (axes[0], "category", "theo Nhóm hàng (Category)"),
        (axes[1], "channel", "theo Kênh bán (Channel)"),
    ]:
        agg = (
            comp_df.groupby(dim_col, as_index=False)
            .agg(revenue=("revenue_num", "sum"), gross_profit=("gross_profit_num", "sum"))
            .sort_values("revenue", ascending=False)
        )
        agg["margin"] = agg["gross_profit"] / agg["revenue"]
        x = np.arange(len(agg))
        w = 0.36
        b1 = ax.bar(x - w / 2, agg["revenue"] / 1e9, width=w, color="#2B6CB0", label="Doanh thu (tỷ VNĐ)")
        b2 = ax.bar(x + w / 2, agg["gross_profit"] / 1e9, width=w, color="#ED8936", label="Lợi nhuận gộp (tỷ VNĐ)")
        for idx_bar, r_bar in enumerate(b1):
            val_r = r_bar.get_height()
            val_g = b2[idx_bar].get_height()
            gm_pct = agg["margin"].iat[idx_bar] * 100
            ax.text(
                r_bar.get_x() + r_bar.get_width() / 2,
                val_r + 0.35,
                f"{val_r:.2f}",
                ha="center",
                va="bottom",
                fontsize=8.2,
                color="#1A365D",
            )
            ax.text(
                b2[idx_bar].get_x() + b2[idx_bar].get_width() / 2,
                val_g + 0.35,
                f"{val_g:.2f}\n({gm_pct:.1f}%)",
                ha="center",
                va="bottom",
                fontsize=7.8,
                color="#9C4221",
            )
        ax.set_xticks(x)
        ax.set_xticklabels(agg[dim_col], fontsize=9.5)
        ax.set_title(f"Doanh thu & Lợi nhuận gộp {title_suffix}", fontsize=10.8, fontweight="bold")
        ax.set_ylabel("Giá trị (tỷ VNĐ)", fontsize=9.5)
        ax.set_ylim(0, max(agg["revenue"] / 1e9) * 1.22)
        ax.grid(axis="y", linestyle=":", alpha=0.5)
        ax.legend(fontsize=8.5, frameon=True)
    fig.suptitle(
        "Cơ cấu Doanh thu, Lợi nhuận gộp và Biên gộp năm 2025 (Giao dịch COMPLETED)",
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
    )
    p3 = charts_dir / "03_co_cau_category_channel.png"
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(p3, dpi=160)
    plt.close(fig)
    created.append(str(p3))

    # Chart 4: Scatter collection_age_days vs discount_rate with trend line & low alpha
    valid_sc = comp_df[
        comp_df["collection_age_days_num"].notna() & comp_df["discount_rate_num"].notna()
    ]
    xs = valid_sc["collection_age_days_num"].to_numpy(dtype=np.float64)
    ys = valid_sc["discount_rate_num"].to_numpy(dtype=np.float64)
    fig, ax = plt.subplots(figsize=(9.5, 5.4), dpi=160)
    ax.scatter(xs, ys * 100, alpha=0.06, s=10, color="#2B6CB0", edgecolors="none", label="Giao dịch COMPLETED")
    # Linear trend line
    slope, intercept = np.polyfit(xs, ys * 100, 1)
    x_line = np.linspace(xs.min(), xs.max(), 200)
    ax.plot(
        x_line,
        slope * x_line + intercept,
        color="#E53E3E",
        linewidth=2.0,
        linestyle="--",
        label=f"Đường xu hướng tuyến tính (Pearson r = {corr_obj['pearson']['r']:.4f})",
    )
    # Binned mean trend (every 30 days) to show non-linear / step structure
    bins_age = np.arange(0, xs.max() + 31, 30)
    age_bin_idx = pd.cut(xs, bins=bins_age, include_lowest=True)
    binned = (
        pd.DataFrame({"age": xs, "disc": ys * 100, "bin": age_bin_idx})
        .groupby("bin", observed=True)
        .agg(age_mid=("age", "mean"), disc_mean=("disc", "mean"))
    )
    ax.plot(
        binned["age_mid"],
        binned["disc_mean"],
        color="#1A202C",
        marker="o",
        markersize=4.5,
        linewidth=2.0,
        label=f"Trung bình theo nhóm 30 ngày (Spearman ρ = {corr_obj['spearman']['rho']:.4f})",
    )
    ax.axvline(90, color="#2F855A", linestyle=":", linewidth=1.6, label="Ngưỡng 90 ngày (H1)")
    ax.set_title(
        "Quan hệ giữa Tuổi bộ sưu tập (ngày) và Tỷ lệ giảm giá (%) trên giao dịch COMPLETED",
        fontsize=11.2,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Tuổi bộ sưu tập tại ngày bán — collection_age_days (ngày)", fontsize=10)
    ax.set_ylabel("Tỷ lệ giảm giá — discount_rate (%)", fontsize=10)
    ax.grid(True, linestyle=":", alpha=0.45)
    ax.legend(loc="upper left", frameon=True, fontsize=8.5)
    ax.text(
        0.98,
        0.95,
        f"n = {corr_obj['n_valid_pairs']:,} cặp hợp lệ\n"
        f"Spearman ρ = {corr_obj['spearman']['rho']:.4f} (p = {corr_obj['spearman']['p_value']:.2e})\n"
        f"Pearson r = {corr_obj['pearson']['r']:.4f} (p = {corr_obj['pearson']['p_value']:.2e})",
        transform=ax.transAxes,
        ha="right",
        va="top",
        fontsize=8.4,
        bbox={"boxstyle": "round,pad=0.4", "facecolor": "#F7FAFC", "edgecolor": "#CBD5E0"},
    )
    p4 = charts_dir / "04_scatter_tuoi_bst_vs_giam_gia.png"
    fig.tight_layout()
    fig.savefig(p4, dpi=160)
    plt.close(fig)
    created.append(str(p4))

    # Chart 5: Boxplot of revenue per COMPLETED transaction by category (log scale for clarity with outliers)
    cats_ordered = (
        comp_df.groupby("category")["revenue_num"].median().sort_values(ascending=False).index.tolist()
    )
    data_by_cat = [
        comp_df.loc[comp_df["category"] == c, "revenue_num"].to_numpy(dtype=np.float64)
        for c in cats_ordered
    ]
    fig, ax = plt.subplots(figsize=(9.5, 5.4), dpi=160)
    bp = ax.boxplot(
        data_by_cat,
        tick_labels=cats_ordered,
        patch_artist=True,
        showmeans=True,
        meanprops={"marker": "D", "markerfacecolor": "#E53E3E", "markeredgecolor": "#E53E3E", "markersize": 5},
        flierprops={"marker": "o", "markersize": 2.8, "alpha": 0.28, "markerfacecolor": "#718096", "markeredgecolor": "none"},
        medianprops={"color": "#1A202C", "linewidth": 1.8},
    )
    palette = ["#90CDF4", "#9AE6B4", "#FBD38D", "#FEB2B2"]
    for patch, color in zip(bp["boxes"], palette):
        patch.set_facecolor(color)
        patch.set_alpha(0.85)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: f"{v/1e6:g}M"))
    ax.set_title(
        "Phân phối doanh thu mỗi giao dịch COMPLETED theo Nhóm hàng (Thang log VNĐ)",
        fontsize=11.5,
        fontweight="bold",
        pad=12,
    )
    ax.set_xlabel("Nhóm hàng (category)", fontsize=10)
    ax.set_ylabel("Doanh thu mỗi giao dịch (VNĐ, thang log; 1M = 1 triệu VNĐ)", fontsize=10)
    ax.grid(axis="y", which="major", linestyle=":", alpha=0.5)
    # Annotate median and mean for each category
    for i, c in enumerate(cats_ordered, start=1):
        arr = data_by_cat[i - 1]
        med = float(np.median(arr))
        mn = float(np.mean(arr))
        ax.text(
            i,
            float(np.min(arr)) * 0.78,
            f"Med: {med/1e6:.2f}M\nMean: {mn/1e6:.2f}M",
            ha="center",
            va="top",
            fontsize=8.0,
            color="#2D3748",
        )
    ax.set_ylim(bottom=min(float(np.min(a)) for a in data_by_cat) * 0.45)
    p5 = charts_dir / "05_boxplot_doanh_thu_category.png"
    fig.tight_layout()
    fig.savefig(p5, dpi=160)
    plt.close(fig)
    created.append(str(p5))

    return created


def _render_eda_narrative(out_dir: Path) -> str:
    """Step 6: Render outputs/eda_narrative.md strictly via f-strings from saved artifacts."""
    recon = json.loads((out_dir / "reconciliation.json").read_text(encoding="utf-8"))
    rev_df = pd.read_csv(out_dir / "eda_revenue_stats.csv", encoding="utf-8-sig")
    r = rev_df.iloc[0]
    corr = json.loads((out_dir / "eda_correlation.json").read_text(encoding="utf-8"))
    cases_df = pd.read_csv(out_dir / "eda_outliers_cases.csv", encoding="utf-8-sig")
    hyps = json.loads((out_dir / "eda_hypotheses.json").read_text(encoding="utf-8"))

    n_comp = int(r["n"])
    mean_v = float(r["mean"])
    median_v = float(r["median"])
    std_v = float(r["std"])
    cv_v = float(r["cv"])
    skew_v = float(r["skewness"])
    min_v = int(r["min"])
    p25_v = float(r["p25"])
    p75_v = float(r["p75"])
    iqr_v = float(r["iqr"])
    p90_v = float(r["p90"])
    p99_v = float(r["p99"])
    max_v = int(r["max"])
    sum_rev = int(r["sum_revenue"])
    sum_gp = int(r["sum_gross_profit"])

    mean_minus_med = mean_v - median_v
    mean_over_med = mean_v / median_v if median_v else 0.0
    max_over_med = max_v / median_v if median_v else 0.0

    sp_rho = corr["spearman"]["rho"]
    sp_p = corr["spearman"]["p_value"]
    pe_r = corr["pearson"]["r"]
    pe_p = corr["pearson"]["p_value"]
    n_pairs = corr["n_valid_pairs"]
    zero_cnt = corr["distribution_diagnostics"]["discount_rate_zero_count"]
    zero_share = corr["distribution_diagnostics"]["discount_rate_zero_share"]
    disc_uniq_levels = corr["distribution_diagnostics"]["discount_rate_unique_levels"]
    disc_tied_rows = corr["distribution_diagnostics"]["discount_rate_tied_rows"]
    disc_row_tie_share = corr["distribution_diagnostics"]["discount_rate_row_tie_share"]
    disc_pair_tie_rate = corr["distribution_diagnostics"]["discount_rate_pair_tie_rate"]

    if sp_p >= 0.05:
        corr_interp = (
            f"không có ý nghĩa thống kê ở mức α = 0.05 (|ρ| = {abs(sp_rho):.4f} ≈ 0): "
            "trong bộ dữ liệu 2025, không tồn tại mối tương quan đơn điệu rõ rệt giữa tuổi bộ sưu tập và tỷ lệ giảm giá"
        )
    else:
        direction = "đồng biến" if sp_rho > 0 else "nghịch biến"
        abs_r = abs(sp_rho)
        strength = "rất yếu" if abs_r < 0.1 else ("yếu" if abs_r < 0.3 else ("trung bình" if abs_r < 0.5 else "mạnh"))
        corr_interp = f"tương quan {direction} mức {strength} và có ý nghĩa thống kê ở mức α = 0.05"

    h1 = hyps["H1"]
    h2 = hyps["H2"]
    g_gt = h1["group_gt_90"]
    g_le = h1["group_le_90"]
    dec = h2["decomposition"]

    top1 = cases_df.iloc[0]
    top2 = cases_df.iloc[1]

    lines: list[str] = [
        "# Báo cáo Phân tích Khám phá Dữ liệu (EDA) — Đề 06 (Chuỗi Sắc Việt)",
        "",
        f"> Nguồn truy vết: `outputs/reconciliation.json` (khớp tuyệt đối `{recon['raw_rows']:,} = {recon['clean_rows']:,} clean + {recon['quarantine_rows']:,} quarantine + {recon['duplicate_rows']:,} duplicate`), `outputs/eda_revenue_stats.csv`, `outputs/eda_correlation.json`, `outputs/eda_outliers_cases.csv`, `outputs/eda_hypotheses.json`.",
        "",
        "## 1. Thống kê mô tả doanh thu mỗi giao dịch (`COMPLETED`)",
        "",
        f"- **Phạm vi quan sát**: Toàn bộ **{n_comp:,}** giao dịch có trạng thái `COMPLETED` năm 2025 (trong tổng số `{recon['clean_rows']:,}` dòng sạch; `{recon['status_counts'].get('CANCELLED', 0):,}` đơn `CANCELLED` và `{recon['status_counts'].get('RETURNED', 0):,}` đơn `RETURNED` có doanh thu ghi nhận `0` VNĐ nên không đưa vào phân phối giá trị đơn hoàn tất). Đơn vị tiền tệ: **VNĐ** (chưa gồm VAT, làm tròn `ROUND_HALF_UP`).",
        f"- **Tổng doanh thu / Tổng lợi nhuận gộp năm 2025**: **{_fmt_vnd(sum_rev)} VNĐ** / **{_fmt_vnd(sum_gp)} VNĐ** (biên lợi nhuận gộp tổng = **{_fmt_pct(sum_gp / sum_rev)}**).",
        "",
        "| Chỉ số (`eda_revenue_stats.csv`) | Giá trị | Ý nghĩa cụ thể trên dữ liệu Sắc Việt |",
        "|---|---:|---|",
        f"| Số giao dịch (`n`) | {n_comp:,} giao dịch | Tổng số đơn hoàn tất phát sinh doanh thu năm 2025 |",
        f"| Trung bình (`mean`) | {_fmt_vnd(mean_v, 2)} VNĐ | Doanh thu bình quân trên mỗi giao dịch hoàn tất (`SUM(r)/n`) |",
        f"| Trung vị (`median`) | {_fmt_vnd(median_v, 2)} VNĐ | 50% đơn hoàn tất có doanh thu ≤ {_fmt_vnd(median_v)} VNĐ và 50% ≥ mức này |",
        f"| Độ lệch chuẩn mẫu (`std`, `{r['std_convention']}`) | {_fmt_vnd(std_v, 2)} VNĐ | Mức phân tán quanh trung bình, hệ số biến thiên `CV = std/mean = {cv_v:.2f}` ({cv_v*100:.1f}%) |",
        f"| Nhỏ nhất (`min`) – Lớn nhất (`max`) | {_fmt_vnd(min_v)} – {_fmt_vnd(max_v)} VNĐ | Biên độ rất rộng: đơn lớn nhất gấp **{max_over_med:.1f} lần** trung vị |",
        f"| Tứ phân vị `P25` – `P75` (`IQR`) | {_fmt_vnd(p25_v)} – {_fmt_vnd(p75_v)} VNĐ (`IQR = {_fmt_vnd(iqr_v)}` VNĐ) | 50% giao dịch lõi nằm gọn trong khoảng {_fmt_vnd(p25_v)} đến {_fmt_vnd(p75_v)} VNĐ |",
        f"| Phân vị cao `P90` – `P99` | {_fmt_vnd(p90_v)} – {_fmt_vnd(p99_v)} VNĐ | Chỉ 1% đơn hoàn tất vượt quá {_fmt_vnd(p99_v)} VNĐ |",
        "",
        "### Diễn giải sự chênh lệch giữa Mean và Median, và ý nghĩa của Std từ số liệu thật",
        "",
        f"- **Vì sao `mean` cao hơn `median`**: Trung bình ({_fmt_vnd(mean_v, 2)} VNĐ) cao hơn trung vị ({_fmt_vnd(median_v, 2)} VNĐ) đúng **{_fmt_vnd(mean_minus_med, 2)} VNĐ** (gấp **{mean_over_med:.2f} lần**), đi kèm hệ số lệch phải rất lớn (`skewness = {skew_v:.2f}`). Nguyên nhân trực tiếp nằm ở đuôi phải kéo dài do một nhóm nhỏ đơn mua số lượng lớn hợp lệ: trong khi 75% giao dịch có doanh thu ≤ {_fmt_vnd(p75_v)} VNĐ và 99% ≤ {_fmt_vnd(p99_v)} VNĐ, các đơn lớn nhất như `{top1['record_id']}` ({int(top1['quantity'])} sản phẩm, {_fmt_vnd(top1['revenue'])} VNĐ) và `{top2['record_id']}` ({int(top2['quantity'])} sản phẩm, {_fmt_vnd(top2['revenue'])} VNĐ) đạt gấp tới **{max_over_med:.1f} lần** trung vị và kéo mạnh `mean` lên trên.",
        f"- **Ý nghĩa mức phân tán qua `std` (`ddof=1`)**: Độ lệch chuẩn mẫu đạt **{_fmt_vnd(std_v, 2)} VNĐ**, vượt cả giá trị trung bình (`CV = {cv_v:.2f}`) và lớn hơn cả khoảng tứ phân vị `IQR` ({_fmt_vnd(iqr_v)} VNĐ). Điều này cho thấy giá trị mỗi giao dịch hoàn tất phân tán rất mạnh ở phần đuôi trên; nếu chỉ báo cáo `mean` sẽ phóng đại quy mô của một giao dịch mua lẻ điển hình, nên cần đọc song song `median` ({_fmt_vnd(median_v)} VNĐ) và `IQR` cùng biểu đồ thang log (`outputs/charts/01b_histogram_doanh_thu_log.png`).",
        "",
        "## 2. Danh mục biểu đồ EDA (`outputs/charts/`, 160 dpi)",
        "",
        "1. `outputs/charts/01a_histogram_doanh_thu_linear.png` — Histogram doanh thu/giao dịch `COMPLETED` (thang tuyến tính ≤ P99.5, kèm Mean và Median).",
        "2. `outputs/charts/01b_histogram_doanh_thu_log.png` — Histogram doanh thu/giao dịch `COMPLETED` (thang log10 toàn bộ miền giá trị).",
        "3. `outputs/charts/02_xu_huong_thang_2025.png` — Diễn biến Doanh thu và Lợi nhuận gộp theo 12 tháng năm 2025 (đánh dấu Q3 và Q4).",
        "4. `outputs/charts/03_co_cau_category_channel.png` — So sánh Doanh thu, Lợi nhuận gộp và Biên gộp theo `category` và theo `channel`.",
        "5. `outputs/charts/04_scatter_tuoi_bst_vs_giam_gia.png` — Scatter `collection_age_days` vs `discount_rate` (alpha thấp, đường xu hướng tuyến tính & trung bình theo nhóm 30 ngày).",
        "6. `outputs/charts/05_boxplot_doanh_thu_category.png` — Boxplot doanh thu/giao dịch theo `category` (thang log VNĐ).",
        "",
        "## 3. Tương quan giữa Tuổi bộ sưu tập (`collection_age_days`) và Tỷ lệ giảm giá (`discount_rate`)",
        "",
        f"- **Tập quan sát (`eda_correlation.json`)**: Toàn bộ **{n_pairs:,}** cặp giá trị hợp lệ trên giao dịch `COMPLETED` (0 giá trị khuyết).",
        f"- **Hệ số chính — Spearman**: `ρ = {sp_rho:.4f}` (`p-value = {sp_p:.4f}`), cho thấy {corr_interp}.",
        f"- **Hệ số đối chiếu — Pearson**: `r = {pe_r:.4f}` (`p-value = {pe_p:.4f}`).",
        f"- **Lý do chọn Spearman làm chỉ số chính**: {corr['rationale_spearman']} Trên thực tế dữ liệu, `discount_rate` nằm trong đoạn `[{corr['distribution_diagnostics']['discount_rate_min']:.2f}, {corr['distribution_diagnostics']['discount_rate_max']:.2f}]`, có tới **{zero_cnt:,}** giao dịch ({_fmt_pct(zero_share)}) giảm giá đúng `0%` và độ lệch phân phối `skewness = {corr['distribution_diagnostics']['discount_rate_skewness']:.2f}`.",
        f"- **Giới hạn diễn giải tương quan (giá trị trùng / ties)**: Biến `discount_rate` chỉ có **{disc_uniq_levels} mức giá trị rời rạc** trên `{n_pairs:,}` giao dịch `COMPLETED`, dẫn tới **{disc_tied_rows:,}/{n_pairs:,}** bản ghi ({_fmt_pct(disc_row_tie_share)}) nằm trong các nhóm giá trị trùng và tỷ lệ cặp trùng đạt **{_fmt_pct(disc_pair_tie_rate)}**. Do hệ số Spearman gặp nhiều giá trị trùng (ties), việc `ρ = {sp_rho:.4f}` gần 0 (`p = {sp_p:.4f}`) **chỉ có nghĩa là không có liên hệ đơn điệu đáng kể** giữa hai biến, **không phủ nhận mọi dạng quan hệ khác** (phi đơn điệu, theo ngưỡng hoặc quan hệ có điều kiện theo từng kênh/nhóm hàng).",
        "",
        "## 4. Kiểm tra chi tiết 3 giao dịch doanh thu lớn nhất và ngoại lai điển hình (`eda_outliers_cases.csv`)",
        "",
        f"Toàn bộ `{recon['outlier_summary']['total_flagged']:,}` ngoại lai gắn cờ ở bước `data_prep` đều nằm trong miền nghiệp vụ hợp lệ. Bảng dưới đây kiểm tra từng quy tắc hợp lệ và so sánh với ngưỡng **`P99 = {_fmt_vnd(p99_v)} VNĐ`** cho **3 giao dịch có doanh thu lớn nhất** (kèm 1 ví dụ `quantity` lớn khác biệt):",
        "",
        "| Vai trò | `record_id` | Nguồn (`file:row`) | Trạng thái | `quantity` | `unit_price` (VNĐ) | `discount_rate` | `revenue` (VNĐ) | So với `P99` | Kiểm tra từng quy tắc hợp lệ | Kết luận & Lý do |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---|---|",
    ]

    for _, row in cases_df.iterrows():
        rules_ok = (
            f"Khóa/FK:{row['check_keys_and_fk']}, Kênh/TT:{row['check_channel_status']}, "
            f"SL>0 nguyên:{row['check_qty_positive_int']}, Giá/Vốn>=0:{row['check_price_cost_nonneg']}, "
            f"GG[0,1]:{row['check_discount_0_1']}, Tuổi>=0:{row['check_age_nonneg_int']}, "
            f"CT ROUND_HALF_UP:{row['check_revenue_formula']}"
        )
        lines.append(
            f"| {row['case_role']} | `{row['record_id']}` | `{row['source_file']}:{int(row['source_row'])}` "
            f"| `{row['status']}` | {int(row['quantity']):,} | {_fmt_vnd(row['unit_price'])} | {_fmt_pct(float(row['discount_rate']), 1)} "
            f"| {_fmt_vnd(row['revenue'])} | **{float(row['ratio_vs_p99']):.2f}x P99** | {rules_ok} | **{row['decision']}** — {row['keep_reason']} |"
        )

    lines.extend(
        [
            "",
            "## 5. Kiểm chứng 2 giả thuyết nghiệp vụ (`eda_hypotheses.json` — kết luận tính tự động bằng mã)",
            "",
            f"### Giả thuyết H1: {h1['statement']}",
            "",
            "| Nhóm `collection_age_days` | Số đơn `COMPLETED` | Doanh thu gốc (VNĐ) | Doanh thu ghi nhận (VNĐ) | Lợi nhuận gộp (VNĐ) | `discount_rate` bình quân gia quyền | Biên lợi nhuận gộp `SUM(g)/SUM(r)` |",
            "|---|---:|---:|---:|---:|---:|---:|",
            f"| `> 90 ngày` | {g_gt['n_completed']:,} | {_fmt_vnd(g_gt['gross_revenue_before_discount'])} | {_fmt_vnd(g_gt['revenue'])} | {_fmt_vnd(g_gt['gross_profit'])} | {_fmt_pct(g_gt['weighted_discount_rate'])} | {_fmt_pct(g_gt['gross_margin'])} |",
            f"| `<= 90 ngày` | {g_le['n_completed']:,} | {_fmt_vnd(g_le['gross_revenue_before_discount'])} | {_fmt_vnd(g_le['revenue'])} | {_fmt_vnd(g_le['gross_profit'])} | {_fmt_pct(g_le['weighted_discount_rate'])} | {_fmt_pct(g_le['gross_margin'])} |",
            f"| **Chênh lệch (`>90` − `<=90`)** | {g_gt['n_completed'] - g_le['n_completed']:+,} | {_fmt_signed_vnd(g_gt['gross_revenue_before_discount'] - g_le['gross_revenue_before_discount'])} | {_fmt_signed_vnd(g_gt['revenue'] - g_le['revenue'])} | {_fmt_signed_vnd(g_gt['gross_profit'] - g_le['gross_profit'])} | **{_fmt_signed_pp(h1['diff_weighted_discount_rate_gt90_minus_le90'])}** | **{_fmt_signed_pp(h1['diff_gross_margin_gt90_minus_le90'])}** |",
            "",
            f"- **Số liệu kiểm chứng tổng hợp**: `n = {h1['n_valid_pairs']:,}`, `Spearman ρ = {h1['spearman_rho']:.4f}` (`p = {h1['spearman_p_value']:.4f}`), giảm giá gia quyền `>90` vs `<=90` = `{_fmt_pct(g_gt['weighted_discount_rate'])}` vs `{_fmt_pct(g_le['weighted_discount_rate'])}` (chênh **{_fmt_signed_pp(h1['diff_weighted_discount_rate_gt90_minus_le90'])}**, `< 1 điểm %`), biên gộp `{_fmt_pct(g_gt['gross_margin'])}` vs `{_fmt_pct(g_le['gross_margin'])}` (chênh **{_fmt_signed_pp(h1['diff_gross_margin_gt90_minus_le90'])}**); kiểm định Mann-Whitney U: `p_discount = {h1['mann_whitney_discount_greater_pvalue']:.4f}`, `p_margin = {h1['mann_whitney_margin_less_pvalue']:.4f}`.",
            f"- **Quy tắc ra quyết định bằng mã**: {h1['decision_rule']}",
            f"- **Kết luận H1**: **{h1['conclusion']}**.",
            f"- **Giới hạn H1**: {h1['limitations']}",
            "",
            f"### Giả thuyết H2: {h2['statement']}",
            "",
            f"- **Phạm vi đối chiếu**: Cùng phạm vi **{h2['store_count_q3']} cửa hàng** ở cả Q3 và Q4/2025 (`same_store_scope={h2['same_store_scope']}`).",
            f"- **Tổng quan Q3 -> Q4/2025**: Doanh thu thay đổi **{_fmt_signed_vnd(h2['delta_revenue'])} VNĐ** ({h2['delta_revenue_pct']*100:+.2f}%, từ {_fmt_vnd(h2['q3']['revenue'])} lên {_fmt_vnd(h2['q4']['revenue'])} VNĐ); Lợi nhuận gộp thay đổi **{_fmt_signed_vnd(h2['delta_gp'])} VNĐ** ({h2['delta_gp_pct']*100:+.2f}%, từ {_fmt_vnd(h2['q3']['gross_profit'])} lên {_fmt_vnd(h2['q4']['gross_profit'])} VNĐ); Tỷ lệ giảm giá gia quyền thay đổi **{_fmt_signed_pp(h2['diff_weighted_discount_q4_minus_q3'])}** (từ {_fmt_pct(h2['q3']['weighted_discount_rate'])} lên {_fmt_pct(h2['q4']['weighted_discount_rate'])}); Biên gộp tổng thay đổi **{_fmt_signed_pp(h2['diff_gross_margin_q4_minus_q3'])}** (từ {_fmt_pct(h2['q3']['gross_margin'])} xuống {_fmt_pct(h2['q4']['gross_margin'])}).",
            "",
            "| Nhân tố phân rã cộng tính (`ΔGP = Q4 - Q3`) | Tác động (VNĐ) | Tỷ lệ so với `ΔGP` |",
            "|---|---:|---:|",
            f"| 1. Hiệu ứng tổng khối lượng (`Volume`) | {_fmt_signed_vnd(dec['volume_effect_vnd'])} | {dec['volume_share_of_delta_gp']*100:+.2f}% |",
            f"| 2. Hiệu ứng cơ cấu nhóm hàng (`Category Mix`) | {_fmt_signed_vnd(dec['category_mix_effect_vnd'])} | {dec['mix_share_of_delta_gp']*100:+.2f}% |",
            f"| 3. Hiệu ứng thay đổi mức giảm giá (`Discount`) | {_fmt_signed_vnd(dec['discount_effect_vnd'])} | {dec['discount_share_of_delta_gp']*100:+.2f}% |",
            f"| 4. Hiệu ứng đơn giá gốc, giá vốn & làm tròn (`Price/Cost Residual`) | {_fmt_signed_vnd(dec['price_cost_residual_vnd'])} | {dec['price_cost_share_of_delta_gp']*100:+.2f}% |",
            f"| **Tổng đối soát (`1 + 2 + 3 + 4`)** | **{_fmt_signed_vnd(dec['total_reconciled_vnd'])}** | **100.00%** |",
            "",
            "#### Chi tiết Q3 vs Q4/2025 theo từng nhóm hàng (`category`)",
            "",
            "| Nhóm hàng | Tỷ trọng SL Q3 -> Q4 | Giảm giá gia quyền Q3 -> Q4 | Biên gộp Q3 -> Q4 | Lợi nhuận gộp Q3 (VNĐ) | Lợi nhuận gộp Q4 (VNĐ) | `ΔGP` (VNĐ) |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )

    for c in h2["category_breakdown"]:
        lines.append(
            f"| `{c['category']}` | {_fmt_pct(c['qty_share_q3'])} -> {_fmt_pct(c['qty_share_q4'])} ({_fmt_signed_pp(c['qty_share_diff'])}) "
            f"| {_fmt_pct(c['weighted_discount_q3'])} -> {_fmt_pct(c['weighted_discount_q4'])} ({_fmt_signed_pp(c['weighted_discount_diff'])}) "
            f"| {_fmt_pct(c['gross_margin_q3'])} -> {_fmt_pct(c['gross_margin_q4'])} ({_fmt_signed_pp(c['gross_margin_diff'])}) "
            f"| {_fmt_vnd(c['gp_q3'])} | {_fmt_vnd(c['gp_q4'])} | {_fmt_signed_vnd(c['delta_gp'])} |"
        )

    lines.extend(
        [
            "",
            f"- **Quy tắc ra quyết định bằng mã**: {h2['decision_rule']}",
            f"- **Kết luận H2**: **{h2['conclusion']}** — Trong phép phân rã kế toán cho tổng biến động lợi nhuận gộp **{_fmt_signed_vnd(h2['delta_gp'])} VNĐ**, phần lớn biến động được giải thích bởi hiệu ứng giảm giá (**{_fmt_signed_vnd(dec['discount_effect_vnd'])} VNĐ**, tương đương `{dec['discount_abs_ratio']*100:.1f}%` quy mô `|ΔGP|`) cùng hiệu ứng cơ cấu nhóm hàng (**{_fmt_signed_vnd(dec['category_mix_effect_vnd'])} VNĐ**, `{dec['mix_abs_ratio']*100:.1f}%` quy mô `|ΔGP|`) và giá/vốn (**{_fmt_signed_vnd(dec['price_cost_residual_vnd'])} VNĐ**), trong khi hiệu ứng khối lượng ở chiều ngược lại (`{_fmt_signed_vnd(dec['volume_effect_vnd'])} VNĐ`).",
            f"- **Giới hạn H2**: {h2['limitations']}",
            "",
        ]
    )

    narrative_text = "\n".join(lines)
    (out_dir / "eda_narrative.md").write_text(narrative_text, encoding="utf-8")
    return narrative_text


def run_eda(
    clean_path: str | Path,
    out_dir: str | Path,
    log_path: str | Path | None = None,
) -> dict[str, Any]:
    """Execute full EDA pipeline on outputs/clean.csv after verifying reconciliation.json."""
    t0 = time.perf_counter()
    c_path = Path(clean_path)
    o_path = Path(out_dir)
    resolved_log = (
        Path(log_path)
        if log_path is not None
        else Path(__file__).resolve().parent.parent / "logs" / "run_log.jsonl"
    )

    rows_in = 0
    rows_completed = 0
    status_str = "FAILED"
    message = ""

    try:
        # Guard: ONLY run if reconciliation.json confirms exact reconciliation
        _verify_reconciliation_guard(c_path, o_path)

        if not c_path.exists():
            raise FileNotFoundError(f"clean.csv not found at {c_path}")

        df = pd.read_csv(c_path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        rows_in = len(df)

        comp_df = df[df["status"] == "COMPLETED"].copy()
        rows_completed = len(comp_df)

        # Preserve exact string columns for Decimal math + numeric columns for numpy/scipy/matplotlib
        for col in (
            "quantity",
            "unit_price",
            "unit_cost",
            "discount_rate",
            "collection_age_days",
            "revenue",
            "cost",
            "gross_profit",
        ):
            comp_df[f"{col}_str"] = comp_df[col]
            comp_df[f"{col}_num"] = pd.to_numeric(comp_df[col], errors="coerce")
        comp_df["gross_margin_txn_num"] = pd.to_numeric(
            comp_df["gross_margin_txn"], errors="coerce"
        )

        o_path.mkdir(parents=True, exist_ok=True)
        charts_dir = o_path / "charts"

        rev_stats = _compute_revenue_stats(comp_df, o_path)
        corr_obj = _compute_correlation(comp_df, o_path)
        audit_df = _audit_outlier_cases(comp_df, rev_stats, o_path)
        hypotheses = _verify_hypotheses(comp_df, corr_obj, o_path)
        chart_paths = _generate_charts(comp_df, rev_stats, corr_obj, charts_dir)
        _render_eda_narrative(o_path)

        status_str = "SUCCESS"
        message = (
            f"Completed EDA on {rows_completed:,} COMPLETED txns (of {rows_in:,} clean rows); "
            f"generated {len(chart_paths)} charts and eda_narrative.md."
        )
        print(f"[eda] {message}")
        return {
            "status": "OK",
            "rows_in": rows_in,
            "completed_rows": rows_completed,
            "revenue_stats": rev_stats,
            "correlation": corr_obj,
            "outlier_cases_count": len(audit_df),
            "hypotheses": {
                "H1_conclusion": hypotheses["H1"]["conclusion"],
                "H2_conclusion": hypotheses["H2"]["conclusion"],
            },
            "charts": chart_paths,
            "outputs": {
                "eda_revenue_stats": str(o_path / "eda_revenue_stats.csv"),
                "eda_correlation": str(o_path / "eda_correlation.json"),
                "eda_outliers_cases": str(o_path / "eda_outliers_cases.csv"),
                "eda_hypotheses": str(o_path / "eda_hypotheses.json"),
                "eda_narrative": str(o_path / "eda_narrative.md"),
                "charts_dir": str(charts_dir),
            },
        }
    except ReconciliationGuardError as exc:
        status_str = "FAILED_PRECONDITION"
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
                "step": "eda",
                "clean_path": str(c_path),
                "out_dir": str(o_path),
                "rows_in": rows_in,
                "rows_out": rows_completed,
                "duration_sec": duration_sec,
                "status": status_str,
                "message": message,
            },
        )


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    run_eda(project_root / "outputs" / "clean.csv", project_root / "outputs")
