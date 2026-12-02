import importlib.util
import json
import re
from hashlib import sha256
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
        site.EXPLORER_TEMPLATE,
        *(Path("site") / asset for asset in site.ASSETS),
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
        {
            Path("index.html"),
            Path("dashboard.html"),
            *site.ASSETS,
        }
        | {Path("evidence") / path for path in site.DOWNLOADS}
    )
    for name in ("index.html", "dashboard.html"):
        page = (output / name).read_text(encoding="utf-8")
        assert "Sample research &amp; evidence." in page
        if name == "index.html":
            assert 'class="hero"' in page
            assert 'src="monitor.js"' not in page
            assert 'src="replay-explorer.js"' not in page
            assert "0<small>/28</small>" in page
            assert 'class="bar old" style="width:7.143%"' in page
        else:
            assert 'class="metrics"' in page
            assert 'class="section-nav"' in page
            assert 'id="pipeline"' in page and 'src="monitor.js"' in page
            assert 'id="replay-fallback"' in page and 'src="replay-explorer.js"' in page
            assert set(re.findall(r'data-check="([^"]+)"', page)) == {
                "dictionaries",
                "engine",
                "controls",
                "science",
                "site",
                "recovery",
            }
            assert "14/108" in page and "7/108" in page and "0/28" in page
        assert 'class="status fail">FAIL' in page
        for link in re.findall(r'(?:href|src)="([^"]+)"', page):
            if link.startswith("#"):
                assert f'id="{link[1:]}"' in page
            elif link == "http://127.0.0.1:8783/dashboard.html":
                assert name == "dashboard.html"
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


def test_memory_status_appears_on_both_pages(checkout):
    links = (site.SIM_FEASIBILITY, site.SIM_SOURCE, site.SIM_SELECTION)
    evidence = (*links, site.SIM_SEED, site.SIM_PLAN, site.SIM_CLI)
    for path in evidence:
        (checkout / path).write_text("# Evidence\n", encoding="utf-8")
    pages = site.pages(checkout)
    assert all(Path("evidence") / path in pages for path in evidence)
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert 'id="policy-memory"' in page
        assert "0 completed matched memory comparisons" in page
        assert "remains unmeasured" in page
        assert "prevented 1 of 2 known false splits and retained all 7" in page
        assert "446 source-disjoint ACL test lines" in page
        assert "gained 116 exact lines and lost 0 versus combined" in page
        assert "gained 3 and lost 4 versus unchanged input" in page
        for path in links:
            assert f'href="evidence/{path.as_posix()}"' in page


def test_ranked_gap_panels_use_valid_results_and_flag_missing_or_inconsistent(checkout):
    for path in (site.RANKED_GAP_PROTOCOL, site.RANKED_GAP_REPORT):
        (checkout / path).write_text("# Evidence\n", encoding="utf-8")
    pages = site.pages(checkout)
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert "ACL development results are unavailable" in page
        assert "ICDAR English transfer results are unavailable" in page
        assert f'href="evidence/{site.RANKED_GAP_REPORT.as_posix()}"' in page
    assert Path("evidence") / site.RANKED_GAP_REPORT in pages

    pooled = {
        "budget": {"requested": 136, "filled": 136, "applied": 37},
        "outcomes": {"wrong_reachable": 5, "actual_exact": 299},
        "vs_unchanged": {"gains": 4, "losses": 2},
    }
    development = {
        "version": "lexinorm-ranked-gaps-verified-v1",
        "sides": {
            "corrupt": {
                "rows": 500,
                "source_files": 478,
                "initially_wrong": 203,
                "initially_right": 297,
                "historical": {"raw_candidates": 136, "wrong_reachable": 3},
                "arms": {"pooled": pooled},
            }
        },
    }
    icdar = {
        "version": 1,
        "status": "refuted",
        "reserved_members": 48,
        "verified_members": 48,
        "scored_members": 48,
        "eligible_subset_totals": {
            "insert_space": {
                "gaps": 17,
                "scorable": 17,
                "initial_errors": 2,
                "gains": 1,
                "losses": 2,
            },
            "delete_space": {
                "gaps": 10,
                "scorable": 8,
                "initial_errors": 3,
                "gains": 1,
                "losses": 3,
            },
        },
        "gains": 2,
        "losses": 5,
        "initial_errors": 5,
        "member_net_counts": {
            "indeterminate": 0,
            "positive": 1,
            "tied": 44,
            "negative": 3,
        },
    }
    paths = (site.RANKED_GAP_DEVELOPMENT, site.RANKED_GAP_ICDAR)
    for path, result in zip(paths, (development, icdar), strict=True):
        (checkout / path).write_text(json.dumps(result), encoding="utf-8")
    pages = site.pages(checkout)
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert "could repair 5 of 203 initially inexact lines" in page
        assert "37 edits, with 4 exact-line gains and 2 losses" in page
        assert "scored 48 of 48 reserved members" in page
        assert "25 scorable aligned gaps (5 initially wrong)" in page
        assert "repaired 2 gaps and broke 5 previously correct gaps" in page
        assert "prediction of more gains than losses was refuted" in page
        for path in paths:
            assert f'href="evidence/{path.as_posix()}"' in page
            assert Path("evidence") / path in pages

    pooled["outcomes"]["actual_exact"] = 300
    (checkout / paths[0]).write_text(json.dumps(development), encoding="utf-8")
    (checkout / paths[1]).write_bytes(b"{\xff}")
    pages = site.pages(checkout)
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert "ACL development results could not be verified for display" in page
        assert (
            "ICDAR English transfer results could not be verified for display" in page
        )
        assert "37 edits" not in page and "25 scorable aligned gaps" not in page
    assert all(Path("evidence") / path not in pages for path in paths)


