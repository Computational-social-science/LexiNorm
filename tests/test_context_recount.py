"""Positive and adverse controls for the independent corpus recount."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

MODULE = Path(__file__).resolve().parents[1] / "validation/verify_context_counts.py"
spec = importlib.util.spec_from_file_location("verify_context_counts", MODULE)
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)


@pytest.mark.parametrize("alter", [None, "closed_df", "veto", "published"])
def test_recount_checks_the_reported_decision_and_each_count(alter):
    documents = [
        "use notebook for notes",
        "USE\tnotebook FOR notes",
        "try notebook for notes",
        "use note book daily",
        "use,notebook",
        "reuse notebook_field for notes",
    ]
    corpus = b"".join(
        json.dumps({"id": str(i), "text": text}).encode() + b"\n"
        for i, text in enumerate(documents)
    )
    query = {
        "id": "positive-control",
        "side": "clean",
        "text": "use notebook for",
        "start": 4,
        "end": 12,
        "first": "note",
        "second": "book",
        "veto": False,
        "left": {"anchor": "use", "closed_df": 1, "open_df": 1},
        "right": {"anchor": "for", "closed_df": 2, "open_df": 0},
    }
    if alter == "closed_df":
        query["left"]["closed_df"] = 2
    if alter == "veto":
        query["veto"] = True
    trace = json.dumps(
        {"corpus_sha256": hashlib.sha256(corpus).hexdigest(), "queries": [query]}
    ).encode()
    result = {
        "trace_sha256": hashlib.sha256(trace).hexdigest(),
        "query_count": 1,
        "corpus": {"corpus_sha256": hashlib.sha256(corpus).hexdigest()},
        "primary": {
            "closed_ids": ["positive-control"],
            "closed_attestation": [
                {
                    "id": "positive-control",
                    "proposals": [
                        {
                            "closed_attested": True,
                            "open_unattested": False,
                            "veto": False,
                            "left_closed_df": 1,
                            "left_open_df": 1,
                            "right_closed_df": 2,
                            "right_open_df": 0,
                        }
                    ],
                }
            ],
        },
    }
    if alter == "published":
        result["primary"]["closed_attestation"][0]["proposals"][0]["veto"] = True
    if alter:
        with pytest.raises(ValueError, match="differs"):
            oracle.verify(corpus, trace, result)
    else:
        assert oracle.verify(corpus, trace, result) == {
            "input_documents": 6,
            "unique_documents": 5,
            "queries": 1,
            "distinct_ngrams": 4,
            "count_cells": 4,
            "vetoed": 0,
            "posthoc_closed_token_coverage": [
                {"id": "positive-control", "closed_token_documents": 3}
            ],
        }
