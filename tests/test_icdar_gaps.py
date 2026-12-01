import json
import sys
import zlib
from hashlib import sha256
from pathlib import Path

import pytest

from spelling_checker.gap_model import Gap, GapModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))

import lexinorm_icdar_gaps as icdar  # noqa: E402


def _member(ocr, aligned, gold, newline="\n", final=True):
    text = newline.join(
        (f"[OCR_toInput]{ocr}", f"[OCR_aligned]{aligned}", f"[ GS_aligned]{gold}")
    )
    return (text + (newline if final else "")).encode("utf-8")


def test_parser_preserves_bom_sensitive_unicode_and_literal_field_contents():
    ocr = "  AB\t😺\u0085\u2028C\rD]  "
    aligned = "  A@B\t😺\u0085\u2028C\rD]  "
    gold = "  A B\t😺\u0085\u2028C\rD]  "
    raw = b"\xef\xbb\xbf" + _member(ocr, aligned, gold, newline="\r\n")
    assert icdar.parse_alignment(raw) == icdar.Alignment(ocr, aligned, gold)
    assert (
        icdar.parse_alignment(_member("ab ", "ab ", "ab\r", final=False)).gold_aligned
        == "ab\r"
    )


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (b"\xff", "invalid_utf8"),
        (_member("ab", "ab", "ab") + b"\n", "wrong_field_count"),
        (_member("ab", "ab", "ab", newline="\r"), "wrong_field_count"),
        (
            b"[OCR_toInput]ab\n[GS_aligned]ab\n[OCR_aligned]ab\n",
            "unexpected_field_label_or_order",
        ),
        (
            b"[OCR_toInput]ab\n[OCR_toInput]ab\n[GS_aligned]ab\n",
            "unexpected_field_label_or_order",
        ),
        (_member("ab", "a@b", "ab"), "unequal_alignment_width"),
        (_member("ab ", "ab", "ab"), "ocr_alignment_does_not_recover_input"),
        (_member("a@b", "a@b", "a b"), "ambiguous_literal_ocr_at"),
    ],
)
def test_parser_classifies_nonconforming_records(raw, reason):
    with pytest.raises(icdar.AlignmentError, match=f"^{reason}$"):
        icdar.parse_alignment(raw)


def test_frozen_decoder_counts_insertions_deletions_harm_exclusions_and_abstentions():
    raw = _member(
        "ab!c d!ef!g h!ij!kl!mn!o p",
        "a@b!c d!e@f!g h!i@j!k@@l!m@n!o p",
        "a b!c@d!e@f!g h!i#j!k  l!M@n!o@p",
    )
    alignment = icdar.parse_alignment(raw)
    model = GapModel.fit(["a b!cd!e f!gh!i j!k l!m n!op"] * 18)
    protected_calls = []

    def protected_spans(text):
        protected_calls.append(text)
        return [(text.index("o"), len(text))]

    edits, output = icdar.predict(alignment.ocr, model, protected_spans)
    assert protected_calls == [alignment.ocr]
    assert output == "a b!cd!e f!gh!i j!k l!m n!o p"
    assert icdar.score_alignment(alignment, edits) == {
        "insert_space": dict(
            gaps=5,
            scorable=2,
            excluded=3,
            initial_errors=1,
            edits=5,
            gains=1,
            losses=1,
            unscorable_edits=3,
        ),
        "delete_space": dict(
            gaps=3,
            scorable=3,
            excluded=0,
            initial_errors=2,
            edits=2,
            gains=1,
            losses=1,
            unscorable_edits=0,
        ),
    }
    incompatible_gold = icdar.Alignment(
        alignment.ocr, alignment.ocr_aligned, "#" * len(alignment.gold_aligned)
    )
    counts = icdar.score_alignment(incompatible_gold, edits)
    assert sum(c["unscorable_edits"] for c in counts.values()) == len(edits)


@pytest.mark.parametrize("interior", ["x", "\t", "\u00a0", "#", " @ "])
def test_excludes_non_spacing_gold_interiors(interior):
    aligned = icdar.parse_alignment(
        _member("ab", "a" + "@" * len(interior) + "b", "a" + interior + "b")
    )
    insert = icdar.score_alignment(aligned, [Gap(1, False)])["insert_space"]
    assert (insert["scorable"], insert["excluded"], insert["unscorable_edits"]) == (
        0,
        1,
        1,
    )


def test_multiple_padding_markers_and_one_space_are_scorable():
    aligned = icdar.parse_alignment(_member("ab", "a@@@b", "a@ @b"))
    insert = icdar.score_alignment(aligned, [Gap(1, False)])["insert_space"]
    assert (insert["scorable"], insert["initial_errors"], insert["gains"]) == (1, 1, 1)