def test_software_context_comparison_rejects_inconsistent_verdict(checkout):
    primary_unique = {"preserved_closed": 0, "retained_split_exact": 7}
    full_unique = {"typo_exact": 23, "clean_changed": 18}
    unchanged = {"candidate_only": 0, "unique_only": 0}
    software = {
        "version": "lexinorm-software-context-development-v1",
        "replay": {
            "baseline_parity": {"checked": 72, "mismatch_ids": []},
            "primary": {"unique": primary_unique, "candidate": primary_unique},
            "full": {"unique": full_unique, "candidate": full_unique},
            "paired": dict.fromkeys(full_unique, unchanged),
            "corpus": {"input_documents": 700, "unique_documents": 699},
            "query_count": 20,
            "vetoes": 0,
            "status": "FAIL",
            "term": {
                "primary": {"preserved_closed": 1, "retained_split_exact": 7},
                "full": {"typo_exact": 23, "clean_changed": 17},
                "paired": {
                    "typo_exact": unchanged,
                    "clean_changed": {"candidate_only": 0, "unique_only": 1},
                },
                "vetoes": 1,
                "status": "PASS",
            },
        },
        "verification": {
            "anchored": {
                "scored_cases": 72,
                "queries": 20,
                "vetoed": 0,
                "unique_documents": 699,
                "input_documents": 700,
            },
            "term": {"scored_cases": 72, "vetoed": 1, "document_count": 699},
            "anchored_veto_subset_verified": True,
            "matched_ordered_proposals": 20,
            "paired_case_ids": {
                "anchored": dict.fromkeys(
                    full_unique, {"candidate_only": [], "unique_only": []}
                ),
                "term": {
                    "typo_exact": {"candidate_only": [], "unique_only": []},
                    "clean_changed": {"candidate_only": [], "unique_only": ["a"]},
                },
            },
        },
    }
    result = checkout / site.SOFTWARE_CONTEXT_RESULT
    result.write_text(json.dumps(software), encoding="utf-8")
    pages = site.pages(checkout)
    assert Path("evidence") / site.SOFTWARE_CONTEXT_RESULT not in pages
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert "Software-document development check" in page
        assert "699 distinct documents" in page
        assert "<td>17/72</td>" in page
        assert f"{site.GITHUB_BLOB}{site.SOFTWARE_CONTEXT_RESULT.as_posix()}" in page
    software["replay"]["term"]["status"] = "FAIL"
    result.write_text(json.dumps(software), encoding="utf-8")
    with pytest.raises(ValueError, match="development gate"):
        site.pages(checkout)


def test_acl_ocr_panel_validates_paired_counts(checkout):
    scores = {
        "rows": 500,
        "source_files": 478,
        "totals": dict.fromkeys(
            ("unchanged", "unique", "candidate", "term"),
            {
                "typo_exact": 80,
                "clean_changed": 0,
                "typo_nonspace_changed": 0,
                "clean_nonspace_changed": 0,
            },
        ),
        "paired_vs_unique": {
            key: {
                f"{side}_{field}": 0
                for side in ("corrupt", "clean")
                for field in (
                    "exact_gained",
                    "exact_lost",
                    "outputs_differ",
                    "source_files_differ",
                )
            }
            for key in ("candidate", "term")
        },
    }
    acl = {
        "version": "lexinorm-acl-software-verified-v1",
        "assessment": {"scores": scores},
        "verification": {
            "rows": 500,
            "source_files": 478,
            "arm_outputs": 3000,
            "verified_pairs": 2,
            "input_transition": {
                "unique": {
                    "initially_exact_stayed_exact": 77,
                    "initially_exact_lost": 3,
                    "initially_wrong_became_exact": 3,
                    "initially_wrong_stayed_wrong": 417,
                }
            },
        },
    }
    result = checkout / site.ACL_SOFTWARE_RESULT
    result.write_text(json.dumps(acl), encoding="utf-8")
    pages = site.pages(checkout)
    assert Path("evidence") / site.ACL_SOFTWARE_RESULT not in pages
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert "ACL OCR development assessment" in page
        assert "500 published OCR sequences from 478 source files" in page
        assert "restored 3 of 420" in page
        assert "<td>80/500</td>" in page
        assert f"{site.GITHUB_BLOB}{site.ACL_SOFTWARE_RESULT.as_posix()}" in page
    acl["verification"]["input_transition"]["unique"]["initially_exact_lost"] += 1
    with pytest.raises(ValueError, match="input transitions"):
        site.acl_software_panel(json.dumps(acl))
    acl["verification"]["input_transition"]["unique"]["initially_exact_lost"] -= 1
    scores["paired_vs_unique"]["term"]["corrupt_exact_gained"] = 1
    result.write_text(json.dumps(acl), encoding="utf-8")
    with pytest.raises(ValueError, match="ACL OCR paired counts"):
        site.pages(checkout)


