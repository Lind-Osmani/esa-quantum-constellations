# Milestone 5 — Independent validation and official ESA submission export

Date: 2026-12-08

## Outcome

The required branch was verified as `feature/validation-and-docs`. The seven
persisted Milestone 2–4 source archives were collected, deduplicated, and
re-evaluated through the unchanged ESA evaluator in a fresh Python process.
No evaluator, dataset, or helper file was modified, and no online upload was
attempted.

## Verified official submission schema

The preserved `submission_helper.py` constructs exactly:

```json
[
  {
    "decisionVector": [[x1, x2, "...", x20], "..."],
    "problem": "quantum-communications-constellations",
    "challenge": "spoc-2-quantum-communications-constellations",
    "name": "",
    "description": ""
  }
]
```

The top level is a one-element list. `decisionVector` is a list of up to 100
20-value vectors. The first 10 values are continuous; the last 10 are
integer-valued, with four distinct rover indices in positions 16–19. The
official evaluator reports 20 variables, 2 objectives, 2 inequality
constraints, and bounds matching `SpOC2Problem`.

The executable `combine_scores()` uses reference point `[1.2, 1.4]`, filters
points strictly inside that rectangle, computes PyGMO hypervolume, and returns
`-10000 * HV`. The prose description contains a sentence that reverses the
axis labels when describing the limits; the executable implementation and
adapter are treated as authoritative.

## Candidate collection and independent validation

Source archives:

- Random Search seeds 42, 123, and 2026 (500 calls each).
- NSGA-II seeds 42, 123, and 2026 (500 calls each).
- Extended NSGA-II seed 42 (2,000 calls).

The source full-feasible archives contained 226 candidate records. No exact
duplicate chromosomes occurred, so 226 unique chromosomes were independently
re-evaluated. All 226 passed strict length, finite-value, bound, integer, and
distinct-rover checks. All 226 matched persisted objectives and constraints at
relative/absolute tolerance `1e-10`; no validation failures occurred.

Of the recomputed candidates, 226 were physically feasible and 221 were inside
the official scoring reference rectangle.

## Combined archive and submission

The recomputed union produced 51 feasible non-dominated members, all 51 of
which were scoring members. Since this is below the official limit of 100,
every scoring non-dominated member was retained. No greedy reduction was
needed and hypervolume loss was exactly zero.

The reusable reduction implementation is nevertheless present for future
archives exceeding 100 members. It repeatedly removes the member with the
smallest exact marginal 2-D hypervolume contribution, with deterministic
lexicographic tie-breaking on `(J1, J2, decision vector)`. Recomputing each
candidate's contribution gives O((N-K)N² log N) worst-case time using the
current exact hypervolume routine; this greedy procedure is deterministic but
does not guarantee a globally optimal subset. A best individual-run scoring
archive fallback is used if reduction would fall below the best validated
individual-run hypervolume.

| Measure | Value |
|---|---:|
| Source archives | 7 |
| Source candidate records | 226 |
| Unique chromosomes | 226 |
| Independently re-evaluated | 226 |
| Passing physical feasibility | 226 |
| Passing scoring requirements | 221 |
| Combined feasible archive | 51 |
| Combined scoring archive | 51 |
| Final submitted chromosomes | 51 |
| Best individual-run HV | 0.5895055707281386 |
| Combined archive HV | 0.5907475672239064 |
| Final submission HV | 0.5907475672239064 |
| HV loss through reduction | 0.0 |
| Final official signed ESA score | -5907.475672239063 |

The pooled archive is a separate result from the controlled three-seed,
equal-budget comparison in Milestone 4. The pooled submission improves on the
best individual run by `0.0012419964957678387` HV (0.2106844%).

## Cross-validation

| Calculation | Result |
|---|---:|
| Custom exact HV | 0.59074756722390642 |
| PyGMO HV | 0.59074756722390631 |
| Official signed score | -5907.475672239063 |
| Custom signed score | -5907.475672239064 |
| PyGMO signed score | -5907.475672239063 |

The custom-vs-official score difference was `9.09e-13`; the PyGMO-vs-official
difference was zero at reported precision. The official helper was invoked in
a temporary file and its parsed output matched the exported JSON schema. The
exported JSON was then reloaded with strict JSON parsing and validated again.

## Reproduction

The export implementation is
`src/esa_spoc2/submission.py`; the command-line entry point is
`scripts/export_submission.py`. The exact command used was:

```bash
./.venv/bin/python scripts/export_submission.py \
  --run-dir outputs/random-search/uniform_random_search_seed42_20261208T162324.809413Z \
  --run-dir outputs/random-search/uniform_random_search_seed123_20261208T171927.844730Z \
  --run-dir outputs/random-search/uniform_random_search_seed2026_20261208T172840.067224Z \
  --run-dir outputs/nsga2/constraint_aware_mixed_variable_nsga_ii_seed42_20261208T170208.574689Z \
  --run-dir outputs/nsga2/constraint_aware_mixed_variable_nsga_ii_seed123_20261208T172450.134101Z \
  --run-dir outputs/nsga2/constraint_aware_mixed_variable_nsga_ii_seed2026_20261208T173353.959827Z \
  --run-dir outputs/nsga2/constraint_aware_mixed_variable_nsga_ii_seed42_20261208T173852.210527Z \
  --output-dir results/final
```

The export directory contains:

- `submission.json` — official helper-compatible submission only.
- `validation_report.json` — every independent re-evaluation and provenance.
- `final_pareto_front.csv` and `final_pareto_front.json` — selected vectors and recomputed values.
- `candidate_provenance.csv` — source experiment and evaluator-call provenance.
- `summary.json` — measured counts, scores, and cross-checks.
- `final_pareto_front.png` and `final_pareto_front.pdf` — final objective-space plot.
- `manifest.json` — source paths, schema, tolerance, selection policy, and checksums.

Local validation passed. This does not constitute acceptance by the online ESA
platform. Manual submission, if desired, is to upload
`results/final/submission.json` through the ESA interface after reviewing the
separate validation report. No upload or credential access was performed.

## Tests and integrity

```bash
./.venv/bin/python -m pytest
python -m py_compile src/esa_spoc2/submission.py scripts/export_submission.py
git diff --check
```

The full suite result was **108 passed, 11 warnings**. Warnings were existing
Matplotlib/PyParsing deprecations only.

SHA-256 checksums remain unchanged:

```text
external/esa/original/constellations_udp.py          88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131
external/esa/original/constellations_description.md  6d305a952fd245e3e6aa3f8db7f2cfce2e0589cca30fe3722eea143af9efec4a
external/esa/original/submission_helper.py           50893af5c8da9014059b99243a7893054599c4c728c93803195e1a9b7e004a82
data/spoc2/constellations/rovers.txt                 aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceabac5bd94c17cd08
```

Remaining limitations are that online acceptance was not tested and no new
optimization experiments were launched. Recommended logical commits are:
(1) submission collection/validation module and tests, (2) export CLI, (3)
`results/final` artifacts, and (4) this report. Git staging and commits remain
manual.
