import hashlib
import json
from copy import deepcopy

import pytest

from scripts import build_site as site


def encode(value):
    return (json.dumps(value, sort_keys=True) + "\n").encode()


def row(correct, wrong, dual, changed):
    return {
        "mentions": 6,
        "correct": {
            "unique": correct,
            "no_match": 6 - correct,
            "ambiguous": 0,
            "insufficient": 0,
        },
        "wrong": {
            "unique": wrong,
            "no_match": 6 - wrong,
            "ambiguous": 0,
            "insufficient": 0,
        },
        "dual_unique": dual,
        "provisional_equal": correct - changed - dual,
        "provisional_changed": changed,
        "unique_correct_equal": correct - changed,
        "unique_correct_changed": changed,
        "single_literal_qid": 2,
        "provisional_single_literal_qid": 1,
    }


def fixture():
    crossline_interval = {"page": "work_01", "line": "work_01_6", "start": 0, "end": 6}
    right_interval = {"page": "work_02", "line": "work_02_8", "start": 0, "end": 8}
    frame = {
        "total": {
            "baseline": row(correct=2, wrong=0, dual=0, changed=0),
            "crossline": row(correct=3, wrong=0, dual=0, changed=1),
            "right_only": row(correct=4, wrong=2, dual=2, changed=1),
        },
        "comparison": {
            "crossline": {
                "lost_baseline_provisional": 0,
                "unique_wrong_page_delta": 0,
                "added_provisional": 1,
                "added_differing_mentions": 1,
                "added_differing_person_intervals": 1,
                "print_review": [crossline_interval],
                "beyond_print_cap": 0,
            },
            "right_only": {
                "lost_baseline_provisional": 1,
                "unique_wrong_page_delta": 2,
                "added_provisional": 1,
                "added_differing_mentions": 1,
                "added_differing_person_intervals": 1,
                "print_review": [right_interval],
                "beyond_print_cap": 0,
            },
        },
        "wrong_page_assignments": {"a": "b", "b": "a"},
    }
    result = {
        "version": 1,
        "bindings": {"frame": "example"},
        "frames": {name: deepcopy(frame) for name in ("training", "development")},
    }
    review = {
        "version": 1,
        "report_sha256_lf": hashlib.sha256(encode(result)).hexdigest(),
        "decisions": {"development": "PASS", "attribution": "SUPPORTED"},
        "confirmed": {
            frame: {"crossline": 1, "right_only": 0}
            for frame in ("training", "development")
        },
        "reviews": [
            {"frame": frame, **interval, "arms": [arm], "status": status}
            for frame in ("training", "development")
            for arm, interval, status in (
                ("crossline", crossline_interval, "confirmed"),
                ("right_only", right_interval, "wrong_interval"),
            )
        ],
    }
    return result, review


def downloads(result, review, *, bind=True):
    report = encode(result)
    if bind:
        review["report_sha256_lf"] = hashlib.sha256(report).hexdigest()
    return {
        site.AJMC_CONTEXT_RESULT: report,
        site.AJMC_CONTEXT_REVIEW: encode(review),
        site.AJMC_CONTEXT_PROTOCOL: b"protocol",
        site.AJMC_CONTEXT_REPORT: b"result",
        site.AJMC_DEV_PAGES: b"frame",
    }


def test_panel_reports_each_frame_and_arm_with_bound_confirmations():
    files = downloads(*fixture())
    html = site.ajmc_context_panel(files, link_root="https://example.org/frozen/")
    assert 'id="entity-context-evidence"' in html
    assert "<strong>PASS</strong>" in html
    assert "<strong>SUPPORTED</strong>" in html
    assert html.count("<tr>") == 7
    assert (
        '<td>Development</td><th scope="row">Previous line + right context</th>'
        "<td>6</td><td>3</td><td>0</td><td>1</td><td>1</td>"
    ) in html
    assert f"https://example.org/frozen/{site.AJMC_DEV_PAGES.as_posix()}" in html
    assert 'id="entity-context-evidence"' in site.problem_setup_panel(files)


