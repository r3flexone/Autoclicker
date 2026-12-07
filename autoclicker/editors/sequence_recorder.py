"""Sequenz-Aufnahme: Zeichnet echtes Spielen auf und baut daraus eine Sequenz.

Start/Stop über CTRL+ALT+J. Aufgezeichnet werden Linksklicks (Position,
Zeitstempel, Pixelfarbe), Tastendrücke und die Marker (siehe CLAUDE.md). Das
Mausrad war einmal dabei und ist ersatzlos gestrichen: es drehte in Idle Clans
nur die Ansicht und blähte jede Aufnahme mit Schritten auf, die nichts tun.

Alles muss mit EINEM globalen Tastendruck gehen — während der Aufnahme steht der
Nutzer im Spiel, nicht in der Konsole.
"""

import re
import time
from datetime import datetime
from pathlib import Path

from ..models import (
    AutoClickerState, Sequence, LoopPhase, SequenceStep, ClickPoint, WaitCondition,
    RecordEvent, REC_CLICK, REC_KEY, REC_WAIT_COLOR, REC_SCREENSHOT,
    REC_REGION, REC_WATCH, REC_PHASE,
)
from ..winapi import (
    install_mouse_hook, remove_mouse_hook, install_keyboard_hook, remove_keyboard_hook,
    get_cursor_pos,
)
from ._click_window import clicked_window
from ..imaging import get_pixel_color, capture_surface, click_surface
from ..config import CONFIG, RECORD_STATUS_FILE
from ..utils import (
    safe_input, col, ok, err, warn, is_cancel, hint, describe_color,
    atomic_write, compact_json,
)
from ..persistence.sequences import (
    save_sequence_file, ensure_sequences_dir,
    sequence_file, locate_step, activate_sequence,
    confirm_new_sequence_name, free_sequence_name,
)


# Klicks die schneller als dieser Abstand (Sekunden) aufeinander folgen sind
# fast immer versehentliche Doppel-/Zitterklicks — beim Stoppen wird darauf
# hingewiesen (nicht automatisch gelöscht, um echte Doppelklicks zu erhalten).
_FAST_CLICK_GAP = 0.08

_RECORDING_STATUS = Path(RECORD_STATUS_FILE)
_ANSI = re.compile(r"\x1b\[[0-9;]*m")

# Dieselben Griffe zeigt das Studio im Werkzeug „Sequenz aufnehmen". Eine
# zentrale Liste verhindert, dass dort eine Taste fehlt oder anders beschrieben
# ist als in der Konsole, in der die Aufnahme tatsächlich läuft.
RECORDING_HOTKEYS = (
    ("CTRL+ALT+J", "starten / beenden",
     "beim Beenden werden die Ereignisse zu Blöcken"),
    ("CTRL+ALT+H", "pausieren / fortsetzen",
     "im Spiel navigieren — weder Klicks noch Zeit zählen"),
    ("CTRL+ALT+U", "zurücknehmen", "das letzte Ereignis verwerfen"),
    ("CTRL+ALT+SHIFT+M", "auf Farbe warten",
     "der nächste Klick wartet auf die dort aufgenommene Farbe"),
    ("CTRL+ALT+SHIFT+D", "Screenshot", "Vollbild an dieser Stelle im Ablauf"),
    ("CTRL+ALT+SHIFT+R", "Screenshot-Bereich",
     "zweimal drücken: erste und zweite Ecke"),
    ("CTRL+ALT+SHIFT+B", "Pixel beobachten",
     "auf die Farbe unter der Maus warten, ohne dort zu klicken"),
    ("CTRL+ALT+SHIFT+P", "Neue Phase",
     "ab hier die nächste Loop-Phase — beliebig oft"),
)


def _color_text(color) -> str:
    """Farbname ohne Konsolensteuerzeichen für die Weboberfläche."""
    if not color:
        return ""
    text = _ANSI.sub("", describe_color(color)).strip()
    return text[1:].strip() if text.startswith("█") else text


def _status_events(events: list) -> list[dict]:
    """Die letzten drei Ereignisse als feste, webtaugliche Ausgabezeilen."""
    start = max(0, len(events) - 3)
    out = []
    for i in range(start, len(events)):
        event = events[i]
        delay = None if i == 0 else round(event.t - events[i - 1].t, 2)
        out.append({
            "number": i + 1,
            "text": str(event),
            "time": "sofort" if delay is None else f"+{delay:.2f}s",
            "color": list(event.color) if event.color else None,
            "color_text": _color_text(event.color),
        })
    return out


def _write_status(state: AutoClickerState, events: list | None = None,
                       active: bool | None = None, busy: bool = False) -> None:
    """Überschreibt den Live-Stand; Fehler dürfen die Aufnahme nie stören.

    `busy` heisst „gestoppt, aber die Blöcke sind noch nicht geschrieben" —
    s. `stop_recording()`.
    """
    try:
        with state.lock:
            listing = list(state.recording_events) if events is None else list(events)
            running = state.recording_active if active is None else active
            paused = state.recording_paused
            name = state.recording_ui_name
            right_clicks = state.recording_right_clicks
        atomic_write(_RECORDING_STATUS, compact_json({
            "active": bool(running),
            "busy": bool(busy),
            "paused": bool(paused and running),
            "name": name,
            "count": len(listing),
            "right_clicks": right_clicks,
            "events": _status_events(listing),
            "stamp": time.time(),
        }))
    except (OSError, TypeError, ValueError, AttributeError):
        pass


def _report_event(event: RecordEvent, idx: int, delay: float | None) -> None:
    """Eine Zeile pro aufgezeichnetem Ereignis — der Nutzer sieht nur die Konsole."""
    color = f" {describe_color(event.color)}" if event.color else ""
    time_value = "sofort" if delay is None else f"+{delay:.2f}s"
    print(f"  {col('[REC]', 'red')} #{idx} {event}  {time_value}{color}")


