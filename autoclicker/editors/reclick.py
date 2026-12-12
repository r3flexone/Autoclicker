"""Punkte kalibrieren, indem man sie der Reihe nach von Hand anklickt.

Der Unterschied zu `walk_points`: dort springt der Zeiger hin, ohne zu
klicken — und ein Punkt im dritten Untermenü ist gar nicht sichtbar, solange
die ersten beiden Klicks fehlen. Hier geht jeder Klick ans Spiel und öffnet
damit die Stelle, an der der nächste Punkt liegt.

**Die Runde arbeitet auf PUNKTEN, nicht auf einer Sequenz.** Von der Sequenz
kommt genau eine Sache: die Reihenfolge, in der ihre Punkte geklickt werden —
denn in ihr öffnet ein Klick die Stelle für den nächsten. Danach ist sie
uninteressant: die Sequenzdatei wird nicht angefasst, nicht geladen, nicht
aktiviert. Wartezeiten, Bedingungen, ELSE, Scans und die Reihenfolge bleiben,
wie sie sind; geschrieben wird `x`, `y` und (wenn der Punkt eine hatte) die
Farbe im Punkt-Pool der jeweiligen `sequence.json`.

**Geschrieben wird erst am Schluss, und nur auf ausdrückliches Übernehmen.**
Bis dahin liegen die neuen Stellen in `state.reclick_set` und die Punkte
sind unverändert — auch im Speicher. Das ist der Unterschied zwischen einer
abgebrochenen Runde und einer halb überschriebenen `sequence.json`: wer das
Fenster zumacht, das Programm beendet oder verwirft, verliert die Runde und
nichts sonst.

Was sie nicht erreicht, sagt sie am Ende: beobachtete Pixel und ELSE-Klicks
kommen in einem normalen Durchlauf nicht vor; dafür bleibt `walk`. Slots und Scan-Regionen repariert `repair` bzw. `fix`.

Sie läuft aus dem Maus-Hook, nicht aus der Konsole — deshalb schliesst der
Punkte-Editor beim Start, und alles Weitere sind globale Hotkeys.
"""

import threading
import time
from pathlib import Path

from ..models import (
    AutoClickerState,
    BLOCK_CLICK,
    BLOCK_WAIT_CLICK,
    Sequence,
    block_type,
)
from ..config import RECLICK_STATUS_FILE
from ..utils import (col, err, hint, info, ok, describe_color, warn,
                     atomic_write, compact_json)
from ..winapi import (
    get_client_rect_by_title,
    get_screen_pixel,
    install_mouse_hook,
    remove_mouse_hook,
    send_click,
    set_cursor_pos,
)
from ._click_window import clicked_window

# Die beiden Block-Typen, die wirklich klicken. `block_type()` ist die eine
# Klassifikation im Projekt — eine zweite Liste hier wäre die Stelle, an der ein
# neuer Typ vergessen wird.
CLICK_BLOCKS = (BLOCK_CLICK, BLOCK_WAIT_CLICK)

# Wie lange nach einem Klick gewartet wird, bevor der Zeiger auf die nächste
# Stelle springt. **Sofort springen geht nicht**: der Hook meldet den DRUCK, das
# Loslassen kommt erst danach — dazwischen die Maus wegzuziehen macht aus dem
# Klick ein Ziehen. Ein Viertelsekunde reicht dem Loslassen und ist kurz genug,
# dass der Zeiger schon dasteht, wenn man den nächsten Punkt ansieht.
JUMP_DELAY = 0.25

# Wie weit ein Klick von der gespeicherten Stelle abweichen darf und trotzdem als
# „bestätigt" gilt. Der Zeiger wird von uns dorthin gesetzt, und trotzdem kommt
# der Klick gelegentlich einen Pixel daneben zurück (DPI-Skalierung, ein Hauch
# Mausbewegung). Ohne die Toleranz schriebe jede Bestätigung den Punkt um einen
# Pixel um und zählte als Änderung — Rauschen in genau der Liste, die sagen soll,
# was sich geändert hat. Absichtlich winzig: eine gewollte Korrektur ist nie 2 px.
MATCH_TOLERANCE = 2

