# ESA SpOC 2 — Quantum Communications Constellations

Milestone 1 preserves and verifies ESA's official evaluator and rover dataset on
Apple Silicon. Milestones 2.1 and 2.2 add the strict problem adapter, uniform
mixed-variable sampling, constrained dominance, the feasible Pareto archive,
and exact two-objective hypervolume. Milestones 2.3 and 2.4 add the first
optimization baseline: sequential uniform Random Search. NSGA-II is not yet
implemented.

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