def _append_event(state: AutoClickerState, event: RecordEvent) -> bool:
    """Hängt ein Ereignis an die Aufnahme. False = Aufnahme aus oder pausiert.

    **Die Uhr der Aufnahme steht in der Pause.** Der Zeitstempel kommt als
    `time.monotonic()` an; abgezogen wird, was alle Pausen bisher gedauert
    haben. Ohne das zählte CTRL+ALT+H zwar keine Klicks, aber die Zeit: wer
    fünf Minuten pausierte, um im Spiel etwas nachzusehen, bekam einen Block,
    der beim Abspielen fünf Minuten wartet. Die Zeit VOR der Pause und NACH
    ihr bleibt — sie ist echte Spielzeit.
    """
    with state.lock:
        if not state.recording_active or state.recording_paused:
            return False
        event.t -= state.recording_paused_for
        previous = state.recording_events[-1] if state.recording_events else None
        delay = None if previous is None else round(event.t - previous.t, 2)
        state.recording_events.append(event)
        idx = len(state.recording_events)
        events = list(state.recording_events)
    _write_status(state, events)
    _report_event(event, idx, delay)
    return True


def _on_click_factory(state: AutoClickerState):
    """Erstellt den Klick-Callback für den Maus-Hook."""
    def _on_click(x: int, y: int, color) -> None:
        # Start/Stopp sind im Studio echte Knöpfe. Deren Klick darf nicht als
        # Spielaktion im Ergebnis landen. Andere Fenster werden bewusst nicht
        # pauschal gefiltert, damit der freie TUI-Weg unverändert bleibt.
        #
        # **Gefragt wird das Fenster UNTER dem Klick, nicht der Vordergrund.**
        # Hier stand `get_foreground_window_title()`, und damit fehlte in
        # JEDER Studio-Aufnahme der erste Klick: der Knopf „Aufnahme starten"
        # liegt im Studio, also ist das Studio vorn — und der erste Klick ins
        # Spiel holt es erst nach vorn. Im Hook steht zu dem Zeitpunkt noch das
        # Studio als Vordergrund, der Klick galt als Studio-Klick und flog raus.
        # Am Ende dasselbe umgekehrt: „Aufnahme stoppen" bei vorn stehendem
        # Spiel kam als Spielklick in die Sequenz (gemessen an einer echten
        # Aufnahme: letzter Schritt `(1347, 709)`, Farbe `#1C2333` = das
        # Panel-Grau des Studios). Derselbe Fehler wie einmal in der
        # Klick-Runde, deshalb derselbe Helfer.
        if "sequenz-studio" in clicked_window(x, y).casefold():
            return
        with state.lock:
            if not state.recording_active or state.recording_paused:
                return
        # Der Ausschnitt muss HIER entstehen: beim Stoppen steht längst etwas
        # anderes auf dem Schirm. Er entscheidet später, ob ein vorhandener
        # Punkt auf demselben Knopf liegt (`points_for_events`).
        _append_event(state, RecordEvent(REC_CLICK, time.monotonic(), x, y, color,
                                         patch=capture_surface(x, y)))
    return _on_click


def _on_right_click_factory(state: AutoClickerState):
    """Erstellt den Rechtsklick-Callback: zählen, nicht aufzeichnen.

    Der Autoclicker kann keinen Rechtsklick ausführen — ihn mitzuschneiden
    hiesse, etwas aufzunehmen, das beim Abspielen zum Linksklick würde. Still
    zu schweigen war aber der schlechtere Fehler: wer im Spiel rechts geklickt
    hat, bekam eine Sequenz, der ein Schritt fehlt, ohne dass es jemand sagte.
    Gezählt wird nach denselben Regeln wie beim Linksklick (nicht pausiert,
    nicht im Studio-Fenster), gesagt wird es beim Stoppen.
    """
    def _on_right_click(x: int, y: int) -> None:
        if "sequenz-studio" in clicked_window(x, y).casefold():
            return
        with state.lock:
            if not state.recording_active or state.recording_paused:
                return
            state.recording_right_clicks += 1
            count = state.recording_right_clicks
        _write_status(state)
        print(f"  {col('[REC]', 'red')} Rechtsklick #{count} — "
              f"{hint('nicht aufgezeichnet, der Autoclicker kann keinen ausführen')}")
    return _on_right_click


def _on_key_factory(state: AutoClickerState):
    """Erstellt den Tasten-Callback. `name` ist bereits ein send_key()-Name."""
    def _on_key(name: str) -> None:
        _append_event(state, RecordEvent(REC_KEY, time.monotonic(), key=name))
    return _on_key


def mark_color(state: AutoClickerState) -> None:
    """Setzt einen Warte-Marker (CTRL+ALT+SHIFT+M): "ab hier warte ich".

    Er hat keine eigene Stelle — beim Drücken parkt die Maus zufällig irgendwo.
    Gewartet wird auf die Farbe des Klicks, der als nächstes kommt; der Marker
    hält also nur die Uhr an. Für eine Stelle, die man NICHT klickt:
    `mark_watch()`.
    """
    if not _recording_running(state):
        return
    _append_event(state, RecordEvent(REC_WAIT_COLOR, time.monotonic()))


def mark_screenshot(state: AutoClickerState) -> None:
    """Setzt einen Screenshot-Marker (CTRL+ALT+SHIFT+D): Vollbild an dieser Stelle.

    Wird ein eigener Schritt (anders als der Warte-Marker): keine Folge-Aktion,
    an die er sich hängen könnte. Für einen Bereich: `mark_region()`.
    """
    if not _recording_running(state):
        return
    _append_event(state, RecordEvent(REC_SCREENSHOT, time.monotonic()))


