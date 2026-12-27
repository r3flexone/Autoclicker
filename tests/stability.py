"""Optionaler Dauertest der Laufsteuerung: python -m tests.stability --rounds 500.

Pro Runde laufen zwei echte Sequenzen mit demselben Zustand. Der Hauptthread
gibt Befehle erst dann, wenn der Worker den jeweiligen Wartezustand meldet.
Ein eigener Prozess begrenzt auch einen Stillstand in einer Sperre zeitlich.
"""

import argparse
from collections import Counter
from contextlib import contextmanager, ExitStack, redirect_stdout
import io
import json
import multiprocessing
import os
from pathlib import Path
from queue import Empty, Queue
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch


WAIT = 5
COLOR = (255, 255, 255)
INPUTS = ["i", "i", "p", "s", (33, 30), "e"]


def expect(label, actual, expected):
    if actual != expected:
        raise AssertionError(f"{label} – erwartet {expected!r}, erhalten {actual!r}")


def join(thread):
    thread.join(WAIT)
    expect(f"Thread {thread.name} läuft noch", thread.is_alive(), False)


def sequences():
    from autoclicker.models import (ClickPoint, ElseConfig, LoopPhase, Sequence,
                                    SequenceStep as Step, WaitCondition)

    def check(point, action):
        return Step(wait_only=True, wait_condition=WaitCondition(point_id=point, check_only=True),
                    else_config=ElseConfig(action))

    # Die erste Probe jedes Pixels schlägt fehl. Nach dem Neustart (wieder INIT)
    # und dem ausgelassenen Zyklus (ohne INIT) kommen beide Prüfungen durch.
    controls = Sequence(
        "Steuerung", total_cycles=0, init_steps=[Step(key_press="i")],
        points=[ClickPoint(11, 10, id=1, color=COLOR), ClickPoint(22, 20, id=2, color=COLOR),
                ClickPoint(33, 30, id=3)],
        loop_phases=[LoopPhase("Runde", [
            check(1, "restart"), check(2, "skip_cycle"),
            Step(key_press="p", delay_before=0.065),
            Step(key_press="s", delay_before=60),
            Step(key_press="x", delay_before=60),
            Step(point_id=3),
        ])], end_steps=[Step(key_press="e")])
    delayed = Sequence(
        "Erkennung", next_sequence="Folge",
        loop_phases=[LoopPhase("Scan", [
            Step(boss_scan="Gegner", mouse_return=False),
            Step(key_press="w", delay_before=60),
        ])], end_steps=[Step(key_press="e")])
    return controls, delayed, Sequence("Folge", init_steps=[Step(key_press="f")])


