"""Direct tests of the Python command entry points and shared input code."""

import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import acreate
import aenv
import aload
import alog
import arange
import areduce
from vsc.atools import __version__
from vsc.atools.data import count_rows, read_row

COMMANDS = (acreate, aenv, aload, alog, arange, areduce)


class TestEntryPoints(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.config = self.work / 'site.conf'
        self.config.write_text(
            '[global]\nshell = tcsh\nbatch_system = site\nmode = custom\n'
            '[site]\narray_idx_var = TASK\njob_name_var = NAME\n'
            'job_id_var = JOB\nsubmission_dir = SUBMIT\n'
            '[custom]\nempty = init\nreduce = collect\n'
            '[text]\nempty = empty_text\nreduce = reduce_text\n'
        )
        self.data = self.work / 'input.csv'
        self.data.write_text('x,y\n1,2\n3,4\n')

    def test_main_returns_codes_instead_of_exiting(self):
        for command in COMMANDS:
            with self.subTest(command=command.__name__):
                with redirect_stdout(StringIO()) as output:
                    self.assertEqual(command.main(['--help']), 0)
                self.assertIn('--conf', output.getvalue())
                self.assertIn('--version', output.getvalue())
                with redirect_stdout(StringIO()) as output:
                    self.assertEqual(command.main(['--version']), 0)
                self.assertEqual(output.getvalue(),
                                 f'{command.__name__} (atools) {__version__}\n')
                with redirect_stderr(StringIO()) as errors:
                    self.assertEqual(command.main(['--invalid-option']), 2)
                self.assertTrue(errors.getvalue())

    def test_os_error_without_errno_returns_one(self):
        with patch('aenv.read_row', side_effect=OSError('read failed')), \
                redirect_stdout(StringIO()) as output, \
                redirect_stderr(StringIO()) as errors:
            status = aenv.main(['--conf', str(self.config), '--id', '1',
                                '--data', str(self.data)])
        self.assertEqual(status, 1)
        self.assertEqual(output.getvalue(), '')
        self.assertEqual(errors.getvalue(), '### IOError: read failed\n')

    def test_direct_runs_read_site_settings_once(self):
        job = self.work / 'job.sh'
        job.write_text('#!/bin/tcsh\necho hello\n')
        log = Path('data/test.log')
        cases = [
            (acreate, [str(job)], 'setenv PATH'),
            (aenv, ['--data', str(self.data)], 'setenv x "3"'),
            (alog, ['--state', 'start'], ''),
            (arange, ['-t', '3-4'], '3-4\n'),
            (aload, ['--log', str(log)], 'task statistics:'),
            (areduce, ['-t', '2', '--pattern', str(self.data),
                       '--out', str(self.work / 'out')], ''),
        ]
        env = dict(TASK='2', NAME='sample', JOB='8', SUBMIT=str(self.work))
        for module, args, expected in cases:
            with self.subTest(command=module.__name__):
                parser = module.create_parser()
                argv = [*args, '--conf', str(self.config)]
                options = parser.parse_args(argv)
                with patch.dict(os.environ, env), \
                        patch.object(Path, 'open', autospec=True,
                                     side_effect=Path.open) as opened, \
                        patch('areduce.subprocess.check_call') as invoke, \
                        redirect_stdout(StringIO()) as output:
                    self.assertEqual(module.run(options), 0)
                reads = [c for c in opened.call_args_list
                         if c.args[0] == self.config]
                self.assertEqual(len(reads), 1)
                if expected:
                    self.assertIn(expected, output.getvalue())
                else:
                    self.assertEqual(output.getvalue(), '')
                if module is areduce:
                    self.assertEqual([Path(c.args[0][0]).name
                                      for c in invoke.call_args_list],
                                     ['init', 'collect'])
        self.assertIn('2 started by ', (self.work / 'sample.log8').read_text())

    def test_shell_and_mode_override_configuration(self):
        conf = ['--conf', str(self.config)]
        with redirect_stdout(StringIO()) as output:
            code = aenv.main([*conf, '--shell', 'bash', '--id', '1',
                              '--data', str(self.data)])
        self.assertEqual(code, 0)
        self.assertEqual(output.getvalue(), 'export x="1"\nexport y="2"\n')

        def write_result(command):
            Path(command[1]).touch()

        with patch('areduce.subprocess.check_call',
                   side_effect=write_result) as invoke:
            code = areduce.main([*conf, '--mode', 'text', '-t', '1',
                                 '--pattern', str(self.data),
                                 '--out', str(self.work / 'out')])
        self.assertEqual(code, 0)
        scripts = [Path(c.args[0][0]).name for c in invoke.call_args_list]
        self.assertEqual(scripts, ['empty_text', 'reduce_text'])

    def test_builtin_output_failure_keeps_previous_result_and_inputs(self):
        destination = self.work / 'result'
        destination.write_text('old result\n')
        contents = self.data.read_bytes()
        before = set(self.work.iterdir())
        args = ['--conf', str(self.config), '--mode', 'text', '-t', '1',
                '--pattern', str(self.data), '--out', str(destination),
                '--rm_orig']

        def fail_replace(staged, target):
            self.assertEqual(target, destination)
            self.assertEqual(staged.parent.parent, destination.parent)
            self.assertEqual(staged.read_bytes(), contents)
            raise OSError('cannot publish result')

        for operation, message in [
            (patch('areduce.os.access', return_value=False), 'not writable'),
            (patch.object(Path, 'replace', fail_replace), 'cannot publish'),
        ]:
            with self.subTest(message=message), operation, \
                    redirect_stderr(StringIO()) as errors:
                self.assertEqual(areduce.main(args), 1)
                self.assertIn(message, errors.getvalue())
                self.assertEqual(destination.read_text(), 'old result\n')
                self.assertEqual(self.data.read_bytes(), contents)
                self.assertEqual(set(self.work.iterdir()), before)

    def test_standalone_commands(self):
        self.config.write_text('[global]\nshell = bash\n')
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(aenv.main(['--conf', str(self.config),
                                       '--data', str(self.data), '--id', '1']),
                             0)
            self.assertEqual(arange.main(['-t', '1,4-6']), 0)
        self.assertEqual(output.getvalue(),
                         'export x="1"\nexport y="2"\n1,4-6\n')

    def test_invalid_settings_and_arguments(self):
        self.config.write_text('[global]\nbatch_system = broken\n[broken]\n')
        cases = [
            (aenv, ['--conf', str(self.config), '--data', str(self.data)],
             51, 'array_idx_var'),
            (alog, ['--state', 'end'], 2, '--exit'),
            (arange, ['--summary'], 1, 'requires log files'),
        ]
        for module, args, code, message in cases:
            with self.subTest(args=args), redirect_stderr(StringIO()) as err:
                self.assertEqual(module.main(args), code)
                self.assertIn(message, err.getvalue())


class TestTaskSelection(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        first = self.work / 'first.log'
        first.write_text(
            '1 started by node at 2025-01-01 10:00:00\n'
            '1 completed by node at 2025-01-01 10:00:01\n'
            '2 started by node at 2025-01-01 10:00:02\n'
            '2 failed by node at 2025-01-01 10:00:03: 1\n'
        )
        self.args = ['-t', '1-3', '--log', str(first)]

    def assert_output(self, args, expected):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = arange.main(args)
        self.assertEqual(code, 0, err.getvalue())
        self.assertEqual(err.getvalue(), '')
        self.assertEqual(out.getvalue(), expected)

    def test_summary_lists(self):
        summary = ('Summary:\n'
                   '  items completed: 1\n'
                   '  items failed: 1\n'
                   '  items to do: 1\n')
        for flags, listing in [
            ([], ''),
            (['--list_failed'], 'failed: 2\n'),
            (['--list_completed'], 'completed: 1\n'),
            (['--list_failed', '--list_completed'],
             'failed: 2\ncompleted: 1\n'),
        ]:
            with self.subTest(flags=flags):
                self.assert_output([*self.args, '--summary', *flags],
                                   summary + listing)

    def test_resume_before_retry(self):
        self.assert_output(self.args, '3\n')
        self.assert_output([*self.args, '--redo'], '2-3\n')
        self.assert_output([*self.args, '--list_completed'], '1\n')
        self.assert_output(
            [*self.args, '--redo', '--summary', '--list_failed',
             '--list_completed'],
            'Summary:\n  items completed: 1\n  items failed: 1\n'
            '  items to do: 2\nfailed: 2\ncompleted: 1\n',
        )

    def test_successful_retry_excludes_task_even_with_redo(self):
        retry = self.work / 'retry.log'
        retry.write_text(
            '2 started by node at 2025-01-01 11:00:00\n'
            '2 completed by node at 2025-01-01 11:00:01\n'
        )
        # --redo retains the historical failure in the report only.
        for flags, count, failed in [([], 0, ''), (['--redo'], 1, '2')]:
            with self.subTest(flags=flags):
                args = [*self.args, str(retry), *flags]
                self.assert_output(args, '3\n')
                self.assert_output([*args, '--list_completed'], '1-2\n')
                self.assert_output(
                    [*args, '--summary', '--list_failed', '--list_completed'],
                    'Summary:\n  items completed: 2\n'
                    f'  items failed: {count}\n  items to do: 1\n'
                    f'failed: {failed}\ncompleted: 1-2\n',
                )

    def test_range_intersects_shortest_csv_in_either_order(self):
        short = self.work / 'short.csv'
        short.write_text('x,y\n1,2\n3,4\n5,6\n7,8\n')
        long = 'data/data.csv'
        for files in [(long, str(short)), (str(short), long)]:
            with self.subTest(files=files):
                args = ['--data', *files, '-t']
                self.assert_output([*args, '2,4-7'], '2,4\n')
                self.assert_output([*args, '5-7'], '\n')


class TestCsvInput(unittest.TestCase):
    def test_selection_stops_at_requested_record(self):
        class GuardedInput(StringIO):
            def __next__(self):
                line = super().__next__()
                if line.startswith('unrequested'):
                    raise AssertionError('read past the requested record')
                return line

        source = GuardedInput('x,y\n1,2\nunrequested,3\n')
        with patch.object(Path, 'open', return_value=source):
            self.assertEqual(read_row('input.csv', 1, sniff=4),
                             {'x': '1', 'y': '2'})
        self.assertTrue(source.closed)

    def test_no_sniffer_bypasses_detection_for_both_operations(self):
        with patch('csv.Sniffer.sniff', side_effect=AssertionError):
            count = count_rows('data/data.csv', no_sniffer=True)
            row = read_row('data/data.csv', count, no_sniffer=True)
        self.assertEqual(count, 10)
        self.assertEqual(row['alpha'], '10.0')
