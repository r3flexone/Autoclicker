"""Der Runner darf fehlende Pflichtprüfungen nicht als Erfolg ausgeben."""

from contextlib import redirect_stdout
import io
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from tests import all_tests, root_tests


class TestRunnerTest(unittest.TestCase):
    def test_exitcode_null_ohne_erfolgreichen_vertragsabschluss_reicht_nicht(self):
        for output in ("", "Start ohne Abschluss", "0 PASS / 0 FAIL",
                        "8 PASS / 1 FAIL", "8 PASS / 0 FAIL\n9 PASS / 1 FAIL"):
            with self.subTest(output=output), \
                    patch.object(all_tests, "_run", return_value=(0, output)):
                self.assertFalse(all_tests.contract().ok)
        with patch.object(all_tests, "_run", return_value=(0, "=== 8 PASS / 0 FAIL ===")):
            self.assertTrue(all_tests.contract().ok)

    def test_nicht_erkannter_mutant_macht_den_gesamtlauf_rot(self):
        with patch.object(all_tests, "_run", side_effect=[(0, "OK"), (1, "LÜCKE")]), \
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
                if "test_logic.py" in command[-1]:
                    return code, "1 PASS / 0 FAIL " if code == 0 else "0 PASS / 1 FAIL "
                return 0, "OK"

            with self.subTest(code=code), patch.object(all_tests, "_run", side_effect=run), \
                    redirect_stdout(io.StringIO()):
                self.assertEqual(all_tests.main(["runner", "--only", "contract", "--only", "root"]), code)
            self.assertEqual(len(commands), 2)
            self.assertIn("--without-contract", commands[1])

    def test_wurzel_allein_behaelt_den_vertragswrapper(self):
        with patch.object(all_tests, "_run", return_value=(0, "OK")) as run, \
                redirect_stdout(io.StringIO()):
            self.assertEqual(all_tests.main(["runner", "--only", "root"]), 0)
        self.assertNotIn("--without-contract", run.call_args.args[0])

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
                patch.object(all_tests, "_run", return_value=(0, "OK")) as run, \
                redirect_stdout(io.StringIO()):
            self.assertTrue(all_tests.smoke(("items",)).ok)
        workdir = Path(run.call_args.kwargs["cwd"]).resolve()
        self.assertNotEqual(workdir, all_tests.ROOT.resolve())
        self.assertIn(str(all_tests.ROOT), run.call_args.args[1]["PYTHONPATH"])
        self.assertFalse(workdir.exists(), "der Startordner wird danach geräumt")


if __name__ == "__main__":
    unittest.main()
