#!/usr/bin/env python

from argparse import ArgumentParser, Namespace
from collections.abc import Sequence
from typing import Optional

from vsc.atools.cli import add_common_options, add_csv_options, run_cli
from vsc.atools.config import Configuration
from vsc.atools.int_ranges import set2int_ranges
from vsc.atools.utils import ArrayToolsError
from vsc.atools.work_analysis import compute_items_todo


def create_parser() -> ArgumentParser:
    """Define the arange command line."""
    parser = ArgumentParser(description='Compute the array ID range')
    parser.add_argument('--data', nargs='*', help='CSV files to use')
    parser.add_argument('-t', help='array ID range to consider')
    parser.add_argument('--log', nargs='*', help='logs from prior submissions')
    parser.add_argument('--redo', action='store_true',
                        help='retry failures unless a supplied log records '
                             'success for the same task')
    parser.add_argument('--summary', action='store_true',
                        help='summarize the supplied logs')
    parser.add_argument('--list_failed', action='store_true',
                        help='list failed tasks in the summary')
    parser.add_argument('--list_completed', action='store_true',
                        help='list completed tasks')
    add_csv_options(parser)
    add_common_options(parser, 'arange')
    return parser


def run(options: Namespace) -> int:
    """Select tasks without requiring a scheduler or CSV input."""
    if options.summary and not options.log:
        raise ArrayToolsError('summary information requires log files')
    if options.conf is not None:
        Configuration(options.conf)
    status = compute_items_todo(
        options.data, options.t, options.log, must_redo=options.redo,
        sniff=options.sniff, no_sniffer=options.no_sniffer
    )
    if options.summary:
        print('Summary:')
        print(f'  items completed: {len(status.completed)}')
        print(f'  items failed: {len(status.failed)}')
        print(f'  items to do: {len(status.todo)}')
        if options.list_failed:
            print(f'failed: {set2int_ranges(status.failed)}')
        if options.list_completed:
            print(f'completed: {set2int_ranges(status.completed)}')
    elif options.list_completed:
        print(set2int_ranges(status.completed))
    else:
        print(set2int_ranges(status.todo))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Report task ranges or a job summary."""
    return run_cli(create_parser(), run, argv)


if __name__ == '__main__':
    raise SystemExit(main())
