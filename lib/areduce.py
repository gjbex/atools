#!/usr/bin/env python

import shlex
import subprocess
import sys
from argparse import ArgumentParser, Namespace
from collections.abc import Sequence
from pathlib import Path
from typing import Optional

from vsc.atools.cli import add_config_option, run_cli
from vsc.atools.config import REDUCE_DIR, Configuration
from vsc.atools.int_ranges import int_ranges2set
from vsc.atools.utils import ArrayToolsError


def create_parser() -> ArgumentParser:
    """Define the areduce command line."""
    parser = ArgumentParser(description='Combine output from multiple tasks')
    parser.add_argument('-t', required=True, help='array ID range')
    parser.add_argument('--pattern', required=True,
                        help='input file name pattern, e.g. out-{t}.txt')
    parser.add_argument('--mode', choices=['text', 'csv', 'body'],
                        help='override the configured reduction mode')
    scripts = parser.add_argument_group('reduction scripts')
    scripts.add_argument('--empty', help='initialize the output file')
    scripts.add_argument('--empty_args', help='arguments for the initializer')
    scripts.add_argument('--reduce', help='append one task output')
    scripts.add_argument('--reduce_args', help='arguments for the reducer')
    parser.add_argument('--out', required=True, help='output file name')
    parser.add_argument('--rm_orig', action='store_true',
                        help='remove each successfully reduced input')
    parser.add_argument('--quiet', action='store_true',
                        help='do not warn on missing output files')
    add_config_option(parser)
    return parser


def _scripts(config: Configuration, options: Namespace) -> tuple[str, str]:
    if bool(options.empty) != bool(options.reduce):
        raise ArrayToolsError(
            'either both --empty and --reduce or neither should be given'
        )
    if options.empty:
        return options.empty, options.reduce
    empty, reduce = config.reducers(options.mode)
    return str(REDUCE_DIR / empty), str(REDUCE_DIR / reduce)


def run(options: Namespace) -> int:
    """Initialize once and delete inputs only after successful reduction."""
    config = Configuration(options.conf)
    empty, reduce = _scripts(config, options)
    index_name = config.array_index_variable
    try:
        empty_args = shlex.split(options.empty_args or '')
        reduce_args = shlex.split(options.reduce_args or '')
    except ValueError as error:
        raise ArrayToolsError(f'invalid reducer arguments: {error}') from error

    initialized = False
    for task in sorted(int_ranges2set(options.t)):
        try:
            fields = {'t': task, index_name: task}
            filename = options.pattern.format_map(fields)
        except (KeyError, ValueError, IndexError, AttributeError) as error:
            raise ArrayToolsError(f'invalid file pattern: {error}') from error
        source = Path(filename)
        if not source.exists():
            if not options.quiet:
                print(f"### warning: '{filename}' does not exist",
                      file=sys.stderr)
            continue
        files = [options.out, filename]
        try:
            if not initialized:
                subprocess.check_call([empty, *files, *empty_args])
                initialized = True
            subprocess.check_call([reduce, *files, *reduce_args])
        except subprocess.CalledProcessError as error:
            print(f'### Subprocess error: {error}', file=sys.stderr)
            return error.returncode
        if options.rm_orig:
            source.unlink()
    if not initialized:
        raise ArrayToolsError('no input files found for reduction')
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Reduce task outputs in task ID order."""
    return run_cli(create_parser(), run, argv)


if __name__ == '__main__':
    raise SystemExit(main())
