import hashlib
import importlib
import io
import json
import re
import zipfile
import zlib
from pathlib import Path

import pytest

GROUP = "evaluation_4M_without_Finnish/EN/EN1/"
CONTENTS = {
    "training/unrelated.txt": b"outside range",
    GROUP + "b.txt": b"OCR text\n",
    GROUP + "a.txt": b"ground truth\n",
    "training/separator.txt": b"must skip this",
    GROUP + "c.txt": b"another reserved file\n",
    "training/end.txt": b"outside range",
}


class NonSeekable(io.BytesIO):
    def seek(self, *args):
        raise OSError("Stream has no seek")


@pytest.fixture
def planted(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    fetch = importlib.import_module("fetch_icdar_english")
    buffer = NonSeekable()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in CONTENTS.items():
            method = (
                zipfile.ZIP_STORED if name.endswith("/a.txt") else zipfile.ZIP_DEFLATED
            )
            archive.writestr(name, data, compress_type=method)
    raw = buffer.getvalue()
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        offsets = {info.filename: info.header_offset for info in archive.infolist()}
        central_offset = archive.start_dir
    central = raw[central_offset:-22]
    archive = {
        "bytes": len(raw),
        "central_directory_bytes": len(central),
        "central_directory_sha256": hashlib.sha256(central).hexdigest(),
        "central_directory_offset": central_offset,
        "archive_directory_entries": len(CONTENTS),
    }
    listing = [
        {"bytes": len(data), "crc32": f"{zlib.crc32(data):08x}", "path": name}
        for name, data in sorted(CONTENTS.items())
        if name.startswith(GROUP)
    ]
    canonical = (json.dumps(listing, separators=(",", ":")) + "\n").encode()
    reservation = {
        "prefix": "evaluation_4M_without_Finnish/EN/",
        "group": "EN1",
        "count": len(listing),
        "total_uncompressed_bytes": sum(item["bytes"] for item in listing),
        "listing_sha256": hashlib.sha256(canonical).hexdigest(),
    }
    entries = fetch.central_members(central, archive)
    selected, serialized = fetch.reserved_listing(entries, reservation)
    assert serialized == canonical
    return fetch, raw, central, offsets, entries, selected, archive, reservation


def range_server(raw, requests, response_status=206, range_override=None, mutate=None):
    def open_request(request, timeout):
        del timeout
        start, end = map(
            int,
            re.fullmatch(r"bytes=(\d+)-(\d+)", request.get_header("Range")).groups(),
        )
        requests.append((start, end))
        assert request.get_header("Accept-encoding") == "identity"
        assert f"lexinorm_range={start}-{end}" in request.full_url
        payload = raw[start : end + 1]
        if mutate:
            payload = mutate(payload)
        response = io.BytesIO(payload)
        response.status = response_status
        response.headers = {
            "Content-Range": range_override or f"bytes {start}-{end}/{len(raw)}"
        }
        return response

    return open_request


def test_ranges_and_idempotence(tmp_path, planted):
    fetch, raw, _, offsets, entries, selected, archive, _ = planted
    requests = []
    server = range_server(raw, requests)
    result = fetch.acquire(entries, selected, archive, tmp_path, server)
    assert requests == [
        (offsets[GROUP + "b.txt"], offsets["training/separator.txt"] - 1),
        (offsets[GROUP + "c.txt"], offsets["training/end.txt"] - 1),
    ]
    assert result["members"] == 3
    assert result["archive_bytes_fetched"] == sum(
        end - start + 1 for start, end in requests
    )
    assert {
        file.relative_to(tmp_path).as_posix(): file.read_bytes()
        for file in tmp_path.rglob("*.txt")
    } == {name: data for name, data in CONTENTS.items() if name.startswith(GROUP)}
    assert fetch.acquire(entries, selected, archive, tmp_path, server) == {
        "members": 3,
        "members_already_present": 3,
        "archive_bytes_fetched": 0,
    }
    assert len(requests) == 2
    (tmp_path / (GROUP + "b.txt")).unlink()
    fetch.acquire(entries, selected, archive, tmp_path, server)
    assert requests[-1] == (offsets[GROUP + "b.txt"], offsets[GROUP + "a.txt"] - 1)


def test_bad_range_or_crc_never_installs_group(tmp_path, planted):
    fetch, raw, _, _, entries, selected, archive, _ = planted
    wrong_responses = [
        ({"response_status": 200}, "exact unencoded archive range"),
        ({"range_override": "bytes 0-100/19"}, "exact unencoded archive range"),
        ({"mutate": lambda body: body[:-1]}, "body length"),
        (
            {"mutate": lambda body: body.replace(b"ground truth", b"altered text")},
            "Decoded member CRC32",
        ),
    ]
    for options, error in wrong_responses:
        requests = []
        server = range_server(raw, requests, **options)
        with pytest.raises(ValueError, match=error):
            fetch.acquire(entries, selected, archive, tmp_path, server)
        assert len(requests) == 1
        assert not list(tmp_path.rglob("*.txt"))


def test_metadata_pins_and_existing_file(tmp_path, planted):
    fetch, raw, central, _, entries, selected, archive, reservation = planted
    with pytest.raises(ValueError, match="Central directory differs"):
        fetch.central_members(central[:-1] + b"X", archive)
    with pytest.raises(ValueError, match="listing digest"):
        fetch.reserved_listing(entries, {**reservation, "listing_sha256": "0" * 64})
    existing = tmp_path / (GROUP + "b.txt")
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"unrelated existing content")
    requests = []
    with pytest.raises(ValueError, match="An existing output differs"):
        fetch.acquire(entries, selected, archive, tmp_path, range_server(raw, requests))
    assert not requests
    assert existing.read_bytes() == b"unrelated existing content"
