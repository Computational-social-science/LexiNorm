"""Replay edition evidence and score supplied decisions against frozen references."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from xml.dom import Node, minidom

from clean_passage_census import FRAME_SHA, SAMPLE_SHA
from lexinorm_clean_work_probe import frozen_resources
from verify_clean_passage import (
    EPUB,
    HTML,
    KINDS,
    SOFTWARE_SHA,
    SVG,
    check,
    compare_source,
    contents,
    count,
    digest,
    indexed,
    planted,
    tags,
)

LEFT = re.compile(r"[a-zA-Z]+\Z")
RIGHT = re.compile(r"[a-zA-Z]+")
PAIR = re.compile(r"(?<![A-Za-z])(?=([A-Za-z]+) ([A-Za-z]+)(?![A-Za-z]))")
CENSUS = "1a963de4911a4325ee0ac897550be6a630ea13a1efd34b8d80a4b41b130ce606"
MATCHED = "45c1057f6247f33346f20d0f7e03faa6f59a70c6e7bf14c08b3d711335cfe7c4"


def letters(text):
    return re.sub(r"[^a-zA-Z]", "", text).lower()


def get_paragraphs(page, ordinal, target):
    document = minidom.parseString(page)
    paragraphs = document.getElementsByTagNameNS(HTML, "p")
    selected = " ".join(contents(paragraphs[ordinal]).split())
    check(selected == target, "Context target locator differs")
    kept = {}
    for position, paragraph in enumerate(paragraphs):
        if position == ordinal:
            continue
        ancestor = paragraph
        while ancestor.nodeType == Node.ELEMENT_NODE and "bodymatter" not in tags(
            ancestor
        ):
            ancestor = ancestor.parentNode
        if ancestor.nodeType != Node.ELEMENT_NODE:
            continue
        excluded = any(
            (element.namespaceURI, element.localName)
            in {(HTML, "img"), (HTML, "br"), (SVG, "svg")}
            or "noteref" in element.getAttributeNS(EPUB, "type").split()
            for element in (paragraph, *paragraph.getElementsByTagName("*"))
        )
        if not excluded:
            text = " ".join(contents(paragraph).split())
            if text and letters(target) not in letters(text):
                kept.setdefault(text.casefold(), text)
    return kept


def text_digest(paragraphs):
    return digest(
        json.dumps(
            sorted(paragraphs), ensure_ascii=False, separators=(",", ":")
        ).encode()
    )


def frequencies(paragraphs):
    closed, opened = Counter(), Counter()
    for original in paragraphs.values():
        closed.update(set(word.lower() for word in RIGHT.findall(original)))
        opened.update(
            set(tuple(word.lower() for word in pair) for pair in PAIR.findall(original))
        )
    return closed, opened


def favor(text, offset, present, counts):
    left = LEFT.search(text[:offset]).group().lower()
    right = RIGHT.match(text[offset + int(present) :]).group().lower()
    closed, opened = counts[0][left + right], counts[1][(left, right)]
    original, changed = (opened, closed) if present else (closed, opened)
    if original >= 2 and original > changed:
        return -1
    if changed >= 2 and changed > original:
        return 1
    return 0


def apply_rule(text, pool, baseline, paragraph_counts, *, additions):
    choices = []
    for offset, present in pool:
        preference = favor(text, offset, present, paragraph_counts)
        if ((offset, present) in baseline and preference != -1) or (
            additions and preference == 1
        ):
            choices.append((offset, present))
    return sorted(choices)


def dataset(sample, complement, cache, census):
    records = {}
    rows = {kind: {} for kind in KINDS}
    all_locators = {}
    for cohort, directory in (("original", sample), ("complement", complement)):
        bound = census["replay_digests"][cohort]
        raw = (directory / "input.jsonl").read_bytes()
        check(digest(raw) == bound["input_sha256"], "Prior blind input changed")
        observation = indexed([json.loads(line) for line in raw.splitlines()])
        raw = (directory / "prediction.json").read_bytes()
        check(
            digest(raw) == bound["private_predictions_sha256"],
            "Prior predictions changed",
        )
        previous = indexed(json.loads(raw)["rows"])
        locators = json.loads((directory / "locators.json").read_bytes())
        for locator in locators:
            work = locator["work"]
            check(work not in all_locators, "Work repeats across batches")
            all_locators[work] = (cohort, locator["commit"])
            clean = compare_source(cache, locator)
            if clean is None:
                continue
            path = cache / work / locator["commit"] / locator["path"]
            raw = path.read_bytes()
            source_hash = digest(raw)
            check(
                source_hash == locator["objects"][locator["path"]],
                "Context source changed",
            )
            paragraphs = get_paragraphs(raw, locator["paragraph_index"], clean)
            records[work] = (clean, paragraphs, source_hash)
            for kind in KINDS:
                observed, target = planted(work, clean, kind)
                row_id = digest(f"v1/{work}/{kind}".encode())
                check(observed == observation[row_id]["text"], "Planted input mismatch")
                baseline = [tuple(edit) for edit in previous[row_id]["edits"]]
                rows[kind][work] = (row_id, observed, target, baseline)
    check(
        all_locators
        == {
            entry["work"]: (entry["partition"], entry["commit"])
            for entry in census["works_with_source_locator"]
        }
        and len(records) == census["cohorts"]["all"]["observed"],
        "Roster or frozen cohort differs",
    )
    return records, rows


def matches(pool, baseline):
    if not baseline:
        return None
    by_work = Counter(work for work, _, _ in pool)
    count_by_group = Counter(by_work[work] == 1 for work, _, _ in baseline)
    grouped = {
        group: [item for item in pool if (by_work[item[0]] == 1) == group]
        for group in (False, True)
    }
    return pool[: len(baseline)], [
        item
        for group, items in grouped.items()
        for item in items[: count_by_group[group]]
    ]


def reconstruct(records, rows, model, protected):
    works = sorted(records)
    contexts = {}
    for work, donor in zip(works, works[1:] + works[:1], strict=True):
        target, own, _ = records[work]
        _, donor_context, _ = records[donor]
        wrong = {
            key: paragraph
            for key, paragraph in donor_context.items()
            if letters(target) not in letters(paragraph)
        }
        contexts[work] = (
            text_digest(own),
            frequencies(own),
            donor,
            text_digest(wrong),
            frequencies(wrong),
        )
    reconstructed = {}
    for kind, cases in rows.items():
        pool, baseline, combined = [], [], []
        decisions = {}
        eligible = 0
        for order, work in enumerate(works):
            row_id, text, _, saved = cases[work]
            own_hash, own_counts, donor, wrong_hash, wrong_counts = contexts[work]
            ranked = list(model.rank(text, protected(text)))
            eligible += len(ranked)
            native = [(g.offset, g.present) for g in ranked if g.high_confidence]
            check(set(saved) <= set(native), "Baseline action outside strong pool")
            choices = {
                "rfc": sorted(saved),
                "veto": apply_rule(text, native, saved, own_counts, additions=False),
                "combined": apply_rule(text, native, saved, own_counts, additions=True),
                "shuffled": apply_rule(
                    text, native, saved, wrong_counts, additions=True
                ),
            }
            for gap in ranked:
                if gap.high_confidence:
                    pool.append((gap.rank_key(order), (work, gap.offset, gap.present)))
            baseline.extend((work, *edge) for edge in saved)
            combined.extend((work, *edge) for edge in choices["combined"])
            decisions[work] = {
                "work": work,
                "id": row_id,
                "source_sha256": digest(text.encode()),
                "context_sha256": own_hash,
                "shuffled_work": donor,
                "shuffled_context_sha256": wrong_hash,
                "choices": choices,
            }
        ranked_pool = [item for _, item in sorted(pool)]
        for prefix, issued in (("", baseline), ("combined_", combined)):
            controls = matches(ranked_pool, issued)
            if controls is None:
                continue
            for label, edits in zip(("local", "allocation"), controls, strict=True):
                for work in works:
                    decisions[work]["choices"][prefix + label] = sorted(
                        (offset, present)
                        for row, offset, present in edits
                        if row == work
                    )
        reconstructed[kind] = (
            list(decisions.values()),
            eligible,
            len(pool),
            sum(bool(records[work][1]) for work in works),
            sum(contexts[work][3] != text_digest({}) for work in works),
        )
    return reconstructed


def score(records, cases, decisions, kind):
    totals = {}
    exact_works = {}
    for entry in decisions:
        work = entry["work"]
        clean = records[work][0]
        _, observed, target, _ = cases[work]
        for arm, edits in entry["choices"].items():
            result = count(observed, clean, target, edits)
            totals.setdefault(arm, Counter()).update(result)
            exact_works.setdefault(arm, set())
            if result["exact"]:
                exact_works[arm].add(work)
    control_only = {
        arm: exact_works[arm] - exact_works["rfc"] if kind != "clean" else set()
        for arm in ("local", "allocation")
        if arm in exact_works
    }
    control_only["union"] = set().union(*control_only.values())
    output = {}
    for arm, exact in exact_works.items():
        paired = {}
        for other, previous in exact_works.items():
            if other != arm:
                metrics = {
                    "retained": len(exact & previous),
                    "gained": len(exact - previous),
                    "lost": len(previous - exact),
                }
                paired[other] = {
                    "exact": metrics,
                    "repairs": (
                        dict.fromkeys(metrics, 0) if kind == "clean" else metrics
                    ),
                }
        output[arm] = {
            "totals": {
                **totals[arm],
                "gaps_restored": totals[arm]["target_selected"],
                "correct_gaps_damaged": totals[arm]["off_target_edits"],
            },
            "paired_against": paired,
            "previous_control_only_repairs_recovered": {
                key: {"available": len(available), "recovered": len(exact & available)}
                for key, available in control_only.items()
            },
        }
    return output


def frozen(path, expected):
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    check(digest(raw) == expected, f"{path.name} digest differs")
    return json.loads(raw)


def gates(results):
    clean = results["clean"]
    noisy = [results["split"], results["merge"]]
    expected = {}
    for arm in ("combined", "veto"):
        criteria = {
            "zero_clean_alterations": clean[arm]["totals"]["works_altered"] == 0,
            "all_previous_rfc_repairs_retained": not any(
                group[arm]["paired_against"]["rfc"]["repairs"]["lost"]
                for group in noisy
            ),
        }
        if arm == "combined":
            criteria["recover_control_only_repair_in_each_direction"] = all(
                group[arm]["previous_control_only_repairs_recovered"]["union"][
                    "recovered"
                ]
                for group in noisy
            )
        expected[arm] = {
            "status": "PASS" if all(criteria.values()) else "FAIL",
            "criteria": criteria,
        }
    gains = {
        kind: arms["combined"]["totals"]["exact"] - arms["shuffled"]["totals"]["exact"]
        for kind, arms in results.items()
    }
    if any(delta < 0 for delta in gains.values()):
        attribution = "FAIL"
    elif any(delta > 0 for delta in gains.values()):
        attribution = "PASS"
    else:
        attribution = "OPEN"
    expected["same_work_attribution"] = {
        "status": attribution,
        "exactness_gains": gains,
    }
    return expected


def verify(args):
    frame = frozen(args.frame, FRAME_SHA)
    census = frozen(args.census, CENSUS)
    matched = frozen(args.matched_report, MATCHED)
    check(
        census["frame_sha256_lf"] == FRAME_SHA
        and census["original_sample_result_sha256_lf"] == SAMPLE_SHA
        and matched["census_results_sha256_lf"] == CENSUS
        and frame["repository_revision_manifest"]["unit_count"] == 99,
        "Frozen provenance differs",
    )
    records, rows = dataset(
        args.sample_directory, args.complement_directory, args.cache, census
    )
    model, protected, _, index_digest = frozen_resources(args)
    private_raw = args.private_witness.read_bytes()
    private = json.loads(private_raw)
    public_raw = args.report.read_bytes()
    public = json.loads(public_raw)
    binds = {
        "frame_sha256_lf": FRAME_SHA,
        "census_sha256_lf": CENSUS,
        "original_sample_sha256_lf": SAMPLE_SHA,
        "matched_sha256_lf": MATCHED,
        "rfc_index_sha256": index_digest,
        "training_corpus_sha256": SOFTWARE_SHA,
        "prior_replay_digests": census["replay_digests"],
        "context_manifest_sha256": digest(
            json.dumps(
                {work: rec[2] for work, rec in records.items()},
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ),
    }
    check(
        public["bindings"] == binds == private["bindings"]
        and public["version"] == private["version"] == 1
        and public["private_witness_sha256"] == digest(private_raw),
        "Experiment witness provenance differs",
    )
    rebuilt = reconstruct(records, rows, model, protected)
    results = {}
    for kind, (decisions, eligible, strong, own, wrong) in rebuilt.items():
        check(
            json.loads(json.dumps(decisions)) == private["conditions"][kind],
            f"Coordinate or source evidence differs on {kind}",
        )
        arms = score(records, rows[kind], decisions, kind)
        decision = public["conditions"][kind]
        expected = {
            "observed_works": len(records),
            "eligible_ascii_gaps": eligible,
            "high_confidence_candidates": strong,
            "combined_fixed_issuance_feasible": "combined_local" in arms,
            "with_other_context": own,
            "with_shuffled_context": wrong,
            "arms": arms,
        }
        check(expected == decision, f"Outcome counts differ on {kind}")
        prior = matched["conditions"][kind]
        check(
            arms["rfc"]["totals"] == prior["endorsement"]
            and all(
                arms[arm]["totals"] == counts["totals"]
                for arm, counts in (prior["controls"] or {}).items()
            ),
            f"Prior matched outcomes differ on {kind}",
        )
        results[kind] = arms
    gate = gates(results)
    check(
        public["development_gate"] == gate
        and public["missing_by_kind"] == census["cohorts"]["all"]["missing_by_kind"],
        "Registered decision or missingness differs",
    )
    check(digest(args.rfc_index.read_bytes()) == index_digest, "RFC index changed")
    return {
        "version": 1,
        "verified_works": len(records),
        "verified_outcomes": len(records) * len(KINDS),
        "private_witness_sha256": digest(private_raw),
        "report_sha256_lf": digest(public_raw.replace(b"\r\n", b"\n")),
        "context_manifest_sha256": binds["context_manifest_sha256"],
        "development_gate": gate,
        "totals": {
            kind: {arm: counts["totals"] for arm, counts in arms.items()}
            for kind, arms in results.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    repo = Path(__file__).resolve().parents[1]
    data = repo / ".local-data"
    study = data / "clean-passage-v1"
    for flag, default in (
        ("frame", repo / "validation/lexinorm-standardebooks-frame.json"),
        ("census", repo / "validation/lexinorm-clean-passage-census.json"),
        ("matched-report", repo / "validation/lexinorm-clean-census-matched.json"),
        ("sample-directory", study / "run"),
        ("complement-directory", study / "complement"),
        ("cache", study / "cache"),
        ("corpus", data / "software-context/corpus.jsonl"),
        ("data-dir", data),
        ("rfc-index", data / "rfc-context/context.sqlite3"),
    ):
        parser.add_argument("--" + flag, type=Path, default=default)
    for flag in ("report", "private-witness", "output"):
        parser.add_argument("--" + flag, type=Path, required=True)
    args = parser.parse_args()
    try:
        verification = verify(args)
        with args.output.open("x", encoding="utf-8", newline="\n") as dest:
            dest.write(json.dumps(verification, indent=2, sort_keys=True) + "\n")
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(2, f"Independent edition context verification failed: {error}\n")


if __name__ == "__main__":
    main()
