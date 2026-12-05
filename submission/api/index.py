"""FastAPI backend (Vercel ASGI / Render / Railway / local) for DA301 De 06.

Strictly reuses agent/orchestrator.py and skills/* without duplicating analytics logic.
All run outputs and state snapshots are written to /tmp (or OS tempdir) per session
and served live via API endpoints (never returning precomputed static results).
"""

from __future__ import annotations

import base64
import io
import json
import os
import shutil
import sys
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from agent.orchestrator import _check_gate_g1_schema, run_pipeline
from skills.data_prep import DEFAULT_SCHEMA_MAPPING, SchemaError
from skills.replay import run_replay

BUILTIN_RAW_DIR = _PROJECT_ROOT / "data" / "raw"
DOCS_TEST_REPORT = _PROJECT_ROOT / "docs" / "test_report.md"
PROJECT_RUN_LOG = _PROJECT_ROOT / "logs" / "run_log.jsonl"

REQUIRED_FILES: list[dict[str, Any]] = [
    {"name": "source_A.csv", "required": True, "desc": "Giao dịch phần A (12 cột chuẩn)"},
    {"name": "source_B.csv", "required": True, "desc": "Giao dịch phần B (12 cột tiền tố src_)"},
    {"name": "schema_mapping.json", "required": True, "desc": "Ánh xạ cột source_A và source_B"},
    {"name": "units.csv", "required": True, "desc": "Danh mục cửa hàng (store_id, region)"},
    {"name": "items.csv", "required": True, "desc": "Danh mục mẫu hàng (sku_id, category)"},
    {"name": "parties.csv", "required": True, "desc": "Danh mục khách hàng (customer_id, segment)"},
    {"name": "events.csv", "required": True, "desc": "Sự kiện đổi hàng (EXCHANGE_REQUEST)"},
    {"name": "targets.csv", "required": True, "desc": "Chỉ tiêu doanh thu theo (month, store_id)"},
    {"name": "context.csv", "required": True, "desc": "Bối cảnh promo_index & operating_days"},
    {"name": "replay_batch.csv", "required": False, "desc": "Lô kiểm thử chạy lại (tuỳ chọn cho Replay)"},
]

CHART_TITLES: dict[str, str] = {
    "waterfall_category.png": "Thác nước ΔGP Q3 → Q4 theo Nhóm hàng (Category)",
    "waterfall_channel.png": "Thác nước ΔGP Q3 → Q4 theo Kênh bán (Channel)",
    "collection_age_compare.png": "So sánh đa chiều Tuổi bộ sưu tập ≤ 90 vs > 90 ngày",
    "02_xu_huong_thang_2025.png": "Diễn biến Doanh thu & Lợi nhuận gộp theo tháng 2025",
    "03_co_cau_category_channel.png": "Cơ cấu Doanh thu, Lợi nhuận gộp & Biên gộp theo Nhóm hàng / Kênh",
    "01a_histogram_doanh_thu_linear.png": "Histogram Doanh thu mỗi giao dịch COMPLETED (Tuyến tính)",
    "01b_histogram_doanh_thu_log.png": "Histogram Doanh thu mỗi giao dịch COMPLETED (Thang log10)",
    "04_scatter_tuoi_bst_vs_giam_gia.png": "Tương quan Tuổi bộ sưu tập vs Tỷ lệ giảm giá",
    "05_boxplot_doanh_thu_category.png": "Boxplot Doanh thu mỗi giao dịch theo Nhóm hàng",
}


def _tmp_root() -> Path:
    """Use /tmp on POSIX (Vercel/Render/Railway) and OS temp dir on Windows."""
    if os.name != "nt" and Path("/tmp").exists():
        base = Path("/tmp") / "da301_agent"
    else:
        base = Path(tempfile.gettempdir()) / "da301_agent"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _session_paths(session_id: str) -> tuple[Path, Path, Path, Path]:
    safe_id = "".join(c for c in session_id if c.isalnum() or c in ("-", "_"))[:48]
    if not safe_id:
        raise HTTPException(status_code=400, detail="session_id không hợp lệ.")
    s_root = _tmp_root() / "sessions" / safe_id
    out_dir = s_root / "outputs"
    state_dir = s_root / "state"
    log_path = s_root / "run_log.jsonl"
    s_root.mkdir(parents=True, exist_ok=True)
    return s_root, out_dir, state_dir, log_path


