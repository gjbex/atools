'''Module with some useful shell related functions'''

import os
import re

from vsc.atools.utils import ArrayToolsError


class UnknownShellError(Exception):
    '''Exception denoting an unknow shell has been specified'''

    def __init__(self, shell):
        super(UnknownShellError, self).__init__()
        self._shell = shell
        self.errno = 2

    def __str__(self):
        return 'unknown shell: {0}'.format(self._shell)


class InvalidVariableError(ArrayToolsError):
    """A CSV column cannot be exported as a shell variable."""

    errno = 2

    def __init__(self, message):
        super().__init__()
        self.message = message

    def __str__(self):
        return self.message


def _validate_variable(var, value):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', var):
        raise InvalidVariableError(f'invalid shell variable name {var!r}')
    if not isinstance(value, str) or '\0' in value:
        raise InvalidVariableError(f'invalid value for {var}')


def create_bash_var_def(var, value):
    '''given a name and a value, create bash export statement'''
    _validate_variable(var, value)
    literal = re.sub(r'([\\$`"])', r'\\\1', value)
    return f'export {var}="{literal}"'


def create_csh_var_def(var, value):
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


def get_shells():
    return list(formatters.keys())


def create_var_defs(row, shell):
    '''given a dict-like object, row, create shell variable definition
     statements'''
    try:
        formatter = formatters[shell]
    except KeyError:
        raise UnknownShellError(shell)
    def_strs = []
    for variable in row:
        def_strs.append(formatter(variable, row[variable]))
    return os.linesep.join(def_strs)


def create_var_def(var, value, shell):
    '''given a name and a value, create shell definition statement'''
    try:
        return formatters[shell](var, value)
    except KeyError:
        raise UnknownShellError(shell)
