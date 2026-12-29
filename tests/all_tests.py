#!/usr/bin/env python3
"""EIN Kommando für alle Tests: `python tests/all_tests.py`.

**Warum es das gibt.** Es waren zwei Kommandos, und das stand als Warnung in
CLAUDE.md, weil genau diese Lücke schon einmal einen roten CI-Lauf gekostet hat:
`tests/test_logic.py` war grün, gemeldet wurde „alles grün", und die
Wurzelmodule liefen nie. Eine Regel, an die man sich erinnern muss, ist keine.

Der Grund für die Trennung ist inzwischen weg: die beiden Wurzelmodule, die
Pillow schon beim Import brauchten, überspringen jetzt sauber. Damit läuft alles
mit jedem Interpreter, und es braucht nur noch einen Aufruf.

Drei Schichten, von innen nach aussen:

| Schicht | was sie prüft | braucht |
|---|---|---|
| Vertragssuite (`test_logic.py`) | Logik ohne GUI, ohne Windows, ohne Netz | nichts |
| Wurzelmodule (`tests/root/`) | Import/Export, Plattformvertrag, Studio-UX | Pillow (sonst übersprungen) |
| Rauchtests (`tests/smoke/`) | die echte Seite im Browser vor der echten Brücke | Playwright + Chromium |

Jede Schicht ist einzeln aufrufbar (`--only contract|root|smoke`) — beim
Arbeiten an einer Sache will man nicht auf die anderen warten. Der Volllauf ist
der vor dem Commit.

Was fehlt, wird ÜBERSPRUNGEN und gesagt, nicht als Fehler gemeldet: ein roter
Lauf, der nur die Testumgebung beschreibt, verdeckt echte Fehler im Rauschen.
Im Browser-CI macht --smoke-required diese Schicht verbindlich.
--mutations ergänzt gezielte Gegenproben in getrennten Prozessen.
--jobs begrenzt die gleichzeitigen Testprozesse, mit --jobs 1 laufen sie seriell.
--timings zeigt die Laufzeit jedes Testmoduls und jeder Gegenprobe.
"""

from __future__ import annotations

import argparse
from collections import deque
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from functools import partial
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# **Der Runner darf nicht an der Konsole sterben, an der er berichtet.** Die
# Unterprozesse laufen laengst auf UTF-8 (`_run`), ihre Ausgabe wird hier aber
# auf STDOUT DIESES Prozesses durchgereicht - und der ist auf einer deutschen
# Windows-Konsole cp1252. Ein einziges Kaestchen aus einem Fortschrittsbalken
# riss damit den ganzen Lauf mit `UnicodeEncodeError` ab, nachdem die
# Vertragssuite bereits gruen durchgelaufen war: hinter einer Pipe blieb davon
# nur ein Traceback und ein Exitcode, den niemand mehr las. `errors="replace"`
# statt eines harten Fehlers - ein unbekanntes Zeichen ist ein Darstellungs-
# problem, kein Testergebnis.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

# Feste Berichtsreihenfolge unabhängig von der Laufzeit der einzelnen Ansichten.
SMOKE_TESTS = ("items", "detection", "sequences", "share", "tools",
              "report", "sequence_delete", "catalog", "live_run", "next_sequence",
              "guidance", "remote", "usability", "market", "workspace")

LAYERS = ("contract", "root", "smoke")


# Mehr Browser starten weitere Renderer und belasten die kurzen Wartefristen
# der UI. Jede Python-Gruppe muss ihre Pakete erneut laden.
MAX_BROWSERS = 3
MAX_CONTRACT_GROUPS = 6
MAX_ROOT_GROUPS = 4


@dataclass
class Task:
    """Jeder Auftrag hat einen eigenen Prozess und eine eigene Ausgabe."""
    label: str
    execute: Callable[[], tuple[int, str]]
    code: int = 1
    output: str = ""
    started: float = 0.0
    ended: float = 0.0
    module: str = ""
    timings: dict[str, float] = field(default_factory=dict)

    def run(self) -> None:
        self.started = time.monotonic()
        try:
            self.code, self.output = self.execute()
        except (OSError, subprocess.SubprocessError) as exc:
            self.output = f"Start fehlgeschlagen für {self.label} — {exc}"
        finally:
            self.ended = time.monotonic()
            if self.module:
                self.timings[self.module] = self.ended - self.started


def _annotation(label: str, output: str) -> str:
    """Ein roter Auftrag als Anmerkung für GitHub.

    Das Job-Log zeigt GitHub nur angemeldet, öffentlich stand dort bloss „exit code 1“.
    Zuerst kommen die Zeilen, die den Fehler nennen, dann das Ende der Ausgabe.
    """
    lines = [line.rstrip() for line in output.splitlines() if line.strip()]
    named = [line for line in lines
             if re.match(r"\s*(FAIL|FEHLER|ERROR|LÜCKE)\b", line) or re.match(r"\w*(Error|Exception)\b", line)]
    text = "\n".join([*named[:20], "---", *lines[-15:]])[:3500]
    for char, code in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A")):
        text = text.replace(char, code)
    return f"::error title={label}::{text}"


