# Milestones 2.3–2.4 — Random Search baseline

Date: 2026-12-08

## Scope and implementation

This milestone adds a sequential, genuinely uniform Random Search baseline. It
does not add NSGA-II, multiprocessing, handpicked chromosomes, the official
example chromosome, repaired samples, or heuristic sampling.

For every attempt, `UniformChromosomeSampler` draws the ten continuous values
uniformly within their official bounds, the six constellation integers from
their inclusive discrete bounds, and four distinct rover indices without
replacement. `SpOC2Problem` validates the chromosome before the call count is
incremented and invokes the unchanged official evaluator. Successful feasible
results update the existing deterministic `ParetoArchive`; the existing exact
`hypervolume_2d` and `esa_scaled_score` functions record convergence after each
actual evaluator call.

The following counters are intentionally separate: attempts, actual evaluator
calls, successful evaluations, invalid candidates, evaluation failures,
physically feasible candidates, and scoring candidates. A failure after the
official call begins consumes the call budget. Invalid candidates do not. An
attempt cap of ten times the requested call budget prevents an invalid sampler
from looping forever. Termination is recorded as `evaluation_budget`,
`time_limit`, `attempt_limit`, or `interrupted`.

Each run creates a timestamped directory with exclusive creation. JSON and CSV
checkpoints are written to a temporary file in that directory, flushed, and
atomically replaced. A finalization pass writes the complete artifacts and
non-interactive Matplotlib PNGs. JSON serialization rejects NaN and infinity.

For budget `B` and current archive size `A`, one iteration performs one opaque
official evaluation, `O(A)` archive insertion, and `O(A log A)` hypervolume
calculation. The evaluator dominates measured runtime. Excluding evaluator
cost, the worst case across a run is `O(B^2 log B)` when every result remains
non-dominated, while retained run data use `O(B + A)` memory. Checkpoint output
is linear in the number of records written.

## Feasibility, hypervolume, and score

Physical feasibility means both executable inequalities satisfy `c1 <= 0` and
`c2 <= 0`. A physically feasible result contributes positive hypervolume only
when it is also strictly inside the executable reference rectangle:
`J1 < 1.2` and `J2 < 1.4`. Therefore, feasible and scoring counts are not
interchangeable.

The official aggregate is a minimization score:

```text
score = -10000 * hypervolume
```

Consequently, a larger positive hypervolume produces a more negative—and
better—official score. A zero hypervolume produces score `0.0`; it does not by
itself prove an evaluator or optimization failure.

## Exact commands

```bash
./.venv/bin/python -m pytest

./.venv/bin/python scripts/run_random_search.py \
  --seed 42 \
  --budget 50 \
  --output-dir outputs/random-search \
  --checkpoint-interval 10

./.venv/bin/python scripts/run_random_search.py \
  --seed 42 \
  --budget 500 \
  --time-limit 900 \
  --output-dir outputs/random-search \
  --checkpoint-interval 25
```

## Verification

The final complete suite collected 88 tests and reported:

```text
88 passed, 11 warnings in 2.91s
```

The warnings are Matplotlib/Pyparsing deprecation warnings and do not change
evaluation results. The suite covers budget and failure accounting,
deterministic candidates and archives, non-decreasing hypervolume, signed score,
time and attempt limits, empty scoring archives, atomic artifact content,
unique directories, original chromosome preservation, and one real official
evaluator call.

## Official smoke experiment: seed 42, 50 calls

Output directory:
`outputs/random-search/uniform_random_search_seed42_20261208T162243.253581Z`

| Measure | Actual value |
| --- | ---: |
| Termination | `evaluation_budget` |
| Attempts / evaluator calls / successes | 50 / 50 / 50 |
| Invalid candidates / evaluation failures | 0 / 0 |
| Feasible | 32 (64.0%) |
| Scoring | 26 (52.0%) |
| Feasible / scoring Pareto archive | 8 / 8 |
| Best feasible J1 / J2 | 0.7867235980056975 / 0.06783159357505537 |
| Hypervolume | 0.5107190879392234 |
| Official signed ESA score | -5107.190879392234 |
| Elapsed time | 32.802226334111765 s |
| Evaluation time min / median / mean / max | 0.1631123749539256 / 0.48275562457274646 / 0.6553970274655149 / 2.1694935830309987 s |

## Official baseline: seed 42, 500 calls, 900-second cap

Output directory:
`outputs/random-search/uniform_random_search_seed42_20261208T162324.809413Z`

The run reached the complete evaluation budget before the wall-clock limit.
The first 50 chromosomes, objectives, and constraints are exactly equal to the
standalone smoke run, confirming deterministic sampling and evaluation.

| Measure | Actual value |
| --- | ---: |
| Termination | `evaluation_budget` |
| Attempts / evaluator calls / successes | 500 / 500 / 500 |
| Invalid candidates / evaluation failures | 0 / 0 |
| Feasible | 309 (61.8%) |
| Scoring | 225 (45.0%) |
| Feasible / scoring Pareto archive | 25 / 23 |
| Best feasible J1 | 0.7721468131930688 |
| Best feasible J2 | 0.010003028326967308 |
| Hypervolume | 0.5425479606878392 |
| Official signed ESA score | -5425.479606878392 |
| Elapsed time | 319.713662291877 s |
| Evaluation time min / median / mean / max | 0.05028279102407396 / 0.5348808330018073 / 0.638749211397022 / 2.606079166987911 s |

Hypervolume progression was 0.3309140478692721 at call 1,
0.5107190879392234 at call 50, 0.5261969713707223 at call 100,
0.5362241806815108 at call 250, and 0.5425479606878392 at call 500. It never
decreased because convergence is computed from the persistent feasible archive.

