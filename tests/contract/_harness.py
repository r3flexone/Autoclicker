"""Das Gerüst, das alle Test-Module teilen: Stubs, Zähler, `check`, `section`.

Der Einstiegspunkt bleibt genau einer — `python tests/test_logic.py`. Neue
Sektionen kommen in ein eigenes Modul unter `tests/contract/`, das hier sein
Gerüst holt und am Ende von `test_logic.py` importiert wird. Die Zähler leben
in DIESEM Modul: sonst zählte jedes Modul für sich.

Die Stubs müssen vor dem ersten `autoclicker`-Import stehen, deshalb macht
dieses Modul sie beim Import. Ein Test-Modul, das vorher etwas aus
`autoclicker` importiert, bricht auf Linux mit `ModuleNotFoundError: msvcrt` ab.

So sieht ein neues Modul aus:

    from ._harness import check, section

    section("Was hier geprueft wird")
    from autoclicker.irgendwas import funktion
    check("die Eigenschaft, um die es geht", function_obj(1) == 2)
"""
import atexit
import os
import shutil
import sys
import tempfile
import types
from pathlib import Path

# MUSS vor dem msvcrt-Stub geladen werden: `subprocess` erkennt Windows daran,
# dass sich msvcrt importieren laesst, und zieht dann `_winapi` nach - das es auf
# Linux nicht gibt. Wer danach etwas importiert, das subprocess braucht (z.B.
# PIL.ImageGrab), bekommt einen ModuleNotFoundError und haelt Pillow faelschlich
# fuer nicht installiert. Genau daran lief der Bild-Teil der Scan-Tests ins Leere.
import subprocess  # noqa: F401

try:
    import msvcrt  # noqa: F401  (echtes Modul auf Windows)
except ImportError:
    sys.modules["msvcrt"] = types.ModuleType("msvcrt")  # Stub auf Linux/Mac

# ctypes.windll gibt es nur auf Windows. Damit auch die Runtime-/Debug-Schicht
# pruefbar ist (die importiert winapi), wird es auf Linux/Mac minimal gestubbt.
# Die Stubs tun nichts - geprueft wird ausschliesslich Logik, keine echten
# Maus-Aktionen.
import ctypes

if not hasattr(ctypes, "windll"):
    class _StubFn:
        def __init__(self, *a):
            self.argtypes = None
            self.restype = None

        def __call__(self, *a, **kw):
            return 0

    class _StubLib:
        def __getattr__(self, name):
            fn = _StubFn()
            setattr(self, name, fn)
            return fn

    class _StubWinDLL:
        def __getattr__(self, name):
            lib = _StubLib()
            setattr(self, name, lib)
            return lib

        def LoadLibrary(self, name):
            return _StubLib()

    ctypes.windll = _StubWinDLL()
    ctypes.WinDLL = lambda *a, **kw: _StubLib()
    ctypes.WINFUNCTYPE = ctypes.CFUNCTYPE

REPO = Path(__file__).resolve().parent.parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

# **Die Suite arbeitet in einem eigenen Ordner, nie im Repo.** Alle Pfade der
# App sind CWD-relativ (`persistence/paths.py`), und jeder Test, der zwischen
# zwei eigenen Sandboxen lief, schrieb in den Ordner, aus dem man die Suite
# startet — also in die echten Daten: `.run.json`, `.recording.json` und
# `.reclick.json` bei jedem Lauf (ein offenes Studio zeigte dann eine
# Klick-Runde „Grund", die es nie gab, und die Zusammenfassung des letzten
# echten Laufs war weg), dazu frueher ganze Sequenzordner („Studio", „Fokus",
# „Ruhig" …). Gelesen wurde dabei auch die echte `config.json`, womit lokal
# andere Werte galten als in der CI. Gesetzt wird der Ordner HIER, weil dieses
# Modul vor dem ersten `autoclicker`-Import geladen wird — sonst laese
# `config.py` beim Import schon die Datei im Repo.
def repo_entries() -> set[str]:
    """Was im Repo-Wurzelordner und unter `sequences/` liegt — nur Namen.

    Namen statt Zeitstempel: eine nebenher laufende App darf ihre eigenen
    Dateien weiterschreiben, ohne dass die Suite deshalb rot wird. Gefangen
    wird, was die Suite NEU anlegt (ein Sequenzordner, ein Laufstatus); dass sie
    vorhandene Dateien nicht ueberschreibt, sichert der eigene Arbeitsordner.
    """
    # `__pycache__` legt Python selbst an, nicht die Suite: ein `import main`
    # schreibt ihn in den Wurzelordner, und in einem frischen Checkout gab es
    # ihn vorher nicht. Die CI war daran vier Läufe lang in allen sechs
    # Suite-Jobs rot, während jeder lokale Lauf grün war — hier ist
    # PYTHONDONTWRITEBYTECODE gesetzt, also entsteht er gar nicht.
    names = {p.name for p in REPO.iterdir()} - {"__pycache__"}
    sequences = REPO / "sequences"
    if sequences.is_dir():
        names |= {f"sequences/{p.name}" for p in sequences.iterdir()}
    return names


