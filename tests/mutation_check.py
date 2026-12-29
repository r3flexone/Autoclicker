"""Gezielte Gegenproben: python tests/mutation_check.py [--case NAME].

Jeder Fall läuft zuerst unverändert, danach mit einer entfernten Sicherung in
einem frischen Prozess. Nur Assertion-Fehler erkennen einen Mutanten; Import-
fehler, übersprungene Tests und Timeouts sind keine erfolgreiche Gegenprobe.
Geändert wird ausschliesslich Funktionscode im Arbeitsspeicher, keine Datei.
Dies ist eine gezielte Regressionsprüfung, keine vollständige Mutationsanalyse.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import importlib
import importlib.util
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
# Je Prozess. Mit mehreren Fällen gleichzeitig startet jeder langsamer als allein;
# 60 s reichten nacheinander knapp und wären parallel ein Zufallsfehler.
TIMEOUT = 120
RUNTIME = "test_runtime_hardening.RuntimeHardeningTest."
RUN_CONTROL = "test_run_control.RunControlTest."
STUDIO = "test_studio_close.StudioCloseTest."
TRANSACTION = "test_studio_transactions.StudioTransactionTest."
PERSISTENCE = "test_editor_persistence_regressions.EditorPersistenceTest."
SCAN_EDIT = "test_editor_persistence_regressions.StudioScanEditingTest."
BOARD_EDIT = "test_editor_persistence_regressions.StudioBoardEditingTest."
DETECTION = "test_editor_persistence_regressions.StudioDetectionFieldsTest."
REMOTE_CHECK = "test_editor_persistence_regressions.StudioRemoteCheckTest."
SHARE_DIALOG = "test_editor_persistence_regressions.StudioShareDialogTest."
REMOTE_ORDER = "test_startup_editor.RemoteOrderTest."
TOOL_SCRIPTS = "test_runtime_hardening.ToolScriptTest."
IMPORT_SECURITY = "test_import_export_security.ImportExportSecurityTest."
WINDOWS_BACKEND = "test_platforms.WindowsBackendTests."
MARKET_START = "test_market_analysis.MarketStartTest."
LLM_STUDIO = "test_llm_studio.LlmStudioTest."
MARKET_CATALOG = "test_market_catalog.MarketCatalogTest."
CASES = {
    "market-catalog-aliases": (
        "autoclicker.catalog", "catalog_data", "{**previous, **data}", "data",
        MARKET_CATALOG + "test_neuerer_export_ergaenzt_den_bestand_ohne_eigene_daten_zu_aendern"),
    "market-catalog-source": (
        "autoclicker.catalog", "catalog_data", "not _from_game(local) or ", "",
        MARKET_CATALOG + "test_neuerer_manueller_abruf_und_andere_spiele_bleiben_eigenstaendig"),
    "market-catalog-cache": (
        "autoclicker.catalog", "load_catalog", "_signature(MARKET_CATALOG)", "None",
        MARKET_CATALOG + "test_cache_folgt_beiden_dateien_und_uebersteht_kaputte_marktdaten"),
    "llm-type-filter": (
        "autoclicker.llm_vision", "_item_proposal",
        "candidates = groups.get(kind)", "candidates = candidates",
        LLM_STUDIO + "test_zweite_frage_sieht_nur_die_erkannte_art"),
    "llm-unknown-type": (
        "autoclicker.llm_vision", "_item_proposal", "if not kind:", "if False:",
        LLM_STUDIO + "test_falsche_art_und_unbekanntes_ergebnis_uebernehmen_keinen_namen"),
    "catalog-german-name": (
        "autoclicker.catalog", "Catalog.match", " or self._aliases.get(key(name))", "",
        LLM_STUDIO + "test_deutsche_namen_verweisen_auf_dasselbe_item"),
    "llm-stat-tokens": (
        "autoclicker.llm_stats", "request", 'usage.get("total_tokens")', "None",
        LLM_STUDIO + "test_zwei_http_anfragen_ein_ergebnis_und_tokenverbrauch"),
    "llm-stat-timeouts": (
        "autoclicker.llm_stats", "request", "timeouts=int(timeout)", "timeouts=0",
        LLM_STUDIO + "test_timeout_aufwaermen_und_ollama_zahlen_getrennt"),
    "browser-required": (
        "tests.all_tests", "smoke", "e.ok = False", "e.ok = True",
        "test_test_runner.TestRunnerTest.test_browser_lokal_optional_aber_als_pflicht_rot"),
    "double-contract-run": (
        "tests.root_tests", "_files", "if not (without_contract and file.name == CONTRACT_WRAPPER)", "if True",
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
    "studio-rollback": (
        "autoclicker.persistence.transactions", "_commit",
        "before.rename(old)", "pass",
        TRANSACTION + "test_ordnerwechsel_scheitert_nach_sicherung"),
    "studio-recovery": (
        "autoclicker.persistence.transactions", "_recover",
        '(job / "before").rename(old)', "pass",
        TRANSACTION + "test_abbruch_zwischen_den_beiden_umbenennungen"),
    "studio-last-write": (
        "autoclicker.editors.sequence_studio.scan_library", "ScanLibraryMixin._write_scans",
        "errors.extend(self._detection_save(staged))", "self._detection_save(staged)",
        TRANSACTION + "test_letzte_datei_scheitert_und_wiederholung_gelingt"),
    "studio-backup-copy": (
        "autoclicker.editors.sequence_studio.bridge_workbench", "BridgeWorkbenchMixin._copy_backup",
        "seq.next_sequence = name", "pass",
        TRANSACTION + "test_sicherung_als_eigene_kopie_mit_bildern"),
    "import-backup": (
        "autoclicker.import_export", "_ImportTransaction.install",
        "transactions.backup_sequence(target)", "pass",
        IMPORT_SECURITY + "test_ersetzender_import_sichert_den_bisherigen_ordner_vollstaendig"),
    "import-write-lock": (
        "autoclicker.import_export", "import_bundle",
        "with lock, _ImportTransaction()", "with _ImportTransaction()",
        IMPORT_SECURITY + "test_import_sperrt_fremde_schreiber_bis_zum_ordnerwechsel"),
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
        "BridgeServicesMixin._write_document",
        "if old != new and new_folder.exists():",
        "if old.exists() and old != new and new_folder.exists():",
        STUDIO + "test_neue_sequenz_ueberschreibt_keine_vorhandene"),
    "scan-block-skip": (
        "autoclicker.runtime.item_scan", "_scan_interrupted",
        "Rest des Blocks lief weiter.\n        return True",
        "Rest des Blocks lief weiter.\n        state.skip_step_event.clear()\n        return True",
        RUNTIME + "test_block_skip_im_immediate_scan_gilt_dem_ganzen_block"),
    "fish-route-measured": (
        "market_analysis.analysis", "choose_fish_routes",
        "if values[1] > values[0]:", "if False:",
        "test_market_analysis.MeasurementRankingTest."
        "test_fisch_nimmt_den_besseren_weg_wie_der_farmplaner"),
    "fish-route-same-basis": (
        "market_analysis.analysis", "choose_fish_routes",
        "values = [_num(r[\"Gold/h (Eigenherstellung)\"]) for r in (row, cook)]",
        "values = [_num(v) for v in values]",
        "test_market_analysis.MeasurementRankingTest."
        "test_fischweg_ohne_buch_vergleicht_papier_mit_papier"),
    "planner-fish-once": (
        "market_analysis.planner", "rank",
        "if r[\"gold\"] > trip[cooked.get(r[\"id\"])] + 1e-6", "",
        "test_market_analysis.FarmPlannerTest."
        "test_fischzug_steht_nicht_roh_und_gekocht_in_der_liste"),
    "ritual-farm-no-purchase": (
        "market_analysis.planner", "_farmed_power",
        "if any(quantity > 1e-12", "if False and any(quantity > 1e-12",
        "test_market_analysis.FarmPlannerTest.test_ritual_farmen_opfern_gegen_verkaufen"),
    "ritual-farm-drops": (
        "market_analysis.planner", "_farmed_power",
        "+ drops)", ")",
        "test_market_analysis.FarmPlannerTest.test_ritual_farmen_nimmt_je_ziel_den_besten_weg"),
    "ritual-farm-offer-limit": (
        "market_analysis.planner", "_spend",
        "pieces = min(amount, gold / price)", "pieces = gold / price",
        "test_market_analysis.FarmPlannerTest.test_ritual_farmen_opfern_gegen_verkaufen"),
    "smelting-excluded-whole-bar": (
        "market_analysis.recipes", "normalize_recipe",
        "if ingredients & excluded_cost_items:", "if False:",
        "test_market_analysis.FarmPlannerTest.test_schmelzmagie_spart_auch_die_kohle"),
    "planner-usual-cap": (
        "market_analysis.planner", "rank",
        "if high_items & {item, *way[3]}:", "if False:",
        "test_market_analysis.FarmPlannerTest.test_gebote_zaehlen_hoechstens_zum_ueblichen_preis"),
    "planner-usual-low": (
        "market_analysis.planner", "usual_prices",
        "price=median(lows)", "price=median(averages)",
        "test_market_analysis.FarmPlannerTest.test_ueblicher_preis_ist_der_median_der_tagestiefs"),
    "planner-volume-sides": (
        "market_analysis.planner", "_quote",
        'supply=sum(n for _, n in p["asks"])', 'supply=sum(n for _, n in p["bids"])',
        "test_market_analysis.FarmPlannerTest.test_planer_nennt_gebote_und_angebote_ueber_alle_stufen"),
    "ritual-farm-few-items": (
        "market_analysis.planner", "_shop",
        "for _ in range(MAX_OFFERINGS):", "for _ in offers:",
        "test_market_analysis.FarmPlannerTest.test_ritual_farmen_kauft_hoechstens_drei_items"),
    "lamp-amethyst": (
        "market_analysis.pricing", "attach_coal_drops",
        'if (r["skill"] == "Mining" and r is not coal',
        'if (r["skill"] == "Mining" and str(r["name"]).endswith("_ore") and r is not coal',
        "test_market_analysis.ChainTest.test_detailfenster_vom_25_12_2026"),
    "own-drops-only-if-better": (
        "market_analysis.pricing", "use_own_drops",
        "return own if gold_per_hour(own) > gold_per_hour(chain) else chain", "return own",
        "test_market_analysis.ChainTest.test_kohle_der_lampe_wird_verkauft_wenn_das_mehr_bringt"),
    "planner-own-drops": (
        "market_analysis.planner", "rank",
        "for way in (path, _use_own_drops(item, path, data)):", "for way in (path,):",
        "test_market_analysis.ChainTest.test_kohle_der_lampe_geht_zuerst_in_den_barren"),
    "planner-own-drops-no-fish": (
        "market_analysis.planner", "_use_own_drops",
        ' or (data["cook"] and str(i) in data["fish"])', "",
        "test_market_analysis.FarmPlannerTest.test_fischzug_bewertet_beifang_einmal"),
    "ingredient-books": (
        "market_analysis.analysis", "main",
        "    preload_ingredient_books(all_recipes_best, market_map, item_info_map)\n", "",
        "test_market_analysis.MeasurementRankingTest.test_zutat_mit_duennem_ersten_angebot_bleibt_kaufbar"),
    "orderbook-pace": (
        "market_analysis.analysis", "_pace_request",
        "if remaining > 0:", "if False:",
        "test_market_analysis.MeasurementRankingTest.test_abrufe_halten_den_takt_und_bleiben_unter_dem_limit"),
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
        "market_analysis.ritual", "_optimal_counts",
        "    if powers[-1] < required:\n        return None\n",
        "    required = min(required, powers[-1])\n",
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
        "market_analysis.pricing", "write_json_atomic",
        'partial = path + ".part"', "partial = path",
        "test_market_analysis.SaleValueTest."
        "test_ein_abgebrochener_export_laesst_die_alte_datei_stehen"),
    "market-catalog-atomic": (
        "market_analysis.pricing", "write_json_atomic",
        'partial = path + ".part"', "partial = path",
        MARKET_CATALOG + "test_leer_fehlerhaft_oder_gesperrt_erhaelt_den_letzten_guten_stand"),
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
    "history-no-zero-price": (
        "market_analysis.history", "write_items",
        "(_number(z.get(s)) or None)", "_number(z.get(s))",
        "test_market_analysis.HistoryTest.test_fehlendes_gebot_oder_angebot_ist_kein_preis_von_null"),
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
    # Die zehn Lücken aus dem Abdeckungsbericht vom 19.12.2026: Sicherungen,
    # die bis dahin in keinem Test vorkamen.
    "emergency-brake-threshold": (
        "autoclicker.runtime.steps", "_handle_color_wait_timeout",
        "if max_consec > 0 and consec >= max_consec:",
        "if max_consec > 0 and consec > max_consec:",
        RUNTIME + "test_notbremse_greift_genau_beim_n_ten_timeout_in_folge"),
    "click-missing-id": (
        "autoclicker.persistence.sequences", "_resolve_click",
        "if step.point_id is None and block_type(step) not in (BLOCK_CLICK, BLOCK_WAIT_CLICK):",
        "if step.point_id is None:",
        RUNTIME + "test_klick_ohne_punkt_bleibt_auch_nach_dem_laden_aus"),
    "focus-before-press": (
        "autoclicker.runtime.actions", "_send_guarded_click",
        " or not _target_active(state)", "",
        RUNTIME + "test_fokusverlust_zwischen_mausbewegung_und_klick"),
    "click-limit-confirm": (
        "autoclicker.runtime.actions", "safe_click",
        "_click_limit_reached(state, sent=True)", "pass",
        RUNTIME + "test_klicklimit_sperrt_auch_bestaetigung_und_parallele_aktionen"),
    "scan-error-no-else": (
        "autoclicker.runtime.steps", "_item_scan_step",
        "if not scan_results and (report.failed or report.interrupted):", "if False:",
        RUNTIME + "test_scan_fehler_ist_kein_leertreffer_fuer_else"),
    "immediate-best": (
        "autoclicker.runtime.steps", "_item_scan_step",
        " and mode != SCAN_MODE_BEST", "",
        RUNTIME + "test_best_vergleicht_auch_mit_sofortklick_alle_slots"),
    "learner-preserves-edits": (
        "autoclicker.persistence.item_scans", "save_item_scan",
        "if if_unchanged and _current_digest(path) != config.source_digest:", "if False:",
        RUNTIME + "test_auto_lernen_bewahrt_neuere_studio_aenderungen_und_loeschungen"),
    "click-limit-stops": (
        "autoclicker.runtime.actions", "_click_limit_reached",
        "if limit is None or state.total_clicks < limit:",
        "if True:",
        RUNTIME + "test_klicklimit_stoppt_beim_erreichen_ohne_weiteren_klick"),
    "sweep-presets": (
        "autoclicker.persistence.sweep", "collect_files",
        "        (ITEM_PRESETS_DIR, _rt_items),\n        (SLOT_PRESETS_DIR, _rt_slots),\n", "",
        PERSISTENCE + "test_start_durchgang_raeumt_jede_dateiart_der_echten_struktur_auf"),
    "sweep-backup-first": (
        "autoclicker.persistence.sweep", "_write",
        "    if not backup.exists():", "    if False:",
        PERSISTENCE + "test_start_durchgang_raeumt_jede_dateiart_der_echten_struktur_auf"),
    "market-value-all-best": (
        "autoclicker.runtime.item_scan", "_filter_scan_results",
        "if values:", "if False:",
        RUNTIME + "test_marktwert_entscheidet_auch_in_den_modi_all_und_best"),
    "mailbox-max-age": (
        "autoclicker.mailbox", "fetch_command",
        "if age > MAX_AGE:", "if False:",
        RUNTIME + "test_briefkasten_verwirft_alte_und_kaputte_befehle"),
    "studio-move-click-point": (
        "autoclicker.editors.sequence_studio.scan_interaction",
        "ScanInteractionMixin.scan_move",
        "slot.click_pos = (slot.click_pos[0] + dx, slot.click_pos[1] + dy)", "pass",
        SCAN_EDIT + "test_verschieben_nimmt_flaeche_und_klickpunkt_mit_und_ist_ein_schritt"),
    "studio-delete-file": (
        "autoclicker.editors.sequence_studio.scan_library", "ScanLibraryMixin._remove_retired_scans",
        "(staged / relative).unlink(missing_ok=True)", "pass",
        SCAN_EDIT + "test_boss_und_icon_scan_loeschen_entfernt_die_datei"),
    "studio-item-delete-scan": (
        "autoclicker.editors.sequence_studio.scan_learning",
        "ScanLearningMixin.scan_item_delete", "self._sync_objects()", "pass",
        SCAN_EDIT + "test_item_loeschen_nimmt_es_aus_dem_scan_und_laesst_die_vorlage_liegen"),
    "block-test-while-running": (
        "autoclicker.handlers", "command_step_test",
        "if _block_if_recording(state) or _block_if_running(state):",
        "if _block_if_recording(state):",
        RUNTIME + "test_block_test_laeuft_nicht_neben_aufnahme_oder_lauf"),
    "block-test-no-gate": (
        "autoclicker.runtime.debug", "step_gate",
        "if state.block_test_active:", "if False:",
        RUN_CONTROL + "test_blocktest_bleibt_stoppbar_ohne_manuelles_gate"),
    "countdown-target": (
        "autoclicker.handlers", "_countdown_ready",
        "state.active_sequence is not planned or ", "",
        RUN_CONTROL + "test_countdown_startet_nie_eine_andere_sequenz_oder_nach_stopp"),
    "countdown-llm-guard": (
        "autoclicker.handlers", "_start_countdown",
        "if _llm_active(state):", "if False:",
        RUN_CONTROL + "test_countdown_und_blocktest_lassen_alte_boss_antwort_gesperrt"),
    "llm-late-start": (
        "autoclicker.handlers", "command_start",
        "if _block_if_running(state):", "if False:",
        RUN_CONTROL + "test_spaete_antwort_schreibt_nach_stopp_in_keine_bibliothek"),
    "llm-late-stop": (
        "autoclicker.runtime.boss_detection", "BossScanContext.current_locked",
        "not state.stop_event.is_set() and ", "",
        RUN_CONTROL + "test_nach_stopp_weder_aufwaermen_noch_wiederholen_oder_lernen"),
    "llm-late-scan": (
        "autoclicker.runtime.boss_detection", "BossScanContext.current_locked",
        "and state.boss_scans.get(self.name) is self.scan", "",
        RUN_CONTROL + "test_ersetzte_sequenz_oder_scan_loest_weder_aktion_noch_ersatz_aus"),
    "session-limit-skip": (
        "autoclicker.runtime.worker", "_Cycles._cycle_end",
        "if _check_session_limit(state) or state.finish_event.is_set():", "if False:",
        RUN_CONTROL + "test_sanftes_ende_und_zeitlimit_gewinnen_auch_gegen_neustart_und_skip"),
    "session-limit-end": (
        "autoclicker.runtime.worker", "sequence_worker",
        "_check_session_limit(state)", "pass",
        RUN_CONTROL + "test_zeitlimit_in_init_einzelzyklus_und_end_verhindert_die_folge"),
    "import-scan-named-sequence": (
        "autoclicker.import_export", "_remap_sequence_folder",
        'if rel_path == ("sequence.json",):', 'if path.name == "sequence.json":',
        "test_import_export_security.ImportExportSecurityTest.test_scan_namens_sequence_wird_beim_umrechnen_nicht_ausgelassen"),
    "humanize-after-boot": (
        "autoclicker.runtime.actions", "_humanize_check_break",
        "state.humanize_last_break is None", "(state.humanize_last_break or 0) <= 0",
        RUNTIME + "test_humanize_pause_auch_kurz_nach_dem_systemstart"),
    "llm-stat-lock": (
        "autoclicker.llm_stats", "_add", "with _write_lock, closing(", "with closing(",
        LLM_STUDIO + "test_statistik_verliert_keine_parallelen_aufrufe"),
    "humanize-break-interval": (
        "autoclicker.runtime.actions", "_humanize_check_break",
        "if now - state.humanize_last_break < interval_sec:", "if False:",
        RUNTIME + "test_humanize_pause_erst_nach_dem_intervall_und_nur_einmal"),
    # Ein gelöschter Boss-/Icon-Scan galt als „nichts erkannt“ und löste das ELSE
    # aus (19.12.2026) — er ist ein Fehler der Einrichtung, der Block entfällt.
    "missing-scan-no-else": (
        "autoclicker.runtime.steps", "_special_step",
        "missing = _missing_scan(state, step)", "missing = None",
        RUNTIME + "test_fehlender_scan_ueberspringt_den_block_ohne_else"),
    "delete-names-users": (
        "autoclicker.editors.sequence_studio.scan_contract", "scan_users",
        "if any(getattr(step, field, None) == name for field in fields)]", "if False]",
        SCAN_EDIT + "test_scan_loeschen_nennt_die_bloecke_die_ihn_noch_rufen"),
    "park-position-checked": (
        "autoclicker.config", "_park_position_valid",
        "return (isinstance(value, (list, tuple)) and len(value) == 2",
        "return (isinstance(value, (list, tuple))",
        RUNTIME + "test_kaputte_parkposition_wird_beim_laden_der_config_abgewiesen"),
    "boss-learned-once": (
        "autoclicker.runtime.boss_detection", "_handle_new_boss",
        "if name in existing_names or already_pending:", "if name in existing_names:",
        RUNTIME + "test_neuer_boss_wird_genau_einmal_gelernt_und_gespeichert"),
    # Fernstart: der Hauptprozess glaubt dem Bot nicht, und aus dem Chat ist nur
    # die eigene Befehlstabelle erreichbar.
    "remote-sender": (
        "autoclicker.handlers", "_remote_permission",
        "if not user_allowed(settings, arguments.get(\"sender_id\")):",
        "if False:",
        RUNTIME + "test_fernstart_prueft_jeden_auftrag_selbst_noch_einmal"),
    "remote-switch": (
        "autoclicker.handlers", "_remote_permission",
        "if not settings.enabled:",
        "if False:",
        RUNTIME + "test_fernstart_prueft_jeden_auftrag_selbst_noch_einmal"),
    "remote-word": (
        "autoclicker.handlers", "remote_start",
        "if name is None:",
        "if False:",
        RUNTIME + "test_fernstart_prueft_jeden_auftrag_selbst_noch_einmal"),
    "remote-start-past": (
        "autoclicker.handlers", "_remote_target",
        "if target < now + 0.5:",
        "if False:",
        RUNTIME + "test_fernstart_prueft_jeden_auftrag_selbst_noch_einmal"),
    "remote-start-future": (
        "autoclicker.handlers", "_remote_target",
        "if target > now + LEAD_SECONDS + 5:",
        "if False:",
        RUNTIME + "test_fernstart_prueft_jeden_auftrag_selbst_noch_einmal"),
    "remote-focus-check": (
        "autoclicker.handlers", "_remote_focus",
        "if not state.config.window_focus_check:",
        "if False:",
        RUNTIME + "test_fernstart_prueft_jeden_auftrag_selbst_noch_einmal"),
    "remote-focus-title": (
        "autoclicker.handlers", "_remote_focus",
        "if not isinstance(title, str) or not title.strip():", "if False:",
        RUN_CONTROL + "test_fernstart_verlangt_einen_fenstertitel"),
    "remote-while-running": (
        "autoclicker.handlers", "_remote_busy",
        "if state.is_running or state.countdown_active:",
        "if False:",
        RUNTIME + "test_fernstart_prueft_jeden_auftrag_selbst_noch_einmal"),
    "remote-while-recording": (
        "autoclicker.handlers", "_remote_busy",
        "if state.recording_active:",
        "if False:",
        RUNTIME + "test_fernstart_prueft_jeden_auftrag_selbst_noch_einmal"),
    "remote-command-table": (
        "main", "_check_remote",
        "fn = REMOTE_COMMANDS.get(order.command)",
        "fn = REMOTE_COMMANDS.get(order.command) or COMMANDS.get(order.command)",
        REMOTE_ORDER + "test_ein_befehl_des_briefkastens_ist_aus_dem_chat_nicht_erreichbar"),
    "remote-handler-error": (
        "main", "_check_remote",
        "    except Exception as error:",
        "    except ImportError as error:",
        REMOTE_ORDER + "test_ein_fehler_im_handler_wird_im_kanal_gemeldet_statt_zu_werfen"),
    "remote-check-token": (
        "autoclicker.editors.sequence_studio.bridge_remote", "BridgeRemoteMixin.remote_check",
        "if not settings.token:",
        "if False:",
        REMOTE_CHECK + "test_ohne_lesbare_datei_oder_token_wird_discord_gar_nicht_gefragt"),
    "remote-check-bots": (
        "autoclicker.editors.sequence_studio.bridge_remote",
        "BridgeRemoteMixin._remote_check_result",
        "human = [m for m in messages if not (m.get(\"author\") or {}).get(\"bot\")]",
        "human = list(messages)",
        REMOTE_CHECK + "test_leere_nachrichten_von_menschen_heissen_inhalts_schalter_aus"),
    # Kein Rückfall auf (0, 0), atomares Schreiben, Pfadprüfung beim Import.
    "no-zero-click-gate": (
        "autoclicker.runtime.debug", "step_gate",
        "    if step.unresolved or clicks_without_point(step):\n",
        "    if clicks_without_point(step):\n",
        RUNTIME + "test_ein_fehlender_punkt_wird_nie_auf_null_null_geklickt"),
    "no-zero-click-resolve": (
        "autoclicker.persistence.sequences", "_resolve_click",
        "        step.unresolved = True\n",
        "        pass\n",
        RUNTIME + "test_ein_fehlender_punkt_wird_nie_auf_null_null_geklickt"),
    "atomic-write-temp": (
        "autoclicker.utils.parsing", "atomic_write",
        "fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f\".{path.name}.\", suffix=\".tmp\")",
        "fd, tmp = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC), str(path)",
        PERSISTENCE + "test_absturz_beim_schreiben_laesst_die_alte_datei_stehen"),
    "atomic-write-cleanup": (
        "autoclicker.utils.parsing", "atomic_write",
        "            os.unlink(tmp)\n",
        "            pass\n",
        PERSISTENCE + "test_absturz_beim_schreiben_laesst_die_alte_datei_stehen"),
    "import-path-raw-name": (
        "autoclicker.import_export", "_safe_bundle_path",
        "    if (\"\\\\\" in name or \":\" in name or \"\\x00\" in name\n",
        "    if (False\n",
        IMPORT_SECURITY + "test_windows_archivpfade_werden_vor_dem_schreiben_abgelehnt"),
    "import-path-dots": (
        "autoclicker.import_export", "_safe_bundle_path",
        "\"..\" in path.parts or ",
        "",
        IMPORT_SECURITY + "test_windows_archivpfade_werden_vor_dem_schreiben_abgelehnt"),
    "import-path-resolved": (
        "autoclicker.import_export", "_unpack_bundle",
        "        if not target.is_relative_to(temp_root.resolve()):\n",
        "        if False:\n",
        IMPORT_SECURITY + "test_ein_pfad_aus_dem_importordner_heraus_faellt_auch_ohne_namenspruefung_auf"),
    # Fix 4909d72: Menülisten sind sortiert, egal was das Dateisystem liefert.
    "sort-sequences": (
        "autoclicker.persistence.sequences", "list_available_sequences",
        "sorted(p for p in seq_dir.iterdir() if p.is_dir())",
        "(p for p in seq_dir.iterdir() if p.is_dir())",
        PERSISTENCE + "test_menuelisten_sind_sortiert_egal_was_das_dateisystem_liefert"),
    "sort-scans": (
        "autoclicker.persistence._scan_store", "list_scan_files",
        "sorted(scan_dir.glob(\"*.json\"))",
        "scan_dir.glob(\"*.json\")",
        PERSISTENCE + "test_menuelisten_sind_sortiert_egal_was_das_dateisystem_liefert"),
    "sort-presets": (
        "autoclicker.persistence.presets", "_list_presets",
        "sorted(preset_dir.glob(\"*.json\"))",
        "preset_dir.glob(\"*.json\")",
        PERSISTENCE + "test_menuelisten_sind_sortiert_egal_was_das_dateisystem_liefert"),
    # Die übrigen Lücken aus dem Abdeckungsbericht vom 19.12.2026.
    "follow-up-after-stop": (
        "autoclicker.runtime.worker", "_ended_regularly",
        "return not (state.quit_event.is_set() or state.stop_event.is_set() or state.session_limit_hit)",
        "return not state.quit_event.is_set()",
        RUNTIME + "test_folgesequenz_nur_nach_regulaerem_ende"),
    "follow-up-after-brake": (
        "autoclicker.runtime.worker", "_ended_regularly",
        "if limit > 0 and state.consecutive_timeouts >= limit:",
        "if False:",
        RUNTIME + "test_folgesequenz_nur_nach_regulaerem_ende"),
    "restart-llm-guard": (
        "autoclicker.handlers", "_llm_active",
        "return state.llm_thread is not None and state.llm_thread.is_alive()",
        "return False",
        RUNTIME + "test_neustart_gibt_einen_alten_llm_aufruf_nicht_wieder_frei"),
    "failsafe-before-click": (
        "autoclicker.runtime.steps", "_execute_click",
        "if check_failsafe(state):",
        "if False:",
        RUNTIME + "test_failsafe_stoppt_vor_dem_klick"),
    "step-start-refused": (
        "autoclicker.handlers", "command_start_manual",
        "        if not state.is_running:\n",
        "        if False:\n",
        RUNTIME + "test_abgelehnter_schrittstart_laesst_keinen_schrittmodus_liegen"),
    "clear-while-running": (
        "autoclicker.handlers", "handle_clear",
        "if _block_if_running(state):",
        "if False:",
        RUNTIME + "test_alle_punkte_loeschen_nur_ohne_laufende_sequenz"),
    "else-click-target": (
        "autoclicker.runtime.actions", "_else_click",
        "if not ec.has_click_target:",
        "if False:",
        RUNTIME + "test_else_klick_ohne_ziel_klickt_nicht_und_zyklus_ueberspringen_meldet_es"),
    "boss-async-once": (
        "autoclicker.runtime.boss_detection", "_spawn_boss_async",
        "if state.llm_thread and state.llm_thread.is_alive():",
        "if False:",
        RUNTIME + "test_boss_scan_laeuft_nur_mit_llm_im_hintergrund_und_nie_doppelt"),
    "confirm-click-stop": (
        "autoclicker.runtime.item_scan", "_confirm_click",
        "        if state.stop_event.wait(item.confirm_delay):\n            return False\n",
        "        state.stop_event.wait(item.confirm_delay)\n",
        RUNTIME + "test_bestaetigungsklick_folgt_dem_item_und_entfaellt_bei_stopp"),
    "sweep-newer-schema": (
        "autoclicker.persistence.sweep", "sweep",
        "        if from_newer_version(raw):\n",
        "        if False:\n",
        PERSISTENCE + "test_start_durchgang_laesst_eine_datei_aus_einer_neueren_fassung_stehen"),
    "backup-path-absolute": (
        "autoclicker.persistence.sweep", "backup_path",
        "            p = p.relative_to(Path.cwd())\n",
        "            p = Path(p.name)\n",
        PERSISTENCE + "test_sicherungspfad_spiegelt_den_ordner_auch_bei_absoluten_pfaden"),
    "boss-library-broken": (
        "autoclicker.persistence.boss_scans", "load_boss_library",
        "        state.boss_library = []\n",
        "        pass\n",
        PERSISTENCE + "test_kaputte_boss_bibliothek_ersetzt_den_alten_bestand_durch_eine_leere"),
    "session-log-unwritable": (
        "autoclicker.session_log", "SessionLog.open",
        "            return False\n",
        "            return True\n",
        PERSISTENCE + "test_session_log_ohne_schreibbaren_ordner_meldet_false_statt_zu_werfen"),
    "diagnostics-monitor-edge": (
        "autoclicker.diagnostics", "_check_coordinates",
        "left <= p.x < right",
        "left <= p.x <= right",
        RUNTIME + "test_diagnose_meldet_punkte_ausserhalb_aller_monitore_mit_halboffenen_grenzen"),
    "start-check-no-sequences": (
        "autoclicker.diagnostics", "check_on_start",
        "check_setup(state, with_sequences=False)",
        "check_setup(state)",
        RUNTIME + "test_startpruefung_liest_keine_sequenzen_und_schweigt_wenn_sauber"),
    "run-status-write-error": (
        "autoclicker.runtime.status", "write_status",
        "        except (OSError, TypeError, ValueError, AttributeError):",
        "        except (TypeError, ValueError, AttributeError):",
        RUNTIME + "test_laufstatus_schreibfehler_haelt_den_worker_nicht_auf"),
    "template-size-strict": (
        "autoclicker.imaging", "match_template_in_image",
        "if size_differs and not resize_template:",
        "if False:",
        RUNTIME + "test_vorlage_anderer_groesse_wird_angepasst_oder_ohne_vergleich_verworfen"),
    "window-shot-blank": (
        "autoclicker.imaging", "take_consistent_window_screenshot",
        "if direct is not None and not is_blank(direct[0]):",
        "if direct is not None:",
        RUNTIME + "test_fensteraufnahme_faellt_bei_schwarzem_bild_auf_den_sichtbaren_bereich"),
    "windows-key-half-sent": (
        "autoclicker.platforms.windows", "send_key",
        "if sent != 2:",
        "if sent < 1:",
        WINDOWS_BACKEND + "test_windows_taste_unbekannt_oder_nur_halb_gesendet_ist_false"),
    "windows-hook-modifiers": (
        "autoclicker.platforms.windows", "install_keyboard_hook",
        "if name and not modifier:",
        "if name:",
        WINDOWS_BACKEND + "test_windows_tastaturhook_meldet_keine_hotkeys_wiederholungen_oder_fremde_tasten"),
    "market-studio-crash": (
        "market_analysis.run", "_studio_run",
        "return 1",
        "return 0",
        MARKET_START + "test_studio_lauf_meldet_zuerst_started_und_ein_absturz_endet_mit_eins"),
    "migrate-dry-run": (
        "tools.migrate", "main",
        "write_out = \"--write\" in sys.argv",
        "write_out = True",
        TOOL_SCRIPTS + "test_migrate_ohne_write_ist_ein_trockenlauf"),
    "studio-phase-name-init": (
        "autoclicker.editors.sequence_studio.bridge_editing", "BridgeEditingMixin.phase_set",
        "if lane.kind != LANE_LOOP:",
        "if False:",
        BOARD_EDIT + "test_phase_anlegen_und_ihre_felder_pruefen"),
    "studio-block-point-trigger": (
        "autoclicker.editors.sequence_studio.bridge_editing", "BridgeEditingMixin.block_point",
        "if cond is not None and (cond.point_id == old or cond.point_id is None):",
        "if cond is not None:",
        BOARD_EDIT + "test_neuer_punkt_am_block_zieht_nur_den_eigenen_trigger_mit"),
    "studio-positionless-block": (
        "autoclicker.editors.sequence_studio.bridge_editing", "BridgeEditingMixin.block_point",
        "refused = self._no_position(step)",
        "refused = None",
        BOARD_EDIT + "test_block_ohne_eigene_stelle_bekommt_keinen_punkt"),
    "studio-point-set-apply": (
        "autoclicker.editors.sequence_studio.bridge_editing", "BridgeEditingMixin.point_set",
        "int(value))\n            self._points_apply()",
        "int(value))",
        BOARD_EDIT + "test_punkt_setzen_verschiebt_alle_schritte_und_lehnt_unsinn_ab"),
    "studio-tool-point-undo": (
        "autoclicker.editors.sequence_studio.bridge_tools", "BridgeToolsMixin.tool_point_set",
        "self._edit_commit(f\"Punkt #{point.id} geändert\")",
        "pass",
        BOARD_EDIT + "test_werkzeug_punkt_setzen_legt_nur_bei_einer_aenderung_ein_zurueck_ab"),
    "studio-boss-name-taken": (
        "autoclicker.editors.sequence_studio.scan_detect", "ScanDetectMixin.boss_set",
        "if new in self._boss_names():",
        "if False:",
        DETECTION + "test_boss_felder_marker_klickpunkt_und_grenzen"),
    "studio-slot-normalize": (
        "autoclicker.editors.sequence_studio.scan_interaction",
        "ScanInteractionMixin.scan_slot_set",
        "slot.scan_region = normalize_region(*values)",
        "slot.scan_region = tuple(values)",
        SCAN_EDIT + "test_slot_felder_aendern_nur_bei_echter_aenderung_und_normalisieren"),
    "studio-color-per-slot": (
        "autoclicker.editors.sequence_studio.scan_interaction",
        "ScanInteractionMixin.scan_selection_color",
        "self._photo_color(slot.scan_region[0] + 2, slot.scan_region[1] + 2)",
        "self._photo_color(slots[0].scan_region[0] + 2, slots[0].scan_region[1] + 2)",
        SCAN_EDIT + "test_hintergrund_messen_misst_jeden_gewaehlten_slot_an_sich_selbst"),
    "studio-item-confidence-clamp": (
        "autoclicker.editors.sequence_studio.scan_learning",
        "ScanLearningMixin._item_set_confidence",
        "max(0.0, min(1.0, float(value or 0)))",
        "float(value or 0)",
        SCAN_EDIT + "test_item_konfidenz_wird_auf_null_bis_eins_begrenzt"),
    "share-file-start-folder": (
        "autoclicker.editors.sequence_studio.bridge_share", "BridgeShareMixin.file_choose",
        "start = folder[\"path\"] if folder[\"set\"] and folder[\"found\"] else \"\"",
        "start = folder[\"path\"] if folder[\"set\"] else \"\"",
        SHARE_DIALOG + "test_dateidialog_beginnt_nur_im_vorhandenen_teilen_ordner"),
    "schedule-while-running": (
        "autoclicker.handlers", "command_schedule",
        "if state.is_running or state.countdown_active:",
        "if state.countdown_active:",
        RUNTIME + "test_zeitplan_aus_dem_studio_nicht_neben_lauf_countdown_oder_ohne_sequenz"),
    "show-while-running": (
        "autoclicker.handlers", "command_show",
        "    if running:\n",
        "    if False:\n",
        RUNTIME + "test_stelle_zeigen_bewegt_die_maus_nie_waehrend_eines_laufs"),
    "recording-while-running": (
        "autoclicker.handlers", "command_recording",
        "if _block_if_recording(state) or _block_if_running(state):",
        "if _block_if_recording(state):",
        RUNTIME + "test_studio_aufnahme_nicht_neben_lauf_und_zyklen_nie_negativ"),
    "manual-off-releases-gate": (
        "autoclicker.handlers", "command_manual",
        "            state.step_command_event.set()\n",
        "            pass\n",
        RUNTIME + "test_studio_schrittmodus_aus_gibt_den_wartenden_block_frei"),
    "boss-llm-needs-global": (
        "autoclicker.runtime.boss_detection", "execute_boss_scan",
        "llm_active = snap.use_llm and state.config.llm_enabled",
        "llm_active = snap.use_llm",
        RUNTIME + "test_boss_scan_fragt_llm_und_ocr_nur_mit_beiden_schaltern"),
    "tool-colors-while-running": (
        "autoclicker.editors.sequence_studio.bridge_tools", "BridgeToolsMixin.tool_colors",
        "    if self._running():\n",
        "    if False:\n",
        BOARD_EDIT + "test_farbanalyse_ist_waehrend_eines_laufs_gesperrt"),
    "studio-start-gap": (
        "autoclicker.editors.sequence_studio.bridge_view", "BridgeViewMixin._stops_start",
        'if issue["level"] == self.STOP:',
        "if False:",
        BOARD_EDIT + "test_fehlende_stelle_haelt_den_start_auf_und_nennt_den_block"),
    "studio-learn-rank": (
        "autoclicker.editors.sequence_studio.scan_learning", "ScanLearningMixin._priority_place",
        "int(exclude.priority) if exclude is not None else 1",
        "1",
        SCAN_EDIT + "test_unlesbare_prioritaet_laesst_das_item_auf_seinem_rang"),
    "scan-order-german": (
        "autoclicker.runtime.item_scan", "_filter_scan_results",
        "catalog = load_catalog(state.config.scan_catalog_file)",
        "catalog = None",
        MARKET_CATALOG + "test_deutsch_benannte_treffer_werden_nach_marktwert_geklickt"),
    "market-value-german": (
        "autoclicker.runtime.item_scan", "market_value",
        "if value is None and catalog:",
        "if False:",
        MARKET_CATALOG + "test_deutscher_itemname_findet_seinen_marktwert"),
}


def missing_package(name: str) -> str:
    """Das Paket, ohne das dieser Fall nicht laufen kann, sonst leer.

    `analysis.py` braucht pandas, und zwei der drei CI-Umgebungen haben es nicht. Vier
    Fälle machten dort am 27.12.2026 vier Jobs rot, ohne dass etwas kaputt war."""
    if CASES[name][0] != "market_analysis.analysis":
        return ""
    return next((p for p in ("pandas", "requests", "openpyxl") if importlib.util.find_spec(p) is None), "")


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
            # Bei einer `@staticmethod` steht der Dekorator mit in der Quelle;
            # der Code steckt dann in `__func__`.
            mutant = namespace[function_obj.__name__]
            function_obj.__code__ = getattr(mutant, "__func__", mutant).__code__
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


def _run_case(name: str, environment: dict) -> "tuple[bool, str]":
    """Basis und Mutant eines Falls, nacheinander. Gibt (erkannt?, Zeile) zurück."""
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
                    encoding="utf-8", errors="replace", timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                return False, f"FEHLER {name}: Zeitlimit ({mode})"
        if run.returncode:
            return False, f"FEHLER {name} ({mode})\n{run.stdout}\n{run.stderr}"
    return True, f"ERKANNT {name}: Basis grün, Mutant durch Assertion rot"


def check_case(name: str, environment: dict) -> tuple[int, str]:
    """Ein Auftrag für den gemeinsamen Pool, mit demselben Rückgabecode wie die CLI."""
    detected, line = _run_case(name, environment)
    return int(not detected), line


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--case", choices=CASES, action="append")
    parser.add_argument("--kind", choices=("base", "mutated"), help=argparse.SUPPRESS)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 1,
                        help="so viele Fälle gleichzeitig (Standard: Kerne)")
    args = parser.parse_args()
    if args.kind:
        return run_check(args.case[0], args.kind == "mutated")
    environment = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    # Die Fälle sind voneinander unabhängig — jeder hat seinen Ordner und seine
    # Prozesse. Nacheinander brauchten 141 Fälle (282 Prozessstarts) rund zehn
    # Minuten, fast nur Python- und Paketimport. Ausgegeben wird in der
    # Reihenfolge von CASES, nicht in der des Fertigwerdens: so steht ein
    # Lauf immer gleich da und lässt sich mit dem vorigen vergleichen.
    names = []
    for name in args.case or CASES:
        missing = missing_package(name)
        if missing:
            print(f"ÜBERSPRUNGEN {name}: {missing} fehlt", flush=True)
        else:
            names.append(name)
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        results = pool.map(lambda name: _run_case(name, environment), names)
        error = 0
        for detected, line in results:
            print(line, flush=True)
            error += not detected
    return 1 if error else 0


if __name__ == "__main__":
    raise SystemExit(main())
