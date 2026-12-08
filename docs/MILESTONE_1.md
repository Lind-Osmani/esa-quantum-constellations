# Milestone 1 verification report

Date: 2026-12-08 (Europe/Belgrade)

## Outcome

ESA's unmodified evaluator executed successfully on the official example
chromosome. All four returned values were finite and both inequality constraints
were satisfied. No optimization algorithm was implemented.

## Local environment

- Hardware: MacBook Pro `Mac15,6`, Apple M3 Pro, 11 cores, 18 GB RAM.
- OS: macOS 26.5.2, Darwin 25.5.0, native `arm64`.
- Git: Apple Git 2.50.1.
- Miniforge base: `/Users/blertosmani/miniforge3`, Conda 26.9.4 with the
  libmamba solver, Mamba 2.9.0, platform `osx-arm64`.
- Other managers: pyenv 2.6.28, pipx 1.11.1, Homebrew 6.0.9. `uv`, Poetry,
  Micromamba, and standalone virtualenv were not found.
- Python installations observed: Miniforge 3.14.10; framework Python 3.12.3
  and 3.13.0; Homebrew 3.14.4; Apple system Python 3.9.6; pyenv installations
  covering 3.9.7, 3.10.8, 3.11.1, 3.13.x, and 3.14.x.
- Project interpreter: CPython 3.11.18 in the ignored project-local `.venv`.
- An unrelated pre-existing Conda environment was neither activated nor
  inspected beyond the environment inventory.

## Official inputs and integrity

See `external/esa/SOURCES.md` for URLs, SHA-256 checksums, and ESA repository
commit IDs. The API evaluator and rover data were independently compared with
their ESA GitHub copies and were byte-identical. The evaluator remains
unmodified at `external/esa/original/constellations_udp.py`.

The only problem-specific external dataset used by the evaluator is
`data/spoc2/constellations/rovers.txt`: 100 rows of latitude/longitude values in
radians and exactly two columns.

## Installed direct dependencies

| Package | Version | Native conda-forge build |
| --- | --- | --- |
| Python | 3.11.18 | `hd05a0c4_0_cpython` |
| NumPy | 1.24.4 | `py311hb8f3215_0` |
| SciPy | 1.10.1 | `py311h93d07a4_3` |
| Matplotlib base | 3.7.3 | `py311h3bc9839_0` |
| Seaborn | 0.12.2 | `hd8ed1ab_0` |
| NetworkX | 3.1 | `pyhd8ed1ab_0` |
| SGP4 | 2.22 | `py311hddbb800_0` |
| PyKEP | 2.6.4 | `py311h4823e4f_6` |
| PyGMO | 2.19.8 | `py311hbad2298_1` |

SGP4 reported `accelerated: True`; its compiled extension is active. PyKEP and
all compiled numerical dependencies were solved as native `osx-arm64` packages.
No Rosetta environment or source build was used. PyGMO is imported lazily by the
official `combine_scores()` function. The project pins these versions in
`environment.yml`.

The only compatibility accommodation is in the verification harness: it sends
Matplotlib and Fontconfig caches to the ignored project-local `.cache` directory
because the managed execution sandbox cannot write the default user caches.
There is no evaluator patch.

## Executable problem specification

The executable evaluator is authoritative. The decision vector has 20 entries:
the first 10 are continuous and the final 10 are integer-valued.

| Index | Symbol | Type | Bounds | Executable meaning |
| ---: | --- | --- | --- | --- |
| 0 | `a1` | float | [1.06, 1.8] | Walker 1 semi-major axis, normalized by Earth radius |
| 1 | `e1` | float | [0, 0.02] | Walker 1 eccentricity |
| 2 | `i1` | float | [0, pi] | Walker 1 inclination, radians |
| 3 | `w1` | float | [0, 2 pi] | Walker 1 argument of perigee, radians |
| 4 | `eta1` | float | [1, 1000] | Walker 1 quality factor |
| 5 | `a2` | float | [2, 3.5] | Walker 2 semi-major axis, normalized by Earth radius |
| 6 | `e2` | float | [0, 0.1] | Walker 2 eccentricity |
| 7 | `i2` | float | [0, pi] | Walker 2 inclination, radians |
| 8 | `w2` | float | [0, 2 pi] | Walker 2 argument of perigee, radians |
| 9 | `eta2` | float | [1, 1000] | Walker 2 quality factor |
| 10 | `S1` | integer | [4, 10] | Walker 1 satellites per plane |
| 11 | `P1` | integer | [2, 10] | Walker 1 planes |
| 12 | `F1` | integer | [0, 9] | Walker 1 phasing |
| 13 | `S2` | integer | [4, 10] | Walker 2 satellites per plane |
| 14 | `P2` | integer | [2, 10] | Walker 2 planes |
| 15 | `F2` | integer | [0, 9] | Walker 2 phasing |
| 16-19 | `r1..r4` | integer | [0, 99] | Rows in the official rover dataset |

