"""End-to-end tests for api/index.py FastAPI endpoints (reusing agent & skills)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from api.index import app

PROJECT_ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app)


def test_api_end_to_end_flow(record_test_case) -> None:
    # 1. Health check
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"
    assert r_health.json()["builtin_raw_available"] is True

    # 2. Validate built-in De_06 dataset live
    r_val = client.get("/api/validate-builtin")
    assert r_val.status_code == 200
    val_body = r_val.json()
    assert val_body["schema_valid"] is True
    assert len(val_body["checklist"]) == 10

    # 3. Run full Agent pipeline live on built-in dataset
    r_run = client.post("/api/run", data={"mode": "builtin"})
    assert r_run.status_code == 200
    run_body = r_run.json()
    sid = run_body["session_id"]
    assert run_body["pipeline"]["status"] == "SUCCESS"
    assert all(
        run_body["pipeline"]["gates"][g]["status"] == "PASS"
        for g in ("G1", "G2", "G3", "G4")
    )
    assert run_body["reconciliation"]["raw_rows"] == 48480
    assert run_body["reconciliation"]["clean_rows"] == 45120
    assert len(run_body["charts"]) == 9
    assert run_body["charts"][0]["data_url"].startswith("data:image/png;base64,")
    assert "910,733,495" in run_body["markdown"]["insights"]

    # 4. Upload broken source_A.csv (missing discount_rate) -> schema_valid=False
    raw_a = (PROJECT_ROOT / "data" / "raw" / "source_A.csv").read_text(encoding="utf-8-sig").splitlines()
    bad_header = ",".join(c for c in raw_a[0].split(",") if c != "discount_rate")
    bad_rows = [bad_header] + [",".join(line.split(",")[:-1]) for line in raw_a[1:5]]
    bad_bytes = ("\n".join(bad_rows)).encode("utf-8-sig")

    r_up = client.post(
        "/api/upload",
        files=[("files", ("source_A.csv", bad_bytes, "text/csv"))],
    )
    assert r_up.status_code == 200
    up_body = r_up.json()
    assert up_body["schema_valid"] is False
    bad_uid = up_body["upload_id"]

    # 5. Re-run Agent with broken upload on SAME session_id -> fails G1 & preserves prior valid results
    r_bad_run = client.post(
        "/api/run",
        data={"mode": "upload", "session_id": sid, "upload_id": bad_uid},
    )
    assert r_bad_run.status_code == 200
    bad_body = r_bad_run.json()
    assert bad_body["pipeline"]["status"] == "FAILED"
    assert bad_body["pipeline"]["failed_gate"] == "G1"
    assert bad_body["has_preserved_previous_results"] is True
    assert bad_body["reconciliation"]["clean_rows"] == 45120

    # 6. Run Replay live on session's preserved valid state/
    r_rep = client.post("/api/replay", data={"session_id": sid, "mode": "builtin"})
    assert r_rep.status_code == 200
    rep_body = r_rep.json()
    assert rep_body["replay_result"]["status"] == "OK"
    assert all(rep_body["replay_result"]["idempotency_assertions"].values())
    assert "NO_TARGET" in rep_body["replay_report_md"]

    # 7. Download individual files & ZIP
    for rel in ("clean.csv", "insights.md", "charts/waterfall_category.png", "test_report.md"):
        r_dl = client.get(f"/api/download/{sid}/{rel}")
        assert r_dl.status_code == 200, rel
        assert len(r_dl.content) > 100

    r_zip = client.get(f"/api/download-zip/{sid}")
    assert r_zip.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r_zip.content)) as zf:
        names = set(zf.namelist())
        assert "clean.csv" in names
        assert "insights.md" in names
        assert "charts/waterfall_category.png" in names
        assert "docs/test_report.md" in names
        assert "logs/run_log.jsonl" in names

    # 8. Live session logs
    r_logs = client.get(f"/api/logs?session_id={sid}")
    assert r_logs.status_code == 200
    logs_body = r_logs.json()
    assert logs_body["count"] >= 6
    steps_seen = {e["step"] for e in logs_body["entries"]}
    assert {"data_prep", "eda", "kpi", "diagnose", "orchestrator", "replay"}.issubset(steps_seen)

    record_test_case(
        code="TC-14",
        title="test_api_end_to_end_flow",
        input_desc="FastAPI TestClient gọi đủ 8 luồng: /api/health, /api/validate-builtin, /api/run (De_06), /api/upload (thiếu cột discount_rate) -> /api/run lỗi G1, /api/replay, /api/download & /api/download-zip, /api/logs",
        expected="Chạy thật qua agent/orchestrator & skills; G1-G4 Đạt (45.120 dòng sạch, 9 biểu đồ PNG); upload thiếu cột dừng ở G1 và bảo toàn kết quả hợp lệ cũ; replay OK không trùng khóa; ZIP đủ artifact & logs",
        actual=f"status=SUCCESS (45,120 clean, {len(run_body['charts'])} charts); thiếu cột failed_gate=G1 & preserved=True; replay=OK; ZIP hợp lệ; logs={logs_body['count']} dòng",
        evidence="`tests/test_api.py::test_api_end_to_end_flow`, `api/index.py`, `logs/pytest_output.txt`",
    )
