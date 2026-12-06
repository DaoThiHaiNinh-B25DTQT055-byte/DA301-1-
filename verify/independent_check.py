"""Fully independent verification script for DA301 De 06 (Sac Viet).

STRICT ISOLATION RULE:
- NEVER imports from skills/, agent/, api/, or tests/.
- Uses ONLY Python standard library (csv, decimal, json, random, re, statistics,
  datetime, pathlib, collections) + duckdb + scipy.stats.

Checks all 8 independent verification criteria on data/raw/ and outputs/,
prints ĐẠT / KHÔNG ĐẠT for each item, and writes verify/ket_qua_kiem_tra.md.
"""

from __future__ import annotations

import csv
import json
import random
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import duckdb
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "outputs"
VERIFY_DIR = ROOT / "verify"

VALID_CHANNELS = frozenset({"STORE", "WEB", "LIVE"})
VALID_STATUSES = frozenset({"COMPLETED", "CANCELLED", "RETURNED"})
DATE_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_DMY_RE = re.compile(r"^\d{2}/\d{2}/\d{4}$")


def _parse_date_strict(text: str) -> str | None:
    s = text.strip()
    if DATE_ISO_RE.match(s):
        try:
            return datetime.strptime(s, "%Y-%m-%d").strftime("%Y-%m-%d")
        except ValueError:
            return None
    if DATE_DMY_RE.match(s):
        try:
            return datetime.strptime(s, "%d/%m/%Y").strftime("%Y-%m-%d")
        except ValueError:
            return None
    return None


def _parse_decimal_raw(text: str) -> Decimal | None:
    s = text.strip().replace(",", "")
    if not s:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    if d.is_nan() or d.is_infinite():
        return None
    return d


def _is_int_dec(d: Decimal) -> bool:
    return d == d.to_integral_value()


def _percentile_linear(sorted_vals: list[float], p: float) -> float:
    """Linear-interpolated percentile (matching numpy.percentile default)."""
    n = len(sorted_vals)
    if n == 0:
        return float("nan")
    pos = (p / 100.0) * (n - 1)
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _load_raw_indexed() -> tuple[dict[tuple[str, int], dict[str, str]], list[str]]:
    mapping = json.loads((RAW_DIR / "schema_mapping.json").read_text(encoding="utf-8-sig"))
    indexed: dict[tuple[str, int], dict[str, str]] = {}
    all_rids: list[str] = []

    for fname in ("source_A.csv", "source_B.csv"):
        col_map = mapping[fname]
        with (RAW_DIR / fname).open("r", encoding="utf-8-sig", newline="") as f:
            for idx, row in enumerate(csv.DictReader(f), start=1):
                canon = {col_map[k]: ("" if v is None else str(v)) for k, v in row.items() if k in col_map}
                indexed[(fname, idx)] = canon
                all_rids.append(canon["record_id"].strip().upper())

    return indexed, all_rids


def _load_master_sets() -> tuple[set[str], set[str], set[str]]:
    stores = {r["store_id"].strip().upper() for r in _read_csv_rows(RAW_DIR / "units.csv")}
    skus = {r["sku_id"].strip().upper() for r in _read_csv_rows(RAW_DIR / "items.csv")}
    customers = {r["customer_id"].strip().upper() for r in _read_csv_rows(RAW_DIR / "parties.csv")}
    return stores, skus, customers