def test_panel_preserves_scientific_failure():
    result, review = fixture()
    review["decisions"] = {"development": "FAIL", "attribution": "UNSUPPORTED"}
    html = site.ajmc_context_panel(downloads(result, review))
    assert "<strong>FAIL</strong>" in html
    assert "<strong>UNSUPPORTED</strong>" in html


@pytest.mark.parametrize(
    "path",
    [site.AJMC_CONTEXT_RESULT, site.AJMC_CONTEXT_REVIEW],
)
def test_panel_omits_absent_evidence(path):
    files = downloads(*fixture())
    del files[path]
    assert site.ajmc_context_panel(files) == ""


def test_panel_omits_missing_decision():
    result, review = fixture()
    del review["decisions"]["development"]
    assert site.ajmc_context_panel(downloads(result, review)) == ""


def test_panel_omits_stale_print_review_even_when_frames_are_coherent():
    result, review = fixture()
    review["report_sha256_lf"] = "0" * 64
    assert site.ajmc_context_panel(downloads(result, review, bind=False)) == ""


def test_panel_omits_incoherent_review_totals():
    result, review = fixture()
    review["confirmed"]["development"]["crossline"] = 2
    assert site.ajmc_context_panel(downloads(result, review)) == ""


def test_panel_accepts_shared_interval_reviewed_once():
    result, review = fixture()
    arms = result["frames"]["training"]["comparison"]
    arms["right_only"]["print_review"] = arms["crossline"]["print_review"]
    review["reviews"][0]["arms"].append("right_only")
    review["reviews"].pop(1)
    review["confirmed"]["training"]["right_only"] = 1
    assert 'id="entity-context-evidence"' in site.ajmc_context_panel(
        downloads(result, review)
    )


@pytest.mark.parametrize("invalidate", ["duplicate", "wrong_interval", "missing"])
def test_panel_omits_review_rows_without_registered_intervals(invalidate):
    result, review = fixture()
    if invalidate == "duplicate":
        review["reviews"].append(review["reviews"][0])
    elif invalidate == "wrong_interval":
        review["reviews"][0]["end"] += 1
    else:
        review["reviews"].pop()
    assert site.ajmc_context_panel(downloads(result, review)) == ""


@pytest.mark.parametrize("key", ["unique_wrong_page_delta", "added_provisional"])
def test_panel_omits_incoherent_comparison_totals(key):
    result, review = fixture()
    result["frames"]["development"]["comparison"]["crossline"][key] += 1
    assert site.ajmc_context_panel(downloads(result, review)) == ""


def bound_followups(files):
    context_sha = hashlib.sha256(files[site.AJMC_CONTEXT_RESULT]).hexdigest()
    page = "work_0001"
    reference = {
        "version": 1,
        "page": page,
        "rows": [
            {"line": f"{page}_{number}", "start": 0, "end": 6, "status": "equal"}
            for number in range(1, 10)
        ],
    }
    training = {
        **reference,
        "context_sha256_lf": context_sha,
        "rows": reference["rows"] + reference["rows"][:1],
    }
    dev_raw, train_raw = encode(reference), encode(training)
    dev_sha = hashlib.sha256(dev_raw).hexdigest()
    coordinate = {
        "version": 1,
        "bindings": {
            "report_sha256_lf": context_sha,
            "reference_sha256_lf": dev_sha,
        },
        "page": page,
        "sampled_people": 9,
        "denominators": {"equal": 9, "different": 0, "unresolved": 0},
        "by_arm": {
            arm: {
                "equal": {"exact_coordinate": exact, "abstained": 9 - exact},
                "different": {"exact_coordinate": 0},
                "unresolved": {"exact_coordinate": 0},
            }
            for arm, exact in (("baseline", 3), ("crossline", 3), ("right_only", 4))
        },
    }
    boundary_frame = {
        "occurrences": 9,
        "verified_physical_intervals": 9,
        "distinct_counts": {
            arm: {"equal": {"exact": n, "wrong_interval": 9 - n}}
            for arm, n in (("unchanged", 4), ("last_word", 6), ("context", 5))
        },
    }
    boundary = {
        "version": 1,
        "bindings": {
            "context_sha256_lf": context_sha,
            "references_sha256_lf": {
                "training": hashlib.sha256(train_raw).hexdigest(),
                "development": dev_sha,
            },
        },
        "gate": {
            "primary": "PASS",
            "left_context_attribution": "FAIL",
            "known_noisy_intervals_recovered": [["one", 0, 1], ["two", 0, 1]],
        },
        "frames": {
            "development": boundary_frame,
            "training": {**boundary_frame, "occurrences": 10},
        },
    }
    files.update(
        {
            site.AJMC_DEV_PERSON_REFERENCE: dev_raw,
            site.AJMC_RIGHT_REFERENCE: train_raw,
            site.AJMC_DEV_COORDINATE_CHECK: encode(coordinate),
            site.AJMC_BOUNDARY_RESULT: encode(boundary),
            site.AJMC_LINE_ORDER: b"line order",
        }
    )


