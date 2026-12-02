import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "rfc_gap_site", ROOT / "scripts/build_site.py"
)
site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(site)


def exposure(singleton, multiple):
    return {
        name: {"promoted": 0, "demoted": 0, "neutral": count}
        for name, count in (("singleton", singleton), ("multiple", multiple))
    }


def arm(budget, singleton, repairs, losses, harm, changed):
    return {
        "totals": {
            "rows": 500,
            "edits_issued": budget,
            "exact_repairs": repairs,
            "exact_losses": losses,
            "introduced_correct_gap_errors": harm,
            "lines_changed": changed,
            "net_exact_vs_unchanged": repairs - losses,
        },
        "by_initial_wrong_units": {"one": {"exact_repairs": repairs}},
        "issued_exposure": exposure(singleton, budget - singleton),
    }


@pytest.fixture
def record():
    return {
        "version": 1,
        "rows": 500,
        "source_files": 478,
        "scope": "Previously exposed ACL development rows",
        "sides": {
            "corrupt": {
                "requested": 136,
                "matched_feasible": True,
                "pool_exposure": exposure(90, 160),
                "natural_all_policies": {"totals": {"edits_issued": 250}},
                "matched": {
                    "local": arm(136, 11, 3, 2, 15, 40),
                    "allocation": arm(136, 12, 3, 2, 14, 39),
                    "rfc": arm(136, 12, 4, 1, 12, 36),
                },
            },
            "clean": {
                "requested": 43,
                "matched_feasible": True,
                "pool_exposure": exposure(10, 60),
                "natural_all_policies": {"totals": {"edits_issued": 70}},
                "matched": {
                    "local": arm(43, 5, 0, 40, 43, 40),
                    "allocation": arm(43, 4, 0, 37, 43, 37),
                    "rfc": arm(43, 4, 0, 36, 43, 36),
                },
            },
        },
        "development_gate": {
            "status": "PASS",
            "criteria": {
                "more_one_edit_exact_repairs_than_both_controls": True,
                "positive_exact_line_net_vs_unchanged": True,
                "no_more_correct_gaps_damaged_than_either_control": True,
                "no_more_clean_lines_altered_than_either_control": True,
            },
            "lost_exact_repairs": {"local": 0, "allocation": 0},
        },
    }


def test_public_panel_transfers_only_present_references(tmp_path, record):
    result = tmp_path / site.RFC_GAP_RESULT
    result.parent.mkdir()
    result.write_text(json.dumps(record), encoding="utf-8")
    available = {site.RFC_GAP_PROTOCOL: b"protocol"}
    page = site.ranked_gap_panel(tmp_path, available)
    assert "<strong>PASS</strong>" in page
    assert "136 OCR edits and 43 clean-input edits" in page
    assert '<div class="table-wrap" role="region"' in page and 'tabindex="0"' in page
    assert '<th scope="row">RFC ranking</th><td>4</td><td>4</td>' in page
    assert page.count(f"evidence/{site.RFC_GAP_RESULT.as_posix()}") == 1
    assert f"evidence/{site.RFC_GAP_PROTOCOL.as_posix()}" in page
    assert f"evidence/{site.RFC_GAP_REPORT.as_posix()}" not in page
    assert available[site.RFC_GAP_RESULT] == result.read_bytes()


def test_failure_and_false_pass(record):
    record["sides"]["corrupt"]["matched"]["rfc"] = arm(136, 12, 3, 1, 12, 36)
    with pytest.raises(ValueError, match="gate disagrees"):
        site.rfc_gap_development(record)
    gate = record["development_gate"]
    gate["status"] = "FAIL"
    gate["criteria"]["more_one_edit_exact_repairs_than_both_controls"] = False
    assert "<strong>FAIL</strong>" in site.rfc_gap_development(record)


def test_mismatched_group_counts_rejected(record):
    allocation = record["sides"]["corrupt"]["matched"]["allocation"]
    allocation["issued_exposure"] = exposure(11, 125)
    with pytest.raises(ValueError, match="group quotas differ"):
        site.rfc_gap_development(record)


def test_underfilled_side_excludes_matched_table(record):
    clean = record["sides"]["clean"]
    clean.update(
        matched=None,
        matched_feasible=False,
        pool_exposure=exposure(10, 32),
        natural_all_policies={"totals": {"edits_issued": 42}},
    )
    record["development_gate"] = {
        "status": "INFEASIBLE",
        "criteria": None,
        "lost_exact_repairs": None,
    }
    page = site.rfc_gap_development(record)
    assert "INFEASIBLE" in page and "<table>" not in page
