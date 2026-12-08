# Technical report — ESA SpOC 2 quantum communications constellations

Date: 2026-12-08. This report describes the final, reproducible Milestone 6
state. All evaluator-dependent quantities below come from the preserved ESA
executable, not a reimplementation.

## 1. Abstract

We formulated the ESA SpOC 2 constellation problem as a constrained,
mixed-variable, two-objective minimisation problem and implemented a strict
adapter, uniform Random Search, and a sequential constraint-aware NSGA-II.
Three paired 500-call seeds, one 2,000-call extension, and an independently
validated pooled archive were persisted. NSGA-II's mean 500-call hypervolume
was 0.5566969925 versus 0.5473214518 for Random Search. The final pooled,
independently re-evaluated archive contains 51 vectors, hypervolume
0.5907475672, and signed ESA score -5907.475672239063.

## 2. Introduction

The challenge asks for reliable laser communication between seven motherships
and four selected rover locations through two Walker Delta constellations. The
engineering trade-off is communication quality versus constellation cost. The
project prioritises correctness, reproducibility, and transparent algorithms
over advanced heuristics.

## 3. ESA challenge description

The challenge is hosted by ESA's Advanced Concepts Team as SpOC 2. The original
description and executable are preserved under `external/esa/original/`; rover
coordinates are under `data/spoc2/constellations/rovers.txt`. The executable
expects that relative path, so all commands run from the repository root.

## 4. Mathematical problem formulation

Find a chromosome (xinmathbb{R}^{20}) with mixed integer components that
minimises (F(x)=(J_1(x),J_2(x))) subject to (c_1(x)le0) and (c_2(x)le0),
box bounds, integer requirements, and four distinct rover indices. Both
objectives are minimised. A candidate is *feasible* when both inequality
values are non-positive; a *scoring* candidate is additionally inside the
official hypervolume reference rectangle.

## 5. Decision variables and search space

The executable reports dimension 20, ten continuous values (`nix=10` integer
values), and the following inclusive bounds:

| positions | meaning | lower | upper | type |
|---|---|---:|---:|---|
| 0–4 | (a_1,e_1,i_1,w_1,eta_1) | 1.06, 0, 0, 0, 1 | 1.8, .02, π, 2π, 1000 | continuous |
| 5–9 | (a_2,e_2,i_2,w_2,eta_2) | 2, 0, 0, 0, 1 | 3.5, .1, π, 2π, 1000 | continuous |
| 10–12 | (S_1,P_1,F_1) | 4, 2, 0 | 10, 10, 9 | integer |
| 13–15 | (S_2,P_2,F_2) | 4, 2, 0 | 10, 10, 9 | integer |
| 16–19 | (r_1,r_2,r_3,r_4) | 0, 0, 0, 0 | 99, 99, 99, 99 | distinct integer indices |

The two Walker constellation satellite counts are (N_1=S_1P_1) and
(N_2=S_2P_2). No unsupported relation such as (F<P) is imposed.

## 6. Objective functions

The official evaluator constructs a time-varying line-of-sight graph and, for
each epoch, mothership, and selected rover, obtains a shortest communication
cost. It returns

\[
J_1=\frac{1}{10}\sum_{t=1}^{10}\frac{1}{7\cdot4}
\sum_{m=1}^{7}\sum_{r=1}^{4}\frac{QC^*_{t,m,r}}{34}.
\]

The second objective is the normalized constellation cost

\[
J_2=\frac{\eta_1S_1P_1+\eta_2S_2P_2}{100000}.
\]

The evaluator's path cost uses the official quality indicators, link distances,
and rover zenith term. We do not duplicate orbital propagation or path-cost
code; the preserved evaluator is authoritative.

## 7. Constraints and feasibility

The returned inequality values are

\[
c_1=3000-d_{\min}^{\mathrm{rover}},\qquad
c_2=50-d_{\min}^{\mathrm{satellite/graph}},
\]

where the minima are calculated by the evaluator. Feasibility is (c_1\le0)
and (c_2\le0). The adapter additionally enforces finite values, bounds,
integer-valued Walker and rover components, and four distinct rover indices.
It never clips, rounds, repairs, or replaces evaluator outputs.

## 8. Communication graph and shortest path

The official code creates graph nodes for motherships, satellites, and rovers,
adds line-of-sight links, and calls NetworkX Dijkstra shortest paths. A path
starts at a mothership and ends at a rover; intermediate satellite links and
the final zenith condition determine its cost. This project invokes that code
unchanged and therefore does not claim an independent propagation or Dijkstra
implementation.

## 9. Random Search

Uniform sampling draws continuous values from each bound and inclusive integer
values from each integer interval, then samples four distinct rover indices.

```text
RANDOM_SEARCH(seed, budget):
    initialise Generator(seed), empty archive and records
    repeat until evaluator_calls == budget:
        x <- uniform mixed-variable chromosome
        result <- official_evaluator(x)
        record success/failure and update feasible archive
    persist evaluations, archive, convergence, and summary
```

With (B) calls, sampling is (O(BD)), archive maintenance is (O(BA)) for
archive size (A), and evaluator cost dominates total runtime.

