"""Unittest-Discovery ohne doppelten Vertragslauf im gemeinsamen Runner."""

import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

# Die Wurzelmodule liegen in `tests/root/`, importieren aber `autoclicker`,
# `main` und `market_analysis` — die stehen im Repo-Wurzelverzeichnis. Beim
# Aufruf als `python -m tests.root_tests` liegt das ohnehin in `sys.path`;
# ausgeschrieben (`python tests/root_tests.py`) nicht. Eine Zeile, und beide
# Wege funktionieren.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# `discover()` legt das Startverzeichnis selbst in `sys.path` — deshalb findet
# ein Wurzelmodul sein `test_support` als schlichten Nachbarn, ohne Paketpfad.
ROOT_TESTS_DIR = Path(__file__).resolve().parent / "root"
CONTRACT_WRAPPER = "test_regression.py"


def _files(root_layer: Path, without_contract: bool) -> list[Path]:
    return [file for file in sorted(root_layer.glob("test_*.py"))
            if not (without_contract and file.name == CONTRACT_WRAPPER)]


def _groups(files: list[Path], jobs: int) -> list[list[str]]:
    """Die grössten Module zuerst jeweils der bisher kleinsten Gruppe zuteilen.

    Die Zahl der Testmethoden schätzt die Arbeit, ohne beim Planen schon die
    Anwendung ausserhalb der Sandbox zu importieren. Hilfsmodule wie
    `test_support.py` bleiben dabei, bekommen aber keinen eigenen Prozess.
    """
    weights = {file.name: file.read_bytes().count(b"def test_") for file in files}
    count = min(jobs, max(1, sum(weight > 0 for weight in weights.values())))
    groups = [[] for _ in range(count)]
    totals = [0] * count
    for name in sorted(weights, key=weights.get, reverse=True):
        index = totals.index(min(totals))
        groups[index].append(name)
        totals[index] += weights[name]
    return [sorted(group) for group in groups if group]


def commands(jobs: int, without_contract: bool) -> list[list[str]]:
    """Befehle für den gemeinsamen Runner, jeder mit eigener Test-Sandbox."""
    base = [sys.executable, "-m", "tests.root_tests"]
    if without_contract:
        base.append("--without-contract")
    if jobs <= 1:
        return [base]

    files = _files(ROOT_TESTS_DIR, without_contract)
    result = []
    # Der Wrapper hat nur eine Testmethode, startet darin aber die gesamte
    # Vertragssuite. Bei einem reinen Wurzellauf belegt er einen eigenen Platz.
    wrapper = ROOT_TESTS_DIR / CONTRACT_WRAPPER
    if wrapper in files:
        files.remove(wrapper)
        result.append([*base, "--modules", wrapper.name])
    for group in _groups(files, jobs - len(result)):
        result.append([*base, "--modules", *group])
    return result


class _ModuleSuite(unittest.TestSuite):
    """Die Fixtures und die Testfälle eines Moduls gemeinsam messen."""

    def __init__(self, tests, name, timings):
        super().__init__(tests)
        self.name = name
        self.timings = timings

    def run(self, result, debug=False):
        with self.timings.measure(self.name):
            try:
                return super().run(result, debug)
            finally:
                # unittest merkt sich die Klasse selbst nach abgeschlossenem
                # tearDownModule. Die nächste eigenständige Suite würde beide
                # Teardowns nochmals ausführen, weil sie dasselbe Result nutzt.
                result._previousTestClass = None


def collect(root_layer: Path, without_contract: bool = False,
            modules: list[str] | None = None, *, timings=None) -> unittest.BaseTestSuite:
    loader = unittest.TestLoader()
    # Bei der Zeitmessung soll jede Modulsuite auch ihr eigenes tearDownModule
    # abschliessen. Sonst fiele das Aufräumen in die Zeit des nächsten Moduls.
    suite = unittest.BaseTestSuite() if timings is not None else unittest.TestSuite()
    for file in _files(root_layer, without_contract):
        if modules is not None and file.name not in modules:
            continue
        if timings is None:
            suite.addTests(loader.discover(str(root_layer), pattern=file.name))
            continue
        name = f"tests/root/{file.name}"
        with timings.measure(name):
            tests = loader.discover(str(root_layer), pattern=file.name)
        if tests.countTestCases():
            suite.addTest(_ModuleSuite(tests, name, timings))
        else:
            # test_support enthält die gemeinsamen Hilfen und keine Tests.
            del timings.values[name]
    return suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-contract", action="store_true")
    parser.add_argument("--timing-file", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--modules", nargs="+", metavar="test_NAME.py",
                        help="nur die genannten Dateien aus tests/root ausführen")
    args = parser.parse_args(argv)
    from tests._timings import ModuleTimes
    timings = ModuleTimes(args.timing_file.resolve()) if args.timing_file else None
    if args.modules:
        missing = set(args.modules) - {f.name for f in _files(ROOT_TESTS_DIR, args.without_contract)}
        if missing:
            parser.error("Unbekannte oder ausgeschlossene Module: " + ", ".join(sorted(missing)))
    # **Gelaufen wird in einem eigenen Ordner, nie im Repo** — dieselbe Regel
    # und derselbe Grund wie beim Arbeitsordner der Vertragssuite
    # (`tests/contract/_harness.py`): die Pfade der App sind CWD-relativ, und
    # jeder Test ohne eigene Sandbox schrieb in die echten Daten (zuletzt
    # `.run.json` aus einem Item-Scan-Test). Hier statt in jedem Testfall: ein
    # Schutz, an den jeder Testfall denken muss, ist einer, den einer vergisst.
    previous = os.getcwd()
    previous_temp = tempfile.tempdir
    sandbox = tempfile.mkdtemp(prefix="wurzelmodule_")
    os.chdir(sandbox)
    # Auch die Temp-Ordner der Testfälle entstehen darin und gehen mit weg —
    # dieselbe Regel wie in `tests/contract/_harness.py`.
    tempfile.tempdir = sandbox
    try:
        suite = collect(ROOT_TESTS_DIR, args.without_contract, args.modules, timings=timings)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    finally:
        tempfile.tempdir = previous_temp
        os.chdir(previous)
        shutil.rmtree(sandbox, ignore_errors=True)
        if timings is not None:
            timings.save()
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
