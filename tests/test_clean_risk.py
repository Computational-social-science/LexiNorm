"""Exact enumeration, boundary and invalid-evidence controls for SG3."""

import json
import subprocess
import sys
from fractions import Fraction
from itertools import combinations
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "validation/lexinorm_clean_risk.py"


@pytest.fixture
def risk(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPT.parent))
    import lexinorm_clean_risk

    return lexinorm_clean_risk


def test_exact_tail_matches_uniform_enumeration(risk):
    for population in range(1, 8):
        works = range(population)
        for sample_size in range(population + 1):
            samples = [set(sample) for sample in combinations(works, sample_size)]
            for observed in range(sample_size + 1):
                prior = Fraction(1)
                for harmed in range(population + 1):
                    defectives = set(range(harmed))
                    expected = Fraction(
                        sum(len(sample & defectives) <= observed for sample in samples),
                        len(samples),
                    )
                    actual = risk.hypergeom_lower_tail(
                        population, sample_size, harmed, observed
                    )
                    assert actual == expected <= prior
                    prior = actual


def test_zero_hit_sample_boundaries(risk):
    n = risk.iid_zero_hit_minimum()
    assert n == 1497
    assert Fraction(499, 500) ** n <= Fraction(1, 20)
    assert Fraction(499, 500) ** (n - 1) > Fraction(1, 20)
    assert risk.iid_zero_hit_minimum(Fraction(1, 2), Fraction(1, 2)) == 1
    assert risk.finite_zero_hit_minimum(100) == 95
    assert risk.finite_risk_pvalue(100, 95, 0) == Fraction(1, 20)
    assert risk.finite_risk_pvalue(100, 94, 0) == Fraction(3, 50)
    assert risk.finite_risk_pvalue(500, 500, 1) == 0
    assert risk.finite_risk_pvalue(500, 500, 2) == 1


def test_upper_count_inverts_inclusive_rejection(risk):
    for population in range(1, 8):
        for sample in range(population + 1):
            for observed in range(sample + 1):
                upper = risk.finite_risk_upper_count(
                    population, sample, observed, Fraction(1, 4)
                )
                for harmed in range(population + 1):
                    tail = risk.hypergeom_lower_tail(
                        population, sample, harmed, observed
                    )
                    assert (harmed <= upper) == (tail > Fraction(1, 4))
    assert risk.finite_risk_upper_count(100, 95, 0) == 0
    assert risk.finite_risk_upper_count(100, 94, 0) == 1
    assert risk.finite_risk_upper_count(100, 0, 0) == 100
    assert risk.finite_risk_upper_count(100, 24, 24) == 100
    assert risk.finite_risk_upper_count(500, 500, 1) == 1


def test_upper_count_has_minimum_coverage_in_enumerated_frame(risk):
    population = 7
    alpha = Fraction(1, 4)
    for sample in range(population + 1):
        samples = list(combinations(range(population), sample))
        for harmed in range(population + 1):
            excludes_truth = 0
            for subset in samples:
                hits = sum(work < harmed for work in subset)
                limit = risk.finite_risk_upper_count(population, sample, hits, alpha)
                excludes_truth += limit < harmed
            assert Fraction(excludes_truth, len(samples)) <= alpha


def assess(sample, hits, population=100):
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "assess",
            "--population",
            str(population),
            "--sample",
            str(sample),
            "--hits",
            str(hits),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    "population,sample,hits,reject",
    [
        (100, 95, 0, True),
        (100, 94, 0, False),
        (100, 95, 1, False),
        (100, 0, 0, False),
        (500, 500, 1, True),
    ],
)
def test_cli_reports_evidence_conservatively(population, sample, hits, reject):
    completed = assess(sample, hits, population)
    assert completed.returncode == 0
    parsed = json.loads(completed.stdout)
    assert parsed["risk_target_inclusive"] == "1/500"
    assert parsed["first_null_harmed_works"] == 1 + population // 500
    assert parsed["reject_risk_above_target"] is reject
    assert (
        Fraction(parsed["upper_harmed_population_rate"]) <= Fraction(1, 500)
    ) is reject


@pytest.mark.parametrize("sample,hits", [(101, 0), (0, 1), (20, -1)])
def test_cli_refuses_invalid_counts(sample, hits):
    completed = assess(sample, hits)
    assert completed.returncode == 2
    assert not completed.stdout
    assert "error" in completed.stderr


def test_positive_harm_can_be_resolved_without_a_census(risk):
    assert risk.finite_risk_pvalue(500, 487, 1) > Fraction(1, 20)
    assert risk.finite_risk_pvalue(500, 488, 1) <= Fraction(1, 20)


def test_invalid_rational_cli_options():
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), "plan", "--risk", "1/0"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 2
    assert "Expected a nonzero-denominator fraction" in completed.stderr