def _recording_running(state: AutoClickerState) -> bool:
    """True = es wird gerade aufgezeichnet. Meldet selbst, wenn nicht.

    Jeder Marker braucht dieselbe Vorprüfung: keine Aufnahme heisst, es gibt nichts zu
    markieren, und pausiert heisst, der Nutzer navigiert gerade absichtlich vorbei.
    """
    with state.lock:
        if not state.recording_active:
            print(f"\n{hint('Keine Aufnahme aktiv — CTRL+ALT+J startet eine.')}")
            return False
        paused = state.recording_paused
    if paused:
        print(f"\n{hint('Aufnahme pausiert — CTRL+ALT+H setzt sie fort.')}")
        return False
    return True


def mark_region(state: AutoClickerState) -> None:
    """Setzt eine Bereichs-Ecke (CTRL+ALT+SHIFT+R). Zwei Ecken = ein Rechteck.

    Die Mausposition ist hier — anders als beim Warte-Marker — bewusst
    angefahren und darf deshalb verwendet werden. Gefaltet wird beim Stoppen
    in `merge_regions()`.
    """
    if not _recording_running(state):
        return
    x, y = get_cursor_pos()
    _append_event(state, RecordEvent(REC_REGION, time.monotonic(), x, y))


def mark_watch(state: AutoClickerState) -> None:
    """Warten auf die Farbe UNTER der Maus, ohne dorthin zu klicken (CTRL+ALT+SHIFT+B).

    Entspricht `wait pixel` im Editor. Unterschied zu CTRL+ALT+SHIFT+M: dort steht die
    Maus zufällig, hier legt man sie absichtlich auf das Beobachtete.
    """
    if not _recording_running(state):
        return
    x, y = get_cursor_pos()
    color = get_pixel_color(x, y)
    if color is None:
        print(f"\n{err('Farbe an der Mausposition nicht lesbar — nichts aufgezeichnet.')}")
        return
    _append_event(state, RecordEvent(REC_WATCH, time.monotonic(), x, y, color))


def mark_phase(state: AutoClickerState) -> None:
    """Setzt eine Phasengrenze (CTRL+ALT+SHIFT+P): ab hier die nächste Phase.

    Jeder Druck macht eine neue Loop-Phase auf, ohne Obergrenze. Vorher trennte
    der erste Druck INIT von LOOP und der zweite LOOP von END; beim dritten
    stand da "mehr Phasen kann die Aufnahme nicht", und wer vier Abschnitte
    gespielt hatte, musste sie hinterher im Studio von Hand auseinanderziehen.
    Genau der Marker, der sich am wenigsten nachholen lässt — der
    Konsolen-Editor kann keinen Schritt in eine andere Phase verschieben.

    INIT und END befüllt die Aufnahme nicht mehr. Beide waren an dieser Stelle
    eine Vermutung darüber, was gemeint ist; welche Phase einmalig laufen soll,
    sagt man im Studio an der Phase selbst.

    Bei einer Einfüge-Aufnahme ("Ab hier aufnehmen") ergibt der Marker keinen
    Sinn: eingefügt wird immer in genau eine bestehende Phase, eine zweite
    entstünde daneben und ihre Schritte landeten nirgends.
    """
    if not _recording_running(state):
        return
    with state.lock:
        inserting = state.recording_insert is not None
    if inserting:
        print(f"\n{hint('Einfüge-Aufnahme bleibt in einer Phase — keine neue Grenze möglich.')}")
        return
    with state.lock:
        placed = sum(1 for ev in state.recording_events if ev.kind == REC_PHASE)
    _append_event(state, RecordEvent(REC_PHASE, time.monotonic()))
    print(f"       {hint(f'ab hier: Phase {placed + 2}')}")


def discard_last(state: AutoClickerState) -> None:
    """Nimmt das zuletzt aufgezeichnete Ereignis zurück (CTRL+ALT+U während Aufnahme).

    Derselbe Hotkey wie das Zurücknehmen eines Punktes: die Bedeutung ist dieselbe
    ("das eben war nichts"), nur der Gegenstand hängt am Zustand. Das spart einen
    eigenen Buchstaben — und es sind ohnehin nur noch vier frei.
    """
    with state.lock:
        removed_count = state.recording_events.pop() if state.recording_events else None
        remainder = len(state.recording_events)
        events = list(state.recording_events)
    if removed_count is None:
        print(f"\n{col('[UNDO]', 'yellow')} Nichts aufgezeichnet, nichts zurückzunehmen.")
        return
    _write_status(state, events)
    print(f"\n{col('[UNDO]', 'yellow')} Verworfen: {removed_count}  "
          f"{hint(f'({remainder} übrig)')}")


def start_recording(state: AutoClickerState, *, name: str = "", cycles: int = 0,
                    description: str = "") -> None:
    """Startet die Aufnahme; mit Namen ohne spätere Konsolen-Rückfragen."""
    with state.lock:
        if state.is_running:
            print(f"\n{err('Stoppe zuerst den Klicker')} {hint('(CTRL+ALT+S)')}")
            return
        if state.recording_active:
            return
        state.recording_active = True
        state.recording_paused = False
        state.recording_pause_since = None
        state.recording_paused_for = 0.0
        state.recording_events = []
        state.recording_right_clicks = 0
        state.recording_ui_name = str(name or "").strip()
        state.recording_ui_cycles = max(0, int(cycles or 0))
        state.recording_ui_description = str(description or "").strip()

    with state.lock:
        inserting = state.recording_insert is not None

    if install_mouse_hook(_on_click_factory(state), _on_right_click_factory(state)):
        # Die Tastatur ist die Kür: klappt sie nicht, laeuft die Aufnahme trotzdem —
        # nur eben ohne Tastendrücke. Umgekehrt waere eine Aufnahme ohne Klicks sinnlos.
        keys_list = install_keyboard_hook(_on_key_factory(state))
        kinds = "Linksklick"
        if keys_list:
            kinds += ", Tastendruck"
        print(f"\n{col('╔══ AUFNAHME GESTARTET ══╗', 'red')}")
        if inserting:
            print(hint("  Wird beim Stoppen HINTER dem gewählten Block eingefügt — "
                       "keine neue Sequenz."))
        print("  Klicke die gewünschten Positionen im Spiel.")
        print(f"  Aufgezeichnet: {kinds} "
              f"{hint('(Rechtsklicks werden nur gezählt — der Autoclicker kann keine)')}")
        for key, action, label in RECORDING_HOTKEYS:
            if inserting and key == "CTRL+ALT+J":
                label = "beim Beenden landen die Blöcke hinter dem gewählten"
            print(f"  {action + ':':24} {col(key, 'yellow')} "
                  f"{hint('(' + label + ')')}")
        if not keys_list:
            print(f"  {warn('Tastatur-Hook nicht installierbar — Tastendrücke fehlen.')}")
        else:
            print(hint("  Tasten mit CTRL oder ALT werden nicht aufgezeichnet —"))
            print(hint("  dort liegen die Hotkeys der App."))
        _write_status(state)
    else:
        with state.lock:
            state.recording_active = False
            state.recording_paused = False
            state.recording_events = []
            state.recording_right_clicks = 0
            state.recording_ui_name = ""
            state.recording_ui_cycles = 0
            state.recording_ui_description = ""
        print(f"\n{err('Maus-Hook konnte nicht installiert werden!')}")
        print("  Mögliche Ursache: Administratorrechte erforderlich.")
        _write_status(state, [], active=False)


