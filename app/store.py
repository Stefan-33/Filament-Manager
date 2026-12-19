"""SQLite-Speicher fuer Spulwerk.

Spulen, Drucke und Wartung liegen als JSON-Dokumente in einer Tabelle,
genau so, wie die Oberflaeche sie kennt. Jede Aenderung erhoeht eine
Revisionsnummer, damit offene Browserfenster merken, dass sie neu laden muessen.
"""

import json
import os
import shutil
import sqlite3
import threading
import time
from datetime import date

COLLECTIONS = ("spools", "prints", "maint")
DEFAULT_SET = {
    "printer": "Kobra X + Kobra 3 V2",
    "slots": ["", "", "", "", ""],
    "cur": "€",
    "lowAt": 150,
    "hoursBase": 0,
}


class Store:
    def __init__(self, path):
        self.path = path
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS docs (coll TEXT, id TEXT, body TEXT, PRIMARY KEY (coll, id))")
        self.db.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT)")
        self.db.commit()

    # ---- Revision -------------------------------------------------------
    def rev(self):
        return int(self.kv_get("rev", 0))

    def _bump(self):
        self.db.execute("INSERT INTO kv VALUES ('rev', '1') ON CONFLICT(k) DO UPDATE SET v = CAST(v AS INTEGER) + 1")

    # ---- Dokumente ------------------------------------------------------
    def all(self, coll):
        with self.lock:
            rows = self.db.execute("SELECT id, body FROM docs WHERE coll = ?", (coll,)).fetchall()
        return {i: json.loads(b) for i, b in rows}

    def get(self, coll, doc_id):
        with self.lock:
            row = self.db.execute("SELECT body FROM docs WHERE coll = ? AND id = ?", (coll, doc_id)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, coll, doc):
        if coll not in COLLECTIONS or not doc.get("id"):
            raise ValueError("ungueltiges Dokument")
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO docs VALUES (?, ?, ?)",
                            (coll, str(doc["id"]), json.dumps(doc, ensure_ascii=False)))
            self._bump()
            self.db.commit()

    def delete(self, coll, doc_id):
        with self.lock:
            self.db.execute("DELETE FROM docs WHERE coll = ? AND id = ?", (coll, doc_id))
            self._bump()
            self.db.commit()

    # ---- Einstellungen und Sonstiges -----------------------------------
    def kv_get(self, key, default=None):
        with self.lock:
            row = self.db.execute("SELECT v FROM kv WHERE k = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def kv_set(self, key, value, bump=False):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO kv VALUES (?, ?)", (key, json.dumps(value, ensure_ascii=False)))
            if bump:
                self._bump()
            self.db.commit()

    def settings(self):
        s = dict(DEFAULT_SET)
        s.update(self.kv_get("set", {}) or {})
        slots = list(s.get("slots") or [])
        s["slots"] = (slots + [""] * 5)[:5]
        return s

    def save_settings(self, s):
        self.kv_set("set", s, bump=True)

    def book(self, print_doc, deltas):
        """Druck speichern und Gramm in einem Schritt von den Spulen abziehen."""
        with self.lock:
            for sid, grams in deltas.items():
                sp = self.get("spools", sid)
                if sp is None:
                    continue
                rest = float(sp.get("rest") or 0) - grams
                sp["rest"] = max(0.0, round(rest, 1))
                self.db.execute("INSERT OR REPLACE INTO docs VALUES ('spools', ?, ?)",
                                (sid, json.dumps(sp, ensure_ascii=False)))
            self.db.execute("INSERT OR REPLACE INTO docs VALUES ('prints', ?, ?)",
                            (print_doc["id"], json.dumps(print_doc, ensure_ascii=False)))
            self._bump()
            self.db.commit()

    def state(self):
        return {c: self.all(c) for c in COLLECTIONS} | {"set": self.settings(), "rev": self.rev()}

    # ---- Sicherung ------------------------------------------------------
    def daily_backup(self, keep=30):
        folder = os.path.join(os.path.dirname(self.path), "backups")
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, f"spulwerk-{date.today().isoformat()}.db")
        if not os.path.exists(target):
            with self.lock:
                dst = sqlite3.connect(target)
                self.db.backup(dst)
                dst.close()
        old = sorted(f for f in os.listdir(folder) if f.startswith("spulwerk-") and f.endswith(".db"))
        for f in old[:-keep]:
            try:
                os.remove(os.path.join(folder, f))
            except OSError:
                pass
        return target


def now():
    return int(time.time())


__all__ = ["Store", "COLLECTIONS", "now", "shutil"]
