"""Independently check fixed-frame passage selection and literal policy outcomes."""

import argparse
import json
import random
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from fractions import Fraction
from hashlib import sha1, sha256
from math import comb
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener
from xml.dom import Node, minidom
from xml.parsers.expat import ExpatError

EPUB = "http://www.idpf.org/2007/ops"
OPF = "http://www.idpf.org/2007/opf"
DC = "http://purl.org/dc/elements/1.1/"
HTML = "http://www.w3.org/1999/xhtml"
SVG = "http://www.w3.org/2000/svg"
RUN = re.compile(r"[A-Za-z]+")
KINDS = ("clean", "split", "merge")
RFC_SHA = "9a2576e14d7215e964707c5248973cf8c51a1d0a94d4513d3f43cf76de8525c3"
RFC_INDEX_SHA = "701ae6afa7c1c577fc4cdf30e6015225b7d7ee2809ee43f6ad6f6989518e2efe"
SOFTWARE_SHA = "db389a911b011aa82fb194352965226a14548310c1a028f6041b1619c7f2dc65"
ACL_MANIFEST_SHA = "86c582014b2d0b46cb8d635c9fc4da36606e176000b6c7cc35f788dea4cb4f14"
STRUCTURAL_MISSING = frozenset(
    ("language_outside_scope", "no_eligible_paragraph", "unsupported_spine_path")
)


def check(valid, label):
    if not valid:
        raise ValueError(label)


def digest(raw):
    return sha256(raw).hexdigest()


def nodes(parent, ns, name):
    return parent.getElementsByTagNameNS(ns, name)


def contents(node):
    if node.nodeType in (Node.TEXT_NODE, Node.CDATA_SECTION_NODE):
        return node.data
    return "".join(contents(child) for child in node.childNodes)


def tags(element):
    return element.getAttributeNS(EPUB, "type").split()


def letter_offsets(text, has_space):
    pattern = (
        r"(?<=[A-Za-z]) (?=[A-Za-z])" if has_space else r"(?<=[A-Za-z])(?=[A-Za-z])"
    )
    return [match.start() for match in re.finditer(pattern, text)]


def chosen_paragraph(read):
    package = minidom.parseString(read("src/epub/content.opf"))
    language = nodes(nodes(package, OPF, "metadata")[0], DC, "language")
    if not language or contents(language[0]).strip().lower().split("-")[0] != "en":
        raise ValueError("language_outside_scope")
    items = {
        item.getAttribute("id"): item
        for item in nodes(nodes(package, OPF, "manifest")[0], OPF, "item")
    }
    linear_resources = []
    for ref in nodes(nodes(package, OPF, "spine")[0], OPF, "itemref"):
        if ref.getAttribute("linear") != "no":
            item = items[ref.getAttribute("idref")]
            if item.getAttribute("media-type") == "application/xhtml+xml":
                linear_resources.append(item.getAttribute("href"))
    for href in linear_resources[:40]:
        check(
            re.fullmatch(r"[A-Za-z0-9_.\-/]+", href)
            and not href.startswith("/")
            and ".." not in href.split("/"),
            "unsupported_spine_path",
        )
        path = f"src/epub/{href}"
        page = minidom.parseString(read(path)).documentElement
        check(
            (page.namespaceURI, page.localName) == (HTML, "html"),
            "unexpected_xhtml_root",
        )
        paragraphs = nodes(page, HTML, "p")
        ordinals = {id(para): i for i, para in enumerate(paragraphs)}
        for matter in (
            e
            for e in [page, *page.getElementsByTagName("*")]
            if "bodymatter" in tags(e)
        ):
            scoped = nodes(matter, HTML, "p")
            if id(matter) in ordinals:
                scoped = [matter, *scoped]
            for para in scoped:
                if any(
                    (e.namespaceURI, e.localName)
                    in {(HTML, "br"), (HTML, "img"), (SVG, "svg")}
                    or "noteref" in tags(e)
                    for e in [para, *para.getElementsByTagName("*")]
                ):
                    continue
                text = " ".join(contents(para).split())
                if (
                    80 <= len(text) <= 800
                    and len(RUN.findall(text)) >= 12
                    and letter_offsets(text, True)
                    and letter_offsets(text, False)
                ):
                    return text, path, ordinals[id(para)]
    raise ValueError("no_eligible_paragraph")


