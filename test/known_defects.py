"""Use ATOOLS_STRICT_TESTS=1 to see full failures for known defects."""

import os
import unittest


def known_defect(test):
    """Remove this decorator from a regression test when its fix lands."""
    if os.environ.get('ATOOLS_STRICT_TESTS') == '1':
        return test
    return unittest.expectedFailure(test)
