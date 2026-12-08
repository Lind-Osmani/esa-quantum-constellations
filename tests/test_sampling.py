from __future__ import annotations

import numpy as np
import pytest

from esa_spoc2 import SpOC2Problem, UniformChromosomeSampler


def test_reproducible_chromosome_sampling(problem: SpOC2Problem) -> None:
    first = UniformChromosomeSampler(problem, seed=20261208).sample_many(10)
    second = UniformChromosomeSampler(problem, seed=20261208).sample_many(10)
    np.testing.assert_array_equal(first, second)


def test_different_seeds_change_samples(problem: SpOC2Problem) -> None:
    first = UniformChromosomeSampler(problem, seed=1).sample()
    second = UniformChromosomeSampler(problem, seed=2).sample()
    assert not np.array_equal(first, second)


def test_sampled_chromosomes_are_valid(problem: SpOC2Problem) -> None:
    samples = UniformChromosomeSampler(problem, seed=42).sample_many(100)
    assert samples.shape == (100, 20)
    for sample in samples:
        np.testing.assert_array_equal(problem.validate_chromosome(sample), sample)


def test_sampled_integer_variables_are_integral(problem: SpOC2Problem) -> None:
    samples = UniformChromosomeSampler(problem, seed=43).sample_many(100)
    integer_values = samples[:, problem.n_continuous :]
    np.testing.assert_array_equal(integer_values, np.rint(integer_values))


def test_sampled_rover_indices_are_distinct(problem: SpOC2Problem) -> None:
    samples = UniformChromosomeSampler(problem, seed=44).sample_many(100)
    assert all(len(set(sample[-4:])) == 4 for sample in samples)


def test_zero_samples_has_expected_shape(problem: SpOC2Problem) -> None:
    samples = UniformChromosomeSampler(problem, seed=45).sample_many(0)
    assert samples.shape == (0, problem.dimension)


@pytest.mark.parametrize("count", [-1, 1.5, True])
def test_invalid_sample_count(problem: SpOC2Problem, count) -> None:
    sampler = UniformChromosomeSampler(problem, seed=46)
    with pytest.raises((TypeError, ValueError)):
        sampler.sample_many(count)
