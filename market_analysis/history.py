"""Laufhistorie in SQLite - was die Excel-Datei beim Ueberschreiben verliert.

Excel und Chart werden weiter bei jedem Lauf ueberschrieben: sie beantworten
"was farme ich JETZT", und dafuer ist ein Stand genug. Die zweite Frage - "war das
gestern auch schon so?" - konnten sie nie beantworten, und ein Preissturz sieht in
einer Momentaufnahme genauso aus wie ein dauerhaft schlechtes Item.

Datierte Excel-Kopien waeren der naheliegende und der falsche Weg: hundert .xlsx im
Ordner beantworten keine einzige Frage, ohne dass man sie alle oeffnet. Eine
Datenbank daneben kann man abfragen, und sie kostet nichts ausser sqlite3 aus der
Standardbibliothek.

Drei Regeln tragen das Modul:

- **Nur erfolgreiche Laeufe.** Geschrieben wird am Ende in EINER Transaktion. Bricht
  der Lauf vorher ab, steht nichts in der Datenbank - ein halber Lauf sieht sonst
  wie ein Markteinbruch aus.
- **Jeder Lauf traegt Zeitpunkt, Codeversion und Config-Hash.** Ohne die beiden
  letzten vergleicht man Zahlen, die unter verschiedenen Annahmen entstanden sind,
  und haelt eine geaenderte Ersparnis fuer eine Marktbewegung.
- **Alte Details werden zu Tageswerten und verschwinden.** Die Detailzeilen sind
  das Grosse (ein paar hundert je Lauf), die Tageswerte das Kleine. Ohne das waechst
  die Datei ewig, und niemand raeumt sie je auf.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, is_dataclass
import json
import os
import sqlite3
import subprocess
from contextlib import contextmanager
from datetime import datetime, timedelta

try:
    from . import config as cfg
except ImportError:  # direkter Skriptstart
    import config as cfg  # type: ignore


# `runs.notiz` steht nur noch da, weil bestehende Datenbanken die Spalte haben: der
# Code schreibt sie nicht mehr (sie bekommt ihren Standardwert), und ein INSERT ohne
# sie geht auf alten wie auf frischen Dateien.
DAILY_SCHEMA = """
CREATE TABLE IF NOT EXISTS daily (
    tag       TEXT NOT NULL,
    item      TEXT NOT NULL,
    item_id   INTEGER,
    laeufe    INTEGER NOT NULL,
    bid       REAL, ask REAL,
    npc_preis REAL,
    kosten_h  REAL,
    gold_h    REAL,
    gold_h_real REAL,
    trank_h   REAL,
    gold_h_standard REAL,
    lager_h   REAL,
    werkzeug_h REAL,
    PRIMARY KEY (tag, item, item_id)
);
"""

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    ts            TEXT NOT NULL,
    tag           TEXT NOT NULL,
    code_version  TEXT NOT NULL,
    config_hash   TEXT NOT NULL,
    items         INTEGER NOT NULL DEFAULT 0,
    notiz         TEXT NOT NULL DEFAULT '',
    uebersicht    TEXT
);

CREATE TABLE IF NOT EXISTS items (
    run_id      INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    tag         TEXT NOT NULL,
    item        TEXT NOT NULL,
    item_id     INTEGER,
    skill       TEXT,
    bid         REAL, ask REAL, avg REAL,
    bid_vol     REAL, ask_vol REAL,
    npc_preis   REAL,
    kosten_h    REAL,
    gold_h      REAL,
    gold_h_real REAL,
    verkaufsweg TEXT,
    rang        INTEGER,
    warnungen   TEXT,
    trank_h     REAL,
    gold_h_standard REAL,
    lager_h     REAL,
    werkzeug_h  REAL
);

CREATE TABLE IF NOT EXISTS orderbook (
    run_id  INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    tag     TEXT NOT NULL,
    item_id INTEGER NOT NULL,
    item    TEXT,
    seite   TEXT NOT NULL,
    stufe   INTEGER NOT NULL,
    preis   REAL NOT NULL,
    menge   REAL NOT NULL
);

""" + DAILY_SCHEMA + """

CREATE INDEX IF NOT EXISTS idx_items_item ON items(item);
CREATE INDEX IF NOT EXISTS idx_items_tag  ON items(tag);
CREATE INDEX IF NOT EXISTS idx_ob_item    ON orderbook(item_id);
CREATE INDEX IF NOT EXISTS idx_daily_item ON daily(item);
"""

