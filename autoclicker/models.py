"""
Datenklassen für den Autoclicker.
Definiert alle Datenstrukturen wie ClickPoint, SequenceStep, Sequence, etc.
"""

import random
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from .config import AppConfig, TIMEOUT_SKIP_CYCLE, TIMEOUT_RESTART, TIMEOUT_STOP

# Der DATEI-Default fuer min_confidence: was gilt, wenn das Feld in der JSON fehlt.
# Konstant und NICHT aus der Config abgeleitet - sonst kaeme ein weggelassenes Feld
# mit einem anderen Wert zurueck, sobald jemand die Config anfasst.
# `AppConfig.scan_min_confidence` ist etwas anderes: die Voreinstellung fuer NEUE Profile.
DEFAULT_MIN_CONFIDENCE: float = 0.8


# =============================================================================
# STRING-KONSTANTEN (zentral definiert, verhindert Tippfehler)
# =============================================================================
# Aktions-Typen (zentral, eine Quelle der Wahrheit).
# ElseConfig, BossProfile und IconScanConfig teilen sich dieselben Aktionswerte —
# die familienspezifischen Namen unten sind nur Aliase für die Lesbarkeit.
ACTION_CLICK = "click"              # Punkt klicken
ACTION_KEY = "key"                  # Taste drücken
ACTION_SKIP = "skip"                # Block überspringen
ACTION_SKIP_CYCLE = "skip_cycle"    # Zyklus überspringen
ACTION_RESTART = "restart"          # Sequenz neustarten
ACTION_ITEM_SCAN = "item_scan"      # Item-Scan ausführen (nur Boss)

# ElseConfig.action
ELSE_SKIP = ACTION_SKIP
ELSE_SKIP_CYCLE = ACTION_SKIP_CYCLE
ELSE_RESTART = ACTION_RESTART
ELSE_CLICK = ACTION_CLICK
ELSE_KEY = ACTION_KEY

# Was eine Aktion tut, als Satzteil. Steht hier und nicht bei den Anzeigen, weil
# es zwei davon gibt, die es brauchen und sich nicht kennen dürfen: die Karte im
# Sequenz-Studio (eigener Prozess, sieht `runtime/` nicht) und der Laufstatus,
# den die Laufzeit schreibt. Zwei Übersetzungstabellen für dieselben fünf Werte
# wären zwei Stellen, an denen ein neuer Aktionstyp vergessen werden kann.
ACTION_TEXT = {
    ACTION_CLICK: "Punkt klicken",
    ACTION_KEY: "Taste drücken",
    ACTION_SKIP: "Block überspringen",
    ACTION_SKIP_CYCLE: "Zyklus abbrechen",
    ACTION_RESTART: "Sequenz neu starten",
    ACTION_ITEM_SCAN: "Item-Scan ausführen",
}

# Dieselben Aktionen als Schlagwort für die Kacheln im Studio (ELSE am Block,
# Aktion bei Treffer im Boss- und Icon-Scan). `ACTION_TEXT` ist für Prosa
# gemacht; auf einer 9,5-px-Kachel in einem Dreier-Raster ist derselbe Satz
# zweizeilig. Die ELSE-Kacheln zeigten bis dahin den rohen Wert (`skip_cycle`),
# die Boss-Kacheln „SKIP CYCLE“ — beides Englisch in einer deutschen
# Oberfläche. Ein Test hält beide Tabellen auf denselben Schlüsseln.
ACTION_SHORT = {
    ACTION_CLICK: "KLICK",
    ACTION_KEY: "TASTE",
    ACTION_SKIP: "ÜBERSPRINGEN",
    ACTION_SKIP_CYCLE: "ZYKLUS ABBRECHEN",
    ACTION_RESTART: "NEUSTART",
    ACTION_ITEM_SCAN: "ITEM-SCAN",
}

# Was die Timeout-Aktion (`pixel_timeout_action`, Werte in config.py) tut, als
# Satzteil — aus demselben Grund hier wie ACTION_TEXT: die Laufzeit schreibt sie
# in den Laufstatus, das Studio zeigt sie im Inspektor an, und die beiden duerfen
# sich nicht kennen.
TIMEOUT_TEXT = {
    TIMEOUT_SKIP_CYCLE: "Zyklus abbrechen, nächster Zyklus",
    TIMEOUT_RESTART: "Sequenz neu starten",
    TIMEOUT_STOP: "Sequenz stoppen",
}

# Die fuenf Entscheidungen des Gates im manuellen Modus bzw. am Haltepunkt:
# dieselben Woerter, die der Briefkasten aus dem Studio bringt
# (`command_manual_action`). Konsole und Studio sind zwei Wege zu EINER
# Entscheidung, nicht zwei Gates. Stehen hier und nicht in `runtime/debug.py`,
# weil die Studio-Bruecke sie ebenfalls prueft — und `runtime/` zoege den
# Worker samt `imaging` und `winapi` nach. Eine getippte Kopie in der Bruecke
# hatte genau eines der fuenf vergessen („ab hier schrittweise").
# run = ausfuehren, skip = ueberspringen, continue = Schrittmodus aus,
# step = ab hier Schritt fuer Schritt, stop = Lauf abbrechen.
GATE_COMMANDS = ("run", "skip", "continue", "step", "stop")

# SequenceStep.item_scan_mode
SCAN_MODE_ALL = "all"         # Bestes pro Kategorie
SCAN_MODE_BEST = "best"       # Nur 1 bestes Item total
SCAN_MODE_EVERY = "every"     # Jedes gefundene Item
VALID_SCAN_MODES = {SCAN_MODE_ALL, SCAN_MODE_BEST, SCAN_MODE_EVERY}
# Dieselben drei, wie das Studio sie nennt — am Block und an der Aktion eines
# Boss-Scans. Der Block zeigte die rohen Werte („all“, „best“, „every“).
SCAN_MODE_TEXT = {
    SCAN_MODE_ALL: "bestes je Kategorie",
    SCAN_MODE_BEST: "nur das beste",
    SCAN_MODE_EVERY: "alle Treffer",
}

# BossProfile.action
BOSS_ACTION_SCAN = ACTION_ITEM_SCAN
BOSS_ACTION_CLICK = ACTION_CLICK
BOSS_ACTION_KEY = ACTION_KEY
BOSS_ACTION_SKIP = ACTION_SKIP
BOSS_ACTION_SKIP_CYCLE = ACTION_SKIP_CYCLE
BOSS_ACTION_RESTART = ACTION_RESTART
VALID_BOSS_ACTIONS = {BOSS_ACTION_SCAN, BOSS_ACTION_CLICK, BOSS_ACTION_KEY,
                      BOSS_ACTION_SKIP, BOSS_ACTION_SKIP_CYCLE, BOSS_ACTION_RESTART}
# BossScanConfig.default_action — was passiert, wenn KEIN Boss erkannt wird.
# Eine Teilmenge: ein Klick oder eine Taste braeuchten einen Punkt bzw. eine
# Taste AM SCAN, und die Felder dafuer gibt es dort nicht (nur am Boss).
# Das Studio bot trotzdem alle sechs Kacheln an; „Punkt klicken" liess sich
# waehlen und speichern und tat zur Laufzeit nichts. Laufzeit, Konsole und
# Studio lesen jetzt dieselbe Liste.
VALID_BOSS_DEFAULT_ACTIONS = (BOSS_ACTION_SKIP, BOSS_ACTION_SKIP_CYCLE,
                              BOSS_ACTION_RESTART, BOSS_ACTION_SCAN)

# IconScanConfig.action — Aktion wenn ein Icon (z.B. rotes "!") erkannt wird
ICON_ACTION_CLICK = ACTION_CLICK
ICON_ACTION_KEY = ACTION_KEY
ICON_ACTION_SKIP = ACTION_SKIP
ICON_ACTION_SKIP_CYCLE = ACTION_SKIP_CYCLE
ICON_ACTION_RESTART = ACTION_RESTART
VALID_ICON_ACTIONS = {ICON_ACTION_CLICK, ICON_ACTION_KEY, ICON_ACTION_SKIP,
                      ICON_ACTION_SKIP_CYCLE, ICON_ACTION_RESTART}


# =============================================================================
# DATENKLASSEN
# =============================================================================
@dataclass
class ClickPoint:
    """Ein Klickpunkt mit x,y Koordinaten und stabiler ID."""
    x: int
    y: int
    name: str = ""  # Optionaler Name für den Punkt
    id: int = 0     # Stabile ID für Referenzierung (bleibt bei Umsortierung erhalten)
    # Pixelfarbe an der Position zum Aufnahme-Zeitpunkt (r,g,b) oder None.
    # Wird beim Erstellen eines Schritts aus diesem Punkt als recorded_color
    # übernommen — zuverlässiger als ein Live-Abgriff im Editor, da das Spiel
    # bei der Aufnahme im richtigen Zustand war.
    color: Optional[tuple[int, int, int]] = None
    # Herkunfts-Kommentar, z.B. "Aufnahme" — bleibt auch nach Umbenennen des
    # Punkts sichtbar, damit klar bleibt WIE er entstanden ist. Die Sequenz
    # stand hier einmal mit drin und ist entfallen: der Punkt liegt in ihrer
    # sequence.json, das sagt sie also selbst — und beim Umbenennen wurde die
    # Angabe still falsch.
    source: str = ""

    def __str__(self) -> str:
        src = f"  [{self.source}]" if self.source else ""
        if self.name:
            return f"#{self.id} {self.name} ({self.x}, {self.y}){src}"
        return f"#{self.id} ({self.x}, {self.y}){src}"


