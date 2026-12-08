#!/usr/bin/env python3
"""Verify Milestone 2.2 archive, hypervolume, score, and integrity behavior."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys

import numpy as np
import pygmo as pg


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from esa_spoc2 import (  # noqa: E402
    EvaluationResult,
    ParetoArchive,
    SpOC2Problem,
    contributes_positive_hypervolume,
    esa_scaled_score,
    hypervolume_2d,
    is_physically_feasible,
    normalized_constraint_violation,
)


REFERENCE = (1.2, 1.4)
EXPECTED_CHECKSUMS = {
    "external/esa/original/constellations_udp.py": (
        "88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131"
    ),
    "data/spoc2/constellations/rovers.txt": (
        "aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceabac5bd94c17cd08"
    ),
}
BASE_VECTOR = [
    1.8,
    0.0,
    1.2,
    0.0,
    55.0,
    2.3,
    0.0,
    1.2,
    0.0,
    15.0,
    10,
    2,
    1,
    10,
    2,
    1,
    13,
    21,
    34,
    55,
]


def synthetic_result(
    j1: float,
    j2: float,
    token: int,
    *,
    c1: float = -1.0,
    c2: float = -1.0,
) -> EvaluationResult:
    vector = list(BASE_VECTOR)
    vector[3] = (token % 6000) / 1000.0
    vector[8] = ((token // 6000) % 6000) / 1000.0
    feasible = is_physically_feasible(c1, c2)
    return EvaluationResult(
        decision_vector=tuple(float(value) for value in vector),
        j1=float(j1),
        j2=float(j2),
        c1=float(c1),
        c2=float(c2),
        physically_feasible=feasible,
        constraint_violation=normalized_constraint_violation(c1, c2),
        positive_hypervolume_contribution=contributes_positive_hypervolume(
            j1,
            j2,
            feasible,
        ),
        runtime_seconds=0.0,
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    problem = SpOC2Problem(PROJECT_ROOT)
    official_example = problem.evaluate(problem.official_example)
    example_archive = ParetoArchive([official_example])
    example_hypervolume = hypervolume_2d(example_archive.members)
    if (
        len(example_archive) != 1
        or example_archive.scoring_members
        or example_hypervolume != 0.0
    ):
        raise AssertionError("Official example archive classification failed")

    print("official_example_archive:")
    print(f"  full_size: {len(example_archive)}")
    print(f"  scoring_size: {len(example_archive.scoring_members)}")
    print(f"  physically_feasible: {official_example.physically_feasible}")
    print(f"  hypervolume: {example_hypervolume:.17g}")

    analytical = [
        synthetic_result(0.70, 0.80, 1),
        synthetic_result(0.85, 0.50, 2),
        synthetic_result(1.00, 0.20, 3),
        synthetic_result(0.90, 1.00, 4),
        synthetic_result(1.10, 0.70, 5),
    ]
    analytical_archive = ParetoArchive(analytical)
    analytical_objectives = [member.objectives for member in analytical_archive]
    calculated_hv = hypervolume_2d(analytical)
    pygmo_hv = pg.hypervolume([item.objectives for item in analytical]).compute(REFERENCE)
    calculated_score = esa_scaled_score(analytical)
    official_score = problem._module.combine_scores(
        [[item.j1, item.j2, item.c1, item.c2] for item in analytical]
    )
    if analytical_objectives != [(0.7, 0.8), (0.85, 0.5), (1.0, 0.2)]:
        raise AssertionError("Analytical Pareto front is incorrect")
    if not np.isclose(calculated_hv, 0.465, rtol=0.0, atol=1e-15):
        raise AssertionError("Analytical hypervolume is incorrect")
    if not np.isclose(calculated_hv, pygmo_hv, rtol=0.0, atol=1e-12):
        raise AssertionError("Analytical hypervolume differs from PyGMO")
    if not np.isclose(calculated_score, official_score, rtol=0.0, atol=1e-12):
        raise AssertionError("Scaled score differs from ESA combine_scores")

    print("analytical_case:")
    print(f"  archive_objectives: {analytical_objectives}")
    print(f"  hypervolume: {calculated_hv:.17g}")
    print(f"  pygmo_hypervolume: {pygmo_hv:.17g}")
    print(f"  esa_scaled_score: {calculated_score:.17g}")
    print(f"  official_combine_scores: {official_score:.17g}")

    rng = np.random.default_rng(20261208)
    max_absolute_error = 0.0
    for set_index in range(100):
        count = int(rng.integers(0, 31))
        candidates = []
        pygmo_points = []
        for point_index in range(count):
            j1, j2 = rng.uniform((-0.5, -0.5), (1.5, 1.7))
            c1 = -1.0 if rng.random() < 0.75 else 1.0
            candidate = synthetic_result(
                j1,
                j2,
                set_index * 31 + point_index,
                c1=c1,
            )
            candidates.append(candidate)
            if candidate.physically_feasible and j1 < REFERENCE[0] and j2 < REFERENCE[1]:
                pygmo_points.append((j1, j2))
        expected = (
            pg.hypervolume(pygmo_points).compute(REFERENCE)
            if pygmo_points
            else 0.0
        )
        actual = hypervolume_2d(candidates)
        max_absolute_error = max(max_absolute_error, abs(actual - expected))
    if max_absolute_error > 1e-12:
        raise AssertionError("Seeded PyGMO cross-validation exceeded tolerance")

    print("randomized_pygmo_cross_check:")
    print("  seed: 20261208")
    print("  point_sets: 100")
    print(f"  max_absolute_error: {max_absolute_error:.17g}")

    print("official_checksums:")
    for relative_path, expected in EXPECTED_CHECKSUMS.items():
        actual = sha256(PROJECT_ROOT / relative_path)
        unchanged = actual == expected
        if not unchanged:
            raise AssertionError(f"Official file checksum changed: {relative_path}")
        print(f"  {relative_path}: {actual} (unchanged={unchanged})")


if __name__ == "__main__":
    main()
