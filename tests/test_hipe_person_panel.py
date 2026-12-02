import hashlib
import json
from pathlib import Path

from scripts import build_site as site


def encode(record):
    return (json.dumps(record, sort_keys=True) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def evidence(spec, rows):
    result, reference, link, item, page, document = spec
    blob = "a" * 40
    link_raw = encode(
        {
            "version": 1,
            "item": item,
            "candidate_page": page,
            "document": document,
            "hipe_git_blob": blob,
            "page_ocr_sha256": {page: "b" * 64},
        }
    )
    reference_raw = encode(
        {
            "version": 1,
            "item": item,
            "page": page,
            "hipe_git_blob": blob,
            "page_image_sha256": "c" * 64,
            "page_link_sha256_lf": digest(link_raw),
            "total_coarse_person": len(rows),
            "rows": [{**row, "reader_agreement": "agree"} for row in rows],
            "iiif_info_url": "https://bad.example/anything",
        }
    )
    return {
        result: encode(
            {
                "version": 1,
                "bindings": {
                    "item": item,
                    "page": page,
                    "hipe_git_blob": blob,
                    "page_image_sha256": "c" * 64,
                    "page_ocr_sha256": "b" * 64,
                    "reference_sha256_lf": digest(reference_raw),
                    "page_link_sha256_lf": digest(link_raw),
                },
                "occurrences": len(rows),
                "rows": rows,
                "total_coarse_person": len(rows),
                "gate": {
                    "status": "FAIL" if rows else "INDETERMINATE",
                    "resolved_clean": 0,
                    "resolved_noisy": len(rows),
                    "clean_harmed": 0,
                    "noisy_repaired": 0,
                    "unresolved": 0,
                },
            }
        ),
        reference: reference_raw,
        link: link_raw,
    }


def records():
    rows = [
        {
            "document": 1,
            "mention": 2,
            "observed": "Anna <B>",
            "reading": "Anne <B>",
            "status": "different",
            "bbox": [17, 18, 19, 20],
            "arms": {
                "copy": {"result": "Anna <B>"},
                "checker": {"result": "Ana B"},
                "last_word": {"result": "B"},
            },
        }
    ]
    return {
        **evidence(site.GAZETTE_FIRST, []),
        **evidence(site.GAZETTE_SECOND, rows),
        site.GAZETTE_REPORT: b"Report",
        site.GAZETTE_REPLAY: b"Script",
    }


def test_gazette_panel_discloses_empty_and_nonpassing_results():
    markup = site.gazette_person_panel(records(), "example/")
    assert "The 3 March item contains 0 annotated person mentions" in markup
    assert "<strong>INDETERMINATE</strong>" in markup
    assert "The 31 March item links to page 4" in markup
    assert "<strong>FAIL</strong>" in markup
    assert "Exact repairs 0 of 1" in markup
    assert "Anne &lt;B&gt;" in markup
    assert "Anna &lt;B&gt;" in markup
    assert "Last lexical token" in markup
    assert "example/validation/hipe_person_study.py" in markup
    assert "bad.example" not in markup
    assert "https://www.loc.gov/resource/sn83030483/1790-03-31/ed-1/?sp=4" in markup


def test_missing_stale_or_unbound_evidence_leaves_second_result_unshown():
    files = records()
    result, reference, link = site.GAZETTE_SECOND[:3]
    for path in (result, reference, link):
        missing = {key: raw for key, raw in files.items() if key != path}
        assert (
            "The 31 March result awaits verified evidence"
            in site.gazette_person_panel(missing, "")
        )
    stale = json.loads(files[reference])
    stale["rows"][0]["observed"] = "another person"
    files[reference] = encode(stale)
    assert site.gazette_bound_result(files, site.GAZETTE_SECOND) is None
    assert not site.gazette_person_panel({}, "")


def test_official_iiif_crop_requires_exact_service_endpoint():
    endpoint = (
        "https://tile.loc.gov/image-services/iiif/service:sgp:sgpbatches:"
        "batch_dlc_himalayan_ver02:data:sn83030483:print:1790033101:0004/info.json"
    )
    deep_link = site.gazette_scan_link({"iiif_info_url": endpoint}, [17, 18, 19, 20])
    assert "/17,18,19,20/full/0/default.jpg" in deep_link
    wrong = site.gazette_scan_link({"iiif_info_url": endpoint + "#x"}, [17, 18, 19, 20])
    assert "page 4" in wrong


def test_archival_png_requires_its_digest_and_agreed_physical_interval():
    path = site.GAZETTE_SCAN
    raw = (site.ROOT / path).read_bytes()
    reference = {"page_image_sha256": site.GAZETTE_PAGE_SHA256}
    row = {"bbox": site.GAZETTE_BBOX, "status": "equal"}
    figure = site.gazette_scan_figure({path: raw}, reference, row)
    assert 'src="data:image/png;base64,iVBORw0KGgo' in figure
    assert 'width="556" height="38"' in figure
    assert "max-width:100%;height:auto" in figure
    assert not site.gazette_scan_figure({}, reference, row)
    assert not site.gazette_scan_figure({path: raw + b"!"}, reference, row)
    assert not site.gazette_scan_figure({path: raw}, reference, {**row, "bbox": None})
    assert not site.gazette_scan_figure(
        {path: raw}, {"page_image_sha256": "another scan"}, row
    )
    assert not site.gazette_scan_figure(
        {path: raw}, reference, {**row, "status": "unresolved"}
    )


def test_generated_site_carries_the_native_png_and_explains_reference_scope():
    generated = site.pages(site.ROOT)
    path = site.GAZETTE_SCAN
    assert generated[Path("evidence") / path] == (site.ROOT / path).read_bytes()
    for entry in ("index.html", "dashboard.html"):
        markup = generated[Path(entry)].decode()
        assert "Scanned signature sequence from the Gazette" in markup
        assert "Individual identities remain uncertain" in markup
        assert (
            "No resolved OCR errors were available to estimate repair recall" in markup
        )
