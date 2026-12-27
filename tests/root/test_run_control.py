"""Laufgrenzen, Countdown und Blocktests mit gestellten Systemeingaben."""

from contextlib import chdir, redirect_stdout
import io
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from test_support import install_platform_stubs

install_platform_stubs()

from autoclicker import handlers, llm_vision, persistence
from autoclicker.config import AppConfig
from autoclicker.models import (
    AutoClickerState, BossProfile, BossScanConfig, ElseConfig, LoopPhase, Sequence, SequenceStep,
)
from autoclicker.runtime import boss_detection, debug, status, steps, worker


class RunControlTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        self.enterContext(patch.dict(status._state, clear=True))
        self.enterContext(patch.object(status, "atomic_write"))
        self.enterContext(patch.object(status, "end_schedule"))
        self.enterContext(patch.object(worker, "set_console_title"))

    def _countdown(self, state, *, remote=False):
        # Den echten Countdown erst nach dem dazwischenliegenden Befehl
        # fortsetzen. Keine Uhr abwarten, kein Klick auf dem Desktop.
        with patch.object(handlers.threading, "Thread") as thread:
            self.assertTrue(handlers._start_countdown(state, time.time(), "jetzt", remote=remote))
            return thread.call_args.kwargs["target"]

    def test_countdown_sperrt_wechsel_und_blocktest_und_verschiebt_neuladen(self):
        seq = Sequence("A")
        state = AutoClickerState(active_sequence=seq)
        expire = self._countdown(state)
        with patch.object(handlers, "list_available_sequences", return_value=[]) as listing, \
                patch.object(handlers, "locate_step", return_value=(None, [], 0)) as locate, \
                patch.object(handlers, "load_sequence_file") as load:
            handlers.handle_switch(state)
            handlers.command_step_test(state, {})
            handlers.command_data(state, {})
            handlers.reload_if_pending(state)
            listing.assert_not_called()
            locate.assert_not_called()
            load.assert_not_called()
        self.assertTrue(state.data_reload_pending)
        self.assertIs(state.active_sequence, seq)
        with patch.object(handlers.threading, "Thread") as thread:
            expire()
            thread.return_value.start.assert_called_once()
        self.assertTrue(state.is_running)
        self.assertFalse(state.countdown_active)

    def test_countdown_startet_nie_eine_andere_sequenz_oder_nach_stopp(self):
        for change in ("Wechsel", "Stopp", "Fernstart ohne Fokus"):
            with self.subTest(change=change):
                state = AutoClickerState(active_sequence=Sequence("A"),
                                         config=AppConfig(window_focus_check=True))
                expire = self._countdown(state, remote=True)
                if change == "Wechsel":
                    state.active_sequence = Sequence("B")
                elif change == "Stopp":
                    handlers.command_stop(state, {})
                else:
                    state.config.window_focus_check = False
                with patch.object(handlers.threading, "Thread") as thread:
                    expire()
                    thread.assert_not_called()
                self.assertFalse(state.is_running or state.countdown_active)

    def test_countdown_und_blocktest_lassen_alte_boss_antwort_gesperrt(self):
        state = AutoClickerState(active_sequence=Sequence("A"), llm_thread=Mock())
        state.llm_thread.is_alive.return_value = True
        state.stop_event.set()
        with patch.object(handlers.threading, "Thread") as thread, \
                patch.object(handlers, "locate_step", return_value=(None, [], 0)) as locate:
            self.assertFalse(handlers._start_countdown(state, time.time(), "jetzt"))
            self.assertTrue(state.stop_event.is_set())
            handlers.command_step_test(state, {})
            self.assertTrue(state.stop_event.is_set())
            self.assertFalse(state.is_running or state.countdown_active)
            locate.assert_not_called()
            thread.assert_not_called()

    def _boss_run(self, *, library=False):
        state = AutoClickerState(active_sequence=Sequence("A"), is_running=True,
                                 config=AppConfig(llm_enabled=True, llm_retry_count=2,
                                                  boss_learn_global=library))
        scan = BossScanConfig("Wache", bosses=[BossProfile("Drache")], owner_sequence="A",
                              use_llm=True, llm_fallback=False)
        state.boss_scans[scan.name] = scan
        return state, scan

    def test_spaete_antwort_schreibt_nach_stopp_in_keine_bibliothek(self):
        # Nach dem Join-Timeout steht der Worker schon still. Der HTTP-Aufruf
        # kann erst zurückkehren, wenn der Start von B bearbeitet wurde.
        state, scan = self._boss_run(library=True)
        original = state.active_sequence
        sent, release = threading.Event(), threading.Event()
        results = []

        def answer(*args):
            sent.set()
            if not release.wait(5):
                raise TimeoutError("Die gestellte Antwort wurde nicht freigegeben.")
            return True, "Waldgeist", 35

        def recognize():
            results.append(boss_detection._execute_llm_boss_detection(
                state, scan, object(), False, list(scan.bosses)))

        with tempfile.TemporaryDirectory() as folder, chdir(folder), \
                patch.object(boss_detection, "_llm_answer", side_effect=answer), \
                patch.object(handlers, "launch_worker") as launch:
            path = persistence.sequence_file("B")
            path.parent.mkdir(parents=True, exist_ok=True)
            persistence.save_sequence_file(Sequence("B", init_steps=[SequenceStep(wait_only=True)]), path)
            state.llm_thread = threading.Thread(target=recognize)
            state.llm_thread.start()
            try:
                self.assertTrue(sent.wait(3))
                handlers.command_stop(state, {})
                with state.lock:
                    state.is_running = False
                handlers.command_start(state, {"file": str(path)})
            finally:
                release.set()
                state.llm_thread.join(5)
            self.assertFalse(state.llm_thread.is_alive())
            self.assertEqual(results, [None])
            self.assertIs(state.active_sequence, original)
            self.assertIs(state.boss_scans["Wache"], scan)
            self.assertEqual(state.pending_new_bosses, [])
            self.assertEqual(state.boss_library, [])
            self.assertEqual(list(Path("sequences").rglob("bibliothek.json")), [])
            launch.assert_not_called()

    def test_alte_boss_anfrage_sperrt_jeden_wechsel_vor_dem_laden(self):
        state, scan = self._boss_run()
        state.is_running = False
        state.stop_event.set()
        state.llm_thread = Mock()
        state.llm_thread.is_alive.return_value = True
        state.next_start = ("B", 5, "A")
        with patch.object(handlers, "load_sequence_file") as load, \
                patch.object(handlers, "find_sequence_path") as find, \
                patch.object(handlers, "locate_step") as locate, \
                patch.object(handlers, "_remote_permission", return_value=(object(), "")), \
                patch.object(handlers, "_remote_target", return_value=(time.time() + 10, "")), \
                patch("autoclicker.remote.settings.sequence_for", return_value="B"):
            for command in (handlers.command_start, handlers.command_start_from,
                            handlers.command_start_manual, handlers.command_schedule):
                command(state, {"file": "b.json", "time": "+30s"})
            accepted, reason, _ = handlers.remote_start(state, {"word": "b"})
            self.assertFalse(accepted)
            self.assertIn("Boss-Erkennung", reason)
            handlers.start_next_if_pending(state)
            handlers.command_data(state, {})
            handlers.reload_if_pending(state)
            handlers.handle_toggle(state)
            self.assertTrue(state.data_reload_pending and state.stop_event.is_set())
            self.assertIsNone(state.next_start)
            self.assertIs(state.boss_scans["Wache"], scan)
            self.assertFalse(state.step_mode or state.is_running or state.countdown_active)
            load.assert_not_called()
            locate.assert_not_called()
            find.assert_not_called()
            state.llm_thread.is_alive.return_value = False
            load.return_value = Sequence("A")
            with patch.object(handlers, "activate_sequence") as activate:
                handlers.reload_if_pending(state)
                activate.assert_called_once_with(state, load.return_value)
            self.assertFalse(state.data_reload_pending)

    def test_nach_stopp_weder_aufwaermen_noch_wiederholen_oder_lernen(self):
        for response in ((False, "Timeout nach 30s", 30000), (True, "KEIN_BOSS", 1),
                         (True, "Waldgeist", 35), (True, "Drache", 35)):
            with self.subTest(response=response):
                state, scan = self._boss_run()

                def answer(**kwargs):
                    state.stop_event.set()
                    return response

                with patch.object(llm_vision, "analyze_image", side_effect=answer) as ask, \
                        patch.object(persistence, "save_boss_scan") as save, \
                        patch.object(boss_detection, "take_screenshot") as shot:
                    result = boss_detection._execute_llm_boss_detection(
                        state, scan, object(), False, list(scan.bosses))
                self.assertIsNone(result)
                ask.assert_called_once()
                shot.assert_not_called()
                save.assert_not_called()
                self.assertEqual([b.name for b in scan.bosses], ["Drache"])
                self.assertFalse(state.pending_new_bosses)

    def test_ersetzte_sequenz_oder_scan_loest_weder_aktion_noch_ersatz_aus(self):
        for change in ("Sequenz", "Scan"):
            for asynchronous in (True, False):
                with self.subTest(change=change, asynchronous=asynchronous):
                    state, scan = self._boss_run()
                    state.config.llm_async = False
                    step = SequenceStep(boss_scan="Wache", else_config=ElseConfig(action="key", key="x"))

                    def answer(**kwargs):
                        with state.lock:
                            if change == "Sequenz":
                                state.active_sequence = Sequence("A")   # derselbe Name genügt nicht
                            else:
                                state.boss_scans["Wache"] = BossScanConfig("Wache")
                        return True, "Waldgeist", 35

                    with patch.object(llm_vision, "analyze_image", side_effect=answer) as ask, \
                            patch.object(boss_detection, "take_screenshot", return_value=object()), \
                            patch.object(boss_detection, "check_failsafe", return_value=False), \
                            patch.object(boss_detection, "_check_profile_match") as template, \
                            patch.object(boss_detection, "_execute_boss_action") as action, \
                            patch.object(boss_detection, "_maybe_execute_async_else") as otherwise, \
                            patch.object(steps, "_execute_boss_action") as sync_action, \
                            patch.object(steps, "execute_else_action") as sync_else, \
                            patch.object(persistence, "save_boss_scan") as save:
                        if asynchronous:
                            boss_detection._boss_async_thread(state, step, 1, 1, "LOOP")
                        else:
                            self.assertFalse(steps._execute_boss_scan_step(state, step, 1, 1, "LOOP"))
                        ask.assert_called_once()
                        for call in (save, template, action, otherwise, sync_action, sync_else):
                            call.assert_not_called()
                    self.assertEqual([b.name for b in scan.bosses], ["Drache"])
                    self.assertFalse(state.pending_new_bosses)

    def test_fernstart_verlangt_einen_fenstertitel(self):
        state = AutoClickerState(config=AppConfig(window_focus_check=True))
        for title in ("", " \t ", None):
            with self.subTest(title=title):
                state.config.window_focus_title = title
                self.assertIn("Fenstertitel", handlers._remote_busy(state))
        state.config.window_focus_title = "Spiel"
        self.assertEqual(handlers._remote_busy(state), "")

    def test_blocktest_bleibt_stoppbar_ohne_manuelles_gate(self):
        state = AutoClickerState(step_mode=True, step_via_studio=True, run_from_studio=True)
        seq = Sequence("Probe", init_steps=[SequenceStep(key_press="space", breakpoint=True)])
        entered = threading.Event()
        called = []

        def wait_for_stop(st, key, label):
            called.append((threading.current_thread(), key, st.is_running))
            entered.set()
            st.stop_event.wait(3)
            return False

        with patch.object(handlers, "locate_step", return_value=(seq, seq.init_steps, 0)), \
                patch.object(debug, "_gate_studio", return_value="stop") as gate, \
                patch.object(steps, "check_failsafe", return_value=False), \
                patch.object(steps, "safe_key", side_effect=wait_for_stop):
            thread = handlers.command_step_test(state, {})
            self.assertIsNotNone(thread)
            try:
                self.assertTrue(entered.wait(2))
                handlers.command_stop(state, {})
            finally:
                thread.join(2)
            self.assertFalse(thread.is_alive())
            self.assertEqual(called, [(thread, "space", True)])
            gate.assert_not_called()
        self.assertFalse(state.is_running or state.block_test_active)
        self.assertTrue(state.step_mode and state.step_via_studio and seq.init_steps[0].breakpoint)

    def test_boss_blocktest_hinterlaesst_keinen_eigenen_llm_thread(self):
        state = AutoClickerState(config=AppConfig(llm_enabled=True, llm_async=True))
        state.boss_scans["Boss"] = BossScanConfig("Boss", (0, 0, 10, 10), use_llm=True)
        self.assertTrue(boss_detection._should_run_async(state, "Boss"))
        state.block_test_active = True
        self.assertFalse(boss_detection._should_run_async(state, "Boss"))

    def test_sanftes_ende_und_zeitlimit_gewinnen_auch_gegen_neustart_und_skip(self):
        for event in ("skip_cycle_event", "restart_event"):
            for limit in (False, True):
                with self.subTest(event=event, limit=limit):
                    state = AutoClickerState(config=AppConfig(session_max_hours=1))
                    state.start_time = time.time()
                    seq = Sequence("A", total_cycles=0, next_sequence="B", loop_phases=[
                        LoopPhase("L", [SequenceStep(wait_only=True)])])
                    calls = []

                    def signal(st, *args):
                        calls.append(1)
                        if len(calls) > 1:
                            st.stop_event.set()       # Gegenprobe begrenzen
                        if limit:
                            st.start_time -= 7200
                        else:
                            st.finish_event.set()
                        getattr(st, event).set()
                        return False

                    with patch.object(worker, "execute_step", side_effect=signal):
                        worker._run_main_loop(state, seq, {}, threading.Lock(), False)
                    self.assertEqual(len(calls), 1)
                    self.assertFalse(state.stop_event.is_set())
                    self.assertEqual(state.session_limit_hit, limit)
                    self.assertEqual(worker._follow_up(state, seq) is None, limit)

    def test_zeitlimit_in_init_einzelzyklus_und_end_verhindert_die_folge(self):
        for boundary in ("INIT", "L #1/1", "END"):
            with self.subTest(boundary=boundary):
                seq = Sequence("A", next_sequence="B",
                               init_steps=[SequenceStep(wait_only=True)],
                               loop_phases=[LoopPhase("L", [SequenceStep(wait_only=True)])],
                               end_steps=[SequenceStep(wait_only=True)])
                state = AutoClickerState(active_sequence=seq, is_running=True,
                                         config=AppConfig(session_max_hours=1))
                calls = []

                def expire(st, step, n, total, phase):
                    calls.append((phase, st.session_limit_hit))
                    if phase == boundary:
                        st.start_time -= 7200
                    return True

                with patch.object(worker, "execute_step", side_effect=expire):
                    worker.sequence_worker(state)
                self.assertEqual(calls[-1], ("END", boundary != "END"))
                self.assertEqual(len(calls), 2 if boundary == "INIT" else 3)
                self.assertTrue(state.session_limit_hit)
                self.assertIsNone(state.next_start)
