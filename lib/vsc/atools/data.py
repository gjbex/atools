"""One-based CSV task selection shared by aenv and arange."""

import csv
from pathlib import Path
from typing import TextIO

from vsc.atools.utils import EndOfFileError, FilePath, SnifferError

DEFAULT_SNIFF = 1024


def _reader(source: TextIO, sniff: int, no_sniffer: bool) -> csv.DictReader:
    """Detect the dialect once and rewind before reading the header."""
    if no_sniffer:
        return csv.DictReader(source, restkey='rest')
    try:
        dialect = csv.Sniffer().sniff(source.read(sniff))
    except csv.Error as error:
        raise SnifferError(error) from error
    source.seek(0)
    return csv.DictReader(source, restkey='rest', dialect=dialect)


def count_rows(filename: FilePath, sniff: int = DEFAULT_SNIFF,
               no_sniffer: bool = False) -> int:
    """Count CSV records, excluding the header and blank lines."""
    with Path(filename).open() as source:
        return sum(1 for _ in _reader(source, sniff, no_sniffer))


def read_row(filename: FilePath, task_id: int, sniff: int = DEFAULT_SNIFF,
             no_sniffer: bool = False) -> dict[str, str]:
    """Close the file as soon as the requested data record has been read."""
    with Path(filename).open() as source:
        rows = _reader(source, sniff, no_sniffer)
        number = 0
        for number, row in enumerate(rows, start=1):
            if number == task_id:
                return row
    raise EndOfFileError(task_id, number)
