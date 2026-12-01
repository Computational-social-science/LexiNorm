"""Run or independently score a frozen four-arm comparison on the ACL test split."""

import argparse
import hashlib
import json
from pathlib import Path

from lexinorm_acl_assessment import inputs as development_rows

FILES = {
    "corrupt.txt": (84871, "1b8538187f5a45522f9e339d674c55c23a0ecabb"),
    "correct.txt": (84008, "eff16818b1037b728d4c08adf6a94c041ecd8491"),
    "source_files.txt": (23000, "7067b3b396f94bab2594c47089a3447524ec6721"),
    "spelling.txt": (83744, "1d17312dce66a2302497c341000f3e75e75f8f51"),
}


def test_inputs(directory):
    columns = {}
    digests = {}
    for name, (size, blob_id) in FILES.items():
        raw = (directory / name).read_bytes()
        blob = b"blob " + str(len(raw)).encode() + b"\0" + raw
        if len(raw) != size or hashlib.sha1(blob).hexdigest() != blob_id:
            raise ValueError(f"Unexpected ACL test blob for {name}")
        lines = raw.decode("utf-8").split("\n")
        if len(lines) != 501 or lines[-1] or b"\r" in raw or not all(lines[:-1]):
            raise ValueError(f"Unexpected ACL test line boundaries in {name}")
        columns[name] = lines[:-1]
        digests[name] = hashlib.sha256(raw).hexdigest()
    rows = list(
        zip(
            columns["corrupt.txt"],
            columns["correct.txt"],
            columns["source_files.txt"],
            strict=True,
        )
    )
    if any(a.replace(" ", "") != b.replace(" ", "") for a, b, _ in rows):
        raise ValueError("Test references differ outside ASCII spaces")
    return rows, digests


def normalize(text):
    return " ".join(text.split()).casefold()


def partitions(rows, development):
    known_sources = {group for _, _, group in development}
    known_text = {normalize(text) for a, b, _ in development for text in (a, b)}
    disjoint = [
        i for i, (_, _, source) in enumerate(rows) if source not in known_sources
    ]
    distinct = [
        i for i in disjoint if all(normalize(t) not in known_text for t in rows[i][:2])
    ]
    return {
        "all": list(range(len(rows))),
        "source_disjoint": disjoint,
        "source_and_text_disjoint": distinct,
    }


def paired_outcome(rows):
    def compare(left, right):
        gains = losses = 0
        for row in rows:
            sides = row["corrupt"]
            reference = row["clean"]["input"]
            a = sides[left] == reference
            b = sides[right] == reference
            gains += a and not b
            losses += b and not a
        return {
            "gains": gains,
            "losses": losses,
            "net": gains - losses,
            "direction": (
                "indeterminate"
                if not rows
                else ("supported" if gains > losses else "refuted")
            ),
        }

    return {
        f"boundary_vs_{other}": compare("boundary", other)
        for other in ("combined", "noop")
    }


def exclusive_json(path, obj):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(obj, stream, ensure_ascii=False, sort_keys=True, indent=2)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    run = sub.add_parser("run")
    score = sub.add_parser("verify")
    for command in (run, score):
        command.add_argument("--test-dir", type=Path, required=True)
        command.add_argument("--trace", type=Path, required=True)
    run.add_argument("--data-dir", type=Path, required=True)
    score.add_argument("--development-dir", type=Path, required=True)
    score.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows, digests = test_inputs(args.test_dir)
    if args.mode == "run":
        from lexinorm_spacing_factorial import build_trace

        if args.trace.exists():
            raise FileExistsError("Private test trace already exists")
        exclusive_json(args.trace, build_trace(rows, args.data_dir))
        return
    from verify_spacing_factorial import EXECUTION_FIELDS, calculate, load_json

    raw = args.trace.read_bytes()
    trace = load_json(raw)
    if any(trace.get(key) != value for key, value in EXECUTION_FIELDS.items()):
        raise ValueError("Sealed trace is missing the frozen execution provenance")
    scores = {"all": calculate(rows, trace)}
    groups = partitions(rows, development_rows(args.development_dir))
    report = {}
    for label, indices in groups.items():
        selected = [rows[i] for i in indices]
        sides = [dict(trace["rows"][i], index=j) for j, i in enumerate(indices)]
        if label != "all":
            scores[label] = (
                calculate(selected, dict(trace, rows=sides)) if indices else None
            )
        direction = paired_outcome(sides)
        if indices:
            counts = scores[label]["pairs"]["corrupt"]
            for other, key in (
                ("combined", "boundary_vs_combined"),
                ("noop", "noop_vs_boundary"),
            ):
                pair = counts[key]
                gain, loss = (
                    ("gained", "lost") if other == "combined" else ("lost", "gained")
                )
                observed = direction[f"boundary_vs_{other}"]
                if (observed["gains"], observed["losses"]) != (pair[gain], pair[loss]):
                    raise ValueError(
                        "Independent paired count disagrees with the trace"
                    )
        report[label] = {
            "rows": len(selected),
            "source_files": len({r[2] for r in selected}),
            "directional_comparisons": direction,
            "scores": scores[label],
        }
    exclusive_json(
        args.output,
        {
            "version": "lexinorm-acl-test-factorial-v1",
            **EXECUTION_FIELDS,
            "files_sha256": digests,
            "trace_sha256": hashlib.sha256(raw).hexdigest(),
            "partitions": report,
        },
    )


if __name__ == "__main__":
    main()
