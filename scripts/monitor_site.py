"""Serve a local LexiNorm status snapshot and repair generated pages safely."""

import argparse
import hashlib
import importlib
import json
import mimetypes
import os
import re
import stat
import subprocess
import sys
import threading
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
build_site = importlib.import_module("build_site")

ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    "dictionaries": "Dictionary integrity",
    "engine": "Correction engine",
    "controls": "Scorer controls",
    "science": "Scientific gate",
    "site": "Generated site",
    "recovery": "Safe recovery",
}
DICTIONARIES = (
    "improved_symspell_dict.txt",
    "improved_bigram_dict.txt",
    "whitelist.txt",
)
STATIC_FILES = {Path("index.html"), Path("dashboard.html"), *build_site.ASSETS} | {
    Path("evidence") / path
    for path in (
        *build_site.DOWNLOADS,
        *build_site.JOIN_DOWNLOADS,
        *build_site.BOUNDARY_DOWNLOADS,
        *build_site.OPTIONAL_DOWNLOADS,
        build_site.RANKED_GAP_DEVELOPMENT,
        build_site.RANKED_GAP_ICDAR,
        build_site.LINE_EVIDENCE_RESULT,
        build_site.RFC_GAP_RESULT,
        build_site.CLEAN_PASSAGE_RESULT,
        build_site.CLEAN_CENSUS_RESULT,
    )
}
TIMEOUT = 12
ENGINE_PROBE = r"""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, sys.argv[1])
from spelling_checker import SpellingChecker

with TemporaryDirectory(prefix='lexinorm-monitor-') as directory:
    data = Path(directory)
    unigram = data / 'improved_symspell_dict.txt'
    bigram = data / 'improved_bigram_dict.txt'
    unigram.write_text('government|100\nblue|100\nberry|100\nand|100\nblueberryand|100\n', encoding='utf-8')
    bigram.write_text('blue berry|100\n', encoding='utf-8')
    before = unigram.read_bytes(), bigram.read_bytes()
    basic = SpellingChecker(data)
    both = SpellingChecker(data, experimental_join=True, experimental_split=True)
    guarded = SpellingChecker(data, experimental_split=True, split_policy='compound-guard')
    phrased = SpellingChecker(data, experimental_split=True, split_policy='positive-phrase')
    assert basic.correct_text('goverment') == 'government'
    assert both.correct_text('blueberry, blue berryand') == 'blue berry, blueberryand'
    assert guarded.correct_text('blueberry') == 'blueberry'
    assert phrased.correct_text('blueberry') == 'blue berry'
    assert both.correct_text('blueberry and') == basic.correct_text('blueberry and')
    url = 'https://example.test/blueberry'
    assert both.correct_text(url) == url
    assert (unigram.read_bytes(), bigram.read_bytes()) == before
"""


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def check_item(chain, status, detail):
    return dict(id=chain, label=LABELS[chain], status=status, detail=detail)


def check_process(root, chain, args, detail):
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", *args],
            cwd=root,
            capture_output=True,
            timeout=TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return check_item(chain, "FAIL", f"Timed out after {TIMEOUT} seconds")
    except OSError:
        return check_item(chain, "FAIL", "Could not start the local check")
    if result.returncode:
        return check_item(chain, "FAIL", f"Local check returned {result.returncode}")
    return check_item(chain, "PASS", detail)


