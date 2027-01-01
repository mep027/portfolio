# =============================================================================
# Sonja_archive.py
#
# Remembers every video already processed, in sonja_archive.db. That is what
# makes the over-time charts possible, and it means a video is never
# transcribed or analyzed (or paid for) twice.
# =============================================================================
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

FILE = Path(__file__).resolve().parent / "sonja_archive.db"


def _open():
    db = sqlite3.connect(FILE)
    db.execute("CREATE TABLE IF NOT EXISTS videos (post_url TEXT PRIMARY KEY, saved TEXT, data TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS labels (post_url TEXT, person TEXT, label TEXT, saved TEXT, PRIMARY KEY (post_url, person))")
    db.execute("CREATE TABLE IF NOT EXISTS sample (place INTEGER PRIMARY KEY, post_url TEXT)")
    return db


def _plain(v):
    if isinstance(v, (list, dict, str, bool)) or v is None:
        return v
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float) and math.isnan(v):
        return None
    return v if isinstance(v, (int, float)) else str(v)


def save(rows):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    good = [(r["post_url"], now, json.dumps({k: _plain(v) for k, v in r.items()}, ensure_ascii=False))
            for r in rows if r.get("post_url") and not r.get("error") and isinstance(r.get("transcript"), str)]
    db = _open()
    with db:
        db.executemany("INSERT OR REPLACE INTO videos VALUES (?,?,?)", good)
    db.close()


def load():
    """{post_url: everything known about that video}"""
    if not FILE.exists():
        return {}
    db = _open()
    rows = db.execute("SELECT post_url, data FROM videos").fetchall()
    db.close()
    return {url: json.loads(data) for url, data in rows}


def table():
    return pd.DataFrame(list(load().values()))


# -----------------------------------------------------------------------------
# Labels from the "check the ad labels" page
# -----------------------------------------------------------------------------
def _run(query, *values):
    db = _open()
    with db:
        rows = db.execute(query, values).fetchall()
    db.close()
    return rows


def save_label(url, person, label):
    _run("INSERT OR REPLACE INTO labels VALUES (?,?,?,?)", url, person, label, datetime.now(timezone.utc).isoformat())


def last_label(person):
    rows = _run("SELECT post_url FROM labels WHERE person=? ORDER BY saved DESC LIMIT 1", person)
    return rows[0][0] if rows else None


def remove_label(url, person):
    _run("DELETE FROM labels WHERE post_url=? AND person=?", url, person)


def labels():
    """{person: {post_url: label}}"""
    out = {}
    for url, person, label in _run("SELECT post_url, person, label FROM labels ORDER BY saved"):
        out.setdefault(person, {})[url] = label
    return out


def sample():
    """The videos picked for labeling, in order, so everyone labels the same ones."""
    return [r[0] for r in _run("SELECT post_url FROM sample ORDER BY place")]


def save_sample(urls):
    db = _open()
    with db:
        db.execute("DELETE FROM sample")
        db.executemany("INSERT INTO sample VALUES (?,?)", list(enumerate(urls)))
    db.close()