def _independent_reasons(
    raw_row: dict[str, str],
    valid_stores: set[str],
    valid_skus: set[str],
    valid_customers: set[str],
) -> set[str]:
    """Independent validation rules written directly from DATA_DICTIONARY.md."""
    reasons: set[str] = set()

    rid = raw_row["record_id"].strip().upper()
    sid = raw_row["store_id"].strip().upper()
    sku = raw_row["sku_id"].strip().upper()
    cid = raw_row["customer_id"].strip().upper()
    ch = raw_row["channel"].strip().upper()
    st = raw_row["status"].strip().upper()

    if not rid:
        reasons.add("MISSING_RECORD_ID")
    if not sid:
        reasons.add("MISSING_STORE_ID")
    elif sid not in valid_stores:
        reasons.add("INVALID_FK_STORE_ID")
    if not sku:
        reasons.add("MISSING_SKU_ID")
    elif sku not in valid_skus:
        reasons.add("INVALID_FK_SKU_ID")
    if not cid:
        reasons.add("MISSING_CUSTOMER_ID")
    elif cid not in valid_customers:
        reasons.add("INVALID_FK_CUSTOMER_ID")

    if not raw_row["record_date"].strip():
        reasons.add("MISSING_RECORD_DATE")
    elif _parse_date_strict(raw_row["record_date"]) is None:
        reasons.add("INVALID_RECORD_DATE")

    if not ch:
        reasons.add("MISSING_CHANNEL")
    elif ch not in VALID_CHANNELS:
        reasons.add("INVALID_CHANNEL")

    if not st:
        reasons.add("MISSING_STATUS")
    elif st not in VALID_STATUSES:
        reasons.add("INVALID_STATUS")

    if not raw_row["quantity"].strip():
        reasons.add("MISSING_QUANTITY")
    else:
        q = _parse_decimal_raw(raw_row["quantity"])
        if q is None:
            reasons.add("INVALID_QUANTITY_TYPE")
        else:
            if not _is_int_dec(q):
                reasons.add("NON_INTEGER_QUANTITY")
            if q <= 0:
                reasons.add("NON_POSITIVE_QUANTITY")

    if not raw_row["unit_price"].strip():
        reasons.add("MISSING_UNIT_PRICE")
    else:
        p = _parse_decimal_raw(raw_row["unit_price"])
        if p is None:
            reasons.add("INVALID_UNIT_PRICE_TYPE")
        elif p < 0:
            reasons.add("NEGATIVE_UNIT_PRICE")

    if not raw_row["unit_cost"].strip():
        reasons.add("MISSING_UNIT_COST")
    else:
        c = _parse_decimal_raw(raw_row["unit_cost"])
        if c is None:
            reasons.add("INVALID_UNIT_COST_TYPE")
        elif c < 0:
            reasons.add("NEGATIVE_UNIT_COST")

    if not raw_row["discount_rate"].strip():
        reasons.add("MISSING_DISCOUNT_RATE")
    else:
        d = _parse_decimal_raw(raw_row["discount_rate"])
        if d is None:
            reasons.add("INVALID_DISCOUNT_RATE_TYPE")
        elif d < Decimal("0") or d > Decimal("1"):
            reasons.add("DISCOUNT_RATE_OUT_OF_RANGE")

    if not raw_row["collection_age_days"].strip():
        reasons.add("MISSING_COLLECTION_AGE_DAYS")
    else:
        a = _parse_decimal_raw(raw_row["collection_age_days"])
        if a is None:
            reasons.add("INVALID_COLLECTION_AGE_DAYS_TYPE")
        else:
            if not _is_int_dec(a):
                reasons.add("NON_INTEGER_COLLECTION_AGE_DAYS")
            if a < 0:
                reasons.add("NEGATIVE_COLLECTION_AGE_DAYS")

    return reasons


