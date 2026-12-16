"""Punkte kalibrieren, indem man die Sequenz einmal als Lauf abspielen lässt.

Der Unterschied zu `walk_points`: dort springt der Zeiger hin, ohne zu
klicken — und ein Punkt im dritten Untermenü ist gar nicht sichtbar, solange
die ersten beiden Klicks fehlen. Hier geht jeder Klick ans Spiel und öffnet
damit die Stelle, an der der nächste Punkt liegt.

**Die Runde ist ein Lauf** (gewünscht am 12.12.2026: „der Timer sollte auch
stimmen, nur dann warten, wenn es ein Problem gibt"). Der Worker spielt eine
Kopie der Sequenz ab — mit ihren Wartezeiten, Farb-Bedingungen, Scans und
Wiederholungen, einen Zyklus lang. Vor jedem Klick fragt er die Runde
(`reclick_gate`): der Zeiger steht sichtbar auf der Stelle, und es bleiben
mindestens `REACT_SECONDS` zum Reagieren (`_reaction.py`). Wer die Maus bewegt,
hält den Countdown an und platziert in Ruhe; ESC lässt die Stelle, wie sie war.
Macht niemand etwas, klickt der Lauf selbst, solange die Stelle noch ihre
gespeicherte Farbe zeigt; sonst wartet er auf den Klick. Ab dann klickt er
dort, auch in den weiteren Durchläufen.

**Geschrieben wird erst am Schluss, und nur auf ausdrückliches Übernehmen** —
oder wenn der Lauf durch ist. Bis dahin liegen die neuen Stellen in
`state.reclick_set` und nur in der Kopie, die der Lauf benutzt; die Punkte
der Sequenz sind unverändert, auch im Speicher. Wer das Fenster zumacht, das
Programm beendet oder verwirft, verliert die Runde und nichts sonst.

Geprüft werden Klick-Punkte und Punkte, auf deren Farbe ein Block wartet
(`reclick_color_gate`). Was sie nicht prüft, sagt sie am Ende: Nachprüfungen,
ELSE-Klicks und einmalige Farbprüfungen; dafür bleibt `walk`.
Slots und Scan-Regionen repariert `repair` bzw. `fix`.

Der Klick des Nutzers kommt über den Maus-Hook — deshalb schliesst der
Punkte-Editor beim Start, und alles Weitere sind globale Hotkeys.
"""

import copy
import threading
import time
from pathlib import Path

from ..models import (
    AutoClickerState,
    BLOCK_CLICK,
    BLOCK_WAIT_CLICK,
    ClickPoint,
    Sequence,
    SequenceStep,
    block_type,
)
from ..config import RECLICK_STATUS_FILE
from ..imaging import color_distance
from ..utils import (col, err, hint, info, ok, describe_color, warn,
                     atomic_write, compact_json)
from ..winapi import (
    get_client_rect_by_title,
    get_cursor_pos,
    get_screen_pixel,
    install_mouse_hook,
    remove_mouse_hook,
    set_cursor_pos,
)
from ._click_window import clicked_window
from ._reaction import Reaction
from ._round_result import RoundResult, file_key, where_text
from ._round_scans import HINT, PROBLEM, RoundScans, restore_files
from ._round_shots import RoundShots
from ._round_steps import ADDED, REMOVED, RoundSteps

# Die beiden Block-Typen, die wirklich klicken. `block_type()` ist die eine
# Klassifikation im Projekt — eine zweite Liste hier wäre die Stelle, an der ein
# neuer Typ vergessen wird.
CLICK_BLOCKS = (BLOCK_CLICK, BLOCK_WAIT_CLICK)

# Wie weit ein Klick von der gespeicherten Stelle abweichen darf und trotzdem als
# „bestätigt" gilt. Der Zeiger wird von uns dorthin gesetzt, und trotzdem kommt
# der Klick gelegentlich einen Pixel daneben zurück (DPI-Skalierung, ein Hauch
# Mausbewegung). Ohne die Toleranz schriebe jede Bestätigung den Punkt um einen
# Pixel um und zählte als Änderung — Rauschen in genau der Liste, die sagen soll,
# was sich geändert hat. Absichtlich winzig: eine gewollte Korrektur ist nie 2 px.
MATCH_TOLERANCE = 2

# Wartezeit vor einem eingefügten Klick (abgenommen am 16.12.2026). Ein
# Bestätigungsknopf erscheint gleich nach dem Klick davor; gemessen würde nur,
# wie lange der Nutzer zum Nachdenken gebraucht hat.
ADDED_DELAY = 2.0

# So lange bleibt vor jedem Klick mindestens zum Reagieren (abgenommen am
# 16.12.2026). Die Wartezeit des Blocks zählt mit. Zwei Sekunden reichen, weil
# der Countdown mit der ersten Mausbewegung anhält: in ihnen muss niemand
# fertig platziert haben, nur angefangen.
REACT_SECONDS = 2.0
# Höchstens so lange wird auf das Loslassen der Maustaste gewartet.
RELEASE_WAIT = 3.0
# Wie oft ein frisches Bild für „vorher“ bereitgelegt wird: in der regulären
# Wartezeit selten, sobald jemand zugreifen kann öfter.
SHOT_IDLE, SHOT_BUSY = 1.0, 0.3
# Bis hierhin ist eine gemessene Farbe dieselbe: Rauschen, keine neue Farbe.
COLOR_NOISE = 5

# Was an der aktuellen Stelle gerade gilt — fürs Studio und für ESC.
PHASE_WAIT = "wait"      # reguläre Wartezeit des Blocks, der Lauf läuft normal
PHASE_COLOR = "color"    # der Block wartet auf eine Farbe, der Lauf läuft normal
PHASE_REACT = "react"    # Reagierphase, der Countdown läuft
PHASE_CHECK = "check"    # Zeit um, die Farbe wird geprüft
PHASE_PLACE = "place"    # die Maus wurde bewegt, der Countdown steht
PHASE_ASK = "ask"        # der Lauf wartet auf den Klick des Nutzers
PHASE_ADD = "add"        # „hier fehlt ein Klick“: der nächste Klick wird eingefügt
# In diesen gehört ESC der Runde, sonst dem Spiel.
ESCAPE_PHASES = (PHASE_REACT, PHASE_CHECK, PHASE_PLACE, PHASE_ASK)

# **Was noch stimmt, klickt der Lauf selbst.** Erkannt wird das an der Farbe,
# die der Punkt gespeichert hat. Gewartet wird höchstens `AUTO_WAIT` — die
# Wartezeit des Blocks ist da schon vorbei, das Spiel hatte also seine Zeit;
# die Frist fängt nur ein Menü ab, das gerade noch aufgeht. Ein Punkt ohne
# gespeicherte Farbe wird nie selbst bestätigt: ohne Farbe gibt es nichts,
# woran man „stimmt noch" sehen könnte.
AUTO_WAIT = 1.5
AUTO_POLL = 0.05
# **Nicht `pixel_wait_tolerance` (10).** Die erste echte Runde
# (12.12.2026, „Abrechnung mit den Göttern") hielt schon am ersten Punkt an:
# „Raid Menü" stand am selben Knopf, aber 31,6 von seiner gespeicherten Farbe
# entfernt, „Abrechnung auswahl" 11,4 — der Zeiger darüber änderte nichts.
# Verschobene Stellen derselben Sequenz lagen bei 50 bis 240. 40 trennt beides;
# ein Farb-Trigger im Lauf ist eine andere Frage (ist es JETZT so weit?) und
# behält seine eigene Toleranz.
AUTO_TOLERANCE = 40
# Lebenszeichen: wartet die Runde auf einen Klick, ändert sich nichts — und ein
# Stand über 5 s gilt im Studio als verwaist („KEIN HAUPTPROZESS"), womit genau
# der Hinweis verschwand, worauf sie wartet. Die Hauptschleife schreibt ihn
# deshalb nach (`reclick_heartbeat`).
HEARTBEAT = 2.0
_last_status = 0.0
# Wie lange `stop_reclick` auf das Ende des Laufs wartet. Gestoppt ist er
# schnell (jede Warteschleife fragt `stop_event`); nur ein LLM-Aufruf kann
# länger dauern, und dann wird ohne ihn aufgeräumt.
STOP_WAIT = 15.0

# Welche fremden Fenster schon gemeldet wurden — einmal je Titel. Ohne die Sperre
# stünde bei jedem Klick in einem Menü dieselbe Zeile.
_reported_windows: set = set()

# Der Rückkanal zum Studio-Fenster: dieselbe Bauart wie `.recording.json` bei der
# Aufnahme und `.run.json` beim Lauf. Kein Log — die Datei beschreibt den Stand
# JETZT und wird überschrieben.
_STATUS_PATH = Path(RECLICK_STATUS_FILE)


def _point_json(point) -> dict:
    """Ein Punkt so, wie ihn die Anzeige braucht."""
    if point is None:
        return {}
    return {"id": point.id, "name": point.name or f"Punkt {point.id}",
            "x": point.x, "y": point.y,
            "color": list(point.color) if point.color else None}


