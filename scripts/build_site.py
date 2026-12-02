"""Build the local LexiNorm site from its checked-in research evidence."""

import argparse
import hashlib
import json
import re
import sys
from base64 import b64encode
from collections import Counter
from html import escape
from importlib.util import module_from_spec, spec_from_file_location
from math import comb
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path("dist/lexinorm-site")
PLAN = Path("LexiNorm-Research-Plan.md")
PROTOCOL = Path("validation/PROTOCOL.md")
RESULTS = Path("validation/holbrook-v2-results.json")
DOWNLOADS = (
    PLAN,
    PROTOCOL,
    RESULTS,
    Path("validation/RESULTS.md"),
    Path("validation/SpellingMigration.lean"),
    Path("validation/spelling_migration.py"),
)
JOIN_RESULT = Path("validation/lexinorm-join-results.json")
JOIN_PROTOCOL = Path("validation/LEXINORM-JOIN-PROTOCOL.md")
JOIN_DOWNLOADS = (
    JOIN_RESULT,
    JOIN_PROTOCOL,
    Path("validation/LEXINORM-JOIN-RESULTS.md"),
    Path("validation/lexinorm_join.py"),
    Path("validation/lexinorm-join-reservation.json"),
    Path("validation/JoinReachability.lean"),
)
JOIN_ARMS = ("historical", "current", "join")
JOIN_KINDS = ("ordinary", "split", "merge")
BOUNDARY_ARMS = ("historical", "lightweight", "join", "candidate")
BOUNDARY_RESULT = Path("validation/lexinorm-boundary-results.json")
BOUNDARY_PROTOCOL = Path("validation/LEXINORM-BOUNDARY-PROTOCOL.md")
BOUNDARY_WORK = Path("validation/lexinorm-boundary-work.json")
BOUNDARY_REPORT = Path("validation/LEXINORM-BOUNDARY-RESULTS.md")
BOUNDARY_DOWNLOADS = (
    BOUNDARY_RESULT,
    BOUNDARY_PROTOCOL,
    BOUNDARY_REPORT,
    Path("validation/lexinorm_boundary.py"),
    Path("validation/lexinorm-boundary-reservation.json"),
    Path("validation/BoundaryReachability.lean"),
)
COMPOUND_RESULT = Path("validation/lexinorm-compound-results.json")
COMPOUND_REPORT = Path("validation/LEXINORM-COMPOUND-RESULTS.md")
PAIRED_PROTOCOL = Path("validation/LEXINORM-PAIRED-PROTOCOL.md")
DECISION_REVIEW = Path("validation/LEXINORM-DECISION-REVIEW.md")
DICTIONARY_REPLAY = Path("validation/LEXINORM-DICTIONARY-REPLAY.md")
INTAKE_STATUS = Path("validation/lexinorm-paired-intake-status.json")
INTAKE_V4_REPORT = Path("validation/LEXINORM-INTAKE-V4.md")
INTAKE_V5_REPORT = Path("validation/LEXINORM-INTAKE-V5.md")
INTAKE_EXTENSION = Path("validation/extend_review_intake.py")
COMMIT_ORACLE_PROTOCOL = Path("validation/LEXINORM-COMMIT-ORACLE-PROTOCOL.md")
COMMIT_ORACLE_REPORT = Path("validation/LEXINORM-COMMIT-ORACLE-RESULTS.md")
COMMIT_ORACLE_RESULT = Path("validation/lexinorm-commit-oracle-results.json")
PROBLEM_SETUP = Path("validation/LEXINORM-PROBLEM-SETUP.md")
SILVER_PROTOCOL = Path("validation/LEXINORM-SILVER-PROTOCOL.md")
SIM_FEASIBILITY = Path("validation/LEXINORM-SIM-FEASIBILITY.md")
SIM_SOURCE = Path("validation/LEXINORM-CRSI-SOURCE.md")
SIM_SEED = Path("validation/lexinorm-sim-development.json")
SIM_PLAN = Path("validation/lexinorm-sim-ranked-gap-plan.json")
SIM_SELECTION = Path("validation/lexinorm-sim-ranked-gap-selection.json")
SIM_CLI = Path("validation/lexinorm_sim.py")
RANKED_GAP_PROTOCOL = Path("validation/LEXINORM-RANKED-GAPS-PROTOCOL.md")
RANKED_GAP_REPORT = Path("validation/LEXINORM-RANKED-GAPS-RESULTS.md")
RANKED_GAP_DEVELOPMENT = Path("validation/lexinorm-ranked-gaps-development.json")
RANKED_GAP_ICDAR = Path("validation/lexinorm-icdar-ranked-gaps.json")
LINE_EVIDENCE_RESULT = Path("validation/lexinorm-line-evidence-results.json")
RFC_GAP_RESULT = Path("validation/lexinorm-rfc-gap-selection-results.json")
RFC_GAP_PROTOCOL = Path("validation/LEXINORM-RFC-GAP-PROTOCOL.md")
RFC_GAP_REPORT = Path("validation/LEXINORM-RFC-GAP-RESULTS.md")
RFC_GAP_OVERLAP = Path("validation/lexinorm-rfc-gap-overlap.json")
CLEAN_PASSAGE_RESULT = Path("validation/lexinorm-clean-passage-results.json")
CLEAN_PASSAGE_REPORT = Path("validation/LEXINORM-CLEAN-PASSAGE-RESULTS.md")
CLEAN_PASSAGE_PROTOCOL = Path("validation/LEXINORM-CLEAN-PASSAGE-PROTOCOL.md")
CLEAN_CENSUS_RESULT = Path("validation/lexinorm-clean-passage-census.json")
CLEAN_CENSUS_REPORT = Path("validation/LEXINORM-CLEAN-CENSUS-RESULTS.md")
EDITION_CONTEXT_PROTOCOL = Path("validation/LEXINORM-EDITION-CONTEXT-PROTOCOL.md")
EDITION_CONTEXT_REPORT = Path("validation/LEXINORM-EDITION-CONTEXT-RESULTS.md")
EDITION_CONTEXT_RESULT = Path("validation/lexinorm-edition-context-results.json")
EDITION_CONTEXT_VERIFICATION = Path(
    "validation/lexinorm-edition-context-verification.json"
)
BOUNDARY_EVIDENCE_REPORT = Path("validation/LEXINORM-BOUNDARY-EVIDENCE-RESULTS.md")
EDITION_VOTES_PROTOCOL = Path("validation/LEXINORM-VOTE-DIAGNOSIS-PROTOCOL.md")
EDITION_VOTES_RESULT = Path("validation/lexinorm-edition-votes.json")
EDITION_VOTES_VERIFICATION = Path("validation/lexinorm-edition-votes-verification.json")
ICDAR_ENDORSEMENT_PROTOCOL = Path("validation/LEXINORM-ICDAR-ENDORSEMENT-PROTOCOL.md")
ICDAR_ENDORSEMENT_RESULT = Path("validation/lexinorm-icdar-endorsement.json")
ICDAR_ENDORSEMENT_VERIFICATION = Path(
    "validation/lexinorm-icdar-endorsement-verification.json"
)
READABLE_DISTANCE_PROTOCOL = Path("validation/LEXINORM-READABLE-DISTANCE-PROTOCOL.md")
READABLE_DISTANCE_RESULT = Path("validation/lexinorm-icdar-readable-distance.json")
READABLE_DISTANCE_VERIFICATION = Path(
    "validation/lexinorm-icdar-readable-distance-verification.json"
)
CONTEXT_GUARD_PROTOCOL = Path("validation/LEXINORM-CONTEXT-GUARD-PROTOCOL.md")
CONTEXT_GUARD_PROOF = Path("validation/ContextGuard.lean")
CONTEXT_GUARD_RESULT = Path("validation/lexinorm-icdar-context-guard.json")
CONTEXT_GUARD_VERIFICATION = Path(
    "validation/lexinorm-icdar-context-guard-verification.json"
)
CONTEXT_FRONTIER_RESULT = Path("validation/lexinorm-context-frontier.json")
CONTEXT_FRONTIER_VERIFICATION = Path(
    "validation/lexinorm-context-frontier-verification.json"
)
CONTEXT_GUARD_FILES = (
    CONTEXT_GUARD_RESULT,
    CONTEXT_GUARD_VERIFICATION,
    CONTEXT_FRONTIER_RESULT,
    CONTEXT_FRONTIER_VERIFICATION,
)
BLN600_FRAME = Path("validation/lexinorm-bln600-frame.json")
BLN600_FRAME_REPORT = Path("validation/LEXINORM-BLN600-FRAME.md")
SPACING_DEVELOPMENT = Path("validation/lexinorm-acl-spacing-factorial-development.json")
SPACING_TEST = Path("validation/lexinorm-acl-spacing-factorial-test.json")
SPACING_REPORT = Path("validation/LEXINORM-SPACING-FACTORIAL-RESULTS.md")
SPACING_PROTOCOL = Path("validation/LEXINORM-SPACING-FACTORIAL-PROTOCOL.md")
CEILING_RESULT = Path("validation/lexinorm-candidate-ceiling-results.json")
CEILING_REPORT = Path("validation/LEXINORM-CANDIDATE-CEILING-RESULTS.md")
AJMC_SPAN_PROTOCOL = Path("validation/LEXINORM-ENTITY-SPAN-PROTOCOL.md")
AJMC_SPAN_REPORT = Path("validation/LEXINORM-ENTITY-SPAN-RESULTS.md")
AJMC_SPAN_RESULT = Path("validation/lexinorm-ajmc-span-location.json")
AJMC_SPAN_VERIFICATION = Path("validation/lexinorm-ajmc-span-verification.json")
AJMC_ENTITY_CHECKER = Path("validation/lexinorm-ajmc-entity-checker.json")
AJMC_MAPPING = Path("validation/lexinorm-ajmc-mapping.json")
AJMC_PERSON_ATTRITION = Path("validation/lexinorm-ajmc-person-attrition.json")
AJMC_PHYSICAL_INTERVALS = Path("validation/lexinorm-ajmc-physical-intervals.json")
AJMC_CONTEXT_PROTOCOL = Path("validation/LEXINORM-ENTITY-CONTEXT-PROTOCOL.md")
AJMC_CONTEXT_REPORT = Path("validation/LEXINORM-ENTITY-CONTEXT-RESULTS.md")
AJMC_DEV_PAGES = Path("validation/lexinorm-ajmc-dev-pages.json")
AJMC_CONTEXT_RESULT = Path("validation/lexinorm-ajmc-context.json")
AJMC_CONTEXT_REVIEW = Path("validation/lexinorm-ajmc-context-review.json")
AJMC_DEV_PERSON_REFERENCE = Path("validation/lexinorm-ajmc-dev-person-reference.json")
AJMC_DEV_COORDINATE_CHECK = Path("validation/lexinorm-ajmc-dev-coordinate-check.json")
AJMC_BOUNDARY_PROTOCOL = Path("validation/LEXINORM-ENTITY-BOUNDARY-PROTOCOL.md")
AJMC_BOUNDARY_RESULT = Path("validation/lexinorm-ajmc-boundary-results.json")
AJMC_RIGHT_REFERENCE = Path("validation/lexinorm-ajmc-right-person-reference.json")
AJMC_LINE_ORDER = Path("validation/LEXINORM-ENTITY-LINE-ORDER.md")
GAZETTE_REPORT = Path("validation/LEXINORM-HIPE-ISSUE-LINK.md")
GAZETTE_FIRST = (
    Path("validation/lexinorm-hipe-1790-person-results.json"),
    Path("validation/lexinorm-hipe-1790-person-reference.json"),
    Path("validation/lexinorm-hipe-1790-source-link.json"),
    "sn83030483-1790-03-03-a-i0001",
    "1",
    0,
)
GAZETTE_SECOND = (
    Path("validation/lexinorm-hipe-march31-person-results.json"),
    Path("validation/lexinorm-hipe-march31-person-reference.json"),
    Path("validation/lexinorm-hipe-march31-source-link.json"),
    "sn83030483-1790-03-31-a-i0004",
    "4",
    1,
)
GAZETTE_REPLAY = Path("validation/hipe_person_study.py")
GAZETTE_SCAN = Path("validation/figures/gazette/1790-03-31-signatures.png")
GAZETTE_SCAN_SHA256 = "73467f2068a39b19d59c1513dc2794c0267d1e01eccdc553e81101ee935e3b48"
GAZETTE_PAGE_SHA256 = "64ba2f9c38ab3a13ea86c6b9eae9aacb78756131631b343c96c315050e136664"
GAZETTE_BBOX = [587, 2284, 556, 38]
CROSS_TITLE_ROOT = Path("validation/hipe-cross-title")
CROSS_TITLE_RESULT = Path("validation/lexinorm-hipe-cross-title-results.json")
CROSS_TITLE_PROTOCOL = Path("validation/LEXINORM-HIPE-CROSS-TITLE.md")
CROSS_TITLE_FRAME = CROSS_TITLE_ROOT / "frame.json"
CROSS_TITLE_LINEAGE = CROSS_TITLE_ROOT / "lineage.json"
CROSS_TITLE_CROP_FRAME = CROSS_TITLE_ROOT / "crop-frame.json"
CROSS_TITLE_CROP_READER = CROSS_TITLE_ROOT / "reader-C.json"
CROSS_TITLE_CROP_ARCHIVE = CROSS_TITLE_ROOT / "crops.zip"
CROSS_TITLE_CROP_RESULT = Path("validation/lexinorm-hipe-crop-results.json")
CROSS_TITLE_AUTHORITY = Path("validation/LEXINORM-HIPE-AUTHORITY-LEAD.md")
CROSS_TITLE_CROP_SHA256 = (
    "b77137e6b97727f7cd01e5dab7bc4df47968c537b50ce587a1fd16bbb364decc"
)
CROSS_TITLE_ARCHIVE_SHA256 = (
    "268db062776b23d87d9199cd3b15fdbd0996dd26202e68029c69e0bae23f2569"
)
CROSS_TITLE_BLOB = "374234193af3e4583c1ad18ed25c52dfbd07633a"
CROSS_TITLES = (
    (
        "sn84026272",
        "sn84026272-1800-07-26-a-i0003",
        "3",
        "1800-07-26",
        "Gazette of the United States",
    ),
    (
        "sn82014385",
        "sn82014385-1810-01-17-a-i0004",
        "4",
        "1810-01-17",
        "Delaware Gazette",
    ),
)
CROSS_TITLE_SCAN = Path("validation/figures/gazette/1810-01-17-board.png")
CROSS_TITLE_SCAN_SHA256 = (
    "57c8ddb0f84e94dfdbe49f5b33752e2d4ce05945e94cd9db25640e907c40b26b"
)
CROSS_TITLE_SCAN_IMAGE_SHA256 = (
    "164497d826904c4fdbc056f4aee3e5676e52c47dcd9b0eec65092409590a3b9a"
)
GAZETTE_ARMS = (
    ("copy", "Unchanged input"),
    ("checker", "Frozen default checker"),
    ("last_word", "Last lexical token"),
)
AJMC_ILLUSTRATIONS = {
    Path("validation/figures/ajmc/sophoclesplaysa05campgoog_0014_13.png"): (
        "81edc098458576baf788b58d0cc025660a8d9a50",
        2402,
    ),
    Path("validation/figures/ajmc/sophoclesplaysa05campgoog_0014_25.png"): (
        "1cce4ef457cc73a9976ebd7da6ccebc039fc0bba",
        2274,
    ),
}
BINARY_DOWNLOADS = (
    *AJMC_ILLUSTRATIONS,
    GAZETTE_SCAN,
    CROSS_TITLE_SCAN,
    CROSS_TITLE_CROP_ARCHIVE,
    CROSS_TITLE_ROOT / "issue-manifests.zip",
)
OPTIONAL_DOWNLOADS = (
    COMPOUND_RESULT,
    COMPOUND_REPORT,
    PAIRED_PROTOCOL,
    DECISION_REVIEW,
    Path("validation/lexinorm-decision-review-smoke.json"),
    DICTIONARY_REPLAY,
    INTAKE_STATUS,
    INTAKE_V4_REPORT,
    INTAKE_V5_REPORT,
    INTAKE_EXTENSION,
    COMMIT_ORACLE_PROTOCOL,
    COMMIT_ORACLE_REPORT,
    COMMIT_ORACLE_RESULT,
    PROBLEM_SETUP,
    Path("validation/LEXINORM-NATURAL-SPACING-SOURCE.md"),
    Path("validation/LEXINORM-LEXICON-HISTORY-SOURCE.md"),
    Path("validation/LEXINORM-ENTITY-REFERENCE-SOURCE.md"),
    Path("validation/lexinorm-ajmc-train-pages.json"),
    AJMC_SPAN_PROTOCOL,
    AJMC_SPAN_REPORT,
    AJMC_SPAN_RESULT,
    AJMC_SPAN_VERIFICATION,
    AJMC_ENTITY_CHECKER,
    AJMC_MAPPING,
    AJMC_PERSON_ATTRITION,
    AJMC_PHYSICAL_INTERVALS,
    AJMC_CONTEXT_PROTOCOL,
    AJMC_CONTEXT_REPORT,
    AJMC_DEV_PAGES,
    AJMC_CONTEXT_RESULT,
    AJMC_CONTEXT_REVIEW,
    AJMC_DEV_PERSON_REFERENCE,
    AJMC_DEV_COORDINATE_CHECK,
    AJMC_BOUNDARY_PROTOCOL,
    AJMC_BOUNDARY_RESULT,
    AJMC_RIGHT_REFERENCE,
    AJMC_LINE_ORDER,
    GAZETTE_REPORT,
    *GAZETTE_FIRST[:3],
    *GAZETTE_SECOND[:3],
    GAZETTE_REPLAY,
    CROSS_TITLE_RESULT,
    CROSS_TITLE_PROTOCOL,
    CROSS_TITLE_FRAME,
    CROSS_TITLE_LINEAGE,
    CROSS_TITLE_CROP_FRAME,
    CROSS_TITLE_CROP_READER,
    CROSS_TITLE_CROP_RESULT,
    CROSS_TITLE_AUTHORITY,
    *(
        CROSS_TITLE_ROOT / f"{item}-{filename}.json"
        for _, item, _, _, _ in CROSS_TITLES
        for filename in ("link", "reader-A", "reader-B")
    ),
    CROSS_TITLE_ROOT / "sn82014385-1810-01-17-a-i0004-reader-B-submitted.json",
    *BINARY_DOWNLOADS,
    SILVER_PROTOCOL,
    SIM_FEASIBILITY,
    SIM_SOURCE,
    SIM_SEED,
    SIM_PLAN,
    SIM_SELECTION,
    SIM_CLI,
    RANKED_GAP_PROTOCOL,
    RANKED_GAP_REPORT,
    Path("validation/LEXINORM-LINE-EVIDENCE-PROTOCOL.md"),
    Path("validation/LEXINORM-LINE-EVIDENCE-RESULTS.md"),
    RFC_GAP_PROTOCOL,
    RFC_GAP_REPORT,
    RFC_GAP_OVERLAP,
    CLEAN_PASSAGE_REPORT,
    CLEAN_PASSAGE_PROTOCOL,
    CLEAN_CENSUS_REPORT,
    EDITION_CONTEXT_PROTOCOL,
    EDITION_CONTEXT_REPORT,
    EDITION_CONTEXT_RESULT,
    EDITION_CONTEXT_VERIFICATION,
    BOUNDARY_EVIDENCE_REPORT,
    EDITION_VOTES_PROTOCOL,
    EDITION_VOTES_RESULT,
    EDITION_VOTES_VERIFICATION,
    ICDAR_ENDORSEMENT_PROTOCOL,
    ICDAR_ENDORSEMENT_RESULT,
    ICDAR_ENDORSEMENT_VERIFICATION,
    READABLE_DISTANCE_PROTOCOL,
    READABLE_DISTANCE_RESULT,
    READABLE_DISTANCE_VERIFICATION,
    CONTEXT_GUARD_PROTOCOL,
    CONTEXT_GUARD_PROOF,
    *CONTEXT_GUARD_FILES,
    BLN600_FRAME,
    BLN600_FRAME_REPORT,
    Path("validation/LEXINORM-CLEAN-CENSUS-PROTOCOL.md"),
    Path("validation/LEXINORM-EDITVETO-SOURCE.md"),
    Path("validation/lexinorm-clean-passage-ceiling.json"),
    Path("validation/lexinorm-clean-passage-verification.json"),
    Path("validation/lexinorm-clean-census-verification.json"),
    Path("validation/lexinorm-clean-census-matched.json"),
    Path("validation/lexinorm-standardebooks-frame.json"),
    Path("validation/lexinorm_clean_risk.py"),
    Path("validation/CleanRiskResolution.lean"),
    Path("validation/RfcGapAllocation.lean"),
    Path("validation/diagnose_rfc_discordance.py"),
    Path("validation/LEXINORM-RFC-ABSTENTION-PROTOCOL.md"),
    Path("validation/lexinorm-rfc-abstention-results.json"),
    Path("validation/lexinorm-rfc-discordance.json"),
    Path("validation/lexinorm-impresso-ocr-reservation.json"),
    SPACING_DEVELOPMENT,
    SPACING_TEST,
    SPACING_REPORT,
    SPACING_PROTOCOL,
    CEILING_RESULT,
    CEILING_REPORT,
    Path("validation/LEXINORM-CANDIDATE-CEILING-PROTOCOL.md"),
    Path("validation/CandidateCeiling.lean"),
    Path("validation/lexinorm_candidate_ceiling.py"),
    Path("validation/verify_candidate_ceiling.py"),
    Path("validation/audit_candidate_stream.py"),
    Path("validation/lexinorm-icdar-english-reservation.json"),
    Path("validation/LEXINORM-HIPE-2026-SOURCE.md"),
    Path("validation/lexinorm-acl-development-reservation.json"),
    Path("validation/PairedBoundaryGate.lean"),
    Path("validation/CompoundProtection.lean"),
    Path("validation/verify_spacing_factorial.py"),
    Path("validation/lexinorm_spacing_factorial.py"),
    Path("validation/lexinorm_acl_test_factorial.py"),
    Path("validation/LEXINORM-SOFTWARE-CONTEXT-RESULTS.md"),
    Path("validation/lexinorm-context-development-results.json"),
    Path("validation/LEXINORM-CONTEXT-DEVELOPMENT.md"),
)
CONTEXT_RESULT = Path("validation/lexinorm-context-development-results.json")
CONTEXT_REPORT = Path("validation/LEXINORM-CONTEXT-DEVELOPMENT.md")
RFC_CONTEXT_RESULT = Path("validation/lexinorm-rfc-context-results.json")
RFC_CONTEXT_PROTOCOL = Path("validation/LEXINORM-RFC-CONTEXT-PROTOCOL.md")
RFC_CONTEXT_VERSION = "lexinorm-rfc-context-development-v1"
SOFTWARE_CONTEXT_RESULT = Path("validation/lexinorm-software-context-results.json")
ACL_SOFTWARE_RESULT = Path("validation/lexinorm-acl-software-results.json")
SOFTWARE_CONTEXT_PROTOCOL = Path("validation/LEXINORM-SOFTWARE-CONTEXT-PROTOCOL.md")
GITHUB_BLOB = "https://github.com/Computational-social-science/LexiNorm/blob/main/"
ASSETS = tuple(
    map(Path, ("site.css", "pipeline.css", "monitor.js", "replay-explorer.js"))
)
EXPLORER_TEMPLATE = Path("site/replay-explorer.html")
SECTIONS = ("Research question", "Method at a glance", "Scope", "Next milestone")
METRICS = (
    ("typo_exact", "Exact correction", "At least as many as historical"),
    ("clean_changed", "Changes to corrected text", "At most as many as historical"),
    ("boundary_exact", "Exact boundary correction", "At least as many as historical"),
)
LABELS = {
    "pass": "Matching reference",
    "wrong_ordinary": "Wrong ordinary correction",
    "false_edit": "False edit",
    "name_edit": "Named-token alteration",
    "boundary_only": "Boundary regression",
    "missing": "Missing arm",
}
STATUSES = {"PASS", "FAIL", "INDETERMINATE", "UNRUN"}
ARMS = ("old", "new")
KINDS = ("ordinary", "boundary")


def tally(records):
    keys = tuple(key for key, _, _ in METRICS)
    counts = {arm: dict.fromkeys(keys, 0) for arm in ARMS}
    discordance = {key: dict.fromkeys(("old_only", "new_only"), 0) for key in keys}
    sample = Counter()
    seen = set()
    missing = []
    for row in records:
        case_id, kind = row["id"], row["kind"]
        if (
            not isinstance(case_id, str)
            or not case_id
            or case_id in seen
            or kind not in KINDS
        ):
            raise ValueError("Invalid or duplicate case identity")
        seen.add(case_id)
        sample[kind] += 1
        outcomes = {}
        for arm in ARMS:
            result = row[arm]
            if result is None:
                missing.append({"id": case_id, "arm": arm})
                continue
            exact, changed = result["typo_exact"], result["clean_changed"]
            if type(exact) is not bool or type(changed) is not bool:
                raise ValueError("Case outcomes must be Boolean")
            outcomes[arm] = (exact, changed, exact and kind == "boundary")
            for key, value in zip(keys, outcomes[arm]):
                counts[arm][key] += value
        if len(outcomes) == 2:
            for key, old, new in zip(keys, outcomes["old"], outcomes["new"]):
                if old != new:
                    discordance[key]["old_only" if old else "new_only"] += 1
    gates = {
        key: (
            counts["new"][key] <= counts["old"][key]
            if key == "clean_changed"
            else counts["new"][key] >= counts["old"][key]
        )
        for key in keys
    }
    if missing or any(not sample[kind] for kind in KINDS):
        status = "INDETERMINATE"
    else:
        status = "PASS" if all(gates.values()) else "FAIL"
    return {
        "sample": dict(sample),
        "counts": counts,
        "missing": missing,
        "discordant": discordance,
        "gates": gates,
        "status": status,
    }


def same_record(actual, expected):
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def load_record(source):
    record = json.loads(source)
    if not isinstance(record["records"], list):
        raise ValueError("Evidence records must be a list")
    for key, calculated in tally(record["records"]).items():
        if not same_record(record[key], calculated):
            raise ValueError(f"Evidence field {key} disagrees with the case outcomes")
    controls = record["controls"]
    if set(controls) != set(LABELS) or any(
        controls[key]["status"] not in STATUSES - {"UNRUN"} for key in LABELS
    ):
        raise ValueError("Invalid scorer controls")
    version = record["reference"]["version"]
    baseline = record["baseline"]
    if (
        not isinstance(version, str)
        or not version.strip()
        or type(baseline["demo_cases"]) is not int
        or baseline["demo_cases"] <= 0
        or baseline["status"] != "PASS"
    ):
        raise ValueError("Invalid run version or historical adapter check")
    return record