def test_acl_spacing_factorial_separates_development_and_source_disjoint_test(checkout):
    def scores(rows, files, exact, combined, unchanged):
        return {
            "rows": rows,
            "source_files": files,
            "totals": {
                "corrupt": {
                    arm: {"exact": count}
                    for arm, count in zip(
                        ("noop", "spelling", "boundary", "combined"), exact, strict=True
                    )
                }
            },
            "pairs": {
                "corrupt": {
                    "boundary_vs_combined": {
                        "gained": combined[0],
                        "lost": combined[1],
                    },
                    "noop_vs_boundary": {"gained": unchanged[1], "lost": unchanged[0]},
                }
            },
        }

    development = {
        "version": "lexinorm-spacing-factorial-verified-v1",
        "combined_equals_prior_unique": True,
        "reservation_sha256_lf": "a" * 64,
        "trace_sha256": "b" * 64,
        **scores(500, 478, (9, 3, 10, 4), (7, 1), (2, 1)),
    }
    development["totals"]["clean"] = {"boundary": {"exact": 460}}
    development["totals"]["corrupt"]["boundary"]["initially_inexact_repaired"] = 2
    directions = {
        "boundary_vs_combined": {
            "gains": 8,
            "losses": 1,
            "net": 7,
            "direction": "supported",
        },
        "boundary_vs_noop": {
            "gains": 1,
            "losses": 2,
            "net": -1,
            "direction": "refuted",
        },
    }
    test = {
        "version": "lexinorm-acl-test-factorial-v1",
        "partitions": {
            "source_disjoint": {
                "rows": 23,
                "source_files": 21,
                "scores": scores(23, 21, (12, 2, 11, 4), (8, 1), (1, 2)),
                "directional_comparisons": directions,
            }
        },
    }
    (checkout / site.SPACING_DEVELOPMENT).write_text(json.dumps(development))
    (checkout / site.SPACING_TEST).write_text(json.dumps(test))
    (checkout / site.SPACING_REPORT).write_text("# Registered results\n")
    pages = site.pages(checkout)
    assert Path("evidence") / site.SPACING_DEVELOPMENT in pages
    assert Path("evidence") / site.SPACING_TEST in pages
    for filename in ("index.html", "dashboard.html"):
        page = pages[Path(filename)].decode()
        assert "23 lines from the authors’ test split across 21 source files" in page
        assert "10/500</td><td>11/23" in page
        assert "8 gains and 1 loss versus Combined (net +7)" in page
        assert "1 gain and 2 losses versus Unchanged (net -1)" in page
        assert f'href="evidence/{site.SPACING_REPORT.as_posix()}"' in page
        assert "Where spacing repairs were lost in development" not in page

    wrong = {
        "rows": 491,
        "unreachable_raw": 485,
        "lost_at_arbitration": 2,
        "lost_at_application": 2,
        "actual_repairs": 2,
        "actual_exact": 2,
        "raw_reachable": 6,
        "selected_reachable": 4,
    }
    ceiling = {
        "version": "lexinorm-candidate-ceiling-verified-v1",
        "reservation_sha256_lf": development["reservation_sha256_lf"],
        "prior_trace_sha256": development["trace_sha256"],
        "rows": 500,
        "source_files": 478,
        "counts_by_input_side": {
            "corrupt": {"initially_wrong": wrong},
            "clean": {
                "all": {"rows": 500, "initially_exact": 500, "actual_exact": 460}
            },
        },
    }
    (checkout / site.CEILING_RESULT).write_text(json.dumps(ceiling))
    (checkout / site.CEILING_REPORT).write_text("# Candidate ceiling report\n")
    pages = site.pages(checkout)
    assert Path("evidence") / site.CEILING_RESULT in pages
    assert Path("evidence") / site.CEILING_REPORT in pages
    for filename in ("index.html", "dashboard.html"):
        page = pages[Path(filename)].decode()
        spacing = page.split('id="ocr-spacing"', 1)[1].split("</section>", 1)[0]
        assert (
            "The boundary-only arm repaired 2 of 491 initially inexact lines" in spacing
        )
        assert "kept 460 of 500 clean reference inputs intact" in spacing
        assert "recover 6 of 491 lines from all proposals and 4 of 491" in spacing
        assert "U · Unreachable from all proposals</th><td>485</td>" in spacing
        assert f'href="evidence/{site.CEILING_REPORT.as_posix()}"' in spacing

    wrong["selected_reachable"] = 5
    (checkout / site.CEILING_RESULT).write_text(json.dumps(ceiling))
    with pytest.raises(ValueError, match="Candidate ceiling counts disagree"):
        site.pages(checkout)
    wrong["selected_reachable"] = 4
    ceiling["prior_trace_sha256"] = "c" * 64
    (checkout / site.CEILING_RESULT).write_text(json.dumps(ceiling))
    with pytest.raises(ValueError, match="ACL development partition"):
        site.pages(checkout)
    ceiling["prior_trace_sha256"] = development["trace_sha256"]
    (checkout / site.CEILING_RESULT).write_text(json.dumps(ceiling))

    directions["boundary_vs_noop"]["net"] = 1
    (checkout / site.SPACING_TEST).write_text(json.dumps(test))
    with pytest.raises(ValueError, match="ACL spacing test directional"):
        site.pages(checkout)