def _status_data(state: AutoClickerState) -> dict:
    """Der Stand der Runde als reine Daten — unter Lock gelesen, wie überall."""
    with state.lock:
        active = state.reclick_active
        ids = list(state.reclick_points)
        history = list(state.reclick_history)
        placed = {entry[0]: entry for entry in state.reclick_set}
        # Die Stelle steht in der Kopie des Laufs: dort ist eine Korrektur
        # schon eingetragen, in der Sequenz erst beim Übernehmen.
        seq = state.reclick_run or state.reclick_sequence
        check = state.reclick_check
        current = state.reclick_current
        # Von Hand gefragt (nach CTRL+ALT+U): dann hält der Lauf an, OBWOHL
        # nichts geändert sein muss — das Studio darf dort nicht „Geändert“
        # melden.
        hand = current in state.reclick_manual
        pool = list(seq.points if seq is not None else state.points)
        data = {"active": active, "paused": state.reclick_paused and active,
                "name": state.reclick_name, "target": state.reclick_target,
                "others": state.reclick_other,
                "index": state.reclick_index,
                "phase": PHASE_ADD if state.reclick_adding else state.reclick_phase,
                "until": None if state.reclick_adding else state.reclick_until,
                "react": REACT_SECONDS}
        colors = set(state.reclick_colors)
        shots = state.reclick_shots
        # Je Eintrag „neu“ bzw. „entfernt“ im Verlauf genau eine Änderung.
        changes = list(state.reclick_steps.changes) if state.reclick_steps else []
        scans = state.reclick_scans
    points = {p.id: p for p in pool}
    data["total"] = len(ids)
    data["point"] = _point_json(points.get(current)) if current is not None else {}
    if data["point"] and hand:
        data["point"]["hand"] = True
    # Der Verlauf ist das, was die Konsole Zeile für Zeile ausgibt — im Fenster
    # steht er als Liste, damit man ihn beim Klicken überfliegen kann.
    edits = iter(changes)
    data["history"] = [
        {"id": pid, "kind": kind,
         "name": (points[pid].name or f"Punkt {pid}") if pid in points else f"Punkt {pid}",
         "old": list(placed[pid][1]) if pid in placed else None,
         "new": list(placed[pid][2]) if pid in placed else None,
         "recolored": pid in colors,
         "where": where_text(next(edits)) if kind in (ADDED, REMOVED) else "",
         "shots": shots.names(pid) if shots is not None else {}}
        for pid, kind in history]
    data["scans"] = list(scans.notes) if scans is not None else []
    data["slots"] = len(scans.fixes) if scans is not None else 0
    data["changed"] = len(placed)
    data["recolored"] = len(colors)
    data["added"] = sum(1 for c in changes if c.kind == ADDED)
    data["removed"] = sum(1 for c in changes if c.kind == REMOVED)
    data["auto"] = sum(1 for _pid, kind in history if kind == "auto")
    # Der Punkt, der nicht mehr passt: hier muss jemand hinsehen.
    if check is not None and data["point"].get("id") == check[0]:
        if check[2] == "wait":
            # Ein Warte-Punkt: dass die Farbe fehlt, ist dort normal — der
            # Lauf wartet, und ein Klick setzt die Stelle neu.
            data["point"]["wait"] = True
        elif data["phase"] == PHASE_ASK and not hand:
            data["point"]["changed"] = True
            data["point"]["seen"] = list(check[1]) if check[1] else None
    data["stamp"] = time.time()
    return data


def _write_status(state: AutoClickerState) -> None:
    """Überschreibt den Live-Stand; Fehler dürfen die Runde nie stören.

    **Das ist bewusst ein Schreibvorgang aus dem Hook heraus**, und der Satz in
    CLAUDE.md („im Hook nicht auf Platte schreiben") meint etwas anderes: das
    vollständige Speichern am Ende (Sequenz plus Punkte serialisieren, mehrere
    Dateien). Hier geht eine knappe JSON-Zeile über `atomic_write` raus —
    dieselbe Grössenordnung, die die Aufnahme bei JEDEM aufgezeichneten Klick
    schreibt (`_write_status` in `sequence_recorder.py`). Ohne den Schreiber
    sähe das Fenster von der Runde nichts als „läuft".
    """
    global _last_status
    _last_status = time.monotonic()
    try:
        atomic_write(_STATUS_PATH, compact_json(_status_data(state)))
    except (OSError, TypeError, ValueError, AttributeError):
        pass


def reclick_heartbeat(state: AutoClickerState) -> None:
    """Schreibt den Stand einer laufenden Runde nach, wenn er alt wird.

    Gerufen aus der Hauptschleife (`_check_commands` in `main.py`). Ohne das
    meldete das Studio nach 5 s Warten auf einen Klick „KEIN HAUPTPROZESS".
    Dieselbe Stelle holt das fällige Nachher-Bild: der Lauf selbst steckt nach
    einem Klick womöglich minutenlang in einem Scan oder im Farb-Warten. Und sie
    trägt den Klick eines neuen Knopfs ein: der Hook darf nichts aufhalten,
    und der Lauf steht solange in der Pause.
    """
    if not reclick_running(state):
        with state.lock:
            result = state.reclick_review
        # Auch die offene Liste lebt nur hier: ist das Programm weg, kann das
        # Studio sie nicht mehr übernehmen und soll das sagen.
        if result is not None and time.monotonic() - _last_status >= HEARTBEAT:
            _review_status(result, note=result.summary.get("note", ""))
        return
    if state.reclick_adding:
        _take_added(state)
    shots = state.reclick_shots
    fresh = shots is not None and shots.tick()
    if fresh or time.monotonic() - _last_status >= HEARTBEAT:
        _write_status(state)



def click_points(seq: Sequence) -> tuple[list, list]:
    """(Punkt-IDs, die die Runde prüft, IDs die sie nicht erreicht).

    Geprüft werden die Klick-Punkte und die Punkte, auf deren Farbe ein Block
    wartet — in der Reihenfolge des Laufs (INIT, Loop-Phasen, END), innerhalb
    eines Blocks erst das Warten, dann der Klick. Jeder Punkt kommt einmal vor.

    Der zweite Wert sind die Stellen, die ein normaler Durchlauf nicht als
    Klick oder Warten erreicht (Nachprüfung, ELSE, einmalige Farbprüfung) —
    sie zu verschweigen hiesse, die Sequenz für repariert zu halten.
    """
    steps_list = list(seq.init_steps)
    for phase in seq.loop_phases:
        steps_list += list(phase.steps)
    steps_list += list(seq.end_steps)

    clicks, others = [], []

    def remember(target: list, point_id) -> None:
        if point_id is not None and point_id not in clicks and point_id not in others:
            target.append(point_id)

    # **Erst alle Klicks, dann der Rest.** In einem Durchgang landete eine
    # Stelle, die ein früher Schritt nur BEOBACHTET und ein späterer klickt,
    # unter „unerreichbar" — und war damit aus der Runde draussen, obwohl man
    # sie gleich anklicken wird. Wer beides ist, ist ein Klick.
    for step in steps_list:
        if _waits_on_point(step):
            remember(clicks, step.wait_condition.point_id)
        if block_type(step) in CLICK_BLOCKS:
            remember(clicks, step.point_id)
    for step in steps_list:
        remember(others, step.point_id)
        for condition in (step.wait_condition, step.verify_condition, step.else_config):
            if condition is not None:
                remember(others, condition.point_id)
    return clicks, others


def _waits_on_point(step) -> bool:
    """Wartet der Block auf eine Farbe an einem Punkt? Eine einmalige Prüfung
    (`check_only`) zählt nicht: sie kann eine verschobene Stelle nicht von
    „noch nicht so weit“ unterscheiden und wartet nicht auf einen Klick."""
    wc = step.wait_condition
    return wc is not None and wc.point_id is not None and not wc.check_only


def reclick_running(state: AutoClickerState) -> bool:
    with state.lock:
        return state.reclick_active



def prepare_reclick(state: AutoClickerState, seq: Sequence = None) -> tuple:
    """Prüft die Lage und legt die Runde in den State. `(ids, sonstige)` oder `None`.

    `seq` ist die Sequenz, die abgespielt wird. Ohne Angabe wird die geladene
    genommen — der Weg aus dem Punkte-Menü. Das Studio reicht seine eigene
    herein; nach der Runde ist wieder geladen, was vorher geladen war.

    Getrennt vom Start des Laufs, weil alles daran messbar ist ausser Hook und
    Worker: was geprüft wird, in welcher Reihenfolge, und was eine Runde nicht
    erreicht.
    """
    with state.lock:
        if state.is_running:
            print(f"\n{err('Stoppe zuerst den Klicker')} {hint('(CTRL+ALT+S)')}")
            return None
        if state.recording_active:
            print(f"\n{err('Aufnahme läuft')} {hint('(CTRL+ALT+J beendet sie)')}")
            return None
        # Ein gestellter Countdown ist ein Start mit Verzögerung — mitten in der
        # Runde wäre er ein zweiter Lauf. Er wird abgelehnt statt still
        # abgeräumt: wer ihn gestellt hat, soll es entscheiden.
        if state.countdown_active:
            print(f"\n{err('Ein Countdown läuft — er würde mitten in die Runde starten')} "
                  f"{hint('(CTRL+ALT+S bricht ihn ab)')}")
            return None
        if state.reclick_active:
            return None
        if state.reclick_review is not None and state.reclick_review.pending:
            print(f"\n{err('Die Liste der letzten Klick-Runde ist noch offen')} "
                  f"{hint('(CTRL+ALT+J übernimmt sie, das Studio kann sie verwerfen)')}")
            return None
        if seq is None:
            seq = state.active_sequence
        points = {p.id: p for p in seq.points} if seq is not None else {}

    from ..persistence import sequence_file
    if seq is None:
        print(f"\n{err('Keine Sequenz geladen.')} "
              f"{hint('CTRL+ALT+L lädt eine — die Runde spielt sie ab.')}")
        return None

    ids, others = click_points(seq)
    # Ein Punkt, den es nicht mehr gibt, ist kein Ziel — der Schritt zeigt ins
    # Leere und wird beim Lauf ohnehin übersprungen.
    ids = [i for i in ids if i in points]
    if not ids:
        print(f"\n{info('Diese Sequenz hat keinen einzigen Klick-Schritt mit Punkt.')}")
        return None

    target = _target_window(state)
    with state.lock:
        state.reclick_active = True
        state.reclick_review = None
        state.reclick_paused = False
        state.reclick_points = ids
        state.reclick_index = 0
        state.reclick_set = []
        state.reclick_history = []
        state.reclick_other = len(others)
        state.reclick_target = target
        state.reclick_name = seq.name
        state.reclick_sequence = seq
        state.reclick_file = file_key(sequence_file(seq.name))
        state.reclick_previous = state.active_sequence
        state.reclick_run = None
        state.reclick_steps = None
        state.reclick_adding = False
        state.reclick_added = None
        state.reclick_restart = False
        state.reclick_thread = None
        state.reclick_done = set()
        state.reclick_manual = set()
        state.reclick_colors = {}
        state.reclick_delay = 0.0
        state.reclick_pressed = False
        state.reclick_phase = ""
        state.reclick_until = None
        state.reclick_shots = RoundShots()
        state.reclick_scans = RoundScans(state.reclick_shots)
        state.reclick_current = ids[0]
        state.reclick_check = None
        state.reclick_answer = None
        state.reclick_answered.clear()
    _reported_windows.clear()
    _write_status(state)
    return ids, others