def load_join_record(source):
    record = json.loads(source)
    rows = record["records"]
    if not isinstance(rows, list) or any(row["kind"] not in JOIN_KINDS for row in rows):
        raise ValueError("Invalid join case list")
    collapsed = [
        dict(row, kind="ordinary" if row["kind"] == "ordinary" else "boundary")
        for row in rows
    ]
    historical = tally(
        [dict(row, old=row["historical"], new=row["join"]) for row in collapsed]
    )
    current = tally(
        [dict(row, old=row["current"], new=row["join"]) for row in collapsed]
    )
    counts = {
        "historical": historical["counts"]["old"],
        "current": current["counts"]["old"],
        "join": current["counts"]["new"],
    }
    sample = dict(Counter(row["kind"] for row in rows))
    by_kind = {kind: dict.fromkeys(JOIN_ARMS, 0) for kind in JOIN_KINDS}
    reachable = 0
    problems = []
    for row in rows:
        kind = row["kind"]
        if kind == "merge":
            flag = row["join_reference_reachable"]
            if type(flag) is not bool:
                raise ValueError("Invalid join reachability")
            reachable += flag
        for arm in JOIN_ARMS:
            outcome = row[arm]
            if outcome is None:
                problems.append({"arm": arm, "id": row["id"]})
            else:
                by_kind[kind][arm] += outcome["typo_exact"]
                if (
                    arm == "join"
                    and kind == "merge"
                    and outcome["typo_exact"]
                    and not flag
                ):
                    problems.append(
                        dict(
                            arm=arm,
                            id=row["id"],
                            reason="exact result outside measured candidate set",
                        )
                    )
    gates = dict(historical["gates"], clean_changed=current["gates"]["clean_changed"])
    status = "PASS" if all(gates.values()) else "FAIL"
    if problems or any(not sample.get(kind) for kind in JOIN_KINDS):
        status = "INDETERMINATE"
    expected = {
        "sample": sample,
        "counts": counts,
        "counts_by_kind": by_kind,
        "join_reference_reachable": reachable,
        "problems": problems,
        "gates": gates,
        "status": status,
    }
    for key, calculated in expected.items():
        if not same_record(record[key], calculated):
            raise ValueError(f"Join evidence field {key} disagrees with case outcomes")
    return record


def load_boundary_record(source):
    record = json.loads(source)
    rows = record["records"]
    if not isinstance(rows, list) or any(row["kind"] not in JOIN_KINDS for row in rows):
        raise ValueError("Invalid boundary case list")
    collapsed = [
        dict(row, kind="ordinary" if row["kind"] == "ordinary" else "boundary")
        for row in rows
    ]
    counts = {
        arm: tally([dict(row, old=row[arm], new=row[arm]) for row in collapsed])[
            "counts"
        ]["old"]
        for arm in BOUNDARY_ARMS
    }
    sample = dict(Counter(row["kind"] for row in rows))
    by_kind = {kind: dict.fromkeys(BOUNDARY_ARMS, 0) for kind in JOIN_KINDS}
    reachable = dict.fromkeys(("merge", "split"), 0)
    invalid = set()
    for row in rows:
        kind = row["kind"]
        if kind in reachable:
            flag = row["reference_reachable"]
            if type(flag) is not bool:
                raise ValueError("Invalid boundary reachability")
            reachable[kind] += flag
        for arm in BOUNDARY_ARMS:
            outcome = row[arm]
            if outcome is None:
                invalid.add(row["id"])
                continue
            exact = outcome["typo_exact"]
            by_kind[kind][arm] += exact
            if arm == "candidate" and kind in reachable and exact and not flag:
                invalid.add(row["id"])
    problems = record["problems"]
    if not isinstance(problems, list) or not invalid.issubset(
        problem["id"] for problem in problems
    ):
        raise ValueError("Boundary problems disagree with case outcomes")
    gates = {
        "typo_exact": counts["candidate"]["typo_exact"]
        >= counts["historical"]["typo_exact"],
        "boundary_exact": counts["candidate"]["boundary_exact"]
        >= counts["historical"]["boundary_exact"],
        "clean_changed": counts["candidate"]["clean_changed"]
        <= counts["lightweight"]["clean_changed"],
        "split_exact": (
            by_kind["split"]["candidate"] >= by_kind["split"]["historical"]
            and by_kind["split"]["candidate"] > by_kind["split"]["join"]
        ),
        "merge_exact": by_kind["merge"]["candidate"] >= by_kind["merge"]["join"],
    }
    status = "PASS" if all(gates.values()) else "FAIL"
    if problems or any(not sample.get(kind) for kind in JOIN_KINDS):
        status = "INDETERMINATE"
    expected = {
        "sample": sample,
        "counts": counts,
        "counts_by_kind": by_kind,
        "reachable_by_kind": reachable,
        "gates": gates,
        "status": status,
    }
    for key, calculated in expected.items():
        if not same_record(record[key], calculated):
            raise ValueError(
                f"Boundary evidence field {key} disagrees with case outcomes"
            )
    return record


def match(pattern, text):
    found = re.search(pattern, text, re.MULTILINE)
    if found is None:
        raise ValueError("Required research metadata is missing")
    return found.groups()


def first_paragraph(markdown, heading):
    pattern = rf"^## {re.escape(heading)}[ \t]*\n(?:[ \t]*\n)*([^\n#][^\n]*(?:\n[^\n#][^\n]*)*)"
    return escape(" ".join(match(pattern, markdown)[0].split()))


def badge(status):
    return f'<strong class="status {status.lower()}">{status}</strong>'


def work_summary(source, archived=False):
    work = json.loads(source)
    states = {
        "COMPLETE": "Complete",
        "IN_PROGRESS": "In progress",
        "PENDING": "Pending",
    }
    if work["version"] != "lexinorm-boundary-v2" or not isinstance(
        work["milestones"], list
    ):
        raise ValueError("Invalid boundary work record")
    if not work["milestones"]:
        raise ValueError("Boundary work needs at least one milestone")
    entries = []
    for entry in work["milestones"]:
        state = entry["state"]
        if state not in states:
            raise ValueError("Invalid milestone state")
        entries.append(
            f'<li><strong>{plain(entry["label"])}</strong> '
            f'<span class="status {state.lower()}">{states[state]}</span>'
            f'<p>{plain(entry["summary"])}</p></li>'
        )
    title = "Earlier boundary experiment" if archived else "Boundary repair progress"
    follow_up = "Follow-up recorded at close" if archived else "Next action"
    return (
        f'<section class="panel"><h2>{title}</h2>'
        f'<p><strong>{follow_up}</strong> {plain(work["next"])}</p>'
        f'<ol class="milestones">{"".join(entries)}</ol></section>'
    )


