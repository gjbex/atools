"""Generate shell assignments for literal CSV values."""

import os
import re
from collections.abc import Callable, Mapping

from vsc.atools.utils import ArrayToolsError


class UnknownShellError(ArrayToolsError):
    """An unsupported shell was requested."""

    errno = 2

    def __init__(self, shell: str) -> None:
        super().__init__(f"unknown shell: {shell}")


class InvalidVariableError(ArrayToolsError):
    """A CSV column cannot be exported as a shell variable."""

    errno = 2


def _validate_variable(var: str, value: str) -> None:
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', var):
        raise InvalidVariableError(f'invalid shell variable name {var!r}')
    if not isinstance(value, str) or '\0' in value:
        raise InvalidVariableError(f'invalid value for {var}')


def create_bash_var_def(var: str, value: str) -> str:
    '''given a name and a value, create bash export statement'''
    _validate_variable(var, value)
    literal = re.sub(r'([\\$`"])', r'\\\1', value)
    return f'export {var}="{literal}"'


def create_csh_var_def(var: str, value: str) -> str:
    '''given a name and a value, create csh setenv statement'''
    _validate_variable(var, value)
    if not any(char in value for char in '\\$`"!\n'):
        return f'setenv {var} "{value}"'
    # C shells expand history even inside single quotes.
    literal = value.replace("'", "'\\''").replace('!', '\\!')
    literal = literal.replace('\n', '\\\n')
    return f"setenv {var} '{literal}'"


formatters = {
    'bash': create_bash_var_def,
    'sh': create_bash_var_def,
    'tcsh': create_csh_var_def,
    'csh': create_csh_var_def,
}


def get_shells() -> list[str]:
    """List supported shell names."""
    return list(formatters)


def _formatter(shell: str) -> Callable[[str, str], str]:
    try:
        return formatters[shell]
    except KeyError as error:
        raise UnknownShellError(shell) from error


def create_var_defs(row: Mapping[str, str], shell: str) -> str:
    """Format the assignments in CSV column order."""
    formatter = _formatter(shell)
    return os.linesep.join(formatter(k, v) for k, v in row.items())


def create_var_def(var: str, value: str, shell: str) -> str:
    """Format one assignment for the selected shell."""
    return _formatter(shell)(var, value)