def _target_window(state: AutoClickerState) -> str:
    """Der Fenstertitel, in dem ein Klick als Punkt zählt — "" heisst kein Filter.

    **Warum es den Filter gibt.** Der Maus-Hook ist systemweit: ohne ihn zählt
    jeder Klick, auch der auf das Studio-Fenster, die Konsole oder ein
    Schliessen-Kreuz — und dessen Stelle landet im Punkt. Genau so sind in einer
    echten Runde drei Punkte auf Fensterdekoration gewandert (ein Punkt auf
    (3030, 16), also die Titelleiste), und gespeichert wurde es beim Beenden.

    Gefiltert wird nach `window_focus_title` und **unabhängig von**
    `window_focus_check`: das Flag entscheidet, wie sich der *Worker* bei
    verlorenem Fokus verhält. Hier geht es um etwas anderes — welcher Klick
    überhaupt gemeint ist.

    Gibt es das Fenster gerade nicht, wird nicht gefiltert. Ein Filter, der alles
    wegwirft, sähe aus wie ein kaputter Hook; lieber sagt die Runde, dass sie
    jeden Klick nimmt.
    """
    title = (getattr(state.config, "window_focus_title", "") or "").strip()
    if not title:
        return ""
    try:
        found = get_client_rect_by_title(title) is not None
    except Exception:
        found = False
    if not found:
        print(f"  {warn(f'Fenster „{title}“ nicht gefunden')} "
              f"{hint('— es zählt JEDER Klick, auch der auf ein anderes Fenster.')}")
        return ""
    return title


def _in_target_window(target: str, x: int, y: int) -> bool:
    """True, wenn der Klick im Zielfenster passiert ist (oder nicht gefiltert wird).

    Welches Fenster den Klick bekommen hat, sagt `clicked_window()` — das
    Fenster UNTER dem Zeiger, nicht der Vordergrund; die Begründung steht dort,
    denn die Aufnahme stellt dieselbe Frage.

    Mehrere Fenster desselben Spiels sind ausdrücklich in Ordnung: geprüft wird
    der Titel, und drei Instanzen tragen denselben. Welche davon gemeint ist,
    entscheidet der Nutzer mit dem Klick.
    """
    if not target:
        return True
    window = clicked_window(x, y)
    if not window:
        # Lässt sich weder Fenster noch Vordergrund bestimmen, gilt der Klick.
        # Lieber ein Punkt zu viel als eine Runde, die stumm nichts tut.
        return True
    return target.casefold() in window.casefold()



def start_reclick(state: AutoClickerState, seq: Sequence = None) -> bool:
    """Startet die Runde: Maus-Hook, dann der Lauf. False = nicht gestartet."""
    prepared = prepare_reclick(state, seq)
    if prepared is None:
        return False
    ids, others = prepared

    if not install_mouse_hook(_on_click_factory(state),
                              on_lbutton_up=_on_release_factory(state)):
        _abandon(state)
        print(f"\n{err('Maus-Hook konnte nicht installiert werden!')}")
        print("  Mögliche Ursache: Administratorrechte erforderlich.")
        return False

    with state.lock:
        target, name = state.reclick_target, state.reclick_name
    _banner(name, len(ids), target, others)
    if not _launch_run(state):
        remove_mouse_hook()
        _abandon(state)
        return False
    return True


def _abandon(state: AutoClickerState) -> None:
    """Eine Runde, die gar nicht erst lief, wieder abräumen."""
    with state.lock:
        state.reclick_active = False
        state.reclick_points = []
        state.reclick_sequence = None
        state.reclick_previous = None


def run_copy(seq: Sequence) -> Sequence:
    """Die Fassung der Sequenz, die die Runde abspielt — EIN Zyklus, sofort.

    Eine Kopie, weil eine Korrektur schon während der Runde gelten muss (der
    nächste Durchlauf der Phase klickt die neue Stelle) und trotzdem erst beim
    Übernehmen in die Sequenz darf. Zeitpläne laufen sofort statt zur Uhrzeit,
    und eine Folgesequenz gibt es nicht: die Runde prüft genau diese eine.
    """
    run = copy.deepcopy(seq)
    run.total_cycles = 1
    run.next_sequence = ""
    for phase in run.loop_phases:
        phase.scheduled_start = None
    return run


def _launch_run(state: AutoClickerState) -> bool:
    """Aktiviert die Kopie und startet den Worker mit der Prüfung vor jedem Klick."""
    from ..handlers import launch_worker
    from ..persistence import activate_sequence
    with state.lock:
        seq = state.reclick_sequence
    run = run_copy(seq)
    with state.lock:
        state.reclick_run = run
        state.reclick_steps = RoundSteps(seq, run)
    _set_gates(state, True)
    activate_sequence(state, run)
    thread = launch_worker(state, target=_run_round)
    if thread is None:
        _set_gates(state, False)
        _restore_previous(state)
        return False
    with state.lock:
        state.reclick_thread = thread
    return True


def _set_gates(state: AutoClickerState, active: bool) -> None:
    """Die fünf Stellen, an denen der Worker die Runde fragt."""
    with state.lock:
        state.wait_gate = reclick_wait_gate if active else None
        state.click_gate = reclick_gate if active else None
        state.color_gate = reclick_color_gate if active else None
        state.after_click = reclick_after_click if active else None
        state.scan_gate = reclick_scan_gate if active else None


def _run_round(state: AutoClickerState) -> None:
    """Der Lauf der Runde — ist er durch, ist es die Runde auch.

    **Jedes Ende führt zur Liste, keines speichert.** Bis zum 13.12.2026 schrieb
    jedes Ende die Runde in die Sequenz, danach nur ein reguläres — und ein
    Abbruch nach acht gesetzten Stellen warf alle acht weg. Seit nichts mehr
    ohne „Übernehmen“ geschrieben wird, muss man auch nichts mehr wegwerfen.
    """
    from ..runtime.worker import sequence_worker
    try:
        sequence_worker(state)
    finally:
        if reclick_running(state):
            with state.lock:
                regular, why = state.run_end or (False, "Lauf abgebrochen")
                shots, scans = state.reclick_shots, state.reclick_scans
            if scans is not None and scans.stopped:
                why = scans.stopped
            # Der letzte Klick ist eben erst passiert — seine Wirkung soll
            # auch noch zu sehen sein.
            if regular and shots is not None:
                shots.finish()
            stop_reclick(state, "Lauf durch" if regular else f"Lauf beendet ({why})")


def _restore_previous(state: AutoClickerState) -> None:
    """Lädt wieder, was vor der Runde geladen war — nur wenn die Kopie aktiv ist."""
    from ..persistence import activate_sequence
    with state.lock:
        previous, run = state.reclick_previous, state.reclick_run
        if run is None or state.active_sequence is not run:
            return
        if previous is None:
            state.active_sequence = None
            state.points = []
            return
    activate_sequence(state, previous)


# Die Griffe während der Runde. Als Tabelle und nicht als fünf Fliesstext-
# Zeilen: was man während des Klickens nachschlägt, muss man FINDEN, und ein
# Absatz zwingt zum Lesen von vorn. Dieselbe Liste steht im Studio.
KEYS = (
    ("ESC",              "Stelle lassen", "bleibt, wie sie war, der Lauf geht weiter"),
    ("CTRL+ALT+SHIFT+E", "Klick fehlt",   "Lauf hält an — den neuen Knopf anklicken"),
    ("CTRL+ALT+SHIFT+W", "Klick weg",     "diesen Knopf gibt es nicht mehr"),
    ("CTRL+ALT+K",       "überspringen",  "die Wartezeit — am Punkt selbst wie ESC"),
    ("CTRL+ALT+U",       "zurück",        "den letzten Eintrag zurücknehmen"),
    ("CTRL+ALT+H",       "pausieren",     "Lauf anhalten, im Spiel navigieren"),
    ("CTRL+ALT+J",       "fertig",        "Liste zeigen — noch einmal: alles übernehmen"),
)


def _banner(name: str, count: int, target: str, others: list) -> None:
    """Was die Runde tut, was sie nicht tut, und womit man sie bedient."""
    print(f"\n{col('╔══ PUNKTE NACHKLICKEN ══╗', 'cyan')}")
    print(f"  „{name}“ läuft einmal ab, mit allen Wartezeiten — {count} Punkt(e) "
          "werden geprüft.")
    print(f"  {col('So geht es:', 'cyan')} vor jedem Klick steht der Zeiger auf der "
          f"Stelle, {REACT_SECONDS:g} s zum Reagieren.")
    print("  Maus bewegen = Countdown hält an: in Ruhe platzieren und klicken, ab "
          "dann klickt der Lauf dort.")
    print("  Nichts tun = stimmt die Farbe noch, klickt der Lauf selbst; sonst wartet "
          "er auf deinen Klick.")
    if target:
        print(f"  Gezählt wird nur, was in {col(target, 'cyan')} geklickt wird.")
    print()
    for key, what, why in KEYS:
        print(f"    {col(key.ljust(17), 'yellow')} {what.ljust(14)}"
              f"{hint(why)}")
    print()
    # **Der wichtigste Satz steht allein.** Alles bleibt in der Schwebe, bis
    # jemand übernimmt — wer das nicht weiss, hält eine beendete Runde für
    # gespeichert.
    print(f"  {warn('Gespeichert wird nur, was du übernimmst.')} Am Ende des Laufs kommt "
          "eine Liste aller Änderungen.")
    print("  Studio-Fenster zu oder Programm aus = die Liste ist weg und sequence.json "
          "bleibt, wie sie war.")
    print("  Wartet ein Block auf eine Farbe, die nicht kommt: die richtige Stelle "
          "klicken.")
    if others:
        print(f"  {info(f'{len(others)} Stelle(n) prüft die Runde nicht')} "
              f"{hint('(Nachprüfung, ELSE, einmalige Farbprüfung) — dafür bleibt walk.')}")


