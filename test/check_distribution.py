"""Exercise a locally built make dist archive in disposable installations."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Supply only the scheduler variables a job would actually receive.
# Keep these independent of the configuration being tested.
SCHEDULERS = {
    'slurm': ('SLURM_ARRAY_TASK_ID', 'SLURM_ARRAY_JOB_ID', 'SLURM_JOB_NAME',
              'SLURM_SUBMIT_DIR'),
    'torque': ('PBS_ARRAYID', 'PBS_JOBID', 'PBS_JOBNAME', 'PBS_O_WORKDIR'),
    'moab': ('MOAB_JOBARRAYINDEX', 'MOAB_JOBID', 'MOAB_JOBNAME',
             'MOAB_SUBMITDIR'),
    'sge': ('SGE_TASK_ID', 'JOB_ID', 'JOB_NAME', 'SGE_O_WORKDIR'),
}


class TestDistribution(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.python = self.work / 'test python'
        self.python.symlink_to(sys.executable)

    def unpack(self, name):
        build = self.work / name
        build.mkdir()
        subprocess.run(['tar', '-xzf', ARCHIVE, '--strip-components=1'],
                       cwd=build, check=True)
        self.assertTrue((build / 'LICENSE').is_file())
        package = build / 'lib/vsc/atools'
        self.assertTrue((package / '_version.py.in').is_file())
        self.assertFalse((package / '_version.py').exists())
        self.assertEqual((build / 'conf/atools.conf.m4').read_bytes(),
                         (ROOT / 'conf/atools.conf.m4').read_bytes())
        for generated in ('atools.conf', 'atools_python.sh'):
            self.assertFalse((build / 'conf' / generated).exists())
        return build

    def test_missing_template_stops_configuration(self):
        build = self.unpack('missing-template')
        (build / 'conf/atools.conf.m4').unlink()
        result = subprocess.run(
            ['./configure'], cwd=build,
            env=dict(os.environ, PYTHON=self.python),
            capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('atools.conf.m4', result.stderr)
        self.assertFalse((build / 'conf/atools.conf').exists())

    def test_release_documentation(self):
        build = self.unpack('documentation')
        version = subprocess.check_output(
            ['./configure', '--version'], cwd=build, text=True,
        ).splitlines()[0].split()[-1]
        self.assertEqual(ARCHIVE.name, f'atools-{version}.tar.gz')
        self.assertIn(f'## Release {version}\n',
                      (build / 'docs/changes.md').read_text())
        for source in [ROOT / 'mkdocs.yml', ROOT / 'requirements.txt',
                       ROOT / 'examples/README.md', *ROOT.glob('docs/*.md')]:
            with self.subTest(path=source.name):
                archived = build / source.relative_to(ROOT)
                self.assertEqual(archived.read_bytes(), source.read_bytes())

    def test_scheduler_installations(self):
        for scheduler, names in SCHEDULERS.items():
            with self.subTest(scheduler=scheduler):
                build = self.unpack(scheduler)
                prefix = self.work / f'{scheduler} install'
                subprocess.run(
                    ['./configure', f'--prefix={prefix}',
                     f'--with-batchsystem={scheduler}'],
                    cwd=build, env=dict(os.environ, PYTHON=self.python),
                    check=True,
                )
                subprocess.run(['make', 'install'], cwd=build, check=True)
                generated = Path('lib/vsc/atools/_version.py')
                self.assertEqual((prefix / generated).read_bytes(),
                                 (build / generated).read_bytes())
                template = (ROOT / 'conf/atools.conf.m4').read_text()
                expected = (template.replace('BATCH_SYSTEM', scheduler)
                            .replace('MODE', 'text').replace('SHELL', 'bash'))
                self.assertEqual((prefix / 'conf/atools.conf').read_text(),
                                 expected)
                self.check_job(prefix, names)
                if scheduler in ('slurm', 'torque'):
                    self.check_example(build, prefix, scheduler, names)
                if scheduler == 'slurm':
                    self.check_slurm_preview(build, prefix)
                    subprocess.run(
                        [ROOT / 'test/run_tests.sh'], cwd=ROOT,
                        env=dict(os.environ, ATOOLS_TEST_PREFIX=str(prefix),
                                 ATOOLS_STRICT_TESTS='1'), check=True,
                    )

    def check_slurm_preview(self, build, prefix):
        """Check the archived verifier against installed tools without Slurm."""
        script = Path('test/verify_slurm.py')
        self.assertEqual((build / script).read_bytes(),
                         (ROOT / script).read_bytes())
        result = subprocess.run(
            [sys.executable, script, '--prefix', prefix,
             '--work-dir', self.work],
            cwd=build, env={'PATH': os.defpath}, capture_output=True,
            text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Preview only', result.stdout)
        evidence, = self.work.glob('atools-slurm-*')
        self.assertTrue((evidence / 'array.sh').is_file())
        report = (evidence / 'report.txt').read_text()
        self.assertIn('--array=1-3', report)
        self.assertIn('--array=2', report)

    def check_example(self, build, prefix, scheduler, names):
        """Exercise packaged job scripts without submitting to a scheduler."""
        work = build / 'examples'
        script = 'test.slurm' if scheduler == 'slurm' else 'test.pbs'
        env = dict(zip(names, ('1', '456', 'example', str(work))))
        env['PATH'] = f'{prefix}/bin:{os.defpath}'
        subprocess.run(['bash', script], cwd=work, env=env, check=True,
                       timeout=15)
        self.assertEqual((work / 'out-1.txt').read_text(), '1.0,2.0,3.0,6\n')
        log = (work / 'example.log456').read_text()
        self.assertIn('1 completed by ', log)
        # A non-writable destination must reach both the log and scheduler.
        env[names[0]] = '2'
        (work / 'out-2.txt').mkdir()
        failed = subprocess.run(['bash', script], cwd=work, env=env,
                                capture_output=True, timeout=15)
        self.assertNotEqual(failed.returncode, 0)
        log = (work / 'example.log456').read_text()
        self.assertIn('2 failed by ', log)
        self.assertTrue(log.rstrip().endswith(f': {failed.returncode}'))

    def check_job(self, prefix, names):
        """Check row selection and all four scheduler settings end to end."""
        job = prefix / 'job.sh'
        job.write_text('#!/bin/bash\necho "$label"\n')
        (prefix / 'params.csv').write_text('label,x\nfirst,1\nsecond,2\n')
        env = dict(zip(names, ('2', '123', 'sample', str(prefix))))
        env['PATH'] = os.defpath
        self.assertEqual(subprocess.check_output(
            [prefix / 'bin/arange', '-t', '1-3'], cwd=self.work, env=env,
            text=True,
        ), '1-3\n')
        script = subprocess.check_output(
            [prefix / 'bin/acreate', job, '--data', 'params.csv'],
            cwd=prefix, env=env, text=True,
        )
        result = subprocess.run(['bash'], input=script, cwd=prefix, env=env,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        self.assertEqual(result.stdout, 'second\n')
        entries = (prefix / 'sample.log123').read_text().splitlines()
        self.assertEqual([line.split(' by ')[0] for line in entries],
                         ['2 started', '2 completed'])


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: python test/check_distribution.py ARCHIVE')
    ARCHIVE = Path(sys.argv.pop()).resolve(strict=True)
    unittest.main(verbosity=2)
