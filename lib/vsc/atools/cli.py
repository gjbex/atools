"""Common command-line options and exit status handling."""

import sys
from argparse import ArgumentParser, Namespace
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Optional

from vsc.atools import __version__
from vsc.atools.data import DEFAULT_SNIFF
from vsc.atools.utils import ArrayToolsError


class UsageError(ArrayToolsError):
    """Invalid combination or value of command-line arguments."""

    errno = 2


def add_common_options(parser: ArgumentParser, command: str) -> None:
    """Expose the release and configuration options on every command."""
    parser.add_argument('--version', action='version',
                        version=f'{command} (atools) {__version__}')
    parser.add_argument('--conf', type=Path, help='configuration file')


def add_csv_options(parser: ArgumentParser) -> None:
    parser.add_argument('--sniff', type=int, default=DEFAULT_SNIFF,
                        help='characters to sample for CSV dialect detection '
                             '(default: %(default)s)')
    parser.add_argument('--no_sniffer', action='store_true',
                        help='use the default CSV dialect without detection')


def run_cli(parser: ArgumentParser, run: Callable[[Namespace], int],
            argv: Optional[Sequence[str]]) -> int:
    """Convert argparse exits and expected command errors into return codes."""
    try:
        options = parser.parse_args(argv)
    except SystemExit as error:
        # argparse exits for --help, --version and invalid arguments.
        return int(error.code or 0)

    try:
        return run(options)
    except UsageError as error:
        parser.print_usage(sys.stderr)
        print(f'{parser.prog}: error: {error}', file=sys.stderr)
        return error.errno
    except ArrayToolsError as error:
        print(f'### error: {error}', file=sys.stderr)
        return error.errno
    except OSError as error:
        print(f'### IOError: {error}', file=sys.stderr)
        return error.errno or 1
