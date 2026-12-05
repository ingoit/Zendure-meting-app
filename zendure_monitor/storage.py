import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    v_l1 REAL,
    v_l2 REAL,
    v_l3 REAL,
    p_l1 REAL,
    p_l2 REAL,
    p_l3 REAL,
    p_total REAL,
    freq REAL,
    soc REAL,
    batt_power REAL,
    solar_power REAL,
    grid_power REAL
);
CREATE INDEX IF NOT EXISTS idx_measurements_ts ON measurements(ts);
"""

COLUMNS = [
    "ts", "v_l1", "v_l2", "v_l3",
    "p_l1", "p_l2", "p_l3", "p_total", "freq",
    "soc", "batt_power", "solar_power", "grid_power",
]


class Storage:
    def __init__(self, path):
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    def insert(self, row):
        placeholders = ",".join("?" for _ in COLUMNS)
        values = [row.get(column) for column in COLUMNS]
        with self.lock:
            self.conn.execute(
                f"INSERT INTO measurements ({','.join(COLUMNS)}) VALUES ({placeholders})",
                values,
            )
            self.conn.commit()

    def latest(self):
        with self.lock:
            cursor = self.conn.execute(
                "SELECT * FROM measurements ORDER BY ts DESC LIMIT 1"
            )
            row = cursor.fetchone()
        return dict(row) if row else None

    def history(self, since_ts):
        with self.lock:
            cursor = self.conn.execute(
                "SELECT * FROM measurements WHERE ts >= ? ORDER BY ts ASC",
                (since_ts,),
            )
            return [dict(row) for row in cursor.fetchall()]

    def cleanup(self, max_age_seconds):
        cutoff = int(time.time()) - max_age_seconds
        with self.lock:
            self.conn.execute("DELETE FROM measurements WHERE ts < ?", (cutoff,))
            self.conn.commit()
