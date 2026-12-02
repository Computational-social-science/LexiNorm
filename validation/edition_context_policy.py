"""Evaluate edition-local spelling evidence on the exposed passage census."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree as ET

from clean_census_matched import collect, comparison, matched, measure, native_choices
from clean_passage_census import FRAME_SHA, SAMPLE_SHA, checked_json, partition
from clean_passage_challenge import ARMS, EPUB, XHTML, digest, write_json
from lexinorm_clean_work_probe import frozen_resources
from lexinorm_rfc_gap_selection import ASCII_LETTERS, file_sha256

ROOT = Path(__file__).resolve().parent
DATA = Path(".local-data")
STUDY = DATA / "clean-passage-v1"
CENSUS_SHA = "1a963de4911a4325ee0ac897550be6a630ea13a1efd34b8d80a4b41b130ce606"
MATCHED_SHA = "45c1057f6247f33346f20d0f7e03faa6f59a70c6e7bf14c08b3d711335cfe7c4"
WORD = re.compile(r"[A-Za-z]+")
EXCLUDED_TAGS = {XHTML + "br", XHTML + "img", "{http://www.w3.org/2000/svg}svg"}


def letter_stream(text):
    return "".join(WORD.findall(text)).lower()


def paragraph_text(paragraph):
    return " ".join("".join(paragraph.itertext()).split())


def context_paragraphs(raw, ordinal, observed):
    """Exclude the evaluated paragraph and any normalized clone or embedding."""
    root = ET.fromstring(raw)
    if root.tag != XHTML + "html":
        raise ValueError("Unexpected context XHTML root")
    body_paragraphs = {
        item
        for node in root.iter()
        if "bodymatter" in node.get(EPUB, "").split()
        for item in node.iter(XHTML + "p")
    }
    all_paragraphs = list(root.iter(XHTML + "p"))
    target = letter_stream(observed)
    if (
        not target
        or type(ordinal) is not int
        or not 0 <= ordinal < len(all_paragraphs)
        or all_paragraphs[ordinal] not in body_paragraphs
        or letter_stream(paragraph_text(all_paragraphs[ordinal])) != target
    ):
        raise ValueError("Context source does not contain the bound target ordinal")
    retained = {}
    for index, paragraph in enumerate(all_paragraphs):
        if index == ordinal or paragraph not in body_paragraphs:
            continue
        if any(
            item.tag in EXCLUDED_TAGS or "noteref" in item.get(EPUB, "").split()
            for item in paragraph.iter()
        ):
            continue
        text = paragraph_text(paragraph)
        if text and target not in letter_stream(text):
            retained.setdefault(text.casefold(), text)
    return tuple(retained.values())


def counts_for(paragraphs):
    """Paragraph frequency for full ASCII tokens and space-only word pairs."""
    closed, opened = Counter(), Counter()
    for paragraph in paragraphs:
        tokens = list(WORD.finditer(paragraph))
        closed.update({item.group().lower() for item in tokens})
        opened.update(
            {
                (left.group().lower(), right.group().lower())
                for left, right in zip(tokens, tokens[1:])
                if paragraph[left.end() : right.start()] == " "
            }
        )
    return closed, opened


def context_digest(paragraphs):
    payload = json.dumps(
        sorted({p.casefold() for p in paragraphs}),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return digest(payload.encode())


def preference(text, offset, present, counts):
    """Return 1 to favor the toggle, -1 to favor the observed state, else 0."""
    start, end = offset, offset + present
    if not (
        0 < start <= end < len(text)
        and text[start:end] == (" " if present else "")
        and text[start - 1] in ASCII_LETTERS
        and text[end] in ASCII_LETTERS
    ):
        raise ValueError(
            "Context candidate must toggle one space between ASCII letters"
        )
    while start > 0 and text[start - 1] in ASCII_LETTERS:
        start -= 1
    while end < len(text) and text[end] in ASCII_LETTERS:
        end += 1
    left = text[start:offset].lower()
    right = text[offset + present : end].lower()
    closed, opened = counts[0][left + right], counts[1][left, right]
    original, alternative = (opened, closed) if present else (closed, opened)
    if alternative >= 2 and alternative > original:
        return 1
    if original >= 2 and original > alternative:
        return -1
    return 0


def context_choices(pool, endorsed, inputs, observed_counts, shuffled_counts):
    """Select only from the supplied high-confidence pool with blind inputs."""
    endorsed = set(endorsed)
    choices = {key: [] for key in ("veto", "combined", "shuffled")}
    for pick in pool:
        row, offset, present = pick
        own = preference(inputs[row], offset, present, observed_counts[row])
        other = preference(inputs[row], offset, present, shuffled_counts[row])
        retained = pick in endorsed and own != -1
        if retained:
            choices["veto"].append(pick)
        if retained or own == 1:
            choices["combined"].append(pick)
        if (pick in endorsed and other != -1) or other == 1:
            choices["shuffled"].append(pick)
    return choices


def paired_totals(new, comparator):
    comparison_fields = ("exact", "repairs")
    return {
        field: {
            "retained": len(after & before),
            "gained": len(after - before),
            "lost": len(before - after),
        }
        for field, after, before in zip(comparison_fields, new, comparator, strict=True)
    }


def evaluate(cases, kind, pool, endorsed, eligible, contexts, prior):
    if comparison(cases, kind, pool, endorsed, eligible) != prior:
        raise ValueError("Baseline RFC and matched controls differ from prior report")
    inputs = [case.text for case in cases]
    work_names = [case.work for case in cases]
    donor_names = work_names[1:] + work_names[:1]
    if len(work_names) < 2:
        raise ValueError("Wrong-work context requires two distinct works")
    own = [contexts[work] for work in work_names]
    wrong = [
        tuple(p for p in contexts[donor] if letter_stream(text) not in letter_stream(p))
        for text, donor in zip(inputs, donor_names, strict=True)
    ]
    choices = context_choices(
        pool, endorsed, inputs, list(map(counts_for, own)), list(map(counts_for, wrong))
    )
    choices.update({"rfc": endorsed, **(matched(pool, endorsed) or {})})
    equal_issuance = matched(pool, choices["combined"]) or {}
    choices.update({"combined_" + arm: picks for arm, picks in equal_issuance.items()})
    measures = {arm: measure(cases, kind, picks) for arm, picks in choices.items()}
    report = {
        "observed_works": len(cases),
        "eligible_ascii_gaps": eligible,
        "high_confidence_candidates": len(pool),
        "combined_fixed_issuance_feasible": bool(equal_issuance),
        "with_other_context": sum(bool(group) for group in own),
        "with_shuffled_context": sum(bool(group) for group in wrong),
        "arms": {},
    }
    rfc_repairs = measures["rfc"][2]
    control_only = {
        name: measures[name][2] - rfc_repairs
        for name in ("local", "allocation")
        if name in measures
    }
    control_only["union"] = set().union(*control_only.values())
    for arm, (totals, exact, repairs) in measures.items():
        report["arms"][arm] = {
            "totals": totals,
            "paired_against": {
                other: paired_totals((exact, repairs), measures[other][1:])
                for other in measures
                if arm != other
            },
            "previous_control_only_repairs_recovered": {
                key: {
                    "available": len(available),
                    "recovered": len(repairs & available),
                }
                for key, available in control_only.items()
            },
        }
    private = [
        {
            "work": work,
            "id": digest(f"v1/{work}/{kind}".encode()),
            "source_sha256": digest(text.encode()),
            "context_sha256": context_digest(own[row]),
            "shuffled_work": donor,
            "shuffled_context_sha256": context_digest(wrong[row]),
            "choices": {
                arm: sorted(
                    (offset, present)
                    for index, offset, present in picks
                    if index == row
                )
                for arm, picks in choices.items()
            },
        }
        for row, (work, text, donor) in enumerate(
            zip(work_names, inputs, donor_names, strict=True)
        )
    ]
    return report, private


def gate_conditions(conditions):
    clean = conditions["clean"]["arms"]
    noisy = [conditions[arm]["arms"] for arm in ("split", "merge")]
    result = {}
    for name in ("veto", "combined"):
        checks = {
            "zero_clean_alterations": clean[name]["totals"]["works_altered"] == 0,
            "all_previous_rfc_repairs_retained": all(
                arm[name]["paired_against"]["rfc"]["repairs"]["lost"] == 0
                for arm in noisy
            ),
        }
        if name == "combined":
            checks["recover_control_only_repair_in_each_direction"] = all(
                arm[name]["previous_control_only_repairs_recovered"]["union"][
                    "recovered"
                ]
                > 0
                for arm in noisy
            )
        result[name] = {
            "criteria": checks,
            "status": "PASS" if all(checks.values()) else "FAIL",
        }
    own = [clean["combined"]["totals"]["exact"]] + [
        arm["combined"]["totals"]["exact"] for arm in noisy
    ]
    shuffled = [clean["shuffled"]["totals"]["exact"]] + [
        arm["shuffled"]["totals"]["exact"] for arm in noisy
    ]
    outcome = [a - b for a, b in zip(own, shuffled, strict=True)]
    result["same_work_attribution"] = {
        "exactness_gains": dict(zip(ARMS, outcome, strict=True)),
        "status": (
            "PASS"
            if min(outcome) >= 0 and max(outcome) > 0
            else "OPEN" if not any(outcome) else "FAIL"
        ),
    }
    return result


def load_contexts(census, cache, observed):
    contexts, sources = {}, {}
    for row in census["works_with_source_locator"]:
        if "missing" in row:
            continue
        work, pin, path = row["work"], row["commit"], row["path"]
        if (
            work in contexts
            or work not in observed
            or not re.fullmatch(r"src/epub/[A-Za-z0-9_./-]+", path)
            or ".." in PurePosixPath(path).parts
        ):
            raise ValueError("Invalid or repeated bound XHTML source")
        raw = (cache / work / pin / path).read_bytes()
        source_hash = row["objects"][path]
        if digest(raw) != source_hash:
            raise ValueError("Pinned XHTML source digest differs")
        contexts[work] = context_paragraphs(raw, row["paragraph_index"], observed[work])
        sources[work] = source_hash
    if contexts.keys() != observed.keys():
        raise ValueError("Edition context does not cover the frozen observed works")
    return contexts, sources


def run(args):
    frame = checked_json(args.frame, FRAME_SHA)
    census = checked_json(args.census, CENSUS_SHA)
    previous = checked_json(args.matched_report, MATCHED_SHA)
    if (
        previous["census_results_sha256_lf"] != CENSUS_SHA
        or census["frame_sha256_lf"] != FRAME_SHA
    ):
        raise ValueError("Inconsistent frozen study identities")
    records = {kind: [] for kind in ARMS}
    original, complement = partition(frame)
    for name, pins, directory in (
        ("original", original, args.sample_directory),
        ("complement", complement, args.complement_directory),
    ):
        part, groups, witnesses = collect(pins, directory)
        if groups != census["cohorts"][name]["groups"] or any(
            census["replay_digests"][name][key] != value
            for key, value in witnesses.items()
        ):
            raise ValueError("Original observations or coordinates differ")
        for arm in ARMS:
            records[arm].extend(part[arm])
    for cases in records.values():
        cases.sort(key=lambda case: case.work)
        if len({case.work for case in cases}) != len(cases) or len(cases) != 96:
            raise ValueError("Expected distinct works from the frozen 96-work census")
    contexts, raw_hashes = load_contexts(
        census, args.cache, {case.work: case.text for case in records["split"]}
    )
    model, protected, context, index_digest = frozen_resources(args)
    conditions, private = {}, {}
    for kind, cases in records.items():
        if any(
            letter_stream(case.text) != letter_stream(case.reference) for case in cases
        ):
            raise ValueError("Inputs disagree with gap-invariant letter stream")
        pool, endorsements, eligible = native_choices(cases, model, protected, context)
        conditions[kind], private[kind] = evaluate(
            cases,
            kind,
            pool,
            endorsements,
            eligible,
            contexts,
            previous["conditions"][kind],
        )
    if file_sha256(args.rfc_index) != index_digest:
        raise ValueError("RFC index changed during edition replay")
    bindings = {
        "frame_sha256_lf": FRAME_SHA,
        "census_sha256_lf": CENSUS_SHA,
        "original_sample_sha256_lf": SAMPLE_SHA,
        "matched_sha256_lf": MATCHED_SHA,
        "rfc_index_sha256": index_digest,
        "training_corpus_sha256": file_sha256(args.corpus),
        "prior_replay_digests": census["replay_digests"],
        "context_manifest_sha256": digest(
            json.dumps(raw_hashes, sort_keys=True, separators=(",", ":")).encode()
        ),
    }
    return (
        {
            "version": 1,
            "bindings": bindings,
            "conditions": conditions,
            "missing_by_kind": census["cohorts"]["all"]["missing_by_kind"],
            "development_gate": gate_conditions(conditions),
        },
        {"version": 1, "bindings": bindings, "conditions": private},
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    defaults = {
        "frame": ROOT / "lexinorm-standardebooks-frame.json",
        "census": ROOT / "lexinorm-clean-passage-census.json",
        "matched-report": ROOT / "lexinorm-clean-census-matched.json",
        "sample-directory": STUDY / "run",
        "complement-directory": STUDY / "complement",
        "cache": STUDY / "cache",
        "corpus": DATA / "software-context" / "corpus.jsonl",
        "data-dir": DATA,
        "rfc-index": DATA / "rfc-context" / "context.sqlite3",
    }
    for flag, default in defaults.items():
        parser.add_argument("--" + flag, type=Path, default=default)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--private-output", type=Path, required=True)
    args = parser.parse_args()
    try:
        paths = {args.output.resolve(), args.private_output.resolve()}
        if len(paths) != 2 or any(path.exists() for path in paths):
            raise ValueError("Use two distinct fresh result paths")
        summary, private = run(args)
        write_json(args.private_output, private)
        summary["private_witness_sha256"] = file_sha256(args.private_output)
        write_json(args.output, summary)
    except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as error:
        parser.exit(2, f"Edition context replay failed: {error}\n")


if __name__ == "__main__":
    main()
