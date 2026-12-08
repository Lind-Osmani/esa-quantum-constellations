# ESA SpOC 2 — Quantum Communications Constellations

Milestone 1 preserves and verifies ESA's official evaluator and rover dataset on
Apple Silicon. No optimization algorithm is implemented in this milestone.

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
