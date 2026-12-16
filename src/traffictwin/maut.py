"""Hierarchical MAUT for the three TrafficTwin controllers, using saved SUMO runs."""

import json
from collections import namedtuple
from math import isfinite
from pathlib import Path
from statistics import mean

DATA = Path(__file__).resolve().parents[2] / "simulation/web/data/scenarios.json"
POLICIES = {"vanilla": "Fiksni plan", "cameras": "Kamere", "ml": "Kamere + model"}

Criteria = namedtuple("Criteria", "wait spread failure20 failure40")
Score = namedtuple("Score", "policy seconds utilities normal failure total")

# Subjective zero-utility anchors in seconds. All four criteria are costs.
LIMITS = Criteria(60, 10, 60, 60)


def load_scenarios(path=DATA):
    return json.loads(path.read_text(encoding="utf-8"))


def utility(seconds, limit):
    """Linear decrease from 1 at zero seconds to 0 at or above the limit."""
    if not isfinite(seconds) or seconds < 0 or not isfinite(limit) or limit <= 0:
        raise ValueError("Expected finite non-negative seconds and a positive limit")
    return max(0.0, 1 - seconds / limit)


def measurements(scenario, policy):
    """One intersection and day. Never mix single replays with repeated runs."""
    runs = scenario["repeated"]
    base = runs[policy]
    # A fixed-time plan never reads detectors, so the same baseline applies.
    moderate, severe = (base, base) if policy == "vanilla" else (
        runs[policy + "_f20"], runs[policy + "_f40"]
    )
    for row in (base, moderate, severe):
        if row["runs"] != 5 or row["jammed_runs"]:
            raise ValueError(f"{scenario['id']} / {policy}: check missing or gridlocked runs")
        if not 0 <= row["wait_min"] <= row["wait_median"] <= row["wait_max"]:
            raise ValueError(f"{scenario['id']} / {policy}: invalid waiting times")
    return Criteria(base["wait_median"], base["wait_max"] - base["wait_min"],
                    moderate["wait_median"], severe["wait_median"])


def rank(scenarios, *, normal_weight=0.70, wait_weight=0.80, moderate_weight=0.50):
    """Score each scenario before averaging. Weights are local to each branch."""
    if not all(0 <= w <= 1 for w in (normal_weight, wait_weight, moderate_weight)):
        raise ValueError("Each weight must be between 0 and 1")
    scenarios = list(scenarios)
    if not scenarios or len({s["id"] for s in scenarios}) != len(scenarios):
        raise ValueError("Expected a non-empty selection of unique scenarios")

    scores = []
    for policy in POLICIES:
        rows = [measurements(s, policy) for s in scenarios]
        seconds = Criteria(*map(mean, zip(*rows)))
        # Clip each observation before averaging, even when a limit is exceeded.
        utilities = [tuple(map(utility, row, LIMITS)) for row in rows]
        u = Criteria(*map(mean, zip(*utilities)))
        normal = wait_weight * u.wait + (1 - wait_weight) * u.spread
        failure = moderate_weight * u.failure20 + (1 - moderate_weight) * u.failure40
        total = normal_weight * normal + (1 - normal_weight) * failure
        scores.append(Score(policy, seconds, u, normal, failure, total))
    return sorted(scores, key=lambda score: score.total, reverse=True)


if __name__ == "__main__":
    print(f"{'Način':18} {'Brez okvar':>12} {'Ob okvarah':>12} {'MAUT':>9}")
    for row in rank(load_scenarios()):
        print(f"{POLICIES[row.policy]:18} {row.normal:12.4f} {row.failure:12.4f} {row.total:9.4f}")
