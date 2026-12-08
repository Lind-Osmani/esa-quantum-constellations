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

