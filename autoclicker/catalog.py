"""Der Item-Katalog aus der offiziellen Idle-Clans-API.

Die Marktanalyse schreibt den Katalog aus den bereits geladenen Spieldaten.
`tools/catalog.py` ermöglicht den Einzelabruf. Die Gegnernamen in den Dateien
liest nur das Studio für seine Anzeige.
Wie bei `marktwert.json` ist die Verbindung **eine Datei, kein Import**: das
Werkzeug weiss nichts vom Autoclicker, der Autoclicker nichts vom Werkzeug. Fehlt
die Datei, laeuft alles wie vorher — der Katalog ist Zusatz, nie Voraussetzung.

Er beantwortet zwei Fragen:

* **Wie heisst das Item wirklich?** `names()` liefert die geschlossene Liste, aus
  der die LLM-Benennung waehlen darf. Frei geraten nennt ein Modell die Art
  ("Bogen"), aus einer Liste den Gegenstand ("Godlike Bow").
* **Womit konkurriert es?** `category()` — im Autoclicker heisst eine Kategorie
  "diese Items konkurrieren, nimm nur das beste" (`_filter_scan_results`).

**Das haengt NICHT am LLM.** Die Kategorie folgt aus dem *Namen*; ob den ein
Mensch getippt oder ein Modell vorgeschlagen hat, ist gleichgueltig. `llm_enabled`
schaltet nur den einen der beiden Wege zum Namen frei.

Warum hier und nicht in `runtime/`: der Katalog wird vor allem beim Bearbeiten
gebraucht (Scan-Studio, Item-Editor), und `runtime/__init__` zieht den Worker
samt `imaging` und `winapi` nach. Dieselbe Ueberlegung wie bei `mailbox.py`.
"""

import json
import logging
import os
from typing import Optional

from .catalog_names import aliases_for, key

logger = logging.getLogger("autoclicker")

MARKET_CATALOG = "market_analysis/output/catalog.json"
_GAME_URL = "https://query.idleclans.com/api/Configuration/game-data"

# Der Cache hängt an beiden Dateien. Wie beim Marktwert
# ohne Lock: Dict-Zugriffe sind unter dem GIL atomar, und die Datei wird nur
# gelesen. Der Schluessel haengt am Dateistand, ein neu geschriebener Katalog
# greift also ohne Neustart.
_cache: dict = {}


class Catalog:
    """Name -> Kategorie und Wert.

    Nachgeschlagen wird ohne Ruecksicht auf Gross-/Kleinschreibung: ein Modell
    antwortet mal `Godlike Bow`, mal `godlike bow`, und beides meint dasselbe.
    Zurueck kommt immer die Schreibweise aus dem Katalog — sonst entstuenden
    ueber `_category_normalize` zwei Kategorien mit demselben Wort.
    """

    def __init__(self, items: Optional[dict] = None) -> None:
        self.items: dict = items or {}
        self._index = {name.casefold(): name for name in self.items}
        self._aliases = {}
        self._german = {}
        for name, data in self.items.items():
            for alias in aliases_for(name, data):
                if not alias.strip():
                    continue
                self._german.setdefault(name, alias)
                normalized = key(alias)
                if self._aliases.setdefault(normalized, name) != name:
                    self._aliases[normalized] = None

    def __bool__(self) -> bool:
        return bool(self.items)

    def __len__(self) -> int:
        return len(self.items)

    def match(self, name: str) -> Optional[str]:
        """Die Katalog-Schreibweise zu einem Namen, oder None."""
        return self._index.get(str(name or "").strip().casefold()) or self._aliases.get(key(name))

    def german_name(self, name: str) -> Optional[str]:
        """Deutsche Bezeichnung, sofern sie eindeutig zugeordnet werden kann."""
        canonical = self.match(name)
        translated = self._german.get(canonical)
        return translated if translated and self.match(translated) == canonical else None

    def category(self, name: str) -> Optional[str]:
        """Die Gruppe, in der dieses Item mit anderen konkurriert."""
        real = self.match(name)
        if real is None:
            return None
        return self.items[real].get("kategorie") or None

    def value(self, name: str) -> Optional[float]:
        """Grundwert in Gold. Rangfolge INNERHALB eines Scans, nicht global."""
        real = self.match(name)
        if real is None:
            return None
        try:
            return float(self.items[real].get("wert") or 0)
        except (TypeError, ValueError):
            return None

    def names(self) -> list:
        """Alle Item-Namen — die geschlossene Liste fuer die LLM-Auswahl."""
        return list(self.items)


EMPTY = Catalog()