def stop_reclick(state: AutoClickerState, reason: str = "beendet",
                 keep: bool = True) -> None:
    """Beendet die Runde samt ihrem Lauf und legt das Ergebnis zur Prüfung vor.

    **Geschrieben wird hier nichts.** Während der Runde stehen die neuen Stellen
    in `reclick_set` und in der Kopie, die der Lauf abspielt; danach steht das
    Ergebnis in `reclick_review`, bis jemand es übernimmt (`apply_review`) oder
    verwirft. `keep=False` heisst: gleich verwerfen.

    Stufen: Abschluss einsammeln → Runde abnehmen (`_take_round`) → Lauf
    beenden und die vorige Sequenz zurück → Liste vorlegen, Stand fürs Studio.
    """
    # **Der Abschluss wird eingesammelt, bevor die Listen geleert werden.**
    # Danach ist der Verlauf weg, und das Fenster zeigte eine leere Runde —
    # ausgerechnet in dem Moment, in dem man nachsieht, was sie ergeben hat.
    shots = state.reclick_shots
    if shots is not None:
        shots.tick(force=True)
    summary = _status_data(state) if reclick_running(state) else None
    taken = _take_round(state)
    if taken is None:
        return
    remove_mouse_hook()
    _reported_windows.clear()
    _end_run(state, taken.thread)
    _restore_previous(state)
    pending = keep and taken.found
    with state.lock:
        state.reclick_run = None
        state.reclick_previous = None
        state.reclick_review = taken if pending else None
    taken.summary = {**(summary or {}), "active": False, "paused": False, "point": {},
                     "phase": "", "until": None, "reason": reason}
    _review_status(taken, review=taken.entries() if pending else [], applied=False,
                   discarded=taken.pending and not keep)
    _print_round_end(reason, taken, pending)


def _take_round(state: AutoClickerState):
    """Die Runde beenden und ihre Listen leeren: ihr `RoundResult`, oder None,
    wenn keine lief. Ein wartender Lauf wird dabei geweckt — er sieht die Runde
    beendet und hält an."""
    with state.lock:
        if not state.reclick_active:
            return None
        state.reclick_active = False
        state.reclick_paused = False
        result = RoundResult(
            sequence=state.reclick_sequence, thread=state.reclick_thread,
            placed=list(state.reclick_set), colors=dict(state.reclick_colors),
            steps=state.reclick_steps, shots=state.reclick_shots,
            scans=state.reclick_scans, file=state.reclick_file,
            remaining=len(state.reclick_points) - state.reclick_index)
        state.reclick_steps = state.reclick_scans = None
        state.reclick_adding = False
        state.reclick_added = None
        state.reclick_restart = False
        state.reclick_points = []
        state.reclick_index = 0
        state.reclick_set = []
        state.reclick_history = []
        state.reclick_other = 0
        state.reclick_target = ""
        state.reclick_name = ""
        state.reclick_sequence = None
        state.reclick_thread = None
        state.reclick_done = set()
        state.reclick_manual = set()
        state.reclick_current = None
        state.reclick_check = None
        state.reclick_answer = None
        state.reclick_phase = ""
        state.reclick_until = None
        state.reclick_colors = {}
        state.reclick_shots = None
    _set_gates(state, False)
    state.reclick_answered.set()
    return result


def _end_run(state: AutoClickerState, thread) -> None:
    """Hält den Lauf der Runde an und wartet auf ihn — ausser aus ihm selbst."""
    if thread is None or not thread.is_alive():
        return
    state.stop_event.set()
    state.pause_event.clear()
    if thread is not threading.current_thread():
        thread.join(timeout=STOP_WAIT)


def _save_round(state: AutoClickerState, target_sequence) -> bool:
    """Die Zielsequenz schreiben und eine geladene Fassung derselben nachziehen.

    **Geschrieben wird hier, nicht im Hook.** Ein Low-Level-Maus-Hook muss
    schnell zurückkommen — Windows hängt ihn sonst aus, und dann fehlen
    Klicks mitten in der Runde. Eine Datei zu schreiben ist meistens schnell,
    aber „meistens" ist für den Pfad, an dem die ganze Eingabe hängt, zu wenig.

    **Ob es geklappt hat, steht in der Meldung UND im Stand fuer das Studio.**
    `save_sequence_file` meldet seinen Fehler selbst — aber darunter stand
    trotzdem „gespeichert", und `.reclick.json` sagte `applied: True` ueber
    einer Datei, die nicht geschrieben wurde.
    """
    from ..persistence import activate_sequence, save_sequence_file, sequence_file
    saved = save_sequence_file(target_sequence, sequence_file(target_sequence.name))
    # **Eine Runde aus dem Studio arbeitet auf einer eigenen Kopie von der
    # Platte.** Ist dieselbe Sequenz hier geladen, hielt der Speicher danach
    # die ALTEN Stellen: ein Start per Hotkey klickte daneben, und das naechste
    # `save_points()` (CTRL+ALT+A, CTRL+ALT+U, Editor `done`) schrieb sie
    # zurueck — die Runde war verloren, ohne dass es jemand gesagt haette.
    with state.lock:
        active = state.active_sequence
    if (saved and active is not None and active is not target_sequence
            and active.name == target_sequence.name):
        activate_sequence(state, target_sequence)
    return saved


def _print_round_end(reason: str, result: RoundResult, kept: bool) -> None:
    """Was die Runde ergeben hat — und dass davon noch nichts geschrieben ist."""
    print(f"\n{col('[NACHKLICK]', 'cyan')} {reason}.")
    rows = result.entries()
    changes = sum(1 for row in rows if row["kind"] not in (PROBLEM, HINT))
    if not changes:
        print("  Keine Stelle verschoben.")
    elif not kept:
        print(f"  {warn(f'{changes} Änderung(en) verworfen')} "
              f"{hint('— sequence.json ist unverändert.')}")
    else:
        print(f"  {warn('Noch nichts gespeichert.')} Das würde sich ändern:")
    for row in rows if kept or not changes else ():
        label = f"#{row['id']}" if row["id"] is not None else "Scan"
        print(f"     {label} „{row['name']}“  {row['text']}")
    if changes and kept:
        print(f"  {col('CTRL+ALT+J', 'yellow')} übernimmt alles — im Studio lässt sich "
              "Einzelnes abwählen oder alles verwerfen.")
    if result.remaining > 0 and kept:
        print(hint(f"  {result.remaining} Punkt(e) standen noch aus — sie blieben, "
                   "wo sie waren."))
    # Gemeldet am 12.12.2026: nach dem Beenden war nicht zu sehen, ob ein
    # neuer Start mittendrin weitermacht. Er tut es nie.
    print(hint("  Der Lauf der Runde ist gestoppt — eine neue Runde fängt von vorn an."))


def review_open(state: AutoClickerState) -> bool:
    """Steht die Liste einer beendeten Runde noch da?"""
    with state.lock:
        return state.reclick_review is not None


def review_pending(state: AutoClickerState) -> bool:
    """Wartet darin etwas auf eine Entscheidung? Steht nur da, woran ein Scan
    scheiterte, ersetzt die nächste Runde die Liste einfach."""
    with state.lock:
        return state.reclick_review is not None and state.reclick_review.pending


def apply_review(state: AutoClickerState, off=(), delays=None) -> bool:
    """Die Liste übernehmen — der einzige Weg, auf dem die Runde etwas schreibt.

    Scheitert es, bleibt die Liste offen: sie ist alles, was von der Runde noch
    da ist, und ein zweiter Versuch kostet einen Tastendruck.
    """
    with state.lock:
        result, running = state.reclick_review, state.is_running
    if result is None:
        return False
    if not result.pending:
        return _close_review(state, result)
    note = _review_blocked(result, running, off)
    count = {} if note else _write_review(state, result, off, delays)
    if not note and not count:
        note = "Speichern hat nicht geklappt — noch einmal übernehmen (CTRL+ALT+J)."
    if note:
        print(f"\n{err('NICHT gespeichert.')} {note} {hint('Die Liste bleibt offen.')}")
        _review_status(result, note=note)
        return False
    with state.lock:
        state.reclick_review = None
    print(f"\n{ok('Übernommen und gespeichert.')} {_count_text(count)}")
    print(hint("  Jeder Schritt, der eine Stelle benutzt, zieht beim nächsten Lauf mit."))
    result.summary.update(count)
    _review_status(result, review=[], applied=True)
    return True


def _close_review(state: AutoClickerState, result: RoundResult) -> bool:
    """Eine Liste ohne Änderungen schliessen — geschrieben wird nichts."""
    with state.lock:
        state.reclick_review = None
    print(hint("\n  Liste geschlossen, es gab nichts zu speichern."))
    _review_status(result, review=[], applied=False)
    return True


def _write_review(state: AutoClickerState, result: RoundResult, off, delays) -> dict:
    """Scans und Sequenz schreiben — beides oder keines. `{}` = gescheitert.

    Die Scans zuerst: `_save_round()` lädt eine geladene Fassung der Sequenz
    samt ihren Scans neu, und die sollen dann schon die neuen sein.
    """
    from ..persistence import activate_sequence
    scans = result.scans
    before = scans.save(off) if scans is not None else []
    if before is None:
        return {}
    with state.lock:
        count = result.apply(off, delays)
    if not _save_round(state, result.sequence):
        with state.lock:
            result.undo()
        restore_files(before)
        return {}
    count["slots"] = len(before)
    if before:
        scans.save_photos(off)
        if state.active_sequence is result.sequence:
            activate_sequence(state, result.sequence)
    return count


