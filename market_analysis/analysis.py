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
import os
import threading
import time
from datetime import datetime, timezone

import pandas as pd
import requests
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

try:
    from .config import (
        AUTO_COOK_CHANCE, AUTO_COOK_SOURCE_SKILL, COMPREHENSIVE_AVG_FIELDS,
        COMPREHENSIVE_URL_TEMPLATE, COMPREHENSIVE_VOLUME_FIELD, EXPORT_PATH,
        DAY_TEST_HOURS, GAME_URL, HISTORY_ENABLED, HISTORY_PATH, SUMMARY_HISTORY_RUNS,
        SUMMARY_JSON_PATH,
        SUMMARY_TOP_N,
        LIQUIDITY_WARNING_RATIO, LONGTERM_AVERAGES_REQUEST_DELAY_S,
        MARKET_DROP_WARNING_RATIO, MARKET_STATS, MARKET_URL, MARKET_VALUE_PATH,
        MAX_AVG_DEVIATION_RATIO, MAX_PLAUSIBLE_ACTION_SEC, MAX_SPREAD_RATIO,
        MIN_PLAUSIBLE_ACTION_SEC, NPC_MARKER_COLOR, ORDERBOOK_PARALLEL,
        ORDERBOOK_QUOTA_RETRIES, OUTLIER_PRICE_FACTOR, OUTPUT_DIR,
        PRICE_POSITION_HINT_RATIO, PRICE_SENSITIVITY_CHART_PATH,
        PRICE_SENSITIVITY_SERIES_COLORS, PRICE_SENSITIVITY_SERIES_STYLES,
        PRICE_SENSITIVITY_TOP_N, RANKING_BASES, RANKING_BASIS, REASON_CANDIDATES,
        RUN_STATS_HISTORY_LIMIT, RUN_STATS_PATH, SHOW_LONGTERM_AVERAGES,
        SHOW_PRICE_SENSITIVITY_CHART, SHOW_REASON_ANALYSIS,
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
        thin_top_bid, attach_coal_drops, attach_plank_drops, chain_reliability,
        effective_sell_price,
        gathering_gold,
        is_player_shop_tradeable, cost_per_action, export_market_values, price_anomaly,
        resolve_chain,
        weighted_gold, wide_spread,
    )
    from .recipes import apply_flax_saving, build_all_recipes
    from .extended_json import load as load_extended_json
    from . import history
except ImportError:  # direkter Skriptstart bleibt unterstützt
    from config import (  # type: ignore
        AUTO_COOK_CHANCE, AUTO_COOK_SOURCE_SKILL, COMPREHENSIVE_AVG_FIELDS,
        COMPREHENSIVE_URL_TEMPLATE, COMPREHENSIVE_VOLUME_FIELD, EXPORT_PATH,
        DAY_TEST_HOURS, GAME_URL, HISTORY_ENABLED, HISTORY_PATH, SUMMARY_HISTORY_RUNS,
        SUMMARY_JSON_PATH,
        SUMMARY_TOP_N,
        LIQUIDITY_WARNING_RATIO, LONGTERM_AVERAGES_REQUEST_DELAY_S,
        MARKET_DROP_WARNING_RATIO, MARKET_STATS, MARKET_URL, MARKET_VALUE_PATH,
        MAX_AVG_DEVIATION_RATIO, MAX_PLAUSIBLE_ACTION_SEC, MAX_SPREAD_RATIO,
        MIN_PLAUSIBLE_ACTION_SEC, NPC_MARKER_COLOR, ORDERBOOK_PARALLEL,
        ORDERBOOK_QUOTA_RETRIES, OUTLIER_PRICE_FACTOR, OUTPUT_DIR,
        PRICE_POSITION_HINT_RATIO, PRICE_SENSITIVITY_CHART_PATH,
        PRICE_SENSITIVITY_SERIES_COLORS, PRICE_SENSITIVITY_SERIES_STYLES,
        PRICE_SENSITIVITY_TOP_N, RANKING_BASES, RANKING_BASIS, REASON_CANDIDATES,
        RUN_STATS_HISTORY_LIMIT, RUN_STATS_PATH, SHOW_LONGTERM_AVERAGES,
        SHOW_PRICE_SENSITIVITY_CHART, SHOW_REASON_ANALYSIS,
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
        thin_top_bid, attach_coal_drops, attach_plank_drops, chain_reliability,
        effective_sell_price,
        gathering_gold,
        is_player_shop_tradeable, cost_per_action, export_market_values, price_anomaly,
        resolve_chain,
        weighted_gold, wide_spread,
    )
    from recipes import apply_flax_saving, build_all_recipes  # type: ignore
    from extended_json import load as load_extended_json  # type: ignore
    import history  # type: ignore


# ---------------------------------------------------------------
# Daten Laden
# ---------------------------------------------------------------

def _get_json(url: str, timeout: int = 30, context: str = "API") -> requests.Response:
    """Ein Request, ein Fehlerbild: Netzwerkfehler und HTTP-Fehlercodes werden hier zu
    einer verstaendlichen Meldung. Ohne das kippt ein 500er/HTML-Fehlerdokument spaeter
    als kryptischer JSONDecodeError raus - oder schlimmer: der Lauf rechnet mit einer
    halben Antwort weiter."""
    try:
        resp = requests.get(url, timeout=timeout)
    except requests.RequestException as exc:
        raise RuntimeError(f"{context}: Request fehlgeschlagen ({exc}) - URL: {url}") from exc
    if resp.status_code != 200:
        raise RuntimeError(f"{context}: HTTP {resp.status_code} von {url}")
    return resp


