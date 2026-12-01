"""Build the local LexiNorm site from its checked-in research evidence."""

import argparse
import json
import re
import sys
from collections import Counter
from html import escape
from pathlib import Path
from string import Template

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path("dist/lexinorm-site")
PLAN = Path("LexiNorm-Research-Plan.md")
PROTOCOL = Path("validation/PROTOCOL.md")
RESULTS = Path("validation/holbrook-v2-results.json")
DOWNLOADS = (
    PLAN,
    PROTOCOL,
    RESULTS,
    Path("validation/RESULTS.md"),
    Path("validation/SpellingMigration.lean"),
    Path("validation/spelling_migration.py"),
)
JOIN_RESULT = Path("validation/lexinorm-join-results.json")
JOIN_PROTOCOL = Path("validation/LEXINORM-JOIN-PROTOCOL.md")
JOIN_DOWNLOADS = (
    JOIN_RESULT,
    JOIN_PROTOCOL,
    Path("validation/LEXINORM-JOIN-RESULTS.md"),
    Path("validation/lexinorm_join.py"),
    Path("validation/lexinorm-join-reservation.json"),
    Path("validation/JoinReachability.lean"),
)
JOIN_ARMS = ("historical", "current", "join")
JOIN_KINDS = ("ordinary", "split", "merge")
SECTIONS = ("Research question", "Method at a glance", "Scope", "Next milestone")
METRICS = (
    ("typo_exact", "Exact correction", "At least as many as historical"),
    ("clean_changed", "Changes to corrected text", "At most as many as historical"),
    ("boundary_exact", "Exact boundary correction", "At least as many as historical"),
)
LABELS = {
    "pass": "Matching reference",
    "wrong_ordinary": "Wrong ordinary correction",
    "false_edit": "False edit",
    "name_edit": "Named-token alteration",
    "boundary_only": "Boundary regression",
    "missing": "Missing arm",
}
STATUSES = {"PASS", "FAIL", "INDETERMINATE", "UNRUN"}
ARMS = ("old", "new")
KINDS = ("ordinary", "boundary")


def tally(records):
    keys = tuple(key for key, _, _ in METRICS)
    counts = {arm: dict.fromkeys(keys, 0) for arm in ARMS}
    discordance = {key: dict.fromkeys(("old_only", "new_only"), 0) for key in keys}
    sample = Counter()
    seen = set()
    missing = []
    for row in records:
        case_id, kind = row["id"], row["kind"]
        if (
            not isinstance(case_id, str)
            or not case_id
            or case_id in seen
            or kind not in KINDS
        ):
            raise ValueError("Invalid or duplicate case identity")
        seen.add(case_id)
        sample[kind] += 1
        outcomes = {}
        for arm in ARMS:
            result = row[arm]
            if result is None:
                missing.append({"id": case_id, "arm": arm})
                continue
            exact, changed = result["typo_exact"], result["clean_changed"]
            if type(exact) is not bool or type(changed) is not bool:
                raise ValueError("Case outcomes must be Boolean")
            outcomes[arm] = (exact, changed, exact and kind == "boundary")
            for key, value in zip(keys, outcomes[arm]):
                counts[arm][key] += value
        if len(outcomes) == 2:
            for key, old, new in zip(keys, outcomes["old"], outcomes["new"]):
                if old != new:
                    discordance[key]["old_only" if old else "new_only"] += 1
    gates = {
        key: (
            counts["new"][key] <= counts["old"][key]
            if key == "clean_changed"
            else counts["new"][key] >= counts["old"][key]
        )
        for key in keys
    }
    if missing or any(not sample[kind] for kind in KINDS):
        status = "INDETERMINATE"
    else:
        status = "PASS" if all(gates.values()) else "FAIL"
    return {
        "sample": dict(sample),
        "counts": counts,
        "missing": missing,
        "discordant": discordance,
        "gates": gates,
        "status": status,
    }


def same_record(actual, expected):
    return json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True)


