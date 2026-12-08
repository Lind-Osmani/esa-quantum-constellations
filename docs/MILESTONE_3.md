# Milestone 3 — Custom constraint-aware mixed-variable NSGA-II

Date: 2026-12-08

## Scope

This milestone adds a custom sequential NSGA-II implementation. It uses no
PyGMO, pymoo, DEAP, or other optimization library, and does not alter the ESA
evaluator or rover dataset. Initialization is pure uniform sampling through the
existing deterministic sampler; no official example, Random Search archive,
warm start, or handpicked chromosome is injected.

## Architecture and algorithm

`nsga2.py` contains the transient individual metadata, sorting, crowding,
tournament, mixed-variable operators, repair, environmental selection, and
optimization loop. It reuses the existing adapter, `EvaluationResult`,
constraint-aware dominance, `ParetoArchive`, exact hypervolume, and score.
`persistence.py` writes the same evaluation/Pareto/convergence formats as
Random Search and adds `generations.csv` for NSGA-II generation records.

The loop is:

```text
sample and evaluate an initial population
rank it with constrained fast non-dominated sorting
assign objective-space crowding distances
while evaluator budget and time remain:
    select parents by binary tournament
    apply mixed-variable crossover and mutation
    repair and strictly validate each offspring
    evaluate offspring sequentially
    update the external feasible archive after every successful call
    rank parents + successful offspring
    retain complete fronts, then the highest crowding-distance remainder
    checkpoint at the configured call interval
```

Every evaluator call—including a failed call—consumes the exact budget. A
partial final generation is retained and recorded when the remaining budget is
smaller than the population size. Invalid candidates and evaluator failures
remain separate counters. An attempt cap prevents invalid operator/sampler
behavior from looping forever. Keyboard interruption preserves completed
records through finalization.

### Fast non-dominated sorting

The implementation maintains each individual's domination count and list of
dominated population indices, builds successive fronts, and assigns ranks. It
uses the existing `constrained_dominates`: feasible solutions outrank
infeasible solutions; feasible solutions use objective Pareto dominance; and
infeasible solutions are ordered by normalized constraint violation. Equal
objectives and equal violations therefore do not dominate one another.

For M objectives and N individuals, sorting has the standard O(MN²) time bound
and O(N²) worst-case auxiliary space for dominated sets. Here M=2.

### Crowding distance

Each front is processed independently. Objective contributions are normalized by
the objective range. Boundary members receive infinite crowding distance when a
range is non-constant; constant objectives are skipped entirely, so a constant
objective cannot create an arbitrary boundary preference. Fronts of one and two
members are handled explicitly. Duplicate objective vectors receive equal
contributions unless another objective separates them. Infeasible fronts use the
same objective-space diversity policy; constraint violation has already
determined their rank.

Infinite distances are transient selection metadata only and are never written
as JSON values.

### Operators and repair

Defaults are crossover probability 0.9, mutation probability 1/20 per variable
(or an explicit CLI value), and Gaussian mutation scale 0.1 of each continuous
range.

- Continuous orbital variables use bounded arithmetic crossover and range-scaled
  Gaussian mutation.
- Walker integer variables use uniform parent inheritance and ±1 integer
  perturbation.
- Rover variables use discrete parental inheritance and random valid index
  replacement.
- Repair clips continuous values, rounds and clips integer values, and replaces
  duplicate rover indices from a finite available set. It never mutates parent
  arrays and does not impose unsupported constraints such as `F < P`.

Every repaired child is validated by the existing strict adapter before the
official evaluator call.

## Exact commands

```bash
./.venv/bin/python -m pytest

./.venv/bin/python scripts/run_nsga2.py \
  --seed 42 \
  --population-size 20 \
  --budget 60 \
  --output-dir outputs/nsga2 \
  --checkpoint-interval 20

./.venv/bin/python scripts/run_nsga2.py \
  --seed 42 \
  --population-size 40 \
  --budget 500 \
  --crossover-probability 0.9 \
  --mutation-probability 0.05 \
  --mutation-scale 0.1 \
  --time-limit 1200 \
  --output-dir outputs/nsga2 \
  --checkpoint-interval 40
```

## Automated verification

The complete suite collected 101 tests:

```text
101 passed, 11 warnings in 5.07s
```

The tests cover known multi-front sorting, constraint-aware ranking, equal
objectives and violations, crowding edge cases and constant ranges, tournament
selection, deterministic/reproducible mixed operators, bounds/integer/rover
repair, parent immutability, elitist survival, exact budgets, partial
generations, time limits, failures, persistence, initialization equivalence,
and a real official-evaluator integration.

## Smoke experiment: seed 42, population 20, 60 calls

