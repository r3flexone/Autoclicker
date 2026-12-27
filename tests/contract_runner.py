"""Verteilt die Vertragssuite auf unabhängige Python-Prozesse.

Hier darf kein Test importiert werden. Schon der Harness wechselt das
Arbeitsverzeichnis und richtet Plattform-Stubs für den ganzen Prozess ein.
"""
import ast
from importlib import import_module
from pathlib import Path
import sys


SCRIPT = Path(__file__).resolve().with_name("test_logic.py")
CONTRACT = SCRIPT.with_name("contract")


def run_modules(names: list[str], timings=None) -> None:
    """Der Import führt das ganze Vertragsmodul aus, einschliesslich seiner Checks."""
    for name in names:
        if timings is None:
            import_module(f"tests.contract.{name}")
        else:
            with timings.measure(f"tests/contract/{name}.py"):
                import_module(f"tests.contract.{name}")


def modules() -> list[str]:
    """Liest die Importliste des Direktaufrufs, ohne den Testcode auszuführen."""
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"), filename=str(SCRIPT))
    prefix = "tests.contract."
    imports = (node for node in ast.walk(tree) if isinstance(node, ast.Import))
    names = [alias.name.removeprefix(prefix)
             for node in sorted(imports, key=lambda node: node.lineno)
             for alias in node.names if alias.name.startswith(prefix)
             and not alias.name.startswith(prefix + "_")]
    files = {p.stem for p in CONTRACT.glob("*.py") if not p.stem.startswith("_")}
    if set(names) != files or len(names) != len(files):
        duplicates = {name for name in names if names.count(name) > 1}
        affected = duplicates | (files ^ set(names))
        raise ValueError(f"Fehlende oder doppelte Vertragsmodule: {sorted(affected)}")
    return names


def _groups(names: list[str], count: int) -> list[list[str]]:
    """Verteilt zuerst die längsten Module, behält pro Gruppe die Importfolge.

    Vor allem die echten Wartezeiten sollen in verschiedenen Prozessen
    verstreichen. Für die übrigen Module schätzt die Dateigröße den Aufwand.
    """
    waits = {"run_lifecycle": 3.2, "reclick": 1.8, "pause_and_skip": 1.4,
             "scheduled_phases": 1.0, "next_sequence": 0.3}
    weights = {name: waits.get(name, 0) + (CONTRACT / f"{name}.py").stat().st_size / 200_000
               for name in names}
    loads = [0.0] * count
    assignment = {}
    for name in sorted(names, key=weights.get, reverse=True):
        group = min(range(count), key=loads.__getitem__)
        assignment[name] = group
        loads[group] += weights[name]
    groups = [[] for _ in loads]
    for name in names:
        groups[assignment[name]].append(name)
    return groups


def commands(jobs: int) -> list[list[str]]:
    """Ein serieller Aufruf oder Hauptteil und höchstens jobs−1 Modulgruppen."""
    command = [sys.executable, str(SCRIPT)]
    if jobs <= 1:
        return [command]
    names = modules()
    groups = _groups(names, min(jobs - 1, len(names)))
    return [command + ["--core"], *(command + ["--modules", *group] for group in groups)]