def load_record(source):
    record = json.loads(source)
    if not isinstance(record["records"], list):
        raise ValueError("Evidence records must be a list")
    for key, calculated in tally(record["records"]).items():
        if not same_record(record[key], calculated):
            raise ValueError(f"Evidence field {key} disagrees with the case outcomes")
    controls = record["controls"]
    if set(controls) != set(LABELS) or any(
        controls[key]["status"] not in STATUSES - {"UNRUN"} for key in LABELS
    ):
        raise ValueError("Invalid scorer controls")
    version = record["reference"]["version"]
    baseline = record["baseline"]
    if (
        not isinstance(version, str)
        or not version.strip()
        or type(baseline["demo_cases"]) is not int
        or baseline["demo_cases"] <= 0
        or baseline["status"] != "PASS"
    ):
        raise ValueError("Invalid run version or historical adapter check")
    return record


def load_join_record(source):
    record = json.loads(source)
    rows = record["records"]
    if not isinstance(rows, list) or any(row["kind"] not in JOIN_KINDS for row in rows):
        raise ValueError("Invalid join case list")
    collapsed = [
        dict(row, kind="ordinary" if row["kind"] == "ordinary" else "boundary")
        for row in rows
    ]
    historical = tally(
        [dict(row, old=row["historical"], new=row["join"]) for row in collapsed]
    )
    current = tally(
        [dict(row, old=row["current"], new=row["join"]) for row in collapsed]
    )
    counts = {
        "historical": historical["counts"]["old"],
        "current": current["counts"]["old"],
        "join": current["counts"]["new"],
    }
    sample = dict(Counter(row["kind"] for row in rows))
    by_kind = {kind: dict.fromkeys(JOIN_ARMS, 0) for kind in JOIN_KINDS}
    reachable = 0
    problems = []
    for row in rows:
        kind = row["kind"]
        if kind == "merge":
            flag = row["join_reference_reachable"]
            if type(flag) is not bool:
                raise ValueError("Invalid join reachability")
            reachable += flag
        for arm in JOIN_ARMS:
            outcome = row[arm]
            if outcome is None:
                problems.append({"arm": arm, "id": row["id"]})
            else:
                by_kind[kind][arm] += outcome["typo_exact"]
                if (
                    arm == "join"
                    and kind == "merge"
                    and outcome["typo_exact"]
                    and not flag
                ):
                    problems.append(
                        dict(
                            arm=arm,
                            id=row["id"],
                            reason="exact result outside measured candidate set",
                        )
                    )
    gates = dict(historical["gates"], clean_changed=current["gates"]["clean_changed"])
    status = "PASS" if all(gates.values()) else "FAIL"
    if problems or any(not sample.get(kind) for kind in JOIN_KINDS):
        status = "INDETERMINATE"
    expected = {
        "sample": sample,
        "counts": counts,
        "counts_by_kind": by_kind,
        "join_reference_reachable": reachable,
        "problems": problems,
        "gates": gates,
        "status": status,
    }
    for key, calculated in expected.items():
        if not same_record(record[key], calculated):
            raise ValueError(f"Join evidence field {key} disagrees with case outcomes")
    return record


def match(pattern, text):
    found = re.search(pattern, text, re.MULTILINE)
    if found is None:
        raise ValueError("Required research metadata is missing")
    return found.groups()


def first_paragraph(markdown, heading):
    pattern = rf"^## {re.escape(heading)}[ \t]*\n(?:[ \t]*\n)*([^\n#][^\n]*(?:\n[^\n#][^\n]*)*)"
    return escape(" ".join(match(pattern, markdown)[0].split()))


def badge(status):
    return f'<strong class="status {status.lower()}">{status}</strong>'


