import itertools
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
import lexinorm_silver as silver  # noqa: E402


def raw(value):
    return json.dumps(value).encode()


def case(key="one", stratum="KEEP", tested="PASS"):
    choices = {
        "A": f"Read the fastpath description in {key}",
        "B": f"Read the fast path description in {key}",
    }
    gates = dict.fromkeys(silver.SOURCE_GATES, "PASS")
    gates["tested_push"] = tested
    return {
        "case_id": key,
        "stratum": stratum,
        "options": choices,
        "original": "B" if stratum == "MERGE" else "A",
        "historical": "B" if stratum == "SPLIT" else "A",
        "source_gates": gates,
        "source_receipt_sha256": {
            g: "a" * 64 if state else None for g, state in gates.items()
        },
    }


def sources(*cases):
    return raw({"version": "lexinorm-silver-source-v1", "cases": cases})


def panel():
    models = [
        dict.fromkeys(
            ("tokenizer_sha256", "runtime_sha256", "settings_sha256"), "a" * 64
        )
        | {"role": role, "family": role, "weights_sha256": str(i) * 64}
        for i, role in enumerate(silver.ROLES)
    ]
    return raw({"version": "lexinorm-silver-panel-v1", "models": models})


def votes(source, judges, reference, choices):
    return {
        "version": "lexinorm-silver-votes-v1",
        "source_sha256": silver.sha(source),
        "panel_sha256": silver.sha(judges),
        "votes": [
            {
                "case_id": reference["case_id"],
                "role": role,
                "choice": option,
                "presentation_sha256": silver.fingerprint(
                    silver.presentation(reference)
                ),
                "response_sha256": "b" * 64,
            }
            for role, option in zip(silver.ROLES, choices)
            if option is not None
        ],
    }


def test_missing_panel_differs_from_observed_zero():
    reference = case()
    source, judges = sources(reference), panel()
    summary, _ = silver.evaluate(source)
    assert summary["strata"]["KEEP"]["complete_panels"] is None
    assert summary["strata"]["KEEP"]["consensus_eligible"] is None
    summary, _ = silver.evaluate(
        source, judges, raw(votes(source, judges, reference, []))
    )
    assert summary["strata"]["KEEP"]["complete_panels"] == 0
    assert summary["strata"]["KEEP"]["consensus_eligible"] == 0


def test_all_ballots_against_the_literal_reference_rule():
    for stratum in silver.STRATA:
        reference = case(stratum=stratum)
        source, judges = sources(reference), panel()
        for choices in itertools.product(("A", "B", "ABSTAIN", None), repeat=3):
            summary, eligible = silver.evaluate(
                source, judges, raw(votes(source, judges, reference, choices))
            )
            expected = choices == (reference["historical"],) * 3
            assert bool(eligible) == expected
            assert summary["strata"][stratum]["history_aligned"] == int(expected)
            assert summary["status"] == "INDETERMINATE"


def test_ci_alone_does_not_qualify_and_vote_cannot_skip_source_gate():
    reference = case()
    reference["source_gates"]["history"] = "FAIL"
    source, judges = sources(reference), panel()
    assert silver.evaluate(source)[0]["strata"]["KEEP"]["eligible_source"] == 0
    with pytest.raises(ValueError, match="source-ineligible"):
        silver.evaluate(
            source, judges, raw(votes(source, judges, reference, ("A", "A", "A")))
        )


@pytest.mark.parametrize(
    "field", ["source_sha256", "panel_sha256", "presentation_sha256", "duplicate"]
)
def test_votes_cannot_be_reassigned(field):
    reference = case()
    source, judges = sources(reference), panel()
    ballot = votes(source, judges, reference, ("A", "A", "A"))
    if field == "duplicate":
        ballot["votes"].append(ballot["votes"][0])
    elif field == "presentation_sha256":
        ballot["votes"][0][field] = "0" * 64
    else:
        ballot[field] = "0" * 64
    with pytest.raises(ValueError):
        silver.evaluate(source, judges, raw(ballot))


def test_quota_requires_24_from_each_stratum():
    references = [case(f"{s}-{i}", s) for s in silver.STRATA for i in range(25)]
    source, judges = sources(*references), panel()
    ballot = votes(source, judges, references[0], [])
    for c in references:
        ballot["votes"].extend(
            votes(source, judges, c, (c["historical"],) * 3)["votes"]
        )
    summary, eligible = silver.evaluate(source, judges, raw(ballot))
    assert summary["status"] == "SILVER_QUOTA_MET"
    assert len(eligible) == 72
    assert all(
        r["history_aligned"] == 25 and r["consensus_eligible"] == 24
        for r in summary["strata"].values()
    )


def test_same_option_pair_cannot_count_twice():
    first = case()
    repeat = {**case("two"), "options": dict(reversed(list(first["options"].items())))}
    with pytest.raises(ValueError, match="Repeated option pair"):
        silver.evaluate(sources(first, repeat))