## 10. NSGA-II overview and rationale

NSGA-II was selected because it directly maintains a population approximation
to a multi-objective Pareto front while retaining diversity. The implementation
is custom and sequential; PyGMO is used only for a numerical cross-check of
hypervolume, never for optimisation.

```text
NSGA_II(seed, N, budget):
    initialise N uniformly sampled chromosomes and evaluate up to budget calls
    archive every feasible success; rank population and compute crowding
    while calls < budget and time limit not reached:
        choose parents by binary tournament
        generate, repair, and validate mixed-variable offspring
        evaluate only offspring while calls remain (possibly a partial batch)
        update the external archive after each success
        combine parents and offspring; sort fronts and apply survival selection
        persist generation statistics and convergence at the configured interval
    return population, archive, call/failure accounting, and termination reason
```

## 11. Constraint-aware fast non-dominated sorting

The existing constrained-dominance relation first prefers feasible candidates;
among infeasible candidates it prefers lower total positive violation; among
equally feasible candidates it applies ordinary Pareto dominance. Equal
objectives and equal violations do not dominate one another.

```text
SORT(P):
    for p in P: n[p] <- 0; S[p] <- empty
    for each ordered pair (p,q), p != q:
        if dominates(p,q): add q to S[p]
        else if dominates(q,p): n[p] <- n[p] + 1
    F1 <- {p : n[p] == 0}; assign rank 1
    i <- 1
    while Fi is not empty:
        Q <- empty
        for p in Fi:
            for q in S[p]:
                n[q] <- n[q] - 1
                if n[q] == 0: rank[q] <- i+1; add q to Q
        Fi+1 <- Q; i <- i+1
    return all fronts
```

For (N) individuals and (M) objectives, time is (O(MN^2)) and stored
domination sets/counts are (O(N^2)) worst case.

## 12. Crowding distance

Within each front, each objective is sorted deterministically. Boundary members
receive infinite distance when the objective range is nonzero; interior members
receive the range-normalised neighbour gap. Constant objectives contribute zero
and do not create an arbitrary boundary preference. One-member fronts have
infinite distance; two-member fronts preserve both boundaries. Duplicate
vectors are handled deterministically by stable sorting. Infinite distances
are runtime metadata only and are serialised as null where required.

For infeasible fronts, diversity is still measured in objective space; constraint
violation determines rank, not a separate crowding coordinate.

## 13. Binary tournament selection

Two ranked individuals are sampled with the seeded NumPy Generator. Lower rank
wins, then higher crowding distance, then a seeded random tie-break. This gives
reproducible parent selection without hidden global randomness.

## 14. Mixed-variable operators and repair

Continuous genes use bounded arithmetic crossover and Gaussian mutation with
standard deviation `mutation_scale * (upper-lower)` (defaults: crossover 0.9,
per-gene mutation (1/20), scale 0.1). Walker integer genes use uniform
parental inheritance and integer perturbation/resampling. Rover genes inherit
discrete parental values and may be replaced by a random valid index. A separate
repair pass clips only to official bounds, rounds discrete genes to integers,
and replaces duplicates using a bounded missing-index pool. Parents are copied
before mutation; every offspring is validated by the adapter.

## 15. Elitist environmental selection

Parents and successfully evaluated offspring are combined, sorted, and copied
front by front. If a front exceeds remaining capacity, members are selected in
descending crowding distance with deterministic tie handling. Unchanged parents
are not re-evaluated. Partial final generations retain every successful
offspring and archive contribution.

## 16. External Pareto archive

The archive stores feasible non-dominated evaluated records and removes members
dominated by a new record. It is updated after every successful call, so its
hypervolume is non-decreasing. A separate scoring view filters to the official
reference rectangle. The final pooled export unions validated archives from
seven runs and applies deterministic dominance filtering.

## 17. Exact two-dimensional hypervolume

The official reference point is `ref=[1.2, 1.4]`; only points strictly inside
both coordinates contribute. The signed ESA score is `-10000 * HV`.

```text
HV(points, ref):
    keep points strictly below ref in both coordinates
    remove dominated duplicates and sort by first objective ascending
    area <- 0; previous_y <- ref_y
    for (x,y) in reverse sorted order:
        area <- area + (ref_x - x) * (previous_y - y)
        previous_y <- y
    return area
```

The implementation is exact for two objectives and runs in (O(n\log n)) time
after filtering, with (O(n)) working space. It was cross-checked against
PyGMO and the official helper.

## 18. Complexity analysis

Let (D=20), population (N), offspring per generation (N), (G) complete
generations, archive size (A), and official evaluator cost (C_{eval}).
Sampling and operators cost (O(GND)). Sorting costs (O(GMN^2)), crowding
costs (O(GM N\log N)), and archive updates are (O(GNA)) in the simple
implementation. The evaluator contributes (O(GN C_{eval})) and dominates the
measured runs. The archive's repeated exact hypervolume calculation is
(O(A\log A)) per update, or (O(GNA\log A)) in a conservative worst case.
Checkpoint writes append or rewrite (O(R)) records at each checkpoint, where
R is the number of records retained so far; across K checkpoints this is
(O(\sum_k R_k)) I/O. Final CSV/JSON persistence is linear in successful
records and retained archive members, while plotting is offline post-processing.
Peak algorithmic memory is (O(N^2+NA)) for domination metadata plus (O(ND))
chromosomes; retained experiment data scales linearly with the call budget.