# KOORDINATEN GEHOEREN IN DIE PUNKTLISTE IHRER SEQUENZ - NIRGENDWO SONST.
# Ein Schritt speichert nur die `point_id`; x/y/Farbe stehen einmalig unter
# `points` in derselben Sequenzdatei. Dadurch darf dieselbe ID in zwei
# Sequenzen bewusst zwei verschiedene Stellen bezeichnen.
# Eine Koordinate an zwei Stellen ist eine, die an einer der beiden falsch sein
# kann - und bei einer Kalibrierung muesste jede Kopie einzeln erwischt werden.
# Es gibt bewusst KEINEN Rueckfallwert: eine tote `point_id` laesst den Schritt
# uebersprungen und gemeldet werden.
# `pixel`/`color` bzw. `x`/`y`/`name` unten sind die AUFGELOESTEN Arbeitswerte,
# gefuellt von `resolve_point_references()` - gelesen, aber nie gespeichert.

@dataclass
class ElseConfig:
    """Fallback-Aktion wenn eine Bedingung (Farbe/Scan) fehlschlägt."""
    action: str                          # "skip", "skip_cycle", "restart", "click", "key"
    # Referenz auf den Fallback-Punkt (nur bei action="click"). DAS ist der
    # gespeicherte Wert — x/y/name darunter werden daraus abgeleitet.
    point_id: Optional[int] = None
    x: int = 0                           # abgeleitet: X für Fallback-Klick
    y: int = 0                           # abgeleitet: Y für Fallback-Klick
    delay: float = 0                     # Delay vor Fallback
    key: Optional[str] = None            # Taste für Fallback
    name: str = ""                       # abgeleitet: Name des Fallback-Punkts
    # Arbeitswert, nie gespeichert: der Punkt hinter `point_id` fehlt. Die
    # Laufzeit behandelt den Klick dann wie `skip` — das Feld selbst bleibt,
    # wie es in der Datei steht. Vorher schrieb `resolve()` beim LADEN
    # `action = skip` hinein, und das naechste Speichern machte es dauerhaft.
    unresolved: bool = False

    @property
    def has_click_target(self) -> bool:
        """Ob ein Else-Klick eine echte Stelle hat: einen Punkt, und der ist aufgelöst.

        Fehlt eines davon, stehen x/y auf (0, 0) — die Bildschirmecke. Geprüft
        wurde nur `unresolved`: ein Klick ohne gewählten Punkt (das Studio legt ihn
        so an, bis man einen wählt) ging deshalb in die Ecke, und der Async-Pfad
        des Boss-Watchers fragte nicht einmal `unresolved`. Beide Klickwege fragen
        jetzt hier.
        """
        return self.point_id is not None and not self.unresolved


@dataclass
class WaitCondition:
    """Farb-Bedingung an einer Pixel-Position: warten oder einmal prüfen."""
    # Referenz auf den Punkt, dessen Position UND Farbe geprueft werden; pixel/color
    # darunter sind daraus abgeleitet. Soll an derselben Stelle auf eine ANDERE Farbe
    # geprueft werden, ist das ein eigener Punkt.
    point_id: Optional[int] = None
    pixel: tuple[int, int] = (0, 0)      # abgeleitet: (x, y) Position zum Prüfen
    color: tuple[int, int, int] = (0, 0, 0)  # abgeleitet: (r,g,b) die erscheinen soll
    until_gone: bool = False             # True = warte bis Farbe WEG ist
    # True = NICHT warten, sondern einmal prüfen. Passt die Farbe nicht, greift sofort
    # else_config (Standard: Schritt überspringen) statt bis zum Timeout zu blockieren.
    check_only: bool = False
    # Wie lange gewartet wird, bevor der Timeout greift — nur für die
    # VORbedingung (`wait_condition`). None = `pixel_wait_timeout` aus der Config,
    # 0 = ohne Grenze (dieselbe Bedeutung wie dort). Ein Block, der auf einen
    # langsamen Kampf wartet, braucht mehr Zeit als einer, der auf einen Knopf
    # wartet; eine Grenze für alle passte nur einem von beiden.
    timeout: Optional[float] = None
    # Arbeitswert, nie gespeichert: der Punkt hinter `point_id` fehlt. Als
    # Vorbedingung heisst das „Schritt uebersprungen" (das setzt `resolve()` am
    # Schritt), als Nachpruefung „nicht geprueft" — ohne das Feld zu loeschen.
    unresolved: bool = False


