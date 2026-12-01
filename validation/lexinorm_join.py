"""Reserve and replay the independent GitHub Typo Corpus join comparison."""

import argparse
import gzip
import importlib
import json
import re
import subprocess
import sys
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from spelling_migration import HistoricalChecker, verify_baseline

VERSION = "lexinorm-github-join-v1"
INCUMBENT = "aa84bf138a90720c8c63ebf38948022f2e161f51"
CANDIDATE = "31099af1a12a5bfb45105687fb14ac27616c4e98"
QUOTAS = {"merge": 24, "split": 24, "ordinary": 24}
TEXT_FILE = {".md", ".rst", ".txt", ".markdown"}
WORD = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")
MEASURES = ("typo_exact", "clean_changed", "boundary_exact")


def _id(*parts):
    return sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def _artifact_hash(path):
    digest = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _ordinary_edit(source, target):
    if min(len(source), len(target)) < 3:
        return False
    if len(source) == len(target):
        changes = [
            index
            for index, pair in enumerate(zip(source, target))
            if pair[0] != pair[1]
        ]
        return len(changes) == 1 or (
            len(changes) == 2
            and changes[1] == changes[0] + 1
            and source[changes[0] : changes[1] + 1]
            == target[changes[0] : changes[1] + 1][::-1]
        )
    short, long = sorted((source, target), key=len)
    return len(long) == len(short) + 1 and any(
        short == long[:index] + long[index + 1 :] for index in range(len(long))
    )


def _window(source, target):
    s, t = (list(WORD.finditer(text)) for text in (source, target))
    left = 0
    while left < min(len(s), len(t)) and s[left][0] == t[left][0]:
        left += 1
    right = 0
    while right < min(len(s), len(t)) - left and s[-1 - right][0] == t[-1 - right][0]:
        right += 1
    original, replacement = s[left : len(s) - right], t[left : len(t) - right]
    shape = len(original), len(replacement)
    if shape not in {(2, 1), (1, 2), (1, 1)} or left + right < 2:
        return None
    a = source[original[0].start() : original[-1].end()]
    b = target[replacement[0].start() : replacement[-1].end()]
    if not re.fullmatch(r"[a-z]+(?: [a-z]+)?", a) or not re.fullmatch(
        r"[a-z]+(?: [a-z]+)?", b
    ):
        return None
    if shape == (2, 1) and a.replace(" ", "") == b:
        kind = "merge"
    elif shape == (1, 2) and a == b.replace(" ", ""):
        kind = "split"
    elif shape == (1, 1) and _ordinary_edit(a, b):
        kind = "ordinary"
    else:
        return None

    # Compare one edit with identical surrounding prose in both arms.
    if source[: original[0].start()] != target[: replacement[0].start()] or (
        source[original[-1].end() :] != target[replacement[-1].end() :]
    ):
        return None
    prefix = source[s[max(0, left - 3)].start() : original[0].start()]
    suffix = source[original[-1].end() : s[min(len(s), len(s) - right + 3) - 1].end()]
    # Reject code-like context while preserving natural punctuation and case.
    context = prefix + suffix
    if re.search(r"[<>{}\[\]`_\\/=@]|\d", context):
        return None
    before, after = " ".join(prefix.split()), " ".join(suffix.split())
    return {
        "family": f"{a}|{b}",
        "kind": kind,
        "typo": " ".join(part for part in (before, a, after) if part),
        "clean": " ".join(part for part in (before, b, after) if part),
    }


def shortlist(corpus, excluded):
    candidates = []
    opener = gzip.open if corpus.suffix == ".gz" else open
    with opener(corpus, "rt", encoding="utf-8") as stream:
        for line_number, raw in enumerate(stream, 1):
            commit = json.loads(raw)
            repo = commit["repo"].rstrip("/").lower()
            for index, edit in enumerate(commit["edits"]):
                original, fixed = edit["src"], edit["tgt"]
                path = original["path"]
                if not (
                    original["lang"] == fixed["lang"] == "eng"
                    and edit.get("is_typo") is True
                    and path == fixed["path"]
                    and Path(path).suffix.lower() in TEXT_FILE
                ):
                    continue
                source, target = original["text"], fixed["text"]
                if max(len(source), len(target)) > 350 or "\n" in source + target:
                    continue
                item = _window(source, target)
                if (
                    item is None
                    or sha256(item["family"].encode()).hexdigest() in excluded
                ):
                    continue
                item.update(
                    id=_id(VERSION, repo, commit["commit"], path, str(index)),
                    repo=repo,
                    commit=commit["commit"],
                    path=path,
                    line=line_number,
                    edit=index,
                )
                candidates.append(item)
    selected = []
    seen_repos, seen_families = set(), set()
    for kind in QUOTAS:
        pool = [row for row in candidates if row["kind"] == kind]
        population = 0
        for row in sorted(pool, key=lambda item: item["id"]):
            if row["repo"] in seen_repos or row["family"] in seen_families:
                continue
            selected.append(row)
            seen_repos.add(row["repo"])
            seen_families.add(row["family"])
            population += 1
            if population == QUOTAS[kind] * 2:
                break
    return selected


