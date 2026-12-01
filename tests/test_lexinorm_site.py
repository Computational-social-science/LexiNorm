import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_lexinorm_site", ROOT / "scripts/build_site.py"
)
site = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(site)


@pytest.fixture
def checkout(tmp_path):
    for relative in (
        *site.DOWNLOADS[1:],
        Path("site/page.html"),
        Path("site/site.css"),
    ):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / relative).read_bytes())
    plan = "# LexiNorm\n\n"
    for heading in site.SECTIONS:
        plan += f"## {heading}\n\nSample research & evidence.\n\n"
    (tmp_path / site.PLAN).write_text(plan, encoding="utf-8")
    return tmp_path


def test_build_links_and_stale_check(checkout):
    assert site.pages(checkout) == site.pages(checkout)
    site.build(checkout)
    site.build(checkout, check=True)
    output = checkout / site.OUTPUT
    assert {p.relative_to(output) for p in output.rglob("*") if p.is_file()} == (
        {Path("index.html"), Path("dashboard.html"), Path("site.css")}
        | {Path("evidence") / path for path in site.DOWNLOADS}
    )
    for name in ("index.html", "dashboard.html"):
        page = (output / name).read_text(encoding="utf-8")
        assert "Sample research &amp; evidence." in page
        assert "14/108" in page and "7/108" in page and "0/28" in page
        assert 'class="status fail">FAIL' in page
        for link in re.findall(r'(?:href|src)="([^"]+)"', page):
            if link.startswith("#"):
                assert f'id="{link[1:]}"' in page
            else:
                assert ":" not in link and (output / link).is_file()
    (output / "index.html").write_text("stale")
    with pytest.raises(ValueError, match="stale"):
        site.build(checkout, check=True)


@pytest.mark.parametrize("status", ["PASS", "INDETERMINATE"])
def test_pages_derive_verdict_from_evidence(checkout, status):
    results_path = checkout / site.RESULTS
    result = json.loads(results_path.read_bytes())
    for row in result["records"]:
        row["new"] = row["old"].copy()
    if status == "INDETERMINATE":
        result["records"][0]["new"] = None
    result.update(site.tally(result["records"]))
    results_path.write_text(json.dumps(result), encoding="utf-8")
    pages = site.pages(checkout)
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert f'class="status {status.lower()}">{status}' in page


def test_bad_evidence_fails_before_rendering(checkout):
    results_path = checkout / site.RESULTS
    result = json.loads(results_path.read_bytes())
    result["status"] = "PASS"
    results_path.write_text(json.dumps(result), encoding="utf-8")
    with pytest.raises(ValueError, match="case outcomes"):
        site.build(checkout)
    assert not (checkout / site.OUTPUT).exists()
    results_path.unlink()
    with pytest.raises(FileNotFoundError):
        site.build(checkout)


def test_join_record_updates_both_pages_and_rejects_bad_gate(checkout):
    for path in site.JOIN_DOWNLOADS:
        (checkout / path).write_bytes((ROOT / path).read_bytes())
    pages = site.pages(checkout)
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert "Independent English join gate" in page
        assert "19/72" in page and "2/48" in page
        assert "Candidate merge references reachable 2/24" in page
        assert "Exact splits 0/24" in page
        assert 'class="status fail">FAIL' in page
    assert "holbrook-migration-v2" in pages[Path("dashboard.html")].decode()
    bad = json.loads((checkout / site.JOIN_RESULT).read_bytes())
    bad["gates"]["boundary_exact"] = True
    (checkout / site.JOIN_RESULT).write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="Join evidence field gates"):
        site.pages(checkout)
