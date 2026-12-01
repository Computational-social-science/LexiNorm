import hashlib
import importlib
import json
from copy import deepcopy
from pathlib import Path

import pytest


@pytest.fixture
def oracle(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    return importlib.import_module("verify_software_context")


def encode(value):
    return json.dumps(value, sort_keys=True).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def experiment(oracle):
    corpus = b"\n".join(
        encode({"id": str(i), "text": txt})
        for i, txt in enumerate(
            [
                "USE notebook",
                "use\tnotebook",
                "use notebook now",
                "a note book",
                "a notebook",
                "use notebook_field",
            ]
        )
    )
    ref, historic, queries, outputs = [], [], [], []
    for i in range(72):
        key = f"{i:02}"
        closed = i < 2
        split = 2 <= i < 9
        text = "use notebook" if closed else "use note book"
        typo = "use notebook" if split else "different text"
        ref.append({"id": key, "clean": text, "typo": typo})
        baseline = {"typo_exact": split, "clean_changed": closed}
        historic.append(
            {
                "id": key,
                "kind": "split" if split else "ordinary",
                "candidate": baseline,
                "lightweight": {"clean_changed": False},
            }
        )
        outputs.append(
            {
                "id": key,
                "unique": baseline,
                "candidate": {
                    "typo_exact": False,
                    "clean_changed": False,
                },
                "term": {"typo_exact": False, "clean_changed": False},
                "text_outputs": {
                    "unique": {
                        "clean": "use note book" if closed else text,
                        "typo": text if split else typo,
                    },
                    "candidate": {"clean": text, "typo": typo},
                    "term": {"clean": text, "typo": typo},
                },
            }
        )
        if i < 20:
            # The last eleven witnesses exercise the same clean window as KEEP.
            if not closed and not split:
                ref[-1]["clean"] = "use notebook"
                for item in outputs[-1]["text_outputs"].values():
                    item["clean"] = "use notebook"
            side = "typo" if split else "clean"
            queries.append(
                {
                    "id": key,
                    "side": side,
                    "text": ref[-1][side],
                    "start": 4,
                    "end": 12,
                    "first": "note",
                    "second": "book",
                    "left": {"anchor": "use", "closed_df": 2, "open_df": 0},
                    "right": None,
                    "veto": True,
                    "term_df": 3,
                    "term_veto": True,
                }
            )

    refs = encode({"cases": ref})
    published = encode({"records": historic})
    digest = "f" * 64
    freeze = encode(
        {
            "plan_sha256": digest,
            "context_index_sha256": digest,
            "corpus_provenance_sha256": digest,
            "input_documents": 6,
            "unique_documents": 5,
        }
    )
    trace = {
        "freeze_sha256_lf": sha(freeze),
        "corpus_sha256": sha(corpus),
        "queries": queries,
        "outputs": outputs,
    }
    candidate_primary = {"preserved_closed": 2, "retained_split_exact": 0}
    candidate_full = {"typo_exact": 0, "clean_changed": 0}
    paired = {
        "typo_exact": {"candidate_only": 0, "unique_only": 7},
        "clean_changed": {"candidate_only": 0, "unique_only": 2},
    }
    result = {
        "freeze_sha256_lf": sha(freeze),
        "plan_sha256_lf": digest,
        "context_index_sha256": digest,
        "corpus_provenance_sha256": digest,
        "baseline_parity": {"checked": 72, "mismatch_ids": []},
        "corpus": {"corpus_sha256": sha(corpus)},
        "query_count": 20,
        "vetoes": 20,
        "trace_sha256": sha(encode(trace)),
        "reference_sha256": sha(refs),
        "published_sha256": sha(published),
        "status": "FAIL",
        "full": {
            "unique": {"typo_exact": 7, "clean_changed": 2},
            "candidate": candidate_full,
        },
        "paired": paired,
        "primary": {
            "closed_ids": ["00", "01"],
            "split_ids": [f"{i:02}" for i in range(2, 9)],
            "unique": {"preserved_closed": 0, "retained_split_exact": 7},
            "candidate": candidate_primary,
            "closed_attestation": [
                {
                    "id": f"{i:02}",
                    "proposals": [
                        {
                            "closed_attested": True,
                            "open_unattested": True,
                            "veto": True,
                            "left_closed_df": 2,
                            "left_open_df": 0,
                            "right_closed_df": 0,
                            "right_open_df": 0,
                        }
                    ],
                }
                for i in range(2)
            ],
        },
        "term": {
            "status": "FAIL",
            "primary": candidate_primary.copy(),
            "full": candidate_full.copy(),
            "paired": deepcopy(paired),
            "vetoes": 20,
        },
    }

    def check(edit=None):
        actual, summary = deepcopy(trace), deepcopy(result)
        if edit:
            edit(actual, summary)
            summary["trace_sha256"] = sha(encode(actual))
        return oracle.audit(
            corpus, refs, published, trace, encode(actual), summary, freeze
        )

    return check


def test_complete_three_arm_recount_detects_lost_repair(experiment):
    check = experiment()
    audit = check["verification"]
    assert audit["matched_ordered_proposals"] == 20
    assert audit["anchored_veto_subset_verified"]
    assert audit["term"]["scored_cases"] == 72
    assert audit["term"]["closed_cases"][0]["closed_token_documents"] == 3
    assert len(audit["paired_case_ids"]["term"]["typo_exact"]["unique_only"]) == 7
    assert check["exact_split_inputs"]["vetoed_proposals"] == {"anchored": 7, "term": 7}


@pytest.mark.parametrize(
    ("edit", "error"),
    [
        (lambda t, r: t["queries"][0].update(term_df=4), "document count differs"),
        (lambda t, r: t["queries"][0].update(term_veto=False), "Term veto differs"),
        (lambda t, r: t["queries"].reverse(), "identities disagree"),
        (lambda t, r: t["outputs"][3].pop("term"), "term"),
        (
            lambda t, r: t["outputs"][4]["text_outputs"]["term"].update(
                typo="use note book"
            ),
            "exactness",
        ),
        (
            lambda t, r: t["outputs"][50]["text_outputs"]["unique"].update(
                typo="another miss"
            ),
            "Baseline output differs",
        ),
        (
            lambda t, r: t["outputs"][50]["text_outputs"]["term"].update(
                typo="another miss"
            ),
            "without a corresponding veto",
        ),
        (
            lambda t, r: r["term"]["primary"].update(retained_split_exact=7),
            "Aggregate report",
        ),
        (
            lambda t, r: r["term"].update(status="PASS"),
            "Incorrect developmental verdict",
        ),
    ],
)
def test_verifier_rejects_tampered_evidence(experiment, edit, error):
    with pytest.raises((ValueError, KeyError), match=error):
        experiment(edit)
