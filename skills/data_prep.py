"""Data preparation skill for DA301 De 06 (Sac Viet Fashion).

Implements deterministic schema validation, CSV ingestion with source lineage,
normalization, deduplication (with conflicting-duplicate stop guard),
quarantine isolation, Decimal ROUND_HALF_UP financial calculation,
outlier flagging (retained), master/event joins with invariant assertions,
and before/after quality reporting.
"""

from __future__ import annotations

import csv
import json
import re
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REQUIRED_TXN_COLUMNS: tuple[str, ...] = (
    "record_id",
    "record_date",
    "store_id",
    "sku_id",
    "customer_id",
    "channel",
    "quantity",
    "unit_price",
    "unit_cost",
    "discount_rate",
    "status",
    "collection_age_days",
)

VALID_CHANNELS: frozenset[str] = frozenset({"STORE", "WEB", "LIVE"})
VALID_STATUSES: frozenset[str] = frozenset({"COMPLETED", "CANCELLED", "RETURNED"})

DATE_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
DATE_DMY_RE = re.compile(r"^\d{2}/\d{2}/\d{4}$")

DEFAULT_SCHEMA_MAPPING: dict[str, dict[str, str]] = {
    "source_A.csv": {col: col for col in REQUIRED_TXN_COLUMNS},
    "source_B.csv": {f"src_{col}": col for col in REQUIRED_TXN_COLUMNS},
}


class SchemaError(Exception):
    """Raised when required files or required columns are missing."""


class ReconciliationError(Exception):
    """Raised when row-count or revenue reconciliation invariants fail."""


class ConflictingDuplicateError(Exception):
    """Raised when duplicate record_id rows disagree on business content."""

    def __init__(
        self,
        message: str,
        conflict_record_ids: list[str],
        conflicts_path: Path | None = None,
    ) -> None:
        super().__init__(message)
        self.conflict_record_ids = conflict_record_ids
        self.conflicts_path = conflicts_path


def _parse_strict_date(raw_value: str) -> str | None:
    """Parse date strictly accepting only YYYY-MM-DD or DD/MM/YYYY."""
    text = raw_value.strip()
    if not text:
        return None
    if DATE_ISO_RE.match(text):
        try:
            dt = datetime.strptime(text, "%Y-%m-%d")
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            return None
    if DATE_DMY_RE.match(text):
        try:
            dt = datetime.strptime(text, "%d/%m/%Y")
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            return None
    return None


def _parse_decimal(raw_value: str) -> Decimal | None:
    """Parse number string after removing thousands-separator commas."""
    text = raw_value.strip()
    if not text:
        return None
    cleaned = text.replace(",", "")
    try:
        dec = Decimal(cleaned)
    except InvalidOperation:
        return None
    if dec.is_nan() or dec.is_infinite():
        return None
    return dec


def _is_integral_decimal(dec: Decimal) -> bool:
    """Return True iff Decimal represents an exact integer."""
    return dec == dec.to_integral_value()


def _format_decimal_clean(dec: Decimal) -> str:
    """Format Decimal without scientific notation or trailing fractional zeros."""
    if _is_integral_decimal(dec):
        return str(int(dec.to_integral_value()))
    normalized = format(dec.normalize(), "f")
    return normalized


def _round_half_up_vnd(value: Decimal) -> Decimal:
    """Round Decimal to nearest integer VND using ROUND_HALF_UP (10.5 -> 11)."""
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _read_csv_header(csv_path: Path) -> list[str]:
    """Read header columns of a UTF-8-SIG CSV file."""
    if not csv_path.exists():
        raise SchemaError(f"Missing required file: {csv_path}")
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration as exc:
            raise SchemaError(f"Empty CSV file (missing header): {csv_path}") from exc
    return [col.strip() for col in header]