@dataclass
class SequenceStep:
    """Ein Schritt in einer Sequenz: Erst warten/prüfen, DANN klicken."""
    # x/y/name sind abgeleitet (siehe Block oben) und deshalb optional: Pflicht ist die
    # `point_id`, nicht die Koordinate. Frueher war es umgekehrt - da MUSSTE jeder
    # Aufrufer x und y angeben, und genau das hat die Kopien erzeugt.
    x: int = 0
    y: int = 0
    delay_before: float = 0.0   # Wartezeit in Sekunden VOR diesem Klick (0 = sofort)
    name: str = ""              # abgeleitet: Name des Punktes
    # Referenz auf den Punkt im Punkte-Pool - der gespeicherte Wert; x/y/name und
    # recorded_color werden daraus geholt. Ein Schritt mit Stelle MUSS eine haben;
    # `None` bleibt Tastendruck, Wait-only, Scans, Screenshot und dem Blanko-Block.
    point_id: Optional[int] = None
    # Optional: Warten auf Farbe statt Zeit (VOR dem Klick)
    wait_condition: Optional[WaitCondition] = None
    # Optional: Nachpruefung NACH der Aktion - "hat der Klick gewirkt?". Dieselbe
    # WaitCondition wie oben; `verify_retries` sagt, wie oft die Aktion wiederholt
    # wird, bevor `else_config` greift.
    verify_condition: Optional[WaitCondition] = None
    # Optional: Item-Scan ausführen statt direktem Klick
    item_scan: Optional[str] = None      # Name des Item-Scans
    item_scan_mode: str = "all"          # "all" = bestes pro Kategorie, "best" = nur 1 Item total
    # Optional: Nur warten, nicht klicken
    wait_only: bool = False              # True = nur warten, kein Klick
    # Optional: Zufällige Verzögerung (delay_before bis delay_max)
    delay_max: Optional[float] = None    # None = feste Zeit, sonst Bereich
    # Optional: Tastendruck statt Mausklick
    key_press: Optional[str] = None      # z.B. "enter", "space", "f1"
    # Hier stand `scroll` (Mausrad drehen). Ersatzlos gestrichen — es drehte in
    # Idle Clans nur die Ansicht und war in jeder Aufnahme nur Ballast. Ein
    # `"scroll"` in einer alten Datei ignoriert der Loader wie jeden unbekannten
    # Schluessel; der Schritt wird zum Klick auf seinen Punkt.
    # Optional: Fallback/Else-Aktion wenn Bedingung fehlschlägt
    else_config: Optional[ElseConfig] = None
    # Optional: Boss-Scan ausführen (erkennt Boss → bedingte Aktion)
    boss_scan: Optional[str] = None      # Name der BossScanConfig
    # Optional: Boss-Watcher (wartet bis Boss erkannt, dann Aktion)
    boss_watcher: Optional[str] = None   # Name der BossScanConfig für Watcher-Modus
    # Optional: Icon-Scan (erkennt Symbol/Icon in Region → Aktion)
    icon_scan: Optional[str] = None      # Name der IconScanConfig
    # Optional: Screenshot machen (kein Klick, kein Scan)
    screenshot_only: bool = False        # True = nur Screenshot, kein Klick
    screenshot_region: Optional[tuple[int, int, int, int]] = None  # (x1,y1,x2,y2) oder None = Vollbild
    # Abgeleitet aus `ClickPoint.color`: die bei der Aufnahme erfasste Pixelfarbe am
    # Klickpunkt (r,g,b). Reines Hilfs-/Referenzdatum für die Nachbearbeitung — erlaubt,
    # einen aufgenommenen Klick nachträglich in einen Farb-Trigger umzuwandeln, ohne die
    # Farbe erneut abgreifen zu müssen. Beeinflusst die Ausführung NICHT.
    recorded_color: Optional[tuple[int, int, int]] = None
    # Haltepunkt: der Lauf haelt VOR diesem Schritt an und fragt — wie im manuellen
    # Modus, nur an genau dieser Stelle (`step_gate()`). Gespeichert, denn gesetzt
    # wird er im Studio und ausgefuehrt im Hauptprozess, und der liest die Datei.
    # Ein Haltepunkt in einer Loop-Phase haelt in jedem Zyklus — das ist gewollt.
    breakpoint: bool = False
    # Nur bei Scan-Bloecken: die Maus danach absetzen — wohin, sagt
    # `scan_mouse_after` in den Einstellungen. Aus = sie bleibt auf dem letzten
    # Treffer stehen.
    mouse_return: bool = True
    # Arbeitswert, wird nie gespeichert: True = die point_id zeigt ins Leere, der Punkt
    # wurde geloescht. `step_gate()` ueberspringt den Schritt dann und meldet es. Ohne
    # dieses Flag wuerde er auf (0, 0) klicken - es gibt ja keine Rueckfall-Koordinate
    # mehr, und das ist genau so gewollt.
    unresolved: bool = False

    def __str__(self) -> str:
        # Der Haltepunkt steht VOR der Beschreibung: in einer Liste von fuenfzig
        # Schritten ist "wo haelt es an" die Frage, die man beim Ueberfliegen hat.
        return ("[HALT] " if self.breakpoint else "") + self._description()

    def _description(self) -> str:
        else_str = self._verify_str() + self._else_str()
        special = self._special_description(else_str)
        if special is not None:
            return special
        wc = self.wait_condition
        if self.wait_only:
            return self._wait_only_description(wc, else_str)
        ref = f" #{self.point_id}" if self.point_id is not None else ""
        pos_str = (f"{self.name}{ref} ({self.x}, {self.y})" if self.name
                   else f"{ref.strip()} ({self.x}, {self.y})".strip())
        if wc:
            return self._triggered_click_description(wc, pos_str, else_str)
        if self.delay_before > 0:
            return f"warte {self._delay_str()} → klicke {pos_str}"
        return f"sofort → klicke {pos_str}"

    def _special_description(self, else_str: str) -> Optional[str]:
        """Watcher, Screenshot, Taste und die Scans — None für Klick und Warten."""
        if self.boss_watcher:
            return f"BOSS-WATCHER '{self.boss_watcher}' (wartet auf Boss){else_str}"
        if self.screenshot_only:
            region = self.screenshot_region
            if region:
                return f"SCREENSHOT ({region[0]},{region[1]})→({region[2]},{region[3]})"
            return "SCREENSHOT (Vollbild)"
        if self.key_press:
            return (f"{self._trigger_str()} → drücke Taste '{self.key_press}'{else_str}")
        if self.boss_scan:
            return f"BOSS-SCAN '{self.boss_scan}'{else_str}"
        if self.icon_scan:
            # Fehlte hier komplett: ein Icon-Scan-Schritt fiel bis ans Ende durch und
            # wurde in der Schritt-Liste als "sofort → klicke (0, 0)" angezeigt.
            return f"ICON-SCAN '{self.icon_scan}'{else_str}"
        if self.item_scan:
            mode_strs = {SCAN_MODE_ALL: "bestes/Kategorie", SCAN_MODE_BEST: "1 bestes", SCAN_MODE_EVERY: "JEDES"}
            mode_str = mode_strs.get(self.item_scan_mode, self.item_scan_mode)
            return f"SCAN '{self.item_scan}' → klicke {mode_str}{else_str}"
        return None

    def _wait_only_description(self, wc, else_str: str) -> str:
        if not wc:
            return f"WARTE {self._delay_str()} (kein Klick)"
        gone_str = "WEG ist" if wc.until_gone else "DA ist"
        verb = "PRÜFE einmal ob" if wc.check_only else "WARTE bis"
        return f"{verb} Farbe {gone_str} bei ({wc.pixel[0]},{wc.pixel[1]}) (kein Klick){else_str}"

    def _triggered_click_description(self, wc, pos_str: str, else_str: str) -> str:
        if wc.check_only:
            state_value = "WEG" if wc.until_gone else "DA"
            lead_in = f"warte {self._delay_str()}, dann " if self.delay_before > 0 else ""
            return (f"{lead_in}prüfe einmal ob Farbe {state_value} bei "
                    f"({wc.pixel[0]},{wc.pixel[1]}) → klicke {pos_str}"
                    f"{else_str or ' | sonst: überspringen'}")
        gone_str = "bis Farbe WEG" if wc.until_gone else "auf Farbe"
        lead_in = f"warte {self._delay_str()}, dann " if self.delay_before > 0 else "warte "
        return f"{lead_in}{gone_str} bei ({wc.pixel[0]},{wc.pixel[1]}) → klicke {pos_str}{else_str}"

    def _trigger_str(self) -> str:
        """Was VOR der Aktion passiert: Farb-Bedingung und/oder Wartezeit.

        Die Taste zeigte hier früher nur die Wartezeit. Eine Farb-Bedingung
        an so einem Schritt war damit unsichtbar — man konnte sie im edit-Menü setzen
        und sah sie in der Schritt-Liste nirgends wieder.
        """
        wc = self.wait_condition
        if not wc:
            return self._delay_str()
        state_value = "WEG" if wc.until_gone else "DA"
        pixel = f"({wc.pixel[0]},{wc.pixel[1]})"
        if wc.check_only:
            kind = f"prüfe einmal ob Farbe {state_value} bei {pixel}"
        else:
            kind = f"warte bis Farbe {state_value} bei {pixel}"
        if self.delay_before > 0:
            # "warte 2s, dann warte bis..." doppelt sich — die Vorlaufzeit sagt das schon.
            return f"warte {self._delay_str()}, dann {kind.removeprefix('warte ')}"
        return kind

    def _verify_str(self) -> str:
        """Was NACH der Aktion geprüft wird — leer, wenn nichts geprüft wird.

        Steht vor dem else-Teil: erst was nachgeprüft wird, dann was passiert, wenn
        die Prüfung scheitert. In der Reihenfolge liest man es auch.
        """
        vc = self.verify_condition
        if not vc:
            return ""
        state_value = "WEG" if vc.until_gone else "DA"
        return f" | PRUEF: ({vc.pixel[0]},{vc.pixel[1]}) {state_value}"

    def _else_str(self) -> str:
        """Hilfsfunktion für Else-Anzeige."""
        ec = self.else_config
        if not ec:
            return ""
        if ec.action == ELSE_SKIP:
            return " | ELSE: skip"
        elif ec.action == ELSE_SKIP_CYCLE:
            return " | ELSE: skip_cycle"
        elif ec.action == ELSE_RESTART:
            return " | ELSE: restart"
        elif ec.action == ELSE_CLICK:
            name = ec.name or f"({ec.x},{ec.y})"
            return f" | ELSE: klicke {name}"
        elif ec.action == ELSE_KEY:
            return f" | ELSE: Taste '{ec.key}'"
        return ""

    def _delay_str(self) -> str:
        """Hilfsfunktion für Delay-Anzeige (fest oder Bereich)."""
        if self.delay_max and self.delay_max > self.delay_before:
            return f"{self.delay_before:.0f}-{self.delay_max:.0f}s"
        return f"{self.delay_before:.0f}s"

    def get_actual_delay(self) -> float:
        """Gibt die tatsächliche Verzögerung zurück (bei Bereich: zufällig)."""
        if self.delay_max and self.delay_max > self.delay_before:
            return random.uniform(self.delay_before, self.delay_max)
        return self.delay_before


# Block-Typ eines Schritts: ein `SequenceStep` ist polymorph, welche Art er ist,
# steht in den gesetzten Feldern. Die Klassifikation liegt hier, weil Studio und
# Laufzeit sie brauchen und sich nicht kennen duerfen. Beschriftung und Farbe
# bleiben Anzeige (`BLOCK_LABELS`, `BLOCK_COLORS`).
BLOCK_SCREENSHOT = "screenshot"
BLOCK_BOSS_WATCHER = "boss_watcher"
BLOCK_BOSS_SCAN = "boss_scan"
BLOCK_ITEM_SCAN = "item_scan"
BLOCK_ICON_SCAN = "icon_scan"
BLOCK_KEY = "key"
BLOCK_WAIT = "wait"              # wait_only ohne Klick
BLOCK_WAIT_CLICK = "wait_click"  # wait_condition + Klick
BLOCK_CLICK = "click"            # einfacher Klick (evtl. mit Zeit-Delay)

# **Typen ohne eigene Stelle — und damit ohne `point_id`.** Ein Scan klickt,
# was er findet (Slots, Boss-/Icon-Aktion), eine Taste und ein Screenshot
# klicken gar nicht. Ein Punkt am Schritt ist dort kein Merkmal, sondern ein
# Rest aus einem Typwechsel — und er wirkte: Farbfeld auf der Karte, Punkt als
# „verwendet" gezählt, Live-Pixel vor dem Scan. Nachprüfung und ELSE-Klick
# bleiben davon unberührt: das sind eigene Referenzen, die jeder Typ haben darf.
POSITIONLESS_BLOCKS = frozenset({
    BLOCK_SCREENSHOT, BLOCK_BOSS_WATCHER, BLOCK_BOSS_SCAN,
    BLOCK_ITEM_SCAN, BLOCK_ICON_SCAN, BLOCK_KEY,
})