def test_context_development_is_optional_and_threshold_checked(checkout):
    result = {
        "version": "lexinorm-context-development-v1",
        "replay": {
            "status": "PASS",
            "primary": {
                "closed_ids": ["a", "b"],
                "unique": {"preserved_closed": 0, "retained_split_exact": 7},
                "candidate": {"preserved_closed": 1, "retained_split_exact": 7},
            },
            "query_count": 3,
            "vetoes": 1,
            "baseline_parity": {"checked": 72, "mismatch_ids": []},
        },
        "verification": {
            "queries": 3,
            "count_cells": 12,
            "vetoed": 1,
            "scored_cases": 72,
            "unique_documents": 164,
            "posthoc_closed_token_coverage": [
                {"id": "a", "closed_token_documents": 3},
                {"id": "b", "closed_token_documents": 0},
            ],
        },
    }
    (checkout / site.CONTEXT_RESULT).write_text(json.dumps(result), encoding="utf-8")
    (checkout / site.CONTEXT_REPORT).write_text(
        "Development protocol", encoding="utf-8"
    )
    pages = site.pages(checkout)
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert "Context-veto development check" in page
        assert "Development result only; it does not promote the policy." in page
        assert "two known closed forms and seven prior repairs" in page
        assert "3 queries, 12 count cells, 1 vetoed, 72 scored cases" in page
        assert f"evidence/{site.CONTEXT_RESULT.as_posix()}" in page
        assert f"evidence/{site.CONTEXT_REPORT.as_posix()}" in page
    assert Path("evidence") / site.CONTEXT_RESULT in pages
    result["replay"]["primary"]["candidate"]["preserved_closed"] = 0
    result["replay"]["status"] = "FAIL"
    result["verification"]["posthoc_closed_token_coverage"][0][
        "closed_token_documents"
    ] = 0
    assert (
        "neither known closed form occurred in the 164 development documents"
        in site.context_panel(site.context_development(json.dumps(result)))
    )
    result["verification"]["scored_cases"] = 9
    with pytest.raises(ValueError, match="verification totals"):
        site.context_development(json.dumps(result))
    result["verification"]["scored_cases"] = 72
    result["replay"]["status"] = "PASS"
    result["replay"]["primary"]["candidate"]["retained_split_exact"] = 6
    (checkout / site.CONTEXT_RESULT).write_text(json.dumps(result), encoding="utf-8")
    with pytest.raises(ValueError, match="registered threshold"):
        site.pages(checkout)


@pytest.mark.parametrize("rfc_vetoes", (0, 1))
def test_context_comparison_uses_verified_proposals_on_both_pages(checkout, rfc_vetoes):
    def verified_result(version, documents, vetoes):
        baseline = {"preserved_closed": 0, "retained_split_exact": 7}
        doc_counts = {"input_documents": documents, "unique_documents": documents}
        return {
            "version": version,
            "replay": {
                "status": "PASS" if vetoes else "FAIL",
                "primary": {
                    "closed_ids": ["a", "b"],
                    "split_ids": list("cdefghi"),
                    "unique": baseline,
                    "candidate": {**baseline, "preserved_closed": vetoes},
                },
                "corpus": doc_counts,
                "query_count": 20,
                "vetoes": vetoes,
                "baseline_parity": {"checked": 72, "mismatch_ids": []},
            },
            "verification": {
                "queries": 20,
                "count_cells": 64,
                "vetoed": vetoes,
                "scored_cases": 72,
                **doc_counts,
            },
        }

    first = verified_result("lexinorm-context-development-v1", 164, 0)
    rfc = verified_result(site.RFC_CONTEXT_VERSION, 988, rfc_vetoes)
    rfc["matched_ordered_proposals"] = 20
    rfc["exact_split_inputs"] = {
        "cases": 7,
        "eligible_cases": 7,
        "eligible_proposals": 7,
        "vetoed_proposals": 0,
    }
    (checkout / site.CONTEXT_RESULT).write_text(json.dumps(first), encoding="utf-8")
    (checkout / site.CONTEXT_REPORT).write_text("Original protocol", encoding="utf-8")
    rfc_path = checkout / site.RFC_CONTEXT_RESULT
    rfc_path.write_text(json.dumps(rfc), encoding="utf-8")
    pages = site.pages(checkout)

    for filename in ("index.html", "dashboard.html"):
        page = pages[Path(filename)].decode()
        assert page.count("Context-veto development check") == 1
        assert "The prospective acceptance test is separate." in page
        assert "Django and Kubernetes</th><td>164</td>" in page
        assert f"RFC Editor</th><td>988</td><td>{rfc_vetoes}<small>/2</small>" in page
        assert f"{rfc_vetoes}<small>/20</small>" in page
        assert ("Neither corpus triggered a veto" in page) == (rfc_vetoes == 0)
        assert f"{site.GITHUB_BLOB}{site.RFC_CONTEXT_RESULT.as_posix()}" in page
        assert f"{site.GITHUB_BLOB}{site.RFC_CONTEXT_PROTOCOL.as_posix()}" in page
    assert Path("evidence") / site.RFC_CONTEXT_RESULT not in pages

    rfc["matched_ordered_proposals"] = 19
    rfc_path.write_text(json.dumps(rfc), encoding="utf-8")
    with pytest.raises(ValueError, match="matched context comparison"):
        site.pages(checkout)


def test_join_record_updates_both_pages_and_rejects_bad_gate(checkout):
    for path in site.JOIN_DOWNLOADS:
        (checkout / path).write_bytes((ROOT / path).read_bytes())
    pages = site.pages(checkout)
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert "Independent English join gate" in page
        if name == "index.html":
            assert "2<small>/48</small>" in page
        else:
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


def test_progress_updates_both_pages_without_an_outcome(checkout):
    work_path = checkout / site.BOUNDARY_WORK
    work = {
        "version": "lexinorm-boundary-v2",
        "milestones": [
            {"label": "Frozen", "state": "COMPLETE", "summary": "Cases locked."}
        ],
        "next": "Review <held-out> labels.",
    }
    work_path.write_text(json.dumps(work), encoding="utf-8")
    for name in ("index.html", "dashboard.html"):
        assert (
            "Review &lt;held-out&gt; labels."
            in site.pages(checkout)[Path(name)].decode()
        )
    site.build(checkout)
    work["milestones"][0]["state"] = "IN_PROGRESS"
    work_path.write_text(json.dumps(work), encoding="utf-8")
    with pytest.raises(ValueError, match="stale"):
        site.build(checkout, check=True)
    site.build(checkout)
    assert "In progress" in (checkout / site.OUTPUT / "index.html").read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize("status", ["PASS", "FAIL", "INDETERMINATE"])