class Trial:
    """Die Systemgrenzen sind gestellt. Statusdatei, Worker und Befehle bleiben echt."""

    def __init__(self, state, answer):
        self.state, self.answer = state, answer
        self.events = Queue()
        self.paused = threading.Event()
        self.asked = threading.Event()
        self.release = threading.Event()
        self.inputs, self.pixels, self.answers, self.errors = [], [], [], []
        self.threads = set(threading.enumerate())

    def pixel(self, region):
        x = region[0]
        color = COLOR if x in self.pixels else (0, 0, 0)
        self.pixels.append(x)
        return SimpleNamespace(getpixel=lambda xy: color)

    def analyze(self, **kwargs):
        self.asked.set()
        if not self.release.wait(2 * WAIT):
            self.errors.append("Die LLM-Antwort wurde nicht freigegeben")
        self.answers.append(self.answer)
        return True, self.answer, 1.0

    def click(self, x, y, before, after, allowed):
        if not allowed():
            return False
        self.inputs.append((x, y))
        return True

    def key(self, key):
        self.inputs.append(key)
        return True

    def install(self, stack):
        from autoclicker import llm_vision
        from autoclicker.runtime import actions, boss_detection, debug, status, steps, worker
        original = status.waiting_for

        def waiting(state, part, immediately=False):
            original(state, part, immediately)
            if part and part["kind"] == "pause":
                self.paused.set()
            elif part and part["kind"] == "time" and not immediately:
                # Während der Meldung kann der Hauptthread sicher den passenden
                # Befehl senden, auch wenn der Testrechner gerade ausgelastet ist.
                ready = threading.Event()
                self.events.put((state.run_step.key_press, ready))
                if not ready.wait(WAIT):
                    self.errors.append("Befehl ausgeblieben")
                    state.stop_event.set()

        def unexpected(*args, **kwargs):
            self.errors.append(f"Unerwarteter Aufruf: {args!r}")

        stack.enter_context(patch.multiple(actions, send_key=self.key, send_click=self.click,
                                           take_screenshot=unexpected))
        stack.enter_context(patch.multiple(steps, PILLOW_AVAILABLE=True, take_screenshot=self.pixel,
                                           check_failsafe=lambda st: False,
                                           get_cursor_pos=unexpected, set_cursor_pos=unexpected))
        stack.enter_context(patch.object(debug, "set_cursor_pos", unexpected))
        stack.enter_context(patch.multiple(boss_detection, take_screenshot=lambda region: object(),
                                           check_failsafe=lambda st: False))
        stack.enter_context(patch.object(boss_detection.logger, "exception", unexpected))
        stack.enter_context(patch.object(llm_vision, "analyze_image", self.analyze))
        stack.enter_context(patch.object(worker, "set_console_title", lambda title: None))
        stack.enter_context(patch.object(status, "waiting_for", waiting))
        stack.enter_context(patch.object(threading, "excepthook", unexpected))

    @contextmanager
    def at(self, key):
        try:
            actual, ready = self.events.get(timeout=WAIT)
        except Empty:
            raise AssertionError(f"Kein Wartezustand für Taste {key}") from None
        try:
            expect("Aktiver Schritt", actual, key)
            yield
        finally:
            ready.set()

    def start(self, sequence):
        from autoclicker import handlers
        with self.state.lock:
            self.state.active_sequence = sequence
            self.state.points = sequence.points
        thread = handlers.launch_worker(self.state, from_studio=True)
        if thread is None:
            raise AssertionError(f"Start abgelehnt für {sequence.name}")
        return thread

    def abort(self):
        # Auch beim ersten Fehler die Systemgrenzen bis zum Ende der Worker
        # gestellt lassen. Bei einer blockierten Sperre greift die Gesamtfrist.
        self.state.stop_event.set()
        self.release.set()
        while not self.events.empty():
            _, ready = self.events.get_nowait()
            ready.set()
        for thread in set(threading.enumerate()) - self.threads:
            thread.join()

    def summary(self, sequence, regular, reason, cycles, clicks=0, keys=0, skipped=0, restarts=0):
        from autoclicker.runtime import status
        data = json.loads(status.STATUS_PATH.read_text(encoding="utf-8"))
        expect("Laufstatus", (data["sequence"], data["active"], data["elapsed_cycles"],
                              data["reason"]), (sequence.name, False, cycles, reason))
        expect("Laufzähler", data["counters"], dict(clicks=clicks, keys=keys, skipped=skipped,
                                                   restarts=restarts, items=0, timeouts=0))
        with self.state.lock:
            expect("Worker noch aktiv", self.state.is_running, False)
            expect("Folgesequenz", self.state.next_start, None)
            expect("Laufende", self.state.run_end, (regular, reason))
        expect("Fehler im Hintergrund", self.errors, [])
        return data["counters"]

    def controls(self, sequence):
        from autoclicker import handlers
        from autoclicker.runtime import status
        state = self.state
        thread = self.start(sequence)
        with self.at("p"):
            handlers.command_pause(state, {})
        expect("Pause erreicht", self.paused.wait(WAIT), True)
        expect("Pause sichtbar", status.current_waiting()["kind"], "pause")
        expect("Tasten vor Fortsetzen", self.inputs, ["i", "i"])
        handlers.command_pause(state, {})
        with self.at("s"):
            handlers.command_skip(state, {})
            handlers.command_finish(state, {})
        with self.at("x"):
            handlers.command_skip_step(state, {})
        join(thread)
        expect("Pixelreihenfolge", self.pixels, [11, 11, 22, 11, 22])
        expect("Aktionen", self.inputs, INPUTS)
        for event in (state.skip_event, state.skip_step_event, state.pause_event,
                      state.restart_event, state.skip_cycle_event):
            expect("Unverbrauchter Befehl", event.is_set(), False)
        return self.summary(sequence, True, "sanft beendet (END-Phase gelaufen)", 3,
                            clicks=1, keys=5, skipped=1, restarts=1)

    def delayed(self, sequence, other):
        from autoclicker import handlers
        state = self.state
        thread = self.start(sequence)
        with self.at("w"):
            expect("Anfrage unterwegs", self.asked.wait(WAIT), True)
        llm = state.llm_thread
        # Der echte Thread lebt länger als die Wartefrist des Workers. Nur an
        # dieser Instanz die Frist verkürzen, nicht den Lauf oder seine Uhr.
        real_join = llm.join
        with patch.object(llm, "join", lambda timeout: real_join(0.001)):
            handlers.command_stop(state, {})
            join(thread)
        expect("Antwort steht noch aus", llm.is_alive(), True)
        handlers.command_start(state, {"file": str(other)})
        handlers.command_schedule(state, {"file": str(other), "time": "60s"})
        with state.lock:
            expect("Sequenzwechsel trotz offener Anfrage", state.active_sequence is sequence, True)
            expect("Neuer Start", state.is_running or state.countdown_active, False)
        expect("Stopp vor Antwort", state.stop_event.is_set(), True)
        self.release.set()
        join(llm)
        expect("Antworten", self.answers, [self.answer])
        expect("Verspätete Eingabe", self.inputs, INPUTS)
        with state.lock:
            expect("Verspätetes Lernen", state.boss_library + state.pending_new_bosses, [])
            expect("Profil", [b.name for b in state.boss_scans["Gegner"].bosses], ["Wolf"])
        expect("Geschriebene Boss-Dateien", list(Path("sequences").rglob("boss_scans/*.json")), [])
        self.summary(sequence, False, "von Hand gestoppt", 1)


