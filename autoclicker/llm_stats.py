"""Lokale Summen für Studio und Hauptprozess, ohne Bilder, Prompts oder Antworttexte."""

import logging
import sqlite3
import threading
from contextlib import closing
from pathlib import Path

DB = Path("logs/llm-stats.sqlite3")
_FIELDS = ("requests", "ms", "errors", "timeouts", "tokens", "reported",
           "checks", "recognized", "image_hits", "warmups")
logger = logging.getLogger("autoclicker")
# Die eigenen Threads stellen sich an. Nur mit der Wartefrist von SQLite gingen auf einer
# langsamen Platte 2 bis 4 von 20 gleichzeitigen Aufrufen verloren (CI, 29.12.2026).
_write_lock = threading.Lock()


def _add(provider, model, **values):
    # Ein atomarer Zähler je Modell. Auch parallele Studio- und Worker-Aufrufe
    # dürfen die Werte des anderen Prozesses nicht überschreiben.
    fields = ", ".join(_FIELDS)
    columns = ", ".join(f"{key} REAL NOT NULL" for key in _FIELDS)
    updates = ", ".join(f"{key} = {key} + excluded.{key}" for key in _FIELDS)
    args = [provider, model or "", *(values.get(key, 0) for key in _FIELDS)]
    try:
        DB.parent.mkdir(exist_ok=True)
        with _write_lock, closing(sqlite3.connect(DB, timeout=0.4)) as db, db:
            db.execute(f"CREATE TABLE IF NOT EXISTS totals (provider TEXT, model TEXT, {columns}, "
                       "PRIMARY KEY(provider, model))")
            db.execute(f"INSERT INTO totals (provider, model, {fields}) "
                       f"VALUES ({','.join('?' for _ in args)}) "
                       f"ON CONFLICT(provider, model) DO UPDATE SET {updates}", args)
    except (sqlite3.Error, OSError) as exc:
        logger.debug("LLM-Statistik nicht geschrieben: %s", exc)


def request(provider, model, ms, response=None, *, timeout=False, warmup=False):
    """Auch Zeitüberschreitungen zählen. Fehlende Tokenangaben bleiben unbekannt."""
    data = response if isinstance(response, dict) else {}
    usage = data.get("usage") or {}
    tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
    if provider == "ollama" and "eval_count" in data:
        counts = (data.get("prompt_eval_count", 0), data["eval_count"])
        if all(isinstance(n, int) for n in counts):
            tokens = sum(counts)
    known = isinstance(tokens, int) and 0 <= tokens < 2**63
    _add(provider, model, requests=1, ms=ms, errors=int(response is None),
         timeouts=int(timeout), tokens=tokens if known else 0, reported=int(known),
         warmups=int(warmup))


def detection(provider, model, found, *, reference=False):
    """Die Art-Frage ist keine zweite Erkennung. Ein Vorschlag ist kein Beleg für Richtigkeit."""
    _add(provider, model, checks=1, recognized=int(bool(found)), image_hits=int(reference))


def read(provider, model):
    values = dict.fromkeys(_FIELDS, 0)
    try:
        if DB.is_file():
            with closing(sqlite3.connect(DB, timeout=0.4)) as db:
                row = db.execute(f"SELECT {', '.join(_FIELDS)} FROM totals WHERE provider=? AND model=?",
                                 (provider, model or "")).fetchone()
                if row:
                    values.update(zip(_FIELDS, row))
    except (OSError, sqlite3.Error):
        return {"error": "Die LLM-Statistik ist gerade nicht lesbar."}
    requests, checks = values["requests"], values["checks"]
    return dict({k: int(v) for k, v in values.items()}, model=model, provider=provider,
                average_ms=round(values["ms"] / requests) if requests else None,
                rate=round(100 * values["recognized"] / checks, 1) if checks else None)
