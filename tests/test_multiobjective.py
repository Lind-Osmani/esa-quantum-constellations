from __future__ import annotations

from itertools import permutations

import numpy as np
import pygmo as pg
import pytest

from esa_spoc2 import (
    EvaluationResult,
    ParetoArchive,
    constrained_dominates,
    contributes_positive_hypervolume,
    esa_scaled_score,
    hypervolume_2d,
    is_physically_feasible,
    normalized_constraint_violation,
    pareto_dominates,
)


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
REFERENCE = (1.2, 1.4)


def result(
    j1: float,
    j2: float,
    *,
    token: int,
    c1: float = -1.0,
    c2: float = -1.0,
) -> EvaluationResult:
    decision_vector = list(BASE_VECTOR)
    decision_vector[3] = (token % 6000) / 1000.0
    decision_vector[8] = ((token // 6000) % 6000) / 1000.0
    feasible = is_physically_feasible(c1, c2)
    return EvaluationResult(
        decision_vector=tuple(float(value) for value in decision_vector),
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


def analytical_results() -> list[EvaluationResult]:
    return [
        result(0.70, 0.80, token=1),
        result(0.85, 0.50, token=2),
        result(1.00, 0.20, token=3),
        result(0.90, 1.00, token=4),
        result(1.10, 0.70, token=5),
    ]


def test_strict_pareto_dominance() -> None:
    assert pareto_dominates(result(0.5, 0.5, token=1), result(0.6, 0.7, token=2))


def test_pareto_dominance_with_one_equal_objective() -> None:
    assert pareto_dominates(result(0.5, 0.5, token=1), result(0.5, 0.7, token=2))


def test_conflicting_objectives_do_not_dominate() -> None:
    first = result(0.5, 0.7, token=1)
    second = result(0.7, 0.5, token=2)
    assert not pareto_dominates(first, second)
    assert not pareto_dominates(second, first)


def test_equal_objectives_do_not_dominate() -> None:
    first = result(0.5, 0.5, token=1)
    second = result(0.5, 0.5, token=2)
    assert not pareto_dominates(first, second)
    assert not pareto_dominates(second, first)


def test_feasible_constrained_dominates_infeasible() -> None:
    feasible = result(1.1, 1.1, token=1)
    infeasible = result(0.1, 0.1, token=2, c1=1.0)
    assert constrained_dominates(feasible, infeasible)
    assert not constrained_dominates(infeasible, feasible)


def test_lower_violation_constrained_dominates() -> None:
    lower = result(1.0, 1.0, token=1, c1=300.0)
    higher = result(0.5, 0.5, token=2, c1=600.0)
    assert constrained_dominates(lower, higher)
    assert not constrained_dominates(higher, lower)


def test_equal_violation_does_not_constrained_dominate() -> None:
    first = result(0.5, 0.5, token=1, c1=300.0)
    second = result(0.6, 0.6, token=2, c2=5.0)
    assert first.constraint_violation == pytest.approx(second.constraint_violation)
    assert not constrained_dominates(first, second)
    assert not constrained_dominates(second, first)


def test_empty_archive() -> None:
    archive = ParetoArchive()
    assert len(archive) == 0
    assert archive.members == ()
    assert archive.scoring_members == ()


def test_insert_feasible_candidate() -> None:
    candidate = result(0.8, 0.8, token=1)
    archive = ParetoArchive()
    assert archive.add(candidate)
    assert archive.members == (candidate,)


def test_reject_infeasible_candidate() -> None:
    archive = ParetoArchive()
    assert not archive.add(result(0.1, 0.1, token=1, c1=1.0))
    assert archive.members == ()


def test_reject_dominated_candidate() -> None:
    dominant = result(0.5, 0.5, token=1)
    archive = ParetoArchive([dominant])
    assert not archive.add(result(0.6, 0.7, token=2))
    assert archive.members == (dominant,)


def test_remove_previously_dominated_candidates() -> None:
    dominated = result(0.6, 0.7, token=2)
    dominant = result(0.5, 0.5, token=1)
    archive = ParetoArchive([dominated])
    assert archive.add(dominant)
    assert archive.members == (dominant,)


def test_preserve_mutually_non_dominated_candidates() -> None:
    first = result(0.5, 0.7, token=1)
    second = result(0.7, 0.5, token=2)
    archive = ParetoArchive([first, second])
    assert archive.members == (first, second)


def test_duplicate_chromosome_is_rejected() -> None:
    candidate = result(0.5, 0.7, token=1)
    archive = ParetoArchive([candidate])
    assert not archive.add(candidate)
    assert archive.members == (candidate,)


def test_conflicting_duplicate_chromosome_is_invalid() -> None:
    candidate = result(0.5, 0.7, token=1)
    conflicting = result(0.4, 0.6, token=1)
    archive = ParetoArchive([candidate])
    with pytest.raises(ValueError, match="conflicting official outputs"):
        archive.add(conflicting)


def test_duplicate_objective_vector_uses_lexicographically_smallest_chromosome() -> None:
    larger = result(0.5, 0.7, token=2)
    smaller = result(0.5, 0.7, token=1)
    archive = ParetoArchive([larger])
    assert archive.add(smaller)
    assert archive.members == (smaller,)


def test_full_archive_and_scoring_subset() -> None:
    outside_reference = result(8.0, 0.01, token=1)
    inside_reference = result(0.8, 0.8, token=2)
    archive = ParetoArchive([outside_reference, inside_reference])
    assert archive.members == (inside_reference, outside_reference)
    assert archive.scoring_members == (inside_reference,)


def test_archive_order_is_deterministic() -> None:
    points = [
        result(1.0, 0.2, token=3),
        result(0.7, 0.8, token=1),
        result(0.85, 0.5, token=2),
    ]
    archive = ParetoArchive(points)
    assert [member.objectives for member in archive] == [
        (0.7, 0.8),
        (0.85, 0.5),
        (1.0, 0.2),
    ]


def test_archive_objective_set_is_insertion_order_independent() -> None:
    points = analytical_results()
    expected = {(0.7, 0.8), (0.85, 0.5), (1.0, 0.2)}
    for ordering in permutations(points):
        archive = ParetoArchive(ordering)
        assert {member.objectives for member in archive} == expected


def test_hypervolume_empty_set() -> None:
    assert hypervolume_2d([]) == 0.0
    assert esa_scaled_score([]) == 0.0


def test_hypervolume_single_point() -> None:
    assert hypervolume_2d([result(0.7, 0.8, token=1)]) == pytest.approx(0.3)


def test_analytical_non_dominated_set_and_hypervolume() -> None:
    archive = ParetoArchive(analytical_results())
    assert [member.objectives for member in archive.members] == [
        (0.7, 0.8),
        (0.85, 0.5),
        (1.0, 0.2),
    ]
    assert hypervolume_2d(analytical_results()) == pytest.approx(0.465)
    assert esa_scaled_score(analytical_results()) == pytest.approx(-4650.0)


def test_hypervolume_ignores_dominated_points() -> None:
    front = analytical_results()[:3]
    assert hypervolume_2d(analytical_results()) == pytest.approx(hypervolume_2d(front))


def test_hypervolume_ignores_duplicate_points() -> None:
    first = result(0.7, 0.8, token=1)
    duplicate = result(0.7, 0.8, token=2)
    assert hypervolume_2d([first, duplicate]) == pytest.approx(0.3)


def test_hypervolume_accepts_unsorted_points() -> None:
    points = analytical_results()[:3]
    assert hypervolume_2d(reversed(points)) == pytest.approx(0.465)


@pytest.mark.parametrize(
    ("j1", "j2"),
    [(1.2, 0.5), (0.5, 1.4), (1.2, 1.4)],
)
def test_hypervolume_reference_boundary_points_have_zero_area(j1: float, j2: float) -> None:
    assert hypervolume_2d([result(j1, j2, token=1)]) == 0.0


@pytest.mark.parametrize(
    ("j1", "j2"),
    [(1.21, 0.5), (0.5, 1.41), (2.0, 2.0)],
)
def test_hypervolume_excludes_points_outside_reference(j1: float, j2: float) -> None:
    assert hypervolume_2d([result(j1, j2, token=1)]) == 0.0


def test_hypervolume_excludes_infeasible_candidate() -> None:
    infeasible = result(0.1, 0.1, token=1, c1=1.0)
    assert hypervolume_2d([infeasible]) == 0.0


def test_analytical_hypervolume_matches_pygmo() -> None:
    points = [member.objectives for member in analytical_results()]
    expected = pg.hypervolume(points).compute(REFERENCE)
    assert hypervolume_2d(analytical_results()) == pytest.approx(expected, abs=1e-12)


def test_100_seeded_random_point_sets_match_pygmo() -> None:
    rng = np.random.default_rng(20261208)
    for set_index in range(100):
        count = int(rng.integers(0, 31))
        candidates = []
        pygmo_points = []
        for point_index in range(count):
            j1, j2 = rng.uniform((-0.5, -0.5), (1.5, 1.7))
            c1 = -1.0 if rng.random() < 0.75 else 1.0
            candidate = result(
                j1,
                j2,
                token=set_index * 31 + point_index,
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
        assert hypervolume_2d(candidates) == pytest.approx(expected, abs=1e-12)


def test_archive_rejects_malformed_evaluation_result() -> None:
    malformed = result(0.5, 0.5, token=1)
    object.__setattr__(malformed, "j1", np.nan)
    with pytest.raises(ValueError, match="non-finite"):
        ParetoArchive().add(malformed)
