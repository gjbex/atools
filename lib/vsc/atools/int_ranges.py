'''Module with utilities to deal with integer ranges such as 2,5-9'''

from collections.abc import Iterable
import re

from vsc.atools.utils import ArrayToolsError


class InvalidRangeSpecError(ArrayToolsError):
    '''Exception to signal an invalid array ID range specification'''

    def __init__(self, range_spec):
        '''Constructor for the exception on the range specification'''
        super(InvalidRangeSpecError, self).__init__()
        self._range_spec = range_spec
        self.errno = 41

    def __str__(self):
        msg = "range specification '{0}' is invalid"
        return msg.format(self._range_spec)


def int_ranges2set(ranges):
    '''compute the set of array iDs encoded by a range string'''
    ids = set()
    part_ranges = ranges.split(',')
    for part_range in part_ranges:
        if part_range.isdigit():
            ids.add(int(part_range))
            continue
        match = re.search(r'^(\d+)-(\d+)$', part_range)
        if match:
            lower = int(match.group(1))
            upper = int(match.group(2))
            if lower <= upper:
                for i in range(lower, upper + 1):
                    ids.add(i)
                continue
        raise InvalidRangeSpecError(part_range)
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
