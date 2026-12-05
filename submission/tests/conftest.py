"""Pytest configuration and automatic docs/test_report.md generator."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

_RECORDS: dict[str, dict[str, Any]] = {}


@pytest.fixture
def record_test_case(request: pytest.FixtureRequest):
    """Fixture allowing each test to attach structured input/expected/actual metadata."""
    nodeid = request.node.nodeid

    def _record(
        *,
        title: str,
        input_desc: str,
        expected: str,
        actual: str,
    ) -> None:
        _RECORDS[nodeid] = {
            "nodeid": nodeid,
            "title": title,
            "input_desc": input_desc,
            "expected": expected,
            "actual": actual,
            "outcome": "UNKNOWN",
            "duration_sec": 0.0,
        }

    return _record


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]):
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call":
        rec = _RECORDS.setdefault(
            item.nodeid,
            {
                "nodeid": item.nodeid,
                "title": item.name,
                "input_desc": "Xem chi tiết mã kiểm thử",
                "expected": "Khẳng định (assert) đạt",
                "actual": "",
                "outcome": "UNKNOWN",
                "duration_sec": 0.0,
            },
        )
        rec["outcome"] = "Đạt" if rep.passed else "Không đạt"
        rec["duration_sec"] = round(float(rep.duration), 4)
        if rep.failed and not rec.get("actual"):
            rec["actual"] = str(rep.longreprtext).splitlines()[-1] if rep.longreprtext else "FAIL"


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Automatically generate docs/test_report.md when test_pipeline.py is executed."""
    pipeline_records = [
        r for r in _RECORDS.values() if "test_pipeline.py" in r["nodeid"]
    ]
    if not pipeline_records:
        return

    all_records = list(_RECORDS.values())
    passed_cnt = sum(1 for r in all_records if r["outcome"] == "Đạt")
    total_cnt = len(all_records)
    ts = datetime.now(timezone.utc).isoformat()

    lines = [
        "# Báo cáo Kiểm thử Tự động (`pytest`) — DA301 Đề 06 (Sắc Việt)",
        "",
        f"> Sinh tự động từ hook `pytest_sessionfinish` trong `tests/conftest.py` lúc `{ts}`. Nhật ký đầy đủ lưu tại `logs/pytest_output.txt`.",
        "",
        f"- **Tổng số ca kiểm thử**: `{total_cnt}`",
        f"- **Số ca Đạt**: `{passed_cnt}/{total_cnt}` (`exitstatus = {exitstatus}`)",
        "",
        "| STT | Test | Đầu vào | Kết quả kỳ vọng | Kết quả thực tế | Thời gian (s) | Kết luận |",
        "|---:|---|---|---|---|---:|---|",
    ]
    for idx, rec in enumerate(all_records, start=1):
        esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {idx} | `{esc(rec['title'])}` | {esc(rec['input_desc'])} | {esc(rec['expected'])} "
            f"| {esc(rec['actual'])} | {rec['duration_sec']:.3f} | **{rec['outcome']}** |"
        )
    lines.append("")

    report_path = _PROJECT_ROOT / "docs" / "test_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