ITEM_COLUMNS = ("item", "item_id", "skill", "bid", "ask", "avg", "bid_vol", "ask_vol",
                "npc_preis", "kosten_h", "gold_h", "gold_h_real", "verkaufsweg",
                "rang", "warnungen", "trank_h", "gold_h_standard", "lager_h", "werkzeug_h")

# Spalten, die nach dem ersten Schema dazukamen: `CREATE TABLE IF NOT EXISTS` legt sie
# in einer vorhandenen Datei nicht an, `open_db` haengt sie an (s. `_add_missing`).
# Alte Zeilen tragen dort NULL - "damals nicht erfasst", keine 0.
ADDED_COLUMNS = {
    "runs": (("uebersicht", "TEXT"),),
    "items": (("trank_h", "REAL"), ("gold_h_standard", "REAL"), ("lager_h", "REAL"),
              ("werkzeug_h", "REAL")),
    "daily": (("trank_h", "REAL"), ("gold_h_standard", "REAL"), ("lager_h", "REAL"),
              ("werkzeug_h", "REAL")),
}

# Der Warnungstext einer Kette, die Zutaten kauft. Die Zusammenfassung zeigt nur
# selbst farmbare Items und erkennt die anderen an genau diesem Text - deshalb steht
# er hier und nicht in der Analyse, die ihn schreibt.
PURCHASE_WARNING = "Zutat muss gekauft werden"


# ---------------------------------------------------------------
# Identitaet eines Laufs
# ---------------------------------------------------------------

