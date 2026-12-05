"""Analytics Agent Orchestrator for DA301 De 06 (Sac Viet Fashion).

Runs the deterministic analytics pipeline sequentially:
  G1 (Schema) -> data_prep -> G2 (Reconciliation & Conflict Guard)
  -> eda -> kpi -> G3 (Join Invariant) -> diagnose -> G4 (Decomposition Match)

All artifacts are written to a temporary staging directory first and atomically
swapped into outputs/ and state/ ONLY when every step and gate passes.
On any failure or NEEDS_HUMAN_REVIEW condition, previous valid outputs/ and state/
are strictly preserved untouched.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from skills.data_prep import (
    ConflictingDuplicateError,
    ReconciliationError,
    SchemaError,
    _validate_all_schemas,
    run_data_prep,
)
from skills.diagnose import DiagnosticIntegrityError, run_diagnose
from skills.eda import ReconciliationGuardError, run_eda
from skills.kpi import KPIIntegrityError, run_kpi


def _append_run_log(log_path: Path, entry: dict[str, Any]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _atomic_replace_dir(staging_dir: Path, target_dir: Path) -> None:
    """Atomically swap staging_dir into target_dir with rollback on Windows/POSIX."""
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    backup_dir: Path | None = None
    if target_dir.exists():
        backup_dir = target_dir.parent / f".{target_dir.name}_backup_{uuid.uuid4().hex[:8]}"
        os.replace(target_dir, backup_dir)
    try:
        os.replace(staging_dir, target_dir)
    except Exception:
        if backup_dir is not None and backup_dir.exists() and not target_dir.exists():
            os.replace(backup_dir, target_dir)
        raise
    else:
        if backup_dir is not None and backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)


def _check_gate_g1_schema(input_dir: Path) -> dict[str, Any]:
    """Gate G1: Verify all required source, master, target, and context columns exist."""
    _validate_all_schemas(input_dir)
    # Also validate targets.csv and context.csv required headers
    for fname, req_cols in (
        ("targets.csv", ("month", "store_id", "revenue_target")),
        ("context.csv", ("month", "store_id", "promo_index", "operating_days")),
    ):
        fpath = input_dir / fname
        if not fpath.exists():
            raise SchemaError(f"Missing required file: {fpath}")
        header = list(pd.read_csv(fpath, nrows=0, encoding="utf-8-sig").columns)
        header = [c.strip() for c in header]
        missing = [c for c in req_cols if c not in header]
        if missing:
            raise SchemaError(f"{fname} missing required columns: {missing}")

    return {
        "gate": "G1_SCHEMA",
        "status": "PASS",
        "detail": "source_A (12 canonical), source_B (12 src_*), master, events, targets, context schemas valid.",
    }


def _check_gate_g2_reconciliation(staging_dir: Path) -> dict[str, Any]:
    """Gate G2: Verify raw == clean + quarantine + duplicate and zero conflicting duplicates."""
    recon_path = staging_dir / "reconciliation.json"
    if not recon_path.exists():
        raise ReconciliationError("reconciliation.json missing after data_prep.")
    recon = json.loads(recon_path.read_text(encoding="utf-8"))

    raw_rows = int(recon["raw_rows"])
    clean_rows = int(recon["clean_rows"])
    quar_rows = int(recon["quarantine_rows"])
    dup_rows = int(recon["duplicate_rows"])
    conf_rows = int(recon.get("conflicting_duplicate_rows", 0))

    if conf_rows > 0:
        raise ConflictingDuplicateError(
            f"Gate G2 detected {conf_rows} conflicting duplicate rows.",
            conflict_record_ids=[],
        )
    if raw_rows != clean_rows + quar_rows + dup_rows or not recon.get("reconciled"):
        raise ReconciliationError(
            f"Gate G2 failed: raw({raw_rows}) != clean({clean_rows}) + "
            f"quarantine({quar_rows}) + duplicate({dup_rows})"
        )
    return {
        "gate": "G2_RECONCILIATION",
        "status": "PASS",
        "detail": (
            f"raw({raw_rows:,}) == clean({clean_rows:,}) + quarantine({quar_rows:,}) "
            f"+ duplicate({dup_rows:,}); conflicting_duplicates=0."
        ),
    }


def _check_gate_g3_joins(staging_dir: Path, kpi_res: dict[str, Any]) -> dict[str, Any]:
    """Gate G3: Verify joins in both data_prep and kpi did not change row counts or SUM(revenue)."""
    recon = json.loads((staging_dir / "reconciliation.json").read_text(encoding="utf-8"))
    prep_rows_ok = int(recon["pre_join_rows"]) == int(recon["post_join_rows"])
    prep_rev_ok = Decimal(str(recon["pre_join_sum_revenue"])) == Decimal(
        str(recon["post_join_sum_revenue"])
    )

    jc = kpi_res.get("join_checks", {})
    kpi_ms_ok = int(jc.get("pre_join_month_store_rows", -1)) == int(
        jc.get("post_join_month_store_rows", -2)
    )
    kpi_txns_ok = int(jc.get("pre_join_total_txns", -1)) == int(
        jc.get("post_join_total_txns", -2)
    )
    kpi_rev_ok = Decimal(str(jc.get("pre_join_total_revenue", "-1"))) == Decimal(
        str(jc.get("post_join_total_revenue", "-2"))
    )
    cross_step_rev_ok = Decimal(str(recon["post_join_sum_revenue"])) == Decimal(
        str(jc.get("post_join_total_revenue", "-2"))
    )

    if not all([prep_rows_ok, prep_rev_ok, kpi_ms_ok, kpi_txns_ok, kpi_rev_ok, cross_step_rev_ok]):
        raise KPIIntegrityError(
            f"Gate G3 join invariant failed: prep_rows_ok={prep_rows_ok}, prep_rev_ok={prep_rev_ok}, "
            f"kpi_ms_ok={kpi_ms_ok}, kpi_txns_ok={kpi_txns_ok}, kpi_rev_ok={kpi_rev_ok}, "
            f"cross_step_rev_ok={cross_step_rev_ok}"
        )
    return {
        "gate": "G3_JOIN_INVARIANT",
        "status": "PASS",
        "detail": (
            f"data_prep join rows={recon['post_join_rows']:,}, "
            f"kpi (month,store) cells={jc['post_join_month_store_rows']:,}, "
            f"SUM(revenue)={int(Decimal(str(jc['post_join_total_revenue']))):,} VND invariant."
        ),
    }


def _check_gate_g4_decomposition(staging_dir: Path) -> dict[str, Any]:
    """Gate G4: Verify SUM(delta_gp) == overall delta_gp independently across every dimension."""
    ov = pd.read_csv(staging_dir / "diag_q3_q4_overall.csv", encoding="utf-8-sig").set_index("metric")
    overall_delta_gp = int(round(float(ov.loc["total_gross_profit", "delta_q4_minus_q3"])))

    checked_dims: list[str] = []
    for dim in ("category", "channel", "region", "segment"):
        p = staging_dir / f"diag_decomp_{dim}.csv"
        if not p.exists():
            if dim in ("category", "channel"):
                raise DiagnosticIntegrityError(f"Gate G4 missing mandatory decomposition file: {p}")
            continue
        df_dim = pd.read_csv(p, encoding="utf-8-sig")
        dim_sum = sum(int(round(float(x))) for x in df_dim["delta_gp"].tolist())
        if dim_sum != overall_delta_gp:
            raise DiagnosticIntegrityError(
                f"Gate G4 failed on dimension '{dim}': sum(delta_gp)={dim_sum} != {overall_delta_gp}"
            )
        # Also verify per-group mechanism sum
        for row in df_dim.itertuples(index=False):
            mech = (
                float(row.volume_effect_vnd)
                + float(row.discount_effect_vnd)
                + float(row.price_cost_mix_effect_vnd)
            )
            if abs(mech - float(row.delta_gp)) > 1.0:
                raise DiagnosticIntegrityError(
                    f"Gate G4 mechanism mismatch for {dim}={row.group}: {mech:.2f} vs {row.delta_gp}"
                )
        checked_dims.append(dim)

    return {
        "gate": "G4_DECOMPOSITION",
        "status": "PASS",
        "detail": (
            f"Verified exact SUM(delta_gp) == {overall_delta_gp:+,} VND across "
            f"independent disjoint dimensions: {', '.join(checked_dims)}."
        ),
    }


def _stage_valid_state(
    input_dir: Path,
    staging_out_dir: Path,
    state_staging_dir: Path,
    recon: dict[str, Any],
) -> None:
    """Populate a fresh staging snapshot for state/ (last valid pipeline state)."""
    state_staging_dir.mkdir(parents=True, exist_ok=True)
    # Copy clean dataset + key outputs needed for replay & audit
    for fname in ("clean.csv", "reconciliation.json", "kpi_overall.csv"):
        src = staging_out_dir / fname
        if src.exists():
            shutil.copy2(src, state_staging_dir / fname)
    # Copy read-only reference tables required so replay_batch runs through data_prep & kpi
    for ref_name in (
        "schema_mapping.json",
        "units.csv",
        "items.csv",
        "parties.csv",
        "events.csv",
        "targets.csv",
        "context.csv",
    ):
        src_ref = input_dir / ref_name
        if src_ref.exists():
            shutil.copy2(src_ref, state_staging_dir / ref_name)

    manifest = {
        "status": "VALID",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "input_dir": str(input_dir),
        "raw_rows": int(recon["raw_rows"]),
        "clean_rows": int(recon["clean_rows"]),
        "quarantine_rows": int(recon["quarantine_rows"]),
        "duplicate_rows": int(recon["duplicate_rows"]),
        "total_revenue": str(recon["total_revenue"]),
        "total_cost": str(recon["total_cost"]),
        "total_gross_profit": str(recon["total_gross_profit"]),
    }
    (state_staging_dir / "state_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _rewrite_paths(obj: Any, old_root: Path, new_root: Path) -> Any:
    """Replace staging directory prefixes with final outputs directory paths."""
    old_str = str(old_root)
    new_str = str(new_root)
    if isinstance(obj, dict):
        return {k: _rewrite_paths(v, old_root, new_root) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_rewrite_paths(v, old_root, new_root) for v in obj]
    if isinstance(obj, str) and obj.startswith(old_str):
        return new_str + obj[len(old_str) :]
    return obj


def run_pipeline(
    input_dir: str | Path,
    out_dir: str | Path | None = None,
    state_dir: str | Path | None = None,
    log_path: str | Path | None = None,
) -> dict[str, Any]:
    """Execute the full governed analytics pipeline with 4 quality gates and atomic commit.

    Sequence:
      G1 (Schema) -> data_prep -> G2 (Reconciliation / Conflict) -> eda -> kpi
      -> G3 (Join Invariant) -> diagnose -> G4 (Decomposition) -> Atomic Commit
    """
    t0 = time.perf_counter()
    in_path = Path(input_dir)
    final_out = Path(out_dir) if out_dir is not None else (_PROJECT_ROOT / "outputs")
    final_state = Path(state_dir) if state_dir is not None else (_PROJECT_ROOT / "state")
    resolved_log = Path(log_path) if log_path is not None else (_PROJECT_ROOT / "logs" / "run_log.jsonl")

    run_id = uuid.uuid4().hex[:10]
    staging_out = final_out.parent / f".outputs_staging_{run_id}"
    staging_state = final_state.parent / f".state_staging_{run_id}"

    steps_report: dict[str, Any] = {}
    gates_report: dict[str, Any] = {}
    warnings: list[str] = []
    final_outputs: dict[str, Any] = {}
    overall_status = "FAILED"
    failed_gate: str | None = None
    error_message: str | None = None
    rows_in = 0
    rows_out = 0

    try:
        # --- GATE G1: Schema validation BEFORE creating or modifying outputs ---
        try:
            g1 = _check_gate_g1_schema(in_path)
            gates_report["G1"] = g1
        except SchemaError as exc:
            failed_gate = "G1"
            error_message = str(exc)
            gates_report["G1"] = {"gate": "G1_SCHEMA", "status": "FAIL", "detail": str(exc)}
            overall_status = "FAILED"
            return _finalize_result(
                run_id=run_id,
                overall_status=overall_status,
                failed_gate=failed_gate,
                error_message=error_message,
                steps_report=steps_report,
                gates_report=gates_report,
                warnings=warnings,
                outputs={},
                preserved_previous=True,
                duration_sec=round(time.perf_counter() - t0, 4),
            )

        staging_out.mkdir(parents=True, exist_ok=True)

        # --- STEP 1: data_prep ---
        t_step = time.perf_counter()
        try:
            prep_res = run_data_prep(in_path, staging_out, log_path=resolved_log)
            rows_in = int(prep_res["raw_rows"])
            rows_out = int(prep_res["clean_rows"])
            steps_report["data_prep"] = {
                "status": "SUCCESS",
                "duration_sec": round(time.perf_counter() - t_step, 4),
                "raw_rows": rows_in,
                "clean_rows": rows_out,
                "quarantine_rows": int(prep_res["quarantine_rows"]),
                "duplicate_rows": int(prep_res["duplicate_rows"]),
                "outliers_flagged_retained": int(prep_res["outlier_summary"]["total_flagged"]),
            }
            if int(prep_res["outlier_summary"]["total_flagged"]) > 0:
                warnings.append(
                    f"Phát hiện {prep_res['outlier_summary']['total_flagged']:,} giao dịch ngoại lai "
                    "(IQR/P99); tất cả đều hợp lệ nên được gắn cờ và giữ lại."
                )
        except ConflictingDuplicateError as exc:
            # Gate G2 halts with NEEDS_HUMAN_REVIEW without touching existing outputs/ or state/
            failed_gate = "G2"
            overall_status = "NEEDS_HUMAN_REVIEW"
            error_message = str(exc)
            review_copy: Path | None = None
            if exc.conflicts_path and exc.conflicts_path.exists():
                review_copy = resolved_log.parent / f"conflicting_duplicates_{run_id}.csv"
                review_copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(exc.conflicts_path, review_copy)
            steps_report["data_prep"] = {
                "status": "NEEDS_HUMAN_REVIEW",
                "duration_sec": round(time.perf_counter() - t_step, 4),
                "conflict_record_ids": exc.conflict_record_ids,
                "review_file": str(review_copy) if review_copy else None,
            }
            gates_report["G2"] = {
                "gate": "G2_RECONCILIATION",
                "status": "NEEDS_HUMAN_REVIEW",
                "detail": str(exc),
                "review_file": str(review_copy) if review_copy else None,
            }
            warnings.append(
                f"Trùng record_id nhưng khác nội dung nghiệp vụ ({len(exc.conflict_record_ids)} mã). "
                "Đã dừng pipeline để con người kiểm tra; giữ nguyên outputs/ và state/ trước đó."
            )
            return _finalize_result(
                run_id=run_id,
                overall_status=overall_status,
                failed_gate=failed_gate,
                error_message=error_message,
                steps_report=steps_report,
                gates_report=gates_report,
                warnings=warnings,
                outputs={"conflict_review_csv": str(review_copy)} if review_copy else {},
                preserved_previous=True,
                duration_sec=round(time.perf_counter() - t0, 4),
            )
        except (ReconciliationError, SchemaError) as exc:
            failed_gate = "G2" if isinstance(exc, ReconciliationError) else "G1"
            overall_status = "FAILED"
            error_message = str(exc)
            steps_report["data_prep"] = {
                "status": "FAILED",
                "duration_sec": round(time.perf_counter() - t_step, 4),
                "error": str(exc),
            }
            gates_report[failed_gate] = {"gate": failed_gate, "status": "FAIL", "detail": str(exc)}
            return _finalize_result(
                run_id=run_id,
                overall_status=overall_status,
                failed_gate=failed_gate,
                error_message=error_message,
                steps_report=steps_report,
                gates_report=gates_report,
                warnings=warnings,
                outputs={},
                preserved_previous=True,
                duration_sec=round(time.perf_counter() - t0, 4),
            )

        # --- GATE G2: Reconciliation & Conflict check ---
        try:
            gates_report["G2"] = _check_gate_g2_reconciliation(staging_out)
        except (ReconciliationError, ConflictingDuplicateError) as exc:
            failed_gate = "G2"
            overall_status = (
                "NEEDS_HUMAN_REVIEW"
                if isinstance(exc, ConflictingDuplicateError)
                else "FAILED"
            )
            error_message = str(exc)
            gates_report["G2"] = {
                "gate": "G2_RECONCILIATION",
                "status": overall_status,
                "detail": str(exc),
            }
            return _finalize_result(
                run_id=run_id,
                overall_status=overall_status,
                failed_gate=failed_gate,
                error_message=error_message,
                steps_report=steps_report,
                gates_report=gates_report,
                warnings=warnings,
                outputs={},
                preserved_previous=True,
                duration_sec=round(time.perf_counter() - t0, 4),
            )

        # --- STEP 2: eda ---
        t_step = time.perf_counter()
        eda_res = run_eda(staging_out / "clean.csv", staging_out, log_path=resolved_log)
        steps_report["eda"] = {
            "status": "SUCCESS",
            "duration_sec": round(time.perf_counter() - t_step, 4),
            "completed_rows": int(eda_res["completed_rows"]),
            "charts_generated": len(eda_res["charts"]),
            "H1_conclusion": eda_res["hypotheses"]["H1_conclusion"],
            "H2_conclusion": eda_res["hypotheses"]["H2_conclusion"],
        }

        # --- STEP 3: kpi ---
        t_step = time.perf_counter()
        try:
            kpi_res = run_kpi(
                staging_out / "clean.csv",
                in_path / "targets.csv",
                in_path / "context.csv",
                staging_out,
                log_path=resolved_log,
            )
            steps_report["kpi"] = {
                "status": "SUCCESS",
                "duration_sec": round(time.perf_counter() - t_step, 4),
                "month_store_rows": int(kpi_res["month_store_rows"]),
                "overall": kpi_res["overall"],
            }
        except KPIIntegrityError as exc:
            failed_gate = "G3"
            overall_status = "FAILED"
            error_message = str(exc)
            steps_report["kpi"] = {
                "status": "FAILED",
                "duration_sec": round(time.perf_counter() - t_step, 4),
                "error": str(exc),
            }
            gates_report["G3"] = {"gate": "G3_JOIN_INVARIANT", "status": "FAIL", "detail": str(exc)}
            return _finalize_result(
                run_id=run_id,
                overall_status=overall_status,
                failed_gate=failed_gate,
                error_message=error_message,
                steps_report=steps_report,
                gates_report=gates_report,
                warnings=warnings,
                outputs={},
                preserved_previous=True,
                duration_sec=round(time.perf_counter() - t0, 4),
            )

        # --- GATE G3: Join invariants across data_prep & kpi ---
        try:
            gates_report["G3"] = _check_gate_g3_joins(staging_out, kpi_res)
        except KPIIntegrityError as exc:
            failed_gate = "G3"
            overall_status = "FAILED"
            error_message = str(exc)
            gates_report["G3"] = {"gate": "G3_JOIN_INVARIANT", "status": "FAIL", "detail": str(exc)}
            return _finalize_result(
                run_id=run_id,
                overall_status=overall_status,
                failed_gate=failed_gate,
                error_message=error_message,
                steps_report=steps_report,
                gates_report=gates_report,
                warnings=warnings,
                outputs={},
                preserved_previous=True,
                duration_sec=round(time.perf_counter() - t0, 4),
            )

        # --- STEP 4: diagnose ---
        t_step = time.perf_counter()
        try:
            diag_res = run_diagnose(staging_out / "clean.csv", staging_out, log_path=resolved_log)
            steps_report["diagnose"] = {
                "status": "SUCCESS",
                "duration_sec": round(time.perf_counter() - t_step, 4),
                "common_store_count": int(diag_res["common_store_count"]),
                "q3_gp": int(diag_res["q3_gp"]),
                "q4_gp": int(diag_res["q4_gp"]),
                "delta_gp": int(diag_res["delta_gp"]),
                "delta_gp_pct": diag_res["delta_gp_pct"],
            }
        except DiagnosticIntegrityError as exc:
            failed_gate = "G4"
            overall_status = "FAILED"
            error_message = str(exc)
            steps_report["diagnose"] = {
                "status": "FAILED",
                "duration_sec": round(time.perf_counter() - t_step, 4),
                "error": str(exc),
            }
            gates_report["G4"] = {"gate": "G4_DECOMPOSITION", "status": "FAIL", "detail": str(exc)}
            return _finalize_result(
                run_id=run_id,
                overall_status=overall_status,
                failed_gate=failed_gate,
                error_message=error_message,
                steps_report=steps_report,
                gates_report=gates_report,
                warnings=warnings,
                outputs={},
                preserved_previous=True,
                duration_sec=round(time.perf_counter() - t0, 4),
            )

        # --- GATE G4: Independent decomposition sum assertion ---
        try:
            gates_report["G4"] = _check_gate_g4_decomposition(staging_out)
        except DiagnosticIntegrityError as exc:
            failed_gate = "G4"
            overall_status = "FAILED"
            error_message = str(exc)
            gates_report["G4"] = {"gate": "G4_DECOMPOSITION", "status": "FAIL", "detail": str(exc)}
            return _finalize_result(
                run_id=run_id,
                overall_status=overall_status,
                failed_gate=failed_gate,
                error_message=error_message,
                steps_report=steps_report,
                gates_report=gates_report,
                warnings=warnings,
                outputs={},
                preserved_previous=True,
                duration_sec=round(time.perf_counter() - t0, 4),
            )

        # Rewrite staged output paths to final_out paths
        merged_outputs = {
            **prep_res["outputs"],
            **eda_res["outputs"],
            "eda_charts": eda_res["charts"],
            **kpi_res["outputs"],
            **diag_res["outputs"],
            "pipeline_summary": str(staging_out / "pipeline_run_summary.json"),
        }
        final_outputs = _rewrite_paths(merged_outputs, staging_out, final_out)
        overall_status = "SUCCESS"

        # Stage valid state snapshot before atomic commits
        _stage_valid_state(in_path, staging_out, staging_state, prep_res)

        summary_payload = _finalize_result(
            run_id=run_id,
            overall_status=overall_status,
            failed_gate=None,
            error_message=None,
            steps_report=steps_report,
            gates_report=gates_report,
            warnings=warnings,
            outputs=final_outputs,
            preserved_previous=False,
            duration_sec=round(time.perf_counter() - t0, 4),
        )
        (staging_out / "pipeline_run_summary.json").write_text(
            json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        # ATOMIC COMMITS: outputs/ and state/ updated ONLY after ALL 4 steps + ALL 4 gates pass
        _atomic_replace_dir(staging_out, final_out)
        _atomic_replace_dir(staging_state, final_state)

        print(
            f"[orchestrator] Pipeline SUCCESS (run_id={run_id}) in {summary_payload['duration_sec']}s; "
            f"committed atomically to {final_out} and {final_state}."
        )
        return summary_payload

    except (ReconciliationGuardError, Exception) as exc:
        overall_status = "FAILED"
        error_message = f"{type(exc).__name__}: {exc}"
        return _finalize_result(
            run_id=run_id,
            overall_status=overall_status,
            failed_gate=failed_gate,
            error_message=error_message,
            steps_report=steps_report,
            gates_report=gates_report,
            warnings=warnings,
            outputs={},
            preserved_previous=True,
            duration_sec=round(time.perf_counter() - t0, 4),
        )
    finally:
        # Clean up temporary staging folders if commit did not happen
        if staging_out.exists():
            shutil.rmtree(staging_out, ignore_errors=True)
        if staging_state.exists():
            shutil.rmtree(staging_state, ignore_errors=True)

        _append_run_log(
            resolved_log,
            {
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "step": "orchestrator",
                "run_id": run_id,
                "input_dir": str(in_path),
                "out_dir": str(final_out),
                "state_dir": str(final_state),
                "rows_in": rows_in,
                "rows_out": rows_out,
                "duration_sec": round(time.perf_counter() - t0, 4),
                "status": overall_status,
                "failed_gate": failed_gate,
                "message": error_message or "All 4 steps and 4 gates passed; outputs & state committed atomically.",
            },
        )


def _finalize_result(
    *,
    run_id: str,
    overall_status: str,
    failed_gate: str | None,
    error_message: str | None,
    steps_report: dict[str, Any],
    gates_report: dict[str, Any],
    warnings: list[str],
    outputs: dict[str, Any],
    preserved_previous: bool,
    duration_sec: float,
) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": overall_status,
        "failed_gate": failed_gate,
        "error": error_message,
        "preserved_previous_outputs_and_state": preserved_previous,
        "duration_sec": duration_sec,
        "gates": gates_report,
        "steps": steps_report,
        "warnings": warnings,
        "outputs": outputs,
    }


if __name__ == "__main__":
    result = run_pipeline(_PROJECT_ROOT / "data" / "raw")
    print(json.dumps(result, ensure_ascii=False, indent=2))
