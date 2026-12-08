#!/usr/bin/env python3
"""Execute ESA's unmodified SpOC 2 evaluator against its example chromosome."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import importlib
import math
import os
from pathlib import Path
from time import perf_counter


PROJECT_ROOT = Path(__file__).resolve().parents[1]
EVALUATOR_PATH = PROJECT_ROOT / "external" / "esa" / "original" / "constellations_udp.py"
DEPENDENCIES = (
    "python",
    "numpy",
    "scipy",
    "matplotlib",
    "seaborn",
    "networkx",
    "sgp4",
    "pykep",
    "pygmo",
)


def distribution_version(name: str) -> str:
    if name == "python":
        import platform

        return platform.python_version()
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        # Some compiled Conda packages (notably PyKEP) do not install Python
        # distribution metadata even though the module is present.
        module = importlib.import_module(name)
        version = getattr(module, "__version__", "unknown")
        if isinstance(version, dict):
            parts = (version.get("major"), version.get("minor"), version.get("patch"))
            return ".".join(str(part) for part in parts if part is not None)
        return str(version)


def load_official_evaluator():
    spec = importlib.util.spec_from_file_location("esa_spoc2_official", EVALUATOR_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load evaluator from {EVALUATOR_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    # The official evaluator resolves its dataset relative to the working directory.
    os.chdir(PROJECT_ROOT)
    os.environ.setdefault("MPLBACKEND", "Agg")
    matplotlib_cache = PROJECT_ROOT / ".cache" / "matplotlib"
    matplotlib_cache.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("XDG_CACHE_HOME", str(PROJECT_ROOT / ".cache"))
    os.environ.setdefault("MPLCONFIGDIR", str(matplotlib_cache))

    print(f"project_root: {PROJECT_ROOT}")
    print(f"evaluator: {EVALUATOR_PATH}")

    started = perf_counter()
    module = load_official_evaluator()
    import_seconds = perf_counter() - started

    print("dependency_versions:")
    for dependency in DEPENDENCIES:
        print(f"  {dependency}: {distribution_version(dependency)}")
    from sgp4.api import accelerated

    print(f"sgp4_accelerated: {accelerated}")

    # Importing the official file creates module.udp. Construct another instance
    # explicitly so constructor behavior and timing are independently verified.
    started = perf_counter()
    evaluator = module.constellation_udp()
    instantiation_seconds = perf_counter() - started

    lower_bounds, upper_bounds = evaluator.get_bounds()
    dimension = len(lower_bounds)
    integer_variables = evaluator.get_nix()
    objectives = evaluator.get_nobj()
    inequality_constraints = evaluator.get_nic()
    example = evaluator.example()

    print(f"dimension: {dimension}")
    print(f"continuous_variables: {dimension - integer_variables}")
    print(f"integer_variables: {integer_variables}")
    print(f"objectives: {objectives}")
    print(f"inequality_constraints: {inequality_constraints}")
    print(f"rover_dataset_shape: {evaluator.rovers_db.shape}")
    print(f"lower_bounds: {lower_bounds}")
    print(f"upper_bounds: {upper_bounds}")
    print(f"example_chromosome: {example}")

    started = perf_counter()
    values = evaluator.fitness(example)
    evaluation_seconds = perf_counter() - started
    finite = all(math.isfinite(float(value)) for value in values)

    if len(values) != objectives + inequality_constraints:
        raise AssertionError("Evaluator returned an unexpected number of fitness values")
    if not finite:
        raise AssertionError("Evaluator returned at least one non-finite value")

    print(f"objective_1: {values[0]:.17g}")
    print(f"objective_2: {values[1]:.17g}")
    print(f"constraint_1: {values[2]:.17g}")
    print(f"constraint_2: {values[3]:.17g}")
    print(f"constraints_satisfied: {values[2] <= 0.0 and values[3] <= 0.0}")
    print(f"all_finite: {finite}")
    print(f"module_import_and_global_instantiation_seconds: {import_seconds:.9f}")
    print(f"explicit_instantiation_seconds: {instantiation_seconds:.9f}")
    print(f"evaluation_seconds: {evaluation_seconds:.9f}")


if __name__ == "__main__":
    main()