# **Was noch stimmt, bestätigt die Runde selbst** (`_auto_confirm`). Nach einem
# Spiel-Update hat sich meist nur ein Teil der Punkte verschoben; vorher kostete
# jeder andere trotzdem einen Klick von Hand. Erkannt wird das an der Farbe, die
# der Punkt gespeichert hat — dieselbe Frage, die der Lauf beim Farb-Trigger
# stellt, mit derselben Toleranz (`pixel_wait_tolerance`). Passt sie, klickt die
# Runde den Punkt selbst (der Klick öffnet ja das nächste Menü) und geht weiter;
# passt sie nicht, hält sie an, und man klickt die neue Stelle.
#
# Gewartet wird bis `AUTO_WAIT`, weil das Menü nach dem vorigen Klick erst
# aufgehen muss. Ein Punkt ohne gespeicherte Farbe wird nie selbst bestätigt:
# ohne Farbe gibt es nichts, woran man „stimmt noch" sehen könnte.
AUTO_WAIT = 1.5
AUTO_POLL = 0.05
# Wie lange ein eigener Klick der Runde im Hook erwartet wird.
INJECTED_TTL = 1.0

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
        i = state.reclick_index
        history = list(state.reclick_history)
        placed = {entry[0]: entry for entry in state.reclick_set}
        seq = state.reclick_sequence
        check = state.reclick_check
        pool = list(seq.points if seq is not None else state.points)
        data = {"active": active, "paused": state.reclick_paused and active,
                 "name": state.reclick_name, "target": state.reclick_target,
                 "others": state.reclick_other}
    points = {p.id: p for p in pool}
    data["index"] = i
    data["total"] = len(ids)
    data["point"] = _point_json(points.get(ids[i])) if i < len(ids) else {}
    # Der Verlauf ist das, was die Konsole Zeile für Zeile ausgibt — im Fenster
    # steht er als Liste, damit man ihn beim Klicken überfliegen kann.
    data["history"] = [
        {"id": pid, "kind": kind,
         "name": (points[pid].name or f"Punkt {pid}") if pid in points else f"Punkt {pid}",
         "old": list(placed[pid][1]) if pid in placed else None,
         "new": list(placed[pid][2]) if pid in placed else None}
        for pid, kind in history]
    data["changed"] = len(placed)
    data["auto"] = sum(1 for _pid, kind in history if kind == "auto")
    # Der Punkt, der nicht mehr passt: hier muss jemand hinsehen.
    if check is not None and data["point"].get("id") == check[0]:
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
    try:
        atomic_write(_STATUS_PATH, compact_json(_status_data(state)))
    except (OSError, TypeError, ValueError, AttributeError):
        pass



