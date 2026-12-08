# Technical report — ESA SpOC 2 quantum communications constellations

Date: 2026-12-08. This report describes the final, reproducible Milestone 6
state. Evaluator-dependent quantities come from the preserved ESA executable
[3], not from an independent orbital or graph reimplementation.

## 1. Abstract

We formulate the ESA SpOC 2 constellation problem as a constrained,
mixed-variable, two-objective minimisation problem and implement a strict
adapter, uniform Random Search baseline, and sequential constraint-aware
NSGA-II. Three paired 500-call seeds, one 2,000-call extension, and an
independently validated pooled archive were persisted. NSGA-II mean 500-call
hypervolume was 0.5566969925 versus 0.5473214518 for Random Search. The final
pooled archive contains 51 vectors, hypervolume 0.5907475672239064, and signed
ESA score -5907.475672239063.

## 2. Introduction

The challenge asks for reliable laser communication between seven motherships
and four selected rover locations through two Walker Delta constellations. The
engineering trade-off is communication quality versus constellation cost. This
project prioritises correctness, reproducibility, and transparent algorithms
over advanced heuristics.

## 3. ESA challenge description

ESA's Advanced Concepts Team defines the SpOC 2 problem [3]. The original
description, evaluator, and submission helper are preserved under
`external/esa/original/`; rover coordinates are under
`data/spoc2/constellations/rovers.txt`. The executable expects that relative
path, so commands run from the repository root.

## 4. Mathematical problem formulation

Let the chromosome be

$$
x = (x_0,\ldots,x_{19}) \in \mathbb{R}^{10}\times\mathbb{Z}^{10}.
$$

The problem is

$$
\min_x F(x)=\bigl(J_1(x),J_2(x)\bigr)
$$

subject to

$$
c_1(x)\le 0,\qquad c_2(x)\le 0,
$$

the inclusive executable bounds in Section 5, integer restrictions, and four
pairwise-distinct rover indices. Both objectives are minimised. Python uses
zero-based positions $x_0,\ldots,x_{19}$; mathematical variable names below
use one-based group notation such as $a_1$ and $r_1$. A candidate is physically
feasible when both inequalities hold and is scoring-eligible only when it is
also strictly inside the official reference rectangle $(1.2,1.4)$.

## 5. Decision variables and search space

The executable reports dimension 20, ten continuous values (`nix=10` integer
values), and these inclusive bounds. The two semi-major-axis variables are
normalised by the planetary radius: the evaluator passes the dimensionless
ratio into SGP4's mean-motion expression using `EARTH_RADIUS**3`. The prose
description calls them kilometres, but the executable interpretation is the
authoritative one.

| Python positions | variables | meaning and units | lower | upper | domain |
|---|---|---|---:|---:|---|
| $x_0$--$x_4$ | $a_1,e_1,i_1,w_1,\eta_1$ | normalised semi-major axis; eccentricity; inclination (rad); argument of perigee (rad); quality indicator | $(1.06,0,0,0,1)$ | $(1.8,0.02,\pi,2\pi,1000)$ | continuous |
| $x_5$--$x_9$ | $a_2,e_2,i_2,w_2,\eta_2$ | same quantities for Walker constellation 2 | $(2,0,0,0,1)$ | $(3.5,0.1,\pi,2\pi,1000)$ | continuous |
| $x_{10}$--$x_{12}$ | $S_1,P_1,F_1$ | satellites per plane; number of planes; Walker phasing repeat | $(4,2,0)$ | $(10,10,9)$ | integer |
| $x_{13}$--$x_{15}$ | $S_2,P_2,F_2$ | corresponding parameters for constellation 2 | $(4,2,0)$ | $(10,10,9)$ | integer |
| $x_{16}$--$x_{19}$ | $r_1,r_2,r_3,r_4$ | zero-based row indices into the 100-entry rover database | $(0,0,0,0)$ | $(99,99,99,99)$ | distinct integers |

The satellite counts are $N_1=S_1P_1$ and $N_2=S_2P_2$. Increasing $a$ changes
orbital scale and mean motion; $e$, $i$, and $w$ alter orbital geometry; $\eta$
changes link quality and cost; $S$, $P$, and $F$ change satellite population
and phasing; rover indices select surface locations. No unsupported relation
such as $F<P$ is imposed.

## 6. Objective functions

