#!/usr/bin/env python

from argparse import ArgumentParser, Namespace
from collections.abc import Sequence
from typing import Optional

from vsc.atools.cli import add_common_options, run_cli
from vsc.atools.config import Configuration
from vsc.atools.log_analysis import LogAnalyzer


def show_item_times(analyzer: LogAnalyzer, no_failed: bool,
                    csv_format: bool = False) -> None:
    """List task durations in task order."""
    header = '{},{},{}' if csv_format else '{:>8}{:>20}{:>10}'
    record = '{},{},{}' if csv_format else '{:8d}{:>20}{:10d}'
    print(header.format('task ID', 'slave ID', 'time (s)'))
    for row in analyzer.item_times(no_failed):
        print(record.format(*row))


def show_slave_times(analyzer: LogAnalyzer, no_failed: bool,
                     csv_format: bool = False) -> None:
    """List task durations grouped by node."""
    header = '{},{},{}' if csv_format else '{:>20}{:>9} {:>8}'
    record = '{},{},{}' if csv_format else '{:>20}{:10d}{:8d}'
    print(header.format('slave ID', 'task ID', 'time (s)'))
    for row in analyzer.slave_times(no_failed):
        print(record.format(*row))


def _print_stats(values: tuple, indent: str, padding: int) -> None:
    """Keep the original column alignment in both summary formats."""
    count, average, minimum, maximum, total = values
    print(f'{indent}nr. tasks:{" " * padding}{count}')
    print(f'{indent}avg. time (s): {average:.2f}')
    print(f'{indent}min. time (s): {minimum}')
    print(f'{indent}max. time (s): {maximum}')
    print(f'{indent}tot. time (s): {total}')


def show_item_stats(analyzer: LogAnalyzer, no_failed: bool) -> None:
    """Summarize all selected tasks."""
    stats = analyzer.item_stats(no_failed)
    if stats[0] == 0:
        print('No finished tasks match the selection.')
        return
    print('task statistics:')
    _print_stats(stats, indent='\t', padding=5)


def show_slave_stats(analyzer: LogAnalyzer, no_failed: bool) -> None:
    """Summarize the selected tasks on each node."""
    print('slave statistics:')
    print(f'\ttotal: {analyzer.nr_slaves()[0]}')
    for row in analyzer.slave_stats(no_failed):
        print(f"\tslave '{row[0]}':")
        _print_stats(row[1:], indent='\t\t', padding=4)


def create_parser() -> ArgumentParser:
    """Define the aload command line."""
    parser = ArgumentParser(
        description='Report job array task timings',
        epilog='Use a separate database for each attempt. A duplicate '
               'start or end rolls back that log file and exits with 33.',
    )
    parser.add_argument('--log', nargs='*', default=[],
                        help='log files with one attempt per task ID')
    parser.add_argument('--no_failed', action='store_true',
                        help='exclude failed tasks from analysis')
    parser.add_argument('--csv', action='store_true', help='CSV output format')
    lists = parser.add_mutually_exclusive_group()
    lists.add_argument('--list_tasks', action='store_true',
                       help='list finished tasks by task ID')
    lists.add_argument('--list_slaves', action='store_true',
                       help='list finished tasks by node and task ID')
    parser.add_argument('--db', help='SQLite database file name')
    add_common_options(parser, 'aload')
    return parser


def run(options: Namespace) -> int:
    """Import the logs and report the requested timing statistics."""
    if options.conf is not None:
        Configuration(options.conf)
    with LogAnalyzer(options.db) as analyzer:
        for log_filename in options.log:
            analyzer.parse(log_filename)
        if options.list_tasks:
            show_item_times(analyzer, options.no_failed, options.csv)
        elif options.list_slaves:
            show_slave_times(analyzer, options.no_failed, options.csv)
        else:
            show_item_stats(analyzer, options.no_failed)
            show_slave_stats(analyzer, options.no_failed)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Report job array task timings."""
    return run_cli(create_parser(), run, argv)


if __name__ == '__main__':
    raise SystemExit(main())
