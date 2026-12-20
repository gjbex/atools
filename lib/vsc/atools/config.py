"""Read atools configuration and report errors with the source path."""

from configparser import ConfigParser, Error
from pathlib import Path
from typing import Optional

from vsc.atools.utils import ArrayToolsError, FilePath
from vsc.shell import get_shells

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG = ROOT / 'conf' / 'atools.conf'
DEFAULT_TEMPLATE = ROOT / 'tmpls' / 'job_script.tmpl'
BIN_DIR = ROOT / 'bin'
REDUCE_DIR = ROOT / 'reduce'


class ConfigFileError(ArrayToolsError):
    """An unreadable or invalid configuration file."""

    errno = 51

    def __init__(self, message: str) -> None:
        super().__init__(f'config file error: {message}')


class Configuration:
    """Read one configuration per command and validate settings as needed."""

    def __init__(self, filename: Optional[FilePath] = None) -> None:
        self.path = Path(filename) if filename is not None else DEFAULT_CONFIG
        self._parser = ConfigParser()
        try:
            with self.path.open() as source:
                self._parser.read_file(source)
        except (OSError, Error, UnicodeError) as error:
            raise ConfigFileError(str(error)) from error
        if 'global' not in self._parser:
            raise ConfigFileError(f'{self.path} has no [global] section')

    def _setting(self, section: str, key: str) -> str:
        try:
            value = self._parser.get(section, key)
        except Error as error:
            raise ConfigFileError(f'{self.path}: {error}') from error
        if not value:
            raise ConfigFileError(f'{self.path}: empty [{section}] {key}')
        return value

    def default_shell(self) -> Optional[str]:
        """Older site configurations may omit the shell setting."""
        if not self._parser.has_option('global', 'shell'):
            return None
        return self._setting('global', 'shell')

    def shell(self, override: Optional[str] = None) -> str:
        """Prefer the command line, then the site setting, then Bash."""
        shell = override or self.default_shell() or 'bash'
        if shell not in get_shells():
            raise ConfigFileError(f'{self.path}: unknown shell {shell!r}')
        return shell

    def variables(self, *required: str) -> dict[str, str]:
        """Validate only the scheduler keys used by this operation."""
        scheduler = self._setting('global', 'batch_system')
        try:
            names = dict(self._parser.items(scheduler))
        except Error as error:
            raise ConfigFileError(f'{self.path}: {error}') from error
        for key in required:
            if not names.get(key):
                raise ConfigFileError(
                    f'{self.path}: missing [{scheduler}] {key}'
                )
        return names

    @property
    def array_index_variable(self) -> str:
        """Return the scheduler variable naming the current array task."""
        return self.variables('array_idx_var')['array_idx_var']

    def reducers(self, mode: Optional[str] = None) -> tuple[str, str]:
        """Select reduction scripts, allowing a command-line override."""
        section = mode or self._setting('global', 'mode')
        return (self._setting(section, 'empty'),
                self._setting(section, 'reduce'))


# Keep the original single-query functions for existing library callers.
def get_default_shell(config_filename: FilePath) -> Optional[str]:
    return Configuration(config_filename).default_shell()


def get_var_config(config_filename: FilePath) -> dict[str, str]:
    return Configuration(config_filename).variables()


def get_mode_config(config_filename: FilePath,
                    mode: Optional[str] = None) -> tuple[str, str]:
    return Configuration(config_filename).reducers(mode)