def plain(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected non-empty evidence text")
    return escape(value)


def context_development(source, version="lexinorm-context-development-v1"):
    result = json.loads(source)
    if result["version"] != version:
        raise ValueError("Invalid context development result version")
    replay, verification = result["replay"], result["verification"]
    primary = replay["primary"]
    for arm in ("unique", "candidate"):
        counts = primary[arm]
        if (
            type(counts["preserved_closed"]) is not int
            or not 0 <= counts["preserved_closed"] <= 2
            or type(counts["retained_split_exact"]) is not int
            or not 0 <= counts["retained_split_exact"] <= 7
        ):
            raise ValueError("Invalid context development primary counts")
    query_count = replay["query_count"]
    if type(query_count) is not int or query_count < 0:
        raise ValueError("Invalid context development query count")
    queries, cells, vetoed, scored = (
        verification[key]
        for key in ("queries", "count_cells", "vetoed", "scored_cases")
    )
    if (
        any(
            type(value) is not int or value < 0
            for value in (queries, cells, vetoed, scored)
        )
        or queries != query_count
        or cells > 4 * queries
        or vetoed > queries
        or vetoed != replay["vetoes"]
        or scored != 72
        or replay["baseline_parity"] != {"checked": 72, "mismatch_ids": []}
    ):
        raise ValueError("Context verification totals disagree with replay")
    expected = (
        "PASS"
        if primary["candidate"]["preserved_closed"] >= 1
        and primary["candidate"]["retained_split_exact"] == 7
        else "FAIL"
    )
    if replay["status"] != expected:
        raise ValueError(
            "Context development status disagrees with registered threshold"
        )
    return result


def context_panel(result):
    primary = result["replay"]["primary"]
    verification = result["verification"]
    coverage = verification.get("posthoc_closed_token_coverage", [])
    coverage_note = ""
    if (
        len(coverage) == 2
        and sorted(row["id"] for row in coverage) == primary["closed_ids"]
        and all(row["closed_token_documents"] == 0 for row in coverage)
    ):
        coverage_note = (
            f"<p>Post hoc check: neither known closed form occurred in the "
            f'{verification["unique_documents"]} development documents, even without '
            "requiring a matching neighbor.</p>"
        )
    rows = "".join(
        f'<tr><th scope="row">{label}</th><td>{primary[arm]["preserved_closed"]}<small>/2</small></td>'
        f'<td>{primary[arm]["retained_split_exact"]}<small>/7</small></td></tr>'
        for arm, label in (
            ("unique", "Unique-cut baseline"),
            ("candidate", "Context veto"),
        )
    )
    status = badge(result["replay"]["status"])
    return (
        '<section class="panel context-development"><h2>Context-veto development check</h2>'
        f"<p>{status} · Development result only; it does not promote the policy.</p>"
        "<table><caption>Reference outcomes on two known closed forms and seven prior repairs</caption>"
        '<thead><tr><th scope="col">Arm</th><th scope="col">Closed forms preserved</th>'
        '<th scope="col">Prior repairs retained exactly</th></tr></thead>'
        f"<tbody>{rows}</tbody></table>"
        f'<p>Independent corpus scan: {verification["queries"]} queries, '
        f'{verification["count_cells"]} count cells, {verification["vetoed"]} vetoed, '
        f'{verification["scored_cases"]} scored cases.</p>'
        f"{coverage_note}"
        f'<p><a href="evidence/{CONTEXT_RESULT.as_posix()}">Machine-readable result</a> · '
        f'<a href="evidence/{CONTEXT_REPORT.as_posix()}">Development protocol</a></p></section>'
    )


def context_corpus_panel(first, rfc):
    first_replay, rfc_replay = first["replay"], rfc["replay"]
    matched = rfc["matched_ordered_proposals"]
    opportunities = rfc["exact_split_inputs"]
    if (
        type(matched) is not int
        or matched <= 0
        or matched != first_replay["query_count"]
        or matched != rfc_replay["query_count"]
        or rfc_replay["primary"]["unique"] != first_replay["primary"]["unique"]
        or rfc_replay["primary"]["closed_ids"] != first_replay["primary"]["closed_ids"]
        or rfc_replay["primary"]["split_ids"] != first_replay["primary"]["split_ids"]
        or any(type(v) is not int for v in opportunities.values())
        or opportunities["cases"] != 7
        or not 0 <= opportunities["eligible_cases"] <= 7
        or not opportunities["eligible_cases"]
        <= opportunities["eligible_proposals"]
        <= matched
        or not 0
        <= opportunities["vetoed_proposals"]
        <= min(opportunities["eligible_proposals"], rfc_replay["vetoes"])
    ):
        raise ValueError("RFC evidence disagrees with the matched context comparison")

    rows = []
    abstained = []
    for label, result in (("Django and Kubernetes", first), ("RFC Editor", rfc)):
        replay, verification = result["replay"], result["verification"]
        primary = replay["primary"]["candidate"]
        docs = verification["unique_documents"]
        inputs = verification["input_documents"]
        vetoes = verification["vetoed"]
        if (
            type(docs) is not int
            or type(inputs) is not int
            or not 1 <= docs <= inputs
            or replay["corpus"]["unique_documents"] != docs
            or replay["corpus"]["input_documents"] != inputs
            or (vetoes == 0 and primary != replay["primary"]["unique"])
        ):
            raise ValueError(
                "Context intervention counts disagree with verified documents or vetoes"
            )
        if vetoes == 0:
            abstained.append(label)
        rows.append(
            f'<tr><th scope="row">{label}</th><td>{docs}</td>'
            f'<td>{primary["preserved_closed"]}<small>/2</small></td>'
            f'<td>{primary["retained_split_exact"]}<small>/7</small></td>'
            f"<td>{vetoes}<small>/{matched}</small></td>"
            f'<td>{badge(replay["status"])}</td></tr>'
        )
    coverage_note = ""
    if len(abstained) == 2:
        coverage_note = (
            "<p>Neither corpus triggered a veto, so this comparison provides no evidence "
            "about preservation or repair when a veto fires.</p>"
        )
    elif abstained:
        coverage_note = (
            f"<p>The {abstained[0]} corpus triggered zero vetoes and provides no evidence "
            "about preservation or repair when a veto fires.</p>"
        )
    return (
        '<section class="panel context-development"><h2>Context-veto development check</h2>'
        f"<p>The same {matched} eligible proposals were compared across both development "
        "corpora. The prospective acceptance test is separate.</p>"
        '<div class="table-wrap" role="region" aria-label="Development corpora" tabindex="0">'
        "<table><caption>Corpus comparison on two known false splits and seven prior repairs</caption>"
        '<thead><tr><th scope="col">Corpus</th><th scope="col">Distinct documents</th>'
        '<th scope="col">False splits prevented</th><th scope="col">Prior repairs retained</th>'
        '<th scope="col">Vetoes / eligible proposals</th><th scope="col">Development gate</th>'
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
        f"{coverage_note}"
        f'<p><a href="evidence/{CONTEXT_RESULT.as_posix()}">First corpus result</a> · '
        f'<a href="{GITHUB_BLOB}{RFC_CONTEXT_RESULT.as_posix()}">RFC corpus result</a> · '
        f'<a href="{GITHUB_BLOB}{RFC_CONTEXT_PROTOCOL.as_posix()}">RFC protocol</a></p></section>'
    )


def bounded_count(value, limit):
    return type(value) is int and 0 <= value <= limit


def software_context_panel(source):
    result = json.loads(source)
    if result["version"] != "lexinorm-software-context-development-v1":
        raise ValueError("Invalid software context result version")
    replay, verification = result["replay"], result["verification"]
    anchored = verification["anchored"]
    term_check = verification["term"]
    docs = replay["corpus"]["unique_documents"]
    inputs = replay["corpus"]["input_documents"]
    proposals = replay["query_count"]
    baseline = replay["primary"]["unique"]
    if (
        replay["baseline_parity"] != {"checked": 72, "mismatch_ids": []}
        or baseline != {"preserved_closed": 0, "retained_split_exact": 7}
        or replay["full"]["unique"] != {"typo_exact": 23, "clean_changed": 18}
        or proposals != 20
        or anchored["queries"] != proposals
        or verification["matched_ordered_proposals"] != proposals
        or verification["anchored_veto_subset_verified"] is not True
        or anchored["scored_cases"] != 72
        or term_check["scored_cases"] != 72
        or docs != anchored["unique_documents"]
        or inputs != anchored["input_documents"]
        or docs != term_check["document_count"]
        or type(inputs) is not int
        or not bounded_count(docs, inputs)
        or docs == 0
    ):
        raise ValueError("Software context denominators disagree with verification")
    whole = replay["term"]
    arms = (
        (
            "Anchored",
            "anchored",
            replay["primary"]["candidate"],
            replay["full"]["candidate"],
            replay,
            anchored,
        ),
        ("Whole term", "term", whole["primary"], whole["full"], whole, term_check),
    )
    rows = []
    for name, key, primary, full, record, check in arms:
        kept, retained = primary["preserved_closed"], primary["retained_split_exact"]
        vetoes = record["vetoes"]
        if not (
            bounded_count(kept, 2)
            and bounded_count(retained, 7)
            and bounded_count(vetoes, proposals)
            and vetoes == check["vetoed"]
            and (vetoes or primary == baseline)
            and record["status"] == ("PASS" if kept >= 1 and retained == 7 else "FAIL")
        ):
            raise ValueError("Software context counts or development gate disagree")
        for measure, before in replay["full"]["unique"].items():
            flips = record["paired"][measure]
            gain, loss = flips["candidate_only"], flips["unique_only"]
            flipped_ids = verification["paired_case_ids"][key][measure]
            if not (
                bounded_count(gain, 72 - before)
                and bounded_count(loss, before)
                and before + gain - loss == full[measure]
                and bounded_count(full[measure], 72)
                and len(flipped_ids["candidate_only"]) == gain
                and len(flipped_ids["unique_only"]) == loss
                and len(set(flipped_ids["candidate_only"] + flipped_ids["unique_only"]))
                == gain + loss
                and (vetoes or gain == loss == 0)
            ):
                raise ValueError("Software context paired counts disagree")
        rows.append(
            f'<tr><th scope="row">{name}</th><td>{kept}/2</td><td>{retained}/7</td>'
            f'<td>{vetoes}/{proposals}</td><td>{full["typo_exact"]}/72</td>'
            f'<td>{full["clean_changed"]}/72</td><td>{badge(record["status"])}</td></tr>'
        )
    if replay["vetoes"] > whole["vetoes"]:
        raise ValueError("Anchored veto count exceeds whole-term veto count")
    return (
        '<section class="panel"><h2>Software-document development check</h2>'
        f"<p>Both rules used {docs} distinct documents and the same {proposals} eligible proposals.</p>"
        '<div class="table-wrap" role="region" aria-label="Software document comparison" tabindex="0">'
        "<table><caption>Historical technical-prose outcomes</caption><thead><tr>"
        '<th scope="col">Veto rule</th><th scope="col">Known false splits prevented</th>'
        '<th scope="col">Prior repairs retained</th><th scope="col">Vetoes / proposals</th>'
        '<th scope="col">Exact repairs</th><th scope="col">Clean inputs changed</th>'
        f'<th scope="col">Development gate</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
        f'<p><a href="{GITHUB_BLOB}{SOFTWARE_CONTEXT_RESULT.as_posix()}">Verified result</a> · '
        f'<a href="{GITHUB_BLOB}{SOFTWARE_CONTEXT_PROTOCOL.as_posix()}">Protocol</a></p></section>'
    )


def acl_software_panel(source):
    result = json.loads(source)
    if result["version"] != "lexinorm-acl-software-verified-v1":
        raise ValueError("Invalid ACL OCR result version")
    scores, verified = result["assessment"]["scores"], result["verification"]
    rows, files = scores["rows"], scores["source_files"]
    if (
        (rows, files) != (500, 478)
        or (rows, files) != (verified["rows"], verified["source_files"])
        or verified["arm_outputs"] != 6 * rows
        or verified["verified_pairs"] != 2
    ):
        raise ValueError("ACL OCR denominators disagree with verification")
    totals = scores["totals"]
    html_rows = []
    for key, name in (
        ("unchanged", "Unchanged input"),
        ("unique", "Unique cut"),
        ("candidate", "Anchored"),
        ("term", "Whole term"),
    ):
        values = totals[key]
        exact, changed = values["typo_exact"], values["clean_changed"]
        if (
            not all(bounded_count(value, rows) for value in values.values())
            or values["typo_nonspace_changed"] + exact > rows
            or values["clean_nonspace_changed"] > changed
            or (
                key == "unchanged"
                and any(
                    (
                        changed,
                        values["typo_nonspace_changed"],
                        values["clean_nonspace_changed"],
                    )
                )
            )
        ):
            raise ValueError("ACL OCR outcome totals disagree")
        difference = "—"
        if key in ("candidate", "term"):
            pair = scores["paired_vs_unique"][key]
            for side, old, new in (
                ("corrupt", totals["unique"]["typo_exact"], exact),
                ("clean", rows - totals["unique"]["clean_changed"], rows - changed),
            ):
                gain, loss, differ, groups = (
                    pair[f"{side}_{field}"]
                    for field in (
                        "exact_gained",
                        "exact_lost",
                        "outputs_differ",
                        "source_files_differ",
                    )
                )
                if not (
                    bounded_count(gain, rows - old)
                    and bounded_count(loss, old)
                    and bounded_count(differ, rows)
                    and gain + loss <= differ
                    and gain - loss == new - old
                    and bounded_count(groups, min(files, differ))
                    and bool(groups) == bool(differ)
                ):
                    raise ValueError("ACL OCR paired counts disagree")
            difference = (
                f'{pair["corrupt_outputs_differ"]} / {pair["clean_outputs_differ"]}'
            )
        html_rows.append(
            f'<tr><th scope="row">{name}</th><td>{exact}/{rows}</td><td>{changed}/{rows}</td>'
            f'<td>{values["typo_nonspace_changed"]} / {values["clean_nonspace_changed"]}</td>'
            f"<td>{difference}</td></tr>"
        )
    transition = verified["input_transition"]["unique"]
    kept, lost, gained, missed = (
        transition[k]
        for k in (
            "initially_exact_stayed_exact",
            "initially_exact_lost",
            "initially_wrong_became_exact",
            "initially_wrong_stayed_wrong",
        )
    )
    if (
        not all(bounded_count(v, rows) for v in (kept, lost, gained, missed))
        or kept + lost != totals["unchanged"]["typo_exact"]
        or kept + gained != totals["unique"]["typo_exact"]
        or kept + lost + gained + missed != rows
    ):
        raise ValueError("ACL OCR input transitions disagree with exactness totals")
    return (
        '<section class="panel"><h2>ACL OCR development assessment</h2>'
        f"<p>{rows} published OCR sequences from {files} source files. This measures "
        "transfer to spacing errors in scanned articles.</p>"
        '<div class="table-wrap" role="region" aria-label="ACL OCR development outcomes" tabindex="0">'
        "<table><caption>Whole-line outcomes for the unchanged input and three checker arms</caption>"
        '<thead><tr><th scope="col">Arm</th><th scope="col">Exact restoration</th>'
        '<th scope="col">Clean inputs changed</th><th scope="col">Non-space changes (corrupt / clean)</th>'
        f'<th scope="col">Outputs differing from unique cut (corrupt / clean)</th></tr></thead>'
        f'<tbody>{"".join(html_rows)}</tbody></table></div>'
        f"<p>Unique cut restored {gained} of {gained + missed} initially non-matching lines. "
        f"It changed {lost} of {kept + lost} lines that already matched the spacing reference.</p>"
        f'<p><a href="{GITHUB_BLOB}{ACL_SOFTWARE_RESULT.as_posix()}">Verified ACL OCR result</a> · '
        f'<a href="{GITHUB_BLOB}{SOFTWARE_CONTEXT_PROTOCOL.as_posix()}">Protocol</a></p></section>'
    )


def spacing_candidate_ceiling(evidence, development):
    if CEILING_RESULT not in evidence:
        return ""
    result = json.loads(evidence[CEILING_RESULT])
    if (
        result["version"] != "lexinorm-candidate-ceiling-verified-v1"
        or any(
            result[key] != development[key]
            for key in ("rows", "source_files", "reservation_sha256_lf")
        )
        or result["prior_trace_sha256"] != development["trace_sha256"]
    ):
        raise ValueError(
            "Candidate ceiling does not match the ACL development partition"
        )

    stages = (
        ("unreachable_raw", "U · Unreachable from all proposals"),
        ("lost_at_arbitration", "A · Reachable only before arbitration"),
        ("lost_at_application", "S · Reachable from accepted edits, but missed"),
        ("actual_repairs", "R · Actually repaired"),
    )
    counts = result["counts_by_input_side"]
    wrong = counts["corrupt"]["initially_wrong"]
    clean = counts["clean"]["all"]
    n = result["rows"]
    total = wrong["rows"]
    unreachable, arbitration, application, repaired = (wrong[key] for key, _ in stages)
    intact = clean["actual_exact"]
    totals = development["totals"]
    if (
        not bounded_count(total, n)
        or total != n - totals["corrupt"]["noop"]["exact"]
        or any(not bounded_count(wrong[key], total) for key, _ in stages)
        or unreachable + arbitration + application + repaired != total
        or wrong["raw_reachable"] != arbitration + application + repaired
        or wrong["selected_reachable"] != application + repaired
        or wrong["actual_exact"] != repaired
        or repaired != totals["corrupt"]["boundary"]["initially_inexact_repaired"]
        or clean["rows"] != n
        or clean["initially_exact"] != n
        or not bounded_count(intact, n)
        or intact != totals["clean"]["boundary"]["exact"]
    ):
        raise ValueError(
            "Candidate ceiling counts disagree with ACL development outcomes"
        )

    rows = "".join(
        f'<tr><th scope="row">{label}</th><td>{wrong[key]}</td></tr>'
        for key, label in stages
    )
    links = " · ".join(
        f'<a href="evidence/{path.as_posix()}">{label}</a>'
        for path, label in (
            (CEILING_REPORT, "Candidate ceiling report"),
            (CEILING_RESULT, "Verified counts"),
        )
        if path in evidence
    )
    return (
        "<details><summary>Where spacing repairs were lost in development</summary>"
        f"<p>The boundary-only arm repaired {repaired} of {total} initially inexact lines and kept "
        f"{intact} of {n} clean reference inputs intact.</p>"
        f'<p>An oracle using the reference could recover {wrong["raw_reachable"]} of {total} '
        f'lines from all proposals and {wrong["selected_reachable"]} of {total} from '
        "accepted edits. Those counts are upper bounds for the two candidate pools.</p>"
        '<div class="table-wrap" role="region" aria-label="Candidate ceiling outcomes" tabindex="0">'
        f'<table class="pair-table"><caption>Outcomes for {total} initially inexact development lines</caption>'
        '<thead><tr><th scope="col">Outcome</th><th scope="col">Lines</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div><p>{links}</p></details>"
    )


def spacing_factorial_panel(evidence):
    arms = (
        ("noop", "Unchanged"),
        ("spelling", "Spelling only"),
        ("boundary", "Boundary only"),
        ("combined", "Combined"),
    )
    datasets = []
    ceiling = ""
    if SPACING_DEVELOPMENT in evidence:
        result = json.loads(evidence[SPACING_DEVELOPMENT])
        if (
            result["version"] != "lexinorm-spacing-factorial-verified-v1"
            or result["combined_equals_prior_unique"] is not True
            or (result["rows"], result["source_files"]) != (500, 478)
        ):
            raise ValueError("Invalid ACL spacing development replay")
        datasets.append(("Development", result, None))
        ceiling = spacing_candidate_ceiling(evidence, result)
    if SPACING_TEST in evidence:
        result = json.loads(evidence[SPACING_TEST])
        if result["version"] != "lexinorm-acl-test-factorial-v1":
            raise ValueError("Invalid ACL spacing test result")
        partition = result["partitions"]["source_disjoint"]
        scores = partition["scores"]
        if (partition["rows"], partition["source_files"]) != (
            scores["rows"],
            scores["source_files"],
        ):
            raise ValueError("ACL spacing test denominators disagree")
        datasets.append(
            ("Source-disjoint test", scores, partition["directional_comparisons"])
        )
    if not datasets:
        return ""

    columns = []
    comparisons = []
    for name, scores, directions in datasets:
        n, files = scores["rows"], scores["source_files"]
        exact = {arm: scores["totals"]["corrupt"][arm]["exact"] for arm, _ in arms}
        if (
            not bounded_count(n, 500)
            or not bounded_count(files, n)
            or not files
            or any(not bounded_count(count, n) for count in exact.values())
        ):
            raise ValueError("Invalid ACL spacing result counts")
        columns.append((name, n, exact))
        pairs = scores["pairs"]["corrupt"]
        details = []
        for arm, label in (("combined", "Combined"), ("noop", "Unchanged")):
            if arm == "combined":
                pair = pairs["boundary_vs_combined"]
                gain, loss = pair["gained"], pair["lost"]
            else:
                pair = pairs["noop_vs_boundary"]
                gain, loss = pair["lost"], pair["gained"]
            if (
                not bounded_count(gain, min(exact["boundary"], n - exact[arm]))
                or not bounded_count(loss, min(exact[arm], n - exact["boundary"]))
                or gain - loss != exact["boundary"] - exact[arm]
            ):
                raise ValueError("ACL spacing paired counts disagree with exact totals")
            net = gain - loss
            if directions is not None:
                expected = {
                    "gains": gain,
                    "losses": loss,
                    "net": net,
                    "direction": "supported" if net > 0 else "refuted",
                }
                if directions[f"boundary_vs_{arm}"] != expected:
                    raise ValueError(
                        "ACL spacing test directional comparison disagrees"
                    )
            gains = "gain" if gain == 1 else "gains"
            losses = "loss" if loss == 1 else "losses"
            details.append(
                f"{gain} {gains} and {loss} {losses} versus {label} (net {net:+})"
            )
        provenance = (
            " previously examined development lines"
            if directions is None
            else " lines from the authors’ test split"
        )
        comparisons.append(
            f"<p><strong>{name}.</strong> {n}{provenance} across {files} source files. "
            f"Boundary only had {' and '.join(details)}.</p>"
        )

    headings = "".join(f'<th scope="col">{name}</th>' for name, _, _ in columns)
    rows = []
    for arm, label in arms:
        cells = "".join(f"<td>{exact[arm]}/{n}</td>" for _, n, exact in columns)
        rows.append(f'<tr><th scope="row">{label}</th>{cells}</tr>')
    links = " · ".join(
        f'<a href="evidence/{path.as_posix()}">{label}</a>'
        for path, label in (
            (SPACING_REPORT, "Results and interpretation"),
            (SPACING_DEVELOPMENT, "Development counts"),
            (SPACING_TEST, "Test counts"),
            (SPACING_PROTOCOL, "Protocol"),
        )
        if path in evidence
    )
    source_note = (
        "<p>The test subset uses source-file identifiers absent from development.</p>"
        if SPACING_TEST in evidence
        else ""
    )
    return (
        '<section class="panel" id="ocr-spacing"><h2>ACL OCR spacing and spelling</h2>'
        f"{source_note}"
        '<div class="table-wrap" role="region" aria-label="ACL OCR exact restoration" tabindex="0">'
        '<table class="pair-table"><caption>Whole lines matching the spacing reference</caption>'
        f'<thead><tr><th scope="col">Arm</th>{headings}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
        f'{"".join(comparisons)}<p>{links}</p>{ceiling}</section>'
    )


def comparison(record, arms, metrics):
    total = sum(record["sample"].values())
    cards = []
    for key, label, direction in metrics:
        limit = total
        if key == "boundary_exact":
            limit -= record["sample"].get("ordinary", 0)
        rows = []
        for arm, name in arms:
            value = record["counts"][arm][key]
            width = f"{100 * value / limit:.3f}%" if limit else "0%"
            highlight = " highlight" if arm == arms[-1][0] else ""
            rows.append(
                f'<li><span>{name}</span><div class="track" aria-hidden="true">'
                f'<div class="bar {arm}{highlight}" style="width:{width}"></div></div>'
                f"<strong>{value}<small>/{limit}</small></strong></li>"
            )
        cards.append(
            f'<div class="metric" data-metric="{key}"><h3>{label}</h3><p>{direction}</p><ul>{"".join(rows)}</ul></div>'
        )
    return "".join(cards)


def explorer_data(records):
    specs = (
        (
            "holbrook",
            RESULTS,
            "Holbrook migration",
            ("old", "new"),
            ("Historical", "Lightweight"),
            ("old", "new"),
            "School writing. The released record pools the boundary strata.",
        ),
        (
            "join",
            JOIN_RESULT,
            "Join-only replay",
            JOIN_ARMS,
            ("Historical", "Lightweight", "Join only"),
            ("historical", "join"),
            "English technical prose. Scope is the frozen revision windows.",
        ),
        (
            "combined",
            BOUNDARY_RESULT,
            "Four-arm boundary replay",
            BOUNDARY_ARMS,
            ("Historical", "Lightweight", "Join only", "Join and split"),
            ("historical", "candidate"),
            "English technical prose. The full gate failed on changes to corrected text.",
        ),
        (
            "veto",
            COMPOUND_RESULT,
            "Split-veto replay",
            (
                "historical",
                "lightweight",
                "join",
                "unique",
                "compound-guard",
                "positive-phrase",
            ),
            (
                "Historical",
                "Lightweight",
                "Join only",
                "Unique cut",
                "Whole-word guard",
                "Positive phrase",
            ),
            ("unique", "positive-phrase"),
            "Descriptive replay. It has no merge stratum or independently adjudicated KEEP challenge.",
        ),
    )
    payload = {}
    for key, path, title, arms, labels, defaults, scope in specs:
        if path not in records:
            continue
        record = records[path]
        rows = []
        for case in record["records"]:
            kind = case["kind"]
            if kind not in {*KINDS, *JOIN_KINDS}:
                raise ValueError("Invalid replay case stratum")
            outcomes = {}
            for arm in arms:
                outcome = case[arm]
                values = (
                    [None, None]
                    if outcome is None
                    else [outcome["typo_exact"], outcome["clean_changed"]]
                )
                if outcome is not None and any(
                    type(value) is not bool for value in values
                ):
                    raise ValueError("Replay outcomes must be Boolean")
                outcomes[arm] = values
            rows.append({"kind": kind, "outcomes": outcomes})
        if not rows:
            raise ValueError("Replay requires at least one reserved case")
        payload[key] = {
            "label": f"{title} · {len(rows)} cases",
            "arms": dict(zip(arms, labels)),
            "default": defaults,
            "scope": scope,
            "record": f"evidence/{path.as_posix()}",
            "rows": rows,
        }
    return json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c")


def memory_panel(available):
    if SIM_FEASIBILITY not in available:
        return ""
    links = " · ".join(
        f'<a href="evidence/{path.as_posix()}">{label}</a>'
        for path, label in (
            (SIM_FEASIBILITY, "Feasibility and handoff"),
            (SIM_SOURCE, "SIM literature assessment"),
            (SIM_SELECTION, "Frozen developer decision"),
        )
        if path in available
    )
    return (
        '<section class="panel" id="policy-memory"><h2>Self-improvement memory</h2>'
        "<p>0 completed matched memory comparisons. The effect of giving a policy "
        "developer this history remains unmeasured.</p>"
        "<p>The developer reused earlier failed cases to guide the next policy. "
        "The software-document guard prevented 1 of 2 known false splits and retained "
        "all 7 exposed repairs. On 446 source-disjoint ACL test lines, the boundary-only "
        "policy gained 116 exact lines and lost 0 versus combined spelling and spacing. "
        "It gained 3 and lost 4 versus unchanged input.</p>"
        f"<p>{links}</p></section>"
    )


def ranked_gap_development(record):
    corrupt = record["sides"]["corrupt"]
    pooled = corrupt["arms"]["pooled"]
    budget = pooled["budget"]
    old = corrupt["historical"]
    wrong = corrupt["initially_wrong"]
    old_reachable = old["wrong_reachable"]
    reachable = pooled["outcomes"]["wrong_reachable"]
    gains = pooled["vs_unchanged"]["gains"]
    losses = pooled["vs_unchanged"]["losses"]
    if (
        record["version"] != "lexinorm-ranked-gaps-verified-v1"
        or corrupt["rows"] != 500
        or corrupt["source_files"] != 478
        or wrong != 203
        or corrupt["initially_right"] != 500 - wrong
        or not all(
            bounded_count(value, wrong) for value in (old_reachable, reachable, gains)
        )
        or not bounded_count(losses, 500 - wrong)
        or gains > reachable
        or old["raw_candidates"] != 136
        or budget["requested"] != old["raw_candidates"]
        or not bounded_count(budget["filled"], budget["requested"])
        or not bounded_count(budget["applied"], budget["filled"])
        or pooled["outcomes"]["actual_exact"] != 500 - wrong + gains - losses
    ):
        raise ValueError("Inconsistent ranked-gap development results")
    return (
        f"<p>On 500 ACL development lines, the pooled ranking filled {budget['filled']} "
        f"of {budget['requested']} historical proposal slots. With the reference to select edits, "
        f"those slots could repair {reachable} of {wrong} initially inexact lines. "
        f"The historical proposals could repair {old_reachable} of {wrong}. The blind decoder "
        f"applied {budget['applied']} edits, with {gains} exact-line gains and {losses} losses "
        "versus unchanged input.</p>"
    )


def ranked_gap_icdar(record):
    reserved, verified, scored = (
        record[key]
        for key in ("reserved_members", "verified_members", "scored_members")
    )
    totals = record["eligible_subset_totals"]
    outcomes = record["member_net_counts"]
    gains, losses, errors = (
        record[key] for key in ("gains", "losses", "initial_errors")
    )
    scorable = 0
    for direction in ("insert_space", "delete_space"):
        counts = totals[direction]
        if (
            type(counts["gaps"]) is not int
            or not bounded_count(counts["scorable"], counts["gaps"])
            or not bounded_count(counts["initial_errors"], counts["scorable"])
            or not bounded_count(counts["gains"], counts["initial_errors"])
            or not bounded_count(
                counts["losses"], counts["scorable"] - counts["initial_errors"]
            )
        ):
            raise ValueError("Inconsistent ICDAR gap counts")
        scorable += counts["scorable"]
    if scored != reserved or errors == 0:
        status = "indeterminate"
    else:
        status = "supported" if gains > losses else "refuted"
    if (
        type(record["version"]) is not int
        or record["version"] != 1
        or reserved != 48
        or not bounded_count(verified, reserved)
        or not bounded_count(scored, verified)
        or set(outcomes) != {"positive", "tied", "negative", "indeterminate"}
        or not all(bounded_count(value, reserved) for value in outcomes.values())
        or sum(outcomes.values()) != reserved
        or outcomes["indeterminate"] != reserved - scored
        or any(
            type(record[key]) is not int
            or record[key] != sum(c[key] for c in totals.values())
            for key in ("gains", "losses", "initial_errors")
        )
        or record["status"] != status
    ):
        raise ValueError("Inconsistent ICDAR results")
    verdict = {
        "indeterminate": "The transfer comparison is indeterminate.",
        "supported": "The predicted advantage was observed.",
        "refuted": "The prediction of more gains than losses was refuted.",
    }[status]
    return (
        f"<p>ICDAR 2019 English transfer scored {scored} of {reserved} reserved members. "
        f"Across {scorable:,} scorable aligned gaps ({errors:,} initially wrong), the blind "
        f"decoder repaired {gains:,} gaps and broke {losses:,} previously correct gaps. "
        f"{verdict}</p>"
    )


def line_evidence_arms(coverage, budgets, rows, *, clean):
    if type(coverage) is not dict or set(coverage) != {
        "local",
        "line",
        "line_vs_local",
    }:
        raise ValueError("Malformed line-evidence arms")
    arms = {arm: coverage[arm]["totals"] for arm in budgets}
    for arm, budget in budgets.items():
        totals = arms[arm]
        if (
            type(totals["rows"]) is not int
            or totals["rows"] != rows
            or type(totals["edits_issued"]) is not int
            or totals["edits_issued"] != budget
        ):
            raise ValueError("Line-evidence row or edit count differs")
        changes = totals["lines_changed"]
        harm = totals["introduced_correct_gap_errors"]
        repairs, losses = totals["exact_repairs"], totals["exact_losses"]
        if (
            not bounded_count(changes, min(rows, budget))
            or bool(changes) != bool(budget)
            or not bounded_count(harm, budget)
            or not bounded_count(repairs, min(changes, budget - harm))
            or not bounded_count(losses, min(changes - repairs, harm))
            or (clean and (harm != budget or losses != changes))
        ):
            raise ValueError("Inconsistent line-evidence counts")
    difference = coverage["line_vs_local"]["correct_gap_error_difference"]
    if type(difference) is not int or difference != (
        arms["line"]["introduced_correct_gap_errors"]
        - arms["local"]["introduced_correct_gap_errors"]
    ):
        raise ValueError("Inconsistent gap-harm difference")
    return arms


def line_evidence_development(record):
    if (
        type(record) is not dict
        or type(record.get("version")) is not int
        or record["version"] != 1
        or type(record.get("rows")) is not int
        or record["rows"] != 500
        or record.get("scope") != "Previously exposed ACL development rows"
        or type(record.get("sides")) is not dict
        or set(record["sides"]) != {"clean", "corrupt"}
    ):
        raise ValueError("Invalid line-evidence result identity")

    rows = record["rows"]
    matched_arms, rendered = {}, []
    for side_name, title, budget in (
        ("corrupt", "Corrupt inputs", 136),
        ("clean", "Reference-side inputs", 43),
    ):
        side = record["sides"][side_name]
        available = side["available_edits"]
        if (
            side["requested"] != budget
            or type(side["requested"]) is not int
            or type(available) is not dict
            or set(available) != {"local", "line"}
            or type(available["local"]) is not int
            or not bounded_count(available["line"], available["local"])
            or side["matched_feasible"] is not (available["line"] >= budget)
        ):
            raise ValueError("Invalid line-evidence budget")
        clean = side_name == "clean"
        line_evidence_arms(side["natural"], available, rows, clean=clean)
        matched = side["matched"]
        if not side["matched_feasible"]:
            if matched is not None:
                raise ValueError("Underfilled side has matched outcomes")
            rendered.append(
                f'<tr><th scope="row">{title}</th><td colspan="5">'
                f"INFEASIBLE. Requested {budget} edits. Available edits by policy "
                f"were {available['local']} for local ranking and {available['line']} "
                "for the same-line rule.</td></tr>"
            )
            continue

        arms = line_evidence_arms(
            matched, dict.fromkeys(available, budget), rows, clean=clean
        )
        matched_arms[side_name] = arms
        for arm, label in (("local", "Local ranking"), ("line", "Same-line rule")):
            totals = arms[arm]
            rendered.append(
                f'<tr><th scope="row">{title} · {label}</th><td>{budget}</td>'
                f"<td>{totals['exact_repairs']}</td><td>{totals['exact_losses']}</td>"
                f"<td>{totals['introduced_correct_gap_errors']}</td>"
                f"<td>{totals['lines_changed']} / {rows}</td></tr>"
            )

    criteria = None
    status = "INFEASIBLE"
    if len(matched_arms) == 2:
        corrupt, clean = (matched_arms[name] for name in ("corrupt", "clean"))
        local, line = (corrupt[name] for name in ("local", "line"))
        criteria = {
            "fewer_introduced_correct_gap_errors": (
                line["introduced_correct_gap_errors"]
                < local["introduced_correct_gap_errors"]
            ),
            "positive_exact_line_net_vs_unchanged": (
                line["exact_repairs"] > line["exact_losses"]
            ),
            "no_decline_in_exact_repairs": line["exact_repairs"]
            >= local["exact_repairs"],
            "no_increase_in_altered_reference_lines": (
                clean["line"]["lines_changed"] <= clean["local"]["lines_changed"]
            ),
        }
        status = "PASS" if all(criteria.values()) else "FAIL"
    gate = record["development_gate"]
    if gate != {"status": status, "criteria": criteria} or (
        criteria is not None
        and any(type(value) is not bool for value in gate["criteria"].values())
    ):
        raise ValueError("Line-evidence gate disagrees with outcomes")
    verdict = {
        "PASS": "All preregistered development criteria passed.",
        "FAIL": "One or more preregistered development criteria failed.",
        "INFEASIBLE": "At least one budget was underfilled. The joint matched decision is indeterminate.",
    }[status]
    note = (
        "<p>On reference-side inputs, every issued edit damages one initially correct "
        "gap. Changed-line counts show how widely those errors spread.</p>"
        if "clean" in matched_arms
        else ""
    )
    return (
        '<section aria-labelledby="line-evidence-heading">'
        '<h3 id="line-evidence-heading">Same-line evidence · ACL development only</h3>'
        "<p>The same-line rule requires a second high-scoring gap on the input. "
        "Both policies use the same local ranking.</p>"
        '<div class="table-wrap" role="region" aria-label="Same-line evidence outcomes" tabindex="0">'
        f"<table><caption>Matched edit budgets and outcomes across {rows} rows</caption>"
        '<thead><tr><th scope="col">Input set and policy</th><th scope="col">Edits</th>'
        '<th scope="col">Complete repairs</th><th scope="col">Spoiled exact lines</th>'
        '<th scope="col">Initially correct gaps damaged</th><th scope="col">Changed lines</th>'
        f'</tr></thead><tbody>{"".join(rendered)}</tbody></table></div>'
        f"<p>{verdict}</p>{note}</section>"
    )


def rfc_gap_group_counts(exposure, maximum):
    if set(exposure) != {"singleton", "multiple"} or any(
        set(tiers) != {"promoted", "neutral", "demoted"}
        or not all(bounded_count(count, maximum) for count in tiers.values())
        for tiers in exposure.values()
    ):
        raise ValueError("Invalid anomaly-group counts")
    return {group: sum(tiers.values()) for group, tiers in exposure.items()}


def rfc_gap_matched(side, budget, rows, *, clean):
    pool = side["natural_all_policies"]["totals"]["edits_issued"]
    if (
        type(pool) is not int
        or pool < 0
        or sum(rfc_gap_group_counts(side["pool_exposure"], pool).values()) != pool
        or type(side["requested"]) is not int
        or side["requested"] != budget
        or side["matched_feasible"] is not (pool >= budget)
    ):
        raise ValueError("Inconsistent RFC gap budgets")
    matched = side["matched"]
    if pool < budget:
        if matched is not None:
            raise ValueError("Underfilled RFC gap side has matched outcomes")
        return None

    outcomes, quotas = {}, {}
    for policy in ("local", "allocation", "rfc"):
        arm = matched[policy]
        totals = arm["totals"]
        changes = totals["lines_changed"]
        harm = totals["introduced_correct_gap_errors"]
        repairs, losses = totals["exact_repairs"], totals["exact_losses"]
        single_repairs = arm["by_initial_wrong_units"]["one"]["exact_repairs"]
        if (
            type(totals["rows"]) is not int
            or totals["rows"] != rows
            or type(totals["edits_issued"]) is not int
            or totals["edits_issued"] != budget
            or not bounded_count(changes, min(rows, budget))
            or not bounded_count(harm, budget)
            or not bounded_count(repairs, min(changes, budget - harm))
            or not bounded_count(losses, min(changes - repairs, harm))
            or not bounded_count(single_repairs, repairs)
            or type(totals["net_exact_vs_unchanged"]) is not int
            or totals["net_exact_vs_unchanged"] != repairs - losses
            or (clean and (harm != budget or losses != changes))
        ):
            raise ValueError("Inconsistent RFC gap outcomes")
        groups = rfc_gap_group_counts(arm["issued_exposure"], budget)
        if sum(groups.values()) != budget or any(
            arm["issued_exposure"][group][tier] > available
            for group, tiers in side["pool_exposure"].items()
            for tier, available in tiers.items()
        ):
            raise ValueError(
                "Issued RFC gap counts exceed the pool or differ from the budget"
            )
        quotas[policy] = groups
        outcomes[policy] = (single_repairs, repairs, losses, harm, changes)
    if quotas["rfc"] != quotas["allocation"]:
        raise ValueError("RFC and allocation group quotas differ")
    return outcomes


def rfc_gap_development(record):
    if (
        type(record["version"]) is not int
        or record["version"] != 1
        or type(record["rows"]) is not int
        or record["rows"] != 500
        or type(record["source_files"]) is not int
        or record["source_files"] != 478
        or record["scope"] != "Previously exposed ACL development rows"
        or set(record["sides"]) != {"corrupt", "clean"}
    ):
        raise ValueError("Invalid RFC gap result identity")
    sides = record["sides"]
    corrupt = rfc_gap_matched(sides["corrupt"], 136, record["rows"], clean=False)
    clean = rfc_gap_matched(sides["clean"], 43, record["rows"], clean=True)
    gate = record["development_gate"]
    title = '<section aria-labelledby="rfc-gap-title"><h3 id="rfc-gap-title">RFC spacing evidence · ACL development only</h3>'
    if corrupt is None or clean is None:
        if gate != {
            "status": "INFEASIBLE",
            "criteria": None,
            "lost_exact_repairs": None,
        }:
            raise ValueError("RFC gap status differs from budget feasibility")
        return f"{title}<p>INFEASIBLE. The cohort could not fill both registered budgets.</p></section>"

    single, repairs, losses, harm, _ = corrupt["rfc"]
    controls = ("local", "allocation")
    criteria = {
        "more_one_edit_exact_repairs_than_both_controls": all(
            single > corrupt[policy][0] for policy in controls
        ),
        "positive_exact_line_net_vs_unchanged": repairs > losses,
        "no_more_correct_gaps_damaged_than_either_control": all(
            harm <= corrupt[policy][3] for policy in controls
        ),
        "no_more_clean_lines_altered_than_either_control": all(
            clean["rfc"][4] <= clean[policy][4] for policy in controls
        ),
    }
    status = "PASS" if all(criteria.values()) else "FAIL"
    if (
        gate["status"] != status
        or gate["criteria"] != criteria
        or any(type(value) is not bool for value in gate["criteria"].values())
    ):
        raise ValueError("RFC gap development gate disagrees with outcomes")

    body = []
    for policy, label in (
        ("local", "Local ranking"),
        ("allocation", "Quota-matched local ranking"),
        ("rfc", "RFC ranking"),
    ):
        single, repairs, losses, harm, _ = corrupt[policy]
        body.append(
            f'<tr><th scope="row">{label}</th><td>{single}</td><td>{repairs}</td>'
            f"<td>{losses}</td><td>{harm}</td><td>{clean[policy][4]}</td></tr>"
        )
    return (
        f"{title}<p>Development decision <strong>{status}</strong></p>"
        '<div class="table-wrap" role="region" aria-label="RFC spacing outcomes" tabindex="0">'
        "<table><caption>Each policy issued 136 OCR edits and 43 clean-input edits across 500 aligned pairs.</caption>"
        '<thead><tr><th scope="col">Policy</th><th scope="col">One-edit lines repaired</th>'
        '<th scope="col">All lines repaired</th><th scope="col">Previously exact lines spoiled</th>'
        '<th scope="col">Correct gaps damaged</th><th scope="col">Clean-input lines altered</th>'
        f'</tr></thead><tbody>{"".join(body)}</tbody></table></div></section>'
    )


def ranked_gap_panel(root, available):
    sources = (
        (RANKED_GAP_DEVELOPMENT, "ACL development", ranked_gap_development),
        (RANKED_GAP_ICDAR, "ICDAR English transfer", ranked_gap_icdar),
        (LINE_EVIDENCE_RESULT, "Same-line evidence", line_evidence_development),
        (RFC_GAP_RESULT, "RFC spacing evidence", rfc_gap_development),
    )
    references = (
        (RANKED_GAP_REPORT, "Results and replay"),
        (RANKED_GAP_PROTOCOL, "Frozen protocol"),
        (RFC_GAP_REPORT, "RFC spacing methods and results"),
        (RFC_GAP_PROTOCOL, "RFC spacing protocol"),
        (RFC_GAP_OVERLAP, "RFC source-overlap counts"),
        (
            Path("validation/lexinorm-rfc-abstention-results.json"),
            "Endorsement-only comparison at equal issuance",
        ),
        (
            Path("validation/LEXINORM-LINE-EVIDENCE-RESULTS.md"),
            "Same-line methods and results",
        ),
        (
            Path("validation/LEXINORM-LINE-EVIDENCE-PROTOCOL.md"),
            "Same-line preregistered protocol",
        ),
    )
    if not any(path in available for path, _ in references) and not any(
        (root / path).exists() for path, _, _ in sources
    ):
        return ""
    body = []
    links = [
        f'<a href="evidence/{path.as_posix()}">{label}</a>'
        for path, label in references
        if path in available
    ]
    for path, label, render in sources:
        try:
            raw = (root / path).read_bytes()
            summary = render(json.loads(raw))
        except FileNotFoundError:
            body.append(f"<p>{label} results are unavailable.</p>")
        except (OSError, KeyError, TypeError, ValueError, AttributeError):
            body.append(f"<p>{label} results could not be verified for display.</p>")
        else:
            body.append(summary)
            available[path] = raw
            links.append(f'<a href="evidence/{path.as_posix()}">{label} results</a>')
    link_html = f'<p>{" · ".join(links)}</p>' if links else ""
    return (
        '<section class="panel" id="ranked-gaps"><h2>Ranked spacing gaps</h2>'
        f'{"".join(body)}{link_html}</section>'
    )


def clean_passage_counts(group, observed, *, clean):
    keys = (
        "works",
        "edits",
        "works_altered",
        "exact",
        "target_selected",
        "target_with_collateral",
        "missed_target",
        "off_target_edits",
        "eligible_gaps",
    )
    if observed == 0 and group == {}:
        return 0, 0, 0
    if set(group) != set(keys) or any(type(group[key]) is not int for key in keys):
        raise ValueError("Invalid preservation count fields")
    works, edits, altered, exact, selected, collateral, missed, off, gaps = (
        group[key] for key in keys
    )
    if (
        works != observed
        or not 0 <= altered <= min(works, edits)
        or bool(altered) != bool(edits)
        or not 0 <= edits <= gaps
        or not 0 <= exact <= works
        or not 0 <= collateral <= selected <= altered
        or not 0 <= collateral <= off
        or off + selected != edits
    ):
        raise ValueError("Inconsistent preservation counts")
    if clean:
        if selected or collateral or missed or exact + altered != works:
            raise ValueError("Inconsistent clean passage scores")
    elif exact + collateral != selected or selected + missed != works:
        raise ValueError("Inconsistent planted error scores")
    return altered, exact, edits


def clean_passage_inference(record, population, sample, alterations, missing):
    # Resolve the checked-in implementation independently of the build directory.
    path = ROOT / "validation" / "lexinorm_clean_risk.py"
    spec = spec_from_file_location("clean_passage_risk", path)
    risk = module_from_spec(spec)
    spec.loader.exec_module(risk)
    worst = alterations + missing
    pvalue = risk.finite_risk_pvalue(population, sample, worst)
    upper = risk.finite_risk_upper_count(population, sample, worst)
    expected = {
        "sample_harm_interval": [alterations, worst],
        "upper_population_harmed_count": upper,
        "upper_at_zero_observed_and_missing": risk.finite_risk_upper_count(
            population, sample, 0
        ),
        "minimum_zero_hit_sample_at_1_per_500": risk.finite_zero_hit_minimum(
            population
        ),
        "worst_case_pvalue_fraction": str(pvalue),
        "supports_at_most_1_per_500": pvalue <= risk.DEFAULT_ALPHA,
    }
    if (
        record != expected
        or record["supports_at_most_1_per_500"]
        is not expected["supports_at_most_1_per_500"]
    ):
        raise ValueError("Preservation inference disagrees with counts")
    return upper, expected["supports_at_most_1_per_500"]


def clean_passage_development(record):
    population, sample, missing = (
        record[key] for key in ("population", "sample", "missing")
    )
    if (
        type(record["version"]) is not int
        or record["version"] != 1
        or record["policy"] != "RFC endorsement at natural issuance"
        or type(population) is not int
        or population < 24
        or type(sample) is not int
        or sample != 24
        or not bounded_count(missing, sample)
    ):
        raise ValueError("Invalid preservation study identity")
    groups = record["groups"]
    observed = sample - missing
    if set(groups) != {"clean", "split", "merge"}:
        raise ValueError("Invalid preservation arms")
    clean, split, merge = (
        clean_passage_counts(groups[arm], observed, clean=arm == "clean")
        for arm in ("clean", "split", "merge")
    )
    repairs = split[1] > 0 and merge[1] > 0
    if (
        record["copy_comparator_exact"] != {"clean": observed, "split": 0, "merge": 0}
        or record["both_planted_directions_repaired"] is not repairs
    ):
        raise ValueError("Preservation comparison disagrees with counts")
    upper, supports = clean_passage_inference(
        record["finite_frame"], population, sample, clean[0], missing
    )
    rows = "".join(
        f'<tr><th scope="row">{label}</th><td>{count}/{observed}</td><td>{edits}</td></tr>'
        for label, count, edits in (
            ("Publisher passages altered", clean[0], clean[2]),
            ("Planted SPLIT passages restored exactly", split[1], split[2]),
            ("Planted MERGE passages restored exactly", merge[1], merge[2]),
        )
    )
    if observed == 0:
        repair_message = "No eligible observations for the planted repair criterion."
    elif repairs:
        repair_message = (
            "At least one planted case was fully repaired in each direction."
        )
    else:
        repair_message = "The requirement of at least one exact repair per planted direction was unmet."
    inference = (
        "The calculation meets the 1-in-500 risk target."
        if supports
        else "The calculation leaves the 1-in-500 risk target unestablished."
    )
    return (
        f"<p>One prespecified opening passage per observed work. Missing works {missing}/{sample}.</p>"
        '<div class="table-wrap" role="region" aria-label="Passage outcomes" tabindex="0">'
        "<table><caption>RFC endorsement at natural issuance</caption>"
        '<thead><tr><th scope="col">Outcome</th><th scope="col">Works</th>'
        f'<th scope="col">Edits issued</th></tr></thead><tbody>{rows}</tbody></table></div>'
        f"<p>{repair_message}</p>"
        f"<p>Conditional on uniform sampling from the fixed edition stratum, the one-sided "
        f"95% upper limit is {upper:,}/{population:,} works with an alteration to their selected "
        f"opening passage. The calculation counts missing works as altered. {inference}</p>"
    )


def edition_census_table(record, sample_raw):
    sample = json.loads(sample_raw)
    cohorts = record["cohorts"]
    original = cohorts["original"]
    if (
        record["original_sample_result_sha256_lf"]
        != hashlib.sha256(sample_raw.replace(b"\r\n", b"\n")).hexdigest()
        or record["version"] != 1
        or record["policy"] != sample["policy"]
        or original["groups"] != sample["groups"]
    ):
        raise ValueError("Census does not preserve the registered sample")
    rows = []
    for key, label, size in (
        ("original", "Original draw", 24),
        ("complement", "Remaining editions", 75),
        ("all", "Full frame", 99),
    ):
        part = cohorts[key]
        n = part["observed"]
        if (
            part["works"] != size
            or not bounded_count(n, size)
            or part["missing"] != size - n
        ):
            raise ValueError("Invalid census denominator")
        groups = part["groups"]
        clean, split, merge = [
            clean_passage_counts(groups[arm], n, clean=arm == "clean")
            for arm in ("clean", "split", "merge")
        ]
        if clean[0] != part["clean_altered"] or clean[1] != part["clean_preserved"]:
            raise ValueError("Census preservation totals disagree")
        if key == "all":
            for arm, metrics in groups.items():
                for field, value in metrics.items():
                    if value != sum(
                        cohorts[p]["groups"][arm].get(field, 0)
                        for p in ("original", "complement")
                    ):
                        raise ValueError("Census totals disagree with the partition")
        rows.append(
            f'<tr><th scope="row">{label}</th><td>{n}/{size}</td><td>{clean[0]}</td>'
            f"<td>{split[1]}</td><td>{merge[1]}</td></tr>"
        )
    full = cohorts["all"]
    h, m = full["clean_altered"], full["missing"]
    expected = {
        "denominator": 99,
        "numerator": [h, h + m],
        "lower_exceeds_1_per_500": 500 * h > 99,
        "supports_at_most_1_per_500": 500 * (h + m) <= 99,
    }
    if record["clean_alteration_fraction_range"] != expected:
        raise ValueError("Census risk range disagrees with counts")
    range_text = (
        f"{h}/99 altered passages"
        if not m
        else f"between {h} and {h + m} altered passages in 99"
    )
    return (
        '<h3 id="edition-census">Edition census</h3>'
        '<div class="table-wrap" role="region" aria-label="Edition census results" tabindex="0"><table>'
        "<caption>One designated passage per edition. Each observed passage also received one planted error in each direction.</caption>"
        '<thead><tr><th scope="col">Cohort</th><th scope="col">Observed</th><th scope="col">Publisher passages altered</th>'
        '<th scope="col">SPLIT restored</th><th scope="col">MERGE restored</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div><p>The full pinned frame contains {range_text}. '
        "The two repair columns count exact restorations of artificial spacing errors.</p>"
    )


def edition_context_panel(available):
    refs = (
        (EDITION_CONTEXT_PROTOCOL, "Same-edition protocol"),
        (EDITION_CONTEXT_REPORT, "Scientific results and replay"),
        (EDITION_CONTEXT_RESULT, "Comparison record"),
        (EDITION_CONTEXT_VERIFICATION, "Independent verification"),
    )
    if not any(path in available for path, _ in refs):
        return ""
    try:
        raw = available[EDITION_CONTEXT_RESULT]
        report = json.loads(raw)
        audit = json.loads(available[EDITION_CONTEXT_VERIFICATION])
        census_raw = available[CLEAN_CENSUS_RESULT]
        census = json.loads(census_raw)["cohorts"]["all"]
        totals = {
            kind: {key: arm["totals"] for key, arm in measure["arms"].items()}
            for kind, measure in report["conditions"].items()
        }
        works = census["observed"]
        if (
            report["version"] != 1
            or audit["version"] != 1
            or not re.fullmatch(r"[0-9a-f]{64}", report["private_witness_sha256"])
            or audit["private_witness_sha256"] != report["private_witness_sha256"]
            or audit["context_manifest_sha256"]
            != report["bindings"]["context_manifest_sha256"]
            or audit["report_sha256_lf"]
            != hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
            or report["bindings"]["census_sha256_lf"]
            != hashlib.sha256(census_raw.replace(b"\r\n", b"\n")).hexdigest()
            or set(totals) != {"clean", "split", "merge"}
            or any(m["observed_works"] != works for m in report["conditions"].values())
            or audit["verified_works"] != works
            or audit["verified_outcomes"] != 3 * works
            or totals != audit["totals"]
            or report["development_gate"] != audit["development_gate"]
            or report["missing_by_kind"] != census["missing_by_kind"]
        ):
            raise ValueError("Edition evidence disagrees")
        rows = []
        for arm, label in (
            ("rfc", "Frozen RFC"),
            ("veto", "Same-edition veto"),
            ("combined", "Same-edition combined"),
            ("shuffled", "Other-edition context"),
            ("combined_local", "Local odds at combined budget"),
            ("combined_allocation", "Allocation control at combined budget"),
        ):
            scores = [totals[kind][arm] for kind in ("clean", "split", "merge")]
            if any(score["works"] != works for score in scores):
                raise ValueError("Edition denominator differs")
            clean, split, merge = [
                scores[0]["works_altered"],
                scores[1]["exact"],
                scores[2]["exact"],
            ]
            if not all(
                bounded_count(value, works) for value in (clean, split, merge)
            ) or any(
                type(score["edits"]) is not int or score["edits"] < 0
                for score in scores
            ):
                raise ValueError("Edition metric out of bounds")
            rows.append(
                f'<tr><th scope="row">{label}</th><td>{clean}/{works}</td>'
                f"<td>{split}/{works} · {scores[1]['edits']} edits</td>"
                f"<td>{merge}/{works} · {scores[2]['edits']} edits</td></tr>"
            )
        gates = report["development_gate"]
        statuses = [
            gates[key]["status"]
            for key in ("veto", "combined", "same_work_attribution")
        ]
        if any(status not in {"PASS", "FAIL", "OPEN"} for status in statuses):
            raise ValueError("Invalid edition study status")
        verification = (
            '<div class="table-wrap" role="region" aria-label="Same-edition comparison" tabindex="0"><table>'
            f'<caption>Paired development replays. {census["missing"]} editions lacked an eligible paragraph.</caption>'
            '<thead><tr><th scope="col">Policy</th><th scope="col">Publisher passages altered</th>'
            '<th scope="col">Planted SPLIT restored</th><th scope="col">Planted MERGE restored</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>'
            f"<p>Veto <strong>{statuses[0]}</strong> · Combined <strong>{statuses[1]}</strong> "
            f"· Benefit attributable to the same edition <strong>{statuses[2]}</strong></p>"
        )
    except (KeyError, TypeError, ValueError, AttributeError):
        available.pop(EDITION_CONTEXT_RESULT, None)
        available.pop(EDITION_CONTEXT_VERIFICATION, None)
        verification = "<p>Verified same-edition outcomes are unavailable.</p>"
    links = " · ".join(
        f'<a href="evidence/{path.as_posix()}">{label}</a>'
        for path, label in refs
        if path in available
    )
    return (
        '<section id="edition-context" aria-labelledby="edition-context-heading">'
        '<h3 id="edition-context-heading">Does same-edition context improve correction?</h3>'
        f'{verification}{f"<p>{links}</p>" if links else ""}</section>'
    )


def clean_passage_panel(root, available):
    result_path = root / CLEAN_PASSAGE_RESULT
    if not result_path.is_file() and CLEAN_PASSAGE_PROTOCOL not in available:
        return ""
    references = [(CLEAN_PASSAGE_PROTOCOL, "Passage protocol")]
    try:
        raw = result_path.read_bytes()
        counts = clean_passage_development(json.loads(raw))
    except FileNotFoundError:
        counts = "<p>Scored passage outcomes are unavailable.</p>"
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        counts = "<p>Passage outcomes could not be verified for display.</p>"
    else:
        available[CLEAN_PASSAGE_RESULT] = raw
        references += [
            (CLEAN_PASSAGE_REPORT, "Passage results and interpretation"),
            (CLEAN_PASSAGE_RESULT, "Passage result record"),
        ]
        if (root / CLEAN_CENSUS_RESULT).is_file():
            try:
                census_raw = (root / CLEAN_CENSUS_RESULT).read_bytes()
                counts += edition_census_table(json.loads(census_raw), raw)
            except (OSError, KeyError, TypeError, ValueError, AttributeError):
                counts += "<p>Census counts could not be verified for display.</p>"
            else:
                available[CLEAN_CENSUS_RESULT] = census_raw
                references.extend(
                    (
                        (CLEAN_CENSUS_REPORT, "Census and matched controls"),
                        (CLEAN_CENSUS_RESULT, "Census record"),
                    )
                )
    links = " · ".join(
        f'<a href="evidence/{path.as_posix()}">{label}</a>'
        for path, label in references
        if path in available
    )
    return (
        '<section class="panel" id="clean-passage"><h2>Publisher passage preservation</h2>'
        f'{counts}{f"<p>{links}</p>" if links else ""}{edition_context_panel(available)}</section>'
    )


def known_boundary_failures(files):
    raw = files[EDITION_VOTES_RESULT].replace(b"\r\n", b"\n")
    report = json.loads(raw)
    audit = json.loads(files[EDITION_VOTES_VERIFICATION])
    conditions = report["conditions"]
    if (
        report["version"] != 1
        or audit["version"] != 1
        or audit["diagnosis_sha256_lf"] != hashlib.sha256(raw).hexdigest()
        or audit["conditions"] != conditions
        or (audit["checked_works"], audit["checked_condition_inputs"]) != (96, 288)
        or any(
            report[key]
            != hashlib.sha256(files[path].replace(b"\r\n", b"\n")).hexdigest()
            for key, path in (
                ("edition_report_sha256_lf", EDITION_CONTEXT_RESULT),
                ("edition_verification_sha256_lf", EDITION_CONTEXT_VERIFICATION),
            )
        )
    ):
        raise ValueError("Edition vote evidence differs")
    clean = conditions["clean"]["altered_by_both"]
    clean_histogram = clean["paragraph_votes"]["same_work"]["histogram"]
    if (
        clean["inputs"] != 1
        or clean["focal_positions"] != 1
        or clean_histogram != [{"desired": 0, "rival": 0, "positions": 1}]
    ):
        raise ValueError("Unexpected extent of the known clean-passage failure")
    absent = single = total = 0
    for direction in ("split", "merge"):
        group = conditions[direction]["missed_control_only_repairs"]
        total += group["inputs"]
        if not (
            group["inputs"]
            == group["focal_positions"]
            == group["focal_positions_in_high_confidence_pool"]
        ):
            raise ValueError("Unexpected eligibility in the diagnostic")
        for row in group["paragraph_votes"]["same_work"]["histogram"]:
            if (
                row["rival"] != 0
                or row["desired"] not in (0, 1)
                or type(row["positions"]) is not int
                or row["positions"] <= 0
            ):
                raise ValueError("Unexpected support in the missed repairs")
            if row["desired"] == 0:
                absent += row["positions"]
            else:
                single += row["positions"]
    if total != absent + single or total == 0:
        raise ValueError("Incomplete diagnostic histogram")
    return (
        "<h3>Why did the publisher-passage rule miss cases?</h3>"
        "<p>Other eligible paragraphs in the same XHTML resource contained neither "
        "spelling at the known false split (0 versus 0). For repairs found only by "
        f"the old controls, {absent}/{total} had no occurrence of the intended spelling "
        f"and {single}/{total} had one. All {total} edits were eligible. "
        "The same-work rule required at least two distinct supporting paragraphs.</p>"
    )


def natural_ocr_comparison(files):
    raw = files[ICDAR_ENDORSEMENT_RESULT].replace(b"\r\n", b"\n")
    report = json.loads(raw)
    audit = json.loads(files[ICDAR_ENDORSEMENT_VERIFICATION])
    status = report["status"]
    budget = report["rfc_issuance"]
    if (
        report["version"] != 1
        or audit["version"] != 1
        or audit["checked_members"] != 48
        or len(report["members"]) != 48
        or len({member["path"] for member in report["members"]}) != 48
        or audit["report_sha256_lf"] != hashlib.sha256(raw).hexdigest()
        or audit["private_witness_sha256"] != report["private_witness_sha256"]
        or not re.fullmatch(r"[0-9a-f]{64}", report["private_witness_sha256"])
        or audit["conditional_status"] != status
        or type(budget) is not int
        or budget < 0
        or status not in ({"PASS", "FAIL"} if budget else {"INDETERMINATE"})
    ):
        raise ValueError("ICDAR endorsement evidence differs")
    rows = []
    arm_nets = {}
    policies = [("copy", "Unchanged OCR"), ("rfc", "RFC endorsement")]
    if budget:
        policies += [
            ("local", "Local ranking at equal issuance"),
            ("allocation", "Allocation control at equal issuance"),
        ]
    for arm, label in policies:
        directions = report["arms"][arm]["directions"]
        if set(directions) != {"insert_space", "delete_space"}:
            raise ValueError("ICDAR edit directions differ")
        metrics = ("gains", "losses", "unscorable_edits", "edits")
        if any(
            type(row[key]) is not int or row[key] < 0
            for row in directions.values()
            for key in metrics
        ):
            raise ValueError("Invalid ICDAR counts")
        gains, losses, unknown, issued = (
            sum(row[key] for row in directions.values()) for key in metrics
        )
        net = gains - losses
        if (
            gains + losses + unknown != issued
            or issued != (0 if arm == "copy" else budget)
            or net != sum(row["net"] for row in directions.values())
        ):
            raise ValueError("ICDAR issuance or balance differs")
        arm_nets[arm] = net
        rows.append(
            f'<tr><th scope="row">{label}</th><td>{issued}</td><td>{gains}</td>'
            f"<td>{losses}</td><td>{unknown}</td><td>{net:+d}</td></tr>"
        )
    sensitivity = {}
    for arm in ("local", "allocation") if budget else ():
        pair = report["paired_against_controls"][arm]
        rfc_only = pair["only_rfc"].values()
        control_only = pair["only_control"].values()
        difference = sum(row["gains"] - row["losses"] for row in rfc_only) - sum(
            row["gains"] - row["losses"] for row in control_only
        )
        unknown = sum(row["unscorable_edits"] for row in (*rfc_only, *control_only))
        if difference != arm_nets["rfc"] - arm_nets[arm]:
            raise ValueError("ICDAR paired balance differs")
        sensitivity[arm] = [difference - unknown, difference + unknown]
    if audit["paired_full_net_sensitivity"] != sensitivity:
        raise ValueError("ICDAR paired recount differs")
    return (
        "<h3>Can RFC evidence repair natural OCR errors?</h3>"
        "<p>The 48 ICDAR English members were already used to score the unrestricted policy. "
        "This comparison reuses their organizer-provided alignments.</p>"
        '<div class="table-wrap" role="region" aria-label="ICDAR English comparison" tabindex="0"><table>'
        "<caption>Space insertions and deletions at aligned letter anchors</caption>"
        '<thead><tr><th scope="col">Policy</th><th scope="col">Edits</th>'
        '<th scope="col">Repairs</th><th scope="col">Correct gaps broken</th>'
        '<th scope="col">Unscorable edits</th><th scope="col">Net repairs</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
        f"<p>Registered ICDAR result <strong>{status}</strong>.</p>"
    )


def readable_distance_panel(files):
    raw = files[READABLE_DISTANCE_RESULT].replace(b"\r\n", b"\n")
    report = json.loads(raw)
    audit = json.loads(files[READABLE_DISTANCE_VERIFICATION])
    endorsement_raw = files[ICDAR_ENDORSEMENT_RESULT].replace(b"\r\n", b"\n")
    endorsement = json.loads(endorsement_raw)
    earlier_audit_raw = files[ICDAR_ENDORSEMENT_VERIFICATION].replace(b"\r\n", b"\n")
    paths = [row["path"] for row in report["members"]]
    bindings = report["bindings"]
    if (
        report["version"] != 1
        or audit["version"] != 1
        or audit["readable_report_sha256_lf"] != hashlib.sha256(raw).hexdigest()
        or bindings["endorsement_report_sha256_lf"]
        != hashlib.sha256(endorsement_raw).hexdigest()
        or bindings["endorsement_verification_sha256_lf"]
        != hashlib.sha256(earlier_audit_raw).hexdigest()
        or bindings["private_witness_sha256"] != audit["private_witness_sha256"]
        or audit["private_witness_sha256"] != endorsement["private_witness_sha256"]
        or bindings["listing_sha256"] != endorsement["bindings"]["listing_sha256"]
        or paths != [row["path"] for row in endorsement["members"]]
        or len(set(paths)) != len(paths)
        or len(paths) != audit["checked_members"]
        or len(paths) != 48
        or endorsement["rfc_issuance"] != 24
        or audit["checked_isolated_rfc_edits"] != 24
        or sum(row["readable_runs"] for row in report["members"])
        != audit["checked_readable_runs"]
    ):
        raise ValueError("Readable-distance attestation differs")
    reference = report["readable_reference_chars"]
    if (
        not bounded_count(reference, 198684)
        or sum(row["reference_chars"] for row in report["members"]) != reference
    ):
        raise ValueError("Readable reference coverage differs")
    isolated = report["rfc_isolated"]
    outcomes = ("improves", "unchanged", "worsens", "masked")
    for group, count in (("scorable", 3), ("unscorable", 21)):
        values = isolated[group]
        if (
            set(values) != set(outcomes)
            or not all(bounded_count(value, count) for value in values.values())
            or sum(values.values()) != count
        ):
            raise ValueError("Isolated RFC classifications differ")
    arms = report["arms"]
    rfc_edits = arms["rfc"]["edits"]
    kept = sum(row["kept"] for row in rfc_edits.values())
    masked = sum(row["excluded"] for row in rfc_edits.values())
    if (
        kept + masked != 24
        or masked != sum(row["masked"] for row in isolated.values())
        or sum(row["improves"] - row["worsens"] for row in isolated.values())
        != audit["rfc_interactions"]["sum_isolated_reduction"]
    ):
        raise ValueError("Readable RFC coverage differs")
    copy = arms["copy"]["readable_distance"]
    rfc = arms["rfc"]["readable_distance"]
    rows = []
    for name, label in (
        ("copy", "Unchanged OCR"),
        ("rfc", "RFC endorsement"),
        ("local", "Local ranking at equal issuance"),
        ("allocation", "Allocation control at equal issuance"),
        ("unrestricted", "Unrestricted local ranking"),
    ):
        distance = arms[name]["readable_distance"]
        if (
            type(distance) is not int
            or distance < 0
            or distance
            != sum(row["arms"][name]["distance"] for row in report["members"])
        ):
            raise ValueError("Readable distance totals differ")
        rows.append(
            f'<tr><th scope="row">{label}</th><td>{distance:,}</td><td>{copy - distance:+,d}</td></tr>'
        )
    criteria = {}
    for name in ("copy", "local", "allocation"):
        reduction = arms[name]["readable_distance"] - rfc
        if report["contrasts"][name]["distance_reduction"] != reduction:
            raise ValueError("Readable contrast differs")
        criteria[name] = reduction > 0
    status = (
        "INDETERMINATE"
        if not reference or not kept
        else "PASS" if all(criteria.values()) else "FAIL"
    )
    if (
        report["criteria"] != criteria
        or report["status"] != status
        or audit["status"] != status
        or audit["rfc_interactions"]["joint_reduction"] != copy - rfc
    ):
        raise ValueError("Readable-distance criterion differs")
    if not reference or not kept:
        return "<p>Readable-distance comparison is indeterminate because readable reference coverage or RFC issuance is empty.</p>"
    isolated_rows = "".join(
        f'<tr><th scope="row">{label}</th>'
        + "".join(f"<td>{isolated[group][outcome]}</td>" for outcome in outcomes)
        + "</tr>"
        for group, label in (
            ("scorable", "Anchor scorable"),
            ("unscorable", "Anchor unscorable"),
        )
    )
    return (
        "<h3>Do the same edits improve readable transcription?</h3>"
        "<p>This secondary analysis reuses all 48 exposed ICDAR files. "
        "Character edit distances are summed within readable alignment runs. "
        "They measure transcription change under each policy. The aligned-gap comparison "
        "above requires matching letters on both sides of each edited boundary.</p>"
        '<div class="table-wrap" role="region" aria-label="Readable transcription comparison" tabindex="0"><table>'
        f"<caption>Summed edit distance over {reference:,} reference characters</caption>"
        '<thead><tr><th scope="col">Policy</th><th scope="col">Distance</th>'
        '<th scope="col">Reduction versus unchanged OCR</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>'
        "<details><summary>Inspect the effect of each RFC edit in isolation</summary>"
        '<div class="table-wrap" role="region" aria-label="Isolated RFC edits" tabindex="0"><table>'
        f"<caption>{kept} of 24 edits fall within readable runs</caption>"
        '<thead><tr><th scope="col">Earlier anchor label</th>'
        '<th scope="col">Improves</th><th scope="col">Unchanged</th>'
        '<th scope="col">Worsens</th><th scope="col">Masked</th></tr></thead>'
        f"<tbody>{isolated_rows}</tbody></table></div></details>"
        f"<p>Registered readable-distance result <strong>{status}</strong>.</p>"
    )


GUARD_POLICIES = {
    "copy": "Unchanged OCR",
    "rfc": "Full RFC endorsement",
    "guard": "Neighbouring-word guard",
    "native": "Native ranking, same edit counts",
    "hash": "Hash draw, same edit counts",
}
GUARD_DIRECTIONS = ("insert_space", "delete_space")


def guard_arm_summary(rows, copy_rows, pool):
    counts = {
        kind: {side: 0 for side in GUARD_DIRECTIONS} for kind in ("issued", "readable")
    }
    outcomes = Counter(improved=0, tied=0, worsened=0)
    anchors = dict.fromkeys(("anchor_gains", "anchor_losses", "anchor_unscorable"), 0)
    distance = reduction = coverage = 0
    for row, base, possible in zip(rows, copy_rows, pool, strict=True):
        delta = base["distance"] - row["distance"]
        if not bounded_count(row["distance"], 198684):
            raise ValueError("Invalid guard member distance")
        for side in GUARD_DIRECTIONS:
            issued, readable = row["issued"][side], row["readable"][side]
            if not bounded_count(issued, possible["issued"][side]) or not bounded_count(
                readable, issued
            ):
                raise ValueError("Invalid guard member issuance")
            counts["issued"][side] += issued
            counts["readable"][side] += readable
        total = sum(row["issued"].values())
        if (
            set(row["issued"]) != set(GUARD_DIRECTIONS)
            or set(row["readable"]) != set(GUARD_DIRECTIONS)
            or any(not bounded_count(row[key], total) for key in anchors)
            or sum(row[key] for key in anchors) != total
            or abs(delta) > sum(row["readable"].values())
        ):
            raise ValueError("Invalid guard member outcomes")
        for key in anchors:
            anchors[key] += row[key]
        distance += row["distance"]
        reduction += delta
        coverage += bool(total)
        outcomes["improved" if delta > 0 else "worsened" if delta < 0 else "tied"] += 1
    return {
        **counts,
        **anchors,
        "distance": distance,
        "reduction": reduction,
        "member_outcomes": dict(outcomes),
    }, coverage


def check_guard_frontier(frontier, arms):
    budget, pool = arms["guard"]["issued"], arms["rfc"]["issued"]
    selected, copy = arms["guard"]["distance"], arms["copy"]["distance"]
    expected = comb(pool["insert_space"], budget["insert_space"]) * comb(
        pool["delete_space"], budget["delete_space"]
    )
    bins = {}
    for row in frontier["distance_counts"]:
        distance, count = row["distance"], row["subsets"]
        if (
            not bounded_count(distance, 198684)
            or abs(distance - copy) > sum(budget.values())
            or not bounded_count(count, expected)
            or count == 0
            or distance in bins
        ):
            raise ValueError("Invalid matched subset distribution")
        bins[distance] = count
    better = sum(count for distance, count in bins.items() if distance < selected)
    equal = bins.get(selected, 0)
    if (
        not equal
        or list(bins) != sorted(bins)
        or sum(bins.values()) != expected
        or bins.get(arms["native"]["distance"], 0) == 0
        or bins.get(arms["hash"]["distance"], 0) == 0
        or frontier["budget"] != budget
        or frontier["pool"] != pool
        or frontier["subset_count"] != expected
        or frontier["all_budgets_subset_count"] != 2 ** sum(pool.values())
        or frontier["copy_distance"] != copy
        or frontier["full_rfc_distance"] != arms["rfc"]["distance"]
        or frontier["guard_distance"] != selected
        or frontier["best_distance"] != min(bins)
        or frontier["worst_distance"] != max(bins)
        or frontier["better_than_guard"] != better
        or frontier["equal_to_guard"] != equal
        or frontier["worse_than_guard"] != expected - better - equal
        or frontier["beat_copy"]
        != sum(n for distance, n in bins.items() if distance < copy)
    ):
        raise ValueError("Matched subset distribution differs")
    return bins


def context_guard_panel(files):
    guard_raw, _, frontier_raw, _ = (
        files[path].replace(b"\r\n", b"\n") for path in CONTEXT_GUARD_FILES
    )
    report, audit, frontier, frontier_audit = (
        json.loads(files[path]) for path in CONTEXT_GUARD_FILES
    )
    readable_raw = files[READABLE_DISTANCE_RESULT].replace(b"\r\n", b"\n")
    prior = json.loads(readable_raw)
    guard_sha = hashlib.sha256(guard_raw).hexdigest()
    readable_sha = hashlib.sha256(readable_raw).hexdigest()
    bindings = report["bindings"]
    source = prior["bindings"]
    witness = source["private_witness_sha256"]
    members = report["members"]
    if (
        any(item["version"] != 1 for item in (report, audit, frontier, frontier_audit))
        or audit["guard_report_sha256_lf"] != guard_sha
        or audit["private_witness_sha256"] != witness
        or audit["checked_rfc_edits"] != 24
        or bindings["readable_report_sha256_lf"] != readable_sha
        or any(bindings[key] != value for key, value in source.items())
        or frontier["bindings"]
        != {
            "guard_sha256_lf": guard_sha,
            "readable_sha256_lf": readable_sha,
            "witness_sha256": witness,
            "listing_sha256": source["listing_sha256"],
        }
        or frontier_audit["verified"] is not True
        or frontier_audit["frontier_sha256_lf"]
        != hashlib.sha256(frontier_raw).hexdigest()
        or frontier_audit["guard_sha256_lf"] != guard_sha
        or frontier_audit["checked_local_subsets"] != frontier["local_subsets_measured"]
        or len(members) != 48
        or any(
            count != len(members)
            for count in (
                audit["checked_members"],
                frontier["members"],
                frontier_audit["checked_members"],
            )
        )
    ):
        raise ValueError("Context guard evidence attestation differs")
    copy_rows = [member["arms"]["copy"] for member in members]
    pool_rows = [member["arms"]["rfc"] for member in members]
    for member, before in zip(members, prior["members"], strict=True):
        old_issuance = {
            side: counts["kept"] + counts["excluded"]
            for side, counts in before["arms"]["rfc"]["edits"].items()
        }
        if (
            member["path"] != before["path"]
            or member["readable_reference_chars"] != before["reference_chars"]
            or member["arms"]["rfc"]["issued"] != old_issuance
            or any(
                member["arms"][name]["distance"] != before["arms"][name]["distance"]
                for name in ("copy", "rfc")
            )
            or any(member["arms"]["copy"]["issued"].values())
        ):
            raise ValueError("Frozen context guard member differs")
    reference = sum(member["readable_reference_chars"] for member in members)
    if (
        not bounded_count(reference, 198684)
        or report["readable_reference_chars"] != reference
    ):
        raise ValueError("Context guard reference coverage differs")
    arms, coverage = {}, {}
    for name in GUARD_POLICIES:
        arms[name], coverage[name] = guard_arm_summary(
            [member["arms"][name] for member in members], copy_rows, pool_rows
        )
    kept = arms["guard"]
    selected = sum(kept["issued"].values())
    isolated = {
        key: sum(row["guard_isolated"][key] for row in members)
        for key in ("improves", "unchanged", "worsens", "masked")
    }
    helpful = sum(row["improves"] for row in prior["rfc_isolated"].values())
    if (
        arms != report["arms"]
        or sum(arms["rfc"]["issued"].values()) != 24
        or isolated != report["guard_isolated"]
        or not all(bounded_count(value, selected) for value in isolated.values())
        or sum(isolated.values()) != selected
        or isolated["improves"] > helpful
        or isolated["masked"] != selected - sum(kept["readable"].values())
    ):
        raise ValueError("Context guard totals differ")
    criteria = {
        "selective": 0 < selected < 24,
        "all_issued_readable": all(
            row["issued"] == row["readable"] for row in arms.values()
        ),
        "direction_matched": all(
            kept["issued"] == arms[name]["issued"] for name in ("native", "hash")
        ),
        **{
            f"beats_{name}": kept["distance"] < arms[name]["distance"]
            for name in ("copy", "native", "hash")
        },
        "retains_three_helpful": isolated["improves"] >= 3,
    }
    if not (
        reference and criteria["all_issued_readable"] and criteria["direction_matched"]
    ):
        status = "INDETERMINATE"
    else:
        status = "PASS" if all(criteria.values()) else "FAIL"
    if (
        report["criteria"] != criteria
        or report["status"] != status
        or audit["status"] != status
    ):
        raise ValueError("Context guard verdict differs")
    bins = check_guard_frontier(frontier, arms)
    rows = "".join(
        f'<tr><th scope="row">{label}</th><td>{row["issued"]["insert_space"]}</td>'
        f'<td>{row["issued"]["delete_space"]}</td><td>{coverage[name]}</td>'
        f'<td>{row["distance"]:,}</td><td>{row["reduction"]:+,d}</td></tr>'
        for name, label in GUARD_POLICIES.items()
        for row in (arms[name],)
    )
    peak = max(bins.values())
    bin_rows = "".join(
        f'<tr><th scope="row">{distance:,}{" (lexical rule)" if distance == kept["distance"] else ""}</th>'
        f'<td>{distance - arms["copy"]["distance"]:+,d}</td>'
        f'<td><meter aria-hidden="true" min="0" max="{peak}" value="{count}"></meter> {count:,}</td></tr>'
        for distance, count in bins.items()
    )
    return (
        "<h3>Can neighbouring words identify safer OCR edits?</h3>"
        "<p>The rule recognizes at least three of four surrounding words before accepting an RFC "
        "proposal. This development comparison uses the same 48 previously exposed files.</p>"
        '<div class="table-wrap" role="region" aria-label="Context guard comparison" tabindex="0"><table>'
        "<caption>Policies within the original 24 RFC proposals</caption>"
        '<thead><tr><th scope="col">Policy</th><th scope="col">Insertions</th>'
        '<th scope="col">Deletions</th><th scope="col">Files edited</th>'
        '<th scope="col">Distance</th><th scope="col">Reduction versus copy</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>"
        f"<p>Registered development result <strong>{status}</strong>. "
        f'The guard retained {isolated["improves"]} of {helpful} RFC edits that individually '
        f'improved distance. Its remaining edits included {isolated["unchanged"]} neutral and '
        f'{isolated["worsens"]} worsening isolated outcomes.</p>'
        "<details><summary>Find what was attainable at the same edit counts</summary>"
        f'<p>{frontier["beat_copy"]:,} of {frontier["subset_count"]:,} subsets beat copying. '
        f'{frontier["better_than_guard"]:,} achieved a smaller distance than the guard. '
        f'Attainable distances ranged from {frontier["best_distance"]:,} to '
        f'{frontier["worst_distance"]:,}. These counts describe the frozen proposals with their '
        "references revealed.</p>"
        '<div class="table-wrap" role="region" aria-label="Matched subset distribution" tabindex="0"><table>'
        "<caption>Joint distance over every direction-matched subset</caption>"
        '<thead><tr><th scope="col">Distance</th><th scope="col">Difference from copy</th>'
        '<th scope="col">Subsets</th></tr></thead>'
        f"<tbody>{bin_rows}</tbody></table></div></details>"
    )


def natural_spacing_panel(files, link_root="evidence/"):
    references = (
        (BOUNDARY_EVIDENCE_REPORT, "Results and scope"),
        (EDITION_VOTES_PROTOCOL, "Publisher diagnosis protocol"),
        (EDITION_VOTES_RESULT, "Publisher diagnosis counts"),
        (EDITION_VOTES_VERIFICATION, "Publisher diagnosis verification"),
        (ICDAR_ENDORSEMENT_PROTOCOL, "ICDAR protocol"),
        (ICDAR_ENDORSEMENT_RESULT, "ICDAR comparison counts"),
        (ICDAR_ENDORSEMENT_VERIFICATION, "ICDAR independent recount"),
        (READABLE_DISTANCE_PROTOCOL, "Readable-distance protocol"),
        (READABLE_DISTANCE_RESULT, "Readable-distance comparison counts"),
        (READABLE_DISTANCE_VERIFICATION, "Readable-distance independent recount"),
        (CONTEXT_GUARD_PROTOCOL, "Context guard protocol"),
        (CONTEXT_GUARD_PROOF, "Context guard Lean proof"),
        (CONTEXT_GUARD_RESULT, "Context guard comparison counts"),
        (CONTEXT_GUARD_VERIFICATION, "Context guard independent recount"),
        (CONTEXT_FRONTIER_RESULT, "Matched subset results"),
        (CONTEXT_FRONTIER_VERIFICATION, "Matched subset independent verification"),
        (BLN600_FRAME, "BLN600 source frame"),
        (BLN600_FRAME_REPORT, "BLN600 source grouping"),
        (
            Path("validation/LEXINORM-NATURAL-SPACING-SOURCE.md"),
            "Natural OCR source assessment",
        ),
    )
    if not any(path in files for path, _ in references[:-1]):
        return ""
    displays = []
    for render, data, audit, label in (
        (
            known_boundary_failures,
            EDITION_VOTES_RESULT,
            EDITION_VOTES_VERIFICATION,
            "Publisher diagnosis",
        ),
        (
            natural_ocr_comparison,
            ICDAR_ENDORSEMENT_RESULT,
            ICDAR_ENDORSEMENT_VERIFICATION,
            "ICDAR comparison",
        ),
        (
            readable_distance_panel,
            READABLE_DISTANCE_RESULT,
            READABLE_DISTANCE_VERIFICATION,
            "Readable-distance comparison",
        ),
    ):
        try:
            displays.append(render(files))
        except (KeyError, TypeError, ValueError, AttributeError):
            files.pop(data, None)
            files.pop(audit, None)
            displays.append(f"<p>{label} awaits verified outcome data.</p>")
    if CONTEXT_GUARD_PROTOCOL in files or any(
        path in files for path in CONTEXT_GUARD_FILES
    ):
        try:
            displays.append(context_guard_panel(files))
        except (KeyError, TypeError, ValueError, AttributeError):
            for path in CONTEXT_GUARD_FILES:
                files.pop(path, None)
            displays.append(
                "<p>Context guard comparison awaits verified outcome data.</p>"
            )
    links = " · ".join(
        f'<a href="{escape(link_root, quote=True)}{path.as_posix()}">{label}</a>'
        for path, label in references
        if path in files
    )
    return (
        '<section class="panel" id="natural-spacing"><h2>Evidence for spacing decisions</h2>'
        f'{"".join(displays)}{f"<p>{links}</p>" if links else ""}</section>'
    )


def intake_panels(source, available):
    data = json.loads(source)
    status = data["status"]
    if data["version"] != "lexinorm-paired-intake-v1" or status not in STATUSES:
        raise ValueError("Invalid paired intake status")
    recorded = data["recorded_on"]
    if not isinstance(recorded, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}", recorded
    ):
        raise ValueError("Invalid paired intake date")
    counts = data["counts"]
    stats = []
    for count_key, target_key, label in (
        ("keep_split_screened", "keep_split_target", "Screened KEEP/SPLIT pairs"),
        ("merge_eligible", "merge_target", "Source-screened natural MERGE cases"),
        ("human_adjudicated", "human_target", "Human-adjudicated cases"),
    ):
        count, target = counts[count_key], counts[target_key]
        if (
            type(count) is not int
            or type(target) is not int
            or not 0 <= count <= target
            or target == 0
        ):
            raise ValueError("Invalid paired intake counts")
        stats.append(
            f'<div class="intake-stat"><dt>{label}</dt><dd>{count}<small>/{target}</small></dd></div>'
        )
    if (
        counts["human_target"]
        != 2 * counts["keep_split_target"] + counts["merge_target"]
        or counts["human_adjudicated"]
        > 2 * counts["keep_split_screened"] + counts["merge_eligible"]
    ):
        raise ValueError("Paired intake totals disagree with the eligible strata")
    if status == "PASS" and (
        counts["keep_split_screened"] != counts["keep_split_target"]
        or counts["merge_eligible"] != counts["merge_target"]
        or counts["human_adjudicated"] != counts["human_target"]
    ):
        raise ValueError("Incomplete reference coverage cannot pass paired intake")
    replay = data["dictionary_replay"]
    if (
        replay["status"] != "VERIFIED_LOCALLY"
        or type(replay["cases"]) is not int
        or replay["cases"] <= 0
        or not re.fullmatch("[a-f0-9]{64}", replay["sha256"])
    ):
        raise ValueError("Invalid local dictionary replay status")
    strip = f'<dl class="intake-strip">{"".join(stats)}</dl>'
    screened = 2 * counts["keep_split_screened"] + counts["merge_eligible"]
    next_step = "Fill the planned strata and record two independent human judgments before sealing."
    if screened == counts["human_target"]:
        next_step = "Source screening reached the planned quotas."
        if counts["human_adjudicated"] < counts["human_target"]:
            next_step += (
                " Complete two independent human judgments per case before sealing."
            )
    term_note = ""
    if "source_terms" in data:
        terms = data["source_terms"]
        term_keys = ("complete", "declaration_only", "unresolved")
        if (
            not isinstance(terms, dict)
            or set(terms) != set(term_keys)
            or any(type(terms[k]) is not int or terms[k] < 0 for k in term_keys)
            or sum(terms.values()) != screened
        ):
            raise ValueError("Invalid source reuse terms counts")
        term_note = f'<p>Source reuse terms have complete evidence for {terms["complete"]}/{screened} cases.'
        if terms["declaration_only"] or terms["unresolved"]:
            term_note += (
                f' Cases with a declaration only ({terms["declaration_only"]}) and unresolved cases '
                f'({terms["unresolved"]}) still need verification.'
            )
        term_note += "</p>"
    packet_version = data.get("packet", {}).get("version")
    if packet_version == 5:
        term_note += (
            "<p>Version 5 replaced two cases with incomplete terms and two with "
            "development-source overlaps. The original SPLIT mates remain in the packet.</p>"
        )
    batch_links = " · ".join(
        f'<a href="evidence/{path.as_posix()}">{label}</a>'
        for path, label in (
            (INTAKE_V5_REPORT, "Version 5 intake report"),
            (
                INTAKE_V4_REPORT,
                (
                    "Version 4 intake history"
                    if packet_version == 5
                    else "Source intake report"
                ),
            ),
            (INTAKE_EXTENSION, "Intake extension verifier"),
        )
        if path in available
    )
    batch_links_paragraph = f"<p>{batch_links}</p>" if batch_links else ""
    index = (
        '<section class="index-intake"><h2>Reference intake</h2>'
        f'<p>Source-screening status on <time datetime="{recorded}">{recorded}</time></p>{strip}'
        f"<p>{next_step}</p>{term_note}"
        '<p><a href="dashboard.html#evidence-gaps">See the evidence gaps and next tests</a></p>'
        f"{batch_links_paragraph}</section>"
    )
    links = " · ".join(
        f'<a href="evidence/{path.as_posix()}">{label}</a>'
        for path, label in (
            (INTAKE_STATUS, "Intake record"),
            (PAIRED_PROTOCOL, "Matched boundary protocol"),
            (DECISION_REVIEW, "Can a local model review these cases?"),
            (COMPOUND_REPORT, "Split-veto report"),
            (DICTIONARY_REPLAY, "Dictionary replay and hashes"),
        )
        if path in available
    )
    dashboard = (
        '<section class="study-roadmap panel" id="evidence-gaps"><h2>Evidence gaps</h2>'
        f'<p>Prospective reference intake {badge(status)}</p>{strip}<div class="gap-grid">'
        f"<div><h3>Independent references</h3><p>{next_step}</p>{term_note}</div>"
        "<div><h3>Text preservation and retention</h3><p>Prevent at least one false KEEP edit, "
        "introduce none, and retain every previously exact split and merge.</p></div>"
        "<div><h3>External replay</h3>"
        f'<p>Local dictionary rebuild verified against a {replay["cases"]}-case replay. '
        "Independent access still requires the exact inputs and authorization.</p></div></div>"
        f'<p class="gap-links">{" · ".join(filter(None, (links, batch_links)))}</p></section>'
    )
    return index, dashboard


