import hashlib
import json
import re
from base64 import b64decode
from pathlib import Path

from scripts import build_site as site


def encoded(record):
    return (json.dumps(record, sort_keys=True) + "\n").encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def evidence():
    counts = {
        "mentions": 2,
        "correct": {"unique": 2, "insufficient": 0, "no_match": 0, "ambiguous": 0},
        "wrong": {"unique": 0, "insufficient": 0, "no_match": 2, "ambiguous": 0},
        "unique_correct_equal": 1,
        "unique_correct_changed": 1,
        "dual_unique": 0,
        "provisional_equal": 1,
        "provisional_changed": 1,
        "single_literal_qid": 1,
        "provisional_single_literal_qid": 1,
    }
    page = "work_0001"
    bindings = {"lines_per_page": {page: 20}}
    report = encoded(
        {
            "version": 1,
            "bindings": bindings,
            "total": counts,
            "pages": {page: counts},
            "types": {"pers": counts},
            "mention_digests": ["a" * 64, "b" * 64],
            "gate": {
                "correct_exceeds_wrong": True,
                "provisional_changed": True,
                "status": "PASS",
            },
        }
    )
    audit = encoded(
        {
            "version": 1,
            "bindings": bindings,
            "checked_mentions": 2,
            "checked_pages": 1,
            "verified": True,
            "status": "PASS",
            "report_sha256_lf": sha(report),
        }
    )
    replies = {
        "different_changed_inexact": 0,
        "different_repaired": 0,
        "different_unchanged": 1,
        "exact_damaged": 1,
        "exact_preserved": 0,
    }
    return {
        site.AJMC_SPAN_RESULT: report,
        site.AJMC_SPAN_VERIFICATION: audit,
        site.AJMC_SPAN_PROTOCOL: b"Protocol",
        site.AJMC_ENTITY_CHECKER: encoded(
            {
                "version": 1,
                "locator_sha256_lf": sha(report),
                "locator_audit_sha256_lf": sha(audit),
                "initially_exact": 1,
                "initially_different": 1,
                "counts": replies,
                "by_page": {page: replies},
                "status": "FAIL",
            }
        ),
    }


def test_displays_separate_location_and_surface_benefit_outcomes():
    records = evidence()
    body = site.ajmc_entity_panel(records, link_root="https://example.org/frozen/")
    assert "Source feasibility <strong>PASS</strong>" in body
    assert "surface benefit <strong>FAIL</strong>" in body
    assert "repaired 0 of 1 differing readings and damaged 1 of 1" in body
    assert "<details><summary>Inspect coverage by entity type" in body
    assert '<th scope="row">Person names</th>' in body
    assert (
        "https://example.org/frozen/validation/lexinorm-ajmc-span-location.json" in body
    )
    assert "lexinorm-ajmc-mapping.json" not in body
    assert 'id="entity-span-evidence"' in site.problem_setup_panel(records)


def test_rejects_stale_and_missing_attestation():
    records = evidence()
    records[site.AJMC_SPAN_RESULT] += b" "
    assert site.ajmc_entity_panel(records) == ""
    del records[site.AJMC_SPAN_VERIFICATION]
    assert site.ajmc_entity_panel(records) == ""


def test_rejects_inconsistent_rebound_totals():
    records = evidence()
    report = json.loads(records[site.AJMC_SPAN_RESULT])
    report["pages"]["work_0001"]["correct"]["no_match"] = 1
    records[site.AJMC_SPAN_RESULT] = encoded(report)
    audit = json.loads(records[site.AJMC_SPAN_VERIFICATION])
    audit["report_sha256_lf"] = sha(records[site.AJMC_SPAN_RESULT])
    records[site.AJMC_SPAN_VERIFICATION] = encoded(audit)
    assert site.ajmc_entity_panel(records) == ""


def test_discards_checker_with_inconsistent_counts():
    records = evidence()
    checker = json.loads(records[site.AJMC_ENTITY_CHECKER])
    checker["counts"]["exact_damaged"] = 0
    records[site.AJMC_ENTITY_CHECKER] = encoded(checker)
    body = site.ajmc_entity_panel(records)
    assert "Source feasibility" in body
    assert "surface benefit" not in body
    assert "lexinorm-ajmc-entity-checker.json" not in body


def line_images():
    root = Path(__file__).resolve().parents[1]
    return {path: (root / path).read_bytes() for path in site.AJMC_ILLUSTRATIONS}


def test_line_images_are_embedded_with_verified_bytes_and_attribution():
    images = line_images()
    body = site.ajmc_entity_panel(evidence() | images, link_root="https://example.org/")
    embedded = re.findall(r'src="data:image/png;base64,([^"]+)"', body)
    assert [b64decode(raw) for raw in embedded] == list(images.values())
    assert 'tabindex="0" aria-label="Full-resolution line containing Iliad"' in body
    assert "<code>//iad</code>" in body and "<code>//had</code>" in body
    assert "oldid=2505064055" in body and "oldid=2576377686" in body
    assert "CC BY 4.0" in body


def test_bad_and_missing_line_assets_are_skipped_independently():
    images = line_images()
    first, second = images
    images[first] = images[first] + b"changed"
    one = site.ajmc_entity_panel(evidence() | images)
    assert "Full-resolution line containing Iliad" not in one
    assert "Full-resolution line containing Sophocles" in one
    del images[second]
    no_scans = site.ajmc_entity_panel(evidence() | images)
    assert "data:image/png" not in no_scans
    assert "Source feasibility" in no_scans


def test_followup_requires_both_bound_diagnostics_and_print_checks():
    root = Path(__file__).resolve().parents[1]
    records = {
        path: (root / path).read_bytes()
        for path in (
            site.AJMC_SPAN_RESULT,
            site.AJMC_SPAN_VERIFICATION,
            site.AJMC_PERSON_ATTRITION,
            site.AJMC_PHYSICAL_INTERVALS,
        )
    }
    records[site.AJMC_SPAN_REPORT] = (
        b"### Printed checks of all four leads\nPinder Pindar Fer. Ter. Pind.\n"
    )
    body = site.ajmc_entity_panel(records)
    assert "0 differing readings among 43" in body
    assert "repaired 0 of 4 differing intervals and damaged 10 of 61" in body
    assert "lexinorm-ajmc-person-attrition.json" in body
    stale = json.loads(records[site.AJMC_PHYSICAL_INTERVALS])
    stale["bindings"]["locator_verification_sha256_lf"] = "stale"
    records[site.AJMC_PHYSICAL_INTERVALS] = encoded(stale)
    assert "post hoc print check" not in site.ajmc_entity_panel(records)
    del records[site.AJMC_PHYSICAL_INTERVALS]
    assert "post hoc print check" not in site.ajmc_entity_panel(records)
