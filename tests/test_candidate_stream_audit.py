from pathlib import Path

import pytest


def test_audit_detects_an_omitted_alternative(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    from audit_candidate_stream import check_stream

    raw = [(0, 3, "a bc"), (0, 3, "ab c")]
    projected = [[0, 3, "A bc"], [0, 3, "Ab c"]]
    check_stream("Abc", raw, projected)
    for wrong in (
        projected[:1],
        projected + projected[:1],
        [[0, 3, "a bc"], projected[1]],
    ):
        with pytest.raises(ValueError):
            check_stream("Abc", raw, wrong)


def test_independent_ceiling_controls(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    from verify_candidate_ceiling import self_test

    self_test()
