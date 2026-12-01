"""Replay the frozen LexiNorm split-veto comparison without exporting source text."""

import argparse
import gzip
import json
import re
import sys
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
from importlib.metadata import version
from importlib.resources import files
from math import comb
from pathlib import Path

import lexinorm_boundary as boundary
import lexinorm_join as prior
from spelling_migration import HistoricalChecker, verify_baseline

ROOT = Path(__file__).resolve().parents[1]
VERSION = "lexinorm-compound-v1"
BUNDLED_SHA256 = "68e9dc81c7e73bd7310b57e516ecaea0d8b6387ff71344a57c04174650a407a7"
DEPENDENCIES = {"symspellpy": "6.9.0", "editdistpy": "0.1.6"}
POLICIES = ("unique", "compound-guard", "positive-phrase")
ARMS = ("historical", "lightweight", "join", *POLICIES)
BOUNDARY_KINDS = {"merge", "split"}
CHALLENGE = "closed_compound"
LOCATORS = ("id", "kind", "repo", "commit", "path", "line", "edit", "family_sha256")


def digest(value):
    return sha256(value.encode()).hexdigest()


def recreate_seal(corpus, reservation, output):
    manifest = json.loads(reservation.read_bytes())
    if (
        prior._artifact_hash(corpus) != boundary.CORPUS_SHA
        or manifest["corpus_sha256"] != boundary.CORPUS_SHA
    ):
        raise ValueError("Archive differs from the reservation")
    locators = manifest["case_locators"]
    by_line = {locator["line"]: locator for locator in locators}
    cases = {}
    with gzip.open(corpus, "rt", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            locator = by_line.get(line_number)
            if locator is None:
                continue
            source = json.loads(line)
            edit = source["edits"][locator["edit"]]
            if (
                source["repo"].rstrip("/").casefold() != locator["repo"]
                or source["commit"] != locator["commit"]
                or edit["src"]["path"] != locator["path"]
                or edit["tgt"]["path"] != locator["path"]
            ):
                raise ValueError(f"Archive locator differs at line {line_number}")
            window = prior._window(edit["src"]["text"], edit["tgt"]["text"])
            if window is None or window["kind"] != locator["kind"]:
                raise ValueError(f"Archive edit differs at line {line_number}")
            cases[locator["id"]] = {**window, **locator}
    seal = {key: manifest[key] for key in ("version", "corpus_sha256", "selection")}
    seal["cases"] = [cases[locator["id"]] for locator in locators]
    text = json.dumps(seal, indent=2, sort_keys=True) + "\n"
    if manifest["seal_line_ending"] == "CRLF":
        text = text.replace("\n", "\r\n")
    raw = text.encode()
    if sha256(raw).hexdigest() != manifest["seal_sha256"]:
        raise ValueError("Recreated case digest differs from the reservation")
    with output.open("xb") as stream:
        stream.write(raw)


def read_seal(path, expected_sha, *, descriptive_only=False):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_sha:
        raise ValueError("Sealed case SHA-256 mismatch")
    sealed = json.loads(raw)
    if sealed["corpus_sha256"] != boundary.CORPUS_SHA:
        raise ValueError("Unexpected corpus SHA-256")
    cases = sealed["cases"]
    sample = Counter(case["kind"] for case in cases)
    primary_sample = {
        kind: count for kind, count in sample.items() if kind != CHALLENGE
    }
    if not primary_sample or set(primary_sample) - set(boundary.QUOTAS):
        raise ValueError("Unexpected primary strata in sealed cases")
    if primary_sample != boundary.QUOTAS and not descriptive_only:
        raise ValueError("Sealed case quotas mismatch")
    ids, repos, families, locators = set(), set(), set(), set()
    for case in cases:
        provenance = [case[key] for key in ("id", "repo", "commit", "path")]
        if any(not isinstance(value, str) or not value.strip() for value in provenance):
            raise ValueError("Empty or invalid source locator")
        if type(case["line"]) is not int or case["line"] < 1:
            raise ValueError("Invalid archive line number")
        if type(case["edit"]) is not int or case["edit"] < 0:
            raise ValueError("Invalid edit index")
        locator = (*provenance[1:], case["line"], case["edit"])
        repo = case["repo"].rstrip("/").casefold()
        id_ = case["id"]
        fingerprint = case["family_sha256"]
        if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
            raise ValueError(f"Invalid family hash for {id_}")
        if case["kind"] == CHALLENGE:
            if not case["clean"].strip() or case["typo"] != case["clean"]:
                raise ValueError(f"Invalid clean challenge case {id_}")
            family = fingerprint
        else:
            derived = prior._window(case["typo"], case["clean"])
            if derived is None or derived["kind"] != case["kind"]:
                raise ValueError(f"Invalid paired text for {id_}")
            signed = derived["family"].casefold()
            unsigned = "|".join(sorted(signed.split("|")))
            if fingerprint not in {digest(signed), digest(unsigned)}:
                raise ValueError(f"Case family fingerprint mismatch for {id_}")
            family = digest(unsigned)
        if id_ in ids or repo in repos or family in families or locator in locators:
            raise ValueError(f"Repeated ID, repository, family or source for {id_}")
        ids.add(id_)
        repos.add(repo)
        families.add(family)
        locators.add(locator)
    return cases


def paired(rows, alternative, reference, field):
    complete = [row for row in rows if row[alternative] and row[reference]]
    alternative_only = [
        row["id"]
        for row in complete
        if row[alternative][field] and not row[reference][field]
    ]
    reference_only = [
        row["id"]
        for row in complete
        if row[reference][field] and not row[alternative][field]
    ]
    discordant = len(alternative_only) + len(reference_only)
    tail = sum(
        comb(discordant, k)
        for k in range(min(len(alternative_only), len(reference_only)) + 1)
    )
    return {
        "alternative_only": alternative_only,
        "reference_only": reference_only,
        "complete_pairs": len(complete),
        "two_sided_exact_p": (
            min(1.0, 2 * tail / (2**discordant)) if discordant else None
        ),
    }


def summarize(rows):
    return {
        arm: {
            "typo_exact": sum(row[arm]["typo_exact"] for row in rows if row[arm]),
            "clean_changed": sum(row[arm]["clean_changed"] for row in rows if row[arm]),
            "split_exact": sum(
                row[arm]["typo_exact"]
                for row in rows
                if row[arm] and row["kind"] == "split"
            ),
            "merge_exact": sum(
                row[arm]["typo_exact"]
                for row in rows
                if row[arm] and row["kind"] == "merge"
            ),
        }
        for arm in ARMS
    }


def evaluate(cases, checkers, proposals, quotas, *, descriptive_only=False):
    rows, problems = [], []
    for case in cases:
        typo, clean, kind = (case[key] for key in ("typo", "clean", "kind"))
        row = {key: case[key] for key in LOCATORS if key in case}
        if kind in BOUNDARY_KINDS:
            row["reference_reachable"] = any(
                typo[:start] + replacement + typo[end:] == clean
                for start, end, replacement in proposals[kind](typo)
            )
        for arm in ARMS:
            fixed, clean_result = checkers[arm](typo), checkers[arm](clean)
            if not isinstance(fixed, str) or not isinstance(clean_result, str):
                row[arm] = None
                problems.append(
                    {"id": case["id"], "arm": arm, "code": "missing_output"}
                )
                continue
            exact = fixed == clean
            row[arm] = {"typo_exact": exact, "clean_changed": clean_result != clean}
            if (
                arm in POLICIES
                and kind in BOUNDARY_KINDS
                and exact
                and not row["reference_reachable"]
            ):
                problems.append(
                    {"id": case["id"], "arm": arm, "code": "exact_without_proposal"}
                )
        rows.append(row)

    primary = [row for row in rows if row["kind"] != CHALLENGE]
    challenge = [row for row in rows if row["kind"] == CHALLENGE]
    boundaries = [row for row in primary if row["kind"] in BOUNDARY_KINDS]
    sample = Counter(row["kind"] for row in primary)
    primary_ids = {row["id"] for row in primary}
    complete = (
        not descriptive_only
        and sample == quotas
        and not any(problem["id"] in primary_ids for problem in problems)
    )
    counts = summarize(primary)
    for arm in ARMS:
        counts[arm]["boundary_exact"] = (
            counts[arm]["split_exact"] + counts[arm]["merge_exact"]
        )
    opportunities = paired(primary, "unique", "lightweight", "clean_changed")[
        "alternative_only"
    ]
    policies = {}
    for policy in POLICIES[1:]:
        own, old, light, join = (counts[name] for name in (policy, *ARMS[:3]))
        vs_light = paired(primary, policy, "lightweight", "clean_changed")
        vs_unique = paired(primary, policy, "unique", "clean_changed")
        exact_boundary = paired(boundaries, policy, "unique", "typo_exact")
        gates = {
            "typo_exact": own["typo_exact"] >= old["typo_exact"],
            "boundary_exact": own["boundary_exact"] >= old["boundary_exact"],
            "clean_changed": own["clean_changed"] <= light["clean_changed"],
            "split_exact": own["split_exact"] >= old["split_exact"]
            and own["split_exact"] > join["split_exact"],
            "merge_exact": own["merge_exact"] >= join["merge_exact"],
            "no_new_clean_changes": not vs_light["alternative_only"],
            "retain_unique_boundary_repairs": not exact_boundary["reference_only"],
        }
        gate_status = (
            "INDETERMINATE"
            if not complete
            else "PASS" if all(gates.values()) else "FAIL"
        )
        if not complete or not opportunities:
            safety_status = "INDETERMINATE"
        else:
            safety_status = (
                "PASS"
                if vs_unique["reference_only"] and not vs_unique["alternative_only"]
                else "FAIL"
            )
        policies[policy] = {
            "gates": gates,
            "gate_status": gate_status,
            "safety_status": safety_status,
            "clean_vs_lightweight": vs_light,
            "clean_vs_unique": vs_unique,
            "boundary_exact_vs_unique": exact_boundary,
            "split_exact_vs_unique": paired(
                [row for row in boundaries if row["kind"] == "split"],
                policy,
                "unique",
                "typo_exact",
            ),
            "merge_exact_vs_unique": paired(
                [row for row in boundaries if row["kind"] == "merge"],
                policy,
                "unique",
                "typo_exact",
            ),
        }
    ranked = sorted(
        (counts[policy]["clean_changed"], -counts[policy]["typo_exact"], policy)
        for policy, result in policies.items()
        if result["gate_status"] == result["safety_status"] == "PASS"
    )
    choice = (
        ranked[0][2]
        if ranked and (len(ranked) == 1 or ranked[0][:2] != ranked[1][:2])
        else None
    )
    challenge_counts = summarize(challenge)
    return {
        "reference_status": (
            "INDETERMINATE" if descriptive_only or sample != quotas else "COMPLETE"
        ),
        "descriptive_only": descriptive_only,
        "sample": dict(sample),
        "counts": counts,
        "policies": policies,
        "selection": choice,
        "safety_opportunity_ids": opportunities,
        "structural_reachability": {
            kind: sum(
                row["reference_reachable"] for row in boundaries if row["kind"] == kind
            )
            for kind in sorted(BOUNDARY_KINDS)
        },
        "clean_compound_challenge": {
            "status": (
                "SKIP"
                if not challenge
                else (
                    "COMPLETE"
                    if all(row[arm] for row in challenge for arm in ARMS)
                    else "INDETERMINATE"
                )
            ),
            "sample": len(challenge),
            "clean_changed": {
                arm: challenge_counts[arm]["clean_changed"] for arm in ARMS
            },
            "clean_vs_unique": {
                policy: paired(challenge, policy, "unique", "clean_changed")
                for policy in POLICIES[1:]
            },
        },
        "problems": problems,
        "records": rows,
    }


def controls():
    cases = [
        {
            "id": "merge",
            "kind": "merge",
            "typo": "a word breaks up",
            "clean": "a wordbreaks up",
        },
        {
            "id": "split",
            "kind": "split",
            "typo": "they see wordbreaks now",
            "clean": "they see word breaks now",
        },
        {
            "id": "ordinary",
            "kind": "ordinary",
            "typo": "the eror is here",
            "clean": "the error is here",
        },
    ]
    quotas = {case["kind"]: 1 for case in cases}
    correct = {case["typo"]: case["clean"] for case in cases}
    merge, split, ordinary = cases
    safe = correct
    unique = {**correct, ordinary["clean"]: "the erro r is here"}
    proposals = {
        "merge": lambda text: [(2, 13, "wordbreaks")] if text == merge["typo"] else [],
        "split": lambda text: [(9, 19, "word breaks")] if text == split["typo"] else [],
    }

    def replay(
        candidate,
        incumbent=unique,
        active_proposals=proposals,
        cases_=cases,
        descriptive_only=False,
    ):
        outputs = {
            "historical": correct,
            "lightweight": {},
            "join": {merge["typo"]: merge["clean"]},
            "unique": incumbent,
            "compound-guard": candidate,
            "positive-phrase": safe,
        }
        return evaluate(
            cases_,
            {
                arm: lambda text, changes=changes: changes.get(text, text)
                for arm, changes in outputs.items()
            },
            active_proposals,
            quotas,
            descriptive_only=descriptive_only,
        )

    scenarios = {
        "successful_split_merge_and_guard": (replay(safe), "PASS", "PASS"),
        "introduced_clean_edit": (replay(unique), "FAIL", "FAIL"),
        "lost_unique_boundary": (
            replay({**safe, split["typo"]: split["typo"]}),
            "FAIL",
            "PASS",
        ),
        "no_safety_opportunity": (
            replay(safe, incumbent=safe),
            "PASS",
            "INDETERMINATE",
        ),
        "exact_without_proposal": (
            replay(safe, active_proposals={**proposals, "merge": lambda _: []}),
            "INDETERMINATE",
            "INDETERMINATE",
        ),
        "missing_output": (
            replay({**safe, ordinary["typo"]: None}),
            "INDETERMINATE",
            "INDETERMINATE",
        ),
        "missing_stratum": (
            replay(safe, cases_=cases[:2]),
            "INDETERMINATE",
            "INDETERMINATE",
        ),
        "descriptive_only": (
            replay(safe, descriptive_only=True),
            "INDETERMINATE",
            "INDETERMINATE",
        ),
    }
    checked = {}
    for name, (result, gate, safety) in scenarios.items():
        observation = result["policies"]["compound-guard"]
        if (observation["gate_status"], observation["safety_status"]) != (gate, safety):
            raise ValueError(f"Control disagrees with expectation: {name}")
        checked[name] = {"gate_status": gate, "safety_status": safety}
    if scenarios["successful_split_merge_and_guard"][0]["selection"] is not None:
        raise ValueError("A tied control must not select a policy")
    if scenarios["lost_unique_boundary"][0]["selection"] != "positive-phrase":
        raise ValueError("Selection failed to exclude an ineligible policy")
    return checked


def run(options):
    if (
        sys.version_info[:3] != (3, 14, 2)
        or {name: version(name) for name in DEPENDENCIES} != DEPENDENCIES
    ):
        raise ValueError("Use frozen Python 3.14.2 and dependency versions")
    if not re.fullmatch(r"[0-9a-f]{40}", options.candidate_commit):
        raise ValueError("Use the full frozen candidate commit SHA")
    if not re.fullmatch(r"[0-9a-f]{64}", options.seal_sha256):
        raise ValueError("Use the full frozen seal SHA-256")
    if options.output.exists():
        raise FileExistsError(options.output)
    data = options.data_dir.resolve()
    if {
        name: prior._artifact_hash(data / name) for name in boundary.DICT_SHA
    } != boundary.DICT_SHA:
        raise ValueError("A dictionary SHA-256 differs from the frozen protocol")
    bundled = files("symspellpy").joinpath("frequency_dictionary_en_82_765.txt")
    if sha256(bundled.read_bytes()).hexdigest() != BUNDLED_SHA256:
        raise ValueError("Bundled lexicon SHA-256 differs from the frozen protocol")
    checked = controls()
    repo = options.repo.resolve()
    baseline = verify_baseline(repo, data)
    cases = read_seal(
        options.seal, options.seal_sha256, descriptive_only=options.descriptive_only
    )
    with ExitStack() as stack:

        def load(name, revision, **flags):
            unique_name = "lexinorm_compound_" + name.replace("-", "_")
            return stack.enter_context(
                boundary._checker_at(repo, revision, unique_name, data, **flags)
            )

        light = load("lightweight", prior.INCUMBENT)
        join = load("join", prior.CANDIDATE, experimental_join=True)
        engines = {
            policy: load(
                policy,
                options.candidate_commit,
                experimental_join=True,
                experimental_split=True,
                split_policy=policy,
            )
            for policy in POLICIES
        }
        original = engines["unique"]
        result = evaluate(
            cases,
            {
                "historical": HistoricalChecker(data).correct_text,
                "lightweight": light.correct_text,
                "join": join.correct_text,
                **{name: checker.correct_text for name, checker in engines.items()},
            },
            {"split": original._split_candidates, "merge": original._join_candidates},
            boundary.QUOTAS,
            descriptive_only=options.descriptive_only,
        )
    result.update(
        version=VERSION,
        baseline=baseline,
        lightweight_commit=prior.INCUMBENT,
        join_commit=prior.CANDIDATE,
        candidate_commit=options.candidate_commit,
        corpus_sha256=boundary.CORPUS_SHA,
        seal_sha256=options.seal_sha256,
        data_sha256=boundary.DICT_SHA,
        bundled_sha256=BUNDLED_SHA256,
        dependencies=DEPENDENCIES,
        controls=checked,
    )
    with options.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")
    print(
        json.dumps(
            {
                key: result[key]
                for key in (
                    "sample",
                    "reference_status",
                    "counts",
                    "selection",
                    "problems",
                )
            },
            indent=2,
        )
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("controls")
    seal = commands.add_parser("seal")
    seal.add_argument("--corpus", type=Path, required=True)
    seal.add_argument("--reservation", type=Path, required=True)
    seal.add_argument("--output", type=Path, required=True)
    command = commands.add_parser("run")
    command.add_argument("--seal", type=Path, required=True)
    command.add_argument("--seal-sha256", required=True)
    command.add_argument("--candidate-commit", required=True)
    command.add_argument("--data-dir", type=Path, required=True)
    command.add_argument("--output", type=Path, required=True)
    command.add_argument("--repo", type=Path, default=ROOT)
    command.add_argument(
        "--descriptive-only",
        action="store_true",
        help="allow incomplete strata and report no scientific acceptance or selection",
    )
    options = parser.parse_args()
    if options.command == "controls":
        print(json.dumps(controls(), indent=2))
        return 0
    if options.command == "seal":
        recreate_seal(options.corpus, options.reservation, options.output)
        return 0
    return run(options)


if __name__ == "__main__":
    raise SystemExit(main())
