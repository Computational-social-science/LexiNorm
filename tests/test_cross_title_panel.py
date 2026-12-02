import hashlib
import json

from scripts import build_site as site


def encoded(value):
    return (json.dumps(value, sort_keys=True) + "\n").encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def planted_records():
    files = {}
    frame = {"version": 1, "hipe_git_blob": site.CROSS_TITLE_BLOB, "titles": []}
    frame["selected_title_ids"] = [spec[0] for spec in site.CROSS_TITLES]
    titles = []
    for index, (lccn, item, page, date, _) in enumerate(site.CROSS_TITLES):
        image_hash = site.CROSS_TITLE_SCAN_IMAGE_SHA256 if index else "a" * 64
        occurrence = {"mention": 3, "start": 5, "end": 6}
        selection = {
            "item": item,
            "document": index,
            "coarse_people": 1,
            "cap_omitted": 0,
            "mentions": [occurrence],
        }
        frame["titles"].append({"title": lccn, "selected": selection})
        issue_url = f"https://www.loc.gov/item/{lccn}/{date}/ed-1/"
        stage = {
            "page": page,
            "width": 100,
            "height": 100,
            "ocr_sha256": "b" * 64,
            "image_url": "https://example.org/source.jp2",
        }
        link_raw = encoded(
            {
                "version": 1,
                "title": lccn,
                "item": item,
                "document": index,
                "hipe_git_blob": site.CROSS_TITLE_BLOB,
                "status": "LINKED",
                "candidate_page": page,
                "issue_url": issue_url,
                "pages": [stage],
            }
        )
        files[site.CROSS_TITLE_ROOT / f"{item}-link.json"] = link_raw
        original = "Burns" if index == 0 else "Joncs"
        reference = "Burns" if index == 0 else "Jones"
        replacement = "<em>Burrows</em>" if index == 0 else "Jones"
        native = [10, 20, 20, 8]
        title = {
            "title": lccn,
            "item": item,
            "source": "LINKED",
            "page": page,
            "issue_url": issue_url,
            "page_image_url": stage["image_url"],
            "page_ocr_sha256": stage["ocr_sha256"],
            "link_sha256_lf": digest(link_raw),
            "page_image_sha256": image_hash,
            "total_coarse_person": 1,
            "cap_omitted": 0,
        }
        for reader in ("A", "B"):
            packet = encoded(
                {
                    "reader": reader,
                    "item": item,
                    "page": page,
                    "page_image_sha256": image_hash,
                    "dimensions": [100, 100],
                    "rows": [
                        {
                            "mention": 3,
                            "status": "read",
                            "reading": reference,
                            "bbox": native,
                        }
                    ],
                }
            )
            files[site.CROSS_TITLE_ROOT / f"{item}-reader-{reader}.json"] = packet
            title[f"reader_{reader}_sha256_lf"] = digest(packet)
        title["rows"] = [
            {
                **occurrence,
                "document": index,
                "observed": original,
                "reading": reference,
                "partial": False,
                "bbox": native,
                "second_bbox": native,
                "arms": {
                    "copy": {"result": original},
                    "protected": {"result": original},
                    "checker": {"result": replacement},
                },
            }
        ]
        title["counts"] = {"checker": site.cross_title_counts(title["rows"])}
        titles.append(title)
    files[site.CROSS_TITLE_FRAME] = encoded(frame)
    counts = site.cross_title_counts([row for title in titles for row in title["rows"]])
    files[site.CROSS_TITLE_RESULT] = encoded(
        {
            "version": 1,
            "bindings": {
                "frame_sha256_lf": digest(files[site.CROSS_TITLE_FRAME]),
                "hipe_git_blob": site.CROSS_TITLE_BLOB,
            },
            "by_title": titles,
            "counts": {"checker": counts},
            "gates": {"acquisition": "PASS", "checker": "FAIL"},
        }
    )
    return files