def sample(frame):
    page, draw = frame["population"], frame["sampling"]
    original = page["all_page_metadata"]
    check(len(original) == page["snapshot_total"], "Original frame size differs")
    check(len({r["id"] for r in original}) == len(original), "Repeated repository ID")
    eligible = [
        r
        for r in original
        if "_" in r["full_name"].partition("/")[2]
        and not r["archived"]
        and not r["fork"]
        and (r["description"] or "").startswith(
            "Epub source for the Standard Ebooks edition of"
        )
    ]
    check(
        eligible == page["eligible_repositories"]
        and len(eligible) == page["eligible_count"],
        "Eligibility rule differs",
    )

    def name(row):
        return row["full_name"]

    states = frame["repository_revision_manifest"]["states"]
    pins = {name(row): row["head_commit_observed_at_manifest_query"] for row in states}
    check(len(states) == len(pins) == len(eligible), "Incomplete revision manifest")
    check(pins.keys() == {name(r) for r in eligible}, "Revision manifest outside frame")
    check(
        all(re.fullmatch(r"[0-9a-f]{40}", rev) for rev in pins.values()),
        "Invalid revision",
    )
    replay = sorted(
        random.Random(bytes.fromhex(draw["seed_hex"])).sample(eligible, 24), key=name
    )
    recorded = draw["selected_repositories"]
    check(len(recorded) == draw["sample_size"] == 24, "Sample size differs")
    check(
        all(
            expected == {k: value for k, value in actual.items() if k != "head_commit"}
            and actual["head_commit"] == pins[name(expected)]
            for expected, actual in zip(replay, recorded, strict=True)
        ),
        "Sample replay or pinned revision differs",
    )
    return [(name(r).split("/", 1)[1], r["head_commit"]) for r in recorded]


def planted(work, clean, kind):
    if kind == "clean":
        return clean, None
    removed = kind == "split"
    variants = letter_offsets(clean, removed)
    offset = min(
        variants, key=lambda i: (sha256(f"{work}|{kind}|{i}".encode()).digest(), i)
    )
    return (
        clean[:offset] + (clean[offset + 1 :] if removed else " " + clean[offset:]),
        offset,
    )


def count(observed, reference, target, edits):
    allowed = {
        offset: has_space
        for has_space in (False, True)
        for offset in letter_offsets(observed, has_space)
    }
    actions = {}
    for offset, has_space in edits:
        check(
            type(offset) is int
            and type(has_space) is bool
            and allowed.get(offset) is has_space
            and offset not in actions,
            "Duplicate coordinate or stale original space state",
        )
        actions[offset] = has_space
    pieces = []
    for i, char in enumerate(observed):
        action = actions.get(i)
        if action is False:
            pieces.append(" ")
        if action is not True:
            pieces.append(char)
    edited = "".join(pieces)
    matched = target is not None and target in actions
    exact = edited == reference
    return Counter(
        works=1,
        edits=len(actions),
        works_altered=int(edited != observed),
        exact=int(exact),
        target_selected=int(matched),
        target_with_collateral=int(matched and not exact),
        missed_target=int(target is not None and not matched),
        off_target_edits=len(actions) - matched,
    )


def hypergeom(N, n, harms, observed):
    lo = max(0, n - (N - harms))
    hi = min(n, harms, observed)
    ways = sum(comb(harms, j) * comb(N - harms, n - j) for j in range(lo, hi + 1))
    return Fraction(ways, comb(N, n))


def finite_check(N, n, hits, missing):
    cutoff = Fraction(1, 20)
    first_bad = N // 500 + 1
    worst = hits + missing
    p = hypergeom(N, n, first_bad, worst)
    return {
        "sample_harm_interval": [hits, worst],
        "upper_population_harmed_count": max(
            d for d in range(N + 1) if hypergeom(N, n, d, worst) > cutoff
        ),
        "upper_at_zero_observed_and_missing": max(
            d for d in range(N + 1) if hypergeom(N, n, d, 0) > cutoff
        ),
        "minimum_zero_hit_sample_at_1_per_500": next(
            s for s in range(N + 1) if hypergeom(N, s, first_bad, 0) <= cutoff
        ),
        "worst_case_pvalue_fraction": str(p),
        "supports_at_most_1_per_500": p <= cutoff,
    }


