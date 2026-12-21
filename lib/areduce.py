#!/usr/bin/env python

import os
import shlex
import stat
import subprocess
import sys
import tempfile
from argparse import ArgumentParser, Namespace
from collections.abc import Iterator, Sequence
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Optional

from vsc.atools.cli import add_common_options, run_cli
from vsc.atools.config import REDUCE_DIR, Configuration
from vsc.atools.int_ranges import int_ranges2set
from vsc.atools.utils import ArrayToolsError


def create_parser() -> ArgumentParser:
    """Define the areduce command line."""
    parser = ArgumentParser(
        description='Combine output from multiple tasks',
        epilog='Built-in modes need space for a new result beside the old '
               'one and replace it after success. Custom scripts write '
               'directly to --out. Inputs must not overlap it.',
    )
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
                        help='remove inputs after the whole reduction succeeds')
    parser.add_argument('--quiet', action='store_true',
                        help='do not warn on missing output files')
    add_common_options(parser, 'areduce')
    return parser


def _scripts(config: Configuration, options: Namespace) -> tuple[str, str, bool]:
    """Return both commands and whether they support staged output."""
    if bool(options.empty) != bool(options.reduce):
        raise ArrayToolsError(
            'either both --empty and --reduce or neither should be given'
        )
    if options.empty:
        return options.empty, options.reduce, False
    empty, reduce = config.reducers(options.mode)
    builtin = (empty, reduce) in {
        ('empty_text', 'reduce_text'),
        ('empty_csv', 'reduce_csv'),
        ('empty_body', 'reduce_body'),
    }
    return str(REDUCE_DIR / empty), str(REDUCE_DIR / reduce), builtin


def _inputs(options: Namespace, index_name: str, target: Path,
            destination: Optional[os.stat_result]) -> list[str]:
    """Validate all paths before any script can modify a file."""
    inputs = []
    for task in sorted(int_ranges2set(options.t)):
        try:
            fields = {'t': task, index_name: task}
            filename = options.pattern.format_map(fields)
        except (KeyError, ValueError, IndexError, AttributeError) as error:
            raise ArrayToolsError(f'invalid file pattern: {error}') from error
        try:
            source = os.stat(filename)
        except FileNotFoundError:
            # A missing task path must not become an input on the next run.
            if destination is None and Path(filename).resolve() == target:
                raise ArrayToolsError(f'output overlaps input: {filename}')
            if not options.quiet:
                print(f"### warning: '{filename}' does not exist",
                      file=sys.stderr)
            continue
        if destination is not None and os.path.samestat(source, destination):
            raise ArrayToolsError(f'output overlaps input: {filename}')
        inputs.append(filename)
    if not inputs:
        raise ArrayToolsError('no input files found for reduction')
    return inputs


@contextmanager
def _staged_output(target: Path,
                   destination: Optional[os.stat_result]) -> Iterator[str]:
    """Publish on the destination filesystem only after all scripts succeed."""
    if destination is not None:
        if not stat.S_ISREG(destination.st_mode):
            raise ArrayToolsError(f'not a regular output file: {target}')
        # A rename only needs directory permissions. Do not bypass the
        # write permission check that opening the existing file would make.
        if not os.access(target, os.W_OK):
            raise ArrayToolsError(f'output is not writable: {target}')
    with tempfile.TemporaryDirectory(dir=target.parent,
                                     prefix='.areduce-') as directory:
        staged = Path(directory) / 'result'
        yield str(staged)
        if destination is not None:
            staged.chmod(destination.st_mode & 0o777)
        staged.replace(target)


def run(options: Namespace) -> int:
    """Defer input removal until the complete result is available."""
    config = Configuration(options.conf)
    empty, reduce, builtin = _scripts(config, options)
    try:
        empty_args = shlex.split(options.empty_args or '')
        reduce_args = shlex.split(options.reduce_args or '')
    except ValueError as error:
        raise ArrayToolsError(f'invalid reducer arguments: {error}') from error

    try:
        destination = os.stat(options.out)
    except FileNotFoundError:
        destination = None
    target = Path(options.out).resolve()
    inputs = _inputs(options, config.array_index_variable, target, destination)
    output = (_staged_output(target, destination) if builtin
              else nullcontext(options.out))
    try:
        with output as path:
            subprocess.check_call([empty, path, inputs[0], *empty_args])
            for filename in inputs:
                subprocess.check_call([reduce, path, filename, *reduce_args])
    except subprocess.CalledProcessError as error:
        print(f'### Subprocess error: {error}', file=sys.stderr)
        return error.returncode
    if options.rm_orig:
        for filename in dict.fromkeys(inputs):
            os.unlink(filename)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Reduce task outputs in task ID order."""
    return run_cli(create_parser(), run, argv)


if __name__ == '__main__':
    raise SystemExit(main())
