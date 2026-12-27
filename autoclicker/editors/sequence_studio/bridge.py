"""
Die Web-Brücke des Sequenz-Studios.

Darstellung, Dienste und Editor-Kommandos sind intern nach Verantwortlichkeiten
getrennt; `StudioBridge` fügt die Teile zusammen. Protokoll und Konstanten
stehen in `bridge_contract.py`.
"""

from pathlib import Path
from typing import Optional

from ...models import Sequence
from .bridge_contract import _mtime
from .bridge_market import BridgeMarketMixin
from .bridge_report import BridgeReportMixin
from .bridge_remote import BridgeRemoteMixin
from .bridge_editing import BridgeEditingMixin
from .bridge_services import BridgeServicesMixin
from .bridge_share import BridgeShareMixin
from .bridge_workbench import BridgeWorkbenchMixin
from .bridge_view import BridgeViewMixin
from .bridge_tools import BridgeToolsMixin
from .model import Lane, PalettePoint, SequenceBoard, palette_from_sequence, sequence_to_board
from .scans import ScanPart


class StudioBridge(
    BridgeMarketMixin,
    BridgeReportMixin,
    BridgeRemoteMixin,
    BridgeEditingMixin,
    BridgeServicesMixin,
    BridgeShareMixin,
    BridgeWorkbenchMixin,
    BridgeViewMixin,
    BridgeToolsMixin,
    ScanPart,
):
    """Gemeinsame pywebview-API für Sequenz-Editor und Scan-Werkzeuge."""

    def __init__(self, seq: Sequence, filepath, sequences_dir: str):
        self.board: SequenceBoard = sequence_to_board(seq)
        self.filepath = Path(filepath)
        self.sequences_dir = sequences_dir
        self.points: list[PalettePoint] = palette_from_sequence(seq)
        # Was ohne ELSE passiert, steht in der config.json — gemerkt am
        # Zeitstempel, damit nicht jede Momentaufnahme die Datei liest.
        self._cfg_state: float = -1.0
        self._cfg_info: dict = {}
        # Stand der Dateien beim Laden. Der Hauptprozess schreibt dieselben
        # Dateien (Aufnahme legt Punkte an, `save_points` schreibt die Sequenz) —
        # ohne diesen Vergleich überschreibt das Studio das kommentarlos.
        self._state_file: Optional[tuple[int, int, int]] = _mtime(self.filepath)
        # Die Auswahl darf über mehrere Phasen reichen (STRG+Klick in eine
        # andere Phase). `sel_lane`/`sel_rows` ist die Phase, in der zuletzt
        # geklickt wurde — dort gilt Umschalt+Klick —, `sel_other` die übrigen.
        # Jede Sammelaktion geht über `_selection_groups()` und arbeitet je
        # Phase für sich: „eine Position hoch" heisst hoch innerhalb der eigenen
        # Phase, Duplikate landen hinter der letzten Gewählten derselben Phase.
        self.sel_lane: Optional[Lane] = None
        self.sel_rows: set[int] = set()
        self.sel_other: list[tuple[Lane, set[int]]] = []
        # Fester Ausgangspunkt für Umschalt+Klick. Ohne eigenen Anker wurde der
        # Bereich aus min/max der ganzen Auswahl berechnet und liess sich mit
        # demselben Umschalt-Klick nicht wieder abwählen.
        self.sel_anchor: Optional[int] = None
        self._tabs = {}
        self._edit_init()
        self._dirty = False
        # Wurde in dieser Sitzung mindestens einmal geschrieben? Nur dafür da,
        # dass die Schlussmeldung ans Neuladen im Hauptprozess erinnern kann.
        self._saved = False
        self._status = ("", "info")
        # Zaehlt jede Meldung mit. Die Momentaufnahme traegt die LETZTE Meldung
        # bei jedem Befehl wieder mit — die Seite zeichnet sie nur neu, wenn die
        # Nummer neu ist, sonst holte jeder Klick eine alte Meldung zurueck,
        # die sie beim Reiterwechsel gerade weggeraeumt hat.
        self._status_id = 0
        self._ask: Optional[dict] = None
        # Welche Phase die Seite nach einem Phasen-Befehl gewählt halten soll
        # (Duplikat, Umstellen, Verschieben ändern die Indizes). Einmal
        # ausgeliefert wie `_ask`, danach wieder leer.
        self._phase_focus: Optional[int] = None
        # Welcher Reiter beim Start offen ist. Reiner Oberflächenzustand, aber
        # er kommt von aussen: CTRL+ALT+V startet denselben Prozess wie
        # CTRL+ALT+B, nur mit "scans".
        self.start_view: str = "editor"
        self._scan_init()
        self._report_init()
        self._market_init()
        self._share_init()
        self._tools_init()