def evidence_table(record, joined=False):
    total = sum(record["sample"].values())
    rows = []
    for key, label, rule in METRICS:
        samples = record["sample"]
        boundary = total - samples.get("ordinary", 0)
        denominator = boundary if key == "boundary_exact" else total
        arms = JOIN_ARMS if joined else ARMS
        cells = "".join(
            f"<td>{record['counts'][arm][key]}/{denominator}</td>" for arm in arms
        )
        if joined and key == "clean_changed":
            rule = "At most as many as incumbent"
        gate = "PASS" if record["gates"][key] else "FAIL"
        if record["status"] == "INDETERMINATE":
            gate = "INDETERMINATE"
        rows.append(
            f'<tr><th scope="row">{label}</th>{cells}'
            f"<td>{rule}</td><td>{badge(gate)}</td></tr>"
        )
    return (
        '<div class="table-wrap" tabindex="0" role="region" aria-label="Migration gate results">'
        '<table><thead><tr><th scope="col">Measure</th><th scope="col">Historical</th>'
        + ('<th scope="col">Incumbent</th>' if joined else "")
        + '<th scope="col">Candidate</th><th scope="col">Acceptance rule</th>'
        '<th scope="col">Gate</th></tr></thead><tbody>'
        + "".join(rows)
        + "</tbody></table></div>"
    )


def join_summary(joined, protocol):
    (date,) = match(r"^Frozen (\d{4}-\d{2}-\d{2})\b", protocol)
    version = escape(joined["version"])
    status = badge(joined["status"])
    commits = (
        ("Historical", joined["baseline"]["commit"]),
        ("Incumbent", joined["incumbent_commit"]),
        ("Candidate", joined["candidate_commit"]),
    )
    revisions = " · ".join(
        f"{label} <code>{escape(commit[:7])}</code>" for label, commit in commits
    )
    sample = joined["sample"]
    kinds = joined["counts_by_kind"]
    reachable = joined["join_reference_reachable"]
    paths = (
        (JOIN_PROTOCOL, "Frozen protocol"),
        (JOIN_RESULT, "Row outcomes"),
        (JOIN_DOWNLOADS[2], "Recorded interpretation"),
        (JOIN_DOWNLOADS[3], "Replay script"),
        (JOIN_DOWNLOADS[4], "Reservation"),
        (JOIN_DOWNLOADS[5], "Reachability proof"),
    )
    links = " · ".join(
        f'<a href="evidence/{path.as_posix()}">{label}</a>' for path, label in paths
    )
    heading = f'<time datetime="{date}">{date}</time> · {version} · {status}'
    summary = (
        '<section class="panel"><h2>Independent English join gate</h2>'
        f'<p class="meta">{heading}</p><p class="meta">{revisions}</p>'
        f"{evidence_table(joined, joined=True)}"
        f'<p>Candidate merge references reachable {reachable}/{sample.get("merge", 0)}. '
        f'Exact merges {kinds["merge"]["join"]}/{sample.get("merge", 0)}. '
        f'Exact splits {kinds["split"]["join"]}/{sample.get("split", 0)}.</p>'
        f"<p>{links}</p></section>"
    )
    return heading, summary