def test_boundary_record_drives_latest_gate_and_detects_inconsistency(checkout, status):
    corrected = {"typo_exact": True, "clean_changed": False}
    untouched = dict(corrected, typo_exact=False)
    split_candidate = corrected if status != "FAIL" else untouched
    if status == "INDETERMINATE":
        split_candidate = None
    rows = [
        dict(
            id="m",
            kind="merge",
            historical=untouched,
            lightweight=untouched,
            join=corrected,
            candidate=corrected,
            reference_reachable=True,
        ),
        dict(
            id="o",
            kind="ordinary",
            historical=corrected,
            lightweight=corrected,
            join=corrected,
            candidate=corrected,
        ),
        dict(
            id="s",
            kind="split",
            historical=corrected,
            lightweight=untouched,
            join=untouched,
            candidate=split_candidate,
            reference_reachable=True,
        ),
    ]
    hit = int(status == "PASS")
    record = {
        "records": rows,
        "sample": dict.fromkeys(site.JOIN_KINDS, 1),
        "version": "test-boundary",
        "recorded_date": "2026-12-01",
        "incumbent_commit": "a" * 40,
        "candidate_commit": "b" * 40,
        "baseline": {"commit": "c" * 40},
        "status": status,
        "problems": (
            [{"id": "s", "arm": "candidate", "reason": "missing"}]
            if status == "INDETERMINATE"
            else []
        ),
        "reachable_by_kind": {"merge": 1, "split": 1},
        "gates": {
            "typo_exact": True,
            "boundary_exact": True,
            "clean_changed": True,
            "split_exact": bool(hit),
            "merge_exact": True,
        },
        "counts_by_kind": {
            "ordinary": dict.fromkeys(site.BOUNDARY_ARMS, 1),
            "merge": {"historical": 0, "lightweight": 0, "join": 1, "candidate": 1},
            "split": {"historical": 1, "lightweight": 0, "join": 0, "candidate": hit},
        },
        "counts": {
            arm: {
                "typo_exact": 1 + boundary,
                "boundary_exact": boundary,
                "clean_changed": 0,
            }
            for arm, boundary in zip(site.BOUNDARY_ARMS, (1, 0, 1, 1 + hit))
        },
    }
    for path in site.BOUNDARY_DOWNLOADS:
        (checkout / path).write_text("fixture", encoding="utf-8")
    result_path = checkout / site.BOUNDARY_RESULT
    result_path.write_text(json.dumps(record), encoding="utf-8")
    pages = site.pages(checkout)
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert "Independent English boundary gate" in page
        assert f'class="status {status.lower()}">{status}' in page
        if name == "dashboard.html":
            assert "Merge references reachable 1/1" in page
    assert "holbrook-migration-v2" in pages[Path("dashboard.html")].decode()
    record["counts"]["candidate"]["typo_exact"] = 23
    result_path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="counts"):
        site.pages(checkout)


def test_full_site_keeps_frozen_gate_and_prospective_intake_distinct():
    pages = site.pages(ROOT)
    index = pages[Path("index.html")].decode()
    dashboard = pages[Path("dashboard.html")].decode()
    intake = json.loads((ROOT / site.INTAKE_STATUS).read_bytes())["counts"]
    for label, field, quota in (
        ("Screened KEEP/SPLIT pairs", "keep_split_screened", 24),
        ("Source-screened natural MERGE cases", "merge_eligible", 24),
        ("Human-adjudicated cases", "human_adjudicated", 72),
    ):
        statistic = f"<dt>{label}</dt><dd>{intake[field]}<small>/{quota}</small>"
        assert statistic in index and statistic in dashboard
    risk = index.split('data-metric="clean_changed"', 1)[1].split("</ul>", 1)[0]
    assert "Lightweight" in risk and "Historical" not in risk
    assert "16<small>/72</small>" in risk and "18<small>/72</small>" in risk
    assert "4<small>/48</small>" in index and "8<small>/48</small>" in index
    assert re.search(
        r'Recorded scientific gate</span>[^<]*<strong class="status fail"', dashboard
    )
    assert (
        'Prospective reference intake <strong class="status indeterminate">'
        in dashboard
    )
    assert dashboard.index('id="pipeline"') < dashboard.index('id="comparison"')
    assert 'href="dashboard.html#evidence-gaps"' in index
    for path in (site.COMPOUND_RESULT, site.PAIRED_PROTOCOL, site.DICTIONARY_REPLAY):
        assert Path("evidence") / path in pages


def test_completed_source_screening_keeps_human_review_open(checkout):
    data = json.loads((ROOT / site.INTAKE_STATUS).read_bytes())
    data.update(recorded_on="2026-12-02", status="INDETERMINATE")
    data["packet"]["version"] = 4
    data["counts"].update(merge_eligible=24, human_adjudicated=0)
    data["source_terms"] = {"complete": 70, "declaration_only": 1, "unresolved": 1}
    status_path = checkout / site.INTAKE_STATUS
    status_path.write_text(json.dumps(data), encoding="utf-8")
    links = (site.INTAKE_V4_REPORT, site.INTAKE_EXTENSION)
    for path in links:
        (checkout / path).write_text("Public intake evidence", encoding="utf-8")
    pages = site.pages(checkout)
    for name in ("index.html", "dashboard.html"):
        page = pages[Path(name)].decode()
        assert "Source screening reached the planned quotas." in page
        assert "Complete two independent human judgments per case" in page
        assert "<dt>Human-adjudicated cases</dt><dd>0<small>/72</small>" in page
        assert "complete evidence for 70/72 cases" in page
        assert "Cases with a declaration only (1) and unresolved cases (1)" in page
        for path in links:
            assert f'href="evidence/{path.as_posix()}"' in page
            assert (Path("evidence") / path) in pages
    data["source_terms"]["complete"] = 71
    status_path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid source reuse terms counts"):
        site.pages(checkout)
    del data["source_terms"]
    data["counts"]["merge_eligible"] = 6
    status_path.write_text(json.dumps(data), encoding="utf-8")
    partial = site.pages(checkout)[Path("dashboard.html")].decode()
    assert "Fill the planned strata" in partial
    assert "complete evidence for" not in partial


