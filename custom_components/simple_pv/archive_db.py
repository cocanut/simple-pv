"""The learning archive: a small SQLite file of its own (agreed 20 Dec 2026).

It lives in ``/config/.storage/simple_pv/archive.db``, apart from the Home
Assistant database, and is part of every backup. All methods block; call them
from the executor. Times are stored as UTC seconds, power in kW, energy in kWh.

Only changes are stored. A forecast or weather snapshot ("run") holds only the
slots or hours whose values differ from the previous snapshot of the same
source; unchanged slots keep the values of the earlier run.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .core.archive_rules import SlotRow

SCHEMA_VERSION = 1

# Category names as the diagnostic sensors show them
CATEGORIES = ("forecast", "weather", "pv", "presence", "household")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS forecast_run (
    id INTEGER PRIMARY KEY,
    issued INTEGER NOT NULL,
    source TEXT NOT NULL,
    variant TEXT NOT NULL,
    note TEXT
);
CREATE INDEX IF NOT EXISTS forecast_run_source
    ON forecast_run (source, variant, issued);
CREATE TABLE IF NOT EXISTS forecast_slot (
    run INTEGER NOT NULL REFERENCES forecast_run (id) ON DELETE CASCADE,
    slot INTEGER NOT NULL,
    p10 INTEGER,
    p50 INTEGER,
    p90 INTEGER,
    PRIMARY KEY (run, slot)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS forecast_day (
    run INTEGER NOT NULL REFERENCES forecast_run (id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    kwh REAL,
    PRIMARY KEY (run, day)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS weather_run (
    id INTEGER PRIMARY KEY,
    issued INTEGER NOT NULL,
    source TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS weather_hour (
    run INTEGER NOT NULL REFERENCES weather_run (id) ON DELETE CASCADE,
    hour INTEGER NOT NULL,
    condition TEXT,
    {weather_columns},
    PRIMARY KEY (run, hour)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pv_actual (
    slot INTEGER PRIMARY KEY,
    pv_kw REAL,
    export_kw REAL,
    soc REAL,
    flags INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS presence_event (
    ts INTEGER NOT NULL,
    subject TEXT NOT NULL,
    kind TEXT NOT NULL,
    home INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS presence_event_ts ON presence_event (ts);
CREATE TABLE IF NOT EXISTS household (
    ts INTEGER PRIMARY KEY,
    residents INTEGER,
    guests_estimated INTEGER,
    guests_confirmed INTEGER,
    away INTEGER NOT NULL
);
"""

type Quantiles = tuple[float | None, float | None, float | None]

# Values are stored as integers in thousandths (kW -> W, % -> 0.001 %): small
# on disk, and equal values compare equal.
SCALE = 1000
# Weather values per hour and their factor to an integer
WEATHER_SCALES: dict[str, int] = {
    "temperature": 10,
    "cloud_coverage": 1,
    "precipitation": 10,
    "precipitation_probability": 1,
    "humidity": 1,
    "dew_point": 10,
    "wind_speed": 10,
    "uv_index": 10,
    "solar": 1000,
    "sunshine": 1,
    "visibility": 1,
}
_SCHEMA = _SCHEMA.replace(
    "{weather_columns}", ",\n    ".join(f"{c} INTEGER" for c in WEATHER_SCALES)
)
type WeatherRow = tuple[Any, ...]


def _int(value: float | None, scale: int = SCALE) -> int | None:
    return None if value is None else round(value * scale)


def _float(value: int | None, scale: int = SCALE) -> float | None:
    return None if value is None else value / scale


def encode_weather(values: Mapping[str, Any]) -> WeatherRow:
    """Weather values of one hour as stored: condition, then integers."""
    condition = values.get("condition")
    numbers: list[int | None] = []
    for name, scale in WEATHER_SCALES.items():
        value = values.get(name)
        if isinstance(value, int | float) and not isinstance(value, bool):
            numbers.append(round(float(value) * scale))
        else:
            numbers.append(None)
    return (condition if isinstance(condition, str) else None, *numbers)


def decode_weather(row: WeatherRow) -> dict[str, Any]:
    """Weather values of one hour from the stored row."""
    values: dict[str, Any] = {"condition": row[0]}
    for (name, scale), value in zip(WEATHER_SCALES.items(), row[1:], strict=True):
        if value is not None:
            values[name] = value / scale
    return values


def ts(value: datetime) -> int:
    """UTC seconds of a time."""
    return int(value.timestamp())


