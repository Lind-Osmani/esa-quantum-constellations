# Milestone 4 — Controlled comparative experiments and convergence analysis

Date: 2026-12-08

## Scope and reproducibility

This milestone compares the existing uniform Random Search baseline with the
custom sequential constraint-aware mixed-variable NSGA-II. The evaluator and
rover data were not changed. Every number below is read from persisted
`summary.json`, `evaluations.csv`, `convergence.csv`, and `pareto_front.json`
artifacts; the analysis script never calls the evaluator.

The required branch was verified as `feature/experiments`. No Git write
operation was performed.

## Runs

All 500-call paired runs used pure uniform initialization, the authentic ESA
evaluator, and no archive injection. NSGA-II used population 40, crossover
probability 0.9, mutation probability 0.05, mutation scale 0.1, and a 1,200 s
safety limit. The seed-42 extended run used the same controls, a 2,000-call
budget, and a 1,800 s limit.

| algorithm | seed | calls | successes | invalid/failures | feasible | scoring | feasible archive | scoring archive | hypervolume | ESA score | runtime (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Random Search | 42 | 500 | 500 | 0 / 0 | 309 | 225 | 25 | 23 | 0.5425479606878392 | -5425.479606878392 | 319.713662 |
| NSGA-II | 42 | 500 | 500 | 0 / 0 | 430 | 380 | 37 | 36 | 0.5570738047362922 | -5570.738047362922 | 270.050072 |
| Random Search | 123 | 500 | 500 | 0 / 0 | 300 | 222 | 22 | 22 | 0.5496767041000088 | -5496.767041000088 | 313.046962 |
| NSGA-II | 123 | 500 | 500 | 0 / 0 | 402 | 365 | 34 | 32 | 0.5514945779048269 | -5514.945779048269 | 224.435905 |
| Random Search | 2026 | 500 | 500 | 0 / 0 | 324 | 235 | 25 | 24 | 0.5497396905222534 | -5497.396905222534 | 307.701763 |
| NSGA-II | 2026 | 500 | 500 | 0 / 0 | 446 | 422 | 35 | 35 | 0.5615225948689541 | -5615.225948689541 | 291.182928 |

The seed-42 2,000-call NSGA-II run completed 2,000/2,000 calls with no invalid
candidate or evaluator failures, 1,646 feasible and 1,478 scoring candidates,
an archive of 48 feasible/scoring members, hypervolume
`0.5895055707281386`, signed score `-5895.055707281386`, and runtime
`931.446935 s`. It completed 50 generations and had no partial generation.

## Paired comparison

| seed | absolute HV improvement | relative HV improvement | NSGA-II feasible rate | Random Search feasible rate | NSGA-II scoring rate | Random Search scoring rate |
|---:|---:|---:|---:|---:|---:|---:|
| 42 | 0.0145258440484530 | 2.6773% | 86.0% | 61.8% | 76.0% | 45.0% |
| 123 | 0.0018178738048181 | 0.3307% | 80.4% | 60.0% | 73.0% | 44.4% |
| 2026 | 0.0117829043467007 | 2.1434% | 89.2% | 64.8% | 84.4% | 47.0% |

NSGA-II won all three paired hypervolume comparisons. Across seeds, mean final
hypervolume was 0.5566969925033578 (sample SD 0.0050246165676967) for NSGA-II
and 0.5473214517700338 (sample SD 0.0041340845003689) for Random Search: an
absolute mean difference of 0.0093755407333240 (1.71299%). These are descriptive
results from three seeds; no statistical significance is claimed.

The extended seed-42 NSGA-II convergence hypervolumes were:

| calls | 50 | 100 | 250 | 500 | 1,000 | 1,500 | 2,000 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| HV | 0.5120166109546203 | 0.5272468301645854 | 0.5459245104718093 | 0.5570738047362922 | 0.5691340847172859 | 0.5778330346248176 | 0.5895055707281386 |

The first 40 decision vectors and objective/constraint outputs of each NSGA-II
run exactly match the corresponding same-seed Random Search run. The extended
seed-42 run also has an identical 500-call prefix to the existing 500-call
seed-42 run.

## Representative chromosomes

The extended run's best feasible J1 was observed at call 1570:

```text
objectives = [0.748622860328162, 0.8243925826209082]
constraints = [-248.35018594355097, -102.88488581129991]
chromosome = [1.6623498951888762, 0.009474363200868686, 0.6470153167633768,
 0.8687962108927841, 887.1939161833558, 2.7093209026579856,
 0.06654074871326583, 0.5374880051363691, 2.366661928791058,
 584.1524658217896, 6.0, 10.0, 8.0, 5.0, 10.0, 3.0, 0.0,
 68.0, 66.0, 37.0]
```

Its best scoring J2 was observed at call 1987:

```text
objectives = [1.0576506583742307, 0.016454157310360835]
constraints = [-965.4934525589351, -1027.4580730776868]
chromosome = [1.7382785791145094, 0.010313090532344749, 0.9655986799311478,
 3.7950925748048094, 1.0, 2.9503046891470674, 0.08472857328958025,
 1.7198132285809233, 1.0405901712068437, 203.05196637951042,
 7.0, 3.0, 9.0, 4.0, 2.0, 5.0, 44.0, 46.0, 89.0, 67.0]
```

## Analysis artifacts and commands

The reusable artifact-only implementation is
`src/esa_spoc2/experiment_analysis.py`, with CLI
`scripts/analyze_experiments.py`. Curated, trackable outputs are under
`results/milestone4/`: run-level CSV, aggregate JSON, paired improvements,
selected convergence, selected Pareto vectors with objective/constraint values,
manifest, and PNG/PDF/SVG figures. No submission JSON was created.

The exact analysis command was:

```bash
./.venv/bin/python scripts/analyze_experiments.py \
  --extended-nsga outputs/nsga2/constraint_aware_mixed_variable_nsga_ii_seed42_20261208T173852.210527Z \
  --output-dir results/milestone4
```

The exact experiment commands were the existing `run_random_search.py` and
`run_nsga2.py` commands with seeds 123 and 2026, followed by NSGA-II seed 42
with `--budget 2000 --time-limit 1800`; all output directories are recorded in
`results/milestone4/manifest.json`.

## Verification

```bash
./.venv/bin/python -m pytest
```

Result: **103 passed** (including two Milestone 4 analysis tests). The tests
cover artifact consistency, paired improvements, and sample-standard-deviation
aggregation in addition to the previous algorithm and evaluator tests.

Official source integrity was rechecked with SHA-256:

```text
external/esa/original/constellations_udp.py       88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131
external/esa/original/constellations_description.md 6d305a952fd245e3e6aa3f8db7f2cfce2e0589cca30fe3722eea143af9efec4a
external/esa/original/submission_helper.py        50893af5c8da9014059b99243a7893054599c4c728c93803195e1a9b7e004a82
data/spoc2/constellations/rovers.txt              aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceabac5bd94c17cd08
```

The only unresolved issue is operational: figure generation can emit local
Matplotlib/font-cache warnings on a locked-down macOS account; the figures
themselves were generated successfully. No evaluator, dataset, or algorithm
correctness issue was found.

Recommended logical commit groupings for the developer are: (1) reusable
analysis module and tests, (2) analysis CLI, (3) curated Milestone 4 results
and figures, and (4) this report. Git staging/committing remains intentionally
manual.
