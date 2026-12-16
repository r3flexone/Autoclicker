"""Gezielte Gegenproben: python tests/mutation_check.py [--case NAME].

Jeder Fall läuft zuerst unverändert, danach mit einer entfernten Sicherung in
einem frischen Prozess. Nur Assertion-Fehler erkennen einen Mutanten; Import-
fehler, übersprungene Tests und Timeouts sind keine erfolgreiche Gegenprobe.
Geändert wird ausschliesslich Funktionscode im Arbeitsspeicher, keine Datei.
Dies ist eine gezielte Regressionsprüfung, keine vollständige Mutationsanalyse.
"""

import argparse
import importlib
import inspect
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = "test_runtime_hardening.RuntimeHardeningTest."
STUDIO = "test_studio_close.StudioCloseTest."
CASES = {
    "browser-required": (
        "tests.all_tests", "smoke", "e.ok = False", "e.ok = True",
        "test_test_runner.TestRunnerTest.test_browser_lokal_optional_aber_als_pflicht_rot"),
    "double-contract-run": (
        "tests.root_tests", "collect", "continue", "pass",
        "test_test_runner.TestRunnerTest.test_discovery_entfernt_nur_den_vertragswrapper"),
    "pause-after-focus": (
        "autoclicker.runtime.actions", "_input_allowed",
        "if not state.pause_event.is_set():", "if True:",
        "test_input_synchronisation.InputSynchronisationTest"),
    "stop-after-delay-key": (
        "autoclicker.runtime.actions", "safe_key",
        "_humanize_delay(state)\n        if not _input_allowed(state, label):\n            return False",
        "_humanize_delay(state)",
        RUNTIME + "test_stopp_im_mikrodelay_verhindert_jede_eingabe"),
    # Beim Klick steht die zweite Prüfung am Anfang der Schleife, die nach einer
    # in der Bewegungspause abgewiesenen Eingabe wiederholt (Projektanalyse
    # 23.11.2026) — entschärft wird dieselbe Prüfung an ihrem neuen Ort.
    "stop-after-delay-click": (
        "autoclicker.runtime.actions", "safe_click",
        "        while True:\n            if not _input_allowed(state, label):\n"
        "                return False\n",
        "        while True:\n",
        RUNTIME + "test_stopp_im_mikrodelay_verhindert_jede_eingabe"),
    "worker-run-status": (
        "autoclicker.runtime.worker", "sequence_worker",
        "state.is_running = False", "state.is_running = True",
        RUNTIME + "test_worker_fehler_raeumt_lauf_und_log_auf"),
    "rescue-points": (
        "autoclicker.editors.sequence_studio.bridge_services",
        "BridgeServicesMixin._rescue_sequence",
        "sequence.points = palette_to_points(self.points)", "sequence.points = []",
        STUDIO + "test_rettung_ist_am_gemeldeten_pfad_vollstaendig_ladbar"),
    "close-rescues-scans": (
        "autoclicker.sequence_studio", "_save_scans_on_close",
        "rescue = bridge.scan_rescue_write()", "rescue = None",
        STUDIO + "test_schliessen_sichert_den_scan_entwurf_bei_fremder_aenderung"),
    "close-rescue-dirty": (
        "autoclicker.sequence_studio", "_save_scans_on_close",
        "if not bridge._scan_dirty:",
        "if answer.get('status', {}).get('kind') != 'err':",
        STUDIO + "test_schliessen_sichert_den_scan_entwurf_bei_fremd_geaenderter_sequenz"),
    # Eine Datei, die sich in der Sicherung nicht schreiben lässt, darf die
    # übrigen nicht kosten — und eine halbe Sicherung heisst nicht „gesichert".
    "rescue-continues": (
        "autoclicker.editors.sequence_studio.scan_library",
        "ScanLibraryMixin.scan_rescue_write",
        "missing.append(relative)", "return ScanRescue(None, (relative,))",
        STUDIO + "test_unvollstaendige_sicherung_laesst_originale_stehen_und_sagt_es"),
    "rescue-reports-missing": (
        "autoclicker.sequence_studio", "_report_rescue",
        "if not rescue.missing:", "if True:",
        STUDIO + "test_unvollstaendige_sicherung_laesst_originale_stehen_und_sagt_es"),
    "scan-write-error": (
        "autoclicker.persistence._scan_store", "write_scan",
        "return False", "return True",
        STUDIO + "test_scan_schreibfehler_bleibt_ungespeichert_und_ist_wiederholbar"),
    "export-partial-file": (
        "autoclicker.import_export", "export_bundle",
        'partial = target.with_name(target.name + ".part")', "partial = target",
        "test_import_export_security.ShareFolderTest."
        "test_fehlgeschlagener_export_laesst_das_alte_buendel_stehen"),
    "share-folder-fallback": (
        "autoclicker.import_export", "export_target",
        'return None, f"Teilen-Ordner nicht gefunden: {folder}"', 'return EXPORT_DIR, ""',
        "test_import_export_security.ShareFolderTest."
        "test_fehlender_teilen_ordner_weicht_nicht_auf_exports_aus"),
    "studio-window-position": (
        "autoclicker.sequence_studio", "main",
        "**_start_geometry(),", "",
        "test_studio_close.StudioStartGeometryTest."
        "test_start_uebergibt_die_lage_an_pywebview"),
    "studio-window-scale": (
        "autoclicker.sequence_studio", "window_geometry",
        "screen[0] / scale, screen[1] / scale", "screen[0], screen[1]",
        "test_studio_close.StudioStartGeometryTest."
        "test_skalierter_bildschirm_bleibt_mittig_und_passt"),
    # ESC gehört dem Spiel, ausser die Klick-Runde fragt gerade: holt das Backend
    # sie nicht wieder ab, ist die Taste nach der Runde systemweit tot.
    "escape-released": (
        "autoclicker.platforms.windows", "grab_escape",
        "user32.UnregisterHotKey(None, HOTKEY_RECLICK_KEEP)", "pass",
        "test_platforms.WindowsBackendTests."
        "test_windows_esc_wird_nur_bei_wechsel_an_und_abgemeldet"),
    "mouse-release-reported": (
        "autoclicker.platforms.windows", "install_mouse_hook",
        "if on_lbutton_up is not None:", "if False:",
        "test_platforms.WindowsBackendTests."
        "test_windows_maushook_meldet_druecken_und_loslassen"),
    "console-read-shows": (
        "autoclicker.utils.io", "safe_input",
        "    show_console()\n    flush_input_buffer()", "    flush_input_buffer()",
        "test_startup_editor.ConsoleHideTest.test_wer_liest_holt_die_konsole_zurueck"),
    "console-hide-visible": (
        "autoclicker.utils.console", "hide_console",
        "        if user32.IsWindowVisible(handle):\n            return False\n", "",
        "test_startup_editor.ConsoleHideTest."
        "test_bleibt_es_sichtbar_gilt_es_nicht_als_versteckt"),
    "import-rollback": (
        "autoclicker.import_export", "_ImportTransaction.rollback",
        "    for target, staged, previous, identity in reversed(self.moves):",
        "    for target, staged, previous, identity in ():",
        "test_import_export_security.ImportExportSecurityTest.test_failed_import_rolls_back_files"),
    "loader-scans": (
        "autoclicker.editors.sequence_editor.loader", "run_sequence_loader",
        "activate_sequence(state, seq)",
        "state.active_sequence = seq; state.points = seq.points",
        RUNTIME + "test_konsolen_loader_laedt_die_scans_der_sequenz"),
    "new-sequence-collision": (
        "autoclicker.editors.sequence_studio.bridge_services",
        "BridgeServicesMixin._save_move_folder",
        "if new_folder.exists():",
        "if old.exists() and new_folder.exists():",
        STUDIO + "test_neue_sequenz_ueberschreibt_keine_vorhandene"),
    "scan-block-skip": (
        "autoclicker.runtime.item_scan", "_scan_interrupted",
        "Rest des Blocks lief weiter.\n        return True",
        "Rest des Blocks lief weiter.\n        state.skip_step_event.clear()\n        return True",
        RUNTIME + "test_block_skip_im_immediate_scan_gilt_dem_ganzen_block"),
    "orderbook-outlier": (
        "market_analysis.orderbook", "_levels",
        'and plausible_price(entry["key"], reference)]', "]",
        "test_market_analysis.OutlierTest.test_ausreisser_im_buch_zaehlen_nicht"),
    "outlier-top": (
        "market_analysis.orderbook", "_flattering_top",
        'return (entry.get("buy", 0) > avg * OUTLIER_PRICE_FACTOR,', "return (False,",
        "test_market_analysis.OutlierTest.test_unplausibles_gebot_wird_durch_die_naechste_stufe_ersetzt"),
    "outlier-direction": (
        "market_analysis.orderbook", "_flattering_top",
        'entry.get("buy", 0) > avg * OUTLIER_PRICE_FACTOR,',
        'not plausible_price(entry.get("buy", 1), avg),',
        "test_market_analysis.OutlierTest.test_ein_schlechter_bestpreis_ist_ein_echter_preis"),
    "auto-cook-tax-per-hour": (
        "market_analysis.pricing", "_fishing_with_auto_cook",
        "effective_sell_price(other_id, market_map, item_info_map, other_per_hour)",
        "effective_sell_price(other_id, market_map, item_info_map, other_amount)",
        "test_market_analysis.ChainTest.test_rohrest_versteuert_je_stunde_nicht_je_stueck"),
    "auto-cook-side-items": (
        "market_analysis.pricing", "_fishing_with_auto_cook",
        "side_items = ((other_id, other_amount, channel.npc_price),)", "side_items = ()",
        "test_market_analysis.ChainTest.test_nebenprodukt_steht_in_der_kette"),
    "raw-fish-auto-cook": (
        "market_analysis.pricing", "resolve_chain",
        "if cooked_id is not None and cooked_id not in visited and AUTO_COOK_CHANCE > 0:",
        "if False:",
        "test_market_analysis.ChainTest.test_roher_fisch_kommt_mit_auto_cook_nur_teilweise_roh"),
    "purchase-reliability": (
        "market_analysis.pricing", "chain_reliability",
        "    if not self_sufficient:", "    if False:",
        "test_market_analysis.ReliabilityTest.test_zukauf_ist_der_preispuffer"),
    "weighted-loss": (
        "market_analysis.pricing", "weighted_gold",
        "if gold_h > 0 else gold_h", "if True else gold_h",
        "test_market_analysis.ReliabilityTest.test_ein_verlust_wird_nicht_kleiner"),
    "patience-whole-piece": (
        "market_analysis.orderbook", "patience_analysis",
        "lot = max(units_per_hour, 1.0)", "lot = units_per_hour",
        "test_market_analysis.OrderbookTest.test_geduld_wartet_auf_ein_ganzes_stueck"),
    "slow-chain-best-bid": (
        "market_analysis.orderbook", "bids_for_measurement",
        "if not levels or not 0 < units_per_hour < 1.0:", "if True:",
        "test_market_analysis.OrderbookTest.test_langsame_kette_misst_ohne_das_beste_gebot"),
    "ritual-global-factor": (
        "market_analysis.ritual", "ritual_power",
        "multiplier * curve.overall * modifier", "multiplier * modifier",
        "test_market_analysis.RitualPowerTest.test_kurve_trifft_die_patchnotes_und_das_spiel"),
    "ritual-half-purchase": (
        "market_analysis.ritual", "cheapest_purchase",
        "    if power < required:\n        return None\n", "    if not power:\n        return None\n",
        "test_market_analysis.RitualPowerTest.test_zu_wenig_angebote_sind_kein_sofortpreis"),
    "ritual-best-first": (
        "market_analysis.ritual", "evaluate",
        "-(row[\"now_rp_per_gold\"] or", "(row[\"now_rp_per_gold\"] or",
        "test_market_analysis.RitualPowerTest.test_mehr_rp_pro_gold_steht_oben"),
    "ritual-thin-average": (
        "market_analysis.ritual", "_item_row",
        "if average and day_power >= min_day_power else None", "if average else None",
        "test_market_analysis.RitualPowerTest.test_kaufgebot_braucht_handel_am_tag"),
    "ritual-outbid": (
        "market_analysis.ritual", "_item_row",
        "max(average, best_bid + 1)", "average",
        "test_market_analysis.RitualPowerTest.test_kaufgebot_stellt_sich_vorne_an"),
    "auto-learn-active-variant": (
        "autoclicker.runtime.item_scan", "_learn_against_known",
        "    if known_active:", "    if False:",
        RUNTIME + "test_auto_lernen_haengt_keine_variante_an_ein_eingeschaltetes_item"),
    # --- Projektanalyse vom 23.11.2026 ---
    "hotkey-burst-only-after-block": (
        "main", "_drop_burst",
        "    if duration < HOTKEY_BURST_SECONDS:\n        return False\n", "",
        # Gemessen am Start/Stopp dahinter: Beenden überlebte das Leeren auch
        # ohne die Sicherung (`hotkey-quit-survives-burst`), der Umschalter nicht.
        "test_startup_editor.HotkeyBurstTest.test_hilfe_und_start_stopp_kommen_beide_an"),
    "hotkey-quit-survives-burst": (
        "main", "_drop_burst", "    if HOTKEY_QUIT in dropped:", "    if False:",
        "test_startup_editor.HotkeyBurstTest."
        "test_nach_einem_blockierenden_handler_wird_verworfen_aber_beenden_bleibt"),
    "click-move-delay-asks": (
        "autoclicker.platforms.windows", "send_click",
        "if not wait_allowed(move_delay, allowed):", "if not wait_allowed(move_delay, None):",
        "test_platforms.WindowsBackendTests."
        "test_windows_stopp_in_der_bewegungspause_verhindert_den_klick"),
    "click-move-delay-asks-linux": (
        "autoclicker.platforms.linux_x11", "send_click",
        "if not wait_allowed(move_delay, allowed):", "if not wait_allowed(move_delay, None):",
        "test_platforms.LinuxBackendTests."
        "test_linux_stopp_in_der_bewegungspause_verhindert_den_klick"),
    "import-config-save-failure": (
        "autoclicker.import_export", "_import_bundle_config",
        "    if not save_config(merged):", "    if False:",
        "test_import_export_security.ImportExportSecurityTest."
        "test_gescheitertes_speichern_der_einstellungen_ist_ein_gescheiterter_import"),
    "calibration-counts-written": (
        "autoclicker.import_export", "calibrate_inventory",
        "not_written = _discount_unsaved(number, failed, with_slots)", "not_written = []",
        "test_import_export_security.ImportExportSecurityTest."
        "test_kalibrierung_zaehlt_nur_was_geschrieben_ist"),
    "history-run-limit-keeps-young": (
        "market_analysis.history", "_limit_runs",
        '"DELETE FROM runs WHERE tag < ? AND id NOT IN "',
        '"DELETE FROM runs WHERE ? IS NOT NULL AND id NOT IN "',
        "test_market_analysis.HistoryTest.test_das_lauflimit_loescht_keine_jungen_messwerte"),
    "market-export-atomic": (
        "market_analysis.pricing", "export_market_values",
        'partial = path + ".part"', "partial = path",
        "test_market_analysis.SaleValueTest."
        "test_ein_abgebrochener_export_laesst_die_alte_datei_stehen"),
    # --- Pruefung der Marktanalyse vom 29.11.2026 ---
    "anomaly-missing-side": (
        "market_analysis.pricing", "price_anomaly",
        "price > 0 and abs(price - avg)", "abs(price - avg)",
        "test_market_analysis.MarketRouteTest.test_fehlende_seite_ist_keine_preisanomalie"),
    "patience-side-yield": (
        "market_analysis.orderbook", "patience_analysis",
        "(revenue + side_per_unit - cost_per_unit)", "(revenue - cost_per_unit)",
        "test_market_analysis.OrderbookTest.test_geduld_rechnet_den_nebenertrag_mit"),
    "gathering-gold-in-chain": (
        "market_analysis.pricing", "_subchains",
        "        gold += part.gathering_gold\n", "",
        "test_market_analysis.ChainTest.test_gold_beute_der_zutat_zaehlt_in_der_kette"),
    "gathering-gold-whole-catch": (
        "market_analysis.pricing", "_fishing_with_auto_cook",
        "actions_needed * per_action, item_info_map)", "qty_needed, item_info_map)",
        "test_market_analysis.ChainTest.test_gold_beute_beim_fisch_zaehlt_den_ganzen_fang"),
    "plain-keeps-clan": (
        "market_analysis.recipes", "normalize_recipe",
        "speed_factor = (1.0 - clan_boost) * (1.0 - equipment)",
        "speed_factor = 1.0 - equipment",
        "test_market_analysis.RecipeTest.test_standard_ohne_ausruestung_behaelt_clan_und_beute"),
    "history-add-missing-columns": (
        "market_analysis.history", "_add_missing",
        "            if name not in present:", "            if False:",
        "test_market_analysis.HistoryTest.test_alte_datenbank_bekommt_die_neuen_spalten"),
    "summary-skips-purchase": (
        "market_analysis.history", "_legacy_summary",
        "AND instr(COALESCE(warnungen, ''), ?) = 0", "AND instr(COALESCE(warnungen, ''), ?) >= 0",
        "test_market_analysis.HistoryTest.test_verlauf_zeigt_die_selbst_farmbaren_je_lauf"),
    "gold-at-average-side-yield": (
        "market_analysis.orderbook", "gold_at_averages",
        "+ side - cost_per_hour)", "- cost_per_hour)",
        "test_market_analysis.OrderbookTest.test_gold_zum_schnitt_rechnet_wie_das_gebot"),
    "material-storage-logs": (
        "market_analysis.recipes", "cost_factor",
        "    if is_log_cut:\n", "    if False:\n",
        "test_market_analysis.RecipeTest.test_material_lager_spart_staemme_beim_planken_schneiden"),
    "without-storage-keeps-smelting": (
        "market_analysis.recipes", "normalize_recipe",
        "storage_factor=1.0 if without_storage else None", "storage_factor=None",
        "test_market_analysis.RecipeTest.test_ohne_lager_faellt_nur_das_lager_weg"),
    "mallet-plank-drop": (
        "market_analysis.pricing", "resolve_chain",
        "side_yield, side_items = bonus_drops(recipe, actions_needed, market_map, item_info_map)",
        "side_yield, side_items = 0.0, ()",
        "test_market_analysis.ChainTest.test_mallet_gibt_je_aktion_eine_planke_dazu"),
    "lamp-only-above-coal": (
        "market_analysis.pricing", "attach_coal_drops",
        'and (r.get("level") or 0) > (coal.get("level") or 0)):', "):",
        "test_market_analysis.ChainTest.test_lamp_gibt_kohle_bei_erz_ueber_kohle"),
    "without-tools-no-spoon": (
        "market_analysis.recipes", "normalize_recipe",
        "    if without_tools and skill_name in COST_MULTIPLIER_WITHOUT_TOOLS:", "    if False:",
        "test_market_analysis.RecipeTest.test_ohne_werkzeuge_spart_der_loeffel_nichts"),
    "day-verdict-tight": (
        "market_analysis.orderbook", "day_verdict",
        'else "knapp" if share >= DAY_TEST_TIGHT else "nein"', 'else "nein"',
        "test_market_analysis.OrderbookTest.test_24h_urteil_nach_dem_rest_vom_stundenwert"),
    "plank-bargain": (
        "market_analysis.recipes", "normalize_recipe",
        '        multiplier *= _upgrade_factor(skill_name, cost.get("Item"))\n', "",
        "test_market_analysis.RecipeTest.test_plank_bargain_streicht_das_gold_der_carpentry"),
    "delicate-only-three-flax": (
        "market_analysis.recipes", "apply_flax_saving",
        'item_info_map.get(c.get("Item"), {}).get("name") in DELICATE_MANUFACTURING_FLAX',
        '"flax" in str(item_info_map.get(c.get("Item"), {}).get("name", ""))',
        "test_market_analysis.RecipeTest.test_delicate_manufacturing_spart_nur_drei_flachsarten"),
    # Die Gegenstuecke in analysis.py (build_reason_df, build_chain_df) stehen nicht
    # hier: ihre Tests brauchen pandas, das die CI nicht installiert - uebersprungen
    # zaehlt als nicht erkannt.
    "clock-time-range": (
        "autoclicker.utils.parsing", "clock_time",
        "    if not (0 <= hour <= 23 and 0 <= minute <= 59):\n        return None\n", "",
        RUNTIME + "test_eine_unmoegliche_startzeit_haelt_den_lauf_nicht_an"),
    "ocr-language-codes": (
        "autoclicker.ocr", "language_codes",
        "mapped = table.get(code, code)", "mapped = code",
        RUNTIME + "test_tesseract_bekommt_die_sprache_als_lang"),
}


