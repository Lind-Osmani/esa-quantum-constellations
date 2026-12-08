"""Atomic, reusable experiment persistence and non-interactive plots."""

from __future__ import annotations

import csv
from dataclasses import fields
from datetime import datetime, timezone
import io
import json
import math
import os
from pathlib import Path
import statistics
import tempfile
from typing import Iterable

from .problem import EvaluationResult, HYPERVOLUME_REFERENCE
from .random_search import ALGORITHM_NAME, EvaluationRecord


EVALUATION_FIELDS = (
    "attempt",
    "evaluator_call",
    "status",
    "elapsed_seconds",
    "evaluation_runtime_seconds",
    "j1",
    "j2",
    "c1",
    "c2",
    "physically_feasible",
    "constraint_violation",
    "positive_hypervolume_contribution",
    "satellites_per_plane_1",
    "planes_1",
    "phasing_1",
    "satellites_per_plane_2",
    "planes_2",
    "phasing_2",
    "quality_factor_1",
    "quality_factor_2",
    "total_satellites",
    "rover_indices",
    "decision_vector",
    "error_type",
    "error_message",
)
MANAGED_FILENAMES = (
    "summary.json",
    "evaluations.csv",
    "pareto_front.json",
    "pareto_front.csv",
    "convergence.csv",
    "objective_space.png",
    "hypervolume_convergence.png",
    "generations.csv",
)


