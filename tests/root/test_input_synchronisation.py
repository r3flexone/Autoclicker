"""Deterministische Übergänge zwischen Fokusverlust, Pause und Eingabe."""

from contextlib import ExitStack
import threading
import unittest
from unittest.mock import patch

from test_support import install_platform_stubs

install_platform_stubs()

from autoclicker.models import AutoClickerState
from autoclicker.runtime import actions


class InputSynchronisationTest(unittest.TestCase):
    def test_pause_waehrend_fokusverlust_sperrt_bis_zur_freigabe(self):
        self._focus_pause(stop_flag=False)

    def test_stopp_waehrend_fokuspause_verhindert_die_eingabe(self):
        self._focus_pause(stop_flag=True)

    def _focus_pause(self, stop_flag):
        for kind, arguments in (("click", (10, 20)), ("key", ("a",))):
            with self.subTest(kind=kind), ExitStack() as mocks:
                state = AutoClickerState()
                state.config.humanize_enabled = False
                state.config.window_focus_check = True
                state.config.window_focus_title = "Spiel"
                state.config.window_focus_action = "pause"
                focus_lost = threading.Event()
                focus_back = threading.Event()
                decided = threading.Event()
                results_list, error = [], []
                calls = 0
                original_pause = actions.wait_while_paused

                def focus(_title):
                    nonlocal calls
                    calls += 1
                    if calls == 1:
                        return True
                    if calls == 2:
                        focus_lost.set()
                        return False
                    if not focus_back.wait(3):
                        raise RuntimeError("Test hat Fokus nicht freigegeben")
                    return True

                def pause(s, text):
                    if s.pause_event.is_set():
                        decided.set()
                    return original_pause(s, text)

                def sent(*_args):
                    decided.set()
                    return True

                sender = [mocks.enter_context(patch.object(actions, "send_" + name,
                                                          side_effect=sent))
                          for name in ("click", "key")]
                mocks.enter_context(patch.object(actions, "is_target_window_active", side_effect=focus))
                mocks.enter_context(patch.object(actions, "get_foreground_window_title", return_value="Editor"))
                mocks.enter_context(patch.object(actions, "wait_while_paused", side_effect=pause))

                def execute():
                    try:
                        results_list.append(getattr(actions, "safe_" + kind)(state, *arguments))
                    except BaseException as exc:
                        error.append(exc)
                        decided.set()

                thread = threading.Thread(target=execute, daemon=True)
                thread.start()
                try:
                    self.assertTrue(focus_lost.wait(3), "Fokus-Wartephase nicht erreicht")
                    state.pause_event.set()
                    focus_back.set()
                    self.assertTrue(decided.wait(3), "Keine Reaktion auf Fokusrückkehr")
                    self.assertEqual(error, [])
                    for send_fn in sender:
                        send_fn.assert_not_called()
                    if stop_flag:
                        state.stop_event.set()
                    else:
                        state.pause_event.clear()
                    thread.join(3)
                    self.assertFalse(thread.is_alive(), "Eingabe-Thread hängt")
                    self.assertEqual(error, [])
                    self.assertEqual(results_list, [not stop_flag])
                    self.assertEqual(sum(s.call_count for s in sender), 0 if stop_flag else 1)
                finally:
                    state.stop_event.set()
                    state.pause_event.clear()
                    focus_back.set()
                    thread.join(3)


class ConsoleSelectTest(unittest.TestCase):
    """Restliche Lücke: Menüauswahl und Tastenabfrage der Konsole."""

    def _navigate(self, keys, allow_cancel=True, default=0, options=3):
        from autoclicker.utils import io as console_io
        queue = list(keys)
        drawn = []
        with patch.object(console_io, "read_key", lambda: queue.pop(0)):
            result = console_io._navigate_select(options, allow_cancel, default, drawn.append)
        return result, drawn

    def test_pfeile_laufen_im_kreis_und_ziffern_waehlen_direkt(self):
        self.assertEqual(self._navigate(["up", "enter"]), (2, [2]))
        self.assertEqual(self._navigate(["down", "down", "down", "right"]), (0, [1, 2, 0]))
        self.assertEqual(self._navigate(["2"])[0], 1)
        self.assertEqual(self._navigate(["7", "x", "enter"], default=2), (2, []))

    def test_abbrechen_nur_wenn_erlaubt(self):
        self.assertEqual(self._navigate(["escape"])[0], -1)
        self.assertEqual(self._navigate(["0"])[0], -1)
        self.assertEqual(self._navigate(["escape", "left", "0", "enter"],
                                        allow_cancel=False, default=1)[0], 1)

    def test_nummern_eingabe_wiederholt_fehleingaben_und_enter_nimmt_die_vorgabe(self):
        from autoclicker.utils import io as console_io
        answers = iter(["abc", "9", "0", "", "2"])
        with patch.object(console_io, "safe_input", lambda prompt="": next(answers)), \
                patch("builtins.print"):
            self.assertEqual(console_io._fallback_select(["a", "b"], "", False, 1), 1)
            self.assertEqual(console_io._fallback_select(["a", "b"], "", True, 0), 1)
        answers = iter(["q"])
        with patch.object(console_io, "safe_input", lambda prompt="": next(answers)), \
                patch("builtins.print"):
            self.assertEqual(console_io._fallback_select(["a", "b"], "", True, 0), -1)

    def test_auswahl_ohne_optionen_und_vorgabe_ausserhalb(self):
        from autoclicker.utils import io as console_io
        self.assertEqual(console_io.interactive_select([]), -1)
        with patch.object(console_io, "_ANSI_ENABLED", False), \
                patch.object(console_io, "_PYCHARM", False), \
                patch.object(console_io, "_fallback_select",
                             side_effect=lambda o, t, c, d: d) as fallback:
            self.assertEqual(console_io.interactive_select(["a", "b"], default=9), 1)
            self.assertEqual(console_io.interactive_select(["a", "b"], default=-3), 0)
        self.assertEqual(fallback.call_count, 2)

    def test_tastenabfrage_mit_frist_kommt_leer_zurueck(self):
        from autoclicker.utils import io as console_io

        class Keyboard:
            pressed = False

            def kbhit(self):
                return self.pressed

        keyboard = Keyboard()
        with patch.object(console_io, "_REAL_CONSOLE", True), \
                patch.object(console_io, "msvcrt", keyboard), \
                patch.object(console_io, "show_console", lambda: None), \
                patch.object(console_io, "read_key", lambda: "A"):
            self.assertEqual(console_io.read_command(timeout=0.05), "")
            keyboard.pressed = True
            self.assertEqual(console_io.read_command(timeout=0.05), "a")
        with patch.object(console_io, "_REAL_CONSOLE", False), \
                patch.object(console_io, "show_console", lambda: None), \
                patch.object(console_io, "_read_key_polling", return_value="") as polling:
            console_io.read_command(timeout=0.2)
        self.assertEqual(polling.call_args.kwargs["timeout"], 0.2)
        self.assertIs(polling.call_args.kwargs["extra"], console_io._VK_LETTERS)


if __name__ == "__main__":
    unittest.main()
