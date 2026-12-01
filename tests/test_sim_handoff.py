import hashlib
import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "validation/lexinorm_sim.py"
SEED = ROOT / "validation/lexinorm-sim-development.json"


def run(*args, ok=True):
    result = subprocess.run(
        [sys.executable, "-B", str(PROGRAM), *map(str, args)],
        capture_output=True,
        text=True,
    )
    assert (result.returncode == 0) == ok, result.stderr
    return result.stdout


def put(path, record):
    path.write_text(json.dumps(record), encoding="utf-8")


def test_only_assigned_memory_enters_each_packet(tmp_path):
    history = json.loads(SEED.read_bytes())
    history["entries"][0]["attempts"][0]["observed"] = "outcome-canary"
    src = tmp_path / "history.json"
    put(src, history)
    views = {
        arm: run("view", "--arm", arm, "--history", src)
        for arm in ("ordinary", "diagnoses", "full")
    }
    assert json.loads(views["ordinary"]) == []
    assert json.loads(views["diagnoses"]) == [
        {"problem": e["problem"]} for e in history["entries"]
    ]
    assert all("outcome-canary" not in views[a] for a in ("ordinary", "diagnoses"))
    assert "outcome-canary" in views["full"]


@pytest.mark.parametrize("decision", ["adopt", "retain-incumbent"])
def test_round_handoff_and_wrong_bindings(tmp_path, decision):
    proposal, plan, outcome, new = [tmp_path / name for name in ("p", "m", "o", "n")]
    initial = json.loads(SEED.read_bytes())
    put(
        proposal,
        {
            "round": "target-1",
            "problem": initial["entries"][1]["problem"],
            "change": "Synthetic candidate",
            "rationale": "Earlier proposals lacked coverage.",
            "prediction": "Repair two examples.",
            "context": "Planted development example.",
        },
    )
    run("plan", "--arm", "full", "--proposal", proposal, "--output", plan)
    original = plan.read_bytes()
    run("plan", "--arm", "full", "--proposal", proposal, "--output", plan, ok=False)
    assert plan.read_bytes() == original
    observed = {
        "plan_sha256": hashlib.sha256(original).hexdigest(),
        "decision": decision,
        "observed": "One example repaired. Prediction missed.",
        "evidence": "synthetic fixture",
        "feedback_scope": "development",
    }
    for key, value in (("plan_sha256", "0" * 64), ("feedback_scope", "held-out")):
        put(outcome, {**observed, key: value})
        run("select", "--plan", plan, "--outcome", outcome, "--output", new, ok=False)
        assert not new.exists()
    put(outcome, observed)
    wrong = tmp_path / "other-seed"
    altered = deepcopy(initial)
    altered["entries"][0]["attempts"][0]["observed"] = "changed"
    put(wrong, altered)
    args = ["select", "--plan", plan, "--outcome", outcome, "--output", new]
    run(*args, "--history", wrong, ok=False)
    run(*args)
    continued = json.loads(run("view", "--arm", "full", "--history", new))
    if decision == "adopt":
        assert len(continued) == len(initial["entries"])
        assert continued[1]["attempts"][-1]["observed"] == observed["observed"]
        assert (
            len(continued[1]["attempts"]) == len(initial["entries"][1]["attempts"]) + 1
        )
    else:
        assert continued == initial["entries"]
    assert json.loads(SEED.read_bytes()) == initial
