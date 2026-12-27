"""Tests für den optionalen automatischen Studio-Start."""

import contextlib
import io
import threading
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch, MagicMock

from test_support import install_platform_stubs

install_platform_stubs()

import main as main_module
from autoclicker import handlers
from autoclicker.config import AppConfig
from autoclicker.models import Sequence


class StartupEditorTest(unittest.TestCase):
    def test_studio_opens_by_default(self):
        state = SimpleNamespace(config=AppConfig())

        with patch.object(main_module, "handle_sequence_studio",
                          return_value=True) as open_mock:
            self.assertTrue(main_module._studio_opens_on_start(state))

        open_mock.assert_called_once_with(state, quit_with_window=True)

    def test_studio_start_can_be_disabled(self):
        state = SimpleNamespace(
            config=AppConfig(studio_open_on_start=False))

        with patch.object(main_module, "handle_sequence_studio") as open_mock:
            self.assertFalse(main_module._studio_opens_on_start(state))

        open_mock.assert_not_called()

    def test_start_option_selects_exactly_one_start_surface(self):
        studio = SimpleNamespace(config=AppConfig(studio_open_on_start=True))
        tui = SimpleNamespace(config=AppConfig(studio_open_on_start=False))

        self.assertFalse(main_module._tui_is_start_surface(studio))
        self.assertTrue(main_module._tui_is_start_surface(tui))

    def test_failed_studio_start_is_reported_to_the_caller(self):
        state = SimpleNamespace(config=AppConfig(studio_open_on_start=True))

        with patch.object(main_module, "handle_sequence_studio",
                          return_value=False):
            self.assertFalse(main_module._studio_opens_on_start(state))

    def test_normal_start_does_not_override_last_opened_sequence(self):
        state = SimpleNamespace(
            active_sequence=Sequence(name="AktivImHauptprozess"))

        with patch("subprocess.Popen") as start_now:
            self.assertTrue(handlers.handle_sequence_studio(
                state, quit_with_window=True))

        args = start_now.call_args.args[0]
        self.assertNotIn("AktivImHauptprozess", args)
        self.assertIn("--quit-with-window", args)


