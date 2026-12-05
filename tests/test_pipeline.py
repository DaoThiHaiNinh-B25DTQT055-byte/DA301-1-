"""Comprehensive pytest suite (12 mandatory tests) for DA301 De 06 pipeline."""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from agent.orchestrator import run_pipeline
from skills.data_prep import (
    ConflictingDuplicateError,
    DEFAULT_SCHEMA_MAPPING,
    REQUIRED_TXN_COLUMNS,
    SchemaError,
    run_data_prep,
)
from skills.kpi import run_kpi, safe_div
from skills.replay import run_replay
from tests.independent_kpi_check import run_independent_kpi_check

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)


def _make_mini_raw_dir(
    base_dir: Path,
    source_a_rows: list[dict[str, Any]],
    source_b_rows: list[dict[str, Any]] | None = None,
    events_rows: list[dict[str, Any]] | None = None,
    targets_rows: list[dict[str, Any]] | None = None,
    context_rows: list[dict[str, Any]] | None = None,
) -> Path:
    """Create a self-contained mini raw dataset directory for deterministic unit tests."""
    raw = base_dir / "raw"
    raw.mkdir(parents=True, exist_ok=True)

    (raw / "schema_mapping.json").write_text(
        json.dumps(DEFAULT_SCHEMA_MAPPING, indent=2), encoding="utf-8"
    )

    _write_csv(
        raw / "units.csv",
        ["store_id", "unit_name", "region"],
        [
            {"store_id": "U012", "unit_name": "Cửa hàng 12", "region": "NAM"},
            {"store_id": "U001", "unit_name": "Cửa hàng 01", "region": "TRUNG"},
        ],
    )
    _write_csv(
        raw / "items.csv",
        ["sku_id", "item_name", "category", "standard_price", "sla_days"],
        [
            {"sku_id": "P001", "item_name": "Áo 01", "category": "TOP", "standard_price": "500000", "sla_days": "3"},
            {"sku_id": "P002", "item_name": "Váy 02", "category": "DRESS", "standard_price": "800000", "sla_days": "4"},
        ],
    )
    _write_csv(
        raw / "parties.csv",
        ["customer_id", "segment"],
        [
            {"customer_id": "C00001", "segment": "REGULAR"},
            {"customer_id": "C00002", "segment": "PRIORITY"},
        ],
    )
    _write_csv(
        raw / "events.csv",
        ["event_id", "record_id", "event_type", "event_date", "event_score"],
        events_rows or [],
    )
    _write_csv(
        raw / "targets.csv",
        ["month", "store_id", "revenue_target"],
        targets_rows
        or [
            {"month": "2025-08", "store_id": "U012", "revenue_target": "10000000"},
            {"month": "2025-08", "store_id": "U001", "revenue_target": "5000000"},
        ],
    )
    _write_csv(
        raw / "context.csv",
        ["month", "store_id", "promo_index", "operating_days"],
        context_rows
        or [
            {"month": "2025-08", "store_id": "U012", "promo_index": "5", "operating_days": "31"},
            {"month": "2025-08", "store_id": "U001", "promo_index": "4", "operating_days": "31"},
        ],
    )

    _write_csv(raw / "source_A.csv", list(REQUIRED_TXN_COLUMNS), source_a_rows)
    b_cols = [f"src_{c}" for c in REQUIRED_TXN_COLUMNS]
    mapped_b = [
        {f"src_{k}": v for k, v in row.items()} for row in (source_b_rows or [])
    ]
    _write_csv(raw / "source_B.csv", b_cols, mapped_b)
    return raw


def _base_txn(**overrides: Any) -> dict[str, Any]:
    row = {
        "record_id": "T-0001",
        "record_date": "2025-08-15",
        "store_id": "U012",
        "sku_id": "P001",
        "customer_id": "C00001",
        "channel": "WEB",
        "quantity": "2",
        "unit_price": "500000",
        "unit_cost": "250000",
        "discount_rate": "0.1",
        "status": "COMPLETED",
        "collection_age_days": "45",
    }
    row.update(overrides)
    return row