def compare_source(cache, record):
    work = record["work"]
    check(
        re.fullmatch(r"[a-zA-Z0-9_.-]+", work) and work not in {".", ".."},
        "Unsafe repo identifier",
    )
    root = cache / work / record["commit"]
    hashes = {}

    def read(path):
        raw = (root / path).read_bytes()
        hashes[path] = digest(raw)
        return raw

    try:
        clean, path, index = chosen_paragraph(read)
    except (OSError, ExpatError, IndexError, KeyError, ValueError) as exc:
        check(
            "missing" in record,
            f"Previously observed passage cannot be replayed for {work}",
        )
        if isinstance(exc, ValueError):
            check(str(exc) == record["missing"], f"Missing reason differs for {work}")
        check(
            hashes == record["objects"],
            f"Missing source object hash differs for {work}",
        )
        return None
    check(
        "missing" not in record
        and (path, index, digest(clean.encode()))
        == (record["path"], record["paragraph_index"], record["text_sha256"])
        and hashes == record["objects"],
        f"First qualifying passage or source bytes differ for {work}",
    )
    return clean


def indexed(rows):
    by_id = {row["id"]: row for row in rows}
    check(len(by_id) == len(rows), "Repeated observation ID")
    return by_id


def screened_overlap(passages, sources):
    windows = {}
    complete = {}
    for i, text in enumerate(passages):
        terms = tuple(token.lower() for token in RUN.findall(text))
        for j in range(len(terms) - 7):
            windows.setdefault(terms[j : j + 8], set()).add(i)
        complete[i] = (" " + " ".join(terms) + " ", terms[:8])
    report = {}
    for source, documents in sources.items():
        hit_passages, hit_grams, full_passages = set(), set(), set()
        hit_documents = 0
        full_documents = 0
        for text in documents:
            terms = tuple(token.lower() for token in RUN.findall(text))
            matched = {
                terms[j : j + 8]
                for j in range(len(terms) - 7)
                if terms[j : j + 8] in windows
            }
            if matched:
                hit_documents += 1
                hit_grams.update(matched)
                for gram in matched:
                    hit_passages.update(windows[gram])
                stream = " " + " ".join(terms) + " "
                full = {
                    i
                    for i, (text, seed) in complete.items()
                    if seed in matched and text in stream
                }
                full_documents += bool(full)
                full_passages.update(full)
        report[source] = {
            "source_records": len(documents),
            "source_records_matching_eight_tokens": hit_documents,
            "source_records_containing_full_passage": full_documents,
            "passages_matching_eight_tokens": len(hit_passages),
            "distinct_matching_eight_token_windows": len(hit_grams),
            "full_passages_matching": len(full_passages),
        }
    return report


def overlap_inputs(rfc, software, acl):
    sources = {}
    for label, path, expected, num in (
        ("rfc", rfc, RFC_SHA, 990),
        ("software", software, SOFTWARE_SHA, 615),
    ):
        raw = path.read_bytes()
        check(digest(raw) == expected, f"Frozen {label} text digest differs")
        docs = [json.loads(row)["text"] for row in raw.splitlines()]
        check(len(docs) == num, f"Frozen {label} text count differs")
        sources[label] = docs
    raw = (
        Path(__file__)
        .with_name("lexinorm-acl-development-reservation.json")
        .read_bytes()
    )
    check(
        digest(raw.replace(b"\r\n", b"\n")) == ACL_MANIFEST_SHA,
        "ACL metadata digest differs",
    )
    files = json.loads(raw)["files"]
    for label, basename in (
        ("acl_clean", "correct.txt"),
        ("acl_corrupt", "corrupt.txt"),
    ):
        raw = (acl / basename).read_bytes()
        check(
            digest(raw) == files[basename]["sha256"],
            f"Frozen {label} text digest differs",
        )
        docs = raw.decode("utf-8").splitlines()
        check(len(docs) == 500, f"Frozen {label} line count differs")
        sources[label] = docs
    return sources