def _upload_dir(upload_id: str) -> Path:
    safe_id = "".join(c for c in upload_id if c.isalnum() or c in ("-", "_"))[:48]
    if not safe_id:
        raise HTTPException(status_code=400, detail="upload_id không hợp lệ.")
    return _tmp_root() / "uploads" / safe_id


def _inspect_input_dir(target_dir: Path) -> dict[str, Any]:
    """Build file checklist and run real Gate G1 schema validation."""
    checklist = []
    for item in REQUIRED_FILES:
        fpath = target_dir / item["name"]
        exists = fpath.exists() and fpath.is_file()
        size_bytes = fpath.stat().st_size if exists else 0
        columns: list[str] = []
        if exists and item["name"].endswith(".csv"):
            try:
                columns = [c.strip() for c in pd.read_csv(fpath, nrows=0, encoding="utf-8-sig").columns]
            except Exception:
                columns = []
        checklist.append(
            {
                "name": item["name"],
                "required": item["required"],
                "desc": item["desc"],
                "present": exists,
                "size_bytes": size_bytes,
                "columns": columns,
            }
        )

    schema_valid = False
    schema_error: str | None = None
    gate_detail: str | None = None
    try:
        g1 = _check_gate_g1_schema(target_dir)
        schema_valid = True
        gate_detail = g1["detail"]
    except SchemaError as exc:
        schema_valid = False
        schema_error = str(exc)
    except Exception as exc:
        schema_valid = False
        schema_error = f"{type(exc).__name__}: {exc}"

    return {
        "schema_valid": schema_valid,
        "gate_g1_detail": gate_detail,
        "schema_error": schema_error,
        "checklist": checklist,
    }


def _csv_to_records(csv_path: Path) -> list[dict[str, Any]]:
    if not csv_path.exists():
        return []
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    # Convert NaN to None for clean JSON serialization
    return json.loads(df.to_json(orient="records", force_ascii=False))


