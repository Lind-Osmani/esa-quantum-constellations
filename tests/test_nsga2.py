from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from esa_spoc2 import (
    EvaluationError,
    EvaluationResult,
    NSGAII,
    NSGAIIConfig,
    NSGAIndividual,
    RandomSearch,
    RandomSearchConfig,
    SpOC2Problem,
    assign_crowding_distance,
    binary_tournament_select,
    environmental_selection,
    fast_non_dominated_sort,
    mixed_variable_crossover,
    mixed_variable_mutation,
    repair_chromosome,
)
from esa_spoc2.persistence import ExperimentStore
from esa_spoc2.problem import contributes_positive_hypervolume, is_physically_feasible
from esa_spoc2.problem import normalized_constraint_violation


BASE_VECTOR = np.array(
    [
        1.3,
        0.01,
        1.0,
        2.0,
        500.0,
        2.5,
        0.02,
        1.2,
        2.0,
        500.0,
        6,
        4,
        2,
        7,
        4,
        3,
        10,
        20,
        30,
        40,
    ],
    dtype=float,
)


def make_result(
    j1: float,
    j2: float,
    token: int,
    *,
    c1: float = -1.0,
    c2: float = -1.0,
) -> EvaluationResult:
    vector = BASE_VECTOR.copy()
    vector[0] = 1.05 + (token % 700) / 1000.0
    vector[1] = (token // 700) / 1000.0
    vector[16:] = np.array([token % 90, (token + 1) % 90, (token + 2) % 90, (token + 3) % 90])
    feasible = is_physically_feasible(c1, c2)
    return EvaluationResult(
        decision_vector=tuple(float(value) for value in vector),
        j1=float(j1),
        j2=float(j2),
        c1=float(c1),
        c2=float(c2),
        physically_feasible=feasible,
        constraint_violation=normalized_constraint_violation(c1, c2),
        positive_hypervolume_contribution=contributes_positive_hypervolume(j1, j2, feasible),
        runtime_seconds=0.001,
    )


class SyntheticProblem:
    dimension = 20
    n_continuous = 10
    n_integer = 10

    def __init__(self, *, fail: bool = False, fail_every: int | None = None) -> None:
        self._lower = np.array([0.0] * 10 + [0.0] * 6 + [0.0] * 4)
        self._upper = np.array([1.0] * 10 + [9.0] * 6 + [99.0] * 4)
        self.fail = fail
        self.fail_every = fail_every
        self.calls = 0

    @property
    def lower_bounds(self):
        return self._lower.copy()

    @property
    def upper_bounds(self):
        return self._upper.copy()

    def validate_chromosome(self, chromosome):
        vector = np.asarray(chromosome, dtype=float)
        if vector.shape != (20,) or not np.all(np.isfinite(vector)):
            raise ValueError("invalid chromosome")
        if np.any(vector < self._lower) or np.any(vector > self._upper):
            raise ValueError("out of bounds")
        if np.any(vector[10:] != np.rint(vector[10:])):
            raise ValueError("integer variables must be integral")
        if len(set(vector[16:].astype(int))) != 4:
            raise ValueError("rover indices must be distinct")
        return vector.copy()

    def evaluate(self, chromosome):
        self.calls += 1
        if self.fail or (self.fail_every and self.calls % self.fail_every == 0):
            raise EvaluationError("synthetic failure")
        vector = self.validate_chromosome(chromosome)
        j1 = 0.3 + 0.6 * vector[0]
        j2 = 1.1 - 0.8 * vector[0]
        c1 = -1.0
        c2 = -1.0
        return EvaluationResult(
            decision_vector=tuple(float(value) for value in vector),
            j1=j1,
            j2=j2,
            c1=c1,
            c2=c2,
            physically_feasible=True,
            constraint_violation=0.0,
            positive_hypervolume_contribution=contributes_positive_hypervolume(j1, j2, True),
            runtime_seconds=0.001,
        )


class StepClock:
    def __init__(self, step: float = 0.25) -> None:
        self.value = -step
        self.step = step

    def __call__(self) -> float:
        self.value += self.step
        return self.value


def nsga_config(budget: int, *, population: int = 4, seed: int = 42, **kwargs) -> NSGAIIConfig:
    return NSGAIIConfig(
        seed=seed,
        population_size=population,
        evaluation_budget=budget,
        **kwargs,
    )


def test_fast_non_dominated_sort_constructs_multiple_fronts() -> None:
    results = [
        make_result(1.0, 1.0, 1),
        make_result(2.0, 2.0, 2),
        make_result(0.5, 3.0, 3),
        make_result(3.0, 0.5, 4),
        make_result(2.5, 2.5, 5),
    ]
    individuals = [NSGAIndividual(result) for result in results]
    fronts = fast_non_dominated_sort(individuals)
    assert [[item.result.objectives for item in front] for front in fronts] == [
        [(0.5, 3.0), (1.0, 1.0), (3.0, 0.5)],
        [(2.0, 2.0)],
        [(2.5, 2.5)],
    ]
    assert [item.rank for item in individuals] == [0, 1, 0, 0, 2]


def test_constraint_aware_sorting_prioritizes_feasibility_and_violation() -> None:
    feasible = NSGAIndividual(make_result(10.0, 10.0, 1))
    low_violation = NSGAIndividual(make_result(0.1, 0.1, 2, c1=1.0))
    high_violation = NSGAIndividual(make_result(0.0, 0.0, 3, c1=300.0))
    equal_violation_a = NSGAIndividual(make_result(1.0, 1.0, 4, c1=30.0))
    equal_violation_b = NSGAIndividual(make_result(0.5, 0.5, 5, c2=0.5))
    fronts = fast_non_dominated_sort(
        [feasible, low_violation, high_violation, equal_violation_a, equal_violation_b]
    )
    assert fronts[0] == [feasible]
    assert low_violation.rank == 1
    assert high_violation.rank == 3
    assert equal_violation_a.rank == equal_violation_b.rank


def test_equal_objectives_and_equal_constraint_violation_do_not_dominate() -> None:
    first = NSGAIndividual(make_result(0.5, 0.5, 1, c1=300.0))
    second = NSGAIndividual(make_result(0.5, 0.5, 2, c2=5.0))
    fronts = fast_non_dominated_sort([first, second])
    assert len(fronts) == 1
    assert first.rank == second.rank == 0


def test_crowding_distance_edge_cases_and_constant_ranges() -> None:
    singleton = NSGAIndividual(make_result(0.5, 0.5, 1))
    assign_crowding_distance([singleton])
    assert np.isinf(singleton.crowding_distance)

    pair = [NSGAIndividual(make_result(0.5, 0.5, 1)), NSGAIndividual(make_result(0.6, 0.4, 2))]
    assign_crowding_distance(pair)
    assert all(np.isinf(item.crowding_distance) for item in pair)

    constant = [NSGAIndividual(make_result(0.5, 0.5, i)) for i in range(3)]
    assign_crowding_distance(constant)
    assert [item.crowding_distance for item in constant] == [0.0, 0.0, 0.0]

    varying = [NSGAIndividual(make_result(0.4, 0.9, 1)), NSGAIndividual(make_result(0.5, 0.5, 2)), NSGAIndividual(make_result(0.8, 0.2, 3))]
    assign_crowding_distance(varying)
    assert sum(np.isinf(item.crowding_distance) for item in varying) == 2
    assert varying[1].crowding_distance > 0.0


def test_tournament_prefers_rank_then_crowding_and_reproducible_ties() -> None:
    first = NSGAIndividual(make_result(0.5, 0.5, 1), rank=0, crowding_distance=0.0)
    second = NSGAIndividual(make_result(0.6, 0.4, 2), rank=1, crowding_distance=np.inf)
    assert binary_tournament_select([first, second], np.random.default_rng(1)) is first
    tie_a = NSGAIndividual(make_result(0.5, 0.5, 1), rank=0, crowding_distance=0.0)
    tie_b = NSGAIndividual(make_result(0.6, 0.4, 2), rank=0, crowding_distance=0.0)
    rng_a = np.random.default_rng(77)
    rng_b = np.random.default_rng(77)
    assert binary_tournament_select([tie_a, tie_b], rng_a).decision_vector == binary_tournament_select([tie_a, tie_b], rng_b).decision_vector


def test_repair_and_operators_preserve_bounds_integers_rovers_and_parents() -> None:
    problem = SyntheticProblem()
    rng = np.random.default_rng(12)
    parent_a = problem.upper_bounds + 5.0
    parent_b = problem.lower_bounds - 5.0
    parent_a[16:] = [1, 1, 1, 1]
    parent_b[16:] = [2, 2, 3, 4]
    original_a = parent_a.copy()
    original_b = parent_b.copy()
    repaired = repair_chromosome(problem, parent_a, rng)
    assert np.all(repaired >= problem.lower_bounds)
    assert np.all(repaired <= problem.upper_bounds)
    assert np.all(repaired[10:] == np.rint(repaired[10:]))
    assert len(set(repaired[16:].astype(int))) == 4
    child_a, child_b = mixed_variable_crossover(problem, repaired, parent_b, rng, 1.0)
    mutated = mixed_variable_mutation(problem, child_a, rng, 1.0, 0.1)
    assert np.all(mutated[10:] == np.rint(mutated[10:]))
    assert len(set(mutated[16:].astype(int))) == 4
    assert np.array_equal(parent_a, original_a)
    assert np.array_equal(parent_b, original_b)
    assert child_a.shape == child_b.shape == (20,)


def test_environmental_selection_is_elitist_and_capacity_bounded() -> None:
    combined = [NSGAIndividual(make_result(1.0, 1.0, 1)), NSGAIndividual(make_result(2.0, 2.0, 2)), NSGAIndividual(make_result(0.5, 3.0, 3)), NSGAIndividual(make_result(3.0, 0.5, 4))]
    selected = environmental_selection(combined, 2)
    assert len(selected) == 2
    assert all(item.rank == 0 for item in selected)
    assert {item.result.objectives for item in selected} == {(0.5, 3.0), (3.0, 0.5)}


def test_initial_population_matches_random_search_for_same_seed() -> None:
    first_problem = SyntheticProblem()
    second_problem = SyntheticProblem()
    random_run = RandomSearch(
        first_problem,
        RandomSearchConfig(seed=2026, evaluation_budget=4),
    ).run()
    nsga_run = NSGAII(second_problem, nsga_config(4, population=4, seed=2026)).run()
    random_vectors = [record.decision_vector for record in random_run.evaluations]
    nsga_vectors = [record.decision_vector for record in nsga_run.evaluations]
    assert random_vectors == nsga_vectors
    assert nsga_run.completed_generations == 1
    assert nsga_run.partial_generations == 0


def test_exact_budget_and_partial_generation() -> None:
    run = NSGAII(SyntheticProblem(), nsga_config(10, population=4)).run()
    assert run.evaluator_calls == 10
    assert run.successful_evaluations == 10
    assert run.termination_reason == "evaluation_budget"
    assert run.completed_generations == 2
    assert run.partial_generations == 1
    assert run.generation_stats[-1].phase == "partial"
    assert run.generation_stats[-1].attempted_offspring == 2
    assert len(run.convergence) == 10
    assert [point.hypervolume for point in run.convergence] == sorted(
        point.hypervolume for point in run.convergence
    )


def test_failure_accounting_and_time_limit() -> None:
    failed = NSGAII(SyntheticProblem(fail=True), nsga_config(6, population=3)).run()
    assert failed.evaluator_calls == 6
    assert failed.evaluation_failures == 6
    assert failed.successful_evaluations == 0
    assert failed.termination_reason == "evaluation_budget"

    timed = NSGAII(
        SyntheticProblem(),
        nsga_config(50, population=4, time_limit_seconds=1.0),
        clock=StepClock(),
    ).run()
    assert timed.termination_reason == "time_limit"
    assert timed.evaluator_calls < 50


def test_deterministic_nsga_run() -> None:
    first = NSGAII(SyntheticProblem(), nsga_config(20, population=5, seed=99)).run()
    second = NSGAII(SyntheticProblem(), nsga_config(20, population=5, seed=99)).run()
    assert [record.decision_vector for record in first.evaluations] == [record.decision_vector for record in second.evaluations]
    assert [record.result.objectives for record in first.evaluations if record.result] == [record.result.objectives for record in second.evaluations if record.result]
    assert [item.objectives for item in first.archive.members] == [item.objectives for item in second.archive.members]


def test_nsga_persistence_includes_generation_statistics(tmp_path: Path) -> None:
    store = ExperimentStore.create(tmp_path, nsga_config(8, population=3), algorithm_name="nsga")
    run = NSGAII(SyntheticProblem(), nsga_config(8, population=3)).run(store)
    assert (store.output_directory / "generations.csv").is_file()
    with (store.output_directory / "summary.json").open(encoding="utf-8") as handle:
        summary = json.load(handle, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    assert summary["algorithm"] == "constraint_aware_mixed_variable_nsga_ii"
    assert summary["generation_statistics"]["records"] == len(run.generation_stats)
    with (store.output_directory / "generations.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(run.generation_stats)


def test_small_real_official_nsga_integration(problem: SpOC2Problem) -> None:
    run = NSGAII(problem, nsga_config(2, population=2, seed=8675309)).run()
    assert run.evaluator_calls == 2
    assert run.successful_evaluations == 2
    assert len(run.evaluations[0].result.decision_vector) == 20