def scientific_record(root):
    try:
        bundle = {
            item: (root / item).read_text(encoding="utf-8-sig")
            for item in build_site.BOUNDARY_DOWNLOADS
        }
        record = build_site.load_boundary_record(bundle[build_site.BOUNDARY_RESULT])
        reservation = json.loads(
            bundle[Path("validation/lexinorm-boundary-reservation.json")]
        )
        ids = {row["id"] for row in record["records"]}
        approvals = reservation["accepted_ids"]
        protocol = bundle[build_site.BOUNDARY_PROTOCOL]
        if (
            not all(body.strip() for body in bundle.values())
            or not protocol.startswith("# LexiNorm independent boundary protocol")
            or not bundle[build_site.BOUNDARY_REPORT].startswith(
                "# LexiNorm independent boundary result"
            )
            or len(approvals) != len(ids)
            or set(approvals) != ids
            or reservation["candidate_commit"] != record["candidate_commit"]
            or any(
                re.fullmatch(r"[0-9a-f]{64}", record["data_sha256"][name]) is None
                for name in DICTIONARIES
            )
            or any(
                re.fullmatch(r"[0-9a-f]{40}", revision) is None
                or revision not in protocol
                for revision in (
                    record["baseline"]["commit"],
                    record["lightweight_commit"],
                    record["incumbent_commit"],
                    record["candidate_commit"],
                )
            )
        ):
            raise ValueError("Evidence metadata is inconsistent")
        return record, check_item(
            "science", record["status"], "Validated recorded boundary gate"
        )
    except (KeyError, OSError, TypeError, ValueError):
        return None, check_item(
            "science",
            "INDETERMINATE",
            "Boundary evidence bundle is missing or inconsistent",
        )


def dictionary_check(data_dir, record):
    if data_dir is None:
        return check_item(
            "dictionaries", "SKIP", "No custom dictionary directory supplied"
        )
    if record is None:
        return check_item(
            "dictionaries", "INDETERMINATE", "Pinned evidence hashes unavailable"
        )
    try:
        expected = record["data_sha256"]
        for name in DICTIONARIES:
            digest = hashlib.sha256()
            with (data_dir / name).open("rb") as file:
                for block in iter(lambda: file.read(1024 * 1024), b""):
                    digest.update(block)
            if digest.hexdigest() != expected[name]:
                return check_item(
                    "dictionaries", "FAIL", f"SHA-256 mismatch for {name}"
                )
    except (AttributeError, KeyError, OSError, TypeError):
        return check_item(
            "dictionaries", "FAIL", "Could not verify all three pinned dictionaries"
        )
    return check_item(
        "dictionaries", "PASS", "All three SHA-256 values match the recorded inputs"
    )


def safe_path(root, relative):
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError("Unsafe path")
    parent = root
    for part in relative.parts:
        parent = parent / part
        try:
            info = parent.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("Linked paths are unsupported")
    return parent


def regenerate(root):
    # Validate the entire source bundle and output paths before writing any file.
    output = safe_path(root, build_site.OUTPUT)
    if any(
        path.relative_to(output) not in STATIC_FILES
        for path in output.rglob("*")
        if path.is_file()
    ):
        raise ValueError("Unexpected generated artifact")
    for path in STATIC_FILES:
        safe_path(root, build_site.OUTPUT / path)
    expected = build_site.pages(root)
    if not expected.keys() <= STATIC_FILES or any(
        Path("evidence") / path not in expected
        for path in build_site.BOUNDARY_DOWNLOADS
    ):
        raise ValueError("Unexpected output from renderer")
    for path, body in expected.items():
        target = safe_path(root, build_site.OUTPUT / path)
        if target.is_file() and target.read_bytes() == body:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = None
        try:
            with NamedTemporaryFile(dir=target.parent, delete=False) as file:
                temp = Path(file.name)
                file.write(body)
            os.replace(temp, target)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)


def site_check(root):
    return check_process(
        root,
        "site",
        ["scripts/build_site.py", "--check"],
        "Generated output matches its sources",
    )


def pipeline(root, data_dir, heal):
    record, science = scientific_record(root)
    engine = check_process(
        root,
        "engine",
        ["-c", ENGINE_PROBE, str(root / "src")],
        "Basic correction, combined edits, split vetoes and input integrity verified",
    )
    controls = check_process(
        root,
        "controls",
        [
            "-c",
            "import runpy,sys; sys.path.insert(0,'validation'); sys.argv=['lexinorm_boundary.py','controls']; runpy.run_path('validation/lexinorm_boundary.py',run_name='__main__')",
        ],
        "Frozen replay scorer controls passed",
    )
    site = site_check(root)
    recovery = check_item("recovery", "SKIP", "Generated site already current")
    transitions = []
    if site["status"] == "FAIL":
        if not heal:
            recovery = check_item("recovery", "SKIP", "Automatic recovery is disabled")
        elif science["status"] == "INDETERMINATE":
            recovery = check_item(
                "recovery", "SKIP", "Evidence requires review before regeneration"
            )
        elif controls["status"] != "PASS":
            recovery = check_item(
                "recovery", "SKIP", "Scorer controls must pass before regeneration"
            )
        else:
            try:
                regenerate(root)
                rechecked = site_check(root)
                if rechecked["status"] != "PASS":
                    raise ValueError("Regenerated site verification failed")
                transitions.append(site)
                site = rechecked
                recovery = check_item(
                    "recovery",
                    "HEALED",
                    "Rebuilt generated site and verified the output",
                )
            except (KeyError, OSError, TypeError, ValueError):
                recovery = check_item(
                    "recovery", "FAIL", "Generated output could not be safely restored"
                )
    return [
        dictionary_check(data_dir, record),
        engine,
        controls,
        science,
        site,
        recovery,
    ], transitions


