"""Select array tasks from CSV records, explicit ranges and log events."""

import csv
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, Optional

from vsc.atools.int_ranges import int_ranges2set
from vsc.atools.log_parser import LogParser
from vsc.atools.utils import ArrayToolsError, FilePath, SnifferError

if TYPE_CHECKING:
    from vsc.atools.log_analysis import DuplicateTaskError, LogAnalyzer

__all__ = [
    'DuplicateTaskError', 'LogAnalyzer', 'MissingSourceError', 'TaskStatus',
    'compute_items_todo',
]


def __getattr__(name: str) -> object:
    """Support legacy analyzer imports without loading SQLite in arange."""
    if name in ('LogAnalyzer', 'DuplicateTaskError'):
        from vsc.atools import log_analysis
        return getattr(log_analysis, name)
    raise AttributeError(f'module {__name__!r} has no attribute {name!r}')


class MissingSourceError(ArrayToolsError):
    """No CSV input or explicit task range was supplied."""

    errno = 61

    def __init__(self, function_name: str) -> None:
        super().__init__(
            "expecting data files and/or array range calling "
            f"'{function_name}'"
        )


class TaskStatus(NamedTuple):
    """Task ID sets in the historical tuple unpacking order."""

    todo: set[int]
    completed: set[int]
    failed: set[int]


def _count_rows(filename: FilePath, sniff: int, no_sniffer: bool) -> int:
    with Path(filename).open() as csv_file:
        if no_sniffer:
            reader = csv.DictReader(csv_file, restkey='rest')
        else:
            try:
                dialect = csv.Sniffer().sniff(csv_file.read(sniff))
            except csv.Error as error:
                raise SnifferError(error) from error
            csv_file.seek(0)
            reader = csv.DictReader(csv_file, restkey='rest', dialect=dialect)
        return sum(1 for _ in reader)


def _compute_data_ids(data_files: Sequence[FilePath], sniff: int = 1024,
                      no_sniffer: bool = False) -> set[int]:
    """Only rows present in every file have a complete parameter set."""
    count = min(_count_rows(path, sniff, no_sniffer) for path in data_files)
    return set(range(1, count + 1))


def compute_items_todo(
    data_files: Optional[Sequence[FilePath]],
    t_str: Optional[str],
    log_files: Optional[Sequence[FilePath]],
    must_redo: bool = False,
    sniff: int = 1024,
    no_sniffer: bool = False,
) -> TaskStatus:
    """Select unfinished tasks, optionally retrying failures.

    A completion in any log always removes the task from todo. In redo
    mode the failed set retains all failures, even after a successful retry.
    """
    if data_files:
        todo = _compute_data_ids(data_files, sniff, no_sniffer)
        if t_str:
            todo &= int_ranges2set(t_str)
    elif t_str:
        todo = int_ranges2set(t_str)
    else:
        raise MissingSourceError('compute_todo')

    completed: set[int] = set()
    failed: set[int] = set()
    parser = LogParser()
    for filename in log_files or ():
        with Path(filename).open() as source:
            for event in parser.iter_events(source):
                if event.type == 'completed':
                    completed.add(int(event.item_id))
                elif event.type == 'failed':
                    failed.add(int(event.item_id))

    todo -= completed
    if not must_redo:
        failed -= completed
        todo -= failed
    return TaskStatus(todo, completed, failed)
