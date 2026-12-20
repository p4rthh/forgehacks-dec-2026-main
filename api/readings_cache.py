"""Optional disk cache for known invented demo inputs only."""

from collections.abc import Callable
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from threading import Lock

from api.formats import DocumentReading
from api.reading_service import TESTSET

CACHE_DIRECTORY = Path(__file__).resolve().parent / ".readings-cache"


def _digest(contents: bytes) -> str:
    return hashlib.sha256(contents).hexdigest()


def demo_inputs(testset: Path = TESTSET) -> frozenset[tuple[str, str]]:
    """Return hashes of explicitly invented, checked-in fixtures."""
    hashes = set()
    for group, kind in (("cases", "contract"), ("promises", "promise")):
        for metadata in (testset / group).glob("*/metadata.json"):
            record = json.loads(metadata.read_text(encoding="utf-8"))
            if record.get("invented") is not True:
                continue
            filename = record.get(f"{kind}_file")
            if not isinstance(filename, str) or Path(filename).name != filename:
                continue
            candidate = metadata.parent / filename
            if candidate.suffix.lower() == ".txt":
                contents = candidate.read_text(encoding="utf-8").strip().encode()
            elif candidate.suffix.lower() in (".png", ".jpg", ".jpeg", ".pdf"):
                contents = candidate.read_bytes()
            else:
                continue
            hashes.add((kind, _digest(contents)))
    return frozenset(hashes)


class ReadingsCache:
    def __init__(self, path: Path, model_key: str, allowed: frozenset[tuple[str, str]]) -> None:
        self.path = path
        self.model_key = model_key
        self.allowed = allowed
        self._locks = {item: Lock() for item in allowed}
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS readings (
                    kind TEXT NOT NULL, digest TEXT NOT NULL, model TEXT NOT NULL,
                    payload TEXT NOT NULL, PRIMARY KEY (kind, digest, model)
                )
            """)

    def read(
        self, kind: str, contents: bytes, load: Callable[[], DocumentReading],
    ) -> DocumentReading:
        item = (kind, _digest(contents))
        if item not in self.allowed:
            return load()
        key = (*item, self.model_key)
        with self._locks[item], closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT payload FROM readings WHERE kind = ? AND digest = ? AND model = ?", key,
            ).fetchone()
            if row is not None:
                return json.loads(row[0])
            reading = load()
            with db:
                db.execute(
                    "INSERT OR REPLACE INTO readings VALUES (?, ?, ?, ?)",
                    (*key, json.dumps(reading, ensure_ascii=False, allow_nan=False)),
                )
            return reading
