#!/usr/bin/env python

import os
from argparse import ArgumentParser, Namespace
from collections.abc import Sequence
from typing import Optional

from vsc.atools.cli import (
    UsageError,
    add_common_options,
    add_csv_options,
    run_cli,
)
from vsc.atools.config import Configuration
from vsc.atools.data import read_row
from vsc.atools.utils import EnvVarError
from vsc.shell import InvalidVariableError, create_var_defs, get_shells


def create_parser() -> ArgumentParser:
    """Define the aenv command line."""
    parser = ArgumentParser(
        description='Export task parameters from CSV',
        epilog='Use shell variable names as headers. Values are quoted '
               'literally. Check the exit status before using the output.',
    )
    parser.add_argument('--data', required=True, nargs='+', help='CSV files')
    parser.add_argument('--id', type=int, help='one-based data row')
    parser.add_argument('--shell', choices=get_shells(),
                        help='override the configured shell')
    add_csv_options(parser)
    add_common_options(parser, 'aenv')
    return parser


def _task_id(config: Configuration, explicit: Optional[int]) -> int:
    if explicit is None:
        variable = config.array_index_variable
        try:
            explicit = int(os.environ[variable])
        except KeyError as error:
            raise EnvVarError(variable) from error
        except ValueError as error:
            raise UsageError('scheduler task ID must be an integer') from error
    if explicit < 1:
        raise UsageError('CSV task ID must be at least 1')
    return explicit


def run(options: Namespace) -> int:
    """Validate all inputs before emitting any shell assignments."""
    config = Configuration(options.conf)
    shell = config.shell(options.shell)
    task_id = _task_id(config, options.id)
    assignments = []
    for filename in options.data:
        row = read_row(filename, task_id, options.sniff, options.no_sniffer)
        try:
            assignments.append(create_var_defs(row, shell))
        except InvalidVariableError as error:
            raise UsageError(str(error)) from error
    print('\n'.join(assignments))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Export the parameters for one task."""
    return run_cli(create_parser(), run, argv)


if __name__ == '__main__':
    raise SystemExit(main())
