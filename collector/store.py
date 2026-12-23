"""SQLite persistence: runs, records, anomalies."""
import json
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    job TEXT NOT NULL,
    started REAL NOT NULL,
    finished REAL,
    status TEXT,              -- ok | failed | invalid | skipped
    attempts INTEGER,
    record_count INTEGER,
    errors TEXT               -- JSON list
);
CREATE TABLE IF NOT EXISTS records (
    run_id INTEGER NOT NULL REFERENCES runs(id),
    job TEXT NOT NULL,
    key TEXT,
    payload TEXT NOT NULL,
    valid INTEGER NOT NULL,
    issues TEXT
);
CREATE INDEX IF NOT EXISTS ix_records_job_key ON records(job, key);
CREATE TABLE IF NOT EXISTS anomalies (
    run_id INTEGER NOT NULL REFERENCES runs(id),
    job TEXT NOT NULL,
    key TEXT,
    kind TEXT NOT NULL,
    detail TEXT,
    severity TEXT,
    created REAL NOT NULL
);
"""


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def start_run(self, job):
        cur = self.db.execute("INSERT INTO runs(job, started) VALUES (?, ?)", (job, time.time()))
        self.db.commit()
        return cur.lastrowid

    def finish_run(self, run_id, status, attempts, record_count, errors):
        self.db.execute(
            "UPDATE runs SET finished=?, status=?, attempts=?, record_count=?, errors=? WHERE id=?",
            (time.time(), status, attempts, record_count, json.dumps(errors), run_id),
        )
        self.db.commit()

    def save_records(self, run_id, job, key_field, records, issues):
        rows = []
        for rec, iss in zip(records, issues):
            key = str(rec.get(key_field)) if key_field and isinstance(rec, dict) else None
            rows.append((run_id, job, key, json.dumps(rec), int(not iss), json.dumps(iss) if iss else None))
        self.db.executemany("INSERT INTO records VALUES (?, ?, ?, ?, ?, ?)", rows)
        self.db.commit()

    def save_anomalies(self, run_id, job, anomalies):
        now = time.time()
        self.db.executemany(
            "INSERT INTO anomalies VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(run_id, job, a["key"], a["kind"], a["detail"], a["severity"], now) for a in anomalies],
        )
        self.db.commit()

    def field_history(self, job, key, field, limit=50, before_run=None):
        rows = self.db.execute(
            "SELECT payload FROM records WHERE job=? AND key=? AND valid=1 AND run_id<? "
            "ORDER BY run_id DESC LIMIT ?",
            (job, key, before_run if before_run is not None else 2 ** 62, limit),
        ).fetchall()
        out = []
        for (payload,) in rows:
            v = json.loads(payload).get(field)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out.append(v)
        return out

    def count_history(self, job, limit=50, before_run=None):
        rows = self.db.execute(
            "SELECT record_count FROM runs WHERE job=? AND status='ok' AND id<? "
            "ORDER BY id DESC LIMIT ?",
            (job, before_run if before_run is not None else 2 ** 62, limit),
        ).fetchall()
        return [r[0] for r in rows]

    def consecutive_failures(self, job):
        n = 0
        for (status,) in self.db.execute(
            "SELECT status FROM runs WHERE job=? AND status != 'skipped' ORDER BY id DESC LIMIT 100", (job,)
        ):
            if status != "failed":
                break
            n += 1
        return n

    def last_run_time(self, job):
        row = self.db.execute(
            "SELECT MAX(finished) FROM runs WHERE job=? AND status != 'skipped'", (job,)
        ).fetchone()
        return row[0]

    def summary(self, since=0):
        runs = self.db.execute(
            "SELECT job, status, COUNT(*), SUM(attempts), SUM(record_count) FROM runs "
            "WHERE started>=? GROUP BY job, status ORDER BY job, status", (since,)
        ).fetchall()
        anomalies = self.db.execute(
            "SELECT job, kind, severity, key, detail, created FROM anomalies "
            "WHERE created>=? ORDER BY created DESC LIMIT 50", (since,)
        ).fetchall()
        return runs, anomalies

    def close(self):
        self.db.close()
