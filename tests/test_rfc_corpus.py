"""Planted RFC inventory and extraction controls."""

import json

import pytest

from validation import lexinorm_rfc_corpus as rfc


@pytest.fixture
def rfc_index(monkeypatch):
    monkeypatch.setattr(rfc, "LAST", 8001)
    return b"""<rfc-index xmlns="https://www.rfc-editor.org/rfc-index">
  <rfc-entry><doc-id>RFC8000</doc-id><format><file-format>TXT</file-format></format></rfc-entry>
  <rfc-not-issued-entry><doc-id>RFC8001</doc-id></rfc-not-issued-entry>
</rfc-index>"""


def test_build_carries_provenance_and_preserves_physical_lines(tmp_path, rfc_index):
    raw = b"""Request for Comments: 8000\r
   Front matter omitted.\r
   1.  Introduction .... 1\r
\r
1.  Introduction\r
   The valid examples\r
   appear separately here.\r
      Deep listing excluded.\r
   binary | artifact\r
   <CODE BEGINS>\r
   Example looks like prose.\r
   <CODE ENDS>\r
\f
RFC 8000                         Footer\r
   Third real sentence.\r
2.  Normative References\r
   Reference entry omitted.\r
"""
    (tmp_path / "rfc8000.txt").write_bytes(raw)
    corpus, manifest = rfc.build(rfc_index, tmp_path)
    assert json.loads(corpus) == {
        "id": "rfc8000",
        "text": "The valid examples\nappear separately here.\nThird real sentence.",
    }
    assert manifest["selection"]["published"] == 1
    assert manifest["selection"]["unissued"] == [8001]
    assert manifest["sources"][0]["sha256"] == rfc.digest(raw)
    assert manifest["corpus"]["sha256"] == rfc.digest(corpus)
    assert manifest["index"]["sha256"] == rfc.digest(b"8000\tTXT\n8001\tunissued\n")
    updated_index = rfc_index.replace(
        b"</rfc-index>",
        b"<rfc-entry><doc-id>RFC9000</doc-id></rfc-entry>\n</rfc-index>",
    )
    assert rfc.build(updated_index, tmp_path) == (corpus, manifest)


def test_incomplete_inventory_fails(rfc_index):
    incomplete = rfc_index.replace(
        b"<rfc-not-issued-entry><doc-id>RFC8001</doc-id></rfc-not-issued-entry>", b""
    )
    with pytest.raises(ValueError, match="Unaccounted RFC index IDs"):
        rfc.inventory(incomplete)


def test_missing_or_incorrect_file_fails(rfc_index, tmp_path):
    with pytest.raises(FileNotFoundError):
        rfc.build(rfc_index, tmp_path)
    (tmp_path / "rfc8000.txt").write_text("Request for Comments: 8001")
    with pytest.raises(ValueError, match="missing or incorrect identity"):
        rfc.build(rfc_index, tmp_path)


def test_valid_rfc_with_no_retained_body_is_recorded(tmp_path, rfc_index):
    (tmp_path / "rfc8000.txt").write_text("Request for Comments: 8000\n1.  Heading")
    corpus, manifest = rfc.build(rfc_index, tmp_path)
    assert corpus == b""
    assert manifest["sources"][0]["extracted"] is False
