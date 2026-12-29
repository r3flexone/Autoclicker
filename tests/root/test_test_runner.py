"""Der Runner darf fehlende Pflichtprüfungen nicht als Erfolg ausgeben."""

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

from tests import all_tests, contract_runner, mutation_check, root_tests


class TestRunnerTest(unittest.TestCase):
    def _run(self, *args):
        with redirect_stdout(io.StringIO()) as output:
            code = all_tests.main(["runner", *args])
        return code, output.getvalue()

    def test_zeiten_der_einzelnen_vertrags_und_wurzelmodule_aus_echten_prozessen(self):
        cases = [
            (all_tests._contract_part,
             [sys.executable, str(contract_runner.SCRIPT), "--modules", "python_floor", "start_script"],
             {"tests/contract/python_floor.py", "tests/contract/start_script.py"}),
            (all_tests._root_part,
             [sys.executable, "-m", "tests.root_tests", "--without-contract", "--modules",
              "test_scan_services.py", "test_market_activities.py", "test_support.py"],
             {"tests/root/test_scan_services.py", "tests/root/test_market_activities.py"}),
        ]
        for execute, command, expected in cases:
            with self.subTest(command=command):
                task = all_tests._group("Probe", execute, command)
                task.run()
                self.assertEqual(task.code, 0, task.output[-1200:])
                self.assertEqual(set(task.timings), expected)
                self.assertTrue(all(t > 0 for t in task.timings.values()))
                self.assertLessEqual(sum(task.timings.values()), task.ended - task.started)

    def test_zeiten_der_wurzelmodule_enthalten_beide_fixtures(self):
        from tests._timings import ModuleTimes
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("test_kurz", "test_lang"):
                (root / f"{name}.py").write_text(
                    "import unittest\n"
                    "from tests import _timings\n"
                    "def setUpModule(): _timings.perf_counter.advance(2)\n"
                    "def tearDownModule(): _timings.perf_counter.advance(5)\n"
                    "class Probe(unittest.TestCase):\n"
                    "    def test_zeit(self): _timings.perf_counter.advance(1)\n", encoding="utf-8")
                self.addCleanup(sys.modules.pop, name, None)
            times = ModuleTimes(root / "zeiten.json")
            clock = Mock(return_value=0.0)
            clock.advance.side_effect = lambda delta: setattr(clock, "return_value", clock() + delta)
            with patch("tests._timings.perf_counter", clock), patch.object(sys, "path", sys.path.copy()):
                suite = root_tests.collect(root, timings=times)
                result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
            self.assertTrue(result.wasSuccessful(), result.errors)
            self.assertEqual(times.values, {"tests/root/test_kurz.py": 8, "tests/root/test_lang.py": 8})

    def test_bericht_zeigt_kern_browser_und_gegenprobe_in_fester_reihenfolge(self):
        paths = []

        def run(command, *args, **kwargs):
            if "--timing-file" not in command:
                return 0, "OK    Browser"
            path = Path(command[command.index("--timing-file") + 1])
            paths.append(path)
            path.write_text(json.dumps({"tests/test_logic.py": 1.234}), encoding="utf-8")
            return 0, "12 PASS / 0 FAIL"

        with patch.object(all_tests, "_run", side_effect=run), \
                patch("tests.smoke._bridge.playwright_available", return_value=(True, "")), \
                patch.object(mutation_check, "CASES", {"probe": ("probe",)}), \
                patch.object(mutation_check, "check_case", return_value=(0, "ERKANNT probe")):
            code, text = self._run("--only", "contract", "--only", "smoke", "--smoke-test", "items",
                                   "--jobs", "1", "--mutations", "--timings")
        self.assertEqual(code, 0)
        self.assertTrue(paths and all(not path.parent.exists() for path in paths))
        detail = text.split("Laufzeiten aller Testmodule und Gegenproben")[-1]
        self.assertIn("1.234s  tests/test_logic.py", detail)
        self.assertLess(detail.index("Gegenprobe probe"), detail.index("tests/smoke/items.py"))
        self.assertLess(detail.index("tests/smoke/items.py"), detail.index("tests/test_logic.py"))

    def test_kurzbericht_enthaelt_nur_die_fuenf_laengsten_laufzeiten(self):
        layer = all_tests.Layer("Probe", None)
        layer.tasks.append(all_tests.Task("Gruppe", Mock(), timings={
            f"test_{i}.py": i * 0.1 for i in range(7)}))
        with redirect_stdout(io.StringIO()) as output:
            all_tests._report_times([layer], False)
        names = [s.split()[-1] for s in output.getvalue().splitlines() if ".py" in s]
        self.assertEqual(names, [f"test_{i}.py" for i in range(6, 1, -1)])

    def test_unvollstaendige_zeiten_verdecken_keinen_testfehler(self):
        def run(command):
            Path(command[-1]).write_text("{", encoding="utf-8")
            return 2, "Fehler im Test"

        task = all_tests._group("Gruppe", run, [])
        task.run()
        self.assertEqual(task.code, 2)
        self.assertIn("Fehler im Test", task.output)
        self.assertIn("Laufzeiten unlesbar", task.output)

    def test_fortschritt_zeigt_aktive_gruppen_und_abschluss_ohne_logflut(self):
        layer = all_tests.Layer("Probe", None)
        layer.tasks = [all_tests.Task(f"Gruppe {i}", Mock(), code=0) for i in range(100)]
        for tty in (False, True):
            stream = io.StringIO()
            stream.isatty = lambda: tty
            with self.subTest(tty=tty), redirect_stdout(stream), \
                    patch.object(all_tests.shutil, "get_terminal_size", return_value=Mock(columns=100)), \
                    patch.object(all_tests.time, "monotonic", return_value=0) as clock:
                progress = all_tests._Progress([layer])
                progress.show(layer.tasks[:2])
                self.assertIn("2 aktiv", stream.getvalue())
                self.assertIn("Gruppe 0", stream.getvalue())
                clock.return_value = 20
                progress.show(layer.tasks[:2])
                self.assertIn("20.0s", stream.getvalue())
                for i, task in enumerate(layer.tasks):
                    progress.finish(task)
                    progress.show(layer.tasks[i + 1:i + 3])
                self.assertIn("100/100 fertig", stream.getvalue())
                if tty:
                    self.assertIn("\r", stream.getvalue())
                    self.assertEqual(stream.getvalue().count("\n"), 1)
                else:
                    self.assertNotIn("\r", stream.getvalue())
                    self.assertLessEqual(len(stream.getvalue().splitlines()), 12)

    def test_exitcode_null_ohne_erfolgreichen_vertragsabschluss_reicht_nicht(self):
        for output in ("", "Start ohne Abschluss", "0 PASS / 0 FAIL",
                        "8 PASS / 1 FAIL", "8 PASS / 0 FAIL\n9 PASS / 1 FAIL"):
            with self.subTest(output=output), \
                    patch.object(all_tests, "_run", return_value=(0, output)):
                self.assertEqual(self._run("--only", "contract", "--jobs", "1")[0], 1)
        with patch.object(all_tests, "_run", return_value=(0, "=== 8 PASS / 0 FAIL ===")):
            self.assertEqual(self._run("--only", "contract", "--jobs", "1")[0], 0)

    def test_nicht_erkannter_mutant_macht_den_gesamtlauf_rot(self):
        with patch.object(all_tests, "_run", return_value=(0, "Ran 1 test in 0.1s\nOK")), \
                patch.object(mutation_check, "CASES", {"probe": ("probe",)}), \
                patch.object(mutation_check, "_run_case", return_value=(False, "LÜCKE")), \
                redirect_stdout(io.StringIO()) as output:
            self.assertEqual(all_tests.main(["runner", "--only", "root", "--mutations"]), 1)
        self.assertIn("Gegenproben", output.getvalue())
        self.assertNotIn("alles grün", output.getvalue())

    def test_browser_lokal_optional_aber_als_pflicht_rot(self):
        for arguments, exitcode, message in (
                ([], 0, "ÜBERSPRUNGEN"), (["--smoke-required"], 1, "FAIL")):
            with self.subTest(arguments=arguments), \
                    patch("tests.smoke._bridge.playwright_available", return_value=(False, "Browser fehlt")), \
                    patch.object(all_tests, "_run") as run, \
                    redirect_stdout(io.StringIO()) as output:
                self.assertEqual(all_tests.main(["runner", "--only", "smoke", *arguments]), exitcode)
                self.assertIn(message, output.getvalue())
                self.assertIn("Browser fehlt", output.getvalue())
                if exitcode:
                    self.assertNotIn("alles grün", output.getvalue())
                run.assert_not_called()

    def test_roter_browserlauf_bleibt_rot(self):
        with patch("tests.smoke._bridge.playwright_available", return_value=(True, "")), \
                patch.object(all_tests, "_run", return_value=(1, "AssertionError")), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(all_tests.main([
                "runner", "--only", "smoke", "--smoke-required", "--smoke-test", "items"]), 1)

    def test_vertragsfehler_wird_nicht_durch_gruene_wurzeltests_verdeckt(self):
        for code in (0, 1):
            commands = []

            def run(command):
                commands.append(command)
                if command[1].endswith("test_logic.py"):
                    return code, "1 PASS / 0 FAIL " if code == 0 else "0 PASS / 1 FAIL "
                return 0, "Ran 1 test in 0.1s\nOK"

            with self.subTest(code=code), patch.object(all_tests, "_run", side_effect=run), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(all_tests.main(["runner", "--only", "contract", "--only", "root",
                                                 "--jobs", "2"]), code)
            self.assertEqual(len(commands), 4)
            roots = [cmd for cmd in commands if "tests.root_tests" in cmd]
            self.assertEqual(len(roots), 2)
            self.assertTrue(all("--without-contract" in cmd for cmd in roots))

    def test_wurzel_allein_behaelt_den_vertragswrapper(self):
        with patch.object(all_tests, "_run", return_value=(0, "Ran 1 test in 0.1s\nOK")) as run, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(all_tests.main(["runner", "--only", "root", "--jobs", "3"]), 0)
        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(sum("test_regression.py" in cmd for cmd in commands), 1)
        self.assertTrue(all("--without-contract" not in cmd for cmd in commands))

    def test_discovery_entfernt_nur_den_vertragswrapper(self):
        def ids(suite):
            for test in suite:
                if isinstance(test, unittest.TestSuite):
                    yield from ids(test)
                else:
                    yield test.id()

        root_layer = Path(__file__).resolve().parent
        full_value = set(ids(root_tests.collect(root_layer)))
        single = set(ids(root_tests.collect(root_layer, without_contract=True)))
        self.assertEqual(full_value - single, {"test_regression.RegressionSuiteTest.test_logic_regressions"})
        self.assertEqual(single - full_value, set())
        self.assertTrue(single)

    def test_wurzelmodule_laufen_in_eigenem_ordner_nicht_im_repo(self):
        # Ein Item-Scan-Test ohne eigene Sandbox schrieb bei jedem Lauf
        # `.run.json` in den Ordner, aus dem man startet — also in die echten
        # Daten. Gemessen wird, wo die Tests WIRKLICH laufen.
        seen = []

        class Probe(unittest.TestCase):
            def runTest(self):
                seen.append(Path.cwd().resolve())

        before = Path.cwd().resolve()
        with patch.object(root_tests, "collect", return_value=unittest.TestSuite([Probe()])), \
                redirect_stdout(io.StringIO()), patch("sys.stderr", io.StringIO()):
            self.assertEqual(root_tests.main([]), 0)
        self.assertEqual(len(seen), 1)
        self.assertNotEqual(seen[0], before)
        self.assertNotEqual(seen[0], root_tests.ROOT.resolve())
        self.assertFalse(seen[0].exists(), "der Arbeitsordner wird danach geräumt")
        self.assertEqual(Path.cwd().resolve(), before)

    def test_roter_auftrag_steht_als_anmerkung_bei_github(self):
        """Das Log ist nur angemeldet lesbar; sieben rote Jobs sagten bloss „exit code 1“."""
        text = "\n".join(["  FAIL  100 % daneben", "ValueError: kaputt", *["  PASS  gut"] * 40, "Schluss"])
        for code, on, expected in ((1, "true", True), (0, "true", False), (1, "", False)):
            layer = all_tests.Layer("Probe", lambda tasks: "")
            layer.tasks = [all_tests.Task("Gruppe 1", lambda: (0, ""), code=code, output=text)]
            out = io.StringIO()
            with patch.dict(os.environ, {"GITHUB_ACTIONS": on}), redirect_stdout(out):
                layer.report()
            found = [z for z in out.getvalue().splitlines() if z.startswith("::error")]
            self.assertEqual(bool(found), expected)
            if found:
                self.assertIn("::error title=Gruppe 1::  FAIL  100 %25 daneben%0AValueError: kaputt%0A---", found[0])
                self.assertTrue(found[0].endswith("%0ASchluss"))

    def test_gegenprobe_ohne_pandas_wird_uebersprungen(self):
        """Am 27.12.2026 waren vier CI-Jobs rot, weil dort nur pandas fehlte."""
        cases = {"plan": ("market_analysis.planner",), "analyse": ("market_analysis.analysis",)}
        for spec, expected in ((None, ["plan"]), (object(), ["plan", "analyse"])):
            with patch.object(mutation_check, "CASES", cases), \
                    patch.object(mutation_check.importlib.util, "find_spec", return_value=spec):
                self.assertEqual([t.label for t in all_tests._mutations().tasks], expected)

    def test_gegenproben_laufen_nicht_im_repo(self):
        # Sie laden ihre Testfaelle beim Namen, also ohne den Arbeitsordner
        # von `root_tests.main()` — und schrieben dabei `.run.json` ins Repo.
        from tests import mutation_check
        seen = []

        def run(command, cwd=None, **kwargs):
            seen.append(Path(cwd).resolve())
            return Mock(returncode=0, stdout="", stderr="")

        with patch.object(mutation_check.subprocess, "run", side_effect=run), \
                patch.object(mutation_check.sys, "argv",
                             ["mutation_check", "--case", "scan-block-skip"]), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(mutation_check.main(), 0)
        self.assertEqual(len(seen), 2, "Basis und Mutant")
        for workdir in seen:
            self.assertNotEqual(workdir, mutation_check.ROOT.resolve())
            self.assertFalse(workdir.exists(), "der Ordner wird danach geräumt")

    def test_gegenproben_laufen_parallel_und_melden_in_fester_reihenfolge(self):
        # Parallel werden die Fälle in beliebiger Reihenfolge fertig; gemeldet
        # wird trotzdem in der von CASES, und ein roter Fall bleibt rot.
        import threading
        import time
        from tests import mutation_check
        names = list(mutation_check.CASES)[:4]
        running, peak, lock = [0], [0], threading.Lock()

        def run(command, cwd=None, **kwargs):
            name = command[command.index("--case") + 1]
            with lock:
                running[0] += 1
                peak[0] = max(peak[0], running[0])
            time.sleep(0.05 * (len(names) - names.index(name)))
            with lock:
                running[0] -= 1
            return Mock(returncode=int(name == names[1] and "mutated" in command),
                        stdout="", stderr="")

        argv = ["mutation_check", "--jobs", "4"]
        for name in names:
            argv += ["--case", name]
        out = io.StringIO()
        with patch.object(mutation_check.subprocess, "run", side_effect=run), \
                patch.object(mutation_check.sys, "argv", argv), redirect_stdout(out):
            self.assertEqual(mutation_check.main(), 1)
        lines = [line for line in out.getvalue().splitlines()
                 if line.startswith(("ERKANNT", "FEHLER"))]
        self.assertEqual([line.split()[1].rstrip(":") for line in lines], names)
        self.assertTrue(lines[1].startswith("FEHLER"))
        self.assertGreater(peak[0], 1, "die Fälle liefen nacheinander")

    def test_rauchtests_starten_nicht_im_repo(self):
        # Sie importieren `autoclicker` vor ihrer eigenen Sandbox und lasen
        # dabei die echte `config.json` — lokal galten andere Werte als in der CI.
        with patch("tests.smoke._bridge.playwright_available", return_value=(True, "")), \
                patch.object(all_tests, "_run", return_value=(0, "OK    Items")) as run, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(self._run("--only", "smoke", "--smoke-test", "items")[0], 0)
        workdir = Path(run.call_args.kwargs["cwd"]).resolve()
        self.assertNotEqual(workdir, all_tests.ROOT.resolve())
        self.assertIn(str(all_tests.ROOT), run.call_args.args[1]["PYTHONPATH"])
        self.assertFalse(workdir.exists(), "der Startordner wird danach geräumt")


    def test_leere_oder_abgebrochene_gruppe_bleibt_rot(self):
        for output in ("", "OK", "Ran 0 tests in 0.0s\nOK", "Ran 1 test in 0.1s"):
            with self.subTest(output=output), patch.object(all_tests, "_run", return_value=(0, output)):
                self.assertEqual(self._run("--only", "root", "--jobs", "1")[0], 1)
        with patch("tests.smoke._bridge.playwright_available", return_value=(True, "")), \
                patch.object(all_tests, "_run", return_value=(0, "UEBERSPRUNGEN  Items")):
            code, _ = self._run("--only", "smoke", "--smoke-test", "items", "--smoke-required")
        self.assertEqual(code, 1)

    def test_gruppen_enthalten_alle_module_genau_einmal(self):
        contracts = [p.stem for p in contract_runner.CONTRACT.glob("*.py") if not p.stem.startswith("_")]
        roots = [p.name for p in root_tests.ROOT_TESTS_DIR.glob("test_*.py")]
        for jobs in (2, 3, 6):
            groups = contract_runner.commands(jobs)
            self.assertEqual(sum("--core" in cmd for cmd in groups), 1)
            self.assertCountEqual([m for cmd in groups if "--modules" in cmd
                                   for m in cmd[cmd.index("--modules") + 1:]], contracts)
            for omit in (False, True):
                commands = root_tests.commands(jobs, omit)
                expected = [m for m in roots if not (omit and m == "test_regression.py")]
                self.assertCountEqual([m for cmd in commands for m in cmd[cmd.index("--modules") + 1:]],
                                      expected)

    def test_jede_vertragsgruppe_braucht_einen_abschluss(self):
        def run(cmd):
            return 0, ("Abbruch" if "--core" in cmd else "16 PASS / 0 FAIL")

        with patch.object(all_tests, "_run", side_effect=run):
            code, text = self._run("--only", "contract", "--jobs", "2")
        self.assertEqual(code, 1)
        self.assertIn("Vertragsgruppe 1", text)

    def test_alle_schichten_teilen_sich_das_prozesslimit(self):
        # Die vier ersten Aufträge warten aufeinander. So beweist die Barriere
        # gleichzeitige Arbeit unabhängig von der Geschwindigkeit des Rechners.
        barrier = threading.Barrier(4, timeout=5)
        lock = threading.Lock()
        busy = peak = browsers = peak_browsers = 0
        first = []
        folders = []

        def run(kind, output, folder=None):
            nonlocal busy, peak, browsers, peak_browsers
            with lock:
                busy += 1
                peak = max(peak, busy)
                if folder:
                    folders.append(folder)
                    browsers += 1
                    peak_browsers = max(peak_browsers, browsers)
                sync = len(first) < 4
                if sync:
                    first.append(kind)
            if sync:
                barrier.wait()
            with lock:
                busy -= 1
                browsers -= int(bool(folder))
            return 0, output

        def process(cmd, env=None, cwd=None):
            if cwd:
                return run("smoke", "OK    " + cmd[-1], cwd)
            if "tests.root_tests" in cmd:
                return run("root", "Ran 2 tests in 0.1s\nOK (skipped=1)")
            return run("contract", "8 PASS / 0 FAIL")

        with patch.object(all_tests, "_run", side_effect=process), \
                patch("tests.smoke._bridge.playwright_available", return_value=(True, "")), \
                patch.object(mutation_check, "CASES", {"probe": ("probe",)}), \
                patch.object(mutation_check, "check_case", side_effect=lambda *a: run("mutations", "probe")):
            code, text = self._run("--jobs", "4", "--smoke-required", "--mutations")
        self.assertEqual(code, 0)
        self.assertCountEqual(first, ["root", "contract", "smoke", "mutations"])
        self.assertEqual(peak, 4)
        self.assertLessEqual(peak_browsers, all_tests.MAX_BROWSERS)
        self.assertEqual(len(set(folders)), len(all_tests.SMOKE_TESTS))
        self.assertTrue(all(not p.exists() for p in folders))
        self.assertIn("32 PASS / 0 FAIL", text)
        self.assertIn("8 Tests, 4 übersprungen", text)
        self.assertLess(text.index("tests.smoke.items"), text.index("tests.smoke.workspace"))

    def test_serieller_lauf_und_doppelte_browserwahl(self):
        with patch("tests.smoke._bridge.playwright_available", return_value=(True, "")), \
                patch.object(all_tests, "_run", return_value=(0, "OK    Items")) as run:
            code, _ = self._run("--jobs", "1", "--only", "smoke",
                                "--smoke-test", "items", "--smoke-test", "items")
        self.assertEqual(code, 0)
        run.assert_called_once()
        with self.assertRaises(SystemExit), patch("sys.stderr", io.StringIO()):
            self._run("--jobs", "0")


if __name__ == "__main__":
    unittest.main()
