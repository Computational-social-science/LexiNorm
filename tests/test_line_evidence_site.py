import importlib.util
import json
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_lexinorm_site_line_evidence", ROOT / "scripts/build_site.py"
)
site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(site)


def synthetic_results():
    def totals(edits, repairs, losses, damaged, lines):
        return {
            "rows": 500,
            "edits_issued": edits,
            "exact_repairs": repairs,
            "exact_losses": losses,
            "introduced_correct_gap_errors": damaged,
            "lines_changed": lines,
        }

    sides = {
        "corrupt": {
            "requested": 136,
            "matched_feasible": True,
            "matched": {
                "local": {"totals": totals(136, 3, 3, 15, 41)},
                "line": {"totals": totals(136, 1, 1, 13, 37)},
                "line_vs_local": {"correct_gap_error_difference": -2},
            },
        },
        "clean": {
            "requested": 43,
            "matched_feasible": True,
            "matched": {
                "local": {"totals": totals(43, 0, 37, 43, 37)},
                "line": {"totals": totals(43, 0, 36, 43, 36)},
                "line_vs_local": {"correct_gap_error_difference": 0},
            },
        },
    }
    for side in sides.values():
        side["available_edits"] = dict.fromkeys(("local", "line"), side["requested"])
        side["natural"] = deepcopy(side["matched"])
    criteria = {
        "fewer_introduced_correct_gap_errors": True,
        "positive_exact_line_net_vs_unchanged": False,
        "no_decline_in_exact_repairs": False,
        "no_increase_in_altered_reference_lines": True,
    }
    return {
        "version": 1,
        "rows": 500,
        "scope": "Previously exposed ACL development rows",
        "sides": sides,
        "development_gate": {"status": "FAIL", "criteria": criteria},
    }


def test_line_evidence_panel_displays_matched_outcomes_and_links(tmp_path):
    record = synthetic_results()
    panel = site.line_evidence_development(record)
    assert "ACL development only" in panel
    assert "136" in panel and "43" in panel
    assert "Complete repairs" in panel
    assert "Spoiled exact lines" in panel
    assert "Initially correct gaps damaged" in panel
    assert "37 / 500" in panel
    assert "every issued edit damages one initially correct" in panel
    assert "One or more preregistered development criteria failed" in panel
    assert 'class="table-wrap" role="region"' in panel and 'tabindex="0"' in panel

    for relative in (
        Path("validation/LEXINORM-LINE-EVIDENCE-RESULTS.md"),
        Path("validation/LEXINORM-LINE-EVIDENCE-PROTOCOL.md"),
    ):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("evidence", encoding="utf-8")
    result_target = tmp_path / site.LINE_EVIDENCE_RESULT
    result_target.parent.mkdir(parents=True, exist_ok=True)
    result_target.write_text(json.dumps(record), encoding="utf-8")
    available = {
        Path("validation/LEXINORM-LINE-EVIDENCE-RESULTS.md"): b"evidence",
        Path("validation/LEXINORM-LINE-EVIDENCE-PROTOCOL.md"): b"evidence",
    }
    rendered = site.ranked_gap_panel(tmp_path, available)
    assert 'id="ranked-gaps"' in rendered
    assert 'id="line-evidence-heading"' in rendered
    for relative in (
        "validation/LEXINORM-LINE-EVIDENCE-RESULTS.md",
        "validation/LEXINORM-LINE-EVIDENCE-PROTOCOL.md",
        "validation/lexinorm-line-evidence-results.json",
    ):
        assert rendered.count(f'href="evidence/{relative}"') == 1
    assert site.LINE_EVIDENCE_RESULT in available


@pytest.mark.parametrize("local", [40, 43])
def test_line_evidence_panel_flags_underfill_and_single_missing_side(local):
    record = synthetic_results()
    clean = record["sides"]["clean"]
    clean["matched_feasible"] = False
    clean["available_edits"] = {"local": local, "line": 39}
    clean["matched"] = None
    for arm, budget in clean["available_edits"].items():
        clean["natural"][arm]["totals"].update(
            edits_issued=budget, introduced_correct_gap_errors=budget
        )
    clean["natural"]["line_vs_local"]["correct_gap_error_difference"] = 39 - local
    record["development_gate"] = {"status": "INFEASIBLE", "criteria": None}
    panel = site.line_evidence_development(record)
    assert "INFEASIBLE. Requested 43 edits" in panel
    assert "joint matched decision is indeterminate" in panel
    assert "Corrupt inputs · Same-line rule" in panel
    assert "Reference-side inputs · Same-line rule" not in panel
    assert "<tbody><p>" not in panel


def test_line_evidence_recomputes_positive_gate():
    record = synthetic_results()
    record["sides"]["corrupt"]["matched"]["line"]["totals"]["exact_repairs"] = 3
    record["development_gate"] = {
        "status": "PASS",
        "criteria": dict.fromkeys(record["development_gate"]["criteria"], True),
    }
    assert (
        "All preregistered development criteria passed"
        in site.line_evidence_development(record)
    )


def test_line_evidence_invalid_results_are_not_downloadable(tmp_path):
    record = synthetic_results()
    record["development_gate"]["status"] = "PASS"
    with pytest.raises(ValueError):
        site.line_evidence_development(record)

    target = tmp_path / site.LINE_EVIDENCE_RESULT
    target.parent.mkdir()
    target.write_text(json.dumps(record), encoding="utf-8")
    available = {}
    rendered = site.ranked_gap_panel(tmp_path, available)
    assert "Same-line evidence results could not be verified" in rendered
    assert "evidence/validation/LEXINORM-LINE-EVIDENCE" not in rendered
    assert site.LINE_EVIDENCE_RESULT not in available

    record = synthetic_results()
    record["development_gate"]["criteria"][
        "fewer_introduced_correct_gap_errors"
    ] = False
    with pytest.raises(ValueError, match="gate disagrees"):
        site.line_evidence_development(record)

    record = synthetic_results()
    record["sides"]["clean"]["matched"]["line"]["totals"]["lines_changed"] = 44
    with pytest.raises(ValueError, match="counts"):
        site.line_evidence_development(record)


def test_line_evidence_optional_downloads_registered():
    assert site.LINE_EVIDENCE_RESULT not in site.OPTIONAL_DOWNLOADS
    assert (
        Path("validation/LEXINORM-LINE-EVIDENCE-RESULTS.md") in site.OPTIONAL_DOWNLOADS
    )
    assert (
        Path("validation/LEXINORM-LINE-EVIDENCE-PROTOCOL.md") in site.OPTIONAL_DOWNLOADS
    )
    assert (
        Path("validation/LEXINORM-LEXICON-HISTORY-SOURCE.md") in site.OPTIONAL_DOWNLOADS
    )