def _review_blocked(result: RoundResult, running: bool, off=()) -> str:
    """Warum die Liste gerade nicht übernommen werden kann — "" heisst: sie kann."""
    from ..persistence import sequence_file
    if running:
        # Ein Lauf spielt womöglich gerade diese Sequenz.
        return "Es läuft gerade eine Sequenz — erst stoppen, dann übernehmen."
    if file_key(sequence_file(result.sequence.name)) != result.file:
        # Die Runde hielte sonst den Stand von vor der Änderung dagegen.
        return ("Die Sequenz wurde seit dem Start der Runde geändert und gespeichert, "
                "Übernehmen würde das überschreiben. Liste verwerfen und die Runde "
                "noch einmal machen.")
    changed = result.scans.outdated(off) if result.scans is not None else ""
    if changed:
        return (f"Der Scan „{changed}“ wurde inzwischen geändert. Seine Slots in der Liste "
                "abwählen, dann übernehmen.")
    return ""


def _count_text(count: dict) -> str:
    """„2 Stellen verschoben, 1 Klick neu“ — nur, was es gab."""
    parts = [f"{count[kind]} {one if count[kind] == 1 else many}" for kind, one, many in (
        ("changed", "Stelle verschoben", "Stellen verschoben"),
        ("recolored", "Farbe erneuert", "Farben erneuert"),
        ("added", "Klick neu", "Klicks neu"),
        ("removed", "Klick entfernt", "Klicks entfernt"),
        ("slots", "Scan neu ausgerichtet", "Scans neu ausgerichtet")) if count.get(kind)]
    return ", ".join(parts) or "Alles abgewählt, nichts geändert."


def discard_review(state: AutoClickerState, reason: str) -> bool:
    """Die Liste wegwerfen. Es gibt nichts zurückzudrehen — geschrieben war nichts."""
    with state.lock:
        result, state.reclick_review = state.reclick_review, None
    if result is None:
        return False
    if not result.pending:
        return _close_review(state, result)
    print(f"\n{warn('Liste der Klick-Runde verworfen')} "
          f"{hint(f'({reason}) — sequence.json ist unverändert.')}")
    _review_status(result, review=[], applied=False, discarded=True, reason=reason)
    return True


def _review_status(result: RoundResult, **changes) -> None:
    """Der Stand einer beendeten Runde fürs Studio."""
    global _last_status
    _last_status = time.monotonic()
    result.summary.update({"note": "", **changes, "stamp": time.time()})
    try:
        atomic_write(_STATUS_PATH, compact_json(result.summary))
    except (OSError, TypeError, ValueError):
        pass


def reclick_scan_gate(state: AutoClickerState, step: SequenceStep, report,
                      again: bool) -> str:
    """Nach jedem Item-Scan des Laufs (`state.scan_gate`) — s. `_round_scans.py`."""
    from ..runtime.debug import GATE_RUN, GATE_STOP
    with state.lock:
        scans = state.reclick_scans
    if scans is None or not reclick_running(state):
        return GATE_STOP
    known = len(scans.notes)
    try:
        return scans.check(state, step, report, again)
    except Exception as e:      # auch `cv2.error`, das nichts Engeres beerbt
        # Die Auskunft ist Beiwerk: scheitert sie, läuft der Scan wie immer.
        print(f"\n{warn('[SCAN]')} Prüfung von „{step.item_scan}“ nicht möglich: {e}")
        return GATE_RUN
    finally:
        if len(scans.notes) != known:
            _write_status(state)


def reclick_pause(state: AutoClickerState) -> None:
    """Lauf und Runde anhalten — Klicks gehen durch, ohne einen Punkt zu setzen."""
    with state.lock:
        if not state.reclick_active:
            return
        state.reclick_paused = not state.reclick_paused
        paused = state.reclick_paused
        adding = state.reclick_adding
    # Der Lauf hält mit an: navigieren, während er weiterklickt, ginge schief.
    # Wartet er auf den Klick eines neuen Knopfs, steht er auch danach noch.
    if paused or adding:
        state.pause_event.set()
    else:
        state.pause_event.clear()
    _write_status(state)
    if paused:
        print(f"\n{col('[PAUSE]', 'yellow')} Lauf angehalten — Klicks setzen KEINEN "
              "Punkt, navigiere, wie du willst.")
        print(f"  Fortsetzen: {col('CTRL+ALT+H', 'yellow')} erneut drücken")
    else:
        print(f"\n{col('[NACHKLICK]', 'cyan')} Weiter.")


def reclick_skip(state: AutoClickerState) -> None:
    """CTRL+ALT+K: an einem Punkt bleibt die Stelle, wo sie ist (wie ESC). In
    der regulären Wartezeit überspringt er sie, wie in jedem Lauf."""
    if _cancel_adding(state):
        return
    with state.lock:
        if not state.reclick_active:
            return
        asked = state.reclick_phase != PHASE_WAIT
    if asked and _keep(state):
        return
    state.skip_event.set()
    print(f"\n{col('[SKIP]', 'yellow')} Wartezeit übersprungen.")


def reclick_keep(state: AutoClickerState) -> None:
    """ESC: die Stelle bleibt, wie sie war, der Lauf geht weiter — auch der
    Ausweg, wenn man die Maus nur aus Versehen bewegt hat."""
    if wants_escape(state) and not _cancel_adding(state):
        _keep(state)


def wants_escape(state: AutoClickerState) -> bool:
    """Gehört ESC gerade der Runde? Die Hauptschleife meldet die Taste danach
    an und ab; die übrige Zeit bekommt sie das Spiel."""
    with state.lock:
        return (state.reclick_active and not state.reclick_paused
                and (state.reclick_adding or state.reclick_phase in ESCAPE_PHASES))


def _keep(state: AutoClickerState) -> bool:
    with state.lock:
        if state.reclick_check is None or state.reclick_answer is not None:
            return False
        state.reclick_answer = "keep"
    state.reclick_answered.set()
    return True


def reclick_add(state: AutoClickerState) -> None:
    """CTRL+ALT+SHIFT+E: hier fehlt ein Klick — der nächste wird eingefügt.

    Der Lauf hält sofort an (wie in der Pause), egal wo er gerade ist: ein
    neuer Bestätigungsknopf liegt auch über einem Menü, das ein Scan liest.
    Der Klick geht ans Spiel und wird ein eigener Schritt VOR dem, der jetzt
    dran ist; danach läuft es dort weiter. Noch einmal gedrückt oder ESC: doch
    nicht. Aus der Pause heraus geht es direkt — wer den Knopf erst suchen
    musste, hat ihn dann vor sich.
    """
    if _cancel_adding(state):
        return
    with state.lock:
        if not state.reclick_active or state.reclick_steps is None:
            print(f"\n{info('Es läuft keine Klick-Runde.')}")
            return
        state.reclick_adding = True
        state.reclick_added = None
        state.reclick_paused = False
        shots = state.reclick_shots
    state.pause_event.set()
    if shots is not None:
        shots.tick(force=True)
    _write_status(state)
    print(f"\n{col('[NEUER KLICK]', 'yellow')} Lauf angehalten — klick den Knopf, der "
          "dazugekommen ist (ESC = doch nicht).")


def _cancel_adding(state: AutoClickerState) -> bool:
    """Doch kein neuer Klick. False = es war keiner angefragt."""
    with state.lock:
        if not state.reclick_active or not state.reclick_adding:
            return False
        state.reclick_adding = False
        state.reclick_added = None
        paused = state.reclick_paused
    if not paused:
        state.pause_event.clear()
    _write_status(state)
    print(f"  {col('[WEITER]', 'yellow')} Kein neuer Klick.")
    return True


def _take_added(state: AutoClickerState) -> None:
    """Den Klick auf den neuen Knopf eintragen — in der Hauptschleife."""
    with state.lock:
        spot, step, shots = state.reclick_added, state.run_step, state.reclick_shots
    if spot is None:
        cursor = _cursor()
        if shots is not None and cursor is not None:
            shots.roll(*cursor, SHOT_BUSY)
        return
    if step is None:
        return                  # zwischen zwei Blöcken: gleich ist der nächste dran
    x, y, color = spot
    with state.lock:
        if not state.reclick_active or not state.reclick_adding:
            return
        run = state.reclick_run
        point, fresh = _point_for_added(run, state.reclick_sequence, x, y, color)
        new = SequenceStep(x=point.x, y=point.y, name=point.name, point_id=point.id,
                           recorded_color=point.color, delay_before=ADDED_DELAY)
        if not state.reclick_steps.insert_before(step, new, fresh):
            return
        if fresh:
            run.points.append(point)
        _recount(state)
        state.reclick_adding = False
        state.reclick_added = None
        # Was danach zu sehen ist, war eben noch verdeckt: die Stelle, vor der
        # der Lauf steht, wird noch einmal von vorn gezeigt und geprüft.
        state.reclick_restart = True
    if shots is not None:
        shots.before(point.id, (x, y))
        shots.clicked(point.id)
    _mark(state, point.id, ADDED)
    print(f"  {col('[EINGEFÜGT]', 'green')} Neuer Klick „{point.name}“ ({x}, {y}) vor "
          f"„{step.name or step.item_scan or 'Block'}“, Wartezeit {ADDED_DELAY:g} s.")
    state.pause_event.clear()


def _point_for_added(run: Sequence, seq: Sequence, x: int, y: int, color) -> tuple:
    """`(Punkt, neu?)` für einen eingefügten Klick, gesucht in der Lauf-Kopie.

    Ein vorhandener Punkt an derselben Stelle wird wiederverwendet, wie in
    jedem Editor — aber nur, wenn ihn die Runde nicht gerade verschoben hat:
    beim Übernehmen ist das eine eigene Entscheidung, und der neue Klick darf
    nicht an ihr hängen.
    """
    from ..persistence.sequences import point_at_position
    own = {p.id: (p.x, p.y) for p in seq.points}
    unmoved = [p for p in run.points if own.get(p.id) == (p.x, p.y)]
    point = point_at_position(unmoved, x, y, color)
    if point is not None:
        return point, False
    number = max((p.id for p in run.points), default=0) + 1
    return ClickPoint(x, y, f"P{number}", number,
                      color=tuple(color) if color else None), True


