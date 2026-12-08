"""Independent candidate validation and official ESA submission export."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
from typing import Any, Iterable, Sequence

from .multiobjective import ParetoArchive, hypervolume_2d
from .problem import (
    HYPERVOLUME_REFERENCE,
    ChromosomeValidationError,
    EvaluationError,
    EvaluationResult,
    SpOC2Problem,
)


CHALLENGE_ID = "spoc-2-quantum-communications-constellations"
PROBLEM_ID = "quantum-communications-constellations"
MAX_SUBMISSION_VECTORS = 100
DEFAULT_TOLERANCE = 1e-10


@dataclass(frozen=True, slots=True)
class CandidateProvenance:
    source_experiment: str
    algorithm: str
    seed: int
    archive_name: str
    archive_index: int
    evaluator_call: int | None
    recorded_objectives: tuple[float, float]
    recorded_constraints: tuple[float, float]


@dataclass(slots=True)
class Candidate:
    decision_vector: tuple[float, ...]
    provenance: list[CandidateProvenance] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ValidationRecord:
    candidate_id: str
    decision_vector: tuple[float, ...]
    passed: bool
    errors: tuple[str, ...]
    objectives: tuple[float, float] | None
    constraints: tuple[float, float] | None
    physically_feasible: bool | None
    scoring_eligible: bool | None
    constraint_violation: float | None
    runtime_seconds: float | None
    provenance: tuple[CandidateProvenance, ...]


def _vector_key(vector: Sequence[float]) -> tuple[float, ...]:
    return tuple(float(value) for value in vector)


def _portable_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except ValueError:
        return str(path)


def _result_payload(result: EvaluationResult) -> dict[str, Any]:
    return {
        "decisionVector": list(result.decision_vector),
        "objectives": list(result.objectives),
        "constraints": list(result.constraints),
        "physically_feasible": result.physically_feasible,
        "scoring_eligible": result.positive_hypervolume_contribution,
        "constraint_violation": result.constraint_violation,
    }


def _metadata_from_path(path: Path, summary: dict[str, Any]) -> tuple[str, int]:
    algorithm = str(summary.get("algorithm", path.name))
    return algorithm, int(summary["seed"])


def collect_candidates(run_directories: Iterable[Path]) -> tuple[list[CandidateProvenance], list[Candidate]]:
    """Collect full feasible archives and deduplicate exact chromosomes."""
    source_records: list[CandidateProvenance] = []
    unique: dict[tuple[float, ...], Candidate] = {}
    for run_directory in run_directories:
        path = Path(run_directory).resolve()
        summary = json.loads((path / "summary.json").read_text(encoding="utf-8"))
        algorithm, seed = _metadata_from_path(path, summary)
        evaluations: dict[tuple[float, ...], int | None] = {}
        with (path / "evaluations.csv").open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row.get("status") != "success" or not row.get("decision_vector"):
                    continue
                vector = _vector_key(json.loads(row["decision_vector"]))
                call = row.get("evaluator_call")
                evaluations.setdefault(vector, int(call) if call else None)
        pareto = json.loads((path / "pareto_front.json").read_text(encoding="utf-8"))
        members = pareto.get("full_feasible_archive", [])
        for index, member in enumerate(members):
            vector = _vector_key(member["decision_vector"])
            objectives = tuple(float(value) for value in member["objectives"])
            constraints = tuple(float(value) for value in member["constraints"])
            provenance = CandidateProvenance(
                source_experiment=_portable_path(path),
                algorithm=algorithm,
                seed=seed,
                archive_name="full_feasible_archive",
                archive_index=index,
                evaluator_call=evaluations.get(vector),
                recorded_objectives=objectives,
                recorded_constraints=constraints,
            )
            source_records.append(provenance)
            candidate = unique.get(vector)
            if candidate is None:
                unique[vector] = Candidate(vector, [provenance])
            else:
                candidate.provenance.append(provenance)
    candidates = [unique[key] for key in sorted(unique)]
    return source_records, candidates


def _close(actual: float, expected: float, tolerance: float) -> bool:
    return math.isclose(actual, expected, rel_tol=tolerance, abs_tol=tolerance)


def validate_candidates(
    problem: SpOC2Problem,
    candidates: Iterable[Candidate],
    tolerance: float = DEFAULT_TOLERANCE,
) -> list[ValidationRecord]:
    """Re-evaluate each candidate through the authentic evaluator once."""
    records: list[ValidationRecord] = []
    for index, candidate in enumerate(candidates):
        candidate_id = f"candidate-{index:04d}"
        errors: list[str] = []
        result: EvaluationResult | None = None
        try:
            vector = problem.validate_chromosome(candidate.decision_vector)
            if len(set(int(value) for value in vector[16:20])) != 4:
                errors.append("rover indices are not four distinct values")
            result = problem.evaluate(vector)
        except (ChromosomeValidationError, EvaluationError, ValueError, TypeError) as exc:
            errors.append(f"evaluation validation failed: {exc}")
        if result is not None:
            for provenance in candidate.provenance:
                for name, actual, expected in (
                    ("j1", result.j1, provenance.recorded_objectives[0]),
                    ("j2", result.j2, provenance.recorded_objectives[1]),
                    ("c1", result.c1, provenance.recorded_constraints[0]),
                    ("c2", result.c2, provenance.recorded_constraints[1]),
                ):
                    if not _close(actual, expected, tolerance):
                        errors.append(
                            f"{name} mismatch for {provenance.source_experiment}: "
                            f"recomputed={actual:.17g}, recorded={expected:.17g}"
                        )
        records.append(
            ValidationRecord(
                candidate_id=candidate_id,
                decision_vector=candidate.decision_vector,
                passed=not errors and result is not None,
                errors=tuple(errors),
                objectives=result.objectives if result else None,
                constraints=result.constraints if result else None,
                physically_feasible=result.physically_feasible if result else None,
                scoring_eligible=result.positive_hypervolume_contribution if result else None,
                constraint_violation=result.constraint_violation if result else None,
                runtime_seconds=result.runtime_seconds if result else None,
                provenance=tuple(candidate.provenance),
            )
        )
    return records


def validated_results(records: Iterable[ValidationRecord]) -> list[EvaluationResult]:
    """Reconstruct validated results for archive and scoring calculations."""
    results = []
    for record in records:
        if not record.passed or record.objectives is None or record.constraints is None:
            continue
        results.append(
            EvaluationResult(
                decision_vector=record.decision_vector,
                j1=record.objectives[0],
                j2=record.objectives[1],
                c1=record.constraints[0],
                c2=record.constraints[1],
                physically_feasible=bool(record.physically_feasible),
                constraint_violation=float(record.constraint_violation),
                positive_hypervolume_contribution=bool(record.scoring_eligible),
                runtime_seconds=float(record.runtime_seconds),
            )
        )
    return results


def _sort_result(result: EvaluationResult) -> tuple[Any, ...]:
    return (result.j1, result.j2, result.decision_vector)


def select_submission_members(
    scoring_archive: Sequence[EvaluationResult],
    maximum: int = MAX_SUBMISSION_VECTORS,
) -> tuple[list[EvaluationResult], float]:
    """Select at most ``maximum`` members by deterministic greedy HV removal."""
    if maximum <= 0:
        raise ValueError("Submission maximum must be positive")
    selected = sorted(scoring_archive, key=_sort_result)
    if len(selected) <= maximum:
        return selected, 0.0
    original_hv = hypervolume_2d(selected)
    while len(selected) > maximum:
        current_hv = hypervolume_2d(selected)
        contributions = []
        for index, candidate in enumerate(selected):
            without = selected[:index] + selected[index + 1 :]
            marginal = current_hv - hypervolume_2d(without)
            contributions.append((marginal, _sort_result(candidate), index))
        _, _, remove_index = min(contributions)
        selected.pop(remove_index)
    return selected, original_hv - hypervolume_2d(selected)


def build_archive(results: Iterable[EvaluationResult]) -> ParetoArchive:
    return ParetoArchive(result for result in results if result.physically_feasible)


def submission_payload(vectors: Sequence[Sequence[float]], *, name: str = "", description: str = "") -> list[dict[str, Any]]:
    if len(vectors) > MAX_SUBMISSION_VECTORS:
        raise ValueError("Submission contains more than 100 decision vectors")
    normalized = []
    for vector in vectors:
        values = [float(value) for value in vector]
        if len(values) != 20 or not all(math.isfinite(value) for value in values):
            raise ValueError("Submission contains an invalid decision vector")
        normalized.append(values)
    return [{
        "decisionVector": normalized,
        "problem": PROBLEM_ID,
        "challenge": CHALLENGE_ID,
        "name": name,
        "description": description,
    }]


def validate_submission_payload(payload: Any) -> list[list[float]]:
    """Strictly validate the exact helper-generated submission schema."""
    if not isinstance(payload, list) or len(payload) != 1 or not isinstance(payload[0], dict):
        raise ValueError("Submission must be a one-element list of objects")
    entry = payload[0]
    required = {"decisionVector", "problem", "challenge", "name", "description"}
    if set(entry) != required:
        raise ValueError(f"Submission keys must be exactly {sorted(required)}")
    if entry["problem"] != PROBLEM_ID or entry["challenge"] != CHALLENGE_ID:
        raise ValueError("Submission challenge/problem identifiers are incorrect")
    if not isinstance(entry["name"], str) or not isinstance(entry["description"], str):
        raise ValueError("Submission metadata must be strings")
    vectors = entry["decisionVector"]
    if not isinstance(vectors, list) or len(vectors) > MAX_SUBMISSION_VECTORS:
        raise ValueError("Submission decisionVector must contain at most 100 vectors")
    normalized = []
    for vector in vectors:
        if not isinstance(vector, list) or len(vector) != 20:
            raise ValueError("Each decision vector must contain 20 values")
        values = [float(value) for value in vector]
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Submission vectors must be finite")
        if any(value != round(value) for value in values[10:]):
            raise ValueError("Submission integer variables must be integer-valued")
        if len(set(int(value) for value in values[16:20])) != 4:
            raise ValueError("Submission rover indices must be distinct")
        normalized.append(values)
    return normalized