def points_for_events(events: list,
                      existing: list[ClickPoint] | None = None) -> tuple[dict, list[ClickPoint]]:
    """Sorgt dafür, dass jedes aufgenommene Ereignis mit Stelle einen Punkt hat.

    Gibt `({event_index: point_id}, NEUE Punkte)` zurück; ein Punkt an
    derselben Stelle wird wiederverwendet. Muss VOR dem Bauen der Schritte
    laufen, damit die über `point_id` referenzieren statt eigene Koordinaten zu
    halten.

    `existing` ist der Punkte-Bestand einer bereits gespeicherten Sequenz — bei
    einer Einfüge-Aufnahme ("Ab hier aufnehmen") reicht die Zusicherung sonst
    nicht: ohne ihn als Dedup-Kontext bekäme ein Klick auf einen schon
    vorhandenen Punkt einen zweiten, und die nächste ID kollidierte mit einer
    schon vergebenen. Zurückgegeben werden trotzdem nur die NEUEN Punkte —
    `existing` bleibt unverändert und wird vom Aufrufer selbst angehängt.

    Keinen Punkt bekommen: Tastendrücke, Warte-Marker (benutzen den Punkt des
    folgenden Klicks), Screenshot-Marker und Phasengrenzen. Der
    Beobachtungs-Marker bekommt einen — seine Stelle ist bewusst gewählt.

    **Ein Punkt heisst `P<ID>`, nicht nach seiner Sequenz.** Er trug einmal den
    Sequenznamen als Vorsatz (`aufnahme_214638 3`), und das war schon vor dem
    Umzug auf Besitzeinheiten nur halb richtig: seither liegt er ohnehin IN
    dieser Sequenz, der Vorsatz sagt also nichts — er wird beim Umbenennen der
    Sequenz falsch, und richtigstellen hiesse, jeden Punkt einzeln anzufassen.
    Die Nummer ist die **Punkt-ID**, nicht der Ereignis-Index: sonst hiesse der
    dritte Punkt einer Aufnahme mit Tastendrücken `P7`, während die Liste `#3`
    daneben schreibt.

    Weder `state` noch der Sequenzname kommen hier noch vor, und das ist die
    Zusicherung: der Punkt-Pool entsteht **allein aus den Ereignissen**. Ein
    `state` in der Signatur war der Weg, auf dem die Punkte einer anderen
    Sequenz hineinlecken konnten.
    """
    from ..persistence.sequences import point_at_position
    pool = list(existing) if existing else []
    point_id_for: dict[int, int] = {}
    points: list[ClickPoint] = []
    for i, ev in enumerate(events):
        if ev.kind in (REC_KEY, REC_WAIT_COLOR, REC_SCREENSHOT, REC_PHASE):
            continue
        # Die Fläche um den Klick entscheidet, was "derselbe Knopf" ist — der
        # Radius allein trug bei Klicks von Hand nicht (s. point_at_position).
        # Bevorzugt wird, was dieser Durchgang schon vergeben hat: derselbe
        # Knopf bekommt so in der ganzen Aufnahme denselben Punkt.
        surface = click_surface(ev.patch, ev.x, ev.y, ev.color, CONFIG.punkt_farbtoleranz)
        match = point_at_position(pool, ev.x, ev.y, ev.color, surface=surface,
                                  prefer=point_id_for.values())
        if match is not None:
            point_id_for[i] = match.id
            continue
        pid = max((p.id for p in pool), default=0) + 1
        point = ClickPoint(ev.x, ev.y, f"P{pid}", pid,
                           color=ev.color, source="Aufnahme")
        pool.append(point)
        points.append(point)
        point_id_for[i] = pid
    return point_id_for, points


def merge_regions(events: list) -> tuple[list, int]:
    """Faltet je zwei Bereichs-Ecken zu EINEM Screenshot-Ereignis mit Rechteck.

    Läuft als erster Schritt beim Stoppen; danach kennt niemand mehr
    `REC_REGION`. Zeitstempel ist der der ersten Ecke, das Rechteck wird
    normalisiert. Eine einzelne Ecke wird verworfen und gemeldet — still zu
    Vollbild zu degradieren wäre etwas anderes als das Gewollte.

    Gibt `(bereinigte Ereignisse, Anzahl verworfener Einzel-Ecken)` zurück.
    """
    keep, discarded = [], 0
    remaining = None
    for ev in events:
        if ev.kind != REC_REGION:
            keep.append(ev)
            continue
        if remaining is None:
            remaining = ev
            continue
        x1, x2 = sorted((remaining.x, ev.x))
        y1, y2 = sorted((remaining.y, ev.y))
        keep.append(RecordEvent(REC_SCREENSHOT, remaining.t, region=(x1, y1, x2, y2)))
        remaining = None
    if remaining is not None:
        discarded = 1
    return keep, discarded


