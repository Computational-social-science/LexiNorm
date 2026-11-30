"""Reserve and replay a bounded, paired Holbrook spelling migration check."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable, Optional

SOURCE_URL = "https://titan.dcs.bbk.ac.uk/~roger/holbrook-tagged.dat"
BASELINE = "82b1916"
VERSION = "holbrook-migration-v2"
LIMITS = {"ordinary": 80, "boundary": 40}
TAG = re.compile(r"<ERR targ=([^<>]+)>([^<>]+)</ERR>")
HEADING = re.compile(r"\s*(\d+)\.\s*")
WORD = r"[A-Za-z]+(?:['-][A-Za-z]+)*"
WORDS = re.compile(WORD)
EDIT = re.compile(WORD + r"(?: " + WORD + r")*")
CONTEXT = WORD + r"(?:[ \t]+" + WORD + r"){0,2}"
LEFT = re.compile(r"(?<![A-Za-z'-])(" + CONTEXT + r")[ \t]*$")
RIGHT = re.compile(r"^[ \t]*(" + CONTEXT + r")(?![A-Za-z'-])")
STOP = re.compile(r"[.!?;]+(?=\s|$)")
NAMES = ("improved_symspell_dict.txt", "improved_bigram_dict.txt", "whitelist.txt")
CHECKS = ("typo_exact", "clean_changed", "boundary_exact")
PROPER_NAMES = {
    "Audrey",
    "Bridgebrook",
    "Derek",
    "Enfield",
    "Jean",
    "Joan",
    "Johnny",
    "Joyce",
    "London",
    "Melton",
    "Smallerden",
    "Stephen",
    "Tonbury",
}
DEMO = (
    "Goverment",
    "offical",
    "The",
    "the",
    "thw",
    "United Stats",
    "High Scool",
    "in for",
    "Biden met with Trump",
    "Gaza situation",
    "using iPhone",
)


@dataclass(frozen=True)
class Case:
    id: str
    passage: int
    line: int
    column: int
    kind: str
    typo: str
    clean: str


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def text_digest(text: str) -> str:
    return digest(text.encode("utf-8"))


def _segments(line: str) -> list[tuple[int, int]]:
    tags = list(TAG.finditer(line))
    separators = [
        match
        for match in STOP.finditer(line)
        if not any(
            tag.start() < match.end() and match.start() < tag.end() for tag in tags
        )
    ]
    starts = [0, *(match.end() for match in separators)]
    ends = [*(match.end() for match in separators), len(line)]
    return list(zip(starts, ends))


def extract(raw: bytes) -> list[Case]:
    cases = []
    passage = 0
    for number, line in enumerate(raw.decode("ascii").splitlines(), 1):
        heading = HEADING.fullmatch(line)
        if heading is not None and int(heading[1]) == passage + 1:
            passage += 1
            continue
        if not passage or not TAG.search(line):
            continue

        for start, end in _segments(line):
            segment = line[start:end]
            tags = list(TAG.finditer(segment))
            if len(tags) != 1:
                continue
            tag = tags[0]
            target, source = (" ".join(field.split()) for field in tag.groups())
            if not EDIT.fullmatch(target) or not EDIT.fullmatch(source):
                continue
            before, after = segment[: tag.start()], segment[tag.end() :]
            if any(mark in before + after for mark in "<>"):
                continue
            left, right = LEFT.search(before), RIGHT.match(after)
            prefix = left[1].split() if left else []
            suffix = right[1].split() if right else []
            typo = " ".join([*prefix, source, *suffix])
            clean = " ".join([*prefix, target, *suffix])
            if typo == clean or min(len(WORDS.findall(s)) for s in (typo, clean)) < 3:
                continue
            source_words, target_words = len(source.split()), len(target.split())
            if source_words == target_words == 1:
                kind = "ordinary"
            elif source_words != target_words:
                kind = "boundary"
            else:
                continue
            column = start + tag.start() + 1
            cases.append(
                Case(
                    f"p{passage}-l{number}-c{column}",
                    passage,
                    number,
                    column,
                    kind,
                    typo,
                    clean,
                )
            )
    return cases


def build_manifest(raw: bytes) -> dict:
    candidates = extract(raw)
    keys = set()
    eligible = []
    for case in candidates:
        key = (case.typo, case.clean)
        if key not in keys:
            keys.add(key)
            eligible.append(case)
    ranked = sorted(eligible, key=lambda case: text_digest(f"{VERSION}:{case.id}"))
    selected = [
        case
        for kind, count in LIMITS.items()
        for case in [row for row in ranked if row.kind == kind][:count]
    ]
    return {
        "version": VERSION,
        "source_url": SOURCE_URL,
        "source_sha256": digest(raw),
        "eligible": dict(Counter(case.kind for case in eligible)),
        "selected": dict(Counter(case.kind for case in selected)),
        "passages": sorted({case.passage for case in selected}),
        "cases": [asdict(case) for case in selected],
    }


def _manifest_summary(manifest: dict, manifest_sha256: str) -> dict:
    return {k: v for k, v in manifest.items() if k != "cases"} | {
        "manifest_sha256": manifest_sha256,
    }


def reserve(source: Path, output: Path) -> dict:
    tracked_tree = Path(__file__).resolve().parents[1]
    if output.resolve().is_relative_to(tracked_tree):
        raise ValueError("keep the full-text manifest outside the project checkout")
    manifest = build_manifest(source.read_bytes())
    data = (json.dumps(manifest, ensure_ascii=True, indent=2) + "\n").encode("utf-8")
    with output.open("xb") as stream:
        stream.write(data)
    return _manifest_summary(manifest, digest(data))


class HistoricalChecker:
    def __init__(self, data: Path):
        from symspellpy import SymSpell, Verbosity

        self.top = Verbosity.TOP
        self.spell = SymSpell(max_dictionary_edit_distance=2, prefix_length=7)
        if not self.spell.load_dictionary(data / NAMES[0], 0, 1, separator="|"):
            raise ValueError(f"cannot load historical {NAMES[0]}")
        if not self.spell.load_bigram_dictionary(data / NAMES[1], 0, 1, separator="|"):
            raise ValueError(f"cannot load historical {NAMES[1]}")
        whitelist = set((data / NAMES[2]).read_text(encoding="utf-8").splitlines())
        for word in whitelist:
            if word.strip():
                self.spell.create_dictionary_entry(word.strip(), 100_000_000_000)

    def correct_text(self, text: str) -> str:
        compounds = self.spell.lookup_compound(
            text, max_edit_distance=2, transfer_casing=True
        )
        phrases = self.spell.lookup(text, self.top, max_edit_distance=2)
        best = compounds[0] if compounds else None
        if phrases and phrases[0].count > (best.count if best else 0):
            best = phrases[0]
        return best.term if best else text


def _baseline_git(root: Path, revision: str) -> str:
    return subprocess.check_output(
        [
            "git",
            "-c",
            f"safe.directory={root.as_posix()}",
            "-C",
            str(root),
            "rev-parse",
            revision,
        ],
        text=True,
    ).strip()


def verify_baseline(root: Path, data: Path) -> dict:
    root = root.resolve()
    commit = _baseline_git(root, BASELINE)
    with TemporaryDirectory(prefix="spelling-historical-smoke-") as isolated:
        repo = Path(isolated)
        folder = repo / "src" / "spelling_checker"
        folder.mkdir(parents=True)
        for filename in ("checker.py", "config.py"):
            blob = subprocess.check_output(
                [
                    "git",
                    "-c",
                    f"safe.directory={root.as_posix()}",
                    "-C",
                    str(root),
                    "show",
                    f"{commit}:src/spelling_checker/{filename}",
                ]
            )
            (folder / filename).write_bytes(blob)
        code = (
            "import logging; "
            "from src.spelling_checker.checker import check_spelling; "
            "logging.basicConfig(level=logging.INFO, format='%(message)s'); "
            "check_spelling()"
        )
        original = subprocess.run(
            [sys.executable, "-B", "-c", code],
            cwd=repo,
            env=os.environ
            | {"SPELLING_DATA_DIR": str(data.resolve()), "PYTHONPATH": str(repo)},
            check=True,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
    reported = [
        m[1]
        for m in re.finditer(
            r"^  \[(?:Compound|Lookup)\] (.*) \(dist=", original.stderr, re.M
        )
    ]
    adapter = HistoricalChecker(data)
    adapted = [adapter.correct_text(example) for example in DEMO]
    if reported != adapted:
        raise ValueError(
            f"historical adapter parity failed ({len(reported)} original rows)"
        )
    return {"commit": commit, "demo_cases": len(adapted), "status": "PASS"}


def score(
    cases: list[Case],
    old: Callable[[str], Optional[str]],
    new: Callable[[str], Optional[str]],
) -> dict:
    counts = {arm: dict.fromkeys(CHECKS, 0) for arm in ("old", "new")}
    name_counts = {arm: 0 for arm in counts}
    names_checked = 0
    missing = []
    records = []
    for case in cases:
        named_tokens = Counter(
            word for word in WORDS.findall(case.clean) if word in PROPER_NAMES
        )
        names_checked += named_tokens.total()
        record = {
            "id": case.id,
            "kind": case.kind,
            "input_sha256": text_digest(case.typo),
        }
        for arm, model in (("old", old), ("new", new)):
            typo, clean = model(case.typo), model(case.clean)
            if not isinstance(typo, str) or not isinstance(clean, str):
                missing.append({"id": case.id, "arm": arm})
                record[arm] = None
                continue
            exact, changed = typo == case.clean, clean != case.clean
            counts[arm]["typo_exact"] += exact
            counts[arm]["clean_changed"] += changed
            counts[arm]["boundary_exact"] += exact and case.kind == "boundary"
            name_counts[arm] += (named_tokens & Counter(WORDS.findall(clean))).total()
            record[arm] = {"typo_exact": exact, "clean_changed": changed}
        records.append(record)
    sample = Counter(case.kind for case in cases)
    discordant = {key: dict.fromkeys(("old_only", "new_only"), 0) for key in CHECKS}
    for record in records:
        if record["old"] is None or record["new"] is None:
            continue
        for key in CHECKS:
            if key == "boundary_exact" and record["kind"] != "boundary":
                continue
            field = "typo_exact" if key == "boundary_exact" else key
            old_hit, new_hit = (record[arm][field] for arm in ("old", "new"))
            if old_hit != new_hit:
                discordant[key]["old_only" if old_hit else "new_only"] += 1
    old_counts, new_counts = counts["old"], counts["new"]
    gates = {
        "typo_exact": new_counts["typo_exact"] >= old_counts["typo_exact"],
        "clean_changed": new_counts["clean_changed"] <= old_counts["clean_changed"],
        "boundary_exact": new_counts["boundary_exact"] >= old_counts["boundary_exact"],
    }
    if missing or any(not sample[kind] for kind in LIMITS):
        status = "INDETERMINATE"
    else:
        status = "PASS" if all(gates.values()) else "FAIL"
    return {
        "status": status,
        "counts": counts,
        "gates": gates,
        "missing": missing,
        "sample": dict(sample),
        "discordant": discordant,
        "named_tokens_on_clean_text": {
            "checked": names_checked,
            "preserved": name_counts,
        },
        "records": records,
    }


def controls() -> dict:
    ordinary = Case(
        "a", 1, 1, 1, "ordinary", "One eror in London.", "One error in London."
    )
    ordinary_2 = Case("b", 1, 2, 1, "ordinary", "Two erors here.", "Two errors here.")
    boundary = Case("c", 1, 3, 1, "boundary", "Go any where.", "Go anywhere.")
    cases = [ordinary, ordinary_2, boundary]
    reference = {c.typo: c.clean for c in (ordinary, boundary)}

    def adapter(changes):
        return lambda text: changes.get(text, text)

    old = adapter(reference)
    designs = {
        "pass": (old, "PASS", []),
        "wrong_ordinary": (
            adapter({boundary.typo: boundary.clean}),
            "FAIL",
            ["typo_exact"],
        ),
        "false_edit": (
            adapter(reference | {ordinary.clean: ordinary.typo}),
            "FAIL",
            ["clean_changed"],
        ),
        "name_edit": (
            adapter(reference | {ordinary.clean: "One error in Lendon."}),
            "FAIL",
            ["clean_changed"],
        ),
        "boundary_only": (
            adapter({c.typo: c.clean for c in [ordinary, ordinary_2]}),
            "FAIL",
            ["boundary_exact"],
        ),
        "missing": (adapter(reference | {ordinary.typo: None}), "INDETERMINATE", None),
    }
    verified = {}
    for name, (model, expected, changes) in designs.items():
        result = score(cases, old, model)
        failed = [key for key, passed in result["gates"].items() if not passed]
        if result["status"] != expected or (changes is not None and failed != changes):
            raise ValueError(f"control {name} did not produce {expected}, {changes}")
        named = result["named_tokens_on_clean_text"]
        if name in {"pass", "name_edit"} and named != {
            "checked": 1,
            "preserved": {"old": 1, "new": int(name == "pass")},
        }:
            raise ValueError(f"control {name} did not record the expected name outcome")
        verified[name] = {
            "status": expected,
            "failed_gates": failed,
            "counts": result["counts"],
        }
    return verified


def replay(
    source: Path, manifest: Path, sealed_sha256: str, historical: Path, data: Path
) -> dict:
    from spelling_checker import SpellingChecker

    manifest_bytes = manifest.read_bytes()
    if digest(manifest_bytes) != sealed_sha256.lower():
        raise ValueError("sealed manifest SHA-256 mismatch")
    reserved = json.loads(manifest_bytes)
    if reserved != build_manifest(source.read_bytes()):
        raise ValueError(
            "manifest does not match deterministic reservation of source file"
        )
    control_results = controls()
    baseline = verify_baseline(historical, data)
    baseline["data_sha256"] = {
        name: digest((data / name).read_bytes()) for name in NAMES
    }
    baseline["symspellpy"] = version("symspellpy")
    baseline["editdistpy"] = version("editdistpy")
    if set(reserved["selected"]) != set(LIMITS):
        raise ValueError("reservation is missing a required stratum")
    cases = [Case(**row) for row in reserved["cases"]]
    old, new = HistoricalChecker(data), SpellingChecker(data)
    result = score(cases, old.correct_text, new.correct_text)
    result["reference"] = _manifest_summary(reserved, sealed_sha256.lower())
    result["controls"] = control_results
    result["baseline"] = baseline
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    reservation = subs.add_parser("reserve")
    reservation.add_argument("--source", type=Path, required=True)
    reservation.add_argument("--manifest", type=Path, required=True)
    subs.add_parser("controls")
    verify = subs.add_parser("verify-baseline")
    run = subs.add_parser("run")
    for sub in (verify, run):
        sub.add_argument("--historical-repo", type=Path, required=True)
        sub.add_argument("--data-dir", type=Path, required=True)
    run.add_argument("--source", type=Path, required=True)
    run.add_argument("--manifest", type=Path, required=True)
    run.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    try:
        if args.command == "reserve":
            result = reserve(args.source, args.manifest)
        elif args.command == "controls":
            result = controls()
        elif args.command == "verify-baseline":
            result = verify_baseline(args.historical_repo, args.data_dir)
        else:
            result = replay(
                args.source,
                args.manifest,
                args.manifest_sha256,
                args.historical_repo,
                args.data_dir,
            )
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(json.dumps({"status": "BLOCKED", "error": str(error)}))
        return 3
    print(json.dumps(result, indent=2, sort_keys=True))
    return {"FAIL": 1, "INDETERMINATE": 2}.get(result.get("status"), 0)


if __name__ == "__main__":
    raise SystemExit(main())
