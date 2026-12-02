"""Exercise the fixed catalogue scorer on planted data and broken witnesses."""

import json
from io import BytesIO
from pathlib import Path
from urllib.error import URLError

import pytest


@pytest.fixture
def study(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    import clean_passage_census

    return clean_passage_census


def manifest():
    states = [
        {
            "full_name": f"standardebooks/work-{i}",
            "id": i + 1,
            "head_commit_observed_at_manifest_query": f"{i:040x}",
        }
        for i in range(99)
    ]
    return {
        "population": {"eligible_count": 99},
        "repository_revision_manifest": {"states": states, "unit_count": 99},
        "sampling": {
            "selected_repositories": [
                dict(row, head_commit=row["head_commit_observed_at_manifest_query"])
                for row in states[:24]
            ],
        },
    }


def write_run(study, directory, pins, cache, edit_type):
    from clean_passage_challenge import acquire_work, offsets, work_inputs

    directory.mkdir()
    locators, keys, blind, predictions, issuance = [], [], [], [], []
    for number, (name, pin) in enumerate(pins):
        if number >= 2:
            locators.append(
                dict(work=name, commit=pin, objects={}, missing="HTTPError")
            )
            continue
        epub = cache / name / pin / "src/epub"
        epub.mkdir(parents=True)
        (epub / "content.opf").write_text(
            '<package xmlns="http://www.idpf.org/2007/opf" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<metadata><dc:language>{"en" if number == 0 else "fr"}</dc:language></metadata>'
            '<manifest><item href="body.xhtml" id="body" media-type="application/xhtml+xml"/>'
            '</manifest><spine><itemref idref="body"/></spine></package>',
            encoding="utf8",
        )
        clean = "This passage contains enough ordinary words to represent a short editorial opening in a synthetic book."
        (epub / "body.xhtml").write_text(
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
            f'<body epub:type="bodymatter"><p>{clean}</p></body></html>',
            encoding="utf8",
        )
        locator, inputs = acquire_work(name, pin, cache)
        locators.append(locator)
        for arm, (observed, target) in inputs.items():
            assert (observed, target) == work_inputs(name, clean)[arm]
            rowid = study.digest(f"v1/{name}/{arm}".encode())
            edits = []
            if arm == "split":
                edits = [[target, False]]
            if arm == "merge" and edit_type == "off_target":
                edits = [
                    [next(i for i in offsets(observed, "merge") if i != target), False]
                ]
            if arm == "clean" and edit_type == "off_target":
                edits = [[offsets(observed, "merge")[0], False]]
            blind.append(dict(id=rowid, text=observed))
            keys.append(dict(id=rowid, arm=arm, work=name, target=target))
            predictions.append(dict(id=rowid, edits=edits))
            issuance.append(
                dict(id=rowid, changed=bool(edits), edits=len(edits), eligible_gaps=5)
            )
    lines = "".join(json.dumps(row) + "\n" for row in blind).encode()
    (directory / "input.jsonl").write_bytes(lines)
    study.write_json(directory / "locators.json", locators)
    study.write_json(directory / "keys.json", keys)
    study.write_json(
        directory / "prediction.json",
        dict(input_sha256=study.digest(lines), rows=predictions),
    )
    totals = {"rows": len(issuance)}
    for source, target in (
        ("edits", "edits"),
        ("eligible_gaps", "eligible_gaps"),
        ("changed", "changed_rows"),
    ):
        totals[target] = sum(row[source] for row in issuance)
    report = dict(
        input_sha256=study.digest(lines),
        rfc_index_sha256=study.INDEX_SHA,
        training_corpus_sha256=study.TRAINING_SHA,
        version=1,
        rows=issuance,
        totals=totals,
    )
    study.write_json(directory / "issuance.json", report)


@pytest.fixture
def planted(study, tmp_path, monkeypatch):
    frame = manifest()
    original, complement = study.partition(frame)
    cache = tmp_path / "cache"
    prior = tmp_path / "original"
    next_run = tmp_path / "complement"
    write_run(study, prior, original, cache, "correct")
    write_run(study, next_run, complement, cache, "off_target")
    prior_digest = study.digest(study.lf_bytes(prior / "issuance.json"))
    monkeypatch.setattr(study, "SAMPLE_ISSUANCE_SHA", prior_digest)
    sample = study.summarize_sample(99, 24, study.score_pins(original, prior))
    sample["frame_sha256_lf"] = study.FRAME_SHA
    return frame, sample, prior, next_run, cache


def test_census_with_replayed_structural_and_unverified_missingness(study, planted):
    results = study.census(*planted)
    all_works = results["cohorts"]["all"]
    assert all_works["works"] == 99
    assert all_works["observed"] == 2
    assert all_works["missing_by_kind"] == {"structural": 2, "unverified": 95}
    assert all_works["groups"]["split"]["exact"] == 2
    assert all_works["groups"]["merge"]["off_target_edits"] == 1
    assert all_works["groups"]["merge"]["exact"] == 0
    interval = results["clean_alteration_fraction_range"]
    assert interval == {
        "numerator": [1, 98],
        "denominator": 99,
        "lower_exceeds_1_per_500": True,
        "supports_at_most_1_per_500": False,
    }
    assert (
        sum("outcome_sha256" in item for item in results["works_with_source_locator"])
        == 2
    )


def test_reject_changed_original_and_joined_sample(study, planted):
    frame, sample, prior, next_run, cache = planted
    with pytest.raises(ValueError, match="Previous sampled results did not replay"):
        study.census(frame, dict(sample, missing=0), prior, next_run, cache)
    with pytest.raises(ValueError, match="Source identities differ"):
        study.census(frame, sample, prior, prior, cache)


@pytest.mark.parametrize("change", ["arm", "duplicate", "missing"])
def test_reject_wrong_arm_duplicate_and_missing_predictions(study, planted, change):
    frame, sample, prior, next_run, cache = planted
    path = next_run / ("keys.json" if change == "arm" else "prediction.json")
    record = json.loads(path.read_bytes())
    if change == "arm":
        record[0]["arm"] = "unknown"
    elif change == "duplicate":
        record["rows"].append(record["rows"][0])
    else:
        record["rows"].pop()
    path.write_text(json.dumps(record), encoding="utf8")
    with pytest.raises(ValueError):
        study.census(frame, sample, prior, next_run, cache)


def test_reject_changed_cached_object(study, planted):
    cache = planted[-1]
    path = cache / "work-0" / f"{0:040x}" / "src/epub/body.xhtml"
    path.write_text("<changed/>", encoding="utf8")
    with pytest.raises(ValueError, match="Cached source digest differs"):
        study.census(*planted)


def test_write_never_accesses_unauthenticated_frame(study, tmp_path):
    path = tmp_path / "frame.json"
    path.write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="Frozen digest differs"):
        study.checked_json(path, study.FRAME_SHA)


