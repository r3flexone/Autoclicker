"""Stabiles Protokoll zwischen Scan-Logik, Brücke und Weboberfläche."""

from ...utils import sanitize_filename

MODE_CHOICE = "choice"
MODE_SLOT = "slot"
MODE_MEASURE = "measure"
MODE_CLICK = "click"
MODE_AREA = "area"
MODE_FIND = "find"
# Wie `MODE_FIND`, nur werden die vorhandenen Slots aufs gefundene Raster
# gezogen, statt neue anzulegen (nach einem Umbau des Spielfensters).
MODE_REGRID = "regrid"
MODES = (
    MODE_CHOICE,
    MODE_FIND,
    MODE_SLOT,
    MODE_MEASURE,
    MODE_CLICK,
    MODE_AREA,
    MODE_REGRID,
)

# Die beiden Werkzeuge der Erkennungs-Scans (Boss, Icon). Sie stehen NEBEN
# `MODES` und nicht darin: `MODES` sind die Kacheln der Item-Ansicht, und ein Test
# hält die Kachelliste der Seite Zug um Zug dagegen. Eine Region aufzuziehen
# ergibt bei Slots keinen Sinn, ein Slot-Suchlauf bei einem Boss keinen — zwei
# Arten, zwei Werkzeugkästen.
MODE_REGION = "region"
MODE_ACTION = "action"
# Was `scan_mode_set()` überhaupt annimmt. Reihenfolge egal, Menge zählt.
MODES_ALL = MODES + (MODE_REGION, MODE_ACTION)

KIND_SLOT = "slot"
KIND_ITEM = "item"
KIND_SCAN = "scan"

# Womit die Oberfläche zwischen den drei Scan-Arten umschaltet. Reiner
# Oberflächenzustand (`scanKind` in app.js) — die Brücke bekommt bei jedem Befehl
# gesagt, worauf er wirkt, statt sich eine vierte Wahrheit zu merken.
SCAN_KINDS = ("item", "boss", "icon")

MIN_SLOT = 8
HIT_MIN = 14
UNDO_DEPTH = 30
# Kleinste Kantenlänge einer Erkennungs-Region. Anders als beim Slot geht es
# hier nicht ums Treffen mit der Maus, sondern ums Erkennen: unter ein paar
# Pixeln hat ein Template keine Struktur mehr, an der es sich festhalten kann.
MIN_REGION = 6


# Welches Feld eines Schritts auf welche Scan-Art zeigt — und mit welchem
# Vorsatz der Konsolen-Editor daraus eine Beschriftung baut (`steps.py`).
# `boss` hat ZWEI Felder: ein Boss-Scan wird als einmaliger Scan und als
# Watcher benutzt, beide zeigen per Namen auf dieselbe Datei.
_REF_FIELDS = {
    "item": (("item_scan",), "Scan:"),
    "boss": (("boss_scan", "boss_watcher"), None),
    "icon": (("icon_scan",), "Icon:"),
}
# Die Boss-Felder tragen verschiedene Vorsaetze, deshalb einzeln.
_REF_PREFIX = {"item_scan": "Scan:", "boss_scan": "Boss:",
                "boss_watcher": "Watcher:", "icon_scan": "Icon:"}


def clean_scan_name(value) -> str:
    """Ein Scan-Name, wie er angezeigt wird: Leerraum zusammengezogen, sonst nichts.

    **Der Name ist kein Dateiname.** Hier stand `sanitize_filename()`, und aus
    „Raid Scan" wurde beim Umbenennen `raid_scan` — klein und mit Unterstrichen,
    in jeder Liste und auf jeder Karte. Die Datei heisst weiter
    `sanitize_filename(name).json` (`write_scan`), geladen wird über den Namen
    IN der Datei; der Anzeigename braucht die Bereinigung also nirgends.
    """
    return " ".join(str(value or "").split())


def scan_name_taken(name: str, inventory, old: str = "") -> str:
    """Der vorhandene Scan, der in DIESELBE Datei schriebe — oder "".

    Mit freien Namen reicht `name in inventory` nicht mehr: „Raid Scan" und
    „raid scan" sind zwei Namen, aber eine Datei, und der zweite überschriebe
    beim Speichern still den ersten. Verglichen wird deshalb die Datei.
    """
    def file_of(value):
        return sanitize_filename(clean_scan_name(value))

    target = file_of(name)
    return next((k for k in inventory if k != old and file_of(k) == target), "")


def free_scan_name(base: str, inventory) -> str:
    """`base` — oder mit Zähler, bis keine andere Datei mehr im Weg ist."""
    name, number = base, 1
    while scan_name_taken(name, inventory):
        number += 1
        name = f"{base} {number}"
    return name


def scan_users(board, kind: str, name: str) -> list[str]:
    """Die Blöcke, die den Scan beim Namen rufen, als „Phase #Nr“.

    Wer einen Scan löscht, soll wissen, welche Blöcke danach ins Leere
    zeigen — der Lauf überspringt sie und meldet es, aber dann ist es zu spät.
    """
    fields = _REF_FIELDS.get(kind, ((), None))[0]
    return [f"{lane.name} #{number}"
            for lane in getattr(board, "lanes", [])
            for number, step in enumerate(lane.steps, 1)
            if any(getattr(step, field, None) == name for field in fields)]


def rename_references(board, kind: str, old: str, new: str) -> int:
    """Zieht jede Sequenz-Referenz auf einen Scan nach. Gibt die Anzahl zurück.

    **Der Name IST die Referenz** — ein Scan wird per Namen aus dem Schritt
    heraus gerufen, nicht per ID. Wer ihn umbenennt, ohne die Schritte
    nachzuziehen, hinterlässt Blöcke, die auf einen Scan zeigen, den es nicht
    mehr gibt; gemessen an einem echten Umbenenn-Durchgang zog **eine von
    sechs** Referenzen nach.

    Zwei Dinge macht sie, und das zweite ist die Feinheit:

    * die **Felder** (`item_scan`, `boss_scan`, `boss_watcher`, `icon_scan`) —
      das ist die Wirkung, ohne sie läuft der Block ins Leere.
    * die **Beschriftung** (`step.name`), aber nur, wenn sie genau die
      abgeleitete Form hat (`Boss:<alt>`). Ein selbst getippter Blockname wird
      **nicht** angefasst: er gehört dem Nutzer, und ihn stillschweigend
      umzuschreiben wäre schlimmer als eine veraltete Beschriftung.
    """
    fields = _REF_FIELDS.get(kind, ((), None))[0]
    hit = 0
    for lane in getattr(board, "lanes", []):
        for step in lane.steps:
            for field in fields:
                if getattr(step, field, None) != old:
                    continue
                setattr(step, field, new)
                hit += 1
                prefix = _REF_PREFIX[field]
                if step.name == f"{prefix}{old}":
                    step.name = f"{prefix}{new}"
    return hit
