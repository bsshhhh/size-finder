"""실측표를 로컬 SQLite에 저장해 같은 상품을 다시 요청하지 않는다."""
import json
import sqlite3
import time
from pathlib import Path

TTL = 7 * 24 * 3600


class Cache:
    def __init__(self, path: str | Path = "cache.sqlite3"):
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS sizes (key TEXT PRIMARY KEY, data TEXT, ts REAL)")

    def get(self, key: str):
        row = self.db.execute("SELECT data, ts FROM sizes WHERE key=?", (key,)).fetchone()
        if row and time.time() - row[1] < TTL:
            return json.loads(row[0])
        return None

    def put(self, key: str, value):
        self.db.execute("INSERT OR REPLACE INTO sizes VALUES (?,?,?)", (key, json.dumps(value, ensure_ascii=False), time.time()))
        self.db.commit()
