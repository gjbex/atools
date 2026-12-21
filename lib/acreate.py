#!/usr/bin/env python

import shlex
from argparse import ArgumentParser, Namespace
from collections.abc import Sequence
from pathlib import Path
from typing import Optional

from vsc.atools.cli import add_common_options, run_cli
from vsc.atools.config import BIN_DIR, DEFAULT_TEMPLATE, Configuration
from vsc.atools.utils import ArrayToolsError, FilePath
from vsc.shell import create_var_def, get_shells


def create_parser() -> ArgumentParser:
    """Define the acreate command line."""
    parser = ArgumentParser(
        description='Add atools support to a job script',
        epilog='The bundled Bash template stops on setup errors and '
               'preserves a failing application exit status. Regenerate '
               'from the original job script after upgrading.',
    )
    parser.add_argument('--data', nargs='*', help='CSV files to use')
    parser.add_argument('--shell', choices=get_shells(),
                        help='override the configured shell')
    parser.add_argument('--tmpl', type=Path, default=DEFAULT_TEMPLATE,
                        help='template file to use')
    parser.add_argument('job_script', type=Path, help='job script to use')
    add_common_options(parser, 'acreate')
    return parser


def parse_job_script(filename: FilePath) -> tuple[str, str]:
    """Keep the initial comments and scheduler directives above the payload."""
    lines = Path(filename).read_text().splitlines(keepends=True)
    split = 0
    while split < len(lines) and lines[split].lstrip().startswith('#'):
        split += 1
    return ''.join(lines[:split]).rstrip(), ''.join(lines[split:]).rstrip()


def run(options: Namespace) -> int:
    """Render the job using the shell and configuration chosen by the user."""
    config = Configuration(options.conf)
    shell = config.shell(options.shell)
    preamble, payload = parse_job_script(options.job_script)
    # Expand the job's PATH separately from the literal installation path.
    set_path = create_var_def('PATH', f'{BIN_DIR}:', shell) + '"${PATH}"'
    conf_args = []
    if options.conf is not None:
        conf_args = ['--conf', str(config.path.absolute())]
    data_vals = ''
    if options.data:
        command = shlex.join(['aenv', *conf_args, '--shell', shell,
                              '--data', *options.data])
        # Check the producer separately. Stop on any failed export, even
        # when followed by a valid one. Clear the scratch variable before
        # exports so a CSV column of the same name survives.
        data_vals = f'''_atools_exports=$({command}) || exit $?
case $- in
    *e*) eval 'unset _atools_exports;' "$_atools_exports" ;;
    *)   set -e
         eval 'unset _atools_exports;' "$_atools_exports"
         set +e ;;
esac'''
    substitutions = {
        'preamble': preamble,
        'set_path': set_path,
        'data_vals': data_vals,
        'payload': payload,
        'alog': shlex.join(['alog', *conf_args]),
    }
    try:
        with options.tmpl.open() as template:
            for line in template:
                print(line.rstrip().format(**substitutions))
    except (KeyError, IndexError, ValueError) as error:
        raise ArrayToolsError(f'invalid job template: {error}') from error
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Add atools commands to an existing job script."""
    return run_cli(create_parser(), run, argv)


if __name__ == '__main__':
    raise SystemExit(main())
