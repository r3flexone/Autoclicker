"""Farmplanung für das Studio aus einem gemeinsamen Marktstand.

Das Studio ruft dieses Modul separat auf. Keine Live-Abfrage beim Umschalten.
Pro Zutat wird ein ganzer Herstellungsweg oder der Zukauf gewählt.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from collections import defaultdict
from datetime import date, timedelta
from itertools import islice, product
from pathlib import Path
from statistics import median, quantiles

if __package__:
    from . import config as cfg, orderbook as book, pricing, ritual
else:
    import config as cfg
    import orderbook as book
    import pricing
    import ritual


# So viele Handelstage braucht ein üblicher Preis, und so viele davon sind „zuletzt“.
USUAL_MIN_DAYS, TREND_DAYS = 10, 7
# Ab so viel mehr als üblich lebt der Ertrag vom heutigen Preis.
HIGH_PRICE_FACTOR = 1.25


def usual_prices(payload):
    """Je Item der übliche Verkaufspreis und sein Trend, aus dem Preisverlauf der API.

    **Üblich ist der Median der Tagestiefstpreise, nicht der Durchschnitt.** Der tiefste
    Handel eines Tages ist ein Verkauf in ein Gebot, also genau das, was der
    Sofortverkauf bekommt: am 29.12.2026 traf er den Median der eigenen Messungen
    (cooked_anglerfish 633 zu 631,5 g, yew_log 104 zu 107 g). Der Durchschnitt zählt
    die Käufe mit und lag bei yew_log mit 151 g fast um die Hälfte darüber.
    Der Trend vergleicht dagegen Durchschnitte: er fragt nach dem Markt.
    """
    result = {}
    for key, rows in (payload.items() if isinstance(payload, dict) else ()):
        days = []
        for row in rows if isinstance(rows, list) else ():
            if not isinstance(row, dict):
                continue
            # „lowes“ schreibt die API so; richtig geschrieben gilt es auch.
            low, average = row.get("lowesSellPrice", row.get("lowestSellPrice")), row.get("averagePrice")
            if all(type(v) in (int, float) and 0 < v < float("inf") for v in (low, average, row.get("tradeVolume"))):
                days.append((str(row.get("timestamp")), low, average))
        if not str(key).isdigit() or len(days) < USUAL_MIN_DAYS:
            continue
        days.sort()
        lows, averages = [d[1] for d in days], [d[2] for d in days]
        edges = quantiles(lows, n=10, method="inclusive")
        result[int(key)] = dict(price=median(lows), low=edges[0], high=edges[-1], days=len(days),
                                trend=median(averages[-TREND_DAYS:]) / median(averages[:-TREND_DAYS]) - 1)
    return result


def snapshot(recipes, market, info, fish, depths, bonuses, usual=None):
    """Nur benötigte Preisstufen, Rezepte und Kontowerte in der Studio-Datei."""
    ids = {r["item_id"] for r in recipes}
    ids.update(c["Item"] for r in recipes for c in r["costs"])
    ids.update(i for r in recipes for i, _ in r.get("bonus_drops", ()))
    ids.update(fish.values())
    ids.discard(None)
    prices = {}
    for i in ids:
        m, depth = market.get(i, {}), depths.get(i)
        allowed = pricing.is_player_shop_tradeable(info.get(i, {}))
        bids = book.buy_levels_from_depth(depth) if allowed else []
        asks = book.sell_levels_from_depth(depth) if allowed else []
        if depth is None and allowed:
            bids = [(m["buy"], m["buyVol"])] if pricing.valid_sell_market(m) else []
            asks = [(m["sell"], m["sellVol"])] if pricing.valid_buy_market(m) else []
        prices[str(i)] = dict(name=info.get(i, {}).get("name"), bids=bids, asks=asks,
                              npc=pricing.npc_sell_price(i, info), measured=depth is not None,
                              volume=(depth or {}).get(cfg.COMPREHENSIVE_VOLUME_FIELD) or 0,
                              month=(depth or {}).get(cfg.COMPREHENSIVE_AVG_FIELDS["Avg30D"]) or 0,
                              usual=(usual or {}).get(i))
    return dict(recipes=recipes, prices=prices, fish=fish, bonuses=bonuses,
                cook=cfg.AUTO_COOK_CHANCE, rest=cfg.AUTO_COOK_SELL_REST,
                share=cfg.GATHERING_GOLD_SHARE, potion=cfg.TRICKERY_GOLD_IN_GOLD_H,
                bases={str(i): info[i].get("base_value", 0) for i in ids if i in info},
                gathering=[s for s, v in cfg.SKILLS.items() if v.is_gathering])


def _source(r, data, fish):
    """Ausbeute, Beifang und Ziel eines Fischzugs."""
    i, amount = r["item_id"], r["item_amount"]
    if i not in fish or not data["cook"] or r["skill"] != cfg.AUTO_COOK_SOURCE_SKILL:
        yield i, amount, r.get("bonus_drops", ())
        return
    cooked = fish[i]
    for target, other, share in ((cooked, i, data["cook"]), (i, cooked, 1 - data["cook"])):
        if share:
            yield target, amount * share, [(other, amount * (1 - share))] if data["rest"] else []


def _paths(data, prices):
    """Zeit, XP, Materialbilanz und Schritte je Stück. Positive Mengen sind Bedarf."""
    by_id = defaultdict(list)
    fish = {int(k): v for k, v in data["fish"].items()}
    for r in data["recipes"]:
        for target, amount, drops in _source(r, data, fish):
            by_id[target].append((r, amount, drops))

    def paths(item, seen):
        if item in seen:
            return
        for r, amount, drops in by_id.get(item, ()):
            costs = defaultdict(float)
            for c in r["costs"]:
                costs[c["Item"]] += c["Amount"] / amount
            options = []
            for i, qty in costs.items():
                if not qty:
                    continue
                parts = [] if i == cfg.GOLD_ITEM_ID else list(islice(paths(i, seen | {item}), MAX_PATHS + 1))
                if i == cfg.GOLD_ITEM_ID or prices.get(i, {}).get("asks"):
                    parts.insert(0, (0, 0, 0, {i: 1}, []))
                options.append([(qty, part) for part in parts])
                if not parts:
                    break
            for combination in product(*options):
                balance = defaultdict(float)
                for i, qty in drops:
                    balance[i] -= qty / amount
                seconds = r["base_time_ms"] / amount / 1000
                xp = r["xp"] / amount
                potion = 0
                if r["skill"] in data["gathering"]:
                    potion = data["bases"].get(str(r["item_id"]), 0) * data["share"] * r["item_amount"] / amount
                steps = []
                for qty, (duration, experience, bonus, materials, actions) in combination:
                    seconds += duration * qty
                    xp += experience * qty
                    potion += bonus * qty
                    for i, n in materials.items():
                        balance[i] += n * qty
                    steps.extend((s, name, level, count * qty) for s, name, level, count in actions)
                steps.append((r["skill"], r["name"], r.get("level") or 0, 1))
                yield seconds, xp, potion, balance, steps
    return by_id, paths


# Längste Farmdauer. Die Gebote sind eine Momentaufnahme, weiter trägt sie nicht.
MAX_HOURS = 48

# Schutz vor kombinatorischer Explosion bei verschachtelten Rezeptalternativen.
MAX_PATHS = 4096


def _buy(asks, needed):
    """Kosten und höchster Stückpreis, vom billigsten Angebot aufwärts - oder None."""
    gold = 0
    for price, available in sorted(asks):
        take = min(needed, available)
        gold += take * price
        needed -= take
        if needed <= 1e-8:
            return gold, price
    return None


def _sale(p, units, hours, mode):
    npc = p["npc"]
    if mode == "npc":
        return units * npc, npc, "NPC", 1 if npc else 0
    levels, _ = book.bids_for_measurement(p["bids"], units / hours)
    best = max((price for price, _ in levels), default=0)
    if mode == "patience" and (best or p["asks"]):
        price = max(best, min((v for v, _ in p["asks"]), default=0) - 1 if p["asks"] else p["month"])
        if price > 0 and cfg.net_player_price(price, max(units, 1)) > npc:
            traded = p["volume"] * max(1, hours / 24)       # zwei Tage tragen zweimal den Handel
            return units * cfg.net_player_price(price, max(units, 1)), price, "Angebot", min(1, traded / units)
    usable = [(v, n) for v, n in levels if cfg.net_player_price(v, max(units, 1)) > npc]
    gross, sold, _ = book.walk_orderbook(usable, units)
    if not sold and npc:
        return units * npc, npc, "NPC", 1
    # Auch bei weniger als einem Stück ist die Steuerbasis wenigstens ein Stück.
    net = cfg.net_player_price(gross / sold, max(1, sold)) * sold if sold else 0
    revenue = net + (units - sold) * npc
    return revenue, best, "Spieler + NPC" if npc and sold < units else "Spieler", sold / units


def _use_own_drops(item, path, data):
    """Derselbe Weg, der sein Nebenprodukt selbst verbraucht statt es zu verkaufen
    (Kohle der Lampe im Barren, s. `pricing.use_own_drops`) - oder None. `rank` bewertet
    beide und behaelt den besseren."""
    seconds, xp, potion, balance, steps = path
    new, steps = balance.copy(), list(steps)
    for i, quantity in balance.items():
        # Roher Beifang kommt aus demselben Zug wie der gekochte Fisch: ihn abzuziehen
        # sparte Angelzeit, die es nicht gibt (cooked_carp 533.727 statt 299.823).
        if quantity >= 0 or i == item or (data["cook"] and str(i) in data["fish"]):
            continue
        for r in data["recipes"]:
            key = (r["skill"], r["name"])
            farmed = sum(s[3] for s in steps if s[:2] == key)
            if r["item_id"] != i or r["costs"] or r.get("bonus_drops") or not farmed:
                continue
            used = min(-new[i], farmed)
            steps = [(*s[:3], s[3] * (1 - used / farmed)) if s[:2] == key else s for s in steps]
            seconds -= used * r["base_time_ms"] / r["item_amount"] / 1000
            xp -= used * r["xp"] / r["item_amount"]
            if r["skill"] in data["gathering"]:
                potion -= used * data["bases"].get(str(i), 0) * data["share"]
            new[i] += used
    return (seconds, xp, potion, new, steps) if seconds < path[0] else None


def _quote(item, path, prices, hours, mode, potion_on):
    seconds, xp, potion, balance, steps = path
    units = hours * 3600 / seconds
    output = units * (1 - balance.get(item, 0))
    if output <= 0:
        return None
    p = prices[item]
    earned, price, channel, coverage = _sale(p, output, hours, mode)
    if earned <= 0:
        return None
    cost, side, purchases = balance.get(cfg.GOLD_ITEM_ID, 0) * units, 0, []
    scarce = None       # die Zutat, von der man den grössten Teil des Angebots leerkauft
    measured = channel == "NPC" or p["measured"]
    for i, quantity in balance.items():
        if i in (item, cfg.GOLD_ITEM_ID) or abs(quantity) < 1e-12:
            continue
        other = prices[i]
        if quantity > 0:
            bought = _buy(other["asks"], units * quantity)
            if bought is None:
                return None
            gold, up_to = bought
            cost += gold
            purchases.append([other["name"] or str(i), units * quantity, gold, up_to])
            share = units * quantity / sum(n for _, n in other["asks"])
            if scarce is None or share > scarce[1]:
                scarce = [other["name"] or str(i), share]
            measured &= other["measured"]
        else:
            side += _sale(other, -quantity * units, hours, "npc" if mode == "npc" else "instant")[0]
            measured &= other["measured"] or mode == "npc" or not other["bids"]
    total = earned + side - cost + (potion * units if potion_on else 0)
    return dict(id=item, name=p["name"] or steps[-1][1], skill=steps[-1][0],
                level=max(s[2] for s in steps),
                steps=[(s, name, level, count * units) for s, name, level, count in steps], buy=purchases,
                scarce=scarce,
                units=output, xp=xp * units / hours, cost=cost, side=side,
                potion=potion * units / hours, gold=total / hours, total=total,
                price=price, ask=min((v for v, _ in p["asks"]), default=0), npc=p["npc"], channel=channel, coverage=coverage,
                bid=max((v for v, _ in p["bids"]), default=0), month=p["month"],
                volume=p["volume"], demand=sum(n for _, n in p["bids"]), supply=sum(n for _, n in p["asks"]),
                measured=measured, estimate=not measured or channel == "Angebot")


def _usual_market(prices):
    """Dieselben Bücher, die Gebote aber höchstens zum üblichen Preis - und die Items,
    bei denen das etwas ändert."""
    changed = {i: dict(p, bids=[(min(price, p["usual"]["price"]), n) for price, n in p["bids"]])
               for i, p in prices.items()
               if p.get("usual") and any(price > p["usual"]["price"] for price, _ in p["bids"])}
    return {**prices, **changed}, set(changed)


def rank(data, hours=1, mode="instant", potion=None):
    """Je Filterkombination den besten Weg behalten.

    **Beim Sofortverkauf zählt ein Gebot höchstens den üblichen Preis**
    (`usual_prices`): eines, das heute ausnahmsweise hoch steht, macht noch keine gute
    Farm. Nach unten gilt das heutige, denn verkauft wird heute. `today` ist der Ertrag
    zu den Geboten, wie sie sind, `high` heisst, dass er vom heutigen Preis lebt.

    Ein niedrigeres Level oder ein anderer Skill können eine langsamere
    Alternative zur einzigen passenden machen. Das Studio wählt nach dem
    Filtern die erste Zeile pro Produkt in absteigender Gold-Reihenfolge.
    """
    if mode not in ("instant", "patience", "npc") or type(hours) is not int or not 1 <= hours <= MAX_HOURS:
        raise ValueError(f"Bitte 1 bis {MAX_HOURS} Stunden und eine Verkaufsart wählen.")
    prices = {int(k): p for k, p in data["prices"].items()}
    by_id, paths = _paths(data, prices)
    potion_on = data["potion"] if potion is None else potion
    usual, high_items = _usual_market(prices) if mode == "instant" else (prices, set())
    rows, limited = [], []
    for item in by_id:
        best = {}
        for n, path in enumerate(islice(paths(item, set()), MAX_PATHS + 1)):
            if n == MAX_PATHS:
                limited.append(prices[item]["name"] or str(item))
                break
            for way in (path, _use_own_drops(item, path, data)):
                row = way and _quote(item, way, prices, hours, mode, potion_on)
                if not row:
                    continue
                row["today"] = row["gold"]
                if high_items & {item, *way[3]}:
                    capped = _quote(item, way, usual, hours, mode, potion_on)
                    row["gold"], row["total"] = capped["gold"], capped["total"]
                key = (bool(row["buy"]), row["skill"], row["level"], len(row["steps"]),
                       row["channel"], row["estimate"], row["coverage"] < .999999)
                if key not in best or row["gold"] > best[key]["gold"]:
                    best[key] = row
        for row in best.values():
            row["bonuses"] = data["bonuses"].get(str(item), {})
            rows.append(row)
    # Roh und gekocht fallen im selben Fischzug an. Der rohe Fisch stand mit derselben
    # Zahl direkt neben dem gekochten (raw_carp auf Platz 2) - er bleibt nur, wenn er
    # als eigenes Ziel mehr bringt, etwa weil man ihn mit Geduld anbietet.
    trip = defaultdict(lambda: float("-inf"))
    for row in rows:
        if not row["buy"]:
            trip[row["id"]] = max(trip[row["id"]], row["gold"])
    cooked = {int(k): v for k, v in data["fish"].items()} if data["cook"] else {}
    rows = [r for r in rows if r["gold"] > trip[cooked.get(r["id"])] + 1e-6]
    for r in rows:
        r["high"] = r["today"] > 0 and r["today"] >= HIGH_PRICE_FACTOR * r["gold"]
        r["usual"] = prices[r["id"]].get("usual") if mode == "instant" and r["channel"] != "NPC" else None
    return {"potion": data["potion"], "items": [[i, prices[i]["name"] or by_id[i][0][0]["name"]] for i in by_id],
            "rows": sorted(rows, key=lambda r: -r["gold"]), "limited": limited}


def purchase(power, query):
    """Alle gewählten Rituale teilen sich ein einziges Angebotsbuch."""
    counts = query.get("counts", {})
    need = 0
    owned = query.get("owned", 0)
    if not isinstance(counts, dict) or type(owned) is not int or not 0 <= owned <= 10**12:
        raise ValueError("Ungültige RP-Menge.")
    for r in power["rituals"]:
        count = counts.get(r["ritual"], 0)
        if type(count) is not int or not 0 <= count <= 100000:
            raise ValueError("Ungültige Anzahl.")
        need += count * r["required"]
    remaining = max(0, need - owned)
    offers = [(rp / price, price, qty, ritual.SacrificeItem(i, name, 0, 0, rp))
              for i, name, rp, price, qty in power["offers"]]
    result = ritual.cheapest_purchase(offers, remaining) if remaining else None
    return dict(required=need, remaining=remaining, result=result)


# Wie viele verschiedene Opfergaben „Selbst farmen“ zum Kaufen vorschlägt. Alle billigsten
# Angebote waren bis zu 27 Items; drei kosteten am 27.12.2026 höchstens 1,3 % der RP.
MAX_OFFERINGS = 3


def _shop(offers, gold):
    """Die RP für `gold` mit höchstens `MAX_OFFERINGS` Items, das wichtigste zuerst.

    Es kommt jeweils das Item dazu, das am meisten bringt. An echten Angeboten war das
    dieselbe Wahl wie beim Durchprobieren aller Dreiergruppen."""
    best, chosen = (0, []), []
    for _ in range(MAX_OFFERINGS):
        tries = [(_spend([o for o in offers if o[1] in (*chosen, item)], gold), item)
                 for item in dict.fromkeys(o[1] for o in offers) if item not in chosen]
        if not tries:
            break
        more, item = max(tries, key=lambda t: t[0][0])
        if more[0] <= best[0] + 1e-9:
            break
        best = more
        chosen.append(item)
    return best[0], sorted(best[1], key=lambda z: -z["gold"])


def _spend(offers, gold):
    """Was es für `gold` aus den nach Gold je RP sortierten Angeboten gibt: die RP, und je
    Item Stück, höchster Preis und Gold."""
    power, bought = 0, {}
    for per_power, item, name, rp, price, amount in offers:
        pieces = min(amount, gold / price)
        if pieces <= 0:
            break
        power += pieces * rp
        gold -= pieces * price
        entry = bought.setdefault(item, dict(item=name, pieces=0, up_to=0, gold=0))
        entry.update(pieces=entry["pieces"] + pieces, up_to=price, gold=entry["gold"] + pieces * price)
    return power, list(bought.values())


def _farmed_power(item, path, powers, hours):
    """RP je Stunde, wenn der ganze Ertrag geopfert wird, Beifang und Nebenprodukte auch.
    None, wenn der Weg etwas kostet: gefragt ist, was man ohne Gold selbst farmt."""
    seconds, _, _, balance, _ = path
    if any(quantity > 1e-12 for i, quantity in balance.items() if i != item):
        return None
    units = hours * 3600 / seconds
    drops = sum(-quantity * powers.get(str(i), 0) for i, quantity in balance.items() if i != item)
    return units * ((1 - balance.get(item, 0)) * powers.get(str(item), 0) + drops) / hours


def ritual_farm(data, power, hours=1, level=None):
    """Was sich für Ritual Power zu farmen lohnt: selbst opfern oder verkaufen und RP kaufen.

    Beide Wege stehen in RP je Stunde da, nur so sind sie vergleichbar. `balance` ist der
    schwächere der beiden Anteile am jeweils Besten (RP durch Opfern, Gold durch Verkauf):
    das Item mit dem höchsten Wert ist in keinem von beiden schlecht.
    Der Goldtrank zählt nicht mit, er bringt auf beiden Wegen dasselbe Gold.
    """
    if type(hours) is not int or not 1 <= hours <= MAX_HOURS:
        raise ValueError(f"Bitte 1 bis {MAX_HOURS} Stunden wählen.")
    powers = power["power"]
    offers = sorted((price / rp, i, name, rp, price, amount) for i, name, rp, price, amount in power["offers"])
    prices = {int(k): p for k, p in data["prices"].items()}
    by_id, paths = _paths(data, prices)
    found = {}
    for item in by_id:
        for path in islice(paths(item, set()), MAX_PATHS):
            if level is not None and max(s[2] for s in path[4]) > level:
                continue
            for way in (path, _use_own_drops(item, path, data)):
                farmed = way and _farmed_power(item, way, powers, hours)
                if not farmed:
                    continue
                sale = _quote(item, way, prices, hours, "instant", False)
                work = dict(skill=way[4][-1][0], level=max(s[2] for s in way[4]),
                            units=hours * 3600 / way[0] * (1 - way[3].get(item, 0)),
                            channel=sale and sale["channel"])
                # Je Ziel der eigene beste Weg: cooked_anglerfish verkauft sich am besten
                # ganz gekocht, geopfert gibt der Fischzug mit rohem Beifang mehr.
                best = found.setdefault(item, {})
                for goal, value in (("power", farmed), ("gold", max(0, sale["gold"]) if sale else 0)):
                    if goal not in best or value > best[goal][0]:
                        best[goal] = value, work
    rows = {}
    for item, best in found.items():
        (farmed, give), (gold, sell) = best["power"], best["gold"]
        bought = _shop(offers, gold * hours)[0] / hours
        rows[item] = dict(id=item, name=prices[item]["name"] or by_id[item][0][0]["name"],
                          skill=(give if farmed > bought else sell)["skill"],
                          level=max(give["level"], sell["level"]), power=farmed, gold=gold, bought=bought)
    if data["cook"]:
        # Roh und gekocht sind derselbe Fischzug (s. `rank`).
        for raw, cooked in ((int(k), v) for k, v in data["fish"].items()):
            if raw in rows and cooked in rows and all(
                    rows[raw][k] <= rows[cooked][k] + 1e-6 for k in ("power", "gold")):
                del rows[raw]
    rows = sorted(rows.values(), key=lambda r: -max(r["power"], r["bought"]))
    if not rows:
        return {"rows": [], "hours": hours}
    given, richest = max(rows, key=lambda r: r["power"]), max(rows, key=lambda r: r["gold"])
    most = given["power"]
    for r in rows:
        r["balance"] = min(r["power"] / most, r["gold"] / richest["gold"]) if richest["gold"] else 0
    return {"rows": rows, "hours": hours,
            # Die beiden Wege Schritt für Schritt, je mit ihrem besten Item.
            "give": dict(found[given["id"]]["power"][1], name=given["name"], power=given["power"]),
            "trade": dict(found[richest["id"]]["gold"][1], name=richest["name"], power=richest["bought"],
                          gold=richest["gold"] * hours, buy=_shop(offers, richest["gold"] * hours)[1])}


def series(path, items, days):
    """Je Tag die neueste Detailmessung oder den verdichteten Tageswert zeigen."""
    if not path.is_file():
        return []
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
    try:
        data = {}
        for item in items[:2]:
            for sql in (
                "SELECT tag,gold_h_real,gold_h,bid,ask,NULL,NULL,kosten_h,NULL "
                "FROM daily WHERE item_id=? AND tag>=?",
                "SELECT tag,gold_h_real,gold_h,bid,ask,bid_vol,ask_vol,kosten_h,rang "
                "FROM items WHERE item_id=? AND tag>=? ORDER BY run_id",
            ):
                for row in conn.execute(sql, (int(item), since)):
                    day, real, gold, bid, ask, demand, supply, cost, place = row
                    data[item, day] = dict(id=item, date=day, gold=real if real is not None else gold,
                                           bid=bid, ask=ask, demand=demand, supply=supply,
                                           cost=cost, place=place)
        return sorted(data.values(), key=lambda r: r["date"])
    finally:
        conn.close()


def query(request, folder):
    action = request.get("action")
    if action == "history":
        return {"points": series(folder / "market_history.sqlite", request["ids"],
                                 min(365, max(1, int(request["days"]))))}
    report = json.loads((folder / "zusammenfassung.json").read_text(encoding="utf-8"))
    if action == "purchase":
        return purchase(report["ritual"], request)
    if action == "ritual_farm":
        return ritual_farm(report["planner"], report["ritual"], request["hours"], request.get("level"))
    if action != "rank":
        raise ValueError("Unbekannte Anfrage.")
    return rank(report["planner"], request["hours"], request["mode"])


if __name__ == "__main__":
    try:
        answer = query(json.load(sys.stdin), Path("market_analysis/output"))
    except (ValueError, KeyError, OSError, TypeError, sqlite3.Error) as exc:
        answer = {"error": f"Planung nicht verfügbar. Analyse erneut starten. ({exc})"}
    print(json.dumps(answer, allow_nan=False))
