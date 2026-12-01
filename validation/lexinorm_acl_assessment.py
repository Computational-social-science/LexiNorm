"""Screen and run the separately reserved ACL development partition; all text outputs stay private."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import lexinorm_context_development as historical
from verify_rfc_comparison import normalized

HERE = Path(__file__).resolve().parent
RESERVATION = HERE / "lexinorm-acl-development-reservation.json"
RESERVATION_SHA = "86c582014b2d0b46cb8d635c9fc4da36606e176000b6c7cc35f788dea4cb4f14"
ARMS = ("unique", "candidate", "term")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def inputs(directory):
    manifest = RESERVATION.read_bytes().replace(b"\r\n", b"\n")
    if sha(manifest) != RESERVATION_SHA:
        raise ValueError("ACL reservation changed")
    files = {}
    for name, meta in json.loads(manifest)["files"].items():
        raw = (directory / name).read_bytes()
        if sha(raw) != meta["sha256"] or len(raw) != meta["bytes"]:
            raise ValueError(f"ACL input changed: {name}")
        files[name] = raw.decode("utf-8").splitlines()
    if {len(rows) for rows in files.values()} != {500}:
        raise ValueError("Incomplete ACL reference")
    rows = list(
        zip(
            files["corrupt.txt"],
            files["correct.txt"],
            files["source_files.txt"],
            strict=True,
        )
    )
    if len(set(files["source_files.txt"])) != 478 or any(
        typo.replace(" ", "") != clean.replace(" ", "") for typo, clean, _ in rows
    ):
        raise ValueError("Changed source groups or spacing reference")
    return rows


def screen(rows, documents, history):
    needles = {
        (i, side): " " + normalized(text) + " "
        for i, (corrupt, clean, _) in enumerate(rows)
        for side, text in (("corrupt", corrupt), ("clean", clean))
    }
    if any(key == "  " for key in needles.values()):
        raise ValueError("Empty overlap needle")
    matched = set()
    hit_docs = 0
    for row in documents:
        body = " " + normalized(row["text"]) + " "
        hits = {key for key, text in needles.items() if text in body}
        matched.update(hits)
        hit_docs += bool(hits)
    old = {
        " " + normalized(pair[side]) + " "
        for pair in history
        for side in ("typo", "clean")
    }
    older = {
        key
        for key, text in needles.items()
        if any(text in target or target in text for target in old)
    }

    def totals(hits):
        return {
            "sides": len(hits),
            "rows": len({i for i, _ in hits}),
            "source_files": len({rows[i][2] for i, _ in hits}),
        }

    return {
        "row_sides": len(needles),
        "software": totals(matched),
        "matched_software_documents": hit_docs,
        "exposed_github_either_direction": totals(older),
    }


def check_flags(typo_out, clean_out, target):
    return {
        "typo_exact": typo_out == target,
        "clean_changed": clean_out != target,
        "typo_nonspace_changed": typo_out.replace(" ", "") != target.replace(" ", ""),
        "clean_nonspace_changed": clean_out.replace(" ", "") != target.replace(" ", ""),
    }


def spacing_distance(text, target):
    if text.replace(" ", "") != target.replace(" ", ""):
        return None
    counts = Counter()
    for sequence, sign in ((text, 1), (target, -1)):
        removed = 0
        for match in re.finditer(" +", sequence):
            length = match.end() - match.start()
            counts[match.start() - removed] += sign * length
            removed += length
    return sum(abs(n) for n in counts.values())


def score(rows, outputs):
    if len(rows) != len(outputs):
        raise ValueError("Incomplete ACL outputs")
    totals = {a: Counter() for a in ("unchanged", *ARMS)}
    paired = {a: Counter() for a in ("candidate", "term")}
    groups = {a: {"corrupt": set(), "clean": set()} for a in paired}
    fields = (
        "eligible_rows",
        "closer_rows",
        "further_rows",
        "tied_rows",
        "unique_space_errors",
        "arm_space_errors",
    )
    spacing = {
        a: {side: dict.fromkeys(fields, 0) for side in ("corrupt", "clean")}
        for a in paired
    }
    for i, ((corrupt, clean, group), row) in enumerate(zip(rows, outputs, strict=True)):
        if row["row"] != i or set(row["outputs"]) != set(ARMS):
            raise ValueError("Invalid ACL output index or arm")
        texts = {"unchanged": [corrupt, clean], **row["outputs"]}
        for arm, (x, y) in texts.items():
            totals[arm].update(check_flags(x, y, clean))
        base_x, base_y = texts["unique"]
        for arm, tally in paired.items():
            x, y = texts[arm]
            for side, a, b in (("corrupt", x, base_x), ("clean", y, base_y)):
                da, db = spacing_distance(a, clean), spacing_distance(b, clean)
                if da is not None and db is not None:
                    measure = spacing[arm][side]
                    measure["eligible_rows"] += 1
                    measure["closer_rows"] += da < db
                    measure["further_rows"] += da > db
                    measure["tied_rows"] += da == db
                    measure["unique_space_errors"] += db
                    measure["arm_space_errors"] += da
                if a != b:
                    groups[arm][side].add(group)
                tally.update(
                    {
                        side + "_outputs_differ": a != b,
                        side + "_exact_gained": a == clean and b != clean,
                        side + "_exact_lost": a != clean and b == clean,
                    }
                )
    return {
        "rows": len(rows),
        "source_files": len({r[2] for r in rows}),
        "totals": totals,
        "paired_vs_unique": {
            a: {
                **tally,
                "spacing": spacing[a],
                **{
                    side + "_source_files_differ": len(g)
                    for side, g in groups[a].items()
                },
            }
            for a, tally in paired.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    for name in ("screen", "run"):
        p = modes.add_parser(name)
        for key in ("acl-dir", "reference", "corpus", "freeze"):
            p.add_argument("--" + key, type=Path, required=True)
        if name == "run":
            for key in ("overlap", "data-dir", "context-index", "trace"):
                p.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    try:
        rows = inputs(args.acl_dir)
        previous, _ = historical._cases(args.reference)
        freeze_raw = args.freeze.read_bytes().replace(b"\r\n", b"\n")
        freeze = json.loads(freeze_raw)
        corpus = args.corpus.read_bytes()
        plan = (
            (HERE / "LEXINORM-SOFTWARE-CONTEXT-PROTOCOL.md")
            .read_bytes()
            .replace(b"\r\n", b"\n")
        )
        if (
            freeze["corpus_sha256"] != sha(corpus)
            or freeze["plan_sha256"] != sha(plan)
            or (freeze["schema"] != "lexinorm-software-context-freeze-v1")
        ):
            raise ValueError(
                "ACL assessment requires the frozen software corpus and protocol"
            )
        overlap = screen(rows, map(json.loads, corpus.splitlines()), previous)
        result = {
            "overlap": overlap,
            "freeze_sha256_lf": sha(freeze_raw),
            "reservation_sha256_lf": RESERVATION_SHA,
        }
        if args.mode == "run":
            from lexinorm_software_context import checker_arms, validate_environment

            if json.loads(args.overlap.read_bytes()) != result or args.trace.exists():
                raise ValueError(
                    "Overlap screen is inconsistent or trace path already exists"
                )
            validate_environment(args.data_dir)
            if (
                historical._file_hash(args.context_index)
                != freeze["context_index_sha256"]
            ):
                raise ValueError("Unexpected ACL replay index or dictionaries")
            engines, context, _ = checker_arms(
                args.data_dir, args.corpus, args.context_index
            )
            if (
                set(engines) != set(ARMS)
                or context.provenance.input_documents != freeze["input_documents"]
                or context.provenance.unique_documents != freeze["unique_documents"]
            ):
                raise ValueError("Incomplete software comparison arms")
            outputs = [
                {
                    "row": i,
                    "input_sha256": sha(
                        json.dumps(
                            [corrupt, clean, group],
                            separators=(",", ":"),
                            ensure_ascii=False,
                        ).encode("utf-8")
                    ),
                    "outputs": {
                        arm: [
                            engines[arm].correct_text(corrupt),
                            engines[arm].correct_text(clean),
                        ]
                        for arm in ARMS
                    },
                }
                for i, (corrupt, clean, group) in enumerate(rows)
            ]
            raw = (
                json.dumps(outputs, sort_keys=True, ensure_ascii=False) + "\n"
            ).encode("utf-8")
            with args.trace.open("xb") as stream:
                stream.write(raw)
            result.update(
                version="lexinorm-acl-software-assessment-v1",
                trace_sha256=sha(raw),
                scores=score(rows, outputs),
            )
        print(json.dumps(result, indent=2, sort_keys=True))
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.exit(2, f"Incomplete OCR assessment: {exc}\n")


if __name__ == "__main__":
    main()
