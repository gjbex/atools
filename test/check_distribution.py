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
                template = (ROOT / 'conf/atools.conf.m4').read_text()
                expected = (template.replace('BATCH_SYSTEM', scheduler)
                            .replace('MODE', 'text').replace('SHELL', 'bash'))
                self.assertEqual((prefix / 'conf/atools.conf').read_text(),
                                 expected)
                self.check_job(prefix, names)
                if scheduler == 'slurm':
                    subprocess.run(
                        [ROOT / 'test/run_tests.sh'], cwd=ROOT,
                        env=dict(os.environ, ATOOLS_TEST_PREFIX=str(prefix),
                                 ATOOLS_STRICT_TESTS='1'), check=True,
                    )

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