def run_check(name: str, mutated: bool) -> int:
    # Zwei Orte: das Repo-Wurzelverzeichnis fuer `autoclicker` und `tests`, und
    # `tests/root` fuer die Testmodule, die `CASES` beim Namen nennt.
    for _path in (ROOT, ROOT / "tests" / "root"):
        if str(_path) not in sys.path:
            sys.path.insert(0, str(_path))
    module_name, path, old, new, test = CASES[name]
    # Der Aufrufer startet jeden Lauf in einem eigenen Ordner, der danach
    # weggeräumt wird; Temp-Ordner der Testfälle entstehen darin mit.
    tempfile.tempdir = os.getcwd()
    suite = unittest.defaultTestLoader.loadTestsFromName(test)
    function_obj = importlib.import_module(module_name)
    for part in path.split("."):
        function_obj = getattr(function_obj, part)
    original = function_obj.__code__
    try:
        if mutated:
            source = textwrap.dedent(inspect.getsource(function_obj))
            if source.count(old) != 1:
                raise ValueError(f"Mutationsstelle nicht mehr eindeutig: {name}")
            namespace = dict(function_obj.__globals__)
            exec(compile(source.replace(old, new), f"<Gegenprobe {name}>", "exec"), namespace)
            # Auch zuvor importierte Funktionsreferenzen sehen den Mutanten.
            function_obj.__code__ = namespace[function_obj.__name__].__code__
        output = io.StringIO()
        result = unittest.TextTestRunner(stream=output).run(suite)
    finally:
        function_obj.__code__ = original
    if not result.testsRun or result.errors or result.skipped:
        print(output.getvalue())
        return 2
    if mutated:
        if result.failures:
            return 0
        print("LÜCKE: Der eingeschleuste Fehler bleibt grün.")
        return 1
    if not result.wasSuccessful():
        print(output.getvalue())
        return 2
    return 0


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case", choices=CASES, action="append")
    parser.add_argument("--kind", choices=("base", "mutated"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.kind:
        return run_check(args.case[0], args.kind == "mutated")
    error = 0
    environment = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    for name in args.case or CASES:
        for mode in ("base", "mutated"):
            # Jeder Lauf in einem eigenen, leeren Ordner — nie im Repo. Die
            # Pfade der App sind CWD-relativ, und die Testfaelle hier werden
            # beim Namen geladen, also ohne den Arbeitsordner von
            # `root_tests.main()`: ein Item-Scan-Fall schrieb so bei jeder
            # Gegenprobe `.run.json` in die echten Daten. `run_check` legt das
            # Repo selbst in `sys.path`.
            with tempfile.TemporaryDirectory(prefix="mutation_",
                                             ignore_cleanup_errors=True) as workdir:
                try:
                    run = subprocess.run(
                        [sys.executable, str(Path(__file__).resolve()),
                         "--case", name, "--kind", mode],
                        cwd=workdir, env=environment, capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=60)
                except subprocess.TimeoutExpired:
                    run = None
            if run is None:
                print(f"FEHLER {name}: Zeitlimit ({mode})", flush=True)
                error += 1
                break
            if run.returncode:
                print(f"FEHLER {name} ({mode})\n{run.stdout}\n{run.stderr}", flush=True)
                error += 1
                break
        else:
            print(f"ERKANNT {name}: Basis grün, Mutant durch Assertion rot", flush=True)
    return 1 if error else 0


if __name__ == "__main__":
    raise SystemExit(main())
