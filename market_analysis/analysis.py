"""
Idle Clans - Gold/h Farming-Analyse

Zieht Marktpreise + Rezepte aus der Idle-Clans-API, rechnet fuer jedes farmbare Item
Gold/h unter Beruecksichtigung der Account-Upgrades und exportiert nach Excel.

Was gerechnet wird, welche Annahmen ingame verifiziert sind und was noch offen ist:
siehe README.md. Alles Einstellbare steht in config.py.

    pip install -r market_analysis/requirements.txt   # matplotlib ist optional (nur fuer den Chart)
    python market_analysis/analysis.py
"""

from __future__ import annotations

import json
import math
import tempfile
from contextlib import contextmanager
import os
import time
from textwrap import wrap
from uuid import uuid4
from datetime import datetime, timezone

import pandas as pd
import requests
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink

try:
    from .activities import farm_activities
    from .item_catalog import export_item_catalog
    from .config import (
        AUTO_COOK_CHANCE, AUTO_COOK_SOURCE_SKILL, COMPREHENSIVE_AVG_FIELDS,
        COMPREHENSIVE_URL_TEMPLATE, COMPREHENSIVE_VOLUME_FIELD, EXPORT_PATH,
        DAY_TEST_HOURS, GAME_URL, HISTORY_ENABLED, HISTORY_PATH, SUMMARY_HISTORY_RUNS,
        SUMMARY_JSON_PATH,
        SUMMARY_TOP_N,
        LIQUIDITY_WARNING_RATIO,
        MARKET_DROP_WARNING_RATIO, MARKET_STATS, MARKET_URL, MARKET_VALUE_PATH,
        MAX_AVG_DEVIATION_RATIO, MAX_PLAUSIBLE_ACTION_SEC, MAX_SPREAD_RATIO,
        MIN_PLAUSIBLE_ACTION_SEC, NPC_MARKER_COLOR, ORDERBOOK_QUOTA_RETRIES,
        ORDERBOOK_REQUEST_INTERVAL_S, OUTLIER_PRICE_FACTOR, OUTPUT_DIR,
        PRICE_HISTORY_URL,
        PRICE_POSITION_HINT_RATIO, PRICE_SENSITIVITY_CHART_PATH,
        PRICE_SENSITIVITY_SERIES_COLORS, PRICE_SENSITIVITY_SERIES_STYLES,
        PRICE_SENSITIVITY_TOP_N, RANKING_BASES, RANKING_BASIS, REASON_CANDIDATES,
        RITUAL_CANDIDATES, RITUAL_MIN_DAY_POWER,
        RUN_STATS_HISTORY_LIMIT, RUN_STATS_PATH, SHOW_LONGTERM_AVERAGES,
        SHOW_PRICE_SENSITIVITY_CHART, SHOW_REASON_ANALYSIS, SHOW_RITUAL_POWER,
        SMELTING_MAGIC_EXCLUDED_ITEM_NAMES, STRUCTURAL_STATS,
        THIN_BID_HOURS, TRICKERY_GOLD_IN_GOLD_H, net_player_price,
    )
    from .orderbook import (
        AVERAGE_KEYS, NO_PATIENCE, bids_for_measurement, buy_levels_from_depth,
        corrected_top, day_share, day_verdict, gold_at_averages, implausible_top,
        patience_analysis,
        price_position, sell_levels_from_depth, walk_orderbook,
    )
    from .pricing import (
        thin_top_bid, attach_coal_drops, attach_plank_drops, bonus_drops, chain_reliability,
        cook_rest_chain, use_own_drops,
        effective_sell_price,
        gathering_gold,
        is_player_shop_tradeable, cost_per_action, export_market_values, price_anomaly,
        resolve_chain,
        weighted_gold, wide_spread,
    )
    from .recipes import apply_flax_saving, build_all_recipes
    from .extended_json import load as load_extended_json
    from . import history, planner, ritual
except ImportError:  # direkter Skriptstart bleibt unterstützt
    from activities import farm_activities  # type: ignore
    from item_catalog import export_item_catalog  # type: ignore
    from config import (  # type: ignore
        AUTO_COOK_CHANCE, AUTO_COOK_SOURCE_SKILL, COMPREHENSIVE_AVG_FIELDS,
        COMPREHENSIVE_URL_TEMPLATE, COMPREHENSIVE_VOLUME_FIELD, EXPORT_PATH,
        DAY_TEST_HOURS, GAME_URL, HISTORY_ENABLED, HISTORY_PATH, SUMMARY_HISTORY_RUNS,
        SUMMARY_JSON_PATH,
        SUMMARY_TOP_N,
        LIQUIDITY_WARNING_RATIO,
        MARKET_DROP_WARNING_RATIO, MARKET_STATS, MARKET_URL, MARKET_VALUE_PATH,
        MAX_AVG_DEVIATION_RATIO, MAX_PLAUSIBLE_ACTION_SEC, MAX_SPREAD_RATIO,
        MIN_PLAUSIBLE_ACTION_SEC, NPC_MARKER_COLOR, ORDERBOOK_QUOTA_RETRIES,
        ORDERBOOK_REQUEST_INTERVAL_S, OUTLIER_PRICE_FACTOR, OUTPUT_DIR,
        PRICE_HISTORY_URL,
        PRICE_POSITION_HINT_RATIO, PRICE_SENSITIVITY_CHART_PATH,
        PRICE_SENSITIVITY_SERIES_COLORS, PRICE_SENSITIVITY_SERIES_STYLES,
        PRICE_SENSITIVITY_TOP_N, RANKING_BASES, RANKING_BASIS, REASON_CANDIDATES,
        RITUAL_CANDIDATES, RITUAL_MIN_DAY_POWER,
        RUN_STATS_HISTORY_LIMIT, RUN_STATS_PATH, SHOW_LONGTERM_AVERAGES,
        SHOW_PRICE_SENSITIVITY_CHART, SHOW_REASON_ANALYSIS, SHOW_RITUAL_POWER,
        SMELTING_MAGIC_EXCLUDED_ITEM_NAMES, STRUCTURAL_STATS,
        THIN_BID_HOURS, TRICKERY_GOLD_IN_GOLD_H, net_player_price,
    )
    from orderbook import (  # type: ignore
        AVERAGE_KEYS, NO_PATIENCE, bids_for_measurement, buy_levels_from_depth,
        corrected_top, day_share, day_verdict, gold_at_averages, implausible_top,
        patience_analysis,
        price_position, sell_levels_from_depth, walk_orderbook,
    )
    from pricing import (  # type: ignore
        thin_top_bid, attach_coal_drops, attach_plank_drops, bonus_drops, chain_reliability,
        cook_rest_chain, use_own_drops,
        effective_sell_price,
        gathering_gold,
        is_player_shop_tradeable, cost_per_action, export_market_values, price_anomaly,
        resolve_chain,
        weighted_gold, wide_spread,
    )
    from recipes import apply_flax_saving, build_all_recipes  # type: ignore
    from extended_json import load as load_extended_json  # type: ignore
    import history  # type: ignore
    import planner  # type: ignore
    import ritual  # type: ignore


# ---------------------------------------------------------------
# Daten Laden
# ---------------------------------------------------------------

class MarketCancelled(Exception):
    """Abbruch zwischen Abrufen, nie mitten im Schreiben der Ergebnisse."""


def _check_cancel():
    marker = os.environ.get("STUDIO_MARKET_CANCEL")
    if marker and os.path.isfile(marker):
        raise MarketCancelled()


def _market_sleep(seconds):
    if not os.environ.get("STUDIO_MARKET_CANCEL"):
        return time.sleep(seconds)
    while seconds > 0:
        _check_cancel()
        interval = min(0.5, seconds)
        time.sleep(interval)
        seconds -= interval


def _get_json(url: str, timeout: int = 30, context: str = "API") -> requests.Response:
    """Ein Request, ein Fehlerbild: Netzwerkfehler und HTTP-Fehlercodes werden hier zu
    einer verstaendlichen Meldung. Ohne das kippt ein 500er/HTML-Fehlerdokument spaeter
    als kryptischer JSONDecodeError raus - oder schlimmer: der Lauf rechnet mit einer
    halben Antwort weiter."""
    try:
        _check_cancel()
        resp = requests.get(url, timeout=timeout)
    except requests.RequestException as exc:
        raise RuntimeError(f"{context}: Request fehlgeschlagen ({exc}) - URL: {url}") from exc
    if resp.status_code != 200:
        raise RuntimeError(f"{context}: HTTP {resp.status_code} von {url}")
    return resp


def _market_number(value) -> bool:
    """Preise und Mengen müssen endliche, nichtnegative Zahlen sein."""
    return type(value) in (int, float) and 0 <= value < math.inf


def load_market_map() -> dict:
    """ItemId -> Bid/Ask/Volumen. Bid ("buy") = Preis bei Sofortverkauf, Ask ("sell") =
    Preis bei Sofortkauf. buyVol begrenzt Sofortverkauf, sellVol begrenzt Sofortkauf."""
    resp = _get_json(MARKET_URL, timeout=30, context="Markt-Endpoint")
    try:
        payload = resp.json()
    except ValueError as exc:
        raise RuntimeError("Markt-Endpoint: Antwort ist kein gültiges JSON.") from exc
    if not isinstance(payload, list) or not payload:
        raise RuntimeError(f"Markt-Endpoint: unerwartete/leere Antwort ({type(payload).__name__}) - URL: {MARKET_URL}")

    fields = {"buy": "highestBuyPrice", "sell": "lowestSellPrice",
              "buyVol": "highestPriceVolume", "sellVol": "lowestPriceVolume",
              "avg": "dailyAveragePrice"}
    market_map = {}
    for row in payload:
        if not isinstance(row, dict):
            continue
        item_id = row.get("itemId")
        if type(item_id) is not int or item_id < 0 or not any(
                field in row for field in ("highestBuyPrice", "lowestSellPrice")):
            continue
        entry = {key: row[field] if row.get(field) is not None else 0
                 for key, field in fields.items()}
        if all(_market_number(v) for v in entry.values()):
            market_map[item_id] = entry
    if not market_map:
        raise RuntimeError("Markt-Endpoint: keine gültigen Einträge. Feldnamen und Werte prüfen.")
    if len(market_map) != len(payload):
        print(f"⚠ Markt-Endpoint: {len(payload) - len(market_map)} ungültige oder doppelte Einträge übersprungen.")

    # Schema-Drift-Warnung: die Ø-Preis-Spalten (und price_anomaly()) haengen komplett an
    # dailyAveragePrice. Wenn das Feld verschwindet/umbenannt wird, wuerde das sonst nur
    # als "keine Anomalien gefunden" durchrutschen statt als Fehler aufzufallen.
    if not any(entry["avg"] for entry in market_map.values()):
        example_keys = sorted(next(row for row in payload if isinstance(row, dict)))
        print("⚠ Markt-Endpoint: 'dailyAveragePrice' ist bei KEINEM Item gesetzt. Entweder war "
              "includeAveragePrice wirkungslos oder das Feld heisst jetzt anders.\n"
              f"  Vorhandene Keys im ersten Eintrag: {example_keys}")

    return market_map


def load_game_data() -> dict:
    """Game-Data-Endpoint liefert MongoDB-Shell-JSON (`ObjectId(...)`, `NumberLong(...)`)
    - `extended_json.load` uebersetzt es und meldet, was es nicht kannte.

    **Ein Spiel-Update darf den Lauf nicht beenden.** Hier stand eine Regex, die
    genau `ObjectId` kannte; als die Achievements `NumberLong` mitbrachten, brach
    die Analyse ab, obwohl sie diese Felder nie liest. Unbekanntes wird jetzt als
    Wert uebernommen und als Warnung ausgegeben - der Lauf geht weiter."""
    resp = _get_json(GAME_URL, timeout=60, context="Game-Data-Endpoint")
    try:
        game, hints = load_extended_json(resp.text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Game-Data-Endpoint: Antwort ist auch nach der Uebersetzung "
                           f"der Extended-JSON-Konstrukte kein gueltiges JSON ({exc}). "
                           f"Kontext: ...{resp.text[max(0, exc.pos - 120):exc.pos + 80]}...") from exc
    for hint in hints:
        print(f"⚠ Game-Data-Endpoint: {hint}")
    return game


def build_item_info_map(game: dict) -> dict:
    """ItemId -> {name, base_value, can_trade, can_sell_to_npc}.

    Die API-Flags heissen negiert (CanNotBeTraded / CanNotBeSoldToGameShop) und werden
    hier gedreht. Default bei fehlendem Feld: erlaubt."""
    info = {}
    for it in game.get("Items", {}).get("Items", []):
        item_id = it.get("ItemId")
        if item_id is None:
            continue
        info[item_id] = {
            "name": it.get("Name", f"item_{item_id}"),
            "base_value": it.get("BaseValue", 0),
            "can_trade": not it.get("CanNotBeTraded", False),
            "can_sell_to_npc": not it.get("CanNotBeSoldToGameShop", False),
        }
    return info


def resolve_smelting_magic_exclusions(item_info_map: dict) -> frozenset:
    """Item-IDs der Erze, auf die Smelting Magic nicht wirkt (s.
    SMELTING_MAGIC_EXCLUDED_ITEM_NAMES). Ueber den Namen aufgeloest statt hart verdrahtet,
    damit eine ID-Verschiebung in der API das nicht still kaputt macht."""
    return frozenset(
        iid for iid, entry in item_info_map.items()
        if any(name in str(entry.get("name", "")).lower() for name in SMELTING_MAGIC_EXCLUDED_ITEM_NAMES)
    )


def prepare_recipes(tasks: dict, item_info_map: dict, case: str = "best", *,
                    without_equipment: bool = False, without_storage: bool = False,
                    without_tools: bool = False) -> list:
    """Rezepte mit allen Konto- und Ausrüstungsboni für Analyse und Einzelprüfung."""
    recipes = build_all_recipes(
        tasks, case, resolve_smelting_magic_exclusions(item_info_map),
        without_equipment=without_equipment, without_storage=without_storage,
        without_tools=without_tools)
    if not without_tools:
        attach_plank_drops(recipes)
        attach_coal_drops(recipes)
    return apply_flax_saving(recipes, item_info_map)


def correct_recipe_prices(recipes: list, market_map: dict, item_info_map: dict) -> None:
    """Identische Ausreißerkorrektur für Hauptanalyse und Einzelprüfung."""
    item_ids = ({r["item_id"] for r in recipes}
                | {c["Item"] for r in recipes for c in r["costs"]})
    print_outlier_changes(drop_outlier_listings(market_map, item_ids), item_info_map)


# ---------------------------------------------------------------
# Markt-/Preis-Hilfsfunktionen
# ---------------------------------------------------------------