def github_blob_pins(cache, locators):
    """Compare cached bytes with blob IDs from the pinned GitHub tree API."""

    def verify_tree(record):
        repo, revision = record["work"], record["commit"]
        uri = f"https://api.github.com/repos/standardebooks/{repo}/git/trees/{revision}?recursive=1"
        req = Request(
            uri,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "LexiNorm-source-pin-verifier",
            },
        )
        with build_opener(ProxyHandler({})).open(req, timeout=12) as response:
            tree = json.load(response)
        check(tree["truncated"] is False, f"Incomplete pinned tree for {repo}")
        blobs = {obj["path"]: obj for obj in tree["tree"] if obj["type"] == "blob"}
        for path, expected_sha in record["objects"].items():
            source = (cache / repo / revision / path).read_bytes()
            content = f"blob {len(source)}\0".encode("ascii") + source
            check(
                digest(source) == expected_sha
                and len(source) == blobs[path]["size"]
                and sha1(content).hexdigest() == blobs[path]["sha"],
                f"Cached source differs from Git blob in {repo}",
            )
        return len(record["objects"])

    with ThreadPoolExecutor(max_workers=4) as workers:
        checked = list(workers.map(verify_tree, locators))
    return {
        "service": "GitHub Git Trees API",
        "pinned_trees": len(checked),
        "verified_cached_blobs": sum(checked),
    }


def replay_batch(directory, cache, record, pins, *, census=False):
    inputs = (directory / "input.jsonl").read_bytes()
    input_hash = digest(inputs)
    observations = indexed([json.loads(line) for line in inputs.splitlines()])
    keys = indexed(json.loads((directory / "keys.json").read_bytes()))
    private_raw = (directory / "prediction.json").read_bytes()
    predictions = json.loads(private_raw)
    issued = json.loads((directory / "issuance.json").read_bytes())
    check(
        all(obj["input_sha256"] == input_hash for obj in (record, predictions, issued))
        and record["private_predictions_sha256"] == digest(private_raw)
        and issued["rfc_index_sha256"] == RFC_INDEX_SHA
        and issued["training_corpus_sha256"] == SOFTWARE_SHA,
        "Blind input or prediction hash differs",
    )
    coordinates = indexed(predictions["rows"])
    issuance = indexed(issued["rows"])
    locators = json.loads((directory / "locators.json").read_bytes())
    check(
        locators == record["works_with_source_locator"]
        and [(r["work"], r["commit"]) for r in locators] == pins,
        "Selected work locator differs",
    )
    seen = set()
    passages = []
    groups = {kind: Counter() for kind in KINDS}
    for locator in locators:
        clean = compare_source(cache, locator)
        if clean is None:
            continue
        passages.append(clean)
        work = locator["work"]
        work_counts = {}
        for kind in KINDS:
            observed, target = planted(work, clean, kind)
            row_id = digest(f"v1/{work}/{kind}".encode())
            check(
                keys[row_id]
                == {"id": row_id, "work": work, "arm": kind, "target": target}
                and observations[row_id] == {"id": row_id, "text": observed},
                f"Deterministic input replay differs for {work}/{kind}",
            )
            result = count(observed, clean, target, coordinates[row_id]["edits"])
            public = issuance[row_id]
            check(
                (public["changed"], public["edits"])
                == (bool(result["works_altered"]), result["edits"])
                and 0 <= result["edits"] <= public["eligible_gaps"],
                f"Policy issuance differs for {work}/{kind}",
            )
            result["eligible_gaps"] = public["eligible_gaps"]
            groups[kind].update(result)
            work_counts[kind] = result
            seen.add(row_id)
        if census:
            expected = digest(
                json.dumps(work_counts, sort_keys=True, separators=(",", ":")).encode()
            )
            check(
                record["outcome_hashes"].get(work) == expected,
                f"Per-work outcome digest differs for {work}",
            )
    check(
        seen
        == observations.keys()
        == keys.keys()
        == issuance.keys()
        == coordinates.keys(),
        "Unexpected observation IDs",
    )
    check(groups == record["groups"], "Policy outcome counts differ")
    check(
        issued["totals"]
        == {
            "rows": len(seen),
            "changed_rows": sum(group["works_altered"] for group in groups.values()),
            "eligible_gaps": sum(group["eligible_gaps"] for group in groups.values()),
            "edits": sum(group["edits"] for group in groups.values()),
        },
        "Policy issuance totals differ",
    )
    return groups, passages, locators, input_hash


