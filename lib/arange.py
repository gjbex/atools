#!/usr/bin/env python

import sys
from argparse import ArgumentParser

from vsc.atools.int_ranges import set2int_ranges
from vsc.atools.utils import ArrayToolsError
from vsc.atools.work_analysis import compute_items_todo

if __name__ == '__main__':
    arg_parser = ArgumentParser(description='Compute the array ID range')
    arg_parser.add_argument('--data', nargs='*',
                            help='CSV files to use')
    arg_parser.add_argument('-t', help='array ID range to consider')
    arg_parser.add_argument('--log', nargs='*',
                            help='log file to compute completed items from')
    arg_parser.add_argument('--redo', action='store_true',
                            help='redo failed items')
    arg_parser.add_argument('--summary', action='store_true',
                            help='print a summary of a job that is '
                                 'running or completed')
    arg_parser.add_argument('--list_failed', action='store_true',
                            help='list failed jobs when summarizing')
    arg_parser.add_argument('--list_completed', action='store_true',
                            help='list completed jobs when summarizing')
    arg_parser.add_argument('--sniff', type=int, default=1024,
                            help='number of bytes to sniff for CSV dialect')
    arg_parser.add_argument('--no_sniffer', action='store_true',
                            help='do not use the sniffer for CSV dialect')
    arg_parser.add_argument('--conf', help='configuration file')
    options = arg_parser.parse_args()
    if options.summary and not options.log:
        msg = '### error: summary information requires log files\n'
        sys.stderr.write(msg)
        sys.exit(1)
    try:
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
    except OSError as error:
        sys.stderr.write(f'### IOError: {error}')
        sys.exit(error.errno)
    except ArrayToolsError as error:
        sys.stderr.write(f'### error: {error}')
        sys.exit(error.errno)