## 19. Implementation architecture

`problem.py` wraps the official UDP and strict validation; `sampling.py` owns
seeded mixed-variable sampling; `multiobjective.py` provides dominance, archive,
and hypervolume; `random_search.py` and `nsga2.py` implement the optimizers;
`persistence.py` writes stable artifacts; `experiment_analysis.py` aggregates
curated comparisons; and `submission.py` independently validates, pools, and
exports candidates. Scripts provide thin command-line entry points.

## 20. Experimental methodology

Controlled comparisons used seeds 42, 123, and 2026, 500 official calls per
algorithm, uniform initialisation, and no warm start or archive injection.
NSGA-II used population 40, crossover 0.9, mutation 0.05, scale 0.1. The
extended seed-42 run used 2,000 calls. The pooled final archive is a separate
validation/export product, not part of the equal-budget comparison.

## 21. Controlled results

| algorithm | seed | feasible | scoring | archive | HV | score |
|---|---:|---:|---:|---:|---:|---:|
| Random Search | 42 | 309 | 225 | 25/23 | 0.5425479607 | -5425.4796 |
| NSGA-II | 42 | 430 | 380 | 37/36 | 0.5570738047 | -5570.7380 |
| Random Search | 123 | 300 | 222 | 22/22 | 0.5496767041 | -5496.7670 |
| NSGA-II | 123 | 402 | 365 | 34/32 | 0.5514945779 | -5514.9458 |
| Random Search | 2026 | 324 | 235 | 25/24 | 0.5497396905 | -5497.3969 |
| NSGA-II | 2026 | 446 | 422 | 35/35 | 0.5615225949 | -5615.2259 |

NSGA-II won all three paired hypervolume comparisons. Mean HV difference was
0.0093755407 (1.712986% relative); no significance claim is made.

## 22. Convergence analysis

Extended seed-42 NSGA-II hypervolume at calls 50, 100, 250, 500, 1000, 1500,
and 2000 was respectively 0.51201661095, 0.52724683016, 0.54592451047,
0.55707380474, 0.56913408472, 0.57783303462, and 0.58950557073. The archive
curve is non-decreasing by construction. Figures are in `results/milestone4/`.

## 23. Final pooled archive

Seven source archives yielded 226 unique records. All 226 independently passed
strict re-evaluation; 221 were scoring. Dominance filtering produced 51
feasible/scoring members, so no >100 reduction was required and hypervolume loss
was zero. Final HV is 0.5907475672239064, a gain of 0.0012419964957678387
(0.2106844%) over the best individual run.

## 24. Independent validation

Each candidate was checked for length, finiteness, bounds, integer genes,
distinct rovers, and objective/constraint agreement at absolute/relative
tolerance (10^{-10}). The official helper was invoked in a temporary file;
strict JSON parsing confirmed the one-element schema and 51 vectors. Custom HV
was 0.59074756722390642, PyGMO HV 0.59074756722390631, and the official signed
score -5907.475672239063.

## 25. Reproducibility

Environment pins, commands, checksums, and a clean-copy audit are recorded in
`docs/REPRODUCIBILITY.md`. Seeds are explicit, NumPy Generator state is local,
and output summaries include configuration, calls, failures, archive values,
and timestamps. Raw `outputs/` are ignored; curated `results/` are portable.

## 26. Limitations and future work

The evaluator is computationally expensive and remains the dominant cost. The
study uses three seeds and modest budgets, so it cannot establish statistical
superiority or global optimality. No feasibility-aware initialization,
parallelism, caching, surrogate model, or adaptive operator was added. Future
work can broaden seeds and budgets, while preserving the same evaluator and
validation protocol. Online ESA acceptance still requires a manual check.

## 27. Conclusion

The repository provides a small, inspectable, and reproducible implementation
that executes the authentic evaluator, preserves all official inputs, compares
Random Search with custom NSGA-II, and exports a validated 51-vector archive.
The result is suitable for academic review and controlled manual submission,
subject to the stated limitations.

## 28. References

1. K. Deb, A. Pratap, S. Agarwal, and T. Meyarivan, “A fast and elitist
   multiobjective genetic algorithm: NSGA-II,” *IEEE Transactions on
   Evolutionary Computation* 6(2), 182–197 (2002),
   [doi:10.1109/4235.996017](https://doi.org/10.1109/4235.996017).
2. E. W. Dijkstra, “A note on two problems in connexion with graphs,”
   *Numerische Mathematik* 1, 269–271 (1959),
   [doi:10.1007/BF01386390](https://doi.org/10.1007/BF01386390).
3. ESA Advanced Concepts Team, [SpOC2 repository](https://github.com/esa/SpOC2),
   challenge description, evaluator, helper, and rover data.
4. Preserved executable sources and checksums: `external/esa/SOURCES.md`.