def _dir_snapshot_hashes(directory: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for p in sorted(directory.rglob("*")):
        if p.is_file():
            rel = str(p.relative_to(directory))
            hashes[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


# ============================================================================
# TEST 1: Normalization
# ============================================================================
def test_01_normalization(tmp_path: Path, record_test_case) -> None:
    rows_a = [
        _base_txn(
            record_id=" t-norm-1 ",
            record_date="15/08/2025",
            store_id=" u012 ",
            sku_id=" p001 ",
            customer_id=" c00001 ",
            channel="web ",
            quantity="1",
            unit_price="1,234,500",
            unit_cost="600,000",
            discount_rate="0",
            status=" completed ",
        ),
        _base_txn(
            record_id="T-NORM-2",
            record_date="2025-08-20",
            store_id="U001",
            channel="STORE",
            quantity="2",
            unit_price="500,000",
            unit_cost="250,000",
            discount_rate="0.1",
        ),
    ]
    raw = _make_mini_raw_dir(tmp_path, rows_a)
    out = tmp_path / "out"
    res = run_data_prep(raw, out, log_path=tmp_path / "log.jsonl")

    clean = pd.read_csv(out / "clean.csv", dtype=str, keep_default_na=False)
    r1 = clean[clean["record_id"] == "T-NORM-1"].iloc[0]
    r2 = clean[clean["record_id"] == "T-NORM-2"].iloc[0]

    assert res["clean_rows"] == 2
    assert r1["store_id"] == "U012"
    assert r1["channel"] == "WEB"
    assert r1["status"] == "COMPLETED"
    assert r1["unit_price"] == "1234500"
    assert r1["revenue"] == "1234500"
    assert r1["record_date"] == "2025-08-15"
    assert r2["record_date"] == "2025-08-20"
    assert r2["revenue"] == "900000"

    record_test_case(
        title="01_normalization",
        input_desc='store_id=" u012 ", channel="web ", unit_price="1,234,500", ngày "15/08/2025" & "2025-08-20"',
        expected="Chuẩn hóa -> U012, WEB, 1234500, 2025-08-15 & 2025-08-20; clean=2",
        actual=f"store={r1['store_id']}, ch={r1['channel']}, price={r1['unit_price']}, dates={r1['record_date']}/{r2['record_date']}",
    )


# ============================================================================
# TEST 2: Exact Duplicates (3 equivalent rows -> keep 1, 2 to duplicates.csv)
# ============================================================================
def test_02_exact_duplicates(tmp_path: Path, record_test_case) -> None:
    r_base = _base_txn(record_id="T-DUP-01", unit_price="555,900")
    r_dup1 = _base_txn(record_id=" t-dup-01 ", unit_price="555900", record_date="15/08/2025")
    r_dup2 = _base_txn(record_id="T-DUP-01", store_id=" u012 ", unit_price="555900")

    raw = _make_mini_raw_dir(tmp_path, [r_base, r_dup1], source_b_rows=[r_dup2])
    out = tmp_path / "out"
    res = run_data_prep(raw, out, log_path=tmp_path / "log.jsonl")

    dups = pd.read_csv(out / "duplicates.csv", dtype=str, keep_default_na=False)
    assert res["raw_rows"] == 3
    assert res["clean_rows"] == 1
    assert res["duplicate_rows"] == 2
    assert len(dups) == 2
    assert (dups["kept_source_file"] == "source_A.csv").all()
    assert (dups["kept_source_row"] == "1").all()

    record_test_case(
        title="02_exact_duplicates",
        input_desc="3 dòng cùng record_id=T-DUP-01 nội dung nghiệp vụ tương đương (khác định dạng chuỗi/ngày)",
        expected="Giữ 1 bản đầu vào clean.csv, 2 bản sau vào duplicates.csv",
        actual=f"raw={res['raw_rows']}, clean={res['clean_rows']}, duplicates={res['duplicate_rows']}",
    )


# ============================================================================
# TEST 3: Conflicting Duplicates -> isolate group / NEEDS_HUMAN_REVIEW
# ============================================================================
def test_03_conflicting_duplicates(tmp_path: Path, record_test_case) -> None:
    r1 = _base_txn(record_id="T-CONF-01", quantity="2")
    r2 = _base_txn(record_id="T-CONF-01", quantity="9")  # business content differs!

    raw = _make_mini_raw_dir(tmp_path, [r1], source_b_rows=[r2])
    out_dir = tmp_path / "outputs"
    state_dir = tmp_path / "state"
    out_dir.mkdir()
    state_dir.mkdir()
    (out_dir / "keep.txt").write_text("KEEP_OUT", encoding="utf-8")
    (state_dir / "keep.txt").write_text("KEEP_STATE", encoding="utf-8")

    # Direct skill check
    with pytest.raises(ConflictingDuplicateError) as exc_info:
        run_data_prep(raw, tmp_path / "prep_out", log_path=tmp_path / "log1.jsonl")
    assert "T-CONF-01" in exc_info.value.conflict_record_ids
    conf_df = pd.read_csv(exc_info.value.conflicts_path, dtype=str)
    assert len(conf_df) == 2
    assert (conf_df["reason"] == "CONFLICTING_DUPLICATE").all()

    # Orchestrator gate check
    pipe_res = run_pipeline(raw, out_dir=out_dir, state_dir=state_dir, log_path=tmp_path / "log2.jsonl")
    assert pipe_res["status"] == "NEEDS_HUMAN_REVIEW"
    assert pipe_res["failed_gate"] == "G2"
    assert (out_dir / "keep.txt").read_text(encoding="utf-8") == "KEEP_OUT"
    assert (state_dir / "keep.txt").read_text(encoding="utf-8") == "KEEP_STATE"

    record_test_case(
        title="03_conflicting_duplicates",
        input_desc="2 dòng cùng record_id=T-CONF-01 nhưng quantity khác nhau (2 vs 9)",
        expected="Cách ly cả 2 dòng với CONFLICTING_DUPLICATE; orchestrator trả NEEDS_HUMAN_REVIEW và giữ outputs/state cũ",
        actual=f"status={pipe_res['status']}, gate={pipe_res['failed_gate']}, isolated={len(conf_df)} dòng",
    )


# ============================================================================
# TEST 4: Quarantine all error types with source lineage & reason
# ============================================================================
def test_04_quarantine_all_error_types(tmp_path: Path, record_test_case) -> None:
    valid_row = _base_txn(record_id="T-OK-1")
    bad_rows = [
        _base_txn(record_id="T-ERR-1", store_id=""),                    # missing key
        _base_txn(record_id="T-ERR-2", sku_id="UNKNOWN"),               # invalid FK
        _base_txn(record_id="T-ERR-3", record_date="2025-02-30"),       # invalid date
        _base_txn(record_id="T-ERR-4", unit_price="not_available"),     # non-numeric
        _base_txn(record_id="T-ERR-5", quantity="0"),                   # quantity <= 0
        _base_txn(record_id="T-ERR-6", unit_price="-100"),              # negative price
        _base_txn(record_id="T-ERR-7", discount_rate="1.2"),            # discount > 1
        _base_txn(record_id="T-ERR-8", status="REFUNDED"),              # unknown status
    ]
    raw = _make_mini_raw_dir(tmp_path, [valid_row, *bad_rows])
    out = tmp_path / "out"
    res = run_data_prep(raw, out, log_path=tmp_path / "log.jsonl")

    quar = pd.read_csv(out / "quarantine.csv", dtype=str, keep_default_na=False)
    assert res["raw_rows"] == 9
    assert res["clean_rows"] == 1
    assert res["quarantine_rows"] == 8
    assert len(quar) == 8
    assert (quar["source_file"] != "").all()
    assert (quar["source_row"] != "").all()
    assert (quar["reason"] != "").all()

    reasons_map = dict(zip(quar["record_id"], quar["reason"]))
    assert "MISSING_STORE_ID" in reasons_map["T-ERR-1"]
    assert "INVALID_FK_SKU_ID" in reasons_map["T-ERR-2"]
    assert "INVALID_RECORD_DATE" in reasons_map["T-ERR-3"]
    assert "INVALID_UNIT_PRICE_TYPE" in reasons_map["T-ERR-4"]
    assert "NON_POSITIVE_QUANTITY" in reasons_map["T-ERR-5"]
    assert "NEGATIVE_UNIT_PRICE" in reasons_map["T-ERR-6"]
    assert "DISCOUNT_RATE_OUT_OF_RANGE" in reasons_map["T-ERR-7"]
    assert "INVALID_STATUS" in reasons_map["T-ERR-8"]

    record_test_case(
        title="04_quarantine_all_error_types",
        input_desc="1 dòng hợp lệ + 8 dòng lỗi (thiếu khóa, sai FK, 2025-02-30, not_available, qty=0, tiền âm, disc=1.2, status lạ)",
        expected="clean=1, quarantine=8; mỗi dòng cách ly có đủ source_file, source_row và reason chính xác",
        actual=f"clean={res['clean_rows']}, quarantine={res['quarantine_rows']}, đủ 8/8 mã reason và dấu vết",
    )


# ============================================================================
# TEST 5: Valid Outliers Retained & Flagged
# ============================================================================
def test_05_valid_outliers_retained(tmp_path: Path, record_test_case) -> None:
    normal_rows = [
        _base_txn(record_id=f"T-N-{i:02d}", quantity=str((i % 3) + 1), unit_price="500000")
        for i in range(1, 31)
    ]
    big_valid = _base_txn(record_id="T-BIG-VALID", quantity="120", unit_price="900000", discount_rate="0")
    raw = _make_mini_raw_dir(tmp_path, [*normal_rows, big_valid])
    out = tmp_path / "out"
    res = run_data_prep(raw, out, log_path=tmp_path / "log.jsonl")

    clean = pd.read_csv(out / "clean.csv", dtype=str)
    outliers = pd.read_csv(out / "outliers.csv", dtype=str)
    big_in_clean = clean[clean["record_id"] == "T-BIG-VALID"].iloc[0]

    assert res["clean_rows"] == 31
    assert big_in_clean["is_outlier"] == "True"
    assert "T-BIG-VALID" in set(outliers["record_id"])
    assert (outliers["check_reason"] == "trong miền hợp lệ, giữ lại").all()

    record_test_case(
        title="05_valid_outliers_retained",
        input_desc="30 giao dịch thường (qty 1..3) + 1 giao dịch lớn hợp lệ T-BIG-VALID (qty=120, rev=108.000.000)",
        expected="Không xóa T-BIG-VALID; giữ đủ 31 dòng sạch, gắn is_outlier=True và xuất outliers.csv",
        actual=f"clean={res['clean_rows']}, T-BIG-VALID is_outlier={big_in_clean['is_outlier']}, outliers_csv={len(outliers)}",
    )


# ============================================================================
# TEST 6: Events Join Invariants (many events/id, 0 events->empty mean, quarantined excluded)
# ============================================================================
def test_06_events_join_invariants(tmp_path: Path, record_test_case) -> None:
    rows_a = [
        _base_txn(record_id="T-EV-MULTI", quantity="2", unit_price="500000", discount_rate="0"),
        _base_txn(record_id="T-EV-NONE", quantity="1", unit_price="500000", discount_rate="0"),
        _base_txn(record_id="T-EV-QUAR", sku_id="UNKNOWN", quantity="1", unit_price="500000", discount_rate="0"),
    ]
    events = [
        {"event_id": "E1", "record_id": "T-EV-MULTI", "event_type": "EXCHANGE_REQUEST", "event_date": "2025-08-16", "event_score": "5"},
        {"event_id": "E2", "record_id": "T-EV-MULTI", "event_type": "EXCHANGE_REQUEST", "event_date": "2025-08-17", "event_score": "3"},
        {"event_id": "E3", "record_id": "T-EV-MULTI", "event_type": "EXCHANGE_REQUEST", "event_date": "2025-08-18", "event_score": "4"},
        {"event_id": "E4", "record_id": "T-EV-QUAR", "event_type": "EXCHANGE_REQUEST", "event_date": "2025-08-16", "event_score": "5"},
    ]
    raw = _make_mini_raw_dir(tmp_path, rows_a, events_rows=events)
    out = tmp_path / "out"
    res = run_data_prep(raw, out, log_path=tmp_path / "log.jsonl")

    clean = pd.read_csv(out / "clean.csv", dtype=str, keep_default_na=False)
    assert res["clean_rows"] == 2
    assert res["pre_join_rows"] == res["post_join_rows"] == 2
    assert res["pre_join_sum_revenue"] == res["post_join_sum_revenue"] == "1500000"
    assert "T-EV-QUAR" not in set(clean["record_id"])

    r_multi = clean[clean["record_id"] == "T-EV-MULTI"].iloc[0]
    r_none = clean[clean["record_id"] == "T-EV-NONE"].iloc[0]
    assert r_multi["event_count"] == "3"
    assert abs(float(r_multi["event_score_mean"]) - 4.0) < 1e-9
    assert r_none["event_count"] == "0"
    assert r_none["event_score_mean"] == ""  # MUST be empty/NA, NEVER 0

    record_test_case(
        title="06_events_join_invariants",
        input_desc="1 đơn sạch có 3 events, 1 đơn sạch 0 events, 1 đơn cách ly có 1 event",
        expected="clean=2, SUM(rev)=1.500.000 bất biến; event_count=0 -> mean rỗng; không kéo đơn cách ly lại",
        actual=f"rows={res['post_join_rows']}, rev={res['post_join_sum_revenue']}, none_mean='{r_none['event_score_mean']}', quar_in_clean=False",
    )


# ============================================================================
# TEST 7: KPI ROUND_HALF_UP (10.5->11, 0.5->1), CANCELLED/RETURNED=0, safe_div, sum-ratio margin
# ============================================================================
def test_07_kpi_rounding_status_safediv_margin(tmp_path: Path, record_test_case) -> None:
    rows_a = [
        # 1 * 21 * (1 - 0.5) = 10.5 -> ROUND_HALF_UP = 11 (Python round(10.5) would wrongly give 10!)
        _base_txn(record_id="T-R1", quantity="1", unit_price="21", unit_cost="5", discount_rate="0.5", status="COMPLETED"),
        # 1 * 1 * (1 - 0.5) = 0.5 -> ROUND_HALF_UP = 1 (Python round(0.5) would wrongly give 0!)
        _base_txn(record_id="T-R2", quantity="1", unit_price="1", unit_cost="0", discount_rate="0.5", status="COMPLETED"),
        # Large order with lower margin (20%) to contrast SUM(g)/SUM(r) vs mean of row margins
        _base_txn(record_id="T-R3", quantity="1", unit_price="1000", unit_cost="800", discount_rate="0", status="COMPLETED"),
        # CANCELLED & RETURNED must give r=0, c=0, g=0
        _base_txn(record_id="T-CANC", quantity="5", unit_price="500000", unit_cost="250000", discount_rate="0", status="CANCELLED"),
        _base_txn(record_id="T-RET", quantity="3", unit_price="500000", unit_cost="250000", discount_rate="0", status="RETURNED"),
    ]
    raw = _make_mini_raw_dir(tmp_path, rows_a)
    out = tmp_path / "out"
    run_data_prep(raw, out, log_path=tmp_path / "log.jsonl")
    kpi_res = run_kpi(out / "clean.csv", raw / "targets.csv", raw / "context.csv", out, log_path=tmp_path / "log.jsonl")

    clean = pd.read_csv(out / "clean.csv", dtype=str, keep_default_na=False).set_index("record_id")
    assert clean.loc["T-R1", "revenue"] == "11"
    assert clean.loc["T-R2", "revenue"] == "1"
    assert clean.loc["T-CANC", "revenue"] == "0" and clean.loc["T-CANC", "cost"] == "0"
    assert clean.loc["T-RET", "revenue"] == "0" and clean.loc["T-RET", "cost"] == "0"
    assert safe_div(100, 0) is None
    assert safe_div(0, 0) is None

    # Total r = 11 + 1 + 1000 = 1012; total c = 5 + 0 + 800 = 805; total g = 207
    # True aggregate margin = 207 / 1012 = 0.204545... (NOT average of [6/11, 1/1, 200/1000] = 0.5818!)
    ov = kpi_res["overall"]
    assert ov["total_revenue"] == 1012
    assert ov["total_gross_profit"] == 207
    assert abs(ov["gross_margin"] - (207 / 1012)) < 1e-12

    record_test_case(
        title="07_kpi_rounding_status_safediv_margin",
        input_desc="10.5 & 0.5 VND, CANCELLED/RETURNED, safe_div(100,0), 3 đơn biên khác nhau (SUM(g)/SUM(r) vs mean)",
        expected="10.5->11, 0.5->1, CANC/RET r=c=0, safe_div=None, gross_margin=207/1012=20.45%",
        actual=f"r1={clean.loc['T-R1','revenue']}, r2={clean.loc['T-R2','revenue']}, CANC/RET=0, margin={ov['gross_margin']*100:.2f}%",
    )


# ============================================================================
# TEST 8: Replay Idempotency (2 consecutive runs + sequential double-upsert)
# ============================================================================
def test_08_replay_idempotency(tmp_path: Path, record_test_case) -> None:
    res = run_replay(
        PROJECT_ROOT / "state",
        PROJECT_ROOT / "data" / "raw" / "replay_batch.csv",
        out_dir=tmp_path / "replay_out",
        log_path=tmp_path / "replay_log.jsonl",
    )
    checks = res["idempotency_assertions"]
    assert all(checks.values())
    assert res["run_1"]["record_id_set_sha256"] == res["run_2"]["record_id_set_sha256"]
    assert res["run_1"]["after_total_revenue"] == res["run_2"]["after_total_revenue"]
    assert res["run_1"]["new_rows_added"] == 1000
    assert res["run_1"]["existing_rows_upserted_no_dup"] == 50
    assert res["run_1"]["jan_2026_check"]["target_attainment_rate"] is None

    record_test_case(
        title="08_replay_idempotency",
        input_desc="state/ hợp lệ (45.120 dòng) + replay_batch.csv (1.050 dòng) chạy 2 lần độc lập + nạp lặp liên tiếp",
        expected="Khớp SHA-256 tập khóa & SUM(r), +1.000 mới, 50 cũ không nhân đôi, 2026-01 target=NA",
        actual=f"after={res['run_1']['after_rows']:,}, rev={int(res['run_1']['after_total_revenue']):,} (L1==L2==seq), 2026-01=NO_TARGET",
    )


# ============================================================================
# TEST 9: Missing required column (drop discount_rate) -> SchemaError & preserve outputs/state
# ============================================================================
def test_09_missing_column_preserves_outputs_and_state(tmp_path: Path, record_test_case) -> None:
    # Seed valid outputs/ and state/ first
    valid_raw = _make_mini_raw_dir(tmp_path / "seed", [_base_txn(record_id="T-SEED-1")])
    out_dir = tmp_path / "outputs"
    state_dir = tmp_path / "state"
    out_dir.mkdir()
    state_dir.mkdir()
    run_data_prep(valid_raw, out_dir, log_path=tmp_path / "seed_log.jsonl")
    shutil.copy2(out_dir / "clean.csv", state_dir / "clean.csv")

    before_out_hashes = _dir_snapshot_hashes(out_dir)
    before_state_hashes = _dir_snapshot_hashes(state_dir)

    # Create bad raw dir missing discount_rate column in source_A.csv
    bad_raw = tmp_path / "bad_raw"
    shutil.copytree(valid_raw, bad_raw)
    df_a = pd.read_csv(bad_raw / "source_A.csv", dtype=str)
    df_a.drop(columns=["discount_rate"]).to_csv(bad_raw / "source_A.csv", index=False, encoding="utf-8-sig")

    with pytest.raises(SchemaError):
        run_data_prep(bad_raw, out_dir, log_path=tmp_path / "bad_log1.jsonl")

    pipe_res = run_pipeline(bad_raw, out_dir=out_dir, state_dir=state_dir, log_path=tmp_path / "bad_log2.jsonl")
    assert pipe_res["status"] == "FAILED"
    assert pipe_res["failed_gate"] == "G1"

    after_out_hashes = _dir_snapshot_hashes(out_dir)
    after_state_hashes = _dir_snapshot_hashes(state_dir)
    assert before_out_hashes == after_out_hashes
    assert before_state_hashes == after_state_hashes

    record_test_case(
        title="09_missing_column_schema_guard",
        input_desc="source_A.csv bị xóa cột bắt buộc discount_rate",
        expected="Ném SchemaError, orchestrator dừng tại G1, hash toàn bộ outputs/ & state/ cũ không đổi",
        actual=f"SchemaError=True, gate={pipe_res['failed_gate']}, hashes_identical=True ({len(before_out_hashes)} files)",
    )


# ============================================================================
# TEST 10: Real Data Reconciliation (48,480)
# ============================================================================
def test_10_real_data_reconciliation_48480(record_test_case) -> None:
    out = PROJECT_ROOT / "outputs"
    recon = json.loads((out / "reconciliation.json").read_text(encoding="utf-8"))
    clean = pd.read_csv(out / "clean.csv", dtype=str, keep_default_na=False)
    quar = pd.read_csv(out / "quarantine.csv", dtype=str, keep_default_na=False)
    dups = pd.read_csv(out / "duplicates.csv", dtype=str, keep_default_na=False)

    assert recon["raw_rows"] == 48480
    assert recon["clean_rows"] == len(clean) == 45120
    assert recon["quarantine_rows"] == len(quar) == 2880
    assert recon["duplicate_rows"] == len(dups) == 480
    assert recon["raw_rows"] == recon["clean_rows"] + recon["quarantine_rows"] + recon["duplicate_rows"]

    s_clean = set(zip(clean["source_file"], clean["source_row"]))
    s_quar = set(zip(quar["source_file"], quar["source_row"]))
    s_dups = set(zip(dups["source_file"], dups["source_row"]))
    assert len(s_clean & s_quar) == 0 and len(s_clean & s_dups) == 0 and len(s_quar & s_dups) == 0

    record_test_case(
        title="10_real_data_reconciliation_48480",
        input_desc="Toàn bộ dữ liệu thật De_06 (source_A 24.000 + source_B 24.480 = 48.480 dòng)",
        expected="raw(48.480) == clean + quarantine + duplicate, 3 tập rời nhau hoàn toàn",
        actual=f"48,480 == {len(clean):,} + {len(quar):,} + {len(dups):,} (giao nhau = 0)",
    )


# ============================================================================
# TEST 11: Real Q3 vs Q4 Decomposition Sums Match Overall ΔGP Across Every Dimension
# ============================================================================
def test_11_decomposition_sums_match_total_delta(record_test_case) -> None:
    out = PROJECT_ROOT / "outputs"
    ov = pd.read_csv(out / "diag_q3_q4_overall.csv", encoding="utf-8-sig").set_index("metric")
    total_delta_gp = int(round(float(ov.loc["total_gross_profit", "delta_q4_minus_q3"])))

    dim_sums: dict[str, int] = {}
    for dim in ("category", "channel", "region", "segment"):
        df_d = pd.read_csv(out / f"diag_decomp_{dim}.csv", encoding="utf-8-sig")
        s = int(df_d["delta_gp"].sum())
        dim_sums[dim] = s
        assert s == total_delta_gp, f"{dim} sum {s} != {total_delta_gp}"
        assert abs(float(df_d["contribution_to_total_delta_gp"].sum()) - 1.0) < 1e-9
        for row in df_d.itertuples(index=False):
            mech = float(row.volume_effect_vnd) + float(row.discount_effect_vnd) + float(row.price_cost_mix_effect_vnd)
            assert abs(mech - float(row.delta_gp)) < 1.0

    record_test_case(
        title="11_decomposition_sums_match_delta",
        input_desc="outputs/diag_decomp_{category,channel,region,segment}.csv trên Q3 vs Q4/2025",
        expected=f"Tổng ΔGP từng chiều == ΔGP tổng ({total_delta_gp:,} VNĐ) và tổng cơ chế khớp từng nhóm",
        actual=", ".join(f"{k}={v:,}" for k, v in dim_sums.items()),
    )


# ============================================================================
# TEST 12: Independent KPI Check (>=3 KPIs via csv+Decimal & DuckDB SQL)
# ============================================================================
def test_12_independent_kpi_check_3_kpis(record_test_case) -> None:
    rows = run_independent_kpi_check(
        PROJECT_ROOT / "outputs" / "clean.csv",
        PROJECT_ROOT / "data" / "raw" / "targets.csv",
        PROJECT_ROOT / "outputs",
    )
    assert len(rows) == 3
    assert all(r["match"] for r in rows)

    record_test_case(
        title="12_independent_kpi_check",
        input_desc="outputs/clean.csv + data/raw/targets.csv tính độc lập bằng csv+Decimal & DuckDB SQL",
        expected="3 KPI (SUM(r), SUM(g), target_attainment_rate) và 360 ô (month,store) khớp lệch 0",
        actual=f"SUM(r)={rows[0]['main']}, SUM(g)={rows[1]['main']}, att={rows[2]['main']} (diff=0)",
    )
