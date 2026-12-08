# Reproducibility guide

This guide describes the exact local workflow used on 8 December 2026. It
assumes macOS arm64, the repository root as the working directory, and an
Apple-Silicon Miniforge installation.

## Clean setup

```bash
mamba env create --prefix ./.venv --file environment.yml
conda activate ./.venv
./.venv/bin/python scripts/verify_evaluator.py
./.venv/bin/python -m pytest
```

The pinned environment is Python 3.11.18 with NumPy 1.24.4, SciPy 1.10.1,
Matplotlib 3.7.3, NetworkX 3.1, SGP4 2.22, PyKEP 2.6.4, PyGMO 2.19.8, and
pytest 7.4.4. PyKEP is installed from the Apple-Silicon-compatible environment;
no dependency is silently substituted.

The evaluator expects `data/spoc2/constellations/rovers.txt` relative to the
repository root. The verifier therefore runs from that root and confirms the
20-variable, two-objective, two-constraint problem and finite official example
evaluation.

## Integrity checks

The preserved upstream hashes are:

```text
external/esa/original/constellations_udp.py          88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131
external/esa/original/constellations_description.md  6d305a952fd245e3e6aa3f8db7f2cfce2e0589cca30fe3722eea143af9efec4a
external/esa/original/submission_helper.py           50893af5c8da9014059b99243a7893054599c4c728c93803195e1a9b7e004a82
data/spoc2/constellations/rovers.txt                 aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceab5bd94c17cd08
```

The originals are immutable project inputs. The clean-copy audit excluded
`.git`, the virtual environment, caches, and ignored raw outputs, then ran the
official verifier and a 35-test subset successfully in a separate temporary
directory. This checks that no source-tree absolute path is required.

## Experiments

The baseline and primary runs are reproducible with:

```bash
./.venv/bin/python scripts/run_random_search.py --seed 42 --budget 500 --time-limit 900 --output-dir outputs/random-search --checkpoint-interval 25
./.venv/bin/python scripts/run_nsga2.py --seed 42 --population-size 20 --budget 60 --output-dir outputs/nsga2 --checkpoint-interval 20
./.venv/bin/python scripts/run_nsga2.py --seed 42 --population-size 40 --budget 500 --crossover-probability 0.9 --mutation-probability 0.05 --mutation-scale 0.1 --time-limit 1200 --output-dir outputs/nsga2 --checkpoint-interval 40
```

Controlled seed-123 and seed-2026 runs use the same commands with the seed
changed. The extended run uses `--budget 2000 --time-limit 1800`. Raw run
directories are ignored by Git and contain their own summaries, CSV files,
checkpoints, and plots.

Analysis reads those artifacts without reevaluation:

```bash
./.venv/bin/python scripts/analyze_experiments.py \
  --extended-nsga outputs/nsga2/constraint_aware_mixed_variable_nsga_ii_seed42_20261208T173852.210527Z \
  --output-dir results/milestone4
```

## Final independent validation and export

The final export collected the six controlled 500-call runs and the extended
2,000-call run, deduplicated their full-feasible archives, and reevaluated all
226 unique chromosomes through the official evaluator in a fresh process.
Reproduction requires the corresponding raw run directories:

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

The generated `results/final/submission.json` has the exact one-element list
schema produced by the preserved helper, 51 vectors, and no online side effect.
Curated `results/` artifacts are intended to remain trackable; ignored
`outputs/` can be regenerated when raw provenance is needed.
