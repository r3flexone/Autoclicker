"""Regressionstests für Bilderkennung, OCR-Cache und asynchrone Fehler."""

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

from test_support import install_platform_stubs

install_platform_stubs()

from autoclicker import imaging, ocr
from autoclicker.models import (
    AutoClickerState, ItemProfile, ItemScanConfig, ItemSlot, SequenceStep,
    SCAN_MODE_EVERY, Sequence, ClickPoint, BossProfile, BossScanConfig,
    IconScanConfig,
)
from autoclicker.runtime import actions, boss_detection, item_scan, steps, worker


class RuntimeHardeningTest(unittest.TestCase):
    def test_neustart_gibt_einen_alten_llm_aufruf_nicht_wieder_frei(self):
        from autoclicker import handlers
        state = AutoClickerState()
        state.active_sequence = Sequence("Test", init_steps=[SequenceStep(wait_only=True)])
        state.stop_event.set()
        state.llm_thread = Mock()
        state.llm_thread.is_alive.return_value = True
        with patch.object(handlers.threading, "Thread") as thread:
            handlers.handle_toggle(state)
        thread.assert_not_called()
        self.assertFalse(state.is_running)
        self.assertTrue(state.stop_event.is_set())

    def test_auto_lernen_verwendet_den_sequenzordner_fuer_beide_pruefungen(self):
        state = AutoClickerState()
        state.active_sequence = Sequence("farm")
        item = ItemProfile(name="Bogen", template="bogen.png")
        config = ItemScanConfig(name="Beutel", items=[item], owner_sequence="farm")
        image = Mock(size=(10, 10))
        slot = ItemSlot("Slot", (0, 0, 10, 10), (5, 5))
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "sequences/farm/templates"
            with patch.object(imaging, "OPENCV_AVAILABLE", True), \
                    patch("autoclicker.persistence.active_templates_dir", return_value=folder), \
                    patch("autoclicker.editors.item_editor.markers._prepare_learning_image",
                          return_value=(image, [], False)), \
                    patch("autoclicker.editors.item_editor.markers._find_matching_existing_item",
                          return_value="Bogen") as search, \
                    patch("autoclicker.editors.item_editor.markers._item_has_compatible_template",
                          return_value=True) as size:
                item_scan._learn_unknown_slot_item(state, slot, image, False, config)
            search.assert_called_once_with(image, [("Bogen", item)],
                                          state.config.scan_min_confidence, folder)
            size.assert_called_once_with(item, image, folder)
            image.save.assert_not_called()
            self.assertEqual([it.name for it in config.items], ["Bogen"])

    def test_neuer_befehl_bleibt_waehrend_des_lesens_erhalten(self):
        from autoclicker import mailbox
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(mailbox, "COMMAND_PATH", Path(temp) / "briefkasten.json"):
            mailbox.send_command("start")
            read_fn = Path.read_text

            def with_new_command(path, *args, **kwargs):
                text = read_fn(path, *args, **kwargs)
                mailbox.send_command("stop")
                return text

            with patch.object(Path, "read_text", with_new_command):
                self.assertEqual(mailbox.fetch_command()["command"], "start")
            self.assertEqual(mailbox.fetch_command()["command"], "stop")
            self.assertIsNone(mailbox.fetch_command())

    def test_loader_lehnt_falsche_json_strukturen_kontrolliert_ab(self):
        import json
        from autoclicker.persistence import load_sequence_file
        for data in ([1], {"name": "Defekt", "loop_phases": [None]},
                      {"name": "Defekt", "init_steps": [None]},
                      {"name": "Defekt", "loop_phases": {}},
                      {"name": "Defekt", "end_steps": "kein Array"}):
            with self.subTest(data=data), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / "sequence.json"
                path.write_text(json.dumps(data), encoding="utf-8")
                self.assertIsNone(load_sequence_file(path))

    def test_stopp_im_mikrodelay_verhindert_jede_eingabe(self):
        for kind, arguments in (("click", (10, 20)), ("key", ("a",))):
            with self.subTest(kind=kind):
                state = AutoClickerState()
                with patch.object(actions, "_humanize_delay",
                                  side_effect=lambda s: s.stop_event.set()), \
                        patch.object(actions, "_humanize_check_break"), \
                        patch.object(actions, "_wait_for_target_window", return_value=True), \
                        patch.object(actions, "send_" + kind, return_value=True) as send_fn:
                    self.assertFalse(getattr(actions, "safe_" + kind)(state, *arguments))
                send_fn.assert_not_called()

    def test_pause_sperrt_auch_einen_klick_ohne_wartezeit(self):
        state = AutoClickerState()
        state.pause_event.set()
        arrived = threading.Event()
        original = actions.wait_while_paused

        def waiting(s, text):
            arrived.set()
            return original(s, text)

        with patch.object(steps, "check_failsafe", return_value=False), \
                patch.object(steps, "print_step_detail"), \
                patch.object(steps.status, "write_status"), \
                patch.object(actions, "wait_while_paused", side_effect=waiting), \
                patch.object(actions, "send_click", return_value=True) as send_fn:
            t = threading.Thread(target=steps.execute_step, args=(
                state, SequenceStep(point_id=1, delay_before=0), 1, 1, "INIT"))
            t.start()
            try:
                self.assertTrue(arrived.wait(1), "Keine Pausenprüfung vor der Eingabe")
                send_fn.assert_not_called()
            finally:
                state.pause_event.clear()
                t.join(2)
            self.assertFalse(t.is_alive())
            send_fn.assert_called_once()

    def test_pause_in_der_bewegungspause_holt_den_klick_danach_nach(self):
        # Pausiert wird genau zwischen Hinsetzen und Drücken: der Klick geht
        # dort nicht raus (das Backend fragt `allowed`), sondern nach der Pause
        # — und genau einmal. Ein Stopp an derselben Stelle verweigert ihn.
        state = AutoClickerState()
        sent = []

        def backend(x, y, move, post, allowed=None):
            if not sent:
                sent.append("abgewiesen")
                state.pause_event.set()
                threading.Timer(0.15, state.pause_event.clear).start()
                return bool(allowed and allowed())
            sent.append("geklickt")
            return True

        with patch.object(actions, "_humanize_check_break"),                 patch.object(actions, "_wait_for_target_window", return_value=True),                 patch.object(actions, "send_click", side_effect=backend):
            self.assertTrue(actions.safe_click(state, 10, 20))
        self.assertEqual(["abgewiesen", "geklickt"], sent)

        state = AutoClickerState()

        def stopping(x, y, move, post, allowed=None):
            state.stop_event.set()
            return bool(allowed and allowed())

        with patch.object(actions, "_humanize_check_break"),                 patch.object(actions, "_wait_for_target_window", return_value=True),                 patch.object(actions, "send_click", side_effect=stopping) as send_fn:
            self.assertFalse(actions.safe_click(state, 10, 20))
        self.assertTrue(actions.input_refused(state))
        send_fn.assert_called_once()

    def test_fokus_wird_nach_humanize_pause_erneut_geprueft(self):
        state = AutoClickerState()
        state.config.window_focus_check = True
        state.config.window_focus_title = "Spiel"
        state.config.window_focus_action = "stop"
        focus = {"active": True}
        with patch.object(actions, "is_target_window_active",
                          side_effect=lambda _title: focus["active"]), \
                patch.object(actions, "get_foreground_window_title", return_value="Editor"), \
                patch.object(actions, "_humanize_check_break",
                             side_effect=lambda _s: focus.update(active=False)), \
                patch.object(actions, "send_click", return_value=True) as send_fn:
            self.assertFalse(actions.safe_click(state, 10, 20))
        send_fn.assert_not_called()

    def test_boss_und_icon_klicken_nur_einen_existierenden_punkt(self):
        from autoclicker.persistence import resolve_click_references
        for kind in ("boss", "icon"):
            with self.subTest(kind=kind):
                state = AutoClickerState()
                state.active_sequence = Sequence("Test")
                boss = BossProfile(name="Boss", action="click", action_point_id=7)
                icon = IconScanConfig(name="Icon", action="click", action_point_id=7)
                state.boss_scans["B"] = BossScanConfig(name="B", bosses=[boss])
                state.icon_scans["I"] = icon

                def execute():
                    if kind == "boss":
                        return boss_detection._execute_boss_action(
                            state, boss, 1, 1, "INIT", False)
                    return steps._execute_icon_scan_step(
                        state, SequenceStep(icon_scan="I"), 1, 1, "INIT")

                with patch.object(steps, "execute_icon_scan", return_value=True), \
                        patch.object(boss_detection, "safe_click", return_value=True) as click_fn:
                    resolve_click_references(state)
                    execute()
                    click_fn.assert_not_called()
                    # Auch (0, 0) kann ein gültiger Punkt sein: die ID entscheidet.
                    state.active_sequence.points = [ClickPoint(0, 0, "Ziel", 7)]
                    resolve_click_references(state)
                    execute()
                    self.assertEqual(click_fn.call_args.args[1:3], (0, 0))
                    self.assertEqual(click_fn.call_count, 1)

    def test_worker_fehler_raeumt_lauf_und_log_auf(self):
        state = AutoClickerState()
        state.is_running = True
        session_log = Mock()
        seq = Sequence("Test", init_steps=[SequenceStep(wait_only=True)])
        with patch.object(worker, "_prepare_worker_state", return_value=seq), \
                patch("autoclicker.session_log.start_session_log", return_value=session_log), \
                patch.object(worker, "_run_main_loop", side_effect=RuntimeError("Schritt kaputt")), \
                patch.object(worker, "set_console_title"), \
                patch.object(worker.status, "write_status"), \
                patch.object(worker.status, "finish_run") as end:
            try:
                worker.sequence_worker(state)
            except RuntimeError:
                pass
        self.assertFalse(state.is_running)
        self.assertTrue(state.stop_event.is_set())
        self.assertIsNone(state.session_log)
        session_log.close.assert_called_once()
        self.assertIn("Fehler", end.call_args.args[1])

    def test_zyklen_vor_einem_neustart_zaehlen_in_der_zusammenfassung_mit(self):
        """Neustart faengt bei Zyklus 1 an — die Statistik vergisst die davor nicht.

        `_run_main_loop` setzte `cycle_count` bei jedem Anlauf auf 0 und gab am
        Ende nur den letzten Stand zurueck: nach einem Neustart im zweiten
        Zyklus stand in der Zusammenfassung „Zyklen: 2", gelaufen waren vier.
        Die Grenze `total_cycles` gilt weiter je Anlauf (das ist der Neustart).
        """
        from autoclicker.models import LoopPhase
        state = AutoClickerState()
        seq = Sequence("Test", loop_phases=[LoopPhase(name="A", steps=[
            SequenceStep(wait_only=True, delay_before=0)])], total_cycles=2)
        calls = []

        def step_fn(st, step, num, total, phase):
            calls.append(phase)
            if len(calls) == 2:          # im zweiten Zyklus: Neustart
                st.restart_event.set()
                return False
            return True

        with patch.object(worker, "execute_step", step_fn), \
                patch.object(worker, "set_console_title"), \
                patch.object(worker.status, "write_status"):
            cycles = worker._run_main_loop(state, seq, {}, threading.Lock(), False)

        # Anlauf 1: Zyklus 1 ok, Zyklus 2 -> Neustart. Anlauf 2: Zyklus 1 und 2.
        self.assertEqual(len(calls), 4)
        self.assertEqual(state.restarts, 1)
        self.assertEqual(cycles, 4, "beide Anlaeufe zaehlen")

    def test_block_skip_during_delay_prevents_the_action(self):
        """Ein Live-Block-Skip darf nach der Wartezeit nicht doch noch klicken."""
        state = AutoClickerState()
        step = SequenceStep(x=10, y=20, delay_before=0.5, name="letzter Klick")

        def skip_while_waiting(*_args, **_kwargs):
            state.skip_step_event.set()
            return True

        with patch.object(steps, "check_failsafe", return_value=False), \
                patch.object(steps, "print_step_detail"), \
                patch.object(steps, "wait_with_pause_skip",
                             side_effect=skip_while_waiting), \
                patch.object(steps, "_execute_click") as click_fn:
            self.assertTrue(steps.execute_step(state, step, 1, 1, "Ablauf"))

        click_fn.assert_not_called()
        self.assertFalse(state.skip_step_event.is_set())

    @unittest.skipUnless(imaging.PILLOW_AVAILABLE, "Pillow fehlt")
    def test_sparse_color_markers_between_sampled_pixels_are_found(self):
        """Das schnelle 2er-Raster darf seltene Marker nicht verschlucken."""
        from PIL import Image

        image = Image.new("RGB", (5, 5), (0, 0, 0))
        marker = (105, 130, 80)
        # Beide Treffer liegen ausserhalb von [::2, ::2]. Genau diese Lage trat
        # bei zwei gelernten Markern von Item 7 auf.
        image.putpixel((1, 1), marker)
        image.putpixel((3, 3), marker)

        self.assertTrue(imaging.find_color_in_image(
            image, marker, 0, pixel_step=2, min_pixels=2))
        with patch.object(imaging, "NUMPY_AVAILABLE", False):
            self.assertTrue(imaging.find_color_in_image(
                image, marker, 0, pixel_step=2, min_pixels=2))

    def test_failed_input_is_not_logged_as_success(self):
        state = AutoClickerState()
        common = (
            patch.object(actions, "_wait_for_target_window", return_value=True),
            patch.object(actions, "_humanize_check_break"),
            patch.object(actions, "_humanize_delay"),
            patch.object(actions, "_humanize_jitter", side_effect=lambda x, y, _s: (x, y)),
        )

        with common[0], common[1], common[2], common[3], \
                patch.object(actions, "send_click", return_value=False), \
                patch.object(actions, "log_event") as log:
            self.assertFalse(actions.safe_click(state, 10, 20, "test"))
            log.assert_not_called()

        with patch.object(actions, "_wait_for_target_window", return_value=True), \
                patch.object(actions, "_humanize_check_break"), \
                patch.object(actions, "_humanize_delay"), \
                patch.object(actions, "send_key", return_value=False), \
                patch.object(actions, "log_event") as log:
            self.assertFalse(actions.safe_key(state, "a", "test"))
            log.assert_not_called()

    def test_template_path_stays_below_template_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "templates"
            root.mkdir()
            with patch.object(imaging, "TEMPLATES_DIR", str(root)):
                self.assertIsNone(imaging._template_path("../secret.png"))
                self.assertIsNone(imaging._template_path(str(Path(directory) / "x.png")))
                safe = imaging._template_path("nested/item.png")
            self.assertEqual(Path(safe), (root / "nested/item.png").resolve())

    def test_easyocr_cache_is_keyed_by_languages(self):
        created = []

        class FakeEasyOCR:
            @staticmethod
            def Reader(languages, **kwargs):
                reader = object()
                created.append((tuple(languages), reader))
                return reader

        with patch.object(ocr, "_easyocr_mod", FakeEasyOCR), \
                patch.object(ocr, "_cuda_available", return_value=False):
            ocr._easyocr_readers.clear()
            english_1 = ocr._get_easyocr_reader(["en"])
            english_2 = ocr._get_easyocr_reader(["en"])
            german = ocr._get_easyocr_reader(["de"])

        self.assertIs(english_1, english_2)
        self.assertIsNot(english_1, german)
        self.assertEqual([entry[0] for entry in created], [("en",), ("de",)])

    def test_eine_unmoegliche_startzeit_haelt_den_lauf_nicht_an(self):
        """Projektanalyse 23.11.2026: „25:99" aus einer Datei — der Worker wartete
        „auf den Zeitplan" ohne Zielzeit und ohne Meldung, für immer."""
        import contextlib
        import io
        import json
        from datetime import datetime
        from autoclicker.models import ClickPoint, LoopPhase
        from autoclicker.persistence import load_sequence_file, save_sequence_file
        from autoclicker.utils import clock_time

        self.assertEqual("09:05", clock_time("9:05"))
        for bad in ("25:99", "12:60", "24:00", "12", "ab:cd", "", None):
            self.assertIsNone(clock_time(bad), bad)

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "zeit" / "sequence.json"
            save_sequence_file(Sequence(name="Zeit", loop_phases=[LoopPhase(
                name="Nacht", steps=[SequenceStep(point_id=1)], scheduled_start="12:30")],
                points=[ClickPoint(id=1, x=1, y=1)]), path)
            data = json.loads(path.read_text(encoding="utf-8"))
            data["loop_phases"][0]["scheduled_start"] = "25:99"
            path.write_text(json.dumps(data), encoding="utf-8")
            loaded = io.StringIO()
            with contextlib.redirect_stdout(loaded):
                seq = load_sequence_file(str(path))
        self.assertIn("25:99", loaded.getvalue(), "das Laden sagt nichts zur ungültigen Zeit")
        self.assertIsNone(worker._next_schedule(seq, datetime.now()))

        state = AutoClickerState()
        said = io.StringIO()
        finished = []
        with contextlib.redirect_stdout(said):
            runner = threading.Thread(target=lambda: finished.append(
                worker._wait_for_schedule(state, seq, {}, threading.Lock())), daemon=True)
            runner.start()
            runner.join(2.0)
        state.stop_event.set()
        self.assertEqual([False], finished, "der Lauf wartet auf eine Uhrzeit, die es nicht gibt")
        self.assertIn("'Nacht' (25:99)", said.getvalue())

        seq.loop_phases[0].scheduled_start = "12:30"
        self.assertIsNotNone(worker._next_schedule(seq, datetime.now()))

    def test_tesseract_bekommt_die_sprache_als_lang(self):
        """Die Sprache geht als `lang` an pytesseract, nicht unter erfundenem Namen.

        Der Fake hat die Signatur des echten `image_to_data` (ohne `**kwargs`):
        ein falsches Schluesselwort scheitert hier mit TypeError, so wie es
        in der echten Bibliothek scheitern wuerde.
        """
        received = {}

        class FakePytesseract:
            class Output:
                DICT = "dict"

            @staticmethod
            def image_to_data(image, lang=None, config="", nice=0,
                              output_type="string", timeout=0,
                              pandas_config=None):
                received["lang"] = lang
                received["output_type"] = output_type
                return {"text": ["", " Drache "], "conf": ["-1", "90"]}

            @staticmethod
            def get_languages(config=""):
                return ["eng", "osd"]

        # **Tesseract spricht „eng"/„deu", nicht „en"/„de"** (Projektanalyse
        # 23.11.2026: an Tesseract ging „en" bzw. „en+de"). Hier stand
        # `"de+en"` als erwarteter Wert — der Test schrieb den Fehler fest.
        ocr._reported_missing.clear()
        with patch.object(ocr, "_pytesseract_mod", FakePytesseract),                 self.assertLogs("autoclicker", level="WARNING") as logged:
            matches = ocr._read_tesseract(Mock(), ["de", "en"], 0.3)
            self.assertEqual("deu+eng", received["lang"])
            ocr._read_tesseract(Mock(), None, 0.3)
            self.assertEqual("eng", received["lang"])
            ocr._read_tesseract(Mock(), ["en"], 0.3)
            self.assertEqual("eng", received["lang"])
            ocr._read_tesseract(Mock(), ["chi_tra"], 0.3)
            self.assertEqual("chi_tra", received["lang"])
        # Fehlende Sprachdaten werden mit Namen gemeldet — einmal, nicht je Aufruf.
        missing = [line for line in logged.output if "deu" in line]
        self.assertEqual(1, len(missing), logged.output)
        self.assertIn("tesseract-ocr-deu", missing[0])
        self.assertEqual(["en", "de"], ocr.language_codes("easyocr", ["eng", "deu"]))

        self.assertEqual([("Drache", 0.9)], matches)
        self.assertEqual("dict", received["output_type"])

    def test_immediate_modus_nimmt_das_fenster_nur_nach_einem_klick_neu_auf(self):
        """Ein Durchgang, viele Slots, EINE Aufnahme — bis geklickt wird.

        Der Immediate-Modus ruft `execute_item_scan` je Slot; ohne die Session
        hiess das bei 45 Slots 45 `PrintWindow`-Aufnahmen und 45-mal Maus parken.
        Frisch sein muss das Bild nur NACH einem Klick (das Spiel rueckt auf,
        die Maus steht auf dem Item) — davor sind es dieselben Pixel.
        """
        state = AutoClickerState()
        state.config.scan_click_immediate = True
        state.config.scan_slot_delay = 0
        state.config.scan_park_mouse = True
        rect = (100, 100, 400, 400)
        slots = [ItemSlot(f"S{i}", (110 + i * 10, 110, 118 + i * 10, 118), (5, 5))
                 for i in range(1, 5)]
        item = ItemProfile(name="Kohle", marker_colors=[(1, 2, 3)])
        state.item_scans["inv"] = ItemScanConfig(
            name="inv", slots=slots, items=[item], capture_window_title="Spiel",
            capture_window_rect=rect, owner_sequence="farm")
        captures, parked, clicked = [], [], []

        def capture(_hwnd):
            captures.append(1)
            return Mock(size=(300, 300)), rect, ""

        def crop(_image, region, _origin):
            return {"region": region}

        def match(profile, img, *args, return_score=False, **kwargs):
            # Slot 2 traegt das Item — die anderen sind leer.
            fits = img["region"][0] == slots[1].scan_region[0]
            return (fits, 1.0 if fits else 0.0) if return_score else fits

        step = SequenceStep(x=0, y=0, delay_before=0, name="S", item_scan="inv")
        with patch.object(item_scan, "resolve_window", return_value=("Spiel", rect, 42)), \
                patch.object(item_scan, "take_consistent_window_screenshot", capture), \
                patch.object(item_scan, "crop_screen_region", crop), \
                patch.object(item_scan, "_park_mouse_for_scan",
                             lambda pos: parked.append(pos)), \
                patch.object(item_scan, "_check_profile_match", match), \
                patch.object(steps, "check_failsafe", return_value=False), \
                patch.object(steps, "_click_scan_result",
                             lambda st, pos, it, prio, dbg: clicked.append(it.name) or True):
            self.assertTrue(steps.execute_step(state, step, 1, 1, "T"))

        self.assertEqual(clicked, ["Kohle"])
        # Slot 1 und 2 auf der ersten Aufnahme, nach dem Klick eine zweite fuer 3 und 4.
        self.assertEqual(len(captures), 2, "einmal vor dem Klick, einmal danach")
        self.assertEqual(len(parked), 2, "geparkt wird beim Start und nach dem Klick")

    def test_ohne_session_nimmt_jeder_aufruf_selbst_auf(self):
        """Der normale Pfad (ein Aufruf fuer alle Slots) bleibt, wie er war."""
        state = AutoClickerState()
        state.config.scan_slot_delay = 0
        rect = (100, 100, 400, 400)
        slots = [ItemSlot(f"S{i}", (110, 110, 118, 118), (5, 5)) for i in range(3)]
        state.item_scans["inv"] = ItemScanConfig(
            name="inv", slots=slots, items=[ItemProfile(name="K", marker_colors=[(1, 2, 3)])],
            capture_window_title="Spiel", capture_window_rect=rect, owner_sequence="farm")
        captures = []

        def capture(_hwnd):
            captures.append(1)
            return Mock(size=(300, 300)), rect, ""

        with patch.object(item_scan, "resolve_window", return_value=("Spiel", rect, 42)), \
                patch.object(item_scan, "take_consistent_window_screenshot", capture), \
                patch.object(item_scan, "crop_screen_region", return_value=object()), \
                patch.object(item_scan, "_park_mouse_for_scan"), \
                patch.object(item_scan, "_check_profile_match", return_value=(False, 0.0)):
            item_scan.execute_item_scan(state, "inv", SCAN_MODE_EVERY)
            item_scan.execute_item_scan(state, "inv", SCAN_MODE_EVERY)
        self.assertEqual(len(captures), 2, "je Aufruf eine Aufnahme, drei Slots teilen sie")

    def test_item_scan_chooses_highest_quality_match(self):
        state = AutoClickerState()
        state.config.scan_slot_delay = 0
        slot = ItemSlot("Slot", (0, 0, 10, 10), (5, 5))
        low = ItemProfile(name="Niedrig", template="low.png")
        high = ItemProfile(name="Hoch", template="high.png")
        state.item_scans["Test"] = ItemScanConfig(
            name="Test", slots=[slot], items=[low, high])

        def score(profile, *args, return_score=False, **kwargs):
            value = 0.91 if profile.name == "Hoch" else 0.82
            return (True, value) if return_score else True

        with patch.object(item_scan, "take_screenshot", return_value=object()), \
                patch.object(item_scan, "_park_mouse_for_scan"), \
                patch.object(item_scan, "_check_profile_match", side_effect=score):
            result = item_scan.execute_item_scan(state, "Test", SCAN_MODE_EVERY)

        self.assertEqual(result[0][1].name, "Hoch")

    def test_auto_learn_publishes_only_complete_item(self):
        state = AutoClickerState()
        slot = ItemSlot("Slot", (0, 0, 10, 10), (5, 5))
        config = ItemScanConfig(name="Beutel", owner_sequence="farm")

        class LearningImage:
            size = (10, 10)

            def save(self, _path):
                with state.lock:
                    published = list(config.items)
                    self.assert_complete = bool(
                        published and published[0].template)

        image = LearningImage()
        image.assert_complete = False
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(imaging, "OPENCV_AVAILABLE", True), \
                patch("autoclicker.editors.item_editor.markers._prepare_learning_image",
                      return_value=(image, [], False)), \
                patch("autoclicker.editors.item_editor.markers._find_matching_existing_item",
                      return_value=None), \
                patch("autoclicker.persistence.active_templates_dir",
                      return_value=Path(directory)), \
                patch("autoclicker.persistence.save_item_scan"):
            item_scan._learn_unknown_slot_item(state, slot, object(), False, config)

        self.assertTrue(image.assert_complete)
        self.assertEqual(config.items[0].name, "Auto Slot")
        self.assertEqual(config.items[0].template, "auto_slot.png")

    def test_auto_lernen_ueberschreibt_keine_vorlage_eines_umbenannten_items(self):
        """Ein freier NAME ist noch keine freie DATEI.

        An einem echten Lauf gemessen: „Auto Slot 19 2" wurde im Studio zu
        „Überlegener Edelstein" umbenannt und behielt seine Vorlage
        `auto_slot_19_2.png`. Der Name „Auto Slot 19 2" war damit wieder frei,
        das nächste Auto-Lernen in Slot 19 nahm ihn — und schrieb seine Vorlage
        (eine Truhe) über die des eingeschalteten Edelsteins. Danach zeigten
        beide Items auf dieselbe Datei, und der Edelstein stand als Truhe da.
        """
        state = AutoClickerState()
        state.active_sequence = Sequence("farm")
        gem = ItemProfile(name="Überlegener Edelstein", template="auto_slot_19_2.png")
        scan = ItemScanConfig(name="Raid", owner_sequence="farm", items=[
            ItemProfile(name="Auto Slot 19", template="auto_slot_19.png", enabled=False),
            gem,
        ])
        slot = ItemSlot("Slot 19", (0, 0, 62, 57), (31, 28))
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / "auto_slot_19.png").write_bytes(b"alt")
            (folder / "auto_slot_19_2.png").write_bytes(b"edelstein")
            image = Mock(size=(62, 57))
            image.save.side_effect = lambda path: Path(path).write_bytes(b"truhe")
            with patch.object(imaging, "OPENCV_AVAILABLE", True), \
                    patch("autoclicker.editors.item_editor.markers._prepare_learning_image",
                          return_value=(image, [], False)), \
                    patch("autoclicker.editors.item_editor.markers._find_matching_existing_item",
                          return_value=None), \
                    patch("autoclicker.persistence.active_templates_dir",
                          return_value=folder), \
                    patch("autoclicker.persistence.save_item_scan"):
                item_scan._learn_unknown_slot_item(state, slot, image, False, scan)

            learned = scan.items[-1]
            self.assertEqual(learned.name, "Auto Slot 19 2")
            self.assertNotEqual(learned.template, "auto_slot_19_2.png",
                                "die Datei gehört schon dem umbenannten Item")
            self.assertEqual((folder / "auto_slot_19_2.png").read_bytes(), b"edelstein")
            self.assertEqual((folder / learned.template).read_bytes(), b"truhe")
            self.assertEqual(gem.template, "auto_slot_19_2.png")

    def test_auto_lernen_schreibt_in_den_laufenden_scan_nicht_in_die_arbeitsansicht(self):
        """Zwei Item-Scans in einer Sequenz: gelernt wird in dem, der LAEUFT.

        `state.scan_items` ist nur die Konsolen-Ansicht auf `active_item_scan`
        (hier: Scan A). Laeuft Scan B mit `learn_unknown`, landete das Item vorher
        in A — und wurde gegen die Items von A dedupliziert. Dazu gehoert: das
        gelernte Item ist GEPARKT (enabled=False), also wird es im naechsten
        Zyklus nicht geklickt, und gespeichert wird der laufende Scan.
        """
        from autoclicker.persistence.item_scans import bind_item_scan_context
        state = AutoClickerState()
        state.active_sequence = Sequence("farm")
        scan_a = ItemScanConfig(name="A", items=[ItemProfile(name="Bogen", template="b.png")],
                                owner_sequence="farm")
        scan_b = ItemScanConfig(name="B", owner_sequence="farm")
        state.item_scans = {"A": scan_a, "B": scan_b}
        bind_item_scan_context(state, "A")
        slot = ItemSlot("Slot 3", (0, 0, 10, 10), (5, 5))
        image = Mock(size=(10, 10))
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(imaging, "OPENCV_AVAILABLE", True), \
                patch("autoclicker.editors.item_editor.markers._prepare_learning_image",
                      return_value=(image, [(1, 2, 3)], False)), \
                patch("autoclicker.editors.item_editor.markers._find_matching_existing_item",
                      return_value=None) as search, \
                patch("autoclicker.persistence.active_templates_dir",
                      return_value=Path(directory)), \
                patch("autoclicker.persistence.save_item_scan") as save:
            item_scan._learn_unknown_slot_item(state, slot, image, False, scan_b)

        # Dedup gegen die Items des LAUFENDEN Scans (B ist leer), nicht gegen A.
        self.assertEqual(search.call_args[0][1], [])
        self.assertEqual([it.name for it in scan_a.items], ["Bogen"])
        self.assertEqual([it.name for it in scan_b.items], ["Auto Slot 3"])
        self.assertFalse(scan_b.items[0].enabled, "gelernt heisst geparkt, nicht geklickt")
        self.assertEqual(scan_b.items[0].category, "Auto")
        save.assert_called_once_with(scan_b, if_unchanged=True)
        # Die Konsolen-Ansicht zeigt weiter auf A und bleibt unberuehrt.
        self.assertEqual(list(state.scan_items), ["Bogen"])

    def test_auto_lernen_bewahrt_neuere_studio_aenderungen_und_loeschungen(self):
        from autoclicker.persistence import save_item_scan, load_item_scan_file, sequence_file
        self._in_sandbox()
        path = sequence_file("farm").parent / "item_scans/inv.json"
        output = io.StringIO()
        with redirect_stdout(output):
            scan = ItemScanConfig("inv", items=[ItemProfile("Bogen")], owner_sequence="farm")
            self.assertTrue(save_item_scan(scan))
            learner = load_item_scan_file(path)
            # Jeder eigene Schreibvorgang muss den Vergleichsstand nachziehen.
            for name in ("Auto 1", "Auto 2"):
                learner.items.append(ItemProfile(name, enabled=False))
                self.assertTrue(item_scan._save_learned(learner))
                self.assertEqual(learner.source_digest, load_item_scan_file(path).source_digest)
            studio = load_item_scan_file(path)
            studio.items[0].enabled = False
            self.assertTrue(save_item_scan(studio))
            previous = path.read_bytes()
            learner.items.append(ItemProfile("Auto 3", enabled=False))
            self.assertFalse(item_scan._save_learned(learner))
            self.assertEqual(path.read_bytes(), previous)
            self.assertFalse(load_item_scan_file(path).items[0].enabled)
            path.unlink()
            self.assertFalse(item_scan._save_learned(studio))
            self.assertFalse(path.exists())
        self.assertIn("neu laden", output.getvalue())

    def test_auto_lernen_nimmt_beim_schreibfehler_item_und_variante_zurueck(self):
        self._in_sandbox()
        state = AutoClickerState()
        state.active_sequence = Sequence("farm")
        state.active_item_scan = "inv"
        known = ItemProfile("Bogen", enabled=False, template="bogen.png")
        scan = ItemScanConfig("inv", items=[known], owner_sequence="farm")
        folder = Path("vorlagen")
        image = Mock(size=(10, 10))
        image.save.side_effect = lambda path: path.write_bytes(b"Vorlage")
        slot = ItemSlot("S", (0, 0, 10, 10), (5, 5))
        output = io.StringIO()
        with redirect_stdout(output), patch.object(imaging, "OPENCV_AVAILABLE", True), \
                patch("autoclicker.editors.item_editor.markers._prepare_learning_image",
                      return_value=(image, [], False)), \
                patch.object(item_scan, "_learn_against_known", return_value=(False, None)), \
                patch("autoclicker.persistence.active_templates_dir", return_value=folder), \
                patch("autoclicker.persistence.save_item_scan", return_value=False):
            item_scan._learn_unknown_slot_item(state, slot, image, False, scan)
            item_scan._add_learned_variant(state, scan, known, image, image, folder)
        self.assertEqual(scan.items, [known])
        self.assertEqual(state.scan_items, {})
        self.assertFalse(known.template_variants)
        self.assertEqual(list(folder.iterdir()), [])
        self.assertEqual(output.getvalue().count("konnte nicht gespeichert werden"), 2)
        self.assertNotIn("[AUTO-LERNEN]", output.getvalue())

    def test_auto_lernen_haelt_die_arbeitsansicht_desselben_scans_aktuell(self):
        """Zeigt die Konsolen-Ansicht auf den laufenden Scan, sieht sie das Item.

        Sonst schriebe ihr naechstes `done` (flush_item_scan_context ersetzt
        cfg.items durch die Ansicht) die Liste OHNE das gelernte Item zurueck.
        """
        from autoclicker.persistence.item_scans import (
            bind_item_scan_context, flush_item_scan_context)
        state = AutoClickerState()
        state.active_sequence = Sequence("farm")
        scan = ItemScanConfig(name="A", owner_sequence="farm")
        state.item_scans = {"A": scan}
        bind_item_scan_context(state, "A")
        slot = ItemSlot("Slot 1", (0, 0, 10, 10), (5, 5))
        image = Mock(size=(10, 10))
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(imaging, "OPENCV_AVAILABLE", True), \
                patch("autoclicker.editors.item_editor.markers._prepare_learning_image",
                      return_value=(image, [], False)), \
                patch("autoclicker.editors.item_editor.markers._find_matching_existing_item",
                      return_value=None), \
                patch("autoclicker.persistence.active_templates_dir",
                      return_value=Path(directory)), \
                patch("autoclicker.persistence.save_item_scan"):
            item_scan._learn_unknown_slot_item(state, slot, image, False, scan)

        self.assertIn("Auto Slot 1", state.scan_items)
        flush_item_scan_context(state)
        self.assertEqual([it.name for it in scan.items], ["Auto Slot 1"])

    def _learn_size_variant(self, known_item):
        """Ein Slot in neuer Groesse, den die Dedup-Pruefung nur skaliert erkennt."""
        state = AutoClickerState()
        state.active_sequence = Sequence("farm")
        scan = ItemScanConfig(name="Beutel", items=[known_item], owner_sequence="farm")
        slot = ItemSlot("Slot 7", (0, 0, 62, 57), (31, 28))
        image = Mock(size=(62, 57))
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(imaging, "OPENCV_AVAILABLE", True), \
                patch("autoclicker.editors.item_editor.markers._prepare_learning_image",
                      return_value=(image, [(1, 2, 3)], False)), \
                patch("autoclicker.editors.item_editor.markers._find_matching_existing_item",
                      return_value=known_item.name), \
                patch("autoclicker.editors.item_editor.markers._item_has_compatible_template",
                      return_value=False), \
                patch("autoclicker.persistence.active_templates_dir",
                      return_value=Path(directory)), \
                patch("autoclicker.persistence.save_item_scan"):
            item_scan._learn_unknown_slot_item(state, slot, image, False, scan)
        return scan

    def test_auto_lernen_haengt_keine_variante_an_ein_eingeschaltetes_item(self):
        """Nur skaliert erkannt = ungeprueft. An ein Item, das geklickt wird, darf
        das nicht — sonst klickt der naechste Zyklus eine Vorlage, die niemand
        angesehen hat. Sie wird ein eigenes, geparktes Item."""
        bow = ItemProfile(name="Bogen", template="bogen_62x60.png")
        scan = self._learn_size_variant(bow)
        self.assertEqual(bow.template_variants, [], "das eingeschaltete Item bleibt, wie es war")
        self.assertTrue(bow.enabled)
        self.assertEqual([it.name for it in scan.items], ["Bogen", "Auto Slot 7"])
        learned = scan.items[1]
        self.assertFalse(learned.enabled, "gelernt heisst geparkt, auch als Variante")
        self.assertEqual(learned.category, "Auto")
        self.assertEqual([it.name for it in scan.items if it.enabled], ["Bogen"],
                         "Auto-Lernen aendert nie, was geklickt wird")

    def test_auto_lernen_haengt_die_variante_an_ein_geparktes_item(self):
        """Ein geparktes Item wird ohnehin erst nach dem Hinsehen eingeschaltet —
        dort darf die neue Groesse direkt dazu, statt ein Doppel anzulegen."""
        parked = ItemProfile(name="Auto Slot 1", template="auto_slot_1.png", enabled=False)
        scan = self._learn_size_variant(parked)
        self.assertEqual([it.name for it in scan.items], ["Auto Slot 1"])
        self.assertEqual(parked.template_variants, ["auto_slot_1_62x57.png"])
        self.assertFalse(parked.enabled)

    def test_geparkte_items_werden_im_scan_nicht_geklickt_aber_dedupliziert(self):
        """Der Scan sieht nur eingeschaltete Items; die Dedup-Liste alle."""
        state = AutoClickerState()
        state.config.scan_slot_delay = 0
        slot = ItemSlot("Slot", (0, 0, 10, 10), (5, 5))
        parked = ItemProfile(name="Auto Slot", template="auto_slot.png", enabled=False)
        config = ItemScanConfig(name="Test", slots=[slot], items=[parked],
                                learn_unknown=True, owner_sequence="farm")
        state.item_scans["Test"] = config
        seen = []
        with patch.object(item_scan, "take_screenshot", return_value=object()), \
                patch.object(item_scan, "_park_mouse_for_scan"), \
                patch.object(item_scan, "_check_profile_match",
                             side_effect=lambda profile, *a, **k: seen.append(profile.name) or (False, 0.0)), \
                patch.object(item_scan, "_learn_unknown_slot_item") as learn:
            result = item_scan.execute_item_scan(state, "Test", SCAN_MODE_EVERY)
        self.assertEqual(result, [])
        self.assertEqual(seen, [], "ein geparktes Item wird nicht verglichen")
        learn.assert_called_once()
        self.assertIs(learn.call_args[0][4], config, "gelernt wird in den laufenden Scan")

    def test_async_boss_failure_is_always_logged(self):
        state = AutoClickerState()
        step = SequenceStep(boss_scan="Test")
        with patch.object(boss_detection, "execute_boss_scan",
                          side_effect=RuntimeError("kaputt")), \
                patch.object(boss_detection, "check_failsafe", return_value=False), \
                patch.object(boss_detection, "wait_while_paused", return_value=True), \
                patch.object(boss_detection, "log_event") as log, \
                patch.object(boss_detection.logger, "exception") as exception:
            boss_detection._boss_async_thread(state, step, 1, 1, "LOOP")

        exception.assert_called_once()
        self.assertEqual(log.call_args.args[1], "boss_async_error")

    def _in_sandbox(self):
        """Temp-Ordner als Arbeitsverzeichnis — Sequenzen und `.run.json` landen dort."""
        cwd = Path.cwd()
        temp = tempfile.TemporaryDirectory()
        os.chdir(temp.name)
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.chdir, cwd)

    def test_konsolen_loader_laedt_die_scans_der_sequenz(self):
        # CTRL+ALT+L (und S/T ohne geladene Sequenz) setzte Sequenz und Punkte
        # von Hand: der Lauf hatte danach GAR keine Scans.
        from autoclicker.editors.sequence_editor import loader
        from autoclicker.persistence import save_item_scan, save_sequence_file, sequence_file
        self._in_sandbox()
        path = sequence_file("A")
        path.parent.mkdir(parents=True)
        save_sequence_file(Sequence("A", init_steps=[SequenceStep(item_scan="inv")]), path)
        state = AutoClickerState()
        with patch("sys.stdout"):
            save_item_scan(ItemScanConfig(name="inv", owner_sequence="A"))
            with patch.object(loader, "interactive_select", return_value=0):
                loader.run_sequence_loader(state)
        self.assertEqual(state.active_sequence.name, "A")
        self.assertEqual(list(state.item_scans), ["inv"])

    def _scan_state(self, immediate):
        state = AutoClickerState()
        state.config.scan_click_immediate = immediate
        state.config.scan_market_value_file = ""
        state.config.scan_slot_delay = state.config.scan_item_click_delay = 0
        state.item_scans["inv"] = ItemScanConfig("inv", slots=[
            ItemSlot("A", (0, 0, 8, 8), (4, 4)), ItemSlot("B", (20, 0, 28, 8), (24, 4))],
            items=[ItemProfile("Erstes", priority=5), ItemProfile("Zweites", priority=1)])
        return state

    def test_scan_fehler_ist_kein_leertreffer_fuer_else(self):
        from autoclicker.models import ElseConfig
        step = SequenceStep(item_scan="inv", else_config=ElseConfig(action="key", key="space"))
        for immediate in (False, True):
            for case in ("fehlt", "deaktiviert", "kein Fenster", "kein Bild", "leer"):
                with self.subTest(immediate=immediate, case=case):
                    state = self._scan_state(immediate)
                    if case == "fehlt":
                        state.item_scans.clear()
                    if case == "deaktiviert":
                        state.item_scans["inv"].slots.clear()
                    source = None if case == "kein Fenster" else (None, None)
                    image = None if case == "kein Bild" else Mock()
                    with patch.object(item_scan, "_park_mouse_for_scan"), \
                            patch.object(item_scan, "_window_source", return_value=source), \
                            patch.object(item_scan, "_scan_frame"), \
                            patch.object(item_scan, "_slot_image", return_value=image), \
                            patch.object(item_scan, "_best_item", return_value=None), \
                            patch.object(steps, "execute_else_action", return_value=True) as otherwise, \
                            patch("sys.stdout"):
                        self.assertTrue(steps._item_scan_step(state, step, 1, 1, "INIT", steps._ScanReport()))
                    self.assertEqual(otherwise.call_count, int(case == "leer"))

    def test_best_vergleicht_auch_mit_sofortklick_alle_slots(self):
        from autoclicker.models import SCAN_MODE_BEST
        step = SequenceStep(item_scan="inv", item_scan_mode=SCAN_MODE_BEST)
        for immediate in (False, True):
            state = self._scan_state(immediate)
            with self.subTest(immediate=immediate), patch.object(item_scan, "_park_mouse_for_scan"), \
                    patch.object(item_scan, "_scan_frame"), patch.object(item_scan, "_slot_image"), \
                    patch.object(item_scan, "_best_item", side_effect=state.item_scans["inv"].items), \
                    patch.object(actions, "send_click", return_value=True) as send, patch("sys.stdout"):
                self.assertTrue(steps._item_scan_step(state, step, 1, 1, "INIT", steps._ScanReport()))
                self.assertEqual([call.args[:2] for call in send.call_args_list], [(24, 4)])

    def test_block_skip_im_immediate_scan_gilt_dem_ganzen_block(self):
        # `execute_item_scan` verbrauchte den Skip selbst — im Immediate-Modus
        # fiel dadurch nur EIN Slot weg, der Rest wurde weiter geklickt.
        self._in_sandbox()
        state = AutoClickerState()
        state.is_running = True
        state.config.scan_click_immediate = True
        state.config.scan_item_click_delay = 0
        state.item_scans["inv"] = ItemScanConfig("inv", slots=[
            ItemSlot(f"S{i}", (i * 10, 0, i * 10 + 8, 8), (100 + i, 0)) for i in range(4)],
            items=[ItemProfile("Bogen", marker_colors=[(1, 2, 3)])])
        parks, clicks = [], []

        def park(*_args):
            parks.append(1)
            if len(parks) == 2:
                state.skip_step_event.set()      # beim Scan des zweiten Slots

        with patch.object(item_scan, "take_screenshot", return_value=Mock(size=(8, 8))), \
                patch.object(item_scan, "_park_mouse_for_scan", side_effect=park), \
                patch.object(item_scan, "_check_profile_match", return_value=(True, 1.0)), \
                patch.object(actions, "send_click",
                             side_effect=lambda x, y, *a: clicks.append((x, y)) or True), \
                patch.object(steps, "check_failsafe", return_value=False), \
                patch("sys.stdout"):
            result = steps.execute_step(
                state, SequenceStep(item_scan="inv", item_scan_mode=SCAN_MODE_EVERY),
                1, 1, "Loop")
        self.assertTrue(result)
        self.assertEqual(clicks, [(100, 0)])
        self.assertFalse(state.skip_step_event.is_set())

    def test_notbremse_greift_genau_beim_n_ten_timeout_in_folge(self):
        # Vor der Grenze gilt die gewöhnliche Timeout-Aktion (hier: Zyklus
        # überspringen, also KEIN Stopp); beim N-ten Timeout in Folge greift
        # die Notbremse mit ihrer eigenen Aktion.
        from autoclicker.config import CONSEC_EXIT, CONSEC_QUIT, CONSEC_STOP, TIMEOUT_SKIP_CYCLE
        from autoclicker.runtime.debug import GATE_STOP
        for action in (CONSEC_STOP, CONSEC_QUIT, CONSEC_EXIT):
            with self.subTest(action=action):
                state = AutoClickerState()
                state.config.pixel_max_consecutive_timeouts = 3
                state.config.pixel_consecutive_action = action
                state.config.pixel_timeout_action = TIMEOUT_SKIP_CYCLE
                step = SequenceStep(point_id=1)
                with patch.object(steps.os, "_exit", side_effect=SystemExit(1)) as exit_fn, \
                        patch.object(steps.time, "sleep"), patch("sys.stdout"):
                    for _ in range(2):
                        self.assertEqual(steps._handle_color_wait_timeout(
                            state, step, "LOOP", 1, 1, 5), GATE_STOP)
                        self.assertTrue(state.skip_cycle_event.is_set())
                        self.assertFalse(state.stop_event.is_set())
                        state.skip_cycle_event.clear()
                    if action == CONSEC_EXIT:
                        with self.assertRaises(SystemExit):
                            steps._handle_color_wait_timeout(state, step, "LOOP", 1, 1, 5)
                        exit_fn.assert_called_once_with(1)
                        continue
                    self.assertEqual(steps._handle_color_wait_timeout(
                        state, step, "LOOP", 1, 1, 5), GATE_STOP)
                exit_fn.assert_not_called()
                self.assertTrue(state.stop_event.is_set())
                self.assertEqual(state.quit_event.is_set(), action == CONSEC_QUIT)
                self.assertFalse(state.skip_cycle_event.is_set())
                self.assertEqual(state.consecutive_timeouts, 3)

    def test_klick_ohne_punkt_bleibt_auch_nach_dem_laden_aus(self):
        from autoclicker.persistence import load_sequence_file, save_sequence_file, sequence_file
        from autoclicker.models import WaitCondition
        self._in_sandbox()
        seq = Sequence("S", points=[ClickPoint(0, 0, "Ecke", 1)], init_steps=[
            SequenceStep(), SequenceStep(wait_condition=WaitCondition(point_id=1)),
            SequenceStep(wait_only=True), SequenceStep(point_id=1)])
        path = sequence_file(seq.name)
        path.parent.mkdir(parents=True)
        with patch("sys.stdout"), patch.object(steps, "check_failsafe", return_value=False), \
                patch.object(steps, "safe_click", return_value=True) as click:
            state = AutoClickerState()
            steps.execute_step(state, seq.init_steps[0], 1, 4, "INIT")
            click.assert_not_called()
            save_sequence_file(seq, path)
            loaded = load_sequence_file(path)
            self.assertEqual([step.unresolved for step in loaded.init_steps], [True, True, False, False])
            for number, step in enumerate(loaded.init_steps, 1):
                steps.execute_step(state, step, number, 4, "INIT")
        click.assert_called_once_with(state, 0, 0, label="Ecke")

    def test_fokusverlust_zwischen_mausbewegung_und_klick(self):
        for action in ("stop", "pause"):
            with self.subTest(action=action):
                state = AutoClickerState()
                state.config.window_focus_check = True
                state.config.window_focus_title = "Spiel"
                state.config.window_focus_action = action
                focus = Mock(return_value=True)
                approvals = []

                def move(x, y, delay, post, allowed):
                    focus.return_value = bool(approvals)
                    approvals.append(allowed())
                    focus.return_value = True
                    return approvals[-1]

                with patch.object(actions, "is_target_window_active", focus), \
                        patch.object(actions, "get_foreground_window_title", return_value="Editor"), \
                        patch.object(actions, "send_click", side_effect=move), patch("sys.stdout"):
                    sent = actions.safe_click(state, 20, 30)
                self.assertEqual(approvals, [False] if action == "stop" else [False, True])
                self.assertEqual(sent, action == "pause")
                self.assertEqual(state.stop_event.is_set(), action == "stop")
                self.assertEqual(state.total_clicks, int(sent))

    def test_klicklimit_sperrt_auch_bestaetigung_und_parallele_aktionen(self):
        state = AutoClickerState()
        state.config.click_max_total = 1
        item = ItemProfile("Bogen", confirm_delay=0)
        item.confirm_point = ClickPoint(5, 6, "Ja", 3)
        with patch.object(actions, "send_click", side_effect=[False, True, True]) as send, \
                patch("sys.stdout"):
            self.assertFalse(actions.safe_click(state, 1, 1))
            self.assertEqual(state.total_clicks, 0)
            self.assertFalse(item_scan._click_scan_result(state, (20, 30), item, 1, False))
            self.assertTrue(state.stop_event.is_set())
            self.assertFalse(actions.safe_click(state, 3, 4, "boss:X"))
        self.assertEqual([call.args[:2] for call in send.call_args_list], [(1, 1), (20, 30)])
        self.assertEqual((state.items_found, state.total_clicks), (1, 1))

    def test_klicklimit_stoppt_beim_erreichen_ohne_weiteren_klick(self):
        # click_max_total ist die letzte Sicherung gegen einen Lauf, der nicht
        # mehr aufhört: beim Erreichen der Grenze geht KEIN weiterer Klick raus,
        # auch nicht innerhalb derselben Mehrfach-Klick-Serie eines Blocks.
        for limit, expected_clicks, stopped in ((5, 2, True), (None, 3, False), (0, 0, True),
                                               (3, 0, True), (6, 3, True)):
            with self.subTest(limit=limit):
                state = AutoClickerState()
                state.config.click_per_point = 3
                state.config.click_max_total = limit
                state.total_clicks = 3
                with patch.object(steps, "check_failsafe", return_value=False), \
                        patch.object(actions, "send_click", return_value=True) as click, \
                        patch("sys.stdout"):
                    result = steps._execute_click(
                        state, SequenceStep(point_id=1, x=10, y=20), 1, 1, "LOOP")
                self.assertEqual(click.call_count, expected_clicks)
                self.assertEqual(state.total_clicks, 3 + expected_clicks)
                self.assertEqual(result, not stopped)
                self.assertEqual(state.stop_event.is_set(), stopped)

    def _humanize_state(self):
        state = AutoClickerState()
        cfg = state.config
        cfg.humanize_enabled = True
        cfg.humanize_break_interval_min = 1
        cfg.humanize_break_duration_min = 2
        cfg.humanize_break_duration_max = 2
        cfg.humanize_micro_delay_min = cfg.humanize_micro_delay_max = 0
        cfg.humanize_click_jitter = 0
        return state

    def test_humanize_pause_erst_nach_dem_intervall_und_nur_einmal(self):
        import time
        state = self._humanize_state()
        waited = []
        state.stop_event.wait = lambda timeout=None: waited.append(timeout) and False
        with patch.object(actions, "_wait_for_target_window", return_value=True), \
                patch.object(actions, "send_click", return_value=True) as send_fn, \
                patch("sys.stdout"):
            # Erster Klick setzt nur die Uhr, der zweite liegt im Intervall.
            for _ in range(2):
                self.assertTrue(actions.safe_click(state, 10, 20))
            self.assertEqual(waited, [])
            # Intervall abgelaufen: genau EINE Pause in der eingestellten Länge,
            # danach läuft die Uhr von vorn — der nächste Klick pausiert nicht.
            state.humanize_last_break = time.monotonic() - 61
            self.assertTrue(actions.safe_click(state, 10, 20))
            self.assertTrue(actions.safe_click(state, 10, 20))
        self.assertEqual(waited, [120])
        self.assertEqual(send_fn.call_count, 4)

    def test_humanize_pause_auch_kurz_nach_dem_systemstart(self):
        """Die Uhr zählt ab dem Systemstart. Auf frischen CI-Rechnern lag „vor 61 s“
        unter null und galt als „noch nie pausiert“."""
        state = self._humanize_state()
        state.humanize_last_break = -11.0
        state.stop_event.wait = Mock(return_value=False)
        with patch.object(actions.time, "monotonic", return_value=50.0), patch("sys.stdout"):
            actions._humanize_check_break(state)
        state.stop_event.wait.assert_called_once_with(120)

    def test_stopp_in_der_humanize_pause_verhindert_den_klick(self):
        import time
        state = self._humanize_state()
        state.humanize_last_break = time.monotonic() - 61

        def stop_during_break(timeout=None):
            state.stop_event.set()
            return True

        state.stop_event.wait = stop_during_break
        events = []
        with patch.object(actions, "_wait_for_target_window", return_value=True), \
                patch.object(actions, "log_event",
                             side_effect=lambda _s, kind, **_k: events.append(kind)), \
                patch.object(actions, "send_click", return_value=True) as send_fn, \
                patch("sys.stdout"):
            self.assertFalse(actions.safe_click(state, 10, 20))
        send_fn.assert_not_called()
        # Im Session-Log steht eine abgebrochene Pause, keine beendete.
        self.assertEqual(events, ["humanize_break_start", "humanize_break_interrupted"])

    def test_marktwert_entscheidet_auch_in_den_modi_all_und_best(self):
        # Mit marktwert.json zählt der Wert, nicht die getippte Priorität — in
        # `all` je Kategorie, in `best` über alles. Items ohne Wert rutschen
        # hinter jedes mit Wert; die gespeicherte Priorität bleibt unberührt.
        import json
        from autoclicker.models import SCAN_MODE_ALL, SCAN_MODE_BEST
        self._in_sandbox()
        values_file = Path("marktwert.json").resolve()
        values_file.write_text(json.dumps(
            {"bronze_bow": 10, "godlike_bow": 900, "oak_log": 50}), encoding="utf-8")
        bronze = ItemProfile("Bronze Bow", category="Bogen", priority=1)
        godlike = ItemProfile("Godlike Bow", category="Bogen", priority=2)
        oak = ItemProfile("Oak Log", category="Holz", priority=5)
        stone = ItemProfile("Stein", category="Stein", priority=1)
        found = [(ItemSlot(f"S{i}", (0, 0, 8, 8), (i, 0)), item, item.priority)
                 for i, item in enumerate((bronze, godlike, oak, stone))]
        state = AutoClickerState()
        state.config.scan_market_value_file = str(values_file)
        with patch("sys.stdout"):
            every_category = item_scan._filter_scan_results(state, found, SCAN_MODE_ALL, False)
            best = item_scan._filter_scan_results(state, found, SCAN_MODE_BEST, False)
        self.assertEqual([item.name for _pos, item, _p in every_category],
                         ["Godlike Bow", "Oak Log", "Stein"])
        self.assertEqual([(pos, item.name, p) for pos, item, p in best],
                         [((1, 0), "Godlike Bow", -900.0)])
        self.assertEqual((bronze.priority, godlike.priority), (1, 2))
        # Ohne Datei gilt wieder die getippte Priorität.
        state.config.scan_market_value_file = ""
        with patch("sys.stdout"):
            best = item_scan._filter_scan_results(state, found, SCAN_MODE_BEST, False)
        self.assertEqual(best[0][1].name, "Bronze Bow")
        self.assertEqual(best[0][2], 1)

    def test_neuer_boss_wird_genau_einmal_gelernt_und_gespeichert(self):
        for learn_global in (False, True):
            with self.subTest(boss_learn_global=learn_global):
                self._in_sandbox()
                state = AutoClickerState()
                state.active_sequence = Sequence("farm")
                state.config.boss_learn_global = learn_global
                config = BossScanConfig("Wache", bosses=[BossProfile("Alt")],
                                        owner_sequence="farm")
                with patch("sys.stdout"):
                    first = boss_detection._handle_new_boss(
                        state, config, "Drache", "LLM", False)
                    second = boss_detection._handle_new_boss(
                        state, config, "Drache", "OCR", False)
                    known = boss_detection._handle_new_boss(
                        state, config, "Alt", "OCR", False)
                    # Ein zweiter Scan derselben Sitzung sieht den Namen nicht
                    # in seiner Liste — vorgemerkt ist er trotzdem schon.
                    other = BossScanConfig("Andere", owner_sequence="farm")
                    elsewhere = boss_detection._handle_new_boss(
                        state, other, "Drache", "OCR", False)
                self.assertIsNotNone(first)
                self.assertEqual(first.action, "skip")
                self.assertIsNone(second)
                self.assertIsNone(known)
                self.assertIsNone(elsewhere)
                self.assertEqual(other.bosses, [])
                target = state.boss_library if learn_global else config.bosses
                self.assertEqual([b.name for b in target].count("Drache"), 1)
                self.assertEqual(len(state.pending_new_bosses), 1)
                if learn_global:
                    self.assertEqual([b.name for b in config.bosses], ["Alt"])
                    stored = Path("sequences/farm/boss_scans/bibliothek.json")
                    self.assertTrue(stored.exists(), "nicht gespeichert")
                    self.assertEqual([b["name"] for b in json_load(stored)], ["Drache"])
                else:
                    self.assertEqual(state.boss_library, [])
                    self.assertIs(state.boss_scans["Wache"], config)
                    stored = Path("sequences/farm/boss_scans/wache.json")
                    self.assertTrue(stored.exists(), "nicht gespeichert")
                    self.assertEqual([b["name"] for b in json_load(stored)["bosses"]],
                                     ["Alt", "Drache"])

    def _step_test_sandbox(self):
        """Eine gespeicherte Sequenz mit einem Block, wie sie `block_test` lädt."""
        from autoclicker.models import WaitCondition
        from autoclicker.persistence import save_sequence_file, sequence_file
        self._in_sandbox()
        path = sequence_file("Probe")
        path.parent.mkdir(parents=True)
        step = SequenceStep(point_id=1, name="Knopf", delay_before=4.0, delay_max=9.0,
                            wait_condition=WaitCondition(point_id=1))
        seq = Sequence("Probe", init_steps=[step],
                       points=[ClickPoint(10, 20, "Knopf", 1, color=(1, 2, 3))])
        with patch("sys.stdout"):
            save_sequence_file(seq, path)
        return {"file": str(path), "phase": "init", "block": 0}

    def test_block_test_laeuft_nicht_neben_aufnahme_oder_lauf(self):
        from autoclicker import handlers
        arguments = self._step_test_sandbox()
        for flag in ("recording_active", "reclick_active", "is_running"):
            with self.subTest(blocked_by=flag):
                state = AutoClickerState()
                setattr(state, flag, True)
                with patch("autoclicker.runtime.steps.execute_step") as run, \
                        patch("sys.stdout"):
                    handlers.command_step_test(state, arguments)
                run.assert_not_called()
                self.assertIsNone(state.active_sequence)

    def test_block_test_fuehrt_den_block_einmal_ohne_wartezeit_aus(self):
        from autoclicker import handlers
        arguments = self._step_test_sandbox()
        for failure in (None, RuntimeError("kaputt")):
            with self.subTest(failure=failure):
                state = AutoClickerState()
                seen = []

                def run(st, probe, num, total, phase):
                    seen.append((probe.delay_before, probe.delay_max,
                                 probe.wait_condition, num, total, phase))
                    for event in (st.stop_event, st.skip_event, st.skip_step_event,
                                  st.skip_cycle_event, st.restart_event):
                        event.set()
                    if failure:
                        raise failure
                    return True

                with patch("autoclicker.runtime.steps.execute_step", side_effect=run), \
                        patch("sys.stdout"):
                    thread = handlers.command_step_test(state, arguments)
                    self.assertIsNotNone(thread)
                    thread.join(3)
                    self.assertFalse(thread.is_alive())
                self.assertEqual(seen, [(0.0, None, None, 1, 1, "TEST")])
                self.assertEqual(state.active_sequence.name, "Probe")
                # Die gespeicherte Sequenz behält Wartezeit und Bedingung.
                kept = state.active_sequence.init_steps[0]
                self.assertEqual((kept.delay_before, kept.delay_max), (4.0, 9.0))
                self.assertIsNotNone(kept.wait_condition)
                for event in (state.stop_event, state.skip_event, state.skip_step_event,
                              state.skip_cycle_event, state.restart_event):
                    self.assertFalse(event.is_set())

    def test_briefkasten_verwirft_alte_und_kaputte_befehle(self):
        import json
        import time
        from autoclicker import mailbox
        now = time.time()
        cases = {
            "zu alt": json.dumps({"command": "start", "arguments": {},
                                  "sent_at": now - mailbox.MAX_AGE - 1}),
            "kein JSON": "{ kein json",
            "Liste statt Objekt": json.dumps([{"command": "start", "sent_at": now}]),
            "ohne Befehl": json.dumps({"arguments": {}, "sent_at": now}),
            "Zeit kein Wert": json.dumps({"command": "start", "sent_at": "gestern"}),
            "Zeit fehlt": json.dumps({"command": "start"}),
        }
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(mailbox, "COMMAND_PATH", Path(temp) / "briefkasten.json"):
            for name, raw in cases.items():
                with self.subTest(case=name):
                    mailbox.COMMAND_PATH.write_text(raw, encoding="utf-8")
                    self.assertIsNone(mailbox.fetch_command())
                    # Geleert wird trotzdem — sonst stünde derselbe Eintrag
                    # bei jedem Durchgang wieder da.
                    self.assertEqual(list(Path(temp).iterdir()), [])
            # Gegenstück: frisch und vollständig kommt an, Argumente als Dict.
            mailbox.COMMAND_PATH.write_text(json.dumps(
                {"command": "start", "arguments": [1], "sent_at": now}), encoding="utf-8")
            self.assertEqual(mailbox.fetch_command()["arguments"], {})

    # ------------------------------------------------------------------
    # Restliche Lücken aus dem Abdeckungsbericht (Laufzeit und Handler)
    # ------------------------------------------------------------------

    def test_fernstart_prueft_jeden_auftrag_selbst_noch_einmal(self):
        # Der Hauptprozess glaubt dem Bot nicht: Absender, Wort, Startzeit,
        # Fokus-Prüfung und was hier gerade läuft, prüft er selbst gegen die
        # Datei. Jede dieser Türen allein muss den Start verhindern.
        import time
        from autoclicker import handlers
        from autoclicker.models import LoopPhase
        from autoclicker.persistence import save_sequence_file, sequence_file
        from autoclicker.remote import settings as remote_settings
        self._in_sandbox()
        friend, stranger = "222222222222222222", "333333333333333333"

        def settings(enabled=True):
            return remote_settings.RemoteSettings(
                enabled=enabled, users=[remote_settings.RemoteUser(friend, "Ben")],
                words=[remote_settings.RemoteWord("raid", "Raid")])

        with patch("sys.stdout"):
            seq = Sequence("Raid", loop_phases=[LoopPhase("L", steps=[SequenceStep(key_press="a")])])
            sequence_file("Raid").parent.mkdir(parents=True)
            save_sequence_file(seq, sequence_file("Raid"))
            self.assertTrue(remote_settings.save_settings(settings()))

        def order(**changes):
            base = {"word": "raid", "target": time.time() + 10, "sender": "Ben",
                    "sender_id": friend}
            base.update(changes)
            return base

        def start(arguments, **state_values):
            state = AutoClickerState()
            state.config.window_focus_check = state_values.pop("focus", True)
            for key, value in state_values.items():
                setattr(state, key, value)
            with patch.object(handlers, "_start_countdown", return_value=True) as countdown, \
                    patch("sys.stdout"):
                result = handlers.remote_start(state, arguments)
            return result, countdown, state

        refusals = (
            ("fremder Absender", order(sender_id=stranger), {}, "nicht freigegeben"),
            ("fremdes Wort", order(word="farm"), {}, "nicht freigegeben"),
            ("Startzeit vorbei", order(target=time.time() - 1), {}, "vorbei"),
            ("Startzeit zu weit weg", order(target=time.time() + 600), {}, "Zukunft"),
            ("ohne Startzeit", order(target="bald"), {}, "ohne Startzeit"),
            ("ohne Fokus-Prüfung", order(), {"focus": False}, "Fensterfokus"),
            ("Lauf aktiv", order(), {"is_running": True}, "läuft schon"),
            ("Countdown aktiv", order(), {"countdown_active": True}, "läuft schon"),
            ("Aufnahme aktiv", order(), {"recording_active": True}, "Aufnahme"),
            ("Klick-Runde aktiv", order(), {"reclick_active": True}, "Klick-Runde"),
        )
        for label, arguments, state_values, words in refusals:
            with self.subTest(label):
                (ok, text, name), countdown, state = start(arguments, **state_values)
                self.assertFalse(ok)
                self.assertIn(words, text)
                self.assertEqual(name, "")
                countdown.assert_not_called()
                self.assertIsNone(state.active_sequence)

        (ok, text, name), countdown, state = start(order())
        self.assertEqual((ok, name), (True, "Raid"))
        countdown.assert_called_once()
        self.assertEqual(state.active_sequence.name, "Raid")

        with patch("sys.stdout"):
            remote_settings.save_settings(settings(enabled=False))
        (ok, text, name), countdown, _state = start(order())
        self.assertFalse(ok)
        self.assertIn("aus", text)
        countdown.assert_not_called()

    def test_ein_fehlender_punkt_wird_nie_auf_null_null_geklickt(self):
        # Kein Rückfallwert: zeigt die point_id ins Leere, wird der Block
        # übersprungen — ein Klick auf (0, 0) wäre die Bildschirmecke.
        from autoclicker.persistence.sequences import resolve
        self._in_sandbox()
        step = SequenceStep(point_id=7, name="Knopf")
        seq = Sequence("S", init_steps=[step])
        with patch("sys.stdout"):
            messages = resolve({}, seq, quiet=True)
        self.assertTrue(step.unresolved)
        self.assertEqual((step.x, step.y), (0, 0))
        self.assertTrue(any("#7" in m for m in messages))

        state = AutoClickerState()
        with patch.object(steps, "safe_click", return_value=True) as click, \
                patch.object(steps, "check_failsafe", return_value=False), \
                patch("sys.stdout"):
            steps.execute_step(state, step, 1, 1, "INIT")
            click.assert_not_called()
            # Ist der Punkt wieder da, läuft derselbe Block an seiner Stelle.
            resolve({7: ClickPoint(30, 40, "Knopf", 7)}, seq, quiet=True)
            self.assertFalse(step.unresolved)
            steps.execute_step(state, step, 1, 1, "INIT")
        click.assert_called_once()
        self.assertEqual(click.call_args.args[1:3], (30, 40))

    def test_abgelehnter_schrittstart_laesst_keinen_schrittmodus_liegen(self):
        # Ein im Studio angefangener Schrittstart, der abgelehnt wird, darf
        # beim nächsten Hotkey-Start nicht unsichtbar nachfeuern.
        from autoclicker import handlers
        state = AutoClickerState()
        with patch("sys.stdout"):
            handlers.command_start_manual(state, {"file": ""})
        self.assertEqual((state.step_mode, state.step_via_studio), (False, False))

        state = AutoClickerState()
        state.recording_active = True
        with patch("sys.stdout"):
            handlers.command_start_manual(state, {"file": "x.json"})
        self.assertEqual((state.step_mode, state.step_via_studio), (False, False))

        def started(state, arguments):
            self.assertTrue(arguments["manual"])
            state.is_running = True

        state = AutoClickerState()
        with patch.object(handlers, "command_start", side_effect=started), patch("sys.stdout"):
            handlers.command_start_manual(state, {"file": "x.json"})
        self.assertEqual((state.step_mode, state.step_via_studio), (True, True))

    def test_alle_punkte_loeschen_nur_ohne_laufende_sequenz(self):
        from autoclicker import handlers
        for running in (True, False):
            with self.subTest(running=running):
                state = AutoClickerState()
                state.points = [ClickPoint(1, 2, "A", 1), ClickPoint(3, 4, "B", 2)]
                state.is_running = running
                with patch.object(handlers, "save_points", return_value=True) as save, \
                        patch.object(handlers, "print_status"), patch("sys.stdout"):
                    handlers.handle_clear(state)
                self.assertEqual(len(state.points), 2 if running else 0)
                self.assertEqual(save.call_count, 0 if running else 1)

    def test_ordner_mit_schreibgeschuetzter_datei_wird_trotzdem_geloescht(self):
        # Unter Windows wirft rmtree bei einer Read-only-Datei; der Reset darf
        # nicht mittendrin stehenbleiben. Unter Linux löscht rmtree die Datei
        # ohnehin — die Eigenschaft „Ordner weg" gilt auf beiden.
        import stat
        from autoclicker import handlers
        self._in_sandbox()
        folder = Path("weg/innen")
        folder.mkdir(parents=True)
        locked = folder / "fest.json"
        locked.write_text("{}", encoding="utf-8")
        os.chmod(locked, stat.S_IREAD)
        handlers._rmtree_robust(Path("weg"))
        self.assertFalse(Path("weg").exists())

    def test_folgesequenz_nur_nach_regulaerem_ende(self):
        def follow_up(events=(), limit=False, brake=False):
            state = AutoClickerState()
            for name in events:
                getattr(state, name).set()
            state.session_limit_hit = limit
            state.config.pixel_max_consecutive_timeouts = 3
            state.consecutive_timeouts = 3 if brake else 2
            seq = Sequence("A", next_sequence="B", next_delay=45)
            with patch("sys.stdout"):
                return worker._follow_up(state, seq)

        self.assertEqual(follow_up(), ("B", 45.0, "A"))
        self.assertIsNotNone(follow_up(events=("finish_event",)))
        for label, kwargs in (("Stopp", {"events": ("stop_event",)}),
                              ("Stopp nach F", {"events": ("finish_event", "stop_event")}),
                              ("Programmende", {"events": ("quit_event",)}),
                              ("Zeitlimit", {"limit": True}),
                              ("Notbremse", {"brake": True})):
            with self.subTest(label):
                self.assertIsNone(follow_up(**kwargs))

    def test_failsafe_stoppt_vor_dem_klick(self):
        state = AutoClickerState()
        with patch.object(steps, "check_failsafe", return_value=True), \
                patch.object(steps, "safe_click", return_value=True) as click, \
                patch("sys.stdout"):
            result = steps._execute_click(state, SequenceStep(point_id=1, x=1, y=2), 1, 1, "LOOP")
        self.assertFalse(result)
        click.assert_not_called()
        self.assertTrue(state.stop_event.is_set())
        self.assertEqual(state.total_clicks, 0)

    def test_screenshot_schritt_legt_das_bild_im_ordner_des_sitzungstags_ab(self):
        # Über Mitternacht bleiben alle Bilder einer Sitzung in EINEM Ordner:
        # der Tag kommt vom Start, nicht von der Uhr.
        from datetime import datetime
        self._in_sandbox()
        state = AutoClickerState()
        state.start_time = datetime(2026, 1, 2, 23, 59).timestamp()
        image = Mock()
        step = SequenceStep(screenshot_region=(1, 2, 30, 40))
        with patch.object(steps, "PILLOW_AVAILABLE", True), \
                patch.object(steps, "take_screenshot", return_value=image) as shot, \
                patch("sys.stdout"):
            self.assertTrue(steps._execute_screenshot_step(state, step, 1, 1, "LOOP"))
        shot.assert_called_once_with((1, 2, 30, 40))
        saved = Path(image.save.call_args.args[0])
        self.assertEqual(saved.parent.name, "2026-01-02")
        self.assertTrue(saved.name.startswith("seq_") and saved.suffix == ".png")
        self.assertTrue(saved.parent.is_dir())

        # Kein Bild oder ein voller Datenträger hält den Lauf nicht an.
        image.save.side_effect = OSError("voll")
        with patch.object(steps, "PILLOW_AVAILABLE", True), \
                patch.object(steps, "take_screenshot", return_value=image), patch("sys.stdout"):
            self.assertTrue(steps._execute_screenshot_step(state, step, 1, 1, "LOOP"))
        with patch.object(steps, "PILLOW_AVAILABLE", True), \
                patch.object(steps, "take_screenshot", return_value=None), patch("sys.stdout"):
            self.assertTrue(steps._execute_screenshot_step(state, step, 1, 1, "LOOP"))

    def test_icon_scan_ohne_treffer_fuehrt_das_else_aus(self):
        from autoclicker.models import ElseConfig
        state = AutoClickerState()
        state.icon_scans = {"Lupe": IconScanConfig("Lupe", owner_sequence="S")}
        with_else = SequenceStep(icon_scan="Lupe", else_config=ElseConfig(action="skip_cycle"))
        without = SequenceStep(icon_scan="Lupe")
        with patch.object(steps, "execute_icon_scan", return_value=False), patch("sys.stdout"):
            self.assertFalse(steps._execute_icon_scan_step(state, with_else, 1, 1, "LOOP"))
            self.assertTrue(state.skip_cycle_event.is_set())
            state.skip_cycle_event.clear()
            self.assertTrue(steps._execute_icon_scan_step(state, without, 1, 1, "LOOP"))
            self.assertFalse(state.skip_cycle_event.is_set())
        with patch.object(steps, "execute_icon_scan", return_value=True), \
                patch.object(steps, "_execute_detection_action", return_value=True) as action, \
                patch("sys.stdout"):
            self.assertTrue(steps._execute_icon_scan_step(state, with_else, 1, 1, "LOOP"))
        action.assert_called_once()
        self.assertFalse(state.skip_cycle_event.is_set())

    def test_icon_scan_ohne_konfiguration_oder_bild_erkennt_nichts(self):
        state = AutoClickerState()
        with patch.object(item_scan, "take_screenshot") as shot, patch("sys.stdout"):
            self.assertFalse(item_scan.execute_icon_scan(state, "Fehlt"))
        shot.assert_not_called()
        state.icon_scans = {"Lupe": IconScanConfig("Lupe", scan_region=(0, 0, 9, 9),
                                                   owner_sequence="S")}
        with patch.object(item_scan, "take_screenshot", return_value=None), \
                patch.object(item_scan, "_check_profile_match", return_value=True) as match:
            self.assertFalse(item_scan.execute_icon_scan(state, "Lupe"))
        match.assert_not_called()
        image = Mock()
        with patch.object(item_scan, "take_screenshot", return_value=image) as shot, \
                patch.object(item_scan, "_check_profile_match", return_value=True) as match:
            self.assertTrue(item_scan.execute_icon_scan(state, "Lupe"))
        shot.assert_called_once_with((0, 0, 9, 9))
        self.assertIs(match.call_args.args[1], image)

    def test_fehlender_scan_ueberspringt_den_block_ohne_else(self):
        # Ein im Studio gelöschter Boss-/Icon-Scan ist ein Fehler der Einrichtung,
        # keine nicht erfüllte Bedingung: der Block wird übersprungen und gemeldet,
        # das ELSE (hier ein Klick) feuert NICHT. Gegenprobe im selben Test: gibt
        # es den Scan und erkennt er nichts, feuert das ELSE wie bisher.
        from autoclicker.models import ElseConfig
        cases = (("boss_scan", "boss_scans", BossScanConfig(name="X")),
                 ("icon_scan", "icon_scans", IconScanConfig(name="X")))
        for field, store, config in cases:
            for exists in (False, True):
                with self.subTest(field=field, exists=exists):
                    state = AutoClickerState()
                    if exists:
                        setattr(state, store, {"X": config})
                    step = SequenceStep(name="s", **{field: "X"})
                    step.else_config = ElseConfig(action="click", point_id=9, x=99, y=99)
                    out = io.StringIO()
                    with patch.object(steps, "check_failsafe", return_value=False), \
                            patch.object(steps, "execute_boss_scan",
                                         return_value=(False, None)) as boss, \
                            patch.object(steps, "execute_icon_scan",
                                         return_value=False) as icon, \
                            patch.object(steps, "execute_else_action",
                                         return_value=True) as else_action, \
                            redirect_stdout(out):
                        self.assertTrue(steps.execute_step(state, step, 1, 1, "LOOP"))
                    self.assertEqual(else_action.called, exists)
                    self.assertEqual(boss.called or icon.called, exists)
                    if not exists:
                        self.assertIn("gibt es nicht", out.getvalue())

    def test_bestaetigungsklick_folgt_dem_item_und_entfaellt_bei_stopp(self):
        item = ItemProfile("Bogen", confirm_delay=0.5)
        item.confirm_point = ClickPoint(5, 6, "Ja", 3)
        for stopped in (False, True):
            with self.subTest(stopped=stopped):
                state = AutoClickerState()
                state.config.scan_item_click_delay = 0
                waits = []

                def wait(seconds, waits=waits, stopped=stopped):
                    waits.append(seconds)
                    return stopped

                state.stop_event.wait = wait
                with patch.object(actions, "send_click", return_value=True) as click, \
                        patch.object(item_scan, "log_event"):
                    result = item_scan._click_scan_result(state, (100, 200), item, 1, False)
                positions = [c.args[:2] for c in click.call_args_list]
                self.assertEqual(waits, [0.5])
                self.assertEqual(positions, [(100, 200)] if stopped else [(100, 200), (5, 6)])
                self.assertEqual(state.total_clicks, 1 if stopped else 2)
                self.assertEqual(result, not stopped)

    def test_else_klick_ohne_ziel_klickt_nicht_und_zyklus_ueberspringen_meldet_es(self):
        from autoclicker.models import ElseConfig
        cases = (
            ("kein Punkt", ElseConfig(action="click"), True, []),
            ("Punkt fehlt", ElseConfig(action="click", point_id=3, unresolved=True), True, []),
            ("Punkt da", ElseConfig(action="click", point_id=3, x=7, y=8), True, [(7, 8)]),
        )
        for label, config, expected, clicks in cases:
            with self.subTest(label):
                state = AutoClickerState()
                step = SequenceStep(point_id=1, else_config=config)
                with patch.object(actions, "safe_click", return_value=True) as click, \
                        patch("sys.stdout"):
                    self.assertEqual(actions.execute_else_action(state, step, "LOOP", 1, 1),
                                     expected)
                self.assertEqual([c.args[1:3] for c in click.call_args_list], clicks)
        state = AutoClickerState()
        step = SequenceStep(point_id=1, else_config=ElseConfig(action="skip_cycle"))
        with patch("sys.stdout"):
            self.assertFalse(actions.execute_else_action(state, step, "LOOP", 1, 1))
        self.assertTrue(state.skip_cycle_event.is_set())

    def test_klick_streuung_bleibt_in_der_eingestellten_grenze(self):
        state = AutoClickerState()
        state.config.humanize_enabled = True
        state.config.humanize_click_jitter = 3
        offsets = {actions._humanize_jitter(100, 200, state) for _ in range(300)}
        self.assertTrue(all(97 <= x <= 103 and 197 <= y <= 203 for x, y in offsets))
        self.assertGreater(len(offsets), 1)
        state.config.humanize_click_jitter = 0
        self.assertEqual(actions._humanize_jitter(100, 200, state), (100, 200))
        state.config.humanize_click_jitter = 3
        state.config.humanize_enabled = False
        self.assertEqual(actions._humanize_jitter(100, 200, state), (100, 200))

    def test_boss_scan_laeuft_nur_mit_llm_im_hintergrund_und_nie_doppelt(self):
        state = AutoClickerState()
        state.boss_scans = {"Mit": BossScanConfig("Mit", use_llm=True, owner_sequence="S"),
                            "Ohne": BossScanConfig("Ohne", owner_sequence="S")}
        state.config.llm_async = state.config.llm_enabled = True
        self.assertTrue(boss_detection._should_run_async(state, "Mit"))
        self.assertFalse(boss_detection._should_run_async(state, "Ohne"))
        self.assertFalse(boss_detection._should_run_async(state, "Fehlt"))
        self.assertFalse(boss_detection._should_run_async(state, None))
        for switch in ("llm_async", "llm_enabled"):
            with self.subTest(switch=switch):
                setattr(state.config, switch, False)
                self.assertFalse(boss_detection._should_run_async(state, "Mit"))
                setattr(state.config, switch, True)

        step = SequenceStep(boss_scan="Mit")
        with patch.object(boss_detection.threading, "Thread") as thread:
            boss_detection._spawn_boss_async(state, step, 1, 1, "LOOP")
        thread.return_value.start.assert_called_once()
        self.assertIs(state.llm_thread, thread.return_value)
        state.llm_thread = Mock()
        state.llm_thread.is_alive.return_value = True
        running = state.llm_thread
        with patch.object(boss_detection.threading, "Thread") as thread, patch("sys.stdout"):
            boss_detection._spawn_boss_async(state, step, 1, 1, "LOOP")
        thread.assert_not_called()
        self.assertIs(state.llm_thread, running)

    # --- Restliche Lücken: Selbstdiagnose und OCR-Auswahl ---------------

    def test_diagnose_meldet_punkte_ausserhalb_aller_monitore_mit_halboffenen_grenzen(self):
        from autoclicker import diagnostics
        state = AutoClickerState()
        state.points = [ClickPoint(-1920, 5, "links", 1), ClickPoint(1920, 5, "rechts", 2),
                        ClickPoint(5, -1, "oben", 3), ClickPoint(0, 1079, "unten", 4)]
        report = diagnostics.CheckReport()
        with patch.object(diagnostics, "get_virtual_desktop", return_value=(-1920, 0, 1920, 1080)):
            diagnostics._check_coordinates(state, report)
        self.assertEqual(sorted(f.target["point"] for f in report.errors), [2, 3])
        self.assertEqual(report.checked, ["4 Punkt(e)"])
        report = diagnostics.CheckReport()
        with patch.object(diagnostics, "get_virtual_desktop", return_value=None):
            diagnostics._check_coordinates(state, report)
        self.assertEqual((report.findings, report.checked), ([], []))

    def test_startpruefung_liest_keine_sequenzen_und_schweigt_wenn_sauber(self):
        from autoclicker import diagnostics
        state = AutoClickerState()
        output = io.StringIO()
        with patch.object(diagnostics, "_check_sequences") as sequences, \
                patch.object(diagnostics, "get_virtual_desktop", return_value=(0, 0, 100, 100)), \
                redirect_stdout(output):
            report = diagnostics.check_on_start(state)
        sequences.assert_not_called()
        self.assertFalse(report)
        self.assertEqual(output.getvalue(), "")
        state.points = [ClickPoint(500, 500, "weit weg", 7)]
        with patch.object(diagnostics, "get_virtual_desktop", return_value=(0, 0, 100, 100)), \
                redirect_stdout(output):
            report = diagnostics.check_on_start(state)
        self.assertTrue(report)
        self.assertIn("weit weg", output.getvalue())

    def test_ocr_ohne_backend_liest_nichts_und_waehlt_sonst_das_beste(self):
        with patch.object(ocr, "_easyocr_available", False), \
                patch.object(ocr, "_tesseract_available", False), \
                self.assertNoLogs("autoclicker", "ERROR"):
            self.assertEqual(ocr.available_backends(), [])
            self.assertFalse(ocr.is_available())
            self.assertEqual(ocr.read_text(object()), [])
        with patch.object(ocr, "_easyocr_available", False), \
                patch.object(ocr, "_tesseract_available", True), \
                patch.object(ocr, "_read_tesseract", return_value=[("Boss", 0.9)]) as tess:
            self.assertEqual(ocr.read_text("bild", languages=["de"]), [("Boss", 0.9)])
        tess.assert_called_once_with("bild", ["de"], 0.3)
        with patch.object(ocr, "_easyocr_available", True), \
                patch.object(ocr, "_tesseract_available", True):
            self.assertEqual(ocr._select_backend(), ocr.BACKEND_EASYOCR)
            self.assertEqual(ocr.available_backends(),
                             [ocr.BACKEND_EASYOCR, ocr.BACKEND_TESSERACT])

    def test_laufstatus_schreibfehler_haelt_den_worker_nicht_auf(self):
        from autoclicker.runtime import status
        state = AutoClickerState()
        with patch.object(status, "_state", {}), patch.object(status, "_last", 0.0), \
                patch.object(status, "atomic_write", side_effect=OSError("Platte voll")) as write:
            try:
                status.write_status(state, {"phase": "Loop 1"}, immediately=True)
            except OSError:
                self.fail("ein Schreibfehler des Laufstatus drang bis in den Worker")
            # Gedrosselt wird nur das Schreiben, eingeführt wird trotzdem.
            status.write_status(state, {"block": 3})
            self.assertEqual(write.call_count, 1)
            self.assertEqual((status._state.get("phase"), status._state.get("block")),
                             ("Loop 1", 3))
            write.side_effect = None
            status.write_status(state, {"block": 4}, immediately=True)
            self.assertEqual(write.call_count, 2)
            written = json.loads(write.call_args.args[1])
        self.assertEqual((written["phase"], written["block"]), ("Loop 1", 4))

    # --- Restliche Lücke: Briefkasten-Befehle in handlers.py ---

    def test_zeitplan_aus_dem_studio_nicht_neben_lauf_countdown_oder_ohne_sequenz(self):
        from autoclicker import handlers
        cases = {"Lauf": dict(is_running=True), "Countdown": dict(countdown_active=True),
                 "Aufnahme": dict(recording_active=True)}
        for label, fields in cases.items():
            with self.subTest(label):
                state = AutoClickerState()
                for key, value in fields.items():
                    setattr(state, key, value)
                with patch.object(handlers, "load_sequence_file",
                                  return_value=Sequence("Raid")), \
                        patch.object(handlers, "activate_sequence") as activate, \
                        patch.object(handlers, "_start_schedule") as start, \
                        patch("sys.stdout"):
                    handlers.command_schedule(state, {"file": "s.json", "time": "10:00"})
                activate.assert_not_called()
                start.assert_not_called()
        state = AutoClickerState()
        with patch.object(handlers, "load_sequence_file", return_value=None), \
                patch.object(handlers, "activate_sequence") as activate, \
                patch.object(handlers, "_start_schedule") as start, patch("sys.stdout"):
            handlers.command_schedule(state, {"file": "kaputt.json", "time": "10:00"})
        activate.assert_not_called()
        start.assert_not_called()
        seq = Sequence("Raid")
        with patch.object(handlers, "load_sequence_file", return_value=seq), \
                patch.object(handlers, "activate_sequence") as activate, \
                patch.object(handlers, "_start_schedule") as start, patch("sys.stdout"):
            handlers.command_schedule(state, {"file": "raid.json", "time": "10:00"})
        activate.assert_called_once_with(state, seq)
        start.assert_called_once_with(state, "10:00")
        self.assertTrue(state.run_from_studio)

    def test_stelle_zeigen_bewegt_die_maus_nie_waehrend_eines_laufs(self):
        from autoclicker import handlers
        for running in (True, False):
            with self.subTest(running=running):
                state = AutoClickerState()
                state.is_running = running
                with patch.object(handlers, "set_cursor_pos") as move, \
                        patch.object(handlers, "get_screen_pixel", return_value=(1, 2, 3)), \
                        patch("sys.stdout"):
                    handlers.command_show(state, {"x": 10, "y": "20", "color": [1, 2, 3]})
                    handlers.command_show(state, {"x": "links", "y": 20})
                self.assertEqual(move.call_args_list, [] if running else [((10, 20),)])

    def test_studio_aufnahme_nicht_neben_lauf_und_zyklen_nie_negativ(self):
        from autoclicker import handlers
        from autoclicker.editors import sequence_recorder
        for fields in ({"is_running": True}, {"recording_active": True}):
            state = AutoClickerState()
            for key, value in fields.items():
                setattr(state, key, value)
            with patch.object(sequence_recorder, "start_recording") as start, \
                    patch("sys.stdout"):
                handlers.command_recording(state, {"name": "A", "cycles": 2})
            start.assert_not_called()
        for raw, cycles in ((-3, 0), ("viele", 0), ("4", 4)):
            state = AutoClickerState()
            with patch.object(sequence_recorder, "start_recording") as start, \
                    patch("sys.stdout"):
                handlers.command_recording(state, {"name": " Raid ", "cycles": raw})
            start.assert_called_once_with(state, name="Raid", cycles=cycles, description="")

    def test_studio_schrittmodus_aus_gibt_den_wartenden_block_frei(self):
        from autoclicker import handlers
        state = AutoClickerState()
        with patch("sys.stdout"):
            handlers.command_manual(state, {})
        self.assertTrue(state.step_mode and state.step_via_studio)
        self.assertFalse(state.step_command_event.is_set())
        with patch("sys.stdout"):
            handlers.command_manual(state, {})
        self.assertFalse(state.step_mode or state.step_via_studio)
        self.assertEqual(state.step_command, "continue")
        self.assertTrue(state.step_command_event.is_set())

    def test_skip_trifft_nur_einen_laufenden_lauf_oder_die_klick_runde(self):
        from autoclicker import handlers
        from autoclicker.editors import reclick
        state = AutoClickerState()
        with patch("sys.stdout"):
            handlers.handle_skip(state)
        self.assertFalse(state.skip_event.is_set())
        state.is_running = True
        with patch("sys.stdout"):
            handlers.handle_skip(state)
        self.assertTrue(state.skip_event.is_set())
        state = AutoClickerState()
        state.is_running = True
        state.reclick_active = True
        with patch.object(reclick, "reclick_skip") as round_skip, patch("sys.stdout"):
            handlers.handle_skip(state)
        round_skip.assert_called_once_with(state)
        self.assertFalse(state.skip_event.is_set())

    def test_maus_parken_vor_dem_scan_an_stelle_oder_bildschirmmitte(self):
        with patch.object(item_scan, "set_cursor_pos") as move, \
                patch.object(item_scan, "get_screen_center", return_value=(960, 540)), \
                patch.object(item_scan.time, "sleep"):
            for park in (None, False, (), (5, "7"), True, [1, 2, 3]):
                item_scan._park_mouse_for_scan(park)
        self.assertEqual([c.args for c in move.call_args_list],
                         [(5, 7), (960, 540), (960, 540)])

    def test_kaputte_parkposition_wird_beim_laden_der_config_abgewiesen(self):
        # Eine von Hand verstellte Parkposition parkte still in der Bildschirmmitte.
        # Jetzt fällt sie beim Laden auf „nicht parken“ und wird gemeldet; gültige
        # Werte bleiben, wie sie sind.
        from autoclicker.config import AppConfig
        for value in (False, True, [10, 20], [10.0, 20.5], (3, 4)):
            with self.subTest(value=value), redirect_stdout(io.StringIO()) as out:
                self.assertEqual(AppConfig(scan_park_mouse=value).scan_park_mouse, value)
            self.assertNotIn("korrigiert", out.getvalue())
        for value in ([1, 2, 3], [1], "mitte", [1, "2"], [True, False], None, 5):
            with self.subTest(value=value), redirect_stdout(io.StringIO()) as out:
                self.assertIs(AppConfig(scan_park_mouse=value).scan_park_mouse, False)
            self.assertIn("scan_park_mouse", out.getvalue())

    def test_boss_scan_fragt_llm_und_ocr_nur_mit_beiden_schaltern(self):
        state = AutoClickerState()
        boss = BossProfile(name="Drache")
        state.boss_scans["Farm"] = BossScanConfig(
            name="Farm", scan_region=(0, 0, 10, 10), bosses=[boss], use_llm=True, use_ocr=True)
        self.assertEqual(boss_detection.execute_boss_scan(state, "Fehlt"), (False, None))
        with patch.object(boss_detection, "take_screenshot", return_value=None), \
                patch.object(boss_detection, "_boss_detectors") as detectors:
            self.assertEqual(boss_detection.execute_boss_scan(state, "Farm"), (False, None))
        detectors.assert_not_called()
        seen = []

        def detectors(state_, snap, img, debug, ocr_active, llm_active):
            seen.append((ocr_active, llm_active))
            return [lambda: None, lambda: boss]

        for llm_on, ocr_on in ((False, False), (True, True)):
            state.config.llm_enabled, state.config.ocr_enabled = llm_on, ocr_on
            with patch.object(boss_detection, "take_screenshot", return_value="bild"), \
                    patch.object(boss_detection, "_boss_detectors", side_effect=detectors):
                self.assertEqual(boss_detection.execute_boss_scan(state, "Farm"), (True, boss))
        self.assertEqual(seen, [(False, False), (True, True)])

    # --- Restliche Lücke: Grössenzweige beim Template-Vergleich, Fensteraufnahme ---

    def _match(self, image_size, *, resize=True, report=True, confidence=0.95):
        from types import SimpleNamespace
        fake_cv2 = SimpleNamespace(cvtColor=lambda array, code: array, COLOR_RGB2BGR=4,
                                   error=RuntimeError)
        fake_np = SimpleNamespace(array=lambda image: image)
        template = SimpleNamespace(shape=(10, 10, 3))
        image = SimpleNamespace(shape=image_size + (3,))
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(imaging, "OPENCV_AVAILABLE", True), \
                patch.object(imaging, "NUMPY_AVAILABLE", True), \
                patch.object(imaging, "cv2", fake_cv2, create=True), \
                patch.object(imaging, "np", fake_np, create=True), \
                patch.object(imaging, "_load_template", return_value=template), \
                patch.object(imaging, "_template_at_size", return_value=template) as resized, \
                patch.object(imaging, "_template_confidence",
                             return_value=(confidence, (1, 2))) as compared, \
                patch.object(imaging, "_report_size_once") as reported:
            result = imaging.match_template_in_image(
                image, "bogen.png", 0.8, resize_template=resize,
                report_size_mismatch=report, template_root=folder)
        return result, resized, compared, reported

    def test_vorlage_anderer_groesse_wird_angepasst_oder_ohne_vergleich_verworfen(self):
        result, resized, compared, _reported = self._match((12, 14), resize=False)
        self.assertEqual(result, (False, 0.0, None))
        resized.assert_not_called()
        compared.assert_not_called()
        result, resized, compared, _reported = self._match((12, 14))
        self.assertEqual(result, (True, 0.95, (1, 2)))
        self.assertEqual(resized.call_args.args[2:], (14, 12))
        result, resized, _compared, _reported = self._match((10, 10))
        self.assertEqual(result, (True, 0.95, (1, 2)))
        resized.assert_not_called()

    def test_groessenmeldung_nur_bei_fehlschlag_mit_abweichender_groesse(self):
        result, _resized, _compared, reported = self._match((12, 14), confidence=0.1)
        self.assertEqual(result, (False, 0.1, None))
        reported.assert_called_once_with("bogen.png", (10, 10, 14, 12), 0.1)
        for size, report in (((12, 14), False), ((10, 10), True)):
            _result, _resized, _compared, reported = self._match(size, report=report,
                                                                 confidence=0.1)
            reported.assert_not_called()

    def test_fensteraufnahme_faellt_bei_schwarzem_bild_auf_den_sichtbaren_bereich(self):
        direct = ("direkt", (1, 2, 3, 4))
        with patch.object(imaging, "take_window_screenshot", return_value=direct), \
                patch.object(imaging, "is_blank", return_value=False), \
                patch.object(imaging, "take_screenshot") as desktop:
            self.assertEqual(imaging.take_consistent_window_screenshot(7),
                             ("direkt", (1, 2, 3, 4), ""))
        desktop.assert_not_called()
        self.assertIsNone(imaging.take_consistent_window_screenshot(0))
        with patch.object(imaging, "take_window_screenshot", return_value=direct), \
                patch.object(imaging, "is_blank", return_value=True), \
                patch.object(imaging, "get_client_rect_by_handle", return_value=[5, 6, 7, 8]), \
                patch.object(imaging, "take_screenshot", return_value="schirm") as desktop:
            image, rect, note = imaging.take_consistent_window_screenshot(7)
        self.assertEqual((image, rect), ("schirm", (5, 6, 7, 8)))
        self.assertIn("nichts davor", note)
        desktop.assert_called_once_with([5, 6, 7, 8])
        with patch.object(imaging, "take_window_screenshot", return_value=None), \
                patch.object(imaging, "get_client_rect_by_handle", return_value=None):
            self.assertIsNone(imaging.take_consistent_window_screenshot(7))
        with patch.object(imaging, "take_window_screenshot", return_value=None), \
                patch.object(imaging, "get_client_rect_by_handle", return_value=(0, 0, 9, 9)), \
                patch.object(imaging, "take_screenshot", return_value=None):
            self.assertIsNone(imaging.take_consistent_window_screenshot(7))