def _load_schema_mapping(raw_dir: Path) -> dict[str, dict[str, str]]:
    """Load schema_mapping.json from raw_dir and validate required mappings."""
    mapping_path = raw_dir / "schema_mapping.json"
    if not mapping_path.exists():
        raise SchemaError(f"Missing schema_mapping.json at {mapping_path}")
    try:
        mapping = json.loads(mapping_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise SchemaError(f"Invalid JSON in {mapping_path}: {exc}") from exc

    for fname in ("source_A.csv", "source_B.csv"):
        if fname not in mapping or not isinstance(mapping[fname], dict):
            raise SchemaError(f"schema_mapping.json missing mapping block for {fname}")
        mapped_targets = set(mapping[fname].values())
        missing_targets = [c for c in REQUIRED_TXN_COLUMNS if c not in mapped_targets]
        if missing_targets:
            raise SchemaError(
                f"schema_mapping.json for {fname} missing canonical targets: {missing_targets}"
            )
    return mapping


def _validate_all_schemas(raw_dir: Path) -> dict[str, dict[str, str]]:
    """Step 1: Validate schemas of source_A, source_B, master tables, and events."""
    mapping = _load_schema_mapping(raw_dir)

    for fname in ("source_A.csv", "source_B.csv"):
        header = _read_csv_header(raw_dir / fname)
        expected_src_cols = list(mapping[fname].keys())
        missing_cols = [c for c in expected_src_cols if c not in header]
        if missing_cols:
            raise SchemaError(
                f"{fname} missing required columns: {missing_cols}"
            )

    aux_required: dict[str, tuple[str, ...]] = {
        "units.csv": ("store_id", "unit_name", "region"),
        "items.csv": ("sku_id", "item_name", "category", "standard_price"),
        "parties.csv": ("customer_id", "segment"),
        "events.csv": ("event_id", "record_id", "event_type", "event_date", "event_score"),
    }
    for fname, req_cols in aux_required.items():
        header = _read_csv_header(raw_dir / fname)
        missing = [c for c in req_cols if c not in header]
        if missing:
            raise SchemaError(f"{fname} missing required columns: {missing}")

    return mapping


def _read_source_rows(
    raw_dir: Path, mapping: dict[str, dict[str, str]]
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Step 2: Read source_A.csv and source_B.csv as strings with source lineage."""
    all_rows: list[dict[str, Any]] = []
    file_counts: dict[str, int] = {}

    for fname in ("source_A.csv", "source_B.csv"):
        col_map = mapping[fname]
        src_path = raw_dir / fname
        count = 0
        with src_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            for row_idx, raw_row in enumerate(reader, start=1):
                count += 1
                rec: dict[str, Any] = {
                    "source_file": fname,
                    "source_row": row_idx,
                }
                for src_col, canon_col in col_map.items():
                    val = raw_row.get(src_col)
                    rec[f"raw_{canon_col}"] = "" if val is None else str(val)
                all_rows.append(rec)
        file_counts[fname] = count

    return all_rows, file_counts


def _normalize_row(rec: dict[str, Any]) -> dict[str, Any]:
    """Step 3: Normalize string keys/categories, dates, and numeric fields."""
    norm = dict(rec)
    norm["record_id"] = rec["raw_record_id"].strip().upper()
    norm["store_id"] = rec["raw_store_id"].strip().upper()
    norm["sku_id"] = rec["raw_sku_id"].strip().upper()
    norm["customer_id"] = rec["raw_customer_id"].strip().upper()
    norm["channel"] = rec["raw_channel"].strip().upper()
    norm["status"] = rec["raw_status"].strip().upper()

    norm["parsed_date"] = _parse_strict_date(rec["raw_record_date"])
    norm["parsed_quantity"] = _parse_decimal(rec["raw_quantity"])
    norm["parsed_unit_price"] = _parse_decimal(rec["raw_unit_price"])
    norm["parsed_unit_cost"] = _parse_decimal(rec["raw_unit_cost"])
    norm["parsed_discount_rate"] = _parse_decimal(rec["raw_discount_rate"])
    norm["parsed_collection_age_days"] = _parse_decimal(rec["raw_collection_age_days"])
    return norm


def _business_signature(norm: dict[str, Any]) -> tuple[Any, ...]:
    """Canonical business-content signature used to detect conflicting duplicates."""

    def _dec_sig(parsed: Decimal | None, raw_val: str) -> str:
        if parsed is not None:
            return _format_decimal_clean(parsed)
        return f"RAW:{raw_val.strip()}"

    date_sig = (
        norm["parsed_date"]
        if norm["parsed_date"] is not None
        else f"RAW:{norm['raw_record_date'].strip()}"
    )
    return (
        norm["record_id"],
        date_sig,
        norm["store_id"],
        norm["sku_id"],
        norm["customer_id"],
        norm["channel"],
        _dec_sig(norm["parsed_quantity"], norm["raw_quantity"]),
        _dec_sig(norm["parsed_unit_price"], norm["raw_unit_price"]),
        _dec_sig(norm["parsed_unit_cost"], norm["raw_unit_cost"]),
        _dec_sig(norm["parsed_discount_rate"], norm["raw_discount_rate"]),
        norm["status"],
        _dec_sig(norm["parsed_collection_age_days"], norm["raw_collection_age_days"]),
    )


def _load_master_and_events(
    raw_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load units, items, parties, events and assert master key uniqueness."""
    units = pd.read_csv(
        raw_dir / "units.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig"
    )
    items = pd.read_csv(
        raw_dir / "items.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig"
    )
    parties = pd.read_csv(
        raw_dir / "parties.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig"
    )
    events = pd.read_csv(
        raw_dir / "events.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig"
    )

    units["store_id"] = units["store_id"].str.strip().str.upper()
    units["region"] = units["region"].str.strip().str.upper()
    units["unit_name"] = units["unit_name"].str.strip()

    items["sku_id"] = items["sku_id"].str.strip().str.upper()
    items["category"] = items["category"].str.strip().str.upper()
    items["item_name"] = items["item_name"].str.strip()

    parties["customer_id"] = parties["customer_id"].str.strip().str.upper()
    parties["segment"] = parties["segment"].str.strip().str.upper()

    events["record_id"] = events["record_id"].str.strip().str.upper()
    events["event_type"] = events["event_type"].str.strip().str.upper()

    if not units["store_id"].is_unique:
        raise SchemaError("Master table units.csv has duplicate store_id keys.")
    if not items["sku_id"].is_unique:
        raise SchemaError("Master table items.csv has duplicate sku_id keys.")
    if not parties["customer_id"].is_unique:
        raise SchemaError("Master table parties.csv has duplicate customer_id keys.")

    return units, items, parties, events


def _validate_row_rules(
    norm: dict[str, Any],
    valid_stores: set[str],
    valid_skus: set[str],
    valid_customers: set[str],
) -> tuple[list[str], dict[str, int], dict[str, int]]:
    """Return (reasons, type_error_flags, domain_error_flags) for one row."""
    reasons: list[str] = []
    type_errs: dict[str, int] = {}
    domain_errs: dict[str, int] = {}

    # Missing keys & foreign keys
    if not norm["record_id"]:
        reasons.append("MISSING_RECORD_ID")

    if not norm["store_id"]:
        reasons.append("MISSING_STORE_ID")
    elif norm["store_id"] not in valid_stores:
        reasons.append("INVALID_FK_STORE_ID")
        domain_errs["store_id"] = 1

    if not norm["sku_id"]:
        reasons.append("MISSING_SKU_ID")
    elif norm["sku_id"] not in valid_skus:
        reasons.append("INVALID_FK_SKU_ID")
        domain_errs["sku_id"] = 1

    if not norm["customer_id"]:
        reasons.append("MISSING_CUSTOMER_ID")
    elif norm["customer_id"] not in valid_customers:
        reasons.append("INVALID_FK_CUSTOMER_ID")
        domain_errs["customer_id"] = 1

    # Date
    if not norm["raw_record_date"].strip():
        reasons.append("MISSING_RECORD_DATE")
    elif norm["parsed_date"] is None:
        reasons.append("INVALID_RECORD_DATE")
        type_errs["record_date"] = 1

    # Channel & Status
    if not norm["channel"]:
        reasons.append("MISSING_CHANNEL")
    elif norm["channel"] not in VALID_CHANNELS:
        reasons.append("INVALID_CHANNEL")
        domain_errs["channel"] = 1

    if not norm["status"]:
        reasons.append("MISSING_STATUS")
    elif norm["status"] not in VALID_STATUSES:
        reasons.append("INVALID_STATUS")
        domain_errs["status"] = 1

    # Quantity: strict integer > 0
    if not norm["raw_quantity"].strip():
        reasons.append("MISSING_QUANTITY")
    elif norm["parsed_quantity"] is None:
        reasons.append("INVALID_QUANTITY_TYPE")
        type_errs["quantity"] = 1
    else:
        qty = norm["parsed_quantity"]
        if not _is_integral_decimal(qty):
            reasons.append("NON_INTEGER_QUANTITY")
            type_errs["quantity"] = 1
        if qty <= 0:
            reasons.append("NON_POSITIVE_QUANTITY")
            domain_errs["quantity"] = 1

    # Unit price: >= 0
    if not norm["raw_unit_price"].strip():
        reasons.append("MISSING_UNIT_PRICE")
    elif norm["parsed_unit_price"] is None:
        reasons.append("INVALID_UNIT_PRICE_TYPE")
        type_errs["unit_price"] = 1
    elif norm["parsed_unit_price"] < 0:
        reasons.append("NEGATIVE_UNIT_PRICE")
        domain_errs["unit_price"] = 1

    # Unit cost: >= 0
    if not norm["raw_unit_cost"].strip():
        reasons.append("MISSING_UNIT_COST")
    elif norm["parsed_unit_cost"] is None:
        reasons.append("INVALID_UNIT_COST_TYPE")
        type_errs["unit_cost"] = 1
    elif norm["parsed_unit_cost"] < 0:
        reasons.append("NEGATIVE_UNIT_COST")
        domain_errs["unit_cost"] = 1

    # Discount rate: [0, 1]
    if not norm["raw_discount_rate"].strip():
        reasons.append("MISSING_DISCOUNT_RATE")
    elif norm["parsed_discount_rate"] is None:
        reasons.append("INVALID_DISCOUNT_RATE_TYPE")
        type_errs["discount_rate"] = 1
    elif norm["parsed_discount_rate"] < Decimal("0") or norm["parsed_discount_rate"] > Decimal("1"):
        reasons.append("DISCOUNT_RATE_OUT_OF_RANGE")
        domain_errs["discount_rate"] = 1

    # Collection age days: integer >= 0
    if not norm["raw_collection_age_days"].strip():
        reasons.append("MISSING_COLLECTION_AGE_DAYS")
    elif norm["parsed_collection_age_days"] is None:
        reasons.append("INVALID_COLLECTION_AGE_DAYS_TYPE")
        type_errs["collection_age_days"] = 1
    else:
        age = norm["parsed_collection_age_days"]
        if not _is_integral_decimal(age):
            reasons.append("NON_INTEGER_COLLECTION_AGE_DAYS")
            type_errs["collection_age_days"] = 1
        if age < 0:
            reasons.append("NEGATIVE_COLLECTION_AGE_DAYS")
            domain_errs["collection_age_days"] = 1

    return reasons, type_errs, domain_errs


def _append_run_log(log_path: Path, entry: dict[str, Any]) -> None:
    """Append a structured JSON line to logs/run_log.jsonl."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _build_quality_reports(
    out_dir: Path,
    raw_rows: int,
    clean_rows: int,
    quarantine_rows: int,
    duplicate_rows: int,
    before_nulls: dict[str, int],
    before_type_errs: dict[str, int],
    before_domain_errs: dict[str, int],
    after_nulls: dict[str, int],
    reason_item_counts: Counter[str],
    reason_combo_counts: Counter[str],
    outlier_summary: dict[str, Any],
    events_summary: dict[str, Any],
    top3_outliers: list[dict[str, Any]] | None = None,
) -> None:
    """Write outputs/quality_report.csv and outputs/quality_report.md."""
    csv_rows: list[dict[str, Any]] = [
        {
            "section": "overview",
            "metric": "total_rows",
            "column_or_reason": "ALL",
            "before_cleaning": raw_rows,
            "after_cleaning": clean_rows,
            "note": f"quarantine={quarantine_rows}; duplicates={duplicate_rows}",
        },
        {
            "section": "overview",
            "metric": "duplicate_rows",
            "column_or_reason": "record_id",
            "before_cleaning": duplicate_rows,
            "after_cleaning": 0,
            "note": "Removed exact business duplicates into duplicates.csv",
        },
        {
            "section": "overview",
            "metric": "quarantine_rows",
            "column_or_reason": "ALL",
            "before_cleaning": quarantine_rows,
            "after_cleaning": 0,
            "note": "Isolated invalid records into quarantine.csv",
        },
        {
            "section": "overview",
            "metric": "outlier_rows_flagged_retained",
            "column_or_reason": "quantity|unit_price|revenue",
            "before_cleaning": outlier_summary["total_flagged"],
            "after_cleaning": outlier_summary["total_flagged"],
            "note": "Flagged via IQR (Q3+3*IQR) and P99; all retained in clean.csv",
        },
    ]

    for col in REQUIRED_TXN_COLUMNS:
        csv_rows.append(
            {
                "section": "column_quality",
                "metric": "null_or_empty",
                "column_or_reason": col,
                "before_cleaning": before_nulls.get(col, 0),
                "after_cleaning": after_nulls.get(col, 0),
                "note": "Empty/whitespace strings",
            }
        )
        csv_rows.append(
            {
                "section": "column_quality",
                "metric": "type_errors",
                "column_or_reason": col,
                "before_cleaning": before_type_errs.get(col, 0),
                "after_cleaning": 0,
                "note": "Invalid date or non-parseable/non-integer number",
            }
        )
        csv_rows.append(
            {
                "section": "column_quality",
                "metric": "domain_or_fk_errors",
                "column_or_reason": col,
                "before_cleaning": before_domain_errs.get(col, 0),
                "after_cleaning": 0,
                "note": "Out-of-range value or foreign-key mismatch",
            }
        )

    for reason, cnt in sorted(reason_item_counts.items(), key=lambda x: (-x[1], x[0])):
        csv_rows.append(
            {
                "section": "quarantine_reason_individual",
                "metric": "quarantine_rows_with_reason",
                "column_or_reason": reason,
                "before_cleaning": cnt,
                "after_cleaning": 0,
                "note": "Count of quarantined rows carrying this reason (a row may have multiple reasons)",
            }
        )

    for combo, cnt in sorted(reason_combo_counts.items(), key=lambda x: (-x[1], x[0])):
        csv_rows.append(
            {
                "section": "quarantine_reason_combined",
                "metric": "quarantine_rows_exact_combo",
                "column_or_reason": combo,
                "before_cleaning": cnt,
                "after_cleaning": 0,
                "note": "Disjoint count by combined reason string",
            }
        )

    pd.DataFrame(csv_rows).to_csv(
        out_dir / "quality_report.csv", index=False, encoding="utf-8-sig"
    )

    md_lines: list[str] = [
        "# Báo cáo chất lượng dữ liệu trước và sau làm sạch (`data_prep`)",
        "",
        "## 1. Tổng quan đối soát số dòng",
        "",
        "| Chỉ số | Trước làm sạch | Sau làm sạch | Ghi chú |",
        "|---|---:|---:|---|",
        f"| Tổng số dòng (`raw_rows` -> `clean_rows`) | {raw_rows:,} | {clean_rows:,} | Giữ đủ COMPLETED, CANCELLED, RETURNED hợp lệ |",
        f"| Dòng trùng lặp (`duplicates.csv`) | {duplicate_rows:,} | 0 | Khử trùng theo `record_id` chuẩn hóa |",
        f"| Dòng cách ly (`quarantine.csv`) | {quarantine_rows:,} | 0 | Mỗi dòng lỗi đếm đúng 1 lần |",
        f"| Kiểm tra đối soát | `{raw_rows} == {clean_rows} + {quarantine_rows} + {duplicate_rows}` | Khớp (PASS) | Bảo toàn 100% dòng đầu vào |",
        f"| Ngoại lai được gắn cờ (`outliers.csv`) | {outlier_summary['total_flagged']:,} | {outlier_summary['total_flagged']:,} | Trong miền hợp lệ, giữ lại toàn bộ |",
        "",
        "## 2. Chất lượng theo từng cột bắt buộc (Trước vs Sau)",
        "",
        "| Cột | Null/Rỗng (Trước) | Null/Rỗng (Sau) | Sai kiểu (Trước) | Sai kiểu (Sau) | Sai miền/FK (Trước) | Sai miền/FK (Sau) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for col in REQUIRED_TXN_COLUMNS:
        md_lines.append(
            f"| `{col}` | {before_nulls.get(col, 0):,} | {after_nulls.get(col, 0):,} "
            f"| {before_type_errs.get(col, 0):,} | 0 "
            f"| {before_domain_errs.get(col, 0):,} | 0 |"
        )

    md_lines.extend(
        [
            "",
            "## 3. Phân rã số dòng cách ly theo lý do (`quarantine.csv`)",
            "",
            "### Theo từng lý do đơn lẻ",
            "",
            "| Lý do (`reason`) | Số dòng mắc lỗi |",
            "|---|---:|",
        ]
    )
    if reason_item_counts:
        for reason, cnt in sorted(reason_item_counts.items(), key=lambda x: (-x[1], x[0])):
            md_lines.append(f"| `{reason}` | {cnt:,} |")
    else:
        md_lines.append("| _(Không có)_ | 0 |")

    md_lines.extend(
        [
            "",
            "### Theo tổ hợp lý do rời nhau (tổng đúng bằng `quarantine_rows`)",
            "",
            "| Tổ hợp lý do | Số dòng |",
            "|---|---:|",
        ]
    )
    if reason_combo_counts:
        for combo, cnt in sorted(reason_combo_counts.items(), key=lambda x: (-x[1], x[0])):
            md_lines.append(f"| `{combo}` | {cnt:,} |")
    else:
        md_lines.append("| _(Không có)_ | 0 |")

    md_lines.extend(
        [
            "",
            "## 4. Phát hiện ngoại lai (IQR `Q3 + 3*IQR` và `P99` — chỉ gắn cờ, giữ lại)",
            "",
            "| Biến | Q1 | Q3 | IQR | Ngưỡng `Q3 + 3*IQR` | Ngưỡng `P99` | Số dòng > IQR | Số dòng > P99 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for metric, info in outlier_summary["metrics"].items():
        md_lines.append(
            f"| `{metric}` | {info['q1']:,.2f} | {info['q3']:,.2f} | {info['iqr']:,.2f} "
            f"| {info['iqr_upper']:,.2f} | {info['p99']:,.2f} "
            f"| {info['count_iqr']:,} | {info['count_p99']:,} |"
        )
    md_lines.extend(
        [
            "",
            f"- Tổng số giao dịch gắn cờ ngoại lai (`is_outlier=True`): **{outlier_summary['total_flagged']:,}** (IQR: {outlier_summary['flagged_iqr']:,}, P99: {outlier_summary['flagged_p99']:,}). Tất cả đều hợp lệ và được giữ lại trong `outputs/clean.csv`.",
        ]
    )
    if top3_outliers:
        rev_p99 = float(outlier_summary["metrics"]["revenue"]["p99"])
        md_lines.extend(
            [
                "",
                f"### Kiểm tra chi tiết 3 giao dịch có doanh thu lớn nhất (so với ngưỡng `P99 = {rev_p99:,.0f}` VNĐ)",
                "",
                "| Hạng | `record_id` | Nguồn (`file:row`) | Trạng thái | `quantity` | `unit_price` (VNĐ) | `discount_rate` | `revenue` (VNĐ) | Tỷ lệ so với `P99` | Kiểm tra quy tắc hợp lệ | Kết luận & Lý do |",
                "|---:|---|---|---|---:|---:|---:|---:|---:|---|---|",
            ]
        )
        for rank_idx, item in enumerate(top3_outliers, start=1):
            md_lines.append(
                f"| Top {rank_idx} | `{item['record_id']}` | `{item['source_file']}:{item['source_row']}` "
                f"| `{item['status']}` | {item['quantity']:,} | {item['unit_price']:,} "
                f"| {item['discount_rate']*100:.1f}% | {item['revenue']:,} | **{item['ratio_vs_p99']:.2f}x P99** "
                f"| {item['rules_checked']} | **giữ lại** — {item['keep_reason']} |"
            )

    md_lines.extend(
        [
            "",
            "## 5. Tổng hợp sự kiện (`events.csv`) khi nối vào bảng sạch",
            "",
            f"- Tổng dòng sự kiện gốc: **{events_summary['raw_event_rows']:,}** (`{events_summary['unique_event_record_ids']:,}` mã `record_id` duy nhất).",
            f"- Số giao dịch sạch có ít nhất 1 sự kiện: **{events_summary['clean_rows_with_events']:,}**; không có sự kiện: **{events_summary['clean_rows_without_events']:,}** (`event_count=0`, `event_score_mean` để trống `NA`).",
            f"- Số `record_id` có sự kiện nhưng thuộc tập cách ly (không được kéo ngược vào bảng sạch): **{events_summary['excluded_non_clean_event_record_ids']:,}**.",
            "",
        ]
    )

    (out_dir / "quality_report.md").write_text("\n".join(md_lines), encoding="utf-8")


def run_data_prep(
    raw_dir: str | Path,
    out_dir: str | Path,
    log_path: str | Path | None = None,
) -> dict[str, Any]:
    """Execute the full DA301 De 06 data preparation pipeline.

    Args:
        raw_dir: Directory containing source_A.csv, source_B.csv, schema_mapping.json,
                 units.csv, items.csv, parties.csv, events.csv.
        out_dir: Directory where clean.csv, quarantine.csv, duplicates.csv,
                 outliers.csv, quality_report.md, quality_report.csv,
                 and reconciliation.json will be written.
        log_path: Optional path to run_log.jsonl (defaults to <project_root>/logs/run_log.jsonl).

    Returns:
        Dictionary of reconciliation counts, financial totals, and output paths.
    """
    t0 = time.perf_counter()
    raw_path = Path(raw_dir)
    out_path = Path(out_dir)
    resolved_log = (
        Path(log_path)
        if log_path is not None
        else Path(__file__).resolve().parent.parent / "logs" / "run_log.jsonl"
    )

    raw_rows = 0
    clean_rows = 0
    quarantine_rows = 0
    duplicate_rows = 0
    status_str = "FAILED"
    message = ""

    try:
        # STEP 1: Schema validation BEFORE touching out_dir or state/
        mapping = _validate_all_schemas(raw_path)

        # Load and validate master & event tables before modifying any output
        units_df, items_df, parties_df, events_df = _load_master_and_events(raw_path)
        valid_stores = set(units_df["store_id"].tolist())
        valid_skus = set(items_df["sku_id"].tolist())
        valid_customers = set(parties_df["customer_id"].tolist())

        # STEP 2: Read source_A and source_B with dtype=str, utf-8-sig, attach lineage
        raw_records, file_counts = _read_source_rows(raw_path, mapping)
        raw_rows = len(raw_records)
        print(
            f"[data_prep] raw_rows={raw_rows:,} "
            f"(source_A.csv={file_counts['source_A.csv']:,}, "
            f"source_B.csv={file_counts['source_B.csv']:,})"
        )

        # STEP 3: Normalize every row & collect before-cleaning null statistics
        normalized_records: list[dict[str, Any]] = []
        before_nulls: Counter[str] = Counter()
        for rec in raw_records:
            for col in REQUIRED_TXN_COLUMNS:
                if not rec[f"raw_{col}"].strip():
                    before_nulls[col] += 1
            normalized_records.append(_normalize_row(rec))

        # STEP 4: Deduplicate by normalized record_id (only non-empty record_id)
        grouped_by_id: dict[str, list[dict[str, Any]]] = defaultdict(list)
        empty_id_rows: list[dict[str, Any]] = []
        for norm in normalized_records:
            rid = norm["record_id"]
            if not rid:
                empty_id_rows.append(norm)
            else:
                grouped_by_id[rid].append(norm)

        conflicting_rows: list[dict[str, Any]] = []
        conflict_ids: list[str] = []
        kept_records: list[dict[str, Any]] = []
        duplicate_records: list[dict[str, Any]] = []

        for rid, grp in grouped_by_id.items():
            if len(grp) == 1:
                kept_records.append(grp[0])
            else:
                sigs = {_business_signature(item) for item in grp}
                if len(sigs) > 1:
                    conflict_ids.append(rid)
                    for item in grp:
                        conflicting_rows.append(item)
                else:
                    first = grp[0]
                    kept_records.append(first)
                    for dup in grp[1:]:
                        duplicate_records.append(
                            {
                                "source_file": dup["source_file"],
                                "source_row": dup["source_row"],
                                "record_id": dup["record_id"],
                                "kept_source_file": first["source_file"],
                                "kept_source_row": first["source_row"],
                                "reason": "DUPLICATE_RECORD_ID",
                            }
                        )

        if conflict_ids:
            out_path.mkdir(parents=True, exist_ok=True)
            conflicts_csv = out_path / "quarantine_conflicts.csv"
            conflict_export = []
            for item in conflicting_rows:
                row_out = {
                    "source_file": item["source_file"],
                    "source_row": item["source_row"],
                    "record_id": item["record_id"],
                    "raw_record_id": item["raw_record_id"],
                }
                for col in REQUIRED_TXN_COLUMNS:
                    if col != "record_id":
                        row_out[col] = item[f"raw_{col}"]
                row_out["reason"] = "CONFLICTING_DUPLICATE"
                conflict_export.append(row_out)
            pd.DataFrame(conflict_export).to_csv(
                conflicts_csv, index=False, encoding="utf-8-sig"
            )
            status_str = "WARNING_CONFLICTING_DUPLICATE"
            message = (
                f"Found {len(conflict_ids)} conflicting duplicate record_id(s); "
                f"isolated {len(conflicting_rows)} row(s) to {conflicts_csv} for human review."
            )
            raise ConflictingDuplicateError(
                message,
                conflict_record_ids=conflict_ids,
                conflicts_path=conflicts_csv,
            )

        # Combine surviving records (non-empty kept + empty record_id rows) in original order
        surviving_records = kept_records + empty_id_rows
        surviving_records.sort(
            key=lambda r: (0 if r["source_file"] == "source_A.csv" else 1, r["source_row"])
        )

        # STEP 5: Quarantine invalid rows (after deduplication)
        clean_records: list[dict[str, Any]] = []
        quarantine_records: list[dict[str, Any]] = []
        before_type_errs: Counter[str] = Counter()
        before_domain_errs: Counter[str] = Counter()
        reason_item_counts: Counter[str] = Counter()
        reason_combo_counts: Counter[str] = Counter()

        # Also count before-cleaning type/domain errors across all raw rows for quality report
        for norm in normalized_records:
            _, t_err, d_err = _validate_row_rules(
                norm, valid_stores, valid_skus, valid_customers
            )
            before_type_errs.update(t_err)
            before_domain_errs.update(d_err)

        for norm in surviving_records:
            reasons, _, _ = _validate_row_rules(
                norm, valid_stores, valid_skus, valid_customers
            )
            if reasons:
                combo = ";".join(reasons)
                reason_combo_counts[combo] += 1
                for r in reasons:
                    reason_item_counts[r] += 1
                q_row: dict[str, Any] = {
                    "source_file": norm["source_file"],
                    "source_row": norm["source_row"],
                    "record_id": norm["record_id"],
                    "raw_record_id": norm["raw_record_id"],
                }
                for col in REQUIRED_TXN_COLUMNS:
                    if col != "record_id":
                        q_row[col] = norm[f"raw_{col}"]
                q_row["reason"] = combo
                quarantine_records.append(q_row)
            else:
                clean_records.append(norm)

        clean_rows = len(clean_records)
        quarantine_rows = len(quarantine_records)
        duplicate_rows = len(duplicate_records)

        # STEP 7 (early invariant check): Row reconciliation
        if raw_rows != clean_rows + quarantine_rows + duplicate_rows:
            raise ReconciliationError(
                f"Reconciliation failed: raw_rows({raw_rows}) != "
                f"clean({clean_rows}) + quarantine({quarantine_rows}) + duplicate({duplicate_rows})"
            )

        # STEP 8: Financial calculations using exact Decimal + ROUND_HALF_UP
        prepared_clean: list[dict[str, Any]] = []
        pre_join_sum_revenue = Decimal("0")
        total_cost = Decimal("0")
        total_gross_profit = Decimal("0")
        status_counts: Counter[str] = Counter()

        for norm in clean_records:
            qty_dec: Decimal = norm["parsed_quantity"]
            qty_int = int(qty_dec.to_integral_value())
            price_dec: Decimal = norm["parsed_unit_price"]
            cost_unit_dec: Decimal = norm["parsed_unit_cost"]
            disc_dec: Decimal = norm["parsed_discount_rate"]
            age_int = int(norm["parsed_collection_age_days"].to_integral_value())
            status_val: str = norm["status"]
            status_counts[status_val] += 1

            if status_val == "COMPLETED":
                rev_dec = _round_half_up_vnd(
                    Decimal(qty_int) * price_dec * (Decimal("1") - disc_dec)
                )
                cost_dec = Decimal(qty_int) * cost_unit_dec
                gp_dec = rev_dec - cost_dec
            else:
                rev_dec = Decimal("0")
                cost_dec = Decimal("0")
                gp_dec = Decimal("0")

            pre_join_sum_revenue += rev_dec
            total_cost += cost_dec
            total_gross_profit += gp_dec

            if rev_dec > 0:
                gm_txn: float | None = float(gp_dec / rev_dec)
            else:
                gm_txn = None

            iso_date: str = norm["parsed_date"]
            year_str = iso_date[:4]
            month_num = int(iso_date[5:7])
            month_str = iso_date[:7]
            quarter_str = f"{year_str}-Q{(month_num - 1) // 3 + 1}"

            prepared_clean.append(
                {
                    "source_file": norm["source_file"],
                    "source_row": norm["source_row"],
                    "record_id": norm["record_id"],
                    "record_date": iso_date,
                    "month": month_str,
                    "quarter": quarter_str,
                    "store_id": norm["store_id"],
                    "sku_id": norm["sku_id"],
                    "customer_id": norm["customer_id"],
                    "channel": norm["channel"],
                    "status": status_val,
                    "quantity": qty_int,
                    "unit_price": _format_decimal_clean(price_dec),
                    "unit_cost": _format_decimal_clean(cost_unit_dec),
                    "discount_rate": _format_decimal_clean(disc_dec),
                    "collection_age_days": age_int,
                    "revenue": _format_decimal_clean(rev_dec),
                    "cost": _format_decimal_clean(cost_dec),
                    "gross_profit": _format_decimal_clean(gp_dec),
                    "gross_margin_txn": gm_txn,
                    "_unit_price_num": float(price_dec),
                    "_revenue_num": float(rev_dec),
                }
            )

        clean_df = pd.DataFrame(prepared_clean)

        # STEP 6: Outlier detection on quantity, unit_price, revenue (IQR Q3+3*IQR & P99)
        outlier_metrics_info: dict[str, dict[str, Any]] = {}
        if len(clean_df) > 0:
            metric_series_map = {
                "quantity": clean_df["quantity"].astype(float),
                "unit_price": clean_df["_unit_price_num"].astype(float),
                "revenue": clean_df["_revenue_num"].astype(float),
            }
            iqr_flags: dict[str, pd.Series] = {}
            p99_flags: dict[str, pd.Series] = {}

            for m_name, series in metric_series_map.items():
                q1 = float(np.percentile(series, 25))
                q3 = float(np.percentile(series, 75))
                iqr = q3 - q1
                iqr_upper = q3 + 3.0 * iqr
                p99 = float(np.percentile(series, 99))

                flag_iqr = series > iqr_upper
                flag_p99 = series > p99
                iqr_flags[m_name] = flag_iqr
                p99_flags[m_name] = flag_p99

                outlier_metrics_info[m_name] = {
                    "q1": q1,
                    "q3": q3,
                    "iqr": iqr,
                    "iqr_upper": iqr_upper,
                    "p99": p99,
                    "count_iqr": int(flag_iqr.sum()),
                    "count_p99": int(flag_p99.sum()),
                }

            clean_df["is_outlier_iqr"] = (
                iqr_flags["quantity"] | iqr_flags["unit_price"] | iqr_flags["revenue"]
            )
            clean_df["is_outlier_p99"] = (
                p99_flags["quantity"] | p99_flags["unit_price"] | p99_flags["revenue"]
            )
            clean_df["is_outlier"] = clean_df["is_outlier_iqr"] | clean_df["is_outlier_p99"]

            tags_list: list[str] = []
            for idx in range(len(clean_df)):
                tags = []
                for m_name in ("quantity", "unit_price", "revenue"):
                    hit_iqr = bool(iqr_flags[m_name].iat[idx])
                    hit_p99 = bool(p99_flags[m_name].iat[idx])
                    if hit_iqr and hit_p99:
                        tags.append(f"{m_name}:IQR+P99")
                    elif hit_iqr:
                        tags.append(f"{m_name}:IQR")
                    elif hit_p99:
                        tags.append(f"{m_name}:P99")
                tags_list.append(";".join(tags))
            clean_df["outlier_metrics"] = tags_list
        else:
            clean_df["is_outlier_iqr"] = pd.Series(dtype=bool)
            clean_df["is_outlier_p99"] = pd.Series(dtype=bool)
            clean_df["is_outlier"] = pd.Series(dtype=bool)
            clean_df["outlier_metrics"] = pd.Series(dtype=str)
            for m_name in ("quantity", "unit_price", "revenue"):
                outlier_metrics_info[m_name] = {
                    "q1": 0.0,
                    "q3": 0.0,
                    "iqr": 0.0,
                    "iqr_upper": 0.0,
                    "p99": 0.0,
                    "count_iqr": 0,
                    "count_p99": 0,
                }

        clean_df = clean_df.drop(columns=["_unit_price_num", "_revenue_num"], errors="ignore")

        outlier_summary = {
            "total_flagged": int(clean_df["is_outlier"].sum()) if len(clean_df) else 0,
            "flagged_iqr": int(clean_df["is_outlier_iqr"].sum()) if len(clean_df) else 0,
            "flagged_p99": int(clean_df["is_outlier_p99"].sum()) if len(clean_df) else 0,
            "retained_all": True,
            "metrics": outlier_metrics_info,
        }

        # STEP 9: Master n:1 joins and events aggregation (clean record_ids ONLY)
        pre_join_rows = len(clean_df)

        clean_df = clean_df.merge(
            units_df[["store_id", "unit_name", "region"]],
            on="store_id",
            how="left",
            validate="many_to_one",
        )
        clean_df = clean_df.merge(
            items_df[["sku_id", "item_name", "category"]],
            on="sku_id",
            how="left",
            validate="many_to_one",
        )
        clean_df = clean_df.merge(
            parties_df[["customer_id", "segment"]],
            on="customer_id",
            how="left",
            validate="many_to_one",
        )

        # Aggregate events strictly to one row per record_id
        raw_event_rows = len(events_df)
        unique_event_record_ids = int(events_df["record_id"].nunique()) if raw_event_rows else 0
        if raw_event_rows > 0:
            events_work = events_df.copy()
            events_work["event_score_num"] = pd.to_numeric(
                events_work["event_score"].str.strip(), errors="coerce"
            )
            events_agg = (
                events_work.groupby("record_id", as_index=False)
                .agg(
                    event_count=("event_id", "count"),
                    event_score_mean=("event_score_num", "mean"),
                )
            )
        else:
            events_agg = pd.DataFrame(
                columns=["record_id", "event_count", "event_score_mean"]
            )

        clean_record_id_set = set(clean_df["record_id"].tolist()) if len(clean_df) else set()
        event_record_id_set = set(events_agg["record_id"].tolist()) if len(events_agg) else set()
        excluded_event_ids = event_record_id_set - clean_record_id_set

        # Filter events_agg to clean record_ids ONLY and left-join
        events_clean_agg = events_agg[events_agg["record_id"].isin(clean_record_id_set)]
        clean_df = clean_df.merge(
            events_clean_agg,
            on="record_id",
            how="left",
            validate="one_to_one",
        )
        clean_df["event_count"] = clean_df["event_count"].fillna(0).astype(int)
        # event_score_mean remains NaN (empty in CSV) when event_count == 0 (NEVER 0)

        post_join_rows = len(clean_df)
        post_join_sum_revenue = sum(
            (Decimal(val) for val in clean_df["revenue"].tolist()), Decimal("0")
        )

        if post_join_rows != pre_join_rows:
            raise ReconciliationError(
                f"Join changed row count: pre={pre_join_rows}, post={post_join_rows}"
            )
        if post_join_sum_revenue != pre_join_sum_revenue:
            raise ReconciliationError(
                f"Join changed SUM(revenue): pre={pre_join_sum_revenue}, post={post_join_sum_revenue}"
            )

        clean_rows_with_events = int((clean_df["event_count"] > 0).sum()) if len(clean_df) else 0
        clean_rows_without_events = post_join_rows - clean_rows_with_events
        events_summary = {
            "raw_event_rows": raw_event_rows,
            "unique_event_record_ids": unique_event_record_ids,
            "clean_rows_with_events": clean_rows_with_events,
            "clean_rows_without_events": clean_rows_without_events,
            "excluded_non_clean_event_record_ids": len(excluded_event_ids),
        }

        # Reorder clean columns deterministically
        clean_cols = [
            "source_file",
            "source_row",
            "record_id",
            "record_date",
            "month",
            "quarter",
            "store_id",
            "unit_name",
            "region",
            "sku_id",
            "item_name",
            "category",
            "customer_id",
            "segment",
            "channel",
            "status",
            "quantity",
            "unit_price",
            "unit_cost",
            "discount_rate",
            "collection_age_days",
            "revenue",
            "cost",
            "gross_profit",
            "gross_margin_txn",
            "event_count",
            "event_score_mean",
            "is_outlier",
            "is_outlier_iqr",
            "is_outlier_p99",
            "outlier_metrics",
        ]
        clean_df = clean_df[clean_cols]

        # Build outputs only AFTER all assertions pass
        out_path.mkdir(parents=True, exist_ok=True)

        # 1. clean.csv
        clean_df.to_csv(out_path / "clean.csv", index=False, encoding="utf-8-sig")

        # 2. quarantine.csv
        quarantine_cols = [
            "source_file",
            "source_row",
            "record_id",
            "raw_record_id",
            *[c for c in REQUIRED_TXN_COLUMNS if c != "record_id"],
            "reason",
        ]
        quarantine_df = pd.DataFrame(quarantine_records, columns=quarantine_cols)
        quarantine_df.to_csv(out_path / "quarantine.csv", index=False, encoding="utf-8-sig")

        # 3. duplicates.csv
        duplicate_cols = [
            "source_file",
            "source_row",
            "record_id",
            "kept_source_file",
            "kept_source_row",
            "reason",
        ]
        duplicates_df = pd.DataFrame(duplicate_records, columns=duplicate_cols)
        duplicates_df.to_csv(out_path / "duplicates.csv", index=False, encoding="utf-8-sig")

        # 4. outliers.csv
        outlier_cols = [
            "source_file",
            "source_row",
            "record_id",
            "record_date",
            "month",
            "quarter",
            "store_id",
            "region",
            "sku_id",
            "category",
            "customer_id",
            "segment",
            "channel",
            "status",
            "quantity",
            "unit_price",
            "unit_cost",
            "discount_rate",
            "revenue",
            "cost",
            "gross_profit",
            "is_outlier_iqr",
            "is_outlier_p99",
            "outlier_metrics",
        ]
        outliers_df = clean_df[clean_df["is_outlier"]][outlier_cols].copy()
        outliers_df["check_reason"] = "trong miền hợp lệ, giữ lại"
        outliers_df.to_csv(out_path / "outliers.csv", index=False, encoding="utf-8-sig")

        # 5 & 6. quality_report.md & quality_report.csv
        after_nulls = {
            col: int((clean_df[col].isna() | (clean_df[col].astype(str).str.strip() == "")).sum())
            for col in REQUIRED_TXN_COLUMNS
        }
        top3_outliers: list[dict[str, Any]] = []
        if len(clean_df) > 0:
            rev_p99_clean = float(outlier_summary["metrics"]["revenue"]["p99"])
            work_top = clean_df.copy()
            work_top["_rev_sort"] = pd.to_numeric(work_top["revenue"], errors="coerce").fillna(0)
            work_top["_qty_sort"] = pd.to_numeric(work_top["quantity"], errors="coerce").fillna(0)
            top3_df = work_top.sort_values(
                by=["_rev_sort", "_qty_sort", "record_id"], ascending=[False, False, True]
            ).head(3)
            for _, trow in top3_df.iterrows():
                qty_d = Decimal(str(trow["quantity"]))
                price_d = Decimal(str(trow["unit_price"]))
                cost_d = Decimal(str(trow["unit_cost"]))
                disc_d = Decimal(str(trow["discount_rate"]))
                rev_d = Decimal(str(trow["revenue"]))
                age_d = Decimal(str(trow["collection_age_days"]))
                exp_rev = (
                    _round_half_up_vnd(qty_d * price_d * (Decimal("1") - disc_d))
                    if str(trow["status"]) == "COMPLETED"
                    else Decimal("0")
                )
                checks = [
                    f"Khóa/FK:{'PASS' if (trow['region'] and trow['category'] and trow['segment']) else 'FAIL'}",
                    f"Kênh/TT:{'PASS' if (trow['channel'] in VALID_CHANNELS and trow['status'] in VALID_STATUSES) else 'FAIL'}",
                    f"SL>0 nguyên:{'PASS' if (qty_d > 0 and _is_integral_decimal(qty_d)) else 'FAIL'}",
                    f"Giá/Vốn>=0:{'PASS' if (price_d >= 0 and cost_d >= 0) else 'FAIL'}",
                    f"GG[0,1]:{'PASS' if (Decimal('0') <= disc_d <= Decimal('1')) else 'FAIL'}",
                    f"Tuổi>=0:{'PASS' if (age_d >= 0 and _is_integral_decimal(age_d)) else 'FAIL'}",
                    f"CT ROUND_HALF_UP:{'PASS' if rev_d == exp_rev else 'FAIL'}",
                ]
                top3_outliers.append(
                    {
                        "record_id": str(trow["record_id"]),
                        "source_file": str(trow["source_file"]),
                        "source_row": int(trow["source_row"]),
                        "status": str(trow["status"]),
                        "quantity": int(qty_d),
                        "unit_price": int(price_d),
                        "discount_rate": float(disc_d),
                        "revenue": int(rev_d),
                        "ratio_vs_p99": float(rev_d) / rev_p99_clean if rev_p99_clean > 0 else 0.0,
                        "rules_checked": ", ".join(checks),
                        "keep_reason": "trong miền hợp lệ, giao dịch bán số lượng lớn đáp ứng đủ quy tắc nghiệp vụ, không loại bỏ chỉ vì giá trị lớn",
                    }
                )
        _build_quality_reports(
            out_dir=out_path,
            raw_rows=raw_rows,
            clean_rows=clean_rows,
            quarantine_rows=quarantine_rows,
            duplicate_rows=duplicate_rows,
            before_nulls=dict(before_nulls),
            before_type_errs=dict(before_type_errs),
            before_domain_errs=dict(before_domain_errs),
            after_nulls=after_nulls,
            reason_item_counts=reason_item_counts,
            reason_combo_counts=reason_combo_counts,
            outlier_summary=outlier_summary,
            events_summary=events_summary,
            top3_outliers=top3_outliers,
        )

        # 7. reconciliation.json
        reconciliation: dict[str, Any] = {
            "status": "OK",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source_A_rows": file_counts["source_A.csv"],
            "source_B_rows": file_counts["source_B.csv"],
            "raw_rows": raw_rows,
            "clean_rows": clean_rows,
            "quarantine_rows": quarantine_rows,
            "duplicate_rows": duplicate_rows,
            "conflicting_duplicate_rows": 0,
            "reconciled": (raw_rows == clean_rows + quarantine_rows + duplicate_rows),
            "pre_join_rows": pre_join_rows,
            "post_join_rows": post_join_rows,
            "pre_join_sum_revenue": _format_decimal_clean(pre_join_sum_revenue),
            "post_join_sum_revenue": _format_decimal_clean(post_join_sum_revenue),
            "total_revenue": _format_decimal_clean(post_join_sum_revenue),
            "total_cost": _format_decimal_clean(total_cost),
            "total_gross_profit": _format_decimal_clean(total_gross_profit),
            "status_counts": dict(status_counts),
            "quarantine_reason_individual_counts": dict(
                sorted(reason_item_counts.items(), key=lambda x: (-x[1], x[0]))
            ),
            "quarantine_reason_combined_counts": dict(
                sorted(reason_combo_counts.items(), key=lambda x: (-x[1], x[0]))
            ),
            "outlier_summary": outlier_summary,
            "events_summary": events_summary,
            "outputs": {
                "clean": str(out_path / "clean.csv"),
                "quarantine": str(out_path / "quarantine.csv"),
                "duplicates": str(out_path / "duplicates.csv"),
                "outliers": str(out_path / "outliers.csv"),
                "quality_report_md": str(out_path / "quality_report.md"),
                "quality_report_csv": str(out_path / "quality_report.csv"),
                "reconciliation": str(out_path / "reconciliation.json"),
            },
        }
        (out_path / "reconciliation.json").write_text(
            json.dumps(reconciliation, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Print reconciliation table
        print("[data_prep] === RECONCILIATION SUMMARY ===")
        print(f"  raw_rows        : {raw_rows:,}")
        print(f"  clean_rows      : {clean_rows:,}")
        print(f"  quarantine_rows : {quarantine_rows:,}")
        print(f"  duplicate_rows  : {duplicate_rows:,}")
        print(
            f"  check           : {clean_rows} + {quarantine_rows} + {duplicate_rows} = "
            f"{clean_rows + quarantine_rows + duplicate_rows} (MATCH={reconciliation['reconciled']})"
        )
        print(
            f"  join_check      : rows {pre_join_rows}->{post_join_rows}, "
            f"SUM(revenue) {_format_decimal_clean(pre_join_sum_revenue)}->"
            f"{_format_decimal_clean(post_join_sum_revenue)}"
        )

        status_str = "SUCCESS"
        message = (
            f"Reconciled {raw_rows} = {clean_rows} clean + "
            f"{quarantine_rows} quarantine + {duplicate_rows} duplicate."
        )
        return reconciliation

    except SchemaError as exc:
        status_str = "FAILED_SCHEMA"
        message = str(exc)
        raise
    except ConflictingDuplicateError:
        raise
    except ReconciliationError as exc:
        status_str = "FAILED_RECONCILIATION"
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
                "step": "data_prep",
                "raw_dir": str(raw_path),
                "out_dir": str(out_path),
                "rows_in": raw_rows,
                "rows_out": clean_rows,
                "quarantine_rows": quarantine_rows,
                "duplicate_rows": duplicate_rows,
                "duration_sec": duration_sec,
                "status": status_str,
                "message": message,
            },
        )


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    run_data_prep(project_root / "data" / "raw", project_root / "outputs")