def phase_boundaries(events: list) -> tuple[list, list[int]]:
    """Zieht die Phasengrenzen aus dem Ereignisstrom heraus.

    Gibt `(Ereignisse OHNE Grenzen, Schnittstellen als Schritt-Indizes)` zurück.
    Entfernt statt übersprungen: sonst wäre eine Grenze das „vorherige Ereignis"
    des nächsten Schritts und dessen Wartezeit begänne am Tastendruck. Gezählt
    wird in Schritten, denn Warte-Marker erzeugen keinen eigenen.
    """
    keep, limits = [], []
    created_ones = 0
    for ev in events:
        if ev.kind == REC_PHASE:
            limits.append(created_ones)
            continue
        if ev.kind != REC_WAIT_COLOR:
            created_ones += 1
        keep.append(ev)
    return keep, limits


def _loop_phase_name(number: int) -> str:
    """Name der n-ten Loop-Phase — für die Datei (build_phases) wie für die Anzeige danach."""
    return "Loop" if number == 1 else f"Loop {number}"


def build_phases(steps: list, limits: list[int]) -> list:
    """Schneidet die fertige Schrittliste an den Grenzen in Loop-Phasen.

    Ohne Grenze bleibt alles in EINER Phase — exakt das bisherige Verhalten.
    Jede Grenze macht eine weitere auf; eine Obergrenze gibt es nicht.

    Leere Abschnitte fallen weg: zweimal hintereinander gedrückt ist derselbe
    Wunsch, zweimal geäussert — dieselbe Regel wie bei zwei Warte-Markern
    hintereinander. Bleibt gar nichts übrig, kommt trotzdem eine leere Phase
    zurück; eine Sequenz ohne jede Loop-Phase hat keine Stelle, an der man
    danach etwas einfügen könnte.
    """
    cuts = [0] + [min(g, len(steps)) for g in limits] + [len(steps)]
    phases = []
    for beginning, end_ in zip(cuts, cuts[1:]):
        part = list(steps[beginning:end_])
        if not part:
            continue
        phases.append(LoopPhase(name=_loop_phase_name(len(phases) + 1), steps=part, repeat=1))
    if not phases:
        phases.append(LoopPhase(name=_loop_phase_name(1), steps=[], repeat=1))
    return phases


def check_markers(events: list) -> tuple[list, int]:
    """Wirft Warte-Marker weg, die sich an nichts hängen können.

    Ein Marker braucht einen Klick nach sich — von dort holt er Stelle und Farbe. Zwei hintereinander sind derselbe Wunsch, zweimal geäussert.

    Gibt `(bereinigte Ereignisse, Anzahl verworfener)` zurück.
    """
    keep, discarded = [], 0
    for i, ev in enumerate(events):
        if ev.kind == REC_WAIT_COLOR:
            next_item = events[i + 1] if i + 1 < len(events) else None
            if next_item is None or next_item.kind != REC_CLICK:
                discarded += 1
                continue
        keep.append(ev)
    return keep, discarded


def steps_from_events(events: list, point_id_for: dict) -> list:
    """Baut die SequenceSteps.

    Ein Warte-Marker wird kein eigener Schritt: er hängt sich an den folgenden
    Klick und macht daraus „warte auf die Farbe dieser Stelle, dann klicke sie"
    (ein Punkt, zweimal referenziert). Die Zeit bis zum Marker bleibt Wartezeit,
    die Zeit danach fällt weg — sie ist genau das, was die Bedingung ersetzt.

    Screenshot- und Beobachtungs-Marker werden dagegen eigene Schritte.

    Erwartet Ereignisse, die `merge_regions()`, `phase_boundaries()` und
    `check_markers()` schon durchlaufen haben.
    """
    steps = []
    for i, ev in enumerate(events):
        if ev.kind == REC_WAIT_COLOR:
            continue                      # geht in den naechsten Schritt ein
        delay = 0.0 if i == 0 else round(ev.t - events[i - 1].t, 2)
        condition = None
        before = events[i - 1] if i > 0 else None
        if before is not None and before.kind == REC_WAIT_COLOR:
            pid = point_id_for.get(i)
            condition = WaitCondition(point_id=pid)
            # Uhr anhalten: die Zeit bis zum MARKER zaehlt, die danach ist das Warten.
            before_that = events[i - 2] if i > 1 else None
            delay = 0.0 if before_that is None else round(before.t - before_that.t, 2)

        pid = point_id_for.get(i)
        if ev.kind == REC_KEY:
            steps.append(SequenceStep(delay_before=delay, key_press=ev.key))
        elif ev.kind == REC_SCREENSHOT:
            # Kein Klick, keine Stelle. `region` ist None (CTRL+ALT+SHIFT+D = Vollbild)
            # oder das aus zwei Ecken gefaltete Rechteck (CTRL+ALT+SHIFT+R).
            r = ev.region
            steps.append(SequenceStep(
                delay_before=delay, screenshot_only=True, screenshot_region=r,
                name=(f"Screenshot ({r[0]},{r[1]})→({r[2]},{r[3]})" if r
                      else "Screenshot (Vollbild)")))
        elif ev.kind == REC_WATCH:
            # Warten, bis die Farbe an DIESER Stelle da ist — ohne hinzuklicken.
            # `wait_only=True` und kein `point_id` am Schritt: das Ziel ist ein
            # Prüf-Pixel, kein Klickziel. Genau das baut `wait pixel` im Editor.
            steps.append(SequenceStep(
                delay_before=delay, wait_only=True, name="Beobachten",
                recorded_color=ev.color,
                wait_condition=WaitCondition(point_id=point_id_for.get(i))))
        else:
            steps.append(SequenceStep(x=ev.x, y=ev.y, delay_before=delay,
                                      name=f"Klick {len(steps) + 1}",
                                      recorded_color=ev.color, point_id=pid,
                                      wait_condition=condition))
    return steps


