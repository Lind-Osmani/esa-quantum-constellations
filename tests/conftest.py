from __future__ import annotations

import pytest

from esa_spoc2 import EvaluationResult, SpOC2Problem


@pytest.fixture(scope="session")
def problem() -> SpOC2Problem:
    return SpOC2Problem()


@pytest.fixture(scope="session")
def example_result(problem: SpOC2Problem) -> EvaluationResult:
    return problem.evaluate(problem.official_example)