def commit_oracle_panel(files, href_root="evidence/"):
    bundle = (
        (COMMIT_ORACLE_PROTOCOL, "Commit-verification protocol"),
        (COMMIT_ORACLE_REPORT, "Acquisition results"),
        (COMMIT_ORACLE_RESULT, "Acquisition data"),
        (SILVER_PROTOCOL, "Prospective silver protocol"),
    )
    links = [
        f'<a href="{escape(href_root + path.as_posix(), quote=True)}">{label}</a>'
        for path, label in bundle
        if path in files
    ]
    if not links:
        return ""
    body = "<p>Acquisition counts are unavailable.</p>"
    if COMMIT_ORACLE_RESULT in files:
        fields = (
            ("available_repositories", "Repositories available"),
            ("atomic_commits", "Atomic space-edit commits"),
            ("surviving_repairs", "Repairs that survived"),
            (
                "tested_push_repairs",
                "Repairs with named test-step evidence on the exact push",
            ),
        )
        try:
            cohort = json.loads(files[COMMIT_ORACLE_RESULT])["cohort"]
            available, atomic, survived, tested = values = [
                cohort[key] for key, _ in fields
            ]
            if (
                any(type(value) is not int or value < 0 for value in values)
                or not tested <= survived <= atomic
                or (atomic and not available)
            ):
                raise ValueError("Invalid acquisition cascade")
        except (TypeError, ValueError, KeyError):
            body = "<p>Acquisition counts could not be verified for display.</p>"
        else:
            elements = [
                f'<div class="intake-stat"><dt>{label}</dt><dd>{value}</dd></div>'
                for (_, label), value in zip(fields, values)
            ]
            body = f'<dl class="intake-strip">{"".join(elements)}</dl>'
    return (
        '<section class="panel" id="commit-oracle"><h2>Natural commit-verified oracle</h2>'
        "<p>The pilot records atomic spacing edits and checks whether the revised line "
        "persists in the pinned history. A matching push receipt can record a named test "
        "or compilation step. A boundary-sensitive test must also reject the opposite form. "
        "The local three-model silver panel is a separate prospective measurement.</p>"
        f'{body}<p>{" · ".join(links)}</p></section>'
    )