The official evaluator constructs a graph at ten evaluated epochs. Let
$QC^*_{t,m,r}$ be the shortest-path value for epoch $t$, mothership $m$, and
rover $r$, where $t=1,\ldots,10$, $m=1,\ldots,7$, and $r=1,\ldots,4$.
The returned first objective is

$$
J_1=\frac{1}{10}\sum_{t=1}^{10}
\left(\frac{1}{7\cdot4}\sum_{m=1}^{7}\sum_{r=1}^{4}QC^*_{t,m,r}\right)\frac{1}{34}.
$$

The second objective is

$$
J_2=\frac{\eta_1S_1P_1+\eta_2S_2P_2}{100000}.
$$

The quality indicators, link distances, zenith term, propagation, and graph
search are all supplied by the official evaluator [3].

## 7. Constraints and feasibility

The evaluator returns

$$
c_1=3000-d_{\min}^{\mathrm{rover}},\qquad
c_2=50-d_{\min}^{\mathrm{eligible\ graph\ pair}}.
$$

The first minimum is computed from pairwise great-circle distances among the
four selected initial rover positions. The second is the minimum admitted-link
distance observed while building the ten evaluated graphs. It is not a
continuous-time collision guarantee.

The adapter's normalized violation is exactly

$$
CV(x)=\frac{\max(0,c_1(x))}{3000}+\frac{\max(0,c_2(x))}{50}.
$$

The adapter additionally requires finite outputs, inclusive bounds, integer
Walker and rover genes, and four distinct rover indices. It never clips,
rounds, repairs, or replaces official evaluator outputs.

## 8. Communication graph and shortest-path evaluation

The evaluator samples an 11-point time grid from the initial epoch through ten
years. Epoch index 0 is used for propagation context; fitness evaluates indices
1 through 10, hence ten evaluated epochs. At each evaluated epoch the position
array contains $S_1P_1+S_2P_2+7+4$ vertices: Walker satellites, seven
motherships, and four rovers. With $S=N_1+N_2$, the vertex count is
$V=S+11$.

For every unordered vertex pair $(i,j)$, the executable computes a line-of-
sight distance to the origin and the cosine of the zenith angle. A pair is
eligible when

$$
\mathrm{LOS}\ge 1.05R_p\quad\text{or}\quad \cos(\theta_z)>0,
$$

where $R_p$ is the planetary radius in kilometres. Eligible pairs receive an
undirected edge in a dense adjacency matrix. `networkx.from_numpy_array`
constructs the graph from that matrix; zero entries are not graph edges. The
quality indicator is selected from $\eta_1$ or $\eta_2$ according to the
destination-column index used by the executable.

For an eligible link of distance $L$, the base edge weight is

$$
w=-\log(\eta)+2\log(L).
$$

If this value is negative, the evaluator replaces it with 1000 as a safeguard.
For links whose source-row index identifies a rover, a valid zenith cosine
$\cos(\theta_z)\ge\cos(\pi/3)$ adds

$$
\frac{1}{\sin\left(\pi/2-\arccos(\cos(\theta_z))\right)};
$$

otherwise the edge weight is set to zero and is therefore not admitted by the
matrix-to-graph conversion. This is the executable's edge-admission behaviour,
not an idealised replacement model.

For each evaluated epoch, `average_shortest_path` performs $7\times4=28$
source-destination queries with NetworkX Dijkstra [2]. An unreachable query
contributes the explicit penalty 10000. The epoch average is then accumulated,
averaged over ten epochs, and divided by 34. The collision-distance minimum is
updated only for eligible pairs encountered in graph construction, so it does
not assert separation for unsampled times or non-eligible pairs.

## 9. Random Search baseline

Uniform sampling draws continuous values from each bound and inclusive integer
values from each integer interval, then samples four distinct rover indices.

```text
RANDOM_SEARCH(seed, budget B):
    initialise seeded Generator, empty archive, and retained records
    while evaluator_calls < B:
        x <- uniform mixed-variable chromosome
        result <- official_evaluator(x)
        record success/failure and update feasible archive
        record archive hypervolume and signed ESA score
    persist evaluations, archive, convergence, and summary
```

## 10. Custom constraint-aware mixed-variable NSGA-II

NSGA-II was selected because it maintains a Pareto approximation while
preserving diversity [1]. The implementation is custom and sequential; PyGMO
is used only for a numerical hypervolume cross-check.