def block_type(step: "SequenceStep") -> str:
    """Bestimmt den Block-Typ eines Schritts (gleiche Priorität wie der Executor).

    Die String-Diskriminatoren werden mit `is not None` geprüft, nicht per
    Truthiness: ein frisch gewählter Scan-/Tasten-Block hat zunächst einen leeren
    Namen und soll trotzdem als sein Typ angezeigt werden.
    """
    if step.screenshot_only:
        return BLOCK_SCREENSHOT
    if step.boss_watcher is not None:
        return BLOCK_BOSS_WATCHER
    if step.boss_scan is not None:
        return BLOCK_BOSS_SCAN
    if step.icon_scan is not None:
        return BLOCK_ICON_SCAN
    if step.item_scan is not None:
        return BLOCK_ITEM_SCAN
    if step.key_press is not None:
        return BLOCK_KEY
    if step.wait_only:
        return BLOCK_WAIT
    if step.wait_condition is not None:
        return BLOCK_WAIT_CLICK
    return BLOCK_CLICK


# **Typen, die am Ende auf ihre EIGENE Stelle klicken — und dafür einen Punkt
# brauchen.** Das Gegenstück zu `POSITIONLESS_BLOCKS`; `BLOCK_WAIT` steht in
# keiner der beiden Mengen: er darf einen Punkt haben (er beobachtet ihn), klickt
# aber nicht.
CLICK_BLOCKS = frozenset({BLOCK_CLICK, BLOCK_WAIT_CLICK})


def clicks_without_point(step: "SequenceStep") -> bool:
    """Würde dieser Block klicken, ohne eine Stelle zu haben?

    Der Blanko-Block des Studios ist so einer (`point_id=None`, x=y=0), ebenso
    ein Tasten-Block, dem die Taste genommen wurde. Eine TOTE Referenz
    überspringt die Laufzeit längst (`unresolved`); ein Block ganz OHNE Referenz
    lief dagegen durch und klickte (0, 0) — die Bildschirmecke, und mit
    Fail-Safe stoppte der Lauf danach, ohne dass jemand die Maus bewegt hatte.
    `step_gate()` fragt hier und überspringt ihn; das Studio meldet „Stelle fehlt"
    und startet ihn gar nicht erst (`_action_issues()`).
    """
    return step.point_id is None and block_type(step) in CLICK_BLOCKS


def drop_position(step: "SequenceStep") -> None:
    """Nimmt einem Schritt ohne Stelle den Punkt und seine abgeleiteten Werte.

    `x`/`y`/`recorded_color` sind Arbeitswerte des Punkts; ohne `point_id`
    schriebe der Serializer sie als Koordinaten-Kopie in die Datei. Der Name
    bleibt — ohne Punkt ist er der eigene des Blocks.
    """
    step.point_id = None
    step.x = step.y = 0
    step.recorded_color = None
    step.unresolved = False


@dataclass
class LoopPhase:
    """Eine Loop-Phase mit eigenen Schritten und Wiederholungen."""
    name: str
    steps: list[SequenceStep] = field(default_factory=list)
    repeat: int = 1  # Wie oft diese Phase wiederholt wird
    scheduled_start: Optional[str] = None  # Startzeit z.B. "12:30" – wartet bis diese Uhrzeit

    def __str__(self) -> str:
        step_count = len(self.steps)
        pixel_triggers = sum(1 for s in self.steps if s.wait_condition)
        trigger_str = f" [Farb: {pixel_triggers}]" if pixel_triggers > 0 else ""
        time_str = f" [Start: {self.scheduled_start}]" if self.scheduled_start else ""
        return f"{self.name}: {step_count} Schritte x{self.repeat}{trigger_str}{time_str}"


@dataclass
class Sequence:
    """Eine Klick-Sequenz mit Init-, Loop- und End-Phase."""
    name: str
    init_steps: list[SequenceStep] = field(default_factory=list)   # Einmalig vor allen Zyklen
    loop_phases: list[LoopPhase] = field(default_factory=list)     # Mehrere Loop-Phasen
    end_steps: list[SequenceStep] = field(default_factory=list)    # Einmalig nach allen Zyklen
    total_cycles: int = 1  # 0 = unendlich, >0 = wie oft alle Loops durchlaufen werden
    # Freitext-Beschreibung (was macht die Sequenz?) — wird beim Laden/Listen und
    # beim Export angezeigt, damit man/Empfänger weiss worum es geht. Reines
    # Hilfsdatum, beeinflusst die Ausführung NICHT.
    description: str = ""
    # Eigener Punkt-Pool dieser Sequenz. Scans, die aus der Sequenz laufen,
    # loesen ihre Punkt-IDs ebenfalls gegen genau diesen Pool auf.
    points: list[ClickPoint] = field(default_factory=list)
    # Folgesequenz: wird diese Sequenz regulaer fertig (alle Zyklen durch oder
    # CTRL+ALT+F), laedt der Hauptprozess die hier genannte und startet sie
    # nach `next_delay` Sekunden — derselbe Start wie CTRL+ALT+S. Ein Name,
    # keine Kopie: beide bleiben eigenstaendige Sequenzen. Leer = keine.
    next_sequence: str = ""
    next_delay: float = 30.0

    def __str__(self) -> str:
        init_count = len(self.init_steps)
        end_count = len(self.end_steps)
        loop_info = f"{len(self.loop_phases)} Loop(s)"
        if self.total_cycles == 0:
            loop_info += " ∞"
        elif self.total_cycles == 1:
            loop_info += " (1x)"
        else:
            loop_info += f" (x{self.total_cycles})"
        all_steps = self.init_steps + [s for lp in self.loop_phases for s in lp.steps] + self.end_steps
        pixel_triggers = sum(1 for s in all_steps if s.wait_condition)
        trigger_str = f" [Farb-Trigger: {pixel_triggers}]" if pixel_triggers > 0 else ""
        init_str = f"Init: {init_count}, " if init_count > 0 else ""
        end_str = f", End: {end_count}" if end_count > 0 else ""
        return f"{self.name} ({init_str}{loop_info}{end_str}){trigger_str}"

    def total_steps(self) -> int:
        return len(self.init_steps) + sum(len(lp.steps) for lp in self.loop_phases) + len(self.end_steps)


# =============================================================================
# ITEM-SCAN DATENKLASSEN
# =============================================================================
@dataclass
class ItemProfile:
    """Ein Item-Typ mit Marker-Farben und/oder Template-Matching."""
    name: str
    marker_colors: list[tuple[int, int, int]] = field(default_factory=list)  # Liste von (r,g,b) Marker-Farben
    # Kategorie für Prioritäts-Vergleich (z.B. "Hosen", "Jacken", "Juwelen")
    category: Optional[str] = None  # Wenn None, ist jedes Item seine eigene Kategorie
    priority: int = 1  # 1 = beste, höher = schlechter (innerhalb der Kategorie)
    # Referenz auf den Punkt, der nach dem Klick bestaetigt (Popup o.ae.);
    # `confirm_point` darunter ist der abgeleitete Wert aus resolve_click_references().
    confirm_point_id: Optional[int] = None
    confirm_point: Optional[ClickPoint] = None  # abgeleitet: Punkt für die Bestätigung
    confirm_delay: float = 0.5  # Wartezeit vor Bestätigungs-Klick
    # Template Matching (optional - überschreibt marker_colors wenn gesetzt)
    template: Optional[str] = None  # Dateiname im Template-Ordner der Sequenz
    min_confidence: float = DEFAULT_MIN_CONFIDENCE  # Mindest-Konfidenz für Template-Match
    # Dasselbe Item kann in verschiedenen Inventar-Bereichen in unterschiedlich
    # grossen Slots vorkommen. `template` bleibt fuer bestehende JSON-Dateien und
    # Editoren die erste Vorlage; weitere, groessenpassende Aufnahmen stehen hier.
    template_variants: list[str] = field(default_factory=list)
    # Das Profil bleibt vollständig im Scan gespeichert, kann für den Lauf aber
    # vorübergehend geparkt werden.
    enabled: bool = True

    def template_names(self) -> list[str]:
        """Alle Vorlagen ohne leere oder doppelte Dateinamen."""
        result = []
        for name in [self.template, *self.template_variants]:
            if isinstance(name, str) and name and name not in result:
                result.append(name)
        return result

    def __str__(self) -> str:
        templates_list = self.template_names()
        if templates_list:
            count = f" +{len(templates_list) - 1} Variante(n)" if len(templates_list) > 1 else ""
            template_str = f"Template: {templates_list[0]}{count} (≥{self.min_confidence:.0%})"
        else:
            colors_str = ", ".join([f"RGB{c}" for c in self.marker_colors[:3]])
            if len(self.marker_colors) > 3:
                colors_str += f" (+{len(self.marker_colors)-3})"
            template_str = colors_str if colors_str else "keine Marker"
        confirm_str = f" → ({self.confirm_point.x},{self.confirm_point.y})" if self.confirm_point else ""
        category_str = f" [{self.category}]" if self.category else ""
        return f"[P{self.priority}]{category_str} {self.name}: {template_str}{confirm_str}"


