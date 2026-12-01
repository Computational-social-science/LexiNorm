"""Acquire only the reserved ICDAR English evaluation members using ZIP ranges."""

import argparse
import hashlib
import json
import os
import stat
import struct
import tempfile
import zlib
from dataclasses import dataclass
from pathlib import Path
from urllib.request import Request, urlopen

RESERVATION = Path(__file__).with_name("lexinorm-icdar-english-reservation.json")
RESERVATION_SHA = "54d97e414dea2ff596531e81395a6176139d418a4b7a8aeea533e9f34342d884"
ARCHIVE_URL = "https://zenodo.org/records/3515403/files/ICDAR2019-POCR-ground-truth.zip"
CENTRAL = struct.Struct("<4s6H3I5H2I")
LOCAL = struct.Struct("<4s5H3I2H")
DESCRIPTOR = struct.Struct("<3I")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class Member:
    path: str
    offset: int
    flags: int
    method: int
    crc: int
    packed: int
    size: int
    attributes: int

    def matches(self, data):
        return len(data) == self.size and zlib.crc32(data) == self.crc


def central_members(data, archive):
    require(
        len(data) == archive["central_directory_bytes"]
        and sha(data) == archive["central_directory_sha256"],
        "Central directory differs from the reservation",
    )
    offset = 0
    entries = []
    while offset < len(data):
        fields = CENTRAL.unpack_from(data, offset)
        sig, _, _, flags, method, _, _, crc, packed, size = fields[:10]
        name_size, extra_size, comment_size, disk, _, attrs, position = fields[10:]
        name_start = offset + CENTRAL.size
        offset = name_start + name_size + extra_size + comment_size
        require(
            sig == b"PK\x01\x02"
            and disk == 0
            and name_size > 0
            and offset <= len(data)
            and position < archive["central_directory_offset"],
            "Invalid central directory entry",
        )
        encoded_name = data[name_start : name_start + name_size]
        name = encoded_name.decode("utf-8" if flags & 0x800 else "cp437")
        entries.append(Member(name, position, flags, method, crc, packed, size, attrs))
    entries.sort(key=lambda member: member.offset)
    require(
        len(entries) == archive["archive_directory_entries"]
        and len({member.offset for member in entries}) == len(entries),
        "Central directory entry count or offsets differ",
    )
    return entries


def reserved_listing(entries, reservation):
    prefix = reservation["prefix"]
    group = prefix + reservation["group"] + "/"
    selected = sorted(
        (
            member
            for member in entries
            if member.path.startswith(prefix) and member.path.endswith(".txt")
        ),
        key=lambda member: member.path,
    )
    require(
        len(selected) == reservation["count"]
        and sum(member.size for member in selected)
        == reservation["total_uncompressed_bytes"]
        and len({member.path.casefold() for member in selected}) == len(selected),
        "Reserved member count, bytes, or unique paths differ",
    )
    for member in selected:
        filename = member.path[len(group) :]
        require(
            member.path.startswith(group)
            and filename.endswith(".txt")
            and not any(character in filename for character in '/\\\x00:*?"<>|')
            and member.method in (0, 8)
            and member.flags & ~0x80E == 0
            and stat.S_IFMT(member.attributes >> 16) in (0, stat.S_IFREG)
            and not member.attributes & 0x10,
            "Unexpected path, type, flags, or compression in the reserved group",
        )
    listing = [
        {"bytes": member.size, "crc32": f"{member.crc:08x}", "path": member.path}
        for member in selected
    ]
    raw = (
        json.dumps(listing, ensure_ascii=False, separators=(",", ":")) + "\n"
    ).encode()
    require(
        sha(raw) == reservation["listing_sha256"], "Reserved listing digest differs"
    )
    return selected, raw


def plan_ranges(entries, selected, central_offset):
    """Use exact runs in physical ZIP order, ending before the next entry."""
    pending = set(selected)
    group = []
    for index, member in enumerate(entries):
        if member in pending:
            end = (
                entries[index + 1].offset
                if index + 1 < len(entries)
                else central_offset
            )
            group.append((member, end))
        elif group:
            yield group
            group = []
    if group:
        yield group


def get_range(start, end, size, opener=urlopen):
    # Distinct range URLs avoid proxy caches that key responses only by URL.
    address = f"{ARCHIVE_URL}?download=1&lexinorm_range={start}-{end - 1}"
    request = Request(
        address,
        headers={
            "Range": f"bytes={start}-{end - 1}",
            "Accept-Encoding": "identity",
            "Cache-Control": "no-cache",
            "User-Agent": "LexiNorm-ICDAR-reservation/1.0",
        },
    )
    with opener(request, timeout=45) as response:
        require(
            response.status == 206
            and response.headers.get("Content-Range")
            == f"bytes {start}-{end - 1}/{size}"
            and response.headers.get("Content-Encoding", "identity").lower()
            == "identity",
            "Server did not return the exact unencoded archive range",
        )
        raw = response.read(end - start + 1)
    require(len(raw) == end - start, "Archive range body length differs")
    return raw