def reclick_remove(state: AutoClickerState) -> None:
    """CTRL+ALT+SHIFT+W: den Knopf, vor dem der Lauf steht, gibt es nicht mehr.

    Der Schritt entfällt ab sofort und in jeder weiteren Wiederholung; der
    Lauf macht mit dem nächsten weiter. Nur für Klicks und Warte-Punkte: ein
    Scan oder eine Taste ist kein Knopf, der verschwindet.
    """
    with state.lock:
        if not state.reclick_active or state.reclick_steps is None:
            print(f"\n{info('Es läuft keine Klick-Runde.')}")
            return
        step, shots = state.run_step, state.reclick_shots
        clicks = step is not None and block_type(step) in CLICK_BLOCKS
        if step is None or not (clicks or _waits_on_point(step)):
            print(f"\n{info('Der Lauf steht gerade vor keinem Klick')} "
                  f"{hint('— drück es, solange der Zeiger auf der Stelle steht.')}")
            return
        point_id = step.point_id if clicks else step.wait_condition.point_id
        if not state.reclick_steps.remove(step):
            return
        _recount(state)
        state.reclick_history.append((point_id, REMOVED))
        point = next((p for p in state.reclick_run.points if p.id == point_id), None)
    if shots is not None and point is not None:
        shots.before(point.id, (point.x, point.y), gone=True)
    # Derselbe Weg wie „Block überspringen“: er beendet jede Wartezeit sauber.
    state.skip_step_event.set()
    _write_status(state)
    print(f"  {col('[ENTFERNT]', 'yellow')} „{step.name or 'Block'}“ wird nicht mehr geklickt.")


def _recount(state: AutoClickerState) -> None:
    """Welche Punkte die Runde prüft und wie viele davon erledigt sind —
    nach jeder Änderung an den Schritten. Unter `state.lock` gerufen."""
    run = state.reclick_run
    if run is not None:
        known = {p.id for p in run.points}
        state.reclick_points = [i for i in click_points(run)[0] if i in known]
    state.reclick_index = len(state.reclick_done.intersection(state.reclick_points))


def _undo_step_change(state: AutoClickerState, point_id: int, kind: str) -> None:
    """Einen neuen oder entfernten Klick zurücknehmen (`reclick_back`)."""
    with state.lock:
        change = state.reclick_steps.undo_last() if state.reclick_steps else None
        if kind == ADDED and (change is None or change.fresh):
            state.reclick_done.discard(point_id)
        _recount(state)
        shots = state.reclick_shots
    if shots is not None:
        shots.forget(point_id)
    what = "der neue Klick ist wieder weg" if kind == ADDED else "wird wieder geklickt"
    print(f"  {col('[ZURÜCK]', 'yellow')} #{point_id} — {what}.")
    _write_status(state)


def reclick_back(state: AutoClickerState) -> None:
    """Den letzten Eintrag zurücknehmen — meist die zuletzt geprüfte Stelle.

    **Zurück heisst zurück.** Eine gesetzte Stelle fliegt aus der Liste, und
    der Lauf klickt wieder die alte. Zurückspulen kann ein Lauf nicht — der
    Punkt wird deshalb beim NÄCHSTEN Klick darauf von Hand gefragt, auch wenn
    seine Farbe passt. Kommt er nicht mehr vor, bleibt er, wie er war.
    """
    with state.lock:
        if not state.reclick_active:
            return
        if not state.reclick_history:
            print(f"  {hint('Noch nichts geprüft.')}")
            return
        point_id, kind = state.reclick_history.pop()
    if kind in (ADDED, REMOVED):
        _undo_step_change(state, point_id, kind)
        return
    with state.lock:
        state.reclick_done.discard(point_id)
        _recount(state)
        state.reclick_manual.add(point_id)
        state.reclick_known.get(state.reclick_name, {}).pop(point_id, None)
        recolored = state.reclick_colors.pop(point_id, None)
        discarded = None
        for i, entry in enumerate(state.reclick_set):
            if entry[0] == point_id:
                discarded = state.reclick_set.pop(i)
                break
        run, seq, shots = state.reclick_run, state.reclick_sequence, state.reclick_shots
    if shots is not None:
        shots.forget(point_id)
    # Das Original steht unverändert in der Sequenz — Stelle UND Farbe.
    original = next((p for p in (seq.points if seq else []) if p.id == point_id), None)
    if (discarded or recolored) and run is not None and original is not None:
        _move_in_run(state, run, point_id, (original.x, original.y), original.color)
    if discarded is not None:
        print(f"  {col('[ZURÜCK]', 'yellow')} #{point_id} zählt wieder als "
              f"({discarded[1][0]}, {discarded[1][1]}) — beim nächsten Mal von Hand.")
    else:
        print(f"  {col('[ZURÜCK]', 'yellow')} #{point_id} — beim nächsten Mal von Hand.")
    _write_status(state)


def _on_click_factory(state: AutoClickerState):
    """Der Klick-Callback für den Maus-Hook."""
    def _on_click(x: int, y: int, color) -> None:
        state.reclick_pressed = True
        _set_point(state, x, y, color)
    return _on_click


def _on_release_factory(state: AutoClickerState):
    """Die Maustaste ist wieder oben: der Lauf darf den Zeiger versetzen."""
    def _on_release() -> None:
        state.reclick_pressed = False
    return _on_release


def _set_point(state: AutoClickerState, x: int, y: int, color) -> None:
    """Ein Klick im Spiel — er zählt nur, solange der Lauf vor einem Punkt steht.

    Das ist die ganze Wartezeit davor, nicht nur die Reagierphase. **Alle
    anderen Klicks gehen am Punkt vorbei**, auch die des Laufs selbst: der Hook
    kann sie nicht von einem Handgriff unterscheiden. Bevor der Lauf klickt,
    nimmt er die Frage deshalb zurück (`_withdraw`).

    Der Hook muss schnell zurück: er reicht die Stelle nur weiter, eingetragen
    wird sie im Thread des Laufs (`_take_answer`).
    """
    with state.lock:
        adding = state.reclick_adding
        wanted = (state.reclick_added is None if adding else
                  state.reclick_check is not None and state.reclick_answer is None)
        if not state.reclick_active or state.reclick_paused or not wanted:
            return
        point_id = None if adding else state.reclick_check[0]
        target = state.reclick_target

    # **Ein Klick ausserhalb des Spiels ist kein Punkt.** Ausserhalb des Locks,
    # weil `clicked_window()` das Betriebssystem fragt.
    if not _in_target_window(target, x, y):
        foreign = clicked_window(x, y) or "?"
        if foreign not in _reported_windows:
            _reported_windows.add(foreign)
            print(f"\n  {warn('[IGNORIERT]')} Klick in „{foreign}“ — Punkte werden "
                  f"nur in „{target}“ gesetzt.")
            print(hint("     Fenster wechseln und weiterklicken; der Punkt ist "
                       "noch derselbe."))
        return

    with state.lock:
        if adding:
            # Der neue Knopf: eingetragen wird er gleich in der Hauptschleife
            # (`_take_added`), der Lauf steht solange.
            if state.reclick_adding:
                state.reclick_added = (x, y, color)
            return
        if (state.reclick_check is None or state.reclick_check[0] != point_id
                or state.reclick_answer is not None):
            return
        state.reclick_answer = (x, y, color)
    state.reclick_answered.set()


def _round_point(state: AutoClickerState, point_id) -> tuple:
    """`(Punkt der Lauf-Kopie, von Hand?)` — der Punkt ist None, wenn die Runde
    ihn nicht (mehr) zu prüfen hat."""
    with state.lock:
        run = state.reclick_run
        manual = point_id in state.reclick_manual
        if point_id in state.reclick_done and not manual:
            return None, False
    point = next((p for p in (run.points if run else []) if p.id == point_id), None)
    return point, manual


def reclick_wait_gate(state: AutoClickerState, step, seconds: float) -> bool:
    """Vor der Wartezeit eines Blocks: übernimmt die Runde sie?

    Ja, wenn danach ein Punkt geklickt wird, den sie noch nicht gezeigt hat —
    gewartet wird dann in `reclick_gate`, mit dem Zeiger schon auf der Stelle.
    So zählt die Wartezeit als Reagierzeit, und wer eingreift, muss nicht auf
    ihr Ende warten.
    """
    if not reclick_running(state) or block_type(step) not in CLICK_BLOCKS:
        return False
    point, _manual = _round_point(state, step.point_id)
    if point is None:
        return False
    with state.lock:
        state.reclick_delay = seconds
    return True


def reclick_after_click(state: AutoClickerState, step) -> None:
    """Der Lauf hat geklickt: gleich ist zu sehen, was es bewirkt hat."""
    shots = state.reclick_shots
    if shots is not None:
        shots.clicked(step.point_id)


def reclick_gate(state: AutoClickerState, step) -> str:
    """Vor jedem Klick des Laufs: der Punkt wird gezeigt und geprüft.

    "click" = klicken wie immer, "done" = der Nutzer hat die Stelle schon
    geklickt (der Klick ging ans Spiel), "stop" = Runde vorbei oder Block
    übersprungen. Jeder Punkt kommt einmal je Runde dran; danach klickt der
    Lauf ihn ohne Frage — in den weiteren Durchläufen also an der neuen Stelle.
    """
    with state.lock:
        if not state.reclick_active:
            return "stop"
        delay, state.reclick_delay = state.reclick_delay, 0.0
        shots = state.reclick_shots
    # Das Nachher-Bild des vorigen Klicks, bevor dieser hier etwas verändert.
    if shots is not None and shots.tick(force=True):
        _write_status(state)
    point, manual = _round_point(state, step.point_id)
    if point is None:
        return "click"
    with state.lock:
        state.reclick_current = point.id
    return _Approach(state, point, delay, manual).run()


def _is_known(state: AutoClickerState, point) -> bool:
    """Hat eine frühere Runde diesen Punkt an genau dieser Stelle schon gezeigt?"""
    with state.lock:
        known = state.reclick_known.get(state.reclick_name, {})
        return known.get(point.id) == (point.x, point.y)