def load_market_map() -> dict:
    """ItemId -> Bid/Ask/Volumen. Bid ("buy") = Preis bei Sofortverkauf, Ask ("sell") =
    Preis bei Sofortkauf. buyVol begrenzt Sofortverkauf, sellVol begrenzt Sofortkauf."""
    resp = _get_json(MARKET_URL, timeout=30, context="Markt-Endpoint")
    payload = resp.json()
    if not isinstance(payload, list) or not payload:
        raise RuntimeError(f"Markt-Endpoint: unerwartete/leere Antwort ({type(payload).__name__}) - URL: {MARKET_URL}")

    market_map = {}
    for i in payload:
        market_map[i.get("itemId")] = {
            "buy": i.get("highestBuyPrice", 0),
            "sell": i.get("lowestSellPrice", 0),
            "buyVol": i.get("highestPriceVolume", 0),
            "sellVol": i.get("lowestPriceVolume", 0),
            "avg": i.get("dailyAveragePrice", 0),
        }

    # Schema-Drift-Warnung: die Ø-Preis-Spalten (und price_anomaly()) haengen komplett an
    # dailyAveragePrice. Wenn das Feld verschwindet/umbenannt wird, wuerde das sonst nur
    # als "keine Anomalien gefunden" durchrutschen statt als Fehler aufzufallen.
    if not any(entry["avg"] for entry in market_map.values()):
        example_keys = sorted(payload[0].keys())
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
        gold_per_hour = items_per_hour * sell_price + _counted(gathering_gold_h)
        xp_per_hour = actions_per_hour * r["xp"]

        # Ø-Preis-Variante: dailyAveragePrice statt Bid, fuer Sell-Order-Strategie statt
        # Sofortverkauf (realistischer bei breitem Spread, siehe SpreadWarning). Nur
        # relevant, wenn ueberhaupt am Player-Markt verkauft wird.
        revenue_per_hour_avg = (items_per_hour * net_player_price(m["avg"], items_per_hour)
                                + _counted(gathering_gold_h)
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

def build_chain_df(recipe_by_output: dict, market_map: dict, item_info_map: dict, fish_to_cooked: dict) -> pd.DataFrame:
    chain_results = []
    for item_id, recipe in recipe_by_output.items():
        # Handelbarkeit steckt in effective_sell_price (Player-Markt vs. NPC einzeln) -
        # kein eigener Vorab-Filter mehr, sonst faellt auch raus, was man dem NPC
        # sehr wohl verkaufen kann.
        chain = resolve_chain(item_id, market_map, recipe_by_output, fish_to_cooked,
                              item_info_map)
        if chain.time_ms <= 0:
            continue

        actions_per_hour = 3_600_000.0 / chain.time_ms
        channel = effective_sell_price(item_id, market_map, item_info_map, actions_per_hour)
        sell_price, sold_to_npc = channel.price, channel.to_npc
        if sell_price <= 0:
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
        side_yield_per_hour = actions_per_hour * chain.side_yield
        # Trank-Bonus aller Sammelschritte (auch das Erz im Barren), steht neben dem
        # Nebenertrag, weil er nicht durchs Orderbuch geht - und zaehlt nur mit
        # TRICKERY_GOLD_IN_GOLD_H ins Gold/h.
        gathering_gold_per_hour = actions_per_hour * chain.gathering_gold
        counted_gold_per_hour = _counted(gathering_gold_per_hour)
        cost_per_hour = actions_per_hour * chain.costs

        if chain.costs_known:
            profit_per_hour = (revenue_per_hour + side_yield_per_hour + counted_gold_per_hour
                               - cost_per_hour)
        else:
            profit_per_hour = None
            cost_per_hour = None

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
        # Auto-Cook: die Kette FISCHT nur, der Kochschritt findet nie statt (s.
        # resolve_chain). Das Koch-Rezept als "letzten Schritt" abzurechnen kreidete
        # XP fuer eine Aktion an, die niemand ausfuehrt - bei cooked_tuna 72.000
        # Cooking-XP/h statt der 27.000 Fishing-XP/h, die real anfallen. Skill und
        # Level muessen aus demselben Grund vom Fisch-Rezept kommen.
        final_recipe, final_xp_divisor = recipe, recipe["item_amount"]
        auto_cook_source = next(
            (raw for raw, cooked in fish_to_cooked.items() if cooked == item_id), None)
        if auto_cook_source is not None and auto_cook_source in recipe_by_output \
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
            "ChainSkills": " -> ".join(skills_involved),
            "ChainDepth": len(chain.steps_list),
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
            "Trank-Bonus/h": gathering_gold_per_hour,
            "Nebenprodukte": ", ".join(
                f"{item_info_map.get(item, {}).get('name', item)} {qty * actions_per_hour:,.1f}/h"
                for item, qty, _ in chain.side_items),
            # Fuer die Begruendung: je Nebenprodukt (Item, Stueck/h, NPC-Preis). Mit "_"
            # beginnende Spalten gehen nicht in die Excel-Datei.
            "_side_items": tuple((item, qty * actions_per_hour, npc)
                                 for item, qty, npc in chain.side_items),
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
    return df_chain.assign(**{column: df_chain["ItemID"].map(other)})


def add_bonus(df_chain: pd.DataFrame, df_without: pd.DataFrame, without_column: str,
              bonus_column: str) -> pd.DataFrame:
    """Gold/h mit gegen ohne etwas, beides Papier - die Differenz als `bonus_column`."""
    merged = merge_chain_variant(df_chain, df_without, without_column)
    if merged.empty:
        return merged
    return merged.assign(**{bonus_column: merged["Gold/h (Eigenherstellung)"]
                            - merged[without_column]})


def add_tools_bonus(df_chain: pd.DataFrame, df_without: pd.DataFrame) -> pd.DataFrame:
    """Was die Guardian-Werkzeuge einbringen: Mallet (Planken) und Lamp (Kohle) als
    Drops, der Brewing spoon als gesparte Zutaten - dieselbe Rechnung wie beim
    Lager-Bonus. Fest ausgeruestet, also im Rang.

    Dazu `_tool_drops`: welche Nebenprodukte erst die Werkzeuge bringen (die
    Planke, die Kohle), und `_tool_drop_value`: was sie im Papier-Wert einbringen
    (Nebenertrag mit gegen ohne Werkzeuge) - der Werkzeug-Bonus folgt mit diesem
    Teil ihrem Preis, mit dem Rest dem des Hauptprodukts (`_bonus_cells`)."""
    merged = add_bonus(df_chain, df_without, NO_TOOLS_COLUMN, TOOLS_COLUMN)
    if merged.empty or "_side_items" not in merged.columns:
        return merged
    plain = ({} if df_without.empty or "_side_items" not in df_without.columns
             else df_without.set_index("ItemID")["_side_items"].to_dict())
    plain_side = ({} if df_without.empty or "Nebenertrag/h" not in df_without.columns
                  else df_without.set_index("ItemID")["Nebenertrag/h"].to_dict())

    def drops(item_id, side_items):
        before = {int(i) for i, _, _ in plain.get(item_id) or ()}
        return frozenset(int(i) for i, _, _ in side_items or () if int(i) not in before)

    side = (merged["Nebenertrag/h"] if "Nebenertrag/h" in merged.columns
            else pd.Series(0.0, index=merged.index))
    return merged.assign(
        _tool_drops=[drops(i, s) for i, s in zip(merged["ItemID"], merged["_side_items"])],
        _tool_drop_value=[max(0.0, _num(v) - _num(plain_side.get(i)))
                          for i, v in zip(merged["ItemID"], side)])


def add_storage_bonus(df_chain: pd.DataFrame, df_without: pd.DataFrame) -> pd.DataFrame:
    """Was die gebauten Lager (Seed, Material) je Stunde einbringen: Gold/h mit
    gegen ohne sie, beides Papier. Das Lager spart Material - in einer Kette, die
    alles selbst farmt, heisst das weniger Sammelzeit je Stueck, beim Zukauf weniger
    Einkauf. Anders als der Trank ist es kein Verbrauchsgut: es steckt im Rang."""
    return add_bonus(df_chain, df_without, NO_STORAGE_COLUMN, STORAGE_COLUMN)


# Ein Orderbuch je Item und Lauf. Drei Stellen fragen denselben Endpoint (Begruendung,
# Preis-Sensitivitaet, Langzeit-Schnitte), und die zehn Items der Sensitivitaet sind
# immer auch unter den gemessenen - ohne Zwischenspeicher wurden sie doppelt geholt.
# Nur Treffer werden gemerkt; ein Fehlschlag darf es beim naechsten Mal nochmal versuchen.
_orderbook_cache: dict[int, dict] = {}


# Wann zuletzt "API-Limit, warte" gesagt wurde: acht Threads laufen gleichzeitig
# ins Limit, und acht gleiche Zeilen sagen nicht mehr als eine.
_quota_lock = threading.Lock()
_quota_notice_until = 0.0


def _quota_wait_seconds(response) -> float:
    """Bis das Minutenfenster der API neu beginnt (Header X-Rate-Limit-Reset,
    sieben Nachkommastellen, deshalb gekuerzt), ohne Header 20 s."""
    try:
        reset = datetime.fromisoformat(response.headers["X-Rate-Limit-Reset"][:26] + "+00:00")
    except (KeyError, ValueError):
        return 20.0
    return min(65.0, max(1.0, (reset - datetime.now(timezone.utc)).total_seconds() + 1.0))


def _wait_for_quota(response) -> None:
    global _quota_notice_until
    seconds = _quota_wait_seconds(response)
    with _quota_lock:
        if time.monotonic() >= _quota_notice_until:
            print(f"  API-Limit erreicht (50 Abrufe je Minute) - warte {seconds:.0f} s "
                  "auf das naechste Fenster ...")
            _quota_notice_until = time.monotonic() + seconds
    time.sleep(seconds)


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
    if depth is not None:
        _orderbook_cache[item_id] = depth
    return depth


def preload_orderbooks(item_ids: list, what: str = "Orderbuecher") -> None:
    """Holt die Buecher aller Items parallel in den Zwischenspeicher.

    Ein Request dauert ~0,4 s, und 164 davon nacheinander sind eine Minute, in der
    das Fenster stumm ist - "jetzt geht es ewig". Die Abrufe sind reine Wartezeit
    aufs Netz, also laufen sie zu mehreren (ORDERBOOK_PARALLEL); die Rechnung
    danach bleibt sequentiell und findet alles im Speicher. Zwischendurch steht,
    wie weit es ist - Stille sieht aus wie ein Haenger.
    """
    from concurrent.futures import ThreadPoolExecutor

    remaining = [int(i) for i in dict.fromkeys(item_ids) if int(i) not in _orderbook_cache]
    if not remaining:
        return
    with ThreadPoolExecutor(max_workers=max(1, ORDERBOOK_PARALLEL)) as pool:
        for n, _ in enumerate(pool.map(fetch_orderbook_depth, remaining), 1):
            if n % 25 == 0 or n == len(remaining):
                print(f"  {what}: {n}/{len(remaining)}")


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
        time.sleep(LONGTERM_AVERAGES_REQUEST_DELAY_S)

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
    "Rang", "Item", "Skills", "Gold/h realistisch", "Gold/h Quelle", "Gold/h gewichtet", "Gold/h",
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
            "Item": r["Item"],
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


def print_recommendation(df_rec: pd.DataFrame, top_n: int = 15):
    """Antwort auf die eigentliche Frage direkt in der Konsole - ohne Excel zu oeffnen."""
    if df_rec.empty:
        print("Keine farmbaren Items gefunden.")
        return
    clean = df_rec[df_rec["Alles selbst farmbar"] & (df_rec["Warnung"] == "")]
    listing = clean if not clean.empty else df_rec

    print(f"\n=== TOP {min(top_n, len(listing))}: BESTES GOLD PRO ZEIT ===")
    if not clean.empty:
        print("(komplett selbst farmbar, ohne Warnungen)")
    print(f"{'#':>3}  {'Item':<26}{'Gold/h':>22}  {'Sek/Stk':>8}  {'an':<11}{'Erloes':>10}  Skills")
    for _, r in listing.head(top_n).iterrows():
        # Abgewertete Ketten mit beiden Zahlen zeigen, sonst wirkt die Reihenfolge falsch
        if r.get("Gold/h Quelle") == SOURCE_ORDERBOOK:
            # Gemessen schlaegt gerechnet: das ist die Zahl, nach der auch sortiert wird
            gold = f"{int(r['Gold/h realistisch']):,} ({r['Gold/h']:,})"
        elif r["Verlässlichkeit"] < 1:
            gold = f"{r['Gold/h gewichtet']:,} ({r['Gold/h']:,})"
        else:
            gold = f"{r['Gold/h']:,}"
        print(f"{r['Rang']:>3}  {str(r['Item']):<26}{gold:>22}  {r['Sek pro Stück']:>8.2f}  "
              f"{r['Verkauf an']:<11}{r['Erlös pro Stück']:>10,.0f}  {r['Skills']}")

    downgraded = listing.head(top_n)[listing.head(top_n)["Verlässlichkeit"] < 1]
    if not downgraded.empty:
        print("  (Klammerwert = ungewichtetes Gold/h; abgewertet wegen: "
              + "; ".join(sorted(set(downgraded["Hinweis"]))) + ")")

    npc = df_rec[df_rec["Verkauf an"] == "NPC-Vendor"]
    print(f"\nVerkaufsweg: {len(df_rec) - len(npc)} Items an Spieler, {len(npc)} an den NPC-Vendor.")
    if not npc.empty:
        best = npc.iloc[0]
        print(f"  Bester NPC-Kandidat: {best['Item']} mit {best['Gold/h']:,} Gold/h "
              f"({best['Erlös pro Stück']:,.0f}g/Stueck).")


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
    "Rang", "Item", "Gold/h realistisch", "Gold/h (Papier)", "Verlässlichkeit",
    "Verkauf an", "Stück/h",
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
    # 24-h-Test: eine Tagesproduktion durchs Buch (s. `_day_test`).
    "Gold/h über 24 h", "Ø Preis über 24 h", "Tiefster Preis über 24 h",
    "Höchster Preis über 24 h", "24 h vom Tageshandel", "24 h machbar",
    # Werkzeug- und Lager-Bonus zum selben Preis wie die Gold/h daneben (`_bonus_cells`).
    *BONUS_REASON_COLUMNS,
    "NPC-Preis", "NPC besser", "Kaufgebote (Stufen)", "Bewertung",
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

    Die EINE Stelle, die `RANKING_BASIS` liest: `build_reason_df` sortiert die
    Begruendung damit, `sort_by_measurement` danach die Empfehlung. Bei
    "patience" zaehlt `Gold/h mit Geduld`, und wo die fehlt - beim NPC-Verkauf gibt
    es nichts zu verhandeln - die Sofort-Zahl. Hier stand die Regel nur in der
    Begruendung; die Empfehlung ordnete danach wieder allein nach `Gold/h
    realistisch`, und die Einstellung verpuffte im fertigen Blatt."""
    instant = df_reason["Gold/h realistisch"]
    if RANKING_BASIS == "patience":
        return df_reason["Gold/h mit Geduld"].fillna(instant)
    return instant


def reason_candidates(df_rec: pd.DataFrame) -> pd.DataFrame:
    """Welche Items durchs Orderbuch gerechnet werden.

    Alle, die auf dem Papier Gold bringen - ein Item mit Gold/h <= 0 wird durch ein
    duenneres Buch nicht besser, der Request waere verschenkt. `REASON_CANDIDATES`
    deckelt das auf die besten N (Papier-Reihenfolge), 0 heisst alle.
    """
    if df_rec.empty:
        return df_rec
    worth_it = pd.to_numeric(df_rec["Gold/h"], errors="coerce").fillna(0) > 0
    candidates = df_rec[worth_it]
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
    return {"avg": (gross + (units - sold) * npc) / units, "low": low, "high": high}


def _side_revenue(side_items) -> float | None:
    """Der Nebenertrag einer Stunde durchs Buch - None, wenn ein Buch fehlt
    (dann gibt es keine Messung, wie beim Hauptprodukt)."""
    total = 0.0
    for side_id, units, npc in side_items:
        depth = fetch_orderbook_depth(int(side_id))
        if depth is None:
            return None
        total += _book_revenue(buy_levels_from_depth(depth), units, npc)
    return total


def _day_price_cells(price: dict | None) -> dict:
    """Die Preis-Spalten des 24-h-Tests: Mittel und Spanne."""
    names = {"avg": "Ø Preis über 24 h", "low": "Tiefster Preis über 24 h",
             "high": "Höchster Preis über 24 h"}
    return {name: round(price[key], 2) if price else None for key, name in names.items()}


def _day_test(measured: list, units_h: float, npc: float, to_npc: bool, side_items,
              side_now: float, extra_h: float, material_h: float, depth) -> dict:
    """Der 24-h-Test: eine ganze Tagesproduktion durchs Buch, der Rest an den NPC.

    Dieselbe Rechnung wie fuer `Gold/h realistisch`, nur mit 24 Stunden Menge statt
    einer - fuer das Hauptprodukt und die Nebenprodukte. Zurueck kommt Gold je
    Stunde, gemittelt ueber den Tag. Beim NPC ist das Buch egal: er kauft unbegrenzt.
    """
    hours = DAY_TEST_HOURS
    units = units_h * hours
    if to_npc or not measured:
        main = npc * units_h
        unit_price = {"avg": npc, "low": npc, "high": npc} if npc else None
    else:
        main = _book_revenue(measured, units, npc) / hours
        unit_price = _day_price(measured, units, npc)
    scaled = tuple((item, qty * hours, price) for item, qty, price in side_items or ())
    side = _side_revenue(scaled) if scaled else None
    side = side / hours if side is not None else side_now
    return {"gold": main + side + extra_h - material_h, "price": unit_price,
            "share": None if to_npc else day_share(depth, units)}


AVERAGE_LABELS = {"Avg1D": "1 Tag", "Avg7D": "7 Tage", "Avg30D": "30 Tage"}
DAY_KEY = "24h"


def _side_values(side_items, hours: float = DAY_TEST_HOURS) -> dict:
    """Je Nebenprodukt, was eine Stunde davon bringt: jetzt durchs Buch, zu jedem
    Schnitt und ueber 24 h durchs Buch - ``{Item: {"now"|Schnitt|"24h": Gold}}``.

    Zum Schnitt zaehlt der Schnitt des NEBENprodukts: die Planke zum
    Planken-Schnitt, nicht zu dem des Stamms. Unter dem NPC verkauft niemand ins
    Buch, und ohne Schnitt bleibt der Wert von jetzt stehen."""
    out: dict = {}
    for side_id, units, npc in side_items or ():
        depth = fetch_orderbook_depth(int(side_id)) or {}
        levels = buy_levels_from_depth(depth) if depth else []
        row = {"now": _book_revenue(levels, units, npc),
               DAY_KEY: _book_revenue(levels, units * hours, npc) / hours}
        for key in AVERAGE_KEYS:
            price = float(depth.get(COMPREHENSIVE_AVG_FIELDS[key]) or 0)
            row[key] = (units * max(net_player_price(price, units), npc) if price > 0
                        else row["now"])
        total = out.setdefault(int(side_id), dict.fromkeys(row, 0.0))
        for key, value in row.items():
            total[key] += value
    return out


def _side_at_averages(values: dict, drops, extra: float = 0.0) -> dict:
    """Der Nebenertrag einer Stunde zu jedem Schnitt: die Drops der Werkzeuge zu
    IHREM Schnitt (die Planke zum Planken-Schnitt), alles andere wie gemessen.

    Nur die Drops: ein roher Rest (cooked_piranha: 1.943 Fische je Stunde, 321 am
    Gebot) ganz zum Schnitt verkauft hiesse, das Buch zu vergessen, das ihn nicht
    nimmt - genau der Fehler, den `_side_revenue` behoben hat. Ein Drop ist ein
    paar Prozent der Aktionen, wie das Hauptprodukt ein Was-waere-wenn."""
    drops = drops or ()
    return {key: sum(v[key] if item in drops else v["now"] for item, v in values.items())
            + extra for key in AVERAGE_KEYS}


def _bonus_cells(tools: float, storage: float, drops, drop_value: float, values: dict,
                 bid: float, prices: dict) -> dict:
    """Werkzeug- und Lager-Bonus zu jedem Schnitt und ueber 24 h.

    Beide stehen im Papier-Wert zum heutigen Gebot. Zum Schnitt folgen sie dem
    Preis (gewuenscht am 03.12.2026: "die sollten ja auch auf den preis gerechnet
    werden"): der Teil der Drops (`drop_value`, Papier) ihrem eigenen Preis - so
    weit, wie ihr Wert durchs Buch zum Schnitt steigt oder faellt -, der Rest dem
    des Hauptprodukts. In der Zusammenfassung stehen nur Ketten, die alles selbst
    farmen, und dort heisst gespartes Material mehr Stueck je Stunde, also mehr
    vom Hauptprodukt. Papier wird nur gegen Papier gerechnet: den Buchwert der
    Drops vom Papier-Bonus abzuziehen verschob den Rest um ihren Unterschied.
    Ohne Preis (kein Schnitt, kein Gebot) bleibt die Zelle leer.
    """
    labels = {**{key: f"zum Ø {label}" for key, label in AVERAGE_LABELS.items()},
              DAY_KEY: "über 24 h"}
    mine = [values[d] for d in drops or () if d in values]
    now = sum(v["now"] for v in mine)
    paper = min(max(0.0, drop_value), tools) if mine else 0.0
    cells = {}
    for key, label in labels.items():
        price = prices.get(key)
        ratio = price / bid if price and bid else None
        drop_ratio = sum(v[key] for v in mine) / now if now > 0 else ratio
        cells[f"Werkzeuge {label}"] = (
            round((tools - paper) * ratio + paper * drop_ratio)
            if ratio is not None else None)
        cells[f"Lager {label}"] = round(storage * ratio) if ratio is not None else None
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

    costs_per_h = df_chain.set_index("ItemID")["RawMaterialCost/h"].to_dict() if not df_chain.empty else {}
    # Stück/h kommt ungerundet aus der Kette, wie die Kosten daneben. Hier stand
    # die Spalte der Empfehlung, und die ist fuer die Anzeige gerundet: eine Kette
    # mit 0,065 Stk/h wurde mit 0,1 verkauft (fast doppelter Ertrag, Platz 1), eine
    # mit 0,034 mit 0,0 - sie verkaufte nichts und zahlte die vollen Zutaten.
    units_per_h = df_chain.set_index("ItemID")["Stück/h"].to_dict() if not df_chain.empty else {}
    id_of_item = df_chain.set_index("Item")["ItemID"].to_dict() if not df_chain.empty else {}
    side_per_h = df_chain.set_index("ItemID")["Nebenertrag/h"].to_dict() if not df_chain.empty else {}
    gold_per_h = (df_chain.set_index("ItemID")["Trank-Bonus/h"].to_dict()
                  if not df_chain.empty and "Trank-Bonus/h" in df_chain.columns else {})
    side_items_of = df_chain.set_index("ItemID")["_side_items"].to_dict() if not df_chain.empty else {}
    tools_of, storage_of, drops_of, drop_value_of = (
        (df_chain.set_index("ItemID")[column].to_dict()
         if not df_chain.empty and column in df_chain.columns else {})
        for column in (TOOLS_COLUMN, STORAGE_COLUMN, "_tool_drops", "_tool_drop_value"))
    books: list = []      # fuer die Historie - abgerufen wird ohnehin schon

    candidates_df = reason_candidates(df_rec)
    print(f"\nHole Kaufgebot-Stufen fuer {len(candidates_df)} von {len(df_rec)} Items "
          f"({ORDERBOOK_PARALLEL} Requests parallel), sortiere danach nach 'Gold/h realistisch'...")
    candidate_ids = [id_of_item[n] for n in candidates_df["Item"] if n in id_of_item]
    preload_orderbooks(candidate_ids + [side for item_id in candidate_ids
                                        for side, _, _ in side_items_of.get(item_id) or ()],
                       "Kaufgebot-Stufen")

    rows = []
    unreachable: list[str] = []     # Buch nicht abrufbar - keine Messung
    for _, r in candidates_df.iterrows():
        item_id = id_of_item.get(r["Item"])
        to_npc = r["Verkauf an"] == "NPC-Vendor"
        npc = _num(r["NPC-Preis"])
        units_h = _num(units_per_h.get(item_id))
        material_h = _num(costs_per_h.get(item_id))
        side_yield_h = _num(side_per_h.get(item_id))
        # Bezugsgroesse ist der Preis, auf dem das ausgewiesene Gold/h beruht - sonst
        # widersprechen sich "Preisverlust" und "Gold/h realistisch".
        reference_value = _num(r["Erlös pro Stück"])
        # Und BRUTTO daneben, fuer den Vergleich mit den API-Durchschnitten: die sind
        # Bruttopreise. Mit dem Netto-Erloes gefuettert meldete `price_position()` bei
        # jedem Item dieselben -1%, also einen Messfehler, der wie eine Marktlage
        # aussieht.
        #
        # Es zaehlt nur ein SPIELER-Preis. Der NPC-Preis gehoert nicht auf diese
        # Skala - er ist fest und hat mit dem 30-Tage-Schnitt des Player Shops nichts
        # zu tun; ihn dort einzusetzen ergaebe eine Abweichung, die nichts misst.
        reference_gross = _num(r.get("Spieler-Gebot (brutto)"))

        depth = fetch_orderbook_depth(int(item_id)) if item_id is not None else None
        # Ein Buch, das nicht abrufbar war, ist keine Messung - und schon gar keine,
        # die "verkauft nichts" sagt. Gelesen wie ein leeres Buch, standen nach einem
        # API-Limit 18 von 30 Items mit 0 Gold/h da. Ohne Messung bleibt der
        # Papier-Wert stehen (sort_by_measurement). Der NPC braucht kein Buch.
        # Der Nebenertrag geht durchs Buch wie das Hauptprodukt. Zum Papier-Wert stand
        # cooked_piranha auf Platz 5: 92 % seines Ertrags war der rohe Rest, gerechnet
        # zu 134 g - am Gebot lagen 321 Stueck, die Stunde liefert 1.943, darunter
        # stehen 16 g. Durchs Buch sind es 68.971 statt 257.800 Gold/h.
        side_measured = _side_revenue(side_items_of.get(item_id) or ())
        if (depth is None and not to_npc) or side_measured is None:
            unreachable.append(str(r["Item"]))
            continue
        if side_items_of.get(item_id):
            side_yield_h = side_measured
        # Der Trank-Bonus faellt bei jedem Verkaufsweg an - auch beim NPC.
        potion_h = _counted(_num(gold_per_h.get(item_id)))
        side_yield_h += potion_h
        levels = buy_levels_from_depth(depth) if depth else []
        if depth is not None and item_id is not None:
            books.append({"item": r["Item"], "item_id": int(item_id),
                            "kauf": levels,
                            "verkauf": sell_levels_from_depth(depth)})

        # Verkauft wird mindestens EIN ganzes Stueck. Eine Kette mit 0,03 Stueck je
        # Stunde bietet nie 0,03 Stueck an: otherworldly_bar (30 h je Barren) verkaufte
        # einen Bruchteil ins Top-Gebot, und die Begruendung sagte "eine Stunde
        # Produktion bewegt den Preis kaum" und "1 h Produktion ist in unter 1 h weg".
        # Gemessen wird am Stueck, umgerechnet auf die Stunde.
        lot = max(units_h, 1.0) if units_h > 0 else 0.0
        # Angezeigt wird das Buch, wie es ist; verkauft wird bei langsamen Ketten
        # ohne das beste Gebot (s. bids_for_measurement).
        measured, dropped_bid = bids_for_measurement(levels, units_h)
        if levels:
            top_price, top_amount = max(levels, key=lambda x: x[0])
            if top_price > 0:
                reference_gross = reference_gross or top_price
            coverage = top_amount / units_h if units_h > 0 else 0.0
        else:
            top_price, top_amount, coverage = 0.0, 0.0, 0.0
        if measured:
            revenue = _book_revenue(measured, lot, npc) * (units_h / lot) if lot else 0.0
            average = revenue / units_h if units_h > 0 else 0.0
        else:
            # Ein Buch ohne Gebot: alles geht an den NPC, wie oben der Rest, der
            # nicht mehr ins Buch passt.
            average = npc
            revenue = average * units_h
        loss = (1 - average / reference_value) if reference_value > 0 else 0.0

        if to_npc:   # NPC hat unbegrenztes Volumen, das Buch ist dann egal
            average, revenue, loss = npc, npc * units_h, 0.0

        # Orderbuch und Bulk-Endpoint sind zwei Momentaufnahmen - weichen sie stark ab,
        # ist das eher ein Zeitversatz als ein echter Preissturz.
        deviation = ((abs(net_player_price(top_price, units_h) - reference_value) / reference_value)
                      if (reference_value > 0 and top_price > 0) else 0.0)

        # Aus derselben Antwort, ohne zusaetzlichen Request. BRUTTO gegen BRUTTO:
        # der 30-Tage-Schnitt kennt keine Steuer.
        position, trend = price_position(reference_gross, depth)
        costs_per_unit = (material_h / units_h) if units_h > 0 else 0.0
        # Beim NPC gibt es nichts zu verhandeln — der zahlt immer denselben Preis.
        # Der Nebenertrag faellt mit Geduld genauso an wie sofort - derselbe
        # gemessene Wert wie in `Gold/h realistisch`.
        side_per_unit = (side_yield_h / units_h) if units_h > 0 else 0.0
        patience = (patience_analysis(depth, top_price, units_h, costs_per_unit, side_per_unit)
                    if not to_npc else NO_PATIENCE)
        # Beim NPC zaehlt kein Marktschnitt: er zahlt immer denselben Preis.
        # Die Drops der Werkzeuge zu ihrem eigenen Schnitt, der Rest wie gemessen.
        side_values = _side_values(side_items_of.get(item_id))
        side_at = (_side_at_averages(side_values, drops_of.get(item_id), potion_h)
                   if side_values else side_yield_h)
        averages = (gold_at_averages(depth, units_h, material_h, side_at)
                    if not to_npc else {key: (None, None) for key in AVERAGE_KEYS})
        day = _day_test(measured, units_h, npc, to_npc, side_items_of.get(item_id),
                        side_yield_h - potion_h, potion_h, material_h, depth)
        bonus = _bonus_cells(
            _num(tools_of.get(item_id)), _num(storage_of.get(item_id)),
            drops_of.get(item_id), _num(drop_value_of.get(item_id)), side_values,
            reference_gross,
            {**{key: averages[key][0] for key in AVERAGE_KEYS},
             DAY_KEY: day["price"]["avg"] if day["price"] and not to_npc else None})
        now = revenue + side_yield_h - material_h

        rows.append({
            "Rang": 0,   # wird nach der Neusortierung vergeben
            "Item": r["Item"],
            "Gold/h (Papier)": r["Gold/h"],
            "Verlässlichkeit": _num(r.get("Verlässlichkeit")) or 1.0,
            "Verkauf an": r["Verkauf an"],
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
            "Gold/h über 24 h": round(day["gold"]),
            **_day_price_cells(day["price"]),
            **bonus,
            "24 h vom Tageshandel": round(day["share"], 3) if day["share"] is not None else None,
            "24 h machbar": day_verdict(day["gold"], now),
            "Gold/h realistisch": round(revenue + side_yield_h - material_h),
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
    rank = {item: i for i, item in enumerate(df_reason["Item"])}
    books.sort(key=lambda b: rank.get(b["item"], len(rank)))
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
    measured_values = dict(zip(df_reason["Item"], df_reason["Gold/h realistisch"]))
    measurement = out["Item"].map(measured_values)
    out["Gold/h realistisch"] = measurement.fillna(out["Gold/h"])
    out["Gold/h Quelle"] = measurement.notna().map({True: SOURCE_ORDERBOOK, False: SOURCE_PAPER})
    ranking = out["Item"].map(dict(zip(df_reason["Item"], _ranking_values(df_reason))))
    factor = pd.to_numeric(out["Verlässlichkeit"], errors="coerce").fillna(1.0)
    weighted = pd.Series([weighted_gold(g, f) for g, f in zip(ranking, factor)],
                         index=out.index, dtype="float64")
    rank_key = weighted.fillna(pd.to_numeric(out["Gold/h gewichtet"], errors="coerce"))
    out = out.assign(_rank_value=rank_key).sort_values(
        "_rank_value", ascending=False, kind="stable").drop(columns=["_rank_value"]).reset_index(drop=True)
    out["Rang"] = range(1, len(out) + 1)
    ranks = dict(zip(out["Item"], out["Rang"]))
    df_reason = (df_reason.assign(Rang=df_reason["Item"].map(ranks)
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
            # vom Nebenertrag (s. _side_revenue) - "0% Preisverlust" daneben las sich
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

SUMMARY_COLUMNS = ["Datum", "Platz", "Item", "Standard ohne Ausrüstung", "Mit Ausrüstung",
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
                   "Lager 24 h"]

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
                     top: int = SUMMARY_TOP_N,
                     df_reason: pd.DataFrame | None = None) -> pd.DataFrame:
    """Die besten `top` selbst farmbaren Items DIESES Laufs, in drei Stufen.

    `Mit Ausrüstung` ist die Zahl, nach der gerankt wird (`Gold/h realistisch`),
    `Standard ohne Ausrüstung` der Vergleich ohne Zeit-Ausruestung, `Mit Trank`
    dieselbe Zahl plus Potion of Trickery. Ketten mit Zukauf fehlen: die
    Uebersicht beantwortet "was farme ich", und otherworldly_bar mit 0,03 Stueck
    je Stunde stuende sonst immer oben. Dieselbe Regel wie im Verlauf
    (`history.summary_rows`), damit beide Blaetter dieselben Zeilen meinen.

    Aus der Begruendung (`df_reason`) kommen Gebot gegen Schnitt: die drei
    gehandelten Schnitte, wie weit das Gebot unter dem Monatsschnitt liegt, der
    Trend - und was eine Stunde zum jeweiligen Schnitt braechte. Ein Item ohne
    Messung hat das nicht (leer, nicht 0).
    """
    if df_rec.empty or "Alles selbst farmbar" not in df_rec.columns:
        return pd.DataFrame(columns=SUMMARY_COLUMNS)
    own = df_rec[df_rec["Alles selbst farmbar"].astype(bool)].head(top)
    stamp = (when or datetime.now()).strftime("%Y-%m-%d %H:%M")
    measured = ({z["Item"]: z for z in df_reason.to_dict("records")}
                if df_reason is not None and not df_reason.empty else {})
    rows = []
    for n, (_, r) in enumerate(own.iterrows(), 1):
        gold = _num(r.get("Gold/h realistisch"))
        bonus = _num(r.get("Trank-Bonus/h"))
        row = {"Datum": stamp, "Platz": n, "Item": r["Item"],
               "Standard ohne Ausrüstung": _rounded(r.get(PLAIN_COLUMN)),
               "Mit Ausrüstung": round(gold), "Trank-Bonus/h": round(bonus),
               "Mit Trank": round(gold + bonus), "Verkauf an": r.get("Verkauf an"),
               "Lager-Bonus/h": _rounded(r.get("Lager-Bonus/h")),
               "Werkzeug-Bonus/h": _rounded(r.get("Werkzeug-Bonus/h"))}
        row.update(_summary_averages(r, measured.get(r["Item"])))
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
    month = out.get("Ø Monat")
    # Brutto gegen brutto, wie `price_position`: die Schnitte kennen keine Steuer.
    out["vs Ø Monat"] = (round(out["Gebot"] / month - 1.0, 4)
                         if out["Gebot"] and month else None)
    return out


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
            stored = history.summary_rows(conn, max(1, runs - 1), top)
        finally:
            conn.close()
    except Exception as e:      # noqa: BLE001 - der Verlauf ist Beiwerk
        print(f"⚠ Verlauf konnte nicht gelesen werden: {e}")
        stored = []
    rows = []
    for z in stored:
        gold = z["gold_h_real"] if z["gold_h_real"] is not None else z["gold_h"]
        bonus = z["trank_h"]
        both = gold + bonus if gold is not None and bonus is not None else None
        rows.append({"Datum": str(z["ts"]).replace("T", " ")[:16], "Platz": z["platz"],
                     "Item": z["item"],
                     "Standard ohne Ausrüstung": _rounded(z["gold_h_standard"]),
                     "Mit Ausrüstung": _rounded(gold), "Trank-Bonus/h": _rounded(bonus),
                     "Mit Trank": _rounded(both), "Verkauf an": z["verkaufsweg"],
                     "Lager-Bonus/h": _rounded(z["lager_h"]),
                     "Werkzeug-Bonus/h": _rounded(z["werkzeug_h"])})
    past = pd.DataFrame(rows, columns=SUMMARY_COLUMNS)
    if past.empty:
        return df_summary
    if df_summary.empty:
        return past
    return pd.concat([df_summary, past], ignore_index=True)


# Spaltenname im Blatt -> Schluessel in `zusammenfassung.json`. Die Datei liest das
# Sequenz-Studio (Reiter "Markt"); ihre Schluessel sind Code, die Blattspalten Anzeige.
SUMMARY_JSON_KEYS = {
    "Datum": "date", "Platz": "place", "Item": "item",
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


def product_names(df_chain: pd.DataFrame, item_info_map: dict) -> dict:
    """Rezeptname -> Name des Produkts, wo beide verschieden heissen.

    Beim Holzfaellen heisst das Rezept nach dem Baum (`oak`, `magical`), verkauft
    wird das Log (`oak_log`, `magical_log`). Die Analyse rechnet weiter mit dem
    Rezeptnamen - an ihm haengt der Verlauf in der Historie -, das Studio zeigt
    das Produkt (gewuenscht am 03.12.2026: "was ist magical?").
    """
    if df_chain.empty or "ItemID" not in df_chain.columns:
        return {}
    out = {}
    for name, item_id in zip(df_chain["Item"], df_chain["ItemID"]):
        product = (item_info_map.get(int(item_id)) or {}).get("name")
        if product and product != name:
            out[str(name)] = str(product)
    return out


def export_summary_json(df_summary: pd.DataFrame, df_history: pd.DataFrame,
                        path: str = SUMMARY_JSON_PATH, when: datetime | None = None,
                        products: dict | None = None) -> int:
    """Zusammenfassung und Verlauf als JSON - fuer den Reiter "Markt" im Studio.

    Dieselben Zeilen wie die beiden Blaetter, also keine zweite Rechnung. Leer
    bleibt leer (`null`), nicht 0: ein Lauf von vor dem Trank-Bonus kennt ihn
    nicht. Geschrieben wird erst ganz, dann ersetzt (wie `export_market_values`):
    das Studio liest die Datei, waehrend die Analyse laeuft, und ein halbes JSON
    hiesse dort "keine Daten". Gibt die Zahl der Zeilen der Zusammenfassung zurueck.
    """
    products = products or {}

    def records(frame):
        if frame is None or frame.empty:
            return []
        rows = [{SUMMARY_JSON_KEYS[k]: _json_value(v) for k, v in row.items()
                 if k in SUMMARY_JSON_KEYS}
                for row in frame.to_dict("records")]
        # Der Name, unter dem das Item verkauft wird - nur wo er anders heisst.
        for row in rows:
            if row.get("item") in products:
                row["product"] = products[row["item"]]
        return rows

    payload = {"created": (when or datetime.now()).strftime("%Y-%m-%d %H:%M"),
               "top": records(df_summary), "history": records(df_history)}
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


def _write_overview(writer, df_summary: pd.DataFrame | None, df_history: pd.DataFrame | None):
    """Blaetter "Zusammenfassung" (mit Balkendiagramm) und "Verlauf" (mit Filter)."""
    for name, frame in (("Zusammenfassung", df_summary), ("Verlauf", df_history)):
        if frame is None or frame.empty:
            continue
        frame.to_excel(writer, sheet_name=name, index=False)
        ws = writer.sheets[name]
        _format_overview(ws, frame)
        if name == "Verlauf":
            ws.auto_filter.ref = ws.dimensions
        else:
            _add_overview_chart(ws, frame)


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
        if column in number_columns:
            for row in range(2, ws.max_row + 1):
                ws[f"{letter}{row}"].number_format = "#,##0"


def _add_overview_chart(ws, frame: pd.DataFrame):
    """Drei Balken je Item: Standard, mit Ausruestung, mit Trank - Platz 1 oben."""
    columns = list(frame.columns)
    chart = BarChart()
    chart.type = "bar"
    chart.title = "Gold/h: Standard, mit Ausrüstung, mit Trank"
    chart.height, chart.width = 14, 24
    for column in ("Standard ohne Ausrüstung", "Mit Ausrüstung", "Mit Trank"):
        col = columns.index(column) + 1
        chart.add_data(Reference(ws, min_col=col, min_row=1, max_row=ws.max_row),
                       titles_from_data=True)
    item_col = columns.index("Item") + 1
    chart.set_categories(Reference(ws, min_col=item_col, min_row=2, max_row=ws.max_row))
    chart.x_axis.scaling.orientation = "maxMin"
    ws.add_chart(chart, f"{get_column_letter(len(columns) + 2)}2")


def export_excel(df: pd.DataFrame, df_chain: pd.DataFrame, path: str,
                 df_sensitivity: pd.DataFrame | None = None,
                 df_recommendation: pd.DataFrame | None = None,
                 df_reason: pd.DataFrame | None = None,
                 df_summary: pd.DataFrame | None = None,
                 df_history: pd.DataFrame | None = None):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        # Ganz vorn das Wichtigste dieses Laufs und sein Verlauf ueber die Zeit.
        _write_overview(writer, df_summary, df_history)
        # Empfehlung zuerst: beantwortet die Frage "was farmen, an wen verkaufen?"
        if df_recommendation is not None and not df_recommendation.empty:
            df_recommendation.to_excel(writer, sheet_name="Empfehlung", index=False)
        # Begruendung: warum steht das Item da, wo es steht
        if df_reason is not None and not df_reason.empty:
            df_reason.to_excel(writer, sheet_name="Begruendung", index=False)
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

def history_rows(df_chain: pd.DataFrame, df_reason: pd.DataFrame) -> list:
    """Eine Zeile je Endprodukt fuer die Historie - aus dem, was ohnehin dasteht.

    Bezugspunkt ist die Kette und nicht Rohdaten: sie ist die Sicht, nach der man
    handelt (Zutaten selbst farmen), und sie hat genau eine Zeile je Item. Die
    gemessene Zahl und der Rang kommen aus der Begruendung, soweit sie dort steht -
    fuer alles Weitere bleibt das Feld leer, statt eine Zahl zu behaupten, die
    niemand durchs Orderbuch gerechnet hat.
    """
    if df_chain.empty:
        return []
    measured, ranks = {}, {}
    if not df_reason.empty:
        measured = dict(zip(df_reason["Item"], df_reason["Gold/h realistisch"]))
        ranks = dict(zip(df_reason["Item"], df_reason["Rang"]))

    lines = []
    for _, r in df_chain.iterrows():
        name = str(r["Item"])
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
            "gold_h_real": measured.get(name),
            "verkaufsweg": "NPC-Vendor" if bool(r.get("SoldToNPC")) else "Spieler",
            "rang": ranks.get(name),
            "warnungen": ", ".join(warnings_list),
            "trank_h": r.get("Trank-Bonus/h"),
            "gold_h_standard": r.get(PLAIN_COLUMN),
            "lager_h": r.get(STORAGE_COLUMN),
            "werkzeug_h": r.get(TOOLS_COLUMN),
        })
    return lines


def write_history(df_chain: pd.DataFrame, df_reason: pd.DataFrame, books: list,
                      path: str = HISTORY_PATH) -> str:
    """Den fertigen Lauf in die SQLite-Historie schreiben und alte Bestaende aufraeumen.

    Laeuft ganz am Ende, NACH dem Excel-Export: was hier landet, ist damit ein Lauf,
    der auch ein Ergebnis produziert hat. Ein Fehlschlag kostet nur die Historie -
    die Excel-Datei ist das eigentliche Ergebnis und steht bereits.
    """
    lines = history_rows(df_chain, df_reason)
    if not lines:
        return ""
    conn = history.open_db(path)
    try:
        with history.run_ctx(conn) as run_id:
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


def main():
    # Ein unbekannter Wert fiel frueher still auf den Sofortverkauf zurueck - so lief
    # "geduld" nach der Englisch-Umbenennung ins Leere, ohne dass es jemand merkte.
    if RANKING_BASIS not in RANKING_BASES:
        print(f"⚠ Abbruch: RANKING_BASIS = {RANKING_BASIS!r} in config.py - erlaubt sind "
              + ", ".join(repr(b) for b in RANKING_BASES))
        return
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    previous_run_stats = load_last_run_stats()

    try:
        market_map = load_market_map()
        game = load_game_data()
    except RuntimeError as exc:
        print(f"⚠ Abbruch: {exc}")
        return

    item_info_map = build_item_info_map(game)
    tasks = game.get("Tasks", {})
    if not tasks:
        print("⚠ Abbruch: Game-Data enthaelt keinen 'Tasks'-Block - Endpunkt/Schema pruefen.")
        return

    # Best-/Worst-Case parallel aufbauen (Smelting-Magic-Reichweite, s. README,
    # "Offene Punkte")
    smelting_exclusions = resolve_smelting_magic_exclusions(item_info_map)
    all_recipes_best = build_all_recipes(tasks, case="best", excluded_cost_items=smelting_exclusions)
    all_recipes_worst = build_all_recipes(tasks, case="worst", excluded_cost_items=smelting_exclusions)
    all_recipes_plain = build_all_recipes(tasks, case="best", excluded_cost_items=smelting_exclusions,
                                          without_equipment=True)
    all_recipes_no_storage = build_all_recipes(tasks, case="best",
                                               excluded_cost_items=smelting_exclusions,
                                               without_storage=True)
    # Ohne Guardian-Werkzeuge: kein Spoon - und unten bekommt sie keine Drops.
    all_recipes_no_tools = build_all_recipes(tasks, case="best",
                                             excluded_cost_items=smelting_exclusions,
                                             without_tools=True)
    check_action_time_plausibility(all_recipes_best)

    # Vor jeder Rechnung: ein einzelner Eintrag weit weg vom gehandelten Schnitt
    # truege sonst als Bestpreis eine ganze Stunde Produktion. Ein Orderbuch fuer
    # den Ersatz holen nur die Items, mit denen gerechnet wird.
    recipe_items = ({r["item_id"] for r in all_recipes_best}
                    | {c["Item"] for r in all_recipes_best for c in r["costs"]})
    print_outlier_changes(drop_outlier_listings(market_map, recipe_items), item_info_map)

    # Guardian's mallet und lamp: Planken beim Holzfaellen, Kohle beim Erz - in allen
    # Varianten gleich.
    for recipes in (all_recipes_best, all_recipes_worst, all_recipes_plain, all_recipes_no_storage):
        attach_coal_drops(attach_plank_drops(recipes))
    # Delicate manufacturing ist ein Konto-Upgrade: in allen Varianten gleich.
    for recipes in (all_recipes_best, all_recipes_worst, all_recipes_plain,
                    all_recipes_no_storage, all_recipes_no_tools):
        apply_flax_saving(recipes, item_info_map)
    recipe_by_output_best = build_recipe_by_output(all_recipes_best)
    recipe_by_output_worst = build_recipe_by_output(all_recipes_worst)
    fish_to_cooked = build_fish_to_cooked_map(all_recipes_best, recipe_by_output_best)

    df_best = build_single_step_df(all_recipes_best, market_map, item_info_map)
    if df_best.empty:
        print("Keine brauchbaren Farming-Daten gefunden.")
        return
    df_worst = build_single_step_df(all_recipes_worst, market_map, item_info_map)
    df = merge_worst_case_single_step(df_best, df_worst)
    if SHOW_LONGTERM_AVERAGES:
        df = enrich_with_longterm_averages(df)

    df_chain_best = build_chain_df(recipe_by_output_best, market_map, item_info_map, fish_to_cooked)
    df_chain_worst = build_chain_df(recipe_by_output_worst, market_map, item_info_map, fish_to_cooked)
    df_chain = merge_worst_case_chain(df_chain_best, df_chain_worst)
    # Der Standard ohne Zeit-Ausruestung, als Vergleichsspalte.
    df_chain = merge_chain_variant(df_chain, build_chain_df(
        build_recipe_by_output(all_recipes_plain), market_map, item_info_map, fish_to_cooked))
    # Und ohne Lager-Upgrades: die Differenz ist der Lager-Bonus.
    df_chain = add_storage_bonus(df_chain, build_chain_df(
        build_recipe_by_output(all_recipes_no_storage), market_map, item_info_map,
        fish_to_cooked))
    df_chain = add_tools_bonus(df_chain, build_chain_df(
        build_recipe_by_output(all_recipes_no_tools), market_map, item_info_map,
        fish_to_cooked))

    current_run_stats = compute_run_stats(tasks, all_recipes_best, item_info_map, market_map, df, df_chain)
    print_run_sanity_check(current_run_stats, previous_run_stats)
    save_run_stats(current_run_stats)

    df_recommendation = build_recommendation_df(df_chain)

    # Erst messen, dann drucken: die Begruendung rechnet eine Stunde Produktion durchs
    # echte Orderbuch und liefert damit die belastbarere Rangfolge. Wird sie wie frueher
    # NACH der Ausgabe gebaut, kann sie die Reihenfolge nicht mehr beeinflussen.
    df_reason = pd.DataFrame()
    books: list = []
    if SHOW_REASON_ANALYSIS and not df_recommendation.empty:
        df_reason, books = build_reason_df(df_recommendation, df_chain)
    # Auch ohne Messung: die Spalte steht bei jeder Zeile, dann eben als Papier-Wert.
    df_recommendation, df_reason = sort_by_measurement(df_recommendation, df_reason)

    print_recommendation(df_recommendation)
    if not df_reason.empty:
        print_reason_highlights(df_reason)

    print_summary(df, df_chain)
    df_sensitivity = pd.DataFrame()
    if SHOW_PRICE_SENSITIVITY_CHART and not df_chain.empty:
        df_sensitivity, npc_items = build_price_sensitivity_data(df_chain)
        build_price_sensitivity_chart(df_sensitivity, npc_items)

    # Das Wichtigste dieses Laufs, und der Verlauf aus der Historie darunter.
    df_summary = build_summary_df(df_recommendation, df_reason=df_reason)
    df_history = build_history_df(df_summary) if HISTORY_ENABLED else df_summary

    export_path = EXPORT_PATH
    try:
        export_excel(df, df_chain, export_path, df_sensitivity, df_recommendation, df_reason,
                     df_summary, df_history)
    except PermissionError:
        print(f"⚠ '{export_path}' ist gesperrt (meist: Datei ist noch in Excel geoeffnet).")
        fallback_path = f"{EXPORT_PATH.removesuffix('.xlsx')}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        print(f"  Schliesse die Datei in Excel fuer den Standardnamen - speichere stattdessen unter: {fallback_path}")
        export_excel(df, df_chain, fallback_path, df_sensitivity, df_recommendation, df_reason,
                     df_summary, df_history)
        export_path = fallback_path
    sheets = ("Zusammenfassung, Verlauf, Empfehlung, Begruendung, Ketten, Realistisch_Farmbar, "
              "Nach_Skill_Level, Rohdaten")
    if not df_sensitivity.empty:
        sheets += ", Preis_Sensitivitaet"
    print(f"\nExcel gespeichert: {export_path} (Sheets: {sheets})")

    # Historie zuletzt: nur ein Lauf, der bis hierher gekommen ist, gehoert hinein.
    # Ein halber Lauf saehe in der Zeitreihe wie ein Markteinbruch aus.
    if HISTORY_ENABLED:
        try:
            report = write_history(df_chain, df_reason, books)
            if report:
                print(f"Historie ergaenzt: {HISTORY_PATH} - {report}")
        except Exception as e:      # noqa: BLE001 - die Historie ist Beiwerk
            print(f"⚠ Historie konnte nicht geschrieben werden: {e}")

    # Fuer den Reiter "Markt" im Studio: dieselben Zeilen wie die beiden Blaetter.
    try:
        export_summary_json(df_summary, df_history,
                            products=product_names(df_chain, item_info_map))
    except (IOError, OSError) as e:
        print(f"⚠ Zusammenfassung fuers Studio konnte nicht geschrieben werden: {e}")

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


if __name__ == "__main__":
    # Die Meldungen tragen ⚠ und ℹ — in einer Windows-Konsole mit cp1252 (oder
    # hinter einer Pipe) riss genau das den Lauf NACH der ganzen Rechnung mit
    # einem UnicodeEncodeError ab. Ein unbekanntes Zeichen ist ein
    # Darstellungsproblem, kein Ergebnis; dieselbe Regel wie in tests/all_tests.py.
    import sys
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")
    main()