def test_v5_intake_and_commit_oracle_report_separate_evidence(checkout):
    data = json.loads((ROOT / site.INTAKE_STATUS).read_bytes())
    data["packet"]["version"] = 5
    data["counts"].update(merge_eligible=24, human_adjudicated=0)
    data["source_terms"] = {"complete": 72, "declaration_only": 0, "unresolved": 0}
    public_paths = (
        site.INTAKE_V4_REPORT,
        site.INTAKE_V5_REPORT,
        site.COMMIT_ORACLE_PROTOCOL,
        site.COMMIT_ORACLE_REPORT,
        site.PROBLEM_SETUP,
        site.SILVER_PROTOCOL,
    )
    for path in public_paths:
        (checkout / path).write_text("Public evidence", encoding="utf-8")
    (checkout / site.INTAKE_STATUS).write_text(json.dumps(data), encoding="utf-8")
    reports = (Path("index.html"), Path("dashboard.html"))
    missing = site.pages(checkout)
    for name in reports:
        assert "Acquisition counts are unavailable." in missing[name].decode()
    result = checkout / site.COMMIT_ORACLE_RESULT
    cohort = dict(
        available_repositories=7,
        atomic_commits=8,
        surviving_repairs=3,
        tested_push_repairs=0,
    )
    result.write_text(json.dumps({"cohort": cohort}), encoding="utf-8")
    pages = site.pages(checkout)
    for name in reports:
        page = pages[name].decode()
        assert "complete evidence for 72/72 cases" in page
        assert "declaration only (0)" not in page
        assert "development-source overlaps" in page
        assert "Version 4 intake history" in page
        assert "<dt>Human-adjudicated cases</dt><dd>0<small>/72</small>" in page
        assert "<dt>Atomic space-edit commits</dt><dd>8</dd>" in page
        assert "<dt>Repairs that survived</dt><dd>3</dd>" in page
        assert "on the exact push</dt><dd>0</dd>" in page
        assert '<section class="panel study-roadmap" id="problem-setup">' in page
        assert all(f"SG{i} ·" in page for i in range(1, 5))
        for path in (*public_paths, site.COMMIT_ORACLE_RESULT):
            assert f'href="evidence/{path.as_posix()}"' in page
    cohort["tested_push_repairs"] = 4
    assert 'href="#problem-setup"' in pages[reports[1]].decode()
    result.write_text(json.dumps({"cohort": cohort}), encoding="utf-8")
    assert (
        "Acquisition counts could not be verified for display."
        in site.pages(checkout)[reports[0]].decode()
    )


def test_problem_setup_requires_spec_and_links_only_present_project_records(checkout):
    names = (Path("index.html"), Path("dashboard.html"))
    assert all(
        'id="problem-setup"' not in site.pages(checkout)[name].decode()
        for name in names
    )
    (checkout / site.PROBLEM_SETUP).write_text(
        "Problem specification", encoding="utf-8"
    )
    (checkout / site.CLEAN_CENSUS_REPORT).write_text(
        "Verified census", encoding="utf-8"
    )
    pages = site.pages(checkout)
    for name in names:
        page = pages[name].decode()
        section = page.split('id="problem-setup">', 1)[1].split("</section>", 1)[0]
        assert '<ol class="problem-path">' in section
        assert section.count("<li>") == 6
        assert section.count("<dt>Observed input and withheld reference</dt>") == 4
        assert section.count("<dt>Current evidence</dt>") == 4
        assert section.count("<dt>Test that can refute the claim</dt>") == 4
        assert "Work through a two-edit example" in section
        assert "Reveal the reference and score the output" in section
        assert f'href="evidence/{site.CLEAN_CENSUS_REPORT.as_posix()}"' in section
        assert Path("evidence") / site.CLEAN_CENSUS_REPORT in pages
        assert "missed its clean-passage target" in section
        assert site.CEILING_REPORT.as_posix() not in section
        assert "AjMC source audit" not in section


def test_edition_context_requires_matching_witness_on_both_pages():
    pages = site.pages(ROOT)
    for name in ("index.html", "dashboard.html"):
        section = (
            pages[Path(name)]
            .decode()
            .split('id="edition-context"', 1)[1]
            .split("</section>", 1)[0]
        )
        assert "Same-edition combined" in section and "Other-edition context" in section
        assert (
            "1/96" in section
            and "9/96 · 10 edits" in section
            and "34/96 · 36 edits" in section
        )
        assert "3 editions lacked an eligible paragraph" in section
        assert "Veto <strong>FAIL</strong>" in section
        assert 'aria-label="Same-edition comparison"' in section
        assert all(
            f"evidence/{target.as_posix()}" in section
            for target in (
                site.EDITION_CONTEXT_RESULT,
                site.EDITION_CONTEXT_VERIFICATION,
                site.EDITION_CONTEXT_PROTOCOL,
            )
        )
    sources = {
        path: (ROOT / path).read_bytes()
        for path in (
            site.CLEAN_CENSUS_RESULT,
            site.EDITION_CONTEXT_RESULT,
            site.EDITION_CONTEXT_VERIFICATION,
        )
    }
    audit = json.loads(sources[site.EDITION_CONTEXT_VERIFICATION])
    audit["private_witness_sha256"] = "0" * 64
    sources[site.EDITION_CONTEXT_VERIFICATION] = json.dumps(audit).encode()
    for available in (
        sources,
        {
            site.EDITION_CONTEXT_RESULT: (
                ROOT / site.EDITION_CONTEXT_RESULT
            ).read_bytes()
        },
    ):
        rejected = site.edition_context_panel(available)
        assert "Verified same-edition outcomes are unavailable." in rejected
        assert "<table>" not in rejected
        assert site.EDITION_CONTEXT_RESULT not in available


