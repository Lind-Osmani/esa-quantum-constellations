# Milestone 6 — Final verification and repository audit

Date: 2026-12-08  
Branch: `feature/validation-and-docs`  
Repository: `/Users/blertosmani/Projects/esa-quantum-constellations`

## Audit outcome

The final audit found no evaluator, dataset, algorithm, or submission-schema
defect. The only code changes in this milestone were portability fixes for
serialized provenance paths: generated metadata now records repository-relative
paths instead of developer-specific absolute paths. No objective, constraint,
sampling, archive, hypervolume, or genetic-operator behavior changed.

## Checks performed

| Check | Result |
|---|---|
| Required branch | `feature/validation-and-docs` |
| Official source checksums | unchanged; values in `docs/REPRODUCIBILITY.md` |
| Full pytest suite | 108 passed, 11 warnings |
| Python compilation | all `src/` and `scripts/` modules compile |
| `git diff --check` | clean |
| Final JSON schema | strict validation passed; 51 vectors |
| Independent pooled validation | 226/226 passed; 0 failures |
| Final archive | 51 feasible/scoring members; no reduction needed |
| Final custom hypervolume | 0.59074756722390642 |
| PyGMO hypervolume | 0.59074756722390631 |
| Official signed score | -5907.475672239063 |
| Clean-copy smoke test | official verifier and 35 tests passed |
| Absolute-path portability scan | no `/Users/` or `/private/` paths in curated results |

The full suite includes synthetic tests for sorting, crowding, tournament
selection, mixed operators, repair, exact budgets, partial generations,
failures, determinism, archive monotonicity, persistence, submission schema,
and a small official-evaluator integration test.

## Final artifacts

- `results/final/submission.json` — helper-compatible submission payload.
- `results/final/validation_report.json` — independent re-evaluation evidence.
- `results/final/final_pareto_front.{csv,json,png,pdf}` — selected archive and plot.
- `results/final/candidate_provenance.csv` — source-run provenance.
- `results/final/summary.json` and `manifest.json` — metrics, policy, and hashes.
- `results/milestone4/` — controlled comparison tables and figures.

The final submission is 51 vectors, below the official maximum of 100. The
pooled hypervolume exceeds the best individual run by 0.0012419964957678387
(0.2106844%). This is a descriptive archive-pooling result, not a new
optimization run.

## Integrity and limitations

The official evaluator and data remain unmodified. No upload, credential access,
remote Git operation, TRAPPIST-1 access, or larger experiment was performed.
The ESA online acceptance path remains unverified. The three-seed comparison is
not a statistical significance study, and the implementation makes no global
optimality claim.

Recommended manual GitHub Desktop grouping (without performing it here):
source portability/tests; final export artifacts; documentation and audit.
