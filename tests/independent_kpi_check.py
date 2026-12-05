"""Independent KPI cross-check without pandas groupby.

Recomputes 3 core KPIs (total_revenue, total_gross_profit, target_attainment_rate)
from outputs/clean.csv and data/raw/targets.csv using TWO completely independent paths:
  1. Pure Python csv.DictReader + decimal.Decimal loop
  2. DuckDB SQL query
and compares both against outputs/kpi_overall.csv and outputs/kpi_by_month_store.csv.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb


def _compute_via_csv_decimal(
    clean_path: Path, targets_path: Path
) -> dict[str, Any]:
    """Independent Path 1: pure csv.DictReader + Decimal loop (zero pandas)."""
    total_rev = Decimal("0")
    total_gp = Decimal("0")
    ms_rev: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0"))
    ms_gp: dict[tuple[str, str], Decimal] = defaultdict(lambda: Decimal("0"))

    with clean_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            r = Decimal(row["revenue"].strip())
            g = Decimal(row["gross_profit"].strip())
            key = (row["month"].strip(), row["store_id"].strip().upper())
            total_rev += r
            total_gp += g
            ms_rev[key] += r
            ms_gp[key] += g

    targets_map: dict[tuple[str, str], Decimal] = {}
    with targets_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            key = (row["month"].strip(), row["store_id"].strip().upper())
            targets_map[key] = Decimal(row["revenue_target"].strip().replace(",", ""))

    rev_with_target = Decimal("0")
    total_target = Decimal("0")
    ms_attainment: dict[tuple[str, str], float | None] = {}
    for key, r_val in ms_rev.items():
        if key in targets_map:
            t_val = targets_map[key]
            rev_with_target += r_val
            total_target += t_val
            ms_attainment[key] = float(r_val / t_val) if t_val != 0 else None
        else:
            ms_attainment[key] = None

    overall_att = float(rev_with_target / total_target) if total_target != 0 else None
    return {
        "total_revenue": total_rev,
        "total_gross_profit": total_gp,
        "total_target": total_target,
        "target_attainment_rate": overall_att,
        "ms_rev": dict(ms_rev),
        "ms_gp": dict(ms_gp),
        "ms_attainment": ms_attainment,
    }


def _compute_via_duckdb_sql(
    clean_path: Path, targets_path: Path
) -> dict[str, Any]:
    """Independent Path 2: DuckDB SQL directly on CSV files (zero pandas)."""
    con = duckdb.connect()
    try:
        clean_sql = str(clean_path).replace("\\", "/")
        tgt_sql = str(targets_path).replace("\\", "/")
        query = f"""
        WITH clean_ms AS (
            SELECT
                TRIM(month) AS month,
                UPPER(TRIM(store_id)) AS store_id,
                SUM(CAST(revenue AS HUGEINT)) AS rev,
                SUM(CAST(gross_profit AS HUGEINT)) AS gp
            FROM read_csv('{clean_sql}', all_varchar=true, header=true)
            GROUP BY 1, 2
        ),
        tgt AS (
            SELECT
                TRIM(month) AS month,
                UPPER(TRIM(store_id)) AS store_id,
                CAST(REPLACE(TRIM(revenue_target), ',', '') AS HUGEINT) AS revenue_target
            FROM read_csv('{tgt_sql}', all_varchar=true, header=true)
        ),
        joined AS (
            SELECT
                c.month,
                c.store_id,
                c.rev,
                c.gp,
                t.revenue_target
            FROM clean_ms c
            LEFT JOIN tgt t
              ON c.month = t.month AND c.store_id = t.store_id
        )
        SELECT
            SUM(rev) AS total_revenue,
            SUM(gp) AS total_gross_profit,
            SUM(CASE WHEN revenue_target IS NOT NULL THEN rev ELSE 0 END) AS rev_with_target,
            SUM(revenue_target) AS total_target
        FROM joined
        """
        row = con.execute(query).fetchone()
    finally:
        con.close()

    assert row is not None
    total_rev = Decimal(str(row[0]))
    total_gp = Decimal(str(row[1]))
    rev_with_target = Decimal(str(row[2]))
    total_target = Decimal(str(row[3])) if row[3] is not None else Decimal("0")
    overall_att = float(rev_with_target / total_target) if total_target != 0 else None
    return {
        "total_revenue": total_rev,
        "total_gross_profit": total_gp,
        "total_target": total_target,
        "target_attainment_rate": overall_att,
    }


def _read_main_outputs(out_dir: Path) -> dict[str, Any]:
    """Read outputs/kpi_overall.csv and outputs/kpi_by_month_store.csv with csv.DictReader."""
    with (out_dir / "kpi_overall.csv").open("r", encoding="utf-8-sig", newline="") as handle:
        ov = next(csv.DictReader(handle))

    ms_rows: dict[tuple[str, str], dict[str, str]] = {}
    with (out_dir / "kpi_by_month_store.csv").open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            ms_rows[(row["month"].strip(), row["store_id"].strip().upper())] = row

    return {
        "total_revenue": Decimal(ov["total_revenue"].strip()),
        "total_gross_profit": Decimal(ov["total_gross_profit"].strip()),
        "target_attainment_rate": (
            float(ov["target_attainment_rate"].strip())
            if ov["target_attainment_rate"].strip()
            else None
        ),
        "ms_rows": ms_rows,
    }


def run_independent_kpi_check(
    clean_path: str | Path = "outputs/clean.csv",
    targets_path: str | Path = "data/raw/targets.csv",
    out_dir: str | Path = "outputs",
) -> list[dict[str, Any]]:
    """Run independent verification and print comparison table."""
    c_path = Path(clean_path)
    t_path = Path(targets_path)
    o_path = Path(out_dir)

    main_res = _read_main_outputs(o_path)
    ind_csv = _compute_via_csv_decimal(c_path, t_path)
    ind_duck = _compute_via_duckdb_sql(c_path, t_path)

    # Compare 3 overall KPIs
    diff_rev_csv = main_res["total_revenue"] - ind_csv["total_revenue"]
    diff_rev_duck = main_res["total_revenue"] - ind_duck["total_revenue"]

    diff_gp_csv = main_res["total_gross_profit"] - ind_csv["total_gross_profit"]
    diff_gp_duck = main_res["total_gross_profit"] - ind_duck["total_gross_profit"]

    att_main = main_res["target_attainment_rate"]
    att_csv = ind_csv["target_attainment_rate"]
    att_duck = ind_duck["target_attainment_rate"]
    diff_att_csv = (
        abs(att_main - att_csv)
        if (att_main is not None and att_csv is not None)
        else (0.0 if att_main is None and att_csv is None else float("inf"))
    )
    diff_att_duck = (
        abs(att_main - att_duck)
        if (att_main is not None and att_duck is not None)
        else (0.0 if att_main is None and att_duck is None else float("inf"))
    )

    # Also verify all (month, store_id) cells match independently
    ms_mismatches = 0
    for key, m_row in main_res["ms_rows"].items():
        m_rev = Decimal(m_row["total_revenue"].strip())
        m_gp = Decimal(m_row["total_gross_profit"].strip())
        m_att_s = m_row["target_attainment_rate"].strip()
        m_att = float(m_att_s) if m_att_s else None

        i_rev = ind_csv["ms_rev"][key]
        i_gp = ind_csv["ms_gp"][key]
        i_att = ind_csv["ms_attainment"][key]

        if m_rev != i_rev or m_gp != i_gp:
            ms_mismatches += 1
        elif (m_att is None) != (i_att is None):
            ms_mismatches += 1
        elif m_att is not None and i_att is not None and abs(m_att - i_att) > 1e-12:
            ms_mismatches += 1

    rows = [
        {
            "kpi": "total_revenue (VNĐ)",
            "main": f"{int(main_res['total_revenue']):,}",
            "independent_csv_decimal": f"{int(ind_csv['total_revenue']):,}",
            "independent_duckdb_sql": f"{int(ind_duck['total_revenue']):,}",
            "diff_csv": str(diff_rev_csv),
            "diff_duckdb": str(diff_rev_duck),
            "match": (diff_rev_csv == 0 and diff_rev_duck == 0),
        },
        {
            "kpi": "total_gross_profit (VNĐ)",
            "main": f"{int(main_res['total_gross_profit']):,}",
            "independent_csv_decimal": f"{int(ind_csv['total_gross_profit']):,}",
            "independent_duckdb_sql": f"{int(ind_duck['total_gross_profit']):,}",
            "diff_csv": str(diff_gp_csv),
            "diff_duckdb": str(diff_gp_duck),
            "match": (diff_gp_csv == 0 and diff_gp_duck == 0),
        },
        {
            "kpi": "target_attainment_rate",
            "main": f"{att_main:.10f}" if att_main is not None else "NA",
            "independent_csv_decimal": f"{att_csv:.10f}" if att_csv is not None else "NA",
            "independent_duckdb_sql": f"{att_duck:.10f}" if att_duck is not None else "NA",
            "diff_csv": f"{diff_att_csv:.2e}",
            "diff_duckdb": f"{diff_att_duck:.2e}",
            "match": (diff_att_csv < 1e-12 and diff_att_duck < 1e-12),
        },
    ]

    print("=== ĐỐI CHIẾU KPI ĐỘC LẬP (Chính vs csv+Decimal vs DuckDB SQL vs Chênh lệch) ===")
    header = (
        f"{'KPI':<28} | {'Chính (kpi.py)':>18} | {'Độc lập (csv+Dec)':>18} | "
        f"{'Độc lập (DuckDB)':>18} | {'Lệch (csv)':>10} | {'Lệch (SQL)':>10} | {'Khớp'}"
    )
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r['kpi']:<28} | {r['main']:>18} | {r['independent_csv_decimal']:>18} | "
            f"{r['independent_duckdb_sql']:>18} | {r['diff_csv']:>10} | {r['diff_duckdb']:>10} | "
            f"{'PASS' if r['match'] else 'FAIL'}"
        )
    print(
        f"\nKiểm tra chi tiết cấp (month, store_id): {len(main_res['ms_rows'])} ô, "
        f"số ô lệch = {ms_mismatches} ({'PASS' if ms_mismatches == 0 else 'FAIL'})"
    )

    assert all(r["match"] for r in rows), f"Overall independent KPI mismatch: {rows}"
    assert ms_mismatches == 0, f"Found {ms_mismatches} mismatched (month, store_id) cells"
    return rows


def test_independent_kpi_matches_main() -> None:
    root = Path(__file__).resolve().parent.parent
    rows = run_independent_kpi_check(
        root / "outputs" / "clean.csv",
        root / "data" / "raw" / "targets.csv",
        root / "outputs",
    )
    assert all(r["match"] for r in rows)


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    run_independent_kpi_check(
        root / "outputs" / "clean.csv",
        root / "data" / "raw" / "targets.csv",
        root / "outputs",
    )
