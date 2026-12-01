"""Reserve and replay the LexiNorm join and split migration gate."""

import argparse
import gzip
import importlib
import json
import subprocess
import sys
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import lexinorm_join as prior
from spelling_migration import HistoricalChecker, verify_baseline

VERSION = "lexinorm-boundary-v2"
RECORD_DATE = "2026-12-01"
QUOTAS = {"merge": 24, "split": 24, "ordinary": 24}
ARMS = ("historical", "lightweight", "join", "candidate")
MEASURES = ("typo_exact", "clean_changed", "boundary_exact")
CORPUS_SHA = "98219d275a49ad28fca832891876c255581b890d893b6d9c974ceb454ba2909d"
DICT_SHA = {
    "improved_symspell_dict.txt": "82b313f28d10abc16d456df0354f55e02692768e287242b469463fa02105cbd4",
    "improved_bigram_dict.txt": "04d3c4d773f7125847065be3b8308e94278c9c389c74a642c7973d02e447b3ed",
    "whitelist.txt": "8409a37d8f81785592e70da1169e2687a1421336fdf79adaf2beae8e5356f70c",
}
ROOT = Path(__file__).resolve().parents[1]
PRIOR_RESERVATION = ROOT / "validation/lexinorm-join-reservation.json"
INVERSE_EXPOSURES = {"0e06b14f4f388f57", "184b498df2ae1793", "000ae74c9fcb41c4"}


def _read_json(path):
    return json.loads(path.read_bytes())


def _historical_exclusions(corpus):
    exposed = set(_read_json(PRIOR_RESERVATION)["excluded_family_sha256"])
    previous = prior.shortlist(corpus, exposed)
    if Counter(row["kind"] for row in previous) != {kind: 48 for kind in QUOTAS}:
        raise ValueError("Could not reproduce the previous shortlist")
    repos = {row["repo"].casefold() for row in previous}
    families = exposed | {
        sha256(row["family"].casefold().encode()).hexdigest() for row in previous
    }
    return repos, families


def shortlist(corpus):
    if prior._artifact_hash(corpus) != CORPUS_SHA:
        raise ValueError("Corpus SHA-256 differs from the frozen artifact")
    old_repos, old_families = _historical_exclusions(corpus)
    pool = {kind: [] for kind in QUOTAS}
    with gzip.open(corpus, "rt", encoding="utf-8") as stream:
        for line_number, raw in enumerate(stream, 1):
            commit = json.loads(raw)
            repo = commit["repo"].rstrip("/").casefold()
            if repo in old_repos:
                continue
            for index, edit in enumerate(commit["edits"]):
                original, fixed = edit["src"], edit["tgt"]
                path = original["path"]
                if not (
                    original["lang"] == fixed["lang"] == "eng"
                    and edit.get("is_typo") is True
                    and path == fixed["path"]
                    and Path(path).suffix.lower() in prior.TEXT_FILE
                ):
                    continue
                source, target = original["text"], fixed["text"]
                if max(len(source), len(target)) > 350 or "\n" in source + target:
                    continue
                item = prior._window(source, target)
                if item is None:
                    continue
                family = sha256(item["family"].casefold().encode()).hexdigest()
                if family in old_families:
                    continue
                item.update(
                    id=prior._id(VERSION, repo, commit["commit"], path, str(index)),
                    repo=repo,
                    commit=commit["commit"],
                    path=path,
                    line=line_number,
                    edit=index,
                    family_sha256=family,
                )
                pool[item["kind"]].append(item)
    selected = []
    for kind, rows in pool.items():
        for row in sorted(rows, key=lambda entry: entry["id"]):
            repo, family = row["repo"], row["family_sha256"]
            if repo in old_repos or family in old_families:
                continue
            selected.append(row)
            old_repos.add(repo)
            old_families.add(family)
            if sum(entry["kind"] == kind for entry in selected) == QUOTAS[kind] * 2:
                break
    return selected


