import json
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from validation import hipe_blind_crops as crops
from validation import hipe_cross_title_surface as surface

ITEM = "sn11111111-1810-01-01-a-i0001"
TITLE = ITEM.split("-")[0]
IMAGE_HASH = "e" * 64


def encode(record):
    return (json.dumps(record, sort_keys=True) + "\n").encode()


def planted(tmp):
    observed = ["Burns", "Joncs", "Clark", "Barton"]
    printed = ["Burns", "Jones", "Clark", "Barton"]
    checker = ["Burn", "Jones", "Clark", "Martin"]
    coordinates = [
        {"mention": index, "start": index, "end": index + 1}
        for index in range(len(observed))
    ]
    source = {
        "item": ITEM,
        "document": 0,
        "coarse_people": 4,
        "cap_omitted": 0,
        "mentions": coordinates,
    }
    frame = {
        "hipe_git_blob": surface.issue.HIPE_BLOB,
        "selected_title_ids": [TITLE],
        "titles": [{"title": TITLE, "selected": source}],
    }
    link = {
        "item": ITEM,
        "status": "LINKED",
        "candidate_page": "1",
        "pages": [{"page": "1", "ocr_sha256": "f" * 64, "width": 100, "height": 100}],
    }
    a_rows = [
        {
            "mention": index,
            "status": "read",
            "reading": text,
            "bbox": [1, index + 1, 50, 1],
        }
        for index, text in enumerate(printed)
    ]
    title = {
        "title": TITLE,
        "item": ITEM,
        "source": "LINKED",
        "page": "1",
        "page_image_sha256": IMAGE_HASH,
        "page_ocr_sha256": link["pages"][0]["ocr_sha256"],
        "total_coarse_person": 4,
        "cap_omitted": 0,
        "link_sha256_lf": surface.digest(encode(link)),
    }
    (tmp / "frame.json").write_bytes(encode(frame))
    (tmp / f"{ITEM}-link.json").write_bytes(encode(link))
    for label in ("A", "B"):
        packet = {
            "reader": label,
            "item": ITEM,
            "page": "1",
            "dimensions": [100, 100],
            "page_image_sha256": IMAGE_HASH,
            "rows": a_rows if label == "A" else a_rows[:1],
        }
        raw = encode(packet)
        title[f"reader_{label}_sha256_lf"] = surface.digest(raw)
        (tmp / f"{ITEM}-reader-{label}.json").write_bytes(raw)
    title["rows"] = []
    for index, (original, proposed) in enumerate(zip(observed, checker, strict=True)):
        reference = printed[index] if index == 0 else None
        title["rows"].append(
            {
                **coordinates[index],
                "document": 0,
                "partial": False,
                "observed": original,
                "reading": reference,
                "arms": {
                    arm: {
                        "result": result,
                        "outcome": surface.outcome(result, original, reference),
                    }
                    for arm, result in zip(
                        surface.ARMS, (original, proposed, original), strict=True
                    )
                },
            }
        )
    counts = surface.summarize(title["rows"])
    title["counts"] = counts
    predictions = {
        "version": 1,
        "bindings": {
            "frame_sha256_lf": surface.digest(encode(frame)),
            "hipe_git_blob": frame["hipe_git_blob"],
        },
        "by_title": [title],
        "counts": counts,
        "gates": surface.gates(counts),
    }
    labels = ["Burns", "Jones", None, "Darton", "North Lane", None]
    raw_pack, manifest, readings = BytesIO(), [], []
    with ZipFile(raw_pack, "w") as pack:
        for index, label in enumerate(labels):
            crop = f"{index:010x}"
            fake_png = crops.PNG + str(index).encode()
            digest = sha256(fake_png).hexdigest()
            pack.writestr(crop + ".png", fake_png)
            manifest.append(
                {
                    "crop": crop,
                    "sha256": digest,
                    "source": ITEM if index < 4 else "control",
                    "mention": (
                        str(index)
                        if index < 4
                        else "readable" if index == 4 else "blank"
                    ),
                }
            )
            status = "read" if label else "blank" if index == 5 else "unclear"
            readings.append(
                {"crop": crop, "sha256": digest, "status": status, "reading": label}
            )
    (tmp / "crop-frame.json").write_bytes(encode(manifest))
    return predictions, {"reader": "C", "rows": readings}, raw_pack.getvalue()


def test_new_noisy_reading_and_narrow_bounds(tmp_path):
    primary, reader, pack = planted(tmp_path)
    result = crops.run(tmp_path, encode(primary), encode(reader), pack)
    assert result["diagnostic_gate"] == "PASS"
    assert result["primary_A_B"]["counts"]["checker"]["paired_exact_delta_bounds"] == [
        -4,
        2,
    ]
    assert result["primary_A_B"]["paired_exact_delta_output_aware_bounds"] == [-3, 1]
    secondary = result["secondary_A_C"]
    assert secondary["gates"] == {"acquisition": "PASS", "checker": "FAIL"}
    assert secondary["counts"]["checker"]["different_repaired"] == 1
    assert secondary["counts"]["checker"]["paired_exact_delta_bounds"] == [-2, 2]
    assert secondary["paired_exact_delta_output_aware_bounds"] == [-1, 1]
    assert [row["agreement"] for row in result["by_title"][0]["rows"]] == [
        "both",
        "A/C only",
        "neither",
        "neither",
    ]
    assert result["by_title"][0]["rows"][3]["status"] == "reader_disagreement"


@pytest.mark.parametrize(
    "index,status,text", [(4, "read", "North Lawn"), (5, "read", "North Lane")]
)
def test_wrong_control_prevents_all_secondary_confirmations(
    tmp_path, index, status, text
):
    primary, reader, pack = planted(tmp_path)
    reader["rows"][index].update(status=status, reading=text)
    result = crops.run(tmp_path, encode(primary), encode(reader), pack)
    assert result["diagnostic_gate"] == "FAIL"
    checker = result["secondary_A_C"]["counts"]["checker"]
    assert checker["unresolved"] == 4
    assert checker["different_repaired"] == 0
    assert checker["repair_rate"] is None
    assert result["primary_A_B"]["counts"] == primary["counts"]


def test_rejects_omissions_bad_zip_hash_and_old_primary_frame(tmp_path):
    primary, reader, pack = planted(tmp_path)
    with pytest.raises(ValueError, match="Complete"):
        crops.run(
            tmp_path,
            encode(primary),
            encode({**reader, "rows": reader["rows"][1:]}),
            pack,
        )
    reader["rows"][0]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="fingerprint"):
        crops.run(tmp_path, encode(primary), encode(reader), pack)
    primary, reader, pack = planted(tmp_path)
    primary["bindings"]["frame_sha256_lf"] = "0" * 64
    with pytest.raises(ValueError, match="reserved frame"):
        crops.run(tmp_path, encode(primary), encode(reader), pack)


def test_empty_denominators_and_changed_pending_bounds():
    result = crops.comparison([])
    assert result["counts"]["checker"]["repair_rate"] is None
    assert result["counts"]["checker"]["harm_rate"] is None
    assert result["paired_exact_delta_output_aware_bounds"] == [0, 0]