def test_partition_rejects_duplicate_revision(study):
    frame = manifest()
    rows = frame["repository_revision_manifest"]["states"]
    rows[-1]["head_commit_observed_at_manifest_query"] = rows[0][
        "head_commit_observed_at_manifest_query"
    ]
    with pytest.raises(ValueError, match="Invalid catalogue identity or revision"):
        study.partition(frame)


def test_transport_retry_reuses_exact_revision(study, tmp_path, monkeypatch):
    import clean_passage_challenge as challenge

    urls = []

    def fetch(request, timeout):
        urls.append(request.full_url)
        if len(urls) == 1:
            raise URLError("planted transient error")
        return BytesIO(
            b'<package xmlns="http://www.idpf.org/2007/opf" '
            b'xmlns:dc="http://purl.org/dc/elements/1.1/">'
            b"<metadata><dc:language>fr</dc:language></metadata></package>"
        )

    monkeypatch.setattr(challenge, "urlopen", fetch)
    row, inputs = challenge.acquire_work("sample", "1" * 40, tmp_path, attempts=2)
    assert urls == [urls[0]] * 2
    assert row["transport_retries"] == {challenge.PACKAGE: 1}
    assert not inputs and study.verify_locator(row, tmp_path) == "structural"


def test_complete_observations_leave_no_missingness(study):
    counter = study.Counter
    groups = {
        "clean": counter(works=99, exact=99, works_altered=0),
        "split": counter(works=99, exact=1),
        "merge": counter(works=99, exact=2),
    }
    result = study.cohort(groups, 99, [{} for _ in range(99)])
    assert result["observed"] == 99 and result["missing"] == 0
    assert result["clean_preserved_fraction"] == [99, 99]
    assert result["both_planted_directions_repaired"]