def seal(corpus, review):
    approved = review["accepted_ids"]
    selected = set(approved)
    rows = [row for row in shortlist(corpus) if row["id"] in selected]
    if len(rows) != len(approved) or len(selected) != len(approved):
        raise ValueError("Review contains duplicate or unknown IDs")
    families = {tuple(sorted(row["family"].casefold().split("|"))) for row in rows}
    if selected & INVERSE_EXPOSURES or len(families) != len(rows):
        raise ValueError(
            "Reservation contains an exposed or repeated inverse edit family"
        )
    if Counter(row["kind"] for row in rows) != QUOTAS:
        raise ValueError("Review does not fill the fixed quotas")
    return {"version": VERSION, "corpus_sha256": CORPUS_SHA, "cases": rows}


@contextmanager
def _checker_at(repo, revision, name, data, **settings):
    repo = repo.resolve()
    with TemporaryDirectory(prefix="lexinorm-boundary-arm-") as scratch:
        package = Path(scratch) / name
        package.mkdir()
        (package / "__init__.py").touch()
        for filename in ("checker.py", "config.py", "whitelist.txt"):
            blob = subprocess.check_output(
                [
                    "git",
                    "-c",
                    f"safe.directory={repo.as_posix()}",
                    "-C",
                    str(repo),
                    "show",
                    f"{revision}:src/spelling_checker/{filename}",
                ]
            )
            (package / filename).write_bytes(blob)
        sys.path.insert(0, scratch)
        try:
            yield importlib.import_module(f"{name}.checker").SpellingChecker(
                data, **settings
            )
        finally:
            sys.path.remove(scratch)
            for module in (name, f"{name}.checker", f"{name}.config"):
                sys.modules.pop(module, None)


def measure(cases, checkers, proposals):
    counts = {arm: dict.fromkeys(MEASURES, 0) for arm in ARMS}
    exact_by_kind = {kind: dict.fromkeys(ARMS, 0) for kind in QUOTAS}
    reachable = {"merge": 0, "split": 0}
    records, problems = [], []
    for case in cases:
        typo, clean, kind = (case[key] for key in ("typo", "clean", "kind"))
        row = {
            key: case[key]
            for key in (
                "id",
                "kind",
                "repo",
                "commit",
                "path",
                "line",
                "edit",
                "family_sha256",
            )
            if key in case
        }
        row["typo_sha256"] = sha256(typo.encode()).hexdigest()
        if kind in reachable:
            row["reference_reachable"] = any(
                typo[:start] + word + typo[end:] == clean
                for start, end, word in proposals[kind](typo)
            )
            reachable[kind] += row["reference_reachable"]
        for arm in ARMS:
            output, no_error = checkers[arm](typo), checkers[arm](clean)
            if not isinstance(output, str) or not isinstance(no_error, str):
                problems.append(
                    {"id": case["id"], "arm": arm, "reason": "missing output"}
                )
                row[arm] = None
                continue
            exact, altered = output == clean, no_error != clean
            row[arm] = {"typo_exact": exact, "clean_changed": altered}
            counts[arm]["typo_exact"] += exact
            counts[arm]["clean_changed"] += altered
            counts[arm]["boundary_exact"] += exact and kind in reachable
            exact_by_kind[kind][arm] += exact
        if (
            kind in reachable
            and row["candidate"]
            and row["candidate"]["typo_exact"]
            and not row["reference_reachable"]
        ):
            problems.append(
                {
                    "id": case["id"],
                    "arm": "candidate",
                    "reason": "exact result outside measured single-edit proposal set",
                }
            )
        records.append(row)

    split, merge = exact_by_kind["split"], exact_by_kind["merge"]
    gates = {
        "typo_exact": counts["candidate"]["typo_exact"]
        >= counts["historical"]["typo_exact"],
        "boundary_exact": counts["candidate"]["boundary_exact"]
        >= counts["historical"]["boundary_exact"],
        "clean_changed": counts["candidate"]["clean_changed"]
        <= counts["lightweight"]["clean_changed"],
        "split_exact": split["candidate"] >= split["historical"]
        and split["candidate"] > split["join"],
        "merge_exact": merge["candidate"] >= merge["join"],
    }
    contrasts = (
        ("typo_exact", "historical", None, "typo_exact"),
        ("boundary_exact", "historical", {"merge", "split"}, "typo_exact"),
        ("clean_changed", "lightweight", None, "clean_changed"),
        ("split_vs_historical", "historical", {"split"}, "typo_exact"),
        ("split_vs_join", "join", {"split"}, "typo_exact"),
        ("merge_exact", "join", {"merge"}, "typo_exact"),
    )
    discordant, clean_changes = {}, None
    for name, baseline, kinds, field in contrasts:
        candidate_only, baseline_only = [], []
        for row in records:
            if (
                row[baseline] is None
                or row["candidate"] is None
                or (kinds is not None and row["kind"] not in kinds)
            ):
                continue
            candidate, base = row["candidate"][field], row[baseline][field]
            if candidate != base:
                (candidate_only if candidate else baseline_only).append(row["id"])
        discordant[name] = {
            "baseline": baseline,
            "candidate_only": len(candidate_only),
            "baseline_only": len(baseline_only),
        }
        if name == "clean_changed":
            clean_changes = {
                "candidate_only": candidate_only,
                "lightweight_only": baseline_only,
            }
    sample = Counter(case["kind"] for case in cases)
    return {
        "status": (
            "INDETERMINATE"
            if problems or set(sample) != set(QUOTAS)
            else ("PASS" if all(gates.values()) else "FAIL")
        ),
        "gates": gates,
        "counts": counts,
        "counts_by_kind": exact_by_kind,
        "reachable_by_kind": reachable,
        "discordant": discordant,
        "clean_change_pairs": clean_changes,
        "problems": problems,
        "records": records,
        "sample": dict(sample),
    }