def page_contents(markdown, protocol, report, record, joined=None, join_protocol=None):
    question, method, scope, milestone = (
        first_paragraph(markdown, heading) for heading in SECTIONS
    )
    (date,) = match(r"^Frozen (\d{4}-\d{2}-\d{2})\b", protocol)
    historical, candidate = match(
        r"Compare the basic algorithm from `([a-f0-9]{40})` with the basic API from `([a-f0-9]{40})`",
        protocol,
    )
    if historical != record["baseline"]["commit"]:
        raise ValueError("Protocol and result name different historical revisions")
    status = badge(record["status"])
    table = evidence_table(record)
    latest_heading, latest_panel = (
        join_summary(joined, join_protocol) if joined else ("", "")
    )
    front_evidence = latest_panel or (
        '<section class="panel"><h2>Recorded evidence</h2>'
        f"<p>Historical migration gate {status}</p>{table}</section>"
    )
    next_step = (
        "The join experiment is recorded above. Split repair remains unrun."
        if joined
        else milestone
    )
    index = (
        "<h1>Spelling correction that preserves the text</h1>"
        f"<p>{question}</p>{front_evidence}"
        '<p><a href="dashboard.html">Inspect acceptance evidence</a></p>'
        f"<section><h2>Method</h2><p>{method}</p></section>"
        f"<section><h2>Scope</h2><p>{scope}</p></section>"
        f"<section><h2>Next experiment</h2><p>{next_step}</p></section>"
    )
    controls = "".join(
        f'<li>{label} {badge(record["controls"][key]["status"])}</li>'
        for key, label in LABELS.items()
    )
    lean = ""
    if "Lean 4.8.0 accepted" in report:
        lean = (
            "<li>Lean 4.8.0 accepted the "
            '<a href="evidence/validation/SpellingMigration.lean">paired count proof</a>.</li>'
        )
    summary = escape(record["reference"]["version"])
    total = sum(record["sample"].values())
    dashboard = (
        "<h1>Acceptance dashboard</h1>"
        f"{latest_panel}"
        f'<p class="meta">Frozen record <time datetime="{date}">{date}</time> · {summary}</p>'
        f'<section class="panel"><h2>Holbrook migration gate</h2><p>{status} · {total} cases</p>'
        f'<p class="meta">Historical <code>{historical[:7]}</code> · Candidate <code>{candidate[:7]}</code></p>'
        f"{table}</section>"
        "<section><h2>Scorer controls</h2><p>Each status shows the expected response to a planted case.</p>"
        f"<ul>{controls}</ul></section>"
        "<section><h2>Engineering evidence</h2><ul>"
        f'<li>The historical adapter matched {record["baseline"]["demo_cases"]} demo cases.</li>{lean}</ul>'
        '<p><a href="evidence/validation/PROTOCOL.md">Frozen protocol</a> · '
        '<a href="evidence/validation/holbrook-v2-results.json">Row outcomes</a> · '
        '<a href="evidence/validation/spelling_migration.py">Replay script</a></p></section>'
        f"<section><h2>History</h2><p>{date} · {summary} · {status}</p>"
        + (f"<p>{latest_heading}</p>" if latest_heading else "")
        + '<p><a href="evidence/validation/RESULTS.md">Read the recorded interpretation</a></p></section>'
        f"<section><h2>Research roadmap</h2><p>{next_step}</p></section>"
    )
    return index, dashboard


def pages(root):
    downloads = DOWNLOADS + (JOIN_DOWNLOADS if (root / JOIN_RESULT).exists() else ())
    files = {path: (root / path).read_bytes() for path in downloads}
    text = {
        path: "\n".join(data.decode("utf-8-sig").splitlines())
        for path, data in files.items()
    }
    record = load_record(text[RESULTS])
    joined = load_join_record(text[JOIN_RESULT]) if JOIN_RESULT in text else None
    contents = page_contents(
        text[PLAN],
        text[PROTOCOL],
        text[Path("validation/RESULTS.md")],
        record,
        joined,
        text.get(JOIN_PROTOCOL),
    )
    template = Template((root / "site/page.html").read_text(encoding="utf-8-sig"))
    result = {Path("evidence") / path: data for path, data in files.items()}
    result[Path("site.css")] = (root / "site/site.css").read_bytes()
    entries = (
        ("index.html", "Research and evidence"),
        ("dashboard.html", "Acceptance dashboard"),
    )
    for (filename, title), content in zip(entries, contents):
        navigation = []
        for href, label in entries:
            current = ' aria-current="page"' if href == filename else ""
            navigation.append(f'<a href="{href}"{current}>{label}</a>')
        result[Path(filename)] = template.substitute(
            title=title, navigation="".join(navigation), content=content
        ).encode("utf-8")
    return result


def build(root, check=False):
    generated = pages(root)
    output = root / OUTPUT
    for target in output.rglob("*"):
        if target.is_file() and target.relative_to(output) not in generated:
            raise ValueError(
                f"Unexpected file in site output at {target.relative_to(output)}"
            )
    if check:
        for path, contents in generated.items():
            target = output / path
            if not target.is_file() or target.read_bytes() != contents:
                raise ValueError(
                    f"Site output is stale or missing at {path.as_posix()}"
                )
        return
    for path, contents in generated.items():
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Check generated pages without writing"
    )
    args = parser.parse_args()
    try:
        build(ROOT, args.check)
    except (KeyError, OSError, TypeError, ValueError) as error:
        print(f"LexiNorm site build failed ({error})", file=sys.stderr)
        return 1
    print(f"LexiNorm local site at {ROOT / OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
