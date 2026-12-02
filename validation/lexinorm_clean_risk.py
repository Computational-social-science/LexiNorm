"""Plan and assess one prespecified clean-work harm threshold."""

import argparse
import json
from fractions import Fraction
from math import comb

DEFAULT_RISK = Fraction(1, 500)
DEFAULT_ALPHA = Fraction(1, 20)


def _validate_thresholds(risk, alpha):
    if (
        not isinstance(risk, Fraction)
        or not isinstance(alpha, Fraction)
        or not 0 < risk < 1
        or not 0 < alpha < 1
    ):
        raise ValueError(
            "Risk and alpha must be fractions strictly between zero and one"
        )


def _first_passing(low, high, passes):
    """Find the first passing value when the predicate switches from false to true."""
    while low < high:
        middle = (low + high) // 2
        if passes(middle):
            high = middle
        else:
            low = middle + 1
    return low


def iid_zero_hit_minimum(risk=DEFAULT_RISK, alpha=DEFAULT_ALPHA):
    """Find min n with (1-risk)**n <= alpha under independent Bernoulli draws.

    Exchangeability alone does not imply independent Bernoulli outcomes.
    The zero-hit benchmark concerns one fixed policy and one fixed endpoint.
    """
    _validate_thresholds(risk, alpha)
    survival = 1 - risk

    def passes(n):
        return (
            alpha.denominator * survival.numerator**n
            <= alpha.numerator * survival.denominator**n
        )

    high = 1
    while not passes(high):
        high *= 2
    return _first_passing(high // 2 + 1, high, passes)


def _validate_sample(population, sample, observed_harm):
    if population <= 0 or not 0 <= sample <= population:
        raise ValueError("Require a positive population and a sample within it")
    if not 0 <= observed_harm <= sample:
        raise ValueError("Observed harm count lies outside the sample")


def hypergeom_lower_tail(population, sample, harmed_population, observed_harm):
    """Exact probability of at most observed_harm hits under uniform sampling.

    Treat the harmed works as a fixed subset of the finite population. Counting
    their possible placements inside and outside the sample gives this tail.
    """
    _validate_sample(population, sample, observed_harm)
    if not 0 <= harmed_population <= population:
        raise ValueError("Harmed population count lies outside the population")
    sample_complement = population - sample
    first = max(0, harmed_population - sample_complement)
    last = min(observed_harm, harmed_population)
    ways = sum(
        comb(sample, hits) * comb(sample_complement, harmed_population - hits)
        for hits in range(first, last + 1)
    )
    return Fraction(ways, comb(population, harmed_population))


def finite_risk_pvalue(population, sample, observed_harm, risk=DEFAULT_RISK):
    """Test H0: finite-frame risk > risk, using the least harmful null case."""
    _validate_thresholds(risk, DEFAULT_ALPHA)
    first_null = int(population * risk) + 1
    return hypergeom_lower_tail(population, sample, first_null, observed_harm)


def finite_zero_hit_minimum(population, risk=DEFAULT_RISK, alpha=DEFAULT_ALPHA):
    """Find the smallest fixed sample that supports risk <= risk with zero hits."""
    _validate_thresholds(risk, alpha)
    if population <= 0:
        raise ValueError("Population must be positive")

    def passes(n):
        return finite_risk_pvalue(population, n, 0, risk) <= alpha

    return _first_passing(1, population, passes)


def finite_risk_upper_count(population, sample, observed_harm, alpha=DEFAULT_ALPHA):
    """Return the greatest harm count whose lower-tail probability exceeds alpha.

    The compatible counts have tails strictly above alpha because equality
    rejects. For fixed true D, exclusion occurs when its lower-tail p-value
    is at most alpha, an event with probability at most alpha under SRS.
    """
    _validate_thresholds(DEFAULT_RISK, alpha)
    _validate_sample(population, sample, observed_harm)

    def rejected(harmed):
        return hypergeom_lower_tail(population, sample, harmed, observed_harm) <= alpha

    # N+1 is a sentinel for the case in which every possible count survives.
    return _first_passing(1, population + 1, rejected) - 1


def _parse_fraction(value):
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError) as error:
        raise argparse.ArgumentTypeError(
            "Expected a nonzero-denominator fraction"
        ) from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    plan = actions.add_parser("plan", help="plan a fixed zero-hit sampling design")
    assess = actions.add_parser("assess", help="assess a finite-frame sample")
    for action in (plan, assess):
        action.add_argument("--risk", type=_parse_fraction, default=DEFAULT_RISK)
        action.add_argument("--alpha", type=_parse_fraction, default=DEFAULT_ALPHA)
    plan.add_argument("--population", type=int)
    assess.add_argument("--population", type=int, required=True)
    assess.add_argument("--sample", type=int, required=True)
    assess.add_argument("--hits", type=int, required=True)
    args = parser.parse_args()
    result = {
        "risk_target_inclusive": str(args.risk),
        "alpha_inclusive": str(args.alpha),
    }
    try:
        _validate_thresholds(args.risk, args.alpha)
        if args.action == "plan":
            result["iid_zero_hit_minimum"] = iid_zero_hit_minimum(args.risk, args.alpha)
            if args.population is not None:
                result["population"] = args.population
                result["finite_zero_hit_minimum"] = finite_zero_hit_minimum(
                    args.population, args.risk, args.alpha
                )
        else:
            pvalue = finite_risk_pvalue(
                args.population, args.sample, args.hits, args.risk
            )
            upper_count = finite_risk_upper_count(
                args.population, args.sample, args.hits, args.alpha
            )
            result.update(
                population=args.population,
                sample=args.sample,
                harmed_sample=args.hits,
                first_null_harmed_works=int(args.population * args.risk) + 1,
                pvalue_approx=float(pvalue),
                reject_risk_above_target=pvalue <= args.alpha,
                upper_harmed_population_count=upper_count,
                upper_harmed_population_rate=str(
                    Fraction(upper_count, args.population)
                ),
            )
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