def decode_member(raw, member):
    sig, _, flags, method, _, _, crc, packed, size, name_size, extra_size = (
        LOCAL.unpack_from(raw)
    )
    require(
        sig == b"PK\x03\x04" and (flags, method) == (member.flags, member.method),
        "Local ZIP header disagrees with reserved member",
    )
    name_start = LOCAL.size
    data_start = name_start + name_size + extra_size
    data_end = data_start + member.packed
    name = raw[name_start : name_start + name_size].decode(
        "utf-8" if flags & 0x800 else "cp437"
    )
    require(
        name == member.path and data_end <= len(raw),
        "Local ZIP path or compressed extent differs",
    )
    expected = (member.crc, member.packed, member.size)
    if flags & 8:
        require(
            all(
                value in (0, pinned)
                for value, pinned in zip((crc, packed, size), expected, strict=True)
            ),
            "Local ZIP header has conflicting CRC or size",
        )
        starts = [data_end]
        if raw[data_end : data_end + 4] == b"PK\x07\x08":
            starts.append(data_end + 4)
        require(
            any(
                start + DESCRIPTOR.size <= len(raw)
                and DESCRIPTOR.unpack_from(raw, start) == expected
                for start in starts
            ),
            "ZIP data descriptor disagrees with the reservation",
        )
    else:
        require((crc, packed, size) == expected, "Local ZIP CRC or size differs")
    compressed = raw[data_start:data_end]
    if method == 8:
        decoder = zlib.decompressobj(-zlib.MAX_WBITS)
        payload = decoder.decompress(compressed, member.size + 1)
        require(
            decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
            "Deflate stream length differs",
        )
    else:
        payload = compressed
    require(member.matches(payload), "Decoded member CRC32 or size differs")
    return payload


def existing(path, matches):
    require(not path.is_symlink(), "An output path is a symbolic link")
    if not path.exists():
        return False
    require(path.is_file() and matches(path.read_bytes()), "An existing output differs")
    return True


def install(path, payload, matches):
    """Publish a complete file atomically without replacing unrelated data."""
    if existing(path, matches):
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as target:
            temporary = Path(target.name)
            target.write(payload)
        try:
            if os.name == "nt":
                temporary.rename(path)
            else:
                os.link(temporary, path)
        except FileExistsError:
            require(existing(path, matches), "An output changed during installation")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def acquire(entries, selected, archive, root, opener=urlopen):
    root = root.resolve()
    paths = {member: root / member.path for member in selected}
    require(
        all(path.parent.resolve() == path.parent for path in paths.values()),
        "An output subdirectory resolves through a symbolic link",
    )
    missing = [
        member for member in selected if not existing(paths[member], member.matches)
    ]
    fetched = 0
    for group in plan_ranges(entries, missing, archive["central_directory_offset"]):
        start, end = group[0][0].offset, group[-1][1]
        raw = get_range(start, end, archive["bytes"], opener)
        payloads = [
            (member, decode_member(raw[member.offset - start : limit - start], member))
            for member, limit in group
        ]
        for member, payload in payloads:
            install(paths[member], payload, member.matches)
        fetched += len(raw)
    return {
        "members": len(selected),
        "members_already_present": len(selected) - len(missing),
        "archive_bytes_fetched": fetched,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--central-directory", required=True, type=Path)
    parser.add_argument("--listing", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output-root", type=Path)
    mode.add_argument("--metadata-only", action="store_true")
    args = parser.parse_args()
    try:
        raw = RESERVATION.read_bytes().replace(b"\r\n", b"\n")
        require(sha(raw) == RESERVATION_SHA, "Reservation manifest digest differs")
        reservation = json.loads(raw)
        archive = reservation["archive"]
        entries = central_members(args.central_directory.read_bytes(), archive)
        selected, listing = reserved_listing(entries, reservation["reserved_members"])

        def matches(data):
            return data == listing

        existing(args.listing, matches)
        summary = {"members": len(selected), "archive_bytes_fetched": 0}
        if args.output_root is not None:
            require(
                args.listing.resolve()
                not in {
                    args.output_root.resolve() / member.path for member in selected
                },
                "Listing output collides with an archive member",
            )
            summary = acquire(entries, selected, archive, args.output_root)
        install(args.listing, listing, matches)
        print(json.dumps({**summary, "listing_sha256": sha(listing)}, sort_keys=True))
    except (OSError, ValueError, struct.error, zlib.error) as error:
        parser.exit(2, f"ICDAR English acquisition failed: {error}\n")


if __name__ == "__main__":
    main()
