"""SQLite-backed task timing statistics used by aload."""

import sqlite3
from pathlib import Path
from types import TracebackType
from typing import Optional, Union

from vsc.atools.log_parser import LogParser
from vsc.atools.utils import ArrayToolsError, FilePath


class DuplicateTaskError(ArrayToolsError):
    """The statistics database supports only one attempt per task."""

    errno = 33

    def __init__(self, item_id: int, filename: FilePath) -> None:
        self.item_id = item_id
        self.filename = filename
        super().__init__(
            f'{filename}: duplicate entry for task {item_id}. '
            'Analyze each attempt in a separate database.'
        )


class LogAnalyzer:
    """Import logs into SQLite. Use as a context manager or call close()."""

    def __init__(self, db_name: Optional[FilePath] = None) -> None:
        database = db_name or ':memory:'
        initialize = database == ':memory:' or not Path(database).exists()
        self._conn = sqlite3.connect(database)
        if initialize:
            try:
                self.init()
            except BaseException:
                self.close()
                raise

    def __enter__(self) -> 'LogAnalyzer':
        return self

    def __exit__(self, exc_type: Optional[type[BaseException]],
                 exc: Optional[BaseException],
                 traceback: Optional[TracebackType]) -> None:
        self.close()

    def close(self) -> None:
        """Release the database connection, including on an import failure."""
        self._conn.close()

    def init(self) -> None:
        """Create the tables used by existing persistent databases."""
        self._conn.executescript('''
            CREATE TABLE work_items (
                item_id     INTEGER    PRIMARY KEY,
                slave_id    TEXT,
                start_time  INTEGER
            );
            CREATE TABLE results (
                item_id     INTEGER    PRIMARY KEY,
                exit_code   INTEGER,
                end_time    INTEGER,
                FOREIGN KEY (item_id) REFERENCES work_items (item_id)
            );
        ''')

    def reset(self) -> None:
        """Clear both tables atomically, retaining the existing schema."""
        with self._conn:
            self._conn.execute('DELETE FROM results')
            self._conn.execute('DELETE FROM work_items')

    def parse(self, filename: FilePath) -> None:
        """Import one log atomically, retaining previously imported logs."""
        results_sql = '''
            INSERT INTO results (item_id, exit_code, end_time)
                VALUES (?, ?, strftime('%s', ?))'''
        work_items_sql = '''
            INSERT INTO work_items (item_id, slave_id, start_time)
                VALUES (?, ?, strftime('%s', ?))'''
        # SQLite's connection context manages transactions, not its lifetime.
        with self._conn:
            cursor = self._conn.cursor()
            for event in LogParser().parse(filename):
                timestamp = event.time_stamp.isoformat(sep=' ')
                value: Union[str, int, None]
                if event.type == 'started':
                    sql, value = work_items_sql, event.slave_id
                else:
                    sql, value = results_sql, event.exit_status
                try:
                    cursor.execute(sql, (event.item_id, value, timestamp))
                except sqlite3.IntegrityError as error:
                    raise DuplicateTaskError(
                        int(event.item_id), filename
                    ) from error

    def _timings(self, columns: str, exclude_failed: bool,
                 grouping: str = '') -> sqlite3.Cursor:
        """Join starts and ends using only SQL fragments defined below."""
        condition = 'WHERE e.exit_code = 0' if exclude_failed else ''
        return self._conn.execute(f'''
            SELECT {columns}
            FROM work_items AS s JOIN results AS e ON s.item_id = e.item_id
            {condition}
            {grouping}
        ''')

    def item_times(
        self, exclude_failed: bool = False
    ) -> list[tuple[int, str, int]]:
        """Return task ID, node and duration in seconds, ordered by task."""
        return self._timings(
            's.item_id, s.slave_id, e.end_time - s.start_time',
            exclude_failed, 'ORDER BY s.item_id'
        ).fetchall()

    def slave_times(
        self, exclude_failed: bool = False
    ) -> list[tuple[str, int, int]]:
        """Return node, task ID and duration in seconds, ordered by node."""
        return self._timings(
            's.slave_id, s.item_id, e.end_time - s.start_time',
            exclude_failed, 'ORDER BY s.slave_id, s.item_id'
        ).fetchall()

    def nr_slaves(self) -> tuple[int]:
        """Return the number of distinct nodes as a one-element tuple."""
        return self._conn.execute(
            'SELECT COUNT(DISTINCT slave_id) FROM work_items'
        ).fetchone()

    _STATS = '''
        COUNT(*), AVG(e.end_time - s.start_time),
        MIN(e.end_time - s.start_time), MAX(e.end_time - s.start_time),
        SUM(e.end_time - s.start_time)
    '''

    def item_stats(self, exclude_failed: bool = False) -> tuple[
        int, Optional[float], Optional[int], Optional[int], Optional[int]
    ]:
        """Return count, mean, minimum, maximum and total time in seconds."""
        return self._timings(self._STATS, exclude_failed).fetchone()

    def slave_stats(
        self, exclude_failed: bool = False
    ) -> list[tuple[str, int, float, int, int, int]]:
        """Return each node name followed by its task timing statistics."""
        return self._timings(
            's.slave_id, ' + self._STATS, exclude_failed,
            'GROUP BY s.slave_id ORDER BY s.slave_id'
        ).fetchall()
