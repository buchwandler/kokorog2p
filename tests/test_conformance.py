from __future__ import annotations

from conformance.tooling.adapter import assert_conforms
from conformance.tooling.validate import CaseRecord


def test_conformance_case(conformance_case: CaseRecord) -> None:
    """Run one selected stable or development corpus case via the public API."""
    assert_conforms(conformance_case)
