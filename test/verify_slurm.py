#!/usr/bin/env python3
"""Verify the atools 1.x recovery example on Slurm using installed commands."""

import argparse
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

JOB_NAME = 'atools-check'
SITE_OPTIONS = ('account', 'partition', 'qos', 'reservation', 'constraint')
PAYLOAD = """#!/bin/bash
# An explicit exit bypasses end logging. An ordinary failure reaches alog.
case "$SLURM_ARRAY_TASK_ID:$label:$1" in
    1:one:first) exit 9 ;;
    2:two:first) false ;;
    3:three:first|2:two:retry) true ;;
    *) exit 88 ;;
esac
"""


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--submit', action='store_true',
                        help='run three tasks and a retry (default: preview)')
    parser.add_argument('--prefix', type=Path,
                        help='atools installation (default: acreate on PATH)')
    parser.add_argument('--work-dir', type=Path, default=Path.cwd(),
                        help='shared parent for a new evidence directory')
    for option in SITE_OPTIONS:
        parser.add_argument('--' + option, help=f'Slurm {option}')
    parser.add_argument('--time', default='00:02:00',
                        help='walltime per task (default: 00:02:00)')
    parser.add_argument('--timeout', type=int, default=1800,
                        help='seconds to wait per array including queue time')
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error('--timeout must be positive')
    if not args.prefix:
        command = shutil.which('acreate')
        if not command:
            parser.error('load atools or specify --prefix')
        args.prefix = Path(command).resolve().parents[1]
    return args


def check(actual, expected, what):
    if actual != expected:
        raise ValueError(f'{what}: expected {expected!r}, got {actual!r}')


def run(work, *command):
    """Run without a shell and keep command lines and diagnostics."""
    invocation = shlex.join(map(str, command))
    with (work / 'commands.log').open('a') as log:
        print(invocation, file=log, flush=True)
        result = subprocess.run(command, cwd=work, text=True, timeout=60,
                                capture_output=True)
        log.write(result.stdout + result.stderr)
    if result.returncode:
        raise ValueError(f'{invocation} exited {result.returncode}: '
                         f'{result.stderr.strip()}')
    return result.stdout


def wait_for_accounting(work, job, expected, timeout):
    """Allow for queueing and delayed array records in Slurm accounting."""
    deadline = time.monotonic() + timeout
    wanted = {f'{job}_{task}': ('FAILED' if code else 'COMPLETED', f'{code}:0')
              for task, code in expected.items()}
    while True:
        output = run(work, 'sacct', '-X', '-n', '-P', '--array', '-j', job,
                     '--format=JobID,State%32,ExitCode')
        (work / f'sacct-{job}.txt').write_text(output)
        rows = {}
        for line in output.splitlines():
            identifier, state, status = line.split('|')
            if identifier in rows:
                raise ValueError(f'duplicate accounting row: {identifier}')
            rows[identifier] = (state, status)
        # A partial response is common while tasks enter accounting.
        if rows.keys() >= wanted.keys() and all(
            state not in {'PENDING', 'RUNNING', 'CONFIGURING', 'COMPLETING',
                          'SUSPENDED', 'REQUEUED'}
            for state, _ in rows.values()
        ):
            check(rows, wanted, f'sacct job {job}')
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError(f'no complete accounting for {job}: {rows!r}. '
                             'Check squeue and sacct. No jobs were cancelled.')
        time.sleep(min(15, remaining))


def check_log(path, expected):
    """Compare ordered events per task while allowing tasks to interleave."""
    events = {}
    for line in path.read_text().splitlines():
        event, _, detail = line.partition(' by ')
        task, state = event.split()
        if state == 'failed':
            state += ':' + detail.rsplit(': ', 1)[-1]
        events.setdefault(int(task), []).append(state)
    wanted = {}
    for task, code in expected.items():
        wanted[task] = ['started']
        if code != 9:
            wanted[task].append(f'failed:{code}' if code else 'completed')
    check(events, wanted, path.name)


def verify(args, work, report):
    """Generate the job, then check the first array and the single retry."""
    tools = args.prefix.resolve() / 'bin'
    for name in ('acreate', 'aenv', 'alog', 'arange'):
        if not os.access(tools / name, os.X_OK):
            raise ValueError(f'missing executable: {tools / name}')
    if args.submit:
        for name in ('sbatch', 'sacct'):
            if not shutil.which(name):
                raise ValueError(f'{name} is required on the submission host')

    report(f'atools: {tools}')
    (work / 'data.csv').write_text('label,x\none,1\ntwo,2\nthree,3\n')
    (work / 'payload.sh').write_text(PAYLOAD)
    script = run(work, tools / 'acreate', '--shell', 'bash', 'payload.sh',
                 '--data', 'data.csv')
    (work / 'array.sh').write_text(script)
    run(work, 'bash', '-n', 'array.sh')
    submit = ['sbatch', '--parsable', f'--job-name={JOB_NAME}', '--nodes=1',
              '--ntasks=1', '--cpus-per-task=1', '--output=%A_%a.out',
              '--error=%A_%a.err']
    for key in (*SITE_OPTIONS, 'time'):
        value = getattr(args, key)
        if value:
            submit.append(f'--{key}={value}')

    logs = []
    for phase, selection, expected, redo in [
        ('first', '1-3', {1: 9, 2: 1, 3: 0}, '1-2'),
        ('retry', '2', {2: 0}, '1'),
    ]:
        command = [*submit, f'--array={selection}', 'array.sh', phase]
        report(shlex.join(command))
        if not args.submit:
            continue
        response = run(work, *command).strip()
        job = response.partition(';')[0]
        if not re.fullmatch(r'[0-9]+', job):
            raise ValueError(f'unexpected sbatch response: {response!r}')
        report(f'{phase} job: {response}')
        wait_for_accounting(work, job, expected, args.timeout)
        log = work / f'{JOB_NAME}.log{job}'
        check_log(log, expected)
        report(f'{phase}: sacct and {log.name} agree, task exits {expected}')
        logs.append(log.name)
        for options, wanted in [([], '1'), (['--redo'], redo)]:
            actual = run(work, tools / 'arange', '-t', '1-3', '--log',
                         *logs, *options)
            label = f"{phase} arange {'--redo' if options else 'default'}"
            check(actual, wanted + '\n', label)
            report(f'{label}: {wanted}')


def main():
    args = arguments()
    try:
        work = Path(tempfile.mkdtemp(prefix='atools-slurm-',
                                     dir=args.work_dir.resolve()))
        with (work / 'report.txt').open('w') as stream:
            def report(message):
                print(message, flush=True)
                print(message, file=stream, flush=True)

            report(f'Evidence: {work}')
            report(f'{socket.gethostname()} {datetime.now(timezone.utc)}')
            try:
                verify(args, work, report)
            except (OSError, ValueError, subprocess.TimeoutExpired) as error:
                print(f'FAIL: {error}', file=sys.stderr)
                print(f'FAIL: {error}', file=stream)
                return 1
            report('PASS: Slurm recovery verified' if args.submit else
                   'Preview only. Use --submit to run on Slurm.')
    except OSError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