def setup_attrition(saved, href):
    lines = saved["sides"]["corrupt"]
    pooled = lines["arms"]["pooled"]
    total = lines["initially_wrong"]
    generated = lines["arms"]["threshold"]["outcomes"]["wrong_reachable"]
    retained = pooled["outcomes"]["wrong_reachable"]
    repaired = pooled["vs_unchanged"]["gains"]
    losses = pooled["vs_unchanged"]["losses"]
    if (
        saved["version"] != "lexinorm-ranked-gaps-verified-v1"
        or not all(
            type(n) is int for n in (total, generated, retained, repaired, losses)
        )
        or not 0 <= repaired <= retained <= generated <= total
        or total == 0
        or not bounded_count(losses, lines["initially_right"])
    ):
        raise ValueError(
            "Expected nested exact-repair counts from the ranked-gap development replay"
        )
    steps = (
        ("Initially inexact lines", total),
        ("Reachable using any generated gap", generated),
        (
            f"Reachable after retaining {pooled['budget']['filled']} proposals across the cohort",
            retained,
        ),
        ("Restored by blind selection", repaired),
    )
    rows = "".join(
        f"<dt>{label}</dt><dd><strong>{count} / {total}</strong>"
        f'<span class="ocr-bar" aria-hidden="true"><b style="width:{100 * count / total:.4f}%"></b></span></dd>'
        for label, count in steps
    )
    return (
        '<figure id="repair-attrition" class="line-figure attrition" aria-labelledby="attrition-caption">'
        '<figcaption id="attrition-caption"><strong>Where does complete repair become impossible?</strong> '
        "English ACL development replay. Each bar uses the same initially erroneous lines. "
        "The first two reachability counts allow an evaluator to choose edits with the reference in hand.</figcaption>"
        f"<dl>{rows}</dl><details><summary>Which decision would these losses change?</summary>"
        f"<p>Generation left {total - generated} lines without an admissible exact repair. "
        f"The fixed-budget shortlist lost {generated - retained} more. Blind selection restored {repaired} "
        f"of the {retained} still reachable. On a separate denominator, the same policy spoiled "
        f'{losses} of {lines["initially_right"]} initially exact lines. '
        "Improving the final selector alone cannot bring an absent reference back into this shortlist.</p></details>"
        f'<a href="{href}">Frozen proposal, reachability and outcome counts</a></figure>'
    )


def ajmc_json(files, path):
    raw = files[path].replace(b"\r\n", b"\n")
    result = json.loads(raw)
    if result["version"] != 1:
        raise ValueError("Unknown AjMC record version")
    return result, hashlib.sha256(raw).hexdigest()


def ajmc_locator_counts(row):
    total = row["mentions"]
    statuses = {"insufficient", "no_match", "ambiguous", "unique"}
    adjusted = row["provisional_equal"] + row["provisional_changed"]
    if (
        not bounded_count(total, 100_000)
        or any(
            not bounded_count(value, total)
            for name, value in row.items()
            if name not in ("correct", "wrong")
        )
        or any(
            row[name].keys() != statuses
            or not all(bounded_count(n, total) for n in row[name].values())
            or sum(row[name].values()) != total
            for name in ("correct", "wrong")
        )
        or row["correct"]["insufficient"] != row["wrong"]["insufficient"]
        or row["unique_correct_equal"] + row["unique_correct_changed"]
        != row["correct"]["unique"]
        or adjusted + row["dual_unique"] != row["correct"]["unique"]
        or row["dual_unique"] > row["wrong"]["unique"]
        or row["provisional_equal"] > row["unique_correct_equal"]
        or row["provisional_changed"] > row["unique_correct_changed"]
        or row["provisional_single_literal_qid"]
        > min(adjusted, row["single_literal_qid"])
    ):
        raise ValueError("AjMC location counts disagree")
    return {
        **{key: value for key, value in row.items() if key not in ("correct", "wrong")},
        **{
            f"{arm}_{status}": value
            for arm in ("correct", "wrong")
            for status, value in row[arm].items()
        },
    }


def ajmc_checker_panel(files, totals, pages, report_sha, audit_sha):
    result, _ = ajmc_json(files, AJMC_ENTITY_CHECKER)
    counts = result["counts"]
    exact = totals["provisional_equal"]
    changed = totals["provisional_changed"]
    groups = {
        "provisional_equal": ("exact_preserved", "exact_damaged"),
        "provisional_changed": (
            "different_repaired",
            "different_changed_inexact",
            "different_unchanged",
        ),
    }
    keys = set(key for group in groups.values() for key in group)
    by_page = result["by_page"]
    if (
        result["locator_sha256_lf"] != report_sha
        or result["locator_audit_sha256_lf"] != audit_sha
        or result["initially_exact"] != exact
        or result["initially_different"] != changed
        or counts.keys() != keys
        or by_page.keys() != pages.keys()
        or any(
            row.keys() != keys
            or not all(bounded_count(n, 100_000) for n in row.values())
            or any(
                sum(row[key] for key in group) != pages[page][kind]
                for kind, group in groups.items()
            )
            for page, row in by_page.items()
        )
        or counts != {key: sum(row[key] for row in by_page.values()) for key in keys}
    ):
        raise ValueError("AjMC checker counts disagree")
    repairs, damage = counts["different_repaired"], counts["exact_damaged"]
    status = "PASS" if exact and changed and repairs and not damage else "FAIL"
    if result["status"] != status:
        raise ValueError("AjMC checker gate differs")
    return (
        f"<p>Default checker surface benefit <strong>{status}</strong>. It fully repaired "
        f"{repairs:,} of {changed:,} differing readings and damaged {damage:,} of "
        f"{exact:,} matching readings when given the annotated spans in isolation.</p>"
    )


def ajmc_line_bytes(files, path):
    raw = files.get(path, b"")
    expected, _ = AJMC_ILLUSTRATIONS[path]
    actual = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    return raw if actual == expected else b""