```text
NSGA_II(seed, population size P, budget B):
    sample and evaluate the initial population while calls remain
    update archive, rank fronts, and assign crowding distances
    while calls < B and no time limit has fired:
        choose parents by binary tournament
        generate, repair, validate, and evaluate offspring while calls remain
        update archive after every successful evaluation
        combine parents and offspring; sort and apply elitist survival
        record generation statistics and per-call convergence
    return population, archive, records, failures, and termination reason
```

## 11. Non-dominated sorting and constrained dominance

For minimisation, ordinary Pareto dominance is

$$
a\prec b \iff \left(\forall m\in\{1,2\}: f_m(a)\le f_m(b)\right)
\land\left(\exists m: f_m(a)<f_m(b)\right).
$$

The implementation applies four cases: a feasible candidate dominates an
infeasible candidate; two feasible candidates use ordinary Pareto dominance;
two infeasible candidates are ordered only by strict $CV$; and equally
violating infeasible candidates do not dominate one another, regardless of
their objectives. Thus equal objectives and equal violations are ties.

```text
SORT(P):
    for p in P: domination_count[p] <- 0; dominated[p] <- empty
    for each unordered pair (p,q):
        if constrained_dominates(p,q): add q to dominated[p]
        else if constrained_dominates(q,p): add p to dominated[q]
    F1 <- all p with domination_count[p] == 0; rank(F1) <- 0
    i <- 0
    while Fi is not empty:
        Q <- empty
        for p in Fi:
            for q in dominated[p]:
                domination_count[q] <- domination_count[q] - 1
                if domination_count[q] == 0: rank(q) <- i+1; add q to Q
        Fi+1 <- deterministic sort(Q); i <- i+1
    return fronts
```

With $P$ individuals and $M=2$ objectives, sorting takes $O(MP^2)$ time and
$O(P^2)$ worst-case domination metadata.

## 12. Crowding distance

For a front $F$ and objective $m$, sort by $f_m$. Let
$R_m=\max_{x\in F}f_m(x)-\min_{x\in F}f_m(x)$. For an interior member $i$,

$$
d_i\mathrel{+}=\frac{f_m(i+1)-f_m(i-1)}{R_m}\quad\text{when }R_m>0.
$$

The first and last members receive infinite distance for a non-constant
objective. If $R_m=0$, that objective contributes zero and creates no boundary
preference. One-member fronts receive infinity; two-member fronts preserve both
members with infinity. Infeasible fronts use objective-space diversity only;
constraint violation has already determined the front. Stable objective plus
decision-vector keys make ties deterministic. Infinite runtime values are
serialised as null when a strict JSON representation requires it.

## 13. Binary tournament selection

Two individuals are sampled using the seeded NumPy Generator. Lower rank wins;
if ranks tie, higher crowding distance wins; if both tie, a seeded random
choice wins. No global or unseeded random source is used.

## 14. Crossover, mutation, and repair

Continuous genes use bounded arithmetic crossover and Gaussian mutation with
standard deviation `mutation_scale * (upper-lower)`. Defaults are crossover
probability 0.9, per-gene mutation probability $1/20$, and scale 0.1. Walker
integer genes use uniform parental inheritance and integer perturbation or
resampling. Rover genes use discrete parental inheritance and random valid-index
replacement. Repair is separate from validation: it enforces official bounds,
rounds discrete genes, and replaces duplicate rover indices from a bounded
missing-index pool. Parents are copied before mutation and every offspring is
validated through the adapter.

## 15. Elitist environmental selection

Parents and successfully evaluated offspring are combined, sorted, and copied
front by front. If the next front exceeds capacity, descending crowding distance
selects the remainder with deterministic tie handling. Unchanged parents are
not re-evaluated. A budget or time limit during offspring generation produces a
partial generation while preserving all successful evaluations and archive
updates.

## 16. External Pareto archive

The archive stores feasible, non-dominated evaluated records. A candidate that
is dominated or duplicates an existing official output is rejected; a new
candidate removes members it dominates. It is updated after every successful
call. Hypervolume is recorded after each success, so the external archive
curve is non-decreasing. A scoring view filters strictly inside $(1.2,1.4)$.

## 17. Exact two-dimensional hypervolume

The official reference point is $r=(1.2,1.4)$. Only feasible points with
$J_1<1.2$ and $J_2<1.4$ contribute. The official score is
$-10000\,HV$.

```text
HV(points, reference):
    filter feasible points strictly inside the reference rectangle
    remove duplicate objective pairs and sort by first objective ascending
    area <- 0; previous_y <- reference_y
    for (x,y) in ascending sorted order:
        if y < previous_y:
            area <- area + (reference_x - x) * (previous_y - y)
            previous_y <- y
    return area
```

