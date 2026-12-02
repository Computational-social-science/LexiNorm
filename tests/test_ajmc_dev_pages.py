from __future__ import annotations

import hashlib
import json

from validation import ajmc_dev_pages as study
from validation import ajmc_train_pages as inventory


def test_excludes_every_training_page_and_counts_only_manual_paths(monkeypatch):
    training = b"# hipe2022:document_id = work0001_0001\n# hipe2022:original_source = data/preparation/corpus/en/retokenized/work0001_0001.xmi\n"
    development = b"\n".join(
        [
            b"# hipe2022:document_id = work0001_0001",
            b"# hipe2022:original_source = data/preparation/corpus/en/retokenized/work0001_0001.xmi",
            b"# hipe2022:document_id = work0002_0002",
            b"# hipe2022:original_source = data/preparation/corpus/en/retokenized/work0002_0002.xmi",
            b"TOKEN\tother fields are never parsed",
        ]
    )
    tree = {
        "sha": inventory.GT_COMMIT,
        "truncated": False,
        "tree": [
            {
                "path": "data/work0001/GT-pairs/work0001_0001_0.gt.txt",
                "sha": "a",
                "type": "blob",
            },
            {
                "path": "data/work0001/GT-pairs/work0001_0001_0.png",
                "sha": "b",
                "type": "blob",
            },
            {
                "path": "data/work0002/GT-pairs/work0002_0002_4.gt.txt",
                "sha": "c",
                "type": "blob",
            },
            {
                "path": "data/work0002/GT-pairs/work0002_0002_4.png",
                "sha": "d",
                "type": "blob",
            },
            {"path": "README.md", "sha": "e", "type": "blob"},
        ],
    }
    rows = sorted(
        (entry["path"], entry["sha"])
        for entry in tree["tree"]
        if "/GT-pairs/" in entry["path"]
    )
    monkeypatch.setattr(inventory, "NE_BLOB", inventory.git_blob(training))
    monkeypatch.setattr(study, "DEV_BLOB", inventory.git_blob(development))
    monkeypatch.setattr(study, "DEV_BYTES", len(development))
    monkeypatch.setattr(
        inventory,
        "GT_LINE_LIST",
        hashlib.sha256(
            json.dumps(rows, ensure_ascii=True, separators=(",", ":")).encode()
        ).hexdigest(),
    )
    tree_raw = json.dumps(tree).encode()
    result = study.run(development, tree_raw, training)
    assert result["training_unique_pages_excluded"] == 1
    assert result["eligible_disjoint_pages"] == 1
    assert result["eligible_manual_line_pairs"] == 1
    assert result["pages"] == [
        {"work": "work0002", "page": "0002", "manual_line_pairs": 1}
    ]


def test_rejects_wrong_training_exclusion_frame():
    try:
        study.run(b"", b"{}", b"wrong training data")
    except ValueError as exc:
        assert "exclusion frame" in str(exc)
    else:
        raise AssertionError("unexpected training frame accepted")
