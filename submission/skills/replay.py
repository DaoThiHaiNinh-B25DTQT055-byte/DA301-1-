"""Replay & idempotency testing skill for DA301 De 06 (Sac Viet Fashion).

Reuses skills.data_prep.run_data_prep (no custom validation thresholds) and
skills.kpi.run_kpi on isolated temporary copies of state/ to prove:
  - Two consecutive replay runs from the same base state produce identical valid
    record_id sets, zero duplicate keys, and identical exact Decimal SUM(revenue).
  - Sequential double-upsert (state + replay + replay) is strictly idempotent.
  - 1,000 new 2026-01 transactions are added and 50 existing keys are not duplicated.
  - Month 2026-01 (no targets, no events) produces target_attainment_rate = NA
    (target_status = NO_TARGET, never 0), event_count = 0, event_score_mean = NA,
    and historical 2025 KPIs in outputs/ and state/ remain untouched.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from skills.data_prep import ConflictingDuplicateError, REQUIRED_TXN_COLUMNS, run_data_prep
from skills.kpi import run_kpi


class ReplayIntegrityError(Exception):
    """Raised when replay idempotency, key uniqueness, or NA-target invariants fail."""


def _append_run_log(log_path: Path, entry: dict[str, Any]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _sum_decimal(series: pd.Series) -> Decimal:
    total = Decimal("0")
    for val in series.tolist():
        s = str(val).strip()
        if s:
            total += Decimal(s)
    return total


def _hash_sorted_keys(record_ids: list[str]) -> str:
    h = hashlib.sha256()
    for rid in sorted(record_ids):
        h.update((rid + "\n").encode("utf-8"))
    return h.hexdigest()


def _upsert_clean_tables(
    base_clean: pd.DataFrame, replay_clean: pd.DataFrame
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Upsert replay_clean into base_clean by record_id, checking business equivalence on overlap."""
    base_ids = set(base_clean["record_id"].tolist())
    replay_ids = set(replay_clean["record_id"].tolist())

    overlap_ids = sorted(base_ids & replay_ids)
    new_ids = sorted(replay_ids - base_ids)

    # Check business equivalence for overlapping record_ids (stop on conflict)
    biz_cols = [
        "record_date",
        "store_id",
        "sku_id",
        "customer_id",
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
    ]
    if overlap_ids:
        base_ov = base_clean[base_clean["record_id"].isin(overlap_ids)].set_index("record_id")[biz_cols]
        rep_ov = replay_clean[replay_clean["record_id"].isin(overlap_ids)].set_index("record_id")[biz_cols]
        conflict_ids = []
        for rid in overlap_ids:
            if tuple(base_ov.loc[rid].astype(str)) != tuple(rep_ov.loc[rid].astype(str)):
                conflict_ids.append(rid)
        if conflict_ids:
            raise ConflictingDuplicateError(
                f"Replay upsert found {len(conflict_ids)} conflicting existing record_id(s): {conflict_ids[:5]}",
                conflict_record_ids=conflict_ids,
            )

    # Upsert: keep base rows NOT in overlap + add all replay_clean rows (or keep base for exact overlap + append new)
    # Using true upsert semantics (drop overlapping keys from base, append replay_clean)
    base_without_overlap = base_clean[~base_clean["record_id"].isin(overlap_ids)]
    merged = pd.concat([base_without_overlap, replay_clean], ignore_index=True)

    # Sort deterministically by record_id for stable comparison
    merged = merged.sort_values("record_id").reset_index(drop=True)

    if not merged["record_id"].is_unique:
        raise ReplayIntegrityError("Merged table after replay upsert contains duplicate record_id!")

    return merged, {
        "base_rows": int(len(base_clean)),
        "replay_clean_rows": int(len(replay_clean)),
        "new_rows_added": int(len(new_ids)),
        "existing_rows_upserted_no_dup": int(len(overlap_ids)),
        "after_rows": int(len(merged)),
        "after_unique_keys": int(merged["record_id"].nunique()),
    }


