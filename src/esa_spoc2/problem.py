"""Strict adapter around ESA's unmodified SpOC 2 evaluator."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import importlib.util
import os
from pathlib import Path
from time import perf_counter
from types import ModuleType
from typing import Iterator, Sequence

import numpy as np
from numpy.typing import NDArray


EXPECTED_DIMENSION = 20
EXPECTED_OBJECTIVES = 2
EXPECTED_INEQUALITY_CONSTRAINTS = 2
EXPECTED_INTEGER_VARIABLES = 10
HYPERVOLUME_REFERENCE = (1.2, 1.4)


class ChromosomeValidationError(ValueError):
    """Raised when a chromosome does not satisfy the evaluator contract."""


class EvaluationError(RuntimeError):
    """Raised when the official evaluator fails or returns invalid output."""


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    """A validated result returned by the official evaluator."""

    decision_vector: tuple[float, ...]
    j1: float
    j2: float
    c1: float
    c2: float
    physically_feasible: bool
    constraint_violation: float
    positive_hypervolume_contribution: bool
    runtime_seconds: float

    @property
    def chromosome(self) -> tuple[float, ...]:
        """Backward-readable alias for the original decision vector."""

        return self.decision_vector

    @property
    def objectives(self) -> tuple[float, float]:
        return self.j1, self.j2

    @property
    def constraints(self) -> tuple[float, float]:
        return self.c1, self.c2


def normalized_constraint_violation(c1: float, c2: float) -> float:
    """Return ESA constraint violations normalized by their physical limits."""

    return max(0.0, float(c1)) / 3000.0 + max(0.0, float(c2)) / 50.0


def is_physically_feasible(c1: float, c2: float) -> bool:
    """Return whether both official inequality constraints are satisfied."""

    return float(c1) <= 0.0 and float(c2) <= 0.0


def contributes_positive_hypervolume(
    j1: float,
    j2: float,
    physically_feasible: bool,
) -> bool:
    """Apply the official strict hypervolume-reference filtering rule."""

    return (
        physically_feasible
        and float(j1) < HYPERVOLUME_REFERENCE[0]
        and float(j2) < HYPERVOLUME_REFERENCE[1]
    )


@contextmanager
def _working_directory(path: Path) -> Iterator[None]:
    """Temporarily satisfy the official evaluator's hard-coded data path."""

    original = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(original)


