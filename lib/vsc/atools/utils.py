"""Shared error types for the atools commands."""

from os import PathLike
from typing import Union

FilePath = Union[str, PathLike[str]]


class ArrayToolsError(Exception):
    """Base class for application errors with a command exit status."""

    errno = 1


class EndOfFileError(ArrayToolsError):
    """The requested task exceeds the number of CSV records."""

    errno = 21

    def __init__(self, data_id: int, row_nr: int) -> None:
        super().__init__(f'CSV file has {row_nr} rows, ID is {data_id}')


class EnvVarError(ArrayToolsError):
    """A required environment variable is missing."""

    errno = 22

    def __init__(self, var_name: str) -> None:
        super().__init__(f"environment variable '{var_name}' not defined")


class SnifferError(ArrayToolsError):
    """The CSV dialect could not be determined."""

    errno = 23

    def __init__(self, error: Exception) -> None:
        super().__init__(
            f'sniffer error: {error}\n'
            '  for a one-column data file, use the --no_sniffer option\n'
            '  otherwise, try a larger value for --sniff'
        )
