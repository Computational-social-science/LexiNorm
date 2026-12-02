import importlib.util
import json
from hashlib import sha256
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_lexinorm_site", ROOT / "scripts/build_site.py"
)
site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(site)


def encode(data):
    return json.dumps(data, sort_keys=True).encode()


def directions(inserts=0, deletes=0):
    return {"insert_space": inserts, "delete_space": deletes}


def score(distance, issuance, gains=0, losses=0):
    return {
        "distance": distance,
        "issued": issuance,
        "readable": issuance,
        "anchor_gains": gains,
        "anchor_losses": losses,
        "anchor_unscorable": sum(issuance.values()) - gains - losses,
    }


@pytest.fixture
def evidence():
    copies = [score(100, directions()) for _ in range(48)]
    arms = {
        "copy": copies,
        "rfc": [score(109, directions(2, 22))] + copies[1:],
        "guard": [score(99, directions(0, 1), gains=1)] + copies[1:],
        "native": [score(100, directions(0, 1))] + copies[1:],
        "hash": [score(101, directions(0, 1), losses=1)] + copies[1:],
    }
    witness = "1" * 64
    predecessor = {"private_witness_sha256": witness, "listing_sha256": "2" * 64}
    prior = {
        "bindings": predecessor,
        "members": [],
        "rfc_isolated": {"scorable": {"improves": 6}},
    }
    guard = {"members": []}
    for i in range(48):
        scores = {name: rows[i] for name, rows in arms.items()}
        isolated = {"improves": int(i == 0), "unchanged": 0, "worsens": 0, "masked": 0}
        copy, rfc = scores["copy"], scores["rfc"]
        prior["members"].append(
            {
                "path": str(i),
                "reference_chars": 500,
                "arms": {
                    "copy": {"distance": copy["distance"]},
                    "rfc": {
                        "distance": rfc["distance"],
                        "edits": {
                            side: {"kept": count, "excluded": 0}
                            for side, count in rfc["issued"].items()
                        },
                    },
                },
            },
        )
        guard["members"].append(
            {
                "path": str(i),
                "readable_reference_chars": 500,
                "arms": scores,
                "guard_isolated": isolated,
            },
        )
    readable = encode(prior)
    readable_sha = sha256(readable).hexdigest()
    guard.update(
        version=1,
        readable_reference_chars=24000,
        bindings={**predecessor, "readable_report_sha256_lf": readable_sha},
        arms={
            name: site.guard_arm_summary(rows, copies, arms["rfc"])[0]
            for name, rows in arms.items()
        },
        guard_isolated=guard["members"][0]["guard_isolated"],
        criteria={
            "selective": True,
            "all_issued_readable": True,
            "direction_matched": True,
            "beats_copy": True,
            "beats_native": True,
            "beats_hash": True,
            "retains_three_helpful": False,
        },
        status="FAIL",
    )
    guard_raw = encode(guard)
    guard_sha = sha256(guard_raw).hexdigest()
    guard_audit = {
        "version": 1,
        "guard_report_sha256_lf": guard_sha,
        "private_witness_sha256": witness,
        "checked_rfc_edits": 24,
        "checked_members": 48,
        "status": "FAIL",
    }
    frontier = {
        "version": 1,
        "bindings": {
            "guard_sha256_lf": guard_sha,
            "readable_sha256_lf": readable_sha,
            "witness_sha256": witness,
            "listing_sha256": predecessor["listing_sha256"],
        },
        "members": 48,
        "local_subsets_measured": 64,
        "budget": directions(0, 1),
        "pool": directions(2, 22),
        "subset_count": 22,
        "all_budgets_subset_count": 2**24,
        "copy_distance": 4800,
        "full_rfc_distance": 4809,
        "guard_distance": 4799,
        "best_distance": 4799,
        "worst_distance": 4801,
        "better_than_guard": 0,
        "equal_to_guard": 2,
        "worse_than_guard": 20,
        "beat_copy": 2,
        "distance_counts": [
            {"distance": 4799, "subsets": 2},
            {"distance": 4800, "subsets": 9},
            {"distance": 4801, "subsets": 11},
        ],
    }
    frontier_raw = encode(frontier)
    frontier_audit = {
        "version": 1,
        "guard_sha256_lf": guard_sha,
        "verified": True,
        "frontier_sha256_lf": sha256(frontier_raw).hexdigest(),
        "checked_local_subsets": 64,
        "checked_members": 48,
    }
    return {
        site.READABLE_DISTANCE_RESULT: readable,
        site.CONTEXT_GUARD_RESULT: guard_raw,
        site.CONTEXT_GUARD_VERIFICATION: encode(guard_audit),
        site.CONTEXT_FRONTIER_RESULT: frontier_raw,
        site.CONTEXT_FRONTIER_VERIFICATION: encode(frontier_audit),
        site.CONTEXT_GUARD_PROTOCOL: b"protocol",
    }


def test_panel_shows_matched_issuance_and_the_attainable_distribution(evidence):
    body = site.context_guard_panel(evidence)
    assert "<strong>FAIL</strong>" in body
    assert "2 of 22 subsets beat copying" in body
    assert "Attainable distances ranged from 4,799 to 4,801" in body
    assert "Neighbouring-word guard</th><td>0</td><td>1</td><td>1</td>" in body
    assert "<details>" in body


def test_panel_rejects_an_inconsistent_distribution_even_when_attestation_matches(
    evidence,
):
    frontier = json.loads(evidence[site.CONTEXT_FRONTIER_RESULT])
    audit = json.loads(evidence[site.CONTEXT_FRONTIER_VERIFICATION])
    frontier["beat_copy"] = 3
    raw = encode(frontier)
    audit["frontier_sha256_lf"] = sha256(raw).hexdigest()
    evidence[site.CONTEXT_FRONTIER_RESULT] = raw
    evidence[site.CONTEXT_FRONTIER_VERIFICATION] = encode(audit)
    with pytest.raises(ValueError, match="distribution differs"):
        site.context_guard_panel(evidence)


def test_panel_rejects_stale_guard_attestation(evidence):
    raw = evidence[site.CONTEXT_GUARD_RESULT]
    evidence[site.CONTEXT_GUARD_RESULT] = raw + b"\n"
    with pytest.raises(ValueError, match="attestation differs"):
        site.context_guard_panel(evidence)


def test_guard_fallback_retains_only_the_protocol_link(evidence):
    del evidence[site.CONTEXT_FRONTIER_VERIFICATION]
    body = site.natural_spacing_panel(evidence, link_root="https://example.org/frozen/")
    assert "Context guard comparison awaits verified outcome data" in body
    assert all(path not in evidence for path in site.CONTEXT_GUARD_FILES)
    assert (
        f"https://example.org/frozen/{site.CONTEXT_GUARD_PROTOCOL.as_posix()}" in body
    )