def test_setup_attrition_rejects_impossible_blind_repair_count():
    dashboard = site.pages(ROOT)[Path("dashboard.html")].decode()
    assert dashboard.count('id="repair-attrition"') == 1
    record = json.loads((ROOT / site.RANKED_GAP_DEVELOPMENT).read_bytes())
    record["sides"]["corrupt"]["arms"]["pooled"]["outcomes"]["wrong_reachable"] = 0
    with pytest.raises(ValueError, match="nested exact-repair"):
        site.setup_attrition(record, "unused")


def test_natural_spacing_rejects_missing_stale_or_mismatched_outcomes():
    assert site.natural_spacing_panel({}) == ""
    files = {site.ICDAR_ENDORSEMENT_PROTOCOL: b"Frozen protocol"}
    body = site.natural_spacing_panel(files)
    assert "ICDAR comparison awaits verified outcome data." in body
    assert "<table>" not in body

    for raw, audit in ((b"{", b"{}"), (b"{}", b"[]")):
        files.update(
            {
                site.EDITION_VOTES_RESULT: raw,
                site.EDITION_VOTES_VERIFICATION: audit,
                site.ICDAR_ENDORSEMENT_RESULT: raw,
                site.ICDAR_ENDORSEMENT_VERIFICATION: audit,
            }
        )
        body = site.natural_spacing_panel(files)
        assert "Publisher diagnosis awaits verified outcome data." in body
        assert "ICDAR comparison awaits verified outcome data." in body
        assert site.ICDAR_ENDORSEMENT_RESULT not in files
        assert site.EDITION_VOTES_RESULT not in files


def test_natural_spacing_displays_only_attested_counts():
    def encode(record):
        return json.dumps(record).encode()

    def group(*items):
        total = sum(positions for _, positions in items)
        return {
            "inputs": total,
            "focal_positions": total,
            "focal_positions_in_high_confidence_pool": total,
            "paragraph_votes": {
                "same_work": {
                    "histogram": [
                        {"desired": desired, "rival": 0, "positions": positions}
                        for desired, positions in items
                    ]
                }
            },
        }

    conditions = {
        "clean": {"altered_by_both": group((0, 1))},
        "split": {"missed_control_only_repairs": group((0, 2))},
        "merge": {"missed_control_only_repairs": group((0, 2), (1, 2))},
    }
    previous_report = b"frozen edition report\n"
    previous_audit = b"verified edition report\n"
    vote_raw = encode(
        {
            "version": 1,
            "conditions": conditions,
            "edition_report_sha256_lf": sha256(previous_report).hexdigest(),
            "edition_verification_sha256_lf": sha256(previous_audit).hexdigest(),
        }
    )
    vote_audit = encode(
        {
            "version": 1,
            "conditions": conditions,
            "checked_works": 96,
            "checked_condition_inputs": 288,
            "diagnosis_sha256_lf": sha256(vote_raw).hexdigest(),
        }
    )

    def counts(gains=0, losses=0, unknown=0):
        return {
            "gains": gains,
            "losses": losses,
            "unscorable_edits": unknown,
            "edits": gains + losses + unknown,
            "net": gains - losses,
        }

    def directions(first):
        return {"insert_space": first, "delete_space": counts()}

    states = {
        "copy": counts(),
        "rfc": counts(2, 1, 1),
        "local": counts(1, 2, 1),
        "allocation": counts(1, 2, 1),
    }
    icdar_raw = encode(
        {
            "version": 1,
            "status": "FAIL",
            "rfc_issuance": 4,
            "members": [{"path": f"member-{n}"} for n in range(48)],
            "private_witness_sha256": "a" * 64,
            "arms": {
                name: {"directions": directions(row)} for name, row in states.items()
            },
            "paired_against_controls": {
                name: {
                    "only_rfc": directions(counts(1, 0, 1)),
                    "only_control": directions(counts(0, 1, 1)),
                }
                for name in ("local", "allocation")
            },
        }
    )
    audit = {
        "version": 1,
        "checked_members": 48,
        "report_sha256_lf": sha256(icdar_raw).hexdigest(),
        "private_witness_sha256": "a" * 64,
        "conditional_status": "FAIL",
        "paired_full_net_sensitivity": {"local": [0, 4], "allocation": [0, 4]},
    }
    files = {
        site.EDITION_CONTEXT_RESULT: previous_report,
        site.EDITION_CONTEXT_VERIFICATION: previous_audit,
        site.EDITION_VOTES_RESULT: vote_raw,
        site.EDITION_VOTES_VERIFICATION: vote_audit,
        site.ICDAR_ENDORSEMENT_RESULT: icdar_raw,
        site.ICDAR_ENDORSEMENT_VERIFICATION: encode(audit),
        site.BLN600_FRAME_REPORT: b"Source grouping",
    }
    body = site.natural_spacing_panel(files.copy())
    assert "4/6 had no occurrence" in body
    assert "2/6 had one" in body
    assert "0 versus 0" in body
    assert "Local ranking at equal issuance" in body
    assert "Unscorable edits" in body
    assert "Registered ICDAR result <strong>FAIL</strong>" in body
    assert f'href="evidence/{site.BLN600_FRAME_REPORT.as_posix()}"' in body

    for field, stale in (
        ("report_sha256_lf", "0" * 64),
        ("paired_full_net_sensitivity", {"local": [1, 3], "allocation": [1, 3]}),
        ("checked_members", 47),
    ):
        corrupted = {
            **files,
            site.ICDAR_ENDORSEMENT_VERIFICATION: encode({**audit, field: stale}),
        }
        body = site.natural_spacing_panel(corrupted)
        assert "ICDAR comparison awaits verified outcome data." in body
        assert "<table>" not in body
        assert site.ICDAR_ENDORSEMENT_VERIFICATION not in corrupted