Output directory:
`outputs/nsga2/constraint_aware_mixed_variable_nsga_ii_seed42_20261208T170122.380196Z`

| Measure | Actual value |
| --- | ---: |
| Termination | `evaluation_budget` |
| Calls / successes | 60 / 60 |
| Invalid candidates / failures | 0 / 0 |
| Completed / partial generations | 3 / 0 |
| Feasible candidates | 50 (83.3333%) |
| Scoring candidates | 44 (73.3333%) |
| Feasible / scoring archive | 11 / 11 |
| Hypervolume | 0.50890160787188965 |
| Official signed ESA score | -5089.0160787188961 |
| Runtime | 38.427368 s |

## Primary experiment: seed 42, population 40, 500 calls

Output directory:
`outputs/nsga2/constraint_aware_mixed_variable_nsga_ii_seed42_20261208T170208.574689Z`

| Measure | NSGA-II | Random Search baseline |
| --- | ---: | ---: |
| Calls / successes | 500 / 500 | 500 / 500 |
| Invalid candidates / failures | 0 / 0 | 0 / 0 |
| Completed / partial generations | 12 / 1 | n/a |
| Feasible candidates | 430 (86.0%) | 309 (61.8%) |
| Scoring candidates | 380 (76.0%) | 225 (45.0%) |
| Feasible / scoring archive | 37 / 36 | 25 / 23 |
| Hypervolume | 0.5570738047362922 | 0.5425479606878392 |
| Official signed ESA score | -5570.738047362922 | -5425.479606878392 |
| Runtime | 270.050072 s | 319.713662 s |

Absolute hypervolume improvement is `0.01452584404845303`; relative
improvement over Random Search is `2.677338244905989%`. Because ESA minimizes
the signed score, this is also an improvement from `-5425.479606878392` to the
more negative `-5570.738047362922`.

The 500-call convergence ended at HV 0.5570738047362922. Intermediate values
were 0.5092969960211307 at call 40, 0.5249541799911758 at call 80,
0.5425959546938074 at call 200, 0.5549884734620766 at call 400, and
0.5558387417669783 at call 480. The external archive makes this curve
non-decreasing.

### Actual scoring chromosomes

Best feasible J1 and scoring solution (call 210):

```text
[1.4943413657183882, 0.008134600971848684, 2.2593867417315505,
 3.3619134020860537, 629.1527160581844, 2.899041347380131,
 0.04815867993577465, 0.978172619761215, 2.8017012123134846,
 717.7494388080711, 8.0, 10.0, 4.0, 9.0, 10.0, 8.0,
 12.0, 50.0, 11.0, 76.0]
objectives  = [0.7644986574284435, 1.1492966677738115]
constraints = [-845.7106691661907, -155.40069139838948]
```

Best scoring J2 (call 190):

```text
[1.7161525024293396, 0.010033817144205266, 0.5185429316014376,
 3.7608972952219273, 79.58900169586231, 2.968375385245886,
 0.0847977231971935, 1.7387570598358455, 0.9748861304626657,
 197.98314042097996, 8.0, 4.0, 9.0, 5.0, 2.0, 6.0,
 44.0, 42.0, 89.0, 67.0]
objectives  = [0.9581919836966447, 0.04526679458477394]
constraints = [-965.4934525589351, -289.05964438987127]
```

The best feasible J2 overall was `0.0421374786132586` at call 462, but its
J1 was 15.61497061632765 and therefore it was outside the scoring reference
rectangle. All vectors and official outputs are preserved in
`evaluations.csv` and `pareto_front.json`.

## Complexity

For population size P, two objectives M=2, and archive size A, each generation
uses O(M(2P)²) sorting time and O(P²) sorting space, O(MP log P) crowding time,
and O(P) population storage. Across G generations, evaluator cost dominates;
the algorithmic selection bound is O(GMP²), with retained evaluation records
and archive data using O(B + A) memory for B actual calls. Hypervolume recording
adds O(A log A) per call using the existing exact two-dimensional routine.

## Official source integrity

The immutable official files still match their verified SHA-256 hashes:

| File | SHA-256 |
| --- | --- |
| `external/esa/original/constellations_udp.py` | `88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131` |
| `external/esa/original/constellations_description.md` | `6d305a952fd245e3e6aa3f8db7f2cfce2e0589cca30fe3722eea143af9efec4a` |
| `external/esa/original/submission_helper.py` | `50893af5c8da9014059b99243a7893054599c4c728c93803195e1a9b7e004a82` |
| `data/spoc2/constellations/rovers.txt` | `aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceabac5bd94c17cd08` |

No larger experiments, submission export, or Git operations were performed.