def controls():
    cases = [
        dict(id="join", kind="merge", typo="a word breaks up", clean="a wordbreaks up"),
        dict(
            id="split",
            kind="split",
            typo="they see wordbreaks now",
            clean="they see word breaks now",
        ),
        dict(
            id="word",
            kind="ordinary",
            typo="the eror is here",
            clean="the error is here",
        ),
    ]
    expected = {row["typo"]: row["clean"] for row in cases}
    join, split = (cases[i]["typo"] for i in (0, 1))

    def model(changes):
        return lambda text: changes.get(text, text)

    def propose_join(text):
        return [(2, 13, "wordbreaks")] if text == join else []

    def propose_split(text):
        return [(9, 19, "word breaks")] if text == split else []

    fixed = {
        "historical": model(expected),
        "lightweight": model({}),
        "join": model({join: cases[0]["clean"]}),
    }
    emitted = {"merge": propose_join, "split": propose_split}
    ignore_split = {key: value for key, value in expected.items() if key != split}
    scenarios = {
        "exact": (expected, emitted, "PASS", 1),
        "reachable_but_missed": (ignore_split, emitted, "FAIL", 1),
        "unreachable": (ignore_split, {**emitted, "split": lambda _: []}, "FAIL", 0),
        "exact_without_proposal": (
            expected,
            {**emitted, "split": lambda _: []},
            "INDETERMINATE",
            0,
        ),
        "false_clean_change": (
            {**expected, cases[1]["clean"]: split},
            emitted,
            "FAIL",
            1,
        ),
        "missing_output": ({**expected, split: None}, emitted, "INDETERMINATE", 1),
    }
    checked = {}
    for name, (
        changes,
        candidates,
        expected_status,
        expected_split_reach,
    ) in scenarios.items():
        result = measure(cases, {**fixed, "candidate": model(changes)}, candidates)
        if (
            result["status"] != expected_status
            or result["reachable_by_kind"]["split"] != expected_split_reach
        ):
            raise ValueError(f"Control {name} disagrees with the frozen expectation")
        checked[name] = {
            "status": expected_status,
            "reachable_by_kind": result["reachable_by_kind"],
        }
    return checked