def test_readable_distance_binds_anchor_scope_and_recount():
    def encode(value):
        return json.dumps(value).encode()

    paths = [{"path": f"file-{i}"} for i in range(48)]
    listing = "a" * 64
    witness = "b" * 64
    earlier = encode(
        {
            "members": paths,
            "rfc_issuance": 24,
            "bindings": {"listing_sha256": listing},
            "private_witness_sha256": witness,
        }
    )
    earlier_audit = b"bound audit\n"
    scores = {"copy": 12, "rfc": 11, "local": 10, "allocation": 10, "unrestricted": 18}
    distances = {name: {"readable_distance": value} for name, value in scores.items()}
    distances["rfc"]["edits"] = {
        "insert_space": {"kept": 10, "excluded": 12},
        "delete_space": {"kept": 2, "excluded": 0},
    }
    report = encode(
        {
            "version": 1,
            "status": "FAIL",
            "bindings": {
                "listing_sha256": listing,
                "private_witness_sha256": witness,
                "endorsement_report_sha256_lf": sha256(earlier).hexdigest(),
                "endorsement_verification_sha256_lf": sha256(earlier_audit).hexdigest(),
            },
            "members": [
                {
                    **entry,
                    "reference_chars": 20,
                    "readable_runs": 1,
                    "arms": {
                        name: {"distance": distance if i == 0 else 0}
                        for name, distance in scores.items()
                    },
                }
                for i, entry in enumerate(paths)
            ],
            "readable_reference_chars": 960,
            "arms": distances,
            "rfc_isolated": {
                "scorable": {"improves": 3, "unchanged": 0, "worsens": 0, "masked": 0},
                "unscorable": {
                    "improves": 1,
                    "unchanged": 5,
                    "worsens": 3,
                    "masked": 12,
                },
            },
            "criteria": {"copy": True, "local": False, "allocation": False},
            "contrasts": {
                name: {"distance_reduction": scores[name] - scores["rfc"]}
                for name in ("copy", "local", "allocation")
            },
        }
    )
    audit = {
        "version": 1,
        "status": "FAIL",
        "checked_members": 48,
        "checked_readable_runs": 48,
        "checked_isolated_rfc_edits": 24,
        "private_witness_sha256": witness,
        "readable_report_sha256_lf": sha256(report).hexdigest(),
        "rfc_interactions": {"sum_isolated_reduction": 1, "joint_reduction": 1},
    }
    files = {
        site.ICDAR_ENDORSEMENT_RESULT: earlier,
        site.ICDAR_ENDORSEMENT_VERIFICATION: earlier_audit,
        site.READABLE_DISTANCE_RESULT: report,
        site.READABLE_DISTANCE_VERIFICATION: encode(audit),
    }
    body = site.readable_distance_panel(files)
    assert "960 reference characters" in body
    assert "12 of 24 edits fall within readable runs" in body
    assert "RFC endorsement</th><td>11</td><td>+1</td>" in body
    assert "Registered readable-distance result <strong>FAIL</strong>" in body
    for field, value in (("checked_isolated_rfc_edits", 23), ("checked_members", 47)):
        invalid = {
            **files,
            site.READABLE_DISTANCE_VERIFICATION: encode({**audit, field: value}),
        }
        with pytest.raises(ValueError, match="attestation differs"):
            site.readable_distance_panel(invalid)
    with pytest.raises(ValueError, match="attestation differs"):
        site.readable_distance_panel(
            {**files, site.ICDAR_ENDORSEMENT_RESULT: earlier + b" "}
        )
    fallback = site.natural_spacing_panel(
        {site.READABLE_DISTANCE_PROTOCOL: b"protocol"},
        link_root="https://example.org/frozen/",
    )
    assert "Readable-distance comparison awaits verified outcome data." in fallback
    assert (
        f"https://example.org/frozen/{site.READABLE_DISTANCE_PROTOCOL.as_posix()}"
        in fallback
    )
    assert "<table>" not in fallback


def test_full_explorer_uses_case_pair_outcomes_without_inventing_merge_cases():
    dashboard = site.pages(ROOT)[Path("dashboard.html")].decode()
    payload = json.loads(
        re.search(r'id="replay-data">(.*?)</script>', dashboard).group(1)
    )
    assert [len(replay["rows"]) for replay in payload.values()] == [108, 72, 72, 48]
    assert {row["kind"] for row in payload["veto"]["rows"]} == {"ordinary", "split"}
    assert all(
        set(row) == {"kind", "outcomes"}
        for replay in payload.values()
        for row in replay["rows"]
    )
    for replay, baseline, candidate, field, kind, expected in (
        ("combined", "lightweight", "candidate", 1, None, (2, 0)),
        ("veto", "unique", "positive-phrase", 0, "split", (0, 9)),
    ):
        rows = [
            row["outcomes"]
            for row in payload[replay]["rows"]
            if kind in (None, row["kind"])
        ]
        assert (
            sum(row[candidate][field] and not row[baseline][field] for row in rows),
            sum(row[baseline][field] and not row[candidate][field] for row in rows),
        ) == expected
