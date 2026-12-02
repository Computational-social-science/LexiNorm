"""Replay the registered blind crop diagnostic without changing primary results."""

import argparse
import hashlib
import json
import re
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

if __package__:
    from . import hipe_cross_title_surface as surface
else:
    import hipe_cross_title_surface as surface

ITEM = re.compile(r"sn[0-9]{8}-[0-9]{4}-[0-9]{2}-[0-9]{2}-a-i[0-9]+")
OPAQUE = re.compile(r"[a-f0-9]{10}")
PNG = b"\x89PNG\r\n\x1a\n"
CONTROLS = {"readable": ("read", "North Lane"), "blank": ("blank", None)}


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def keyed(rows, key):
    by_key = {}
    for row in rows:
        identity = key(row)
        if identity in by_key:
            raise ValueError(f"Duplicate occurrence or crop {identity}")
        by_key[identity] = row
    return by_key


def crop_inputs(manifest, reader, pack_raw):
    if reader["reader"] != "C":
        raise ValueError("Expected the third, crop-only reader")
    crops = keyed(manifest, lambda row: row["crop"])
    readings = keyed(reader["rows"], lambda row: row["crop"])
    if readings.keys() != crops.keys() or any(
        not OPAQUE.fullmatch(crop) for crop in crops
    ):
        raise ValueError("Complete, uniquely identified crop readings are required")
    wanted = {crop + ".png" for crop in crops}
    with ZipFile(BytesIO(pack_raw)) as pack:
        names = pack.namelist()
        if set(names) != wanted or len(names) != len(wanted):
            raise ValueError("Archive and frame have different PNG inventories")
        for crop, entry in crops.items():
            raw = pack.read(crop + ".png")
            reading = readings[crop]
            status, text = reading["status"], reading.get("reading")
            if (
                not raw.startswith(PNG)
                or sha256(raw) != entry["sha256"]
                or reading["sha256"] != entry["sha256"]
            ):
                raise ValueError(f"PNG or reader fingerprint differs for {crop}")
            if status == "read":
                if (
                    not isinstance(text, str)
                    or text.strip() != text
                    or not any(char.isalnum() for char in text)
                ):
                    raise ValueError(f"Invalid visible reading for {crop}")
            elif status not in ("unclear", "blank") or text is not None:
                raise ValueError(f"Invalid abstention for {crop}")
    return crops, readings


def verified_primary(directory, predictions):
    frame_raw = (directory / "frame.json").read_bytes()
    frame = json.loads(frame_raw)
    if (
        predictions["version"] != 1
        or predictions["bindings"]["frame_sha256_lf"] != surface.digest(frame_raw)
        or predictions["bindings"]["hipe_git_blob"] != frame["hipe_git_blob"]
        or frame["hipe_git_blob"] != surface.issue.HIPE_BLOB
        or [title["title"] for title in predictions["by_title"]]
        != frame["selected_title_ids"]
    ):
        raise ValueError("Primary result differs from the reserved frame")
    selections = {record["title"]: record["selected"] for record in frame["titles"]}
    files, articles = {}, []
    for title in predictions["by_title"]:
        item = title["item"]
        selected = selections[title["title"]]
        if (
            not ITEM.fullmatch(item)
            or item != selected["item"]
            or title["total_coarse_person"] != selected["coarse_people"]
            or title["cap_omitted"] != selected["cap_omitted"]
            or title["source"] != "LINKED"
        ):
            raise ValueError("Primary article differs from the reserved item")
        records = {}
        for kind, hash_key in (
            ("link", "link_sha256_lf"),
            ("reader-A", "reader_A_sha256_lf"),
            ("reader-B", "reader_B_sha256_lf"),
        ):
            name = f"{item}-{kind}.json"
            raw = (directory / name).read_bytes()
            if surface.digest(raw) != title[hash_key]:
                raise ValueError(f"Primary bindings differ for {name}")
            records[kind] = json.loads(raw)
            files[name] = sha256(raw)
        link = records["link"]
        stage = next(stage for stage in link["pages"] if stage["page"] == title["page"])
        if (
            link["item"] != item
            or link["status"] != "LINKED"
            or link["candidate_page"] != title["page"]
            or stage["ocr_sha256"] != title["page_ocr_sha256"]
        ):
            raise ValueError("Primary page bindings differ")
        a, b = [
            surface.read_packet(
                records[f"reader-{label}"],
                item,
                title["page"],
                title["page_image_sha256"],
                [stage["width"], stage["height"]],
                {entry["mention"] for entry in selected["mentions"]},
            )
            for label in ("A", "B")
        ]
        if set(a) != {entry["mention"] for entry in selected["mentions"]}:
            raise ValueError("Crop registration requires all original A occurrences")
        for row, occurrence in zip(title["rows"], selected["mentions"], strict=True):
            if row["document"] != selected["document"] or any(
                row[key] != occurrence[key] for key in ("mention", "start", "end")
            ):
                raise ValueError("Primary mentions differ from the registered range")
            agree = surface.agree(a[row["mention"]], b.get(row["mention"]))
            expected = None if row["partial"] else agree["reading"]
            if (
                row["reading"] != expected
                or any(
                    cell["outcome"]
                    != surface.outcome(cell["result"], row["observed"], expected)
                    for cell in row["arms"].values()
                )
                or any(
                    row["arms"][arm]["result"] != row["observed"]
                    for arm in ("copy", "protected")
                )
            ):
                raise ValueError("Primary surface outcomes differ from sealed inputs")
        if title["counts"] != surface.summarize(title["rows"]):
            raise ValueError("Primary title counts differ from its rows")
        articles.append((title, a))
    files["frame.json"] = sha256(frame_raw)
    counts = surface.summarize([row for title, _ in articles for row in title["rows"]])
    if counts != predictions["counts"] or surface.gates(counts) != predictions["gates"]:
        raise ValueError("Primary aggregate counts or gates differ from their rows")
    return articles, files