class _Approach:
    """Der Lauf steht vor einem Klick: Wartezeit, Reagierphase, Farbprüfung."""

    def __init__(self, state: AutoClickerState, point, delay: float, manual: bool):
        self.state, self.point, self.manual = state, point, manual
        # Was eine frühere Runde schon gezeigt hat, hält nicht noch einmal auf;
        # wer mit „zurück“ von Hand gefragt wird, wartet ohnehin unbegrenzt.
        react = 0.0 if manual or _is_known(state, point) else REACT_SECONDS
        self.reaction = Reaction(time.monotonic(), delay, react)
        state.reclick_restart = False
        self.name = point.name or f"Punkt {point.id}"
        self.target = state.reclick_target
        self.asking = False
        self.said_placing = False
        self.seen = None
        self._place_pointer()

    def _in_game(self, x: int, y: int) -> bool:
        return _in_target_window(self.target, x, y)

    def _place_pointer(self) -> None:
        _await_release(self.state)
        _jump(self.point.x, self.point.y)
        self.reaction.anchor(_cursor())

    def run(self) -> str:
        state = self.state
        while True:
            if _is_over(state) or state.skip_step_event.is_set():
                _withdraw(state)
                return "stop"
            self._sit_out_pause()
            if state.reclick_restart:
                self._restart()
            now, reaction = time.monotonic(), self.reaction
            if state.skip_event.is_set():
                state.skip_event.clear()
                reaction.skip_wait(now)
            if reaction.track(now, _cursor(), self._in_game):
                self._place_pointer()
            if self._may_click(now):
                return "click"
            self._announce(now)
            if state.reclick_answered.wait(AUTO_POLL):
                return self._answered()

    def _restart(self) -> None:
        """Eben kam ein neuer Klick dazwischen: von vorn, mit voller
        Reagierzeit. Was von der Wartezeit noch fehlt, bleibt stehen."""
        now = time.monotonic()
        self.state.reclick_restart = False
        self.reaction = Reaction(now, self.reaction.delay_end - now,
                                 0.0 if self.manual else REACT_SECONDS)
        self.asking = self.said_placing = False
        self._place_pointer()

    def _sit_out_pause(self) -> None:
        """CTRL+ALT+H/G: alles rückt nach hinten. Navigiert wurde währenddessen
        auch — danach steht der Zeiger wieder auf der Stelle."""
        state, began = self.state, time.monotonic()
        while state.pause_event.is_set() and not _is_over(state):
            time.sleep(AUTO_POLL)
        paused = time.monotonic() - began
        if paused >= AUTO_POLL:
            self.reaction.shift(paused)
            if not self.reaction.placing:
                self._place_pointer()

    def _may_click(self, now: float) -> bool:
        """Zeit um, nichts gemacht, Farbe passt: der Lauf klickt selbst."""
        reaction, point = self.reaction, self.point
        if self.asking or reaction.placing or now < reaction.end:
            return False
        if self.manual or not point.color:
            self._ask()
            return False
        self.seen = _pixel(point)
        if self.seen is not None and color_distance(self.seen, point.color) <= AUTO_TOLERANCE:
            # Ein Klick in genau diesem Augenblick gewinnt.
            if not _withdraw(self.state):
                return False
            _shoot(self.state, point)
            _mark(self.state, point.id, "auto")
            print(f"  {col('[STIMMT]', 'green')} #{point.id} {self.name}")
            return True
        if now >= reaction.end + AUTO_WAIT:
            self._ask()
        return False

    def _ask(self) -> None:
        self.asking = True
        point = self.point
        if self.manual:
            print(f"  {warn('[VON HAND]')} #{point.id} {self.name} — klick die richtige Stelle.")
        elif not point.color:
            print(f"  {warn('[VON HAND]')} #{point.id} {self.name} — ohne gespeicherte Farbe "
                  "nicht prüfbar; klick die Stelle.")
        else:
            seen_text = describe_color(self.seen) if self.seen else "nicht lesbar"
            print(f"  {warn('[GEÄNDERT]')} #{point.id} {self.name} — Farbe passt nicht mehr "
                  f"(gespeichert {describe_color(point.color)}, jetzt {seen_text}).")
            print(hint("     Klick die richtige Stelle — oder hier, wenn sie doch stimmt "
                       "(ESC = lassen, wie sie war)."))

    def _announce(self, now: float) -> None:
        """Sagt Hook und Studio, was gerade gilt, und legt ein Bild bereit."""
        reaction, until = self.reaction, None
        if reaction.placing:
            phase = PHASE_PLACE
            if not self.said_placing:
                self.said_placing = True
                print(f"  {col('[PLATZIEREN]', 'yellow')} #{self.point.id} {self.name} — "
                      "Countdown angehalten; klick die Stelle (ESC = lassen).")
        elif self.asking:
            phase = PHASE_ASK
        elif now < reaction.window:
            phase, until = PHASE_WAIT, reaction.window
        elif now < reaction.end:
            phase, until = PHASE_REACT, reaction.end
        else:
            phase = PHASE_CHECK
        _open_question(self.state, self.point.id, "click", phase, self.seen,
                       None if until is None else time.time() + until - now)
        _roll(self.state, reaction, phase)

    def _answered(self) -> str:
        verdict = _take_answer(self.state, self.point)
        if verdict != "click":
            return verdict
        # ESC lässt die Stelle, kürzt aber die Wartezeit nicht ab: das Menü ist
        # womöglich noch gar nicht offen.
        self._wait_out_delay()
        if _is_over(self.state):
            return "stop"
        _shoot(self.state, self.point)
        return "click"

    def _wait_out_delay(self) -> None:
        state, reaction = self.state, self.reaction
        while not _is_over(state) and not state.skip_step_event.is_set():
            self._sit_out_pause()
            now = time.monotonic()
            if now >= reaction.delay_end or state.skip_event.is_set():
                break
            _set_phase(state, PHASE_WAIT, time.time() + reaction.delay_end - now)
            time.sleep(AUTO_POLL)
        state.skip_event.clear()
        _set_phase(state, "", None)


def _is_over(state: AutoClickerState) -> bool:
    return not reclick_running(state) or state.stop_event.is_set()


def _cursor():
    try:
        return get_cursor_pos()
    except Exception:
        return None


def _pixel(point):
    try:
        return get_screen_pixel(point.x, point.y)
    except Exception:
        return None


def _await_release(state: AutoClickerState) -> None:
    """Wartet, bis der Nutzer die Maustaste losgelassen hat.

    Der Klick zählt beim Drücken. Versetzte der Lauf den Zeiger sofort weiter,
    sähe das Spiel die Taste an einer Stelle gehen und an der nächsten kommen:
    ein Ziehen statt eines Klicks.
    """
    deadline = time.monotonic() + RELEASE_WAIT
    while (state.reclick_pressed and time.monotonic() < deadline
           and not _is_over(state)):
        time.sleep(0.01)


def _roll(state: AutoClickerState, reaction, phase: str) -> None:
    """Ein frisches Bild um den Zeiger bereithalten (`RoundShots.roll`)."""
    shots = state.reclick_shots
    if shots is not None and reaction.cursor is not None:
        idle = phase in (PHASE_WAIT, PHASE_COLOR)
        shots.roll(*reaction.cursor, SHOT_IDLE if idle else SHOT_BUSY)


def _shoot(state: AutoClickerState, point) -> None:
    """Das Vorher-Bild: gleich klickt der Lauf diese Stelle."""
    shots = state.reclick_shots
    if shots is not None:
        shots.before(point.id, (point.x, point.y))


def _open_question(state: AutoClickerState, point_id: int, mode: str, phase: str,
                   seen=None, until=None) -> None:
    """Ab jetzt zählt ein Klick als Antwort zu diesem Punkt. Ist die Frage schon
    offen, ändert sich nur, was dazu gilt — eine Antwort darauf bleibt stehen."""
    with state.lock:
        if not state.reclick_active:
            return
        if state.reclick_check is None or state.reclick_check[0] != point_id:
            state.reclick_answer = None
            state.reclick_answered.clear()
        state.reclick_check = (point_id, tuple(seen) if seen else None, mode)
    _set_phase(state, phase, until)


def _set_phase(state: AutoClickerState, phase: str, until) -> None:
    """Merkt sich die Phase und schreibt den Stand, wenn sich etwas geändert hat."""
    from ..runtime import status
    with state.lock:
        old, old_until = state.reclick_phase, state.reclick_until
        # `until` wird in jedem Durchgang neu gerechnet; ein paar Millisekunden
        # Unterschied sind keine Änderung, eine Pause dazwischen schon.
        moved = (until is None) != (old_until is None) or (
            until is not None and abs(until - old_until) > 0.1)
        if phase == old and not moved:
            return
        state.reclick_phase, state.reclick_until = phase, until
    if phase == PHASE_WAIT:
        now = time.time()
        status.waiting_for(state, {"kind": "time", "text": "Wartezeit vor dem Klick",
                                   "since": now, "until": until,
                                   "total": round(max(0.0, until - now), 2)})
    elif old == PHASE_WAIT:
        status.waiting_for(state, None)
    _write_status(state)


def _withdraw(state: AutoClickerState) -> bool:
    """Nimmt die Frage zurück. False = es liegt schon eine Antwort da."""
    with state.lock:
        if state.reclick_answer is not None:
            return False
        state.reclick_check = None
    _set_phase(state, "", None)
    return True


