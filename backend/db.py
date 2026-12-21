"""The database: one small SQLite file, no server needed."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime

from .config import DB_FILE

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, uid TEXT UNIQUE NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL,
  area TEXT NOT NULL DEFAULT 'All areas', pw TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
  prefs TEXT NOT NULL DEFAULT '{}', last_seen TEXT);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, expires TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS findings(
  id INTEGER PRIMARY KEY, title TEXT NOT NULL, sci TEXT, kind TEXT NOT NULL DEFAULT 'waiting', sure REAL,
  place TEXT, lat REAL, lon REAL, taken_at TEXT, habitat TEXT, note TEXT,
  photo TEXT, sound TEXT, spectro TEXT, photo_sha TEXT, sound_sha TEXT, seconds REAL,
  group_name TEXT, about TEXT, heard INTEGER, rare INTEGER NOT NULL DEFAULT 0,
  reasons TEXT NOT NULL DEFAULT '[]', names TEXT NOT NULL DEFAULT '[]', boxes TEXT NOT NULL DEFAULT '[]',
  priority TEXT NOT NULL DEFAULT '{}', spot TEXT, steps TEXT NOT NULL DEFAULT '[]', quality TEXT NOT NULL DEFAULT '{}',
  label TEXT, source TEXT NOT NULL DEFAULT 'upload', sample INTEGER NOT NULL DEFAULT 0,
  sent INTEGER NOT NULL DEFAULT 0, review TEXT, added_by INTEGER, created TEXT NOT NULL,
  fp256 TEXT, fp3 TEXT, tx TEXT, locked_at TEXT);
CREATE INDEX IF NOT EXISTS by_kind ON findings(kind);
CREATE INDEX IF NOT EXISTS by_photo ON findings(photo_sha);
CREATE INDEX IF NOT EXISTS by_sound ON findings(sound_sha);
CREATE TABLE IF NOT EXISTS alerts(
  id INTEGER PRIMARY KEY, icon TEXT, title TEXT, body TEXT, href TEXT, admin_only INTEGER DEFAULT 0,
  sample INTEGER DEFAULT 0, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cleaned(id INTEGER PRIMARY KEY, what TEXT NOT NULL, detail TEXT, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS seen(finding_id INTEGER PRIMARY KEY, data TEXT NOT NULL, photo BLOB, sound BLOB, back BLOB);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
JSON_COLUMNS = ("reasons", "names", "boxes", "priority", "spot", "steps", "quality", "review", "path", "told")


def now():
    return datetime.now().replace(microsecond=0).isoformat()


@contextmanager
def connect():
    con = sqlite3.connect(DB_FILE, timeout=20)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


def start():
    with connect() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)
        have = {r["name"] for r in con.execute("PRAGMA table_info(findings)")}
        for column in ("path", "told"):              # added later: the Polygon path, and the explanation in words
            if column not in have:
                con.execute(f"ALTER TABLE findings ADD COLUMN {column} TEXT")


def unpack(row):
    """A finding from the database, with its JSON parts opened."""
    out = dict(row)
    for key in JSON_COLUMNS:
        if key in out:
            out[key] = json.loads(out[key]) if out[key] else None
    return out


def insert(con, table, **values):
    for key, value in values.items():
        if isinstance(value, (dict, list)):
            values[key] = json.dumps(value, ensure_ascii=False)
    names = ",".join(values)                      # names come from our own code, never from users
    marks = ",".join("?" * len(values))
    return con.execute(f"INSERT INTO {table}({names}) VALUES({marks})", list(values.values())).lastrowid


def update(con, table, row_id, **values):
    for key, value in values.items():
        if isinstance(value, (dict, list)):
            values[key] = json.dumps(value, ensure_ascii=False)
    sets = ",".join(f"{key}=?" for key in values)
    con.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*values.values(), row_id])


def setting(con, key, default=None):
    row = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def set_setting(con, key, value):
    con.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value)))


def alert(con, icon, title, body, href, admin_only=0, sample=0, created=None):
    insert(con, "alerts", icon=icon, title=title, body=body, href=href, admin_only=admin_only,
           sample=sample, created=created or now())