def _execute_single_replay_copy(
    state_dir: Path,
    replay_path: Path,
    run_label: str,
    temp_root: Path,
) -> tuple[dict[str, Any], pd.DataFrame, Path]:
    """Copy state_dir into a clean temp sandbox, clean replay via data_prep, upsert, and run KPI check."""
    t0 = time.perf_counter()
    sandbox = temp_root / run_label
    state_copy = sandbox / "state_copy"
    raw_sandbox = sandbox / "replay_raw"
    prep_out = sandbox / "replay_prep_out"
    kpi_out = sandbox / "replay_kpi_out"
    temp_log = sandbox / "temp_replay_log.jsonl"

    shutil.copytree(state_dir, state_copy)
    raw_sandbox.mkdir(parents=True, exist_ok=True)

    # Reuse data_prep EXACTLY (no separate validation thresholds):
    # Place replay_batch.csv as source_A.csv + empty header-only source_B.csv + reference tables from state_copy
    shutil.copy2(replay_path, raw_sandbox / "source_A.csv")
    src_b_header = ",".join(f"src_{c}" for c in REQUIRED_TXN_COLUMNS) + "\n"
    (raw_sandbox / "source_B.csv").write_text(src_b_header, encoding="utf-8-sig")

    for ref_name in ("schema_mapping.json", "units.csv", "items.csv", "parties.csv", "events.csv"):
        src_ref = state_copy / ref_name
        if not src_ref.exists():
            raise FileNotFoundError(f"State copy missing required reference file: {src_ref}")
        shutil.copy2(src_ref, raw_sandbox / ref_name)

    # Clean replay_batch.csv using the exact data_prep skill
    prep_stats = run_data_prep(raw_sandbox, prep_out, log_path=temp_log)

    base_clean = pd.read_csv(state_copy / "clean.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    replay_clean = pd.read_csv(prep_out / "clean.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")

    before_rev = _sum_decimal(base_clean["revenue"])
    before_gp = _sum_decimal(base_clean["gross_profit"])

    merged_clean, upsert_info = _upsert_clean_tables(base_clean, replay_clean)
    merged_clean_path = state_copy / "clean.csv"
    merged_clean.to_csv(merged_clean_path, index=False, encoding="utf-8-sig")

    after_rev = _sum_decimal(merged_clean["revenue"])
    after_gp = _sum_decimal(merged_clean["gross_profit"])
    key_hash = _hash_sorted_keys(merged_clean["record_id"].tolist())

    # Verify 2026-01 behavior via skills.kpi.run_kpi on the temp copy ONLY (never touches outputs/kpi_*)
    run_kpi(
        merged_clean_path,
        state_copy / "targets.csv",
        state_copy / "context.csv",
        kpi_out,
        log_path=temp_log,
    )
    by_month = pd.read_csv(kpi_out / "kpi_by_month.csv", encoding="utf-8-sig")
    jan26_rows = by_month[by_month["month"] == "2026-01"]
    if len(jan26_rows) != 1:
        raise ReplayIntegrityError(f"Expected 1 row for 2026-01 in replay KPI, got {len(jan26_rows)}")
    jan26 = jan26_rows.iloc[0]

    # Assert 2026-01 has NA target & NA attainment (NOT 0, NOT BELOW_TARGET) and no events
    if not pd.isna(jan26["revenue_target"]) or not pd.isna(jan26["target_attainment_rate"]):
        raise ReplayIntegrityError(
            f"2026-01 must have NA target & NA attainment, got target={jan26['revenue_target']}, "
            f"attainment={jan26['target_attainment_rate']}"
        )
    if str(jan26["target_status"]) != "NO_TARGET":
        raise ReplayIntegrityError(
            f"2026-01 target_status must be NO_TARGET, got {jan26['target_status']}"
        )

    jan26_txns = merged_clean[merged_clean["month"] == "2026-01"]
    jan26_ev_nonzero = int((pd.to_numeric(jan26_txns["event_count"], errors="coerce").fillna(0) > 0).sum())
    jan26_ev_score_nonempty = int((jan26_txns["event_score_mean"].astype(str).str.strip() != "").sum())
    if jan26_ev_nonzero != 0 or jan26_ev_score_nonempty != 0:
        raise ReplayIntegrityError(
            f"2026-01 should have 0 events and empty event_score_mean, got "
            f"nonzero_count={jan26_ev_nonzero}, nonempty_score={jan26_ev_score_nonempty}"
        )

    duration_sec = round(time.perf_counter() - t0, 4)

    summary = {
        "run_label": run_label,
        "duration_sec": duration_sec,
        "replay_raw_rows": int(prep_stats["raw_rows"]),
        "replay_clean_rows": int(prep_stats["clean_rows"]),
        "replay_quarantine_rows": int(prep_stats["quarantine_rows"]),
        "replay_duplicate_rows": int(prep_stats["duplicate_rows"]),
        "before_rows": upsert_info["base_rows"],
        "after_rows": upsert_info["after_rows"],
        "before_unique_keys": int(base_clean["record_id"].nunique()),
        "after_unique_keys": upsert_info["after_unique_keys"],
        "new_rows_added": upsert_info["new_rows_added"],
        "existing_rows_upserted_no_dup": upsert_info["existing_rows_upserted_no_dup"],
        "has_duplicate_keys_after": (not merged_clean["record_id"].is_unique),
        "before_total_revenue": str(before_rev),
        "after_total_revenue": str(after_rev),
        "delta_revenue_from_replay": str(after_rev - before_rev),
        "before_total_gross_profit": str(before_gp),
        "after_total_gross_profit": str(after_gp),
        "record_id_set_sha256": key_hash,
        "jan_2026_check": {
            "rows": int(len(jan26_txns)),
            "completed_transactions": int(jan26["completed_transactions"]),
            "total_revenue": int(jan26["total_revenue"]),
            "total_gross_profit": int(jan26["total_gross_profit"]),
            "revenue_target": None,
            "target_attainment_rate": None,
            "target_status": str(jan26["target_status"]),
            "events_count_nonzero_rows": jan26_ev_nonzero,
            "event_score_mean_nonempty_rows": jan26_ev_score_nonempty,
        },
    }
    return summary, merged_clean, state_copy


def _render_replay_report(out_dir: Path) -> str:
    """Render outputs/replay_report.md strictly via f-strings reading replay_result.json."""
    res = json.loads((out_dir / "replay_result.json").read_text(encoding="utf-8"))
    r1 = res["run_1"]
    r2 = res["run_2"]
    r_seq = res["sequential_double_upsert_check"]
    j26 = r1["jan_2026_check"]
    checks = res["idempotency_assertions"]

    lines = [
        "# Báo cáo Kiểm thử Chạy lại & Tính Bất biến (`replay_batch.csv`)",
        "",
        f"> Nguồn truy vết: `outputs/replay_result.json` (thời điểm chạy: `{res['generated_at']}`). Dữ liệu replay được làm sạch bằng chính hàm `skills.data_prep.run_data_prep` (không khai báo ngưỡng riêng) và kiểm thử trên các bản sao tạm của `state/` — tuyệt đối **không** ghi đè `state/` và **không** đưa tháng `01/2026` vào KPI lịch sử 2025.",
        "",
        "## 1. So sánh Trước / Sau khi nạp `replay_batch.csv` (2 lần chạy độc lập từ cùng `state/` gốc)",
        "",
        "| Chỉ số kiểm chứng | Trước replay (`state/` gốc) | Lần chạy 1 (Bản sao tạm 1) | Lần chạy 2 (Bản sao tạm 2) | Chạy nạp tiếp lần 2 trên Bản sao 1 (`state+replay+replay`) |",
        "|---|---:|---:|---:|---:|",
        f"| Tổng số dòng sạch | {r1['before_rows']:,} | {r1['after_rows']:,} | {r2['after_rows']:,} | {r_seq['after_rows']:,} |",
        f"| Số khóa `record_id` duy nhất | {r1['before_unique_keys']:,} | {r1['after_unique_keys']:,} | {r2['after_unique_keys']:,} | {r_seq['after_unique_keys']:,} |",
        f"| Giao dịch mới được thêm | — | +{r1['new_rows_added']:,} | +{r2['new_rows_added']:,} | +{r_seq['new_rows_added']:,} |",
        f"| Mã đã có (upsert, không nhân đôi) | — | {r1['existing_rows_upserted_no_dup']:,} | {r2['existing_rows_upserted_no_dup']:,} | {r_seq['existing_rows_upserted_no_dup']:,} |",
        f"| Tổng doanh thu `SUM(r)` (VNĐ) | {int(r1['before_total_revenue']):,} | {int(r1['after_total_revenue']):,} | {int(r2['after_total_revenue']):,} | {int(r_seq['after_total_revenue']):,} |",
        f"| Tổng lợi nhuận gộp `SUM(g)` (VNĐ) | {int(r1['before_total_gross_profit']):,} | {int(r1['after_total_gross_profit']):,} | {int(r2['after_total_gross_profit']):,} | {int(r_seq['after_total_gross_profit']):,} |",
        f"| SHA-256 tập khóa `record_id` | — | `{r1['record_id_set_sha256'][:16]}...` | `{r2['record_id_set_sha256'][:16]}...` | `{r_seq['record_id_set_sha256'][:16]}...` |",
        f"| Thời gian thực thi (giây) | — | {r1['duration_sec']:.4f}s | {r2['duration_sec']:.4f}s | {r_seq['duration_sec']:.4f}s |",
        "",
        "## 2. Kết quả kiểm định bất biến (Assertions)",
        "",
        f"- **Tập `record_id` hợp lệ giữa Lần 1, Lần 2 và nạp lặp liên tiếp khớp tuyệt đối**: `{checks['same_record_id_set']}` (`SHA-256 = {r1['record_id_set_sha256']}`).",
        f"- **Không tồn tại bất kỳ `record_id` trùng lặp nào sau upsert**: `{checks['zero_duplicate_keys']}`.",
        f"- **Tổng doanh thu `SUM(r)` giữa các lần chạy khớp tuyệt đối**: `{checks['same_total_revenue']}` (`{int(r1['after_total_revenue']):,}` VNĐ; phần tăng từ 1.000 giao dịch mới = `+{int(r1['delta_revenue_from_replay']):,}` VNĐ).",
        f"- **Đúng 1.000 giao dịch mới được thêm và 50 mã đã có không bị nhân đôi**: `{checks['exact_1000_new_and_50_existing']}` (`{r1['before_rows']:,} + {r1['new_rows_added']:,} = {r1['after_rows']:,}`).",
        f"- **Xử lý tháng `2026-01` không có chỉ tiêu và sự kiện**: `{checks['jan_2026_target_is_na_and_no_events']}`.",
        f"- **Không làm thay đổi `state/` gốc và KPI lịch sử 2025 trong `outputs/`**: `{checks['historical_state_and_kpis_untouched']}`.",
        "",
        "## 3. Chi tiết kiểm tra tháng `2026-01` (tách riêng khỏi lịch sử 2025)",
        "",
        f"- Số dòng giao dịch tháng `2026-01`: **{j26['rows']:,}** (`{j26['completed_transactions']:,}` đơn `COMPLETED`).",
        f"- Doanh thu / Lợi nhuận gộp tháng `2026-01`: **{j26['total_revenue']:,} VNĐ** / **{j26['total_gross_profit']:,} VNĐ**.",
        f"- Chỉ tiêu doanh thu (`revenue_target`): **NA** (`None`); Tỷ lệ hoàn thành chỉ tiêu (`target_attainment_rate`): **NA** (`None`); Trạng thái chỉ tiêu: **`{j26['target_status']}`** (không gán `0`, không coi là không đạt).",
        f"- Sự kiện `events.csv` tháng `2026-01`: `{j26['events_count_nonzero_rows']}` dòng có sự kiện, `{j26['event_score_mean_nonempty_rows']}` dòng có `event_score_mean` khác rỗng (`event_count=0`, `event_score_mean=NA`).",
        "",
    ]
    md_text = "\n".join(lines)
    (out_dir / "replay_report.md").write_text(md_text, encoding="utf-8")
    return md_text


def run_replay(
    state_dir: str | Path,
    replay_path: str | Path,
    out_dir: str | Path | None = None,
    log_path: str | Path | None = None,
) -> dict[str, Any]:
    """Run idempotency replay test twice on isolated copies of state_dir (+ sequential double-upsert)."""
    t0 = time.perf_counter()
    s_path = Path(state_dir)
    r_path = Path(replay_path)
    o_path = Path(out_dir) if out_dir is not None else (_PROJECT_ROOT / "outputs")
    resolved_log = Path(log_path) if log_path is not None else (_PROJECT_ROOT / "logs" / "run_log.jsonl")

    status_str = "FAILED"
    message = ""
    rows_in = 0
    rows_out = 0

    try:
        if not (s_path / "clean.csv").exists():
            raise FileNotFoundError(
                f"Valid state snapshot not found at {s_path / 'clean.csv'}. Run orchestrator first."
            )
        if not r_path.exists():
            raise FileNotFoundError(f"Replay batch not found at {r_path}")

        # Snapshot original state/clean.csv and outputs/kpi_overall.csv hashes to prove zero mutation
        orig_state_clean_hash = hashlib.sha256((s_path / "clean.csv").read_bytes()).hexdigest()
        hist_kpi_path = o_path / "kpi_overall.csv"
        orig_hist_kpi_hash = (
            hashlib.sha256(hist_kpi_path.read_bytes()).hexdigest()
            if hist_kpi_path.exists()
            else None
        )

        with tempfile.TemporaryDirectory(prefix="da301_replay_") as td:
            temp_root = Path(td)

            # Run 1 on temporary copy #1 of base state/
            run1_summary, _, state_copy_1 = _execute_single_replay_copy(
                s_path, r_path, "run_1", temp_root
            )
            # Run 2 on temporary copy #2 of the exact same base state/
            run2_summary, _, _ = _execute_single_replay_copy(
                s_path, r_path, "run_2", temp_root
            )
            # Sequential double-upsert check: run replay AGAIN on top of run_1's updated state_copy_1
            seq_summary, _, _ = _execute_single_replay_copy(
                state_copy_1, r_path, "run_1_plus_replay_again", temp_root
            )

        rows_in = int(run1_summary["replay_raw_rows"])
        rows_out = int(run1_summary["after_rows"])

        # Strict assertions
        same_keys = (
            run1_summary["record_id_set_sha256"] == run2_summary["record_id_set_sha256"]
            == seq_summary["record_id_set_sha256"]
        )
        zero_dups = (
            (not run1_summary["has_duplicate_keys_after"])
            and (not run2_summary["has_duplicate_keys_after"])
            and (not seq_summary["has_duplicate_keys_after"])
        )
        same_rev = (
            run1_summary["after_total_revenue"] == run2_summary["after_total_revenue"]
            == seq_summary["after_total_revenue"]
        )
        exact_1000_50 = (
            run1_summary["new_rows_added"] == 1000
            and run1_summary["existing_rows_upserted_no_dup"] == 50
            and run2_summary["new_rows_added"] == 1000
            and run2_summary["existing_rows_upserted_no_dup"] == 50
            and seq_summary["new_rows_added"] == 0
            and seq_summary["existing_rows_upserted_no_dup"] == 1050
        )
        jan26_ok = (
            run1_summary["jan_2026_check"]["target_attainment_rate"] is None
            and run1_summary["jan_2026_check"]["target_status"] == "NO_TARGET"
            and run1_summary["jan_2026_check"]["events_count_nonzero_rows"] == 0
        )

        # Verify original state/ and historical outputs/kpi_overall.csv untouched
        post_state_clean_hash = hashlib.sha256((s_path / "clean.csv").read_bytes()).hexdigest()
        post_hist_kpi_hash = (
            hashlib.sha256(hist_kpi_path.read_bytes()).hexdigest()
            if hist_kpi_path.exists()
            else None
        )
        hist_untouched = (orig_state_clean_hash == post_state_clean_hash) and (
            orig_hist_kpi_hash == post_hist_kpi_hash
        )

        assertions = {
            "same_record_id_set": same_keys,
            "zero_duplicate_keys": zero_dups,
            "same_total_revenue": same_rev,
            "exact_1000_new_and_50_existing": exact_1000_50,
            "jan_2026_target_is_na_and_no_events": jan26_ok,
            "historical_state_and_kpis_untouched": hist_untouched,
        }
        if not all(assertions.values()):
            raise ReplayIntegrityError(f"Replay assertions failed: {assertions}")

        o_path.mkdir(parents=True, exist_ok=True)
        result_payload = {
            "status": "OK",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "state_dir": str(s_path),
            "replay_path": str(r_path),
            "reused_skill": "skills.data_prep.run_data_prep (zero separate thresholds)",
            "run_1": run1_summary,
            "run_2": run2_summary,
            "sequential_double_upsert_check": seq_summary,
            "idempotency_assertions": assertions,
            "outputs": {
                "replay_result": str(o_path / "replay_result.json"),
                "replay_report": str(o_path / "replay_report.md"),
            },
        }
        (o_path / "replay_result.json").write_text(
            json.dumps(result_payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        _render_replay_report(o_path)

        status_str = "SUCCESS"
        message = (
            f"Replay idempotency PASS: before={run1_summary['before_rows']:,} -> "
            f"after={run1_summary['after_rows']:,} (+{run1_summary['new_rows_added']} new, "
            f"{run1_summary['existing_rows_upserted_no_dup']} existing); "
            f"run1={run1_summary['duration_sec']}s, run2={run2_summary['duration_sec']}s; "
            f"2026-01 target=NA."
        )
        print(f"[replay] {message}")
        return result_payload

    except Exception as exc:
        status_str = "FAILED"
        message = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        _append_run_log(
            resolved_log,
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "step": "replay",
                "state_dir": str(s_path),
                "replay_path": str(r_path),
                "rows_in": rows_in,
                "rows_out": rows_out,
                "duration_sec": round(time.perf_counter() - t0, 4),
                "status": status_str,
                "message": message,
            },
        )


if __name__ == "__main__":
    run_replay(_PROJECT_ROOT / "state", _PROJECT_ROOT / "data" / "raw" / "replay_batch.csv")
