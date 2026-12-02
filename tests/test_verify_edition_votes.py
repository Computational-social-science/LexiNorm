import pytest
from verify_edition_votes import (
    classify,
    contexts,
    directed_pair,
    groups_for,
    render,
    summarize,
)


def test_dom_retains_distinct_body_paragraphs_and_excludes_leakage():
    raw = b"""<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:epub="http://www.idpf.org/2007/ops">
    <section epub:type="frontmatter"><p>newspaper header</p></section>
    <section epub:type="bodymatter">
      <p>Look at the newspaper today.</p>
      <p>Preface: Look at the news paper today. End.</p>
      <p>A newspaper arrived, newspaper again.</p>
      <p>A NEWSPAPER arrived, NEWSPAPER again.</p>
      <p>A news paper arrived.</p>
      <p>A news-paper arrived.</p>
      <p>An included <em>Newspaper</em> survived.</p>
      <p>newspaper <span epub:type="noteref">3</span></p>
      <p>newspaper <br /></p>
    </section></html>"""
    original, paragraphs = contexts(raw, 1)
    assert original == "Look at the newspaper today."
    assert len(paragraphs) == 4
    offset = original.index("newspaper") + len("news")
    assert directed_pair(original, (offset, False), False, paragraphs) == (2, 1)
    assert directed_pair(original, (offset, False), True, paragraphs) == (1, 2)


def test_unicode_casefold_dedup_does_not_alter_vote_tokens():
    paragraphs = {"straße appears.": "STRaße appears."}
    assert directed_pair("strasse", (3, False), False, paragraphs) == (0, 0)


def test_six_classes_and_directional_threshold():
    assert [
        classify(d, r) for d, r in ((0, 0), (2, 2), (1, 0), (0, 1), (2, 1), (1, 3))
    ] == [
        "zero_both",
        "tied_positive",
        "desired_weak",
        "rival_weak",
        "desired_supported",
        "rival_supported",
    ]


def test_collateral_remains_visible_on_selected_target():
    text = "At last anews paper."
    target, collateral = (10, False), (2, True)
    assert render(text, {target, collateral}) == "Atlast an ews paper."
    choices = {"rfc": set(), "combined": {collateral}, "shuffled": {target, collateral}}
    data = summarize(
        "split",
        [(text, 10, choices, {target, collateral}, {"same_work": {}, "shuffled": {}})],
    )
    assert data["policy_actions"]["shuffled"]["focal_with_other_edits"] == 1
    assert data["policy_actions"]["combined"]["focal_left_unchanged"] == 1
    assert data["paragraph_votes"]["same_work"]["categories"] == {"zero_both": 1}
    with pytest.raises(ValueError, match="Repeated"):
        render(text, [target, target])


def test_registered_case_identities_are_disjoint():
    exact = {"rfc": {1}, "combined": {1, 3}, "local": {1, 2, 3}, "allocation": {2, 4}}
    assert groups_for("split", exact, {1, 2, 3, 4, 5}) == {
        "missed_control_only_repairs": {2, 4},
        "added_combined_repairs": {3},
    }
    assert groups_for("clean", exact, {1, 2, 3, 4, 5}) == {"altered_by_both": {2, 4, 5}}