def reclick_color_gate(state: AutoClickerState, step, met: bool, timed_out: bool):
    """Während ein Block auf eine Farbe wartet: ist sein Warte-Punkt noch richtig?

    Gerufen aus jedem Durchgang der Warte-Schleife (`_round_verdict` in
    `runtime/steps.py`). **Geändert werden nur Koordinaten und Farbe des
    Punkts** — Wartezeit, Typ, Klickart und alles andere am Block bleiben.

    - Kommt die Farbe von selbst, ist der Punkt bestätigt (None: normal weiter).
      Klickt der Block ihn auch, fehlt noch die Reagierzeit: zu sehen ist die
      Stelle ja erst jetzt. Die gibt ihm `reclick_gate`.
    - Klickt der Nutzer vorher eine Stelle, wird sie der Punkt, und das Warten
      ist erfüllt: GATE_RUN — oder GATE_SKIP, wenn der Block genau diesen Punkt
      auch klickt; dann war der Klick des Nutzers sein Klick.
    - Ist er beim Eintreffen der Farbe gerade am Platzieren, oder kommt sie
      nicht: GATE_HOLD — weiter warten, eine abgelaufene Zeitgrenze löst nichts
      aus, sondern die Runde fragt.
    """
    from ..runtime.debug import GATE_HOLD, GATE_STOP
    if not _waits_on_point(step):
        return None
    if not reclick_running(state):
        return GATE_STOP
    point, manual = _round_point(state, step.wait_condition.point_id)
    if point is None:
        return None
    if _wait_restarted(state) and not met:
        return None
    with state.lock:
        pending = state.reclick_check is not None and state.reclick_check[0] == point.id
        answered = pending and state.reclick_answer is not None
    if answered:
        return _color_answered(state, step, point)
    if not pending:
        _wait_begin(state, point, manual)
    placing = _track_wait(state, met and not manual)
    if met and not manual and not placing:
        # Ein Klick in genau diesem Augenblick gewinnt; der nächste Durchgang
        # holt ihn ab.
        if not _withdraw(state):
            return GATE_HOLD
        if not _clicks_wait_point(step):
            _shoot(state, point)
            _mark(state, point.id, "auto")
            print(f"  {col('[STIMMT]', 'green')} #{point.id} "
                  f"{point.name or f'Punkt {point.id}'} — Farbe ist gekommen.")
        return None
    if timed_out and not placing:
        _wait_overdue(state, point)
    return GATE_HOLD


def _wait_restarted(state: AutoClickerState) -> bool:
    """Kam ein neuer Klick dazwischen? Dann fängt das Warten von vorn an, samt
    Zeitgrenze (das None des Gates lässt sie los, wenn sie ausgesetzt war)."""
    if not state.reclick_restart:
        return False
    state.reclick_restart = False
    _withdraw(state)
    return True


def _clicks_wait_point(step) -> bool:
    """Klickt der Block genau den Punkt, auf dessen Farbe er wartet?"""
    return (step.point_id == step.wait_condition.point_id
            and block_type(step) == BLOCK_WAIT_CLICK)


def _color_answered(state: AutoClickerState, step, point):
    """Der Nutzer hat am Warte-Punkt geklickt oder ihn gelassen — das Gate dazu."""
    from ..runtime.debug import GATE_RUN, GATE_SKIP, GATE_STOP
    verdict = _take_answer(state, point)
    if verdict == "stop":
        return GATE_STOP
    if verdict == "click":             # die Stelle bleibt: normal weiter warten
        return None
    return GATE_SKIP if _clicks_wait_point(step) else GATE_RUN


def _track_wait(state: AutoClickerState, met: bool) -> bool:
    """Maus beim Farb-Warten verfolgen. True = der Nutzer platziert gerade.

    Entschieden wird das erst, wenn die Farbe da ist (`met`), und nicht schon
    während des Wartens: das kann Minuten dauern, und wer dabei die Maus
    bewegt, will deshalb noch nichts setzen.
    """
    reaction, target = state.reclick_reaction, state.reclick_target
    if reaction is None:
        return False
    now = time.monotonic()
    reaction.track(now, _cursor(), lambda x, y: False)
    if (met and not reaction.placing
            and reaction.busy(now, lambda x, y: _in_target_window(target, x, y))):
        reaction.placing = True
        print(f"  {col('[PLATZIEREN]', 'yellow')} Farbe ist da, du bist am Platzieren — "
              "klick die Stelle (ESC = lassen).")
        _set_phase(state, PHASE_PLACE, None)
    _roll(state, reaction, state.reclick_phase)
    return reaction.placing


def _wait_begin(state: AutoClickerState, point, manual: bool) -> None:
    """Ein Block fängt an, auf den Punkt zu warten: ab jetzt zählt ein Klick."""
    with state.lock:
        state.reclick_current = point.id
        state.reclick_wait_prompted = False
    name = point.name or f"Punkt {point.id}"
    if manual:
        print(f"  {warn('[VON HAND]')} #{point.id} {name} — wartet auf Farbe; "
              "klick die richtige Stelle.")
    else:
        print(f"  {col('[WARTET]', 'cyan')} #{point.id} {name} — wartet auf "
              f"{describe_color(point.color) if point.color else 'Farbe'}.")
        print(hint("     Ist es im Spiel so weit und der Lauf wartet weiter: "
                   "die richtige Stelle klicken (CTRL+ALT+K = Stelle stimmt)."))
    _await_release(state)
    _jump(point.x, point.y)
    reaction = Reaction(time.monotonic(), open_end=False)
    reaction.anchor(_cursor())
    with state.lock:
        state.reclick_reaction = reaction
    _open_question(state, point.id, "wait", PHASE_ASK if manual else PHASE_COLOR)


def _wait_overdue(state: AutoClickerState, point) -> None:
    """Die Zeitgrenze ist um — einmal sagen, dass die Runde jetzt auf dich wartet."""
    with state.lock:
        if state.reclick_wait_prompted:
            return
        state.reclick_wait_prompted = True
    name = point.name or f"Punkt {point.id}"
    print(f"  {warn('[GEÄNDERT?]')} #{point.id} {name} — die Farbe kam in der "
          "Wartezeit nicht.")
    print(hint("     Klick die richtige Stelle — oder ESC, wenn sie stimmt und "
               "der Lauf weiter warten soll."))
    _set_phase(state, PHASE_ASK, None)


def _take_answer(state: AutoClickerState, point) -> str:
    """Was der Hook geliefert hat, eintragen — im Thread des Laufs, nicht im Hook."""
    with state.lock:
        answer = state.reclick_answer
        active = state.reclick_active
        shots = state.reclick_shots
        state.reclick_answer = None
        state.reclick_check = None
    state.reclick_answered.clear()
    _set_phase(state, "", None)
    if not active or answer is None:
        return "stop"
    name = point.name or f"Punkt {point.id}"
    if answer == "keep":
        _mark(state, point.id, "skipped")
        print(f"  {col('[BLEIBT]', 'yellow')} #{point.id} {name} bleibt, wo er ist.")
        return "click"
    x, y, color = answer
    old = (point.x, point.y)
    # Ein Pixel Abweichung ist keine Korrektur — siehe MATCH_TOLERANCE.
    same = abs(old[0] - x) <= MATCH_TOLERANCE and abs(old[1] - y) <= MATCH_TOLERANCE
    if shots is not None:
        shots.before(point.id, (x, y), None if same else old)
        shots.clicked(point.id)
    _take_position(state, point, old, None if same else (x, y), color)
    _await_release(state)
    return "done"


def _take_position(state: AutoClickerState, point, old, new, color) -> None:
    """Die geklickte Stelle verbuchen — `new` ist None, wenn es die alte ist."""
    label = f"#{point.id} {point.name or f'Punkt {point.id}'}"
    color_text = f"  {describe_color(color)}" if point.color and color else ""
    if new is None:
        recolored = _recolor(state, point, color)
        _mark(state, point.id, "fits")
        print(f"  {col('[PASST]', 'green')} {label} — bestätigt"
              f"{', neue Farbe übernommen' if recolored else ''}.{color_text}")
        return
    with state.lock:
        state.reclick_set = [e for e in state.reclick_set if e[0] != point.id]
        state.reclick_set.append((point.id, old, new, color))
        run = state.reclick_run
    if run is not None:
        _move_in_run(state, run, point.id, new, color)
    _mark(state, point.id, "placed")
    print(f"  {col('[GESETZT]', 'green')} {label}  "
          f"({old[0]}, {old[1]}) → ({new[0]}, {new[1]}){color_text}")


def _recolor(state: AutoClickerState, point, color) -> bool:
    """Die Stelle stimmt, ihre Farbe nicht mehr: die neue übernehmen.

    Ohne das blieb die alte stehen. Die nächste Runde hielt am selben Punkt
    wieder an, und ein Block, der auf die Farbe wartet, hing im normalen Lauf
    bis zur Zeitgrenze — obwohl man die Stelle gerade bestätigt hatte.
    """
    if not point.color or not color or color_distance(point.color, color) <= COLOR_NOISE:
        return False
    with state.lock:
        state.reclick_colors[point.id] = tuple(color)
        run = state.reclick_run
    if run is not None:
        _move_in_run(state, run, point.id, (point.x, point.y), tuple(color))
    return True


def _move_in_run(state: AutoClickerState, run, point_id: int, position, color) -> None:
    """Die Stelle in der Kopie des Laufs setzen — jeder Schritt darauf zieht mit."""
    from ..persistence.sequences import resolve
    with state.lock:
        point = next((p for p in run.points if p.id == point_id), None)
        if point is None:
            return
        point.x, point.y = position
        if point.color and color:
            point.color = color
        points = {p.id: p for p in run.points}
    resolve(points, run, quiet=True)


def _mark(state: AutoClickerState, point_id: int, kind: str) -> None:
    """Einen Punkt als geprüft verbuchen — in dieser Runde und für die nächste."""
    with state.lock:
        source = state.reclick_run or state.reclick_sequence
        point = next((p for p in (source.points if source else []) if p.id == point_id), None)
        if point is not None:
            known = state.reclick_known.setdefault(state.reclick_name, {})
            known[point_id] = (point.x, point.y)
        state.reclick_history.append((point_id, kind))
        state.reclick_done.add(point_id)
        state.reclick_manual.discard(point_id)
        state.reclick_index = len(state.reclick_done.intersection(state.reclick_points))
    _write_status(state)


def _jump(x: int, y: int) -> None:
    """Setzt den Zeiger auf die gespeicherte Stelle.

    **Der Zeiger steht schon dort, wo der Punkt war.** Stimmt die Stelle doch,
    ist es ein Klick; sonst eine Mausbewegung von dort aus, statt die alte
    Stelle als Zahlenpaar auf dem Schirm zu suchen.
    """
    try:
        set_cursor_pos(x, y)
    except Exception:
        pass
