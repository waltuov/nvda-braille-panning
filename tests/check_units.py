"""Run the added tests against both full buffer classes. The baseline must FAIL at the named assertions."""

import sys
import unittest
from unittest.mock import patch
from verify_braille import After, Before, braille, checks, BASE, HEAD
from tests.unit.test_braille import test_windowEndPos as paging

TESTS = [
    (paging.TestWindowEndPos, name)
    for name in unittest.defaultTestLoader.getTestCaseNames(paging.TestWindowEndPos)
] + [
    (checks.TestCalculate, "test_atWordBoundaries_keepWordWithEndCursor"),
    (checks.TestCalculate, "test_atWordBoundaries_regularSpaceAfterEdge"),
]
assert HEAD == BASE, "Run this with the patches applied to the development snapshot."
for title, cls in (("upstream", Before), ("patched", After)):
    mod = sys.modules[cls.__module__]
    with patch.object(braille, "buffers", mod), patch.object(paging, "BrailleBuffer", cls):
        suite = unittest.TestSuite(test(name) for test, name in TESTS)
        result = unittest.TestResult()
        suite.run(result)
        print(
            f"{title} - {result.testsRun} methods, {len(result.failures)} failed assertions, "
            f"{len(result.errors)} errors, {len(result.skipped)} skipped"
        )
        for test, traceback in result.errors + result.failures:
            print(
                test.id(), next(line for line in traceback.splitlines() if "AssertionError" in line)
            )
        assert result.testsRun == len(TESTS) and not result.errors and not result.skipped
        failed = {test.id().split(" ")[0] for test, _ in result.failures}
        controls = {
            "test_atWordBoundaries_regularSpaceAfterEdge",
            "test_positionMapsFollowUpdatesWithinOneCycle",
        }
        expected = {test(name).id() for test, name in TESTS if name not in controls}
        if title == "upstream":
            assert failed == expected, (failed, expected)
        else:
            assert not failed
print(
    "The regression tests correctly detected the upstream failures. Control tests passed on both."
)
