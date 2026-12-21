'''Module with utilities to deal with integer ranges such as 2,5-9'''

import re
from collections.abc import Iterable

from vsc.atools.utils import ArrayToolsError


class InvalidRangeSpecError(ArrayToolsError):
    """An invalid task ID or interval."""

    errno = 41

    def __init__(self, range_spec: str) -> None:
        super().__init__(f"range specification '{range_spec}' is invalid")


def int_ranges2set(ranges: str) -> set[int]:
    """Expand comma-separated task IDs and inclusive intervals."""
    ids = set()
    for part in ranges.split(','):
        if part.isdecimal():
            ids.add(int(part))
            continue
        match = re.fullmatch(r'(\d+)-(\d+)', part)
        if match:
            lower, upper = map(int, match.groups())
            if lower <= upper:
                ids.update(range(lower, upper + 1))
                continue
        raise InvalidRangeSpecError(part)
    return ids


def _format_interval(first: int, last: int) -> str:
    """Format an inclusive interval, shortening singletons to one ID."""
    return f'{first:d}' if first == last else f'{first:d}-{last:d}'


def set2int_ranges(todo: Iterable[int]) -> str:
    """Format distinct task IDs as comma-separated, ascending ranges."""
    items = iter(sorted(todo))
    first = next(items, None)
    if first is None:
        return ''

    previous = first
    ranges = []
    for item in items:
        if item != previous + 1:
            ranges.append(_format_interval(first, previous))
            first = item
        previous = item
    ranges.append(_format_interval(first, previous))
    return ','.join(ranges)