def _private_json(path, data):
    if path.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError(
            "Raw corpus windows belong in a private directory outside the checkout"
        )
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(data, stream, indent=2, ensure_ascii=True, sort_keys=True)
        stream.write("\n")


def _seal(corpus, exclusions, approved):
    eligible = shortlist(corpus, exclusions)
    approved_set = set(approved)
    if len(approved_set) != len(approved) or not approved_set <= {
        row["id"] for row in eligible
    }:
        raise ValueError("Review contains duplicate or unknown case IDs")
    reserved = [row for row in eligible if row["id"] in approved_set]
    selected = Counter(row["kind"] for row in reserved)
    if dict(selected) != QUOTAS:
        raise ValueError(f"Reservation lacks required strata {dict(selected)}")
    return {
        "version": VERSION,
        "corpus_sha256": _artifact_hash(corpus),
        "quotas": QUOTAS,
        "excluded_families_sha256": sha256(
            "\n".join(sorted(exclusions)).encode()
        ).hexdigest(),
        "cases": reserved,
    }


@contextmanager
def current_checker(repo, data):
    with TemporaryDirectory(prefix="lexinorm-incumbent-") as scratch:
        package = Path(scratch) / "lexinorm_incumbent"
        package.mkdir()
        (package / "__init__.py").touch()
        for name in ("checker.py", "config.py", "whitelist.txt"):
            blob = subprocess.check_output(
                [
                    "git",
                    "-c",
                    f"safe.directory={repo.resolve().as_posix()}",
                    "-C",
                    str(repo),
                    "show",
                    f"{INCUMBENT}:src/spelling_checker/{name}",
                ]
            )
            (package / name).write_bytes(blob)
        sys.path.insert(0, scratch)
        try:
            checker = importlib.import_module("lexinorm_incumbent.checker")
            yield checker.SpellingChecker(data)
        finally:
            sys.path.remove(scratch)


def measure(cases, arms, proposals):
    counts = {label: Counter(dict.fromkeys(MEASURES, 0)) for label in arms}
    by_kind = {kind: {label: 0 for label in arms} for kind in QUOTAS}
    outcomes, problems = [], []
    for case in cases:
        typo, clean, kind = case["typo"], case["clean"], case["kind"]
        record = {
            key: case[key]
            for key in ("id", "kind", "repo", "commit", "path", "line", "edit")
            if key in case
        }
        record["typo_sha256"] = sha256(typo.encode()).hexdigest()
        if kind == "merge":
            record["join_reference_reachable"] = any(
                typo[:start] + word + typo[end:] == clean
                for start, end, word in proposals(typo)
            )
        for label, checker in arms.items():
            correction, no_error = checker(typo), checker(clean)
            if not isinstance(correction, str) or not isinstance(no_error, str):
                problems.append({"arm": label, "id": case["id"]})
                record[label] = None
                continue
            exact = correction == clean
            changed = no_error != clean
            record[label] = dict(typo_exact=exact, clean_changed=changed)
            counts[label].update(
                typo_exact=exact,
                clean_changed=changed,
                boundary_exact=exact and kind != "ordinary",
            )
            by_kind[kind][label] += exact
            if (
                label == "join"
                and kind == "merge"
                and exact
                and not record["join_reference_reachable"]
            ):
                problems.append(
                    {
                        "arm": label,
                        "id": case["id"],
                        "reason": "exact result outside measured candidate set",
                    }
                )
        outcomes.append(record)

    decisions = {
        "typo_exact": counts["join"]["typo_exact"]
        >= counts["historical"]["typo_exact"],
        "boundary_exact": counts["join"]["boundary_exact"]
        >= counts["historical"]["boundary_exact"],
        "clean_changed": counts["join"]["clean_changed"]
        <= counts["current"]["clean_changed"],
    }
    differences = {}
    for measure_name, baseline in (
        ("typo_exact", "historical"),
        ("boundary_exact", "historical"),
        ("clean_changed", "current"),
    ):
        pairs = Counter({"join_only": 0, "baseline_only": 0})
        for record in outcomes:
            if (
                record["join"] is None
                or record[baseline] is None
                or (measure_name == "boundary_exact" and record["kind"] == "ordinary")
            ):
                continue
            key = "typo_exact" if measure_name == "boundary_exact" else measure_name
            a, b = record["join"][key], record[baseline][key]
            if a != b:
                pairs["join_only" if a else "baseline_only"] += 1
        differences[measure_name] = {"baseline": baseline, **pairs}
    return {
        "status": (
            "INDETERMINATE"
            if problems
            else ("PASS" if all(decisions.values()) else "FAIL")
        ),
        "gates": decisions,
        "counts": counts,
        "counts_by_kind": by_kind,
        "discordant": differences,
        "join_reference_reachable": sum(
            row.get("join_reference_reachable", False) for row in outcomes
        ),
        "problems": problems,
        "records": outcomes,
    }


