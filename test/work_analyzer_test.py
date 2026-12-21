#!/usr/bin/env python

from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import warnings


class TestWorkAnalysis(unittest.TestCase):
    '''Test stuff implemented in vsc.atools.work_analysis'''

    def test_todo(self):
        from vsc.atools.work_analysis import compute_items_todo 
        expected_todo = set([4, 9])
        expected_completed = set([6, 7, 10])
        expected_failed = set([1, 2, 3, 5, 8])
        data_files = []
        t_str = '1-10'
        log_files = ['data/test.log']
        todo, completed, failed = compute_items_todo(data_files, t_str,
                                                     log_files)
        self.assertEqual(expected_todo, todo)
        self.assertEqual(expected_failed, failed)
        self.assertEqual(expected_completed, completed)

    def test_todo_redo(self):
        from vsc.atools.work_analysis import compute_items_todo 
        expected_todo = set([4, 9])
        expected_completed = set([6, 7, 10])
        expected_failed = set([1, 2, 3, 5, 8])
        data_files = []
        t_str = '1-10'
        log_files = ['data/test.log']
        todo, completed, failed = compute_items_todo(data_files, t_str,
                                                     log_files,
                                                     must_redo=True)
        self.assertEqual(expected_todo | expected_failed, todo)
        self.assertEqual(expected_failed, failed)
        self.assertEqual(expected_completed, completed)

    def test_todo_data(self):
        from vsc.atools.work_analysis import compute_items_todo 
        expected_todo = set([4, 9])
        expected_completed = set([6, 7, 10])
        expected_failed = set([1, 2, 3, 5, 8])
        data_files = ['data/data.csv']
        t_str = None
        log_files = ['data/test.log']
        todo, completed, failed = compute_items_todo(data_files, t_str,
                                                     log_files)
        self.assertEqual(expected_todo, todo)
        self.assertEqual(expected_failed, failed)
        self.assertEqual(expected_completed, completed)

    def test_todo_redo_data(self):
        from vsc.atools.work_analysis import compute_items_todo 
        expected_todo = set([4, 9])
        expected_completed = set([6, 7, 10])
        expected_failed = set([1, 2, 3, 5, 8])
        data_files = ['data/data.csv']
        t_str = None
        log_files = ['data/test.log']
        todo, completed, failed = compute_items_todo(data_files, t_str,
                                                     log_files,
                                                     must_redo=True)
        self.assertEqual(expected_todo | expected_failed, todo)
        self.assertEqual(expected_failed, failed)
        self.assertEqual(expected_completed, completed)

    def test_failed_initialization_closes_connection(self):
        from vsc.atools.log_analysis import LogAnalyzer

        connection = sqlite3.connect(':memory:')
        self.addCleanup(connection.close)
        failure = sqlite3.OperationalError('cannot create tables')
        with patch.object(sqlite3, 'connect', return_value=connection), \
                patch.object(LogAnalyzer, 'init', side_effect=failure), \
                self.assertRaises(sqlite3.OperationalError) as raised:
            LogAnalyzer()
        self.assertIs(raised.exception, failure)
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute('SELECT 1')

    def test_reset_clears_tasks_and_allows_reloading(self):
        from vsc.atools.work_analysis import LogAnalyzer

        analyzer = LogAnalyzer()
        self.addCleanup(analyzer.close)
        analyzer.parse('data/test.log')
        original = analyzer.item_times()
        analyzer.reset()
        self.assertEqual(analyzer.item_times(), [])
        analyzer.parse('data/test.log')
        self.assertEqual(analyzer.item_times(), original)

    def test_analysis(self):
        expected_nr_items = 8
        expected_slave = 'r1i1n3'
        from vsc.atools.work_analysis import LogAnalyzer
        log_file = 'data/test.log'
        analyzer = LogAnalyzer()
        self.addCleanup(analyzer.close)
        with warnings.catch_warnings():
            warnings.simplefilter('error', DeprecationWarning)
            analyzer.parse(log_file)
        item_times = analyzer.item_times()
        self.assertEqual(expected_nr_items, len(item_times))
        self.assertIn((1, expected_slave, 1), item_times)  # Failed
        self.assertIn((6, expected_slave, 1), item_times)  # Completed
        self.assertIn((7, expected_slave, 0), item_times)  # Same second
        slave_times = analyzer.slave_times()
        self.assertEqual(expected_nr_items, len(slave_times))
        self.assertEqual(expected_slave, slave_times[0][0])

    def test_multiple_logs_in_either_order(self):
        from vsc.atools.log_analysis import LogAnalyzer
        from vsc.atools.log_parser import LogParser
        from vsc.atools.work_analysis import TaskStatus, compute_items_todo

        with tempfile.TemporaryDirectory() as directory:
            starts = Path(directory) / 'starts.log'
            ends = Path(directory) / 'ends.log'
            starts.write_text(
                '2 started by a at 2025-01-01 10:00:01\n'
                '1 started by b at 2025-01-01 10:00:00\n'
                '3 started by a at 2025-01-01 10:00:01\n'
            )
            ends.write_text(
                '1 completed by b at 2025-01-01 10:00:05\n'
                '2 failed by a at 2025-01-01 10:00:01: 7\n'
            )
            for logs in ([starts, ends], [ends, starts]):
                with patch.object(LogParser, 'parse_file',
                                  side_effect=AssertionError('sorted log')):
                    status = compute_items_todo(None, '1-4', logs)
                    retry = compute_items_todo(None, '1-4', logs, True)
                self.assertIsInstance(status, TaskStatus)
                self.assertEqual(status, ({3, 4}, {1}, {2}))
                self.assertEqual(status.completed, {1})
                self.assertEqual(status.failed, {2})
                self.assertEqual(retry.todo, {2, 3, 4})
                with LogAnalyzer() as analyzer:
                    for log in logs:
                        analyzer.parse(log)
                    self.assertEqual(analyzer.item_times(),
                                     [(1, 'b', 5), (2, 'a', 0)])
                    self.assertEqual(analyzer.item_stats(), (2, 2.5, 0, 5, 5))
                    self.assertEqual(analyzer.slave_stats(exclude_failed=True),
                                     [('b', 1, 5.0, 5, 5, 5)])

    def test_legacy_imports_and_connection_lifetime(self):
        from vsc.atools import log_analysis, work_analysis

        self.assertIs(work_analysis.LogAnalyzer, log_analysis.LogAnalyzer)
        self.assertIs(work_analysis.DuplicateTaskError,
                      log_analysis.DuplicateTaskError)
        with work_analysis.LogAnalyzer() as analyzer:
            analyzer.parse('data/test.log')
        with self.assertRaises(sqlite3.ProgrammingError):
            analyzer.item_times()
        with self.assertRaises(work_analysis.DuplicateTaskError) as caught:
            with work_analysis.LogAnalyzer() as analyzer:
                analyzer.parse('data/test_multiple_execs.log')
        self.assertIsInstance(caught.exception.__cause__,
                              sqlite3.IntegrityError)
        with self.assertRaises(sqlite3.ProgrammingError):
            analyzer.item_times()


if __name__ == '__main__':
    unittest.main()
