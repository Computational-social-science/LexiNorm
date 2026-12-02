import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from spelling_checker.gap_model import Gap, ScoredGap, apply_gaps, eligible_gaps


@pytest.fixture
def probe(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    import lexinorm_clean_work_probe

    return lexinorm_clean_work_probe


class PlantedRanker:
    def rank(self, text, protected):
        return [
            ScoredGap(gap, 1, 24 if not gap.present else 0, 24 if gap.present else 0)
            for gap in eligible_gaps(text, protected)
        ]


def test_uses_the_edit_direction_and_preserves_unsupported_gaps(probe):
    class Context:
        def evidence(self, text, start, end, first, second):
            support = {("at", "least"): (1, 2), ("time", "stamp"): (2, 1)}
            counts = support.get((first, second))
            flank = (
                SimpleNamespace(closed_df=counts[0], open_df=counts[1])
                if counts
                else None
            )
            return SimpleNamespace(left=flank, right=None)

    rows = [
        ("dirty", "“Atleast one time stamp.”"),
        ("clean", "At least one timestamp."),
        ("protected", "Atleast one time stamp."),
        ("empty", ""),
        ("punctuation", "...?!"),
    ]
    predictions = probe.rows_to_edits(
        rows,
        PlantedRanker(),
        lambda text: [(0, len(text))] if text == rows[2][1] else [],
        Context(),
    )
    assert [item.edits for item in predictions] == [((17, True),), (), (), (), ()]
    assert predictions[2].eligible_gaps == 0
    assert apply_gaps(
        rows[0][1], map(lambda edit: Gap(*edit), predictions[0].edits)
    ) == ("“Atleast one timestamp.”")
    result = probe.rows_to_edits(
        [("literal", "“atleast one time stamp.”")],
        PlantedRanker(),
        lambda _: [],
        Context(),
    )[0]
    assert result.edits == ((3, False), (17, True))


def test_copy_is_valid_even_if_a_planted_slot_has_wrong_lexical_support(
    probe, monkeypatch
):
    def evidence(text, gap, context):
        if gap.offset == 2:
            return ("right", 3, 3)
        return ("right", 0, 1)

    monkeypatch.setattr(probe, "flank_evidence", evidence)
    result = probe.rows_to_edits(
        [("window", "alot.")], PlantedRanker(), lambda _: [], None
    )[0]
    assert result.eligible_gaps == 3
    assert result.edits == ()


@pytest.mark.parametrize(
    "raw,message",
    [
        (b'{"id":"01","text":"word","reference":"a word"}\n', "Invalid"),
        (b'{"id":"01","text":"word"}\n{"id":"01","text":"word"}\n', "repeated"),
        (b'{"id":"01","text":"word","text":"other"}\n', "Duplicate"),
        (b'{"id":"01","text":"word\\nword"}\n', "Invalid"),
        (b'{"id":"01","text":"word"}\n\n', "Expecting value"),
    ],
)
def test_input_contract(probe, tmp_path, raw, message):
    path = tmp_path / "rows.jsonl"
    path.write_bytes(raw)
    with pytest.raises(ValueError, match=message):
        probe.read_input(path, probe.acl.sha(raw))


def test_output_keeps_coordinates_private_and_rejects_wrong_input_digest(
    probe, tmp_path, monkeypatch
):
    args = SimpleNamespace(
        input=tmp_path / "rows.jsonl",
        output=tmp_path / "public.json",
        private_output=tmp_path / "private.json",
        rfc_index=tmp_path / "index",
        input_sha256="stale",
    )
    args.input.write_bytes(b'{"id":"01","text":"alot"}\n')
    args.rfc_index.write_bytes(b"index stub")
    index_digest = probe.file_sha256(args.rfc_index)
    monkeypatch.setattr(probe, "flank_evidence", lambda *_: ("right", 0, 2))
    with pytest.raises(ValueError, match="input digest"):
        probe.score(args, PlantedRanker(), lambda _: [], None, index_digest)
    assert not args.output.exists()
    args.input_sha256 = probe.file_sha256(args.input)
    with pytest.raises(ValueError, match="index changed"):
        probe.score(args, PlantedRanker(), lambda _: [], None, "wrong")
    assert not args.output.exists()
    totals = probe.score(args, PlantedRanker(), lambda _: [], None, index_digest)
    public = json.loads(args.output.read_bytes())
    private = json.loads(args.private_output.read_bytes())
    assert totals == {"rows": 1, "changed_rows": 1, "eligible_gaps": 3, "edits": 3}
    assert public["rows"] == [
        {"id": "01", "changed": True, "eligible_gaps": 3, "edits": 3}
    ]
    assert private["rows"] == [
        {"id": "01", "edits": [[1, False], [2, False], [3, False]]}
    ]
    assert b"alot" not in args.output.read_bytes() + args.private_output.read_bytes()