REPO_ENTRIES = repo_entries()
SANDBOX = Path(tempfile.mkdtemp(prefix="vertragssuite_"))
os.chdir(SANDBOX)
# **Und jeder Temp-Ordner eines Tests entsteht IN der Sandbox.** Rund hundert
# Stellen legen mit `mkdtemp()` einen Ordner an, und kaum eine räumte ihn weg —
# jeder Lauf liess Dutzende liegen, jede Gegenprobe noch einmal so viele: am
# 03.10.2026 waren es über 44.000 Ordner im Temp-Verzeichnis. Hier statt in
# jedem Testfall, aus demselben Grund wie beim Arbeitsordner: mit der Sandbox
# geht beim Beenden alles weg, was darin angelegt wurde.
tempfile.tempdir = str(SANDBOX)


def _remove_sandbox() -> None:
    # Unter Windows laesst sich das aktuelle Verzeichnis nicht loeschen.
    os.chdir(REPO)
    shutil.rmtree(SANDBOX, ignore_errors=True)


atexit.register(_remove_sandbox)

PASS, FAIL = 0, 0


def check(name: str, cond) -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}")


def section(title: str) -> None:
    print(f"\n=== {title} ===")


def finish(expected_modules: list[str] | None = None) -> int:
    """Prüft die Sandbox in jedem Prozess, zählt die drei Verträge nur einmal.

    Der Direktaufruf (None) und der Hauptteil ([]) melden die drei Prüfungen.
    Eine Modulgruppe bricht bei einem Verstoß ab, ohne sie erneut zu zählen.
    """
    if expected_modules is not None:
        prefix = "tests.contract."
        loaded = {name.removeprefix(prefix) for name in sys.modules
                  if name.startswith(prefix) and not name.startswith(prefix + "_")}
        if loaded != set(expected_modules):
            raise RuntimeError(f"Unerwartete Vertragsimporte: {sorted(loaded ^ set(expected_modules))}")

    if not expected_modules:
        section("Die Suite hinterlässt im Repo nichts")
    new_entries = sorted(repo_entries() - REPO_ENTRIES)
    checks = (
        ("die Suite arbeitet in ihrem eigenen Ordner, nicht im Repo",
         Path.cwd().resolve() != REPO.resolve()),
        (f"und hat im Repo nichts angelegt {new_entries or ''}".rstrip(), not new_entries),
        ("Temp-Ordner der Testfälle entstehen in der Sandbox",
         Path(tempfile.mkdtemp(prefix="probe_")).resolve().parent == SANDBOX.resolve()),
    )
    for name, ok in checks:
        if not expected_modules:
            check(name, ok)
        elif not ok:
            raise RuntimeError(name)
    print(f"\n================  {PASS} PASS / {FAIL} FAIL  ================")
    return 1 if FAIL else 0


def studio_web_source() -> str:
    """Kompletter Studio-Quellvertrag aus HTML, CSS und JavaScript."""
    web = REPO / "autoclicker/editors/sequence_studio/web"
    return "\n".join(
        (web / name).read_text(encoding="utf-8")
        for name in ("index.html", "styles.css", "workbench.js", "workspace.js", "app.js")
        if (web / name).exists()
    )
