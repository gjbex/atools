'''Module containing utilities to deal with configuration files'''

from configparser import ConfigParser, Error

from vsc.atools.utils import ArrayToolsError


class ConfigFileError(ArrayToolsError):
    '''Exception to signify a problem iwth the configuration file'''

    def __init__(self, message):
        super().__init__()
        self._message = message
        self.errno = 51

    def __str__(self):
        return 'config file error: {0}'.format(self._message)


def _read_config(config_filename):
    """Read a required configuration file, reporting missing files by name."""
    config_parser = ConfigParser()
    try:
        with open(config_filename) as source:
            config_parser.read_file(source)
    except (OSError, Error) as error:
        raise ConfigFileError(str(error)) from error
    if 'global' not in config_parser:
        raise ConfigFileError(f'{config_filename} has no [global] section')
    return config_parser


def get_default_shell(config_filename):
    '''returns the default shell specified in the configuration file'''
    return _read_config(config_filename)['global'].get('shell')


def get_var_config(config_filename):
    '''returns a dictionary with the relevant shell variable names for
    for the selected batch system'''
    config_parser = _read_config(config_filename)
    try:
        batch_system = config_parser['global']['batch_system']
        return dict(config_parser.items(batch_system))
    except (Error, KeyError) as error:
        raise ConfigFileError(str(error)) from error


def get_mode_config(config_filename, mode=None):
    '''Retrieve the empty and reduce script for the given mode, or for
    the default if none is given'''
    config_parser = _read_config(config_filename)
    try:
        if not mode:
            mode = config_parser['global'].get('mode')
        empty_script = config_parser[mode].get('empty')
        reduce_script = config_parser[mode].get('reduce')
        return empty_script, reduce_script
    except KeyError as error:
        raise ConfigFileError(str(error))