def ajmc_printed_examples(files):
    pinned = (
        "https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/"
        "d2c4b09d12c2f73f804860938a7259317dca603c/"
    )
    captions = (
        (
            "Iliad",
            "The page prints <em>Iliad</em>. OCR rendered <code>//iad</code> and the "
            "checker emitted <code>//had</code>. The correction table records Q8275.",
        ),
        (
            "Sophocles",
            "The printed <em>Sophocles</em> agrees with the OCR. The AjMC annotation "
            'points to a <a href="https://www.wikidata.org/w/index.php?oldid=2505064055">'
            "Hellenistic namesake (Q11950683)</a>. The present passage concerns the "
            '<a href="https://www.wikidata.org/w/index.php?oldid=2576377686">'
            "classical author (Q7235)</a>. "
            '<a href="https://doi.org/10.1017/CBO9780511696008.004">Jebb’s introduction</a> · '
            '<a href="https://atlas.perseus.tufts.edu/library/urn:cts:greekLit:tlg0011.tlg003/">'
            "Perseus TLG 0011</a>.",
        ),
    )
    examples = []
    for (path, (_, width)), (word, caption) in zip(
        AJMC_ILLUSTRATIONS.items(), captions, strict=True
    ):
        raw = ajmc_line_bytes(files, path)
        if not raw:
            continue
        scan = b64encode(raw).decode("ascii")
        source = f"{pinned}data/sophoclesplaysa05campgoog/GT-pairs/{path.name}"
        examples.append(
            '<figure style="margin-inline:0;max-width:100%">'
            f'<div role="region" tabindex="0" aria-label="Full-resolution line containing {word}" '
            'style="overflow-x:auto;max-width:100%">'
            f'<img src="data:image/png;base64,{scan}" width="{width}" height="86" '
            f'loading="lazy" style="display:block;max-width:none" '
            f'alt="Scanned printed line from Jebb’s Ajax containing {word}."></div>'
            f'<figcaption>{caption} <a href="{source}">Pinned line image</a>.</figcaption>'
            "</figure>"
        )
    if not examples:
        return ""
    return (
        "<details><summary>Inspect printed lines from the preselected sample</summary>"
        "<p>Scroll each line horizontally to read it at original resolution.</p>"
        f'{"".join(examples)}'
        "<p>Line scans from R. C. Jebb, <cite>The Ajax</cite>, AjMC GT4HistComment. "
        f'<a href="{pinned}LICENSE">CC BY 4.0</a>.</p></details>'
    )


def ajmc_followup(files, link_root, report_sha, audit_sha, totals, people):
    """Show the post hoc print checks only with both bound diagnostic reports."""
    try:
        leads, _ = ajmc_json(files, AJMC_PERSON_ATTRITION)
        intervals, _ = ajmc_json(files, AJMC_PHYSICAL_INTERVALS)
        lead_binding, interval_binding = leads["bindings"], intervals["bindings"]
        printed = (
            files[AJMC_SPAN_REPORT]
            .partition(b"### Printed checks of all four leads")[2]
            .partition(b"\n## ")[0]
        )
        if (
            (
                lead_binding["location_report_sha256_lf"],
                lead_binding["location_verification_sha256_lf"],
            )
            != (report_sha, audit_sha)
            or (
                interval_binding["locator_sha256_lf"],
                interval_binding["locator_verification_sha256_lf"],
            )
            != (report_sha, audit_sha)
            or lead_binding["private_ledger_sha256"]
            != interval_binding["ledger_sha256"]
            or leads["person_occurrences"] != people["mentions"]
            or sum(leads["totals"].values()) != people["mentions"]
            or not all(
                item in printed
                for item in (b"Pinder", b"Pindar", b"Fer.", b"Ter.", b"Pind.")
            )
        ):
            return ""
        rows = {
            (row["page"], row["document"], row["mention"]): row["correct_status"]
            for row in leads["changed_leads"]
        }
        printed_leads = {
            ("cu31924087948174_0035", 6, 8): "unique",
            ("sophoclesplaysa05campgoog_0050", 19, 6): "insufficient",
            ("sophoclesplaysa05campgoog_0146", 54, 19): "no_match",
            ("sophoclesplaysa05campgoog_0146", 55, 19): "no_match",
        }
        candidates = leads["totals"]["changed_target"]
        counts = intervals["counts"]
        clean = counts["clean_damaged"] + counts["clean_preserved"]
        noisy = sum(
            counts[key]
            for key in (
                "different_repaired",
                "different_changed_inexact",
                "different_unchanged",
            )
        )
        total = totals["provisional_equal"] + totals["provisional_changed"]
        if (
            rows != printed_leads
            or len(leads["changed_leads"]) != len(rows)
            or candidates != len(rows)
            or intervals["occurrences"] != total
            or intervals["primary_occurrences"] != total
            or not all(bounded_count(n, total) for n in counts.values())
            or clean > totals["provisional_equal"]
            or noisy > totals["provisional_changed"]
            or clean + noisy != counts["consistent_intervals"]
            or counts["consistent_intervals"] != counts["physical_intervals"]
            or counts["conflicting_intervals"] != 0
            or intervals["sensitivity_gate"]
            != {
                "clean_damage": counts["clean_damaged"],
                "different_repaired": counts["different_repaired"],
                "no_conflicts": True,
            }
        ):
            return ""
    except (KeyError, TypeError, ValueError, AttributeError):
        return ""
    root = escape(link_root, quote=True)
    references = " · ".join(
        f'<a href="{root}{path.as_posix()}">{label}</a>'
        for path, label in (
            (AJMC_SPAN_REPORT, "Printed checks and interpretation"),
            (AJMC_PERSON_ATTRITION, "Person-name leads"),
            (AJMC_PHYSICAL_INTERVALS, "Deduplicated checker counts"),
        )
    )
    primary_changed = people["provisional_changed"]
    primary_total = primary_changed + people["provisional_equal"]
    return (
        "<details><summary>Follow up on the missing person-name repairs</summary>"
        f"<p>The primary analysis found {primary_changed} differing readings among "
        f"{primary_total} provisional person-name readings. A post hoc print check "
        f"examined all {candidates} pooled correction-table leads, representing three printed "
        "occurrences. Two errors appeared at line starts. Jebb 0050, line 30, prints "
        "<em>Pindar</em> where the OCR read <em>Pinder</em>. Jebb 0146, line 50, prints "
        "<em>Ter.</em> where two records read <em>Fer.</em>. The third examined occurrence "
        "prints <em>Pind.</em> and the proposed expansion would change the printed form.</p>"
        "<p>A separate sensitivity analysis deduplicated line intervals within the "
        f'primary checker frame. The checker repaired {counts["different_repaired"]} of '
        f'{noisy} differing intervals and damaged {counts["clean_damaged"]} of {clean} '
        f"matching intervals.</p><p>{references}</p></details>"
    )


def ajmc_entity_panel(files, link_root="evidence/"):
    """Render the independently verified training span acquisition results."""
    try:
        report, report_sha = ajmc_json(files, AJMC_SPAN_RESULT)
        audit, audit_sha = ajmc_json(files, AJMC_SPAN_VERIFICATION)
        totals = report["total"]
        mentions = totals["mentions"]
        tally = ajmc_locator_counts(totals)
        pages, types = report["pages"], report["types"]
        flags = {
            "correct_exceeds_wrong": totals["correct"]["unique"]
            > totals["wrong"]["unique"],
            "provisional_changed": totals["provisional_changed"] > 0,
        }
        status = "PASS" if all(flags.values()) else "FAIL"
        if (
            audit["verified"] is not True
            or audit["report_sha256_lf"] != report_sha
            or audit["bindings"] != report["bindings"]
            or audit["checked_mentions"] != mentions
            or len(report["mention_digests"]) != mentions
            or audit["checked_pages"] != len(pages)
            or pages.keys() != report["bindings"]["lines_per_page"].keys()
            or audit["status"] != status
            or report["gate"] != {**flags, "status": status}
        ):
            raise ValueError("AjMC location attestation differs")
        for group in (pages, types):
            rows = [ajmc_locator_counts(row) for row in group.values()]
            if any(
                sum(row[key] for row in rows) != value for key, value in tally.items()
            ):
                raise ValueError("AjMC strata do not sum to the verified report")
    except (KeyError, TypeError, ValueError, AttributeError):
        return ""

    links = [
        (AJMC_SPAN_PROTOCOL, "Protocol"),
        (AJMC_SPAN_REPORT, "Results and printed source checks"),
        (AJMC_SPAN_RESULT, "Location counts"),
        (AJMC_SPAN_VERIFICATION, "Independent recount"),
    ]
    checker = ""
    try:
        checker = ajmc_checker_panel(files, totals, pages, report_sha, audit_sha)
        links.append((AJMC_ENTITY_CHECKER, "Checker outcomes"))
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    try:
        mapping, _ = ajmc_json(files, AJMC_MAPPING)
        binding = mapping["bindings"]
        if (
            binding["location_report_sha256_lf"] == report_sha
            and binding["location_verification_sha256_lf"] == audit_sha
            and all(
                sum(mapping["counts"][kind].values())
                == mapping[f"qualified_{kind}"]
                == totals[f"provisional_{kind}"]
                and all(
                    bounded_count(n, mentions) for n in mapping["counts"][kind].values()
                )
                for kind in ("equal", "changed")
            )
        ):
            links.append((AJMC_MAPPING, "Correction-table cross-check"))
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    references = " · ".join(
        f'<a href="{escape(link_root, quote=True)}{path.as_posix()}">{label}</a>'
        for path, label in links
        if path in files
    )
    steps = (
        ("Annotated occurrences", mentions),
        ("Usable flanking context", mentions - totals["correct"]["insufficient"]),
        ("Unique interval on the correct page", totals["correct"]["unique"]),
        ("Unique interval on the wrong page", totals["wrong"]["unique"]),
        ("Provisional readings matching OCR", totals["provisional_equal"]),
        ("Provisional readings differing from OCR", totals["provisional_changed"]),
    )
    stages = "".join(
        f'<dt>{label}</dt><dd>{n:,} <meter aria-hidden="true" min="0" '
        f'max="{max(1, mentions)}" value="{n}"></meter></dd>'
        for label, n in steps
    )
    labels = {
        "date": "Dates",
        "loc": "Locations",
        "pers": "Person names",
        "scope": "Scopes",
        "work": "Works",
    }
    table = "".join(
        f'<tr><th scope="row">{escape(labels.get(kind, kind))}</th>'
        f'<td>{row["mentions"]:,}</td><td>{row["provisional_equal"]:,}</td>'
        f'<td>{row["provisional_changed"]:,}</td></tr>'
        for kind, row in sorted(types.items())
    )
    people = types.get("pers")
    person_coverage = (
        f'<p>Person names yielded {people["provisional_changed"]:,} differing readings '
        f'and {people["provisional_equal"]:,} matching readings.</p>'
        if people
        else ""
    )
    followup = ajmc_followup(
        files, link_root, report_sha, audit_sha, totals, people or {}
    )
    return (
        '<div class="attrition" id="entity-span-evidence">'
        "<h3>Can nearby text locate an entity on the printed line?</h3>"
        f"<p>Source feasibility <strong>{status}</strong> on {len(pages)} AjMC English "
        "training pages. The matcher sees two tokens on each side of the concealed name. "
        "A unique interval on both pages disqualifies the reading.</p>"
        f"<dl>{stages}</dl>{person_coverage}{checker}"
        "<details><summary>Inspect coverage by entity type</summary>"
        '<div class="table-wrap" role="region" aria-label="Entity reading coverage" tabindex="0">'
        "<table><caption>Provisional manual readings by annotation type</caption>"
        '<thead><tr><th scope="col">Type</th><th scope="col">Occurrences</th>'
        '<th scope="col">Matching</th><th scope="col">Differing</th></tr></thead>'
        f"<tbody>{table}</tbody></table></div>"
        "<p>These counts measure surface readings on the training pages. "
        "Entity identity and end-to-end detection require separate evaluation.</p></details>"
        f"{ajmc_printed_examples(files)}{followup}<p>{references}</p></div>"
    )


def ajmc_context_interval(record):
    page, line, start, end = (record[key] for key in ("page", "line", "start", "end"))
    if (
        not isinstance(page, str)
        or not page
        or not isinstance(line, str)
        or not line.startswith(page + "_")
        or not bounded_count(start, 100_000)
        or not bounded_count(end, 100_000)
        or start >= end
    ):
        raise ValueError("Invalid AjMC review interval")
    return (page, line, start, end)


def ajmc_context_review_counts(frames, reviews):
    expected = {}
    for frame, results in frames.items():
        for arm in ("crossline", "right_only"):
            selected = results["comparison"][arm]["print_review"]
            if not isinstance(selected, list):
                raise ValueError("Invalid AjMC review selection")
            intervals = {ajmc_context_interval(item) for item in selected}
            if len(intervals) != len(selected):
                raise ValueError("Duplicate AjMC review selection")
            expected[frame, arm] = intervals
    seen = set()
    counts = {frame: {"crossline": 0, "right_only": 0} for frame in frames}
    for review in reviews:
        frame = review["frame"]
        interval = ajmc_context_interval(review)
        arms = review["arms"]
        status = review["status"]
        if (
            (frame, interval) in seen
            or not isinstance(arms, list)
            or not arms
            or len(arms) != len(set(arms))
            or status not in ("confirmed", "wrong_interval", "clean", "unresolved")
        ):
            raise ValueError("Invalid AjMC print review decision")
        seen.add((frame, interval))
        for arm in arms:
            expected[frame, arm].remove(interval)
            if status == "confirmed":
                counts[frame][arm] += 1
    if any(expected.values()):
        raise ValueError("AjMC print review is incomplete")
    return counts


def ajmc_context_rows(frame, confirmed, label):
    baseline = ajmc_locator_counts(frame["total"]["baseline"])
    maximum = baseline["mentions"]
    rows = []
    for arm, name in (
        ("baseline", "Same line"),
        ("crossline", "Previous line + right context"),
        ("right_only", "Right context only"),
    ):
        counts = ajmc_locator_counts(frame["total"][arm])
        print_count = "—"
        if counts["mentions"] != maximum:
            raise ValueError("AjMC context arms have different denominators")
        if arm != "baseline":
            comparison = frame["comparison"][arm]
            added, lost = (
                comparison["added_provisional"],
                comparison["lost_baseline_provisional"],
            )
            added_different = comparison["added_differing_mentions"]
            person_intervals = comparison["added_differing_person_intervals"]
            reviewed = comparison["print_review"]
            beyond_cap = comparison["beyond_print_cap"]
            verified = confirmed[arm]
            if (
                not bounded_count(added, maximum)
                or not bounded_count(lost, maximum)
                or not bounded_count(added_different, added)
                or not bounded_count(person_intervals, added_different)
                or not bounded_count(beyond_cap, person_intervals)
                or len(reviewed) + beyond_cap != person_intervals
                or not bounded_count(verified, min(len(reviewed), person_intervals))
                or counts["correct_unique"] < baseline["correct_unique"]
                or counts["wrong_unique"] < baseline["wrong_unique"]
                or comparison["unique_wrong_page_delta"]
                != counts["wrong_unique"] - baseline["wrong_unique"]
                or added - lost
                != counts["provisional_changed"]
                + counts["provisional_equal"]
                - baseline["provisional_changed"]
                - baseline["provisional_equal"]
            ):
                raise ValueError("AjMC context comparisons disagree")
            print_count = str(verified)
        rows.append(
            f'<tr><td>{label}</td><th scope="row">{name}</th>'
            f'<td>{maximum:,}</td><td>{counts["correct_unique"]:,}</td>'
            f'<td>{counts["wrong_unique"]:,}</td>'
            f'<td>{counts["provisional_changed"]:,}</td><td>{print_count}</td></tr>'
        )
    return "".join(rows)


def ajmc_development_coordinates(files, context_sha):
    try:
        record, _ = ajmc_json(files, AJMC_DEV_COORDINATE_CHECK)
        reference, reference_sha = ajmc_json(files, AJMC_DEV_PERSON_REFERENCE)
        if (
            record["bindings"]
            != {"report_sha256_lf": context_sha, "reference_sha256_lf": reference_sha}
            or record["page"] != reference["page"]
        ):
            return ""
        denominators = {
            status: sum(row["status"] == status for row in reference["rows"])
            for status in ("equal", "different", "unresolved")
        }
        if (
            record["denominators"] != denominators
            or sum(denominators.values()) != record["sampled_people"]
        ):
            return ""
        resolved = denominators["equal"] + denominators["different"]
        outcomes = []
        for arm, label in (
            ("baseline", "same line"),
            ("crossline", "previous line and right context"),
            ("right_only", "right context only"),
        ):
            counts = record["by_arm"][arm]
            if any(
                not all(bounded_count(value, size) for value in counts[s].values())
                or sum(counts[s].values()) != size
                for s, size in denominators.items()
            ):
                return ""
            exact = sum(counts[s]["exact_coordinate"] for s in ("equal", "different"))
            outcomes.append(f"{exact}/{resolved} for {label}")
    except (AttributeError, KeyError, TypeError, ValueError):
        return ""
    noisy_note = (
        f' The reference contains {denominators["different"]} OCR spelling errors.'
        if denominators["different"]
        else " The reference contains zero confirmed OCR spelling errors, so noisy-name recall is undefined."
    )
    return f'<p><strong>Independent development coordinates.</strong> Exact locations were {", ".join(outcomes)}.{noisy_note}</p>'


def ajmc_boundary_panel(files, context_sha):
    try:
        report, _ = ajmc_json(files, AJMC_BOUNDARY_RESULT)
        training_reference, training_sha = ajmc_json(files, AJMC_RIGHT_REFERENCE)
        development_reference, development_sha = ajmc_json(
            files, AJMC_DEV_PERSON_REFERENCE
        )
        bindings = report["bindings"]
        if (
            bindings["context_sha256_lf"] != context_sha
            or training_reference["context_sha256_lf"] != context_sha
            or bindings["references_sha256_lf"]
            != {"training": training_sha, "development": development_sha}
        ):
            return ""
        gate = report["gate"]
        primary, attribution = gate["primary"], gate["left_context_attribution"]
        if primary not in ("PASS", "FAIL") or attribution not in ("PASS", "FAIL"):
            return ""
        cells = {}
        for frame, reference in (
            ("training", training_reference),
            ("development", development_reference),
        ):
            summary = report["frames"][frame]
            verified = {
                (row["line"], row["start"], row["end"])
                for row in reference["rows"]
                if row["status"] in ("equal", "different")
            }
            denominator = len(verified)
            if (
                summary["occurrences"] != len(reference["rows"])
                or summary["verified_physical_intervals"] != denominator
            ):
                return ""
            for arm in ("unchanged", "last_word", "context"):
                strata = summary["distinct_counts"][arm]
                values = [
                    value for outcomes in strata.values() for value in outcomes.values()
                ]
                if (
                    not all(bounded_count(n, denominator) for n in values)
                    or sum(values) != denominator
                ):
                    return ""
                cells[frame, arm] = (
                    f'{sum(outcomes["exact"] for outcomes in strata.values())}/{denominator}'
                )
        recovered = len(gate["known_noisy_intervals_recovered"])
        if not bounded_count(recovered, 2):
            return ""
    except (AttributeError, KeyError, TypeError, ValueError):
        return ""
    rows = "".join(
        f'<tr><th scope="row">{label}</th><td>{cells["training", arm]}</td>'
        f'<td>{cells["development", arm]}</td></tr>'
        for arm, label in (
            ("unchanged", "Unchanged interval"),
            ("last_word", "Last word"),
            ("context", "Preceding OCR context"),
        )
    )
    return (
        '<details id="entity-boundary-evidence"><summary>Inspect the left-boundary comparison</summary>'
        f"<p>Training regression gate <strong>{primary}</strong>. Left-context attribution "
        f"<strong>{attribution}</strong>. The context arm located {recovered}/2 known "
        "noisy training intervals exactly. The regression cases are <em>Pindar</em> and <em>Ter.</em>.</p>"
        '<div class="table-wrap" role="region" aria-label="Left-boundary comparison" tabindex="0">'
        "<table><caption>Exact physical intervals after deduplicating repeated annotations</caption>"
        '<thead><tr><th scope="col">Boundary rule</th><th scope="col">Selected training intervals</th>'
        '<th scope="col">Independently read development intervals</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div></details>"
    )


def ajmc_context_boundary_example(reviews):
    for row in reviews:
        if (
            row["line"] != "sophoclesplaysa05campgoog_0050_19"
            or row["status"] != "wrong_interval"
        ):
            continue
        proposed, expected = row.get("reading"), row.get("reference_reading")
        reference_start, reference_end = row.get("reference_start"), row.get(
            "reference_end"
        )
        if (
            not isinstance(proposed, str)
            or not isinstance(expected, str)
            or len(proposed) != row["end"] - row["start"]
            or not bounded_count(reference_start, row["end"])
            or not bounded_count(reference_end, row["end"])
        ):
            return ""
        lo = reference_start - row["start"]
        hi = reference_end - row["start"]
        if not 0 < lo < hi <= len(proposed) or proposed[lo:hi] != expected:
            return ""
        source = (
            "https://github.com/AjaxMultiCommentary/GT-commentaries-OCR/blob/"
            "d2c4b09d12c2f73f804860938a7259317dca603c/data/sophoclesplaysa05campgoog/"
            "GT-pairs/sophoclesplaysa05campgoog_0050_19.png"
        )
        return (
            "<details><summary>Inspect a correct-page boundary error</summary>"
            "<p>The locator found the correct line but included the article outside the name.</p>"
            f"<dl><dt>Proposed interval</dt><dd><mark>{escape(proposed)}</mark></dd>"
            f"<dt>Print-verified interval</dt><dd>{escape(proposed[:lo])}"
            f"<mark>{escape(expected)}</mark>{escape(proposed[hi:])}</dd></dl>"
            f'<p><a href="{source}">Pinned printed line</a></p></details>'
        )
    return ""


def gazette_bound_result(files, spec):
    result_path, reference_path, link_path, item, page, document = spec
    try:
        result, _ = ajmc_json(files, result_path)
        reference, ref_hash = ajmc_json(files, reference_path)
        link, link_hash = ajmc_json(files, link_path)
        bindings = result["bindings"]
        keys = ("document", "mention", "observed", "reading", "bbox", "status")
        if (
            any(record["version"] != 1 for record in (result, reference, link))
            or any(record["item"] != item for record in (bindings, reference, link))
            or any(record["page"] != page for record in (bindings, reference))
            or link["candidate_page"] != page
            or link.get("document", 0) != document
            or bindings["hipe_git_blob"] != reference["hipe_git_blob"]
            or bindings["hipe_git_blob"] != link["hipe_git_blob"]
            or bindings["page_ocr_sha256"] != link["page_ocr_sha256"][page]
            or bindings["page_image_sha256"] != reference["page_image_sha256"]
            or bindings["reference_sha256_lf"] != ref_hash
            or bindings["page_link_sha256_lf"] != link_hash
            or reference["page_link_sha256_lf"] != link_hash
            or result["occurrences"] != len(result["rows"])
            or result["total_coarse_person"] != reference["total_coarse_person"]
            or len(result["rows"]) != min(result["total_coarse_person"], 16)
        ):
            return None
        clean = noisy = harmed = repaired = unresolved = 0
        for row, expected in zip(result["rows"], reference["rows"], strict=True):
            if row["document"] != document or any(
                row[key] != expected[key] for key in keys
            ):
                return None
            condition = row["status"]
            reading, observed = row["reading"], row["observed"]
            if (
                condition == "unresolved"
                and expected["reader_agreement"] == "unresolved"
            ):
                unresolved += 1
            elif (
                condition in ("equal", "different")
                and expected["reader_agreement"] == "agree"
            ):
                if not isinstance(reading, str) or (reading == observed) != (
                    condition == "equal"
                ):
                    return None
                exact = row["arms"]["checker"]["result"] == reading
                clean += condition == "equal"
                noisy += condition == "different"
                harmed += condition == "equal" and not exact
                repaired += condition == "different" and exact
            else:
                return None
            if any(
                not isinstance(row["arms"][arm]["result"], str)
                for arm, _ in GAZETTE_ARMS
            ):
                return None
        status = "PASS"
        if harmed or (noisy and not repaired):
            status = "FAIL"
        elif not clean or not noisy:
            status = "INDETERMINATE"
        if result["gate"] != {
            "status": status,
            "resolved_clean": clean,
            "resolved_noisy": noisy,
            "clean_harmed": harmed,
            "noisy_repaired": repaired,
            "unresolved": unresolved,
        }:
            return None
        return result, reference
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def gazette_scan_link(reference, bbox):
    viewer = "https://www.loc.gov/resource/sn83030483/1790-03-31/ed-1/?sp=4"
    service = (
        "https://tile.loc.gov/image-services/iiif/service:sgp:sgpbatches:"
        "batch_dlc_himalayan_ver02:data:sn83030483:print:1790033101:0004"
    )
    if (
        reference.get("iiif_info_url") == service + "/info.json"
        and isinstance(bbox, list)
        and len(bbox) == 4
        and all(type(n) is int and n >= 0 for n in bbox)
        and all(bbox[2:])
    ):
        region = ",".join(map(str, bbox))
        return f'<a href="{service}/{region}/full/0/default.jpg">Library of Congress print region</a>'
    return f'<a href="{viewer}">Library of Congress page 4</a>'


def gazette_scan_bytes(files):
    raw = files.get(GAZETTE_SCAN, b"")
    return raw if hashlib.sha256(raw).hexdigest() == GAZETTE_SCAN_SHA256 else b""


def gazette_scan_figure(files, reference, row):
    """Embed the native archival crop only for the bound, agreed print reading."""
    raw = gazette_scan_bytes(files)
    if (
        not raw
        or reference["page_image_sha256"] != GAZETTE_PAGE_SHA256
        or row["bbox"] != GAZETTE_BBOX
        or row["status"] not in ("equal", "different")
    ):
        return ""
    image = b64encode(raw).decode("ascii")
    return (
        '<figure style="margin-inline:0;max-width:100%">'
        f'<img src="data:image/png;base64,{image}" width="556" height="38" '
        'style="display:block;max-width:100%;height:auto" loading="lazy" '
        'alt="Scanned signature sequence from the Gazette of the United-States.">'
        "<figcaption>Original print, 31 March 1790, page 4. Library of Congress.</figcaption>"
        "</figure>"
    )


