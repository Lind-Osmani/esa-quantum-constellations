"""Sequential, reproducible uniform Random Search for ESA SpOC 2."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from pathlib import Path
from time import perf_counter
from typing import Callable, Protocol

from .multiobjective import ParetoArchive, esa_scaled_score, hypervolume_2d
from .problem import ChromosomeValidationError, EvaluationResult, SpOC2Problem
from .sampling import UniformChromosomeSampler


ALGORITHM_NAME = "uniform_random_search"
SAMPLING_POLICY = "uniform_mixed_variables_with_distinct_rovers"


class CheckpointWriter(Protocol):
    """Minimal persistence interface used by the search loop."""

    output_directory: Path

    def checkpoint(self, run: "RandomSearchResult") -> None: ...

    def finalize(self, run: "RandomSearchResult") -> None: ...


class Sampler(Protocol):
    def sample(self): ...


@dataclass(frozen=True, slots=True)
class RandomSearchConfig:
    """Validated controls for one Random Search run."""

    seed: int
    evaluation_budget: int
    time_limit_seconds: float | None = None
    checkpoint_interval: int = 25
    max_attempt_multiplier: int = 10

    def __post_init__(self) -> None:
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise TypeError("Seed must be an integer")
        if (
            isinstance(self.evaluation_budget, bool)
            or not isinstance(self.evaluation_budget, int)
            or self.evaluation_budget <= 0
        ):
            raise ValueError("Evaluation budget must be a positive integer")
        if self.time_limit_seconds is not None:
            if (
                isinstance(self.time_limit_seconds, bool)
                or not isinstance(self.time_limit_seconds, (int, float))
                or not math.isfinite(self.time_limit_seconds)
                or self.time_limit_seconds <= 0
            ):
                raise ValueError("Time limit must be positive when provided")
        if (
            isinstance(self.checkpoint_interval, bool)
            or not isinstance(self.checkpoint_interval, int)
            or self.checkpoint_interval <= 0
        ):
            raise ValueError("Checkpoint interval must be a positive integer")
        if (
            isinstance(self.max_attempt_multiplier, bool)
            or not isinstance(self.max_attempt_multiplier, int)
            or self.max_attempt_multiplier <= 0
        ):
            raise ValueError("Maximum-attempt multiplier must be a positive integer")


@dataclass(frozen=True, slots=True)
class EvaluationRecord:
    """One sampling/evaluation attempt, including explicit failure details."""

    attempt: int
    evaluator_call: int | None
    status: str
    elapsed_seconds: float
    decision_vector: tuple[float, ...] | None = None
    result: EvaluationResult | None = None
    error_type: str | None = None
    error_message: str | None = None


@dataclass(frozen=True, slots=True)
class ConvergenceRecord:
    """Archive state after an actual evaluator call."""

    evaluator_calls: int
    elapsed_seconds: float
    archive_size: int
    scoring_archive_size: int
    hypervolume: float
    esa_score: float


@dataclass(slots=True)
class RandomSearchResult:
    """Complete in-memory result, retained and checkpointed during a run."""

    config: RandomSearchConfig
    started_at_utc: str
    algorithm_name: str = ALGORITHM_NAME
    sampling_policy: str = SAMPLING_POLICY
    archive: ParetoArchive = field(default_factory=ParetoArchive)
    evaluations: list[EvaluationRecord] = field(default_factory=list)
    convergence: list[ConvergenceRecord] = field(default_factory=list)
    attempted_candidates: int = 0
    evaluator_calls: int = 0
    successful_evaluations: int = 0
    invalid_candidates: int = 0
    evaluation_failures: int = 0
    feasible_candidates: int = 0
    scoring_candidates: int = 0
    elapsed_seconds: float = 0.0
    termination_reason: str = "running"
    finished_at_utc: str | None = None
    output_directory: Path | None = None

    @property
    def hypervolume(self) -> float:
        return hypervolume_2d(self.archive.members)

    @property
    def esa_score(self) -> float:
        return esa_scaled_score(self.archive.members)


class RandomSearch:
    """Sequential uniform baseline with explicit call-budget accounting.

    Sampling and official evaluation dominate runtime. Archive insertion is
    O(a) and hypervolume recording is O(a log a) per successful call, where
    ``a`` is the current feasible archive size. Memory is O(B + a), where
    ``B`` is the actual evaluator-call budget.
    """

    def __init__(
        self,
        problem: SpOC2Problem,
        config: RandomSearchConfig,
        *,
        sampler: Sampler | None = None,
        clock: Callable[[], float] = perf_counter,
    ) -> None:
        self.problem = problem
        self.config = config
        self.sampler = sampler or UniformChromosomeSampler(problem, config.seed)
        self.clock = clock

    def run(self, writer: CheckpointWriter | None = None) -> RandomSearchResult:
        started = self.clock()
        run = RandomSearchResult(
            config=self.config,
            started_at_utc=datetime.now(timezone.utc).isoformat(),
        )
        if writer is not None:
            run.output_directory = writer.output_directory

        max_attempts = max(
            self.config.evaluation_budget,
            self.config.evaluation_budget * self.config.max_attempt_multiplier,
        )

        try:
            while True:
                run.elapsed_seconds = self.clock() - started
                if run.evaluator_calls >= self.config.evaluation_budget:
                    run.termination_reason = "evaluation_budget"
                    break
                if (
                    self.config.time_limit_seconds is not None
                    and run.elapsed_seconds >= self.config.time_limit_seconds
                ):
                    run.termination_reason = "time_limit"
                    break
                if run.attempted_candidates >= max_attempts:
                    run.termination_reason = "attempt_limit"
                    break

                run.attempted_candidates += 1
                attempt = run.attempted_candidates
                try:
                    sampled = self.sampler.sample()
                    validated = self.problem.validate_chromosome(sampled)
                    decision_vector = tuple(float(value) for value in validated)
                except KeyboardInterrupt:
                    run.termination_reason = "interrupted"
                    break
                except Exception as exc:
                    run.invalid_candidates += 1
                    run.evaluations.append(
                        EvaluationRecord(
                            attempt=attempt,
                            evaluator_call=None,
                            status="invalid_candidate",
                            elapsed_seconds=self.clock() - started,
                            error_type=type(exc).__name__,
                            error_message=str(exc),
                        )
                    )
                    continue

                run.evaluator_calls += 1
                call = run.evaluator_calls
                try:
                    result = self.problem.evaluate(decision_vector)
                except KeyboardInterrupt:
                    run.evaluation_failures += 1
                    run.evaluations.append(
                        EvaluationRecord(
                            attempt=attempt,
                            evaluator_call=call,
                            status="evaluation_interrupted",
                            elapsed_seconds=self.clock() - started,
                            decision_vector=decision_vector,
                            error_type="KeyboardInterrupt",
                            error_message="Evaluation interrupted by user",
                        )
                    )
                    self._record_convergence(run, started)
                    run.termination_reason = "interrupted"
                    break
                except Exception as exc:
                    run.evaluation_failures += 1
                    run.evaluations.append(
                        EvaluationRecord(
                            attempt=attempt,
                            evaluator_call=call,
                            status="evaluation_failure",
                            elapsed_seconds=self.clock() - started,
                            decision_vector=decision_vector,
                            error_type=type(exc).__name__,
                            error_message=str(exc),
                        )
                    )
                else:
                    run.successful_evaluations += 1
                    if result.physically_feasible:
                        run.feasible_candidates += 1
                    if result.positive_hypervolume_contribution:
                        run.scoring_candidates += 1
                    run.archive.add(result)
                    run.evaluations.append(
                        EvaluationRecord(
                            attempt=attempt,
                            evaluator_call=call,
                            status="success",
                            elapsed_seconds=self.clock() - started,
                            decision_vector=result.decision_vector,
                            result=result,
                        )
                    )

                self._record_convergence(run, started)
                if (
                    writer is not None
                    and call % self.config.checkpoint_interval == 0
                ):
                    writer.checkpoint(run)
        except KeyboardInterrupt:
            run.termination_reason = "interrupted"

        run.elapsed_seconds = self.clock() - started
        run.finished_at_utc = datetime.now(timezone.utc).isoformat()
        if writer is not None:
            writer.finalize(run)
        return run

    def _record_convergence(
        self,
        run: RandomSearchResult,
        started: float,
    ) -> None:
        run.elapsed_seconds = self.clock() - started
        run.convergence.append(
            ConvergenceRecord(
                evaluator_calls=run.evaluator_calls,
                elapsed_seconds=run.elapsed_seconds,
                archive_size=len(run.archive),
                scoring_archive_size=len(run.archive.scoring_members),
                hypervolume=run.hypervolume,
                esa_score=run.esa_score,
            )
        )
