"""Compare task range formatting with a saved copy of int_ranges.py."""

import argparse
from itertools import combinations
import platform
import runpy
from statistics import mean, stdev
from timeit import Timer

from vsc.atools.int_ranges import int_ranges2set, set2int_ranges


def check_output(original, ids):
    """Verify exact output and round-trip correctness outside the timers."""
    formatted = set2int_ranges(ids)
    if formatted != original(ids):
        raise ValueError(f'formatting differs for {len(ids)} IDs')
    if ids and int_ranges2set(formatted) != ids:
        raise ValueError(f'round trip failed for {len(ids)} IDs')


def measure(original, ids, repeats):
    """Alternate formatter order and report per-call times in milliseconds."""
    check_output(original, ids)
    timers = [Timer('format_ids(ids)', globals={'format_ids': f, 'ids': ids})
              for f in (original, set2int_ranges)]
    # Use one warmup to target about 20 ms per batch for fast calls.
    counts = [max(1, round(0.020 / t.timeit(number=1))) for t in timers]
    samples = [[], []]
    for run in range(repeats):
        order = (0, 1) if run % 2 == 0 else (1, 0)
        for index in order:
            count = counts[index]
            seconds = timers[index].timeit(number=count)
            samples[index].append(seconds * 1000 / count)
    return samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', help='path to the original int_ranges.py')
    parser.add_argument('--repeats', type=int, default=10)
    args = parser.parse_args()
    if args.repeats < 2:
        parser.error('at least two repetitions are required')
    original = runpy.run_path(args.baseline)['set2int_ranges']
    for size in range(13):
        for subset in combinations(range(12), size):
            check_output(original, set(subset))

    print(f'Python {platform.python_version()}, {args.repeats} samples each')
    print('shape,ids,old_ms,old_sd_ms,new_ms,new_sd_ms,speedup')
    for shape, stride in [('contiguous', 1), ('sparse', 2)]:
        for size in (10_000, 20_000, 40_000, 80_000):
            ids = set(range(1, size * stride + 1, stride))
            old, new = measure(original, ids, args.repeats)
            print(f'{shape},{size},{mean(old):.3f},{stdev(old):.3f},'
                  f'{mean(new):.3f},{stdev(new):.3f},'
                  f'{mean(old) / mean(new):.1f}', flush=True)


if __name__ == '__main__':
    main()