def _finish_insert_recording(state: AutoClickerState, events: list, target: dict) -> str | None:
    """Fügt die aufgenommenen Schritte HINTER dem Ziel-Block in seine Sequenz ein.

    Anders als eine normale Aufnahme entsteht keine neue Sequenz: `target` (aus
    `locate_step()`: file/phase/phase_index/block) zeigt auf den Block, hinter
    dem eingefügt wird — geladen wird dieselbe Datei noch einmal von Platte,
    damit hier nicht mit einem Stand gearbeitet wird, der inzwischen anderswo
    geändert wurde. Vorhandene Punkte an gleicher Stelle werden wiederverwendet
    (`points_for_events` mit dem Punkte-Bestand der Sequenz als Dedup-Kontext).
    """
    seq, steps_list, block = locate_step(target)
    if seq is None:
        return None

    # ERST die Punkte, DANN die Schritte — dieselbe Reihenfolge wie beim
    # Neuaufbau, nur mit dem vorhandenen Bestand als Dedup-Kontext.
    point_id_for, new_points = points_for_events(events, existing=seq.points)
    new_steps = steps_from_events(events, point_id_for)
    steps_list[block + 1:block + 1] = new_steps
    seq.points.extend(new_points)

    filepath = Path(str(target.get("file") or ""))
    if not save_sequence_file(seq, filepath):
        print(f"\n{err('Sequenz konnte nicht gespeichert werden!')}")
        return None

    with state.lock:
        active = state.active_sequence
        same = active is not None and active.name == seq.name
    if same:
        # Die geladene Fassung ist jetzt veraltet — ersetzt wird sie ueber den
        # EINEN Weg, der Punkte und Scans gemeinsam umstellt (und aufloest,
        # sonst zeigte die Konsole "(0,0)" fuer eine Stelle, die es gibt).
        activate_sequence(state, seq)

    anchor = steps_list[block].name or f"Block {block + 1}"
    print(f"\n{ok(f'{len(new_steps)} Block(e) eingefügt')} nach '{anchor}' in '{seq.name}'.")
    if new_points:
        print(f"  {len(new_points)} neue(r) Punkt(e) gespeichert.")
    return seq.name


def stop_recording(state: AutoClickerState) -> str | None:
    """Stoppt die Aufnahme und baut eine Sequenz aus den Ereignissen."""
    with state.lock:
        if not state.recording_active:
            return
        state.recording_active = False
        state.recording_paused = False
        events = list(state.recording_events)
        state.recording_events = []
        right_clicks = state.recording_right_clicks
        ui_name = state.recording_ui_name
        ui_cycles = state.recording_ui_cycles
        ui_description = state.recording_ui_description
        insert_target = state.recording_insert
        state.recording_ui_name = ""
        state.recording_ui_cycles = 0
        state.recording_ui_description = ""
        state.recording_insert = None

    remove_mouse_hook()
    remove_keyboard_hook()
    # Der Zaehler bleibt bis hierher stehen, damit die Zusammenfassung ihn
    # noch mitschreibt - erst der naechste Start setzt ihn zurueck.
    #
    # **„Nicht mehr aktiv" heisst noch nicht „geschrieben".** Hier stand
    # `active=False` allein, und das Studio las daraus „fertig": die
    # Einfüge-Aufnahme lud die Sequenz neu, BEVOR `_finish_insert_recording`
    # sie gespeichert hatte — in der Konsole stand der Block, im Studio nicht,
    # und das nächste Speichern dort hätte ihn überschrieben. `busy` bleibt
    # stehen, bis der Aufbau durch ist, egal auf welchem Weg er endet.
    _write_status(state, events, active=False, busy=True)
    try:
        return _build_recording(state, events, right_clicks, ui_name, ui_cycles,
                                ui_description, insert_target)
    finally:
        _write_status(state, events, active=False)


def _build_recording(state: AutoClickerState, events: list, right_clicks: int,
                     ui_name: str, ui_cycles: int, ui_description: str,
                     insert_target: dict | None) -> str | None:
    """Wertet die Ereignisse einer gestoppten Aufnahme aus und speichert sie.

    Stufen: aufbereiten (`_prepare_events`) → zeigen (`_print_recorded`) →
    einfügen ODER Angaben holen (`_recording_details`) und speichern
    (`_save_recording`).
    """
    # VOR der Auswertung, nicht danach: eine Aufnahme aus lauter Rechtsklicks
    # ist "nichts aufgezeichnet", und genau dann muss der Grund dastehen.
    if right_clicks:
        print(f"\n{warn(f'{right_clicks} Rechtsklick(s) nicht aufgezeichnet — '
                        f'der Autoclicker kann keine ausführen.')}")
        print(hint("       Was das Spiel dort tut, braucht in der Sequenz einen anderen Weg"
                   " (Taste, Linksklick auf ein Menü)."))

    if not events:
        print(f"\n{col('[AUFNAHME]', 'yellow')} Gestoppt — nichts aufgezeichnet.")
        return None

    events, limits = _prepare_events(events)
    if not events:
        print(f"{col('[AUFNAHME]', 'yellow')} Nichts Verwertbares übrig.")
        return None

    print(f"\n{col('╚══ AUFNAHME GESTOPPT ══╝', 'green')} "
          f"{len(events)} Ereignis(se) aufgezeichnet.")
    _print_recorded(events, limits)

    # Einfüge-Aufnahme ("Ab hier aufnehmen"): keine neue Sequenz, sondern die
    # Schritte werden in eine bestehende gespleisst. Ab hier trennen sich die
    # Wege komplett — Name/Zyklen/Beschreibung gelten nur fuer eine NEUE Sequenz.
    if insert_target:
        return _finish_insert_recording(state, events, insert_target)

    details = _recording_details(ui_name, ui_cycles, ui_description)
    if details is None:
        return None
    return _save_recording(state, events, limits, *details)