def gazette_person_panel(files, link_root):
    first = gazette_bound_result(files, GAZETTE_FIRST)
    second = gazette_bound_result(files, GAZETTE_SECOND)
    if not first and not second:
        return ""
    first_note = "The 3 March result awaits verified evidence."
    if first:
        result, _ = first
        first_note = (
            f'The 3 March item contains {result["total_coarse_person"]} annotated '
            f'person mentions. Its checker gate is <strong>{result["gate"]["status"]}</strong>.'
        )
    second_note = "The 31 March result awaits verified evidence."
    example = ""
    if second:
        result, reference = second
        gate = result["gate"]
        examples = "".join(
            f'<tr><th scope="row">{label}</th>'
            f'<td><code>{escape(row["arms"][arm]["result"])}</code></td></tr>'
            for row in result["rows"]
            for arm, label in GAZETTE_ARMS
        )
        second_note = (
            f'The 31 March item links to page 4. The checker gate is <strong>{gate["status"]}</strong>. '
            f'Exact repairs {gate["noisy_repaired"]} of {gate["resolved_noisy"]}. '
            f'Clean readings altered {gate["clean_harmed"]} of {gate["resolved_clean"]}. '
            f'Unresolved {gate["unresolved"]}.'
        )
        if gate["resolved_noisy"] == 0:
            second_note += (
                " No resolved OCR errors were available to estimate repair recall."
            )
        if examples and len(result["rows"]) == 1:
            row = result["rows"][0]
            reading = row["reading"]
            printed = (
                f"<code>{escape(reading)}</code>"
                if reading is not None
                else "unresolved"
            )
            example = (
                f"{gazette_scan_figure(files, reference, row)}"
                "<p>The annotation covers a sequence of printed signatures. Individual "
                "identities remain uncertain.</p>"
                '<div class="table-wrap" role="region" aria-label="Gazette person-name comparison" tabindex="0">'
                f"<table><caption>Printed reading {printed}</caption>"
                '<thead><tr><th scope="col">Policy</th><th scope="col">Output</th></tr></thead>'
                f"<tbody>{examples}</tbody></table></div>"
                f'<p>{gazette_scan_link(reference, row["bbox"])}</p>'
            )
    root = escape(link_root, quote=True)
    links = " · ".join(
        f'<a href="{root}{path.as_posix()}">{label}</a>'
        for path, label in (
            (GAZETTE_REPORT, "Source and methods"),
            (GAZETTE_FIRST[0] if first else None, "3 March result"),
            (GAZETTE_SECOND[0] if second else None, "31 March result"),
            (GAZETTE_SECOND[1] if second else None, "Agreed print reference"),
            (GAZETTE_SECOND[2] if second else None, "Page linkage"),
            (GAZETTE_REPLAY, "Replay code"),
        )
        if path in files
    )
    return (
        "<details><summary>Inspect the Gazette person-name comparison</summary>"
        f"<p>{first_note}</p><p>{second_note}</p>{example}<p>{links}</p></details>"
    )


def cross_title_counts(rows):
    counts = dict.fromkeys(
        (
            "resolved_clean",
            "resolved_noisy",
            "unresolved",
            "different_repaired",
            "clean_harm",
        ),
        0,
    )
    for row in rows:
        original, printed = row["observed"], row["reading"]
        copy, checker, protected = (
            row["arms"][arm]["result"] for arm in ("copy", "checker", "protected")
        )
        if (
            not all(isinstance(value, str) for value in (original, checker))
            or not original
            or copy != original
            or protected != original
        ):
            raise ValueError("The supplied-span control differs from copying")
        if printed is None:
            counts["unresolved"] += 1
        elif original == printed:
            counts["resolved_clean"] += 1
            counts["clean_harm"] += checker != printed
        else:
            counts["resolved_noisy"] += 1
            counts["different_repaired"] += checker == printed
    net = counts["different_repaired"] - counts["clean_harm"]
    pending = counts["unresolved"]
    return {
        **counts,
        "paired_exact_delta": net,
        "paired_exact_delta_bounds": [net - pending, net + pending],
    }


def cross_title_reader(files, title, item, page, reader, stage):
    path = CROSS_TITLE_ROOT / f"{item}-reader-{reader}.json"
    field = f"reader_{reader}_sha256_lf"
    if path not in files and field not in title:
        return {}
    raw = files[path].replace(b"\r\n", b"\n")
    packet = json.loads(raw)
    packet_hash = hashlib.sha256(raw).hexdigest()
    if (
        packet_hash != title[field]
        or packet["item"] != item
        or packet["page"] != page
        or packet["reader"] != reader
        or packet["page_image_sha256"] != title["page_image_sha256"]
        or not re.fullmatch("[a-f0-9]{64}", packet["page_image_sha256"])
        or packet["dimensions"] != [stage["width"], stage["height"]]
    ):
        raise ValueError("Reader packet has invalid source bindings")
    rows = {row["mention"]: row for row in packet["rows"]}
    if len(rows) != len(packet["rows"]):
        raise ValueError("Reader packet duplicates a registered occurrence")
    return rows


def cross_title_reference_agrees(row, readers, dimensions):
    if type(row["partial"]) is not bool or (
        row["reading"] is not None
        and (
            not isinstance(row["reading"], str)
            or not any(char.isalnum() for char in row["reading"])
        )
    ):
        return False
    witnesses = [reader.get(row["mention"], {}) for reader in readers]
    if row["partial"] or any(witness.get("status") != "read" for witness in witnesses):
        return row["reading"] is None
    boxes = [witness["bbox"] for witness in witnesses]
    for box in boxes:
        x, y, width, height = box
        if (
            not all(type(coordinate) is int for coordinate in box)
            or min(x, y) < 0
            or min(width, height) <= 0
            or x + width > dimensions[0]
            or y + height > dimensions[1]
        ):
            return False
    (x1, y1, w1, h1), (x2, y2, w2, h2) = boxes
    width = max(0, min(x1 + w1, x2 + w2) - max(x1, x2))
    height = max(0, min(y1 + h1, y2 + h2) - max(y1, y2))
    readings = [witness["reading"] for witness in witnesses]
    if width * height * 2 < min(w1 * h1, w2 * h2) or readings[0] != readings[1]:
        return row["reading"] is None
    return row["reading"] == readings[0] and boxes == [row["bbox"], row["second_bbox"]]


def cross_title_bound_report(files):
    try:
        report, _ = ajmc_json(files, CROSS_TITLE_RESULT)
        frame, frame_hash = ajmc_json(files, CROSS_TITLE_FRAME)
        bindings = report["bindings"]
        held = [spec[0] for spec in CROSS_TITLES]
        if (
            report["version"] != 1
            or frame["version"] != 1
            or bindings["frame_sha256_lf"] != frame_hash
            or frame["hipe_git_blob"] != CROSS_TITLE_BLOB
            or bindings["hipe_git_blob"] != CROSS_TITLE_BLOB
            or frame["selected_title_ids"] != held
            or [title["title"] for title in report["by_title"]] != held
        ):
            return None
        selections = {entry["title"]: entry["selected"] for entry in frame["titles"]}
        articles = []
        rows_all = []
        for spec, title in zip(CROSS_TITLES, report["by_title"], strict=True):
            lccn, item, page, date, _ = spec
            selected = selections[lccn]
            path = CROSS_TITLE_ROOT / f"{item}-link.json"
            link, link_hash = ajmc_json(files, path)
            stage = next(entry for entry in link["pages"] if entry["page"] == page)
            rows = title["rows"]
            mentions = selected["mentions"]
            if (
                title["source"] != "LINKED"
                or link["status"] != "LINKED"
                or title["link_sha256_lf"] != link_hash
                or link["hipe_git_blob"] != CROSS_TITLE_BLOB
                or link["title"] != lccn
                or title["item"] != item
                or link["item"] != item
                or selected["item"] != item
                or link["document"] != selected["document"]
                or title["page"] != page
                or link["candidate_page"] != page
                or title["page_ocr_sha256"] != stage["ocr_sha256"]
                or title["page_image_url"] != stage["image_url"]
                or title["issue_url"] != link["issue_url"]
                or title["issue_url"] != f"https://www.loc.gov/item/{lccn}/{date}/ed-1/"
                or title["total_coarse_person"] != selected["coarse_people"]
                or title["cap_omitted"] != selected["cap_omitted"]
                or len(rows) != len(mentions)
            ):
                return None
            readers = [
                cross_title_reader(files, title, item, page, label, stage)
                for label in ("A", "B")
            ]
            for row, occurrence in zip(rows, mentions, strict=True):
                if row["document"] != selected["document"] or any(
                    row[key] != occurrence[key] for key in ("mention", "start", "end")
                ):
                    return None
                if not cross_title_reference_agrees(
                    row, readers, (stage["width"], stage["height"])
                ):
                    return None
            counts = cross_title_counts(rows)
            if any(
                title["counts"]["checker"][key] != value
                for key, value in counts.items()
            ):
                return None
            articles.append((spec, title, counts))
            rows_all.extend(rows)
        counts = cross_title_counts(rows_all)
        if any(
            report["counts"]["checker"][key] != value for key, value in counts.items()
        ):
            return None
        clean, noisy, pending = (
            counts[key] for key in ("resolved_clean", "resolved_noisy", "unresolved")
        )
        repairs, harms = counts["different_repaired"], counts["clean_harm"]
        acquisition = (
            "PASS" if clean and noisy else "INDETERMINATE" if pending else "FAIL"
        )
        checker = "INDETERMINATE"
        if harms or (not pending and noisy and not repairs):
            checker = "FAIL"
        elif not pending and repairs:
            checker = "PASS"
        if report["gates"] != {"acquisition": acquisition, "checker": checker}:
            return None
        return articles, counts, report["gates"]
    except (AttributeError, KeyError, StopIteration, TypeError, ValueError):
        return None


def cross_title_scan_bytes(files):
    raw = files.get(CROSS_TITLE_SCAN, b"")
    return raw if hashlib.sha256(raw).hexdigest() == CROSS_TITLE_SCAN_SHA256 else b""


def cross_title_scan_figure(files, articles):
    raw = cross_title_scan_bytes(files)
    if (
        not raw
        or articles[1][1].get("page_image_sha256") != CROSS_TITLE_SCAN_IMAGE_SHA256
    ):
        return ""
    image = b64encode(raw).decode("ascii")
    return (
        '<figure style="margin-inline:0;max-width:100%">'
        f'<img src="data:image/png;base64,{image}" width="490" height="166" '
        'style="display:block;max-width:100%;height:auto" loading="lazy" '
        'alt="Scanned Board of Health notice in the Delaware Gazette.">'
        "<figcaption>Original print, 17 January 1810, page 4. Library of Congress.</figcaption></figure>"
    )


def cross_title_archive_bytes(files):
    raw = files.get(CROSS_TITLE_CROP_ARCHIVE, b"")
    return raw if hashlib.sha256(raw).hexdigest() == CROSS_TITLE_ARCHIVE_SHA256 else b""


def cross_title_crop_panel(files, articles, link_root):
    try:
        record, record_hash = ajmc_json(files, CROSS_TITLE_CROP_RESULT)
        if (
            record_hash != CROSS_TITLE_CROP_SHA256
            or record["diagnostic_gate"] != "PASS"
        ):
            return ""
        for field, path in (
            ("primary_sha256_lf", CROSS_TITLE_RESULT),
            ("crop_frame_sha256_lf", CROSS_TITLE_CROP_FRAME),
            ("reader_C_sha256_lf", CROSS_TITLE_CROP_READER),
        ):
            raw = files[path].replace(b"\r\n", b"\n")
            if hashlib.sha256(raw).hexdigest() != record["bindings"][field]:
                return ""
        if record["bindings"]["crop_archive_sha256"] != CROSS_TITLE_ARCHIVE_SHA256:
            return ""
        total_rows = []
        for label, key in (
            ("Full-page location and reading", "primary_A_B"),
            ("Blind reading at supplied coordinates", "secondary_A_C"),
        ):
            arm = record[key]
            counts = arm["counts"]["checker"]
            low, high = arm["paired_exact_delta_output_aware_bounds"]
            metrics = "".join(
                f"<td>{counts[field]}</td>"
                for field in (
                    "resolved_clean",
                    "resolved_noisy",
                    "unresolved",
                    "different_repaired",
                    "clean_harm",
                )
            )
            total_rows.append(
                f'<tr><th scope="row">{label}</th>{metrics}<td>{low:+d} to {high:+d}</td></tr>'
            )
        examples = []
        for ((lccn, item, page, date, name), _, _), article, mention in zip(
            articles, record["by_title"], (9, 9), strict=True
        ):
            if item != article["item"]:
                return ""
            row = next(row for row in article["rows"] if row["mention"] == mention)
            inputs = row["observed"], row["reading"], row["arms"]["checker"]["result"]
            cells = "".join(
                f"<td><code>{escape(value)}</code></td>" for value in inputs
            )
            url = f"https://www.loc.gov/resource/{lccn}/{date}/ed-1/?sp={page}"
            examples.append(
                f'<tr><th scope="row"><a href="{url}">{name}, p. {page}</a>'
                f' <small><code>{escape(row["crop"])}.png</code></small></th>{cells}</tr>'
            )
    except (AttributeError, KeyError, StopIteration, TypeError, ValueError):
        return ""
    root = escape(link_root, quote=True)
    links = " · ".join(
        f'<a href="{root}{path.as_posix()}">{label}</a>'
        for path, label in (
            (CROSS_TITLE_CROP_RESULT, "Blind crop results"),
            (CROSS_TITLE_CROP_FRAME, "Crop identifiers and digests"),
            (CROSS_TITLE_CROP_READER, "Blind transcription"),
            (CROSS_TITLE_CROP_ARCHIVE, "Original pixel crops (ZIP)"),
            (CROSS_TITLE_PROTOCOL, "Protocol and replay"),
            (CROSS_TITLE_AUTHORITY, "Archival evidence for Berthier"),
        )
        if path in files
        and (path != CROSS_TITLE_CROP_ARCHIVE or cross_title_archive_bytes(files))
    )
    return (
        "<details><summary>Blind reading at supplied coordinates</summary>"
        "<p>The crop reader matched all twelve readings at the first reader’s coordinates. "
        "Both planted controls passed. This comparison tests legibility at those coordinates. "
        "Independent localization remains limited to the four full-page agreements.</p>"
        '<div class="table-wrap" role="region" aria-label="Full-page and blind crop counts" tabindex="0">'
        "<table><caption>Two readings of the same twelve selected spans</caption>"
        '<thead><tr><th scope="col">Comparison</th><th scope="col">Clean</th><th scope="col">Noisy</th>'
        '<th scope="col">Unscored</th><th scope="col">Exact repairs</th><th scope="col">Clean harms</th>'
        '<th scope="col">Paired change bounds</th></tr></thead>'
        f'<tbody>{"".join(total_rows)}</tbody></table></div>'
        "<p>The bounds count only unscored cases where the checker changed the input. "
        "On the crop readings, the checker repaired 0 of 3 noisy spans and changed 5 of 9 clean spans.</p>"
        '<div class="table-wrap" role="region" aria-label="Verified crop examples" tabindex="0">'
        "<table><caption>Each example links to the original page and names its file in the ZIP.</caption>"
        '<thead><tr><th scope="col">Source and crop</th><th scope="col">OCR input</th><th scope="col">Print</th>'
        '<th scope="col">Default checker</th></tr></thead>'
        f'<tbody>{"".join(examples)}</tbody></table></div><p>{links}</p></details>'
    )


def cross_title_panel(files, link_root):
    verified = cross_title_bound_report(files)
    if verified is None:
        return ""
    articles, counts, gates = verified
    rows = []
    occurrences = []
    for (lccn, _, page, date, name), title, metrics in articles:
        url = f"https://www.loc.gov/resource/{lccn}/{date}/ed-1/?sp={page}"
        quantities = "".join(
            f"<td>{metrics[key]}</td>"
            for key in (
                "resolved_clean",
                "resolved_noisy",
                "unresolved",
                "different_repaired",
                "clean_harm",
            )
        )
        rows.append(
            f'<tr><th scope="row"><a href="{url}">{name}</a> <small>{lccn}</small></th>'
            f'{quantities}<td>{metrics["paired_exact_delta"]:+d}</td></tr>'
        )
        occurrences.extend(title["rows"])
    candidates = {}
    for row in sorted(
        occurrences, key=lambda record: (record["document"], record["mention"])
    ):
        if row["reading"] is not None:
            candidates.setdefault(row["reading"] != row["observed"], row)
    examples = "".join(
        "<tr>"
        + "".join(
            f"<td><code>{escape(value)}</code></td>"
            for value in (
                row["observed"],
                row["reading"],
                row["arms"]["checker"]["result"],
            )
        )
        + "</tr>"
        for noisy in (False, True)
        if (row := candidates.get(noisy)) is not None
    )
    example_table = (
        '<div class="table-wrap" role="region" aria-label="Cross-title paired examples" tabindex="0">'
        "<table><caption>First resolved example of each kind in source order. Copy and perfect span protection both return the input.</caption>"
        '<thead><tr><th scope="col">OCR input</th><th scope="col">Print</th><th scope="col">Default checker</th></tr></thead>'
        f"<tbody>{examples}</tbody></table></div>"
        if examples
        else ""
    )
    root = escape(link_root, quote=True)
    links = " · ".join(
        f'<a href="{root}{path.as_posix()}">{label}</a>'
        for path, label in (
            (CROSS_TITLE_PROTOCOL, "Study and replay"),
            (CROSS_TITLE_FRAME, "All screened titles"),
            (CROSS_TITLE_LINEAGE, "Publication lineage"),
            (CROSS_TITLE_RESULT, "Paired results"),
        )
        if path in files
    )
    low, high = counts["paired_exact_delta_bounds"]
    return (
        '<details id="hipe-cross-title-evidence"><summary>Inspect the cross-title newspaper comparison</summary>'
        f'<p>Reference acquisition <strong>{gates["acquisition"]}</strong>. '
        f'Default checker <strong>{gates["checker"]}</strong>. '
        f'Observed exact-span change versus copy {counts["paired_exact_delta"]:+d}. Including unscored mentions, bounds {low:+d} to {high:+d}.</p>'
        "<p>The two items have distinct catalogue identifiers. The Philadelphia title shares a Gazette lineage with the previous comparison.</p>"
        '<div class="table-wrap" role="region" aria-label="Cross-title person-span counts" tabindex="0">'
        "<table><caption>Surface fidelity given the annotated spans</caption>"
        '<thead><tr><th scope="col">Title</th><th scope="col">Clean</th><th scope="col">Noisy</th>'
        '<th scope="col">Unscored</th><th scope="col">Exact repairs</th><th scope="col">Clean harms</th><th scope="col">Net</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></div>{example_table}{cross_title_scan_figure(files, articles)}'
        f"<p>{links}</p>{cross_title_crop_panel(files, articles, link_root)}</details>"
    )


def ajmc_context_panel(files, link_root="evidence/"):
    """Show the cross-line comparison only with a matching independent print review."""
    try:
        report, report_sha = ajmc_json(files, AJMC_CONTEXT_RESULT)
        review, _ = ajmc_json(files, AJMC_CONTEXT_REVIEW)
        if (
            review["report_sha256_lf"] != report_sha
            or not isinstance(report["bindings"], dict)
            or not isinstance(review["reviews"], list)
        ):
            return ""
        development = review["decisions"]["development"]
        attribution = review["decisions"]["attribution"]
        if development not in ("PASS", "FAIL", "INDETERMINATE") or attribution not in (
            "SUPPORTED",
            "UNSUPPORTED",
            "INDETERMINATE",
        ):
            return ""
        frames = report["frames"]
        if frames.keys() != {"training", "development"}:
            return ""
        confirmed = ajmc_context_review_counts(frames, review["reviews"])
        if confirmed != review["confirmed"] or any(
            type(count) is not int
            for frame in review["confirmed"].values()
            for count in frame.values()
        ):
            return ""
        rows = "".join(
            ajmc_context_rows(frames[frame], confirmed[frame], label)
            for frame, label in (
                ("training", "Training"),
                ("development", "Development"),
            )
        )
        example = ajmc_context_boundary_example(review["reviews"])
    except (AttributeError, KeyError, TypeError, ValueError):
        return ""
    coordinates = ajmc_development_coordinates(files, report_sha)
    boundary = ajmc_boundary_panel(files, report_sha)
    root = escape(link_root, quote=True)
    links = " · ".join(
        f'<a href="{root}{path.as_posix()}">{label}</a>'
        for path, label in (
            (AJMC_CONTEXT_PROTOCOL, "Protocol"),
            (AJMC_CONTEXT_REPORT, "Results and print checks"),
            (AJMC_DEV_PAGES, "Development page reservation"),
            (AJMC_CONTEXT_RESULT, "Localization counts"),
            (AJMC_CONTEXT_REVIEW, "Independent review"),
            (AJMC_DEV_PERSON_REFERENCE, "Independent development person reference"),
            (AJMC_DEV_COORDINATE_CHECK, "Development line-coordinate check"),
            (AJMC_BOUNDARY_PROTOCOL, "Left-boundary protocol"),
            (AJMC_BOUNDARY_RESULT, "Left-boundary results"),
            (AJMC_RIGHT_REFERENCE, "Training print reference"),
            (AJMC_LINE_ORDER, "Original page line order"),
        )
        if path in files
        and (path != AJMC_DEV_COORDINATE_CHECK or coordinates)
        and (path != AJMC_BOUNDARY_RESULT or boundary)
    )
    return (
        '<div class="attrition" id="entity-context-evidence">'
        "<h3>Can the preceding line recover missed names?</h3>"
        f"<p>Page-disjoint development comparison <strong>{development}</strong>. "
        f"Added value of preceding-line evidence <strong>{attribution}</strong>.</p>"
        '<div class="table-wrap" role="region" aria-label="Entity localization comparison" tabindex="0">'
        "<table><caption>Masked localization and printed verification by frame and arm</caption>"
        '<thead><tr><th scope="col">Frame</th><th scope="col">Context</th>'
        '<th scope="col">Mentions</th><th scope="col">Unique correct-page</th>'
        '<th scope="col">Unique wrong-page</th><th scope="col">Provisional differing mentions</th>'
        '<th scope="col">Added person intervals confirmed in capped print review</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></div>{example}"
        f"{coordinates}{boundary}{gazette_person_panel(files, link_root)}"
        f"{cross_title_panel(files, link_root)}<p>{links}</p></div>"
    )


def problem_setup_panel(available):
    entity_pages = Path("validation/lexinorm-ajmc-train-pages.json")
    entity_counts_verified = (
        hashlib.sha256(
            available.get(entity_pages, b"").replace(b"\r\n", b"\n")
        ).hexdigest()
        == "2179cc2021a4857a8079fe4eab11bcc8df1f6c576893d086cd5ff56a8371b493"
    )
    gaps = (
        (
            "SG1 · Can context restore a whole line?",
            "The policy sees the observed text, protected spans and frozen resources. The evaluator holds the intended full output and positioned SPLIT, MERGE or KEEP labels.",
            "English OCR studies track whether each needed edit is available and whether the selector uses it. Joint correction of interacting errors across languages remains open.",
            "Give competing selectors the same candidates and positive edit budget, including a control with the same allocation. Count newly restored lines, previous repairs lost and damage to clean counterparts.",
            (RFC_GAP_REPORT, "Matched RFC spacing comparison"),
            (CEILING_REPORT, "Candidate reachability analysis"),
        ),
        (
            "SG2 · Can we repair wrong names and preserve rare ones?",
            "The policy sees a noisy passage and, in the grounding arm, a frozen authority catalogue. The evaluator holds both the characters attested on the page and the identity of the entity.",
            (
                "Seven of 59 AjMC English training pages share work and scan identifiers with 413 manual line pairs. The span study measures which individual readings can be located."
                if entity_counts_verified
                else "The AjMC source audit linked work identifiers. Alignment of named entities with the same image and corrected line remains open."
            ),
            "Compare protection alone, grounding alone and both together. Include valid names absent from the catalogue and namesakes. Score the emitted authority ID, out-of-catalogue decision or abstention separately from the spelling.",
            (
                Path("validation/LEXINORM-ENTITY-REFERENCE-SOURCE.md"),
                "Named-entity source audit",
            ),
            (
                (entity_pages, "Training page counts by work")
                if entity_counts_verified
                else None
            ),
        ),
        (
            "SG3 · How often does correct text change?",
            "The policy receives noisy and reference-corrected passages as separate inputs. The evaluator knows which passages are already correct and counts any change within each declared unit under the edition-fidelity rule.",
            "The frozen RFC endorsement policy missed its clean-passage target on a fixed set of editions. Calibration for future documents and other languages remains open.",
            "Freeze the harm limit and minimum useful repair coverage. Compare with unchanged output and test on independent source groups. Check that increasing conservatism cannot raise the declared loss before invoking standard conformal risk control.",
            (CLEAN_CENSUS_REPORT, "Edition census and matched controls"),
            (
                "https://arxiv.org/html/2208.02814#S2.SS1",
                "Conformal risk control theorem",
            ),
        ),
        (
            "SG4 · Which repeated forms belong in the lexicon?",
            "The promotion rule sees the dated lexicon and past occurrences with their source lineages. The evaluator holds independent attestations of correct usage and later correction outcomes.",
            "The industrial dictionary audit established when a correction was distributed. Its adoption and downstream effect remain open.",
            "Compare a frozen lexicon, frequency-based admission and source-checked admission on later works. Include OCR errors replicated across mirrors and genuine emerging terms. Count erroneous admissions, useful admissions and downstream harm.",
            (
                Path("validation/LEXINORM-LEXICON-HISTORY-SOURCE.md"),
                "Industrial release-lineage audit",
            ),
            None,
        ),
    )
    attrition = ""
    if RANKED_GAP_DEVELOPMENT in available:
        try:
            attrition = setup_attrition(
                json.loads(available[RANKED_GAP_DEVELOPMENT]),
                f"evidence/{RANKED_GAP_DEVELOPMENT.as_posix()}",
            )
        except (KeyError, TypeError, ValueError):
            attrition = "<p>The stage counts could not be verified for display.</p>"
    stages = (
        "Route language and ground entities",
        "Detect suspect spans",
        "Generate legal edits",
        "Rank and decode edit paths",
        "Apply edits or abstain",
        "Review lexicon updates",
    )
    pipeline_path = "".join(f"<li>{stage}</li>" for stage in stages)
    questions = []
    for title, observed, evidence, test, *references in gaps:
        links = []
        has_record = False
        for reference in references:
            if reference is None:
                continue
            path, label = reference
            if isinstance(path, str):
                links.append(f'<a href="{path}">{label}</a>')
            elif path in available:
                links.append(f'<a href="evidence/{path.as_posix()}">{label}</a>')
                has_record = True
        if not has_record:
            evidence = "See the problem specification for the evidence required to evaluate this question."
        sources = f'<p>{" · ".join(links)}</p>' if links else ""
        questions.append(
            f"<details><summary>{title}</summary><dl>"
            f"<dt>Observed input and withheld reference</dt><dd>{observed}</dd>"
            f"<dt>Current evidence</dt><dd>{evidence}</dd>"
            f"<dt>Test that can refute the claim</dt><dd>{test}</dd></dl>{sources}</details>"
        )
    return (
        '<section class="panel study-roadmap" id="problem-setup"><h2>Problem setup</h2>'
        "<p>Given the observed text and a frozen dictionary, which edits restore the intended "
        "word boundaries while preserving already correct text? The English study scores "
        "KEEP, SPLIT and MERGE at their original positions.</p>"
        "<h3>Proposed DECISION v3 path</h3>"
        f'<ol class="problem-path">{pipeline_path}</ol>'
        "<p>For each window, line or document, the policy emits a complete text string and a set of "
        "positioned edits, which may be empty. Lexicon updates occur between frozen policy versions.</p>"
        "<details><summary>Work through a two-edit example</summary>"
        "<p>Input <code>Log atleast one time stamp.</code> The policy can copy every word, "
        "split <code>atleast</code>, or join <code>time stamp</code>. "
        "A budget of one changed edge allows either correction on its own.</p>"
        "<details><summary>Reveal the reference and score the output</summary>"
        "<p>Constructed reference <code>Log at least one timestamp.</code> "
        "Splitting the first word repairs one gap. Exact line restoration needs both edits. "
        "The evaluator also submits the clean reference as a separate input to measure false changes.</p>"
        "</details></details>"
        f"{attrition}"
        f'<div class="problem-questions">{"".join(questions)}</div>'
        f"{ajmc_entity_panel(available)}"
        f"{ajmc_context_panel(available)}"
        '<p><a href="evidence/validation/LEXINORM-PROBLEM-SETUP.md">Input, reference, metrics and acceptance criteria</a></p>'
        "</section>"
    )


