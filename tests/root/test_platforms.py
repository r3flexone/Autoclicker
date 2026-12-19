"""Vertragstests für die Windows-/Linux-Plattformgrenze.

Die CI hat keinen X-Server. Sie prüft daher Auswahl, Delegation und Fehlerfälle;
echte globale Eingabe, Fensterfokus und Screenshots bleiben von Hand in einer
Windows- bzw. X11-Sitzung zu prüfen — automatisieren lässt sich das hier nicht.
"""

import contextlib
import ctypes
import io
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from test_support import install_platform_stubs

install_platform_stubs()

from autoclicker import winapi
from autoclicker.platforms import load_backend
from autoclicker.platforms.base import BACKEND_FUNCTIONS
from autoclicker.platforms.common import HOTKEY_RECLICK_KEEP, PlatformError
from autoclicker.platforms import linux_x11, windows


class LinuxBackendTests(unittest.TestCase):
    def tearDown(self):
        linux_x11._hotkey_listener = None
        linux_x11.flush_hotkey_messages()

    def test_linux_backend_erfuellt_vertrag(self):
        missing = [name for name in BACKEND_FUNCTIONS
                   if not callable(getattr(linux_x11, name, None))]
        self.assertEqual([], missing)

    def test_linux_fensterkoordinaten_beziehen_sich_auf_den_bildschirm(self):
        xlib = SimpleNamespace(error=SimpleNamespace(XError=OSError))
        window = SimpleNamespace(get_geometry=lambda: SimpleNamespace(width=600, height=300))
        root = SimpleNamespace(translate_coords=MagicMock(
            return_value=SimpleNamespace(dst_x=-300, dst_y=200)))
        with patch.dict(sys.modules, {"Xlib": xlib}):
            result = linux_x11._window_rect(window, root)
        root.translate_coords.assert_called_once_with(window, 0, 0)
        self.assertEqual(result, (-300, 200, 300, 500))

    def test_selector_waehlt_linux_backend(self):
        with patch("autoclicker.platforms.sys.platform", "linux"):
            self.assertIs(load_backend(), linux_x11)

    def test_facade_exportiert_backend_und_gemeinsame_konstanten(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("Fassade verwendet auf diesem Runner das Windows-Backend")
        self.assertIs(winapi.capture_screen, linux_x11.capture_screen)
        self.assertEqual("Autoclicker.SequenzStudio", winapi.APP_ID)

    def test_wayland_wird_nicht_als_x11_ausgegeben(self):
        environment = {
            "XDG_SESSION_TYPE": "wayland",
            "WAYLAND_DISPLAY": "wayland-0",
            "DISPLAY": ":0",
        }
        with patch.dict(os.environ, environment, clear=True):
            self.assertFalse(linux_x11._x11_ready())
            self.assertTrue(any("Wayland" in text
                                for text in linux_x11.environment_warnings()))

    def test_start_bricht_bei_nicht_nutzbarer_plattform_ab(self):
        import main as app
        output = io.StringIO()
        with patch.object(app, "environment_warnings",
                          return_value=["Wayland erkannt"]), \
                contextlib.redirect_stdout(output):
            self.assertFalse(app._platform_ready())
        self.assertIn("Start abgebrochen", output.getvalue())

        with patch.object(app, "print_banner"), patch.object(
                app, "_platform_ready", return_value=False):
            self.assertEqual(2, app.main())

    def test_headless_start_liefert_klare_warnung(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(linux_x11._x11_ready())
            self.assertTrue(any("DISPLAY" in text
                                for text in linux_x11.environment_warnings()))
            self.assertFalse(linux_x11.register_hotkeys())

    def test_hotkey_listener_stellt_ids_in_die_event_queue(self):
        captured = {}

        class Listener:
            def __init__(self, callbacks):
                captured.update(callbacks)

            def start(self):
                return None

        class Keyboard:
            GlobalHotKeys = Listener

        with patch.dict(os.environ,
                        {"XDG_SESSION_TYPE": "x11", "DISPLAY": ":99"},
                        clear=True), patch.object(
                            linux_x11, "_pynput", return_value=(Keyboard, object())):
            self.assertTrue(linux_x11.register_hotkeys())
            captured["<ctrl>+<alt>+a"]()
            self.assertEqual(1, linux_x11.poll_hotkey())

    def test_esc_wird_exklusiv_geholt_und_wieder_freigegeben(self):
        """ESC in der Klick-Runde: ein Grab, kein Mithören — sonst käme die
        Taste auch im Spiel an. Das Schliessen der Verbindung gibt sie frei."""
        events = [SimpleNamespace(type=2), SimpleNamespace(type=3)]
        root, display = MagicMock(), MagicMock()
        display.screen.return_value.root = root
        display.pending_events.side_effect = lambda: len(events)
        display.next_event.side_effect = lambda: events.pop(0)
        caught = SimpleNamespace(get_error=lambda: None)
        xlib = SimpleNamespace(
            X=SimpleNamespace(AnyModifier=32768, GrabModeAsync=1, KeyPress=2),
            XK=SimpleNamespace(XK_Escape=0xFF1B),
            error=SimpleNamespace(CatchError=lambda *_a: caught, BadAccess=object()))
        with patch.dict(sys.modules, {"Xlib": xlib}), \
                patch.object(linux_x11, "_x_display", return_value=display):
            try:
                self.assertTrue(linux_x11.grab_escape(True))
                root.grab_key.assert_called_once()
                self.assertEqual(HOTKEY_RECLICK_KEEP, linux_x11.poll_hotkey())
                # Nur der Druck zählt, nicht das Loslassen.
                self.assertIsNone(linux_x11.poll_hotkey())
                self.assertTrue(linux_x11.grab_escape(False))
                display.close.assert_called_once()
                # Hält schon ein anderes Programm die Taste, heisst das False.
                caught.get_error = lambda: "BadAccess"
                self.assertFalse(linux_x11.grab_escape(True))
            finally:
                linux_x11._escape_display = None

    def test_maushook_meldet_das_loslassen(self):
        captured = {}

        class Listener:
            def __init__(self, on_click):
                captured["click"] = on_click

            def start(self):
                return None

        mouse = SimpleNamespace(Listener=Listener,
                                Button=SimpleNamespace(left=1, right=2))
        seen = []
        linux_x11._mouse_listener = None
        try:
            with patch.object(linux_x11, "_pynput", return_value=(object(), mouse)), \
                    patch.object(linux_x11, "get_screen_pixel", return_value=None):
                self.assertTrue(linux_x11.install_mouse_hook(
                    lambda x, y, color: seen.append("down"),
                    on_lbutton_up=lambda: seen.append("up")))
                captured["click"](5, 6, 1, True)
                captured["click"](5, 6, 1, False)
                captured["click"](5, 6, 2, False)
            self.assertEqual(["down", "up"], seen)
        finally:
            linux_x11._mouse_listener = None

    def test_tastaturhook_ignoriert_tasten_bei_gehaltenem_alt_oder_strg(self):
        """Der Hook baut seine Modifikator-Mengen aus echten pynput-Namen.

        Der Fake kennt nur, was pynput kennt: ein erfundener Name wie
        `Key.old` (statt `Key.alt`) wirft hier einen AttributeError, den der
        `except` im Hook nicht faengt — die Tastatur-Aufnahme waere unter
        Linux tot. Gehaltenes ALT bzw. STRG darf keinen Tastendruck melden
        (so landen die Marker-Hotkeys nicht in der Aufnahme).
        """
        import enum

        class Key(enum.Enum):
            ctrl = 1
            ctrl_l = 2
            ctrl_r = 3
            alt = 4
            alt_l = 5
            alt_r = 6
            alt_gr = 7
            enter = 8
            tab = 9
            space = 10
            esc = 11
            backspace = 12
            delete = 13
            left = 14
            right = 15
            up = 16
            down = 17
            f1 = 18
            f2 = 19
            f3 = 20
            f4 = 21
            f5 = 22
            f6 = 23
            f7 = 24
            f8 = 25
            f9 = 26
            f10 = 27
            f11 = 28
            f12 = 29

        class Letter:
            def __init__(self, char):
                self.char = char

        captured = {}

        class Listener:
            def __init__(self, on_press, on_release):
                captured["press"] = on_press
                captured["release"] = on_release

            def start(self):
                return None

            def stop(self):
                return None

        class Keyboard:
            pass

        Keyboard.Key = Key
        Keyboard.Listener = Listener

        reported = []
        linux_x11._keyboard_listener = None
        try:
            with patch.object(linux_x11, "_pynput",
                              return_value=(Keyboard, object())):
                self.assertTrue(linux_x11.install_keyboard_hook(reported.append))
            press, release = captured["press"], captured["release"]

            press(Letter("a"))
            self.assertEqual(["a"], reported)

            for modifier in (Key.alt, Key.alt_l, Key.alt_r, Key.alt_gr,
                             Key.ctrl, Key.ctrl_l, Key.ctrl_r):
                press(modifier)
                press(Letter("b"))
                release(modifier)
            self.assertEqual(["a"], reported)

            press(Letter("c"))
            self.assertEqual(["a", "c"], reported)
        finally:
            linux_x11._keyboard_listener = None

    def test_linux_pixelmessung_nutzt_plattformaufnahme(self):
        """Die Pixelmessung geht durchs Backend — nicht an ihm vorbei.

        `PILLOW_AVAILABLE` wird mitgesetzt: geprueft wird die WEITERGABE, und die
        haengt nicht daran, ob Pillow installiert ist. Ohne den Patch faellt der
        Test in der `ohne`-Variante um, obwohl an der Weitergabe nichts fehlt -
        ein roter Test, der nur die Testumgebung meldet, verdeckt echte.
        """
        from autoclicker import imaging
        with patch.object(imaging, "PILLOW_AVAILABLE", True), patch.object(
                imaging, "get_screen_pixel", return_value=(12, 34, 56)) as measurement:
            self.assertEqual((12, 34, 56), imaging.get_pixel_color(7, 9))
        measurement.assert_called_once_with(7, 9)

    def test_linux_mausposition_meldet_backendfehler(self):
        with patch.object(linux_x11, "_pynput",
                          side_effect=RuntimeError("keine X11-Sitzung")):
            with self.assertRaisesRegex(PlatformError, "Mausposition"):
                linux_x11.get_cursor_pos()

    def test_linux_eingabe_liefert_false_wenn_backend_fehlt(self):
        with patch.object(linux_x11, "_pynput",
                          side_effect=RuntimeError("keine X11-Sitzung")):
            self.assertFalse(linux_x11.send_click(10, 20, 0, 0))
            self.assertFalse(linux_x11.send_key("a"))

    def test_linux_stopp_in_der_bewegungspause_verhindert_den_klick(self):
        # Gestoppt wird GENAU in der Pause zwischen Hinsetzen und Drücken: die
        # erste Frage sagt ja, jede spätere nein. Vorher schlief die Pause
        # blind, und der Klick ging trotzdem raus.
        controller = MagicMock()
        fake_mouse = SimpleNamespace(Controller=lambda: controller,
                                     Button=SimpleNamespace(left="links"))
        answers = iter([True])
        with patch.object(linux_x11, "_pynput", return_value=(None, fake_mouse)):
            self.assertFalse(linux_x11.send_click(10, 20, 0.03, 0,
                                                  lambda: next(answers, False)))
        controller.click.assert_not_called()
        with patch.object(linux_x11, "_pynput", return_value=(None, fake_mouse)):
            self.assertTrue(linux_x11.send_click(10, 20, 0.01, 0, lambda: True))
        controller.click.assert_called_once()

    def test_linux_skalierung_ist_eins(self):
        # X11 rechnet Fenster in denselben Pixeln, die MSS misst.
        self.assertEqual(linux_x11.get_screen_scale(), 1.0)


class WindowsBackendTests(unittest.TestCase):
    def test_windows_backend_erfuellt_vertrag(self):
        missing = [name for name in BACKEND_FUNCTIONS
                   if not callable(getattr(windows, name, None))]
        self.assertEqual([], missing)

    def test_windows_klick_bricht_bei_mausfehler_ab(self):
        with patch.object(windows, "set_cursor_pos", return_value=False), \
                patch.object(windows.user32, "SendInput") as send_input:
            self.assertFalse(windows.send_click(10, 20, 0, 0))
        send_input.assert_not_called()

    def test_windows_klick_meldet_unvollstaendige_events(self):
        with patch.object(windows, "set_cursor_pos", return_value=True), \
                patch.object(windows.user32, "SendInput", return_value=1), \
                patch.object(windows.time, "sleep"):
            self.assertFalse(windows.send_click(10, 20, 0, 0))

    def test_windows_stopp_in_der_bewegungspause_verhindert_den_klick(self):
        answers = iter([True])
        with patch.object(windows, "set_cursor_pos", return_value=True),                 patch.object(windows.user32, "SendInput", return_value=2) as send_input:
            self.assertFalse(windows.send_click(10, 20, 0.03, 0, lambda: next(answers, False)))
        send_input.assert_not_called()
        with patch.object(windows, "set_cursor_pos", return_value=True),                 patch.object(windows.user32, "SendInput", return_value=2) as send_input:
            self.assertTrue(windows.send_click(10, 20, 0.01, 0, lambda: True))
        send_input.assert_called_once()

    def test_windows_esc_wird_nur_bei_wechsel_an_und_abgemeldet(self):
        windows._escape_grabbed = False
        try:
            with patch.object(windows.user32, "RegisterHotKey", return_value=1) as on, \
                    patch.object(windows.user32, "UnregisterHotKey") as off:
                self.assertTrue(windows.grab_escape(True))
                self.assertTrue(windows.grab_escape(True))
                on.assert_called_once()
                self.assertEqual((None, HOTKEY_RECLICK_KEEP), on.call_args.args[:2])
                self.assertEqual(0x1B, on.call_args.args[3])
                off.assert_not_called()
                self.assertTrue(windows.grab_escape(False))
                off.assert_called_once_with(None, HOTKEY_RECLICK_KEEP)
            # Hält sie schon ein anderes Programm, heisst das False.
            with patch.object(windows.user32, "RegisterHotKey", return_value=0):
                self.assertFalse(windows.grab_escape(True))
        finally:
            windows._escape_grabbed = False

    def test_windows_maushook_meldet_druecken_und_loslassen(self):
        seen = []
        windows._mouse_hook_handle = None
        try:
            with patch.object(windows.user32, "SetWindowsHookExW", return_value=1), \
                    patch.object(windows.user32, "CallNextHookEx", return_value=0), \
                    patch.object(windows, "get_screen_pixel", return_value=(1, 2, 3)):
                self.assertTrue(windows.install_mouse_hook(
                    lambda x, y, color: seen.append(("down", x, y, color)),
                    on_lbutton_up=lambda: seen.append("up")))
                info = windows.MSLLHOOKSTRUCT()
                info.pt.x, info.pt.y = -40, 70
                for message in (windows.WM_LBUTTONDOWN, windows.WM_LBUTTONUP,
                                windows.WM_RBUTTONDOWN):
                    windows._mouse_hook_proc(0, message, ctypes.addressof(info))
            self.assertEqual([("down", -40, 70, (1, 2, 3)), "up"], seen)
        finally:
            windows._mouse_hook_handle = windows._mouse_hook_proc = None

    def test_windows_skalierung_kommt_aus_der_system_dpi(self):
        with patch.object(windows.user32, "GetDpiForSystem", return_value=144):
            self.assertEqual(windows.get_screen_scale(), 1.5)
        # 0 heisst „nicht ermittelbar“ (oder gestubbt) — dann nicht durch null teilen.
        with patch.object(windows.user32, "GetDpiForSystem", return_value=0):
            self.assertEqual(windows.get_screen_scale(), 1.0)
        # Vor Windows 10 gibt es die Funktion nicht.
        with patch.object(windows.user32, "GetDpiForSystem", side_effect=AttributeError):
            self.assertEqual(windows.get_screen_scale(), 1.0)

    def test_windows_mausposition_meldet_api_fehler(self):
        with patch.object(windows.user32, "GetCursorPos", return_value=False):
            with self.assertRaisesRegex(PlatformError, "Mausposition"):
                windows.get_cursor_pos()


    # --- Restliche Lücke: Tastendruck und Tastatur-Hook --------------------

    def test_windows_taste_unbekannt_oder_nur_halb_gesendet_ist_false(self):
        with patch.object(windows.user32, "SendInput") as send_input, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(windows.send_key("gibtsnicht"))
        send_input.assert_not_called()
        with patch.object(windows.user32, "SendInput", return_value=1), \
                self.assertLogs(windows.logger, "WARNING"):
            self.assertFalse(windows.send_key("a"))
        with patch.object(windows.user32, "SendInput", return_value=2) as send_input:
            self.assertTrue(windows.send_key("A"))
        count, inputs = send_input.call_args.args[:2]
        self.assertEqual(count, 2)
        self.assertEqual([inputs[0].union.ki.wVk, inputs[1].union.ki.wVk], [0x41, 0x41])
        self.assertEqual(inputs[1].union.ki.dwFlags, windows.KEYEVENTF_KEYUP)

    def test_windows_tastaturhook_meldet_keine_hotkeys_wiederholungen_oder_fremde_tasten(self):
        seen, held = [], set()
        windows._keyboard_hook_handle = None
        try:
            with patch.object(windows.user32, "SetWindowsHookExW", return_value=1), \
                    patch.object(windows.user32, "CallNextHookEx", return_value=0), \
                    patch.object(windows.user32, "GetAsyncKeyState",
                                 side_effect=lambda vk: 0x8000 if vk in held else 0):
                self.assertTrue(windows.install_keyboard_hook(seen.append))
                info = windows.KBDLLHOOKSTRUCT()

                WM_KEYUP = 0x0101

                def key(vk, message=windows.WM_KEYDOWN):
                    info.vkCode = vk
                    windows._keyboard_hook_proc(0, message, ctypes.addressof(info))

                key(0x41)                       # a
                key(0x41)                       # festgehalten: Wiederholung
                key(0x41, WM_KEYUP)
                key(0x41)                       # neu gedrückt
                key(0x41, WM_KEYUP)
                held.add(windows._VK_CONTROL)
                key(0x42)                       # CTRL+B: ein Hotkey der App
                key(0x42, WM_KEYUP)
                held.clear()
                held.add(windows._VK_MENU)
                key(0x43)                       # ALT+C ebenso
                key(0x43, WM_KEYUP)
                held.clear()
                key(0xFF)                       # kennt send_key nicht
            self.assertEqual(seen, ["a", "a"])
        finally:
            windows._keyboard_hook_handle = windows._keyboard_hook_proc = None

class FacadeHelperTests(unittest.TestCase):
    """Was nur aus Systemaufrufen folgt, steht einmal in `winapi` — für beide Backends.

    Die Primitiven kommen aus `winapi._backend`, dem Backend dieses Rechners; die
    Tests füttern sie mit festen Daten und laufen so auf Windows und Linux gleich.
    """

    @staticmethod
    def state(enabled=True, x=5, y=5):
        from types import SimpleNamespace
        return SimpleNamespace(config=SimpleNamespace(
            failsafe_enabled=enabled, failsafe_x=x, failsafe_y=y))

    def test_backend_vertrag_enthaelt_nur_systemaufrufe(self):
        derived = {"resolve_window", "get_virtual_origin",
                   "get_screen_center", "check_failsafe"}
        self.assertEqual(set(), derived & set(BACKEND_FUNCTIONS))
        for backend in (linux_x11, windows):
            self.assertEqual([], [name for name in derived
                                  if hasattr(backend, name)], backend.__name__)
        for name in derived:
            self.assertTrue(callable(getattr(winapi, name)), name)

    def test_fensteraufloesung_bevorzugt_exakten_titel(self):
        window = [
            ("Idle Clans - Hilfe", (0, 0, 100, 100), 1),
            ("Idle Clans", (200, 100, 500, 400), 2),
        ]
        with patch.object(winapi._backend, "list_windows", return_value=window):
            self.assertEqual(2, winapi.resolve_window("Idle Clans")[2])

    def test_fensteraufloesung_nimmt_instanz_und_sonst_aehnlichste_lage(self):
        window = [
            ("Spiel", (0, 0, 100, 100), 1),
            ("Spiel", (500, 500, 600, 600), 2),
        ]
        with patch.object(winapi._backend, "list_windows", return_value=window):
            self.assertEqual(2, winapi.resolve_window("Spiel", 1)[2])
            # Index weg: das Fenster, das der gemerkten Lage am nächsten liegt.
            self.assertEqual(2, winapi.resolve_window("Spiel", 7, (490, 490, 590, 590))[2])
            self.assertEqual(1, winapi.resolve_window("Spiel", 7)[2])
            self.assertIsNone(winapi.resolve_window("Anderes"))
            self.assertIsNone(winapi.resolve_window("  "))

    def test_mitte_und_ursprung_fallen_der_reihe_nach_zurueck(self):
        backend = winapi._backend
        with patch.object(backend, "get_virtual_desktop", return_value=(-100, -50, 300, 150)):
            self.assertEqual((-100, -50), winapi.get_virtual_origin())
            self.assertEqual((100, 50), winapi.get_screen_center())
        with patch.object(backend, "get_virtual_desktop", return_value=None), \
                patch.object(backend, "get_screen_size", return_value=(1000, 600)):
            self.assertEqual((0, 0), winapi.get_virtual_origin())
            self.assertEqual((500, 300), winapi.get_screen_center())
        with patch.object(backend, "get_virtual_desktop", return_value=None), \
                patch.object(backend, "get_screen_size", return_value=None):
            self.assertEqual((960, 540), winapi.get_screen_center())

    def test_failsafe_ecke_ausgeschaltet_und_ohne_mausposition(self):
        backend = winapi._backend
        with patch.object(backend, "get_cursor_pos", return_value=(0, 0)):
            self.assertTrue(winapi.check_failsafe(self.state()))
            self.assertFalse(winapi.check_failsafe(self.state(enabled=False)))
        with patch.object(backend, "get_cursor_pos", return_value=(400, 300)):
            self.assertFalse(winapi.check_failsafe(self.state()))
        # Ohne bekannte Mausposition ist Weiterklicken nicht sicher.
        with patch.object(backend, "get_cursor_pos", side_effect=PlatformError("weg")):
            self.assertTrue(winapi.check_failsafe(self.state()))


if __name__ == "__main__":
    unittest.main()
