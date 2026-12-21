"""Check the coverage policy without requiring coverage.py."""

import unittest

from run_coverage import check_coverage


class TestCoverageLimits(unittest.TestCase):
    def setUp(self):
        self.totals = {
            'covered_lines': 9800, 'num_statements': 10000,
            'covered_branches': 9500, 'num_branches': 10000,
        }

    def test_exact_minimums_pass(self):
        check_coverage(self.totals)

    def test_rounding_cannot_hide_a_single_failure(self):
        for key, count, message in (
            ('covered_lines', 9799, 'Statement coverage below 98%'),
            ('covered_branches', 9499, 'Branch coverage below 95%'),
        ):
            with self.subTest(metric=key):
                totals = dict(self.totals, covered_lines=10000,
                              covered_branches=10000)
                totals[key] = count
                with self.assertRaisesRegex(SystemExit, message):
                    check_coverage(totals)

    def test_both_failures_are_reported(self):
        self.totals.update(covered_lines=9700, covered_branches=9400)
        with self.assertRaises(SystemExit) as raised:
            check_coverage(self.totals)
        self.assertIn('Statement coverage below 98%', str(raised.exception))
        self.assertIn('Branch coverage below 95%', str(raised.exception))

    def test_unmeasured_branches_fail(self):
        self.totals.update(covered_branches=0, num_branches=0)
        with self.assertRaisesRegex(SystemExit, 'Branch coverage was not'):
            check_coverage(self.totals)