def configure_output():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def exercise(directory, rounds):
    configure_output()
    os.chdir(directory)
    tempfile.tempdir = directory
    with redirect_stdout(io.StringIO()):
        from tests.root.test_support import install_platform_stubs
        install_platform_stubs()
        from autoclicker.config import AppConfig
        from autoclicker.models import AutoClickerState, BossProfile, BossScanConfig
        from autoclicker.persistence import save_sequence_file, sequence_file

    controls, delayed, other = sequences()
    path = sequence_file(other.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    expect("Testdatei", save_sequence_file(other, path), True)
    cfg = AppConfig(llm_enabled=True, llm_async=True, boss_learn_global=True,
                    timing_pause_interval=0.06, failsafe_enabled=False)
    state = AutoClickerState(config=cfg)
    with state.lock:
        profile = BossProfile("Wolf", action="key", action_key="z")
        state.boss_scans["Gegner"] = BossScanConfig("Gegner", bosses=[profile],
                                                    use_llm=True, llm_fallback=False)
    totals = Counter()
    for number in range(1, rounds + 1):
        trial = Trial(state, "Drache" if number % 2 else "Wolf")
        log = io.StringIO()
        with ExitStack() as stack:
            stack.enter_context(redirect_stdout(log))
            trial.install(stack)
            try:
                totals.update(trial.controls(controls))
                trial.delayed(delayed, path)
                expect("Verbliebene Threads", set(threading.enumerate()) - trial.threads, set())
            except BaseException:
                print(f"Fehler in Runde {number}\n{log.getvalue()}", file=sys.stderr)
                trial.abort()
                raise
        totals["rounds"] += 1
        if number % 100 == 0:
            print(f"{number}/{rounds} Runden geprüft", flush=True)
    Path("ergebnis.json").write_text(json.dumps(totals), encoding="utf-8")


def main(argv=None):
    configure_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=500, help="Zahl der Runden (Standard 500)")
    parser.add_argument("--timeout", type=int, default=300, help="Gesamtfrist in Sekunden")
    args = parser.parse_args(argv)
    if args.rounds < 1 or args.timeout < 1:
        parser.error("Rundenzahl und Frist müssen positiv sein.")
    began = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="stabilitaet_") as directory:
        process = multiprocessing.get_context("spawn").Process(
            target=exercise, args=(directory, args.rounds))
        process.start()
        try:
            process.join(args.timeout)
            if process.is_alive():
                print(f"FEHLER – Zeitlimit von {args.timeout} s erreicht", file=sys.stderr)
                return 1
            if process.exitcode != 0:
                return 1
            result = Path(directory) / "ergebnis.json"
            if not result.exists():
                print("FEHLER – der Abschlussbericht fehlt", file=sys.stderr)
                return 1
            totals = json.loads(result.read_text(encoding="utf-8"))
            expect("Abgeschlossene Runden", totals["rounds"], args.rounds)
        finally:
            if process.is_alive():
                process.kill()
                process.join()
            process.close()
    print(f"{args.rounds} Runden, {2 * args.rounds} Läufe, {totals['keys']} Tasten, "
          f"{totals['clicks']} Klicks, {totals['restarts']} Neustarts, "
          f"{totals['skipped']} übersprungene Zyklen, je {args.rounds} Pausen, Warte- und "
          f"Block-Skips, sanfte Enden, Stopps und verspätete LLM-Antworten, 0 verbliebene Threads.")
    print(f"Stabilitätstest bestanden in {time.monotonic() - began:.1f} s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
