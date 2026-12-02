import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "validation"))
import clean_passage_challenge as study  # noqa: E402

CLEAN = "The editor read the opening passage in this volume and kept the original spacing intact."
PACKAGE = b"""<package xmlns="http://www.idpf.org/2007/opf" xmlns:dc="http://purl.org/dc/elements/1.1/">
<metadata><dc:language>en-US</dc:language></metadata>
<manifest><item id="first" media-type="application/xhtml+xml" href="text/first.xhtml"/></manifest>
<spine><itemref idref="first"/></spine></package>"""


def chapter():
    rows = f"<p>{CLEAN}<br/></p><p>{CLEAN.replace('volume', '<em>volume</em>')}</p>"
    return (
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:e="http://www.idpf.org/2007/ops">'
        f'<body><section e:type="frontmatter"><p>{CLEAN}</p></section>'
        f'<section e:type="bodymatter">{rows}</section></body></html>'
    ).encode()


def test_first_eligible_body_paragraph():
    files = {study.PACKAGE: PACKAGE, "src/epub/text/first.xhtml": chapter()}
    assert study.passage(files.__getitem__) == (CLEAN, "src/epub/text/first.xhtml", 2)
    files[study.PACKAGE] = PACKAGE.replace(b"en-US", b"de")
    with pytest.raises(ValueError, match="language"):
        study.passage(files.__getitem__)
    files[study.PACKAGE] = PACKAGE
    files["src/epub/text/first.xhtml"] = chapter().replace(
        b"bodymatter", b"frontmatter"
    )
    with pytest.raises(ValueError, match="no_eligible"):
        study.passage(files.__getitem__)


@pytest.mark.parametrize("arm", ["split", "merge"])
def test_oracle_abstention_and_collateral(arm):
    observed, target = study.work_inputs("sample", CLEAN)[arm]
    correct = (target, arm == "merge")
    assert study.assess(observed, CLEAN, arm, target, [correct])["exact"] == 1
    abstention = study.assess(observed, CLEAN, arm, target, [])
    assert (abstention["missed_target"], abstention["works_altered"]) == (1, 0)
    other = next(i for i in study.offsets(observed, "merge") if i != target)
    collateral = study.assess(observed, CLEAN, arm, target, [correct, (other, False)])
    assert (collateral["exact"], collateral["target_with_collateral"]) == (0, 1)
    with pytest.raises(ValueError):
        study.assess(observed, CLEAN, arm, target, [(target, not correct[1])])


def test_corrupted_clean_and_duplicated_edit():
    assert study.assess(CLEAN, CLEAN, "clean", None, [])["exact"] == 1
    edit = (study.offsets(CLEAN, "split")[0], True)
    assert study.assess(CLEAN, CLEAN, "clean", None, [edit])["exact"] == 0
    with pytest.raises(ValueError, match="Repeated"):
        study.assess(CLEAN, CLEAN, "clean", None, [edit, edit])