def test_renders_paired_counts_gates_and_escaped_output():
    files = planted_records()
    markup = site.cross_title_panel(files, "fixture/")
    assert "Reference acquisition <strong>PASS</strong>" in markup
    assert "Default checker <strong>FAIL</strong>" in markup
    assert "Observed exact-span change versus copy +0" in markup
    assert "Joncs" in markup
    assert "&lt;em&gt;Burrows&lt;/em&gt;" in markup
    assert "<em>Burrows</em>" not in markup
    assert "shares a Gazette lineage" in markup
    assert "https://www.loc.gov/resource/sn82014385/1810-01-17/ed-1/?sp=4" in markup
    assert "fixture/validation/lexinorm-hipe-cross-title-results.json" in markup


def test_hides_missing_or_stale_results_and_falsified_totals():
    files = planted_records()
    item = site.CROSS_TITLES[0][1]
    for path in (
        site.CROSS_TITLE_RESULT,
        site.CROSS_TITLE_FRAME,
        site.CROSS_TITLE_ROOT / f"{item}-link.json",
        site.CROSS_TITLE_ROOT / f"{item}-reader-A.json",
    ):
        assert not site.cross_title_panel(
            {k: v for k, v in files.items() if k != path}, ""
        )
    report = json.loads(files[site.CROSS_TITLE_RESULT])
    report["counts"]["checker"]["clean_harm"] = 0
    files[site.CROSS_TITLE_RESULT] = encoded(report)
    assert not site.cross_title_panel(files, "")


def test_different_occurrence_cannot_certify_matching_text():
    files = planted_records()
    item = site.CROSS_TITLES[0][1]
    path = site.CROSS_TITLE_ROOT / f"{item}-reader-B.json"
    packet = json.loads(files[path])
    packet["rows"][0]["bbox"] = [50, 60, 20, 8]
    files[path] = encoded(packet)
    report = json.loads(files[site.CROSS_TITLE_RESULT])
    report["by_title"][0]["reader_B_sha256_lf"] = digest(files[path])
    report["by_title"][0]["rows"][0]["second_bbox"] = packet["rows"][0]["bbox"]
    files[site.CROSS_TITLE_RESULT] = encoded(report)
    assert not site.cross_title_panel(files, "")


def test_native_crop_uses_expected_hash_and_responds_to_missing_or_tampered_bytes():
    files = planted_records()
    crop = (site.ROOT / site.CROSS_TITLE_SCAN).read_bytes()
    assert "data:image/png" not in site.cross_title_panel(files, "")
    files[site.CROSS_TITLE_SCAN] = crop
    markup = site.cross_title_panel(files, "")
    assert 'width="490" height="166"' in markup
    assert "data:image/png" in markup
    files[site.CROSS_TITLE_SCAN] = crop + b"!"
    assert "data:image/png" not in site.cross_title_panel(files, "")


def test_blind_crop_comparison_uses_bound_records_and_preserves_primary_view():
    files = {
        path: (site.ROOT / path).read_bytes()
        for path in site.OPTIONAL_DOWNLOADS
        if path.is_relative_to(site.CROSS_TITLE_ROOT)
        or path in (site.CROSS_TITLE_RESULT, site.CROSS_TITLE_CROP_RESULT)
    }
    markup = site.cross_title_panel(files, "proof/")
    assert "<summary>Blind reading at supplied coordinates</summary>" in markup
    assert "-6 to +2" in markup
    assert "0 of 3 noisy spans and changed 5 of 9 clean spans" in markup
    for value in ("Berthier", "Benthic", "JOHN RUMSEY", "JOHN RAMSEY"):
        assert f"<code>{value}</code>" in markup
    assert "proof/validation/hipe-cross-title/crops.zip" in markup
    for path in (
        site.CROSS_TITLE_CROP_READER,
        site.CROSS_TITLE_CROP_FRAME,
        site.CROSS_TITLE_CROP_RESULT,
    ):
        for updated in (
            {key: value for key, value in files.items() if key != path},
            {**files, path: files[path] + b" "},
        ):
            try_markup = site.cross_title_panel(updated, "proof/")
            assert "Inspect the cross-title newspaper comparison" in try_markup
            assert "Blind reading at supplied coordinates" not in try_markup
