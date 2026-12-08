from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from esa_spoc2 import (
    ChromosomeValidationError,
    EvaluationError,
    SpOC2Problem,
    contributes_positive_hypervolume,
    is_physically_feasible,
    normalized_constraint_violation,
)


EXPECTED_EXAMPLE = (
    8.3578901423071521,
    0.014,
    -4526.9940323111286,
    -1027.4580730776868,
)


def test_verified_evaluator_contract(problem: SpOC2Problem) -> None:
    assert problem.dimension == 20
    assert problem.n_continuous == 10
    assert problem.n_integer == 10
    assert problem.n_objectives == 2
    assert problem.n_constraints == 2


def test_valid_chromosome_evaluation(problem: SpOC2Problem, example_result) -> None:
    assert example_result.decision_vector == problem.official_example
    assert example_result.chromosome == example_result.decision_vector
    assert example_result.runtime_seconds > 0.0
    assert len(example_result.objectives) == 2
    assert len(example_result.constraints) == 2


@pytest.mark.parametrize("length", [19, 21])
def test_incorrect_chromosome_length(problem: SpOC2Problem, length: int) -> None:
    with pytest.raises(ChromosomeValidationError, match="length 20"):
        problem.validate_chromosome([0.0] * length)


@pytest.mark.parametrize(
    ("index", "value"),
    [
        (0, 1.06 - 1e-12),
        (0, 1.8 + 1e-12),
        (6, -1e-12),
        (6, 0.1 + 1e-12),
    ],
)
def test_continuous_variable_bounds(
    problem: SpOC2Problem,
    index: int,
    value: float,
) -> None:
    chromosome = list(problem.official_example)
    chromosome[index] = value
    with pytest.raises(ChromosomeValidationError, match="outside official bounds"):
        problem.validate_chromosome(chromosome)


@pytest.mark.parametrize(("index", "value"), [(10, 3), (10, 11), (19, -1), (19, 100)])
def test_integer_variable_bounds(
    problem: SpOC2Problem,
    index: int,
    value: int,
) -> None:
    chromosome = list(problem.official_example)
    chromosome[index] = value
    with pytest.raises(ChromosomeValidationError, match="outside official bounds"):
        problem.validate_chromosome(chromosome)


def test_fractional_integer_variable(problem: SpOC2Problem) -> None:
    chromosome = list(problem.official_example)
    chromosome[12] = 1.5
    with pytest.raises(ChromosomeValidationError, match="integer-valued"):
        problem.validate_chromosome(chromosome)


def test_exact_official_boundaries_are_accepted(problem: SpOC2Problem) -> None:
    np.testing.assert_array_equal(
        problem.validate_chromosome(problem.lower_bounds),
        problem.lower_bounds,
    )
    np.testing.assert_array_equal(
        problem.validate_chromosome(problem.upper_bounds),
        problem.upper_bounds,
    )


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_non_finite_chromosome_rejected(problem: SpOC2Problem, value: float) -> None:
    chromosome = list(problem.official_example)
    chromosome[0] = value
    with pytest.raises(ChromosomeValidationError, match="finite"):
        problem.validate_chromosome(chromosome)


def test_normalized_constraint_violation() -> None:
    assert normalized_constraint_violation(-1.0, -1.0) == 0.0
    assert normalized_constraint_violation(300.0, 5.0) == pytest.approx(0.2)
    assert normalized_constraint_violation(3000.0, 50.0) == pytest.approx(2.0)


@pytest.mark.parametrize(
    ("c1", "c2", "expected"),
    [(0.0, 0.0, True), (-1.0, -1.0, True), (1e-12, -1.0, False), (-1.0, 1e-12, False)],
)
def test_physical_feasibility(c1: float, c2: float, expected: bool) -> None:
    assert is_physically_feasible(c1, c2) is expected


@pytest.mark.parametrize(
    ("j1", "j2", "feasible", "expected"),
    [
        (1.19, 1.39, True, True),
        (1.2, 1.39, True, False),
        (1.19, 1.4, True, False),
        (1.19, 1.39, False, False),
    ],
)
def test_positive_hypervolume_classification(
    j1: float,
    j2: float,
    feasible: bool,
    expected: bool,
) -> None:
    assert contributes_positive_hypervolume(j1, j2, feasible) is expected


def test_official_example_regression(example_result) -> None:
    actual = (
        example_result.j1,
        example_result.j2,
        example_result.c1,
        example_result.c2,
    )
    assert actual == pytest.approx(EXPECTED_EXAMPLE, rel=1e-13, abs=1e-12)
    assert example_result.physically_feasible is True
    assert example_result.constraint_violation == 0.0
    assert example_result.positive_hypervolume_contribution is False


def test_repeated_evaluator_consistency(problem: SpOC2Problem, example_result) -> None:
    repeated = problem.evaluate(problem.official_example)
    assert repeated.objectives == pytest.approx(example_result.objectives, abs=1e-12)
    assert repeated.constraints == pytest.approx(example_result.constraints, abs=1e-9)


def test_evaluation_does_not_change_working_directory(
    problem: SpOC2Problem,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    before = Path.cwd()
    problem.evaluate(problem.official_example)
    assert Path.cwd() == before


def test_non_finite_evaluator_output_is_explicit(
    problem: SpOC2Problem,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(problem._evaluator, "fitness", lambda _: [np.nan, 0.0, 0.0, 0.0])
    with pytest.raises(EvaluationError, match="non-finite output"):
        problem.evaluate(problem.official_example)
