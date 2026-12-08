# Milestone 2.2 — Constrained Pareto Dominance, Archive, and Hypervolume

Date: 2026-12-08 (Europe/Belgrade)

## Outcome

Reusable two-objective dominance, feasibility-first constrained dominance, a
deterministic external Pareto archive, and an exact two-dimensional hypervolume
sweep are implemented. All Milestone 2.1 behavior remains covered. No Random
Search or NSGA-II implementation was added.

## Git state

Implementation began from a clean `feature/optimization-foundations` branch.
No files were staged or committed, and no branch, push, pull, merge, rebase,
reset, or discard operation was performed.

## Files

Created:

- `src/esa_spoc2/multiobjective.py`
- `tests/test_multiobjective.py`
- `scripts/verify_milestone_2_2.py`
- `docs/MILESTONE_2_2.md`
- `docs/milestone_2_2_verification.txt`

Modified:

- `src/esa_spoc2/__init__.py`: exports the new multiobjective API.
- `README.md`: adds the Milestone 2.2 verification command.

No dependency was installed, removed, or upgraded.

## Dominance

Standard Pareto dominance minimizes `(J1,J2)`: A must be no worse in both
objectives and strictly better in at least one. Identical objective vectors do
not dominate each other.

Constrained dominance follows the requested order:

1. feasible dominates infeasible;
2. feasible versus feasible uses standard Pareto dominance;
3. infeasible versus infeasible compares normalized aggregate violation;
4. equal aggregate violations do not dominate each other.

Objective reference thresholds are not treated as physical constraints.

Every public dominance/archive/hypervolume path validates that its input is a
finite, internally consistent `EvaluationResult`. Results with non-finite
values, negative runtime, inconsistent feasibility, inconsistent normalized
violation, inconsistent scoring classification, or malformed decision vectors
are rejected rather than admitted to optimization structures.

## Archive policy

`ParetoArchive` stores only feasible, mutually non-dominated results. Insertion:

- rejects infeasible and dominated candidates;
- removes members dominated by the new candidate;
- retains mutually non-dominated candidates;
- rejects an exact repeated chromosome/output;
- raises an error if the same chromosome has conflicting official outputs;
- for identical objectives from different chromosomes, retains the
  lexicographically smallest decision vector, independent of insertion order;
- sorts deterministically by objectives, decision vector, and constraints.

The full archive has no 100-vector limit. `scoring_members` separately exposes
only feasible members strictly inside `(1.2,1.4)`. Thus a feasible point such as
the official example can remain in the complete frontier without contributing
to hypervolume.

## Hypervolume algorithm

The primary `hypervolume_2d()` implementation does not call PyGMO. It:

1. validates results;
2. removes infeasible points and points on or outside the reference boundary;
3. deduplicates objectives;
4. sorts by increasing `J1`;
5. sweeps once, adding a rectangle strip only when `J2` strictly improves.

For a contributing point `(x,y)` and the current best second objective `b`, the
new union area is `(1.2-x)*(b-y)`. Updating `b=y` prevents overlap from being
double counted. Dominated points never improve `b` and add no area.

Complexity for `n` inputs is **O(n log n) time** from sorting and **O(n) space**
for validation/deduplication. The sweep itself is O(n). Empty inputs, duplicate
points, unsorted points, dominated points, infeasible points, boundary points,
and points outside the rectangle are explicitly handled. The returned area is
deterministic and nonnegative.

## ESA score

The preserved official `combine_scores()` uses reference `(1.2,1.4)` and
returns:

```text
-hypervolume * 10000
```

It returns literal `0.0` when no objective point dominates the reference. The
project therefore exposes nonnegative `hypervolume_2d()` separately from
`esa_scaled_score()`, which applies the official negative minimization scaling.

## Analytical verification

For:

```text
A = (0.70, 0.80)
B = (0.85, 0.50)
C = (1.00, 0.20)
D = (0.90, 1.00)
E = (1.10, 0.70)
```

the archive was exactly:

```text
[(0.70, 0.80), (0.85, 0.50), (1.00, 0.20)]
```

Results:

- project hypervolume: `0.46499999999999991` (mathematically `0.465`)
- PyGMO hypervolume: `0.46499999999999997`
- project ESA-scaled score: `-4649.9999999999991`
- official `combine_scores()`: `-4650`

## PyGMO cross-validation

With NumPy Generator seed `20261208`, 100 synthetic point sets containing zero
to 30 points were generated. They included feasible/infeasible points and points
inside/outside the reference rectangle. The maximum absolute difference between
the project sweep and PyGMO was:

```text
1.3322676295501878e-15
```

This is far below the `1e-12` test tolerance.

## Official example

The official example is feasible and enters an empty full archive:

- full archive size: 1
- scoring subset size: 0
- hypervolume: 0

Its `J1 = 8.3578901423071521` lies beyond the reference while its physical
constraints remain satisfied, demonstrating the required separation between
feasibility and score contribution.

## Automated tests

Command:

```bash
./.venv/bin/python -m pytest
```

Actual result:

```text
74 passed, 11 warnings in 1.90s
```

The 11 warnings are the same harmless pinned Matplotlib/Pyparsing deprecations
reported in Milestone 2.1. The test count includes all 39 earlier tests plus 35
new dominance, archive, hypervolume, analytical, edge-case, and randomized
PyGMO tests.

## Integrity

The official files retain their Milestone 1 SHA-256 checksums:

- evaluator: `88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131`
- rover data: `aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceabac5bd94c17cd08`

## Unresolved issues

There are no test, implementation, score-verification, or integrity failures.
Only the already-known upstream deprecation warnings remain.

## Recommended commit message

Summary:

```text
feat: add constrained Pareto archive and exact hypervolume
```

Description:

```text
Implement minimization and constraint-aware dominance, a deterministic feasible
Pareto archive, and an O(n log n) two-dimensional hypervolume sweep. Add exact
ESA score scaling, analytical edge cases, 100 seeded PyGMO cross-checks, and
official example and checksum verification.
```
