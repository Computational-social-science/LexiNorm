from pathlib import Path


def test_external_source_and_text_exclusions(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    from lexinorm_acl_test_factorial import partitions

    training = [("te xt", "text", "shared"), ("more", "Words  Here", "old")]
    external = [
        ("unseen", "unseen", "shared"),
        ("new", "new", "fresh"),
        ("WORDS HERE", "WORDS HERE", "another"),
        ("TEXT", "TEXT", "fourth"),
    ]
    groups = partitions(external, training)
    assert groups["all"] == [0, 1, 2, 3]
    assert groups["source_disjoint"] == [1, 2, 3]
    assert groups["source_and_text_disjoint"] == [1]


def test_direction_uses_the_boundary_arm_as_candidate(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "validation"))
    from lexinorm_acl_test_factorial import paired_outcome

    def row(boundary, combined, noop):
        return {
            "clean": {"input": "a b"},
            "corrupt": {"boundary": boundary, "combined": combined, "noop": noop},
        }

    rows = [row("a b", "ab", "a b"), row("a b", "a  b", "a b"), row("ab", "a b", "a b")]
    result = paired_outcome(rows)
    assert result["boundary_vs_combined"] == dict(
        gains=2, losses=1, net=1, direction="supported"
    )
    assert result["boundary_vs_noop"] == dict(
        gains=0, losses=1, net=-1, direction="refuted"
    )
    assert paired_outcome([])["boundary_vs_noop"]["direction"] == "indeterminate"