def test_exact_coordinate_followups_display_status_and_separate_frames():
    files = downloads(*fixture())
    bound_followups(files)
    html = site.ajmc_context_panel(files)
    assert "confirmed in capped print review" in html
    assert "3/9 for same line, 3/9 for previous line and right context" in html
    assert "4/9 for right context only" in html
    assert "noisy-name recall is undefined" in html
    assert 'id="entity-boundary-evidence"' in html
    assert "Training regression gate <strong>PASS</strong>" in html
    assert "Left-context attribution <strong>FAIL</strong>" in html
    assert "Preceding OCR context</th><td>5/9</td><td>5/9</td>" in html
    assert site.AJMC_LINE_ORDER.as_posix() in html


@pytest.mark.parametrize("corruption", ["reference_hash", "boundary_counts"])
def test_unbound_followup_is_hidden_without_suppressing_primary_panel(corruption):
    files = downloads(*fixture())
    bound_followups(files)
    if corruption == "reference_hash":
        ref = json.loads(files[site.AJMC_DEV_PERSON_REFERENCE])
        ref["rows"][0]["start"] += 1
        files[site.AJMC_DEV_PERSON_REFERENCE] = encode(ref)
    else:
        result = json.loads(files[site.AJMC_BOUNDARY_RESULT])
        result["frames"]["development"]["distinct_counts"]["context"]["equal"][
            "exact"
        ] += 1
        files[site.AJMC_BOUNDARY_RESULT] = encode(result)
    html = site.ajmc_context_panel(files)
    assert 'id="entity-context-evidence"' in html
    assert 'id="entity-boundary-evidence"' not in html
    assert site.AJMC_BOUNDARY_RESULT.as_posix() not in html
    if corruption == "reference_hash":
        assert "Independent development coordinates" not in html


def test_review_example_marks_exact_print_substring_and_handles_invalid_offsets():
    result, review = fixture()
    coords = {
        "page": "sophoclesplaysa05campgoog_0050",
        "line": "sophoclesplaysa05campgoog_0050_19",
        "start": 0,
        "end": 13,
    }
    result["frames"]["training"]["comparison"]["right_only"]["print_review"] = [coords]
    review["reviews"][1].update(
        coords,
        reading="the Eumenides",
        reference_reading="Eumenides",
        reference_start=4,
        reference_end=13,
    )
    html = site.ajmc_context_panel(downloads(result, review))
    assert "<mark>the Eumenides</mark>" in html
    assert "the <mark>Eumenides</mark>" in html
    assert "Pinned printed line" in html
    del review["reviews"][1]["reference_end"]
    html = site.ajmc_context_panel(downloads(result, review))
    assert "Inspect a correct-page boundary error" not in html
    assert 'id="entity-context-evidence"' in html
