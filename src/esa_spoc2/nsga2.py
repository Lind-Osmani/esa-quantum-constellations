"""A small, sequential, constraint-aware mixed-variable NSGA-II implementation."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from pathlib import Path
from time import perf_counter
from typing import Callable, Protocol, Sequence

import numpy as np
from numpy.typing import NDArray

from .multiobjective import (
    ParetoArchive,
    constrained_dominates,
    esa_scaled_score,
    hypervolume_2d,
)
from .problem import EvaluationResult, SpOC2Problem
from .random_search import (
    CheckpointWriter,
    ConvergenceRecord,
    EvaluationRecord,
)
from .sampling import N_ROVERS, UniformChromosomeSampler


ALGORITHM_NAME = "constraint_aware_mixed_variable_nsga_ii"
SAMPLING_POLICY = "uniform_mixed_variables_with_distinct_rovers"


class NSGAProblem(Protocol):
    dimension: int
    n_continuous: int

    @property
    def lower_bounds(self) -> NDArray[np.float64]: ...

    @property
    def upper_bounds(self) -> NDArray[np.float64]: ...

    def validate_chromosome(self, chromosome): ...

    def evaluate(self, chromosome) -> EvaluationResult: ...


@dataclass(frozen=True, slots=True)
class NSGAIIConfig:
    """Validated controls for one NSGA-II run."""

    seed: int
    population_size: int
    evaluation_budget: int
    time_limit_seconds: float | None = None
    crossover_probability: float = 0.9
    mutation_probability: float | None = None
    mutation_scale: float = 0.1
    checkpoint_interval: int = 25
    max_attempt_multiplier: int = 10

    def __post_init__(self) -> None:
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise TypeError("Seed must be an integer")
        if (
            isinstance(self.population_size, bool)
            or not isinstance(self.population_size, int)
            or self.population_size <= 0
        ):
            raise ValueError("Population size must be a positive integer")
        if (
            isinstance(self.evaluation_budget, bool)
            or not isinstance(self.evaluation_budget, int)
            or self.evaluation_budget <= 0
        ):
            raise ValueError("Evaluation budget must be a positive integer")
        if self.time_limit_seconds is not None and (
            isinstance(self.time_limit_seconds, bool)
            or not isinstance(self.time_limit_seconds, (int, float))
            or not math.isfinite(self.time_limit_seconds)
            or self.time_limit_seconds <= 0
        ):
            raise ValueError("Time limit must be positive when provided")
        for name, value in (
            ("crossover probability", self.crossover_probability),
            ("mutation scale", self.mutation_scale),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0.0
                or (name == "crossover probability" and value > 1.0)
            ):
                raise ValueError(f"Invalid {name}")
        if self.mutation_probability is not None and (
            isinstance(self.mutation_probability, bool)
            or not isinstance(self.mutation_probability, (int, float))
            or not math.isfinite(self.mutation_probability)
            or self.mutation_probability < 0.0
            or self.mutation_probability > 1.0
        ):
            raise ValueError("Invalid mutation probability")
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

    def effective_mutation_probability(self, dimension: int) -> float:
        return 1.0 / dimension if self.mutation_probability is None else float(
            self.mutation_probability
        )


@dataclass(slots=True)
class NSGAIndividual:
    """An evaluated individual plus transient NSGA-II metadata."""

    result: EvaluationResult
    rank: int | None = None
    crowding_distance: float = 0.0
    domination_count: int = 0
    dominated_indices: list[int] = field(default_factory=list)

    @property
    def decision_vector(self) -> tuple[float, ...]:
        return self.result.decision_vector


@dataclass(frozen=True, slots=True)
class GenerationRecord:
    generation: int
    phase: str
    evaluator_calls: int
    attempted_offspring: int
    successful_offspring: int
    population_size: int
    feasible_population: int
    scoring_population: int
    archive_size: int
    scoring_archive_size: int
    hypervolume: float
    esa_score: float
    elapsed_seconds: float


@dataclass(slots=True)
class NSGAIIResult:
    config: NSGAIIConfig
    started_at_utc: str
    algorithm_name: str = ALGORITHM_NAME
    sampling_policy: str = SAMPLING_POLICY
    archive: ParetoArchive = field(default_factory=ParetoArchive)
    evaluations: list[EvaluationRecord] = field(default_factory=list)
    convergence: list[ConvergenceRecord] = field(default_factory=list)
    generation_stats: list[GenerationRecord] = field(default_factory=list)
    final_population: list[NSGAIndividual] = field(default_factory=list)
    attempted_candidates: int = 0
    evaluator_calls: int = 0
    successful_evaluations: int = 0
    invalid_candidates: int = 0
    evaluation_failures: int = 0
    feasible_candidates: int = 0
    scoring_candidates: int = 0
    completed_generations: int = 0
    partial_generations: int = 0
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


def _individual_key(individual: NSGAIndividual) -> tuple[object, ...]:
    return (
        individual.result.j1,
        individual.result.j2,
        individual.result.constraint_violation,
        individual.result.decision_vector,
    )


def fast_non_dominated_sort(
    individuals: Sequence[NSGAIndividual],
) -> list[list[NSGAIndividual]]:
    """Return successive fronts using standard constrained NSGA-II sorting.

    With two objectives this has the standard O(MN²) time bound (M=2) and
    O(N²) worst-case auxiliary storage for the dominated sets.
    """

    population = list(individuals)
    for individual in population:
        individual.rank = None
        individual.domination_count = 0
        individual.dominated_indices.clear()
        individual.crowding_distance = 0.0

    first: list[int] = []
    for i, candidate in enumerate(population):
        for j in range(i + 1, len(population)):
            other = population[j]
            if constrained_dominates(candidate.result, other.result):
                candidate.dominated_indices.append(j)
                other.domination_count += 1
            elif constrained_dominates(other.result, candidate.result):
                other.dominated_indices.append(i)
                candidate.domination_count += 1
        if candidate.domination_count == 0:
            candidate.rank = 0
            first.append(i)

    fronts: list[list[NSGAIndividual]] = []
    current = sorted(first, key=lambda index: _individual_key(population[index]))
    while current:
        front = [population[index] for index in current]
        fronts.append(front)
        next_indices: list[int] = []
        for index in current:
            for dominated_index in population[index].dominated_indices:
                population[dominated_index].domination_count -= 1
                if population[dominated_index].domination_count == 0:
                    population[dominated_index].rank = len(fronts)
                    next_indices.append(dominated_index)
        current = sorted(
            next_indices,
            key=lambda index: _individual_key(population[index]),
        )
    return fronts


def assign_crowding_distance(front: Sequence[NSGAIndividual]) -> None:
    """Assign standard normalized objective crowding distances to one front.

    Constant objective ranges are omitted from the diversity calculation. Thus
    a constant objective cannot arbitrarily make one boundary individual
    preferable. Infeasible fronts use the same objective-space diversity policy;
    constraint violation has already determined their rank via constrained
    dominance.
    """

    members = list(front)
    for individual in members:
        individual.crowding_distance = 0.0
    if len(members) <= 2:
        if len(members) == 2:
            members[0].crowding_distance = math.inf
            members[1].crowding_distance = math.inf
        elif members:
            members[0].crowding_distance = math.inf
        return

    for objective in ("j1", "j2"):
        ordered = sorted(
            members,
            key=lambda item: (getattr(item.result, objective), _individual_key(item)),
        )
        values = [float(getattr(item.result, objective)) for item in ordered]
        objective_range = values[-1] - values[0]
        if objective_range <= 0.0:
            continue
        ordered[0].crowding_distance = math.inf
        ordered[-1].crowding_distance = math.inf
        for index in range(1, len(ordered) - 1):
            if math.isinf(ordered[index].crowding_distance):
                continue
            ordered[index].crowding_distance += (
                values[index + 1] - values[index - 1]
            ) / objective_range


def assign_crowding_distances(fronts: Sequence[Sequence[NSGAIndividual]]) -> None:
    for front in fronts:
        assign_crowding_distance(front)


def binary_tournament_select(
    population: Sequence[NSGAIndividual],
    rng: np.random.Generator,
) -> NSGAIndividual:
    """Select one individual by rank, crowding, then seeded random tie-break."""

    if not population:
        raise ValueError("Cannot select from an empty population")
    if len(population) == 1:
        return population[0]
    first_index, second_index = rng.integers(0, len(population), size=2)
    first = population[int(first_index)]
    second = population[int(second_index)]
    first_rank = math.inf if first.rank is None else first.rank
    second_rank = math.inf if second.rank is None else second.rank
    if first_rank < second_rank:
        return first
    if second_rank < first_rank:
        return second
    if first.crowding_distance > second.crowding_distance:
        return first
    if second.crowding_distance > first.crowding_distance:
        return second
    return first if int(rng.integers(0, 2)) == 0 else second


def repair_chromosome(
    problem: NSGAProblem,
    chromosome: Sequence[float] | NDArray[np.floating],
    rng: np.random.Generator,
) -> NDArray[np.float64]:
    """Repair bounds, integer semantics, and duplicate rover indices.

    Repair is deliberately separate from strict adapter validation. It performs
    no unsupported feasibility repair and never mutates its input.
    """

    vector = np.asarray(chromosome, dtype=float).copy()
    if vector.ndim != 1 or vector.size != problem.dimension:
        raise ValueError(f"Chromosome must have length {problem.dimension}")
    lower = np.asarray(problem.lower_bounds, dtype=float)
    upper = np.asarray(problem.upper_bounds, dtype=float)
    if lower.shape != vector.shape or upper.shape != vector.shape:
        raise ValueError("Problem bounds do not match chromosome")
    n_continuous = int(problem.n_continuous)
    rover_start = problem.dimension - N_ROVERS
    continuous = vector[:n_continuous]
    midpoint = (lower[:n_continuous] + upper[:n_continuous]) / 2.0
    continuous = np.where(np.isfinite(continuous), continuous, midpoint)
    vector[:n_continuous] = np.clip(continuous, lower[:n_continuous], upper[:n_continuous])

    if rover_start < n_continuous:
        raise ValueError("Problem dimension is too small for rover variables")
    integer_slice = vector[n_continuous:rover_start]
    integer_slice = np.where(
        np.isfinite(integer_slice), integer_slice, lower[n_continuous:rover_start]
    )
    vector[n_continuous:rover_start] = np.clip(
        np.rint(integer_slice), lower[n_continuous:rover_start], upper[n_continuous:rover_start]
    )

    rover_low = int(round(lower[rover_start]))
    rover_high = int(round(upper[rover_start]))
    if not np.all(lower[rover_start:] == rover_low) or not np.all(
        upper[rover_start:] == rover_high
    ):
        raise ValueError("Rover bounds must be identical")
    rover_values = np.rint(np.nan_to_num(vector[rover_start:], nan=rover_low))
    rover_values = np.clip(rover_values, rover_low, rover_high).astype(int)
    used: set[int] = set()
    available = set(range(rover_low, rover_high + 1))
    for offset, value in enumerate(rover_values):
        candidate = int(value)
        if candidate in used:
            remaining = sorted(available - used)
            if not remaining:
                raise ValueError("Not enough distinct rover indices")
            candidate = int(remaining[int(rng.integers(0, len(remaining)))])
        rover_values[offset] = candidate
        used.add(candidate)
    vector[rover_start:] = rover_values
    return problem.validate_chromosome(vector)


def mixed_variable_crossover(
    problem: NSGAProblem,
    parent_a: Sequence[float] | NDArray[np.floating],
    parent_b: Sequence[float] | NDArray[np.floating],
    rng: np.random.Generator,
    probability: float = 0.9,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """Apply bounded arithmetic, uniform integer, and discrete rover crossover."""

    a = np.asarray(parent_a, dtype=float)
    b = np.asarray(parent_b, dtype=float)
    if a.shape != (problem.dimension,) or b.shape != (problem.dimension,):
        raise ValueError("Parent chromosomes have the wrong shape")
    child_a = a.copy()
    child_b = b.copy()
    if rng.random() < probability:
        n_continuous = int(problem.n_continuous)
        alpha = rng.random(n_continuous)
        child_a[:n_continuous] = alpha * a[:n_continuous] + (1.0 - alpha) * b[:n_continuous]
        child_b[:n_continuous] = (1.0 - alpha) * a[:n_continuous] + alpha * b[:n_continuous]
        rover_start = problem.dimension - N_ROVERS
        integer_mask = rng.random(rover_start - n_continuous) < 0.5
        integer_a = a[n_continuous:rover_start]
        integer_b = b[n_continuous:rover_start]
        child_a[n_continuous:rover_start] = np.where(integer_mask, integer_a, integer_b)
        child_b[n_continuous:rover_start] = np.where(integer_mask, integer_b, integer_a)
        rover_mask = rng.random(N_ROVERS) < 0.5
        rover_a = a[rover_start:]
        rover_b = b[rover_start:]
        child_a[rover_start:] = np.where(rover_mask, rover_a, rover_b)
        child_b[rover_start:] = np.where(rover_mask, rover_b, rover_a)
    return repair_chromosome(problem, child_a, rng), repair_chromosome(problem, child_b, rng)


def mixed_variable_mutation(
    problem: NSGAProblem,
    chromosome: Sequence[float] | NDArray[np.floating],
    rng: np.random.Generator,
    probability: float | None = None,
    scale: float = 0.1,
) -> NDArray[np.float64]:
    """Mutate continuous, Walker-integer, and rover variables separately."""

    if probability is None:
        probability = 1.0 / problem.dimension
    if probability < 0.0 or probability > 1.0 or scale < 0.0:
        raise ValueError("Mutation probability and scale must be non-negative")
    mutated = np.asarray(chromosome, dtype=float).copy()
    lower = np.asarray(problem.lower_bounds, dtype=float)
    upper = np.asarray(problem.upper_bounds, dtype=float)
    n_continuous = int(problem.n_continuous)
    for index in range(n_continuous):
        if rng.random() < probability:
            mutated[index] += rng.normal(0.0, scale * (upper[index] - lower[index]))
    rover_start = problem.dimension - N_ROVERS
    for index in range(n_continuous, rover_start):
        if rng.random() < probability:
            step = -1 if int(rng.integers(0, 2)) == 0 else 1
            mutated[index] += step
    for index in range(rover_start, problem.dimension):
        if rng.random() < probability:
            mutated[index] = rng.integers(
                int(round(lower[index])), int(round(upper[index])) + 1
            )
    return repair_chromosome(problem, mutated, rng)


def environmental_selection(
    combined: Sequence[NSGAIndividual],
    capacity: int,
) -> list[NSGAIndividual]:
    """Perform elitist NSGA-II survival selection from a combined population."""

    if capacity <= 0:
        raise ValueError("Selection capacity must be positive")
    fronts = fast_non_dominated_sort(combined)
    assign_crowding_distances(fronts)
    selected: list[NSGAIndividual] = []
    for front in fronts:
        if len(selected) + len(front) <= capacity:
            selected.extend(sorted(front, key=_individual_key))
            continue
        remainder = capacity - len(selected)
        ordered = sorted(
            front,
            key=lambda individual: (
                -individual.crowding_distance,
                _individual_key(individual),
            ),
        )
        selected.extend(ordered[:remainder])
        break
    return selected


class NSGAII:
    """Sequential NSGA-II with exact evaluator-call and interruption accounting."""

    def __init__(
        self,
        problem: SpOCProblem,
        config: NSGAIIConfig,
        *,
        sampler: UniformChromosomeSampler | None = None,
        clock: Callable[[], float] = perf_counter,
    ) -> None:
        self.problem = problem
        self.config = config
        self.sampler = sampler or UniformChromosomeSampler(problem, config.seed)
        self.rng = self.sampler.rng
        self.clock = clock

    def run(self, writer: CheckpointWriter | None = None) -> NSGAIIResult:
        started = self.clock()
        run = NSGAIIResult(
            config=self.config,
            started_at_utc=datetime.now(timezone.utc).isoformat(),
        )
        if writer is not None:
            run.output_directory = writer.output_directory
        max_attempts = max(
            self.config.evaluation_budget,
            self.config.evaluation_budget * self.config.max_attempt_multiplier,
        )
        population: list[NSGAIndividual] = []
        generation = 0
        try:
            while (
                len(population) < self.config.population_size
                and run.evaluator_calls < self.config.evaluation_budget
            ):
                if self._stop_requested(run, started, max_attempts):
                    break
                run.attempted_candidates += 1
                candidate = self._sample_candidate(run, started)
                if candidate is None:
                    continue
                individual = self._evaluate_candidate(
                    candidate, run, started, generation=0
                )
                if (
                    writer is not None
                    and run.evaluator_calls
                    and run.evaluator_calls % self.config.checkpoint_interval == 0
                ):
                    writer.checkpoint(run)
                if individual is not None:
                    population.append(individual)

            if population:
                fronts = fast_non_dominated_sort(population)
                assign_crowding_distances(fronts)
                self._record_generation(
                    run,
                    generation=0,
                    phase=(
                        "complete"
                        if len(population) == self.config.population_size
                        else "partial"
                    ),
                    attempted_offspring=0,
                    successful_offspring=len(population),
                    population=population,
                    started=started,
                )
            if len(population) < self.config.population_size:
                if run.termination_reason == "running":
                    run.termination_reason = self._natural_termination(run)
            else:
                while run.evaluator_calls < self.config.evaluation_budget:
                    if self._stop_requested(run, started, max_attempts):
                        break
                    generation += 1
                    requested_offspring = len(population)
                    target = min(
                        requested_offspring,
                        self.config.evaluation_budget - run.evaluator_calls,
                    )
                    offspring: list[NSGAIndividual] = []
                    attempted_offspring = 0
                    while attempted_offspring < target:
                        if self._stop_requested(run, started, max_attempts):
                            break
                        attempted_offspring += 1
                        run.attempted_candidates += 1
                        try:
                            first = binary_tournament_select(population, self.rng)
                            second = binary_tournament_select(population, self.rng)
                            child_a, child_b = mixed_variable_crossover(
                                self.problem,
                                first.decision_vector,
                                second.decision_vector,
                                self.rng,
                                self.config.crossover_probability,
                            )
                            child = child_a if attempted_offspring % 2 else child_b
                            child = mixed_variable_mutation(
                                self.problem,
                                child,
                                self.rng,
                                self.config.effective_mutation_probability(
                                    self.problem.dimension
                                ),
                                self.config.mutation_scale,
                            )
                        except Exception as exc:
                            run.invalid_candidates += 1
                            run.evaluations.append(
                                EvaluationRecord(
                                    attempt=run.attempted_candidates,
                                    evaluator_call=None,
                                    status="invalid_candidate",
                                    elapsed_seconds=self.clock() - started,
                                    error_type=type(exc).__name__,
                                    error_message=str(exc),
                                )
                            )
                            continue
                        individual = self._evaluate_candidate(
                            child, run, started, generation=generation
                        )
                        if (
                            writer is not None
                            and run.evaluator_calls
                            and run.evaluator_calls % self.config.checkpoint_interval == 0
                        ):
                            writer.checkpoint(run)
                        if individual is not None:
                            offspring.append(individual)

                    combined = population + offspring
                    if combined:
                        population = environmental_selection(
                            combined, min(self.config.population_size, len(combined))
                        )
                    phase = (
                        "complete"
                        if attempted_offspring == requested_offspring
                        and run.termination_reason == "running"
                        else "partial"
                    )
                    self._record_generation(
                        run,
                        generation=generation,
                        phase=phase,
                        attempted_offspring=attempted_offspring,
                        successful_offspring=len(offspring),
                        population=population,
                        started=started,
                    )
                    if phase == "partial":
                        break
                    if run.evaluator_calls >= self.config.evaluation_budget:
                        run.termination_reason = "evaluation_budget"
                        break
        except KeyboardInterrupt:
            run.termination_reason = "interrupted"

        if run.termination_reason == "running":
            run.termination_reason = self._natural_termination(run)
        run.final_population = population
        run.elapsed_seconds = self.clock() - started
        run.finished_at_utc = datetime.now(timezone.utc).isoformat()
        if writer is not None:
            writer.finalize(run)
        return run

    def _stop_requested(
        self,
        run: NSGAIIResult,
        started: float,
        max_attempts: int,
    ) -> bool:
        run.elapsed_seconds = self.clock() - started
        if run.termination_reason != "running":
            return True
        if run.evaluator_calls >= self.config.evaluation_budget:
            run.termination_reason = "evaluation_budget"
            return True
        if (
            self.config.time_limit_seconds is not None
            and run.elapsed_seconds >= self.config.time_limit_seconds
        ):
            run.termination_reason = "time_limit"
            return True
        if run.attempted_candidates >= max_attempts:
            run.termination_reason = "attempt_limit"
            return True
        return False

    def _natural_termination(self, run: NSGAIIResult) -> str:
        if run.evaluator_calls >= self.config.evaluation_budget:
            return "evaluation_budget"
        if run.termination_reason != "running":
            return run.termination_reason
        return "attempt_limit"

    def _sample_candidate(
        self,
        run: NSGAIIResult,
        started: float,
    ) -> NDArray[np.float64] | None:
        try:
            sampled = self.sampler.sample()
            return self.problem.validate_chromosome(sampled)
        except Exception as exc:
            run.invalid_candidates += 1
            run.evaluations.append(
                EvaluationRecord(
                    attempt=run.attempted_candidates,
                    evaluator_call=None,
                    status="invalid_candidate",
                    elapsed_seconds=self.clock() - started,
                    error_type=type(exc).__name__,
                    error_message=str(exc),
                )
            )
            return None

    def _evaluate_candidate(
        self,
        candidate: Sequence[float],
        run: NSGAIIResult,
        started: float,
        *,
        generation: int,
    ) -> NSGAIndividual | None:
        del generation  # retained in the call signature for future per-generation logs
        decision_vector = tuple(float(value) for value in candidate)
        run.evaluator_calls += 1
        call = run.evaluator_calls
        try:
            result = self.problem.evaluate(decision_vector)
        except KeyboardInterrupt:
            run.evaluation_failures += 1
            run.evaluations.append(
                EvaluationRecord(
                    attempt=run.attempted_candidates,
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
            return None
        except Exception as exc:
            run.evaluation_failures += 1
            run.evaluations.append(
                EvaluationRecord(
                    attempt=run.attempted_candidates,
                    evaluator_call=call,
                    status="evaluation_failure",
                    elapsed_seconds=self.clock() - started,
                    decision_vector=decision_vector,
                    error_type=type(exc).__name__,
                    error_message=str(exc),
                )
            )
            self._record_convergence(run, started)
            return None
        run.successful_evaluations += 1
        run.feasible_candidates += int(result.physically_feasible)
        run.scoring_candidates += int(result.positive_hypervolume_contribution)
        run.archive.add(result)
        run.evaluations.append(
            EvaluationRecord(
                attempt=run.attempted_candidates,
                evaluator_call=call,
                status="success",
                elapsed_seconds=self.clock() - started,
                decision_vector=result.decision_vector,
                result=result,
            )
        )
        self._record_convergence(run, started)
        return NSGAIndividual(result)

    def _record_convergence(self, run: NSGAIIResult, started: float) -> None:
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

    def _record_generation(
        self,
        run: NSGAIIResult,
        *,
        generation: int,
        phase: str,
        attempted_offspring: int,
        successful_offspring: int,
        population: Sequence[NSGAIndividual],
        started: float,
    ) -> None:
        feasible = sum(item.result.physically_feasible for item in population)
        scoring = sum(item.result.positive_hypervolume_contribution for item in population)
        run.generation_stats.append(
            GenerationRecord(
                generation=generation,
                phase=phase,
                evaluator_calls=run.evaluator_calls,
                attempted_offspring=attempted_offspring,
                successful_offspring=successful_offspring,
                population_size=len(population),
                feasible_population=feasible,
                scoring_population=scoring,
                archive_size=len(run.archive),
                scoring_archive_size=len(run.archive.scoring_members),
                hypervolume=run.hypervolume,
                esa_score=run.esa_score,
                elapsed_seconds=self.clock() - started,
            )
        )
        if phase == "complete":
            run.completed_generations += 1
        else:
            run.partial_generations += 1


__all__ = [
    "ALGORITHM_NAME",
    "SAMPLING_POLICY",
    "GenerationRecord",
    "NSGAII",
    "NSGAIIConfig",
    "NSGAIIResult",
    "NSGAIndividual",
    "assign_crowding_distance",
    "assign_crowding_distances",
    "binary_tournament_select",
    "environmental_selection",
    "fast_non_dominated_sort",
    "mixed_variable_crossover",
    "mixed_variable_mutation",
    "repair_chromosome",
]