@dataclass
class ItemSlot:
    """Ein Slot wo Items erscheinen können."""
    name: str
    scan_region: tuple[int, int, int, int]  # (x1, y1, x2, y2) Bereich zum Scannen
    click_pos: tuple[int, int]              # (x, y) Wo geklickt werden soll
    slot_color: Optional[tuple[int, int, int]] = None  # RGB-Farbe des leeren Slots
    # Stabile Anzeige-ID — anders als bei ClickPoint KEINE Referenz (der Name
    # bleibt der Schlüssel in slot_names/item_names), nur damit die Nummer im
    # Studio beim Aus- und Wieder-Einschalten nicht auf einen anderen Slot
    # springt. 0 heißt „noch nicht vergeben" (Altbestand);
    # vergeben wird beim ersten Laden im Studio.
    id: int = 0
    # Der Slot bleibt mit Fläche, Klickpunkt und ID im Scan erhalten, kann für
    # den Lauf aber gezielt geparkt werden. Das ist kein zweiter Besitzbegriff:
    # er gehört weiterhin genau diesem Scan, nur `enabled=False` überspringt ihn.
    enabled: bool = True

    def __str__(self) -> str:
        r = self.scan_region
        color_str = f", Hintergrund: RGB{self.slot_color}" if self.slot_color else ""
        return f"{self.name}: Scan ({r[0]},{r[1]})-({r[2]},{r[3]}){color_str}"


@dataclass
class ItemScanConfig:
    """Konfiguration für Item-Erkennung und -Vergleich.

    Slots und Items gehören diesem Scan und werden vollständig in seiner Datei
    gespeichert. Gleichnamige Einträge anderer Scans sind andere Objekte.
    """
    name: str
    slots: list[ItemSlot] = field(default_factory=list)
    items: list[ItemProfile] = field(default_factory=list)
    color_tolerance: int = 40  # Farbtoleranz für Erkennung
    # Opt-in: unbekannte Slot-Inhalte beim Scannen automatisch als neue Items
    # DIESES Scans lernen (Kategorie 'Auto', geparkt mit enabled=False — geklickt
    # wird erst, wenn jemand sie einschaltet).
    learn_unknown: bool = False
    # Slots von hinten nach vorn abarbeiten. Sinnvoll, wenn das Spiel den Bestand
    # nach vorn aufrueckt. Gehoert zum Scan, nicht in die Config: sonst gaelte die
    # Richtung fuer alle Spiele gleichzeitig.
    reverse: bool = False
    # Opt-in: Namen und Kategorien aus dem Item-Katalog (`scan_catalog_file`).
    # Gehoert zum Scan und nicht in die Config — aus demselben Grund wie
    # `reverse`: wer zwei Spiele betreibt, hat einen Katalog, der nur fuer eines
    # von beiden gilt. Global gesetzt ordnete er das andere still falsch ein.
    use_catalog: bool = False
    # Aufnahmequelle des Inventars. Kein HWND: der gilt nur bis zum Schliessen des
    # Fensters. Titel + Instanz finden es beim naechsten Start wieder, das
    # Referenzrechteck macht die Slot-Koordinaten dazu relativ.
    capture_window_title: Optional[str] = None
    capture_window_index: int = 0
    capture_window_rect: Optional[tuple[int, int, int, int]] = None
    owner_sequence: str = field(default="", repr=False, compare=False)

    # Nur im Speicher: genau der Stand, aus dem die Klick-Runde ihre Slots hat.
    source_digest: str = field(default="", init=False, repr=False, compare=False)

    @property
    def slot_names(self) -> list[str]:
        """Abgeleitete Namen; die Objekte selbst sind die einzige Wahrheit."""
        return [slot.name for slot in self.slots]

    @slot_names.setter
    def slot_names(self, names) -> None:
        wanted = set(names or [])
        self.slots = [slot for slot in self.slots if slot.name in wanted]

    @property
    def item_names(self) -> list[str]:
        """Abgeleitete Namen; die Objekte selbst sind die einzige Wahrheit."""
        return [item.name for item in self.items]

    @item_names.setter
    def item_names(self, names) -> None:
        wanted = set(names or [])
        self.items = [item for item in self.items if item.name in wanted]

    def __str__(self) -> str:
        learn_str = " [Auto-Lernen]" if self.learn_unknown else ""
        return (f"{self.name} ({len(self.slots)} Slots, "
                f"{len(self.items)} Items){learn_str}")


# =============================================================================
# BOSS-SCAN DATENKLASSEN
# =============================================================================
@dataclass
class BossProfile:
    """Ein Boss-Typ mit Erkennungsmethode und zugeordneter Aktion."""
    name: str
    marker_colors: list[tuple[int, int, int]] = field(default_factory=list)  # Farb-Marker
    template: Optional[str] = None              # Template-Bild der Sequenz
    min_confidence: float = DEFAULT_MIN_CONFIDENCE  # Für Template-Matching
    # Aktion wenn dieser Boss erkannt wird:
    action: str = BOSS_ACTION_SCAN              # "item_scan", "click", "key", "skip", "skip_cycle", "restart"
    action_scan: Optional[str] = None           # Name des Item-Scans (wenn action="item_scan")
    action_scan_mode: str = SCAN_MODE_ALL       # Scan-Modus ("all", "best", "every")
    # Referenz auf den Klick-Punkt (wenn action="click"). Gespeichert wird die ID,
    # action_x/y sind abgeleitet — siehe Block bei ElseConfig.
    action_point_id: Optional[int] = None
    action_x: int = 0                           # abgeleitet: Klick-X
    action_y: int = 0                           # abgeleitet: Klick-Y
    action_key: Optional[str] = None            # Taste (wenn action="key")
    action_delay: float = 0                     # Verzögerung vor Aktion

    def __str__(self) -> str:
        detect_parts = []
        if self.template:
            detect_parts.append(f"Template: {self.template} (≥{self.min_confidence:.0%})")
        if self.marker_colors:
            colors_str = ", ".join([f"RGB{c}" for c in self.marker_colors[:2]])
            if len(self.marker_colors) > 2:
                colors_str += f" (+{len(self.marker_colors)-2})"
            detect_parts.append(colors_str)
        detect_str = " + ".join(detect_parts) if detect_parts else "keine Erkennung"

        if self.action == BOSS_ACTION_SCAN:
            mode_strs = {SCAN_MODE_ALL: "alle", SCAN_MODE_BEST: "bestes", SCAN_MODE_EVERY: "jedes"}
            action_str = f"→ Scan '{self.action_scan}' ({mode_strs.get(self.action_scan_mode, self.action_scan_mode)})"
        elif self.action == BOSS_ACTION_CLICK:
            action_str = f"→ Klick ({self.action_x},{self.action_y})"
        elif self.action == BOSS_ACTION_KEY:
            action_str = f"→ Taste '{self.action_key}'"
        elif self.action == BOSS_ACTION_SKIP:
            action_str = "→ überspringen"
        elif self.action == BOSS_ACTION_SKIP_CYCLE:
            action_str = "→ Zyklus überspringen"
        elif self.action == BOSS_ACTION_RESTART:
            action_str = "→ Neustart"
        else:
            action_str = f"→ {self.action}"
        return f"{self.name}: {detect_str} {action_str}"


@dataclass
class BossScanConfig:
    """Konfiguration für Boss-Erkennung mit bedingten Aktionen."""
    name: str
    scan_region: tuple[int, int, int, int] = (0, 0, 100, 100)  # Feste Region wo der Boss erscheint
    bosses: list[BossProfile] = field(default_factory=list)      # Erkennbare Bosse (Reihenfolge = Priorität)
    color_tolerance: int = 30                                     # Farbtoleranz für Marker
    default_action: str = BOSS_ACTION_SKIP                        # Fallback wenn kein Boss erkannt
    default_scan: Optional[str] = None                            # Fallback Item-Scan
    # LLM Vision Erkennung (optional, zusätzlich zu Template/Marker)
    use_llm: bool = False                                         # LLM für Erkennung verwenden
    llm_fallback: bool = True                                     # LLM nur als Fallback (wenn Template/Marker nichts finden)
    # OCR-Texterkennung (optional, schnelle Alternative zu LLM)
    use_ocr: bool = False                                         # OCR für Boss-Name-Erkennung
    ocr_fallback: bool = True                                     # OCR nur als Fallback
    owner_sequence: str = field(default="", repr=False, compare=False)

    def __str__(self) -> str:
        r = self.scan_region
        tags = []
        if self.use_llm:
            tags.append("LLM")
        if self.use_ocr:
            tags.append("OCR")
        tag_str = f" [{'+'.join(tags)}]" if tags else ""
        return f"{self.name} ({len(self.bosses)} Bosse, Region ({r[0]},{r[1]})-({r[2]},{r[3]})){tag_str}"


