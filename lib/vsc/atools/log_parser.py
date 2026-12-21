"""Parse and serialize alog events."""

import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from operator import attrgetter
from pathlib import Path
from typing import Optional, Union

from vsc.atools.utils import ArrayToolsError, FilePath


class InvalidLogEventError(ArrayToolsError):
    """Unknown event type."""

    errno = 31

    def __init__(self, event_type: str) -> None:
        super().__init__(f"event type '{event_type}' is invalid")


class InvalidLogEntryError(ArrayToolsError):
    """Malformed line in an alog file."""

    errno = 32

    def __init__(self, log_line: str) -> None:
        super().__init__(f"log line '{log_line}' is invalid")


def _parse_timestamp(value: Union[str, datetime], date_fmt: str) -> datetime:
    """Accept both legacy log text and timestamps supplied by alog."""
    if isinstance(value, datetime):
        return value
    return datetime.strptime(value, date_fmt)


@dataclass(frozen=True, init=False)
class LogEvent:
    """An immutable event with a parsed timestamp and the original task ID."""

    time_stamp: datetime
    type: str
    item_id: Union[int, str]
    slave_id: str
    exit_status: Optional[int]

    event_types = ('started', 'completed', 'failed')
    date_fmt = '%Y-%m-%d %H:%M:%S'
    repr_re = re.compile(r'^(\d+) (\w+) by ([\w.-]+) at (.+?)(?::\s+(\d+))?$')

    def __init__(self, time_stamp: Union[str, datetime], event_type: str,
                 item_id: Union[int, str], slave_id: str,
                 exit_status: Optional[int] = None) -> None:
        # Keep the original event_type keyword and accept legacy timestamp
        # strings while storing only datetime objects.
        if event_type not in self.event_types:
            raise InvalidLogEventError(event_type)
        stamp = _parse_timestamp(time_stamp, self.date_fmt)
        object.__setattr__(self, 'time_stamp', stamp)
        object.__setattr__(self, 'type', event_type)
        object.__setattr__(self, 'item_id', item_id)
        object.__setattr__(self, 'slave_id', slave_id)
        object.__setattr__(self, 'exit_status', exit_status)

    @classmethod
    def parse_str(cls, log_str: str) -> 'LogEvent':
        """Parse one record, including the exit status for a failed task."""
        line = log_str.rstrip()
        match = cls.repr_re.fullmatch(line)
        if not match:
            raise InvalidLogEntryError(line)
        item_id, event_type, slave_id, stamp, status = match.groups()
        if event_type == 'failed' and status is None:
            raise InvalidLogEntryError(line)
        try:
            exit_status = 0 if event_type == 'completed' else None
            if event_type == 'failed':
                exit_status = int(status)
            return cls(stamp, event_type, int(item_id), slave_id, exit_status)
        except ValueError as error:
            raise InvalidLogEntryError(line) from error

    def __str__(self) -> str:
        stamp = self.time_stamp.strftime(self.date_fmt)
        line = f'{self.item_id} {self.type} by {self.slave_id} at {stamp}'
        if self.type == 'failed':
            line += f': {self.exit_status:d}'
        return line


class LogParser:
    """Read logs in file order or return a stable chronological list."""

    def iter_events(self, log_file: Iterable[str],
                    ignore_invalid: bool = False) -> Iterator[LogEvent]:
        """Yield events in file order. The caller owns the input stream."""
        for line in log_file:
            try:
                yield LogEvent.parse_str(line)
            except (InvalidLogEntryError, InvalidLogEventError) as error:
                if not ignore_invalid:
                    raise
                print(f'### warning: {error}', file=sys.stderr)

    def parse_file(self, log_file: Iterable[str],
                   ignore_invalid: bool = False) -> list[LogEvent]:
        """Sort events by timestamp, preserving file order for ties."""
        return sorted(self.iter_events(log_file, ignore_invalid),
                      key=attrgetter('time_stamp'))

    def parse(self, log_filename: FilePath,
              ignore_invalid: bool = False) -> list[LogEvent]:
        """Read a log file and return events in chronological order."""
        with Path(log_filename).open() as log_file:
            return self.parse_file(log_file, ignore_invalid)

