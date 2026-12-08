"""Constraint-aware Pareto utilities and exact two-objective hypervolume."""

from __future__ import annotations

import math
from typing import Iterable, Iterator, Sequence

from .problem import (
    EXPECTED_DIMENSION,
    HYPERVOLUME_REFERENCE,
    EvaluationResult,
    contributes_positive_hypervolume,
    is_physically_feasible,
    normalized_constraint_violation,
)


ESA_SCORE_SCALE = 10_000.0


def _validate_result(result: EvaluationResult) -> None:
    """Reject malformed or internally inconsistent evaluation results."""

    if not isinstance(result, EvaluationResult):
        raise TypeError("Expected an EvaluationResult")
    if len(result.decision_vector) != EXPECTED_DIMENSION:
        raise ValueError(
            f"Decision vector must contain {EXPECTED_DIMENSION} values"
        )

    numeric_values = (
        *result.decision_vector,
        result.j1,
        result.j2,
        result.c1,
        result.c2,
        result.constraint_violation,
        result.runtime_seconds,
    )
    if not all(math.isfinite(float(value)) for value in numeric_values):
        raise ValueError("EvaluationResult contains non-finite values")
    if result.runtime_seconds < 0.0:
        raise ValueError("Evaluation runtime cannot be negative")

    expected_feasible = is_physically_feasible(result.c1, result.c2)
    expected_violation = normalized_constraint_violation(result.c1, result.c2)
    expected_scoring = contributes_positive_hypervolume(
        result.j1,
        result.j2,
        expected_feasible,
    )
    if result.physically_feasible is not expected_feasible:
        raise ValueError("EvaluationResult has inconsistent feasibility")
    if not math.isclose(
        result.constraint_violation,
        expected_violation,
        rel_tol=1e-12,
        abs_tol=1e-15,
    ):
        raise ValueError("EvaluationResult has inconsistent constraint violation")
    if result.positive_hypervolume_contribution is not expected_scoring:
        raise ValueError("EvaluationResult has inconsistent hypervolume classification")


def pareto_dominates(candidate_a: EvaluationResult, candidate_b: EvaluationResult) -> bool:
    """Return whether A Pareto-dominates B for two minimized objectives."""

    _validate_result(candidate_a)
    _validate_result(candidate_b)
    no_worse = candidate_a.j1 <= candidate_b.j1 and candidate_a.j2 <= candidate_b.j2
    strictly_better = candidate_a.j1 < candidate_b.j1 or candidate_a.j2 < candidate_b.j2
    return no_worse and strictly_better


def constrained_dominates(
    candidate_a: EvaluationResult,
    candidate_b: EvaluationResult,
) -> bool:
    """Apply feasibility-first constrained dominance to A and B."""

    _validate_result(candidate_a)
    _validate_result(candidate_b)
    if candidate_a.physically_feasible != candidate_b.physically_feasible:
        return candidate_a.physically_feasible
    if candidate_a.physically_feasible:
        return pareto_dominates(candidate_a, candidate_b)
    return candidate_a.constraint_violation < candidate_b.constraint_violation


def _archive_sort_key(result: EvaluationResult) -> tuple[object, ...]:
    return (
        result.j1,
        result.j2,
        result.decision_vector,
        result.c1,
        result.c2,
    )


def _same_official_output(a: EvaluationResult, b: EvaluationResult) -> bool:
    return (a.j1, a.j2, a.c1, a.c2) == (b.j1, b.j2, b.c1, b.c2)


class ParetoArchive:
    """Deterministic archive of feasible, non-dominated ESA evaluations."""

    def __init__(self, results: Iterable[EvaluationResult] = ()) -> None:
        self._members: list[EvaluationResult] = []
        for result in results:
            self.add(result)

    def __len__(self) -> int:
        return len(self._members)

    def __iter__(self) -> Iterator[EvaluationResult]:
        return iter(self.members)

    @property
    def members(self) -> tuple[EvaluationResult, ...]:
        """Return the complete feasible Pareto archive in deterministic order."""

        return tuple(self._members)

    @property
    def scoring_members(self) -> tuple[EvaluationResult, ...]:
        """Return archive members strictly inside ESA's reference rectangle."""

        return tuple(
            member
            for member in self._members
            if member.positive_hypervolume_contribution
        )

    def add(self, candidate: EvaluationResult) -> bool:
        """Insert a candidate if it changes the deterministic Pareto archive."""

        _validate_result(candidate)
        if not candidate.physically_feasible:
            return False

        for existing in self._members:
            if existing.decision_vector == candidate.decision_vector:
                if not _same_official_output(existing, candidate):
                    raise ValueError(
                        "The same decision vector has conflicting official outputs"
                    )
                return False

        identical_objective = next(
            (
                existing
                for existing in self._members
                if existing.objectives == candidate.objectives
            ),
            None,
        )
        if identical_objective is not None:
            if identical_objective.decision_vector <= candidate.decision_vector:
                return False
            self._members.remove(identical_objective)

        if any(pareto_dominates(existing, candidate) for existing in self._members):
            return False

        self._members = [
            existing
            for existing in self._members
            if not pareto_dominates(candidate, existing)
        ]
        self._members.append(candidate)
        self._members.sort(key=_archive_sort_key)
        return True


def hypervolume_2d(
    results: Iterable[EvaluationResult],
    reference: Sequence[float] = HYPERVOLUME_REFERENCE,
) -> float:
    """Return exact union area dominated by feasible points in two dimensions.

    Both objectives are minimized. After filtering and deduplication, points are
    sorted by the first objective. A linear sweep adds only each strict
    improvement in the second objective, so overlapping rectangles are counted
    once. Sorting dominates the runtime: O(n log n) time and O(n) space.
    """

    if len(reference) != 2:
        raise ValueError("Hypervolume reference must have exactly two values")
    reference_j1, reference_j2 = (float(value) for value in reference)
    if not math.isfinite(reference_j1) or not math.isfinite(reference_j2):
        raise ValueError("Hypervolume reference values must be finite")

    contributing_points: set[tuple[float, float]] = set()
    for result in results:
        _validate_result(result)
        if (
            result.physically_feasible
            and result.j1 < reference_j1
            and result.j2 < reference_j2
        ):
            contributing_points.add(result.objectives)

    if not contributing_points:
        return 0.0

    ordered_points = sorted(contributing_points)
    hypervolume = 0.0
    best_j2 = reference_j2
    for j1, j2 in ordered_points:
        if j2 < best_j2:
            hypervolume += (reference_j1 - j1) * (best_j2 - j2)
            best_j2 = j2
    return max(0.0, hypervolume)


def esa_scaled_score(results: Iterable[EvaluationResult]) -> float:
    """Apply ESA's official minimization score: ``-HV * 10000``."""

    hypervolume = hypervolume_2d(results, HYPERVOLUME_REFERENCE)
    if hypervolume == 0.0:
        return 0.0
    return -hypervolume * ESA_SCORE_SCALE