def controls():
    cases = [
        dict(
            id="join-plant",
            kind="merge",
            typo="a word breaks up",
            clean="a wordbreaks up",
        )
    ]
    a, b = (cases[0][key] for key in ("typo", "clean"))

    def exact(value):
        return b if value == a else value

    def original(value):
        return value

    def reachable(value):
        return [(2, 13, "wordbreaks")] if value == a else []

    engines = {"historical": exact, "current": original}
    scenarios = {
        "correct": (exact, reachable, "PASS"),
        "ignored_join": (original, reachable, "FAIL"),
        "unreachable_join": (original, lambda _: [], "FAIL"),
        "incorrect_clean_edit": (
            lambda value: b if value == a else a,
            reachable,
            "FAIL",
        ),
        "missing_arm": (lambda _: None, reachable, "INDETERMINATE"),
    }
    checked = {}
    for name, (model, candidate, expected) in scenarios.items():
        outcome = measure(cases, {**engines, "join": model}, candidate)
        if outcome["status"] != expected:
            raise ValueError(f"Control {name} did not yield {expected}")
        checked[name] = {
            "status": expected,
            "reachable": outcome["join_reference_reachable"],
        }
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("controls")
    for name in ("shortlist", "seal", "run"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--corpus", type=Path, required=True)
        cmd.add_argument("--exclusions", type=Path, required=True)
        cmd.add_argument("--output", type=Path, required=True)
        if name in {"seal", "run"}:
            cmd.add_argument("--review", type=Path, required=True)
        if name == "run":
            cmd.add_argument("--seal-sha256", required=True)
            cmd.add_argument("--seal", type=Path, required=True)
            cmd.add_argument("--data-dir", type=Path, required=True)
            cmd.add_argument("--historical-repo", type=Path, required=True)
    options = parser.parse_args()
    if options.action == "controls":
        print(json.dumps(controls(), indent=2))
        return 0
    exclusions = json.loads(options.exclusions.read_text(encoding="utf-8"))
    if isinstance(exclusions, dict):
        exclusions = exclusions["excluded_family_sha256"]
    if any(not re.fullmatch(r"[0-9a-f]{64}", value) for value in exclusions):
        raise ValueError("Expected SHA-256 values for excluded edit families")
    excluded = set(exclusions)
    if options.action == "shortlist":
        pool = shortlist(options.corpus, excluded)
        _private_json(options.output, pool)
        print(dict(Counter(row["kind"] for row in pool)))
        return 0
    review = json.loads(options.review.read_text(encoding="utf-8"))
    sealed = _seal(options.corpus, excluded, review["accepted_ids"])
    if options.action == "seal":
        _private_json(options.output, sealed)
        print(_artifact_hash(options.output))
        return 0

    from spelling_checker import SpellingChecker

    if _artifact_hash(options.seal) != options.seal_sha256 or sealed != json.loads(
        options.seal.read_text(encoding="utf-8")
    ):
        raise ValueError("Independent reservation does not match the frozen seal")
    baseline = verify_baseline(options.historical_repo, options.data_dir)
    verified = controls()
    historical = HistoricalChecker(options.data_dir)
    join = SpellingChecker(options.data_dir, experimental_join=True)
    with current_checker(options.historical_repo, options.data_dir) as current:
        result = measure(
            sealed["cases"],
            {
                "historical": historical.correct_text,
                "current": current.correct_text,
                "join": join.correct_text,
            },
            join._join_candidates,
        )
    result.update(
        version=VERSION,
        baseline=baseline,
        incumbent_commit=INCUMBENT,
        candidate_commit=CANDIDATE,
        corpus_sha256=sealed["corpus_sha256"],
        manifest_sha256=options.seal_sha256,
        controls=verified,
        sample=QUOTAS,
        dependencies={name: version(name) for name in ("editdistpy", "symspellpy")},
        data_sha256={
            name: _artifact_hash(options.data_dir / name)
            for name in (
                "improved_symspell_dict.txt",
                "improved_bigram_dict.txt",
                "whitelist.txt",
            )
        },
    )
    with options.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(
        json.dumps(
            {key: value for key, value in result.items() if key != "records"}, indent=2
        )
    )
    return {"PASS": 0, "FAIL": 1, "INDETERMINATE": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
