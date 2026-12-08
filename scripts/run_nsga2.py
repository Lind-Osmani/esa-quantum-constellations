#!/usr/bin/env python3
"""Run the custom sequential mixed-variable NSGA-II baseline."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from esa_spoc2 import NSGAII, NSGAIIConfig, SpOC2Problem  # noqa: E402
from esa_spoc2.persistence import ExperimentStore  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run custom constraint-aware mixed-variable NSGA-II."
    )
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--population-size", type=int, required=True)
    parser.add_argument("--budget", type=int, required=True)
    parser.add_argument("--time-limit", type=float, default=None, metavar="SECONDS")
    parser.add_argument("--crossover-probability", type=float, default=0.9)
    parser.add_argument("--mutation-probability", type=float, default=None)
    parser.add_argument("--mutation-scale", type=float, default=0.1)
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "outputs" / "nsga2")
    parser.add_argument("--checkpoint-interval", type=int, default=25)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = NSGAIIConfig(
        seed=args.seed,
        population_size=args.population_size,
        evaluation_budget=args.budget,
        time_limit_seconds=args.time_limit,
        crossover_probability=args.crossover_probability,
        mutation_probability=args.mutation_probability,
        mutation_scale=args.mutation_scale,
        checkpoint_interval=args.checkpoint_interval,
    )
    problem = SpOC2Problem(PROJECT_ROOT)
    store = ExperimentStore.create(
        args.output_dir,
        config,
        algorithm_name="constraint_aware_mixed_variable_nsga_ii",
    )
    run = NSGAII(problem, config).run(store)

    print(f"Output directory: {store.output_directory}")
    print(f"Termination reason: {run.termination_reason}")
    print(f"Actual evaluator calls: {run.evaluator_calls}")
    print(f"Successful evaluations: {run.successful_evaluations}")
    print(f"Invalid candidates: {run.invalid_candidates}")
    print(f"Evaluation failures: {run.evaluation_failures}")
    print(f"Completed generations: {run.completed_generations}")
    print(f"Partial generations: {run.partial_generations}")
    print(f"Feasible candidates: {run.feasible_candidates}")
    print(f"Scoring candidates: {run.scoring_candidates}")
    print(f"Feasible Pareto archive: {len(run.archive)}")
    print(f"Scoring Pareto archive: {len(run.archive.scoring_members)}")
    print(f"Hypervolume: {run.hypervolume:.17g}")
    print(f"Official signed ESA score: {run.esa_score:.17g}")
    print(f"Elapsed seconds: {run.elapsed_seconds:.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