def catalog_path(path: str) -> str:
    """Ein eigener Pfad hat Vorrang. Ohne Eintrag genügt die letzte Marktanalyse."""
    return str(path or "").strip() or (MARKET_CATALOG if os.path.isfile(MARKET_CATALOG) else "")


def _signature(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size, st.st_ino


def load_catalog(path: str) -> Catalog:
    """Ein neuer Marktstand wird auch bei laufendem Studio sichtbar."""
    path = catalog_path(path)
    if not path:
        return EMPTY
    path = os.path.abspath(path)
    signature = (_signature(path), _signature(MARKET_CATALOG))
    if signature[0] is None:
        return EMPTY
    entry = _cache.get(path)
    if entry is not None and entry["signature"] == signature:
        return entry["catalog"]
    try:
        raw, _ = catalog_data(path)
    except (ValueError, OSError) as exc:
        logger.error("Katalog-Datei nicht lesbar (%s): %s", path, exc)
        return EMPTY
    catalog = _catalog_from_dict(raw)
    _cache[path] = {"signature": signature, "catalog": catalog}
    return catalog


def _read_catalog_file(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)
    if not isinstance(raw, dict) or not isinstance(raw.get("items", {}), dict):
        raise ValueError("ungültiges Katalogformat")
    if not isinstance(raw.get("gegner", []), list):
        raw["gegner"] = []
    return raw


def _from_game(raw: dict) -> bool:
    # Auch ältere Kataloge mit dem deutschen Feldnamen gehören zu Idle Clans.
    return (raw.get("_source") or raw.get("_quelle")) == _GAME_URL


def catalog_data(path: str) -> tuple[dict, bool]:
    """Gemeinsamer Stand für Scan und Einstellungen, samt Herkunft aus der Marktanalyse."""
    local = _read_catalog_file(path)
    if os.path.abspath(path) == os.path.abspath(MARKET_CATALOG):
        return local, True
    if not _from_game(local) or not os.path.isfile(MARKET_CATALOG):
        return local, False
    try:
        market = _read_catalog_file(MARKET_CATALOG)
    except (OSError, ValueError) as exc:
        logger.warning("Marktkatalog nicht lesbar: %s", exc)
        return local, False
    # Beide Exporte verwenden ISO-Zeitstempel in UTC. Eine neuere manuelle
    # Abfrage und Kataloge anderer Spiele bleiben eigenständig.
    if (not _from_game(market) or not market.get("items")
            or str(market.get("_erzeugt") or "") <= str(local.get("_erzeugt") or "")):
        return local, False
    items = dict(local.get("items", {}))
    for name, data in market["items"].items():
        if isinstance(data, dict):
            previous = items.get(name)
            items[name] = {**previous, **data} if isinstance(previous, dict) else data
    return {**market, "items": items}, True


def _catalog_from_dict(raw: dict) -> Catalog:
    """Kaputte Einträge fliegen einzeln raus, ein unlesbarer Wert zählt als 0."""
    items = {}
    for name, entries in (raw.get("items") or {}).items():
        if not isinstance(entries, dict):
            continue
        category = entries.get("kategorie")
        try:
            value = float(entries.get("wert") or 0)
        except (TypeError, ValueError):
            value = 0.0
        items[str(name)] = {"kategorie": str(category) if category else None,
                            "wert": value, "de": entries.get("de"), "aliases": entries.get("aliases")}
    return Catalog(items)


def ranks(names_and_values: list) -> dict:
    """Dichte Prioritaeten je Kategorie: teuerstes Item bekommt P1.

    `names_and_values` ist eine Liste `(name, kategorie, wert)`. Zurueck kommt
    `name -> prioritaet`.

    **Gerechnet wird innerhalb der uebergebenen Menge**, also innerhalb EINES
    Scans, und dicht (1, 2, 3 …). Ein globaler Rang aus dem Katalog waere
    unbrauchbar: der beste Bogen eines Bestands bekaeme P49, weil 48 teurere im
    Katalog stehen, die man gar nicht besitzt.

    Gleicher Name heisst gleicher Rang — zwei Vorlagen desselben Items sind
    dasselbe Item, und zwei verschiedene Zahlen dafuer waeren eine Rangfolge,
    die per Zufall entscheidet.
    """
    per_category: dict = {}
    for name, category, value in names_and_values:
        per_category.setdefault(category, []).append((name, value))

    result: dict = {}
    for entries in per_category.values():
        assigned: dict = {}
        for name, _value in sorted(entries, key=lambda nw: (-(nw[1] or 0), nw[0])):
            if name not in assigned:
                assigned[name] = len(assigned) + 1
            result[name] = assigned[name]
    return result
