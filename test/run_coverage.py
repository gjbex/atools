"""Measure the test process and commands launched by the CLI tests."""

import json
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from coverage import Coverage

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / 'lib'
REDUCE = ROOT / 'reduce'
REPORT = ROOT / 'htmlcov'
MIN_STATEMENTS = 98
MIN_BRANCHES = 95


def collect(work: Path) -> 'Coverage':
    """Keep process data outside the temporary installs deleted by tests."""
    from coverage import Coverage

    data = work / '.coverage'
    command = [
        sys.executable, '-m', 'coverage', 'run', '--branch', '--parallel-mode',
        f'--data-file={data}',
    ]
    # Wrappers pass their copy of lib/command.py or reduce/reduce_body.py.
    launcher = work / 'python-coverage'
    launcher.write_text(
        '#!/bin/sh\n'
        f'exec {shlex.join(command)} --source="${{1%/*}}" "$@"\n'
    )
    launcher.chmod(0o700)
    env = os.environ.copy()
    env.pop('ATOOLS_TEST_PREFIX', None)
    env.update(PYTHONPATH=str(LIB), TMPDIR=str(work),
               ATOOLS_COVERAGE_PYTHON=str(launcher))
    subprocess.run(
        [*command, f'--source={LIB},{REDUCE}', '-m', 'unittest', 'discover',
         '-p', '*_test.py'],
        cwd=ROOT / 'test', env=env, check=True,
    )
    if len(list(work.glob('.coverage.*'))) < 2:
        raise RuntimeError('No command subprocess coverage collected')

    coverage = Coverage(data_file=str(data), branch=True,
                        source=[str(LIB), str(REDUCE)])
    coverage.set_option('paths', {
        path.name: [str(path), str(work / '*' / path.name)]
        for path in (LIB, REDUCE)
    })
    coverage.combine(strict=True)
    return coverage


def check_coverage(totals: dict[str, int]) -> None:
    """Compare exact counts so rounding cannot hide a missed threshold."""
    failures = []
    for metric, covered, total, minimum in (
        ('Statement', totals['covered_lines'], totals['num_statements'],
         MIN_STATEMENTS),
        ('Branch', totals['covered_branches'], totals['num_branches'],
         MIN_BRANCHES),
    ):
        if total <= 0:
            failures.append(f'{metric} coverage was not measured')
        elif 100 * covered < minimum * total:
            failures.append(
                f'{metric} coverage below {minimum}% ({covered} of {total})'
            )
    if failures:
        raise SystemExit('\n'.join(failures))


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        coverage = collect(Path(directory).resolve())
        coverage.report(show_missing=True)
        coverage.html_report(directory=str(REPORT))
        report = REPORT / 'coverage.json'
        coverage.json_report(outfile=str(report))
        totals = json.loads(report.read_text())['totals']

    check_coverage(totals)
    # coverage.py's overall percentage includes branches. Keep the badge
    # comparable to the original statement-only measurement.
    statements = totals['covered_lines'] / totals['num_statements']
    branches = totals['covered_branches'] / totals['num_branches']
    print(f'Statements: {statements:.1%}   Branches: {branches:.1%}')
    if 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            print(f'percent={round(100 * statements)}', file=output)


if __name__ == '__main__':
    main()
