import json

import pytest

from validation import ajmc_mapping_check as check


def table(*rows):
    return (
        "\n".join(
            [
                check.HEADER,
                *(
                    f"{observed}\t{manual}\t0.1\tpers\t{qid}\t3"
                    for observed, manual, qid in rows
                ),
            ]
        )
        + "\n"
    ).encode()


def candidate(observed, manual, ids, wrong="no_match"):
    return {
        "observed": observed,
        "correct": {"status": "unique", "reading": manual},
        "wrong": {"status": wrong},
        "nel_lit_ids": ids,
    }


@pytest.mark.parametrize(
    ("target", "ids", "expected"),
    [
        ("Other", ["Q2"], "observed_without_manual_target"),
        ("Correct", [], "exact_pair_without_bound_qid"),
        ("Correct", ["Q2"], "exact_pair_qid_agrees"),
        ("Correct", ["Q3"], "exact_pair_qid_disagrees"),
        ("Conflicting", ["Q3"], "exact_pair_qid_unresolved"),
        ("Conflicting", ["Q4"], "exact_pair_qid_unresolved"),
        ("PossibleNil", ["Q3"], "exact_pair_qid_unresolved"),
        ("PossibleNil", ["Q5"], "exact_pair_qid_unresolved"),
        ("Nil", ["Q2"], "exact_pair_without_bound_qid"),
        ("Correct", ["Q2", "Q3"], "exact_pair_qid_unresolved"),
    ],
)
def test_mapping_disagreement_requires_unambiguous_explicit_ids(target, ids, expected):
    lookup = check.mapping_index(
        table(
            ("Name", "Correct", "Q2"),
            ("Name", "Correct", "Q2"),
            ("Name", "Conflicting", "Q4"),
            ("Name", "Conflicting", "Q5"),
            ("Name", "PossibleNil", "Q5"),
            ("Name", "PossibleNil", "_"),
            ("Name", "Nil", ""),
        )
    )
    assert check.classification(candidate("Name", target, ids), lookup) == expected
    assert len(lookup["Name"]["Correct"]) == 2


def test_canonical_wikidata_urls_bind_their_exact_identifier():
    lookup = check.mapping_index(
        table(
            ("Name", "Correct", "http://www.wikidata.org/entity/Q2"),
            ("Name", "Correct", "https://www.wikidata.org/wiki/Q2"),
            ("Name", "Correct", "http://www.wikidata.org/wiki/Q2"),
        )
    )
    assert lookup["Name"]["Correct"] == ["Q2", "Q2", "Q2"]
    assert check.classification(candidate("Name", "Correct", ["Q2"]), lookup) == (
        "exact_pair_qid_agrees"
    )


@pytest.mark.parametrize(
    "uri",
    [
        "http://www.wikidata.org.example.com/entity/Q2",
        "https://www.wikidata.org/entity/Q2#Q3",
        "http://www.wikidata.org/wiki/Q2/other",
        "ftp://www.wikidata.org/wiki/Q2",
    ],
)
def test_noncanonical_references_fail_closed(uri):
    with pytest.raises(ValueError, match="Unexpected mapping identity field"):
        check.mapping_index(table(("Name", "Correct", uri)))


def test_matching_preserves_case_whitespace_and_diacritics():
    lookup = check.mapping_index(table(("Fóo ", "Foó  Bar", "")))
    assert check.classification(candidate("foo", "Foó Bar", []), lookup) == (
        "no_observed_key"
    )
    assert check.classification(candidate("Fóo ", "Foó Bar", []), lookup) == (
        "observed_without_manual_target"
    )
    assert check.classification(candidate("Fóo ", "Foó  Bar", []), lookup) == (
        "exact_pair_without_bound_qid"
    )


def test_bound_mapping_audit_and_tamper_controls(monkeypatch):
    raw = table(("Name", "Correct", "Q2"))
    monkeypatch.setattr(check, "MAPPING_BYTES", len(raw))
    monkeypatch.setattr(check, "MAPPING_BLOB", check.git_blob(raw))
    rows = [
        candidate("Name", "Correct", ["Q2"]),
        candidate("Clean", "Clean", ["Q5"]),
        candidate("Ignored", "Other", [], wrong="unique"),
    ]

    def serialize(value):
        return json.dumps(value, sort_keys=True).encode()

    bindings = {"test": 1}
    ledger = {"version": 1, "bindings": bindings, "mentions": rows}
    report = serialize(
        {
            "version": 1,
            "bindings": bindings,
            "gate": {"status": "PASS"},
            "total": {"mentions": 3, "provisional_equal": 1, "provisional_changed": 1},
            "mention_digests": [check.evidence_digest(row) for row in rows],
        }
    )
    _, digest = check.decode_bound_json(report)
    verification = serialize(
        {
            "version": 1,
            "bindings": bindings,
            "checked_mentions": 3,
            "report_sha256_lf": digest,
            "status": "PASS",
            "verified": True,
        }
    )
    summary = check.check(raw, serialize(ledger), report, verification)
    assert summary["qualified_equal"] == summary["qualified_changed"] == 1
    assert summary["counts"]["changed"]["exact_pair_qid_agrees"] == 1
    assert summary["counts"]["equal"]["no_observed_key"] == 1
    rows[0]["nel_lit_ids"] = ["Q4"]
    with pytest.raises(ValueError, match="binding differs"):
        check.check(raw, serialize(ledger), report, verification)
    with pytest.raises(ValueError, match="blob differs"):
        check.check(
            raw.replace(b"Correct", b"Changed"), serialize(ledger), report, verification
        )
