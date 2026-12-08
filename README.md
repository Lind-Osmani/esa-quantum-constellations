# ESA SpOC 2 — Quantum Communications Constellations

Milestone 1 preserves and verifies ESA's official evaluator and rover dataset on
Apple Silicon. Milestones 2.1 and 2.2 add the strict problem adapter, uniform
mixed-variable sampling, constrained dominance, the feasible Pareto archive,
and exact two-objective hypervolume. Milestones 2.3 and 2.4 add the first
optimization baseline: sequential uniform Random Search. Milestone 3 adds a
custom constraint-aware mixed-variable NSGA-II implementation.

## Reproduce the environment

From the repository root:

```bash
mamba env create --prefix ./.venv --file environment.yml
conda activate ./.venv
python scripts/verify_evaluator.py
```

The evaluator uses a hard-coded relative dataset path, so run verification from
the repository root. The verification script enforces this automatically.

See `docs/MILESTONE_1.md` for provenance, the executable problem definition,
known specification discrepancies, and the recorded verification output.

## Milestone 3: custom NSGA-II

The custom constraint-aware mixed-variable NSGA-II implementation is in
`src/esa_spoc2/nsga2.py`. It uses pure uniform initialization, standard
constrained fast non-dominated sorting, objective-space crowding distance,
binary tournament selection, bounded arithmetic continuous crossover, separate
Walker-integer and rover operators, explicit repair, elitist environmental
selection, exact call-budget accounting, and the existing external archive.

Run the 60-call smoke experiment:

```bash
./.venv/bin/python scripts/run_nsga2.py \
  --seed 42 --population-size 20 --budget 60 \
  --output-dir outputs/nsga2 --checkpoint-interval 20
```

Run the 500-call comparison experiment:

```bash
./.venv/bin/python scripts/run_nsga2.py \
  --seed 42 --population-size 40 --budget 500 \
  --crossover-probability 0.9 --mutation-probability 0.05 \
  --mutation-scale 0.1 --time-limit 1200 \
  --output-dir outputs/nsga2 --checkpoint-interval 40
```

See `docs/MILESTONE_3.md` for the algorithm decisions, tests, actual
experiments, direct Random Search comparison, and source-integrity hashes.

## Milestone 2.1 checks

The strict evaluator adapter and deterministic uniform sampler live under
`src/esa_spoc2`. Run their complete verification with:

```bash
./.venv/bin/python -m pytest
./.venv/bin/python scripts/verify_milestone_2_1.py
```

The adapter rejects invalid input; it never rounds, clips, repairs, or replaces
failed objective values. No optimization algorithm is included yet.

## Milestone 2.2 checks

Constrained dominance, the deterministic feasible Pareto archive, and exact
two-objective hypervolume are implemented in `src/esa_spoc2/multiobjective.py`.
Run their analytical and PyGMO cross-checks with:

```bash
./.venv/bin/python -m pytest
./.venv/bin/python scripts/verify_milestone_2_2.py
```

## Milestones 2.3–2.4: Random Search

Run the complete automated suite:

```bash
./.venv/bin/python -m pytest
```

Run the reproducible official-evaluator smoke experiment:

```bash
./.venv/bin/python scripts/run_random_search.py \
  --seed 42 \
  --budget 50 \
  --output-dir outputs/random-search \
  --checkpoint-interval 10
```

Run the 500-call baseline with a 15-minute wall-clock limit:

```bash
./.venv/bin/python scripts/run_random_search.py \
  --seed 42 \
  --budget 500 \
  --time-limit 900 \
  --output-dir outputs/random-search \
  --checkpoint-interval 25
```

Each invocation creates a unique directory and never overwrites an earlier
experiment. It contains `summary.json`, complete evaluation and Pareto CSV/JSON
data, convergence data, and two PNG plots. The `outputs/` directory is ignored
by Git but retained locally. See `docs/MILESTONE_2_3_2_4.md` for the algorithm,
actual seed-42 measurements, interpretation, and future initialization advice.
