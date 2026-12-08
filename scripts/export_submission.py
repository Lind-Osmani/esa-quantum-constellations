#!/usr/bin/env python3
"""Independently validate archived candidates and export the ESA submission."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PROJECT_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from esa_spoc2.multiobjective import hypervolume_2d  # noqa: E402
from esa_spoc2.problem import HYPERVOLUME_REFERENCE, SpOC2Problem  # noqa: E402
from esa_spoc2.submission import (  # noqa: E402
    DEFAULT_TOLERANCE,
    CHALLENGE_ID,
    PROBLEM_ID,
    MAX_SUBMISSION_VECTORS,
    build_archive,
    collect_candidates,
    select_submission_members,
    submission_payload,
    validate_candidates,
    validate_submission_payload,
    validated_results,
)


OFFICIAL_FILES = (
    PROJECT_ROOT / "external/esa/original/constellations_udp.py",
    PROJECT_ROOT / "external/esa/original/constellations_description.md",
    PROJECT_ROOT / "external/esa/original/submission_helper.py",
    PROJECT_ROOT / "data/spoc2/constellations/rovers.txt",
)


def _json_write(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _portable_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT.resolve()))
    except ValueError:
        return str(path)


def _load_official_helper():
    path = PROJECT_ROOT / "external/esa/original/submission_helper.py"
    spec = importlib.util.spec_from_file_location("official_submission_helper", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not import official submission helper")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record_json(record):
    return {
        "candidate_id": record.candidate_id,
        "decision_vector": list(record.decision_vector),
        "passed": record.passed,
        "errors": list(record.errors),
        "objectives": list(record.objectives) if record.objectives else None,
        "constraints": list(record.constraints) if record.constraints else None,
        "physically_feasible": record.physically_feasible,
        "scoring_eligible": record.scoring_eligible,
        "constraint_violation": record.constraint_violation,
        "runtime_seconds": record.runtime_seconds,
        "provenance": [
            {
                "source_experiment": item.source_experiment,
                "algorithm": item.algorithm,
                "seed": item.seed,
                "archive_name": item.archive_name,
                "archive_index": item.archive_index,
                "evaluator_call": item.evaluator_call,
                "recorded_objectives": list(item.recorded_objectives),
                "recorded_constraints": list(item.recorded_constraints),
            }
            for item in record.provenance
        ],
    }


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    fields = sorted({field for row in rows for field in row})
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _plot_archive(output: Path, results) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.5, 5.0))
    points = [result for result in results if result.positive_hypervolume_contribution]
    ax.scatter([result.j1 for result in points], [result.j2 for result in points], color="#ED7D31", alpha=.9)
    ax.axvline(HYPERVOLUME_REFERENCE[0], color="gray", linestyle="--", linewidth=.8)
    ax.axhline(HYPERVOLUME_REFERENCE[1], color="gray", linestyle="--", linewidth=.8)
    ax.set(xlabel="J1", ylabel="J2", title="Final independently validated scoring Pareto archive")
    ax.grid(alpha=.25)
    fig.savefig(output / "final_pareto_front.png", dpi=180, bbox_inches="tight")
    fig.savefig(output / "final_pareto_front.pdf", bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, action="append", required=True, help="Persisted experiment directory; repeat for all seven runs")
    parser.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "results/final")
    parser.add_argument("--tolerance", type=float, default=DEFAULT_TOLERANCE)
    args = parser.parse_args()
    if len(args.run_dir) != 7:
        raise SystemExit("Exactly seven source run directories are required")
    if args.tolerance <= 0:
        raise SystemExit("Tolerance must be positive")

    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    source_records, candidates = collect_candidates(args.run_dir)
    problem = SpOC2Problem(PROJECT_ROOT)
    validation = validate_candidates(problem, candidates, args.tolerance)
    valid_results = validated_results(validation)
    if any(not record.passed for record in validation):
        failed = [record.candidate_id for record in validation if not record.passed]
        raise SystemExit(f"Independent validation failed for candidates: {failed}")

    combined_archive = build_archive(valid_results)
    scoring_archive = list(combined_archive.scoring_members)
    selected, lost_hv = select_submission_members(scoring_archive, MAX_SUBMISSION_VECTORS)
    final_hv = hypervolume_2d(selected)

    # Preserve the strongest independently validated individual archive as a
    # fallback if a future >100-member reduction ever loses too much HV.
    source_hv = {}
    for source in args.run_dir:
        source = _portable_path(Path(source))
        source_results = [
            result for result, record in zip(valid_results, validation)
            if any(item.source_experiment == source for item in record.provenance)
        ]
        source_hv[source] = hypervolume_2d(build_archive(source_results).scoring_members)
    best_individual_hv = max(source_hv.values()) if source_hv else 0.0
    if final_hv + 1e-12 < best_individual_hv:
        best_source = max(source_hv, key=source_hv.get)
        fallback = [
            result for result, record in zip(valid_results, validation)
            if any(item.source_experiment == best_source for item in record.provenance)
            and result.positive_hypervolume_contribution
        ]
        selected = sorted(fallback, key=lambda result: (result.j1, result.j2, result.decision_vector))
        lost_hv = hypervolume_2d(scoring_archive) - hypervolume_2d(selected)
        final_hv = hypervolume_2d(selected)

    payload = submission_payload([result.decision_vector for result in selected])
    submission_path = output / "submission.json"
    _json_write(submission_path, payload)
    reloaded = json.loads(submission_path.read_text(encoding="utf-8"))
    reloaded_vectors = validate_submission_payload(reloaded)
    if reloaded_vectors != [list(result.decision_vector) for result in selected]:
        raise RuntimeError("Submission JSON round-trip changed decision vectors")

    # Exercise the preserved official helper and compare its parsed structure.
    helper = _load_official_helper()
    with tempfile.TemporaryDirectory() as temp:
        helper_path = Path(temp) / "helper_submission.json"
        helper.create_submission(CHALLENGE_ID, PROBLEM_ID, [list(result.decision_vector) for result in selected], str(helper_path), "", "")
        if validate_submission_payload(json.loads(helper_path.read_text(encoding="utf-8"))) != reloaded_vectors:
            raise RuntimeError("Official helper output differs from exported schema")

    # Official combine_scores and PyGMO are independent cross-checks.
    points = [[result.j1, result.j2, result.c1, result.c2] for result in selected]
    official_score = float(problem._module.combine_scores(points))
    import pygmo as pg
    pygmo_hv = float(pg.hypervolume([[result.j1, result.j2] for result in selected]).compute(HYPERVOLUME_REFERENCE)) if selected else 0.0
    custom_score = -final_hv * 10000.0 if final_hv else 0.0

    final_rows = []
    provenance_rows = []
    selected_keys = {result.decision_vector for result in selected}
    for record in validation:
        if record.decision_vector not in selected_keys:
            continue
        final_rows.append({
            "candidate_id": record.candidate_id,
            "j1": record.objectives[0], "j2": record.objectives[1],
            "c1": record.constraints[0], "c2": record.constraints[1],
            "constraint_violation": record.constraint_violation,
            "decision_vector": json.dumps(list(record.decision_vector), separators=(",", ":")),
        })
        for provenance in record.provenance:
            provenance_rows.append({
                "candidate_id": record.candidate_id,
                "source_experiment": provenance.source_experiment,
                "algorithm": provenance.algorithm,
                "seed": provenance.seed,
                "archive_index": provenance.archive_index,
                "evaluator_call": provenance.evaluator_call,
                "recorded_j1": provenance.recorded_objectives[0],
                "recorded_j2": provenance.recorded_objectives[1],
                "recorded_c1": provenance.recorded_constraints[0],
                "recorded_c2": provenance.recorded_constraints[1],
            })
    _write_csv(output / "final_pareto_front.csv", final_rows)
    _json_write(output / "final_pareto_front.json", {
        "hypervolume_reference": list(HYPERVOLUME_REFERENCE),
        "hypervolume": final_hv,
        "official_signed_esa_score": official_score,
        "members": [{
            "decisionVector": list(result.decision_vector),
            "objectives": list(result.objectives),
            "constraints": list(result.constraints),
            "physically_feasible": result.physically_feasible,
            "scoring_eligible": result.positive_hypervolume_contribution,
        } for result in selected],
    })
    _write_csv(output / "candidate_provenance.csv", provenance_rows)
    _json_write(output / "validation_report.json", {
        "tolerance": args.tolerance,
        "source_candidate_records": len(source_records),
        "unique_chromosomes": len(candidates),
        "independently_re_evaluated": len(validation),
        "passed_validation": sum(record.passed for record in validation),
        "failed_validation": sum(not record.passed for record in validation),
        "records": [_record_json(record) for record in validation],
    })
    _json_write(output / "summary.json", {
        "source_archives": len(args.run_dir),
        "source_candidate_records": len(source_records),
        "unique_chromosomes": len(candidates),
        "independently_re_evaluated": len(validation),
        "passing_validation": len(valid_results),
        "passing_physical_feasibility": sum(result.physically_feasible for result in valid_results),
        "passing_scoring_requirements": sum(result.positive_hypervolume_contribution for result in valid_results),
        "combined_feasible_archive": len(combined_archive),
        "combined_scoring_archive": len(scoring_archive),
        "final_submitted_chromosomes": len(selected),
        "best_individual_run_hypervolume": best_individual_hv,
        "combined_archive_hypervolume": hypervolume_2d(scoring_archive),
        "final_submission_hypervolume": final_hv,
        "hypervolume_lost_through_reduction": lost_hv,
        "final_official_signed_esa_score": official_score,
        "custom_signed_esa_score": custom_score,
        "pygmo_hypervolume": pygmo_hv,
        "pygmo_signed_esa_score": -pygmo_hv * 10000.0 if pygmo_hv else 0.0,
        "official_custom_score_difference": official_score - custom_score,
        "official_pygmo_score_difference": official_score + pygmo_hv * 10000.0,
        "source_run_hypervolumes": source_hv,
        "reference_point": list(HYPERVOLUME_REFERENCE),
    })
    _plot_archive(output, selected)
    _json_write(output / "manifest.json", {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_runs": [_portable_path(Path(path)) for path in args.run_dir],
        "submission_schema": {"top_level": "one-element list", "keys": ["decisionVector", "problem", "challenge", "name", "description"], "maximum_vectors": MAX_SUBMISSION_VECTORS},
        "tolerance": args.tolerance,
        "selection": "Greedy smallest marginal exact 2-D hypervolume contribution; ties remove lexicographically smallest (objective, decision vector); fallback to best individual archive if needed.",
        "official_source_sha256": {str(path.relative_to(PROJECT_ROOT)): _sha256(path) for path in OFFICIAL_FILES},
    })
    print(f"Source records: {len(source_records)}")
    print(f"Unique chromosomes: {len(candidates)}")
    print(f"Independent validations passed: {len(valid_results)}")
    print(f"Combined feasible/scoring archive: {len(combined_archive)}/{len(scoring_archive)}")
    print(f"Final submission vectors: {len(selected)}")
    print(f"Final hypervolume: {final_hv:.17g}")
    print(f"Official signed ESA score: {official_score:.17g}")
    print(f"PyGMO hypervolume: {pygmo_hv:.17g}")
    print(f"Output directory: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