@pytest.mark.parametrize(
    "edits", [[Gap(2, False)], [Gap(1, True)], [Gap(1, False)] * 2]
)
def test_scorer_rejects_incompatible_offsets_state_and_repetition(edits):
    with pytest.raises(ValueError, match="gap"):
        icdar.score_alignment(icdar.parse_alignment(_member("ab", "a@b", "a b")), edits)


def _entry(name, raw):
    return {
        "bytes": len(raw),
        "crc32": f"{zlib.crc32(raw):08x}",
        "path": f"evaluation_4M_without_Finnish/EN/EN1/{name}.txt",
    }


def _listing(records):
    raw = (json.dumps(records, separators=(",", ":")) + "\n").encode("utf-8")
    sealed = {
        "listing_sha256": sha256(raw).hexdigest(),
        "count": len(records),
        "prefix": "evaluation_4M_without_Finnish/EN/",
        "group": "EN1",
        "total_uncompressed_bytes": sum(record["bytes"] for record in records),
    }
    return raw, sealed


def _write(root, record, raw):
    path = root / record["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def test_listing_is_anchored_to_reserved_metadata_and_rejects_bad_paths_and_order():
    entries = [_entry("a", b""), _entry("b", b"")]
    listing, sealed = _listing(entries)
    assert icdar.load_listing(listing, sealed) == entries
    with pytest.raises(ValueError, match="SHA-256"):
        icdar.load_listing(listing + b"\n", sealed)
    with pytest.raises(ValueError, match="order"):
        icdar.load_listing(*_listing(entries[::-1]))
    with pytest.raises(ValueError, match="path"):
        icdar.load_listing(*_listing([dict(entries[0], path="../escaped.txt")]))


def test_complete_outcomes_require_a_strict_gain_and_at_least_one_initial_error(
    tmp_path,
):
    wrong = _member("ab", "a@b", "a b")
    correct = _member("ab", "a@b", "a@b")
    a, b = _entry("a", wrong), _entry("b", correct)
    _write(tmp_path, a, wrong)
    _write(tmp_path, b, correct)
    model = GapModel.fit(["a b"] * 18)
    summary, trace = icdar.evaluate_members(tmp_path, [a], model, lambda _: [])
    assert (summary["status"], summary["gains"], summary["losses"]) == (
        "supported",
        1,
        0,
    )
    assert trace[0]["applied_offsets"] == [1]
    assert trace[0]["ocr_sha256"] == sha256(b"ab").hexdigest()
    assert trace[0]["output_sha256"] == sha256(b"a b").hexdigest()

    summary, _ = icdar.evaluate_members(tmp_path, [a, b], model, lambda _: [])
    assert (summary["status"], summary["gains"], summary["losses"]) == ("refuted", 1, 1)
    assert summary["member_net_counts"] == dict(
        positive=1, tied=0, negative=1, indeterminate=0
    )

    summary, _ = icdar.evaluate_members(tmp_path, [b], model, lambda _: [])
    assert summary["status"] == "indeterminate"
    assert summary["indeterminate_reasons"] == ["zero_scorable_initial_errors"]
    assert summary["losses"] == 1


def test_unverified_and_nonconforming_members_leave_primary_direction_indeterminate(
    tmp_path,
):
    good = _member("ab", "a@b", "a b")
    malformed = _member("ab", "ab", "a b")
    a, b, c, d = [
        _entry(name, raw) for name, raw in zip("abcd", (good, malformed, good, good))
    ]
    _write(tmp_path, a, good)
    _write(tmp_path, b, malformed)
    _write(tmp_path, c, good[:-2] + b"x\n")
    summary, witnesses = icdar.evaluate_members(
        tmp_path, [a, b, c, d], GapModel.fit(["a b"] * 18), lambda _: []
    )
    assert summary["status"] == "indeterminate"
    assert summary["indeterminate_reasons"] == [
        "incomplete_verified_members",
        "alignment_contract_failure",
    ]
    assert (
        summary["reserved_members"],
        summary["verified_members"],
        summary["scored_members"],
    ) == (4, 2, 1)
    assert summary["gains"] == 1
    assert [row["status"] for row in summary["members"]] == [
        "scored",
        "unequal_alignment_width",
        "member_integrity_mismatch",
        "missing_member",
    ]
    assert [witness["status"] for witness in witnesses] == [
        row["status"] for row in summary["members"]
    ]
    assert not any("applied_offsets" in witness for witness in witnesses[1:])