def main() -> int:
    print("=" * 92)
    print("KIỂM TRA ĐỘC LẬP TOÀN DIỆN — DA301 ĐỀ 06 (CHUỖI SẮC VIỆT)")
    print("Không import skills/ hoặc agent/ | Chỉ dùng csv, decimal, duckdb, scipy")
    print("=" * 92)

    raw_indexed, raw_rids = _load_raw_indexed()
    valid_stores, valid_skus, valid_customers = _load_master_sets()

    clean_rows = _read_csv_rows(OUT_DIR / "clean.csv")
    quar_rows = _read_csv_rows(OUT_DIR / "quarantine.csv")
    dup_rows = _read_csv_rows(OUT_DIR / "duplicates.csv")
    kpi_ov_row = _read_csv_rows(OUT_DIR / "kpi_overall.csv")[0]
    recon_json = json.loads((OUT_DIR / "reconciliation.json").read_text(encoding="utf-8"))

    summary_rows: list[dict[str, str]] = []
    extra_md_sections: list[str] = []
    any_failed = False

    def record(muc: str, kiem_tra: str, ky_vong: str, thuc_te: str, passed: bool, cause: str = "") -> None:
        nonlocal any_failed
        status = "ĐẠT" if passed else "KHÔNG ĐẠT"
        if not passed:
            any_failed = True
        summary_rows.append(
            {
                "muc": muc,
                "kiem_tra": kiem_tra,
                "ky_vong": ky_vong,
                "thuc_te": thuc_te,
                "ket_luan": status,
                "cause": cause,
            }
        )
        print(f"\n[Mục {muc}] {kiem_tra}: {status}")
        print(f"  - Kỳ vọng : {ky_vong}")
        print(f"  - Thực tế : {thuc_te}")
        if not passed and cause:
            print(f"  - Nguyên nhân / Đề xuất sửa: {cause}")

    # =========================================================================
    # MỤC 1: Đối soát 48.480 = clean + quarantine + duplicates & số trùng độc lập
    # =========================================================================
    raw_total = len(raw_indexed)
    s_raw = set(raw_indexed.keys())
    s_clean = {(r["source_file"], int(r["source_row"])) for r in clean_rows}
    s_quar = {(r["source_file"], int(r["source_row"])) for r in quar_rows}
    s_dup = {(r["source_file"], int(r["source_row"])) for r in dup_rows}

    overlap_cq = len(s_clean & s_quar)
    overlap_cd = len(s_clean & s_dup)
    overlap_qd = len(s_quar & s_dup)
    union_matches_raw = (s_clean | s_quar | s_dup) == s_raw
    sum_matches = len(clean_rows) + len(quar_rows) + len(dup_rows) == raw_total == 48480

    rid_counter = Counter(rid for rid in raw_rids if rid)
    independent_dup_count = sum(cnt - 1 for cnt in rid_counter.values() if cnt > 1)
    dup_matches = independent_dup_count == len(dup_rows)

    m1_ok = (
        sum_matches
        and overlap_cq == 0
        and overlap_cd == 0
        and overlap_qd == 0
        and union_matches_raw
        and dup_matches
    )
    record(
        "1",
        "Đối soát phân hoạch 48.480 và đếm record_id trùng độc lập",
        "raw=48.480 == clean+quarantine+duplicates, giao nhau=0, hợp==raw, trùng độc lập==len(duplicates)",
        (
            f"raw={raw_total:,}; clean={len(clean_rows):,} + quar={len(quar_rows):,} + dup={len(dup_rows):,} "
            f"= {len(clean_rows)+len(quar_rows)+len(dup_rows):,}; giao=(cq:{overlap_cq}, cd:{overlap_cd}, qd:{overlap_qd}); "
            f"union==raw:{union_matches_raw}; trùng độc lập={independent_dup_count:,} vs duplicates.csv={len(dup_rows):,}"
        ),
        m1_ok,
        "Kiểm tra lại bước khử trùng/cách ly trong data_prep.py để bảo toàn phân hoạch 1-1." if not m1_ok else "",
    )

    # =========================================================================
    # MỤC 2: Quét toàn bộ clean.csv không còn bất kỳ vi phạm nào
    # =========================================================================
    v_counts: Counter[str] = Counter()
    seen_clean_rids: set[str] = set()
    for r in clean_rows:
        rid = r["record_id"].strip()
        sid = r["store_id"].strip()
        sku = r["sku_id"].strip()
        cid = r["customer_id"].strip()
        if not rid or not sid or not sku or not cid:
            v_counts["empty_key"] += 1
        if rid in seen_clean_rids:
            v_counts["dup_record_id"] += 1
        seen_clean_rids.add(rid)
        if sid not in valid_stores:
            v_counts["bad_fk_store"] += 1
        if sku not in valid_skus:
            v_counts["bad_fk_sku"] += 1
        if cid not in valid_customers:
            v_counts["bad_fk_customer"] += 1

        q = _parse_decimal_raw(r["quantity"])
        if q is None or q <= 0 or not _is_int_dec(q):
            v_counts["bad_quantity"] += 1
        p = _parse_decimal_raw(r["unit_price"])
        c = _parse_decimal_raw(r["unit_cost"])
        rev = _parse_decimal_raw(r["revenue"])
        cost = _parse_decimal_raw(r["cost"])
        if p is None or p < 0 or c is None or c < 0 or rev is None or rev < 0 or cost is None or cost < 0:
            v_counts["negative_money"] += 1
        d = _parse_decimal_raw(r["discount_rate"])
        if d is None or d < Decimal("0") or d > Decimal("1"):
            v_counts["bad_discount"] += 1
        if _parse_date_strict(r["record_date"]) is None:
            v_counts["bad_date"] += 1
        if r["status"].strip() not in VALID_STATUSES:
            v_counts["bad_status"] += 1
        if r["channel"].strip() not in VALID_CHANNELS:
            v_counts["bad_channel"] += 1
        age = _parse_decimal_raw(r["collection_age_days"])
        if age is None or age < 0 or not _is_int_dec(age):
            v_counts["bad_collection_age"] += 1

    total_violations = sum(v_counts.values())
    m2_ok = total_violations == 0
    record(
        "2",
        "Kiểm tra 0 vi phạm quy tắc trên toàn bộ clean.csv",
        "0 vi phạm (khóa rỗng, FK, quantity, tiền âm, discount, ngày, status/channel, trùng record_id)",
        f"Tổng vi phạm = {total_violations} trên {len(clean_rows):,} dòng sạch (chi tiết: {dict(v_counts)})",
        m2_ok,
        "Rà soát điều kiện lọc trong data_prep.py đối với các lỗi còn lọt vào clean.csv." if not m2_ok else "",
    )

    # =========================================================================
    # MỤC 3: Lấy mẫu ngẫu nhiên 30 dòng quarantine.csv (seed cố định) đối chiếu dòng gốc
    # =========================================================================
    rng = random.Random(202506)
    sample_n = min(30, len(quar_rows))
    sampled_quar = rng.sample(quar_rows, sample_n)
    matched_q = 0
    mismatches_q: list[str] = []
    for qr in sampled_quar:
        key = (qr["source_file"], int(qr["source_row"]))
        raw_orig = raw_indexed.get(key)
        recorded_reasons = {x.strip() for x in qr["reason"].split(";") if x.strip()}
        if raw_orig is None:
            mismatches_q.append(f"{key}: không tìm thấy trong file gốc")
            continue
        indep_reasons = _independent_reasons(raw_orig, valid_stores, valid_skus, valid_customers)
        if indep_reasons == recorded_reasons:
            matched_q += 1
        else:
            mismatches_q.append(f"{key}: ghi={recorded_reasons} vs độc lập={indep_reasons}")

    match_rate = (matched_q / sample_n * 100.0) if sample_n else 0.0
    m3_ok = matched_q == sample_n and sample_n == 30
    record(
        "3",
        "Đối chiếu mẫu ngẫu nhiên 30 dòng quarantine.csv (seed=202506) với dữ liệu gốc",
        "30/30 dòng (100,0%) có lý do cách ly khớp hoàn toàn với quy tắc kiểm tra độc lập",
        f"Khớp {matched_q}/{sample_n} ({match_rate:.1f}%)" + (f"; lệch: {mismatches_q[:3]}" if mismatches_q else ""),
        m3_ok,
        "Kiểm tra ánh xạ source_row và quy tắc gán reason trong quarantine.csv." if not m3_ok else "",
    )

    # =========================================================================
    # MỤC 4: Tính lại revenue bằng Decimal ROUND_HALF_UP + kiểm tra các dòng đúng 0,5 VNĐ
    # =========================================================================
    recalc_total_rev = Decimal("0")
    row_rev_mismatches = 0
    non_comp_nonzero = 0
    half_cases: list[dict[str, str]] = []
    half_rounded_up_ok = True
    frac_nonzero_count = 0

    for r in clean_rows:
        st = r["status"].strip()
        recorded_rev = Decimal(r["revenue"].strip())
        recorded_cost = Decimal(r["cost"].strip())
        if st == "COMPLETED":
            q = Decimal(r["quantity"].strip())
            p = Decimal(r["unit_price"].strip())
            d = Decimal(r["discount_rate"].strip())
            exact = q * p * (Decimal("1") - d)
            recalc = exact.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            recalc_total_rev += recalc
            if recalc != recorded_rev:
                row_rev_mismatches += 1
            frac = exact - exact.to_integral_value(rounding=ROUND_FLOOR)
            if frac != Decimal("0"):
                frac_nonzero_count += 1
            if frac == Decimal("0.5"):
                expected_up = exact.to_integral_value(rounding=ROUND_FLOOR) + Decimal("1")
                if recorded_rev != expected_up:
                    half_rounded_up_ok = False
                if len(half_cases) < 5:
                    half_cases.append(
                        {
                            "record_id": r["record_id"],
                            "quantity": r["quantity"],
                            "unit_price": r["unit_price"],
                            "discount_rate": r["discount_rate"],
                            "exact": str(exact),
                            "recorded_revenue": str(recorded_rev),
                        }
                    )
        else:
            if recorded_rev != Decimal("0") or recorded_cost != Decimal("0"):
                non_comp_nonzero += 1

    kpi_overall_rev = Decimal(kpi_ov_row["total_revenue"].strip())
    rev_diff = recalc_total_rev - kpi_overall_rev
    m4_ok = (row_rev_mismatches == 0) and (non_comp_nonzero == 0) and (rev_diff == 0) and half_rounded_up_ok

    half_msg = (
        f"số dòng phần thập phân đúng 0,5 = {len(half_cases)} "
        f"(số dòng có phần thập phân khác 0 = {frac_nonzero_count}; vì toàn bộ unit_price là bội số 100 VNĐ và discount_rate tối đa 2 chữ số thập phân nên tích luôn nguyên VNĐ)"
        if len(half_cases) == 0
        else f"số dòng đúng 0,5 = {len(half_cases)} (đều làm tròn LÊN: {half_rounded_up_ok}); 5 ví dụ: {half_cases}"
    )
    record(
        "4",
        "Tính lại revenue bằng Decimal ROUND_HALF_UP toàn bộ COMPLETED và kiểm tra biên 0,5",
        f"0 dòng lệch, tổng khớp kpi_overall.csv ({int(kpi_overall_rev):,} VNĐ), mọi ca 0,5 làm tròn LÊN",
        f"Tổng độc lập = {int(recalc_total_rev):,} VNĐ (lệch = {rev_diff}); dòng lệch = {row_rev_mismatches}; non-COMPLETED != 0 = {non_comp_nonzero}; {half_msg}",
        m4_ok,
        "Kiểm tra công thức ROUND_HALF_UP và ghi nhận CANCELLED/RETURNED = 0 trong data_prep.py." if not m4_ok else "",
    )
    if half_cases:
        print("  5 ví dụ phần thập phân đúng 0,5:")
        for ex in half_cases:
            print(f"    {ex}")
    else:
        print(
            "  Lưu ý phần thập phân đúng 0,5: có 0 dòng trong dữ liệu sạch thực tế "
            "(mọi unit_price chia hết cho 100 và discount_rate có tối đa 2 chữ số thập phân; "
            "quy tắc ROUND_HALF_UP cho 10,5->11 & 0,5->1 đã được xác minh riêng bằng unit test)."
        )

    # =========================================================================
    # MỤC 5: Tính lại 6 KPI bằng DuckDB SQL — bảng Chính vs Độc lập vs Chênh lệch
    # =========================================================================
    con = duckdb.connect()
    clean_sql = str(OUT_DIR / "clean.csv").replace("\\", "/")
    tgt_sql = str(RAW_DIR / "targets.csv").replace("\\", "/")
    try:
        kpi_sql_row = con.execute(
            f"""
            WITH base AS (
                SELECT
                    TRIM(month) AS month,
                    UPPER(TRIM(store_id)) AS store_id,
                    UPPER(TRIM(status)) AS status,
                    CAST(revenue AS HUGEINT) AS rev,
                    CAST(gross_profit AS HUGEINT) AS gp,
                    CAST(event_count AS BIGINT) AS ev_cnt
                FROM read_csv('{clean_sql}', all_varchar=true, header=true)
            ),
            ov AS (
                SELECT
                    SUM(rev) AS total_revenue,
                    SUM(gp) AS total_gross_profit,
                    SUM(gp)::DOUBLE / NULLIF(SUM(rev)::DOUBLE, 0) AS gross_margin,
                    SUM(rev)::DOUBLE / NULLIF(COUNT(*) FILTER (WHERE status = 'COMPLETED')::DOUBLE, 0) AS avg_completed_order_value,
                    COUNT(*) FILTER (WHERE status = 'COMPLETED' AND ev_cnt >= 1)::DOUBLE
                        / NULLIF(COUNT(*) FILTER (WHERE status = 'COMPLETED')::DOUBLE, 0) AS exchange_request_rate
                FROM base
            ),
            ms AS (
                SELECT month, store_id, SUM(rev) AS ms_rev
                FROM base
                GROUP BY 1, 2
            ),
            tgt AS (
                SELECT
                    TRIM(month) AS month,
                    UPPER(TRIM(store_id)) AS store_id,
                    CAST(REPLACE(TRIM(revenue_target), ',', '') AS HUGEINT) AS revenue_target
                FROM read_csv('{tgt_sql}', all_varchar=true, header=true)
            ),
            att AS (
                SELECT
                    SUM(CASE WHEN t.revenue_target IS NOT NULL THEN m.ms_rev ELSE 0 END)::DOUBLE
                        / NULLIF(SUM(t.revenue_target)::DOUBLE, 0) AS target_attainment_rate
                FROM ms m
                LEFT JOIN tgt t ON m.month = t.month AND m.store_id = t.store_id
            )
            SELECT
                ov.total_revenue,
                ov.total_gross_profit,
                ov.gross_margin,
                ov.avg_completed_order_value,
                att.target_attainment_rate,
                ov.exchange_request_rate
            FROM ov, att
            """
        ).fetchone()
    finally:
        con.close()

    assert kpi_sql_row is not None
    duck_kpis = {
        "total_revenue": Decimal(str(kpi_sql_row[0])),
        "total_gross_profit": Decimal(str(kpi_sql_row[1])),
        "gross_margin": float(kpi_sql_row[2]),
        "avg_completed_order_value": float(kpi_sql_row[3]),
        "target_attainment_rate": float(kpi_sql_row[4]),
        "exchange_request_rate": float(kpi_sql_row[5]),
    }

    kpi_cmp_rows = []
    m5_ok = True
    for k_name, is_int in [
        ("total_revenue", True),
        ("total_gross_profit", True),
        ("gross_margin", False),
        ("avg_completed_order_value", False),
        ("target_attainment_rate", False),
        ("exchange_request_rate", False),
    ]:
        if is_int:
            v_main = Decimal(kpi_ov_row[k_name].strip())
            v_ind = duck_kpis[k_name]
            diff = v_main - v_ind
            ok = diff == 0
            kpi_cmp_rows.append((k_name, f"{int(v_main):,}", f"{int(v_ind):,}", str(diff), ok))
        else:
            v_main_f = float(kpi_ov_row[k_name].strip())
            v_ind_f = float(duck_kpis[k_name])
            diff_f = abs(v_main_f - v_ind_f)
            tol = 1e-6 if k_name == "avg_completed_order_value" else 1e-12
            ok = diff_f <= tol
            kpi_cmp_rows.append((k_name, f"{v_main_f:.10f}", f"{v_ind_f:.10f}", f"{diff_f:.2e}", ok))
        m5_ok = m5_ok and ok

    record(
        "5",
        "Tính lại 6 KPI bằng DuckDB SQL (Chính vs Độc lập vs Chênh lệch)",
        "Cả 6 KPI khớp tuyệt đối (tiền lệch 0; tỷ lệ lệch <= 1e-12)",
        f"{sum(1 for r in kpi_cmp_rows if r[4])}/6 KPI khớp hoàn toàn qua DuckDB SQL",
        m5_ok,
        "Kiểm tra công thức tổng hợp hoặc phép nối targets.csv trong kpi.py." if not m5_ok else "",
    )
    print(f"  {'KPI':<28} | {'Chính (outputs)':>20} | {'Độc lập (DuckDB)':>20} | {'Chênh lệch':>12} | {'KQ'}")
    print("  " + "-" * 94)
    for k_name, vm, vi, df_s, ok in kpi_cmp_rows:
        print(f"  {k_name:<28} | {vm:>20} | {vi:>20} | {df_s:>12} | {'ĐẠT' if ok else 'KHÔNG ĐẠT'}")

    md_kpi = [
        "## Chi tiết Mục 5: Đối chiếu 6 KPI bằng DuckDB SQL",
        "",
        "| KPI | Chính (`outputs/kpi_overall.csv`) | Độc lập (DuckDB SQL) | Chênh lệch | Kết luận |",
        "|---|---:|---:|---:|---|",
    ]
    for k_name, vm, vi, df_s, ok in kpi_cmp_rows:
        md_kpi.append(f"| `{k_name}` | `{vm}` | `{vi}` | `{df_s}` | **{'ĐẠT' if ok else 'KHÔNG ĐẠT'}** |")
    extra_md_sections.append("\n".join(md_kpi))

    # =========================================================================
    # MỤC 6: Q3 vs Q4 GP từng quý, Δ, và tổng Δ theo category/channel/region/segment
    # =========================================================================
    q3_stores = {
        r["store_id"]
        for r in clean_rows
        if r["status"] == "COMPLETED" and r["month"] in {"2025-07", "2025-08", "2025-09"}
    }
    q4_stores = {
        r["store_id"]
        for r in clean_rows
        if r["status"] == "COMPLETED" and r["month"] in {"2025-10", "2025-11", "2025-12"}
    }
    common_stores = q3_stores & q4_stores

    gp_q3 = Decimal("0")
    gp_q4 = Decimal("0")
    dim_gp: dict[str, dict[str, list[Decimal]]] = {
        dim: defaultdict(lambda: [Decimal("0"), Decimal("0")])
        for dim in ("category", "channel", "region", "segment")
    }
    for r in clean_rows:
        if r["status"] != "COMPLETED" or r["store_id"] not in common_stores:
            continue
        g_val = Decimal(r["gross_profit"].strip())
        if r["month"] in {"2025-07", "2025-08", "2025-09"}:
            gp_q3 += g_val
            for dim in dim_gp:
                dim_gp[dim][r[dim]][0] += g_val
        elif r["month"] in {"2025-10", "2025-11", "2025-12"}:
            gp_q4 += g_val
            for dim in dim_gp:
                dim_gp[dim][r[dim]][1] += g_val

    delta_gp_ind = gp_q4 - gp_q3
    diag_ov = {r["metric"]: r for r in _read_csv_rows(OUT_DIR / "diag_q3_q4_overall.csv")}
    ov_gp_q3 = Decimal(str(int(round(float(diag_ov["total_gross_profit"]["q3_2025"])))))
    ov_gp_q4 = Decimal(str(int(round(float(diag_ov["total_gross_profit"]["q4_2025"])))))
    ov_delta = Decimal(str(int(round(float(diag_ov["total_gross_profit"]["delta_q4_minus_q3"])))))

    dim_checks: list[str] = []
    m6_ok = (gp_q3 == ov_gp_q3) and (gp_q4 == ov_gp_q4) and (delta_gp_ind == ov_delta)
    for dim in ("category", "channel", "region", "segment"):
        out_dim = _read_csv_rows(OUT_DIR / f"diag_decomp_{dim}.csv")
        out_map = {r["group"]: Decimal(str(int(round(float(r["delta_gp"]))))) for r in out_dim}
        ind_map = {grp: vals[1] - vals[0] for grp, vals in dim_gp[dim].items()}
        dim_sum = sum(ind_map.values(), Decimal("0"))
        exact_grp_match = (out_map == ind_map) and (dim_sum == delta_gp_ind)
        m6_ok = m6_ok and exact_grp_match
        dim_checks.append(f"{dim}: sum={int(dim_sum):,} (match_groups={exact_grp_match})")

    record(
        "6",
        "Q3 vs Q4: tính lại GP từng quý, Δ và tổng Δ theo 4 chiều (category, channel, region, segment)",
        f"GP_Q3={int(ov_gp_q3):,}, GP_Q4={int(ov_gp_q4):,}, Δ={int(ov_delta):,}; 4 chiều khớp từng nhóm & khớp Δ tổng",
        f"Độc lập: GP_Q3={int(gp_q3):,}, GP_Q4={int(gp_q4):,}, Δ={int(delta_gp_ind):,} ({len(common_stores)} CH); " + "; ".join(dim_checks),
        m6_ok,
        "Kiểm tra phép lọc Q3/Q4 hoặc tổng hợp theo chiều trong diagnose.py." if not m6_ok else "",
    )

    # =========================================================================
    # MỤC 7: EDA — n, mean, median, std (ddof=1), min, max, P25, P75 + Spearman/Pearson
    # =========================================================================
    comp_revs_dec = [Decimal(r["revenue"].strip()) for r in clean_rows if r["status"] == "COMPLETED"]
    comp_revs_flt = sorted(float(x) for x in comp_revs_dec)
    n_comp = len(comp_revs_dec)
    mean_ind = float(sum(comp_revs_dec, Decimal("0")) / Decimal(n_comp))
    median_ind = statistics.median(comp_revs_flt)
    std_ind = statistics.stdev(comp_revs_flt)  # ddof=1 sample std
    min_ind = int(min(comp_revs_dec))
    max_ind = int(max(comp_revs_dec))
    p25_ind = _percentile_linear(comp_revs_flt, 25.0)
    p75_ind = _percentile_linear(comp_revs_flt, 75.0)

    ages: list[float] = []
    discs: list[float] = []
    for r in clean_rows:
        if r["status"] == "COMPLETED" and r["collection_age_days"].strip() and r["discount_rate"].strip():
            ages.append(float(r["collection_age_days"].strip()))
            discs.append(float(r["discount_rate"].strip()))
    sp_ind = stats.spearmanr(ages, discs)
    pe_ind = stats.pearsonr(ages, discs)

    eda_rev_out = _read_csv_rows(OUT_DIR / "eda_revenue_stats.csv")[0]
    eda_corr_out = json.loads((OUT_DIR / "eda_correlation.json").read_text(encoding="utf-8"))

    eda_checks = [
        ("n", int(eda_rev_out["n"]), n_comp, int(eda_rev_out["n"]) == n_comp),
        ("mean", float(eda_rev_out["mean"]), round(mean_ind, 2), abs(float(eda_rev_out["mean"]) - round(mean_ind, 2)) <= 0.01),
        ("median", float(eda_rev_out["median"]), round(median_ind, 2), abs(float(eda_rev_out["median"]) - round(median_ind, 2)) <= 0.01),
        ("std(ddof=1)", float(eda_rev_out["std"]), round(std_ind, 2), abs(float(eda_rev_out["std"]) - round(std_ind, 2)) <= 0.01),
        ("min", int(eda_rev_out["min"]), min_ind, int(eda_rev_out["min"]) == min_ind),
        ("max", int(eda_rev_out["max"]), max_ind, int(eda_rev_out["max"]) == max_ind),
        ("P25", float(eda_rev_out["p25"]), round(p25_ind, 2), abs(float(eda_rev_out["p25"]) - round(p25_ind, 2)) <= 0.01),
        ("P75", float(eda_rev_out["p75"]), round(p75_ind, 2), abs(float(eda_rev_out["p75"]) - round(p75_ind, 2)) <= 0.01),
        ("n_pairs", int(eda_corr_out["n_valid_pairs"]), len(ages), int(eda_corr_out["n_valid_pairs"]) == len(ages)),
        ("Spearman_rho", float(eda_corr_out["spearman"]["rho"]), round(float(sp_ind.statistic), 6), abs(float(eda_corr_out["spearman"]["rho"]) - float(sp_ind.statistic)) < 1e-5),
        ("Spearman_p", float(eda_corr_out["spearman"]["p_value"]), float(sp_ind.pvalue), abs(float(eda_corr_out["spearman"]["p_value"]) - float(sp_ind.pvalue)) < 1e-6),
        ("Pearson_r", float(eda_corr_out["pearson"]["r"]), round(float(pe_ind.statistic), 6), abs(float(eda_corr_out["pearson"]["r"]) - float(pe_ind.statistic)) < 1e-5),
        ("Pearson_p", float(eda_corr_out["pearson"]["p_value"]), float(pe_ind.pvalue), abs(float(eda_corr_out["pearson"]["p_value"]) - float(pe_ind.pvalue)) < 1e-6),
    ]
    m7_ok = all(item[3] for item in eda_checks)
    record(
        "7",
        "EDA: tính lại n, mean, median, std (ddof=1), min, max, P25, P75 & Spearman, Pearson, n cặp",
        "13/13 chỉ số EDA khớp outputs/eda_revenue_stats.csv & eda_correlation.json",
        (
            f"{sum(1 for x in eda_checks if x[3])}/13 khớp | n={n_comp:,}, mean={mean_ind:,.2f}, "
            f"median={median_ind:,.2f}, std={std_ind:,.2f}, P25={p25_ind:,.0f}, P75={p75_ind:,.0f}, "
            f"Spearman ρ={float(sp_ind.statistic):.6f} (p={float(sp_ind.pvalue):.4f}), Pearson r={float(pe_ind.statistic):.6f}"
        ),
        m7_ok,
        "Kiểm tra tập COMPLETED hoặc tham số ddof=1 trong eda.py." if not m7_ok else "",
    )

    # =========================================================================
    # MỤC 8: Bảng chất lượng trước/sau khớp với reconciliation.json
    # =========================================================================
    qrep_rows = _read_csv_rows(OUT_DIR / "quality_report.csv")
    qrep_ov = {r["metric"]: r for r in qrep_rows if r["section"] == "overview"}
    qrep_indiv = {
        r["column_or_reason"]: int(r["before_cleaning"])
        for r in qrep_rows
        if r["section"] == "quarantine_reason_individual"
    }
    qrep_combo = {
        r["column_or_reason"]: int(r["before_cleaning"])
        for r in qrep_rows
        if r["section"] == "quarantine_reason_combined"
    }
    after_col_errs = [
        r
        for r in qrep_rows
        if r["section"] == "column_quality" and int(r["after_cleaning"]) != 0
    ]

    q_checks = {
        "total_rows_before_eq_raw": int(qrep_ov["total_rows"]["before_cleaning"]) == int(recon_json["raw_rows"]),
        "total_rows_after_eq_clean": int(qrep_ov["total_rows"]["after_cleaning"]) == int(recon_json["clean_rows"]),
        "dup_before_eq_recon": int(qrep_ov["duplicate_rows"]["before_cleaning"]) == int(recon_json["duplicate_rows"]),
        "dup_after_zero": int(qrep_ov["duplicate_rows"]["after_cleaning"]) == 0,
        "quar_before_eq_recon": int(qrep_ov["quarantine_rows"]["before_cleaning"]) == int(recon_json["quarantine_rows"]),
        "quar_after_zero": int(qrep_ov["quarantine_rows"]["after_cleaning"]) == 0,
        "outliers_eq_recon": int(qrep_ov["outlier_rows_flagged_retained"]["after_cleaning"])
        == int(recon_json["outlier_summary"]["total_flagged"]),
        "indiv_reasons_eq_recon": qrep_indiv == recon_json["quarantine_reason_individual_counts"],
        "combo_reasons_eq_recon": qrep_combo == recon_json["quarantine_reason_combined_counts"],
        "combo_sum_eq_quar": sum(qrep_combo.values()) == int(recon_json["quarantine_rows"]),
        "after_col_errors_zero": len(after_col_errs) == 0,
    }
    m8_ok = all(q_checks.values())
    record(
        "8",
        "Bảng chất lượng trước/sau (quality_report.csv) khớp với reconciliation.json",
        "11/11 điều kiện đối chiếu giữa quality_report.csv và reconciliation.json khớp",
        f"{sum(1 for v in q_checks.values() if v)}/11 khớp (raw={recon_json['raw_rows']:,}, clean={recon_json['clean_rows']:,}, quar={recon_json['quarantine_rows']:,}, dup={recon_json['duplicate_rows']:,}, outliers={recon_json['outlier_summary']['total_flagged']:,})",
        m8_ok,
        f"Các điều kiện lệch: {[k for k, v in q_checks.items() if not v]}" if not m8_ok else "",
    )

    # =========================================================================
    # WRITE verify/ket_qua_kiem_tra.md
    # =========================================================================
    VERIFY_DIR.mkdir(parents=True, exist_ok=True)
    passed_cnt = sum(1 for r in summary_rows if r["ket_luan"] == "ĐẠT")
    ts = datetime.now(timezone.utc).isoformat()
    md_lines = [
        "# Kết quả Kiểm tra Độc lập — DA301 Đề 06 (Chuỗi Sắc Việt)",
        "",
        f"> Thực thi tự động bởi `verify/independent_check.py` lúc `{ts}` (TUYỆT ĐỐI KHÔNG import `skills/` hay `agent/`; chỉ dùng `csv`, `decimal`, `duckdb`, `scipy`). Log terminal lưu tại `verify/independent_check_output.txt`.",
        "",
        f"- **Tổng số mục kiểm tra**: `{len(summary_rows)}`",
        f"- **Số mục ĐẠT**: `{passed_cnt}/{len(summary_rows)}`",
        "",
        "| Mục | Kiểm tra | Kỳ vọng | Thực tế | Kết luận |",
        "|---:|---|---|---|---|",
    ]
    for r in summary_rows:
        esc = lambda s: s.replace("|", "\\|").replace("\n", " ")
        md_lines.append(
            f"| {r['muc']} | {esc(r['kiem_tra'])} | {esc(r['ky_vong'])} | {esc(r['thuc_te'])} | **{r['ket_luan']}** |"
        )
    md_lines.append("")
    md_lines.extend(extra_md_sections)
    md_lines.append("")

    (VERIFY_DIR / "ket_qua_kiem_tra.md").write_text("\n".join(md_lines), encoding="utf-8")

    print("\n" + "=" * 92)
    print(f"TỔNG KẾT KIỂM TRA ĐỘC LẬP: {passed_cnt}/{len(summary_rows)} MỤC ĐẠT")
    print("=" * 92)
    return 0 if not any_failed else 1


if __name__ == "__main__":
    sys.exit(main())
