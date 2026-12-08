from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from esa_spoc2 import (
    EvaluationError,
    EvaluationResult,
    RandomSearch,
    RandomSearchConfig,
    SpOC2Problem,
    contributes_positive_hypervolume,
    is_physically_feasible,
    normalized_constraint_violation,
)
from esa_spoc2.persistence import ExperimentStore


class SyntheticProblem:
    dimension = 20
    n_continuous = 10
    n_integer = 10

    def __init__(self, *, scoring: bool = True, fail: bool = False) -> None:
        self._lower = np.array([0.0] * 10 + [0.0] * 10)
        self._upper = np.array([1.0] * 10 + [3.0] * 6 + [9.0] * 4)
        self.scoring = scoring
        self.fail = fail
        self.received: list[tuple[float, ...]] = []

    @property
    def lower_bounds(self):
        return self._lower.copy()

    @property
    def upper_bounds(self):
        return self._upper.copy()

    def validate_chromosome(self, chromosome):
        vector = np.asarray(chromosome, dtype=float)
        if vector.shape != (20,) or not np.all(np.isfinite(vector)):
            raise ValueError("invalid synthetic chromosome")
        if np.any(vector < self._lower) or np.any(vector > self._upper):
            raise ValueError("invalid synthetic chromosome")
        if np.any(vector[10:] != np.rint(vector[10:])):
            raise ValueError("invalid synthetic chromosome")
        return vector.copy()

    def evaluate(self, chromosome) -> EvaluationResult:
        if self.fail:
            raise EvaluationError("synthetic evaluator failure")
        vector = tuple(float(value) for value in self.validate_chromosome(chromosome))
        self.received.append(vector)
        j1 = 0.2 + 0.8 * vector[0]
        j2 = 1.0 - 0.8 * vector[0]
        if not self.scoring:
            j1 += 2.0
        c1 = -1.0
        c2 = -1.0
        feasible = is_physically_feasible(c1, c2)
        return EvaluationResult(
            decision_vector=vector,
            j1=j1,
            j2=j2,
            c1=c1,
            c2=c2,
            physically_feasible=feasible,
            constraint_violation=normalized_constraint_violation(c1, c2),
            positive_hypervolume_contribution=contributes_positive_hypervolume(
                j1, j2, feasible
            ),
            runtime_seconds=0.001,
        )


class InvalidThenValidSampler:
    def __init__(self, invalid_count: int) -> None:
        self.invalid_count = invalid_count
        self.calls = 0

    def sample(self):
        self.calls += 1
        if self.calls <= self.invalid_count:
            raise ValueError("synthetic invalid candidate")
        return np.zeros(20)


class AlwaysInvalidSampler:
    def sample(self):
        raise ValueError("always invalid")


class StepClock:
    def __init__(self, step: float = 0.25) -> None:
        self.value = -step
        self.step = step

    def __call__(self) -> float:
        self.value += self.step
        return self.value


class CountingStore(ExperimentStore):
    def __init__(self, output_directory: Path) -> None:
        super().__init__(output_directory)
        self.checkpoints = 0

    def checkpoint(self, run) -> None:
        self.checkpoints += 1
        super().checkpoint(run)


def config(
    budget: int,
    *,
    seed: int = 42,
    time_limit: float | None = None,
    checkpoint: int = 25,
    max_attempt_multiplier: int = 10,
) -> RandomSearchConfig:
    return RandomSearchConfig(
        seed=seed,
        evaluation_budget=budget,
        time_limit_seconds=time_limit,
        checkpoint_interval=checkpoint,
        max_attempt_multiplier=max_attempt_multiplier,
    )


def test_exact_evaluation_budget_and_archive_updates() -> None:
    run = RandomSearch(SyntheticProblem(), config(12)).run()
    assert run.termination_reason == "evaluation_budget"
    assert run.attempted_candidates == 12
    assert run.evaluator_calls == 12
    assert run.successful_evaluations == 12
    assert run.evaluation_failures == 0
    assert len(run.archive) == 12
    assert len(run.convergence) == 12


def test_deterministic_candidates_objectives_and_archive() -> None:
    first = RandomSearch(SyntheticProblem(), config(10, seed=20261208)).run()
    second = RandomSearch(SyntheticProblem(), config(10, seed=20261208)).run()
    first_results = [record.result for record in first.evaluations]
    second_results = [record.result for record in second.evaluations]
    assert [item.decision_vector for item in first_results] == [
        item.decision_vector for item in second_results
    ]
    assert [item.objectives for item in first_results] == [
        item.objectives for item in second_results
    ]
    assert [item.decision_vector for item in first.archive.members] == [
        item.decision_vector for item in second.archive.members
    ]


def test_different_seeds_change_random_search_candidates() -> None:
    first = RandomSearch(SyntheticProblem(), config(2, seed=1)).run()
    second = RandomSearch(SyntheticProblem(), config(2, seed=2)).run()
    assert first.evaluations[0].decision_vector != second.evaluations[0].decision_vector