def comparison(rows):
    counts = surface.summarize(rows)
    checker = counts["checker"]
    changed = sum(
        row["reading"] is None and row["observed"] != row["arms"]["checker"]["result"]
        for row in rows
    )
    observed = checker["paired_exact_delta"]
    return {
        "counts": counts,
        "gates": surface.gates(counts),
        "unscored_changed_by_checker": changed,
        "paired_exact_delta_output_aware_bounds": [
            observed - changed,
            observed + changed,
        ],
    }


def secondary_row(primary, original, entry, reading, controls_pass):
    status = "unresolved"
    print_text = None
    if not controls_pass:
        status = "failed_controls"
    elif primary["partial"] or original["status"] == "partial":
        status = "partial"
    elif original["status"] == "read" and reading["status"] == "read":
        if original["reading"] == reading["reading"]:
            status, print_text = "agreed", reading["reading"]
        else:
            status = "reader_disagreement"
    observed = primary["observed"]
    return {
        "mention": primary["mention"],
        "crop": entry["crop"],
        "crop_sha256": entry["sha256"],
        "primary_reading": primary["reading"],
        "reader_A": original.get("reading"),
        "reader_C": reading.get("reading"),
        "reader_C_status": reading["status"],
        "status": status,
        "agreement": (
            "both"
            if primary["reading"] is not None and print_text is not None
            else (
                "A/B only"
                if primary["reading"] is not None
                else "A/C only" if print_text is not None else "neither"
            )
        ),
        "reading": print_text,
        "observed": observed,
        "arms": {
            arm: {
                "result": cell["result"],
                "outcome": surface.outcome(cell["result"], observed, print_text),
            }
            for arm, cell in primary["arms"].items()
        },
    }


def run(directory, primary_raw, reader_raw, pack_raw):
    manifest_raw = (directory / "crop-frame.json").read_bytes()
    crops, readings = crop_inputs(
        json.loads(manifest_raw), json.loads(reader_raw), pack_raw
    )
    by_mention = keyed(crops.values(), lambda row: (row["source"], row["mention"]))
    primary = json.loads(primary_raw)
    articles, hashes = verified_primary(directory, primary)
    expected = {("control", name) for name in CONTROLS}
    expected.update(
        (title["item"], str(mention)) for title, a in articles for mention in a
    )
    if by_mention.keys() != expected:
        raise ValueError("Crops differ from the registered controls and occurrences")
    controls = {}
    for name, expected_reading in CONTROLS.items():
        crop = by_mention["control", name]["crop"]
        observed = readings[crop]
        actual = observed["status"], observed.get("reading")
        controls[name] = {
            "crop": crop,
            "actual": list(actual),
            "pass": actual == expected_reading,
        }
    controls_pass = all(row["pass"] for row in controls.values())
    by_title = []
    for title, a in articles:
        item = title["item"]
        rows = []
        for primary_row in title["rows"]:
            mention = primary_row["mention"]
            entry = by_mention[item, str(mention)]
            rows.append(
                secondary_row(
                    primary_row,
                    a[mention],
                    entry,
                    readings[entry["crop"]],
                    controls_pass,
                )
            )
        by_title.append(
            {
                "title": title["title"],
                "item": item,
                "rows": rows,
                "primary_A_B": comparison(title["rows"]),
                "secondary_A_C": comparison(rows),
            }
        )
    return {
        "version": 1,
        "scope": "blind transcription at the rectangle supplied by reader A",
        "bindings": {
            "primary_sha256_lf": surface.digest(primary_raw),
            "crop_frame_sha256_lf": surface.digest(manifest_raw),
            "reader_C_sha256_lf": surface.digest(reader_raw),
            "crop_archive_sha256": sha256(pack_raw),
            "primary_inputs_sha256": hashes,
        },
        "controls": controls,
        "diagnostic_gate": "PASS" if controls_pass else "FAIL",
        "primary_A_B": comparison(
            [row for title, _ in articles for row in title["rows"]]
        ),
        "secondary_A_C": comparison(
            [row for title in by_title for row in title["rows"]]
        ),
        "by_title": by_title,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("directory", "predictions", "reader", "pack", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or not args.output.parent.is_dir():
        parser.error("Use a fresh output path in an existing directory")
    try:
        result = run(
            args.directory,
            args.predictions.read_bytes(),
            args.reader.read_bytes(),
            args.pack.read_bytes(),
        )
        with args.output.open("xb") as stream:
            stream.write(
                (
                    json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)
                    + "\n"
                ).encode("utf-8")
            )
    except (
        BadZipFile,
        KeyError,
        OSError,
        StopIteration,
        TypeError,
        ValueError,
    ) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