def pipeline():
    stages = (
        (
            "science",
            "Frozen evidence",
            "Boundary protocol, reservation and results",
            "Validates the recorded boundary gate and supplies the dictionary fingerprints. "
            "A missing or inconsistent bundle blocks regeneration.",
            "Inspect the benchmark bundle in Full results.",
        ),
        (
            "dictionaries",
            "Dictionary integrity",
            "Frozen fingerprints and local files",
            "Compares SHA-256 values for the three historical dictionary inputs.",
            "Supply the pinned files using the dictionary replay recipe.",
        ),
        (
            "engine",
            "Engine smoke test",
            "Installed engine and in-memory fixtures",
            "Probes correction, combined edits, split vetoes and input integrity.",
            "Check the local dependencies and rerun the monitor.",
        ),
        (
            "controls",
            "Scorer controls",
            "Planted replay cases",
            "Runs the scorer with expected pass, fail and missing-evidence outcomes. "
            "Recovery requires these controls to pass.",
            "Run the scorer controls and inspect the failing case.",
        ),
        (
            "site",
            "Site integrity",
            "Source templates, assets and evidence bundle",
            "Compares the generated site to its sources. A failure can trigger regeneration.",
            "Rebuild and verify the generated site once its inputs are consistent.",
        ),
        (
            "recovery",
            "Site recovery",
            "Failed site check, valid bundle and passing controls",
            "When enabled, rebuilds generated output and repeats the site check. "
            "A validated scientific FAIL still permits site recovery.",
            "Review the event sequence and resolve any failed recovery precondition.",
        ),
    )
    items = "".join(
        f'<tr id="stage-{key}" data-check="{key}" role="row">'
        f'<th scope="row" role="rowheader"><details><summary>{label}</summary>'
        f"<p>{purpose}</p><p>{next_action}</p>"
        f'<a href="#monitor-log" data-event-stage="{key}" hidden>Filter events for {label}</a>'
        f'</details></th><td role="cell"><span class="mobile-stage-label" aria-hidden="true">Inputs</span>{inputs}</td>'
        '<td role="cell"><span class="mobile-stage-label" aria-hidden="true">Observation</span>'
        '<span class="status unrun" data-status>Not observed</span>'
        '<p class="chain-detail" data-detail hidden></p></td></tr>'
        for key, label, inputs, purpose, next_action in stages
    )
    options = "".join(
        f'<option value="{key}">{label}</option>' for key, label, *_ in stages
    )
    return (
        '<section id="pipeline" class="pipeline" aria-labelledby="pipeline-heading">'
        '<div class="pipeline-head"><div><h2 id="pipeline-heading">Pipeline</h2>'
        "<p>Dependency map and current checks</p></div>"
        '<button id="monitor-refresh" type="button" hidden>Refresh now</button></div>'
        '<div class="monitor-connection" role="status">'
        '<strong class="status unrun" id="monitor-state">OFFLINE</strong>'
        '<p id="monitor-observed" class="monitor-observed">Start the local monitor to view observations.</p></div>'
        '<figure class="recovery-flow"><figcaption>Recovery decision rule</figcaption>'
        '<ol class="recovery-steps" role="list">'
        '<li><strong>Require all</strong><ul role="list">'
        '<li><a href="#stage-site">Site check fails</a></li>'
        '<li><a href="#stage-science">Evidence bundle is valid</a></li>'
        '<li><a href="#stage-controls">Scorer controls pass</a></li>'
        "<li>Recovery is enabled</li></ul></li>"
        '<li><a href="#stage-recovery">Rebuild generated output</a></li>'
        '<li><a href="#stage-site">Repeat site check</a></li></ol>'
        '<p><a href="#stage-engine">Engine</a> and <a href="#stage-dictionaries">dictionary</a> '
        "checks run independently of the recovery decision.</p></figure>"
        '<div class="pipeline-matrix"><table role="table" aria-label="Pipeline stages and dependencies">'
        '<thead role="rowgroup"><tr role="row"><th scope="col" role="columnheader">Stage</th>'
        '<th scope="col" role="columnheader">Inputs or prerequisites</th>'
        '<th scope="col" role="columnheader">Last observation</th></tr></thead>'
        f'<tbody role="rowgroup">{items}</tbody></table></div>'
        '<div class="pipeline-bottom"><div id="monitor-log"><h3 id="monitor-log-title" tabindex="-1">Recent events</h3>'
        '<div id="monitor-filter-wrap" hidden><label for="monitor-filter">Filter by stage</label>'
        f'<select id="monitor-filter"><option value="">All stages</option>{options}</select></div>'
        '<p id="monitor-empty">Waiting for an observation from the local monitor.</p>'
        '<ol id="monitor-events" class="monitor-events"></ol></div>'
        '<div class="pipeline-guide"><h3>Local operation</h3>'
        "<details><summary>Start the local monitor</summary><p>Run from the repository root.</p>"
        '<code class="monitor-command">python scripts/monitor_site.py --port 8783 --interval 8 --data-dir PATH</code>'
        "<p>Replace <code>PATH</code> with the dictionary directory. Open "
        '<a href="http://127.0.0.1:8783/dashboard.html">the loopback dashboard</a> '
        "to view checks and recovery events. Add <code>--no-heal</code> to observe the checks without regeneration.</p></details>"
        "<p>After a rebuild, look for <strong>Site integrity FAIL</strong>, <strong>Site recovery HEALED</strong> "
        "and <strong>Site integrity PASS</strong> in order.</p></div></div></section>"
    )


def evidence_table(record, joined=False, boundary_trial=False):
    total = sum(record["sample"].values())
    rows = []
    samples = record["sample"]
    metrics = METRICS
    if boundary_trial:
        metrics += (
            (
                "split_exact",
                "Exact split correction",
                "Match historical and improve on join-only",
            ),
            ("merge_exact", "Exact merge correction", "Match or improve on join-only"),
        )
    arms = BOUNDARY_ARMS if boundary_trial else JOIN_ARMS if joined else ARMS
    headings = ["Historical", "Candidate"]
    if boundary_trial:
        headings = ["Historical", "Lightweight", "Join-only", "Candidate"]
    elif joined:
        headings.insert(1, "Incumbent")
    for key, label, rule in metrics:
        boundary = total - samples.get("ordinary", 0)
        denominator = boundary if key == "boundary_exact" else total
        counts = record["counts"]
        if key in ("split_exact", "merge_exact"):
            kind = key.split("_")[0]
            denominator = samples.get(kind, 0)
            counts = {arm: {key: record["counts_by_kind"][kind][arm]} for arm in arms}
        cells = "".join(f"<td>{counts[arm][key]}/{denominator}</td>" for arm in arms)
        if boundary_trial and key == "clean_changed":
            rule = "At most as many as lightweight"
        elif joined and key == "clean_changed":
            rule = "At most as many as incumbent"
        gate = "PASS" if record["gates"][key] else "FAIL"
        if record["status"] == "INDETERMINATE":
            gate = "INDETERMINATE"
        rows.append(
            f'<tr><th scope="row">{label}</th>{cells}'
            f"<td>{rule}</td><td>{badge(gate)}</td></tr>"
        )
    return (
        '<div class="table-wrap" tabindex="0" role="region" aria-label="Migration gate results">'
        '<table><thead><tr><th scope="col">Measure</th>'
        + "".join(f'<th scope="col">{name}</th>' for name in headings)
        + '<th scope="col">Acceptance rule</th>'
        '<th scope="col">Gate</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
    )


def join_summary(joined, protocol):
    (date,) = match(r"^Frozen (\d{4}-\d{2}-\d{2})\b", protocol)
    version = escape(joined["version"])
    status = badge(joined["status"])
    commits = (
        ("Historical", joined["baseline"]["commit"]),
        ("Incumbent", joined["incumbent_commit"]),
        ("Candidate", joined["candidate_commit"]),
    )
    revisions = " · ".join(
        f"{label} <code>{escape(commit[:7])}</code>" for label, commit in commits
    )
    sample = joined["sample"]
    kinds = joined["counts_by_kind"]
    reachable = joined["join_reference_reachable"]
    paths = (
        (JOIN_PROTOCOL, "Frozen protocol"),
        (JOIN_RESULT, "Row outcomes"),
        (JOIN_DOWNLOADS[2], "Recorded interpretation"),
        (JOIN_DOWNLOADS[3], "Replay script"),
        (JOIN_DOWNLOADS[4], "Reservation"),
        (JOIN_DOWNLOADS[5], "Reachability proof"),
    )
    links = " · ".join(
        f'<a href="evidence/{path.as_posix()}">{label}</a>' for path, label in paths
    )
    heading = f'<time datetime="{date}">{date}</time> · {version} · {status}'
    summary = (
        '<section class="panel"><h2>Independent English join gate</h2>'
        f'<p class="meta">{heading}</p><p class="meta">{revisions}</p>'
        f"{evidence_table(joined, joined=True)}"
        f'<p>Candidate merge references reachable {reachable}/{sample.get("merge", 0)}. '
        f'Exact merges {kinds["merge"]["join"]}/{sample.get("merge", 0)}. '
        f'Exact splits {kinds["split"]["join"]}/{sample.get("split", 0)}.</p>'
        f"<p>{links}</p></section>"
    )
    return heading, summary


def boundary_summary(record, report_available):
    date = record["recorded_date"]
    if not isinstance(date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ValueError("Invalid boundary record date")
    heading = (
        f'<time datetime="{date}">{date}</time> · {plain(record["version"])} · '
        f'{badge(record["status"])}'
    )
    commits = (
        ("Historical", record["baseline"]["commit"]),
        ("Join-only", record["incumbent_commit"]),
        ("Candidate", record["candidate_commit"]),
    )
    revisions = " · ".join(
        f"{label} <code>{plain(commit[:7])}</code>" for label, commit in commits
    )
    diagnostic = " ".join(
        f'{kind.capitalize()} references reachable {record["reachable_by_kind"][kind]}/'
        f'{record["sample"].get(kind, 0)}.'
        for kind in ("merge", "split")
    )
    paths = zip(
        (*BOUNDARY_DOWNLOADS, Path("validation/SpellingMigration.lean")),
        (
            "Row outcomes",
            "Frozen protocol",
            "Recorded interpretation",
            "Replay script",
            "Reservation",
            "Reachability proof",
            "Paired count proof",
        ),
    )
    links = " · ".join(
        f'<a href="evidence/{path.as_posix()}">{label}</a>'
        for path, label in paths
        if path != BOUNDARY_REPORT or report_available
    )
    summary = (
        '<section class="panel"><h2>Independent English boundary gate</h2>'
        f'<p class="meta">{heading}</p><p class="meta">{revisions}</p>'
        f"{evidence_table(record, boundary_trial=True)}<p>{diagnostic}</p>"
        f"<p>{links}</p></section>"
    )
    return heading, summary


def page_contents(
    markdown,
    protocol,
    report,
    record,
    joined=None,
    join_protocol=None,
    progress="",
    boundary=None,
    boundary_report=False,
    explorer="",
    intake=("", ""),
    context="",
    setup="",
):
    question, method, scope, milestone = (
        first_paragraph(markdown, heading) for heading in SECTIONS
    )
    (date,) = match(r"^Frozen (\d{4}-\d{2}-\d{2})\b", protocol)
    historical, candidate = match(
        r"Compare the basic algorithm from `([a-f0-9]{40})` with the basic API from `([a-f0-9]{40})`",
        protocol,
    )
    if historical != record["baseline"]["commit"]:
        raise ValueError("Protocol and result name different historical revisions")
    status = badge(record["status"])
    table = evidence_table(record)
    join_heading, join_panel = (
        join_summary(joined, join_protocol) if joined else ("", "")
    )
    boundary_heading, boundary_panel = (
        boundary_summary(boundary, boundary_report) if boundary else ("", "")
    )
    current_panel = (
        boundary_panel
        or join_panel
        or (
            '<section class="panel"><h2>Recorded evidence</h2>'
            f"<p>Historical migration gate {status}</p>{table}</section>"
        )
    )
    latest = boundary or joined or record
    arms = (
        (
            ("historical", "Historical"),
            ("lightweight", "Lightweight"),
            ("join", "Join-only"),
            ("candidate", "Candidate"),
        )
        if boundary
        else (
            (
                ("historical", "Historical"),
                ("current", "Lightweight"),
                ("join", "Candidate"),
            )
            if joined
            else (("old", "Historical"), ("new", "Candidate"))
        )
    )
    sample_size = sum(latest["sample"].values())
    current_status = badge(latest["status"])
    benchmark_name = (
        "Independent English boundary gate"
        if boundary
        else "Independent English join gate" if joined else "Holbrook migration gate"
    )
    chart_metrics = (
        ("typo_exact", "Exact correction", "Higher is better"),
        ("clean_changed", "Changes to corrected text", "Lower is better"),
        ("boundary_exact", "Exact boundary correction", "Higher is better"),
    )
    hero_chart = comparison(latest, (arms[0], arms[-1]), chart_metrics[-1:])
    if boundary or joined:
        hero_chart += comparison(
            latest,
            (arms[1], arms[-1]),
            (("clean_changed", "Reference-corrected text altered", "Lower is better"),),
        )
    figure_note = ""
    interpretation = ""
    if boundary:
        figure_note = (
            "Boundary repair uses split and merge windows. "
            "Preservation uses the paired reference-corrected windows. "
            f'<a href="evidence/{BOUNDARY_PROTOCOL.as_posix()}">Frozen acceptance criteria</a>'
        )
        if boundary["status"] == "FAIL" and not boundary["gates"]["clean_changed"]:
            interpretation = (
                '<p class="figure-finding">The candidate exceeded the permitted number '
                "of changes to reference-corrected windows.</p>"
            )
    dashboard_charts = comparison(latest, arms, chart_metrics)
    next_step = (
        "Review the boundary gate and replay record above."
        if boundary
        else (
            "The join experiment is recorded above. Split repair remains unrun."
            if joined
            else milestone
        )
    )
    roadmap = (
        ""
        if progress
        else f"<section><h2>Next experiment</h2><p>{next_step}</p></section>"
    )
    index_progress = (
        f'<details class="index-history"><summary>Earlier experiment milestones</summary>{progress}</details>'
        if intake[0] and progress
        else progress
    )
    setup_link = (
        '<a href="#problem-setup">Explore the problem setup</a>' if setup else ""
    )
    index = (
        '<section class="hero"><div class="hero-copy">'
        '<p class="cover-label">English spelling correction research</p>'
        "<h1>Word boundaries and text preservation</h1>"
        f'<p class="cover-question">{question}</p><div class="actions"><a class="button" href="dashboard.html">'
        'Open the dashboard</a><a href="evidence/LexiNorm-Research-Plan.md">'
        f"Read the research plan</a>{setup_link}</div></div>"
        '<figure class="hero-evidence" aria-labelledby="cover-benchmark">'
        '<div class="hero-evidence-head"><div><p>Frozen benchmark</p>'
        f'<h2 id="cover-benchmark">{benchmark_name}</h2></div>'
        f'<div class="figure-gate"><span>Gate</span>{current_status}</div></div>{hero_chart}'
        f'<figcaption class="sample-line">{interpretation}'
        f"{sample_size} annotated cases. {figure_note}</figcaption>"
        "</figure></section>"
        '<section class="editorial-grid" aria-labelledby="study-method">'
        '<h2 id="study-method">How the study tests preservation</h2>'
        f"<div><h3>Matched replays</h3><p>{method}</p></div>"
        f"<div><h3>Evidence scope</h3><p>{scope}</p></div></section>"
        f"{setup}{intake[0]}{context}{index_progress}{roadmap}"
    )
    controls = "".join(
        f'<li>{label} {badge(record["controls"][key]["status"])}</li>'
        for key, label in LABELS.items()
    )
    lean = ""
    if "Lean 4.8.0 accepted" in report:
        lean = (
            "<li>Lean 4.8.0 accepted the "
            '<a href="evidence/validation/SpellingMigration.lean">paired count proof</a>.</li>'
        )
    summary = escape(record["reference"]["version"])
    total = sum(record["sample"].values())
    holbrook_panel = (
        f'<p class="meta">Frozen record <time datetime="{date}">{date}</time> · {summary}</p>'
        f'<section class="panel"><h2>Holbrook migration gate</h2><p>{status} · {total} cases</p>'
        f'<p class="meta">Historical <code>{historical[:7]}</code> · Candidate <code>{candidate[:7]}</code></p>'
        f"{table}</section>"
    )
    historical_tables = ""
    if boundary or joined:
        historical_tables += (
            "<details><summary>Holbrook migration evidence</summary>"
            + holbrook_panel
            + "</details>"
        )
    if boundary and joined:
        historical_tables += (
            "<details><summary>Join-only experiment evidence</summary>"
            + join_panel
            + "</details>"
        )
    dashboard = (
        '<div class="dashboard-head"><div><h1>Acceptance dashboard</h1>'
        "<p>Monitor replay prerequisites, inspect recovery and trace the scientific record.</p></div>"
        f'<div class="verdict"><span>Recorded scientific gate</span>{current_status}'
        f"<small>{benchmark_name} · {sample_size} annotated cases</small></div></div>"
        '<nav class="section-nav" aria-label="Dashboard sections"><a href="#pipeline">Pipeline</a>'
        '<a href="#comparison">Comparison</a>'
        + ('<a href="#problem-setup">Problem setup</a>' if setup else "")
        + ('<a href="#evidence-gaps">Evidence gaps</a>' if intake[1] else "")
        + '<a href="#record">Full results</a><a href="#history">History</a></nav>'
        f"{pipeline()}"
        f'<section id="comparison"><h2>Benchmark comparison</h2>{explorer}'
        f'<div class="metrics" id="replay-fallback">{dashboard_charts}</div></section>'
        f"{setup}"
        f"{intake[1]}"
        f"{context}"
        f'<div id="record">{current_panel if (boundary or joined) else holbrook_panel}</div>'
        f"{progress}"
        '<div class="audit-grid">'
        "<section><h2>Scorer controls</h2><p>Each status shows the expected response to a planted case.</p>"
        f'<ul class="controls">{controls}</ul></section>'
        "<section><h2>Engineering evidence</h2><ul>"
        f'<li>The historical adapter matched {record["baseline"]["demo_cases"]} demo cases.</li>{lean}</ul>'
        '<p><a href="evidence/validation/PROTOCOL.md">Frozen protocol</a> · '
        '<a href="evidence/validation/holbrook-v2-results.json">Row outcomes</a> · '
        '<a href="evidence/validation/spelling_migration.py">Replay script</a></p></section></div>'
        f'<section id="history" class="panel"><h2>History</h2><p>{date} · {summary} · {status}</p>'
        + "".join(
            f"<p>{entry}</p>" for entry in (join_heading, boundary_heading) if entry
        )
        + '<p><a href="evidence/validation/RESULTS.md">Read the recorded interpretation</a></p>'
        + historical_tables
        + "</section>"
        f"{roadmap}"
    )
    return index, dashboard


def pages(root):
    downloads = DOWNLOADS + (JOIN_DOWNLOADS if (root / JOIN_RESULT).exists() else ())
    if (root / BOUNDARY_RESULT).exists():
        downloads += tuple(
            path
            for path in BOUNDARY_DOWNLOADS
            if path != BOUNDARY_REPORT or (root / path).exists()
        )
    context_available = (root / CONTEXT_RESULT).is_file() and (
        root / CONTEXT_REPORT
    ).is_file()
    downloads += tuple(
        path
        for path in OPTIONAL_DOWNLOADS
        if path not in {CONTEXT_RESULT, CONTEXT_REPORT} and (root / path).is_file()
    )
    if context_available:
        downloads += (CONTEXT_RESULT, CONTEXT_REPORT)
    files = {path: (root / path).read_bytes() for path in downloads}
    for path in AJMC_ILLUSTRATIONS:
        if path in files and not ajmc_line_bytes(files, path):
            del files[path]
    if GAZETTE_SCAN in files and not gazette_scan_bytes(files):
        del files[GAZETTE_SCAN]
    if CROSS_TITLE_SCAN in files and not cross_title_scan_bytes(files):
        del files[CROSS_TITLE_SCAN]
    if CROSS_TITLE_CROP_ARCHIVE in files and not cross_title_archive_bytes(files):
        del files[CROSS_TITLE_CROP_ARCHIVE]
    text = {
        path: "\n".join(data.decode("utf-8-sig").splitlines())
        for path, data in files.items()
        if path not in BINARY_DOWNLOADS
    }
    record = load_record(text[RESULTS])
    joined = load_join_record(text[JOIN_RESULT]) if JOIN_RESULT in text else None
    boundary = (
        load_boundary_record(text[BOUNDARY_RESULT]) if BOUNDARY_RESULT in text else None
    )
    records = {RESULTS: record}
    if joined is not None:
        records[JOIN_RESULT] = joined
    if boundary is not None:
        records[BOUNDARY_RESULT] = boundary
    if COMPOUND_RESULT in text:
        compound = json.loads(text[COMPOUND_RESULT])
        if compound["descriptive_only"] is not True:
            raise ValueError("Split-veto record must be descriptive")
        records[COMPOUND_RESULT] = compound
    explorer = (root / EXPLORER_TEMPLATE).read_text(encoding="utf-8-sig")
    explorer += f'<script type="application/json" id="replay-data">{explorer_data(records)}</script>'
    intake = (
        intake_panels(text[INTAKE_STATUS], files) if INTAKE_STATUS in text else ("", "")
    )
    context = ""
    if context_available:
        first_context = context_development(text[CONTEXT_RESULT])
        rfc_result = root / RFC_CONTEXT_RESULT
        if rfc_result.is_file():
            context = context_corpus_panel(
                first_context,
                context_development(rfc_result.read_bytes(), RFC_CONTEXT_VERSION),
            )
        else:
            context = context_panel(first_context)
    for path, render in (
        (SOFTWARE_CONTEXT_RESULT, software_context_panel),
        (ACL_SOFTWARE_RESULT, acl_software_panel),
    ):
        if (root / path).is_file():
            context += render((root / path).read_bytes())
    context += spacing_factorial_panel(text)
    context = (
        commit_oracle_panel(files)
        + memory_panel(files)
        + ranked_gap_panel(root, files)
        + clean_passage_panel(root, files)
        + natural_spacing_panel(files)
        + context
    )
    progress_path = root / BOUNDARY_WORK
    progress = (
        work_summary(
            progress_path.read_text(encoding="utf-8-sig"),
            archived=INTAKE_STATUS in files,
        )
        if progress_path.exists()
        else ""
    )
    contents = page_contents(
        text[PLAN],
        text[PROTOCOL],
        text[Path("validation/RESULTS.md")],
        record,
        joined,
        text.get(JOIN_PROTOCOL),
        progress,
        boundary,
        BOUNDARY_REPORT in files,
        explorer,
        intake,
        context,
        problem_setup_panel(files) if PROBLEM_SETUP in files else "",
    )
    template = Template((root / "site/page.html").read_text(encoding="utf-8-sig"))
    result = {Path("evidence") / path: data for path, data in files.items()}
    for asset in ASSETS:
        result[asset] = (root / "site" / asset).read_bytes()
    entries = (
        ("index.html", "Research and evidence"),
        ("dashboard.html", "Acceptance dashboard"),
    )
    for (filename, title), content in zip(entries, contents):
        navigation = []
        for href, label in entries:
            current = ' aria-current="page"' if href == filename else ""
            navigation.append(f'<a href="{href}"{current}>{label}</a>')
        result[Path(filename)] = template.substitute(
            title=title,
            navigation="".join(navigation),
            content=content,
            kind="research" if filename == "index.html" else "dashboard",
            script=(
                '<script src="monitor.js" defer></script>'
                '<script src="replay-explorer.js" defer></script>'
                if filename == "dashboard.html"
                else ""
            ),
            stylesheet=(
                '<link rel="stylesheet" href="pipeline.css">'
                if filename == "dashboard.html"
                else ""
            ),
        ).encode("utf-8")
    return result


def build(root, check=False):
    generated = pages(root)
    output = root / OUTPUT
    for target in output.rglob("*"):
        if target.is_file() and target.relative_to(output) not in generated:
            raise ValueError(
                f"Unexpected file in site output at {target.relative_to(output)}"
            )
    if check:
        for path, contents in generated.items():
            target = output / path
            if not target.is_file() or target.read_bytes() != contents:
                raise ValueError(
                    f"Site output is stale or missing at {path.as_posix()}"
                )
        return
    for path, contents in generated.items():
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check generated pages without writing"
    )
    args = parser.parse_args()
    try:
        build(ROOT, args.check)
    except (KeyError, OSError, TypeError, ValueError) as error:
        print(f"LexiNorm site build failed ({error})", file=sys.stderr)
        return 1
    print(f"LexiNorm local site at {ROOT / OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