def _group(label: str, execute, command: list[str]) -> Task:
    """Die Module einer Gruppe melden ihre Zeiten in einer eigenen Datei.

    So bleiben Testausgaben und Abschlusszeilen unangetastet. Die Zeit für
    den Prozessstart steckt nur in der Dauer der Schicht.
    """
    timings = {}

    def run():
        with tempfile.TemporaryDirectory(prefix="testzeiten_") as workdir:
            target = Path(workdir) / "zeiten.json"
            code, text = execute([*command, "--timing-file", str(target)])
            if target.is_file():
                try:
                    data = json.loads(target.read_text(encoding="utf-8"))
                    if not isinstance(data, dict) or not all(
                            isinstance(t, (int, float)) and t >= 0 for t in data.values()):
                        raise ValueError("Ungültige Modulzeiten")
                    timings.update(data)
                except (OSError, ValueError) as exc:
                    return code or 1, text + f"\nLaufzeiten unlesbar ({label}): {exc}"
            return code, text

    return Task(label, run, timings=timings)


class Layer:
    """Plan und Ergebnis einer Schicht, in fester Reihenfolge ausgegeben."""

    def __init__(self, name: str, summarize, limit: int | None = None):
        self.name = name
        self.summarize = summarize
        self.limit = limit
        self.tasks: list[Task] = []
        self.ok = True
        self.skipped = ""
        self.summary = ""
        self.duration = 0.0

    def report(self) -> None:
        if not self.tasks:
            return
        self.duration = max(t.ended for t in self.tasks) - min(t.started for t in self.tasks)
        for task in self.tasks:
            if task.output:
                print(task.output.rstrip())
            if task.code:
                print(f"  FEHLER {task.label} (Exitcode {task.code})")
                if os.environ.get("GITHUB_ACTIONS") == "true":
                    print(_annotation(task.label, task.output))
        self.ok = all(t.code == 0 for t in self.tasks)
        self.summary = self.summarize(self.tasks)

    def __str__(self) -> str:
        if self.skipped:
            return f"  ÜBERSPRUNGEN  {self.name:<14} {self.skipped}"
        badge = "OK  " if self.ok else "FAIL"
        return (f"  {badge}          {self.name:<14} {self.summary}"
                f"  ({self.duration:.1f}s)")


def _run(command: list[str], environment: dict | None = None,
         cwd: Path = ROOT) -> tuple[int, str]:
    """Die Tests wechseln Arbeitsordner und setzen globale Stubs nur im Kind."""
    env_vars = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env_vars.update(environment or {})
    # Auch der Konsolentitel darf sich zwischen parallelen Workern nicht ändern.
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    done = subprocess.run(command, cwd=cwd, env=env_vars, capture_output=True, creationflags=flags,
                          text=True, encoding="utf-8", errors="replace")
    return done.returncode, done.stdout + done.stderr


def _contract_part(command: list[str]) -> tuple[int, str]:
    code, text = _run(command)
    line = next((line for line in reversed(text.splitlines()) if " PASS / " in line), "")
    if not re.fullmatch(r"[1-9][0-9]* PASS / 0 FAIL", line.strip().strip("= ")):
        return code or 1, text + "\nKein erfolgreicher Abschluss der Vertragsgruppe."
    return code, text


def _contract_summary(tasks: list[Task]) -> str:
    passed = failed = 0
    incomplete = []
    for task in tasks:
        matches = re.findall(r"(\d+) PASS / (\d+) FAIL", task.output)
        if matches:
            ok, errors = matches[-1]
            passed += int(ok)
            failed += int(errors)
        if task.code:
            incomplete.append(task.label)
    suffix = " — fehlgeschlagen: " + ", ".join(incomplete) if incomplete else ""
    return f"{passed} PASS / {failed} FAIL" + suffix


def contract(jobs: int) -> Layer:
    from tests import contract_runner
    layer = Layer("Vertragssuite", _contract_summary)
    for i, cmd in enumerate(contract_runner.commands(min(jobs, MAX_CONTRACT_GROUPS)), 1):
        layer.tasks.append(_group(f"Vertragsgruppe {i}", _contract_part, cmd))
    return layer


_ROOT_COUNT = re.compile(r"^Ran (\d+) tests? in ", re.MULTILINE)
_ROOT_OK = re.compile(r"^OK(?: \(.*\))?$", re.MULTILINE)