This is the actual implementation's sweep. For $A=(0.70,0.80)$,
$B=(0.85,0.50)$, $C=(1.00,0.20)$ and $r=(1.2,1.4)$, it returns

$$
0.5(1.4-0.8)+0.35(0.8-0.5)+0.2(0.5-0.2)=0.465.
$$

Sorting dominates the exact two-dimensional calculation: $O(A\log A)$ time
and $O(A)$ working space for archive size $A$.

## 18. Time and space complexity analysis

Let $B$ be the evaluator-call budget, $D=20$ the chromosome dimension, $P$ the
population size, $G\le\lceil B/P\rceil$ the number of generation cycles,
$A$ the current archive size, and $M=2$ the objective count.

### Official evaluator cost

Let $S=N_1+N_2$ and $V=S+11$. For each of $E=10$ evaluated epochs, graph
construction examines $O(V^2)$ vertex pairs and stores a dense $V\times V$
adjacency matrix, requiring $O(V^2)$ memory. Let $E_g\le V(V-1)/2$ be the
number of admitted undirected graph edges. There are 28 Dijkstra queries per
epoch, each costing $O(E_g+V\log V)$ with a heap-based bound. If
$C_{\mathrm{prop}}(S,E)$ denotes SGP4 propagation for both Walker arrays plus
the fixed mothership and rover propagation, then

$$
C_{\mathrm{eval}}(S)=O\left(C_{\mathrm{prop}}(S,E)+
E\left[V^2+28\left(E_g+V\log V\right)\right]\right).
$$

The rover constraint is constant-size $O(4^2)$. Evaluator peak memory is
$O(EV+V^2)$ for position arrays and the dense adjacency/graph representation;
the $V^2$ term dominates at large constellations. The collision minimum is
computed while the same graph-construction pair loop runs, not by a separate
continuous-time simulation.

### Optimisation and persistence cost

Random Search costs

$$
O\left(B\left(C_{\mathrm{eval}}+D+A+A\log A\right)\right)
$$

in the conservative successful-call bound: sampling is $O(D)$, archive
insertion is $O(A)$, and convergence records recompute exact hypervolume in
$O(A\log A)$. Retained evaluation records and vectors require
$O(BD+B+A)$ memory, excluding evaluator memory.

NSGA-II costs

$$
O\left(BC_{\mathrm{eval}}+BD+GMP^2+GMP\log P+BA+BA\log A\right).
$$

The terms represent evaluator calls, operators, fast sorting, crowding, archive
insertion, and per-success hypervolume recording. Peak algorithm memory is
$O(P^2+PD+AD)$: domination sets/counts are $O(P^2)$, population/offspring are
$O(PD)$, and the external archive is $O(AD)$. There is no implemented $PA$
structure, so an $O(P^2+PA)$ claim would not describe this code. Retained
evaluation records add $O(BD+B)$, convergence records add $O(B)$, and checkpoint
I/O rewrites or appends $O(RD+R)$ records at a checkpoint containing $R$ calls.
These are theoretical bounds; measured runtime is dominated by
$C_{\mathrm{eval}}$.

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
NSGA-II used population 40, crossover 0.9, mutation 0.05, and scale 0.1. The
extended seed-42 run used 2,000 calls. The pooled final archive is a separate
validation/export product, not an individual-run algorithm measurement.

## 21. Experimental results and discussion

| algorithm | seed | feasible | scoring | archive (feasible/scoring) | HV | score |
|---|---:|---:|---:|---:|---:|---:|
| Random Search | 42 | 309 | 225 | 25/23 | 0.5425479607 | -5425.4796 |
| NSGA-II | 42 | 430 | 380 | 37/36 | 0.5570738047 | -5570.7380 |
| Random Search | 123 | 300 | 222 | 22/22 | 0.5496767041 | -5496.7670 |
| NSGA-II | 123 | 402 | 365 | 34/32 | 0.5514945779 | -5514.9458 |
| Random Search | 2026 | 324 | 235 | 25/24 | 0.5497396905 | -5497.3969 |
| NSGA-II | 2026 | 446 | 422 | 35/35 | 0.5615225949 | -5615.2259 |

NSGA-II won all three paired comparisons. Mean HV difference was 0.0093755407
(1.712986% relative); this is descriptive evidence from three seeds, not a
statistical significance claim.

## 22. Convergence analysis