class SpOC2Problem:
    """Validated interface to the authentic ESA constellation evaluator.

    Loading requires one temporary working-directory change because the official
    constructor opens ``./data/spoc2/constellations/rovers.txt``. Fitness calls
    never change the process working directory.
    """

    def __init__(self, project_root: Path | None = None) -> None:
        self.project_root = (
            Path(project_root).resolve()
            if project_root is not None
            else Path(__file__).resolve().parents[2]
        )
        self.evaluator_path = (
            self.project_root
            / "external"
            / "esa"
            / "original"
            / "constellations_udp.py"
        )
        self.dataset_path = (
            self.project_root
            / "data"
            / "spoc2"
            / "constellations"
            / "rovers.txt"
        )
        self._check_required_files()
        self._configure_cache_paths()
        self._module = self._load_official_module()
        self._evaluator = self._module.udp
        self._read_and_verify_contract()

    def _check_required_files(self) -> None:
        for path in (self.evaluator_path, self.dataset_path):
            if not path.is_file():
                raise EvaluationError(f"Required official file not found: {path}")

    def _configure_cache_paths(self) -> None:
        cache_root = self.project_root / ".cache"
        matplotlib_cache = cache_root / "matplotlib"
        matplotlib_cache.mkdir(parents=True, exist_ok=True)
        os.environ.setdefault("MPLBACKEND", "Agg")
        os.environ.setdefault("XDG_CACHE_HOME", str(cache_root))
        os.environ.setdefault("MPLCONFIGDIR", str(matplotlib_cache))

    def _load_official_module(self) -> ModuleType:
        spec = importlib.util.spec_from_file_location(
            "esa_spoc2_official_adapter_source",
            self.evaluator_path,
        )
        if spec is None or spec.loader is None:
            raise EvaluationError(f"Cannot load evaluator from {self.evaluator_path}")

        module = importlib.util.module_from_spec(spec)
        try:
            with _working_directory(self.project_root):
                spec.loader.exec_module(module)
        except Exception as exc:
            raise EvaluationError("Official evaluator initialization failed") from exc
        return module

    def _read_and_verify_contract(self) -> None:
        lower, upper = self._evaluator.get_bounds()
        self._lower_bounds = np.asarray(lower, dtype=float)
        self._upper_bounds = np.asarray(upper, dtype=float)
        self.dimension = int(self._lower_bounds.size)
        self.n_objectives = int(self._evaluator.get_nobj())
        self.n_constraints = int(self._evaluator.get_nic())
        self.n_integer = int(self._evaluator.get_nix())
        self.n_continuous = self.dimension - self.n_integer

        observed = (
            self.dimension,
            self.n_objectives,
            self.n_constraints,
            self.n_integer,
        )
        expected = (
            EXPECTED_DIMENSION,
            EXPECTED_OBJECTIVES,
            EXPECTED_INEQUALITY_CONSTRAINTS,
            EXPECTED_INTEGER_VARIABLES,
        )
        if self._upper_bounds.shape != self._lower_bounds.shape or observed != expected:
            raise EvaluationError(
                f"Unexpected official evaluator contract: observed={observed}, expected={expected}"
            )
        if not np.all(np.isfinite(self._lower_bounds)) or not np.all(
            np.isfinite(self._upper_bounds)
        ):
            raise EvaluationError("Official evaluator returned non-finite bounds")
        if np.any(self._lower_bounds > self._upper_bounds):
            raise EvaluationError("Official evaluator returned inverted bounds")

        integer_lower = self._lower_bounds[self.n_continuous :]
        integer_upper = self._upper_bounds[self.n_continuous :]
        if not np.all(integer_lower == np.rint(integer_lower)) or not np.all(
            integer_upper == np.rint(integer_upper)
        ):
            raise EvaluationError("Official integer-variable bounds are not integral")

        self._lower_bounds.setflags(write=False)
        self._upper_bounds.setflags(write=False)

    @property
    def lower_bounds(self) -> NDArray[np.float64]:
        return self._lower_bounds.copy()

    @property
    def upper_bounds(self) -> NDArray[np.float64]:
        return self._upper_bounds.copy()

    @property
    def official_example(self) -> tuple[float, ...]:
        return tuple(float(value) for value in self._evaluator.example())

    def validate_chromosome(
        self,
        chromosome: Sequence[float] | NDArray[np.floating],
    ) -> NDArray[np.float64]:
        """Validate without rounding, clipping, truncating, or repairing input."""

        try:
            vector = np.asarray(chromosome, dtype=float)
        except (TypeError, ValueError) as exc:
            raise ChromosomeValidationError("Chromosome must be numeric") from exc

        if vector.ndim != 1 or vector.size != self.dimension:
            raise ChromosomeValidationError(
                f"Chromosome must be one-dimensional with length {self.dimension}; "
                f"received shape {vector.shape}"
            )
        if not np.all(np.isfinite(vector)):
            raise ChromosomeValidationError("Chromosome values must all be finite")

        below = np.flatnonzero(vector < self._lower_bounds)
        above = np.flatnonzero(vector > self._upper_bounds)
        if below.size or above.size:
            invalid = sorted(set(below.tolist() + above.tolist()))
            raise ChromosomeValidationError(
                f"Chromosome values outside official bounds at indices {invalid}"
            )

        integer_values = vector[self.n_continuous :]
        fractional = np.flatnonzero(integer_values != np.rint(integer_values))
        if fractional.size:
            indices = (fractional + self.n_continuous).tolist()
            raise ChromosomeValidationError(
                f"Integer variables must be integer-valued at indices {indices}"
            )
        return vector.copy()

    def evaluate(
        self,
        chromosome: Sequence[float] | NDArray[np.floating],
    ) -> EvaluationResult:
        """Validate and evaluate one chromosome using ESA's unchanged fitness method."""

        vector = self.validate_chromosome(chromosome)
        started = perf_counter()
        try:
            raw_values = self._evaluator.fitness(vector.tolist())
        except Exception as exc:
            raise EvaluationError("Official evaluator fitness call failed") from exc
        runtime_seconds = perf_counter() - started

        try:
            values = np.asarray(raw_values, dtype=float)
        except (TypeError, ValueError) as exc:
            raise EvaluationError("Official evaluator returned non-numeric output") from exc
        expected_size = self.n_objectives + self.n_constraints
        if values.ndim != 1 or values.size != expected_size:
            raise EvaluationError(
                f"Official evaluator returned shape {values.shape}; expected ({expected_size},)"
            )
        if not np.all(np.isfinite(values)):
            raise EvaluationError("Official evaluator returned non-finite output")

        j1, j2, c1, c2 = (float(value) for value in values)
        feasible = is_physically_feasible(c1, c2)
        return EvaluationResult(
            decision_vector=tuple(float(value) for value in vector),
            j1=j1,
            j2=j2,
            c1=c1,
            c2=c2,
            physically_feasible=feasible,
            constraint_violation=normalized_constraint_violation(c1, c2),
            positive_hypervolume_contribution=contributes_positive_hypervolume(
                j1,
                j2,
                feasible,
            ),
            runtime_seconds=runtime_seconds,
        )
