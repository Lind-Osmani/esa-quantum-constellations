#!/usr/bin/env python3
"""Curate and plot completed Milestone 4 experiments from persisted artifacts."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from esa_spoc2.experiment_analysis import (  # noqa: E402
    aggregate_convergence,
    discover_experiments,
    load_experiment,
    paired_improvements,
    pareto_rows,
    record_dict,
    selected_convergence,
)


def _write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for row in rows for key in row}) if rows else []
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def _save_figure(fig, directory: Path, stem: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    fig.savefig(directory / f"{stem}.png", dpi=180, bbox_inches="tight")
    fig.savefig(directory / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(directory / f"{stem}.svg", bbox_inches="tight")


def build_figures(records, extended, output: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figures = output / "figures"
    by_algorithm = {"random_search": "Random Search", "nsga2": "NSGA-II"}
    colors = {"random_search": "#4472C4", "nsga2": "#ED7D31"}

    # Final hypervolume paired by seed.
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    seeds = sorted({record.seed for record in records})
    for algorithm in ("random_search", "nsga2"):
        values = [next(record.hypervolume for record in records if record.seed == seed and record.algorithm == algorithm) for seed in seeds]
        ax.plot(seeds, values, marker="o", linewidth=2, label=by_algorithm[algorithm], color=colors[algorithm])
    ax.set(xlabel="Seed", ylabel="Final hypervolume", title="500-call final hypervolume by seed")
    ax.grid(alpha=0.25); ax.legend(); fig.tight_layout(); _save_figure(fig, figures, "final_hypervolume_by_seed"); plt.close(fig)

    # Mean and sample standard deviation at common checkpoints.
    calls = [50, 100, 250, 500]
    aggregate = aggregate_convergence(records, calls)
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    for algorithm in ("random_search", "nsga2"):
        rows = [row for row in aggregate if row["algorithm"] == algorithm]
        x = [row["evaluator_calls"] for row in rows]
        mean = [row["mean_hypervolume"] for row in rows]
        std = [row["sample_std_hypervolume"] for row in rows]
        ax.plot(x, mean, marker="o", label=by_algorithm[algorithm], color=colors[algorithm])
        ax.fill_between(x, [m-s for m, s in zip(mean, std)], [m+s for m, s in zip(mean, std)], alpha=.16, color=colors[algorithm])
    ax.set(xlabel="Evaluator calls", ylabel="External archive hypervolume", title="Three-seed convergence (mean ± sample SD)")
    ax.grid(alpha=.25); ax.legend(); fig.tight_layout(); _save_figure(fig, figures, "convergence_mean_variability"); plt.close(fig)

    # Feasibility and scoring rates.
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    width = .36
    for index, algorithm in enumerate(("random_search", "nsga2")):
        values = [next(record.feasible_rate for record in records if record.seed == seed and record.algorithm == algorithm) for seed in seeds]
        ax.bar([seed + (index-.5)*width for seed in seeds], values, width, label=by_algorithm[algorithm], color=colors[algorithm])
    ax.set(xlabel="Seed", ylabel="Feasible evaluations / successful evaluations", title="Feasibility rate at 500 calls")
    ax.set_ylim(0, 1); ax.grid(axis="y", alpha=.25); ax.legend(); fig.tight_layout(); _save_figure(fig, figures, "feasibility_rate_comparison"); plt.close(fig)

    # Seed-42 scoring Pareto comparison.
    fig, ax = plt.subplots(figsize=(6.4, 5.0))
    for algorithm in ("random_search", "nsga2"):
        record = next(record for record in records if record.seed == 42 and record.algorithm == algorithm)
        rows = pareto_rows(record, scoring_only=True)
        ax.scatter([row["j1"] for row in rows], [row["j2"] for row in rows], label=by_algorithm[algorithm], color=colors[algorithm], alpha=.85)
    ax.set(xlabel="J1", ylabel="J2", title="Seed 42 scoring Pareto archives (500 calls)")
    ax.grid(alpha=.25); ax.legend(); fig.tight_layout(); _save_figure(fig, figures, "pareto_seed42_comparison"); plt.close(fig)

    if extended is not None:
        # Extended convergence and objective-space archive.
        rows = selected_convergence([extended], [50, 100, 250, 500, 1000, 1500, 2000])
        fig, ax = plt.subplots(figsize=(7.2, 4.2))
        ax.plot([row["evaluator_calls"] for row in rows], [row["hypervolume"] for row in rows], marker="o", color=colors["nsga2"])
        ax.set(xlabel="Evaluator calls", ylabel="External archive hypervolume", title="Seed 42 NSGA-II extended convergence")
        ax.grid(alpha=.25); fig.tight_layout(); _save_figure(fig, figures, "extended_nsga_convergence"); plt.close(fig)

        fig, ax = plt.subplots(figsize=(6.4, 5.0))
        archive = pareto_rows(extended, scoring_only=True)
        ax.scatter([row["j1"] for row in archive], [row["j2"] for row in archive], color=colors["nsga2"], alpha=.85)
        ax.set(xlabel="J1", ylabel="J2", title="Seed 42 NSGA-II scoring archive (2,000 calls)")
        ax.grid(alpha=.25); fig.tight_layout(); _save_figure(fig, figures, "extended_objective_space"); plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--random-root", type=Path, default=PROJECT_ROOT / "outputs" / "random-search")
    parser.add_argument("--nsga-root", type=Path, default=PROJECT_ROOT / "outputs" / "nsga2")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "results" / "milestone4")
    parser.add_argument("--extended-nsga", type=Path, default=None, help="2,000-call seed-42 NSGA-II directory")
    args = parser.parse_args()

    records = discover_experiments(args.random_root, budget=500) + discover_experiments(args.nsga_root, budget=500)
    records.sort(key=lambda record: (record.seed, record.algorithm))
    expected = {(seed, algorithm) for seed in (42, 123, 2026) for algorithm in ("random_search", "nsga2")}
    actual = {(record.seed, record.algorithm) for record in records}
    missing = expected - actual
    if missing:
        raise SystemExit(f"Missing required 500-call runs: {sorted(missing)}")
    extended = None
    if args.extended_nsga:
        extended = load_experiment(args.extended_nsga)
        if extended.seed != 42 or extended.algorithm != "nsga2" or extended.calls != 2000:
            raise SystemExit("Extended run must be seed 42 NSGA-II with exactly 2,000 calls")

    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    _write_csv(output / "comparison_runs.csv", [record_dict(record) for record in records])
    _write_json(output / "aggregate_statistics.json", {
        "final_hypervolume": {algorithm: {
            "mean": sum(record.hypervolume for record in records if record.algorithm == algorithm) / 3,
            "sample_std": __import__("statistics").stdev(record.hypervolume for record in records if record.algorithm == algorithm),
            "min": min(record.hypervolume for record in records if record.algorithm == algorithm),
            "max": max(record.hypervolume for record in records if record.algorithm == algorithm),
        } for algorithm in ("random_search", "nsga2")},
        "convergence": aggregate_convergence(records, [50, 100, 250, 500]),
        "paired_improvements": paired_improvements(records),
        "nsga2_wins": sum(row["nsga2_wins"] for row in paired_improvements(records)),
    })
    _write_csv(output / "aggregate_convergence.csv", aggregate_convergence(records, [50, 100, 250, 500]))
    _write_csv(output / "paired_improvements.csv", paired_improvements(records))
    _write_csv(output / "selected_convergence.csv", selected_convergence(records, [50, 100, 250, 500]))
    archive_rows = [row for record in records for row in pareto_rows(record, scoring_only=True)]
    if extended is not None:
        archive_rows += pareto_rows(extended, scoring_only=True)
    _write_csv(output / "selected_pareto_archives.csv", archive_rows)
    if extended is not None:
        shutil.copyfile(extended.path / "generations.csv", output / "extended_generation_statistics.csv")
    build_figures(records, extended, output)
    manifest = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_runs": [record_dict(record) for record in records],
        "extended_run": record_dict(extended) if extended else None,
        "analysis": "Artifact-only; no evaluator calls; means and sample standard deviations are descriptive and not significance tests.",
        "experiment_protocol": {
            "random_search": {"sampling": "uniform_mixed_variables_with_distinct_rovers", "budget": 500, "seeds": [42, 123, 2026]},
            "nsga2": {"population_size": 40, "budget": 500, "crossover_probability": 0.9, "mutation_probability": 0.05, "mutation_scale": 0.1, "seeds": [42, 123, 2026]},
            "extended_nsga2": {"population_size": 40, "budget": 2000, "time_limit_seconds": 1800, "seed": 42},
        },
        "selected_convergence_calls": [50, 100, 250, 500],
        "extended_convergence_calls": [50, 100, 250, 500, 1000, 1500, 2000],
        "official_source_sha256": {
            "external/esa/original/constellations_udp.py": "88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131",
            "external/esa/original/constellations_description.md": "6d305a952fd245e3e6aa3f8db7f2cfce2e0589cca30fe3722eea143af9efec4a",
            "external/esa/original/submission_helper.py": "50893af5c8da9014059b99243a7893054599c4c728c93803195e1a9b7e004a82",
            "data/spoc2/constellations/rovers.txt": "aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceabac5bd94c17cd08",
        },
    }
    _write_json(output / "manifest.json", manifest)
    (output / "README.md").write_text("# Milestone 4 curated experiment data\n\nGenerated only from persisted official-evaluator artifacts. The plots and aggregate statistics are descriptive; no statistical significance is claimed.\n", encoding="utf-8")
    print(f"Curated {len(records)} matched 500-call runs in {output}")
    if extended:
        print(f"Included extended run: {extended.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
