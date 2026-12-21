#!/usr/bin/env python

import fcntl
import os
import re
import socket
from argparse import ArgumentParser, Namespace
from collections.abc import Sequence
from datetime import datetime
from typing import Optional

from vsc.atools.cli import UsageError, add_common_options, run_cli
from vsc.atools.config import Configuration
from vsc.atools.log_parser import LogEvent
from vsc.atools.utils import EnvVarError


def create_parser() -> ArgumentParser:
    """Define the alog command line."""
    parser = ArgumentParser(
        description='Record a task in the job log',
        epilog='Save the application status before logging the end. '
               'Return that status to the scheduler from the job script.',
    )
    parser.add_argument('--state', choices=['start', 'end'], required=True,
                        help='record the start or end of a task')
    parser.add_argument('--exit', type=int,
                        help='task exit code (required for --state end)')
    add_common_options(parser, 'alog')
    return parser


def _variable(names: dict[str, str], key: str) -> str:
    try:
        return os.environ[names[key]]
    except KeyError as error:
        raise EnvVarError(error.args[0]) from error


def get_log_name(var_names: dict[str, str]) -> str:
    """Derive the shared log path from scheduler variables."""
    name = re.sub(r'-\d+$', '', _variable(var_names, 'job_name_var'))
    job_id = re.sub(r'\[\d+\].*$', '', _variable(var_names, 'job_id_var'))
    directory = _variable(var_names, 'submission_dir')
    return f'{directory}/{name}.log{job_id}'


def _message(names: dict[str, str], state: str,
             status: Optional[int] = None) -> str:
    task = _variable(names, 'array_idx_var')
    stamp = datetime.now().replace(microsecond=0)
    return str(LogEvent(stamp, state, task, socket.gethostname(), status))


def create_start_msg(var_names: dict[str, str]) -> str:
    """Format the start record for the current task."""
    return _message(var_names, 'started')


def create_end_msg(exit_code: int, var_names: dict[str, str]) -> str:
    """Format a completion or failure record."""
    state = 'completed' if exit_code == 0 else 'failed'
    return _message(var_names, state, exit_code)


def run(options: Namespace) -> int:
    """Append one complete record while holding the log file lock."""
    if options.state == 'end' and options.exit is None:
        raise UsageError('--state end requires --exit')
    names = Configuration(options.conf).variables(
        'array_idx_var', 'job_name_var', 'job_id_var', 'submission_dir'
    )
    if options.state == 'start':
        message = create_start_msg(names)
    else:
        message = create_end_msg(options.exit, names)
    with open(get_log_name(names), 'a') as log_file:
        fcntl.lockf(log_file, fcntl.LOCK_EX)
        log_file.write(message + os.linesep)
        log_file.flush()
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Record one task event."""
    return run_cli(create_parser(), run, argv)


if __name__ == '__main__':
    raise SystemExit(main())