def check_action_time_plausibility(all_recipes: list):
    if not all_recipes:
        return
    times = sorted(r["base_time_ms"] / 1000.0 for r in all_recipes)
    median = times[len(times) // 2]
    if MIN_PLAUSIBLE_ACTION_SEC <= median <= MAX_PLAUSIBLE_ACTION_SEC:
        return
    print(f"⚠ Median-Aktionszeit liegt bei {median:.4f}s (erwartet {MIN_PLAUSIBLE_ACTION_SEC}-"
          f"{MAX_PLAUSIBLE_ACTION_SEC}s). Das Script setzt voraus, dass 'BaseTime' in "
          "MILLISEKUNDEN geliefert wird - stimmt das nicht mehr, sind ALLE Gold/h- und "
          "XP/h-Werte um denselben Faktor falsch. Einheit im API-Feld pruefen.")


def build_recipe_by_output(all_recipes: list) -> dict:
    """1 Eintrag pro ItemId: das Recipe mit der kuerzesten Zeit/Stueck.

    Vereinfachung: Auswahl rein nach Zeit, nicht nach Gewinn (s. README, "Bekannte
    Vereinfachungen")."""
    best = {}
    for r in all_recipes:
        time_per_unit = r["base_time_ms"] / r["item_amount"]
        current = best.get(r["item_id"])
        if current is None or time_per_unit < current["base_time_ms"] / current["item_amount"]:
            best[r["item_id"]] = r
    return best


def build_fish_to_cooked_map(all_recipes: list, recipe_by_output: dict) -> dict:
    """RawFishId -> CookedFishId, fuer Recipes mit genau 1 Zutat aus Fishing (Auto-Cook-Upgrade).
    Unabhaengig vom Best-/Worst-Case (betrifft nur Anzahl/Struktur der Cost-Zeilen, nicht
    deren Menge) - kann mit den Recipes aus einem beliebigen Case gebaut werden."""
    fishing_ids = {iid for iid, r in recipe_by_output.items() if r["skill"] == AUTO_COOK_SOURCE_SKILL}
    fish_to_cooked = {}
    for r in all_recipes:
        if r["skill"] == "Cooking" and len(r["costs"]) == 1:
            raw_id = r["costs"][0]["Item"]
            if raw_id in fishing_ids:
                fish_to_cooked[raw_id] = r["item_id"]
    return fish_to_cooked


# Gemeint ist ein Markt ohne Eintrag: alles 0. Nur LESEN - wer ihn aendern will,
# nimmt eine Kopie (`dict(EMPTY_MARKET)`).
EMPTY_MARKET = {"buy": 0, "sell": 0, "buyVol": 0, "sellVol": 0, "avg": 0}


# ============================================================
# EINZELSCHRITT-ANALYSE ("Rohdaten"-Tab)
# ============================================================

def build_single_step_df(all_recipes: list, market_map: dict, item_info_map: dict) -> pd.DataFrame:
    results = []
    for r in all_recipes:
        # Nicht handelbare Items werden NICHT uebersprungen: sie koennen ueber den
        # NPC-Vendor trotzdem Gold bringen, und wenn nicht, ist der Grund im Rohdaten-Tab
        # sichtbar statt still zu verschwinden.
        item_info = item_info_map.get(r["item_id"], {})
        can_trade = is_player_shop_tradeable(item_info)
        can_sell_npc = bool(item_info.get("can_sell_to_npc", True))

        actions_per_hour = 3_600_000.0 / r["base_time_ms"]
        items_per_hour = actions_per_hour * r["item_amount"]

        # Die Menge gehoert in die Preisfrage: die Marktsteuer greift erst ab 100 Gold
        # Gesamtwert, und eine Stunde Produktion ist die Menge, die man am Stueck
        # anbietet. Ohne sie verloere ein 3-Gold-Item bei jedem Vergleich 1%, das es
        # im Spiel nie zahlt.
        channel = effective_sell_price(r["item_id"], market_map, item_info_map, items_per_hour)
        sell_price, sold_to_npc = channel.price, channel.to_npc

        # m wird fuer Zusatzinfos (Avg-Preis, Volumen, Anomalie-Checks) weiterverwendet.
        m = market_map.get(r["item_id"]) or EMPTY_MARKET

        # Rohdaten hat keinen Hard-Filter: jedes Recipe bleibt sichtbar, der Grund steht
        # im Klartext in "AusschlussGrund". InKetten=True heisst nur "verkaufbar" - das
        # Item kann trotzdem im Ketten-Tab fehlen (s. README).
        in_chains = sell_price > 0
        exclusion_reason = channel.reason

        # Potion of Trickery (s. GATHERING_GOLD_SHARE) - steht immer als Bonus da,
        # zaehlt aber nur mit TRICKERY_GOLD_IN_GOLD_H ins Gold/h.
        gathering_gold_h = gathering_gold(r["skill"], r["item_id"], items_per_hour, item_info_map)
        drops_h, _ = bonus_drops(r, actions_per_hour, market_map, item_info_map)
        gold_per_hour = items_per_hour * sell_price + drops_h + _counted(gathering_gold_h)
        xp_per_hour = actions_per_hour * r["xp"]

        # Ø-Preis-Variante: dailyAveragePrice statt Bid, fuer Sell-Order-Strategie statt
        # Sofortverkauf (realistischer bei breitem Spread, siehe SpreadWarning). Nur
        # relevant, wenn ueberhaupt am Player-Markt verkauft wird.
        revenue_per_hour_avg = (items_per_hour * net_player_price(m["avg"], items_per_hour)
                                + drops_h + _counted(gathering_gold_h)
                                if (not sold_to_npc and m["avg"] > 0) else None)

        picture = cost_per_action(r["costs"], market_map, actions_per_hour, item_info_map)
        max_liquidity_ratio = picture.max_liquidity
        if not sold_to_npc and m["buyVol"] > 0:
            max_liquidity_ratio = max(max_liquidity_ratio, items_per_hour / m["buyVol"])

        cost_per_hour = picture.costs * actions_per_hour

        # **Ein unbekannter Zutatenpreis ist keine kostenlose Zutat.** Frueher fiel die
        # Zeile hier stillschweigend mit 0 durch, und das Rezept stand mit vollem
        # Gewinn in der Rangliste. Jetzt bleibt Gold/h leer, und die fehlende Zutat
        # steht beim Namen im Grund.
        if picture.complete:
            profit_per_hour = gold_per_hour - cost_per_hour
            profit_per_hour_avg = (revenue_per_hour_avg - cost_per_hour
                                   if revenue_per_hour_avg is not None else None)
            gold_per_unit = (profit_per_hour / items_per_hour) if items_per_hour > 0 else 0.0
            gold_per_xp = profit_per_hour / max(xp_per_hour, 1)
        else:
            profit_per_hour = profit_per_hour_avg = None
            gold_per_unit = gold_per_xp = None
            cost_per_hour = None
            missing_flag = ", ".join(picture.missing_ones[:3]) or "unbekannt"
            reason = f"Zutatenpreis unbekannt ({missing_flag})"
            exclusion_reason = f"{exclusion_reason} + {reason}" if exclusion_reason else reason

        output_anomaly = price_anomaly(m) if not sold_to_npc else False
        output_spread_warning = wide_spread(m) if not sold_to_npc else False

        liquidity_warning = max_liquidity_ratio > LIQUIDITY_WARNING_RATIO or picture.market_unhealthy
        price_anomaly_flag = output_anomaly or picture.anomaly_price
        spread_warning_flag = output_spread_warning or picture.spread_warning

        # Duennes Top-Gebot: das Item wird trotzdem am Markt verkauft (die Tiefe
        # darunter kennt der Bulk-Endpoint nicht), aber die Stunde geht dort nicht
        # in einem Zug weg. Warnung statt Ausschluss - genau daran scheiterten
        # frueher yew_log und yew_plank.
        thin_bid = bool(not sold_to_npc and in_chains
                             and thin_top_bid(m, items_per_hour))

        if not in_chains:
            status = "Ausgeschlossen"
        elif not picture.complete:
            status = "Ausgeschlossen"
        else:
            status = "OK"
            warn_parts = []
            if liquidity_warning:
                warn_parts.append("Liquiditaet")
            if thin_bid:
                warn_parts.append("Top-Gebot duenn")
            if price_anomaly_flag:
                warn_parts.append("Preisanomalie")
            if spread_warning_flag:
                warn_parts.append("Spread")
            if warn_parts:
                status = "Warnung"
                exclusion_reason = "Warnung: " + ", ".join(warn_parts)

        results.append({
            "Item": r["name"], "Skill": r["skill"], "Level": r["level"],
            "Time_sec": r["base_time_ms"] / 1000.0,
            "XP": r["xp"],
            "Gold/h": profit_per_hour,
            "Gold/h (Ø-Preis)": profit_per_hour_avg,
            "Gold pro Stück": gold_per_unit,
            "Stück/h": items_per_hour,
            "Revenue/h": gold_per_hour,
            "Revenue/h (Ø-Preis)": revenue_per_hour_avg,
            "Trank-Bonus/h": gathering_gold_h,
            "Cost/h": cost_per_hour,
            "SoldToNPC": sold_to_npc,
            "NPCPreis": channel.npc_price,
            "MarketBid": m["buy"],
            "MarketAsk": m["sell"],
            "Handelbar": can_trade,
            "NPCVerkaufMoeglich": can_sell_npc,
            "CostDataComplete": picture.complete,
            "FehlendeZutaten": ", ".join(picture.missing_ones),
            "TopGebotDuenn": thin_bid,
            "InKetten": in_chains and picture.complete,
            "Status": status,
            "AusschlussGrund": exclusion_reason,
            "LiquidityWarning": liquidity_warning,
            "LiquidityRatio": round(max_liquidity_ratio, 1),
            "IngredientMarketUnhealthy": picture.market_unhealthy,
            "PriceAnomaly": price_anomaly_flag,
            "OutputPriceAnomaly": output_anomaly,
            "IngredientPriceAnomaly": picture.anomaly_price,
            "SpreadWarning": spread_warning_flag,
            "OutputSpreadWarning": output_spread_warning,
            "IngredientSpreadWarning": picture.spread_warning,
            "BuyVol": m["buyVol"], "SellVol": m["sellVol"],
            "XP/h": xp_per_hour,
            "Gold per XP": gold_per_xp,
            "ItemID": r["item_id"], "TaskId": r["task_id"],
            "CostCaseAmbiguous": r["cost_case_ambiguous"],
        })
    return pd.DataFrame(results)


def _merge_worst_case(df_best: pd.DataFrame, df_worst: pd.DataFrame,
                       keys: list[str], worst_cols: list[str], label: str) -> pd.DataFrame:
    """Gemeinsamer Merge-Kern fuer Rohdaten und Ketten. how="left" + one_to_one, damit
    doppelte Schluessel einen Fehler geben statt still Zeilen zu vervielfachen."""
    dup_best = df_best.duplicated(subset=keys).sum()
    dup_worst = df_worst.duplicated(subset=keys).sum()
    if dup_best or dup_worst:
        print(f"⚠ {label}: {dup_best} doppelte Schluessel im Best-Case, {dup_worst} im Worst-Case "
              f"(Schluessel: {keys}). Worst-Case-Spalten werden uebersprungen, damit keine "
              "Zeilen vervielfacht werden - bitte Rezeptdaten pruefen.")
        return df_best
    return df_best.merge(df_worst[keys + worst_cols], on=keys, how="left",
                         suffixes=("", "_Worst"), validate="one_to_one")


def merge_worst_case_single_step(df_best: pd.DataFrame, df_worst: pd.DataFrame) -> pd.DataFrame:
    """Fuegt dem Rohdaten-Df die Worst-Case-Spalten hinzu (Smelting-Magic-Reichweite).
    Zeit/Stueck/XP sind vom Cost-Case unabhaengig - nur Cost/h, Gold/h, Gold pro Stück
    und Gold per XP koennen abweichen (nur bei *_bar-Rezepten mit >1 Cost-Zeile;
    fuer alle anderen Zeilen ist Best==Worst)."""
    if df_best.empty or df_worst.empty:
        return df_best
    return _merge_worst_case(
        df_best, df_worst,
        keys=["ItemID", "TaskId"],
        worst_cols=["Cost/h", "Gold/h", "Gold pro Stück", "Gold per XP"],
        label="Rohdaten-Worst-Case",
    )


# ============================================================
# KETTEN-ANALYSE ("Ketten" / "Realistisch_Farmbar"-Tabs)
# ============================================================

def _hourly_production(chain) -> dict:
    """Dieselbe Stundenmenge für die Wahl des Wegs und seine spätere Messung."""
    units = 3_600_000.0 / chain.time_ms
    return {"Stück/h": units,
            "RawMaterialCost/h": units * chain.costs if chain.costs_known else None,
            "Nebenertrag/h": units * chain.side_yield,
            "Trank-Bonus/h": units * chain.gathering_gold,
            "_side_items": tuple((item, qty * units, npc) for item, qty, npc in chain.side_items)}


def choose_drop_route(chain, item_id, market_map, recipes, info, *, measure=True):
    """Die Kohle der Lampe nur verkaufen, wenn das Buch den Mehrerlös trägt."""
    def value(route):
        production = _hourly_production(route)
        sale = effective_sell_price(item_id, market_map, info, production["Stück/h"])
        return _measured_route(dict(production, ItemID=item_id, NPCPreis=sale.npc_price,
                                    SoldToNPC=sale.to_npc,
                                    SpielerVerkaufMoeglich=is_player_shop_tradeable(info.get(item_id, {}))))

    measured = measure and SHOW_REASON_ANALYSIS and chain.costs_known
    return use_own_drops(chain, item_id, market_map, recipes, info,
                         measure=value if measured else None)


def build_chain_df(recipe_by_output: dict, market_map: dict, item_info_map: dict,
                   fish_to_cooked: dict, cook_rest: bool = False, *, measure_drops=()) -> pd.DataFrame:
    """Eine Zeile je Produkt. `cook_rest` liefert nur die gekochten Fische, und zwar
    auf dem Weg, der den rohen Rest selbst kocht (s. `choose_fish_routes`)."""
    chain_results = []
    for item_id, recipe in recipe_by_output.items():
        # Handelbarkeit steckt in effective_sell_price (Player-Markt vs. NPC einzeln) -
        # kein eigener Vorab-Filter mehr, sonst faellt auch raus, was man dem NPC
        # sehr wohl verkaufen kann.
        chain = (cook_rest_chain if cook_rest else resolve_chain)(
            item_id, market_map, recipe_by_output, fish_to_cooked, item_info_map)
        if chain is None or chain.time_ms <= 0:
            continue
        chain = choose_drop_route(chain, item_id, market_map, recipe_by_output, item_info_map,
                                  measure=item_id in measure_drops)

        production = _hourly_production(chain)
        actions_per_hour = production["Stück/h"]
        channel = effective_sell_price(item_id, market_map, item_info_map, actions_per_hour)
        sell_price, sold_to_npc = channel.price, channel.to_npc
        # Ein eigenes Angebot kann sich auch ohne aktuelles Gebot lohnen.
        pending_sale = (RANKING_BASIS == "patience" and SHOW_REASON_ANALYSIS
                        and is_player_shop_tradeable(item_info_map.get(item_id, {}))
                        and (market_map.get(item_id) or {}).get("sell", 0) > 0)
        if sell_price <= 0 and not pending_sale:
            continue

        m = market_map.get(item_id) or EMPTY_MARKET
        # Zwei verschiedene Dinge, die frueher vermischt waren und ein Item verworfen
        # haben, das bestens handelbar ist:
        #   erlaubt = das Item DARF im Player Shop gehandelt werden (API-Flag)
        #   duenn   = am besten Gebot liegt weniger als eine Stunde Produktion
        # Ein duennes Top-Gebot ist eine Warnung, kein Ausschluss: direkt darunter kann
        # tiefe Nachfrage stehen (Oak: 6.178 Stueck oben, 327.915 eine Stufe tiefer),
        # und wie tief das Buch wirklich ist, misst das Sheet "Begruendung".
        player_allowed = is_player_shop_tradeable(item_info_map.get(item_id, {}))
        thin_bid = bool(not sold_to_npc and thin_top_bid(m, actions_per_hour))

        revenue_per_hour = actions_per_hour * sell_price
        # Auto-Cook: der rohe Rest des Fangs ist verkaeuflich und wird gutgeschrieben.
        # `side_yield` steht pro Stueck Endprodukt, also mit derselben Rate wie alles
        # andere in dieser Zeile.
        side_yield_per_hour = production["Nebenertrag/h"]
        # Trank-Bonus aller Sammelschritte (auch das Erz im Barren), steht neben dem
        # Nebenertrag, weil er nicht durchs Orderbuch geht - und zaehlt nur mit
        # TRICKERY_GOLD_IN_GOLD_H ins Gold/h.
        counted_gold_per_hour = _counted(production["Trank-Bonus/h"])
        cost_per_hour = production["RawMaterialCost/h"]

        if chain.costs_known:
            profit_per_hour = (revenue_per_hour + side_yield_per_hour + counted_gold_per_hour
                               - cost_per_hour)
        else:
            profit_per_hour = None

        # Ø-Preis-Variante (siehe Kommentar in build_single_step_df)
        revenue_per_hour_avg = (actions_per_hour * net_player_price(m["avg"], actions_per_hour)
                                if (not sold_to_npc and m["avg"] > 0) else None)
        profit_per_hour_avg = (revenue_per_hour_avg + side_yield_per_hour
                               + counted_gold_per_hour - cost_per_hour
                               if (revenue_per_hour_avg is not None and chain.costs_known)
                               else None)

        max_liquidity_ratio = chain.liquidity * actions_per_hour
        if not sold_to_npc and m["buyVol"] > 0:
            max_liquidity_ratio = max(max_liquidity_ratio, actions_per_hour / m["buyVol"])

        skills_involved = sorted(set(s[1] for s in chain.steps_list))
        activities = farm_activities(chain.steps_list)
        # Auto-Cook: die Kette FISCHT nur, der Kochschritt findet nie statt (s.
        # resolve_chain). Das Koch-Rezept als "letzten Schritt" abzurechnen kreidete
        # XP fuer eine Aktion an, die niemand ausfuehrt - bei cooked_tuna 72.000
        # Cooking-XP/h statt der 27.000 Fishing-XP/h, die real anfallen. Skill und
        # Level muessen aus demselben Grund vom Fisch-Rezept kommen.
        final_recipe, final_xp_divisor = recipe, recipe["item_amount"]
        auto_cook_source = next(
            (raw for raw, cooked in fish_to_cooked.items() if cooked == item_id), None)
        if cook_rest:
            # Hier wird wirklich gekocht, aber nur der rohe Teil des Fangs.
            final_xp_divisor = recipe["item_amount"] / chain.steps_list[-1][2]
        elif auto_cook_source is not None and auto_cook_source in recipe_by_output \
                and AUTO_COOK_CHANCE > 0:
            final_recipe = recipe_by_output[auto_cook_source]
            final_xp_divisor = final_recipe["item_amount"] * AUTO_COOK_CHANCE
        elif item_id in fish_to_cooked and 0 < AUTO_COOK_CHANCE < 1:
            # Roher Fisch kommt aus demselben Zug, nur der Rest ist roh (s.
            # `_fishing_with_auto_cook`): je rohem Stueck faellt mehr Fishing-XP an,
            # als das Rezept je Fang ausweist. Die Zeile steht, wenn der gekochte
            # Fisch keine eigene hat - und stand dort mit der Haelfte der XP/h.
            final_xp_divisor = recipe["item_amount"] * (1.0 - AUTO_COOK_CHANCE)

        xp_per_unit_final_step = final_recipe["xp"] / final_xp_divisor

        chain_results.append({
            "Item": recipe["name"], "ItemID": item_id, "Level": final_recipe["level"],
            "FinalSkill": final_recipe["skill"],
            "Farmaktivität": " → ".join(activities), "Farm-Schritte": len(activities),
            "ChainSkills": " -> ".join(skills_involved),
            "ChainDepth": len(chain.steps_list),
            "_cook_rest": cook_rest,
            "FullySelfSufficient": chain.self_sufficient,
            "TimePerItem_sec": chain.time_ms / 1000.0,
            "XP_letzter_Schritt_pro_Stück": xp_per_unit_final_step,
            "Gold/h (Eigenherstellung)": profit_per_hour,
            "Gold/h (Eigenherstellung, Ø-Preis)": profit_per_hour_avg,
            "Gold pro Stück": (profit_per_hour / actions_per_hour
                               if profit_per_hour is not None else None),
            "Stück/h": actions_per_hour,
            "Revenue/h": revenue_per_hour,
            "Revenue/h (Ø-Preis)": revenue_per_hour_avg,
            "Nebenertrag/h": side_yield_per_hour,
            "Trank-Bonus/h": production["Trank-Bonus/h"],
            "Nebenprodukte": ", ".join(
                f"{item_info_map.get(item, {}).get('name', item)} {qty * actions_per_hour:,.1f}/h"
                for item, qty, _ in chain.side_items),
            "_side_items": production["_side_items"],
            "RawMaterialCost/h": cost_per_hour,
            "KostenVollstaendig": chain.costs_known,
            "FehlendeZutaten": ", ".join(chain.missing_ones),
            "SoldToNPC": sold_to_npc,
            "Verkaufspreis": sell_price,
            "NPCPreis": channel.npc_price,
            "SpielerpreisBid": m["buy"] if (player_allowed and m["buy"] > 0) else 0.0,
            "SpielerVerkaufMoeglich": player_allowed,
            "SpielerMarktDuenn": thin_bid,
            "BidVolumen": m["buyVol"],
            "MarketAsk": m["sell"],
            # Fuer die Historie: der gehandelte Tagesschnitt und die Menge am besten
            # Angebot. Beide standen dort fest auf leer - in 17 Laeufen war `avg` nie
            # gefuellt, und "war das letzte Woche auch so?" fragt nach dem, was
            # gehandelt wurde, nicht nach dem Gebot, das gerade oben steht.
            "_avg": m["avg"] or None,
            "_ask_vol": m["sellVol"] or None,
            "LiquidityWarning": max_liquidity_ratio > LIQUIDITY_WARNING_RATIO,
            "LiquidityRatio": round(max_liquidity_ratio, 1),
            "PriceAnomaly": price_anomaly(m) if not sold_to_npc else False,
            "SpreadWarning": wide_spread(m) if not sold_to_npc else False,
            "XP/h (letzter Schritt)": xp_per_unit_final_step * actions_per_hour,
        })
    # Mit Auto-Cook ist roher Fisch kein eigenes Farmziel: derselbe Fischzug steht
    # schon beim gekochten Fisch, samt rohem Rest und mit demselben Gold/h. Die Zeile
    # stuende sonst doppelt in der Empfehlung. Fehlt die gekochte Zeile, bleibt sie.
    if AUTO_COOK_CHANCE > 0:
        present = {row["ItemID"] for row in chain_results}
        chain_results = [row for row in chain_results
                         if fish_to_cooked.get(row["ItemID"]) not in present]
    return pd.DataFrame(chain_results)


def merge_worst_case_chain(df_chain_best: pd.DataFrame, df_chain_worst: pd.DataFrame) -> pd.DataFrame:
    """Analog zu merge_worst_case_single_step, aber fuer die Ketten-Analyse: hier wirkt
    sich die Smelting-Magic-Reichweite auch auf alle nachgelagerten Items aus (z.B.
    haengt titanium_platebody an titanium_bar -> auch dessen Kette bekommt Worst-Spalten,
    obwohl das Platebody-Rezept selbst kein *_bar-Rezept ist)."""
    if df_chain_best.empty or df_chain_worst.empty:
        return df_chain_best
    merged = _merge_worst_case(
        df_chain_best, df_chain_worst,
        keys=["ItemID"],
        worst_cols=[
            "TimePerItem_sec", "Stück/h",
            "Gold/h (Eigenherstellung)", "Gold/h (Eigenherstellung, Ø-Preis)",
            "Gold pro Stück", "XP/h (letzter Schritt)",
        ],
        label="Ketten-Worst-Case",
    )
    if "Gold/h (Eigenherstellung)_Worst" not in merged.columns:
        return merged  # Merge wurde wegen doppelter Schluessel uebersprungen
    merged["CostCaseAmbiguous"] = (
        merged["Gold/h (Eigenherstellung)"] - merged["Gold/h (Eigenherstellung)_Worst"]
    ).abs() > 1e-6
    return merged


def build_chain_variants(recipes: dict, market_map: dict, item_info_map: dict,
                         fish_to_cooked: dict, cook_rest: bool = False) -> pd.DataFrame:
    """Die Ketten samt Worst Case und den Vergleichen ohne Ausruestung, Lager und
    Werkzeuge. `recipes` traegt je Variante das Rezept je Item."""
    def chains(variant):
        return build_chain_df(recipes[variant], market_map, item_info_map, fish_to_cooked, cook_rest,
                              measure_drops=recipes[variant])
    df = merge_worst_case_chain(chains("best"), chains("worst"))
    # Der Standard ohne Zeit-Ausruestung, als Vergleichsspalte.
    df = merge_chain_variant(df, chains("plain"))
    # Und ohne Lager-Upgrades: die Differenz ist der Lager-Bonus.
    df = add_storage_bonus(df, chains("no_storage"))
    return add_tools_bonus(df, chains("no_tools"))


def _measured_route(row: dict) -> float | None:
    """Gold/h einer Kette durchs Orderbuch, nach der Zahl des Rangs (`RANKING_BASIS`)."""
    item_id = int(row["ItemID"])
    depth = fetch_orderbook_depth(item_id)
    if depth is None:
        return None
    levels = buy_levels_from_depth(depth) if row["SpielerVerkaufMoeglich"] else []
    full = _measure_production(row, item_id, depth, levels, _num(row["NPCPreis"]),
                               bool(row["SoldToNPC"]), row.get("_tool_drops") or ())
    if full is None:
        return None
    if RANKING_BASIS == "patience" and row["SpielerVerkaufMoeglich"]:
        units = full["units"]
        patience = patience_analysis(depth, max((p for p, _ in levels), default=0.0), units,
                                     full["cost"] / units, full["side_now"] / units)["gold_h"]
        if patience is not None:
            return patience
    return full["now"]


def choose_fish_routes(df_chain: pd.DataFrame, df_cook: pd.DataFrame) -> pd.DataFrame:
    """Je gekochtem Fisch der bessere Weg: rohen Rest verkaufen oder selbst kochen.

    Die Rangliste kannte nur das Verkaufen. Der Farmplaner im Studio pruefte beides,
    und derselbe Fisch stand an zwei Stellen mit zwei Zahlen (25.12.2026, acht Fische;
    cooked_anglerfish 248.133 gegen 262.274). Entschieden wird am Orderbuch: der
    Bestpreis fuer rohe Piranhas galt fuer 321 von 1.943 Stueck je Stunde. Fehlt ein
    Buch, zaehlt fuer BEIDE Wege das Papier - gemessen gegen geschaetzt ist kein
    Vergleich.
    """
    if df_chain.empty or df_cook.empty:
        return df_chain
    sell = {row["ItemID"]: row for row in df_chain.to_dict("records")}
    pairs = [(sell[row["ItemID"]], row) for row in df_cook.to_dict("records")
             if row["ItemID"] in sell]
    if SHOW_REASON_ANALYSIS:
        preload_orderbooks([i for row, _ in pairs
                            for i in (row["ItemID"], *(s[0] for s in row["_side_items"]))],
                           "Fische roh oder gekocht")
    better = set()
    for row, cook in pairs:
        values = [_measured_route(r) for r in (row, cook)] if SHOW_REASON_ANALYSIS else [None]
        if None in values:
            values = [_num(r["Gold/h (Eigenherstellung)"]) for r in (row, cook)]
        if values[1] > values[0]:
            better.add(row["ItemID"])
    if not better:
        return df_chain
    return pd.concat([df_chain[~df_chain["ItemID"].isin(better)],
                      df_cook[df_cook["ItemID"].isin(better)]], ignore_index=True)


PLAIN_COLUMN = "Gold/h ohne Ausrüstung"
NO_STORAGE_COLUMN = "Gold/h ohne Lager"
STORAGE_COLUMN = "Lager-Bonus/h"
NO_TOOLS_COLUMN = "Gold/h ohne Werkzeuge"
TOOLS_COLUMN = "Werkzeug-Bonus/h"


def merge_chain_variant(df_chain: pd.DataFrame, df_variant: pd.DataFrame,
                        column: str = PLAIN_COLUMN) -> pd.DataFrame:
    """Haengt Gold/h derselben Kette unter anderen Annahmen als Spalte `column` an.

    Zwei Varianten gibt es: ohne Ausruestung, die Zeit spart (der Standard,
    `normalize_recipe(without_equipment=True)`), und ohne Lager-Upgrades
    (`without_storage=True`). Gerechnet wie das Papier-Gold/h und nicht durchs
    Orderbuch gemessen - ein Vergleichswert, kein Rang.
    """
    if df_chain.empty:
        return df_chain
    other = (df_variant.set_index("ItemID")["Gold/h (Eigenherstellung)"]
             if not df_variant.empty else pd.Series(dtype="float64"))
    if column == PLAIN_COLUMN and TRICKERY_GOLD_IN_GOLD_H and not df_variant.empty:
        # Der Standardbalken zeigt die Variante ohne Trank. Sie sammelt mit
        # ihrer eigenen Geschwindigkeit und bekommt entsprechend weniger Trankgold.
        other = other - df_variant.set_index("ItemID")["Trank-Bonus/h"]
    return df_chain.assign(**{column: df_chain["ItemID"].map(other)})


def add_bonus(df_chain: pd.DataFrame, df_without: pd.DataFrame, without_column: str,
              bonus_column: str, variant_key: str) -> pd.DataFrame:
    """Gold/h mit gegen ohne etwas, beides Papier - die Differenz als `bonus_column`."""
    merged = merge_chain_variant(df_chain, df_without, without_column)
    if merged.empty:
        return merged
    # Die Messung verkauft diese zweite Produktion ins selbe Buch. So werden bei
    # einer anderen Produktionsrate auch Steuern, Preisstufen und Nebenertrag neu bewertet.
    fields = ["Stück/h", "RawMaterialCost/h", "Nebenertrag/h", "Trank-Bonus/h", "_side_items"]
    variants = (df_without.set_index("ItemID").filter(items=fields).to_dict("index")
                if not df_without.empty else {})
    return merged.assign(**{bonus_column: merged["Gold/h (Eigenherstellung)"] - merged[without_column],
                            variant_key: [variants.get(i) for i in merged["ItemID"]]})


def add_tools_bonus(df_chain: pd.DataFrame, df_without: pd.DataFrame) -> pd.DataFrame:
    """Was die Guardian-Werkzeuge einbringen: Mallet (Planken) und Lamp (Kohle) als
    Drops, der Brewing spoon als gesparte Zutaten - dieselbe Rechnung wie beim
    Lager-Bonus. Fest ausgeruestet, also im Rang.

    Dazu `_tool_drops`: welche Nebenprodukte erst die Werkzeuge bringen (die
    Planke, die Kohle). Sie werden zum jeweiligen Schnitt ihres Produkts bewertet."""
    merged = add_bonus(df_chain, df_without, NO_TOOLS_COLUMN, TOOLS_COLUMN, "_without_tools")
    if merged.empty or "_side_items" not in merged.columns:
        return merged
    plain = ({} if df_without.empty or "_side_items" not in df_without.columns
             else df_without.set_index("ItemID")["_side_items"].to_dict())
    def drops(item_id, side_items):
        before = {int(i) for i, _, _ in plain.get(item_id) or ()}
        return frozenset(int(i) for i, _, _ in side_items or () if int(i) not in before)

    return merged.assign(
        _tool_drops=[drops(i, s) for i, s in zip(merged["ItemID"], merged["_side_items"])])


def add_storage_bonus(df_chain: pd.DataFrame, df_without: pd.DataFrame) -> pd.DataFrame:
    """Was die gebauten Lager (Seed, Material) je Stunde einbringen: Gold/h mit
    gegen ohne sie, beides Papier. Das Lager spart Material - in einer Kette, die
    alles selbst farmt, heisst das weniger Sammelzeit je Stueck, beim Zukauf weniger
    Einkauf. Anders als der Trank ist es kein Verbrauchsgut: es steckt im Rang."""
    return add_bonus(df_chain, df_without, NO_STORAGE_COLUMN, STORAGE_COLUMN, "_without_storage")


# Ein Orderbuch je Item und Lauf. Drei Stellen fragen denselben Endpoint (Begruendung,
# Preis-Sensitivitaet, Langzeit-Schnitte), und die zehn Items der Sensitivitaet sind
# immer auch unter den gemessenen - ohne Zwischenspeicher wurden sie doppelt geholt.
# Nur Treffer werden gemerkt; ein Fehlschlag darf es beim naechsten Mal nochmal versuchen.
_orderbook_cache: dict[int, dict] = {}


# Wann der letzte Orderbuch-Abruf losging (time.monotonic), fuer den Takt.
def load_usual_prices() -> dict:
    """Übliche Preise und Trends für den Farmplaner - oder leer.

    Beiwerk: ohne sie rechnet der Planer mit den heutigen Geboten. Ein Ausfall
    beendet deshalb den Lauf nicht, er steht nur da."""
    try:
        _pace_request()
        payload = _get_json(PRICE_HISTORY_URL, timeout=60, context="Preisverlauf").json()
    except (RuntimeError, ValueError) as exc:
        print(f"⚠ Preisverlauf fehlt, der Farmplaner kennt nur die heutigen Gebote: {exc}")
        return {}
    usual = planner.usual_prices(payload)
    if not usual:
        print("⚠ Preisverlauf: keine brauchbaren Einträge. Feldnamen der API prüfen.")
    return usual


_last_request_at = float("-inf")


def _pace_request() -> None:
    """Haelt ORDERBOOK_REQUEST_INTERVAL_S zwischen zwei Abrufen ein, gemessen von
    Start zu Start - die Antwortzeit kommt also nicht noch obendrauf."""
    global _last_request_at
    remaining = _last_request_at + ORDERBOOK_REQUEST_INTERVAL_S - time.monotonic()
    if remaining > 0:
        _market_sleep(remaining)
    _last_request_at = time.monotonic()


def _quota_wait_seconds(response) -> float:
    """Bis das Minutenfenster der API neu beginnt (Header X-Rate-Limit-Reset,
    sieben Nachkommastellen, deshalb gekuerzt), ohne Header 20 s."""
    try:
        reset = datetime.fromisoformat(response.headers["X-Rate-Limit-Reset"][:26] + "+00:00")
    except (KeyError, ValueError):
        return 20.0
    return min(65.0, max(1.0, (reset - datetime.now(timezone.utc)).total_seconds() + 1.0))


def _wait_for_quota(response) -> None:
    seconds = _quota_wait_seconds(response)
    print(f"  API-Limit erreicht (50 Abrufe je Minute) - warte {seconds:.0f} s "
          "auf das naechste Fenster ...")
    _market_sleep(seconds)


def _valid_depth(depth, item_id: int) -> bool:
    """Ein unlesbares Buch darf keine Messung mit null Erlös ergeben."""
    if not isinstance(depth, dict) or depth.get("itemId", item_id) != item_id:
        return False
    for field in (*COMPREHENSIVE_AVG_FIELDS.values(), COMPREHENSIVE_VOLUME_FIELD):
        if depth.get(field) is not None and not _market_number(depth[field]):
            return False
    sides = ("highestBuyPricesWithVolume", "lowestSellPricesWithVolume")
    # Eine ausdrücklich leere Liste ist eine Messung, ein Fehlerobjekt keine.
    if not any(side in depth for side in sides):
        return False
    for side in sides:
        levels = depth.get(side, [])
        if not isinstance(levels, list) or any(
                not isinstance(row, dict) or not _market_number(row.get("key"))
                or not _market_number(row.get("value")) for row in levels):
            return False
    return True


def fetch_orderbook_depth(item_id: int) -> dict | None:
    """Das Orderbuch eines Items, oder None, wenn es nicht abrufbar war.

    **None heisst "unbekannt", nicht "leer".** Am 04.10.2026 liefen 66 Abrufe in
    einer Minute ins Limit der API (HTTP 429), 18 Buecher kamen nicht an, und weil
    die Begruendung ein fehlendes Buch wie eines ohne Gebote las, standen dort
    mahogany, teak, coal_ore & Co. mit 0 Gold/h. Bei 429 wird deshalb gewartet.
    """
    if item_id in _orderbook_cache:
        return _orderbook_cache[item_id]
    url = COMPREHENSIVE_URL_TEMPLATE.format(item_id=item_id)
    for attempt in range(ORDERBOOK_QUOTA_RETRIES + 1):
        _check_cancel()
        _pace_request()
        try:
            r = requests.get(url, timeout=15)
        except Exception:
            return None
        if r.status_code != 429 or attempt == ORDERBOOK_QUOTA_RETRIES:
            break
        _wait_for_quota(r)
    try:
        depth = r.json() if r.status_code == 200 else None
    except ValueError:
        return None
    if not _valid_depth(depth, item_id):
        return None
    _orderbook_cache[item_id] = depth
    return depth


def preload_orderbooks(item_ids: list, what: str = "Orderbuecher") -> None:
    """Holt die Buecher aller Items im Takt in den Zwischenspeicher.

    Hier liefen einmal acht Abrufe parallel. Schneller war das nur bis zum Limit der
    API: danach stand der Lauf, und das Kontingent war fuer alles andere auf diesem
    Anschluss mit aufgebraucht (s. ORDERBOOK_REQUEST_INTERVAL_S). Zwischendurch
    steht, wie weit es ist - Stille sieht aus wie ein Haenger.
    """
    remaining = [int(i) for i in dict.fromkeys(item_ids) if int(i) not in _orderbook_cache]
    for n, item_id in enumerate(remaining, 1):
        fetch_orderbook_depth(item_id)
        # Alle 5 sind rund acht Sekunden; das Studio zeigt aus dieser Zeile den
        # Stand (market_progress in bridge_market.py).
        if n % 5 == 0 or n == len(remaining):
            print(f"  {what}: {n}/{len(remaining)}", flush=True)


def preload_ingredient_books(recipes: list, market_map: dict, item_info_map: dict) -> None:
    """Holt die Buecher aller kaufbaren Zutaten, damit der Farmplaner alle Angebote kennt.

    Ohne Buch blieb ihm das billigste Angebot aus der Sammelabfrage. Am 25.12.2026
    standen dort 32 Drachenfruchtsamen (unter MIN_BUY_ASK_VOLUME), dahinter 1.366 -
    die Zutat galt als nicht kaufbar, und Drachenfrucht (405.080 Gold/h) fehlte.
    """
    preload_orderbooks([c["Item"] for r in recipes for c in r["costs"]
                        if market_map.get(c["Item"], {}).get("sell", 0) > 0
                        and is_player_shop_tradeable(item_info_map.get(c["Item"], {}))], "Zutaten")


def enrich_with_longterm_averages(df: pd.DataFrame) -> pd.DataFrame:
    """Ergaenzt Rohdaten um Avg1D/Avg7D/Avg30D/Volume1D aus dem comprehensive-Endpoint -
    1 Request pro EINDEUTIGEM ItemID (dedupliziert, da dasselbe Item ueber mehrere
    Rezepte/Skills auftauchen kann). Nur aktiv bei SHOW_LONGTERM_AVERAGES=True, da das
    bei vielen Items in Rohdaten mehrere Minuten dauern kann. Nur fuer Rohdaten gedacht -
    Ketten/Realistisch_Farmbar/Nach_Skill_Level bleiben bewusst schlank."""
    unique_ids = [int(x) for x in df["ItemID"].unique().tolist()]
    print(f"Hole 1-/7-/30-Tage-Durchschnitt fuer {len(unique_ids)} eindeutige Items "
          "(comprehensive-Endpoint, 1 Request/Item, das dauert einen Moment)...")

    preload_orderbooks(unique_ids, "Langzeit-Schnitte")
    rows = []
    fields_missing_warned = False
    for i, item_id in enumerate(unique_ids, 1):
        depth = fetch_orderbook_depth(item_id)
        entry = {"ItemID": item_id}
        if depth is not None:
            for col, field in COMPREHENSIVE_AVG_FIELDS.items():
                entry[col] = depth.get(field)
            entry["Volume1D"] = depth.get(COMPREHENSIVE_VOLUME_FIELD)
            if not fields_missing_warned and all(entry[c] is None for c in COMPREHENSIVE_AVG_FIELDS):
                print(f"⚠ Erwartete Avg-Felder {list(COMPREHENSIVE_AVG_FIELDS.values())} nicht in der "
                      f"Antwort gefunden. Tatsaechliche Keys: {sorted(depth.keys())}\n"
                      "  -> Feldnamen in COMPREHENSIVE_AVG_FIELDS anpassen.")
                fields_missing_warned = True
        else:
            for col in COMPREHENSIVE_AVG_FIELDS:
                entry[col] = None
            entry["Volume1D"] = None
        rows.append(entry)

        if i % 25 == 0 or i == len(unique_ids):
            print(f"  ... {i}/{len(unique_ids)}")

    avg_df = pd.DataFrame(rows)
    return df.merge(avg_df, on="ItemID", how="left")


def drop_outlier_listings(market_map: dict, fetch_ids) -> list:
    """Bestpreise weit weg vom gehandelten Schnitt zaehlen nicht (s. `implausible_top`,
    `OUTLIER_PRICE_FACTOR`) - ueber den ganzen Markt, denn auch die Marktwert-Tabelle
    fuer den Autoclicker liest diese Preise.

    Die naechste echte Stufe holt das Orderbuch, aber **nur fuer `fetch_ids`** (die
    Items der Rezepte); bei allen anderen faellt die Seite ohne Abruf weg. Hier wurde
    einmal fuer jedes betroffene Item des Markts abgerufen - 36 Abrufe, und zusammen
    mit der Begruendung lief der Lauf ins Limit der API (50 je Minute). Ein Ausreisser
    ohne Ersatz kann nichts mehr aufblaehen; fuer die Rechnung zaehlt der Ersatz.
    Rueckgabe: ``(item_id, vorher, nachher)`` je korrigiertem Item.
    """
    wanted = set(fetch_ids)
    # Was in die Rechnung eingeht, zuerst - die Konsole zeigt nur die ersten acht.
    suspicious = sorted((item_id for item_id, entry in market_map.items()
                         if implausible_top(entry)), key=lambda item_id: item_id not in wanted)
    preload_orderbooks([item_id for item_id in suspicious if item_id in wanted],
                       "Ausreisser im Buch")
    changes = []
    for item_id in suspicious:
        before = market_map[item_id]
        depth = fetch_orderbook_depth(int(item_id)) if item_id in wanted else None
        market_map[item_id] = corrected_top(before, depth)
        changes.append((item_id, before, market_map[item_id]))
    return changes


def print_outlier_changes(changes: list, item_info_map: dict, limit: int = 8):
    """Welche Bestpreise ignoriert wurden - eine Korrektur, die niemand sieht, haelt
    man spaeter fuer einen Rechenfehler."""
    if not changes:
        return
    print(f"ℹ {len(changes)} Bestpreise haetten die Rechnung geschoent (Gebot mehr als Faktor "
          f"{OUTLIER_PRICE_FACTOR:g} ueber dem gehandelten Schnitt, Angebot so weit darunter) "
          "und zaehlen nicht:")
    for item_id, before, after in changes[:limit]:
        name = item_info_map.get(item_id, {}).get("name", f"item_{item_id}")
        parts = [f"{label} {before[side]:,} -> {after[side]:,}" if after[side] else
                 f"{label} {before[side]:,} -> keins"
                 for side, label in (("buy", "Gebot"), ("sell", "Angebot"))
                 if before[side] != after[side]]
        print(f"    {name:<28} {', '.join(parts)}  (Schnitt {before.get('avg', 0):,.0f})")
    if len(changes) > limit:
        print(f"    ... und {len(changes) - limit} weitere")


def price_points_from_depth(depth: dict) -> list:
    """5 hoechste Buy-Preise (aufsteigend, niedrigster zuerst) + 5 niedrigste Sell-Preise
    (aufsteigend). Fehlende Tiefenstufen (dünner Markt) werden mit None aufgefuellt.

    Dieselben Stufen wie ueberall, also ohne Ausreisser: das Oak-Angebot zu
    464.650 g stand hier als 1,56 Mrd. Gold/h und drueckte jede andere Linie auf
    die Nulllinie."""
    buys = sorted(price for price, _ in buy_levels_from_depth(depth))[-5:]
    while len(buys) < 5:
        buys.insert(0, None)
    sells = sorted(price for price, _ in sell_levels_from_depth(depth))[:5]
    while len(sells) < 5:
        sells.append(None)
    return buys + sells


PRICE_SENSITIVITY_LABELS_SHORT = ["Buy1", "Buy2", "Buy3", "Buy4", "Buy5", "Sell1", "Sell2", "Sell3", "Sell4", "Sell5"]


def build_price_sensitivity_data(df_chain: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Live-Orderbook-Tiefe der Top-N FullySelfSufficient-Items, 1 Zeile pro Item mit
    Preis + Gold/s je Preispunkt. Speist Chart UND Excel-Sheet aus einem Abruf.

    Die *_Gold_h-Spalten sind NETTO: Materialkosten abgezogen und die 1% Marktsteuer
    schon eingerechnet, also direkt mit "Gold/h (Eigenherstellung)" vergleichbar.
    NPC_Gold_h ist die steuerfreie Vergleichslinie desselben Items. Zweiter
    Rueckgabewert: Items, die ohnehin ueber den NPC verkauft werden."""
    # Nur Ketten mit bekannten Kosten: eine Kurve ueber einen Gewinn, dessen Kosten
    # niemand kennt, waere eine Linie ohne Aussage.
    top = df_chain[df_chain["FullySelfSufficient"]
                   & df_chain["Gold/h (Eigenherstellung)"].notna()].sort_values(
        "Gold/h (Eigenherstellung)", ascending=False
    ).head(PRICE_SENSITIVITY_TOP_N)

    preload_orderbooks(top["ItemID"].tolist(), "Preis-Sensitivitaet")
    rows = []
    npc_items = []
    for _, row in top.iterrows():
        depth = fetch_orderbook_depth(int(row["ItemID"]))
        if depth is None:
            continue
        prices = price_points_from_depth(depth)
        units_h = row["Stück/h"]
        cost_per_item = (_num(row["RawMaterialCost/h"]) / units_h) if units_h > 0 else 0.0
        # Auto-Cook-Nebenertrag gehoert dazu: er faellt bei jedem Preispunkt gleich an
        # und verschoebe sonst die ganze Kurve nach unten.
        side_per_unit = ((_num(row.get("Nebenertrag/h")) + _counted(_num(row.get("Trank-Bonus/h"))))
                         / units_h) if units_h > 0 else 0.0
        npc_price = row.get("NPCPreis", 0) or 0.0
        # Vergleichslinie: was dasselbe Zeitbudget beim NPC einbraechte (steuerfrei)
        npc_gold_h = (units_h * (npc_price + side_per_unit - cost_per_item)
                      if npc_price else None)

        data = {
            "Item": row["Item"], "ItemID": int(row["ItemID"]), "FinalSkill": row["FinalSkill"],
            "SoldToNPC": bool(row["SoldToNPC"]),
            "Kosten_pro_Stück": cost_per_item,
            "NPC-Preis": npc_price or None,
            "NPC_Gold_h": round(npc_gold_h) if npc_gold_h is not None else None,
        }
        for label, p in zip(PRICE_SENSITIVITY_LABELS_SHORT, prices):
            data[f"{label}_Preis"] = p
            data[f"{label}_Gold_h"] = (
                (units_h * (net_player_price(p, units_h) + side_per_unit - cost_per_item))
                if p is not None else None)
        rows.append(data)

        if bool(row["SoldToNPC"]):
            npc_items.append(str(row["Item"]))

    return pd.DataFrame(rows), npc_items


def build_price_sensitivity_chart(df_sens: pd.DataFrame, npc_items: list[str],
                                   path: str = PRICE_SENSITIVITY_CHART_PATH):
    """Liniendiagramm Gold/h (netto) ueber die 10 Orderbook-Preispunkte, eine Linie je
    Item. Punkte auf oder unter dem NPC-Niveau desselben Items werden rot markiert -
    dort lohnt der Player Shop nicht mehr. Fehlt matplotlib, wird nur der Chart
    uebersprungen; das Excel-Sheet mit denselben Zahlen entsteht trotzdem."""
    try:
        import matplotlib.pyplot as plt  # lazy: nur noetig, wenn Flag aktiv
    except ImportError:
        print("ℹ matplotlib nicht installiert - Preis-Sensitivitaets-Chart wird uebersprungen "
              "(die Zahlen stehen trotzdem im Excel-Sheet 'Preis_Sensitivitaet'). "
              "Nachinstallieren mit: pip install matplotlib")
        return

    if df_sens.empty:
        print("Preis-Sensitivitaets-Chart: keine FullySelfSufficient-Items gefunden.")
        return

    labels = ["Buy1\n(niedrigster)", "Buy2", "Buy3", "Buy4", "Buy5\n(höchster Bid)",
              "Sell1\n(billigster)", "Sell2", "Sell3", "Sell4", "Sell5\n(teuerster)"]

    fig, ax = plt.subplots(figsize=(12, 7))
    red_x, red_y = [], []
    colors_list = PRICE_SENSITIVITY_SERIES_COLORS
    styles = PRICE_SENSITIVITY_SERIES_STYLES
    # Das Aussehen haengt am ITEM-NAMEN, nicht an der Rangposition. Gezeichnet (und in der
    # Legende gelistet) wird weiter nach Gold/h, aber die Farbe kommt aus der alphabetisch
    # sortierten Liste. Sonst waere oak heute blau und morgen aqua, sobald sich die
    # Rangfolge durch Preisbewegungen dreht - und ein Vergleich zweier Laeufe waere wertlos.
    # Der Index ist je Item eindeutig, also kann sich keine Kombination doppeln.
    color_index = {name: i for i, name in enumerate(sorted(str(n) for n in df_sens["Item"]))}
    for _, row in df_sens.iterrows():
        ys_raw = [row[f"{label}_Gold_h"] for label in PRICE_SENSITIVITY_LABELS_SHORT]
        xs = [i2 for i2, v in enumerate(ys_raw) if pd.notna(v)]
        ys = [v for v in ys_raw if pd.notna(v)]
        idx = color_index[str(row["Item"])]
        ax.plot(xs, ys, marker="o", markersize=5, linewidth=2,
                color=colors_list[idx % len(colors_list)],
                linestyle=styles[(idx // len(colors_list)) % len(styles)],
                label=str(row["Item"]))

        # Punkte einsammeln, an denen der Player Shop den NPC nicht mehr schlaegt
        npc = row.get("NPC_Gold_h")
        if pd.notna(npc):
            for x, y in zip(xs, ys):
                if y <= npc:
                    red_x.append(x)
                    red_y.append(y)

    if red_x:
        # Weisser Ring statt dunkelrotem: die Punkte liegen AUF den Linien, und der Ring
        # in Hintergrundfarbe trennt sie davon ab. Keine Serienfarbe liegt naeher als
        # Delta-E 16.8 an diesem Rot - die Punkte sind also auch als Farbe eindeutig,
        # nicht nur durch ihre Form.
        ax.scatter(red_x, red_y, color=NPC_MARKER_COLOR, s=70, zorder=5,
                   edgecolors="white", linewidths=1.2,
                   label="NPC-Verkauf gleich gut oder besser")

    ax.set_xticks(range(10))
    ax.set_xticklabels(labels)
    ax.axvline(4.5, color="gray", linestyle="--", linewidth=1)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_ylabel("Gold/h (netto: Materialkosten und 1% Marktsteuer abgezogen)")
    ax.set_title(f"Top-{PRICE_SENSITIVITY_TOP_N} FullySelfSufficient: Gold/h über Orderbook-Tiefe\n"
                 "rote Punkte = NPC-Vendor bringt hier mindestens genauso viel")
    ax.legend(loc="best", fontsize=8, ncol=2)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)

    print(f"Preis-Sensitivitaets-Chart gespeichert: {path}")
    if npc_items:
        print(f"ℹ Aktuell ueber NPC-Vendor verkauft (fixer Preis, nicht auf der Kurve): {', '.join(npc_items)}")


# ---------------------------------------------------------------
# Empfehlung: was farmen, was bringt es, an wen verkaufen
# ---------------------------------------------------------------

RECOMMENDATION_COLUMNS = [
    "Rang", "Item", "ItemID", "Skills", "Gold/h realistisch", "Gold/h Quelle", "Gold/h gewichtet", "Gold/h",
    "Trank-Bonus/h", "Lager-Bonus/h", "Werkzeug-Bonus/h", "Gold/h ohne Ausrüstung",
    "Verlässlichkeit",
    "Gold/h (ungünstigster Fall)",
    "Sek pro Stück", "Stück/h", "Gold pro Stück",
    "Verkauf an", "Erlös pro Stück", "Spieler-Gebot (brutto)", "NPC-Preis", "Vorteil",
    "Alles selbst farmbar", "Warnung", "Hinweis",
]


def _reliability(r) -> tuple[float, str]:
    """`chain_reliability()` fuer eine Zeile des Ketten-Sheets."""
    return chain_reliability(r["ChainSkills"], bool(r.get("FullySelfSufficient", True)),
                             _num(r.get("Revenue/h")) + _num(r.get("Nebenertrag/h"))
                             + _counted(_num(r.get("Trank-Bonus/h"))),
                             _num(r.get("RawMaterialCost/h")))


def _item_key(*frames) -> str:
    """IDs verbinden die aktuellen Tabellen. Ältere Übersichten kennen nur Namen."""
    return "ItemID" if all("ItemID" in f and f["ItemID"].notna().all()
                           for f in frames if f is not None and not f.empty) else "Item"


def build_recommendation_df(df_chain: pd.DataFrame) -> pd.DataFrame:
    """Eine Zeile pro Endprodukt, sortiert nach Gold/h - reduziert auf die Frage
    "was lohnt sich pro Zeit und an wen verkaufe ich es?". Alles andere steht in den
    ausfuehrlichen Sheets."""
    if df_chain.empty:
        return pd.DataFrame(columns=RECOMMENDATION_COLUMNS)

    # Ketten mit unbekanntem Zutatenpreis koennen nicht ranken: ihr Gold/h ist leer,
    # und eine 0 einzusetzen hiesse, sie als "verdient nichts" einzusortieren, obwohl
    # niemand weiss, was sie verdienen. Sie stehen weiter im Ketten-Sheet, mit Grund.
    src = df_chain[df_chain["Gold/h (Eigenherstellung)"].notna()].copy()
    if src.empty:
        return pd.DataFrame(columns=RECOMMENDATION_COLUMNS)

    # Nach gewichtetem Gold/h sortieren: unplanbarer Nachschub und eine Kette, die
    # vor allem Zukauf weiterreicht, sollen die Empfehlung nicht anfuehren, auch wenn
    # die reine Rechnung dafuer spricht (s. chain_reliability in pricing.py).
    reliability = {idx: _reliability(r) for idx, r in src.iterrows()}
    src["_weighted"] = [weighted_gold(g, reliability[idx][0])
                        for idx, g in src["Gold/h (Eigenherstellung)"].items()]
    src = src.sort_values("_weighted", ascending=False, kind="stable")

    rows = []
    for rank, (idx, r) in enumerate(src.iterrows(), 1):
        factor, factor_reason = reliability[idx]
        npc, player = r.get("NPCPreis", 0) or 0, r.get("SpielerpreisBid", 0) or 0
        to_npc = bool(r["SoldToNPC"])
        # Vergleich netto gegen netto: das Spielergebot verliert noch die Marktsteuer,
        # der NPC-Preis nicht.
        units_h = _num(r.get("Stück/h"))
        player_net = net_player_price(player, units_h or 1.0) if player else 0.0
        selected, alternative = (npc, player_net) if to_npc else (player_net, npc)
        advantage = (selected / alternative - 1) if alternative > 0 else None

        warn = []
        if r.get("SpielerMarktDuenn"):
            warn.append(f"Top-Gebot dünn ({int(_num(r.get('BidVolumen'))):,} Stk)")
        if to_npc and player_net > npc:
            warn.append("Spielergebot wäre höher, aber nicht erreichbar – s. Begründung")
        if r.get("LiquidityWarning"):
            warn.append("Absatz knapp")
        if r.get("SpreadWarning"):
            warn.append("breiter Spread")
        if r.get("PriceAnomaly"):
            warn.append("Preis untypisch")
        if not r.get("FullySelfSufficient"):
            warn.append(history.PURCHASE_WARNING)

        worst = r.get("Gold/h (Eigenherstellung)_Worst")
        rows.append({
            "Rang": rank,
            "Item": r["Item"], "ItemID": r.get("ItemID"),
            "Skills": r["ChainSkills"],
            "Gold/h gewichtet": round(weighted_gold(r["Gold/h (Eigenherstellung)"], factor)),
            "Gold/h": round(r["Gold/h (Eigenherstellung)"]),
            # Was Potion of Trickery dazu brächte - zählt nur mit
            # TRICKERY_GOLD_IN_GOLD_H schon im Gold/h.
            "Trank-Bonus/h": round(_num(r.get("Trank-Bonus/h"))) or None,
            # Was die Lager einbringen - steckt im Gold/h, steht zum Ablesen daneben.
            "Lager-Bonus/h": (round(r[STORAGE_COLUMN])
                              if pd.notna(r.get(STORAGE_COLUMN)) else None),
            "Werkzeug-Bonus/h": (round(r[TOOLS_COLUMN])
                                 if pd.notna(r.get(TOOLS_COLUMN)) else None),
            # Der Standard ohne Zeit-Ausruestung (s. merge_chain_variant) - zum
            # Vergleich, nicht fuer den Rang.
            "Gold/h ohne Ausrüstung": (round(r["Gold/h ohne Ausrüstung"])
                                      if pd.notna(r.get("Gold/h ohne Ausrüstung")) else None),
            "Verlässlichkeit": round(factor, 3),
            "Gold/h (ungünstigster Fall)": round(worst) if pd.notna(worst) else None,
            "Sek pro Stück": round(r["TimePerItem_sec"], 2),
            "Stück/h": _display_rate(r["Stück/h"]),
            "Gold pro Stück": round(r["Gold pro Stück"], 1),
            "Verkauf an": "NPC-Vendor" if to_npc else "Spieler",
            "Erlös pro Stück": round(r.get("Verkaufspreis", 0), 2),
            "Spieler-Gebot (brutto)": round(player, 2) if player else None,
            "NPC-Preis": round(npc, 2) if npc else None,
            "Vorteil": (f"+{advantage:.0%}" if advantage is not None
                        else ("kein Spielerverkauf erlaubt" if to_npc
                              else "kein NPC-Verkauf erlaubt")),
            "Alles selbst farmbar": bool(r.get("FullySelfSufficient")),
            "Warnung": ", ".join(warn),
            "Hinweis": factor_reason,
        })
    return pd.DataFrame(rows, columns=RECOMMENDATION_COLUMNS)


def print_recommendation(summary: pd.DataFrame):
    """Dieselbe Netto-Rangfolge wie im Studio und im ersten Excel-Blatt."""
    if summary.empty:
        print("Keine selbst farmbaren Items mit bekanntem Ertrag gefunden.")
        return
    print("\n=== SELBST FARMEN: NETTO-GOLD PRO STUNDE ===")
    print(f"{'#':>3}  {'Item':<26}{'Gold/h':>12}  {'Quelle':<12}Verkaufsweg")
    for _, row in summary.iterrows():
        name = row["Produkt"] if pd.notna(row["Produkt"]) else row["Item"]
        print(f"{row['Platz']:>3}  {name:<26}{row['Gold/h aktuell']:>12,.0f}  "
              f"{row['Gold/h Quelle']:<12}{row['Verkauf an']}")


# ---------------------------------------------------------------
# Begruendung: warum lohnt sich ein Item - und warum nicht
# ---------------------------------------------------------------

def _format_levels(levels: list, max_n: int = 5) -> str:
    top = sorted(levels, key=lambda x: x[0], reverse=True)[:max_n]
    return "  |  ".join(f"{p:,.0f}g x {m:,.0f}" for p, m in top)


def _price_position_text(position: float | None, trend: str) -> str:
    """Einordnung der Momentaufnahme gegen den eigenen 30-Tage-Verlauf."""
    if position is None or abs(position) < PRICE_POSITION_HINT_RATIO:
        return ""
    if position < 0:
        text = f"Kurs liegt {-position:.0%} UNTER dem 30-Tage-Schnitt (Verkauf in eine Delle)"
    else:
        text = f"Kurs liegt {position:.0%} ueber dem 30-Tage-Schnitt (eher Ausnahme als Normalfall)"
    return f"{text}, Trend {trend}" if trend else text


def _patience_text(patience: dict | None) -> str:
    """Was ein eigenes Angebot brächte - nur erwähnen, wenn es sich lohnt."""
    if not patience or patience.get("markup") is None or patience["markup"] < 0.02:
        return ""
    text = (f"mit eigenem Angebot zu {patience['price']:,.0f}g waeren es "
            f"{patience['markup']:+.0%} ({patience['gold_h']:,.0f} Gold/h)")
    waiting = patience.get("waiting_h")
    if waiting is not None:
        offered = "1 Stueck" if patience.get("per_piece") else "1 h Produktion"
        text += (f", {offered} liegt dann ~{waiting:,.0f} h im Buch"
                 if waiting >= 1 else f", {offered} ist in unter 1 h weg")
    return text


def _verdict(to_npc: bool, npc: float, top_price: float, hours_coverage: float,
             average: float, loss: float, warning: str, deviation: float = 0.0,
             position: float | None = None, trend: str = "",
             patience: dict | None = None, sold: str = "eine Stunde Produktion",
             dropped_bid: tuple | None = None, hours_per_piece: float = 0.0) -> str:
    """Ein Satz Klartext: warum ist das Item gut oder eben nicht.

    `sold` ist das, was verkauft wurde - eine Stunde Produktion, bei Ketten unter
    einem Stueck je Stunde ein Stueck (s. build_reason_df). `dropped_bid` ist das
    beste Gebot, das bei solchen Ketten nicht mitzaehlt (s. bids_for_measurement)."""
    if to_npc:
        if top_price <= 0:
            return "Nur NPC: kein brauchbares Kaufgebot im Player Shop."
        return (f"NPC zahlt {npc:,.0f}g und damit mehr als das beste Spielergebot "
                f"({top_price:,.0f}g) - unbegrenzt und sofort.")

    parts = []
    if hours_coverage >= 8:
        parts.append(f"Top-Gebot schluckt {hours_coverage:,.1f} h Produktion - sofort verkaufbar")
    elif hours_coverage >= 1:
        parts.append(f"Top-Gebot reicht nur fuer {hours_coverage:,.1f} h, danach faellt der Preis")
    elif hours_coverage > 0:
        parts.append(f"Top-Gebot ist nach {hours_coverage * 60:,.0f} min leer")
    else:
        parts.append("kein Volumen am Top-Gebot")
    if dropped_bid:
        parts.append(f"gerechnet ohne das beste Gebot ({dropped_bid[0]:,.0f}g x "
                     f"{dropped_bid[1]:,.0f}): ein Stueck dauert {hours_per_piece:,.0f} h, "
                     "so lange steht kein einzelnes Gebot fest")

    if loss > 0.02:
        parts.append(f"{sold} drueckt den Schnitt auf {average:,.0f}g ({-loss:.0%})")
    elif hours_coverage >= 1:
        parts.append(f"{sold} bewegt den Preis kaum")

    if npc > average > 0:
        parts.append(f"NPC waere mit {npc:,.0f}g besser")
    if deviation > 0.1:
        parts.append(f"Achtung: Orderbuch weicht {deviation:.0%} vom Listenpreis ab "
                     "(zwei Momentaufnahmen)")
    pos_text = _price_position_text(position, trend)
    if pos_text:
        parts.append(pos_text)
    patience_text = _patience_text(patience)
    if patience_text:
        parts.append(patience_text)
    if warning:
        parts.append(warning)
    return "; ".join(parts) + "."


BONUS_REASON_COLUMNS = [f"{part} {label}" for part in ("Werkzeuge", "Lager")
                        for label in ("zum Ø 1 Tag", "zum Ø 7 Tage", "zum Ø 30 Tage",
                                      "über 24 h")]

REASON_COLUMNS = [
    "Rang", "Item", "ItemID", "Gold/h realistisch", "Gold/h (Papier)", "Verlässlichkeit",
    "Verkauf an", "Vorteil", "Stück/h",
    "Bestes Gebot (brutto)", "Menge am besten Gebot", "Deckt Stunden",
    "Schnitt bei 1h Produktion (netto)", "Preisverlust",
    # Wer nicht sofort verkaufen muss: eigenes Angebot einstellen statt ins Gebot
    "Ansetzbarer Preis", "Erlös dabei (netto)", "Gold/h mit Geduld",
    "Aufschlag vs Sofort", "Wartezeit (h)", "Angebot im Buch",
    "Preis vs 30-Tage-Schnitt", "Markt-Trend",
    # Was-waere-wenn: dieselbe Stunde zum gehandelten Schnitt verkauft (s.
    # `gold_at_averages`). Nicht im Rang - zum Schnitt verkauft man nicht sofort.
    "Ø 1 Tag", "Ø 7 Tage", "Ø 30 Tage",
    "Gold/h zum Ø 1 Tag", "Gold/h zum Ø 7 Tage", "Gold/h zum Ø 30 Tage",
    # 24-h-Test: eine Tagesproduktion durchs Buch.
    "Gold/h über 24 h", "Ø Preis über 24 h", "Tiefster Preis über 24 h",
    "Höchster Preis über 24 h", "24 h vom Tageshandel", "24 h machbar",
    # Werkzeug- und Lager-Bonus zum selben Preis wie die Gold/h daneben (`_bonus_cells`).
    TOOLS_COLUMN, STORAGE_COLUMN, *BONUS_REASON_COLUMNS,
    "NPC-Preis", "NPC besser", "Kaufgebote (Stufen)", "Bewertung", "Hinweis",
]


def _counted(gold: float) -> float:
    """Der Trank-Bonus, soweit er ins Gold/h zaehlt (s. TRICKERY_GOLD_IN_GOLD_H).

    Der Trank ist ein Verbrauchsgut: der Normalfall rechnet ohne, die Spalte
    `Trank-Bonus/h` zeigt trotzdem, was er braechte."""
    return gold if TRICKERY_GOLD_IN_GOLD_H else 0.0


def _num(value) -> float:
    """Leere Zellen und NaN als 0 - `NaN or 0` liefert in Python NaN, nicht 0."""
    return 0.0 if value is None or pd.isna(value) else float(value)


def _display_rate(value) -> float:
    """Stück/h fuer die Anzeige: eine Nachkommastelle, unter 10 drei gueltige
    Ziffern. Glatt auf eine Stelle gerundet stand eine Kette mit 0,034 Stk/h als
    0,0 im Blatt - und man sah nicht, warum ihr Ertrag so aussah."""
    rate = _num(value)
    return round(rate, 1) if abs(rate) >= 10 else float(f"{rate:.3g}")


def _ranking_values(df_reason: pd.DataFrame) -> pd.Series:
    """Die gemessene Zahl je Zeile, nach der gerankt wird - UNGEWICHTET (die
    Verlaesslichkeit rechnet der Aufrufer dazu).

    `build_reason_df` sortiert die
    Begruendung damit, `sort_by_measurement` danach die Empfehlung. Bei
    "patience" zählt `Gold/h mit Geduld`, sonst die Sofort-Zahl. Hier stand die Regel nur in der
    Begruendung; die Empfehlung ordnete danach wieder allein nach `Gold/h
    realistisch`, und die Einstellung verpuffte im fertigen Blatt."""
    instant = df_reason["Gold/h realistisch"]
    if RANKING_BASIS == "patience":
        return df_reason["Gold/h mit Geduld"].fillna(instant)
    return instant


def _measured_reliability(row, chain, full, patience):
    """Der Zukauf muss sich am Erlös der gewählten Verkaufsart messen lassen."""
    if chain.get("FullySelfSufficient", True):
        factor = row.get("Verlässlichkeit")
        return (1.0 if pd.isna(factor) else factor), row.get("Hinweis", "")
    profit = patience["gold_h"] if RANKING_BASIS == "patience" else None
    revenue = (full["now"] if profit is None else profit) + full["cost"]
    factor, reason = chain_reliability(chain["ChainSkills"], False, revenue, full["cost"])
    return round(factor, 3), reason


def reason_candidates(df_rec: pd.DataFrame) -> pd.DataFrame:
    """Welche Items durchs Orderbuch gerechnet werden.

    Beim Sofortverkauf nur positive Papierwerte. Mit Geduld kann schon die
    Spanne zum Angebot den Verlust decken. Der konfigurierte Deckel bleibt.
    """
    if df_rec.empty:
        return df_rec
    worth_it = pd.to_numeric(df_rec["Gold/h"], errors="coerce").fillna(0) > 0
    candidates = df_rec if RANKING_BASIS == "patience" else df_rec[worth_it]
    return candidates.head(REASON_CANDIDATES) if REASON_CANDIDATES else candidates


def _book_revenue(levels: list, units: float, npc: float) -> float:
    """Was `units` Stueck einbringen, verkauft durchs Buch, der Rest an den NPC.

    Nur Gebote, die netto mehr bringen als der NPC: darunter verkauft niemand ins
    Buch, wenn der Vendor unbegrenzt mehr zahlt - hier lief der Verkauf frueher in
    jedes Gebot hinein. Die Marktsteuer faellt auf den GESAMTwert der Stunde, also
    entscheidet er selbst ueber die 100-Gold-Schwelle (deshalb Menge 1). Was nicht
    mehr ins Buch passt, geht an den NPC (steuerfrei) statt verloren.
    """
    gross, sold, _ = _book_walk(levels, units, npc)
    return net_player_price(gross, 1.0) + (units - sold) * npc


def _book_walk(levels: list, units: float, npc: float) -> tuple[float, float, list]:
    """Brutto-Erloes, verkaufte Menge und die bedienten Gebote - nur die ueber dem NPC."""
    worth_it = [(price, amount) for price, amount in levels
                if net_player_price(price, units) > npc]
    gross, sold, last = walk_orderbook(worth_it, units)
    served = [price for price, amount in worth_it if amount > 0 and price >= last] if sold else []
    return gross, sold, served


def _day_price(levels: list, units: float, npc: float) -> dict | None:
    """Was eine Tagesproduktion je Stueck bringt: Mittel, tiefster und hoechster Preis.

    Buch brutto, der Rest zum NPC - brutto wie Gebot und Schnitte, damit die Preise
    nebeneinander vergleichbar sind. Die Spanne reicht vom besten bedienten Gebot bis
    zum tiefsten; bleibt ein Rest fuer den NPC, ist dessen Preis das untere Ende.
    """
    if units <= 0:
        return None
    gross, sold, served = _book_walk(levels, units, npc)
    # Ohne NPC-Preis findet der Rest keinen Kaeufer - das ist kein Preis von 0 g.
    low = npc if (sold < units and npc > 0) or not served else min(served)
    high = max(served) if served else npc
    paid_units = units if npc > 0 else sold
    if not paid_units:
        return None
    return {"avg": (gross + (units - sold) * npc) / paid_units, "low": low, "high": high}




def _day_price_cells(price: dict | None) -> dict:
    """Die Preis-Spalten des 24-h-Tests: Mittel und Spanne."""
    names = {"avg": "Ø Preis über 24 h", "low": "Tiefster Preis über 24 h",
             "high": "Höchster Preis über 24 h"}
    return {name: round(price[key], 2) if price else None for key, name in names.items()}




AVERAGE_LABELS = {"Avg1D": "1 Tag", "Avg7D": "7 Tage", "Avg30D": "30 Tage"}
DAY_KEY = "24h"


def _side_values(side_items, hours: float = DAY_TEST_HOURS) -> dict | None:
    """Nettoerloes je Nebenprodukt und Preisbasis. Ein fehlendes Buch macht die
    Messung unvollstaendig. Gleiche Item-IDs teilen sich ihren Gebotsvorrat."""
    quantities = {}
    for item, qty, npc in side_items:
        units, _ = quantities.get(item, (0.0, npc))
        quantities[item] = (units + qty, npc)
    out = {}
    for item, (units, npc) in quantities.items():
        depth = fetch_orderbook_depth(int(item))
        if depth is None:
            return None
        levels = buy_levels_from_depth(depth)
        row = {"now": _book_revenue(levels, units, npc),
               DAY_KEY: _book_revenue(levels, units * hours, npc) / hours}
        for key in AVERAGE_KEYS:
            price = float(depth.get(COMPREHENSIVE_AVG_FIELDS[key]) or 0)
            row[key] = (units * max(net_player_price(price, units), npc) if price > 0
                        else row["now"])
        out[item] = row
    return out


def _side_at_averages(values: dict, drops, extra: float = 0.0) -> dict:
    """Der Nebenertrag einer Stunde zu jedem Schnitt: die Drops der Werkzeuge zu
    IHREM Schnitt (die Planke zum Planken-Schnitt), alles andere wie gemessen.

    Nur die Drops: ein roher Rest (cooked_piranha: 1.943 Fische je Stunde, 321 am
    Gebot) ganz zum Schnitt verkauft hiesse, das Buch zu vergessen, das ihn nicht
    nimmt. Ein Drop ist ein
    paar Prozent der Aktionen, wie das Hauptprodukt ein Was-waere-wenn."""
    drops = drops or ()
    return {key: sum(v[key] if item in drops else v["now"] for item, v in values.items())
            + extra for key in AVERAGE_KEYS}


def _measure_production(row: dict, item_id: int, depth, levels: list, npc: float,
                        to_npc: bool, drops) -> dict | None:
    """Verkauft die Produktion einer Kette. Identische Planken aus dem Schnitt
    und dem Mallet gelangen als ein Posten ins Buch, auch beim Tagesverkauf."""
    side_items = row.get("_side_items") or ()
    units = _num(row.get("Stück/h")) + sum(q for i, q, _ in side_items if i == item_id)
    sides = _side_values(s for s in side_items if s[0] != item_id)
    if sides is None:
        return None
    # Manche Ketten liefern nur den bereits bewerteten Nebenertrag.
    extra = _counted(_num(row.get("Trank-Bonus/h")))
    if not side_items:
        extra += _num(row.get("Nebenertrag/h"))
    cost = _num(row.get("RawMaterialCost/h"))
    side_now = sum(v["now"] for v in sides.values()) + extra
    measured, skipped = bids_for_measurement(levels, units)
    lot = max(1.0, units)
    average = _book_revenue(measured, lot, npc) / lot
    # Das Detailbuch ist juenger als die Preisuebersicht. Nur handelbare Items
    # erhalten oben Gebote; eine bessere erreichbare Stufe schlaegt den NPC.
    if depth is not None:
        to_npc = npc > 0 and not any(net_player_price(p, lot) > npc for p, _ in measured)
    best_bid = max((p for p, _ in measured), default=0.0)
    if to_npc:
        measured = []
        average = npc
    day_units = units * DAY_TEST_HOURS
    day = _book_revenue(measured, day_units, npc) / DAY_TEST_HOURS
    day += sum(v[DAY_KEY] for v in sides.values()) + extra - cost
    averages = (gold_at_averages(depth, units, cost, _side_at_averages(sides, drops, extra))
                if not to_npc else {key: (None, None) for key in AVERAGE_KEYS})
    return {"units": units, "average": average, "side_now": side_now, "cost": cost,
            "now": average * units + side_now - cost, DAY_KEY: day, "averages": averages,
            "price": _day_price(measured, day_units, npc), "to_npc": to_npc,
            "best_net_bid": net_player_price(best_bid, lot),
            "share": None if to_npc else day_share(depth, day_units), "skipped": skipped}


def _bonus_cells(full: dict, without: dict | None, part: str, column: str) -> dict:
    """Gold/h mit dem Upgrade minus Gold/h derselben Stunde ohne das Upgrade.
    Beide Produktionsmengen durchlaufen jeweils das gesamte gleiche Orderbuch."""
    def difference(current, other):
        return round(current - other) if current is not None and other is not None else None

    cells = {column: difference(full["now"], without["now"]) if without else None,
             f"{part} über 24 h": difference(full[DAY_KEY], without[DAY_KEY]) if without else None}
    for key, label in AVERAGE_LABELS.items():
        cells[f"{part} zum Ø {label}"] = (difference(full["averages"][key][1],
                                                     without["averages"][key][1])
                                         if without else None)
    return cells


def _average_cells(averages: dict) -> dict:
    """Die Spalten "Ø …" und "Gold/h zum Ø …" einer Begruendungs-Zeile."""
    cells = {}
    for key, label in AVERAGE_LABELS.items():
        price, gold = averages.get(key, (None, None))
        cells[f"Ø {label}"] = round(price, 2) if price is not None else None
        cells[f"Gold/h zum Ø {label}"] = round(gold) if gold is not None else None
    return cells


def build_reason_df(df_rec: pd.DataFrame, df_chain: pd.DataFrame) -> tuple[pd.DataFrame, list]:
    """Warum lohnt sich ein Item - mit den echten Kaufgebot-Stufen aus dem Player Shop.

    Der Gold/h-Wert der uebrigen Sheets unterstellt, dass du beliebig viel zum besten
    Gebot los wirst. Das stimmt nur, solange dort genug Volumen liegt. Hier wird eine
    Stunde Produktion tatsaechlich durchs Orderbuch gerechnet.

    Kostet 1 Live-Request pro gemessenem Item (s. REASON_CANDIDATES).

    Zweiter Rueckgabewert sind die abgerufenen Orderbuecher - die Historie speichert
    sie, statt sie ein zweites Mal zu holen."""
    if df_rec.empty:
        return pd.DataFrame(columns=REASON_COLUMNS), []

    key = _item_key(df_rec, df_chain)
    chains = {row[key]: row for row in df_chain.to_dict("records")}
    books: list = []      # fuer die Historie - abgerufen wird ohnehin schon

    candidates_df = reason_candidates(df_rec)
    print(f"\nHole Kaufgebot-Stufen fuer {len(candidates_df)} von {len(df_rec)} Items "
          f"(alle {ORDERBOOK_REQUEST_INTERVAL_S:g} s einen Abruf), sortiere danach nach 'Gold/h realistisch'...")
    candidates = [chains[n] for n in candidates_df[key] if n in chains]
    preload_orderbooks([row["ItemID"] for row in candidates]
                       + [i for row in candidates for i, _, _ in row.get("_side_items") or ()],
                       "Kaufgebot-Stufen")

    rows = []
    unreachable: list[str] = []     # Buch nicht abrufbar - keine Messung
    for _, r in candidates_df.iterrows():
        chain = chains.get(r[key])
        if chain is None:
            continue
        item_id = int(chain["ItemID"])
        npc = _num(r["NPC-Preis"])
        bulk_npc = r["Verkauf an"] == "NPC-Vendor"
        depth = fetch_orderbook_depth(item_id)
        if depth is None and not bulk_npc:
            unreachable.append(str(r["Item"]))
            continue
        tradeable = chain.get("SpielerVerkaufMoeglich", not bulk_npc)
        levels = buy_levels_from_depth(depth) if tradeable else []
        if depth is not None:
            books.append({"item": r["Item"], "item_id": item_id, "kauf": levels,
                          "verkauf": sell_levels_from_depth(depth)})

        drops = chain.get("_tool_drops") or ()
        full = _measure_production(chain, item_id, depth, levels, npc, bulk_npc, drops)
        if full is None:
            unreachable.append(str(r["Item"]))
            continue
        bonus = {}
        for part, column, variant in (("Werkzeuge", TOOLS_COLUMN, "_without_tools"),
                                      ("Lager", STORAGE_COLUMN, "_without_storage")):
            other = chain.get(variant)
            without = (_measure_production(other, item_id, depth, levels, npc, bulk_npc, drops)
                       if isinstance(other, dict) else None)
            bonus.update(_bonus_cells(full, without, part, column))

        to_npc, units_h, average = full["to_npc"], full["units"], full["average"]
        now, averages = full["now"], full["averages"]
        dropped_bid = full["skipped"]
        top_price, top_amount = max(levels, default=(0.0, 0.0))
        coverage = top_amount / units_h if units_h > 0 else 0.0
        reference_value = _num(r["Erlös pro Stück"])
        reference_gross = top_price
        loss = 1 - average / reference_value if reference_value > 0 and not to_npc else 0.0
        deviation = (abs(net_player_price(top_price, units_h) - reference_value) / reference_value
                     if reference_value > 0 and top_price > 0 else 0.0)
        position, trend = price_position(reference_gross, depth)
        patience = (patience_analysis(depth, top_price, units_h, full["cost"] / units_h,
                                      full["side_now"] / units_h)
                    if units_h > 0 and tradeable and (not to_npc or RANKING_BASIS == "patience")
                    else NO_PATIENCE)
        factor, hint = _measured_reliability(r, chain, full, patience)
        alternative = full["best_net_bid"] if to_npc else npc
        if alternative > 0:
            advantage = f"{average / alternative - 1:+.0%}"
        elif to_npc:
            advantage = "kein nutzbares Spielergebot" if tradeable else "kein Spielerverkauf erlaubt"
        else:
            advantage = "kein NPC-Verkauf erlaubt"

        rows.append({
            "Rang": 0,   # wird nach der Neusortierung vergeben
            "Item": r["Item"], "ItemID": item_id,
            "Gold/h (Papier)": r["Gold/h"],
            "Verlässlichkeit": factor, "Hinweis": hint,
            "Verkauf an": "NPC-Vendor" if to_npc else "Spieler",
            "Vorteil": advantage,
            "Stück/h": _display_rate(units_h),
            "Bestes Gebot (brutto)": round(top_price, 2) if top_price else None,
            "Menge am besten Gebot": round(top_amount) if top_amount else None,
            "Deckt Stunden": round(coverage, 2) if coverage else None,
            "Schnitt bei 1h Produktion (netto)": round(average, 2),
            "Preisverlust": f"-{loss:.1%}" if loss > 0.0005 else "0%",
            "Ansetzbarer Preis": round(patience["price"], 2) if patience["price"] else None,
            "Erlös dabei (netto)": round(patience["revenue"], 2) if patience["revenue"] else None,
            "Gold/h mit Geduld": round(patience["gold_h"]) if patience["gold_h"] is not None else None,
            "Aufschlag vs Sofort": (f"{patience['markup']:+.0%}"
                                    if patience["markup"] is not None else None),
            "Wartezeit (h)": (round(patience["waiting_h"], 1)
                              if patience["waiting_h"] is not None else None),
            "Angebot im Buch": (round(patience["offers_in_book"])
                                if patience["offers_in_book"] is not None else None),
            "Preis vs 30-Tage-Schnitt": f"{position:+.0%}" if position is not None else None,
            "Markt-Trend": trend or None,
            **_average_cells(averages),
            "Gold/h über 24 h": round(full[DAY_KEY]),
            **_day_price_cells(full["price"]),
            **bonus,
            "24 h vom Tageshandel": round(full["share"], 3) if full["share"] is not None else None,
            "24 h machbar": day_verdict(full[DAY_KEY], now),
            "Gold/h realistisch": round(now),
            "NPC-Preis": round(npc, 2) if npc else None,
            "NPC besser": bool(npc > average) if not to_npc else True,
            "Kaufgebote (Stufen)": _format_levels(levels) if levels else "keine",
            "Bewertung": _verdict(to_npc, npc, top_price, coverage, average, loss,
                                  "" if pd.isna(r.get("Warnung")) else str(r.get("Warnung") or ""),
                                  deviation, position, trend, patience,
                                  "ein Stueck" if 0 < units_h < 1 else "eine Stunde Produktion",
                                  dropped_bid, 1.0 / units_h if units_h > 0 else 0.0),
        })

    if unreachable:
        print(f"⚠ {len(unreachable)} Orderbuecher nicht abrufbar - diese Items stehen mit "
              f"ihrem Papier-Wert da: {', '.join(unreachable[:8])}"
              + (" ..." if len(unreachable) > 8 else ""))
    if not rows:
        return pd.DataFrame(columns=REASON_COLUMNS), books

    # DER eigentliche Punkt: nach der gemessenen Zahl sortieren, nicht nach der
    # gerechneten. Vorher wurde 'Gold/h realistisch' erst fuer die bereits feststehende
    # Top-10 ermittelt und konnte die Reihenfolge gar nicht mehr beeinflussen.
    df_reason = pd.DataFrame(rows, columns=REASON_COLUMNS)

    # Welche der beiden gemessenen Zahlen den Rang bestimmt, sagt `_ranking_values`
    # (s. RANKING_BASIS) - dieselbe Regel, nach der danach die Empfehlung sortiert.
    # Dieselbe Abwertung wie beim Papier-Rang (chain_reliability): unplanbarer
    # Nachschub soll die Empfehlung nicht anfuehren, nur weil sein Buch gerade
    # tief ist. Solange nur zehn Items gemessen wurden, fiel das Fehlen kaum auf;
    # ueber den ganzen Bestand stuende sonst ein Papaya-Feld ganz oben.
    rank_key = [weighted_gold(g, f)
                for g, f in zip(_ranking_values(df_reason), df_reason["Verlässlichkeit"])]
    # Jede Messung bleibt im Blatt. Hier stand ein `.head(REASON_TOP_N)`, und weil
    # die Empfehlung ihre gemessene Zahl aus dieser Liste zieht, fielen die
    # uebrigen Messungen still weg - bezahlt und nie gezeigt.
    df_reason = df_reason.assign(_rank_value=rank_key).sort_values(
        "_rank_value", ascending=False).drop(columns=["_rank_value"])
    df_reason["Rang"] = range(1, len(df_reason) + 1)
    df_reason = df_reason.reset_index(drop=True)
    # Die Buecher in der Reihenfolge der gemessenen Rangliste: die Historie hebt nur
    # die vordersten auf, und "vorderste" soll heissen "die besten", nicht "die zuerst
    # abgerufenen".
    rank = {item: i for i, item in enumerate(df_reason["ItemID"])}
    books.sort(key=lambda b: rank.get(b["item_id"], len(rank)))
    return df_reason, books


SOURCE_ORDERBOOK = "Orderbuch"
SOURCE_PAPER = "Papier"


def sort_by_measurement(df_rec: pd.DataFrame,
                        df_reason: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Bringt die Empfehlung in die Reihenfolge der einen Zahl, die im Blatt steht.

    `Gold/h realistisch` ist bei jeder Zeile gefuellt: gemessen, wo das Orderbuch
    abgefragt wurde, sonst der Papier-Wert - und die Spalte `Gold/h Quelle` sagt,
    welches von beiden. Hier stand einmal "leer bei allem Ungemessenen, eine Zahl
    dort waere eine Behauptung"; das ergab ein Blatt mit zehn Zahlen und 184 leeren
    Zellen, und die Rueckmeldung dazu war "es steht ja nicht mal Gold/h da". Die
    Liste ist nach Papier-Gold/h vorsortiert, die Messung der besten N reicht - der
    Rest steht mit seinem Papier-Wert da, als solcher gekennzeichnet.

    Sortiert wird ueber DIESELBE Zahl, gewichtet mit der Verlaesslichkeit
    (chain_reliability) - bei den Gemessenen die Messung, sonst `Gold/h gewichtet`.
    "Gemessene zuerst" stand hier vorher, und das stellte ein Item, das die Messung
    auf 50k drueckte, ueber ungemessene mit 200k - eine Rangfolge, die man dem
    Blatt nicht mehr ansieht. Ein Papier-Wert ist eine Obergrenze (das Buch kann
    ihn nur druecken), also ist er als Sortierschluessel die ehrliche Annahme.

    **Welche Messung zaehlt, bestimmt `RANKING_BASIS`** (`_ranking_values`, dieselbe
    Regel wie in der Begruendung): bei "patience" `Gold/h mit Geduld`, sonst
    `Gold/h realistisch`. Die Spalte `Gold/h realistisch` bleibt in beiden Faellen
    die Sofort-Zahl, die im Blatt steht - nur die Reihenfolge folgt der Basis.

    Rueckgabe: ``(Empfehlung, Begruendung)``. `Rang` wird durchgezaehlt und in
    die Begruendung uebernommen, damit beide dieselbe Nummer meinen. Die
    Begruendung kommt als neuer Frame zurueck, statt den uebergebenen zu
    veraendern: hier stand ein `sort_values(..., inplace=True)`, das pandas 3.1
    abkuendigt - und eine Funktion, die ein Argument heimlich umsortiert, sieht
    man dem Aufruf nicht an.
    """
    if df_rec.empty:
        return df_rec, df_reason
    out = df_rec.copy()
    if df_reason.empty:
        out["Gold/h realistisch"] = out["Gold/h"]
        out["Gold/h Quelle"] = SOURCE_PAPER
        return out[[c for c in RECOMMENDATION_COLUMNS if c in out.columns]], df_reason
    key = _item_key(out, df_reason)
    measured_values = dict(zip(df_reason[key], df_reason["Gold/h realistisch"]))
    measurement = out[key].map(measured_values)
    out["Gold/h realistisch"] = measurement.fillna(out["Gold/h"])
    # Verkauf, Preis und Bonus stammen fuer gemessene Zeilen aus derselben Momentaufnahme.
    details = df_reason.set_index(key)
    for column, source in ((TOOLS_COLUMN, TOOLS_COLUMN), (STORAGE_COLUMN, STORAGE_COLUMN),
                           ("Verlässlichkeit", "Verlässlichkeit"), ("Hinweis", "Hinweis"),
                           ("Verkauf an", "Verkauf an"), ("Vorteil", "Vorteil"),
                           ("Spieler-Gebot (brutto)", "Bestes Gebot (brutto)"),
                           ("Erlös pro Stück", "Schnitt bei 1h Produktion (netto)")):
        if source in details and column in out:
            out[column] = out[column].where(measurement.isna(), out[key].map(details[source]))
    out["Gold/h Quelle"] = measurement.notna().map({True: SOURCE_ORDERBOOK, False: SOURCE_PAPER})
    ranking = out[key].map(dict(zip(df_reason[key], _ranking_values(df_reason))))
    factor = pd.to_numeric(out["Verlässlichkeit"], errors="coerce").fillna(1.0)
    weighted = pd.Series([weighted_gold(g, f) for g, f in zip(ranking, factor)],
                         index=out.index, dtype="float64")
    rank_key = weighted.fillna(pd.to_numeric(out["Gold/h gewichtet"], errors="coerce"))
    out["Gold/h gewichtet"] = rank_key.round()
    out = out.assign(_rank_value=rank_key).sort_values(
        "_rank_value", ascending=False, kind="stable").drop(columns=["_rank_value"]).reset_index(drop=True)
    out["Rang"] = range(1, len(out) + 1)
    ranks = dict(zip(out[key], out["Rang"]))
    df_reason = (df_reason.assign(Rang=df_reason[key].map(ranks)
                                  .fillna(df_reason["Rang"]).astype(int))
                 .sort_values("Rang").reset_index(drop=True))
    return out[[c for c in RECOMMENDATION_COLUMNS if c in out.columns]], df_reason


def print_reason_highlights(df_reason: pd.DataFrame):
    """Die Faelle, in denen der ausgewiesene Gold/h-Wert nicht haltbar ist."""
    if df_reason.empty:
        return
    pretty = df_reason[df_reason["Gold/h realistisch"] < df_reason["Gold/h (Papier)"] * 0.9]
    if not pretty.empty:
        print(f"\n⚠ {len(pretty)} Items halten ihren Gold/h-Wert nicht, wenn man eine ganze "
              "Stunde Produktion ins Buch verkauft:")
        for _, r in pretty.head(8).iterrows():
            # Der Preisverlust gilt dem Hauptprodukt; steht er auf 0, kam der Abschlag
            # vom Nebenertrag - "0% Preisverlust" daneben las sich
            # wie ein Widerspruch.
            why = (f"{r['Preisverlust']} Preisverlust" if r["Preisverlust"] != "0%"
                   else "der Nebenertrag gibt das Buch nicht her")
            print(f"    {str(r['Item']):<26}{r['Gold/h (Papier)']:>11,} -> {r['Gold/h realistisch']:>11,}  "
                  f"({why})")


# ---------------------------------------------------------------
# Excel-Export
# ---------------------------------------------------------------

SORT_COLUMN_PER_SHEET = {
    "Empfehlung": "Gold/h realistisch",
    "Begruendung": "Gold/h realistisch",
    "Rohdaten": "Gold/h",
    "Nach_Skill_Level": "Level",
    "Ketten": "Gold/h (Eigenherstellung)",
    "Realistisch_Farmbar": "Gold/h (Eigenherstellung)",
    "Ritual_Power": "RP/Gold sofort",
}

HIGHLIGHT_FILL = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
HIGHLIGHT_HEADER_FILL = PatternFill(start_color="FFD966", end_color="FFD966", fill_type="solid")
HIGHLIGHT_HEADER_FONT = Font(bold=True)
PAPER_FONT = Font(italic=True, color="808080")   # ungemessener Papier-Wert

# Auffaellige Rohdaten-Zeilen werden markiert: Zeile orange, Grund-Feld rot.
ROW_FLAG_FILL = PatternFill(start_color="F6B26B", end_color="F6B26B", fill_type="solid")     # Zeile: kraeftiges Orange
REASON_FIELD_FILL = PatternFill(start_color="E06666", end_color="E06666", fill_type="solid")  # verantwortliches Feld: kraeftiges Rot

SKILL_LEVEL_COLUMNS = ["Skill", "Level", "Item", "Gold/h", "Gold/h_Worst", "Gold pro Stück", "Stück/h",
                        "XP/h", "SoldToNPC", "NPCPreis", "ItemID"]


# ---------------------------------------------------------------
# Zusammenfassung und Verlauf: das Wichtigste je Lauf, ueber die Zeit
# ---------------------------------------------------------------

SUMMARY_COLUMNS = ["Datum", "Platz", "Item", "Gold/h aktuell", "Gold/h Quelle",
                   "Standard ohne Ausrüstung", "Mit Ausrüstung",
                   "Trank-Bonus/h", "Mit Trank", "Verkauf an", "Lager-Bonus/h",
                   "Werkzeug-Bonus/h",
                   # Jetzt gegen den gehandelten Schnitt: Preise und was eine Stunde
                   # dazu braechte (aus der Begruendung, nur fuer gemessene Items).
                   "Gebot", "Ø Tag", "Ø Woche", "Ø Monat", "vs Ø Monat", "Trend",
                   "Gold/h Ø Tag", "Gold/h Ø Woche", "Gold/h Ø Monat",
                   "Gold/h 24 h", "Preis 24 h", "Preis 24 h tief", "Preis 24 h hoch",
                   "24 h vom Tageshandel", "24 h machbar",
                   # Werkzeuge und Lager zum Schnitt: sie folgen dem Preis wie das Gold/h.
                   "Werkzeuge Ø Tag", "Werkzeuge Ø Woche", "Werkzeuge Ø Monat",
                   "Werkzeuge 24 h", "Lager Ø Tag", "Lager Ø Woche", "Lager Ø Monat",
                   "Lager 24 h", "Produkt", "Lauf-ID", "ItemID"]

# Spalte der Zusammenfassung -> Spalte der Begruendung, aus der sie kommt.
SUMMARY_FROM_REASON = {
    "Ø Tag": "Ø 1 Tag", "Ø Woche": "Ø 7 Tage", "Ø Monat": "Ø 30 Tage",
    "Trend": "Markt-Trend", "Gold/h Ø Tag": "Gold/h zum Ø 1 Tag",
    "Gold/h Ø Woche": "Gold/h zum Ø 7 Tage", "Gold/h Ø Monat": "Gold/h zum Ø 30 Tage",
    "Gold/h 24 h": "Gold/h über 24 h", "Preis 24 h": "Ø Preis über 24 h",
    "Preis 24 h tief": "Tiefster Preis über 24 h", "Preis 24 h hoch": "Höchster Preis über 24 h",
    "24 h vom Tageshandel": "24 h vom Tageshandel", "24 h machbar": "24 h machbar",
    **{f"{part} {short}": f"{part} {long}" for part in ("Werkzeuge", "Lager")
       for short, long in (("Ø Tag", "zum Ø 1 Tag"), ("Ø Woche", "zum Ø 7 Tage"),
                           ("Ø Monat", "zum Ø 30 Tage"), ("24 h", "über 24 h"))},
}


def build_summary_df(df_rec: pd.DataFrame, when: datetime | None = None,
                     top: int | None = SUMMARY_TOP_N,
                     df_reason: pd.DataFrame | None = None, products: dict | None = None) -> pd.DataFrame:
    """Die besten `top` selbst farmbaren Items dieses Laufs, bei None alle.

    Gemessene Erträge führen die Liste an. Unter den Messungen und den
    Schätzungen zählt jeweils das Netto-Gold einer Stunde mit den eingestellten
    Boni. Die Vergleichsstufen zeigen dieselbe Ausrüstung ohne und mit Trank.

    Aus der Begruendung (`df_reason`) kommen Gebot gegen Schnitt: die drei
    gehandelten Schnitte, wie weit das Gebot unter dem Monatsschnitt liegt, der
    Trend - und was eine Stunde zum jeweiligen Schnitt braechte. Ein Item ohne
    Messung hat das nicht (leer, nicht 0).
    """
    if df_rec.empty or "Alles selbst farmbar" not in df_rec.columns:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)
    own = df_rec.loc[df_rec["Alles selbst farmbar"].astype(bool)]
    stamp = (when or datetime.now()).strftime("%Y-%m-%d %H:%M")
    key = _item_key(own, df_reason)
    measured = ({z[key]: z for z in df_reason.to_dict("records")}
                if df_reason is not None and not df_reason.empty else {})
    # Die Empfehlung ist zusätzlich nach Verlässlichkeit gewichtet. Hier geht
    # es um den unmittelbar erzielbaren Ertrag. Erst danach die Topliste kappen.
    source = own.get("Gold/h Quelle", own[key].isin(measured).map(
        {True: SOURCE_ORDERBOOK, False: SOURCE_PAPER}))
    own = own.assign(_source=source, _measured=source.eq(SOURCE_ORDERBOOK)).sort_values(
        ["_measured", "Gold/h realistisch"], ascending=False, kind="stable")
    if top is not None:
        own = own.head(top)
    run_id = uuid4().hex
    products = products or {}
    rows = []
    for n, (_, r) in enumerate(own.iterrows(), 1):
        gold = _num(r.get("Gold/h realistisch"))
        bonus = _num(r.get("Trank-Bonus/h"))
        gear = gold - _counted(bonus)
        row = {"Datum": stamp, "Lauf-ID": run_id, "Platz": n, "Item": r["Item"],
               "ItemID": r.get("ItemID"), "Produkt": products.get(r[key]), "Gold/h Quelle": r["_source"],
               "Gold/h aktuell": round(gold),
               "Standard ohne Ausrüstung": _rounded(r.get(PLAIN_COLUMN)),
               "Mit Ausrüstung": round(gear), "Trank-Bonus/h": round(bonus),
               "Mit Trank": round(gear + bonus), "Verkauf an": r.get("Verkauf an"),
               "Lager-Bonus/h": _rounded(r.get("Lager-Bonus/h")),
               "Werkzeug-Bonus/h": _rounded(r.get("Werkzeug-Bonus/h"))}
        row.update(_summary_averages(r, measured.get(r[key])))
        rows.append(row)
    return pd.DataFrame(rows, columns=SUMMARY_COLUMNS)


def _summary_averages(rec_row, reason_row) -> dict:
    """Gebot, Schnitte, Abstand zum Monat, Trend und Gold/h zum Schnitt einer Zeile."""
    bid = rec_row.get("Spieler-Gebot (brutto)")
    out = {"Gebot": None if bid is None or pd.isna(bid) else bid}
    if reason_row is None:
        return out
    for column, source in SUMMARY_FROM_REASON.items():
        value = reason_row.get(source)
        out[column] = None if value is None or (not isinstance(value, str) and pd.isna(value)) else value
    # Auch der Balken beim anderen Preis bekommt den Trank im Studio als
    # eigenes Stück. Die zugrunde liegende Messung kann ihn bereits enthalten.
    counted = _counted(_num(rec_row.get("Trank-Bonus/h")))
    for column in ("Gold/h Ø Tag", "Gold/h Ø Woche", "Gold/h Ø Monat", "Gold/h 24 h"):
        if out[column] is not None:
            out[column] -= counted
    month = out.get("Ø Monat")
    # Brutto gegen brutto, wie `price_position`: die Schnitte kennen keine Steuer.
    out["vs Ø Monat"] = (round(out["Gebot"] / month - 1.0, 4)
                         if out["Gebot"] and month else None)
    return out


def build_excel_rankings(all_farms: pd.DataFrame, df_chain: pd.DataFrame,
                         df_rec: pd.DataFrame, df_reason: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Zwei vollständige Ranglisten mit denselben Kontoboni für beide Zeiträume."""
    key = _item_key(all_farms, df_chain, df_rec, df_reason)

    def by_item(frame, columns):
        return frame.reindex(columns=[key, *columns]).set_index(key)

    activities = by_item(df_chain, ["Farmaktivität", "Farm-Schritte"])
    hour = all_farms.join(activities, on=key)
    warnings = by_item(df_rec, ["Warnung"])["Warnung"]
    hour["Absatzwarnung"] = hour[key].map(warnings)
    # Das Studio schichtet den Trank als eigenen Balken. Excel vergleicht den
    # kompletten konfigurierten Ertrag beider Horizonte direkt aus der Messung.
    daily_gold = by_item(df_reason, ["Gold/h über 24 h"])["Gold/h über 24 h"]
    hour["Gold/h 24 h"] = hour[key].map(daily_gold)

    day = hour.sort_values("Gold/h 24 h", ascending=False, kind="stable").reset_index(drop=True)
    # Ohne Tagesmessung bleibt der Platz leer. Ein gemessener Nullertrag ist
    # dagegen ein Ergebnis und erhält seinen regulären Platz.
    day["Platz"] = pd.Series(range(1, len(day) + 1), dtype="Int64").where(day["Gold/h 24 h"].notna())
    return hour, day


def build_history_df(df_summary: pd.DataFrame, path: str = HISTORY_PATH,
                     runs: int = SUMMARY_HISTORY_RUNS, top: int = SUMMARY_TOP_N) -> pd.DataFrame:
    """Der Verlauf: dieser Lauf oben, darunter die gespeicherten aus der Historie.

    Gelesen wird VOR dem Schreiben der Historie (die kommt ganz am Ende, s. main) -
    der aktuelle Lauf steht also noch nicht in der Datenbank und kommt aus
    `df_summary`, sonst stuende er doppelt da. Laeufe von vor diesen Spalten tragen
    beim Standard und beim Trank nichts: damals nicht erfasst, nicht 0.
    """
    try:
        conn = history.open_db(path)
        try:
            stored = history.summary_rows(conn, runs - 1, top)
        finally:
            conn.close()
    except Exception as e:      # noqa: BLE001 - der Verlauf ist Beiwerk
        print(f"⚠ Verlauf konnte nicht gelesen werden: {e}")
        stored = []
    past = pd.DataFrame(stored).rename(columns={v: k for k, v in SUMMARY_JSON_KEYS.items()})
    past = past.reindex(columns=SUMMARY_COLUMNS)
    if past.empty:
        return df_summary
    if df_summary.empty:
        return past
    return pd.concat([df_summary, past], ignore_index=True)


# Spaltenname im Blatt -> Schluessel in `zusammenfassung.json`. Die Datei liest das
# Sequenz-Studio (Reiter "Markt"); ihre Schluessel sind Code, die Blattspalten Anzeige.
SUMMARY_JSON_KEYS = {
    "Datum": "date", "Platz": "place", "Item": "item", "ItemID": "item_id",
    "Lauf-ID": "run_id", "Gold/h Quelle": "source", "Gold/h aktuell": "rank_gold", "Produkt": "product",
    "Standard ohne Ausrüstung": "standard", "Mit Ausrüstung": "gear",
    "Trank-Bonus/h": "potion", "Mit Trank": "with_potion", "Verkauf an": "sold_to",
    "Lager-Bonus/h": "storage", "Werkzeug-Bonus/h": "tools",
    "Gebot": "bid", "Ø Tag": "avg_day", "Ø Woche": "avg_week", "Ø Monat": "avg_month",
    "vs Ø Monat": "vs_month", "Trend": "trend",
    "Gold/h Ø Tag": "gold_day", "Gold/h Ø Woche": "gold_week", "Gold/h Ø Monat": "gold_month",
    "Gold/h 24 h": "gold_24h", "Preis 24 h": "price_24h",
    "Preis 24 h tief": "price_24h_low", "Preis 24 h hoch": "price_24h_high",
    "24 h vom Tageshandel": "day_share", "24 h machbar": "day_verdict",
    **{f"{part} {short}": f"{key}_{suffix}" for part, key in (("Werkzeuge", "tools"),
                                                             ("Lager", "storage"))
       for short, suffix in (("Ø Tag", "day"), ("Ø Woche", "week"), ("Ø Monat", "month"),
                             ("24 h", "24h"))},
}


def _summary_records(frame: pd.DataFrame, products: dict | None = None) -> list:
    """Dasselbe Zeilenformat für das Studio und für den gespeicherten Lauf."""
    rows = []
    for row in frame.to_dict("records"):
        record = {key: _json_value(row.get(column)) for column, key in SUMMARY_JSON_KEYS.items()}
        if not record["product"]:
            record.pop("product")
            identity = record["item_id"] if record["item_id"] is not None else record["item"]
            if products and identity in products:
                record["product"] = products[identity]
        rows.append(record)
    return rows


def product_names(df_chain: pd.DataFrame, item_info_map: dict) -> dict:
    """Item-ID → Produktname, wenn er vom Rezeptnamen abweicht."""
    if df_chain.empty or "ItemID" not in df_chain.columns:
        return {}
    out = {}
    for name, item_id in zip(df_chain["Item"], df_chain["ItemID"]):
        product = (item_info_map.get(int(item_id)) or {}).get("name")
        if product and product != name:
            out[int(item_id)] = str(product)
    return out


def export_summary_json(df_summary: pd.DataFrame, df_history: pd.DataFrame,
                        path: str = SUMMARY_JSON_PATH, when: datetime | None = None,
                        products: dict | None = None, ritual_power: dict | None = None,
                        planner_data: dict | None = None, activities: dict | None = None) -> int:
    """Zusammenfassung und Verlauf als JSON - fuer den Reiter "Markt" im Studio.

    Dieselben Zeilen wie die beiden Blaetter, also keine zweite Rechnung. Leer
    bleibt leer (`null`), nicht 0: ein Lauf von vor dem Trank-Bonus kennt ihn
    nicht. Geschrieben wird erst ganz, dann ersetzt (wie `export_market_values`):
    das Studio liest die Datei, waehrend die Analyse laeuft, und ein halbes JSON
    hiesse dort "keine Daten". Gibt die Zahl der Zeilen der Zusammenfassung zurueck.
    """
    payload = {"created": (when or datetime.now()).strftime("%Y-%m-%d %H:%M"),
               "top": _summary_records(df_summary, products), "history": _summary_records(df_history, products),
               "ritual": ritual_power or {}}
    # Was man dafuer tut - "Kugelfisch angeln → kochen" sieht man der Zahl nicht an.
    for record in payload["top"]:
        if activities and record["item_id"] in activities:
            record["activity"] = activities[record["item_id"]]
    if planner_data is not None:
        payload["planner"] = planner_data
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    partial = path + ".part"
    try:
        with open(partial, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
        os.replace(partial, path)
    except BaseException:
        try:
            os.remove(partial)
        except OSError:
            pass
        raise
    return len(payload["top"])


def _json_value(value):
    """Ein Zellwert als JSON: leer wird `null`, numpy-Zahlen werden Python-Zahlen,
    ganze Gold-Werte ganze Zahlen (eine Zahlenspalte mit Luecken ist float)."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _rounded(value):
    """Gerundet, aber leer bleibt leer - eine 0 waere eine Behauptung."""
    return None if value is None or pd.isna(value) else round(value)


_FARM_COLUMNS = (
    "Platz", "Farmaktivität", "Farm-Schritte", "Gold/h aktuell", "Gold/h 24 h",
    "Verkauf an", "Gold/h Quelle", "24 h machbar", "Absatzwarnung",
)
_FARM_HEADERS = {"Gold/h aktuell": "Netto-Gold/h (1 h)", "Gold/h 24 h": "Ø Netto-Gold/h (24 h)",
                 "Gold/h Quelle": "Preisquelle", "24 h machbar": "Absatz über 24 h"}
_FARM_DETAILS = {
    "Absatzwarnung": ["24 h vom Tageshandel", "Gebot", "Preis 24 h",
                      "Preis 24 h tief", "Preis 24 h hoch", "Ø Tag", "Ø Woche", "Ø Monat",
                      "vs Ø Monat", "Trend", "Gold/h Ø Tag", "Gold/h Ø Woche", "Gold/h Ø Monat"],
    "Mit Trank": ["Standard ohne Ausrüstung", "Mit Ausrüstung", "Trank-Bonus/h",
                  "Werkzeug-Bonus/h", "Lager-Bonus/h",
                  *(c for c in SUMMARY_COLUMNS if c.startswith(("Werkzeuge ", "Lager ")))],
    "Produkt": ["Item", "ItemID", "Datum", "Lauf-ID"],
}


def _write_overview(writer, df_summary, df_history, *, df_rank_hour=None, df_rank_day=None):
    hour = df_rank_hour if df_rank_hour is not None else df_summary
    if hour is not None:
        _write_farm_sheet(writer, hour, "Zusammenfassung", "1 Stunde",
                          "Farmen 24 h" if df_rank_day is not None else None)
    if df_rank_day is not None:
        _write_farm_sheet(writer, df_rank_day, "Farmen 24 h", "24 Stunden",
                          "Zusammenfassung" if hour is not None else None)
    if df_history is not None and not df_history.empty:
        df_history.to_excel(writer, sheet_name="Verlauf", index=False)
        ws = writer.sheets["Verlauf"]
        _format_overview(ws, df_history)
        ws.auto_filter.ref = ws.dimensions


def _write_farm_sheet(writer, frame, sheet_name, horizon, other_sheet):
    """Beide Horizonte zeigen dieselben Spalten, jeder mit seinem eigenen Platz."""
    order = list(_FARM_COLUMNS)
    for label, details in _FARM_DETAILS.items():
        if label not in order:
            order.append(label)
        order.extend(details)
    table = frame.reindex(columns=order)
    table["Produkt"] = table["Produkt"].fillna(table["Item"])
    table["Farmaktivität"] = table["Farmaktivität"].fillna(table["Produkt"])
    table.to_excel(writer, sheet_name=sheet_name, startrow=1, index=False)
    ws = writer.sheets[sheet_name]
    _farm_title(ws, horizon, other_sheet, table["Datum"].iloc[0] if not table.empty else None)
    _format_farm_sheet(ws, table, "Gold/h aktuell" if sheet_name == "Zusammenfassung" else "Gold/h 24 h")
    if table.empty:
        ws["B3"] = "Keine auswertbaren Farmaktivitäten für diesen Zeitraum."
    elif sheet_name == "Zusammenfassung":
        _add_overview_chart(ws, table)


def _farm_title(ws, horizon, other_sheet, stamp):
    ws.merge_cells("A1:B1")
    ws["A1"] = f"Farmen für {horizon}"
    ws["A1"].font = Font(bold=True, size=14, color="243848")
    if other_sheet:
        ws.merge_cells("C1:E1")
        link = ws["C1"]
        link.value = "Zur 24-Stunden-Rangliste" if other_sheet == "Farmen 24 h" else "Zur Stundenrangliste"
        link.hyperlink = Hyperlink(ref="C1", location=f"'{other_sheet}'!A1", display=link.value)
        link.style = "Hyperlink"
    ws.merge_cells("F1:H1")
    if pd.notna(stamp):
        ws["F1"] = f"Marktstand {stamp}"
    ws.row_dimensions[1].height = 25


def _format_farm_sheet(ws, table, rank_column):
    positions = {name: index for index, name in enumerate(table.columns, 1)}
    widths = {"Platz": 8, "Farmaktivität": 48, "Farm-Schritte": 15, "Gold/h aktuell": 17,
              "Gold/h 24 h": 19, "Verkauf an": 15, "Gold/h Quelle": 14, "24 h machbar": 16,
              "Absatzwarnung": 25,
              "Produkt": 25, "Datum": 23, "Item": 25, "Lauf-ID": 36}
    ranked = positions[rank_column]
    plain = PatternFill(fill_type="solid", fgColor="DFE8EA")
    ws.freeze_panes = "C3"
    ws.sheet_view.showGridLines = False
    ws.auto_filter.ref = f"A2:{get_column_letter(len(table.columns))}{2 + len(table)}"
    ws.sheet_properties.outlinePr.summaryRight = False
    ws.sheet_format.outlineLevelCol = 1
    # Excel benötigt bei 100 % Zoom rund 30 pt für zwei Zeilen mit Filterpfeil.
    ws.row_dimensions[2].height = 32
    for name, col in positions.items():
        ws.column_dimensions[get_column_letter(col)].width = widths.get(name, max(13, len(name) + 5))
        cell = ws.cell(2, col)
        cell.value = _FARM_HEADERS.get(name, name)
        cell.font = HIGHLIGHT_HEADER_FONT
        cell.fill = HIGHLIGHT_HEADER_FILL if col == ranked else plain
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    for label, details in _FARM_DETAILS.items():
        ws.column_dimensions[get_column_letter(positions[label])].collapsed = True
        for name in details:
            dimension = ws.column_dimensions[get_column_letter(positions[name])]
            dimension.outlineLevel = 1
            dimension.hidden = True
    amounts = [name for name in table if "Gold/h" in name and name != "Gold/h Quelle"]
    amounts += _FARM_DETAILS["Mit Trank"] + ["Mit Trank"]
    wrapped = ("Farmaktivität", "Absatzwarnung")
    for row in range(3, 3 + len(table)):
        lines = 1
        for name in wrapped:
            cell = ws.cell(row, positions[name])
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            lines = max(lines, len(wrap(str(cell.value or ""), width=widths[name] - 5)))
        ws.row_dimensions[row].height = min(409, 16 * lines)
        for name in amounts:
            ws.cell(row, positions[name]).number_format = "#,##0"
        for name in ("vs Ø Monat", "24 h vom Tageshandel"):
            ws.cell(row, positions[name]).number_format = "0.0%"
        gold = ws.cell(row, ranked)
        if ws.cell(row, positions["Gold/h Quelle"]).value == SOURCE_PAPER:
            gold.font = PAPER_FONT
        elif gold.value not in (None, ""):
            gold.fill = HIGHLIGHT_FILL


def _format_overview(ws, frame: pd.DataFrame):
    number_columns = ("Standard ohne Ausrüstung", "Mit Ausrüstung", "Trank-Bonus/h", "Mit Trank",
                      "Lager-Bonus/h", "Werkzeug-Bonus/h", "Gold/h 24 h",
                      "Gold/h Ø Tag", "Gold/h Ø Woche", "Gold/h Ø Monat",
                      *(c for c in SUMMARY_COLUMNS if c.startswith(("Werkzeuge ", "Lager "))))
    ws.freeze_panes = "A2"
    for idx, column in enumerate(frame.columns, 1):
        letter = get_column_letter(idx)
        ws[f"{letter}1"].font = HIGHLIGHT_HEADER_FONT
        ws.column_dimensions[letter].width = 22 if column == "Item" else max(10, len(str(column)) + 2)
        if column == "Lauf-ID":
            ws.column_dimensions[letter].hidden = True
        if column in number_columns:
            for row in range(2, ws.max_row + 1):
                ws[f"{letter}{row}"].number_format = "#,##0"


def _add_overview_chart(ws, frame: pd.DataFrame):
    """Die Boni der Stunden-Topliste direkt unter der filterbaren Tabelle."""
    columns = list(frame.columns)
    chart = BarChart()
    chart.type = "bar"
    count = min(SUMMARY_TOP_N, len(frame))
    chart.title = f"Top {count} der Stundenrangliste · Gold/h mit Ausrüstung und Trank"
    chart.height, chart.width = 14, 24
    # Die drei Datenreihen liegen teils in eingeklappten Detailspalten.
    chart.visible_cells_only = False
    for column in ("Standard ohne Ausrüstung", "Mit Ausrüstung", "Mit Trank"):
        col = columns.index(column) + 1
        chart.add_data(Reference(ws, min_col=col, min_row=2, max_row=count + 2),
                       titles_from_data=True)
    item_col = columns.index("Produkt") + 1
    chart.set_categories(Reference(ws, min_col=item_col, min_row=3, max_row=count + 2))
    chart.x_axis.scaling.orientation = "maxMin"
    ws.add_chart(chart, f"A{len(frame) + 5}")


# ---------------------------------------------------------------
# Ritual Power
# ---------------------------------------------------------------

def build_ritual_power(game: dict, market_map: dict) -> dict:
    """RP je Gold fuer die billigsten Items, samt Einkauf je Ritual (s. `ritual.py`).

    Kennt die Game-Data die Kurve nicht mehr, faellt nur dieser Teil weg - gemeldet,
    nicht still: ein Spiel-Update darf den Lauf nicht beenden.
    """
    try:
        return _calculate_ritual_power(game, market_map)
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError) as exc:
        print(f"⚠ Ritual Power entfällt wegen ungültiger Daten: {exc}")
        return {}


def _calculate_ritual_power(game: dict, market_map: dict) -> dict:
    items = ritual.sacrificial_items(game)
    rituals = ritual.required_powers(game)
    if not items or not rituals:
        print("⚠ Ritual Power: die Game-Data enthaelt keine Kurve oder keine Rituale mehr "
              "- 'RP pro Gold' faellt in diesem Lauf weg (RitualPowerCurveSettings pruefen).")
        return {}
    chosen = ritual.candidates(items, market_map, RITUAL_CANDIDATES)
    preload_orderbooks(chosen, "Ritual Power")
    depths = {item_id: fetch_orderbook_depth(item_id) for item_id in chosen}
    missing = sum(depth is None for depth in depths.values())
    if missing:
        print(f"⚠ Ritual Power: {missing} von {len(depths)} Buechern nicht abrufbar - "
              "diese Items fehlen in der Liste.")
    return ritual.evaluate(items, depths, rituals, RITUAL_MIN_DAY_POWER)


def print_ritual_power(power: dict, top: int = 5):
    if not power.get("rituals"):
        return
    print("\n=== RITUAL POWER: RP PRO GOLD ===")
    for label, key, price in (
            ("Sofort kaufen", "now_rp_per_gold", "now_price"),
            ("Zusatz: mit eigenem Kaufgebot warten", "order_rp_per_gold", "order_price")):
        ranked = sorted((row for row in power["items"] if row[key] is not None),
                        key=lambda row: -row[key])
        print(f"  {label}:")
        for row in ranked[:top]:
            print(f"    {row['item']:<28} {row[key]:>6.2f} RP/g   {row['power']:>7,} RP "
                  f"zu {row[price]:>8,.0f} g")
    biggest = power["rituals"][-1]
    if biggest["gold"] is not None:
        print(f"  {biggest['ritual']} ({biggest['required']:,} RP) sofort: {biggest['gold']:,.0f} g")


RITUAL_ITEM_COLUMNS = {
    "Item": "item", "RP pro Stück": "power", "RP/Gold sofort": "now_rp_per_gold",
    "Preis sofort": "now_price", "RP sofort": "power_now",
    "RP/Gold Kaufgebot": "order_rp_per_gold", "Kaufgebot": "order_price", "Bestes Gebot": "bid",
    "Ø Tag": "avg_day", "Stück am Tag": "traded_day", "RP am Tag": "power_day",
    "NPC zahlt": "npc_price", "Grundwert": "base_value", "Modifier": "modifier",
}
RITUAL_PURCHASE_COLUMNS = ["Ritual", "Benötigte RP", "Gold gesamt", "RP/Gold", "Item", "Stück",
                           "Preis bis", "Gold", "RP"]


def ritual_frames(power: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Die beiden Blaetter: je Item eine Zeile, je Ritual und Einkaufsposten eine Zeile."""
    items = pd.DataFrame([{column: row[key] for column, key in RITUAL_ITEM_COLUMNS.items()}
                          for row in power.get("items", [])], columns=list(RITUAL_ITEM_COLUMNS))
    lines = []
    for entry in power.get("rituals", []):
        head = [entry["ritual"], entry["required"], entry["gold"], entry["rp_per_gold"]]
        lines += [head + [line[key] for key in ("item", "pieces", "up_to", "gold", "power")]
                  for line in entry["buy"]]
        if not entry["buy"]:
            lines.append(head + ["zu wenig Angebote", None, None, None, None])
    return items, pd.DataFrame(lines, columns=RITUAL_PURCHASE_COLUMNS)


def _write_ritual_sheets(writer, power: dict | None):
    if not power or not (power.get("items") or power.get("rituals")):
        return
    for sheet_name, frame in zip(("Ritual_Power", "Ritual_Einkauf"), ritual_frames(power)):
        if frame.empty:
            continue
        frame.to_excel(writer, sheet_name=sheet_name, index=False)
        ws = writer.sheets[sheet_name]
        ws.freeze_panes = "B2"
        ws.auto_filter.ref = ws.dimensions
        for idx, column in enumerate(frame.columns, 1):
            letter = get_column_letter(idx)
            ws.column_dimensions[letter].width = (
                28 if column in ("Item", "Ritual") else max(11, len(column) + 4))
            if column in ("Item", "Ritual", "Modifier"):
                continue
            for row in range(2, ws.max_row + 1):
                ws[f"{letter}{row}"].number_format = "0.000" if column.startswith("RP/Gold") else "#,##0"


@contextmanager
def _excel_writer(path):
    """Erst die vollständige Arbeitsmappe ersetzt den letzten erfolgreichen Export."""
    with tempfile.NamedTemporaryFile(dir=os.path.dirname(path) or ".", suffix=".xlsx",
                                     delete=False) as temp:
        filename = temp.name
    try:
        with open(filename, "wb") as stream:
            writer = pd.ExcelWriter(stream, engine="openpyxl")
            # Beim Abbruch keine unfertige Mappe speichern: das verdeckt den Fehler.
            yield writer
            writer.close()
        os.replace(filename, path)
    finally:
        if os.path.exists(filename):
            os.remove(filename)


def export_excel(df: pd.DataFrame, df_chain: pd.DataFrame, path: str,
                 df_sensitivity: pd.DataFrame | None = None,
                 df_recommendation: pd.DataFrame | None = None,
                 df_reason: pd.DataFrame | None = None,
                 df_summary: pd.DataFrame | None = None,
                 df_history: pd.DataFrame | None = None, *,
                 df_rank_hour: pd.DataFrame | None = None,
                 df_rank_day: pd.DataFrame | None = None,
                 ritual_power: dict | None = None):
    with _excel_writer(path) as writer:
        # Ganz vorn das Wichtigste dieses Laufs und sein Verlauf ueber die Zeit.
        _write_overview(writer, df_summary, df_history,
                        df_rank_hour=df_rank_hour, df_rank_day=df_rank_day)
        # Empfehlung zuerst: beantwortet die Frage "was farmen, an wen verkaufen?"
        if df_recommendation is not None and not df_recommendation.empty:
            df_recommendation.to_excel(writer, sheet_name="Empfehlung", index=False)
        # Begruendung: warum steht das Item da, wo es steht
        if df_reason is not None and not df_reason.empty:
            df_reason.to_excel(writer, sheet_name="Begruendung", index=False)
        _write_ritual_sheets(writer, ritual_power)
        # Reihenfolge bewusst: Ketten -> Realistisch_Farmbar -> Nach_Skill_Level -> Rohdaten
        # -> Preis_Sensitivitaet (die tatsaechlich farmbaren/relevanten Sichten zuerst,
        # Rohdaten + Chart-Daten als Referenz zuletzt).
        if not df_chain.empty:
            df_chain = df_chain.drop(columns=[c for c in df_chain.columns if str(c).startswith("_")])
            df_chain.sort_values("Gold/h (Eigenherstellung)", ascending=False).to_excel(
                writer, sheet_name="Ketten", index=False
            )
            realistic = df_chain[df_chain["FullySelfSufficient"]].sort_values(
                "Gold/h (Eigenherstellung)", ascending=False
            )
            if not realistic.empty:
                realistic.to_excel(writer, sheet_name="Realistisch_Farmbar", index=False)
        # Nach_Skill_Level bildet wie bisher nur tatsaechlich verkaufbare Items ab (InKetten=True).
        # Rohdaten (unten) bleibt die einzige vollstaendige, ungefilterte Sicht.
        skill_level_cols = [c for c in SKILL_LEVEL_COLUMNS if c in df.columns]
        df[df["InKetten"]].sort_values(["Skill", "Level"], na_position="last")[skill_level_cols].to_excel(
            writer, sheet_name="Nach_Skill_Level", index=False
        )
        df.sort_values("Gold/h", ascending=False).to_excel(writer, sheet_name="Rohdaten", index=False)
        if df_sensitivity is not None and not df_sensitivity.empty:
            df_sensitivity.to_excel(writer, sheet_name="Preis_Sensitivitaet", index=False)

        # Die Farben wechseln mit der Aufgabe, auch bei ausgeblendeten Auswertungen.
        for title, sheet in writer.sheets.items():
            if title.startswith("Ritual_"):
                color = "8055B3"
            elif title in {"Ketten", "Realistisch_Farmbar", "Nach_Skill_Level"}:
                color = "237A63"
            elif title in {"Rohdaten", "Preis_Sensitivitaet"}:
                color = "64748B"
            else:
                color = "2867AD"
            sheet.sheet_properties.tabColor = color

        for sheet_name, sort_col in SORT_COLUMN_PER_SHEET.items():
            if sheet_name not in writer.sheets:
                continue
            ws = writer.sheets[sheet_name]
            header_cells = next(ws.iter_rows(min_row=1, max_row=1))
            col_idx = next((c.column for c in header_cells if c.value == sort_col), None)
            if col_idx is None:
                continue
            col_letter = get_column_letter(col_idx)
            ws[f"{col_letter}1"].fill = HIGHLIGHT_HEADER_FILL
            ws[f"{col_letter}1"].font = HIGHLIGHT_HEADER_FONT
            # In der Empfehlung traegt die markierte Spalte zwei Sorten Zahl: gemessen
            # (gelb) und Papier (grau, kursiv). Ohne den Unterschied im Blatt selbst
            # saehe ein Papier-Wert aus wie ein geprueftes Ergebnis.
            source_idx = next((c.column for c in header_cells if c.value == "Gold/h Quelle"), None)
            source_letter = get_column_letter(source_idx) if source_idx else None
            for row in range(2, ws.max_row + 1):
                cell = ws[f"{col_letter}{row}"]
                if source_letter and ws[f"{source_letter}{row}"].value == SOURCE_PAPER:
                    cell.font = PAPER_FONT
                else:
                    cell.fill = HIGHLIGHT_FILL

        # Rohdaten: jede Zeile mit Status != OK komplett orange, das verantwortliche Feld
        # ("AusschlussGrund") zusaetzlich rot. Gold/h-Zelle bleibt vom gelben Sortier-
        # Highlight unberuehrt (s.o.).
        if "Rohdaten" in writer.sheets:
            ws = writer.sheets["Rohdaten"]
            header_cells = next(ws.iter_rows(min_row=1, max_row=1))
            headers = {c.value: c.column for c in header_cells}
            status_col = headers.get("Status")
            gold_col = headers.get("Gold/h")
            reason_col = headers.get("AusschlussGrund")
            if status_col is not None:
                for row in range(2, ws.max_row + 1):
                    status = ws.cell(row=row, column=status_col).value
                    if status == "OK" or status is None:
                        continue
                    for col in range(1, ws.max_column + 1):
                        if col == gold_col:
                            continue
                        ws.cell(row=row, column=col).fill = ROW_FLAG_FILL
                    if reason_col is not None:
                        ws.cell(row=row, column=reason_col).fill = REASON_FIELD_FILL


# ---------------------------------------------------------------
# Historie
# ---------------------------------------------------------------

def history_rows(df_chain: pd.DataFrame, df_reason: pd.DataFrame, df_rec: pd.DataFrame) -> list:
    """Eine Zeile je Endprodukt fuer die Historie - aus dem, was ohnehin dasteht.

    Bezugspunkt ist die Kette und nicht Rohdaten: sie ist die Sicht, nach der man
    handelt (Zutaten selbst farmen), und sie hat genau eine Zeile je Item. Die
    gemessene Zahl kommt aus der Begründung, der Rang aus der fertigen Empfehlung.
    Ein geschätztes Item kann einen Rang haben, seine Messung bleibt leer.
    """
    if df_chain.empty:
        return []
    measured = {}
    key = _item_key(df_chain, df_rec, df_reason)
    recommendations = {row[key]: row for row in df_rec.to_dict("records")}
    if not df_reason.empty:
        measured = dict(zip(df_reason[key], df_reason["Gold/h realistisch"]))

    lines = []
    for _, r in df_chain.iterrows():
        name = str(r["Item"])
        rec = recommendations.get(r[key], {})
        warnings_list = [text for flag, text in (
            (r.get("LiquidityWarning"), "Liquiditaet"),
            (r.get("SpielerMarktDuenn"), "Top-Gebot duenn"),
            (r.get("PriceAnomaly"), "Preisanomalie"),
            (r.get("SpreadWarning"), "Spread"),
            (not r.get("KostenVollstaendig", True), "Zutatenpreis unbekannt"),
            (not r.get("FullySelfSufficient"), history.PURCHASE_WARNING),
        ) if bool(flag)]
        lines.append({
            "item": name,
            "item_id": r.get("ItemID"),
            "skill": r.get("FinalSkill"),
            "bid": r.get("SpielerpreisBid"),
            "ask": r.get("MarketAsk"),
            "avg": r.get("_avg"),
            "bid_vol": r.get("BidVolumen"),
            "ask_vol": r.get("_ask_vol"),
            "npc_preis": r.get("NPCPreis"),
            "kosten_h": r.get("RawMaterialCost/h"),
            "gold_h": r.get("Gold/h (Eigenherstellung)"),
            "gold_h_real": measured.get(r[key]),
            "verkaufsweg": rec.get("Verkauf an", "NPC-Vendor" if r.get("SoldToNPC") else "Spieler"),
            "rang": rec.get("Rang"),
            "warnungen": ", ".join(warnings_list),
            "trank_h": r.get("Trank-Bonus/h"),
            "gold_h_standard": r.get(PLAIN_COLUMN),
            "lager_h": rec.get(STORAGE_COLUMN, r.get(STORAGE_COLUMN)),
            "werkzeug_h": rec.get(TOOLS_COLUMN, r.get(TOOLS_COLUMN)),
        })
    return lines


def write_history(df_chain: pd.DataFrame, df_reason: pd.DataFrame, books: list,
                  df_rec: pd.DataFrame, df_summary: pd.DataFrame,
                  path: str = HISTORY_PATH, when: datetime | None = None) -> str:
    """Den fertigen Lauf in die SQLite-Historie schreiben und alte Bestaende aufraeumen.

    Laeuft ganz am Ende, NACH dem Excel-Export: was hier landet, ist damit ein Lauf,
    der auch ein Ergebnis produziert hat. Ein Fehlschlag kostet nur die Historie -
    die Excel-Datei ist das eigentliche Ergebnis und steht bereits.
    """
    lines = history_rows(df_chain, df_reason, df_rec)
    if not lines:
        return ""
    conn = history.open_db(path)
    try:
        with history.run_ctx(conn, timestamp=when, summary=_summary_records(df_summary)) as run_id:
            history.write_items(conn, run_id, lines)
            history.write_orderbook(conn, run_id, books)
        tidied = history.tidy_up(conn)
    finally:
        conn.close()
    deleted_count = sum(v for k, v in tidied.items() if k != "condensed")
    hint = f" ({tidied['condensed']} Tageswerte, {deleted_count} Altzeilen entfernt)" if deleted_count or tidied["condensed"] else ""
    return f"{len(lines)} Items{hint}"


# ---------------------------------------------------------------
# Lauf-Sanity-Check
# ---------------------------------------------------------------

def compute_run_stats(tasks: dict, all_recipes: list, item_info_map: dict,
                       market_map: dict, df: pd.DataFrame, df_chain: pd.DataFrame) -> dict:
    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "tasks_count": len(tasks),
        "recipes_count": len(all_recipes),
        "item_info_count": len(item_info_map),
        "market_map_count": len(market_map),
        "rohdaten_count": len(df),
        "in_ketten_count": int(df["InKetten"].sum()),
        "realistic_count": int(df_chain["FullySelfSufficient"].sum()) if not df_chain.empty else 0,
    }


def load_run_stats_history(path: str = RUN_STATS_PATH) -> list:
    """Liste vergangener Laeufe, aeltester zuerst."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    if isinstance(data, list):
        return [entry for entry in data if isinstance(entry, dict)]
    return []


def load_last_run_stats(path: str = RUN_STATS_PATH) -> dict | None:
    runs = load_run_stats_history(path)
    return runs[-1] if runs else None


def save_run_stats(stats: dict, path: str = RUN_STATS_PATH):
    runs = load_run_stats_history(path)
    runs.append(stats)
    runs = runs[-RUN_STATS_HISTORY_LIMIT:]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(runs, f, indent=2, ensure_ascii=False)


def sanity_check_run_stats(current: dict, previous: dict | None) -> list[str]:
    """Vergleicht aktuelle Kennzahlen mit dem letzten Lauf. Gibt eine Liste von
    Warntexten zurueck (leer = alles unauffaellig)."""
    if previous is None:
        return []

    warnings = []
    for key in STRUCTURAL_STATS:
        old, new = previous.get(key), current.get(key)
        if old is None or new is None:
            continue
        if new < old:
            warnings.append(
                f"'{key}': {old} -> {new} (GESUNKEN). Struktur-Werte aus der Game-Data sollten "
                "bei echten Updates nur wachsen - moeglicher Hinweis auf ein kaputtes API-Feld/Parsing."
            )

    for key in MARKET_STATS:
        old, new = previous.get(key), current.get(key)
        if old is None or new is None or old == 0:
            continue
        drop_ratio = (old - new) / old
        if drop_ratio > MARKET_DROP_WARNING_RATIO:
            warnings.append(
                f"'{key}': {old} -> {new} ({drop_ratio:.0%} Einbruch). Kann eine echte Marktbewegung "
                "sein, oder eine kaputte/unvollstaendige API-Antwort - pruefen lohnt sich."
            )

    return warnings


def print_run_sanity_check(current: dict, previous: dict | None):
    if previous is None:
        print("Lauf-Sanity-Check: erster Lauf, noch keine Vergleichsbasis (wird jetzt gespeichert).")
        return

    warnings = sanity_check_run_stats(current, previous)
    if not warnings:
        print(f"Lauf-Sanity-Check: unauffaellig (letzter Lauf: {previous.get('timestamp', '?')}).")
        return

    print(f"\n⚠⚠ LAUF-SANITY-CHECK: {len(warnings)} Auffaelligkeit(en) ggue. letztem Lauf "
          f"({previous.get('timestamp', '?')}):")
    for w in warnings:
        print(f"  - {w}")
    print("  Falls das nicht durch ein bekanntes Game-Update erklaerbar ist: API-Antwort direkt "
          "im Browser gegenpruefen statt den Zahlen blind zu vertrauen.\n")


# ---------------------------------------------------------------
# Main
# ---------------------------------------------------------------

def print_summary(df: pd.DataFrame, df_chain: pd.DataFrame):
    excluded_count = int((~df["InKetten"]).sum())
    print(f"Rohdaten: {len(df)} Einzelschritt-Recipes ({excluded_count} davon nicht in Ketten - Grund s. AusschlussGrund).")
    if not df_chain.empty:
        n_self_sufficient = int(df_chain["FullySelfSufficient"].sum())
        print(f"Ketten: {len(df_chain)} Endprodukte, davon {n_self_sufficient} 100% selbst herstellbar.")

    dupe_count = int(df.duplicated("Item", keep=False).sum())
    if dupe_count:
        print(f"ℹ {dupe_count} Zeilen mit doppeltem Item-Namen (unterschiedliche Skills/Recipes) - Details im Rohdaten-Tab.")

    no_trade = int((~df["Handelbar"]).sum())
    no_npc = int((~df["NPCVerkaufMoeglich"]).sum())
    if no_trade or no_npc:
        print(f"ℹ Laut API-Flags: {no_trade} Rezept-Ausgaben nicht am Player-Markt handelbar "
              f"(CanNotBeTraded), {no_npc} nicht an den NPC verkaufbar (CanNotBeSoldToGameShop).")

    # Duenne Top-Gebote: das Item wird am Markt verkauft, aber eine Stunde Produktion
    # geht dort nicht in einem Zug weg. Frueher war das ein Ausschluss (MIN_SELL_VOLUME)
    # und warf Items wie yew_log auf den NPC-Preis zurueck; heute eine Warnung - wie
    # tief das Buch wirklich ist, misst das Sheet "Begruendung".
    thin = df[df["TopGebotDuenn"]]
    if not thin.empty:
        print(f"ℹ {len(thin)} Items mit duennem Top-Gebot (weniger als "
              f"{THIN_BID_HOURS:g} h Produktion) - sie werden trotzdem am Markt "
              "gerechnet, die echte Tiefe steht im Sheet 'Begruendung':")
        for _, row in thin.nlargest(5, "Stück/h").iterrows():
            print(f"    {str(row['Item']):<26} Bid {row['MarketBid']:>8,.0f}g bei "
                  f"{row['BuyVol']:>10,.0f} Stueck  ({row['Stück/h']:,.0f} Stk/h)")

    # Unbekannte Zutatenpreise: die betroffenen Rezepte haben KEIN Gold/h, statt mit
    # einer kostenlosen Zutat zu rechnen. Ohne diese Zeile verschwaende der Unterschied
    # zwischen "verdient nichts" und "wissen wir nicht".
    unclear = df[~df["CostDataComplete"]]
    if not unclear.empty:
        print(f"⚠ {len(unclear)} Rezepte ohne vollstaendige Zutatenpreise - Gold/h "
              "bleibt dort leer (nicht 0), Grund steht in 'FehlendeZutaten':")
        for _, row in unclear.head(5).iterrows():
            print(f"    {str(row['Item']):<26} fehlt: {row['FehlendeZutaten']}")

    npc_count = int(df["SoldToNPC"].sum())
    if npc_count:
        print(f"ℹ {npc_count} Items werden ueber NPC-Vendor statt Player-Markt verkauft (kein liquider Markt oder NPC-Preis besser).")

    ambiguous_count = int(df["CostCaseAmbiguous"].sum())
    if ambiguous_count:
        print(f"ℹ {ambiguous_count} Rezepte mit Best-/Worst-Case-Unterschied (Smelting-Magic-Reichweite) - s. _Worst-Spalten.")
    if not df_chain.empty and "CostCaseAmbiguous" in df_chain.columns:
        chain_ambiguous_count = int(df_chain["CostCaseAmbiguous"].sum())
        if chain_ambiguous_count:
            print(f"ℹ {chain_ambiguous_count} Ketten-Items mit Best-/Worst-Case-Unterschied (direkt/indirekt via *_bar-Zutat).")

    warn = df[df["LiquidityWarning"]]
    if not warn.empty:
        print(f"⚠ {len(warn)} Items mit LiquidityWarning (Bedarf/Absatz > {LIQUIDITY_WARNING_RATIO:.0f}x Marktvolumen).")

    anomalies = df[df["PriceAnomaly"]]
    if not anomalies.empty:
        print(f"⚠ {len(anomalies)} Items mit PriceAnomaly (>{int(MAX_AVG_DEVIATION_RATIO * 100)}% Abweichung vom 24h-Avg).")

    spread_warnings = df[df["SpreadWarning"]]
    if not spread_warnings.empty:
        print(f"ℹ {len(spread_warnings)} Items mit SpreadWarning (Ask >{int(MAX_SPREAD_RATIO * 100)}% ueber Bid - tiefer Markt, ggf. per Sell-Order statt Sofortverkauf handeln).")


def main() -> int:
    _orderbook_cache.clear()
    # Ein unbekannter Wert fiel frueher still auf den Sofortverkauf zurueck - so lief
    # "geduld" nach der Englisch-Umbenennung ins Leere, ohne dass es jemand merkte.
    if RANKING_BASIS not in RANKING_BASES:
        print(f"⚠ Abbruch: RANKING_BASIS = {RANKING_BASIS!r} in config.py - erlaubt sind "
              + ", ".join(repr(b) for b in RANKING_BASES))
        return 1
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    previous_run_stats = load_last_run_stats()

    try:
        market_map = load_market_map()
        game = load_game_data()
    except RuntimeError as exc:
        print(f"⚠ Abbruch: {exc}")
        return 1

    item_info_map = build_item_info_map(game)
    tasks = game.get("Tasks", {})
    if not tasks:
        print("⚠ Abbruch: Game-Data enthaelt keinen 'Tasks'-Block - Endpunkt/Schema pruefen.")
        return 1

    # Best-/Worst-Case parallel aufbauen (Smelting-Magic-Reichweite, s. README,
    # "Geklaerte Abweichungen zum Spiel")
    all_recipes_best = prepare_recipes(tasks, item_info_map)
    all_recipes_worst = prepare_recipes(tasks, item_info_map, case="worst")
    all_recipes_plain = prepare_recipes(tasks, item_info_map, without_equipment=True)
    all_recipes_no_storage = prepare_recipes(tasks, item_info_map, without_storage=True)
    all_recipes_no_tools = prepare_recipes(tasks, item_info_map, without_tools=True)
    check_action_time_plausibility(all_recipes_best)
    correct_recipe_prices(all_recipes_best, market_map, item_info_map)
    chain_recipes = {variant: build_recipe_by_output(recipes) for variant, recipes in (
        ("best", all_recipes_best), ("worst", all_recipes_worst), ("plain", all_recipes_plain),
        ("no_storage", all_recipes_no_storage), ("no_tools", all_recipes_no_tools))}
    fish_to_cooked = build_fish_to_cooked_map(all_recipes_best, chain_recipes["best"])

    df_best = build_single_step_df(all_recipes_best, market_map, item_info_map)
    if df_best.empty:
        print("Keine brauchbaren Farming-Daten gefunden.")
        return 1
    df_worst = build_single_step_df(all_recipes_worst, market_map, item_info_map)
    df = merge_worst_case_single_step(df_best, df_worst)
    if SHOW_LONGTERM_AVERAGES:
        df = enrich_with_longterm_averages(df)

    df_chain = build_chain_variants(chain_recipes, market_map, item_info_map, fish_to_cooked)

    current_run_stats = compute_run_stats(tasks, all_recipes_best, item_info_map, market_map, df, df_chain)
    print_run_sanity_check(current_run_stats, previous_run_stats)

    # Nach dem Sanity-Check folgen die Fischwege und die restlichen Orderbücher.
    df_chain = choose_fish_routes(df_chain, build_chain_variants(
        chain_recipes, market_map, item_info_map, fish_to_cooked, cook_rest=True))
    df_recommendation = build_recommendation_df(df_chain)

    # Erst messen, dann drucken: die Begruendung rechnet eine Stunde Produktion durchs
    # echte Orderbuch und liefert damit die belastbarere Rangfolge. Wird sie wie frueher
    # NACH der Ausgabe gebaut, kann sie die Reihenfolge nicht mehr beeinflussen.
    df_reason = pd.DataFrame()
    books: list = []
    if SHOW_REASON_ANALYSIS and not df_recommendation.empty:
        df_reason, books = build_reason_df(df_recommendation, df_chain)
    preload_ingredient_books(all_recipes_best, market_map, item_info_map)
    # Auch ohne Messung: die Spalte steht bei jeder Zeile, dann eben als Papier-Wert.
    df_recommendation, df_reason = sort_by_measurement(df_recommendation, df_reason)

    if not df_reason.empty:
        print_reason_highlights(df_reason)

    _check_cancel()
    print_summary(df, df_chain)
    df_sensitivity = pd.DataFrame()
    if SHOW_PRICE_SENSITIVITY_CHART and not df_chain.empty:
        df_sensitivity, npc_items = build_price_sensitivity_data(df_chain)
        build_price_sensitivity_chart(df_sensitivity, npc_items)
    ritual_power = build_ritual_power(game, market_map) if SHOW_RITUAL_POWER else {}

    # Das Wichtigste dieses Laufs, und der Verlauf aus der Historie darunter.
    when = datetime.now()
    products = product_names(df_chain, item_info_map)
    all_farms = build_summary_df(df_recommendation, when=when, top=None, df_reason=df_reason, products=products)
    df_rank_hour, df_rank_day = build_excel_rankings(all_farms, df_chain, df_recommendation, df_reason)
    df_summary = all_farms.head(SUMMARY_TOP_N)
    print_recommendation(df_summary)
    print_ritual_power(ritual_power)
    df_history = build_history_df(df_summary) if HISTORY_ENABLED else df_summary

    _check_cancel()
    export_path = EXPORT_PATH
    try:
        export_excel(df, df_chain, export_path, df_sensitivity, df_recommendation, df_reason,
                     df_summary, df_history, df_rank_hour=df_rank_hour, df_rank_day=df_rank_day,
                     ritual_power=ritual_power)
    except PermissionError:
        print(f"⚠ '{export_path}' ist gesperrt (meist: Datei ist noch in Excel geoeffnet).")
        fallback_path = f"{EXPORT_PATH.removesuffix('.xlsx')}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        print(f"  Schliesse die Datei in Excel fuer den Standardnamen - speichere stattdessen unter: {fallback_path}")
        export_excel(df, df_chain, fallback_path, df_sensitivity, df_recommendation, df_reason,
                     df_summary, df_history, df_rank_hour=df_rank_hour, df_rank_day=df_rank_day,
                     ritual_power=ritual_power)
        export_path = fallback_path
    sheets = ("Zusammenfassung, Farmen 24 h, Verlauf, Empfehlung, Begruendung, Ketten, Realistisch_Farmbar, "
              "Nach_Skill_Level, Rohdaten")
    if not df_sensitivity.empty:
        sheets += ", Preis_Sensitivitaet"
    if ritual_power.get("items"):
        sheets += ", Ritual_Power"
    if ritual_power.get("rituals"):
        sheets += ", Ritual_Einkauf"
    print(f"\nExcel gespeichert: {export_path} (Sheets: {sheets})")

    # Scheitert die Datei fuers Studio, ist der Lauf trotzdem durchgerechnet:
    # Historie, Laufkennzahlen und Marktwerte haengen nicht an ihr. Der Fehler
    # kommt erst als Rueckgabewert, damit der Reiter "Markt" ihn meldet.
    status = 0
    try:
        bonuses = {str(r["ItemID"]): {"standard": _json_value(r.get(PLAIN_COLUMN)),
                                      "storage": _json_value(r.get(STORAGE_COLUMN)),
                                      "tools": _json_value(r.get(TOOLS_COLUMN))}
                   for r in df_recommendation.to_dict("records")}
        planning = planner.snapshot(all_recipes_best, market_map, item_info_map,
                                    fish_to_cooked, _orderbook_cache, bonuses, load_usual_prices())
        export_summary_json(df_summary, df_history, when=when, products=products,
                            ritual_power=ritual_power, planner_data=planning,
                            activities=dict(zip(df_chain["ItemID"], df_chain["Farmaktivität"])))
    except OSError as e:
        print(f"⚠ Zusammenfassung fuers Studio konnte nicht geschrieben werden: {e}")
        status = 1

    # Historie zuletzt: nur ein Lauf, der bis hierher gekommen ist, gehoert hinein.
    # Ein halber Lauf saehe in der Zeitreihe wie ein Markteinbruch aus.
    if HISTORY_ENABLED:
        try:
            report = write_history(df_chain, df_reason, books, df_recommendation, df_summary, when=when)
            if report:
                print(f"Historie ergaenzt: {HISTORY_PATH} - {report}")
        except Exception as e:      # noqa: BLE001 - die Historie ist Beiwerk
            print(f"⚠ Historie konnte nicht geschrieben werden: {e}")

    try:
        save_run_stats(current_run_stats)
    except OSError as e:
        print(f"⚠ Laufkennzahlen konnten nicht gespeichert werden: {e}")

    # Schlanke Wertetabelle nebenher - schlaegt sie fehl, ist das kein Grund, den
    # ganzen Lauf zu verlieren: die Excel-Datei ist das eigentliche Ergebnis.
    try:
        n_values = export_market_values(market_map, item_info_map, MARKET_VALUE_PATH)
        if n_values:
            print(f"Marktwerte gespeichert: {MARKET_VALUE_PATH} ({n_values} Items)")
            print("  Der Autoclicker liest sie von selbst (Standard von "
                  "'scan_market_value_file') und sortiert seine Item-Klicks danach.")
    except (IOError, OSError) as e:
        print(f"⚠ Marktwerte konnten nicht geschrieben werden: {e}")
    # Dieselbe Antwort enthält auch Items ohne Verkaufspreis oder Rezept.
    export_item_catalog(game, OUTPUT_DIR)
    return status


if __name__ == "__main__":
    # Die Meldungen tragen ⚠ und ℹ — in einer Windows-Konsole mit cp1252 (oder
    # hinter einer Pipe) riss genau das den Lauf NACH der ganzen Rechnung mit
    # einem UnicodeEncodeError ab. Ein unbekanntes Zeichen ist ein
    # Darstellungsproblem, kein Ergebnis; dieselbe Regel wie in tests/all_tests.py.
    import sys
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")
    if __package__:
        from .run import run_locked
    else:
        from run import run_locked
    sys.exit(run_locked(main))
