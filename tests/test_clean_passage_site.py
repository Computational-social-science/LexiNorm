"""Check the public passage display using counts from an artificial sample."""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "clean_passage_site", ROOT / "scripts/build_site.py"
)
site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(site)


def group(altered, exact, selected=0, works=22):
    return {
        "works": works,
        "edits": altered,
        "works_altered": altered,
        "exact": exact,
        "target_selected": selected,
        "target_with_collateral": 0,
        "missed_target": works - selected if selected else 0,
        "off_target_edits": altered - selected,
        "eligible_gaps": 150,
    }


@pytest.fixture
def record():
    return {
        "version": 1,
        "policy": "RFC endorsement at natural issuance",
        "population": 500,
        "sample": 24,
        "missing": 2,
        "groups": {
            "clean": group(1, 21),
            "split": group(3, 2, 2),
            "merge": group(1, 0) | {"missed_target": 22},
        },
        "copy_comparator_exact": {"clean": 22, "split": 0, "merge": 0},
        "both_planted_directions_repaired": False,
        "finite_frame": {
            "sample_harm_interval": [1, 3],
            "upper_population_harmed_count": 144,
            "upper_at_zero_observed_and_missing": 57,
            "minimum_zero_hit_sample_at_1_per_500": 388,
            "worst_case_pvalue_fraction": "1",
            "supports_at_most_1_per_500": False,
        },
    }


def put_record(path, record):
    target = path / site.CLEAN_PASSAGE_RESULT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record), encoding="utf-8")
    return target.read_bytes()


def test_scored_passage_panel(record, tmp_path):
    raw = put_record(tmp_path, record)
    downloads = {
        site.CLEAN_PASSAGE_PROTOCOL: b"registered",
        site.CLEAN_PASSAGE_REPORT: b"interpretation",
    }
    content = site.clean_passage_panel(tmp_path, downloads)
    assert "<h2>Publisher passage preservation</h2>" in content
    assert 'tabindex="0"' in content and 'scope="row"' in content
    assert "Publisher passages altered</th><td>1/22</td>" in content
    assert "Planted SPLIT passages restored exactly</th><td>2/22</td>" in content
    assert "Planted MERGE passages restored exactly</th><td>0/22</td>" in content
    assert "Missing works 2/24" in content and "144/500" in content
    assert "Conditional on uniform sampling from the fixed edition stratum" in content
    assert "unmet" in content and "unestablished" in content
    assert all(f"evidence/{path.as_posix()}" in content for path in downloads)
    assert downloads[site.CLEAN_PASSAGE_RESULT] == raw


def test_pending_passage_displays_only_protocol(tmp_path):
    assert site.clean_passage_panel(tmp_path, {}) == ""
    content = site.clean_passage_panel(tmp_path, {site.CLEAN_PASSAGE_PROTOCOL: b"stub"})
    assert "unavailable" in content and "<table>" not in content
    assert "Passage protocol" in content and "Passage result record" not in content


@pytest.mark.parametrize(
    "corruption",
    [
        {"groups": {"clean": {}, "split": {}, "merge": {}}},
        {"copy_comparator_exact": {"clean": 22, "split": 0, "merge": 2}},
        {"both_planted_directions_repaired": True},
        {"missing": -1},
    ],
)
def test_declines_contradictory_record(record, tmp_path, corruption):
    put_record(tmp_path, record | corruption)
    downloads = {}
    content = site.clean_passage_panel(tmp_path, downloads)
    assert "could not be verified" in content and "<table>" not in content
    assert site.CLEAN_PASSAGE_RESULT not in downloads


def test_bound_must_follow_missingness_and_harm(record):
    record["finite_frame"]["upper_population_harmed_count"] = 57
    with pytest.raises(ValueError, match="inference disagrees"):
        site.clean_passage_development(record)


def test_census_display_binds_sample_and_rejects_wrong_bounds():
    sample = (site.ROOT / site.CLEAN_PASSAGE_RESULT).read_bytes()
    census = json.loads((site.ROOT / site.CLEAN_CENSUS_RESULT).read_bytes())
    table = site.edition_census_table(census, sample)
    assert "Full frame" in table and "Remaining editions" in table
    with pytest.raises(ValueError, match="registered sample"):
        site.edition_census_table(census, sample + b" ")
    census["clean_alteration_fraction_range"]["numerator"][0] += 1
    with pytest.raises(ValueError, match="risk range"):
        site.edition_census_table(census, sample)


def test_empty_eligibility_has_no_repair_claim(record):
    record.update(
        missing=24,
        groups={arm: {} for arm in record["groups"]},
        copy_comparator_exact={arm: 0 for arm in record["groups"]},
    )
    record["finite_frame"].update(
        sample_harm_interval=[0, 24], upper_population_harmed_count=500
    )
    content = site.clean_passage_development(record)
    assert "No eligible observations" in content
    assert "500/500" in content and "Missing works 24/24" in content


def test_build_publishes_verified_panel_on_both_pages(record, tmp_path):
    for relative in (
        *site.DOWNLOADS,
        Path("site/page.html"),
        site.EXPLORER_TEMPLATE,
        *(Path("site") / asset for asset in site.ASSETS),
    ):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / relative).read_bytes())
    raw = put_record(tmp_path, record)
    (tmp_path / site.CLEAN_PASSAGE_PROTOCOL).write_text("Protocol", encoding="utf-8")
    (tmp_path / site.CLEAN_PASSAGE_REPORT).write_text("Results", encoding="utf-8")
    pages = site.pages(tmp_path)
    for page in ("index.html", "dashboard.html"):
        rendered = pages[Path(page)].decode()
        assert rendered.count('id="clean-passage"') == 1
        assert (Path("evidence") / site.CLEAN_PASSAGE_RESULT).as_posix() in rendered
    assert pages[Path("evidence") / site.CLEAN_PASSAGE_RESULT] == raw