def _root_part(command: list[str]) -> tuple[int, str]:
    code, text = _run(command)
    counts = _ROOT_COUNT.findall(text)
    if not code and (not counts or not int(counts[-1]) or not _ROOT_OK.search(text)):
        return 1, text + "\nKein erfolgreicher Abschluss der Wurzelgruppe."
    return code, text


def _root_summary(tasks: list[Task]) -> str:
    tests = skipped = 0
    for task in tasks:
        counts = _ROOT_COUNT.findall(task.output)
        if counts:
            tests += int(counts[-1])
        skipped += sum(int(n) for n in re.findall(r"^OK \(skipped=(\d+)", task.output, re.MULTILINE))
    return f"{tests} Tests, {skipped} übersprungen"


def root_layer(jobs: int, contract_separately: bool) -> Layer:
    from tests import root_tests
    layer = Layer("Wurzelmodule", _root_summary)
    commands = root_tests.commands(min(jobs, MAX_ROOT_GROUPS), contract_separately)
    for i, cmd in enumerate(commands, 1):
        layer.tasks.append(_group(f"Wurzelgruppe {i}", _root_part, cmd))
    return layer


def _smoke_test(name: str) -> tuple[int, str]:
    # Schon vor dem ersten Import ein eigener Ordner pro Ansicht. Ein gemeinsamer
    # Startordner würde unter anderem die automatisch erstellte config.json teilen.
    path = os.pathsep.join(filter(None, (str(ROOT), os.environ.get("PYTHONPATH"))))
    with tempfile.TemporaryDirectory(prefix="rauchtests_", ignore_cleanup_errors=True) as workdir:
        code, text = _run([sys.executable, "-m", f"tests.smoke.{name}"],
                          {"PYTHONPATH": path}, cwd=Path(workdir))
    if not code and not re.search(r"^OK    .+", text, re.MULTILINE):
        return 1, text + f"\nKein erfolgreicher Abschluss für {name}."
    return code, text


def _smoke_summary(tasks: list[Task]) -> str:
    failed = [t.label for t in tasks if t.code]
    return f"{len(tasks)} Ansichten" + (f", rot: {', '.join(failed)}" if failed else "")


def smoke(only: tuple[str, ...], required: bool) -> Layer:
    from tests.smoke._bridge import playwright_available
    e = Layer("Rauchtests", _smoke_summary, MAX_BROWSERS)
    available, reason = playwright_available()
    if available:
        for name in dict.fromkeys(only):
            e.tasks.append(Task(name, partial(_smoke_test, name), module=f"tests/smoke/{name}.py"))
    elif required:
        e.ok = False
        e.summary = f"Pflichtprüfung nicht ausführbar: {reason}"
    else:
        e.skipped = reason
    return e


def _mutations() -> Layer:
    from tests import mutation_check
    names = [name for name in mutation_check.CASES if not mutation_check.missing_package(name)]
    skipped = len(mutation_check.CASES) - len(names)
    layer = Layer("Gegenproben", lambda tasks: f"{sum(t.code == 0 for t in tasks)}/{len(tasks)} erkannt"
                  + (f", {skipped} übersprungen (Marktanalyse-Pakete fehlen)" if skipped else ""))
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    for name in names:
        layer.tasks.append(Task(name, partial(mutation_check.check_case, name, env),
                                module=f"Gegenprobe {name}"))
    return layer


class _Progress:
    """Nur der Hauptthread schreibt Fortschritt. Die Testausgaben bleiben sortiert."""

    def __init__(self, layers: list[Layer]):
        self.total = sum(len(layer.tasks) for layer in layers)
        self.done = self.errors = self.reported = self.width = 0
        self.last = ""
        self.tty = sys.stdout.isatty()
        self.interval = 0.5 if self.tty else 15.0
        self.start = time.monotonic()
        self.updated = None

    def finish(self, task: Task):
        self.done += 1
        self.errors += int(task.code != 0)
        self.last = task.label

    def show(self, active: list[Task]):
        if not self.total:
            return
        now = time.monotonic()
        if active and self.updated is not None:
            # In Logdateien genügen ungefähr zehn Zwischenstände. Wenn
            # eine Gruppe länger läuft, bleibt der Stillstand sichtbar.
            milestone = (self.done - self.reported) * 10 >= self.total
            if now - self.updated < self.interval and (self.tty or not milestone):
                return
        self.updated, self.reported = now, self.done
        line = f"{now - self.start:5.1f}s  {self.done}/{self.total} fertig"
        if self.errors:
            line += f" ({self.errors} rot)"
        if active:
            names = ", ".join(t.label for t in active[:4])
            if len(active) > 4:
                names += f" +{len(active) - 4}"
            line += f"  |  {len(active)} aktiv: {names}"
        if self.last:
            line += f"  |  zuletzt: {self.last}"
        if self.tty:
            width = max(1, shutil.get_terminal_size().columns - 1)
            line = line[:width]
            print("\r" + line.ljust(min(width, self.width)), end="" if active else "\n", flush=True)
            self.width = len(line)
        else:
            print(line, flush=True)