Extended seed-42 NSGA-II hypervolume at calls 50, 100, 250, 500, 1000, 1500,
and 2000 was 0.51201661095, 0.52724683016, 0.54592451047, 0.55707380474,
0.56913408472, 0.57783303462, and 0.58950557073. The archive curve is
non-decreasing by construction.

![Figure 1 — Three-seed convergence, mean plus sample standard deviation.](../results/milestone4/figures/convergence_mean_variability.png)

*Figure 1 interpretation:* across the common 500-call checkpoints, NSGA-II's
mean archive hypervolume is consistently above the Random Search mean; the
bands show variability, not confidence intervals.

![Figure 2 — Final hypervolume by seed.](../results/milestone4/figures/final_hypervolume_by_seed.png)

*Figure 2 interpretation:* NSGA-II finishes above the paired Random Search run
for each of the three seeds.

![Figure 3 — Seed-42 scoring Pareto archives.](../results/milestone4/figures/pareto_seed42_comparison.png)

*Figure 3 interpretation:* NSGA-II supplies a broader scoring trade-off set in
the objective plane for seed 42 at the same 500-call budget.

![Figure 4 — Extended seed-42 NSGA-II convergence.](../results/milestone4/figures/extended_nsga_convergence.png)

*Figure 4 interpretation:* the external archive continues improving through
2,000 calls; this extension is separate from the equal-budget comparison.

![Figure 5 — Pooled final Pareto archive.](../results/final/final_pareto_front.png)

*Figure 5 interpretation:* the independently validated pooled archive contains
51 feasible/scoring trade-offs and is separate from individual-run performance.

## 23. Final archive construction

Seven source archives yielded 226 unique records. All 226 independently passed
strict re-evaluation; 221 were scoring. Dominance filtering produced 51
feasible/scoring members, below the official maximum of 100, so no reduction
was required and hypervolume loss was zero. Final HV is 0.5907475672239064, a
gain of 0.0012419964957678387 (0.2106844%) over the best individual run.

## 24. Independent submission validation

Each candidate was checked for length, finiteness, bounds, integer genes,
distinct rovers, and objective/constraint agreement at absolute/relative
tolerance $10^{-10}$. The official helper was invoked in a temporary file;
strict JSON parsing confirmed the one-element schema and 51 vectors. Custom HV
was 0.59074756722390642, PyGMO HV 0.59074756722390631, and the official signed
score -5907.475672239063.

## 25. Reproducibility

Environment pins, commands, checksums, and the clean-copy audit are recorded in
`docs/REPRODUCIBILITY.md`. Seeds are explicit, NumPy Generator state is local,
and output summaries include configuration, calls, failures, archive values,
and timestamps. Raw `outputs/` are ignored and absent from a fresh clone;
generated run directories must be identified from each command's output or
their `summary.json` metadata before analysis/export.

## 26. Limitations and future work

The evaluator is computationally expensive and remains the dominant cost. The
study uses three seeds and modest budgets, so it cannot establish statistical
superiority or global optimality. No feasibility-aware initialization,
parallelism, caching, surrogate model, or adaptive operator was added. The
official sampled-epoch collision check is not a continuous-time guarantee.
Future work can broaden seeds and budgets while preserving the same evaluator
and validation protocol. Online ESA acceptance remains unverified.

## 27. Conclusion

The repository provides a small, inspectable, and reproducible implementation
that executes the authentic evaluator, preserves all official inputs, compares
Random Search with custom NSGA-II, and exports a validated 51-vector archive.
The result is suitable for academic review and controlled manual submission,
subject to the stated limitations.

## 28. References

[1] K. Deb, A. Pratap, S. Agarwal, and T. Meyarivan, “A fast and elitist
multiobjective genetic algorithm: NSGA-II,” *IEEE Transactions on Evolutionary
Computation*, 6(2), 182–197 (2002), DOI
[10.1109/4235.996017](https://doi.org/10.1109/4235.996017).

[2] E. W. Dijkstra, “A note on two problems in connexion with graphs,”
*Numerische Mathematik*, 1, 269–271 (1959), DOI
[10.1007/BF01386390](https://doi.org/10.1007/BF01386390).

[3] ESA Advanced Concepts Team, *SpOC 2 — Quantum Communications
Constellations*, official challenge description, evaluator, rover dataset, and
submission helper. Preserved source provenance is documented in
`external/esa/SOURCES.md`; the public repository is
[github.com/esa/SpOC2](https://github.com/esa/SpOC2).