def _run(options, sealed):
    versions = {name: version(name) for name in ("symspellpy", "editdistpy")}
    if sys.version_info[:3] != (3, 14, 2) or versions != {
        "symspellpy": "6.9.0",
        "editdistpy": "0.1.6",
    }:
        raise ValueError("Use the frozen Python and dependency versions")
    data = options.data_dir.resolve()
    if {name: prior._artifact_hash(data / name) for name in DICT_SHA} != DICT_SHA:
        raise ValueError("A dictionary SHA-256 differs from the frozen protocol")
    if prior._artifact_hash(
        options.seal
    ) != options.seal_sha256 or sealed != _read_json(options.seal):
        raise ValueError("Sealed references do not match the preregistered manifest")
    if (
        len(options.candidate_commit) != 40
        or options.candidate_commit != _read_json(options.review)["candidate_commit"]
    ):
        raise ValueError("Candidate commit does not match the reservation")
    checked = controls()
    repo = options.historical_repo
    baseline = verify_baseline(repo, data)
    historic = HistoricalChecker(data)
    with (
        _checker_at(repo, prior.INCUMBENT, "lexinorm_v2_light", data) as light,
        _checker_at(
            repo, prior.CANDIDATE, "lexinorm_v2_join", data, experimental_join=True
        ) as join,
        _checker_at(
            repo,
            options.candidate_commit,
            "lexinorm_v2_candidate",
            data,
            experimental_join=True,
            experimental_split=True,
        ) as candidate,
    ):
        result = measure(
            sealed["cases"],
            {
                "historical": historic.correct_text,
                "lightweight": light.correct_text,
                "join": join.correct_text,
                "candidate": candidate.correct_text,
            },
            {"merge": candidate._join_candidates, "split": candidate._split_candidates},
        )
    result.update(
        version=VERSION,
        recorded_date=RECORD_DATE,
        baseline=baseline,
        incumbent_commit=prior.CANDIDATE,
        lightweight_commit=prior.INCUMBENT,
        candidate_commit=options.candidate_commit,
        corpus_sha256=CORPUS_SHA,
        manifest_sha256=options.seal_sha256,
        data_sha256=DICT_SHA,
        dependencies=versions,
        controls=checked,
    )
    with options.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")
    print(
        json.dumps(
            {key: value for key, value in result.items() if key != "records"}, indent=2
        )
    )
    return {"PASS": 0, "FAIL": 1, "INDETERMINATE": 2}[result["status"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("controls")
    for name in ("shortlist", "seal", "run"):
        sub = commands.add_parser(name)
        sub.add_argument("--corpus", type=Path, required=True)
        sub.add_argument("--output", type=Path, required=True)
        if name != "shortlist":
            sub.add_argument("--review", type=Path, required=True)
        if name == "run":
            sub.add_argument("--seal", type=Path, required=True)
            sub.add_argument("--seal-sha256", required=True)
            sub.add_argument("--candidate-commit", required=True)
            sub.add_argument("--historical-repo", type=Path, required=True)
            sub.add_argument("--data-dir", type=Path, required=True)
    options = parser.parse_args()
    if options.command == "controls":
        print(json.dumps(controls(), indent=2))
        return 0
    if options.command == "shortlist":
        rows = shortlist(options.corpus)
        prior._private_json(options.output, rows)
        print(dict(Counter(row["kind"] for row in rows)))
        return 0
    sealed = seal(options.corpus, _read_json(options.review))
    if options.command == "seal":
        prior._private_json(options.output, sealed)
        print(prior._artifact_hash(options.output))
        return 0
    return _run(options, sealed)


if __name__ == "__main__":
    raise SystemExit(main())
