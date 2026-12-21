"""Exercise the Slurm release check without contacting a scheduler."""

import os
import subprocess
import sys
from unittest.mock import patch

import verify_slurm
from cli_test import CommandTestCase


class TestSlurmVerification(CommandTestCase):
    def setUp(self):
        super().setUp()
        # Use the real generated job and atools wrappers. Only the two
        # scheduler commands are stand-ins, isolated from the host PATH.
        self.env['PATH'] = f'{self.work}:{os.defpath}'
        submit = self.work / 'sbatch'
        submit.write_text("""#!/bin/bash
set -eu
case "$*" in
    *"--array=1-3 array.sh first") id=100; tasks="3 1 2" ;;
    *"--array=2 array.sh retry") id=101; tasks=2 ;;
    *) exit 88 ;;
esac
export SLURM_SUBMIT_DIR=$PWD SLURM_JOB_NAME=atools-check
export SLURM_ARRAY_JOB_ID=$id
for task in $tasks; do
    export SLURM_ARRAY_TASK_ID=$task
    code=0
    bash array.sh "${!#}" || code=$?
    state=COMPLETED
    if ((code)); then state=FAILED; fi
    echo "${id}_$task|$state|$code:0" >> "$id.rows"
done
echo "$id;local"
""")
        submit.chmod(0o700)
        accounting = self.work / 'sacct'
        accounting.write_text("""#!/bin/bash
while [[ $# -gt 0 && $1 != -j ]]; do shift; done
cat "$2.rows"
""")
        accounting.chmod(0o700)

    def verify(self, *args):
        result = subprocess.run(
            [sys.executable, verify_slurm.__file__, '--prefix',
             self.bin_dir.parent, *args],
            cwd=self.work, env=self.env, text=True, capture_output=True,
            timeout=30,
        )
        work, = self.work.glob('atools-slurm-*')
        return result, work

    def test_preview_submits_nothing(self):
        result, work = self.verify()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Preview only', result.stdout)
        self.assertFalse((work / '100.rows').exists())

    def test_recovery(self):
        result, work = self.verify('--submit', '--partition', 'debug')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = (work / 'report.txt').read_text()
        self.assertIn('--partition=debug', report)
        self.assertIn('first arange --redo: 1-2', report)
        self.assertIn('retry arange --redo: 1\n', report)
        self.assertIn('PASS:', report)
        retry = (work / '101.rows').read_text()
        self.assertEqual(retry, '101_2|COMPLETED|0:0\n')

    def test_wrong_exit_blocks_retry(self):
        (self.work / 'sacct').write_text(
            "#!/bin/bash\nsed 's/9:0/0:0/' 100.rows\n"
        )
        result, work = self.verify('--submit')
        self.assertEqual(result.returncode, 1)
        self.assertIn('FAIL: sacct job 100', (work / 'report.txt').read_text())
        self.assertFalse((work / '101.rows').exists())

    def test_incomplete_log_fails(self):
        log = self.work / 'incomplete.log'
        log.write_text('2 started by node at 2026-01-01 10:00:00\n')
        with self.assertRaisesRegex(ValueError, 'incomplete.log'):
            verify_slurm.check_log(log, {2: 1})

    def test_wait_for_delayed_accounting(self):
        samples = ['', '101_2|RUNNING|0:0\n', '101_2|COMPLETED|0:0\n']
        with patch.object(verify_slurm, 'run', side_effect=samples), \
                patch('verify_slurm.time.sleep') as sleep:
            verify_slurm.wait_for_accounting(self.work, '101', {2: 0}, 60)
        self.assertEqual(sleep.call_count, 2)

    def test_timeout_without_accounting(self):
        with patch.object(verify_slurm, 'run', return_value=''), \
                self.assertRaisesRegex(ValueError, 'No jobs were cancelled'):
            verify_slurm.wait_for_accounting(self.work, '101', {2: 0}, 0)
