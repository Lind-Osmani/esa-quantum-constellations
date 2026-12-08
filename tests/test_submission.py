from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from esa_spoc2 import (
    EvaluationResult,
    contributes_positive_hypervolume,
    is_physically_feasible,
    normalized_constraint_violation,
)
from esa_spoc2.submission import (
    Candidate,
    CandidateProvenance,
    collect_candidates,
    select_submission_members,
    submission_payload,
    validate_candidates,
    validate_submission_payload,
)


BASE_VECTOR = [1.8, 0.0, 1.2, 0.0, 55.0, 2.3, 0.0, 1.2, 0.0, 15.0, 10, 2, 1, 10, 2, 1, 13, 21, 34, 55]


def make_result(j1: float, j2: float, token: int = 1) -> EvaluationResult:
    vector = list(BASE_VECTOR)
    vector[3] = (token % 6000) / 1000.0
    feasible = is_physically_feasible(-1.0, -1.0)
    return EvaluationResult(
        decision_vector=tuple(float(value) for value in vector),
        j1=j1,
        j2=j2,
        c1=-1.0,
        c2=-1.0,
        physically_feasible=feasible,
        constraint_violation=normalized_constraint_violation(-1.0, -1.0),
        positive_hypervolume_contribution=contributes_positive_hypervolume(j1, j2, feasible),
        runtime_seconds=0.0,
    )


def test_submission_schema_and_integer_representation():
    payload = submission_payload([BASE_VECTOR])
    assert validate_submission_payload(payload) == [[float(value) for value in BASE_VECTOR]]
    payload[0]["decisionVector"][0][10] = 1.5
    with pytest.raises(ValueError, match="integer-valued"):
        validate_submission_payload(payload)


def test_submission_limit_and_empty_archive():
    with pytest.raises(ValueError, match="more than 100"):
        submission_payload([BASE_VECTOR] * 101)
    selected, lost = select_submission_members([])
    assert selected == []
    assert lost == 0.0


def test_greedy_selection_is_deterministic():
    results = [make_result(0.2 + i * 0.008, 1.1 - i * 0.008, i + 1) for i in range(101)]
    first, lost_first = select_submission_members(results)
    second, lost_second = select_submission_members(list(reversed(results)))
    assert [result.decision_vector for result in first] == [result.decision_vector for result in second]
    assert lost_first == lost_second
    assert len(first) == 100


def test_candidate_collection_deduplicates_and_preserves_provenance(tmp_path: Path):
    vector = [float(value) for value in BASE_VECTOR]
    for run_index, seed in enumerate((42, 123)):
        directory = tmp_path / f"run{run_index}"
        directory.mkdir()
        (directory / "summary.json").write_text(json.dumps({"algorithm": "uniform_random_search", "seed": seed}))
        with (directory / "evaluations.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["status", "decision_vector", "evaluator_call"])
            writer.writeheader()
            writer.writerow({"status": "success", "decision_vector": json.dumps(vector), "evaluator_call": "1"})
        (directory / "pareto_front.json").write_text(json.dumps({"full_feasible_archive": [{
            "decision_vector": vector,
            "objectives": [0.8, 0.8],
            "constraints": [-1.0, -1.0],
        }]}))
    source, unique = collect_candidates([tmp_path / "run0", tmp_path / "run1"])
    assert len(source) == 2
    assert len(unique) == 1
    assert len(unique[0].provenance) == 2


def test_invalid_candidate_is_rejected_without_repair():
    candidate = Candidate(
        tuple([1.0] * 19),
        [CandidateProvenance("synthetic", "test", 1, "archive", 0, None, (0.8, 0.8), (-1.0, -1.0))],
    )

    class FakeProblem:
        def validate_chromosome(self, vector):
            raise ValueError("wrong length")

    records = validate_candidates(FakeProblem(), [candidate])
    assert records[0].passed is False
    assert "wrong length" in records[0].errors[0]