def verify(
    frame_path, directory, cache, summary_path, overlap=None, verify_blobs=False
):
    raw_frame = frame_path.read_bytes()
    frame = json.loads(raw_frame)
    pins = sample(frame)
    raw_summary = summary_path.read_bytes()
    record = json.loads(raw_summary)
    public_hash = digest(raw_frame.replace(b"\r\n", b"\n"))
    check(record["frame_sha256_lf"] == public_hash, "Sample frame hash differs")
    groups, passages, locators, input_hash = replay_batch(
        directory, cache, record, pins
    )
    passage_count = len(passages)
    comparator = {"clean": passage_count, "split": 0, "merge": 0}
    useful = all(groups[kind]["exact"] > 0 for kind in ("split", "merge"))
    N = frame["population"]["eligible_count"]
    missing = len(pins) - passage_count
    hits = groups["clean"]["works_altered"]
    check(
        (N, len(pins), missing, comparator, useful)
        == (
            record["population"],
            record["sample"],
            record["missing"],
            record["copy_comparator_exact"],
            record["both_planted_directions_repaired"],
        ),
        "Denominator or repair criterion differs",
    )
    check(
        finite_check(N, len(pins), hits, missing) == record["finite_frame"],
        "Finite-frame arithmetic differs",
    )
    report = {
        "frame_sha256_lf": public_hash,
        "input_sha256": input_hash,
        "summary_sha256_lf": digest(raw_summary.replace(b"\r\n", b"\n")),
        "sampled": len(pins),
        "verified_passages": passage_count,
        "verified_policy_rows": len(KINDS) * passage_count,
        "missing": missing,
        "groups": groups,
        "finite_frame": record["finite_frame"],
    }
    if overlap:
        report["descriptive_source_overlap"] = screened_overlap(
            passages, overlap_inputs(*overlap)
        )
    if verify_blobs:
        report["independent_blob_pins"] = github_blob_pins(cache, locators)
    return report


def lf_digest(path):
    return digest(path.read_bytes().replace(b"\r\n", b"\n"))


def cohort_record(groups, size, rows):
    missing_by_kind = {}
    for row in rows:
        if "missing" in row:
            label = (
                "structural" if row["missing"] in STRUCTURAL_MISSING else "unverified"
            )
            check(row.get("missingness") == label, "Missingness classification differs")
            check("outcome_sha256" not in row, "Missing work carries an outcome")
            missing_by_kind[label] = missing_by_kind.get(label, 0) + 1
        else:
            check("missingness" not in row, "Observed work classified as missing")
    observed = groups["clean"]["works"]
    check(sum(missing_by_kind.values()) + observed == size, "Cohort size differs")
    check(
        all(groups[kind]["works"] == observed for kind in KINDS),
        "Unequal arm denominators",
    )
    check(
        groups["clean"]["exact"] + groups["clean"]["works_altered"] == observed,
        "Clean exact counts do not partition",
    )
    return {
        "works": size,
        "observed": observed,
        "missing": size - observed,
        "missing_by_kind": missing_by_kind,
        "groups": groups,
        "copy_comparator_exact": {
            kind: observed if kind == "clean" else 0 for kind in KINDS
        },
        "clean_altered": groups["clean"]["works_altered"],
        "clean_preserved": groups["clean"]["exact"],
        "clean_preserved_fraction": (
            [groups["clean"]["exact"], observed] if observed else None
        ),
        "both_planted_directions_repaired": (
            groups["split"]["exact"] > 0 and groups["merge"]["exact"] > 0
        ),
    }