def from_ts(value: int) -> datetime:
    """Time of UTC seconds."""
    return datetime.fromtimestamp(value, UTC)


class ArchiveClosedError(RuntimeError):
    """The archive file is not open."""


class ArchiveDb:
    """Open, write and query the archive file."""

    def __init__(self, path: Path) -> None:
        """Remember the path; ``open`` creates the file."""
        self.path = path
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------ lifecycle

    def open(self) -> None:
        """Create the folder, the file and the tables."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, check_same_thread=False)
        # one file, no -wal next to it: a backup always copies a whole archive
        conn.execute("PRAGMA journal_mode=DELETE")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(_SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO meta (key, value) VALUES ('schema', ?)",
            (str(SCHEMA_VERSION),),
        )
        conn.commit()
        self._conn = conn

    def close(self) -> None:
        """Close the file."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    @property
    def conn(self) -> sqlite3.Connection:
        """The open connection."""
        if self._conn is None:
            raise ArchiveClosedError
        return self._conn

    # ---------------------------------------------------------------- meta

    def get_meta(self, key: str) -> Any:
        """Return a JSON value stored under ``key``, or None."""
        with self._lock:
            row = self.conn.execute(
                "SELECT value FROM meta WHERE key = ?", (key,)
            ).fetchone()
        return None if row is None else json.loads(row[0])

    def set_meta(self, key: str, value: Any) -> None:
        """Store a JSON value under ``key``."""
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                (key, json.dumps(value)),
            )

    # ------------------------------------------------------------- forecast

    def add_forecast_run(
        self,
        issued: datetime,
        source: str,
        variant: str,
        slots: Mapping[datetime, Quantiles],
        days: Mapping[str, float | None] | None = None,
        note: str | None = None,
    ) -> int:
        """Store one snapshot: only the changed slots and day sums."""
        with self._lock, self.conn:
            cur = self.conn.execute(
                "INSERT INTO forecast_run (issued, source, variant, note)"
                " VALUES (?, ?, ?, ?)",
                (ts(issued), source, variant, note),
            )
            run = int(cur.lastrowid or 0)
            self.conn.executemany(
                "INSERT INTO forecast_slot (run, slot, p10, p50, p90)"
                " VALUES (?, ?, ?, ?, ?)",
                [(run, ts(start), *(_int(v) for v in q)) for start, q in slots.items()],
            )
            self.conn.executemany(
                "INSERT INTO forecast_day (run, day, kwh) VALUES (?, ?, ?)",
                [(run, day, kwh) for day, kwh in (days or {}).items()],
            )
        return run

    def latest_slots(
        self, source: str, variant: str, since: datetime
    ) -> dict[datetime, Quantiles]:
        """Return the values in force per slot from ``since``; the newest run wins."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT s.slot, s.p10, s.p50, s.p90 FROM forecast_slot s"
                " JOIN forecast_run r ON r.id = s.run"
                " WHERE r.source = ? AND r.variant = ? AND s.slot >= ?"
                " ORDER BY r.issued, r.id",
                (source, variant, ts(since)),
            ).fetchall()
        return {
            from_ts(slot): (_float(p10), _float(p50), _float(p90))
            for slot, p10, p50, p90 in rows
        }

    def latest_days(self, source: str, variant: str) -> dict[str, float | None]:
        """Return the day sums in force; the newest run wins."""
        with self._lock:
            rows = self.conn.execute(
                "SELECT d.day, d.kwh FROM forecast_day d"
                " JOIN forecast_run r ON r.id = d.run"
                " WHERE r.source = ? AND r.variant = ?"
                " ORDER BY r.issued, r.id",
                (source, variant),
            ).fetchall()
        return dict(rows)

    def forecast_at_lead(
        self, source: str, variant: str, slot: datetime, issued_before: datetime
    ) -> Quantiles | None:
        """Return the forecast for ``slot`` as it was known at ``issued_before``.

        Example: the forecast for 21 Dec 12:00 with 24 h lead time is the value
        of the newest run issued up to 20 Dec 12:00 that held that slot.
        """
        with self._lock:
            row = self.conn.execute(
                "SELECT s.p10, s.p50, s.p90 FROM forecast_slot s"
                " JOIN forecast_run r ON r.id = s.run"
                " WHERE r.source = ? AND r.variant = ? AND s.slot = ?"
                " AND r.issued <= ? ORDER BY r.issued DESC, r.id DESC LIMIT 1",
                (source, variant, ts(slot), ts(issued_before)),
            ).fetchone()
        return None if row is None else (_float(row[0]), _float(row[1]), _float(row[2]))

    # -------------------------------------------------------------- weather

    def add_weather_run(
        self, issued: datetime, source: str, hours: Mapping[datetime, WeatherRow]
    ) -> int:
        """Store one weather forecast: only the changed hours."""
        with self._lock, self.conn:
            cur = self.conn.execute(
                "INSERT INTO weather_run (issued, source) VALUES (?, ?)",
                (ts(issued), source),
            )
            run = int(cur.lastrowid or 0)
            columns = ", ".join(["condition", *WEATHER_SCALES])
            marks = ", ".join("?" * (len(WEATHER_SCALES) + 3))
            self.conn.executemany(
                f"INSERT INTO weather_hour (run, hour, {columns}) VALUES ({marks})",
                [(run, ts(hour), *row) for hour, row in hours.items()],
            )
        return run

    def latest_weather(
        self, source: str, since: datetime
    ) -> dict[datetime, WeatherRow]:
        """Return the stored weather rows in force per hour from ``since``."""
        columns = ", ".join(f"h.{c}" for c in ["condition", *WEATHER_SCALES])
        with self._lock:
            rows = self.conn.execute(
                f"SELECT h.hour, {columns} FROM weather_hour h"
                " JOIN weather_run r ON r.id = h.run"
                " WHERE r.source = ? AND h.hour >= ? ORDER BY r.issued, r.id",
                (source, ts(since)),
            ).fetchall()
        return {from_ts(row[0]): tuple(row[1:]) for row in rows}

    # ----------------------------------------------------------- PV, people

    def add_pv_slot(self, row: SlotRow) -> None:
        """Store the measured means and flags of one 30-minute slot."""
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO pv_actual"
                " (slot, pv_kw, export_kw, soc, flags) VALUES (?, ?, ?, ?, ?)",
                (ts(row.start), row.pv_kw, row.export_kw, row.soc, int(row.flags)),
            )

    def add_presence(self, events: Iterable[tuple[datetime, str, str, bool]]) -> None:
        """Store arrivals and departures: (time, subject hash, kind, home)."""
        rows = [(ts(t), subject, kind, int(home)) for t, subject, kind, home in events]
        if not rows:
            return
        with self._lock, self.conn:
            self.conn.executemany(
                "INSERT INTO presence_event (ts, subject, kind, home)"
                " VALUES (?, ?, ?, ?)",
                rows,
            )

    def add_household(
        self,
        when: datetime,
        residents: int | None,
        estimated: int,
        confirmed: int | None,
        away: bool,
    ) -> None:
        """Store a change of the household counts."""
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO household"
                " (ts, residents, guests_estimated, guests_confirmed, away)"
                " VALUES (?, ?, ?, ?, ?)",
                (ts(when), residents, estimated, confirmed, int(away)),
            )

    # ------------------------------------------------------------ upkeep

    def purge(self, before: datetime) -> None:
        """Delete everything older than ``before`` (retention)."""
        limit = ts(before)
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM forecast_run WHERE issued < ?", (limit,))
            self.conn.execute("DELETE FROM weather_run WHERE issued < ?", (limit,))
            self.conn.execute("DELETE FROM pv_actual WHERE slot < ?", (limit,))
            self.conn.execute("DELETE FROM presence_event WHERE ts < ?", (limit,))
            self.conn.execute("DELETE FROM household WHERE ts < ?", (limit,))
        with self._lock:
            self.conn.execute("VACUUM")

    def stats(self) -> dict[str, Any]:
        """Entries, oldest and newest time per category, and the file size."""
        queries = {
            "forecast": "SELECT COUNT(*), MIN(issued), MAX(issued) FROM forecast_run",
            "weather": "SELECT COUNT(*), MIN(issued), MAX(issued) FROM weather_run",
            "pv": "SELECT COUNT(*), MIN(slot), MAX(slot) FROM pv_actual",
            "presence": "SELECT COUNT(*), MIN(ts), MAX(ts) FROM presence_event",
            "household": "SELECT COUNT(*), MIN(ts), MAX(ts) FROM household",
        }
        result: dict[str, Any] = {}
        with self._lock:
            for category, sql in queries.items():
                count, oldest, newest = self.conn.execute(sql).fetchone()
                result[category] = {
                    "entries": int(count),
                    "oldest": None if oldest is None else from_ts(oldest),
                    "newest": None if newest is None else from_ts(newest),
                }
        result["size_mb"] = round(self.path.stat().st_size / 1_000_000, 3)
        return result
