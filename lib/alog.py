#!/usr/bin/env python

import fcntl
import os
import re
import socket
import sys
from argparse import ArgumentParser
from datetime import datetime

from vsc.atools.config import get_var_config
from vsc.atools.log_parser import LogEvent
from vsc.atools.utils import ArrayToolsError, EnvVarError


def get_log_name(var_names):
    '''Compute the log name from the environment variables defined
    by the batch system'''
    try:
        job_name = os.environ[var_names['job_name_var']]
        job_id = os.environ[var_names['job_id_var']]
        submission_dir = os.environ[var_names['submission_dir']]
    except KeyError as error:
        raise EnvVarError(error.args[0]) from error
    job_name = re.sub(r'-\d+$', '', job_name)
    job_id = re.sub(r'\[\d+\].*$', '', job_id)
    return '{0}/{1}.log{2}'.format(submission_dir, job_name, job_id)


def create_start_msg(var_names):
    '''Create a work item start log entry'''
    try:
        work_item_id = os.environ[var_names['array_idx_var']]
    except KeyError as error:
        raise EnvVarError(error.args[0]) from error
    hostname = socket.gethostname()
    time_stamp = datetime.now().replace(microsecond=0)
    event = LogEvent(time_stamp, 'started', work_item_id, hostname)
    return str(event)


def create_end_msg(exit_code, var_names):
    '''Create a work item end log entry'''
    try:
        work_item_id = os.environ[var_names['array_idx_var']]
    except KeyError as error:
        raise EnvVarError(error.args[0]) from error
    hostname = socket.gethostname()
    time_stamp = datetime.now().replace(microsecond=0)
    if exit_code == 0:
        event_type = 'completed'
    else:
        event_type = 'failed'
    event = LogEvent(time_stamp, event_type, work_item_id, hostname,
                     exit_code)
    return str(event)

if __name__ == '__main__':
    arg_parser = ArgumentParser(description='Work item logger')
    arg_parser.add_argument('--state', choices=['start', 'end'],
                            required=True, help='indicate work item '
                                                'start or end')
    arg_parser.add_argument('--exit', type=int,
                            help='exit code of the work item')
    arg_parser.add_argument('--conf', help='configuration file')
    options = arg_parser.parse_args()
    if options.conf:
        conf_filename = options.conf
    else:
        conf_filename = os.path.join(os.path.dirname(__file__),
                                     '..', 'conf', 'atools.conf')
    try:
        var_names = get_var_config(conf_filename)
        if options.state == 'start':
            msg = create_start_msg(var_names)
        else:
            msg = create_end_msg(options.exit, var_names)
        log_name = get_log_name(var_names)
        with open(log_name, 'a') as log_file:
            fcntl.lockf(log_file, fcntl.LOCK_EX)
            log_file.write(msg + os.linesep)
            log_file.flush()
            fcntl.lockf(log_file, fcntl.LOCK_UN)
    except OSError as error:
        sys.stderr.write(f'### IOError: {error}')
        sys.exit(error.errno)
    except ArrayToolsError as error:
        print(f'### error: {error}', file=sys.stderr)
        sys.exit(error.errno)
