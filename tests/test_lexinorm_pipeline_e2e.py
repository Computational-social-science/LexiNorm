"""Exercise the real monitor CLI and HTTP recovery loop in a scratch checkout."""

import hashlib
import json
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
COPY_PATHS = (
    "scripts/monitor_site.py",
    "scripts/build_site.py",
    "site",
    "src",
    "validation",
    "LexiNorm-Research-Plan.md",
)
EVIDENCE = Path("validation/lexinorm-boundary-results.json")
SCORER = Path("validation/lexinorm_boundary.py")
ENGINE = Path("src/spelling_checker/__init__.py")
INDEX = Path("dist/lexinorm-site/index.html")
DASHBOARD = Path("dist/lexinorm-site/dashboard.html")


def copy_checkout(destination):
    for item in COPY_PATHS:
        source = ROOT / item
        target = destination / item
        if source.is_dir():
            shutil.copytree(
                source, target, ignore=shutil.ignore_patterns("__pycache__")
            )
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)


def request(url):
    with urlopen(url, timeout=2) as response:
        return response.status, response.read()


def wait_for_snapshot(base_url, predicate, timeout=60):
    deadline = time.monotonic() + timeout
    last_snapshot = None
    while time.monotonic() < deadline:
        try:
            status, body = request(f"{base_url}/api/status")
            assert status == 200
            last_snapshot = json.loads(body)
            if predicate(last_snapshot):
                return last_snapshot
        except (OSError, json.JSONDecodeError):
            pass
        time.sleep(0.15)
    raise AssertionError(
        f"Timed out waiting for monitor state. Last snapshot: {last_snapshot}"
    )


def check_status(snapshot, chain, status):
    return any(
        item["id"] == chain and item["status"] == status for item in snapshot["checks"]
    )


def test_monitor_serves_and_recovers_real_pipeline_states(tmp_path):
    checkout = tmp_path / "checkout"
    copy_checkout(checkout)
    # Exercise the real fingerprint check without requiring the historical data in CI.
    data_dir = tmp_path / "dictionaries"
    data_dir.mkdir()
    evidence_path = checkout / EVIDENCE
    record = json.loads(evidence_path.read_bytes())
    for name in record["data_sha256"]:
        content = f"E2E fixture for {name}\n".encode()
        (data_dir / name).write_bytes(content)
        record["data_sha256"][name] = hashlib.sha256(content).hexdigest()
    evidence_path.write_text(json.dumps(record), encoding="utf-8")

    process = subprocess.Popen(
        [
            sys.executable,
            "scripts/monitor_site.py",
            "--port",
            "0",
            "--interval",
            "1",
            "--data-dir",
            str(data_dir),
        ],
        cwd=checkout,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    lines = queue.Queue()

    def read_lines():
        for line in process.stdout:
            lines.put(line.rstrip())

    reader = threading.Thread(target=read_lines, daemon=True)
    reader.start()
    try:
        try:
            address = lines.get(timeout=15)
        except queue.Empty as error:
            raise AssertionError(
                "Monitor CLI did not publish its runtime URL"
            ) from error
        assert address.startswith("http://127.0.0.1:")
        base_url = address.removesuffix("/dashboard.html")

        initial = wait_for_snapshot(
            base_url,
            lambda snapshot: check_status(snapshot, "science", "FAIL")
            and check_status(snapshot, "site", "PASS")
            and check_status(snapshot, "recovery", "SKIP"),
        )
        assert check_status(initial, "dictionaries", "PASS")
        assert check_status(initial, "engine", "PASS")
        assert check_status(initial, "controls", "PASS")
        http_status, dashboard = request(f"{base_url}/dashboard.html")
        assert http_status == 200
        assert b"Acceptance dashboard" in dashboard
        assert b"Recorded scientific gate" in dashboard
        assert b"FAIL" in dashboard
        assert b'id="replay-data"' in dashboard
        assert b'id="evidence-gaps"' in dashboard
        assert b"replay-explorer.js" in dashboard
        assert request(f"{base_url}/replay-explorer.js") == (
            200,
            (checkout / "site/replay-explorer.js").read_bytes(),
        )
        assert b"custodian-key" not in dashboard and b"manuscript/" not in dashboard

        original_site = (checkout / INDEX).read_bytes()
        (checkout / INDEX).write_bytes(b"stale generated homepage")
        healed = wait_for_snapshot(
            base_url,
            lambda snapshot: check_status(snapshot, "science", "FAIL")
            and check_status(snapshot, "site", "PASS")
            and check_status(snapshot, "recovery", "HEALED"),
        )
        assert [
            (event["chain"], event["status"])
            for event in healed["events"][len(initial["events"]) :]
        ] == [("site", "FAIL"), ("recovery", "HEALED"), ("site", "PASS")]
        assert (checkout / INDEX).read_bytes() == original_site
        assert request(f"{base_url}/")[1] == original_site
        assert (checkout / DASHBOARD).is_file()

        original_evidence = evidence_path.read_bytes()
        malformed = b"{ malformed evidence\n"
        evidence_path.write_bytes(malformed)
        withheld = wait_for_snapshot(
            base_url,
            lambda snapshot: check_status(snapshot, "science", "INDETERMINATE")
            and check_status(snapshot, "site", "FAIL")
            and check_status(snapshot, "recovery", "SKIP"),
        )
        assert any(
            event["chain"] == "recovery"
            and event["status"] == "SKIP"
            and "review" in event["detail"].lower()
            for event in withheld["events"]
        )
        assert evidence_path.read_bytes() == malformed
        assert (checkout / INDEX).read_bytes() == original_site
        assert request(f"{base_url}/")[1] == original_site

        evidence_path.write_bytes(original_evidence)
        restored = wait_for_snapshot(
            base_url,
            lambda snapshot: check_status(snapshot, "science", "FAIL")
            and check_status(snapshot, "site", "PASS"),
        )
        assert check_status(restored, "recovery", "SKIP")
        assert evidence_path.read_bytes() == original_evidence
        assert request(f"{base_url}/")[1] == original_site

        dictionary_path = data_dir / "whitelist.txt"
        engine_path = checkout / ENGINE
        scorer_path = checkout / SCORER
        faults = {
            dictionary_path: b"bad checksum\n",
            engine_path: b"raise RuntimeError('E2E engine fault')\n",
            scorer_path: b"raise SystemExit(17)\n",
        }
        originals = {path: path.read_bytes() for path in faults}
        for path, contents in faults.items():
            path.write_bytes(contents)
        upstream_failed = wait_for_snapshot(
            base_url,
            lambda snapshot: all(
                check_status(snapshot, stage, "FAIL")
                for stage in ("dictionaries", "engine", "controls", "site")
            ),
        )
        assert check_status(upstream_failed, "science", "FAIL")
        assert check_status(upstream_failed, "recovery", "SKIP")
        assert any(
            event["chain"] == "recovery"
            and event["status"] == "SKIP"
            and "Scorer controls" in event["detail"]
            for event in upstream_failed["events"]
        )
        assert request(f"{base_url}/")[1] == original_site
        assert all(path.read_bytes() == contents for path, contents in faults.items())
        for path, contents in originals.items():
            path.write_bytes(contents)
        recovered = wait_for_snapshot(
            base_url,
            lambda snapshot: all(
                check_status(snapshot, stage, "PASS")
                for stage in ("dictionaries", "engine", "controls", "site")
            ),
        )
        assert check_status(recovered, "science", "FAIL")
        assert request(f"{base_url}/")[1] == original_site
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
