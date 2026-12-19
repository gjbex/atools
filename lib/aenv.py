#!/usr/bin/env python

from argparse import ArgumentParser
import csv
import os
import sys

from vsc.shell import (InvalidVariableError, UnknownShellError,
                       create_var_defs, get_shells)
from vsc.atools.config import (get_var_config, get_default_shell,
                               ConfigFileError)
from vsc.atools.utils import EnvVarError, EndOfFileError, SnifferError




if __name__ == '__main__':
    arg_parser = ArgumentParser(description='update environment with '
                                            'variables with values taken '
                                            'from a CSV file')
    arg_parser.add_argument('--data', required=True, nargs='+',
                            help='CSV files to use')
    arg_parser.add_argument('--id', type=int,
                            help='one-based data row to use from CSV file')
    arg_parser.add_argument('--shell', choices=get_shells(),
                            help='shell to generate defintions for')
    arg_parser.add_argument('--sniff', type=int, default=1024,
                            help='number of bytes to sniff for CSV dialect')
    arg_parser.add_argument('--no_sniffer', action='store_true',
                            help='do not use the sniffer for CSV dialect')
    arg_parser.add_argument('--conf', help='configuration file')
    options = arg_parser.parse_args()
    if options.conf:
        conf_filename = options.conf
    else:
        conf_filename = os.path.join(os.path.dirname(__file__),
                                     '..', 'conf', 'atools.conf')
    try:
        if options.shell:
            shell = options.shell
        else:
            shell = get_default_shell(conf_filename)
        var_names = get_var_config(conf_filename)
        if options.id is not None:
            work_item_id = options.id
        else:
            try:
                work_item_id = int(os.environ[var_names['array_idx_var']])
            except KeyError as error:
                raise EnvVarError(error.args[0])
            except ValueError:
                arg_parser.error('scheduler task ID must be an integer')
        if work_item_id < 1:
            arg_parser.error('CSV task ID must be at least 1')
        assignments = []
        for filename in options.data:
            with open(filename, 'r') as csv_file:
                if options.no_sniffer:
                    csv_reader = csv.DictReader(csv_file, fieldnames=None,
                                                restkey='rest',
                                                restval=None)
                else:
                    sniff_bytes = csv_file.read(options.sniff)
                    try:
                        dialect = csv.Sniffer().sniff(sniff_bytes)
                    except csv.Error as e:
                        if 'not determine delimiter' in str(e):
                            raise SnifferError(e)
                        else:
                            raise e
                    csv_file.seek(0)
                    csv_reader = csv.DictReader(csv_file, fieldnames=None,
                                                restkey='rest',
                                                restval=None,
                                                dialect=dialect)
                row_nr = 0
                for row in csv_reader:
                    row_nr += 1
                    if row_nr == work_item_id:
                        assignments.append(create_var_defs(row, shell))
                        break
                else:
                    raise EndOfFileError(work_item_id, row_nr)
        print('\n'.join(assignments))
    except InvalidVariableError as error:
        arg_parser.error(str(error))
    except IOError as error:
        msg = '### IOError: {0}'.format(str(error))
        sys.stderr.write(msg)
        sys.exit(error.errno)
    except EndOfFileError as error:
        msg = '### error: {0}'.format(str(error))
        sys.stderr.write(msg)
        sys.exit(error.errno)
    except EnvVarError as error:
        msg = '### error: {0}'.format(str(error))
        sys.stderr.write(msg)
        sys.exit(error.errno)
    except ConfigFileError as error:
        msg = '### error: {0}'.format(str(error))
        sys.stderr.write(msg)
        sys.exit(error.errno)
    except UnknownShellError as error:
        msg = '### error: {0}'.format(str(error))
        sys.stderr.write(msg)
        sys.exit(error.errno)
    except SnifferError as error:
        msg = '### error: {0}'.format(str(error))
        sys.stderr.write(msg)
        sys.exit(error.errno)