def _report_times(layers: list[Layer], full: bool):
    measured = [(name, seconds) for layer in layers for task in layer.tasks
                for name, seconds in task.timings.items()]
    if not measured:
        return
    if full:
        measured.sort()
        print("\n  Laufzeiten aller Testmodule und Gegenproben")
    else:
        measured.sort(key=lambda pair: (-pair[1], pair[0]))
        measured = measured[:5]
        print("\n  Längste Laufzeiten (alle mit --timings)")
    for name, seconds in measured:
        print(f"  {seconds:9.3f}s  {name}")


def _execute(layers: list[Layer], jobs: int) -> None:
    """Alle Schichten teilen sich die Plätze. Freie Plätze gehen reihum weiter.

    Der Pool startet nur Unterprozesse. Die Gegenproben teilen sich diesen Pool
    ebenfalls und starten je Platz die Basis und dann den zugehörigen Mutanten.
    """
    # Ein Platz holt immer den nächsten Auftrag seiner Schicht. Ist die
    # Schicht leer, rücken die übrigen nach. Nur dieser Thread liest die Iteratoren.
    groups = [(layer, iter(layer.tasks)) for layer in layers]
    waiting = deque(tasks for i in range(jobs) for layer, tasks in groups
                    if i < len(layer.tasks) and i < (layer.limit or jobs))
    active = {}
    progress = _Progress(layers)
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        while waiting or active:
            while waiting and len(active) < jobs:
                tasks = waiting.popleft()
                task = next(tasks, None)
                if task is not None:
                    active[pool.submit(task.run)] = tasks, task
            if active:
                progress.show([task for _, task in active.values()])
                finished, _ = wait(active, timeout=progress.interval, return_when=FIRST_COMPLETED)
                for future in [f for f in active if f in finished]:
                    future.result()
                    tasks, task = active.pop(future)
                    progress.finish(task)
                    waiting.append(tasks)
    progress.show([])
    for layer in layers:
        layer.report()


def _positive(value: str) -> int:
    count = int(value)
    if count < 1:
        raise argparse.ArgumentTypeError("Mindestens ein Prozess ist erforderlich.")
    return count


def _plan(args, jobs: int) -> list[Layer]:
    selected = args.only or LAYERS
    layers = []
    if "contract" in selected:
        layers.append(contract(jobs))
    if "root" in selected:
        layers.append(root_layer(jobs, "contract" in selected))
    if "smoke" in selected:
        layers.append(smoke(tuple(args.smoke_test or SMOKE_TESTS), args.smoke_required))
    if args.mutations:
        layers.append(_mutations())
    return layers


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--only", choices=LAYERS, action="append",
                   help="nur diese Schicht (mehrfach erlaubt)")
    p.add_argument("--smoke-test", action="append", choices=SMOKE_TESTS,
                   help="nur diesen Rauchtest")
    p.add_argument("--smoke-required", action="store_true",
                   help="fehlenden Browser als Fehler melden (Browser-CI)")
    p.add_argument("--mutations", action="store_true",
                   help="zusätzlich gezielte Fehler einschleusen und ihre Erkennung prüfen")
    p.add_argument("--jobs", type=_positive, default=os.process_cpu_count() or 1,
                   help="maximale Zahl paralleler Testprozesse über alle Schichten (1 = seriell)")
    p.add_argument("--timings", action="store_true",
                   help="alle Modullaufzeiten anzeigen (Standard: die fünf längsten)")
    args = p.parse_args(argv[1:])
    layers = tuple(args.only) if args.only else LAYERS
    if args.smoke_required and "smoke" not in layers:
        p.error("--smoke-required braucht die Schicht smoke")

    start = time.monotonic()
    results_list = _plan(args, args.jobs)
    capacity = sum(min(layer.limit or args.jobs, len(layer.tasks)) for layer in results_list)
    jobs = min(args.jobs, capacity or 1)
    print(f"Teste mit bis zu {jobs} parallelen Prozessen.", flush=True)
    _execute(results_list, jobs)
    width = 78
    print("\n" + "=" * width)
    for e in results_list:
        print(e)
    _report_times(results_list, args.timings)
    print(f"  Gesamtzeit {time.monotonic() - start:.1f}s")
    print("=" * width)

    red = [e.name for e in results_list if not e.ok]
    if red:
        print(f"  {len(red)} Schicht(en) rot: {', '.join(red)}")
        return 1
    missing = [e for e in results_list if e.skipped]
    print("  alles grün"
          + (f" ({len(missing)} Schicht übersprungen)" if missing else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
