"""Pytest configuration and automatic docs/test_report.md generator."""

from __future__ import annotations

import json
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
    """Fixture allowing each test to attach structured metadata and evidence links."""
    nodeid = request.node.nodeid

    def _record(
        *,
        code: str = "",
        title: str,
        input_desc: str,
        expected: str,
        actual: str,
        evidence: str = "",
    ) -> None:
        _RECORDS[nodeid] = {
            "nodeid": nodeid,
            "code": code or title.split("_")[0].upper(),
            "title": title,
            "input_desc": input_desc,
            "expected": expected,
            "actual": actual,
            "evidence": evidence or f"`{nodeid}` & `logs/pytest_output.txt`",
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
                "code": f"TC-{len(_RECORDS)+1:02d}",
                "title": item.name,
                "input_desc": "Xem chi tiết mã kiểm thử",
                "expected": "Khẳng định (assert) đạt",
                "actual": "PASS" if rep.passed else "",
                "evidence": f"`{item.nodeid}` & `logs/pytest_output.txt`",
                "outcome": "UNKNOWN",
                "duration_sec": 0.0,
            },
        )
        rec["outcome"] = "Đạt" if rep.passed else "Không đạt"
        rec["duration_sec"] = round(float(rep.duration), 4)
        if rep.failed and not rec.get("actual"):
            rec["actual"] = str(rep.longreprtext).splitlines()[-1] if rep.longreprtext else "FAIL"


def _extract_independent_kpi_table(verify_md_path: Path) -> list[str]:
    """Read the DuckDB SQL vs Main KPI comparison table directly from verify/ket_qua_kiem_tra.md."""
    if not verify_md_path.exists():
        return [
            "_Chưa có tệp `verify/ket_qua_kiem_tra.md`. Chạy `verify/independent_check.py` để sinh bảng đối chiếu._"
        ]
    lines = verify_md_path.read_text(encoding="utf-8").splitlines()
    start_idx = None
    for idx, line in enumerate(lines):
        if line.startswith("## Chi tiết Mục 5"):
            start_idx = idx
            break
    if start_idx is None:
        return [
            "_Không tìm thấy bảng đối chiếu Mục 5 trong `verify/ket_qua_kiem_tra.md`._"
        ]
    extracted = []
    for line in lines[start_idx + 1 :]:
        if line.startswith("## "):
            break
        if line.strip():
            extracted.append(line)
    return extracted


