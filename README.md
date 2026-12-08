# ESA SpOC 2 — Quantum Communications Constellations

Reproducible implementation for the ESA Space “SpOC 2” quantum-communications
constellation challenge. The project preserves the official evaluator and rover
dataset, implements a strict mixed-variable adapter, a uniform Random Search
baseline, and a custom constraint-aware NSGA-II. It is an academic research
repository, not an ESA submission service.

The course deadline is **8 December 2026, 23:59 CET** and the presentation is
scheduled for **16 December 2026**. The executable evaluator
and its data are the source of truth; the written challenge description is used
for context and is reported where it differs from the executable code.

## Verified outcome

All seven source archives were independently re-evaluated before export. The
pooled final archive contains 51 validated decision vectors and is below the
official 100-vector limit.

| Result | Value |
|---|---:|
| Final vectors | 51 |
| Independently re-evaluated candidates | 226 |
| Physically feasible / scoring candidates | 226 / 221 |
| Final hypervolume | 0.5907475672239064 |
| Official signed ESA score | -5907.475672239063 |
| Evaluator failures | 0 |

The pooled archive is deliberately reported separately from the controlled
three-seed comparison. In that comparison, NSGA-II mean hypervolume was
0.5566969925033578 versus 0.5473214517700338 for Random Search (three paired
seeds; descriptive only, no significance claim). The seed-42 2,000-call
NSGA-II run reached hypervolume 0.5895055707281386.

Figures are available in [`results/milestone4/`](results/milestone4/) and
[`results/final/`](results/final/):

- [three-seed convergence](results/milestone4/figures/convergence_mean_variability.png)
- [final hypervolume by seed](results/milestone4/figures/final_hypervolume_by_seed.png)
- [seed-42 Pareto comparison](results/milestone4/figures/pareto_seed42_comparison.png)
- [extended NSGA-II convergence](results/milestone4/figures/extended_nsga_convergence.png)
- [pooled final Pareto front](results/final/final_pareto_front.png)

## Official sources and attribution

- [ESA SpOC2 repository](https://github.com/esa/SpOC2)
- [Challenge page](https://optimize.esa.int/challenge/spoc-2-quantum-communications-constellations/About)
- [Official evaluator](https://api.optimize.esa.int/media/problems/spoc-2-quantum-communications-constellations-quantum-communications-constellatio_BpXhIVq.py)
- Preserved originals: `external/esa/original/`

The preserved evaluator, description, submission helper, and rover file retain
their upstream contents. No explicit redistribution licence was included in
the downloaded ESA files, so this repository attributes and preserves them for
coursework but does not add a licence or claim ownership of that material.
See [`external/esa/SOURCES.md`](external/esa/SOURCES.md) and
[`docs/TECHNICAL_REPORT.md`](docs/TECHNICAL_REPORT.md).

## Reproduce the environment

Apple Silicon is the tested platform (macOS arm64). The pinned environment uses
Python 3.11.18, NumPy 1.24.4, SciPy 1.10.1, Matplotlib 3.7.3, NetworkX 3.1,
SGP4 2.22, PyKEP 2.6.4, PyGMO 2.19.8, and pytest 7.4.4.

```bash
mamba env create --prefix ./.venv --file environment.yml
conda activate ./.venv
./.venv/bin/python scripts/verify_evaluator.py
./.venv/bin/python -m pytest
```

Run commands from the repository root because the official evaluator resolves
the rover dataset relative to that location. `outputs/` is intentionally
ignored by Git; it contains raw run directories and can be regenerated.

## Run the experiments

Random Search baseline:

```bash
./.venv/bin/python scripts/run_random_search.py \
  --seed 42 --budget 500 --time-limit 900 \
  --output-dir outputs/random-search --checkpoint-interval 25
```

NSGA-II smoke test (60 calls):

```bash
./.venv/bin/python scripts/run_nsga2.py \
  --seed 42 --population-size 20 --budget 60 \
  --output-dir outputs/nsga2 --checkpoint-interval 20
```

Primary 500-call NSGA-II run:

```bash
./.venv/bin/python scripts/run_nsga2.py \
  --seed 42 --population-size 40 --budget 500 \
  --crossover-probability 0.9 --mutation-probability 0.05 \
  --mutation-scale 0.1 --time-limit 1200 \
  --output-dir outputs/nsga2 --checkpoint-interval 40
```

Artifact-only analysis (it does not call the evaluator):

```bash
./.venv/bin/python scripts/analyze_experiments.py \
  --extended-nsga <extended-seed42-2000-call-directory> \
  --output-dir results/milestone4
```

The timestamped directories shown in the historical reports identify the runs
used for the published results; they are under ignored `outputs/` and are not
present in a fresh clone. For a new reproduction, run the Random Search and
NSGA-II commands for seeds 42, 123, and 2026, then list the generated
directories with:

```bash
find outputs/random-search outputs/nsga2 -mindepth 1 -maxdepth 1 -type d -print | sort
```

Use the printed directories as the six 500-call inputs to the analysis/export
commands. Run the 2,000-call seed-42 NSGA-II experiment separately and pass its
printed directory as `--extended-nsga`. Each run directory contains
`summary.json`, whose `seed`, `algorithm`, and `evaluator_calls` fields identify
the correct directory; no timestamp should be hard-coded for a new run.

The exact historical seven-run export command, validation policy, and clean-copy
audit are recorded in [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md).
Exporting creates the tracked-compatible
[`results/final/submission.json`](results/final/submission.json); it does not
upload anything.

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

## Repository layout

```text
data/spoc2/                 immutable rover coordinates
external/esa/original/      immutable evaluator, description, helper
src/esa_spoc2/              adapter, sampling, archive, algorithms, persistence
scripts/                    verification, experiment, analysis, export CLIs
tests/                      synthetic and official-evaluator integration tests
results/milestone4/         curated comparison tables and figures
results/final/              validated submission and final archive artifacts
docs/                       milestone, technical, reproducibility, audit reports
outputs/                    ignored raw experiments (regenerated locally)
```

## Scope and limitations

The implementation is sequential and intentionally small: no PyGMO/pymoo/DEAP
optimization code is used, no caching or multiprocessing is enabled, and no
larger experiment was launched after the final 2,000-call run. The evaluator's
orbital propagation and graph shortest paths remain entirely official code.
Three seeds are not a statistical study, and no global-optimum claim is made.
The online ESA acceptance path was not tested and no credentials or upload were
used. See [`docs/FINAL_VERIFICATION.md`](docs/FINAL_VERIFICATION.md) for the
final audit checklist.

## References

1. K. Deb, A. Pratap, S. Agarwal, and T. Meyarivan, “A fast and elitist
   multiobjective genetic algorithm: NSGA-II,” *IEEE Transactions on
   Evolutionary Computation*, 6(2), 182–197, 2002.
   [doi:10.1109/4235.996017](https://doi.org/10.1109/4235.996017)
2. E. W. Dijkstra, “A note on two problems in connexion with graphs,”
   *Numerische Mathematik*, 1, 269–271, 1959.
   [doi:10.1007/BF01386390](https://doi.org/10.1007/BF01386390)
3. ESA, [SpOC2 repository](https://github.com/esa/SpOC2), challenge and
   evaluator resources listed above.

For the complete mathematical formulation, pseudocode, complexity analysis,
and validation evidence, read [`docs/TECHNICAL_REPORT.md`](docs/TECHNICAL_REPORT.md).
