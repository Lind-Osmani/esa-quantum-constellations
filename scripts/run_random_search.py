#!/usr/bin/env python3
"""Run the reproducible uniform Random Search baseline."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from esa_spoc2 import SpOC2Problem  # noqa: E402
from esa_spoc2.persistence import ExperimentStore  # noqa: E402
from esa_spoc2.random_search import RandomSearch, RandomSearchConfig  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Sequential uniform Random Search using ESA's official evaluator."
    )
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--budget", type=int, required=True)
    parser.add_argument(
        "--time-limit",
        type=float,
        default=None,
        metavar="SECONDS",
        help="Optional wall-clock limit in seconds.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "outputs" / "random-search",
        help="Base directory; a unique run directory is created below it.",
    )
    parser.add_argument("--checkpoint-interval", type=int, default=25)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config = RandomSearchConfig(
        seed=args.seed,
        evaluation_budget=args.budget,
        time_limit_seconds=args.time_limit,
        checkpoint_interval=args.checkpoint_interval,
    )
    problem = SpOC2Problem(PROJECT_ROOT)
    store = ExperimentStore.create(args.output_dir, config)
    run = RandomSearch(problem, config).run(store)

    print(f"Output directory: {store.output_directory}")
    print(f"Termination reason: {run.termination_reason}")
    print(f"Actual evaluator calls: {run.evaluator_calls}")
    print(f"Successful evaluations: {run.successful_evaluations}")
    print(f"Feasible candidates: {run.feasible_candidates}")
    print(f"Scoring candidates: {run.scoring_candidates}")
    print(f"Feasible Pareto archive: {len(run.archive)}")
    print(f"Hypervolume: {run.hypervolume:.17g}")
    print(f"Official signed ESA score: {run.esa_score:.17g}")
    print(f"Elapsed seconds: {run.elapsed_seconds:.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