def verify_census(args):
    frame = json.loads(args.frame.read_bytes())
    original_pins = sample(frame)
    original = verify(args.frame, args.directory, args.cache, args.summary)
    result = json.loads(args.census_summary.read_bytes())
    check(
        result["version"] == 1
        and result["policy"] == "RFC endorsement at natural issuance"
        and result["frame_sha256_lf"] == original["frame_sha256_lf"]
        and result["original_sample_result_sha256_lf"] == original["summary_sha256_lf"],
        "Original frame, policy or sample summary differs",
    )
    catalogue = result["works_with_source_locator"]
    check(
        len(catalogue) == len({row["work"] for row in catalogue}) == 99
        and {row["partition"] for row in catalogue} == {"original", "complement"},
        "Incomplete or overlapping census catalogue",
    )
    original_names = {work for work, _ in original_pins}
    states = frame["repository_revision_manifest"]["states"]
    population = frame["population"]
    rechecked = {row["id"]: row for row in population["rechecked_page_metadata"]}
    check(
        len(rechecked) == len(population["rechecked_page_metadata"])
        and list(rechecked) == [row["id"] for row in population["all_page_metadata"]],
        "Rechecked repository IDs or order differ",
    )
    captured = datetime.fromisoformat(
        population["captured_at_utc"].replace("Z", "+00:00")
    )
    check(
        {row["full_name"]: row["id"] for row in states}
        == {row["full_name"]: row["id"] for row in population["eligible_repositories"]},
        "Census repository IDs differ from eligible catalogue",
    )
    for row in states:
        metadata = rechecked[row["id"]]
        pushed_at = row["pushed_at_current_metadata_query"]
        check(
            row["full_name"] == metadata["full_name"]
            and row["default_branch_current_metadata_query"]
            == metadata["default_branch"]
            and pushed_at == metadata["pushed_at"]
            and datetime.fromisoformat(pushed_at.replace("Z", "+00:00")) <= captured,
            "Catalogue revision cannot be tied to the recorded capture time",
        )
    complement_pins = [
        (
            row["full_name"].split("/", 1)[1],
            row["head_commit_observed_at_manifest_query"],
        )
        for row in states
        if row["full_name"].split("/", 1)[1] not in original_names
    ]
    check(len(complement_pins) == 75, "Complement size differs")
    all_groups = {kind: Counter() for kind in KINDS}
    all_passages = []
    cohorts = {}
    parts = (
        ("original", args.directory, original_pins),
        ("complement", args.complement_directory, complement_pins),
    )
    for name, directory, pins in parts:
        rows = [row for row in catalogue if row["partition"] == name]
        witnesses = result["replay_digests"][name]
        check(
            witnesses["issuance_sha256_lf"] == lf_digest(directory / "issuance.json"),
            "Census issuance digest differs",
        )
        revised = {
            **witnesses,
            "groups": result["cohorts"][name]["groups"],
            "works_with_source_locator": [
                {
                    k: v
                    for k, v in row.items()
                    if k not in {"partition", "missingness", "outcome_sha256"}
                }
                for row in rows
            ],
            "outcome_hashes": {
                row["work"]: row["outcome_sha256"]
                for row in rows
                if "missing" not in row
            },
        }
        groups, passages, _, _ = replay_batch(
            directory, args.cache, revised, pins, census=True
        )
        cohorts[name] = cohort_record(groups, len(pins), rows)
        for kind in KINDS:
            all_groups[kind].update(groups[kind])
        all_passages.extend(passages)
    complete = cohort_record(all_groups, len(catalogue), catalogue)
    cohorts["all"] = complete
    check(cohorts == result["cohorts"], "Independent census cohort totals differ")
    harms, missing = complete["clean_altered"], complete["missing"]
    resolution = {
        "numerator": [harms, harms + missing],
        "denominator": len(catalogue),
        "lower_exceeds_1_per_500": 500 * harms > len(catalogue),
        "supports_at_most_1_per_500": 500 * (harms + missing) <= len(catalogue),
    }
    check(
        result["clean_alteration_fraction_range"] == resolution,
        "Census risk arithmetic differs",
    )
    report = {
        "version": 1,
        "frame_sha256_lf": original["frame_sha256_lf"],
        "original_sample_result_sha256_lf": original["summary_sha256_lf"],
        "census_summary_sha256_lf": lf_digest(args.census_summary),
        "cohorts": cohorts,
        "clean_alteration_fraction_range": resolution,
        "verified_passages": len(all_passages),
        "verified_policy_rows": len(KINDS) * len(all_passages),
        "replay_digests": result["replay_digests"],
    }
    if args.overlap:
        report["descriptive_source_overlap"] = screened_overlap(
            all_passages, overlap_inputs(*args.overlap)
        )
    if args.verify_git_blobs:
        report["independent_blob_pins"] = github_blob_pins(args.cache, catalogue)
    return report


