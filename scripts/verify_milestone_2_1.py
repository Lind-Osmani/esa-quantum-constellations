#!/usr/bin/env python3
"""Run Milestone 2.1 regression, sampling, checksum, and timing checks."""

from __future__ import annotations

import hashlib
from pathlib import Path
import sys

import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from esa_spoc2 import SpOC2Problem, UniformChromosomeSampler  # noqa: E402


EXPECTED_EXAMPLE = np.array(
    [
        8.3578901423071521,
        0.014,
        -4526.9940323111286,
        -1027.4580730776868,
    ]
)
EXPECTED_CHECKSUMS = {
    "external/esa/original/constellations_udp.py": (
        "88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131"
    ),
    "data/spoc2/constellations/rovers.txt": (
        "aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceabac5bd94c17cd08"
    ),
}
SAMPLE_SEED = 20261208


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def representative_chromosome(
    example: tuple[float, ...],
    s1: int,
    p1: int,
    s2: int,
    p2: int,
) -> list[float]:
    chromosome = list(example)
    chromosome[10:16] = [s1, p1, 1, s2, p2, 1]
    return chromosome


def main() -> None:
    problem = SpOC2Problem(PROJECT_ROOT)

    example_result = problem.evaluate(problem.official_example)
    example_values = np.array(
        [
            example_result.j1,
            example_result.j2,
            example_result.c1,
            example_result.c2,
        ]
    )
    if not np.allclose(example_values, EXPECTED_EXAMPLE, rtol=1e-13, atol=1e-12):
        raise AssertionError("Official example no longer matches the Milestone 1 regression")

    print("official_example:")
    print(f"  j1: {example_result.j1:.17g}")
    print(f"  j2: {example_result.j2:.17g}")
    print(f"  c1: {example_result.c1:.17g}")
    print(f"  c2: {example_result.c2:.17g}")
    print(f"  physically_feasible: {example_result.physically_feasible}")
    print(
        "  positive_hypervolume_contribution: "
        f"{example_result.positive_hypervolume_contribution}"
    )
    print(f"  evaluation_seconds: {example_result.runtime_seconds:.9f}")

    first_samples = UniformChromosomeSampler(problem, SAMPLE_SEED).sample_many(100)
    repeated_samples = UniformChromosomeSampler(problem, SAMPLE_SEED).sample_many(100)
    reproducible = np.array_equal(first_samples, repeated_samples)
    all_valid = all(
        np.array_equal(problem.validate_chromosome(sample), sample)
        for sample in first_samples
    )
    distinct_rovers = all(len(set(sample[-4:])) == 4 for sample in first_samples)
    sample_digest = hashlib.sha256(first_samples.astype("<f8").tobytes()).hexdigest()
    if not (reproducible and all_valid and distinct_rovers):
        raise AssertionError("Deterministic sampling verification failed")

    print("sampling:")
    print(f"  seed: {SAMPLE_SEED}")
    print(f"  shape: {first_samples.shape}")
    print(f"  reproducible: {reproducible}")
    print(f"  all_valid: {all_valid}")
    print(f"  all_rover_sets_distinct: {distinct_rovers}")
    print(f"  sha256_float64_bytes: {sample_digest}")

    benchmark_cases = {
        "small": representative_chromosome(problem.official_example, 4, 2, 4, 2),
        "medium": representative_chromosome(problem.official_example, 7, 6, 7, 6),
        "large": representative_chromosome(problem.official_example, 10, 10, 10, 10),
    }
    print("benchmarks:")
    for name, chromosome in benchmark_cases.items():
        result = problem.evaluate(chromosome)
        satellites = int(chromosome[10] * chromosome[11] + chromosome[13] * chromosome[14])
        print(
            f"  {name}: satellites={satellites}, seconds={result.runtime_seconds:.9f}, "
            f"j1={result.j1:.17g}, j2={result.j2:.17g}, "
            f"c1={result.c1:.17g}, c2={result.c2:.17g}"
        )

    print("official_checksums:")
    for relative_path, expected in EXPECTED_CHECKSUMS.items():
        actual = sha256(PROJECT_ROOT / relative_path)
        unchanged = actual == expected
        if not unchanged:
            raise AssertionError(f"Official file checksum changed: {relative_path}")
        print(f"  {relative_path}: {actual} (unchanged={unchanged})")


if __name__ == "__main__":
    main()
