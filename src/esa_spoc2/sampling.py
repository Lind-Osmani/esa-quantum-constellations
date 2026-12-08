"""Deterministic baseline sampling for the verified mixed-variable chromosome."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from .problem import SpOC2Problem


N_ROVERS = 4


class UniformChromosomeSampler:
    """Uniformly sample official continuous and inclusive integer bounds."""

    def __init__(self, problem: SpOC2Problem, seed: int) -> None:
        self.problem = problem
        self.rng = np.random.default_rng(seed)

    def sample(self) -> NDArray[np.float64]:
        lower = self.problem.lower_bounds
        upper = self.problem.upper_bounds
        n_continuous = self.problem.n_continuous
        chromosome = np.empty(self.problem.dimension, dtype=float)

        chromosome[:n_continuous] = self.rng.uniform(
            lower[:n_continuous],
            upper[:n_continuous],
        )

        integer_start = n_continuous
        rover_start = self.problem.dimension - N_ROVERS
        for index in range(integer_start, rover_start):
            chromosome[index] = self.rng.integers(
                int(lower[index]),
                int(upper[index]) + 1,
            )

        rover_low = int(lower[rover_start])
        rover_high = int(upper[rover_start])
        if not np.all(lower[rover_start:] == rover_low) or not np.all(
            upper[rover_start:] == rover_high
        ):
            raise RuntimeError("Official rover-index bounds are not identical")
        chromosome[rover_start:] = self.rng.choice(
            np.arange(rover_low, rover_high + 1),
            size=N_ROVERS,
            replace=False,
        )

        return self.problem.validate_chromosome(chromosome)

    def sample_many(self, count: int) -> NDArray[np.float64]:
        if isinstance(count, bool) or not isinstance(count, (int, np.integer)):
            raise TypeError("Sample count must be an integer")
        if count < 0:
            raise ValueError("Sample count must be non-negative")
        if count == 0:
            return np.empty((0, self.problem.dimension), dtype=float)
        return np.vstack([self.sample() for _ in range(int(count))])