class MainStartTest(unittest.TestCase):
    """`main()` von aussen: welche Oberfläche erscheint, was die Schleife tut.

    Alles, was das System anfasst, ist ersetzt; `poll_hotkey` liefert eine
    feste Folge von Tastendrücken und endet mit CTRL+ALT+Q.
    """

    def run_main(self, hotkeys=(), *, studio=True, studio_opens=True, first=False,
                 migrate=True, hotkeys_ok=True, llm=None, ocr=None):
        """Führt `main()` aus und gibt `(Rückgabe, Aufrufliste, Ausgabe)` zurück."""
        calls = []
        keys = list(hotkeys) + [main_module.HOTKEY_QUIT]

        def recorded(name, result=None):
            def fn(*args, **kwargs):
                calls.append((name, args))
                return result
            return fn

        def poll():
            key = keys.pop(0)
            if isinstance(key, BaseException):
                raise key
            return key

        names = {
            "print_banner": None, "print_help": None, "_tui_show_ready": None,
            "ensure_sequences_dir": Path("sequences"), "init_directories": None,
            "sweep_on_start": None, "check_on_start": None, "discard_command": None,
            "handle_quit": None, "unregister_hotkeys": None,
            "flush_hotkey_messages": None, "_check_commands": None,
            "handle_pause": None, "init_logging": None, "_start_remote": None,
            # **Nie echt:** im Terminal blendete der Testlauf sonst das Fenster
            # aus, in dem er läuft.
            "_hide_console_for_studio": None,
        }
        with contextlib.ExitStack() as stack:
            for name, result in names.items():
                stack.enter_context(patch.object(main_module, name, recorded(name, result)))
            stack.enter_context(patch("autoclicker.persistence.transactions.recover_pending",
                                      recorded("recover_pending")))
            stack.enter_context(patch.object(main_module, "_platform_ready", return_value=True))
            stack.enter_context(patch.object(main_module, "_first_start", return_value=first))
            stack.enter_context(patch.object(main_module, "register_hotkeys", return_value=hotkeys_ok))
            stack.enter_context(patch.object(main_module, "poll_hotkey", poll))
            stack.enter_context(patch.object(main_module, "_studio_opens_on_start",
                                             recorded("studio", studio_opens)))
            stack.enter_context(patch.object(main_module.time, "sleep"))
            config = main_module.CONFIG
            for field, value in (("studio_open_on_start", studio), ("migrate_on_start", migrate),
                                 ("llm_enabled", llm is not None), ("ocr_enabled", ocr is not None),
                                 ("llm_provider", "lmstudio")):
                stack.enter_context(patch.object(config, field, value))
            if llm is not None:
                stack.enter_context(patch("autoclicker.llm_vision.test_connection", llm))
            if ocr is not None:
                stack.enter_context(patch("autoclicker.ocr.is_available", return_value=ocr))
                stack.enter_context(patch("autoclicker.ocr.get_status", return_value="EasyOCR bereit"))
            output = io.StringIO()
            before = set(threading.enumerate())
            # stderr: der Logger meldet einen Handler-Fehler samt Stack dorthin.
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
                result = main_module.main()
        # Ein Thread, der `main()` überlebt, läuft im nächsten Test weiter und
        # schreibt in dessen Arbeitsordner: der Discord-Bot legte dort alle
        # fünf Sekunden `.remote-status.json` ab, und das Aufräumen eines
        # späteren Tests scheiterte daran, ohne dass dessen Prüfung falsch war.
        left = [t.name for t in threading.enumerate() if t not in before and t.is_alive()]
        self.assertEqual([], left, "main() hat Threads zurückgelassen")
        return result, calls, output.getvalue()

    @staticmethod
    def names(calls):
        return [name for name, _args in calls]

    def test_studio_start_zeigt_keine_konsolenoberflaeche(self):
        result, calls, _out = self.run_main(studio=True, studio_opens=True, first=True)
        self.assertEqual(0, result)
        for hidden in ("print_banner", "print_help", "_tui_show_ready"):
            self.assertNotIn(hidden, self.names(calls))

    def test_konsole_wird_erst_nach_dem_offenen_studio_ausgeblendet(self):
        _r, calls, _o = self.run_main(studio=True, studio_opens=True)
        order = self.names(calls)
        self.assertEqual(order.index("studio") + 1, order.index("_hide_console_for_studio"))
        # Ging das Studio nicht auf, ist die Konsole die Oberfläche — sie bleibt.
        _r, calls, _o = self.run_main(studio=True, studio_opens=False)
        self.assertNotIn("_hide_console_for_studio", self.names(calls))

    def test_briefkasten_wird_vor_dem_studio_geleert(self):
        _result, calls, _out = self.run_main()
        order = self.names(calls)
        self.assertLess(order.index("discard_command"), order.index("studio"))

    def test_unterbrochenes_speichern_vor_bestandspruefung_wiederherstellen(self):
        _result, calls, _out = self.run_main()
        self.assertIn(("recover_pending", (Path("sequences"),)), calls)
        order = self.names(calls)
        self.assertLess(order.index("recover_pending"), order.index("sweep_on_start"))

    def test_konsolenstart_beim_ersten_mal_mit_anleitung(self):
        _result, calls, _out = self.run_main(studio=False, first=True)
        order = self.names(calls)
        self.assertEqual(["print_banner", "print_help", "_tui_show_ready"],
                         [n for n in order if n in ("print_banner", "print_help", "_tui_show_ready")])
        self.assertNotIn("studio", order[:order.index("_tui_show_ready")])

    def test_konsolenstart_danach_ohne_anleitung(self):
        _result, calls, _out = self.run_main(studio=False, first=False)
        self.assertNotIn("print_help", self.names(calls))
        self.assertIn("_tui_show_ready", self.names(calls))

    def test_gescheitertes_studio_faellt_sichtbar_auf_die_konsole(self):
        _result, calls, out = self.run_main(studio=True, studio_opens=False, first=True)
        self.assertIn("Studio konnte nicht geöffnet werden", out)
        order = self.names(calls)
        self.assertEqual(["print_banner", "print_help", "_tui_show_ready"],
                         [n for n in order if n in ("print_banner", "print_help", "_tui_show_ready")])
        self.assertLess(order.index("studio"), order.index("print_banner"))

    def test_start_durchgang_nur_wenn_eingeschaltet(self):
        _r, calls, _o = self.run_main(migrate=True)
        self.assertIn("sweep_on_start", self.names(calls))
        _r, calls, _o = self.run_main(migrate=False)
        self.assertNotIn("sweep_on_start", self.names(calls))

    def test_fehlende_hotkeys_werden_gemeldet(self):
        _r, _c, out = self.run_main(hotkeys_ok=False)
        self.assertIn("Nicht alle Hotkeys", out)
        _r, _c, out = self.run_main(hotkeys_ok=True)
        self.assertNotIn("Nicht alle Hotkeys", out)

    def test_schleife_verteilt_hotkeys_und_fragt_im_leerlauf_den_briefkasten(self):
        unknown = 987654
        result, calls, _out = self.run_main(
            [None, main_module.HOTKEY_PAUSE, unknown, None])
        self.assertEqual(0, result)
        order = self.names(calls)
        loop = [n for n in order[order.index("studio") + 1:]
                if n != "_hide_console_for_studio"]
        # Kein Leeren nach einem schnellen Handler — sonst ginge ein zweiter
        # Hotkey dahinter verloren (s. `HotkeyBurstTest`).
        self.assertEqual(["_check_commands", "handle_pause",
                          "_check_commands", "handle_quit", "unregister_hotkeys"], loop)
        # Beenden braucht nur den Zustand: die Schleife endet über `quit_event`,
        # es gibt keine Windows-Nachricht, die jemand abholt.
        self.assertEqual(1, len(dict(calls)["handle_quit"]))

    def test_ein_fehler_im_handler_beendet_die_schleife_nicht(self):
        broken = MagicMock(side_effect=RuntimeError("kaputt"))
        with patch.object(main_module, "handle_switch", broken):
            result, calls, out = self.run_main([main_module.HOTKEY_SWITCH, None])
        self.assertEqual(0, result)
        self.assertIn("kaputt", out)
        self.assertIn("handle_quit", self.names(calls))

    def test_strg_c_beendet_geordnet(self):
        captured = {}
        real_state = main_module.AutoClickerState

        def remember():
            captured["state"] = real_state()
            return captured["state"]

        with patch.object(main_module, "AutoClickerState", remember):
            result, calls, out = self.run_main([KeyboardInterrupt()])
        self.assertEqual(0, result)
        self.assertIn("Programm wird beendet", out)
        self.assertTrue(captured["state"].stop_event.is_set())
        self.assertTrue(captured["state"].quit_event.is_set())
        self.assertIn("unregister_hotkeys", self.names(calls))
        self.assertNotIn("handle_quit", self.names(calls))

    def test_llm_verbindung_wird_beim_start_gemeldet(self):
        _r, _c, out = self.run_main(llm=lambda provider, endpoint, model: (True, "Verbunden! 'm' ist geladen."))
        self.assertIn("[LLM] lmstudio verbunden: Verbunden! 'm' ist geladen.", out)
        _r, _c, out = self.run_main(llm=lambda *args: (False, "Nicht erreichbar: x"))
        self.assertIn("[LLM] LM Studio nicht erreichbar! Nicht erreichbar: x", out)
        self.assertIn("Bitte LM Studio starten", out)

        def broken(*args):
            raise RuntimeError("weg")
        result, _c, out = self.run_main(llm=broken)
        self.assertEqual(0, result)
        self.assertNotIn("[LLM]", out)

    def test_ocr_status_wird_beim_start_gemeldet(self):
        _r, _c, out = self.run_main(ocr=True)
        self.assertIn("[OCR] EasyOCR bereit", out)
        _r, _c, out = self.run_main(ocr=False)
        self.assertIn("[OCR] EasyOCR bereit", out)
        _r, _c, out = self.run_main()
        self.assertNotIn("[OCR]", out)