def _prepare_events(events: list) -> tuple[list, list]:
    """Feste Reihenfolge — jede Stufe entfernt eine Sonderform.

    Bereichs-Ecken falten, Phasengrenzen herausziehen, haltlose Warte-Marker
    verwerfen. Gibt die übrigen Ereignisse und die Phasengrenzen zurück.
    """
    events, half_corner = merge_regions(events)
    if half_corner:
        print(f"\n{warn('Einzelne Bereichs-Ecke verworfen — die zweite fehlt.')}")
        print(hint("       Ein Bereich braucht ZWEI Drücke: eine Ecke, dann die andere."))

    events, limits = phase_boundaries(events)

    events, discarded = check_markers(events)
    if discarded:
        print(f"\n{warn(f'{discarded} Warte-Marker verworfen — danach kam kein Klick.')}")
        print(hint("       Ein Marker wartet auf die Farbe DES Klicks, der ihm folgt."))
    return events, limits


def _print_recorded(events: list, limits: list) -> None:
    """Aufgezeichnetes zeigen, samt Phasengrenzen und schnellen Doppelklicks.

    Die Phasengrenzen stehen nicht mehr im Strom (`_prepare_events` hat sie
    herausgezogen), muessen hier aber sichtbar sein — sonst sieht der Nutzer
    die Aufteilung erst im Editor und kann sie beim Benennen nicht mehr
    einordnen. Der Schnitt liegt VOR dem Schritt mit diesem Index.
    """
    cuts = {g: _loop_phase_name(nr + 2) for nr, g in enumerate(limits)}
    if limits:
        print(f"\n{col('Aufgezeichnet:', 'bold')} {hint('(Phasen sind markiert)')}")
        print(f"  {col('┌─ ' + _loop_phase_name(1), 'magenta')}")
    else:
        print(f"\n{col('Aufgezeichnet:', 'bold')}")
    fast_clicks = 0
    steps_so_far = 0
    for i, ev in enumerate(events):
        if ev.kind != REC_WAIT_COLOR:
            if steps_so_far in cuts:
                print(f"  {col('├─ ' + cuts.pop(steps_so_far), 'magenta')}")
            steps_so_far += 1
        delay_str, fast = _recorded_delay(events, i)
        fast_clicks += fast
        color_str = f"  {describe_color(ev.color)}" if ev.color else ""
        print(f"  {col(str(i+1), 'cyan'):>4}  {str(ev):<38}  {delay_str}{color_str}")

    if fast_clicks:
        print(f"\n{col('Hinweis:', 'yellow')} {fast_clicks} sehr schnelle(r) Klick(s) "
              f"(⚡, < {_FAST_CLICK_GAP:.2f}s Abstand).")
        print(hint("        Falls das versehentliche Doppelklicks waren: im Editor mit 'del <Nr>' entfernen."))


def _recorded_delay(events: list, i: int) -> tuple[str, bool]:
    """Die Spanne vor Ereignis i als Text — und ob sie ein schneller Doppelklick ist."""
    ev = events[i]
    if i == 0:
        return "sofort", False
    previous = events[i - 1]
    if previous.kind == REC_WAIT_COLOR:
        # Diese Spanne ersetzt die Farb-Bedingung (siehe steps_from_events);
        # sie als Wartezeit oder gar als Doppelklick zu zeigen waere falsch.
        if ev.color:
            return col(f"wartet auf {describe_color(ev.color)}", "cyan"), False
        return col("wartet auf die Farbe hier", "cyan"), False
    d = ev.t - previous.t
    if d < _FAST_CLICK_GAP and ev.kind == REC_CLICK and previous.kind == REC_CLICK:
        return col(f"+{d:.2f}s ⚡", "yellow"), True
    return f"+{d:.2f}s", False


def _recording_details(ui_name: str, ui_cycles: int, ui_description: str):
    """Name, Zyklen und Beschreibung einer NEUEN Sequenz — None = verworfen.

    UI-Aufnahme: alle Angaben stehen schon vor dem ersten Klick fest. So
    wartet der Abschluss nie unsichtbar in der Konsole auf eine Eingabe. Das
    Studio hat den Namen beim Start geprueft; ist er seither vergeben worden,
    wird ausgewichen statt ueberschrieben — fragen geht dort nicht.
    """
    if not ui_name:
        # Klassischer TUI-Weg — absichtlich als zweite Bedienart erhalten.
        return _ask_recording_details()
    seq_name = free_sequence_name(ui_name)
    if seq_name != ui_name:
        print(warn(f"'{ui_name}' gibt es inzwischen — gespeichert als '{seq_name}'."))
    return seq_name, ui_cycles, ui_description


def _ask_recording_details():
    """Die Angaben in der Konsole — None, wenn der Name abgebrochen wurde."""
    auto_name = f"Aufnahme {datetime.now().strftime('%H:%M:%S')}"
    print(f"\nSequenz-Name (Enter = {col(auto_name, 'cyan')}, {col('cancel', 'yellow')} = verwerfen):")
    try:
        name_input = safe_input("> ").strip()
    except (KeyboardInterrupt, EOFError):
        print(f"\n{col('[VERWORFEN]', 'yellow')}")
        return None
    seq_name = None if is_cancel(name_input) else confirm_new_sequence_name(name_input or auto_name)
    if seq_name is None:
        print(f"{col('[VERWORFEN]', 'yellow')} Aufnahme nicht gespeichert.")
        return None

    print(f"\nZyklen (0 = unendlich, Enter = {col('unendlich', 'cyan')}):")
    total_cycles = 0
    cycles_input = _optional_input()
    if cycles_input:
        try:
            total_cycles = max(0, int(cycles_input))
        except ValueError:
            print(f"  -> '{cycles_input}' ungültig — nutze unendlich")
    print(f"\nBeschreibung (optional, Enter = {col('keine', 'cyan')}):")
    description = _optional_input()
    return seq_name, total_cycles, "" if is_cancel(description) else description


