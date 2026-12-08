# Milestone 2.1 — Problem Adapter and Deterministic Sampling

Date: 2026-12-08 (Europe/Belgrade)

## Outcome

The strict ESA problem adapter and deterministic uniform chromosome sampler are
implemented and verified. The official evaluator and rover dataset remain
unchanged. No Random Search, Pareto sorting, hypervolume computation, or NSGA-II
implementation was added.

## Git state

Work began on the required `feature/optimization-foundations` branch from commit
`75c31b7`. The tree was clean before implementation. No Git write operation was
performed by Codex: no staging, commit, branch change, pull, push, merge, rebase,
reset, or discard.

## Files

Created:

- `pyproject.toml`
- `src/esa_spoc2/__init__.py`
- `src/esa_spoc2/problem.py`
- `src/esa_spoc2/sampling.py`
- `tests/conftest.py`
- `tests/test_problem.py`
- `tests/test_sampling.py`
- `scripts/verify_milestone_2_1.py`
- `docs/MILESTONE_2_1.md`
- `docs/milestone_2_1_verification.txt`

Modified:

- `environment.yml`: added only `pytest=7.4.4`.
- `README.md`: added Milestone 2.1 verification commands.

## Adapter decisions

- Bounds, objective count, inequality-constraint count, and integer-variable
  count are read directly from the official evaluator and checked against the
  verified 20-variable contract.
- The first 10 variables are validated as continuous and the final 10 as
  integer-valued. Dimension, shape, finiteness, official bounds, and discrete
  integrality are checked before evaluation.
- Invalid inputs are rejected. They are never rounded, clipped, truncated, or
  repaired.
- The official module needs its hard-coded relative rover path during import.
  The adapter therefore makes one temporary, restored working-directory change
  while loading the module. Individual `evaluate()` calls never change the
  process working directory; this behavior has an automated test.
- Evaluator exceptions and malformed/non-finite outputs raise `EvaluationError`.
  No replacement objective or constraint values are fabricated.
- `EvaluationResult` contains the original validated decision vector, `J1`,
  `J2`, `c1`, `c2`, physical feasibility, normalized aggregate constraint
  violation, positive-reference hypervolume eligibility, and evaluation time.
- Constraint violation is exactly
  `max(0,c1)/3000 + max(0,c2)/50`.
- Positive hypervolume eligibility requires feasibility, `J1 < 1.2`, and
  `J2 < 1.4`. This is classification only; hypervolume is not implemented.

## Sampling decisions

- `numpy.random.Generator` is created through `numpy.random.default_rng(seed)`.
- Continuous variables use uniform sampling over official bounds.
- Discrete variables use inclusive official integer bounds.
- The final four rover indices are sampled without replacement, guaranteeing
  distinct indices without rejection loops.
- The official ordering is retained and every sample passes through strict
  adapter validation.
- No rover compatibility-aware policy was added; uniform sampling remains the
  single baseline policy.

The executable Walker phasing formula is
`2*pi/P/S*F*i + 2*pi/S*j`. `F1` and `F2` have official integer bounds `[0,9]`
independent of their corresponding plane counts. The sampler follows those
bounds exactly and does not invent an `F < P` constraint.

## Automated tests

Command:

```bash
./.venv/bin/python -m pytest
```

Actual result: **39 passed, 11 warnings in 2.28 seconds**.

The warnings are upstream Pyparsing deprecations emitted while importing the
pinned Matplotlib 3.7.3 stack. They do not affect evaluator output and were not
suppressed or addressed through risky dependency upgrades.

Tests cover the evaluator contract, valid evaluation, wrong lengths and shapes,
continuous/integer bounds, inclusive boundaries, fractional integer rejection,
NaN/infinity rejection, constraint violation, physical feasibility, strict
positive-reference classification, official example regression, repeatability,
working-directory preservation, non-finite evaluator output, deterministic
sampling, different seeds, 100 valid samples, integral variables, distinct
rovers, and sample-count validation.

## Regression and sampling verification

Command:

```bash
./.venv/bin/python scripts/verify_milestone_2_1.py
```

Official example result:

| Value | Actual |
| --- | ---: |
| `J1` | 8.3578901423071521 |
| `J2` | 0.014 |
| `c1` | -4526.9940323111286 |
| `c2` | -1027.4580730776868 |

It is physically feasible, has normalized constraint violation 0, and does not
contribute positively relative to `[1.2,1.4]` because `J1` is too large. Its
measured evaluation time was 0.160195500 seconds.

For seed `20261208`, two independent samplers produced identical arrays of shape
`(100,20)`. All chromosomes passed strict validation and all 100 rover sets had
four distinct indices. The little-endian float64 byte digest was:

```text
0397f3052a1e2fb9877b36bb599627c0924229632ed47921c1f57179e93d44db
```

## Benchmark

Each case retained the official example's orbital, quality, and rover values
while varying both constellations' `S` and `P`. Each timing is one actual
`fitness()` call after adapter initialization and warm-up.

| Case | Satellites | Time (s) | J1 | J2 | c1 | c2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Small (`4x2 + 4x2`) | 16 | 0.042313708 | 45.023935780093737 | 0.0056 | -4526.9940323111286 | -1027.4580730776868 |
| Medium (`7x6 + 7x6`) | 84 | 0.591557958 | 0.9754950280922976 | 0.0294 | -4526.9940323111286 | 32.566715628576247 |
| Large (`10x10 + 10x10`) | 200 | 3.038426916 | 0.95248234697501177 | 0.07 | -4526.9940323111286 | -83.222770195336267 |

The medium case is physically infeasible because `c2 > 0`; this is authentic
evaluator output and is not repaired.

## Integrity

The verification script recomputed and matched both Milestone 1 hashes:

- Evaluator: `88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131`
- Rover data: `aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceabac5bd94c17cd08`

## Unresolved issues

There are no implementation, test, evaluator, or checksum failures. The only
observations are the harmless pinned-stack deprecation warnings and normal
single-run benchmark timing variability.

## Recommended commit message

Summary:

```text
feat: add strict problem adapter and deterministic sampling
```

Description:

```text
Wrap the official ESA evaluator with strict mixed-variable validation and
structured constraint-aware results. Add seeded uniform chromosome sampling,
distinct rover selection, regression tests, checksum verification, and small,
medium, and large evaluator benchmarks.
```