def code_version() -> str:
    """Kurzer Git-Hash, sonst ein Hash ueber die Modulzeiten.

    Ohne Git (ZIP-Download, kopierter Ordner) waere `unknown` die ehrliche, aber
    nutzlose Antwort - dann taugt der Fingerabdruck der Dateien genauso: er aendert
    sich, wenn jemand am Code dreht, und genau darum geht es.
    """
    folder = os.path.dirname(os.path.abspath(__file__))
    try:
        out = subprocess.run(["git", "-C", folder, "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    parts = []
    for name in sorted(os.listdir(folder)):
        if name.endswith(".py"):
            path = os.path.join(folder, name)
            try:
                parts.append(f"{name}:{os.path.getmtime(path):.0f}")
            except OSError:
                continue
    return "dat-" + hashlib.sha256("|".join(parts).encode()).hexdigest()[:8]


def config_hash(source=cfg) -> str:
    """Fingerabdruck der rechenrelevanten Config (CONFIG_HASH_KEYS).

    Bewusst nicht ueber die ganze Datei: Pfade, Farben und Schwellen fuer Warnungen
    aendern keine einzige Zahl. Was drin steht, entscheidet der Anwender ueber
    CONFIG_HASH_KEYS - so bleibt sichtbar, WAS als vergleichbar gilt. `source` ist
    das Objekt, dessen Attribute gelesen werden (Standard: `config`; ein Test gibt
    ein eigenes mit).
    """
    values = {name: _hashable(getattr(source, name, None)) for name in cfg.CONFIG_HASH_KEYS}
    raw = json.dumps(values, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def _hashable(value):
    """Floats runden, damit 0.6749999 und 0.675 nicht zwei Konfigurationen sind."""
    if is_dataclass(value):
        value = asdict(value)
    if isinstance(value, dict):
        return {key: _hashable(v) for key, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_hashable(v) for v in value]
    if isinstance(value, bool) or value is None:
        return value
    if isinstance(value, float):
        return round(value, 9)
    return value


# ---------------------------------------------------------------
# Verbindung
# ---------------------------------------------------------------

def open_db(path: str | None = None) -> sqlite3.Connection:
    """Datenbank oeffnen und Schema sicherstellen. `:memory:` ist erlaubt (Tests)."""
    path = path or cfg.HISTORY_PATH
    if path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        _add_missing(conn)
        _upgrade_daily_key(conn)
    return conn


def _upgrade_daily_key(conn: sqlite3.Connection) -> None:
    """Gleichnamige Produkte brauchen auch nach der Verdichtung eigene Zeilen."""
    columns = list(conn.execute("PRAGMA table_info(daily)"))
    if any(row["name"] == "item_id" and row["pk"] for row in columns):
        return
    conn.execute("ALTER TABLE daily RENAME TO daily_old")
    conn.execute(DAILY_SCHEMA)
    names = ", ".join(row["name"] for row in conn.execute("PRAGMA table_info(daily)"))
    conn.execute(f"INSERT INTO daily ({names}) SELECT {names} FROM daily_old")
    conn.execute("DROP TABLE daily_old")
    conn.execute("CREATE INDEX idx_daily_item ON daily(item)")


def _add_missing(conn: sqlite3.Connection) -> None:
    """Spalten aus `ADDED_COLUMNS` an eine Datenbank von davor anhaengen.

    Kein Umrechnen, keine Kopie: die Spalte kommt dazu, alte Zeilen bleiben NULL.
    Ohne das schlug jeder Lauf auf einer bestehenden Historie beim INSERT fehl -
    die Historie ist Beiwerk und haette das still verschluckt.
    """
    for table, columns in ADDED_COLUMNS.items():
        present = {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, kind in columns:
            if name not in present:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")


@contextmanager
def run_ctx(conn: sqlite3.Connection, timestamp: datetime | None = None, *,
            summary: list | None = None):
    """Ein Lauf als Transaktion: committet erst, wenn der Block sauber durchlaeuft.

    Genau das ist "nur erfolgreiche Laeufe uebernehmen" - keine Statusspalte, die
    jemand auswerten muesste, sondern gar kein Eintrag. Eine Ausnahme im Block rollt
    auch die schon geschriebenen Item-Zeilen zurueck.
    """
    now = timestamp or datetime.now()
    cur = conn.execute(
        "INSERT INTO runs (ts, tag, code_version, config_hash, uebersicht) VALUES (?,?,?,?,?)",
        (now.isoformat(timespec="seconds"), now.strftime("%Y-%m-%d"),
         code_version(), config_hash(),
         json.dumps(summary, ensure_ascii=False, allow_nan=False) if summary is not None else None),
    )
    run_id = cur.lastrowid
    try:
        yield run_id
    except Exception:
        conn.rollback()
        raise
    conn.execute("UPDATE runs SET items = (SELECT COUNT(*) FROM items WHERE run_id = ?) "
                 "WHERE id = ?", (run_id, run_id))
    conn.commit()


# ---------------------------------------------------------------
# Schreiben
# ---------------------------------------------------------------

def write_items(conn: sqlite3.Connection, run_id: int, lines: list) -> int:
    """Eine Zeile je Item: Preise, Volumen, NPC-Preis, Kosten, Gold/h, Weg, Rang, Warnungen.

    Die Analyse rechnet ohne Gebot oder Angebot mit 0. In der Historie steht dort
    nichts: eine 0 zoege den Tageswert herunter und saehe im Vergleich wie ein
    Preissturz aus.
    """
    if not lines:
        return 0
    tag = _day_of_run(conn, run_id)
    data = [
        (run_id, tag) + tuple(_text_value(z.get(s)) if s in ("item", "skill", "verkaufsweg", "warnungen")
                              else (_number(z.get(s)) or None) if s in ("bid", "ask")
                              else _number(z.get(s)) for s in ITEM_COLUMNS)
        for z in lines
    ]
    placeholder = ",".join("?" * (len(ITEM_COLUMNS) + 2))
    conn.executemany(
        f"INSERT INTO items (run_id, tag, {','.join(ITEM_COLUMNS)}) VALUES ({placeholder})",
        data,
    )
    return len(data)


def write_orderbook(conn: sqlite3.Connection, run_id: int, books: list,
                       top_n: int | None = None) -> int:
    """Gebots-/Angebotsstufen - nur fuer die wichtigsten Kandidaten.

    `books` ist `[{item, item_id, kauf: [(preis, menge)], verkauf: [...]}]`, bereits
    in Rangfolge. Gespeichert werden die ersten `top_n`: eine Stufe je Item und Lauf
    ist die groesste Tabelle von allen, und fuer Platz 400 der Rangliste sieht sie nie
    jemand an. Abgerufen wurden diese Buecher ohnehin schon (Sheet "Begruendung") -
    es entsteht also kein einziger zusaetzlicher Request.
    """
    limit = cfg.HISTORY_ORDERBOOK_TOP_N if top_n is None else top_n
    tag = _day_of_run(conn, run_id)
    data = []
    for book in books[:max(0, limit)]:
        for side in ("kauf", "verkauf"):
            for level, (price, amount) in enumerate(book.get(side) or [], 1):
                data.append((run_id, tag, int(book["item_id"]), _text_value(book.get("item")),
                              side, level, float(price), float(amount)))
    if data:
        conn.executemany(
            "INSERT INTO orderbook (run_id, tag, item_id, item, seite, stufe, preis, menge) "
            "VALUES (?,?,?,?,?,?,?,?)", data)
    return len(data)


# ---------------------------------------------------------------
# Aufraeumen: zusammenfassen, dann loeschen
# ---------------------------------------------------------------

def tidy_up(conn: sqlite3.Connection, today: datetime | None = None) -> dict:
    """Details verdichten und Alt-Bestand loeschen. Gibt eine Zaehlung zurueck.

    Reihenfolge ist keine Geschmacksfrage: erst zusammenfassen, dann loeschen. In der
    anderen Reihenfolge waeren die Tageswerte fuer genau die Tage leer, die man
    aufhebt - und aufgefallen waere es erst nach 90 Tagen.
    """
    today = today or datetime.now()
    limit_detail = (today - timedelta(days=cfg.HISTORY_DETAIL_DAYS)).strftime("%Y-%m-%d")
    limit_ob = (today - timedelta(days=cfg.HISTORY_ORDERBOOK_DAYS)).strftime("%Y-%m-%d")
    limit_daily = (today - timedelta(days=cfg.HISTORY_DAILY_DAYS)).strftime("%Y-%m-%d")

    condensed = condense_until(conn, limit_detail)
    gone_items = conn.execute("DELETE FROM items WHERE tag < ?", (limit_detail,)).rowcount
    gone_ob = conn.execute("DELETE FROM orderbook WHERE tag < ?", (limit_ob,)).rowcount
    gone_daily = conn.execute("DELETE FROM daily WHERE tag < ?", (limit_daily,)).rowcount
    gone_runs = _limit_runs(conn, cfg.HISTORY_RUN_LIMIT, limit_detail)
    conn.commit()
    return {"condensed": condensed, "items": gone_items, "orderbook": gone_ob,
            "daily": gone_daily, "runs": gone_runs}


def condense_until(conn: sqlite3.Connection, limit_day: str) -> int:
    """Alles vor `limit_day` zu einem Eintrag je Tag und Item zusammenfassen.

    Gemittelt wird ueber die Laeufe eines Tages; bei einem Lauf pro Tag ist das der
    Wert selbst. `INSERT OR REPLACE` macht den Durchgang wiederholbar - ein zweiter
    Aufruf schreibt dieselben Zahlen noch einmal, statt sie zu verdoppeln.
    """
    cur = conn.execute("""
        INSERT OR REPLACE INTO daily
            (tag, item, item_id, laeufe, bid, ask, npc_preis, kosten_h, gold_h, gold_h_real,
             trank_h, gold_h_standard, lager_h, werkzeug_h)
        SELECT tag, item, item_id, COUNT(*),
               AVG(bid), AVG(ask), AVG(npc_preis), AVG(kosten_h),
               AVG(gold_h), AVG(gold_h_real), AVG(trank_h), AVG(gold_h_standard),
               AVG(lager_h), AVG(werkzeug_h)
        FROM items WHERE tag < ? GROUP BY tag, item, item_id
    """, (limit_day,))
    return cur.rowcount


def _limit_runs(conn: sqlite3.Connection, limit: int, limit_detail: str) -> int:
    """Laufprotokolle ueber `limit` hinaus loeschen — aber nur, wenn ihre Details schon weg sind.

    **Das Lauflimit ist keine Aufbewahrungsfrist.** Details und Orderbuchstufen
    haengen per CASCADE am Lauf: wer mehrmals am Tag laufen liess, verlor mit dem
    101. Lauf die Details eines Tages, der erst gestern war — ohne Tageswert,
    denn verdichtet wird erst nach `HISTORY_DETAIL_DAYS`. Die Bilanz meldete dabei
    „0 Itemzeilen", weil sie indirekt verschwanden. Geloescht wird deshalb nur,
    was aelter ist als die Detailfrist (und damit schon verdichtet); die
    Orderbuchfrist ist kuerzer und also ohnehin abgelaufen.
    """
    cur = conn.execute(
        "DELETE FROM runs WHERE tag < ? AND id NOT IN "
        "(SELECT id FROM runs ORDER BY id DESC LIMIT ?)",
        (limit_detail, max(1, limit)))
    return cur.rowcount


# ---------------------------------------------------------------
# Lesen
# ---------------------------------------------------------------

def trend_rows(conn: sqlite3.Connection, item: str, limit: int = 30) -> list:
    """Gold/h und Preise eines Items ueber die Zeit - Details und Tageswerte zusammen,
    die juengsten `limit` Zeilen (nicht Tage: ein Tag kann mehrere Laeufe haben).

    Jede Detailzeile traegt alles, was `write_items` schreibt (Schnitt, Mengen an den
    Bestpreisen, Skill, Rang, Warnungen ...). Die Tageswerte kennen davon nur Gebot,
    Angebot, NPC-Preis, Kosten und Gold/h (`condense_until`) - der Rest steht dort als
    NULL, damit beide Sorten Zeilen dieselben Schluessel haben."""
    daily_columns = ("bid", "ask", "npc_preis", "kosten_h", "gold_h", "gold_h_real",
                     "trank_h", "gold_h_standard", "lager_h", "werkzeug_h")
    columns = ("skill", "bid", "ask", "avg", "bid_vol", "ask_vol", "npc_preis", "kosten_h",
               "gold_h", "gold_h_real", "verkaufsweg", "rang", "warnungen",
               "trank_h", "gold_h_standard", "lager_h", "werkzeug_h")
    from_items = ", ".join(columns)
    from_daily = ", ".join(c if c in daily_columns else f"NULL AS {c}" for c in columns)
    lines = conn.execute(f"""
        SELECT tag, item_id, {from_items}, quelle FROM (
            SELECT i.tag, i.item_id, {from_items}, 'detail' AS quelle, r.ts, i.run_id
            FROM items i JOIN runs r ON r.id = i.run_id WHERE i.item = ?
            UNION ALL
            SELECT tag, item_id, {from_daily}, 'tag', NULL, NULL
            FROM daily WHERE item = ?
        ) ORDER BY tag DESC, ts DESC, run_id DESC LIMIT ?
    """, (item, item, max(1, limit))).fetchall()
    return [dict(z) for z in lines]


def summary_rows(conn: sqlite3.Connection, runs: int, top: int) -> list:
    """Die exportierten Plätze und Werte je Lauf, jüngster zuerst.

    Neue Läufe speichern ihren vollständigen Stand zusammen mit den Detailzeilen.
    Frühere Laufdatenbanken kennen nur einen Teil davon. Bei ihnen kommen Rang
    und Gebot aus den damals gespeicherten Daten, fehlende Messungen bleiben leer.
    """
    if runs <= 0 or top <= 0:
        return []
    saved = conn.execute(
        "SELECT id, ts, uebersicht FROM runs "
        "WHERE uebersicht IS NOT NULL OR id IN (SELECT DISTINCT run_id FROM items) ORDER BY id DESC LIMIT ?", (runs,))
    lines = []
    for run in saved:
        if run["uebersicht"] is not None:
            lines.extend(json.loads(run["uebersicht"])[:top])
        else:
            lines.extend(_legacy_summary(conn, run, top))
    return lines


def _legacy_summary(conn: sqlite3.Connection, run, top: int) -> list:
    """Die Zahlen eines Laufs ohne gespeicherte Übersicht, aus seinen Detailzeilen.

    Gold/h enthält dort keinen Trank: `TRICKERY_GOLD_IN_GOLD_H` stand in keinem
    dieser Läufe auf an, also steht der Trank-Bonus daneben und der Standard
    gilt, wie er gespeichert ist. Hier wurde einmal aus dem Fingerabdruck
    (`config_hash`) auf den Schalter geschlossen. Der Abdruck umfasst alle
    Annahmen in CONFIG_HASH_KEYS, und nach jeder Änderung an einer davon
    glich er keinem der beiden Schalterwerte mehr: an der echten Historie
    standen bei 35 von 45 Läufen Standard und Trank leer, obwohl beide
    gespeichert waren.
    """
    rows = conn.execute("""
        SELECT item, item_id, bid, gold_h_standard, gold_h_real, gold_h,
               trank_h, lager_h, werkzeug_h, verkaufsweg
        FROM items WHERE run_id = ? AND rang IS NOT NULL
          AND instr(COALESCE(warnungen, ''), ?) = 0
        ORDER BY rang LIMIT ?
    """, (run["id"], PURCHASE_WARNING, top))
    result = []
    for place, row in enumerate(rows, 1):
        measured = row["gold_h_real"] is not None
        gold = row["gold_h_real"] if measured else row["gold_h"]
        potion = row["trank_h"]
        both = gold + potion if gold is not None and potion is not None else None
        result.append({"run_id": f"sqlite-{run['id']}", "date": run["ts"].replace("T", " ")[:16],
                       "place": place, "item": row["item"], "item_id": row["item_id"], "rank_gold": gold,
                       "gear": gold, "with_potion": both, "potion": potion,
                       "source": "Orderbuch" if measured else "Papier",
                       "standard": row["gold_h_standard"], "sold_to": row["verkaufsweg"],
                       "storage": row["lager_h"], "tools": row["werkzeug_h"], "bid": row["bid"] or None})
    return result


def last_runs(conn: sqlite3.Connection, count: int = 5) -> list:
    lines = conn.execute(
        "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (max(1, count),)).fetchall()
    return [dict(z) for z in lines]


def _day_of_run(conn: sqlite3.Connection, run_id: int) -> str:
    return conn.execute("SELECT tag FROM runs WHERE id = ?", (run_id,)).fetchone()["tag"]


def _number(value):
    """None bleibt None - eine 0 waere hier eine Behauptung."""
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number      # NaN faellt raus


def _text_value(value) -> str:
    return "" if value is None else str(value)
