from collections import Counter

import pytest

from validation.ajmc_train_pages import (
    DOCUMENT,
    GT_COMMIT,
    SOURCE,
    checked_line_list,
    ground_truth,
    run,
    summary,
    training_pages,
)


def document(key):
    return b"\n".join([SOURCE + key + b".xmi", DOCUMENT + key, b"token\tlabel"])


def inventory(*paths):
    return {
        "sha": GT_COMMIT,
        "truncated": False,
        "tree": [{"path": path, "type": "blob"} for path in paths],
    }


def test_only_exact_work_page_intersection_and_complete_line_pairs_count():
    training = training_pages(
        b"\n".join(map(document, (b"work1_0010", b"work1_0010", b"work1_0011")))
    )
    paired, unmatched = ground_truth(
        inventory(
            "data/work1/GT-pairs/work1_0010_2.png",
            "data/work1/GT-pairs/work1_0010_2.gt.txt",
            "data/work1/GT-pairs/work1_0011_1.gt.txt",
            "data/work2/GT-pairs/work2_0011_1.png",
            "data/work2/GT-pairs/work2_0011_1.gt.txt",
        )
    )
    report = summary(training, paired, unmatched)
    assert report["training_document_records"] == 3
    assert report["training_unique_pages"] == 2
    assert report["training_pages_with_repeated_records"] == 1
    assert report["pages_with_pairs_in_both"] == 1
    assert report["line_pairs_on_matched_pages"] == 1
    assert unmatched == Counter({"gt.txt": 1})


def test_missing_or_conflicting_page_id_is_rejected():
    with pytest.raises(ValueError, match="disagree"):
        training_pages(SOURCE + b"work1_0010.xmi\n" + DOCUMENT + b"work1_0011")
    with pytest.raises(ValueError, match="document ID convention"):
        training_pages(document(b"work1_unknown"))


def test_duplicate_pair_members_are_rejected():
    path = "data/work1/GT-pairs/work1_0010_2.png"
    with pytest.raises(ValueError, match="Duplicate"):
        ground_truth(inventory(path, path))


def test_replay_checks_the_frozen_training_blob():
    with pytest.raises(ValueError, match="fixed input"):
        run(document(b"work1_0010"), b"{}")


def test_relabelled_tree_header_cannot_certify_a_changed_blob():
    tree = inventory("data/work1/GT-pairs/work1_0010_2.png")
    tree["tree"][0]["sha"] = "0" * 40
    with pytest.raises(ValueError, match="path or blob differs"):
        checked_line_list(tree)