def _build_replay_timing_section(replay_json_path: Path) -> list[str]:
    """Read 2-run replay timings and zero-duplicate-key proof directly from outputs/replay_result.json."""
    if not replay_json_path.exists():
        return [
            "_Chưa có tệp `outputs/replay_result.json`. Chạy `skills/replay.py` để tạo bằng chứng replay._"
        ]
    rep = json.loads(replay_json_path.read_text(encoding="utf-8"))
    r1 = rep["run_1"]
    r2 = rep["run_2"]
    rseq = rep["sequential_double_upsert_check"]
    checks = rep["idempotency_assertions"]
    j26 = r1["jan_2026_check"]

    return [
        f"> Nguồn dữ liệu tự động: `outputs/replay_result.json` & `outputs/replay_report.md` (tái sử dụng `{rep.get('reused_skill', 'skills.data_prep.run_data_prep')}`).",
        "",
        "| Lần chạy (trên cùng dữ liệu `state/` gốc + `replay_batch.csv`) | Thời gian (s) | Số dòng trước → sau | Số khóa `record_id` duy nhất | Có trùng khóa sau upsert? | Thêm mới / Upsert đã có | Tổng doanh thu `SUM(r)` (VNĐ) | SHA-256 tập khóa `record_id` |",
        "|---|---:|---:|---:|---|---|---:|---|",
        (
            f"| **Lần chạy 1** (Bản sao tạm 1) | `{r1['duration_sec']:.4f}s` "
            f"| {r1['before_rows']:,} → {r1['after_rows']:,} | {r1['after_unique_keys']:,} "
            f"| `{'KHÔNG' if not r1['has_duplicate_keys_after'] else 'CÓ'}` "
            f"| `+{r1['new_rows_added']:,}` / `{r1['existing_rows_upserted_no_dup']:,}` "
            f"| `{int(r1['after_total_revenue']):,}` | `{r1['record_id_set_sha256'][:16]}...` |"
        ),
        (
            f"| **Lần chạy 2** (Bản sao tạm 2) | `{r2['duration_sec']:.4f}s` "
            f"| {r2['before_rows']:,} → {r2['after_rows']:,} | {r2['after_unique_keys']:,} "
            f"| `{'KHÔNG' if not r2['has_duplicate_keys_after'] else 'CÓ'}` "
            f"| `+{r2['new_rows_added']:,}` / `{r2['existing_rows_upserted_no_dup']:,}` "
            f"| `{int(r2['after_total_revenue']):,}` | `{r2['record_id_set_sha256'][:16]}...` |"
        ),
        (
            f"| **Nạp lặp liên tiếp** (`state + replay + replay`) | `{rseq['duration_sec']:.4f}s` "
            f"| {rseq['before_rows']:,} → {rseq['after_rows']:,} | {rseq['after_unique_keys']:,} "
            f"| `{'KHÔNG' if not rseq['has_duplicate_keys_after'] else 'CÓ'}` "
            f"| `+{rseq['new_rows_added']:,}` / `{rseq['existing_rows_upserted_no_dup']:,}` "
            f"| `{int(rseq['after_total_revenue']):,}` | `{rseq['record_id_set_sha256'][:16]}...` |"
        ),
        "",
        f"- **Bằng chứng không tăng trùng khóa & bất biến**: `same_record_id_set = {checks['same_record_id_set']}`, `zero_duplicate_keys = {checks['zero_duplicate_keys']}`, `same_total_revenue = {checks['same_total_revenue']}`, `exact_1000_new_and_50_existing = {checks['exact_1000_new_and_50_existing']}`, `historical_state_and_kpis_untouched = {checks['historical_state_and_kpis_untouched']}`.",
        f"- **Kiểm tra tháng `2026-01` (không có chỉ tiêu & sự kiện)**: `target_attainment_rate = NA` (`target_status = {j26['target_status']}`), `events_count_nonzero_rows = {j26['events_count_nonzero_rows']}`, `event_score_mean_nonempty_rows = {j26['event_score_mean_nonempty_rows']}`.",
    ]


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Automatically generate docs/test_report.md when test_pipeline.py is executed."""
    pipeline_records = [
        r for r in _RECORDS.values() if "test_pipeline.py" in r["nodeid"]
    ]
    if not pipeline_records:
        return

    all_records = sorted(_RECORDS.values(), key=lambda r: str(r.get("code", "")))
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
        "## 1. Bảng kết quả từng ca kiểm thử",
        "",
        "| Mã | Tên test | Đầu vào | Kết quả kỳ vọng | Kết quả thực tế | Thời gian (s) | Kết luận | Bằng chứng (file / log) |",
        "|---|---|---|---|---|---:|---|---|",
    ]
    for rec in all_records:
        esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| `{esc(rec['code'])}` | `{esc(rec['title'])}` | {esc(rec['input_desc'])} "
            f"| {esc(rec['expected'])} | {esc(rec['actual'])} | {rec['duration_sec']:.3f} "
            f"| **{rec['outcome']}** | {esc(rec['evidence'])} |"
        )

    lines.extend(
        [
            "",
            "## 2. Bảng đối chiếu Chính vs Kiểm tra độc lập (6 KPI — trích từ `verify/ket_qua_kiem_tra.md`)",
            "",
            "> Nguồn độc lập không import `skills/` hoặc `agent/`: `verify/independent_check.py`, `verify/ket_qua_kiem_tra.md`, `verify/independent_check_output.txt`.",
            "",
            *_extract_independent_kpi_table(_PROJECT_ROOT / "verify" / "ket_qua_kiem_tra.md"),
            "",
            "## 3. Bảng thời gian 2 lần chạy Replay & Bằng chứng không tăng trùng khóa",
            "",
            *_build_replay_timing_section(_PROJECT_ROOT / "outputs" / "replay_result.json"),
            "",
        ]
    )

    report_path = _PROJECT_ROOT / "docs" / "test_report.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