def _optional_input() -> str:
    """Eine Eingabe, bei der STRG+C/EOF schlicht „leer" heisst."""
    try:
        return safe_input("> ").strip()
    except (KeyboardInterrupt, EOFError):
        return ""


def _save_recording(state: AutoClickerState, events: list, limits: list,
                    seq_name: str, total_cycles: int, description: str) -> str | None:
    """Punkte, Schritte, Phasen bauen, speichern und aktivieren."""
    # ERST die Punkte, DANN die Schritte — die Reihenfolge ist der Punkt.
    point_id_for, points = points_for_events(events)
    # SequenceSteps aus den Events bauen — jeder mit Referenz auf seinen Punkt
    steps = steps_from_events(events, point_id_for)
    # INIT und END bleiben leer: eine Aufnahme sieht nicht, welcher Abschnitt
    # nur einmal laufen soll. Das steht im Studio an der Phase.
    loop_phases = build_phases(steps, limits)
    seq = Sequence(name=seq_name, loop_phases=loop_phases, total_cycles=total_cycles,
                   description=description, points=points)

    ensure_sequences_dir()
    # Eine Aufnahme ist eine vollständige Sequenz und bekommt deshalb dieselbe
    # Besitzeinheit wie jede im Studio angelegte: sequences/<name>/sequence.json.
    # Direkte JSON-Dateien unter sequences/ waeren wieder das alte Mischlayout,
    # in dem Scans und Vorlagen nicht eindeutig zugeordnet werden konnten.
    if not save_sequence_file(seq, sequence_file(seq_name)):
        print(f"\n{err('Sequenz konnte nicht gespeichert werden!')}")
        return None
    # Ueber den EINEN Weg, der Punkte und Scans gemeinsam umstellt — hier
    # stand die Zuweisung von Hand, und die Scans der vorigen Sequenz
    # blieben im Speicher. Loest zugleich auf: sonst zeigte der Editor
    # direkt nach der Aufnahme "(0,0)" statt der Stelle, auf die gewartet wird.
    activate_sequence(state, seq)
    _print_recording_saved(seq, steps, events)
    return seq_name


def _print_recording_saved(seq: Sequence, steps: list, events: list) -> None:
    cycles_str = "unendlich" if seq.total_cycles == 0 else str(seq.total_cycles)
    saved_msg = ok(f'Sequenz "{seq.name}" gespeichert!')
    print(f"\n{saved_msg}")
    if len(seq.loop_phases) > 1:
        partition = "  |  ".join(f"{len(lp.steps)} {lp.name}" for lp in seq.loop_phases)
        print(f"  {partition}  |  Zyklen: {cycles_str}")
    else:
        print(f"  {len(steps)} Schritte  |  Zyklen: {cycles_str}")
    if seq.points:
        print(f"  {len(seq.points)} Punkt(e) in dieser Sequenz gespeichert "
              f"{hint('(im Editor + Studio-Palette nutzbar)')}")
    print(f"  Starten:    {col('CTRL+ALT+S', 'yellow')}")
    print(f"  Bearbeiten: {col('CTRL+ALT+E', 'yellow')}")
    print(hint("  Tipp: Im Editor wandelt 'color <Nr>' einen Klick in einen"))
    print(hint("        Farb-Trigger um (nutzt die aufgenommene Farbe),"))
    print(hint("        'noclick <Nr>' macht reines Warten daraus."))
    if any(e.kind == REC_WAIT_COLOR for e in events):
        print(hint("        'colorgone <Nr>' dreht einen Warte-Marker um:"))
        print(hint("        warten bis die Farbe WEG ist statt bis sie da ist."))
    if any(e.kind == REC_SCREENSHOT and not e.region for e in events):
        print(hint("        'screenshot x1 y1 x2 y2' bzw. 'ss' grenzt einen"))
        print(hint("        Vollbild-Screenshot nachträglich auf einen Bereich ein."))


def handle_record_sequence(state: AutoClickerState) -> None:
    """Togglet die Sequenz-Aufnahme: erstes Drücken = Start, zweites = Stop."""
    with state.lock:
        is_recording = state.recording_active

    if is_recording:
        stop_recording(state)
    else:
        start_recording(state)


def handle_record_pause(state: AutoClickerState) -> None:
    """Togglet die Pause der laufenden Aufnahme (nur während einer Aufnahme aktiv).

    Die Pause hält auch die Uhr an: ihre Dauer wandert nach
    `recording_paused_for`, und `_append_event()` zieht sie ab.
    """
    now = time.monotonic()
    with state.lock:
        if not state.recording_active:
            print(f"\n{hint('Keine Aufnahme aktiv — CTRL+ALT+J startet eine.')}")
            return
        state.recording_paused = not state.recording_paused
        paused = state.recording_paused
        lasted = 0.0
        if paused:
            state.recording_pause_since = now
        elif state.recording_pause_since is not None:
            lasted = max(0.0, now - state.recording_pause_since)
            state.recording_paused_for += lasted
            state.recording_pause_since = None

    if paused:
        print(f"\n{col('[PAUSE]', 'yellow')} Aufnahme pausiert — weder Klicks noch Zeit "
              f"werden aufgezeichnet.")
        print(f"  Fortsetzen: {col('CTRL+ALT+H', 'yellow')} erneut drücken")
    else:
        print(f"\n{col('[REC]', 'red')} Aufnahme fortgesetzt — Klicks werden wieder aufgezeichnet.")
        print(hint(f"  Die Pause ({lasted:.0f} s) zählt nicht als Wartezeit."))
    _write_status(state)