There are two minimization objectives:

1. `J1`: for each of epochs 1 through 10, construct the evaluator's undirected
   line-of-sight graph, compute shortest-path costs for all 7 x 4
   mothership/rover pairs (using 10,000 for an unreachable pair), average them,
   then divide by the hard-coded normalization factor 34. Link cost is based on
   `-log(eta) + 2 log(distance_km)` and the terminal zenith penalty.
2. `J2 = (eta1*S1*P1 + eta2*S2*P2) / 100000`.

There are two inequality constraints; values less than or equal to zero are
feasible:

1. `c1 = 3000 - d_rover_min`, where `d_rover_min` is the evaluator's minimum
   pairwise great-circle distance for the four selected rover rows.
2. `c2 = 50 - d_link_min`, where `d_link_min` is the minimum linked-node
   distance accumulated by `build_graph()` over epochs 1 through 10.

The executable hypervolume reference point is `[1.2, 1.4]` in `(J1, J2)` order.
It filters points that Pareto-dominate that point and returns the negative
hypervolume multiplied by 10,000.

## Written-specification discrepancies

1. The prose calls `a1` a semi-major axis “in km”; the executable treats both
   `a1` and `a2` as multiples of `EARTH_RADIUS`. The example's verbose text also
   calls them normalized.
2. The example's verbose help says the `a1` lower bound is 1.05 and gives
   broader `e1`/different `eta` ranges. `get_bounds()` is authoritative:
   1.06, 0.02, and [1, 1000], respectively.
3. The description names `rover.txt`, while the code and official file are
   `rovers.txt`.
4. The description writes constraints as `fitness(x)[3]` and `fitness(x)[4]`.
   The four-element Python return is `[J1, J2, c1, c2]`, so the correct
   zero-based indices are 2 and 3; index 4 is invalid.
5. The written text says the 50 km constraint is between satellites. The
   executable updates its minimum for eligible links among every node in the
   graph, including motherships and rovers, not only Walker satellites.
6. Rover propagation uses the conventional latitude/longitude mapping, but the
   rover-distance constraint uses a different spherical coordinate mapping.
   Optimization must follow the executable constraint as written unless ESA
   changes the evaluator.
7. The reference vector and executable are `[1.2, 1.4]`, but the following prose
   swaps the cutoffs by saying `J1 < 1.4` and `J2 < 1.2`. Executable cutoffs are
   `J1 < 1.2` and `J2 < 1.4` for strict domination.
8. The description imports `submisson_helper` (misspelled); the downloaded
   official filename and importable module name are `submission_helper`.

## Submission format

The helper writes a JSON array containing one object with keys
`decisionVector`, `problem`, `challenge`, `name`, and `description`. For this
multi-objective problem, `decisionVector` is a list of decision vectors, with up
to 100 vectors documented by ESA. The identifiers are:

- challenge: `spoc-2-quantum-communications-constellations`
- problem: `quantum-communications-constellations`

## Verification result

Command:

```bash
./.venv/bin/python scripts/verify_evaluator.py
```

Official example chromosome:

```text
[1.8, 0.0, 1.2, 0.0, 55.0, 2.3, 0.0, 1.2, 0.0, 15.0,
 10, 2, 1, 10, 2, 1, 13, 21, 34, 55]
```

Returned values:

| Value | Result |
| --- | ---: |
| `J1` | 8.3578901423071521 |
| `J2` | 0.014 |
| `c1` | -4526.9940323111286 |
| `c2` | -1027.4580730776868 |

All values were finite and both constraints were satisfied. Actual measured
times in the recorded successful run were 1.889826209 s for module import plus
the evaluator's module-global instance, 0.000367458 s for a second explicit
instance, and **0.165615292 s for `fitness(example)`**. Exact stdout is preserved
in `docs/verification_output.txt`.

## Repository structure

```text
.
├── .gitignore
├── README.md
├── environment.yml
├── data/spoc2/constellations/rovers.txt
├── docs/
│   ├── MILESTONE_1.md
│   └── verification_output.txt
├── external/esa/
│   ├── SOURCES.md
│   └── original/
│       ├── constellations_description.md
│       ├── constellations_udp.py
│       └── submission_helper.py
└── scripts/verify_evaluator.py
```

Ignored local state includes `.venv`, `.cache`, `.idea`, Python caches, and
generated outputs/submissions.

## Remaining issues and next steps

There are no unresolved execution or dependency errors. The known semantic
discrepancies above should be treated as evaluator behavior, not silently
corrected.

For the next milestone, first add tests that lock down the evaluator adapter,
mixed-variable rounding/validation, constraint convention, and deterministic
seeding. Then establish evaluation-budget and result-serialization conventions
before implementing the requested Random Search baseline and constraint-aware
mixed-variable NSGA-II. Do not change the official source file.
