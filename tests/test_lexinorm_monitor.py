"""Exercise monitor checks and recovery in an isolated site tree."""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "lexinorm_monitor", ROOT / "scripts/monitor_site.py"
)
monitor_site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(monitor_site)


@pytest.fixture
def checkout(tmp_path):
    for relative in ("scripts", "site", "src/spelling_checker", "validation"):
        shutil.copytree(
            ROOT / relative,
            tmp_path / relative,
            ignore=shutil.ignore_patterns("__pycache__"),
        )
    shutil.copyfile(
        ROOT / "LexiNorm-Research-Plan.md", tmp_path / "LexiNorm-Research-Plan.md"
    )
    return tmp_path


def statuses(snapshot):
    return {item["id"]: item["status"] for item in snapshot["checks"]}


def test_once_reports_scientific_failure_without_operational_failure(checkout):
    monitor_site.build_site.build(checkout)
    result = subprocess.run(
        [sys.executable, "-B", "scripts/monitor_site.py", "--once", "--no-heal"],
        cwd=checkout,
        check=True,
        capture_output=True,
        timeout=25,
    )
    snapshot = json.loads(result.stdout)
    assert statuses(snapshot) == {
        "dictionaries": "SKIP",
        "engine": "PASS",
        "controls": "PASS",
        "science": "FAIL",
        "site": "PASS",
        "recovery": "SKIP",
    }
    assert list(statuses(snapshot)) == list(monitor_site.LABELS)
    assert snapshot["observed_at"].endswith("+00:00")


def test_regenerate_missing_and_stale_site_with_ordered_transitions(checkout):
    monitor_site.build_site.build(checkout)
    output = checkout / monitor_site.build_site.OUTPUT
    first, second = output / "index.html", output / "dashboard.html"
    first.unlink()
    second.write_text("stale", encoding="utf-8")
    monitor = monitor_site.Monitor(checkout, 1)
    snapshot = monitor.poll()
    assert statuses(snapshot)["recovery"] == "HEALED"
    assert statuses(snapshot)["site"] == "PASS"
    assert [(event["chain"], event["status"]) for event in snapshot["events"][-3:]] == [
        ("site", "FAIL"),
        ("recovery", "HEALED"),
        ("site", "PASS"),
    ]
    monitor_site.build_site.build(checkout, check=True)
    assert statuses(monitor.poll())["recovery"] == "SKIP"
    assert any(event["status"] == "HEALED" for event in monitor.snapshot["events"])


@pytest.mark.parametrize(
    "defect", ["corrupt-results", "missing-report", "corrupt-protocol"]
)
def test_scientific_bundle_defect_blocks_recovery(checkout, defect):
    monitor_site.build_site.build(checkout)
    corrupt = {
        "corrupt-results": monitor_site.build_site.BOUNDARY_RESULT,
        "missing-report": monitor_site.build_site.BOUNDARY_REPORT,
        "corrupt-protocol": monitor_site.build_site.BOUNDARY_PROTOCOL,
    }
    evidence = checkout / corrupt[defect]
    if defect == "missing-report":
        evidence.unlink()
    else:
        evidence.write_bytes(b"malformed")
    generated = checkout / monitor_site.build_site.OUTPUT / "index.html"
    generated.write_bytes(b"stale")
    record = monitor_site.Monitor(checkout, 1).poll()
    assert statuses(record)["science"] == "INDETERMINATE"
    assert statuses(record)["site"] == "FAIL"
    assert statuses(record)["recovery"] == "SKIP"
    assert generated.read_bytes() == b"stale"
    if defect == "missing-report":
        assert not evidence.exists()
    else:
        assert evidence.read_bytes() == b"malformed"


def test_recovery_preserves_unexpected_files(checkout):
    monitor_site.build_site.build(checkout)
    unexpected = checkout / monitor_site.build_site.OUTPUT / "unexpected.txt"
    unexpected.write_bytes(b"leave this unchanged")
    result = monitor_site.Monitor(checkout, 1).poll()
    assert statuses(result)["recovery"] == "FAIL"
    assert statuses(result)["site"] == "FAIL"
    assert unexpected.read_bytes() == b"leave this unchanged"