def click_points(seq: Sequence) -> tuple[list, list]:
    """(Punkt-IDs zum Nachklicken, IDs die eine Runde nicht erreicht).

    Reihenfolge des Laufs (INIT, Loop-Phasen, END), denn genau so öffnet ein
    Klick die Stelle für den nächsten. Jeder Punkt kommt einmal vor.

    Der zweite Wert sind die Stellen, an denen in einem normalen Durchlauf
    niemand klickt — sie zu verschweigen hiesse, die Sequenz für repariert zu halten.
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
        if block_type(step) in CLICK_BLOCKS:
            remember(clicks, step.point_id)
    for step in steps_list:
        remember(others, step.point_id)
        for condition in (step.wait_condition, step.verify_condition, step.else_config):
            if condition is not None:
                remember(others, condition.point_id)
    return clicks, others


def reclick_running(state: AutoClickerState) -> bool:
    with state.lock:
        return state.reclick_active


def prepare_reclick(state: AutoClickerState, seq: Sequence = None) -> tuple:
    """Prüft die Lage und legt die Runde in den State. `(ids, sonstige)` oder `None`.

    `seq` liefert **nur die Reihenfolge**. Ohne Angabe wird die geladene Sequenz
    genommen — der Weg aus dem Punkte-Menü. Das Studio reicht ihre eigene herein,
    ohne dass die geladene dadurch wechselt: welche Sequenz der Hauptprozess
    gerade scharf hat, geht eine Kalibrier-Runde nichts an.

    Getrennt vom Hook, weil alles daran messbar ist ausser dem Hook selbst: was
    geklickt werden kann, in welcher Reihenfolge, und was eine Runde nicht
    erreicht. Der Hook ist die Plattform-Grenze und bleibt in `start_reclick`.
    """
    with state.lock:
        if state.is_running:
            print(f"\n{err('Stoppe zuerst den Klicker')} {hint('(CTRL+ALT+S)')}")
            return None
        if state.recording_active:
            print(f"\n{err('Aufnahme läuft')} {hint('(CTRL+ALT+J beendet sie)')}")
            return None
        # Ein gestellter Countdown ist ein Start mit Verzögerung — mitten in der
        # Runde wäre er genau der Zeitablauf, der hier nichts verloren hat. Er
        # wird abgelehnt statt still abgeräumt: wer ihn gestellt hat, soll es
        # entscheiden.
        if state.countdown_active:
            print(f"\n{err('Ein Countdown läuft — er würde mitten in die Runde starten')} "
                  f"{hint('(CTRL+ALT+S bricht ihn ab)')}")
            return None
        if state.reclick_active:
            return None
        if seq is None:
            seq = state.active_sequence
        points = {p.id: p for p in seq.points} if seq is not None else {}

    if seq is None:
        print(f"\n{err('Keine Sequenz geladen.')} "
              f"{hint('CTRL+ALT+L lädt eine — die Reihenfolge kommt aus ihr.')}")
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
        state.reclick_paused = False
        state.reclick_points = ids
        state.reclick_index = 0
        state.reclick_set = []
        state.reclick_history = []
        state.reclick_other = len(others)
        state.reclick_target = target
        state.reclick_name = seq.name
        state.reclick_sequence = seq
        _reset_auto(state)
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
    """Startet die Runde samt Maus-Hook. False = konnte nicht starten (mit Meldung)."""
    prepared = prepare_reclick(state, seq)
    if prepared is None:
        return False
    ids, others = prepared

    if not install_mouse_hook(_on_click_factory(state)):
        with state.lock:
            state.reclick_active = False
            state.reclick_points = []
        print(f"\n{err('Maus-Hook konnte nicht installiert werden!')}")
        print("  Mögliche Ursache: Administratorrechte erforderlich.")
        return False

    with state.lock:
        target, name = state.reclick_target, state.reclick_name
    _banner(name, len(ids), target, others)
    _show_current(state)
    return True


# Die vier Griffe während der Runde. Als Tabelle und nicht als fünf Fliesstext-
# Zeilen: was man während des Klickens nachschlägt, muss man FINDEN, und ein
# Absatz zwingt zum Lesen von vorn. Dieselbe Liste steht im Studio.
KEYS = (
    ("CTRL+ALT+K", "überspringen", "Punkt bleibt, wo er ist"),
    ("CTRL+ALT+U", "zurück",       "einen Punkt zurück, noch mal"),
    ("CTRL+ALT+H", "pausieren",    "navigieren, ohne einen Punkt zu verbrauchen"),
    ("CTRL+ALT+J", "übernehmen",   "fertig — JETZT werden die Punkte geschrieben"),
)


def _banner(name: str, count: int, target: str, others: list) -> None:
    """Was die Runde tut, was sie nicht tut, und womit man sie bedient."""
    print(f"\n{col('╔══ PUNKTE NACHKLICKEN ══╗', 'cyan')}")
    print(f"  {count} Punkt(e) aus „{name}“, in der Reihenfolge des Laufs.")
    print(f"  {col('So geht es:', 'cyan')} zeigt eine Stelle noch ihre gespeicherte "
          "Farbe, klickt")
    print("  die Runde sie selbst und geht weiter. Sie hält dort an, wo sich etwas "
          "geändert hat:")
    print("  hinfahren und die richtige Stelle klicken. Der Zeiger steht immer schon "
          "auf der alten.")
    if target:
        print(f"  Gezählt wird nur, was in {col(target, 'cyan')} geklickt wird; in "
              "jedem anderen")
        print("  Fenster kannst du klicken, ohne einen Punkt zu verbrauchen.")
    print()
    for key, what, why in KEYS:
        print(f"    {col(key.ljust(11), 'yellow')} {what.ljust(13)}"
              f"{hint(why)}")
    print()
    # **Der wichtigste Satz steht allein.** Alles bleibt in der Schwebe, bis
    # jemand übernimmt — wer das nicht weiss, hält eine abgebrochene Runde für
    # gespeichert oder umgekehrt.
    print(f"  {warn('Nichts wird geschrieben, bis du übernimmst')} "
          f"({col('CTRL+ALT+J', 'yellow')}).")
    print("  Studio-Fenster zu, Programm aus oder „Verwerfen“ im Studio = die "
          "Runde ist")
    print("  weg und sequence.json bleibt, wie sie war.")
    print(hint("  Sonst läuft nichts von selbst: kein Zeitablauf, keine Wartezeit, "
               "kein Scan. CTRL+ALT+H hält auch das Selbst-Bestätigen an."))
    if others:
        print(f"  {info(f'{len(others)} Stelle(n) erreicht die Runde nicht')} "
              f"{hint('(beobachtete Pixel, ELSE) — dafür bleibt walk.')}")


def stop_reclick(state: AutoClickerState, reason: str = "beendet",
                   apply_result: bool = True) -> None:
    """Beendet die Runde und schreibt das Ergebnis — oder wirft es weg.

    **Erst hier wird überhaupt etwas geändert.** Während der Runde stehen die
    neuen Stellen in `reclick_set`; die Punkte selbst sind unangetastet,
    auch im Speicher. `apply_result=False` heisst deshalb schlicht: Liste weg,
    fertig — es gibt nichts zurückzudrehen.

    Das ist der Unterschied zwischen einer abgebrochenen Runde und einer halb
    überschriebenen `sequence.json`. Vorher schrieb jeder Ausgang, auch das
    Beenden des Programms: in einer echten Runde landeten so drei Klicks auf
    Fensterdekoration dauerhaft in den Punkten.

    Stufen: Abschluss einsammeln → Runde abnehmen und anwenden
    (`_take_round`) → speichern (`_save_round`) → Stand fürs Studio und
    Meldung.
    """
    # **Der Abschluss wird eingesammelt, bevor die Listen geleert werden.**
    # Danach ist der Verlauf weg, und das Fenster zeigte eine leere Runde —
    # ausgerechnet in dem Moment, in dem man nachsieht, was sie ergeben hat.
    # Dieselbe Regel wie `status.finish_run()`: die Zusammenfassung bleibt stehen.
    summary = _status_data(state) if reclick_running(state) else None
    taken = _take_round(state, apply_result)
    if taken is None:
        return
    placed, remaining, target_sequence = taken
    remove_mouse_hook()
    _reported_windows.clear()
    saved = _save_round(state, target_sequence) if placed and apply_result else False

    # Der abgeschlossene Stand bleibt stehen, statt geloescht zu werden —
    # dieselbe Regel wie bei `status.finish_run()`: sonst ist das Fenster genau
    # in dem Moment leer, in dem man nachsieht, was die Runde ergeben hat.
    if summary is not None:
        summary.update({"active": False, "paused": False, "point": {},
                          "reason": reason,
                          "applied": bool(apply_result and (saved or not placed)),
                          "stamp": time.time()})
        try:
            atomic_write(_STATUS_PATH, compact_json(summary))
        except (OSError, TypeError, ValueError):
            pass
    _print_round_result(reason, placed, remaining, apply_result, saved)


def _take_round(state: AutoClickerState, apply_result: bool):
    """Die Runde beenden, ihre Listen leeren und — bei `apply_result` — die
    neuen Stellen in die Punkte schreiben (nur im Speicher).

    Gibt `(gesetzt, ausstehend, Zielsequenz)` zurück, None wenn keine Runde lief.
    """
    with state.lock:
        if not state.reclick_active:
            return None
        state.reclick_active = False
        state.reclick_paused = False
        placed = list(state.reclick_set)
        remaining = len(state.reclick_points) - state.reclick_index
        target_sequence = state.reclick_sequence
        points = {p.id: p for p in (
            target_sequence.points if target_sequence is not None else state.points)}
        if apply_result:
            for point_id, _old, new, new_color in placed:
                point = points.get(point_id)
                if point is None:
                    continue
                point.x, point.y = new
                # Die Farbe gehört zur Position — aber nur, wenn der Punkt vorher
                # eine hatte. Sonst schliche sich ein Farb-Trigger ein, den
                # niemand gesetzt hat. Dieselbe Regel wie in `walk_points`.
                if point.color and new_color:
                    point.color = new_color
        state.reclick_points = []
        state.reclick_index = 0
        state.reclick_set = []
        state.reclick_history = []
        state.reclick_other = 0
        state.reclick_target = ""
        state.reclick_name = ""
        state.reclick_sequence = None
        _reset_auto(state)
    return placed, remaining, target_sequence


def _save_round(state: AutoClickerState, target_sequence) -> bool:
    """Die Zielsequenz schreiben und eine geladene Fassung derselben nachziehen.

    **Geschrieben wird hier, nicht im Hook.** Ein Low-Level-Maus-Hook muss
    schnell zurückkommen — Windows hängt ihn sonst aus, und dann fehlen
    Klicks mitten in der Runde. Eine Datei zu schreiben ist meistens schnell,
    aber „meistens" ist für den Pfad, an dem die ganze Eingabe hängt, zu wenig.

    **Ob es geklappt hat, steht in der Meldung UND im Stand fuer das Studio.**
    `save_sequence_file` meldet seinen Fehler selbst — aber darunter stand
    trotzdem „gespeichert", und `.reclick.json` sagte `applied: True` ueber
    einer Datei, die nicht geschrieben wurde. Im Speicher sind die Punkte
    dann gesetzt, auf der Platte nicht; der naechste Start klickt daneben.
    """
    if target_sequence is None:
        return False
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


def _print_round_result(reason: str, placed: list, remaining: int,
                        apply_result: bool, saved: bool) -> None:
    print(f"\n{col('[NACHKLICK]', 'cyan')} {reason}.")
    if not placed:
        print("  Nichts geändert.")
    elif not apply_result:
        print(f"  {warn(f'{len(placed)} gesetzte Stelle(n) verworfen')} "
              f"{hint('— sequence.json ist unverändert.')}")
    elif not saved:
        print(f"  {err(f'{len(placed)} Punkt(e) neu gesetzt, aber NICHT gespeichert')} "
              f"{hint('— im Speicher gesetzt; CTRL+ALT+E → done schreibt die Sequenz erneut.')}")
    else:
        print(f"  {ok(f'{len(placed)} Punkt(e) neu gesetzt und gespeichert.')}")
        for point_id, old_pos, new, _f in placed[:12]:
            print(hint(f"     #{point_id}  ({old_pos[0]}, {old_pos[1]}) → "
                       f"({new[0]}, {new[1]})"))
        if len(placed) > 12:
            print(hint(f"     … und {len(placed) - 12} weitere"))
        print(hint("  Jeder Schritt, der sie benutzt, zieht beim nächsten Lauf mit —"))
        print(hint("  Wartezeiten und Bedingungen sind unverändert."))
    if remaining > 0 and apply_result:
        print(hint(f"  {remaining} Punkt(e) standen noch aus — sie blieben, wo sie waren."))


def reclick_pause(state: AutoClickerState) -> None:
    """Klicks gehen durch, ohne einen Punkt zu setzen — und zurück."""
    with state.lock:
        if not state.reclick_active:
            return
        state.reclick_paused = not state.reclick_paused
        paused = state.reclick_paused
    _write_status(state)
    if paused:
        print(f"\n{col('[PAUSE]', 'yellow')} Klicks setzen KEINEN Punkt — "
              "navigiere, wie du willst.")
        print(f"  Fortsetzen: {col('CTRL+ALT+H', 'yellow')} erneut drücken")
    else:
        print(f"\n{col('[NACHKLICK]', 'cyan')} Weiter — der nächste Klick setzt wieder.")
        _show_current(state)


def reclick_skip(state: AutoClickerState) -> None:
    """Diesen Punkt lassen, wo er ist, und zum nächsten."""
    with state.lock:
        if not state.reclick_active:
            return
        if state.reclick_index >= len(state.reclick_points):
            return
        point_id = state.reclick_points[state.reclick_index]
        state.reclick_history.append((point_id, "skipped"))
        state.reclick_index += 1
        state.reclick_check = None
        done = state.reclick_index >= len(state.reclick_points)
    print(f"  {col('[ÜBERSPRUNGEN]', 'yellow')} #{point_id} bleibt, wo er ist.")
    if done:
        stop_reclick(state, "alle Punkte durch")
    else:
        _show_current(state)


def reclick_back(state: AutoClickerState) -> None:
    """Einen Punkt zurück — die eben gesetzte Stelle wird wieder vergessen.

    **Zurück heisst zurück.** Nur den Zeiger zurückzusetzen liesse die eben
    erfasste Koordinate auf der Liste stehen; wer sich verklickt hat, hätte sie
    dann weiterhin — und merkt es erst beim Übernehmen. Der Punkt selbst ist
    unverändert (geschrieben wird ja erst am Schluss), es fliegt also nur der
    Eintrag raus.
    """
    with state.lock:
        if not state.reclick_active:
            return
        if state.reclick_index <= 0:
            print(f"  {hint('Schon beim ersten Punkt.')}")
            return
        state.reclick_index -= 1
        # Zurueck heisst zurueck — auch in der Anzeige. Bliebe der
        # Eintrag stehen, zeigte das Fenster einen Punkt als erledigt,
        # den die Runde gleich noch einmal abfragt.
        if state.reclick_history:
            state.reclick_history.pop()
        point_id = state.reclick_points[state.reclick_index]
        # Wer zurückgeht, will diesen Punkt von Hand setzen — sonst bestätigte
        # die Runde ihn sofort wieder, und Zurück täte scheinbar nichts.
        state.reclick_manual.add(point_id)
        discarded = None
        for i, entry in enumerate(state.reclick_set):
            if entry[0] == point_id:
                discarded = state.reclick_set.pop(i)[1]
                break
    if discarded:
        print(f"  {col('[ZURÜCK]', 'yellow')} #{point_id} zählt wieder als "
              f"({discarded[0]}, {discarded[1]}).")
    _show_current(state)


def _on_click_factory(state: AutoClickerState):
    """Der Klick-Callback für den Maus-Hook."""
    def _on_click(x: int, y: int, color) -> None:
        _set_point(state, x, y, color)
    return _on_click


def _set_point(state: AutoClickerState, x: int, y: int, color) -> None:
    """Ein Klick im Spiel: die neue Stelle des aktuellen Punktes."""
    if _own_click(state, x, y):
        return
    current = _current_click_target(state)
    if current is None:
        return
    target, point_id, point = current

    # **Ein Klick ausserhalb des Spiels ist kein Punkt.** Ausserhalb des Locks,
    # weil `clicked_window()` das Betriebssystem fragt und der Hook
    # schnell zurück muss.
    if not _in_target_window(target, x, y):
        foreign = clicked_window(x, y) or "?"
        if foreign not in _reported_windows:
            _reported_windows.add(foreign)
            print(f"\n  {warn('[IGNORIERT]')} Klick in „{foreign}“ — Punkte werden "
                  f"nur in „{target}“ gesetzt.")
            print(hint("     Fenster wechseln und weiterklicken; der Punkt ist "
                       "noch derselbe."))
        return

    recorded = _record_click(state, point_id, point, x, y, color)
    if recorded is None:
        return
    old, same, done = recorded
    if point is not None:
        _print_click(point, old, same, x, y, color)
    if done:
        stop_reclick(state, "alle Punkte durch")
    else:
        _show_current(state, delayed=True)


def _current_click_target(state: AutoClickerState):
    """`(Zielfenster, Punkt-ID, Punkt)` des Punktes, der gerade dran ist — None,
    wenn ein Klick jetzt nichts setzen darf."""
    with state.lock:
        if not state.reclick_active or state.reclick_paused:
            return None
        # **Nur echte Klicks zählen.** Läuft der Worker, sind seine eigenen
        # Klicks für den Hook nicht von einem Handgriff zu unterscheiden — die
        # Runde raste dann von selbst durch die Punkte und schriebe überall die
        # Stellen hin, die der Lauf gerade anfährt. `handle_toggle()` lässt es
        # gar nicht erst so weit kommen; das hier ist die zweite Tür.
        if state.is_running:
            return None
        if state.reclick_index >= len(state.reclick_points):
            return None
        point_id = state.reclick_points[state.reclick_index]
        seq = state.reclick_sequence
        pool = seq.points if seq is not None else state.points
        point = next((p for p in pool if p.id == point_id), None)
        return state.reclick_target, point_id, point


def _record_click(state: AutoClickerState, point_id: int, point, x: int, y: int, color):
    """Die neue Stelle vormerken und weiterrücken: `(alt, passt, fertig)` — None,
    wenn die Runde inzwischen weiter ist."""
    with state.lock:
        # Zwischen den beiden Locks kann die Runde beendet oder weitergerückt
        # sein (CTRL+ALT+K, CTRL+ALT+J) — dann gilt dieser Klick nicht mehr.
        if (not state.reclick_active
                or state.reclick_index >= len(state.reclick_points)
                or state.reclick_points[state.reclick_index] != point_id):
            return None
        old, same = None, False
        if point is None:
            state.reclick_history.append((point_id, "missing"))
        else:
            # **Der Punkt wird NICHT angefasst.** Die neue Stelle kommt auf die
            # Liste; geschrieben wird sie erst beim Übernehmen. Damit ist ein
            # Abbruch wirklich ein Abbruch — es gibt nichts zurückzudrehen.
            old = (point.x, point.y)
            # Ein Pixel Abweichung ist keine Korrektur — siehe MATCH_TOLERANCE.
            same = (abs(old[0] - x) <= MATCH_TOLERANCE
                      and abs(old[1] - y) <= MATCH_TOLERANCE)
            if not same:
                state.reclick_set = [
                    e for e in state.reclick_set if e[0] != point_id]
                state.reclick_set.append((point_id, old, (x, y), color))
            state.reclick_history.append(
                (point_id, "fits" if same else "placed"))
        state.reclick_index += 1
        state.reclick_check = None
        return old, same, state.reclick_index >= len(state.reclick_points)


def _print_click(point, old, same: bool, x: int, y: int, color) -> None:
    name = point.name or f"Punkt {point.id}"
    color_text = f"  {describe_color(color)}" if point.color and color else ""
    if same:
        # Der Normalfall, seit der Zeiger vorher dort steht: hinsehen,
        # klicken, weiter. Deshalb liest es sich als Bestätigung und nicht
        # als „nichts passiert".
        print(f"  {col('[PASST]', 'green')} #{point.id} {name} — "
              f"bestätigt, bleibt wo er ist.{color_text}")
    else:
        print(f"  {col('[GESETZT]', 'green')} #{point.id} {name}  "
              f"({old[0]}, {old[1]}) → ({x}, {y}){color_text}")


def _jump(x: int, y: int, delayed: bool = False) -> None:
    """Setzt den Zeiger auf eine Stelle — nach einem Klick erst nach kurzer Frist.

    Die Frist ist der ganze Grund, warum das eine eigene Funktion ist: der
    Maus-Hook meldet den DRUCK, das Loslassen kommt erst danach. Sofort zu
    springen machte aus jedem Klick ein Ziehen.
    """
    if not delayed:
        set_cursor_pos(x, y)
        return
    time_value = threading.Timer(JUMP_DELAY, set_cursor_pos, args=(x, y))
    time_value.daemon = True
    time_value.start()


def _show_current(state: AutoClickerState, delayed: bool = False) -> None:
    """Sagt, welcher Punkt als Nächstes dran ist — und fährt ihn an.

    **Der Zeiger steht immer schon auf der gespeicherten Stelle.** Damit ist ein
    Punkt, der noch stimmt, ein einziger Klick: hinsehen, klicken, weiter. Nur
    die, die verrutscht sind, kosten eine Mausbewegung — und das sind nach einem
    Bildschirm-Umbau die wenigsten.

    Vorher sprang er nach einem echten Klick nicht (aus Sorge um Ziehen und
    Tooltips), und dann stand die alte Stelle nur als Zahlenpaar in der Konsole:
    man musste sie suchen, statt sie zu sehen. Die Sorge löst `JUMP_DELAY`
    besser als das Nicht-Springen — `delayed=True` sagt „der Klick ist gerade
    erst passiert".
    """
    # Jede Bewegung der Runde geht hier durch — also steht hier auch der
    # eine Schreibvorgang fuer das Studio-Fenster.
    _write_status(state)
    with state.lock:
        if not state.reclick_active:
            return
        i, total = state.reclick_index, len(state.reclick_points)
        if i >= total:
            return
        point_id = state.reclick_points[i]
        seq = state.reclick_sequence
        pool = seq.points if seq is not None else state.points
        point = next((p for p in pool if p.id == point_id), None)
    if point is None:
        return
    color_text = f"  {describe_color(point.color)}" if point.color else ""
    print(f"  {col(f'→ {i + 1}/{total}', 'cyan')}  #{point.id} "
          f"{point.name or '(ohne Name)'}   Zeiger steht auf "
          f"({point.x}, {point.y}){color_text}")
    _jump(point.x, point.y, delayed)
    _start_auto(state, delayed)


def _reset_auto(state: AutoClickerState) -> None:
    """Selbst-Bestätigen zurücksetzen — unter `state.lock` aufrufen.

    Die Generation zählt hoch statt auf 0: ein noch wartender Prüf-Durchgang
    der vorigen Runde darf in der neuen nichts mehr klicken.
    """
    state.reclick_auto_gen += 1
    state.reclick_injected = []
    state.reclick_manual = set()
    state.reclick_check = None


def _own_click(state: AutoClickerState, x: int, y: int) -> bool:
    """True, wenn dieser Klick der Runde selbst gehört (und verbraucht ihn)."""
    now = time.monotonic()
    with state.lock:
        state.reclick_injected = [e for e in state.reclick_injected if e[2] > now]
        for i, (ix, iy, _until) in enumerate(state.reclick_injected):
            if abs(ix - x) <= MATCH_TOLERANCE and abs(iy - y) <= MATCH_TOLERANCE:
                del state.reclick_injected[i]
                return True
    return False


def _start_auto(state: AutoClickerState, delayed: bool = False) -> None:
    """Startet den Prüf-Durchgang für den aktuellen Punkt — in einem Thread.

    **Nicht im Hook**: der muss schnell zurück, und hier wird bis zu
    `AUTO_WAIT` gewartet und geklickt. Ein Klick aus dem Hook heraus wäre
    ausserdem ein Klick, den derselbe Hook sofort wieder meldet.
    """
    with state.lock:
        state.reclick_auto_gen += 1
        gen = state.reclick_auto_gen
    worker = threading.Thread(target=_auto_confirm,
                              args=(state, gen, JUMP_DELAY if delayed else 0.0),
                              daemon=True)
    worker.start()


def _auto_target(state: AutoClickerState, gen: int):
    """`(Punkt-ID, Punkt, Toleranz)` — None, wenn dieser Durchgang nichts tun darf."""
    with state.lock:
        if (gen != state.reclick_auto_gen or not state.reclick_active
                or state.reclick_paused or state.is_running
                or state.reclick_index >= len(state.reclick_points)):
            return None
        point_id = state.reclick_points[state.reclick_index]
        if point_id in state.reclick_manual:
            return None
        seq = state.reclick_sequence
        pool = seq.points if seq is not None else state.points
        point = next((p for p in pool if p.id == point_id), None)
        tolerance = getattr(state.config, "pixel_wait_tolerance", 10)
    if point is None or not point.color:
        return None
    return point_id, point, tolerance


def _wait_for_color(state: AutoClickerState, gen: int, point, tolerance) -> tuple:
    """Wartet bis `AUTO_WAIT`, bis die Stelle ihre Farbe zeigt.

    `(passt, gesehen)`; `passt` ist None, wenn der Durchgang überholt wurde.
    """
    from ..imaging import color_distance
    deadline = time.monotonic() + AUTO_WAIT
    seen = None
    while True:
        if _auto_target(state, gen) is None:
            return None, seen
        try:
            seen = get_screen_pixel(point.x, point.y)
        except Exception:
            seen = None
        if seen is not None and color_distance(seen, point.color) <= tolerance:
            return True, seen
        if time.monotonic() >= deadline:
            return False, seen
        time.sleep(AUTO_POLL)


def _claim_auto(state: AutoClickerState, gen: int, point_id: int, point):
    """Den Punkt als bestätigt verbuchen und den eigenen Klick ankündigen.

    `fertig?` — None, wenn die Runde inzwischen weiter ist. Verbucht wird VOR
    dem Klick: der Hook meldet ihn womöglich, bevor `send_click` zurückkommt.
    """
    with state.lock:
        if (gen != state.reclick_auto_gen or not state.reclick_active
                or state.reclick_paused
                or state.reclick_index >= len(state.reclick_points)
                or state.reclick_points[state.reclick_index] != point_id):
            return None
        state.reclick_history.append((point_id, "auto"))
        state.reclick_index += 1
        state.reclick_check = None
        state.reclick_injected.append(
            (point.x, point.y, time.monotonic() + INJECTED_TTL))
        return state.reclick_index >= len(state.reclick_points)


def _auto_confirm(state: AutoClickerState, gen: int, delay: float = 0.0) -> None:
    """Ein Punkt, der noch stimmt, wird selbst geklickt; einer, der nicht mehr
    stimmt, bleibt stehen und wird gemeldet."""
    if delay:
        time.sleep(delay)
    target = _auto_target(state, gen)
    if target is None:
        return
    point_id, point, tolerance = target
    fits, seen = _wait_for_color(state, gen, point, tolerance)
    if fits is None:
        return
    name = point.name or f"Punkt {point.id}"
    if not fits:
        with state.lock:
            if gen != state.reclick_auto_gen:
                return
            state.reclick_check = (point_id, tuple(seen) if seen else None)
        seen_text = describe_color(seen) if seen else "nicht lesbar"
        print(f"  {warn('[GEÄNDERT]')} #{point.id} {name} — Farbe passt nicht mehr "
              f"(gespeichert {describe_color(point.color)}, jetzt {seen_text}).")
        print(hint("     Klick die richtige Stelle — oder hier, wenn sie doch stimmt."))
        _write_status(state)
        return
    done = _claim_auto(state, gen, point_id, point)
    if done is None:
        return
    if not send_click(point.x, point.y):
        with state.lock:
            state.reclick_injected = []
        print(f"  {warn('[NICHT GEKLICKT]')} #{point.id} {name} — der Klick kam "
              "nicht an; die Runde geht trotzdem weiter.")
    else:
        print(f"  {col('[STIMMT]', 'green')} #{point.id} {name} — selbst bestätigt.")
    if done:
        stop_reclick(state, "alle Punkte durch")
    else:
        _show_current(state, delayed=True)