def test_hypervolume_is_non_decreasing_and_score_has_official_sign() -> None:
    run = RandomSearch(SyntheticProblem(), config(15)).run()
    hypervolumes = [item.hypervolume for item in run.convergence]
    assert hypervolumes == sorted(hypervolumes)
    assert run.hypervolume > 0.0
    assert run.esa_score == pytest.approx(-10_000.0 * run.hypervolume)
    assert run.esa_score < 0.0


def test_time_limit_termination_uses_actual_calls() -> None:
    run = RandomSearch(
        SyntheticProblem(),
        config(100, time_limit=1.0),
        clock=StepClock(),
    ).run()
    assert run.termination_reason == "time_limit"
    assert 0 < run.evaluator_calls < 100
    assert len(run.convergence) == run.evaluator_calls


def test_evaluation_failures_count_toward_budget() -> None:
    run = RandomSearch(SyntheticProblem(fail=True), config(5)).run()
    assert run.termination_reason == "evaluation_budget"
    assert run.evaluator_calls == 5
    assert run.evaluation_failures == 5
    assert run.successful_evaluations == 0
    assert all(record.status == "evaluation_failure" for record in run.evaluations)
    assert [item.hypervolume for item in run.convergence] == [0.0] * 5


def test_invalid_candidates_are_separate_from_evaluator_calls() -> None:
    sampler = InvalidThenValidSampler(invalid_count=2)
    run = RandomSearch(SyntheticProblem(), config(3), sampler=sampler).run()
    assert run.attempted_candidates == 5
    assert run.invalid_candidates == 2
    assert run.evaluator_calls == 3
    assert run.successful_evaluations == 3
    assert [record.status for record in run.evaluations[:2]] == [
        "invalid_candidate",
        "invalid_candidate",
    ]


def test_attempt_limit_prevents_infinite_invalid_sampling() -> None:
    run = RandomSearch(
        SyntheticProblem(),
        config(2, max_attempt_multiplier=3),
        sampler=AlwaysInvalidSampler(),
    ).run()
    assert run.termination_reason == "attempt_limit"
    assert run.attempted_candidates == 6
    assert run.invalid_candidates == 6
    assert run.evaluator_calls == 0


def test_empty_scoring_archive_is_valid() -> None:
    run = RandomSearch(SyntheticProblem(scoring=False), config(6)).run()
    assert run.feasible_candidates == 6
    assert run.scoring_candidates == 0
    assert run.archive.scoring_members == ()
    assert run.hypervolume == 0.0
    assert run.esa_score == 0.0


def test_checkpoint_and_final_artifacts_are_valid(tmp_path: Path) -> None:
    output = tmp_path / "run"
    output.mkdir()
    store = CountingStore(output)
    run = RandomSearch(SyntheticProblem(), config(3, checkpoint=1)).run(store)
    assert store.checkpoints == 3

    expected = {
        "summary.json",
        "evaluations.csv",
        "pareto_front.json",
        "pareto_front.csv",
        "convergence.csv",
        "objective_space.png",
        "hypervolume_convergence.png",
    }
    assert expected <= {path.name for path in output.iterdir()}

    def reject_constant(value: str):
        raise ValueError(f"Non-finite JSON constant: {value}")

    with (output / "summary.json").open(encoding="utf-8") as handle:
        summary = json.load(handle, parse_constant=reject_constant)
    with (output / "pareto_front.json").open(encoding="utf-8") as handle:
        pareto = json.load(handle, parse_constant=reject_constant)
    assert summary["counts"]["actual_evaluator_calls"] == 3
    assert summary["termination_reason"] == "evaluation_budget"
    assert pareto["full_feasible_archive"]

    with (output / "evaluations.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3
    assert json.loads(rows[0]["decision_vector"]) == list(
        run.evaluations[0].result.decision_vector
    )
    with (output / "convergence.csv").open(newline="", encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == 3


def test_unique_experiment_directories(tmp_path: Path) -> None:
    first = ExperimentStore.create(tmp_path, config(1))
    second = ExperimentStore.create(tmp_path, config(1))
    assert first.output_directory != second.output_directory
    assert first.output_directory.is_dir()
    assert second.output_directory.is_dir()


def test_existing_experiment_artifacts_are_never_overwritten(tmp_path: Path) -> None:
    output = tmp_path / "existing"
    output.mkdir()
    (output / "summary.json").write_text("{}", encoding="utf-8")
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        ExperimentStore(output)


def test_original_decision_vectors_are_preserved() -> None:
    problem = SyntheticProblem()
    run = RandomSearch(problem, config(4)).run()
    recorded = [record.result.decision_vector for record in run.evaluations]
    assert recorded == problem.received
    assert all(record.decision_vector == record.result.decision_vector for record in run.evaluations)


def test_one_call_real_official_evaluator_integration(problem: SpOC2Problem) -> None:
    run = RandomSearch(problem, config(1, seed=8675309)).run()
    assert run.termination_reason == "evaluation_budget"
    assert run.evaluator_calls == 1
    assert run.successful_evaluations == 1
    assert run.evaluations[0].result is not None
    assert len(run.evaluations[0].result.decision_vector) == 20
