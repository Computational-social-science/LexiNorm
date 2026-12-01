import csv
import io
import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
import extend_review_intake as kit  # noqa: E402


def prep():
    old = []
    questions = []
    for ix, (stratum, before, after) in enumerate(
        [("keep", "a widget", "a widget"), ("split", "aword", "a word")]
    ):
        rid = f"original-{ix}"
        r = {
            "id": rid,
            "block": "pair",
            "screening_stratum": stratum,
            "provenance_start": f"loc-{ix}",
            "input_sha256": kit.hash_text(before),
            "target_sha256": kit.hash_text(after),
            "source_group": "lab/old",
            "family_sha256": kit.hash_text(str(ix)),
        }
        old.append(r)
        questions.append(
            dict(zip(kit.SHEET_FIELDS, (rid, before, f"loc-{ix}", "", "", "")))
        )
    prior = dict(
        zip(
            kit.KIT,
            (
                kit.json_bytes(
                    {
                        "approved_cases": 0,
                        "manifests_not_sealed": True,
                        "blocks": 1,
                        "cases": old,
                    }
                ),
                kit.csv_bytes(questions),
                kit.csv_bytes(questions[::-1]),
            ),
        )
    )
    prior["REVIEW.md"] = b"Review independently."
    parent = "a" * 40
    child = "b" * 40
    root = "https://github.com/lab/manual/blob/"
    candidate = {
        "source_group": "lab/manual",
        "original_window": "our public manu al text",
        "target_window": "our public manual text",
        "family_sha256": kit.hash_text("manu al|manual"),
        "provenance_start": root + parent + "/manual.md#L3",
        "upstream_witness": root + child + "/manual.md#L4",
        "recorded_terms": {
            "url": root + parent + "/LICENSE",
            "sha256": "d" * 64,
            "spdx": "MIT",
        },
        "parent_file_sha256": "e" * 64,
        "child_file_sha256": "f" * 64,
    }
    excluded = kit.json_bytes(
        {"source_groups": ["lab/exposed"], "families": [], "windows": []}
    )
    payload = {
        "prior_witness_sha256": kit.digest(prior[kit.KIT[0]]),
        "exclusions_sha256": kit.digest(excluded),
        "candidates": [candidate],
    }
    return prior, payload, excluded


def test_distinct_blind_packets_preserve_original_records():
    prior, ext, excluded = prep()
    new = kit.prepare(prior, kit.json_bytes(ext), excluded)
    old_case_rows = json.loads(prior[kit.KIT[0]])["cases"]
    witness = json.loads(new[kit.KIT[0]])
    assert witness["cases"][:2] == old_case_rows
    assert witness["extension_inputs"]["manifest"] == kit.digest(kit.json_bytes(ext))
    assert witness["cases"][-1]["source_record_sha256"] == kit.digest(
        kit.json_bytes(ext["candidates"][0])
    )
    assert new == kit.prepare(prior, kit.json_bytes(ext), excluded)
    assert new[kit.KIT[1]] != new[kit.KIT[2]]
    for sheet_name in kit.KIT[1:]:
        rows = list(csv.DictReader(io.StringIO(new[sheet_name].decode())))
        assert all(all(not r[k] for k in kit.SHEET_FIELDS[3:]) for r in rows)
        assert b"our public manual text" not in new[sheet_name]
        assert ext["candidates"][0]["upstream_witness"].encode() not in new[sheet_name]
    summary = json.loads(new["intake-summary.json"])
    assert summary["strata"]["merge"]["pending"] == 1
    assert summary["human_independence_verified"] is False


@pytest.mark.parametrize("before", ["Manu al", "your manu alX", "our end-manu al"])
def test_merge_family_requires_two_whole_lowercase_tokens(before):
    after = before.replace("nu al", "nual")
    with pytest.raises(ValueError, match="lowercase ASCII focal tokens"):
        kit.merge_family(before, after)


@pytest.mark.parametrize(
    "variant",
    [
        "prior",
        "ledger",
        "exposed",
        "family",
        "changed",
        "wrong-file",
        "wrong-notice",
        "duplicate",
        "reviewed",
    ],
)
def test_rejects_mixed_witness_and_blinding_failures(variant):
    prior, ext, excluded = prep()
    entry = ext["candidates"][0]
    if variant == "prior":
        ext["prior_witness_sha256"] = "0" * 64
    elif variant == "ledger":
        ext["exclusions_sha256"] = "1" * 64
    elif variant == "exposed":
        ledger = json.loads(excluded)
        ledger["windows"].append(kit.hash_text(entry["target_window"]))
        excluded = kit.json_bytes(ledger)
        ext["exclusions_sha256"] = kit.digest(excluded)
    elif variant == "family":
        entry["family_sha256"] = "2" * 64
    elif variant == "changed":
        entry["target_window"] += "s"
    elif variant == "wrong-file":
        entry["upstream_witness"] = entry["upstream_witness"].replace(
            "manual.md", "other.md"
        )
    elif variant == "wrong-notice":
        entry["recorded_terms"]["url"] = entry["recorded_terms"]["url"].replace(
            "a" * 40, "0" * 40
        )
    elif variant == "duplicate":
        ext["candidates"].append(deepcopy(entry))
    else:
        rows = list(csv.DictReader(io.StringIO(prior[kit.KIT[1]].decode())))
        rows[0]["review_decision"] = "KEEP"
        prior[kit.KIT[1]] = kit.csv_bytes(rows)
    with pytest.raises(ValueError):
        kit.prepare(prior, kit.json_bytes(ext), excluded)
