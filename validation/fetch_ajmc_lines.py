"""Fetch only manual OCR transcriptions on the seven matched AjMC pages."""

import argparse
import hashlib
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

try:
    from validation.ajmc_train_pages import GT_COMMIT, checked_line_list, ground_truth
except ModuleNotFoundError as exc:
    if exc.name != "validation":
        raise
    from ajmc_train_pages import GT_COMMIT, checked_line_list, ground_truth

PAGES = {("cu31924087948174", page) for page in ("0035", "0040", "0051", "0063")} | {
    ("sophoclesplaysa05campgoog", page) for page in ("0014", "0050", "0146")
}
TREE_URL = (
    "https://api.github.com/repos/AjaxMultiCommentary/GT-commentaries-OCR/git/trees/"
    f"{GT_COMMIT}?recursive=1"
)
RAW_URL = (
    "https://raw.githubusercontent.com/AjaxMultiCommentary/GT-commentaries-OCR/"
    f"{GT_COMMIT}/"
)
FLAT_NAME = re.compile(r"[A-Za-z0-9]+_[0-9]{4}_[0-9]+\.gt\.txt")
MAX_BYTES = 100_000
RETRIES = 3
WORKERS = 8


def blob_sha1(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def manifest(tree):
    checked_line_list(tree)
    paired, _ = ground_truth(tree)
    result = {}
    for row in tree["tree"]:
        path = row["path"]
        match = re.fullmatch(
            r"data/([A-Za-z0-9]+)/GT-pairs/([A-Za-z0-9]+)_([0-9]{4})_([0-9]+)\.gt\.txt",
            path,
        )
        if not match:
            continue
        work, repeated_work, page, line = match.groups()
        if work != repeated_work or (work, page) not in PAGES:
            continue
        pair = (work, page)
        if row["type"] != "blob" or pair not in paired:
            raise ValueError("Selected transcription has no verified paired line image")
        if path.rsplit("/", 1)[-1] in result:
            raise ValueError("Duplicate flat filename in selected pages")
        sha = row.get("sha", "")
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            raise ValueError("Invalid Git blob identifier")
        result[path.rsplit("/", 1)[-1]] = {"path": path, "sha": sha}
    if len(result) != 413 or set(PAGES) != {
        (item["path"].split("/")[1], item["path"].split("/")[3].split("_")[1])
        for item in result.values()
    }:
        raise ValueError(
            "Selected pages or transcription count differ from registration"
        )
    return dict(sorted(result.items()))


def checked_bytes(name, raw, expected):
    if not FLAT_NAME.fullmatch(name) or len(raw) > MAX_BYTES:
        raise ValueError("Unexpected transcription filename or byte size")
    if blob_sha1(raw) != expected["sha"]:
        raise ValueError("Downloaded transcription differs from pinned Git blob")
    return raw


def download(name, record, destination, opener=urlopen, retries=RETRIES):
    existing = destination / name
    if existing.exists():
        try:
            return name, checked_bytes(name, existing.read_bytes(), record)
        except (OSError, ValueError):
            pass

    url = RAW_URL + record["path"]
    failure = None
    for attempt in range(retries):
        temporary = destination / f".{name}.{os.getpid()}.{attempt}.part"
        try:
            request = Request(
                url, headers={"User-Agent": "LexiNorm-source-verification"}
            )
            with opener(request, timeout=20) as response:
                if getattr(response, "status", 200) != 200:
                    raise ValueError("Raw source did not return HTTP 200")
                raw = response.read(MAX_BYTES + 1)
            checked_bytes(name, raw, record)
            with temporary.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, existing)
            return name, raw
        except (OSError, HTTPError, URLError, ValueError) as exc:
            failure = exc
            temporary.unlink(missing_ok=True)
            if attempt + 1 < retries:
                time.sleep(min(2**attempt, 4))
    raise RuntimeError(f"Unable to acquire verified line {name}: {failure}")


def fetch(tree, destination, opener=urlopen):
    selected = manifest(tree)
    destination.mkdir(parents=True, exist_ok=True)
    acquired = []
    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        futures = {
            executor.submit(download, name, row, destination, opener): name
            for name, row in selected.items()
        }
        for future in as_completed(futures):
            acquired.append(future.result())
    return {
        "files": len(acquired),
        "bytes": sum(len(raw) for _, raw in acquired),
        "git_blob_manifest_sha256": hashlib.sha256(
            json.dumps(selected, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tree",
        type=Path,
        default=Path(".local-data/ajmc-source/gt-tree.json"),
    )
    parser.add_argument(
        "--destination",
        type=Path,
        default=Path(".local-data/ajmc-source/lines"),
    )
    args = parser.parse_args()
    try:
        tree = json.loads(args.tree.read_bytes())
        result = fetch(tree, args.destination)
        print(json.dumps(result, sort_keys=True))
    except (OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
        parser.exit(2, f"AjMC line acquisition failed: {exc}\n")


if __name__ == "__main__":
    main()
