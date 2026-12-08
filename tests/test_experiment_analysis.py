from pathlib import Path
import pytest

from esa_spoc2.experiment_analysis import (
    ExperimentRecord,
    aggregate_convergence,
    paired_improvements,
)


def _record(algorithm: str, seed: int, hv: float) -> ExperimentRecord:
    return ExperimentRecord(
        algorithm=algorithm,
        label=algorithm,
        seed=seed,
        budget=500,
        path=Path("."),
        calls=500,
        successes=500,
        invalid=0,
        failures=0,
        feasible=250,
        scoring=200,
        archive_size=10,
        scoring_archive_size=9,
        hypervolume=hv,
        esa_score=-hv * 10000,
        runtime_seconds=1.0,
        termination_reason="evaluation_budget",
    )


def test_paired_improvement_and_rates():
    rows = paired_improvements([
        _record("random_search", 42, 0.50),
        _record("nsga2", 42, 0.55),
    ])
    assert rows[0]["absolute_hypervolume_improvement"] == pytest.approx(0.05)
    assert rows[0]["nsga2_wins"] == 1
    assert rows[0]["random_search_feasible_rate"] == 0.5


def test_aggregate_convergence_uses_sample_standard_deviation(monkeypatch):
    # Replace file-backed rows with a deterministic fixture to test aggregation
    # independently from the filesystem.
    import esa_spoc2.experiment_analysis as analysis

    monkeypatch.setattr(analysis, "selected_convergence", lambda records, calls: [
        {"algorithm": "nsga2", "evaluator_calls": 50, "hypervolume": 0.5},
        {"algorithm": "nsga2", "evaluator_calls": 50, "hypervolume": 0.7},
    ])
    result = aggregate_convergence([], [50])
    assert result[0]["n"] == 2
    assert result[0]["mean_hypervolume"] == 0.6
    assert result[0]["sample_std_hypervolume"] > 0.0