def _read_text_if_exists(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _read_json_if_exists(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _collect_run_payload(session_id: str, out_dir: Path, pipe_res: dict[str, Any]) -> dict[str, Any]:
    """Assemble full structured dashboard response strictly from current session out_dir."""
    charts_list: list[dict[str, Any]] = []
    charts_dir = out_dir / "charts"
    ordered_names = list(CHART_TITLES.keys())
    if charts_dir.exists():
        found_pngs = {p.name: p for p in charts_dir.glob("*.png")}
        for cname in ordered_names + sorted(set(found_pngs.keys()) - set(ordered_names)):
            p = found_pngs.get(cname)
            if p is not None and p.exists():
                b64 = base64.b64encode(p.read_bytes()).decode("ascii")
                charts_list.append(
                    {
                        "name": cname,
                        "title": CHART_TITLES.get(cname, cname),
                        "size_bytes": p.stat().st_size,
                        "data_url": f"data:image/png;base64,{b64}",
                        "download_path": f"charts/{cname}",
                    }
                )

    downloadable_specs = [
        ("clean.csv", "Bảng dữ liệu sạch (clean.csv)", "Dữ liệu làm sạch"),
        ("quarantine.csv", "Bản ghi cách ly (quarantine.csv)", "Dữ liệu làm sạch"),
        ("duplicates.csv", "Bản ghi trùng lặp (duplicates.csv)", "Dữ liệu làm sạch"),
        ("outliers.csv", "Ngoại lai giữ lại (outliers.csv)", "Dữ liệu làm sạch"),
        ("reconciliation.json", "Đối soát số dòng (reconciliation.json)", "Dữ liệu làm sạch"),
        ("quality_report.md", "Báo cáo chất lượng (quality_report.md)", "Báo cáo"),
        ("quality_report.csv", "Bảng chất lượng (quality_report.csv)", "Báo cáo"),
        ("kpi_overall.csv", "KPI toàn kỳ (kpi_overall.csv)", "KPI"),
        ("kpi_by_month_store.csv", "KPI theo tháng–cửa hàng", "KPI"),
        ("kpi_by_month.csv", "KPI theo tháng", "KPI"),
        ("kpi_by_category.csv", "KPI theo nhóm hàng", "KPI"),
        ("kpi_by_channel.csv", "KPI theo kênh bán", "KPI"),
        ("kpi_by_region.csv", "KPI theo vùng miền", "KPI"),
        ("kpi_definitions.md", "Định nghĩa 6 KPI (kpi_definitions.md)", "Báo cáo"),
        ("diag_q3_q4_overall.csv", "So sánh Q3 vs Q4 tổng thể", "Chẩn đoán Q3→Q4"),
        ("diag_decomp_category.csv", "Phân rã ΔGP theo nhóm hàng", "Chẩn đoán Q3→Q4"),
        ("diag_decomp_channel.csv", "Phân rã ΔGP theo kênh bán", "Chẩn đoán Q3→Q4"),
        ("diag_collection_age.csv", "So sánh tuổi BST ≤90 vs >90", "Chẩn đoán Q3→Q4"),
        ("eda_narrative.md", "Báo cáo EDA (eda_narrative.md)", "Báo cáo"),
        ("insights.md", "3 Insights & 2 Hành động (insights.md)", "Báo cáo"),
    ]
    downloadables: list[dict[str, Any]] = []
    for rel_path, label, group in downloadable_specs:
        fp = out_dir / rel_path
        if fp.exists():
            downloadables.append(
                {
                    "path": rel_path,
                    "label": label,
                    "group": group,
                    "size_bytes": fp.stat().st_size,
                }
            )
    if (out_dir / "replay_report.md").exists():
        downloadables.append(
            {
                "path": "replay_report.md",
                "label": "Báo cáo Replay (replay_report.md)",
                "group": "Replay",
                "size_bytes": (out_dir / "replay_report.md").stat().st_size,
            }
        )
    if DOCS_TEST_REPORT.exists():
        downloadables.append(
            {
                "path": "test_report.md",
                "label": "Báo cáo kiểm thử tự động (test_report.md)",
                "group": "Kiểm thử",
                "size_bytes": DOCS_TEST_REPORT.stat().st_size,
            }
        )

    return {
        "session_id": session_id,
        "pipeline": {
            "run_id": pipe_res.get("run_id"),
            "timestamp": pipe_res.get("timestamp"),
            "status": pipe_res.get("status"),
            "failed_gate": pipe_res.get("failed_gate"),
            "error": pipe_res.get("error"),
            "preserved_previous_outputs_and_state": pipe_res.get(
                "preserved_previous_outputs_and_state", False
            ),
            "duration_sec": pipe_res.get("duration_sec"),
            "gates": pipe_res.get("gates", {}),
            "steps": pipe_res.get("steps", {}),
            "warnings": pipe_res.get("warnings", []),
        },
        "reconciliation": _read_json_if_exists(out_dir / "reconciliation.json"),
        "eda": {
            "revenue_stats": _csv_to_records(out_dir / "eda_revenue_stats.csv"),
            "correlation": _read_json_if_exists(out_dir / "eda_correlation.json"),
            "outliers_cases": _csv_to_records(out_dir / "eda_outliers_cases.csv"),
            "hypotheses": _read_json_if_exists(out_dir / "eda_hypotheses.json"),
        },
        "kpi": {
            "overall": _csv_to_records(out_dir / "kpi_overall.csv"),
            "by_month": _csv_to_records(out_dir / "kpi_by_month.csv"),
            "by_category": _csv_to_records(out_dir / "kpi_by_category.csv"),
            "by_channel": _csv_to_records(out_dir / "kpi_by_channel.csv"),
            "by_region": _csv_to_records(out_dir / "kpi_by_region.csv"),
        },
        "diagnose": {
            "q3_q4_overall": _csv_to_records(out_dir / "diag_q3_q4_overall.csv"),
            "decomp_category": _csv_to_records(out_dir / "diag_decomp_category.csv"),
            "decomp_channel": _csv_to_records(out_dir / "diag_decomp_channel.csv"),
            "decomp_region": _csv_to_records(out_dir / "diag_decomp_region.csv"),
            "decomp_segment": _csv_to_records(out_dir / "diag_decomp_segment.csv"),
            "collection_age": _csv_to_records(out_dir / "diag_collection_age.csv"),
            "hypotheses_q3_q4": _read_json_if_exists(out_dir / "diag_hypotheses_q3_q4.json"),
        },
        "markdown": {
            "insights": _read_text_if_exists(out_dir / "insights.md"),
            "quality_report": _read_text_if_exists(out_dir / "quality_report.md"),
            "eda_narrative": _read_text_if_exists(out_dir / "eda_narrative.md"),
            "kpi_definitions": _read_text_if_exists(out_dir / "kpi_definitions.md"),
            "test_report": _read_text_if_exists(DOCS_TEST_REPORT),
        },
        "charts": charts_list,
        "downloadables": downloadables,
    }


app = FastAPI(
    title="DA301 Đề 06 — Sắc Việt Data Analytics Agent API",
    version="1.0.0",
    description="Python FastAPI backend reusing agent/orchestrator.py and skills/* directly.",
)

allowed_origins = os.getenv("ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in allowed_origins if o.strip()],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "da301-de06-analytics-agent",
        "builtin_raw_available": BUILTIN_RAW_DIR.exists(),
        "tmp_root": str(_tmp_root()),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/validate-builtin")
def validate_builtin() -> dict[str, Any]:
    """Validate built-in De_06 dataset schema live."""
    if not BUILTIN_RAW_DIR.exists():
        raise HTTPException(status_code=500, detail="Không tìm thấy thư mục data/raw đi kèm.")
    info = _inspect_input_dir(BUILTIN_RAW_DIR)
    return {"mode": "builtin", "source_label": "Bộ dữ liệu De_06 (data/raw)", **info}


@app.post("/api/upload")
async def upload_dataset(
    files: list[UploadFile] = File(...),
    upload_id: str | None = Form(default=None),
) -> dict[str, Any]:
    """Upload CSV/JSON dataset files into /tmp and immediately run Gate G1 schema validation."""
    uid = upload_id or uuid.uuid4().hex[:12]
    target = _upload_dir(uid)
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True, exist_ok=True)

    saved_names: list[str] = []
    for up in files:
        if not up.filename:
            continue
        clean_name = Path(up.filename).name
        if not (clean_name.endswith(".csv") or clean_name.endswith(".json")):
            continue
        content = await up.read()
        (target / clean_name).write_bytes(content)
        saved_names.append(clean_name)

    # If user uploaded CSVs without schema_mapping.json, do NOT fabricate missing CSVs;
    # only provide default schema_mapping.json if user explicitly wants standard De_06 mapping?
    # No: keep strict! Report schema_mapping.json missing in checklist if not uploaded.
    info = _inspect_input_dir(target)
    return {
        "mode": "upload",
        "upload_id": uid,
        "uploaded_files": sorted(saved_names),
        **info,
    }


@app.post("/api/run")
def run_agent_pipeline(
    mode: str = Form("builtin"),
    session_id: str | None = Form(default=None),
    upload_id: str | None = Form(default=None),
) -> dict[str, Any]:
    """Execute run_pipeline live into /tmp session directory and return all results."""
    sid = session_id or uuid.uuid4().hex[:12]
    _, out_dir, state_dir, log_path = _session_paths(sid)

    if mode == "builtin":
        in_dir = BUILTIN_RAW_DIR
    elif mode == "upload":
        if not upload_id:
            raise HTTPException(status_code=400, detail="Thiếu upload_id cho chế độ tải lên.")
        in_dir = _upload_dir(upload_id)
        if not in_dir.exists():
            raise HTTPException(status_code=404, detail="Không tìm thấy thư mục tải lên (có thể đã hết hạn).")
    else:
        raise HTTPException(status_code=400, detail=f"Chế độ mode không hợp lệ: {mode}")

    # Run real orchestrator (atomic staging -> commit on full PASS; preserves previous valid outputs/state on fail)
    pipe_res = run_pipeline(
        input_dir=in_dir,
        out_dir=out_dir,
        state_dir=state_dir,
        log_path=log_path,
    )

    if pipe_res["status"] == "SUCCESS":
        return _collect_run_payload(sid, out_dir, pipe_res)

    # On failure or NEEDS_HUMAN_REVIEW: return clear error + preserve any prior valid outputs
    has_prior_valid = (out_dir / "reconciliation.json").exists() and (out_dir / "clean.csv").exists()
    if has_prior_valid:
        payload = _collect_run_payload(sid, out_dir, pipe_res)
        payload["has_preserved_previous_results"] = True
        return payload

    return {
        "session_id": sid,
        "has_preserved_previous_results": False,
        "pipeline": {
            "run_id": pipe_res.get("run_id"),
            "timestamp": pipe_res.get("timestamp"),
            "status": pipe_res.get("status"),
            "failed_gate": pipe_res.get("failed_gate"),
            "error": pipe_res.get("error"),
            "preserved_previous_outputs_and_state": pipe_res.get(
                "preserved_previous_outputs_and_state", True
            ),
            "duration_sec": pipe_res.get("duration_sec"),
            "gates": pipe_res.get("gates", {}),
            "steps": pipe_res.get("steps", {}),
            "warnings": pipe_res.get("warnings", []),
        },
        "reconciliation": None,
        "eda": None,
        "kpi": None,
        "diagnose": None,
        "markdown": {},
        "charts": [],
        "downloadables": [],
    }


@app.post("/api/replay")
def run_agent_replay(
    session_id: str = Form(...),
    mode: str = Form("builtin"),
    upload_id: str | None = Form(default=None),
) -> dict[str, Any]:
    """Run skills.replay.run_replay live on the current session's valid state/ snapshot."""
    _, out_dir, state_dir, log_path = _session_paths(session_id)
    if not (state_dir / "clean.csv").exists():
        raise HTTPException(
            status_code=400,
            detail="Chưa có trạng thái state/ hợp lệ trong phiên này. Vui lòng bấm 'Chạy Agent' trước khi chạy Replay.",
        )

    if mode == "upload" and upload_id and (_upload_dir(upload_id) / "replay_batch.csv").exists():
        replay_csv = _upload_dir(upload_id) / "replay_batch.csv"
    else:
        replay_csv = BUILTIN_RAW_DIR / "replay_batch.csv"

    if not replay_csv.exists():
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp replay_batch.csv.")

    res = run_replay(
        state_dir=state_dir,
        replay_path=replay_csv,
        out_dir=out_dir,
        log_path=log_path,
    )
    report_md = _read_text_if_exists(out_dir / "replay_report.md")
    return {
        "session_id": session_id,
        "replay_result": res,
        "replay_report_md": report_md,
    }


@app.get("/api/download/{session_id}/{file_path:path}")
def download_file(session_id: str, file_path: str) -> FileResponse:
    """Download a single result artifact from the current session's /tmp outputs."""
    _, out_dir, _, _ = _session_paths(session_id)

    if file_path == "test_report.md":
        if not DOCS_TEST_REPORT.exists():
            raise HTTPException(status_code=404, detail="Chưa có docs/test_report.md.")
        return FileResponse(DOCS_TEST_REPORT, filename="test_report.md")

    resolved = (out_dir / file_path).resolve()
    out_root_resolved = out_dir.resolve()
    if out_root_resolved not in resolved.parents and resolved != out_root_resolved:
        raise HTTPException(status_code=403, detail="Đường dẫn tệp không hợp lệ.")
    if not resolved.exists() or not resolved.is_file():
        raise HTTPException(status_code=404, detail=f"Không tìm thấy tệp kết quả: {file_path}")

    return FileResponse(resolved, filename=resolved.name)


@app.get("/api/download-zip/{session_id}")
def download_all_zip(session_id: str) -> StreamingResponse:
    """Bundle all artifacts of the current session into a downloadable ZIP archive."""
    _, out_dir, _, log_path = _session_paths(session_id)
    if not out_dir.exists():
        raise HTTPException(status_code=404, detail="Chưa có kết quả trong phiên này.")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(out_dir.rglob("*")):
            if p.is_file():
                zf.write(p, arcname=str(p.relative_to(out_dir)))
        if DOCS_TEST_REPORT.exists():
            zf.write(DOCS_TEST_REPORT, arcname="docs/test_report.md")
        if log_path.exists():
            zf.write(log_path, arcname="logs/run_log.jsonl")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="sac_viet_de06_{session_id}.zip"'
        },
    )


@app.get("/api/logs")
def get_run_logs(
    session_id: str | None = Query(default=None),
    include_project_log: bool = Query(default=False),
) -> dict[str, Any]:
    """Return structured JSONL run logs for the current session (and optionally project log)."""
    entries: list[dict[str, Any]] = []

    def _read_jsonl(path: Path, source: str) -> None:
        if not path.exists():
            return
        for line in path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
                obj["_source"] = source
                entries.append(obj)
            except json.JSONDecodeError:
                continue

    if session_id:
        _, _, _, s_log = _session_paths(session_id)
        _read_jsonl(s_log, f"session:{session_id}")

    if include_project_log or not session_id:
        _read_jsonl(PROJECT_RUN_LOG, "project:logs/run_log.jsonl")

    entries.sort(key=lambda x: str(x.get("timestamp", "")), reverse=True)
    return {"count": len(entries), "entries": entries}