class ToolScriptTest(unittest.TestCase):
    """Restliche Lücke: die Werkzeuge `tools/migrate.py` und `tools/llm_bench.py`."""

    def test_migrate_ohne_write_ist_ein_trockenlauf(self):
        from tools import migrate
        result = Mock(changed=[Path("sequences/a/sequence.json")], newer=[], skipped=[],
                      changed_count=1, current=3)
        for argv, expected in ((["migrate.py"], False), (["migrate.py", "--write"], True)):
            with patch.object(sys, "argv", argv), \
                    patch.object(migrate, "collect_files", return_value=["x"]), \
                    patch.object(migrate, "sweep", return_value=result) as sweep, \
                    redirect_stdout(io.StringIO()) as out:
                self.assertEqual(migrate.main(), 0)
            sweep.assert_called_once_with(write=expected)
            self.assertEqual("Nichts geschrieben" in out.getvalue(), not expected)
        result.skipped = [Path("kaputt.json")]
        with patch.object(sys, "argv", ["migrate.py"]), \
                patch.object(migrate, "collect_files", return_value=["x"]), \
                patch.object(migrate, "sweep", return_value=result), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(migrate.main(), 1)

    def test_bench_mehrheit_zaehlt_nur_genannte_namen(self):
        from tools import llm_bench
        answers = iter([("Eiche", ""), (None, "Zeitüberschreitung"), ("Birke", ""),
                        ("Eiche", "")])
        self.assertEqual(llm_bench.with_votes(lambda: next(answers), 4), ("Eiche", ""))
        answers = iter([(None, "kein Bild"), (None, "leer")])
        self.assertEqual(llm_bench.with_votes(lambda: next(answers), 2), (None, "kein Bild"))
        self.assertEqual(llm_bench.with_votes(lambda: ("x", ""), 0), (None, ""))

    def test_bench_schneidet_nur_slots_innerhalb_des_bildes_aus(self):
        from tools import llm_bench
        cut = []

        class Photo:
            width, height = 100, 80

            def crop(self, box):
                cut.append(box)
                return Mock(convert=lambda mode: ("ausschnitt", box))

        catalog = Mock(match=lambda name: name.title() if name != "Unbekannt" else None)
        scan = {"image": "bild.png", "tolerance": 0.8, "templates": "t",
                "items": {"Unbekannt": {"template": "u.png"}, "eiche": {"template": "e.png"}},
                "slots": {
                    "innen": {"scan_region": [110, 220, 150, 260]},
                    "links raus": {"scan_region": [90, 220, 130, 260]},
                    "rechts raus": {"scan_region": [180, 220, 210, 260]},
                    "ohne Region": {},
                    "zweiter": {"scan_region": [150, 220, 190, 270]},
                }}
        with patch.object(llm_bench, "load_photo", return_value=(Photo(), 100, 200)), \
                patch("autoclicker.runtime.item_scan._check_profile_match",
                      return_value=True) as match:
            samples = llm_bench.samples_from_slots(scan, catalog, Mock(), limit=5)
            self.assertEqual(cut, [(10, 20, 50, 60), (50, 20, 90, 70)])
            self.assertEqual([name for name, _crop in samples], ["Eiche", "Eiche"])
            self.assertTrue(all(c.args[0].name == "eiche" for c in match.call_args_list))
            cut.clear()
            self.assertEqual(len(llm_bench.samples_from_slots(scan, catalog, Mock(), limit=1)), 1)
            self.assertEqual(cut, [(10, 20, 50, 60)])
        with patch.object(llm_bench, "load_photo", return_value=None), \
                self.assertRaises(SystemExit):
            llm_bench.samples_from_slots(scan, catalog, Mock(), limit=5)


def json_load(path):
    import json
    return json.loads(Path(path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