@dataclass
class IconScanConfig:
    """Konfiguration für Icon-Erkennung in einer Region → Aktion.

    Erkennt EIN Symbol per Template-Matching oder Farb-Marker und führt bei Fund
    eine Aktion aus. Kein Item-Sammeln, kein LLM — bewusst schlank.
    """
    name: str
    scan_region: tuple[int, int, int, int] = (0, 0, 100, 100)  # Region in der gesucht wird
    template: Optional[str] = None                              # Template-Bild der Sequenz
    min_confidence: float = DEFAULT_MIN_CONFIDENCE              # Mindest-Konfidenz für Template-Match
    marker_colors: list[tuple[int, int, int]] = field(default_factory=list)  # Alternativ: Farb-Marker
    color_tolerance: int = 30                                   # Farbtoleranz für Marker
    action: str = ICON_ACTION_CLICK                            # Aktion bei Fund (Standard: klicken)
    # Referenz auf den Klick-Punkt (wenn action="click"); action_x/y sind abgeleitet.
    action_point_id: Optional[int] = None
    action_x: int = 0                                          # abgeleitet: Klick-X
    action_y: int = 0                                          # abgeleitet: Klick-Y
    action_key: Optional[str] = None                           # Taste (wenn action="key")
    action_delay: float = 0                                    # Verzögerung vor der Aktion
    owner_sequence: str = field(default="", repr=False, compare=False)

    def __str__(self) -> str:
        r = self.scan_region
        if self.template:
            detect = f"Template: {self.template} (≥{self.min_confidence:.0%})"
        elif self.marker_colors:
            detect = f"{len(self.marker_colors)} Marker"
        else:
            detect = "keine Erkennung"
        if self.action == ICON_ACTION_CLICK:
            act = f"→ Klick ({self.action_x},{self.action_y})"
        elif self.action == ICON_ACTION_KEY:
            act = f"→ Taste '{self.action_key}'"
        else:
            act = f"→ {self.action}"
        return f"{self.name} ({detect}, Region ({r[0]},{r[1]})-({r[2]},{r[3]})) {act}"


# =============================================================================
# SEQUENZ-AUFNAHME
# =============================================================================
# Ereignisarten der Aufnahme. Frueher war jedes Ereignis ein Linksklick und lag als
# nacktes (t, x, y, color)-Tupel in der Liste; seit auch Tastendruck und
# Farb-Warten mitgeschnitten werden, muss die Art mitgefuehrt werden.
REC_CLICK = "click"         # Linksklick an (x, y)
REC_KEY = "key"             # Tastendruck (key)
# Warte-Marker: "ab hier warte ich". Hat BEWUSST keine eigene Stelle — beim Drücken
# parkt die Maus irgendwo, und diese Stelle waere Zufall. Er haengt sich an den
# naechsten Klick und laesst DEN auf seine eigene Farbe warten.
REC_WAIT_COLOR = "wait"
# Screenshot-Marker: "hier einen Screenshot machen". Anders als der Warte-Marker
# braucht er KEINE Folge-Aktion — er wird selbst zu einem eigenstaendigen
# Screenshot-Step an genau dieser Stelle der Zeitachse. `region` ist None
# (Vollbild) oder das aus zwei Ecken zusammengesetzte Rechteck.
REC_SCREENSHOT = "screenshot"
# Bereichs-Ecke: zwei davon ergeben EIN Rechteck. Ein Rechteck aufzuziehen braucht
# zwei Stellen, und mehr als einen Tastendruck gibt es waehrend der Aufnahme nicht —
# also zweimal derselbe Druck an zwei Mauspositionen. `merge_regions()`
# faltet die Paare zu REC_SCREENSHOT-Ereignissen; danach existiert diese Art nicht mehr.
REC_REGION = "region"
# Beobachten ohne Klick: "warte, bis die Farbe UNTER der Maus da ist" — und dann NICHT
# hinklicken. Anders als beim Warte-Marker ist die Mausposition hier bewusst gewaehlt
# (man legt die Maus auf das Ding, das man beobachtet), deshalb bekommt er einen Punkt.
# Entspricht `wait pixel` im Sequenz-Editor.
REC_WATCH = "watch"
# Phasengrenze: "ab hier beginnt die naechste Loop-Phase" — jeder Druck macht eine
# weitere auf, ohne Obergrenze (INIT und END befuellt die Aufnahme nicht). Er wird
# selbst kein Schritt — er schneidet die fertige Schrittliste. Ohne ihn landet alles
# in einer einzigen Loop-Phase.
REC_PHASE = "phase"


@dataclass
class RecordEvent:
    """Ein aufgezeichnetes Ereignis der Sequenz-Aufnahme.

    Rein transient: lebt nur in `AutoClickerState.recording_events` und wird nie
    gespeichert — `stop_recording()` baut daraus SequenceSteps und wirft die Liste weg.
    Deshalb steht das hier auch ohne Serialisierer und ohne Default-Tabelle.
    """
    kind: str
    t: float                                    # Uhr der Aufnahme: time.monotonic() ohne Pausen
    x: int = 0
    y: int = 0
    color: Optional[tuple[int, int, int]] = None
    key: Optional[str] = None                   # nur REC_KEY
    # nur REC_SCREENSHOT: (x1, y1, x2, y2) oder None = Vollbild
    region: Optional[tuple[int, int, int, int]] = None
    # nur REC_CLICK: `(links, oben, Bild)` rund um den Klick, aufgenommen im
    # Hook (`imaging.capture_surface`). Daraus entscheidet `points_for_events()`,
    # ob ein vorhandener Punkt auf DEMSELBEN Knopf liegt. None = kein Bild.
    patch: Optional[tuple] = None

    def __str__(self) -> str:
        if self.kind == REC_KEY:
            return f"Taste '{self.key}'"
        if self.kind == REC_WAIT_COLOR:
            return "Warte-Marker (nächster Klick wartet auf seine Farbe)"
        if self.kind == REC_SCREENSHOT:
            if self.region:
                r = self.region
                return f"Screenshot ({r[0]},{r[1]})→({r[2]},{r[3]})"
            return "Screenshot (Vollbild)"
        if self.kind == REC_REGION:
            return f"Bereichs-Ecke ({self.x}, {self.y})"
        if self.kind == REC_WATCH:
            return f"Beobachte ({self.x}, {self.y}) ohne Klick"
        if self.kind == REC_PHASE:
            return "Phasengrenze (ab hier die nächste Phase)"
        return f"Klick ({self.x}, {self.y})"


