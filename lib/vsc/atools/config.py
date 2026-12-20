"""Read atools configuration and report errors with the source path."""

from configparser import ConfigParser, Error
from pathlib import Path
from typing import Optional

from vsc.atools.utils import ArrayToolsError, FilePath


class ConfigFileError(ArrayToolsError):
    """An unreadable or invalid configuration file."""

    errno = 51

    def __init__(self, message: str) -> None:
        super().__init__(f'config file error: {message}')


def _read_config(config_filename: FilePath) -> ConfigParser:
    parser = ConfigParser()
    try:
        with Path(config_filename).open() as source:
            parser.read_file(source)
    except (OSError, Error) as error:
        raise ConfigFileError(str(error)) from error
    if 'global' not in parser:
        raise ConfigFileError(f'{config_filename} has no [global] section')
    return parser


def get_default_shell(config_filename: FilePath) -> Optional[str]:
    """Return the default shell, if configured."""
    parser = _read_config(config_filename)
    try:
        return parser['global'].get('shell')
    except Error as error:
        raise ConfigFileError(str(error)) from error


def get_var_config(config_filename: FilePath) -> dict[str, str]:
    """Return environment variable names for the selected scheduler."""
    parser = _read_config(config_filename)
    try:
        batch_system = parser['global']['batch_system']
        return dict(parser.items(batch_system))
    except (Error, KeyError) as error:
        raise ConfigFileError(str(error)) from error


def get_mode_config(config_filename: FilePath,
                    mode: Optional[str] = None) -> tuple[str, str]:
    """Return the initializer and reducer for the selected or default mode."""
    parser = _read_config(config_filename)
    try:
        section = parser[mode or parser['global']['mode']]
        return section['empty'], section['reduce']
    except (Error, KeyError) as error:
        raise ConfigFileError(str(error)) from error