class ExperimentStore:
    """Persist one experiment in a newly-created, never-overwritten directory."""

    def __init__(self, output_directory: Path) -> None:
        self.output_directory = Path(output_directory).resolve()
        if not self.output_directory.is_dir():
            raise FileNotFoundError(
                f"Experiment directory does not exist: {self.output_directory}"
            )
        existing = [
            name
            for name in MANAGED_FILENAMES
            if (self.output_directory / name).exists()
        ]
        if existing:
            raise FileExistsError(
                "Refusing to overwrite existing experiment artifacts: "
                + ", ".join(existing)
            )

    @classmethod
    def create(
        cls,
        base_directory: Path,
        config,
        algorithm_name: str | None = None,
    ) -> "ExperimentStore":
        base = Path(base_directory).resolve()
        base.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        stem = f"{algorithm_name or getattr(config, 'algorithm_name', ALGORITHM_NAME)}_seed{config.seed}_{timestamp}"
        for suffix in range(10_000):
            name = stem if suffix == 0 else f"{stem}_{suffix:04d}"
            candidate = base / name
            try:
                candidate.mkdir()
            except FileExistsError:
                continue
            return cls(candidate)
        raise FileExistsError("Could not create a unique experiment directory")

    def checkpoint(self, run: RandomSearchResult) -> None:
        self._write_all(run)

    def finalize(self, run: RandomSearchResult) -> None:
        self._write_all(run)
        self._plot_objectives(run)
        self._plot_convergence(run)

    def _write_all(self, run: RandomSearchResult) -> None:
        self._write_json("summary.json", _summary_payload(run))
        self._write_csv(
            "evaluations.csv",
            EVALUATION_FIELDS,
            (_evaluation_row(record) for record in run.evaluations),
        )
        archive_payload = [_result_payload(item) for item in run.archive.members]
        scoring_payload = [
            _result_payload(item) for item in run.archive.scoring_members
        ]
        self._write_json(
            "pareto_front.json",
            {
                "hypervolume_reference": list(HYPERVOLUME_REFERENCE),
                "hypervolume": run.hypervolume,
                "esa_score": run.esa_score,
                "full_feasible_archive": archive_payload,
                "scoring_subset": scoring_payload,
            },
        )
        self._write_csv(
            "pareto_front.csv",
            EVALUATION_FIELDS[4:23],
            (_archive_row(result) for result in run.archive.members),
        )
        self._write_csv(
            "convergence.csv",
            (
                "evaluator_calls",
                "elapsed_seconds",
                "archive_size",
                "scoring_archive_size",
                "hypervolume",
                "esa_score",
            ),
            (
                {
                    "evaluator_calls": item.evaluator_calls,
                    "elapsed_seconds": item.elapsed_seconds,
                    "archive_size": item.archive_size,
                    "scoring_archive_size": item.scoring_archive_size,
                    "hypervolume": item.hypervolume,
                    "esa_score": item.esa_score,
                }
                for item in run.convergence
            ),
        )
        generation_stats = getattr(run, "generation_stats", None)
        if generation_stats is not None:
            self._write_csv(
                "generations.csv",
                (
                    "generation",
                    "phase",
                    "evaluator_calls",
                    "attempted_offspring",
                    "successful_offspring",
                    "population_size",
                    "feasible_population",
                    "scoring_population",
                    "archive_size",
                    "scoring_archive_size",
                    "hypervolume",
                    "esa_score",
                    "elapsed_seconds",
                ),
                (
                    {
                        "generation": item.generation,
                        "phase": item.phase,
                        "evaluator_calls": item.evaluator_calls,
                        "attempted_offspring": item.attempted_offspring,
                        "successful_offspring": item.successful_offspring,
                        "population_size": item.population_size,
                        "feasible_population": item.feasible_population,
                        "scoring_population": item.scoring_population,
                        "archive_size": item.archive_size,
                        "scoring_archive_size": item.scoring_archive_size,
                        "hypervolume": item.hypervolume,
                        "esa_score": item.esa_score,
                        "elapsed_seconds": item.elapsed_seconds,
                    }
                    for item in generation_stats
                ),
            )

    def _write_json(self, filename: str, payload: object) -> None:
        text = json.dumps(
            payload,
            indent=2,
            sort_keys=True,
            allow_nan=False,
        ) + "\n"
        self._atomic_write(filename, text)

    def _write_csv(
        self,
        filename: str,
        fieldnames: Iterable[str],
        rows: Iterable[dict[str, object]],
    ) -> None:
        fields = tuple(fieldnames)
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
        self._atomic_write(filename, buffer.getvalue())

    def _atomic_write(self, filename: str, text: str) -> None:
        target = self.output_directory / filename
        temporary: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                newline="",
                dir=self.output_directory,
                prefix=f".{filename}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temporary = Path(handle.name)
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        finally:
            if temporary is not None and temporary.exists():
                temporary.unlink()

    def _plot_objectives(self, run: RandomSearchResult) -> None:
        import matplotlib

        matplotlib.use("Agg", force=True)
        from matplotlib import pyplot as plt

        successes = [
            record.result for record in run.evaluations if record.result is not None
        ]
        infeasible = [item for item in successes if not item.physically_feasible]
        feasible = [
            item
            for item in successes
            if item.physically_feasible
            and not item.positive_hypervolume_contribution
        ]
        scoring = [
            item for item in successes if item.positive_hypervolume_contribution
        ]

        figure, axes = plt.subplots(figsize=(8, 6))
        _scatter(axes, infeasible, "#c44e52", "x", "Infeasible")
        _scatter(axes, feasible, "#4c72b0", "o", "Feasible, non-scoring")
        _scatter(axes, scoring, "#55a868", "*", "Scoring")
        archive = list(run.archive.members)
        if archive:
            axes.plot(
                [item.j1 for item in archive],
                [item.j2 for item in archive],
                color="#dd8452",
                marker="o",
                markerfacecolor="none",
                linewidth=1.2,
                label="Feasible Pareto archive",
            )
        axes.axvline(HYPERVOLUME_REFERENCE[0], color="black", linestyle="--", alpha=0.5)
        axes.axhline(HYPERVOLUME_REFERENCE[1], color="black", linestyle="--", alpha=0.5)
        axes.set_xlabel("J1 (minimize)")
        axes.set_ylabel("J2 (minimize)")
        axes.set_title(f"{run.algorithm_name} objective space")
        if successes:
            axes.legend()
        axes.grid(alpha=0.2)
        figure.tight_layout()
        figure.savefig(self.output_directory / "objective_space.png", dpi=160)
        plt.close(figure)

    def _plot_convergence(self, run: RandomSearchResult) -> None:
        import matplotlib

        matplotlib.use("Agg", force=True)
        from matplotlib import pyplot as plt

        figure, axes = plt.subplots(figsize=(8, 5))
        axes.plot(
            [item.evaluator_calls for item in run.convergence],
            [item.hypervolume for item in run.convergence],
            color="#4c72b0",
            linewidth=1.5,
        )
        axes.set_xlabel("Actual evaluator calls")
        axes.set_ylabel("Hypervolume")
        axes.set_title(f"{run.algorithm_name} hypervolume convergence")
        axes.grid(alpha=0.2)
        figure.tight_layout()
        figure.savefig(self.output_directory / "hypervolume_convergence.png", dpi=160)
        plt.close(figure)


def _scatter(axes, results, color: str, marker: str, label: str) -> None:
    if results:
        axes.scatter(
            [item.j1 for item in results],
            [item.j2 for item in results],
            c=color,
            marker=marker,
            s=35,
            alpha=0.8,
            label=label,
        )


def _result_payload(result: EvaluationResult) -> dict[str, object]:
    return {
        "decision_vector": list(result.decision_vector),
        "objectives": [result.j1, result.j2],
        "constraints": [result.c1, result.c2],
        "physically_feasible": result.physically_feasible,
        "constraint_violation": result.constraint_violation,
        "positive_hypervolume_contribution": (
            result.positive_hypervolume_contribution
        ),
        "evaluation_runtime_seconds": result.runtime_seconds,
    }