# =============================================================================
# AUTOCLICKER STATE
# =============================================================================
@dataclass
class AutoClickerState:
    """Zustand des Autoclickers."""
    # Arbeitsansicht auf `active_sequence.points`; kein eigener Datenbestand.
    points: list[ClickPoint] = field(default_factory=list)

    # Manueller Modus: Sequenz Schritt für Schritt auf Bestätigung, Wartezeiten
    # übersprungen. Bewusst Laufzeit-Zustand statt Config - im Punkte-Menü
    # (CTRL+ALT+P -> 'manuell') umschaltbar. Mutation unter state.lock.
    step_mode: bool = False
    # Wurde der manuelle Modus im Studio eingeschaltet, kommen die fünf
    # Entscheidungen über den Befehls-Briefkasten statt von stdin. Das Event
    # weckt den Worker; der String wird immer unter `state.lock` gelesen und
    # geschrieben. Der TUI-Modus bleibt davon unberührt.
    step_via_studio: bool = False
    step_command: str = ""
    step_command_event: threading.Event = field(default_factory=threading.Event)
    # Wurde der Lauf aus dem Studio gestartet? Dann bekommt ein Haltepunkt seine
    # Rueckfrage als Tafel im Live-Run statt in der Konsole — dieselbe Frage wie
    # `step_via_studio`, nur fuer einen Lauf, der sonst gar nicht manuell ist.
    run_from_studio: bool = False
    # Warum der laufende Befehl aus dem Studio nichts bewirkt (`utils.refuse`).
    # `_check_commands()` leert es davor und schickt es danach zurück.
    refusal: str = ""
    # Das beim Start geöffnete Studio (`subprocess.Popen`), solange die Konsole
    # seinetwegen ausgeblendet ist. Endet es, ohne den Hauptprozess zu beenden
    # (Absturz), holt `_check_studio()` in main.py die Konsole zurück — sonst
    # liefe ein unsichtbarer Hauptprozess mit allen Hotkeys weiter.
    studio_process: Optional[object] = None
    # True, solange `step_gate()` auf eine Entscheidung wartet (manueller Modus
    # oder Haltepunkt). Daran erkennen CTRL+ALT+G und der Briefkasten, dass ein
    # "weiter" gerade das Gate meint und nicht die Pause.
    gate_waiting: bool = False
    # Einstieg mitten in der Sequenz: `(Art, Phasen-Index, Block)` mit Art
    # "init"/"loop"/"end", Block 0-basiert. Gilt fuer den EINEN naechsten
    # Start und wird vom Worker beim Lesen verbraucht — alles davor wird
    # uebersprungen, ab dort laeuft die Sequenz normal (auch der zweite Zyklus
    # von vorn). Ein Neustart (`restart_event`) faengt wieder bei INIT an.
    start_from: Optional[tuple] = None
    # Folgesequenz nach einem regulaeren Ende: `(Name, Pause in s, vorige
    # Sequenz)`. Der Worker legt es beim Aufraeumen ab, der Main-Thread holt es
    # in seinem Leerlauf ab (`start_next_if_pending`) und stellt den Countdown.
    next_start: Optional[tuple] = None

    # Hier stand `sequences: dict[str, Sequence]` — ein Cache, den nur ein Teil
    # der Ladewege pflegte (Konsolen-Editor, Aufnahme, Import), und den
    # `save_data()` komplett zurueckschrieb: eine Aufnahme von vorhin kam so
    # aus dem Speicher zurueck auf die Platte, obwohl das Studio sie laengst
    # geaendert hatte. Es gibt EINE geladene Sequenz — `active_sequence` —,
    # alles andere steht auf der Platte und wird von dort gelesen.

    # Arbeitsansichten der Konsole auf die Slots und Items des Item-Scans
    # `active_item_scan` — der Scan besitzt sie, hier liegt keine zweite Liste.
    scan_slots: dict[str, ItemSlot] = field(default_factory=dict)
    scan_items: dict[str, ItemProfile] = field(default_factory=dict)

    # Item-Scan Konfigurationen (verknüpft Slots + Items)
    item_scans: dict[str, ItemScanConfig] = field(default_factory=dict)
    # TUI-Arbeitskontext: der Scan, auf den `scan_slots`/`scan_items` zeigen.
    active_item_scan: str = ""

    # Boss-Scan Konfigurationen (Boss erkennen → bedingte Aktion)
    boss_scans: dict[str, BossScanConfig] = field(default_factory=dict)

    # Boss-Bibliothek der aktiven Sequenz: gilt zusätzlich in JEDEM Boss-Scan.
    # Lokale Bosse eines Scans haben bei Namensgleichheit Vorrang.
    boss_library: list[BossProfile] = field(default_factory=list)

    # Icon-Scan Konfigurationen (Symbol/Icon erkennen → Aktion)
    icon_scans: dict[str, IconScanConfig] = field(default_factory=dict)

    # Aktive Sequenz
    active_sequence: Optional[Sequence] = None

    # Laufzeit-Status
    is_running: bool = False
    # Ein Blocktest hat einen eigenen Worker, aber keine Bestätigungsabfrage
    # und keine nachlaufende asynchrone Boss-Aktion.
    block_test_active: bool = False
    total_clicks: int = 0
    # Das Studio hat während eines Laufs gespeichert; nachgeladen wird, sobald
    # der Lauf steht (`reload_if_pending` in handlers.py).
    data_reload_pending: bool = False

    # Statistiken
    items_found: int = 0
    key_presses: int = 0
    skipped_cycles: int = 0
    restarts: int = 0
    timeouts: int = 0
    consecutive_timeouts: int = 0
    start_time: Optional[float] = None
    # Wie lange der Lauf bisher pausiert war (CTRL+ALT+G), nur steigend. Die
    # Wartezeiten im Session-Log ziehen die Pause ab, die in sie fiel — sonst
    # stuende eine halbe Stunde Pause als „auf Farbe gewartet" im Bericht.
    paused_seconds: float = 0.0

    # Bereits geklickte Kategorien im aktuellen Zyklus mit bester Priorität
    # Dict: {kategorie: beste_priorität} - verhindert schlechtere Items derselben Kategorie
    clicked_categories: dict[str, int] = field(default_factory=dict)

    # Thread-sichere Events
    stop_event: threading.Event = field(default_factory=threading.Event)
    # Ein Stopp-Befehl zählt auch während der Bereinigung, wenn stop_event
    # bereits gesetzt ist, um Hintergrundarbeit dieses Laufs zu beenden.
    stop_requested: threading.Event = field(default_factory=threading.Event)
    quit_event: threading.Event = field(default_factory=threading.Event)
    pause_event: threading.Event = field(default_factory=threading.Event)
    skip_event: threading.Event = field(default_factory=threading.Event)
    # Anders als skip_event (nur die laufende Wartezeit) verwirft dieses Event
    # den kompletten aktuellen Block samt Klick/Taste/Scan.
    skip_step_event: threading.Event = field(default_factory=threading.Event)
    restart_event: threading.Event = field(default_factory=threading.Event)
    skip_cycle_event: threading.Event = field(default_factory=threading.Event)
    finish_event: threading.Event = field(default_factory=threading.Event)
    # Das sanfte Ende kam vom Zeitlimit (`session_max_hours`), nicht vom
    # Nutzer — nur damit die Zusammenfassung den richtigen Grund nennt.
    session_limit_hit: bool = False
    lock: threading.Lock = field(default_factory=threading.Lock)
    # Eigener Lock NUR für Maus/Tastatur-Eingaben (SetCursorPos + SendInput).
    # Garantiert echte Mutual-Exclusion zwischen Sequenz-Worker und dem
    # asynchronen LLM-Boss-Thread — verhindert interleaved Klicks an falscher
    # Position. WICHTIG: input_lock niemals nehmen während state.lock gehalten
    # wird (Deadlock-Gefahr — strikte Lock-Reihenfolge).
    input_lock: threading.Lock = field(default_factory=threading.Lock)

    # Flag für aktiven Countdown (verhindert Sequenz-Start durch CTRL+ALT+S)
    countdown_active: bool = False

    # Screenshot-Ordner für die aktuelle Sequenz-Session (z.B. "slots/Screenshots/2025-01-15_14-30-00")
    session_screenshots_dir: Optional[Path] = None

    # Session-Log (CSV) für die aktuelle Sequenz (None wenn deaktiviert)
    session_log: Optional[object] = None

    # Neu entdeckte Boss-Namen in dieser Session (zur Bestätigung am Ende)
    # Liste von (config_name, boss_name, quelle) Tupeln — quelle z.B. "LLM" oder "OCR"
    pending_new_bosses: list = field(default_factory=list)

    # Zeitpunkt der letzten Humanize-Break (Monotone Zeit), None = noch keine. Die Uhr
    # beginnt beim Systemstart: kurz danach ist „vor einer Minute“ negativ, keine 0.
    humanize_last_break: Optional[float] = None

    # LLM Async-Thread (Boss-Scan/Watcher läuft im Hintergrund)
    llm_thread: Optional[threading.Thread] = None

    # Set für einmalige Konfigurations-Warnungen pro Worker-Lauf (z.B. "use_llm aber !llm_enabled").
    # Wird beim Sequenz-Start in sequence_worker geleert. Zugriff unter state.lock.
    warned_inconsistencies: set = field(default_factory=set)

    # Konfiguration (thread-safe über lock)
    config: AppConfig = field(default_factory=AppConfig)

    # Sequenz-Aufnahme (Maus-Hook + Tastatur-Hook)
    recording_active: bool = False
    # Pausiert die laufende Aufnahme: Ereignisse werden ignoriert, ohne die Aufnahme
    # zu beenden (z.B. um im Spiel zu navigieren). Toggle via CTRL+ALT+H.
    recording_paused: bool = False
    # Die Uhr der Aufnahme steht in der Pause: `recording_pause_since` ist der
    # Beginn der laufenden Pause (time.monotonic(), None = keine), und
    # `recording_paused_for` summiert die abgeschlossenen. `_append_event()`
    # zieht die Summe von jedem Zeitstempel ab — sonst stünde eine Pause
    # zum Navigieren als Wartezeit im nächsten Block.
    recording_pause_since: Optional[float] = None
    recording_paused_for: float = 0.0
    # Liste von RecordEvent. Zugriff unter state.lock - der Maus- und der
    # Tastatur-Hook schreiben aus der Message-Pump, die Hotkey-Handler lesen.
    recording_events: list = field(default_factory=list)
    # Rechtsklicke waehrend der Aufnahme — gezaehlt, nicht aufgezeichnet: der
    # Autoclicker kann keinen ausfuehren, aber wer sie im Spiel gebraucht hat,
    # soll am Ende hoeren, dass sie in der Sequenz fehlen.
    recording_right_clicks: int = 0
    # Vorgaben einer im Studio gestarteten Aufnahme. Leer bedeutet: klassischer
    # TUI-Weg mit den bisherigen Konsolenfragen beim Stoppen.
    recording_ui_name: str = ""
    recording_ui_cycles: int = 0
    recording_ui_description: str = ""
    # Ziel einer Einfüge-Aufnahme (Studio-Knopf "Ab hier aufnehmen"): das Dict aus
    # `locate_step()` (file/phase/phase_index/block). Gesetzt heisst: die
    # aufgezeichneten Schritte werden beim Stoppen NICHT zu einer neuen Sequenz,
    # sondern hinter diesen Block in die bestehende Datei gespleisst. Leer (None)
    # ist der Normalfall jeder anderen Aufnahme.
    recording_insert: Optional[dict] = None

    # Punkte nachklicken (Kalibrier-Runde, Maus-Hook wie bei der Aufnahme).
    # Rein transient: die Runde beschreibt einen Vorgang, keinen Bestand — sie
    # wird nie gespeichert. Was sie ERGIBT, steht danach in sequence.json.
    reclick_active: bool = False
    # Pausiert: Klicks gehen durch, ohne einen Punkt zu setzen. Dafür da, dass
    # man zwischendurch im Spiel navigieren kann (Dialog wegklicken, scrollen),
    # ohne dass die Runde einen Punkt verbraucht.
    reclick_paused: bool = False
    # Die Punkt-IDs in der Reihenfolge, in der die Sequenz sie klickt.
    reclick_points: list = field(default_factory=list)
    # Wie viele davon schon geprüft sind (= len(reclick_done)), für die Anzeige.
    reclick_index: int = 0
    # Was die Runde ERGEBEN hat: (Punkt-ID, alt, neu, Farbe) je gesetztem Punkt.
    # Das ist kein Protokoll, sondern das Ergebnis selbst — die Punkte werden
    # erst beim Übernehmen daraus geschrieben. Bis dahin ist ein Abbruch
    # folgenlos, und „nichts passiert" bleibt von „alles gleich geblieben"
    # unterscheidbar.
    reclick_set: list = field(default_factory=list)
    # Was die Runde GETAN hat: (Punkt-ID, Art) je erledigtem Punkt, in der
    # Reihenfolge des Durchgangs. Art ist "passt", "gesetzt", "uebersprungen"
    # oder "fehlt". Ableiten liesse sich das NICHT: ein bestaetigter Punkt
    # (innerhalb MATCH_TOLERANCE) landet bewusst nicht in `reclick_set`,
    # und ohne diese Liste saehe er im Fenster genauso aus wie ein
    # uebersprungener. Reine Anzeige — das Ergebnis steht weiterhin in
    # `reclick_set`.
    reclick_history: list = field(default_factory=list)
    # Wie viele Stellen die Runde NICHT erreicht (beobachtete Pixel, ELSE).
    # Steht im Banner und im Studio — eine Runde, die schweigt, was sie
    # auslaesst, sieht vollstaendiger aus als sie ist.
    reclick_other: int = 0
    # Der Fenstertitel, in dem ein Klick als Punkt zählt (aus
    # `window_focus_title`). **Ohne den frisst die Runde jeden Klick** — auch den
    # auf das Studio-Fenster, die Konsole oder ein Schliessen-Kreuz, und schreibt
    # dessen Stelle in den Punkt. Leer = kein Filter (Fenster nicht gefunden).
    reclick_target: str = ""
    # Woher die Reihenfolge kam — nur für die Anzeige. Die Runde arbeitet auf
    # Punkten; welche Sequenz sie sortiert hat, ändert daran nichts (und die
    # geladene Sequenz wechselt dadurch ausdrücklich NICHT).
    reclick_name: str = ""
    # Das Ergebnis der beendeten Runde (`RoundResult` in `editors/_round_result.py`),
    # solange es auf „Übernehmen“ oder „Verwerfen“ wartet.
    reclick_review: Optional[object] = None
    # Stand der Sequenzdatei beim Start (`file_key()`): hat sie inzwischen jemand
    # geändert, darf die Runde nicht darüberschreiben.
    reclick_file: str = ""
    # Die Runde darf aus dem Studio eine andere als die aktive Sequenz erhalten.
    # Ihr eigener Punkt-Pool bleibt deshalb als expliziter Laufzeitkontext hier.
    reclick_sequence: Optional[Sequence] = None
    # **Die Runde ist ein Lauf** (`editors/reclick.py`): der Worker spielt eine
    # Kopie der Sequenz ab (`reclick_run`), mit allen Wartezeiten, Scans und
    # Wiederholungen. Vor jedem Klick fragt er `click_gate` (unten); die Runde
    # prüft dort die Farbe und hält nur bei einer geänderten Stelle an.
    reclick_run: Optional[Sequence] = None
    # Neue und entfernte Klicks der Runde (`RoundSteps` in `editors/_round_steps.py`).
    reclick_steps: Optional[object] = None
    # Was mit den Item-Scans war (`RoundScans` in `editors/_round_scans.py`).
    reclick_scans: Optional[object] = None
    # „Hier fehlt ein Klick“: der Lauf steht, der nächste Klick ist der neue
    # Knopf. `reclick_added` ist dieser Klick (x, y, Farbe), bis die
    # Hauptschleife ihn einträgt; danach fängt der Lauf an seiner Stelle neu an.
    reclick_adding: bool = False
    reclick_added: Optional[tuple] = None
    reclick_restart: bool = False
    # Die vor der Runde geladene Sequenz — danach wird sie wieder aktiviert,
    # denn die Runde selbst wechselt die geladene Sequenz nicht.
    reclick_previous: Optional[Sequence] = None
    # Der Thread, in dem der Lauf der Runde steckt; `stop_reclick` wartet auf ihn.
    reclick_thread: Optional[threading.Thread] = None
    # Punkte, die in dieser Runde schon geprüft sind: jeder weitere Klick darauf
    # geht ohne Prüfung durch (nach dem ersten Mal stimmt er ja).
    reclick_done: set = field(default_factory=set)
    # Punkte, die von Hand gesetzt werden müssen: wer mit Zurück auf einen geht,
    # will ihn nicht von der Runde bestätigt sehen.
    reclick_manual: set = field(default_factory=set)
    # Punkte, die eine frühere Runde schon gezeigt hat: {Sequenz: {Punkt-ID:
    # (x, y)}}. Sie bekommen keine eigene Reagierzeit mehr, solange ihre Farbe
    # passt. Gilt, bis das Programm endet — gespeichert wird es nicht.
    reclick_known: dict = field(default_factory=dict)
    # Bestätigte Stellen, deren Farbe sich geändert hat: {Punkt-ID: neue Farbe}.
    reclick_colors: dict = field(default_factory=dict)
    # Der Punkt, den der Lauf gerade prüft (Anzeige).
    reclick_current: Optional[int] = None
    # (Punkt-ID, gesehene Farbe, "click" oder "wait"), solange ein Klick des
    # Nutzers zählt — während der Wartezeit vor dem Klick, der Reagierphase und
    # solange der Lauf auf ihn wartet. Alle anderen Klicks (auch die des Laufs
    # selbst) ignoriert der Hook.
    reclick_check: Optional[tuple] = None
    # Was an dieser Stelle gerade gilt (`PHASE_*` in `editors/reclick.py`) und
    # bis wann (Wanduhr) — fürs Studio und dafür, ob ESC der Runde gehört.
    reclick_phase: str = ""
    reclick_until: Optional[float] = None
    # Die laufende `Reaction` (`editors/_reaction.py`) und die Bilder der Runde
    # (`RoundShots` in `editors/_round_shots.py`).
    reclick_reaction: Optional[object] = None
    reclick_shots: Optional[object] = None
    # Wartezeit des Blocks, die die Runde übernommen hat (`wait_gate`).
    reclick_delay: float = 0.0
    # Hält der Nutzer die Maustaste noch? Erst danach darf der Zeiger weiter:
    # sonst würde aus seinem Klick ein Ziehen.
    reclick_pressed: bool = False
    # Die Antwort an den wartenden Lauf: (x, y, Farbe) oder "keep".
    reclick_answer: Optional[object] = None
    reclick_answered: threading.Event = field(default_factory=threading.Event)
    # Vor jedem Klick-Schritt ruft der Worker diese Funktion, wenn gesetzt:
    # `gate(state, step)` → "click" (klicken), "done" (schon geklickt), "stop".
    # Gesetzt nur von der Klick-Runde; sonst None und ohne jede Wirkung.
    click_gate: Optional[Callable] = None
    # Dasselbe für das Farb-Warten: `gate(state, step, erfüllt, abgelaufen)` →
    # None (normal), GATE_HOLD (weiter warten) oder ein Gate, das den Schritt
    # entscheidet. Prüft die Warte-Punkte, die die Runde sonst nie erreicht.
    color_gate: Optional[Callable] = None
    # Vor der Wartezeit eines Klick-Schritts: `gate(state, step, Sekunden)` →
    # True heisst, die Runde wartet selbst (in `click_gate`), weil währenddessen
    # schon reagiert werden darf.
    wait_gate: Optional[Callable] = None
    # Nach einem Klick des Laufs: `after(state, step)` — fürs Nachher-Bild.
    after_click: Optional[Callable] = None
    # Nach einem Item-Scan: `gate(state, step, report, wiederholt?)` → GATE_RUN
    # (weiter), GATE_HOLD (noch einmal scannen) oder GATE_STOP.
    scan_gate: Optional[Callable] = None
    # Ob die Runde am aktuellen Warte-Punkt schon gesagt hat, dass die Zeit um ist.
    reclick_wait_prompted: bool = False
    # Der Block, den der Worker gerade ausführt — None dazwischen.
    run_step: Optional[SequenceStep] = None
    # Wie der letzte Lauf endete: (regulär?, Grund) — gesetzt vom Worker beim
    # Aufräumen, geleert von `launch_worker()`. Die Klick-Runde nennt den Grund.
    run_end: Optional[tuple] = None