def self_test():
    opf = b"""<package xmlns="http://www.idpf.org/2007/opf">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:language>en</dc:language></metadata>
    <manifest><item id="a" media-type="application/xhtml+xml" href="a.xhtml"/></manifest>
    <spine><itemref idref="a"/></spine></package>"""
    xhtml = b"""<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
    <body epub:type="bodymatter"><p>Too short.</p><p>Keep a clean copy of this sentence for our independent checks.
    It contains <em>enough</em> words and keeps the editorial punctuation.</p></body></html>"""
    files = {"src/epub/content.opf": opf, "src/epub/a.xhtml": xhtml}
    clean, path, i = chosen_paragraph(files.__getitem__)
    check(
        i == 1 and path == "src/epub/a.xhtml" and "contains enough words" in clean,
        "Parser control failed",
    )
    for kind in ("split", "merge"):
        changed, target = planted("sample-work", clean, kind)
        toggle = (target, kind == "merge")
        exact = count(changed, clean, target, [toggle])
        check(
            exact["exact"] == exact["target_selected"] == 1, "Positive control failed"
        )
        check(
            count(changed, clean, target, [])["missed_target"] == 1,
            "Abstention control failed",
        )
        extra = next(i for i in letter_offsets(changed, False) if i != target)
        harm = count(changed, clean, target, [toggle, (extra, False)])
        check(
            harm["exact"] == 0 and harm["target_with_collateral"] == 1,
            "Collateral control failed",
        )
        try:
            count(changed, clean, target, [(target, not toggle[1])])
        except ValueError:
            pass
        else:
            raise ValueError("Wrong original state control passed")
    check(
        finite_check(99, 24, 0, 0)["upper_population_harmed_count"] == 10,
        "Risk control failed",
    )
    shared = "These are the same eight words in sequence"
    overlap = screened_overlap(
        [shared], {"fixture": ["Odd?", "The introduction. " + shared + "."]}
    )
    check(
        overlap["fixture"]
        == {
            "source_records": 2,
            "source_records_matching_eight_tokens": 1,
            "source_records_containing_full_passage": 1,
            "passages_matching_eight_tokens": 1,
            "distinct_matching_eight_token_windows": 1,
            "full_passages_matching": 1,
        },
        "Overlap control failed",
    )
    groups = {kind: Counter(works=1, exact=int(kind == "clean")) for kind in KINDS}
    rows = [{}, {"missing": "no_eligible_paragraph", "missingness": "structural"}]
    check(
        cohort_record(groups, 2, rows)["missing"] == 1, "Census missing control failed"
    )
    rows[-1]["missingness"] = "unverified"
    try:
        cohort_record(groups, 2, rows)
    except ValueError:
        pass
    else:
        raise ValueError("Census misclassified missingness control passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("self-test")
    replay = sub.add_parser("verify")
    census = sub.add_parser("census")
    for command in (replay, census):
        for name in ("frame", "directory", "cache", "summary", "output"):
            command.add_argument("--" + name, type=Path, required=True)
        command.add_argument(
            "--overlap", type=Path, nargs=3, metavar=("RFC", "SOFTWARE", "ACL_DIR")
        )
        command.add_argument("--verify-git-blobs", action="store_true")
    for name in ("complement-directory", "census-summary"):
        census.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    self_test()
    if args.command == "verify":
        report = verify(
            args.frame,
            args.directory,
            args.cache,
            args.summary,
            args.overlap,
            args.verify_git_blobs,
        )
    elif args.command == "census":
        report = verify_census(args)
    else:
        report = None
    if report is not None:
        with args.output.open("x", encoding="utf-8", newline="\n") as dest:
            dest.write(json.dumps(report, sort_keys=True, separators=(",", ":")) + "\n")
    print("Independent clean-passage " + args.command + " passed")


if __name__ == "__main__":
    main()