Across all 500 results, J1 had min / median / mean / max values of
0.7592989193523386 / 0.8615692678111975 / 10.676358533130289 /
154.85190596479944. J2 had 0.010003028326967308 / 0.35726534519355735 /
0.41022940623943316 / 1.291379605159984. The large J1 tail is meaningful: 121
results had J1 greater than 5. The executable adds a `1e4` penalty whenever a
mothership–rover path is absent, so this tail is evidence of intermittent
communication disconnection rather than non-finite evaluator output.

There were 191 physically infeasible results: 175 violated the rover-spacing
constraint, 19 violated collision avoidance, and 3 violated both. Normalized
constraint violation across all results had median 0.0, mean
0.14024571282541162, and maximum 0.9322816283801441.

Scoring results used 27–180 satellites in total (median 86, mean 89.04). Their
quality factors retained broad support: eta1 ranged 1.6416613961738515–
996.6703711038753 and eta2 ranged 3.4754529261660574–998.8308076963249. This
broad distribution supports keeping substantial uniform diversity rather than
collapsing initialization to one satellite-count or quality region.

### Actual notable chromosomes

Best feasible and scoring J1 (call 386):

```text
[1.3805610111705702, 0.005472130369309682, 1.57042456557872,
 2.0620028396854964, 942.8218280951262, 2.7619487651749433,
 0.047205633596400835, 1.0938906809630662, 4.017512606708103,
 520.5312273423268, 9.0, 5.0, 1.0, 10.0, 9.0, 9.0, 23.0, 42.0, 61.0, 34.0]
objectives  = [0.7721468131930688, 0.8927479272509008]
constraints = [-2379.95738806229, -733.7248236240232]
```

Best feasible J2 (call 396) is not scoring because its disconnected-network J1
is far outside the reference rectangle:

```text
[1.2158470977236904, 0.006079205173721711, 3.044124437534935,
 2.8190806483203197, 45.41301895994416, 2.329377349199499,
 0.03424350896618377, 3.1399885698727097, 1.9018670837144271,
 27.369452933762428, 8.0, 2.0, 5.0, 5.0, 2.0, 2.0, 41.0, 26.0, 30.0, 98.0]
objectives  = [103.65154456031694, 0.010003028326967308]
constraints = [-5543.225195370802, -506.5517080520991]
```

Best scoring J2 (call 64):

```text
[1.127875522503665, 0.013349798462935158, 2.059369711076329,
 4.165184576311489, 20.746678897348982, 2.48982026400767,
 0.019780984725919694, 2.4446347924447163, 5.407500292964235,
 247.4336968489212, 4.0, 10.0, 6.0, 5.0, 3.0, 8.0, 13.0, 28.0, 26.0, 75.0]
objectives  = [0.955597836679843, 0.04541372608627778]
constraints = [-1737.9484130629025, -168.0924131505615]
```

A representative scoring trade-off with the largest single-point reference
rectangle among the 500 evaluated candidates (call 485) is:

```text
[1.7592660607219346, 0.018942829336324393, 2.09271339919474,
 5.386450773662085, 561.6152447427884, 3.416190418117584,
 0.00939363965920912, 2.7142220018448375, 0.3487395864613002,
 339.7679451658025, 6.0, 3.0, 4.0, 7.0, 3.0, 2.0, 55.0, 93.0, 98.0, 64.0]
objectives  = [0.8374648176648629, 0.17244201253852043]
constraints = [-3.128336425751513, -173.80030948513658]
```

## Preserved artifacts

Both run directories contain:

- `summary.json`
- `evaluations.csv`
- `pareto_front.json`
- `pareto_front.csv`
- `convergence.csv`
- `objective_space.png`
- `hypervolume_convergence.png`

The objective plot distinguishes infeasible, feasible non-scoring, scoring, and
archived candidates. The convergence plot uses actual evaluator-call count.

## Official checksum verification

The authentic files remain unchanged:

| File | SHA-256 |
| --- | --- |
| `external/esa/original/constellations_udp.py` | `88637e1f28009364f4bdfba3f0e4334162d281353cbb6b6a8863017d03c69131` |
| `external/esa/original/constellations_description.md` | `6d305a952fd245e3e6aa3f8db7f2cfce2e0589cca30fe3722eea143af9efec4a` |
| `external/esa/original/submission_helper.py` | `50893af5c8da9014059b99243a7893054599c4c728c93803195e1a9b7e004a82` |
| `data/spoc2/constellations/rovers.txt` | `aeab692283f60b9d0fcd2db7af480f2572176811d0c3cfceabac5bd94c17cd08` |

## Recommendations for the future NSGA-II milestone

1. Keep a pure uniform, seed-controlled initialization as the mandatory control.
   The baseline already produced 45% scoring candidates and broad decision-space
   coverage.
2. Compare that control with an explicitly named `feasibility_filtered_rovers`
   initializer that precomputes distinct rover quartets satisfying `c1 <= 0`.
   Do not present it as uniform sampling.
3. Test an explicitly named `connectivity_stratified` initializer that stratifies
   satellite totals and quality factors while retaining orbital and rover
   diversity. The 121 high-J1 cases justify targeting connectivity, while the
   broad scoring ranges argue against a narrow hand-tuned box.
4. A separately reported warm-start experiment may seed some individuals from
   the saved 23-point scoring archive, but it must retain a pure uniform control
   and label the warm start clearly.
5. Use 200–500 calls for development. At the measured mean of 0.63875 s/call,
   2,000 calls require roughly 21 minutes and 5,000 roughly 53 minutes before
   algorithm/checkpoint overhead. Final budgets should therefore be expressed
   in actual evaluator calls and protected by checkpoints and a wall-clock cap.

No initialization strategy in this section has been implemented or evaluated
in this milestone.
