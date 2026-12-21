"""Exercise the atools command interfaces without a scheduler or configure."""

import csv
import errno
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CommandTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Optionally exercise a real installation configured for Slurm.
        if os.environ.get('ATOOLS_TEST_PREFIX'):
            prefix = Path(os.environ['ATOOLS_TEST_PREFIX']).resolve()
            cls.bin_dir = prefix / 'bin'
            return

        # Give the wrappers their own configuration, independent of any
        # local installation. Use the same interpreter as the test runner.
        install = tempfile.TemporaryDirectory()
        cls.addClassCleanup(install.cleanup)
        prefix = Path(install.name)
        for directory in ('bin', 'lib', 'reduce', 'tmpls'):
            shutil.copytree(ROOT / directory, prefix / directory,
                            ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copyfile(ROOT / 'configure.ac', prefix / 'configure.ac')
        cls.bin_dir = prefix / 'bin'
        conf = prefix / 'conf'
        conf.mkdir()
        (conf / 'atools_python.sh').write_text(
            'export PYTHON=${ATOOLS_COVERAGE_PYTHON:-'
            + shlex.quote(sys.executable) + '}\n'
        )
        template = (ROOT / 'conf/atools.conf.m4').read_text()
        (conf / 'atools.conf').write_text(
            template.replace('BATCH_SYSTEM', 'slurm')
            .replace('MODE', 'text').replace('SHELL', 'bash')
        )

    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        # Do not inherit a real job's scheduler variables or PYTHONPATH.
        self.env = {
            'PATH': os.defpath,
            'PYTHONWARNINGS': 'error::DeprecationWarning',
            'SLURM_ARRAY_JOB_ID': '100',
            'SLURM_JOB_NAME': 'sample',
            'SLURM_SUBMIT_DIR': str(self.work),
        }
        if 'ATOOLS_COVERAGE_PYTHON' in os.environ:
            self.env['ATOOLS_COVERAGE_PYTHON'] = os.environ[
                'ATOOLS_COVERAGE_PYTHON'
            ]

    def invoke(self, command, *args):
        return subprocess.run(
            [self.bin_dir / command, *args], cwd=self.work, env=self.env,
            text=True, capture_output=True, timeout=15,
        )

    def output(self, command, *args):
        result = self.invoke(command, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        return result.stdout


class TestWrappers(CommandTestCase):
    def setUp(self):
        super().setUp()
        # Never change configuration in an installation under test.
        self.prefix = self.work / 'installed tools'
        for directory in ('bin', 'conf', 'lib', 'reduce', 'tmpls'):
            shutil.copytree(self.bin_dir.parent / directory,
                            self.prefix / directory,
                            ignore=shutil.ignore_patterns('__pycache__'))
        if (self.bin_dir.parent / 'configure.ac').exists():
            shutil.copyfile(self.bin_dir.parent / 'configure.ac',
                            self.prefix / 'configure.ac')
        self.bin_dir = self.prefix / 'bin'
        self.config = self.prefix / 'conf/atools_python.sh'
        self.python = self.work / 'my python'
        self.python.symlink_to(sys.executable)
        self.config.write_text(f'export PYTHON={shlex.quote(str(self.python))}\n')

    def test_commands_in_installation_with_spaces(self):
        for name in ('acreate', 'aenv', 'aload', 'alog', 'arange', 'areduce'):
            with self.subTest(command=name):
                self.assertIn('usage:', self.output(name, '--help'))
        self.env['VSC_MODULE_DEPENDENCIES_DIR'] = str(self.prefix)
        self.assertEqual(self.output('arange', '-t', '3,1-2'), '1-3\n')
        result = self.invoke('arange', '-t', '5-1')
        self.assertEqual(result.returncode, 41)
        self.assertEqual(result.stdout, '')
        self.assertIn('5-1', result.stderr)

    def test_literal_names_in_all_reduction_modes(self):
        pattern = """-part '$HOME' "x" *?[ab] {t}"""
        source = self.work / pattern.format(t=1)
        source.write_text('header\none\nend\n')
        output = self.work / """-out '$HOME' "x" *?[ab]"""
        for mode, extra, expected in [
            ('text', [], source.read_text()),
            ('csv', [], source.read_text()),
            ('body', ['--reduce_args', '--h 1 --f 1'], 'one\n'),
        ]:
            with self.subTest(mode=mode):
                stdout = self.output('areduce', '-t', '1', '--mode', mode,
                                     f'--pattern={pattern}',
                                     f'--out={output.name}', *extra)
                self.assertEqual(stdout, '')
                self.assertEqual(output.read_text(), expected)

    def test_invalid_python_configuration(self):
        self.env['PYTHON'] = sys.executable
        (self.work / 'input').write_text('one\n')
        helper = self.prefix / 'reduce/reduce_body'
        for config, diagnostic in [
            (None, 'atools_python.sh'),
            ('return 1\n', 'atools_python.sh'),
            ('# no interpreter\n', 'PYTHON'),
            ('PYTHON=/missing/python\n', '/missing/python'),
        ]:
            if config is None:
                self.config.unlink()
            else:
                self.config.write_text(config)
            for command in [('arange', '-t', '1'), (helper, 'out', 'input')]:
                with self.subTest(config=config, command=command):
                    result = self.invoke(*command)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(result.stdout, '')
                    self.assertIn(diagnostic, result.stderr)
                    self.assertFalse((self.work / 'out').exists())


class TestCommands(CommandTestCase):
    def test_version_without_arguments_or_scheduler(self):
        version = subprocess.check_output(
            [ROOT / 'configure', '--version'], text=True,
        ).splitlines()[0].split()[-1]
        for key in list(self.env):
            if key.startswith('SLURM_'):
                del self.env[key]
        commands = ('acreate', 'aenv', 'aload', 'alog', 'arange', 'areduce')
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(self.output(command, '--version'),
                                 f'{command} (atools) {version}\n')

    def test_job_and_retry(self):
        """Task 1 stops early, task 2 fails once and task 3 succeeds."""
        (self.work / 'params.csv').write_text(
            'name,x\none,1\ntwo,2\nthree,3\n'
        )
        (self.work / 'job.sh').write_text(
            '#!/bin/bash\n'
            'echo "$name $x"\n'
            'if [ "$x" = 1 ]; then exit 9; fi\n'
            'test "$x:$SLURM_ARRAY_JOB_ID" != "2:100"\n'
        )
        script = self.output('acreate', 'job.sh', '--data', 'params.csv')
        self.assertTrue(script.startswith('#!/bin/bash\n'))
        (self.work / 'array.sh').write_text(script)

        def run_task(task_id, expected_output, status=0):
            self.env['SLURM_ARRAY_TASK_ID'] = str(task_id)
            result = subprocess.run(
                ['bash', 'array.sh'], cwd=self.work, env=self.env,
                text=True, capture_output=True, timeout=15,
            )
            self.assertEqual(result.returncode, status, result.stderr)
            self.assertEqual(result.stderr, '')
            self.assertEqual(result.stdout, expected_output)

        run_task(1, 'one 1\n', status=9)
        run_task(2, 'two 2\n', status=1)
        run_task(3, 'three 3\n')
        entries = (self.work / 'sample.log100').read_text().splitlines()
        self.assertEqual([line.split(' by ')[0] for line in entries], [
            '1 started', '2 started', '2 failed', '3 started', '3 completed',
        ])
        self.assertTrue(entries[2].endswith(': 1'))

        args = ['-t', '1-3', '--log', 'sample.log100']
        self.assertEqual(self.output('arange', *args), '1\n')
        self.assertEqual(self.output('arange', *args, '--redo'), '1-2\n')

        self.env['SLURM_ARRAY_JOB_ID'] = '101'
        run_task(2, 'two 2\n')
        args.append('sample.log101')
        self.assertEqual(self.output('arange', *args), '1\n')
        self.assertEqual(self.output('arange', *args, '--redo'), '1\n')

    def run_generated_job(self, payload, *args, task='1', job='100'):
        (self.work / 'job.sh').write_text('#!/bin/bash\n' + payload + '\n')
        script = self.output('acreate', 'job.sh', *args)
        env = dict(self.env, SLURM_ARRAY_TASK_ID=task, SLURM_ARRAY_JOB_ID=job)
        return subprocess.run(
            ['bash'], input=script, cwd=self.work, env=env,
            text=True, capture_output=True, timeout=15,
        )

    def test_job_stops_before_payload_on_invalid_parameters(self):
        (self.work / 'valid.csv').write_text('x,y\n1,2\n')
        (self.work / 'bad.csv').write_text('x,y\n1\n')
        # UID is readonly in Bash. A later successful export must not
        # hide its assignment error.
        (self.work / 'readonly.csv').write_text('UID,y\n0,2\n')
        for filename, task in [('missing.csv', '1'), ('bad.csv', '1'),
                               ('valid.csv', '0'), ('readonly.csv', '1')]:
            with self.subTest(filename=filename, task=task):
                marker = f'ran-{filename}'
                result = self.run_generated_job(
                    f'touch {marker}', '--data', filename, task=task,
                )
                self.assertFalse((self.work / marker).exists())
                self.assertFalse((self.work / 'sample.log100').exists())
                self.assertNotEqual(result.returncode, 0)
                self.assertTrue(result.stderr)
                self.assertEqual(result.stdout, '')

    def test_job_loads_literal_values_with_errexit(self):
        value = '$(touch unexpected) `false` $HOME'
        with (self.work / 'params.csv').open('w', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(['_atools_exports', 'y'])
            writer.writerow([value, '2'])
        self.env['SHELLOPTS'] = 'errexit'
        result = self.run_generated_job(
            'echo "$_atools_exports"\nfalse\ntouch unreachable',
            '--data', 'params.csv',
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, value + '\n')
        self.assertEqual(result.stderr, '')
        self.assertFalse((self.work / 'unexpected').exists())
        self.assertFalse((self.work / 'unreachable').exists())

    def test_job_stops_if_start_logging_fails(self):
        del self.env['SLURM_SUBMIT_DIR']
        result = self.run_generated_job('touch ran')
        self.assertFalse((self.work / 'ran').exists())
        self.assertFalse((self.work / 'sample.log100').exists())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('SLURM_SUBMIT_DIR', result.stderr)

    def test_job_status_when_end_logging_fails(self):
        for job, status in [('100', 0), ('101', 7)]:
            with self.subTest(status=status):
                result = self.run_generated_job(
                    f'touch ran-{job}\nunset SLURM_SUBMIT_DIR\n'
                    f'bash -c "exit {status}"', job=job,
                )
                self.assertTrue((self.work / f'ran-{job}').exists())
                self.assertIn('SLURM_SUBMIT_DIR', result.stderr)
                self.assertEqual(result.stdout, '')
                if status:
                    self.assertEqual(result.returncode, status)
                else:
                    self.assertNotEqual(result.returncode, 0)
                path = self.work / f'sample.log{job}'
                log = path.read_text().splitlines()
                self.assertEqual(len(log), 1)
                self.assertTrue(log[0].startswith('1 started by '))

    def test_job_preserves_payload_control_flow(self):
        (self.work / 'params.csv').write_text('x,y\n1,2\n')
        for job, commands, status in [
            ('100', 'false\ntrue', 0),
            ('101', 'true\nbash -c "exit 7"', 7),
            ('102', 'set -e\nbash -c "exit 7"\ntouch unreachable', 7),
            ('103', 'set -e\nfalse || true', 0),
            ('104', 'set -e\nwork() { bash -c "exit 7"; }\nwork\n'
             'touch unreachable', 7),
            ('105', 'set -e\n(bash -c "exit 7")\ntouch unreachable', 7),
        ]:
            with self.subTest(commands=commands):
                result = self.run_generated_job(
                    f'touch ran-{job}\n{commands}', '--data', 'params.csv',
                    job=job,
                )
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertEqual(result.stderr, '')
                self.assertTrue((self.work / f'ran-{job}').exists())
                self.assertFalse((self.work / 'unreachable').exists())
                path = self.work / f'sample.log{job}'
                log = path.read_text().splitlines()
                self.assertEqual(len(log), 2)
                self.assertTrue(log[0].startswith('1 started by '))
                if status:
                    self.assertTrue(log[1].startswith('1 failed by '))
                    self.assertTrue(log[1].endswith(': 7'))
                else:
                    self.assertTrue(log[1].startswith('1 completed by '))

    def test_log_task_without_csv(self):
        self.env['SLURM_ARRAY_TASK_ID'] = '7'
        self.assertEqual(self.output('alog', '--state', 'start'), '')
        self.assertEqual(self.output('alog', '--state', 'end', '--exit', '4'),
                         '')
        entries = (self.work / 'sample.log100').read_text().splitlines()
        self.assertEqual(len(entries), 2)
        self.assertTrue(entries[0].startswith('7 started by '))
        self.assertTrue(entries[1].startswith('7 failed by '))
        self.assertTrue(entries[1].endswith(': 4'))

    def test_explicit_ranges_without_csv(self):
        self.assertEqual(self.output('arange', '-t', '7,2-4,3,6'), '2-4,6-7\n')
        result = self.invoke('arange', '-t', '5-1')
        self.assertEqual(result.returncode, 41)
        self.assertEqual(result.stdout, '')
        self.assertIn('5-1', result.stderr)

    def test_arange_does_not_import_sqlite(self):
        # coverage.py imports sqlite3 before arange gets a chance to run.
        self.env.pop('ATOOLS_COVERAGE_PYTHON', None)
        # A fresh process prevents imports from earlier tests hiding a
        # dependency. The wrappers add the library ahead of PYTHONPATH.
        self.env['PYTHONPATH'] = str(self.work)
        (self.work / 'sqlite3.py').write_text(
            'raise ImportError("SQLite unavailable")\n'
        )
        log = ROOT / 'test/data/test.log'
        self.assertEqual(self.output('arange', '-t', '1-10', '--log', log),
                         '4,9\n')

    def test_log_errors_reach_command_boundary(self):
        for line, code in [
            ('1 unknown by node at 2025-01-01 10:00:00', 31),
            ('1 started by node at invalid-time', 32),
            ('1 failed by node at 2025-01-01 10:00:00', 32),
        ]:
            (self.work / 'bad.log').write_text(line + '\n')
            for args in [('aload',), ('arange', '-t', '1-2')]:
                with self.subTest(line=line, command=args[0]):
                    result = self.invoke(*args, '--log', 'bad.log')
                    self.assertEqual(result.returncode, code, result.stderr)
                    self.assertEqual(result.stdout, '')
                    self.assertIn('### error:', result.stderr)
                    self.assertNotIn('Traceback', result.stderr)

    def test_missing_files_and_reducer_executables(self):
        source = self.work / 'part-1'
        source.write_text('keep me\n')
        reduce_args = ('-t', '1', '--pattern', 'part-{t}', '--out', 'out',
                       '--rm_orig')
        cases = [
            ('aenv', ('--id', '1', '--data', 'missing.csv'), 'missing.csv'),
            ('arange', ('--data', 'missing.csv'), 'missing.csv'),
            ('arange', ('-t', '1', '--log', 'missing.log'), 'missing.log'),
            ('aload', ('--log', 'missing.log'), 'missing.log'),
            ('areduce', (*reduce_args, '--empty', './missing-init',
                         '--reduce', '/bin/true'), './missing-init'),
            ('areduce', (*reduce_args, '--empty', '/bin/true',
                         '--reduce', './missing-reduce'), './missing-reduce'),
        ]
        for command, args, missing in cases:
            with self.subTest(command=command, missing=missing):
                result = self.invoke(command, *args)
                self.assertEqual(result.returncode, errno.ENOENT)
                self.assertEqual(result.stdout, '')
                self.assertIn('### IOError:', result.stderr)
                self.assertIn(missing, result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertEqual(source.read_text(), 'keep me\n')

    def test_acreate_invalid_templates(self):
        (self.work / 'job.sh').write_text('echo hello\n')
        template = self.work / 'job.tmpl'
        for field in ('{unknown}', '{payload', '{payload:d}', '{0}'):
            with self.subTest(field=field):
                template.write_text(field + '\n')
                result = self.invoke('acreate', 'job.sh', '--tmpl', template)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, '')
                self.assertIn('invalid job template:', result.stderr)
                self.assertNotIn('Traceback', result.stderr)

    def test_application_exit_codes(self):
        (self.work / 'params.csv').write_text('x,y\n1,2\n')
        (self.work / 'empty.csv').touch()
        cases = [
            (21, 'aenv', '--data', 'params.csv', '--id', '2'),
            (22, 'aenv', '--data', 'params.csv'),
            (22, 'alog', '--state', 'start'),
            (23, 'aenv', '--data', 'empty.csv', '--id', '1'),
            (23, 'arange', '--data', 'empty.csv'),
            (61, 'arange'),
        ]
        for code, *args in cases:
            with self.subTest(args=args):
                result = self.invoke(*args)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(result.stdout, '')
                self.assertIn('### error:', result.stderr)
                self.assertNotIn('Traceback', result.stderr)

    def test_single_column(self):
        (self.work / 'files.csv').write_text('file\na.txt\nb.txt\n')
        args = ['--no_sniffer', '--data', 'files.csv']
        self.assertEqual(self.output('arange', *args), '1-2\n')
        self.assertEqual(self.output('aenv', *args, '--id', '2'),
                         'export file="b.txt"\n')

    def test_multiple_inputs_use_shortest_file(self):
        (self.work / 'a.csv').write_text('a,b\n1,2\n3,4\n5,6\n')
        (self.work / 'b.csv').write_text('c,d\n7,8\n9,0\n')
        args = ['--data', 'a.csv', 'b.csv']
        self.assertEqual(self.output('arange', *args), '1-2\n')
        self.assertEqual(self.output('arange', '--data', 'b.csv', 'a.csv'),
                         '1-2\n')
        self.assertEqual(self.output('aenv', *args, '--id', '2'),
                         'export a="3"\nexport b="4"\n'
                         'export c="9"\nexport d="0"\n')

    def test_scheduler_override(self):
        self.env.update(SLURM_ARRAY_TASK_ID='1', PBS_ARRAYID='2')
        (self.work / 'params.csv').write_text('x,y\n1,2\n3,4\n')
        config = ROOT / 'test/data/atools_torque.conf'
        stdout = self.output('aenv', '--conf', config, '--shell', 'bash',
                             '--data', 'params.csv')
        self.assertEqual(stdout, 'export x="3"\nexport y="4"\n')

    def test_acreate_propagates_scheduler_override(self):
        self.env.update(PBS_ARRAYID='2', PBS_JOBID='123', PBS_JOBNAME='pbs',
                        PBS_O_WORKDIR=str(self.work), SLURM_ARRAY_TASK_ID='1')
        (self.work / 'params file.csv').write_text('x,y\n1,2\n3,4\n')
        (self.work / 'job.sh').write_text('#!/bin/bash\necho "$x $y"\n')
        config = (ROOT / 'test/data/atools_torque.conf').read_text()
        config = config.replace('[torque]', '[torque]\n'
                                'submission_dir = PBS_O_WORKDIR')
        (self.work / 'pbs site.conf').write_text(config)
        script = self.output('acreate', 'job.sh', '--conf', 'pbs site.conf',
                             '--data', 'params file.csv')
        result = subprocess.run(
            ['bash'], input=script, cwd=self.work, env=self.env,
            text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(result.stdout, '3 4\n')
        log = (self.work / 'pbs.log123').read_text()
        self.assertIn('2 started by ', log)
        self.assertIn('2 completed by ', log)

    def test_csv_record_boundaries_and_sniff_limit(self):
        (self.work / 'input.csv').write_text(
            'x;y\n1;"two\nlines"\n\n3;four\n'
        )
        args = ['--data', 'input.csv', '--sniff', '4']
        self.assertEqual(self.output('arange', *args), '1-2\n')
        self.assertEqual(self.output('aenv', *args, '--id', '2'),
                         'export x="3"\nexport y="four"\n')

    def test_missing_explicit_configuration_for_all_commands(self):
        for args in [('acreate', 'job.sh'), ('aenv', '--data', 'data.csv'),
                     ('alog', '--state', 'start'), ('aload',),
                     ('arange', '-t', '1'),
                     ('areduce', '-t', '1', '--pattern', '{t}', '--out', 'o')]:
            with self.subTest(command=args[0]):
                result = self.invoke(*args, '--conf', 'missing.conf')
                self.assertEqual(result.returncode, 51, result.stderr)
                self.assertEqual(result.stdout, '')
                self.assertIn('missing.conf', result.stderr)

    def test_missing_configuration(self):
        (self.work / 'params.csv').write_text('x,y\n1,2\n')
        result = self.invoke('aenv', '--conf', 'missing.conf', '--id', '1',
                             '--data', 'params.csv')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '')
        self.assertTrue(result.stderr)

    def test_malformed_configuration(self):
        (self.work / 'bad.conf').write_text('no section header\n')
        result = self.invoke('alog', '--state', 'start', '--conf', 'bad.conf')
        self.assertEqual(result.returncode, 51)
        self.assertEqual(result.stdout, '')
        self.assertIn('config file error', result.stderr)
        self.assertFalse((self.work / 'sample.log100').exists())

    def test_node_timings(self):
        log = ROOT / 'test/data/test_multinode.log'
        args = ['--log', log, '--list_slaves']
        # Tasks 4 and 9 never finished. Task IDs sort numerically per node.
        rows = [
            ('r1i1n3', 1, 1),
            ('r1i1n3', 3, 1),
            ('r1i1n3', 5, 1),
            ('r1i1n3', 7, 0),
            ('r1i1n3', 8, 1),
            ('r1i1n3', 10, 0),
            ('r1i1n4', 2, 1),
            ('r1i1n4', 6, 1),
        ]
        successful = [('r1i1n3', 7, 0), ('r1i1n3', 10, 0), ('r1i1n4', 6, 1)]
        for flags, expected in [([], rows), (['--no_failed'], successful)]:
            with self.subTest(flags=flags, report='text'):
                report = self.output('aload', *args, *flags)
                self.assertEqual(
                    report, '            slave ID  task ID time (s)\n'
                    + ''.join(f'{node:>20}{task:10d}{seconds:8d}\n'
                              for node, task, seconds in expected)
                )
            with self.subTest(flags=flags, report='csv'):
                report = self.output('aload', *args, *flags, '--csv')
                self.assertEqual(
                    report, 'slave ID,task ID,time (s)\n'
                    + ''.join(f'{node},{task},{seconds}\n'
                              for node, task, seconds in expected)
                )

    def test_node_timings_empty_selection(self):
        (self.work / 'failed.log').write_text(
            '1 started by node at 2025-01-01 10:00:00\n'
            '1 failed by node at 2025-01-01 10:00:05: 1\n'
        )
        args = ['--log', 'failed.log', '--list_slaves', '--no_failed']
        self.assertEqual(self.output('aload', *args),
                         '            slave ID  task ID time (s)\n')
        self.assertEqual(self.output('aload', *args, '--csv'),
                         'slave ID,task ID,time (s)\n')

    def test_task_times(self):
        (self.work / 'tasks.log').write_text(
            '1 started by node1 at 2025-01-01 23:59:59\n'
            '2 started by node2 at 2025-01-02 00:00:00\n'
            '1 completed by node1 at 2025-01-02 00:00:02\n'
            '2 failed by node2 at 2025-01-02 00:00:05: 1\n'
        )
        args = ['--log', 'tasks.log', '--list_tasks', '--csv']
        header = 'task ID,slave ID,time (s)\n'
        self.assertEqual(self.output('aload', *args),
                         header + '1,node1,3\n2,node2,5\n')
        self.assertEqual(self.output('aload', *args, '--no_failed'),
                         header + '1,node1,3\n')

    def test_reduce_in_task_order(self):
        (self.work / 'out-1').write_text('first\n')
        (self.work / 'out-3').write_text('third\n')
        stdout = self.output('areduce', '-t', '3,1', '--pattern', 'out-{t}',
                             '--out', 'combined')
        self.assertEqual(stdout, '')
        combined = (self.work / 'combined').read_text()
        self.assertEqual(combined, 'first\nthird\n')
        self.assertEqual((self.work / 'out-1').read_text(), 'first\n')
        self.assertEqual((self.work / 'out-3').read_text(), 'third\n')

    def test_builtin_reductions_replace_previous_results(self):
        output = self.work / 'combined'
        for task in (1, 2):
            (self.work / f'part {task}').write_text(f'header\n{task}\nend\n')
        for mode, extra, expected in [
            ('text', [], b'header\n1\nend\nheader\n2\nend\n'),
            ('csv', [], b'header\n1\nend\n2\nend\n'),
            ('body', ['--reduce_args', '--h 1 --f 1'], b'1\n2\n'),
        ]:
            with self.subTest(mode=mode):
                output.write_text('old result\n')
                output.chmod(0o640)
                for _ in range(2):
                    self.output('areduce', '-t', '1-2', '--pattern', 'part {t}',
                                '--mode', mode, '--out', 'combined', *extra)
                    self.assertEqual(output.read_bytes(), expected)
                    self.assertEqual(output.stat().st_mode & 0o777, 0o640)

    def test_reject_output_alias_before_any_script_runs(self):
        first = self.work / 'part-1'
        last = self.work / 'part-2'
        first.write_text('first\n')
        last.write_text('last\n')
        (self.work / 'link').symlink_to(last)
        os.link(last, self.work / 'hardlink')
        init = self.work / 'init'
        init.write_text('#!/bin/sh\ntouch invoked\nexit 17\n')
        init.chmod(0o700)
        for output in ('part-1', './part-2', 'link', 'hardlink', 'part-3'):
            with self.subTest(output=output):
                result = self.invoke('areduce', '-t', '1-3', '--rm_orig',
                                     '--pattern', 'part-{t}', '--out', output,
                                     '--empty', './init', '--reduce', 'true')
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn('overlaps input', result.stderr)
                self.assertEqual(result.stdout, '')
                self.assertFalse((self.work / 'invoked').exists())
                self.assertEqual(first.read_text(), 'first\n')
                self.assertEqual(last.read_text(), 'last\n')

    def test_builtin_failure_preserves_inputs_and_output_for_retry(self):
        # Fail the text reducer on the second file after a partial write.
        cat = self.work / 'cat'
        cat.write_text('#!/bin/sh\ncase "$*" in *part-2) echo partial; '
                       'exit 19;; esac\nexec /bin/cat "$@"\n')
        cat.chmod(0o700)
        output = self.work / 'combined'
        first = self.work / 'part-1'
        second = self.work / 'part-2'
        for flags in ([], ['--rm_orig']):
            with self.subTest(flags=flags):
                output.write_text('previous\n')
                first.write_text('first\n')
                second.write_text('second\n')
                before = set(self.work.iterdir())
                args = ('-t', '1-2', '--pattern', 'part-{t}', '--out',
                        'combined', *flags)
                self.env['PATH'] = f'{self.work}:{os.defpath}'
                result = self.invoke('areduce', *args)
                self.assertEqual(result.returncode, 19, result.stderr)
                self.assertEqual(output.read_text(), 'previous\n')
                self.assertEqual(set(self.work.iterdir()), before)
                self.assertEqual(first.read_text(), 'first\n')
                self.assertEqual(second.read_text(), 'second\n')
                self.env['PATH'] = os.defpath
                self.output('areduce', *args)
                self.assertEqual(output.read_text(), 'first\nsecond\n')
                for path in (first, second):
                    self.assertEqual(path.exists(), not flags)

    def test_custom_failure_preserves_paths_and_inputs(self):
        output = self.work / 'combined'
        output.write_text('previous\n')
        for task in (1, 2):
            (self.work / f'part-{task}').write_text(f'{task}\n')
        script = self.work / 'collect'
        script.write_text(
            '#!/bin/sh\n[ "$1" = ./combined ] || exit 23\n'
            '[ "$2" != part-2 ] || exit 19\ncat "$2" >> "$1"\n'
        )
        script.chmod(0o700)
        result = self.invoke('areduce', '-t', '1-2', '--pattern', 'part-{t}',
                             '--out', './combined', '--rm_orig',
                             '--empty', 'true', '--reduce', './collect')
        self.assertEqual(result.returncode, 19, result.stderr)
        self.assertEqual(output.read_text(), 'previous\n1\n')
        for task in (1, 2):
            self.assertEqual((self.work / f'part-{task}').read_text(),
                             f'{task}\n')

    def test_builtin_rejects_directory_output(self):
        source = self.work / 'part-1'
        source.write_text('keep\n')
        result = self.invoke('areduce', '-t', '1', '--pattern', 'part-{t}',
                             '--out', '.', '--rm_orig')
        self.assertEqual(result.returncode, 1)
        self.assertIn('not a regular output file', result.stderr)
        self.assertEqual(source.read_text(), 'keep\n')

    def test_invalid_reduction_options_preserve_files(self):
        source = self.work / 'out-1'
        output = self.work / 'combined'
        cases = [
            ('out-{t}', ['--empty', 'true'], 'both --empty and --reduce'),
            ('out-{t}', ['--reduce', 'true'], 'both --empty and --reduce'),
            ('out-{t}', ['--empty_args', "'"], 'invalid reducer arguments'),
            ('out-{t}', ['--reduce_args', '"'], 'invalid reducer arguments'),
            ('out-{unknown}', [], 'invalid file pattern'),
            ('out-{t', [], 'invalid file pattern'),
            ('out-{t:bad}', [], 'invalid file pattern'),
        ]
        for pattern, options, diagnostic in cases:
            with self.subTest(pattern=pattern, options=options):
                source.write_text('keep me\n')
                output.write_text('prior result\n')
                result = self.invoke('areduce', '-t', '1', '--pattern',
                                     pattern, '--out', 'combined',
                                     '--rm_orig', *options)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertEqual(result.stdout, '')
                self.assertIn(diagnostic, result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertEqual(source.read_text(), 'keep me\n')
                self.assertEqual(output.read_text(), 'prior result\n')

    def test_quiet_reduction_skips_missing_input(self):
        (self.work / 'out-1').write_text('first\n')
        (self.work / 'out-3').write_text('third\n')
        stdout = self.output('areduce', '-t', '1-3', '--pattern', 'out-{t}',
                             '--out', 'combined', '--quiet')
        self.assertEqual(stdout, '')
        combined = (self.work / 'combined').read_text()
        self.assertEqual(combined, 'first\nthird\n')

    def test_quiet_reduction_still_reports_no_inputs(self):
        result = self.invoke('areduce', '-t', '1-2', '--pattern', 'out-{t}',
                             '--out', 'combined', '--quiet')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, '')
        self.assertIn('no input files found', result.stderr)
        self.assertNotIn('warning', result.stderr)
        self.assertFalse((self.work / 'combined').exists())

    def test_failed_initializer_keeps_all_inputs(self):
        first = self.work / 'out-1'
        second = self.work / 'out-2'
        first.write_text('first\n')
        second.write_text('second\n')
        initializer = self.work / 'init'
        initializer.write_text('#!/bin/sh\nexit 17\n')
        initializer.chmod(0o700)
        output = self.work / 'combined'
        output.write_text('previous\n')
        # An erroneous cp invocation would overwrite the first input.
        result = self.invoke('areduce', '-t', '1-2', '--pattern', 'out-{t}',
                             '--out', 'combined', '--rm_orig',
                             '--empty', './init', '--reduce', 'cp')
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertIn('Subprocess error', result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(output.read_text(), 'previous\n')
        self.assertEqual(first.read_text(), 'first\n')
        self.assertEqual(second.read_text(), 'second\n')

    def test_failed_reducer_keeps_input(self):
        source = self.work / 'out-1'
        source.write_text('keep me\n')
        result = self.invoke('areduce', '-t', '1', '--pattern', 'out-{t}',
                             '--out', 'combined', '--rm_orig',
                             '--empty', 'true', '--reduce', 'false')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Subprocess error', result.stderr)
        self.assertEqual(source.read_text(), 'keep me\n')


class TestCommandRegressions(CommandTestCase):
    def test_areduce_all_inputs_missing_reports_without_traceback(self):
        output = self.work / 'combined'
        output.write_text('prior result\n')
        result = self.invoke('areduce', '-t', '1-2', '--pattern', 'out-{t}',
                             '--out', 'combined')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, '')
        self.assertEqual(output.read_text(), 'prior result\n')
        self.assertIn('out-1', result.stderr)
        self.assertIn('out-2', result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_areduce_rm_orig_skips_missing_input_and_continues(self):
        first = self.work / 'out-1'
        third = self.work / 'out-3'
        first.write_text('first\n')
        third.write_text('third\n')
        result = self.invoke('areduce', '-t', '1-3', '--pattern', 'out-{t}',
                             '--out', 'combined', '--rm_orig')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('out-2', result.stderr)
        combined = (self.work / 'combined').read_text()
        self.assertEqual(combined, 'first\nthird\n')
        self.assertFalse(first.exists())
        self.assertFalse(third.exists())

    def test_aenv_rejects_zero_even_with_scheduler_id(self):
        self.env['SLURM_ARRAY_TASK_ID'] = '1'
        (self.work / 'params.csv').write_text('x,y\n1,2\n')
        result = self.invoke('aenv', '--id', '0', '--data', 'params.csv')
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertEqual(result.stdout, '')
        self.assertTrue(result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_aenv_rejects_invalid_scheduler_row(self):
        (self.work / 'params.csv').write_text('x,y\n1,2\n')
        for value in ('0', '-1', 'invalid'):
            with self.subTest(value=value):
                self.env['SLURM_ARRAY_TASK_ID'] = value
                result = self.invoke('aenv', '--data', 'params.csv')
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, '')
                self.assertIn('task ID', result.stderr)

    def test_aenv_malformed_rows_emit_no_partial_assignments(self):
        (self.work / 'valid.csv').write_text('first\nok\n')
        for row in ('one', 'one,two,three'):
            with self.subTest(row=row):
                (self.work / 'bad.csv').write_text(f'x,y\n{row}\n')
                result = self.invoke('aenv', '--id', '1', '--no_sniffer',
                                     '--data', 'valid.csv', 'bad.csv')
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, '')
                self.assertIn('invalid value for', result.stderr)
                self.assertNotIn('Traceback', result.stderr)

    def test_aenv_invalid_header_emits_no_partial_assignments(self):
        (self.work / 'good.csv').write_text('x,y\n1,2\n')
        (self.work / 'bad.csv').write_text('bad name,z\n3,4\n')
        result = self.invoke('aenv', '--id', '1', '--data',
                             'good.csv', 'bad.csv')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, '')
        self.assertIn('bad name', result.stderr)

    def test_aenv_missing_config_names_file_without_traceback(self):
        (self.work / 'params.csv').write_text('x,y\n1,2\n')
        result = self.invoke('aenv', '--conf', 'missing.conf', '--id', '1',
                             '--data', 'params.csv')
        self.assertEqual(result.returncode, 51)
        self.assertNotIn('Traceback', result.stderr)
        self.assertIn('missing.conf', result.stderr)

    def check_literal_value(self, shell):
        value = """job $SLURM_JOB_NAME "two" 'three' \\path !yes `pwd`"""
        with (self.work / 'params.csv').open('w', newline='') as stream:
            csv.writer(stream).writerows([['label'], [value]])
        script = self.output('aenv', '--shell', shell, '--no_sniffer',
                             '--id', '1', '--data', 'params.csv')
        command = [shutil.which(shell)]
        if shell in ('csh', 'tcsh'):
            command.append('-f')
        result = subprocess.run(
            command, input=script + 'printenv label\n',
            cwd=self.work, env=self.env, capture_output=True, text=True,
            check=True, timeout=15,
        )
        self.assertEqual(result.stderr, '')
        self.assertEqual(result.stdout, value + '\n')

    def test_aenv_preserves_literal_dollar_in_bash(self):
        self.check_literal_value('bash')

    def test_aenv_preserves_literal_dollar_in_sh(self):
        self.check_literal_value('sh')

    @unittest.skipUnless(shutil.which('csh'), 'csh unavailable')
    def test_aenv_literal_csh(self):
        self.check_literal_value('csh')

    @unittest.skipUnless(shutil.which('tcsh'), 'tcsh unavailable')
    def test_aenv_literal_tcsh(self):
        self.check_literal_value('tcsh')

    def check_empty_statistics(self, log, *options):
        (self.work / 'tasks.log').write_text(log)
        output = self.output('aload', '--log', 'tasks.log', *options)
        self.assertIn('No finished tasks', output)

    def test_aload_empty_log(self):
        self.check_empty_statistics('')

    def test_aload_only_unfinished_tasks(self):
        self.check_empty_statistics(
            '1 started by node at 2025-01-01 10:00:00\n'
        )

    def test_aload_all_tasks_excluded_by_no_failed(self):
        self.check_empty_statistics(
            '1 started by node at 2025-01-01 10:00:00\n'
            '1 failed by node at 2025-01-01 10:00:05: 1\n',
            '--no_failed',
        )

    def test_aload_retry_without_database_traceback(self):
        log = ROOT / 'test/data/test_multiple_execs.log'
        (self.work / 'prior.log').write_text(
            '11 started by node at 2025-01-01 10:00:00\n'
            '11 completed by node at 2025-01-01 10:00:05\n'
        )
        result = self.invoke('aload', '--log', 'prior.log', log,
                             '--db', 'tasks.db')
        self.assertEqual(result.returncode, 33)
        self.assertEqual(result.stdout, '')
        self.assertIn('duplicate entry for task 2', result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        output = self.output('aload', '--db', 'tasks.db', '--list_tasks',
                             '--csv')
        self.assertEqual(output, 'task ID,slave ID,time (s)\n11,node,5\n')