def _evaluation_row(record: EvaluationRecord) -> dict[str, object]:
    row: dict[str, object] = {
        "attempt": record.attempt,
        "evaluator_call": record.evaluator_call if record.evaluator_call is not None else "",
        "status": record.status,
        "elapsed_seconds": record.elapsed_seconds,
        "decision_vector": (
            json.dumps(record.decision_vector, separators=(",", ":"))
            if record.decision_vector is not None
            else ""
        ),
        "error_type": record.error_type or "",
        "error_message": record.error_message or "",
    }
    if record.result is not None:
        row.update(_archive_row(record.result))
    return row


def _archive_row(result: EvaluationResult) -> dict[str, object]:
    vector = result.decision_vector
    return {
        "evaluation_runtime_seconds": result.runtime_seconds,
        "j1": result.j1,
        "j2": result.j2,
        "c1": result.c1,
        "c2": result.c2,
        "physically_feasible": result.physically_feasible,
        "constraint_violation": result.constraint_violation,
        "positive_hypervolume_contribution": (
            result.positive_hypervolume_contribution
        ),
        "satellites_per_plane_1": int(vector[10]),
        "planes_1": int(vector[11]),
        "phasing_1": int(vector[12]),
        "satellites_per_plane_2": int(vector[13]),
        "planes_2": int(vector[14]),
        "phasing_2": int(vector[15]),
        "quality_factor_1": vector[4],
        "quality_factor_2": vector[9],
        "total_satellites": int(vector[10] * vector[11] + vector[13] * vector[14]),
        "rover_indices": json.dumps([int(value) for value in vector[16:20]]),
        "decision_vector": json.dumps(vector, separators=(",", ":")),
    }


def _summary_payload(run: RandomSearchResult) -> dict[str, object]:
    results = [
        record.result for record in run.evaluations if record.result is not None
    ]
    runtimes = [result.runtime_seconds for result in results]
    feasible = [result for result in results if result.physically_feasible]
    errors = [
        {
            "attempt": record.attempt,
            "evaluator_call": record.evaluator_call,
            "status": record.status,
            "error_type": record.error_type,
            "error_message": record.error_message,
            "decision_vector": (
                list(record.decision_vector)
                if record.decision_vector is not None
                else None
            ),
        }
        for record in run.evaluations
        if record.status != "success"
    ]
    successful = run.successful_evaluations
    config_payload = {
        item.name: getattr(run.config, item.name)
        for item in fields(run.config)
        if not item.name.startswith("_")
    }
    if hasattr(run.config, "effective_mutation_probability"):
        config_payload["effective_mutation_probability"] = run.config.effective_mutation_probability(20)
    payload = {
        "algorithm": run.algorithm_name,
        "sampling_policy": run.sampling_policy,
        "seed": run.config.seed,
        "requested_evaluation_budget": run.config.evaluation_budget,
        "time_limit_seconds": run.config.time_limit_seconds,
        "checkpoint_interval": run.config.checkpoint_interval,
        "started_at_utc": run.started_at_utc,
        "finished_at_utc": run.finished_at_utc,
        "total_elapsed_seconds": run.elapsed_seconds,
        "termination_reason": run.termination_reason,
        "output_directory": (
            str(run.output_directory) if run.output_directory is not None else None
        ),
        "counts": {
            "attempted_candidates": run.attempted_candidates,
            "actual_evaluator_calls": run.evaluator_calls,
            "successful_evaluations": successful,
            "invalid_candidates": run.invalid_candidates,
            "evaluation_failures": run.evaluation_failures,
            "feasible_candidates": run.feasible_candidates,
            "scoring_candidates": run.scoring_candidates,
            "feasible_percentage_of_successes": _percentage(
                run.feasible_candidates, successful
            ),
            "scoring_percentage_of_successes": _percentage(
                run.scoring_candidates, successful
            ),
            "feasible_pareto_archive": len(run.archive),
            "scoring_pareto_archive": len(run.archive.scoring_members),
        },
        "best_feasible_objectives": {
            "j1": min((item.j1 for item in feasible), default=None),
            "j2": min((item.j2 for item in feasible), default=None),
        },
        "hypervolume_reference": list(HYPERVOLUME_REFERENCE),
        "hypervolume": run.hypervolume,
        "official_signed_esa_score": run.esa_score,
        "evaluation_runtime_seconds": _runtime_statistics(runtimes),
        "errors": errors,
        "algorithm_parameters": config_payload,
    }
    if hasattr(run, "completed_generations"):
        payload["generation_statistics"] = {
            "completed_generations": run.completed_generations,
            "partial_generations": run.partial_generations,
            "records": len(run.generation_stats),
        }
    return payload


def _percentage(numerator: int, denominator: int) -> float:
    return 0.0 if denominator == 0 else 100.0 * numerator / denominator


def _runtime_statistics(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"minimum": None, "median": None, "mean": None, "maximum": None}
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Cannot persist non-finite evaluation runtimes")
    return {
        "minimum": min(values),
        "median": statistics.median(values),
        "mean": statistics.fmean(values),
        "maximum": max(values),
    }