class Monitor:
    def __init__(self, root, interval, data_dir=None, heal=True):
        self.root = root
        self.data_dir = data_dir
        self.heal = heal
        self.interval = interval
        self.lock = threading.Lock()
        self.events = deque(maxlen=60)
        self.last_event = {}
        self.snapshot = self._snapshot(
            None,
            [
                check_item(chain, "INDETERMINATE", "Waiting for the first observation")
                for chain in LABELS
            ],
        )

    def _snapshot(self, observed_at, checks):
        return dict(
            observed_at=observed_at,
            interval_seconds=self.interval,
            checks=checks,
            events=list(self.events),
        )

    def poll(self):
        checks, transitions = pipeline(self.root, self.data_dir, self.heal)
        now = timestamp()
        # Publish detection, recovery, then the verified site state in that order.
        order = (
            [*checks[:4], *transitions, checks[-1], checks[-2]]
            if transitions
            else checks
        )
        with self.lock:
            for item in order:
                chain, status, detail = item["id"], item["status"], item["detail"]
                if self.last_event.get(chain) != (status, detail):
                    self.events.append(
                        dict(at=now, chain=chain, status=status, detail=detail)
                    )
                    self.last_event[chain] = status, detail
            self.snapshot = self._snapshot(now, checks)
            return self.snapshot

    def run(self, stop):
        while not stop.is_set():
            self.poll()
            stop.wait(self.interval)

    def handler(self):
        monitor = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self._serve(True)

            def do_HEAD(self):
                self._serve(False)

            def _serve(self, include_body):
                path = unquote(urlsplit(self.path).path)
                if path == "/api/status":
                    with monitor.lock:
                        body = json.dumps(monitor.snapshot).encode("utf-8")
                    content_type = "application/json; charset=utf-8"
                else:
                    relative = Path("index.html" if path == "/" else path.lstrip("/"))
                    try:
                        if relative not in STATIC_FILES:
                            raise FileNotFoundError
                        body = safe_path(
                            monitor.root, build_site.OUTPUT / relative
                        ).read_bytes()
                    except (OSError, ValueError):
                        self.send_error(404)
                        return
                    content_type = (
                        mimetypes.guess_type(str(relative))[0]
                        or "application/octet-stream"
                    )
                self.send_response(200)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                if include_body:
                    self.wfile.write(body)

        return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8783)
    parser.add_argument("--interval", type=int, default=8)
    parser.add_argument("--data-dir", type=Path)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--no-heal", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535 or args.interval < 1:
        parser.error("use a port from 0 to 65535 and a positive interval")
    monitor = Monitor(ROOT, args.interval, args.data_dir, not args.no_heal)
    if args.once:
        snapshot = monitor.poll()
        print(json.dumps(snapshot))
        return int(
            any(
                item["status"] == "INDETERMINATE"
                or (item["status"] == "FAIL" and item["id"] != "science")
                for item in snapshot["checks"]
            )
        )
    stop = threading.Event()
    with ThreadingHTTPServer(("127.0.0.1", args.port), monitor.handler()) as http:
        thread = threading.Thread(target=monitor.run, args=(stop,), daemon=True)
        thread.start()
        print(f"http://127.0.0.1:{http.server_port}/dashboard.html", flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            stop.set()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