class HotkeyBurstTest(unittest.TestCase):
    """Die Hauptschleife verwirft nur, was sich während eines Editors anstaute.

    Die Warteschlange ist hier echt: `flush_hotkey_messages` leert sie und gibt
    zurück, was weg ist — so wie beide Backends. Gemessen wird, was ankommt.
    """

    def loop(self, queued, help_seconds=0.0):
        queue = list(queued)
        seen = []
        state = main_module.AutoClickerState()

        def flush():
            dropped = list(queue)
            queue.clear()
            return dropped

        def help_handler(st):
            seen.append("help")
            if help_seconds:
                import time
                time.sleep(help_seconds)

        def quit_handler(st):
            seen.append("quit")
            st.quit_event.set()

        with patch.object(main_module, "poll_hotkey", lambda: queue.pop(0) if queue else None),                 patch.object(main_module, "flush_hotkey_messages", flush),                 patch.object(main_module, "unregister_hotkeys", lambda: None),                 patch.object(main_module, "_check_commands", lambda st: None),                 patch.object(main_module, "handle_quit", quit_handler),                 patch.object(main_module, "_hotkey_handlers", lambda: {
                    main_module.HOTKEY_HELP: help_handler,
                    main_module.HOTKEY_TOGGLE: lambda st: seen.append("toggle")}),                 contextlib.redirect_stdout(io.StringIO()):
            worker = threading.Thread(target=main_module._event_loop, args=(state,), daemon=True)
            worker.start()
            worker.join(3.0)
            alive = worker.is_alive()
            state.quit_event.set()
            worker.join(1.0)
        return seen, alive, queue

    def test_hilfe_und_beenden_kommen_beide_an(self):
        seen, alive, _queue = self.loop([main_module.HOTKEY_HELP, main_module.HOTKEY_QUIT])
        self.assertEqual(["help", "quit"], seen)
        self.assertFalse(alive, "die Schleife läuft nach Beenden weiter")

    def test_hilfe_und_start_stopp_kommen_beide_an(self):
        seen, _alive, _queue = self.loop([main_module.HOTKEY_HELP, main_module.HOTKEY_TOGGLE,
                                          main_module.HOTKEY_QUIT])
        self.assertEqual(["help", "toggle", "quit"], seen)

    def test_nach_einem_blockierenden_handler_wird_verworfen_aber_beenden_bleibt(self):
        seen, alive, queue = self.loop(
            [main_module.HOTKEY_HELP, main_module.HOTKEY_TOGGLE, main_module.HOTKEY_QUIT],
            help_seconds=main_module.HOTKEY_BURST_SECONDS + 0.1)
        self.assertEqual(["help", "quit"], seen, "der Burst nach dem Editor ist nicht verworfen "
                                                 "oder Beenden ging verloren")
        self.assertFalse(alive)
        self.assertEqual([], queue)


