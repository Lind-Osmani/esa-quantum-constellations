"""Reusable, artifact-only analysis for Milestone 4 comparisons.

The functions in this module read the immutable experiment artifacts written by
``ExperimentStore``.  They never call the ESA evaluator and therefore keep
comparisons reproducible and cheap to rerun.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, asdict
import json
from pathlib import Path
import statistics
from typing import Any, Iterable


@dataclass(frozen=True)
class ExperimentRecord:
    algorithm: str
    label: str
    seed: int
    budget: int
    path: Path
    calls: int
    successes: int
    invalid: int
    failures: int
    feasible: int
    scoring: int
    archive_size: int
    scoring_archive_size: int
    hypervolume: float
    esa_score: float
    runtime_seconds: float
    termination_reason: str
    population_size: int | None = None

    @property
    def feasible_rate(self) -> float:
        return self.feasible / self.successes if self.successes else 0.0

    @property
    def scoring_rate(self) -> float:
        return self.scoring / self.successes if self.successes else 0.0


def _read_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def _portable_path(path: Path) -> str:
    """Prefer repository-relative artifact paths in tracked metadata."""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def _algorithm_label(summary: dict[str, Any]) -> tuple[str, str]:
    name = str(summary["algorithm"])
    if name == "uniform_random_search":
        return "random_search", "Random Search"
    if "nsga" in name:
        return "nsga2", "NSGA-II"
    return name, name


def load_experiment(path: Path) -> ExperimentRecord:
    """Load and consistency-check one completed experiment directory."""
    path = Path(path).resolve()
    summary = _read_json(path / "summary.json")
    counts = summary["counts"]
    algorithm, label = _algorithm_label(summary)
    params = summary.get("algorithm_parameters", {})
    record = ExperimentRecord(
        algorithm=algorithm,
        label=label,
        seed=int(summary["seed"]),
        budget=int(summary["requested_evaluation_budget"]),
        path=path,
        calls=int(counts["actual_evaluator_calls"]),
        successes=int(counts["successful_evaluations"]),
        invalid=int(counts["invalid_candidates"]),
        failures=int(counts["evaluation_failures"]),
        feasible=int(counts["feasible_candidates"]),
        scoring=int(counts["scoring_candidates"]),
        archive_size=int(counts["feasible_pareto_archive"]),
        scoring_archive_size=int(counts["scoring_pareto_archive"]),
        hypervolume=float(summary["hypervolume"]),
        esa_score=float(summary["official_signed_esa_score"]),
        runtime_seconds=float(summary["total_elapsed_seconds"]),
        termination_reason=str(summary["termination_reason"]),
        population_size=(int(params["population_size"]) if "population_size" in params else None),
    )
    if record.calls != record.successes + record.failures:
        raise ValueError(f"{path}: calls do not equal successes + failures")
    if record.calls > record.budget:
        raise ValueError(f"{path}: evaluator budget exceeded")
    with (path / "convergence.csv").open(newline="", encoding="utf-8") as handle:
        convergence = list(csv.DictReader(handle))
    if not convergence or int(convergence[-1]["evaluator_calls"]) != record.calls:
        raise ValueError(f"{path}: convergence does not end at actual calls")
    if abs(float(convergence[-1]["hypervolume"]) - record.hypervolume) > 1e-12:
        raise ValueError(f"{path}: convergence/summary hypervolume mismatch")
    return record


def discover_experiments(root: Path, *, budget: int | None = None) -> list[ExperimentRecord]:
    """Discover valid run directories below ``root`` in deterministic order."""
    records = []
    for summary in sorted(Path(root).glob("*/summary.json")):
        record = load_experiment(summary.parent)
        if budget is None or record.budget == budget:
            records.append(record)
    return records


def convergence_rows(record: ExperimentRecord) -> list[dict[str, Any]]:
    with (record.path / "convergence.csv").open(newline="", encoding="utf-8") as handle:
        rows = []
        for row in csv.DictReader(handle):
            rows.append({
                "algorithm": record.algorithm,
                "label": record.label,
                "seed": record.seed,
                "evaluator_calls": int(row["evaluator_calls"]),
                "hypervolume": float(row["hypervolume"]),
                "esa_score": float(row["esa_score"]),
                "elapsed_seconds": float(row["elapsed_seconds"]),
            })
        return rows


def selected_convergence(records: Iterable[ExperimentRecord], calls: Iterable[int]) -> list[dict[str, Any]]:
    wanted = {int(call) for call in calls}
    result = []
    for record in records:
        rows = convergence_rows(record)
        by_call = {row["evaluator_calls"]: row for row in rows}
        for call in sorted(wanted):
            if call in by_call:
                result.append(by_call[call])
    return sorted(result, key=lambda row: (row["algorithm"], row["seed"], row["evaluator_calls"]))


def aggregate_convergence(records: Iterable[ExperimentRecord], calls: Iterable[int]) -> list[dict[str, Any]]:
    """Return mean/sample standard deviation and extrema by algorithm/call."""
    rows = selected_convergence(records, calls)
    grouped: dict[tuple[str, int], list[float]] = {}
    for row in rows:
        grouped.setdefault((row["algorithm"], row["evaluator_calls"]), []).append(row["hypervolume"])
    output = []
    for (algorithm, call), values in sorted(grouped.items()):
        output.append({
            "algorithm": algorithm,
            "evaluator_calls": call,
            "n": len(values),
            "mean_hypervolume": statistics.mean(values),
            "sample_std_hypervolume": statistics.stdev(values) if len(values) > 1 else 0.0,
            "min_hypervolume": min(values),
            "max_hypervolume": max(values),
        })
    return output


def paired_improvements(records: Iterable[ExperimentRecord]) -> list[dict[str, Any]]:
    by_seed: dict[int, dict[str, ExperimentRecord]] = {}
    for record in records:
        by_seed.setdefault(record.seed, {})[record.algorithm] = record
    output = []
    for seed, pair in sorted(by_seed.items()):
        if "random_search" not in pair or "nsga2" not in pair:
            continue
        rs, nsga = pair["random_search"], pair["nsga2"]
        output.append({
            "seed": seed,
            "random_search_hypervolume": rs.hypervolume,
            "nsga2_hypervolume": nsga.hypervolume,
            "absolute_hypervolume_improvement": nsga.hypervolume - rs.hypervolume,
            "relative_hypervolume_improvement": (nsga.hypervolume - rs.hypervolume) / rs.hypervolume,
            "random_search_feasible_rate": rs.feasible_rate,
            "nsga2_feasible_rate": nsga.feasible_rate,
            "random_search_scoring_rate": rs.scoring_rate,
            "nsga2_scoring_rate": nsga.scoring_rate,
            "random_search_runtime_seconds": rs.runtime_seconds,
            "nsga2_runtime_seconds": nsga.runtime_seconds,
            "nsga2_wins": int(nsga.hypervolume > rs.hypervolume),
        })
    return output


def pareto_rows(record: ExperimentRecord, *, scoring_only: bool = False) -> list[dict[str, Any]]:
    payload = _read_json(record.path / "pareto_front.json")
    members = payload["scoring_subset"] if scoring_only else payload["full_feasible_archive"]
    rows = []
    for member in members:
        objectives = member["objectives"] if "objectives" in member else [member["j1"], member["j2"]]
        constraints = member["constraints"] if "constraints" in member else [member["c1"], member["c2"]]
        row = {
            "algorithm": record.algorithm,
            "label": record.label,
            "seed": record.seed,
            "j1": float(objectives[0]),
            "j2": float(objectives[1]),
            "c1": float(constraints[0]),
            "c2": float(constraints[1]),
            "constraint_violation": float(member["constraint_violation"]),
            "decision_vector": json.dumps(member["decision_vector"], separators=(",", ":")),
            "rover_indices": json.dumps(
                member.get("rover_indices", member["decision_vector"][16:20]),
                separators=(",", ":"),
            ),
        }
        rows.append(row)
    return rows


def record_dict(record: ExperimentRecord) -> dict[str, Any]:
    data = asdict(record)
    data["path"] = _portable_path(record.path)
    data.update({"feasible_rate": record.feasible_rate, "scoring_rate": record.scoring_rate})
    return data