class ConsoleHideTest(unittest.TestCase):
    """Die Konsole verschwindet, solange das Studio offen ist — und kommt zurück.

    Getestet wird nie am echten Fenster: `ctypes.windll` ist ersetzt, sonst
    blendete ein Lauf im Terminal genau dieses Terminal aus.
    """

    def setUp(self):
        from autoclicker.utils import console
        self.console = console
        self.windll = SimpleNamespace(
            kernel32=SimpleNamespace(GetConsoleWindow=lambda: 4711),
            user32=MagicMock())
        self.windll.user32.IsWindowVisible.return_value = False
        patcher = patch.object(console.ctypes, "windll", self.windll, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(setattr, console, "_hidden_window", 0)
        console._hidden_window = 0

    def test_ausblenden_merkt_sich_das_fenster_und_holt_es_einmal_zurueck(self):
        self.assertTrue(self.console.hide_console())
        self.windll.user32.ShowWindow.assert_called_with(4711, 0)
        self.assertTrue(self.console.console_hidden())
        self.console.show_console()
        self.windll.user32.ShowWindow.assert_called_with(4711, 5)
        self.assertFalse(self.console.console_hidden())
        # Ein zweites Zurückholen tut nichts — `show_console()` steht in jedem
        # Leseaufruf und darf ein sichtbares Fenster nicht nach vorn reissen.
        self.windll.user32.ShowWindow.reset_mock()
        self.console.show_console()
        self.windll.user32.ShowWindow.assert_not_called()

    def test_bleibt_es_sichtbar_gilt_es_nicht_als_versteckt(self):
        # Windows Terminal: ShowWindow wirkt nicht, das Fenster bleibt da.
        self.windll.user32.IsWindowVisible.return_value = True
        self.assertFalse(self.console.hide_console())
        self.assertFalse(self.console.console_hidden())

    def test_ohne_konsole_passiert_nichts(self):
        self.windll.kernel32.GetConsoleWindow = lambda: 0       # IDE, Linux
        self.assertFalse(self.console.hide_console())
        self.windll.user32.ShowWindow.assert_not_called()

    def test_wer_liest_holt_die_konsole_zurueck(self):
        from autoclicker.utils import io as io_module
        for name, call in (("safe_input", lambda: io_module.safe_input("> ")),
                           ("read_command", lambda: io_module.read_command(timeout=0))):
            with self.subTest(name), patch.object(io_module, "show_console") as shown, \
                    patch.object(io_module, "_REAL_CONSOLE", False), \
                    patch.object(io_module, "_read_key_polling", return_value=""), \
                    patch.object(io_module, "flush_input_buffer"), \
                    patch("sys.stdin", io.StringIO("")), patch("sys.stdout", io.StringIO()):
                call()
            shown.assert_called_once_with()

    def test_einstellung_aus_laesst_die_konsole_stehen(self):
        with patch.object(main_module, "hide_console", return_value=True) as hide, \
                patch("sys.stdout", io.StringIO()):
            off = SimpleNamespace(config=AppConfig(console_hide_with_studio=False))
            self.assertFalse(main_module._hide_console_for_studio(off))
            hide.assert_not_called()
            on = SimpleNamespace(config=AppConfig())
            self.assertTrue(main_module._hide_console_for_studio(on))
            hide.assert_called_once_with()

    def test_abgestuerztes_studio_holt_die_konsole_zurueck(self):
        state = SimpleNamespace(studio_process=MagicMock())
        state.studio_process.poll.return_value = None            # läuft noch
        with patch.object(main_module, "console_hidden", return_value=True), \
                patch.object(main_module, "show_console") as shown, \
                patch("sys.stdout", io.StringIO()) as out:
            main_module._check_studio(state)
            shown.assert_not_called()
            state.studio_process.poll.return_value = 3           # abgestürzt
            main_module._check_studio(state)
        shown.assert_called_once_with()
        self.assertIsNone(state.studio_process)
        self.assertIn("ohne das Programm zu beenden", out.getvalue())

    def test_ein_befehl_im_briefkasten_geht_vor_dem_blick_aufs_studio(self):
        # Ein normal geschlossenes Studio legt „quit_program" ab und endet dann.
        # Sähe der Hauptprozess zuerst den Prozess, blitzte die Konsole kurz vor
        # dem Beenden auf.
        state = SimpleNamespace()
        with patch.object(main_module, "_command_last", 0.0), \
                patch.object(main_module, "run_safely"), \
                patch.object(main_module, "_check_remote"), \
                patch.object(main_module, "_check_studio") as studio, \
                patch.object(main_module, "fetch_command",
                             return_value={"command": "quit_program", "arguments": {}}):
            main_module._check_commands(state)
        studio.assert_not_called()

    def test_handler_merkt_sich_nur_das_start_studio(self):
        with patch("subprocess.Popen", return_value="prozess"), \
                patch("sys.stdout", io.StringIO()):
            start = SimpleNamespace(studio_process=None)
            handlers.handle_sequence_studio(start, quit_with_window=True)
            hotkey = SimpleNamespace(studio_process=None)
            handlers.handle_sequence_studio(hotkey)
        self.assertEqual("prozess", start.studio_process)
        self.assertIsNone(hotkey.studio_process)

    def test_fehlerende_holt_die_konsole_zurueck(self):
        # start.bat wartet bei einem Fehlercode mit `pause` — in einem
        # unsichtbaren Fenster wartete es ewig.
        for outcome, expect_shown in ((0, False), (1, True),
                                      (RuntimeError("kaputt"), True),
                                      (SystemExit(0), False), (SystemExit(2), True)):
            def run(outcome=outcome):
                if isinstance(outcome, BaseException):
                    raise outcome
                return outcome
            with self.subTest(outcome=repr(outcome)), \
                    patch.object(main_module, "main", run), \
                    patch.object(main_module, "show_console") as shown:
                try:
                    main_module._run()
                except BaseException:
                    pass
            self.assertEqual(expect_shown, shown.called, repr(outcome))


class RemoteOrderTest(unittest.TestCase):
    """Restliche Lücke: der Main-Thread holt Discord-Aufträge nur über REMOTE_COMMANDS."""

    class _Bot:
        def __init__(self, order):
            self.order = order
            self.answers = []

        def fetch_order(self):
            order, self.order = self.order, None
            return order

        def answer(self, order, ok, text, sequence):
            self.answers.append((order.command, ok, text, sequence))

    def _check(self, order, remote, briefkasten=None):
        from autoclicker.remote.bot import Order
        bot = self._Bot(Order(**order) if order else None)
        with patch.object(main_module, "_remote_bot", bot), \
                patch.dict(main_module.REMOTE_COMMANDS, remote, clear=True), \
                patch.dict(main_module.COMMANDS, briefkasten or {}), \
                contextlib.redirect_stdout(io.StringIO()):
            main_module._check_remote(SimpleNamespace())
        return bot.answers

    def test_ein_auftrag_geht_nur_an_die_fernstart_tabelle_und_wird_beantwortet(self):
        calls = []

        def start(state, arguments):
            calls.append(arguments)
            return True, "läuft", "Raid"

        answers = self._check({"command": "start", "arguments": {"word": "raid"}},
                              {"start": start})
        self.assertEqual(calls, [{"word": "raid"}])
        self.assertEqual(answers, [("start", True, "läuft", "Raid")])

    def test_ein_befehl_des_briefkastens_ist_aus_dem_chat_nicht_erreichbar(self):
        quit_program = MagicMock()
        answers = self._check({"command": "quit_program", "arguments": {}},
                              {"start": MagicMock()}, {"quit_program": quit_program})
        quit_program.assert_not_called()
        self.assertEqual(answers, [])

    def test_ein_fehler_im_handler_wird_im_kanal_gemeldet_statt_zu_werfen(self):
        def broken(state, arguments):
            raise RuntimeError("kaputt")

        try:
            with self.assertLogs("autoclicker", "ERROR"):
                answers = self._check({"command": "stop", "arguments": {}}, {"stop": broken})
        except RuntimeError:
            self.fail("ein Fehler im Fernstart-Handler drang bis in die Hotkey-Schleife")
        self.assertEqual(len(answers), 1)
        self.assertEqual(answers[0][:2], ("stop", False))
        self.assertIn("Fehler", answers[0][2])

    def test_ohne_bot_oder_ohne_auftrag_passiert_nichts(self):
        with patch.object(main_module, "_remote_bot", None):
            main_module._check_remote(SimpleNamespace())
        self.assertEqual(self._check(None, {"start": MagicMock()}), [])


if __name__ == "__main__":
    unittest.main()
