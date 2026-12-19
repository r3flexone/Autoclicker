"""Reine Orderbuchrechnungen der Marktanalyse."""

try:
    from .config import (
        COMPREHENSIVE_AVG_FIELDS, COMPREHENSIVE_VOLUME_FIELD, DAY_TEST_OK, DAY_TEST_TIGHT,
        OUTLIER_PRICE_FACTOR, net_player_price,
    )
except ImportError:
    from config import (  # type: ignore
        COMPREHENSIVE_AVG_FIELDS, COMPREHENSIVE_VOLUME_FIELD, DAY_TEST_OK, DAY_TEST_TIGHT,
        OUTLIER_PRICE_FACTOR, net_player_price,
    )


def walk_orderbook(levels: list, qty: float) -> tuple[float, float, float]:
    """Verkauft ``qty`` Stück ins Buch, beste Gebote zuerst."""
    remaining, revenue, last_price = max(0.0, qty), 0.0, 0.0
    for price, amount in sorted(levels, key=lambda level: level[0], reverse=True):
        if remaining <= 0:
            break
        taken = min(remaining, max(0.0, amount))
        revenue += taken * price
        if taken:
            last_price = price
        remaining -= taken
    return revenue, max(0.0, qty) - remaining, last_price


def reference_price(depth: dict | None) -> float:
    """Der gehandelte Schnitt: 1 Tag, sonst 7, sonst 30 Tage - 0 heisst keiner.

    Massstab fuer Ausreisser, weil er aus Abschluessen kommt und nicht aus dem
    Buch: ein Angebot zu 464.650 g, das niemand annimmt, bewegt ihn nicht.
    """
    if not depth:
        return 0.0
    for key in ("Avg1D", "Avg7D", "Avg30D"):
        value = depth.get(COMPREHENSIVE_AVG_FIELDS[key]) or 0
        if value > 0:
            return float(value)
    return 0.0


def plausible_price(price: float, reference: float) -> bool:
    """Liegt der Preis innerhalb `OUTLIER_PRICE_FACTOR` um den gehandelten Schnitt?

    Ohne Schnitt (kein Handel) gibt es keinen Massstab - dann zaehlt jeder Preis,
    statt ein Buch ohne Vergleich leerzuraeumen.
    """
    if reference <= 0:
        return True
    return reference / OUTLIER_PRICE_FACTOR <= price <= reference * OUTLIER_PRICE_FACTOR


def _levels(depth: dict | None, field: str, reference: float | None) -> list:
    """``(Preis, Menge)`` einer Buchseite, ohne Ausreisser.

    Gefiltert wird HIER und nicht beim Leser: Verkauf durchs Buch, Geduld,
    Chart und Historie bekommen dieselben Stufen. Vorher zeichnete der Chart
    das Oak-Angebot zu 464.650 g als 1,56 Mrd. Gold/h, und alle anderen Linien
    lagen auf der Nulllinie.
    """
    if not depth:
        return []
    if reference is None:
        reference = reference_price(depth)
    return [(entry["key"], float(entry["value"]))
            for entry in depth.get(field, [])
            if entry.get("key") and entry.get("value")
            and plausible_price(entry["key"], reference)]


def buy_levels_from_depth(depth: dict | None, reference: float | None = None) -> list:
    """Kaufgebote als ``(Preis, Menge)`` - Massstab ist der Schnitt des Buchs selbst."""
    return _levels(depth, "highestBuyPricesWithVolume", reference)


def sell_levels_from_depth(depth: dict | None, reference: float | None = None) -> list:
    """Verkaufsangebote als ``(Preis, Menge)``."""
    return _levels(depth, "lowestSellPricesWithVolume", reference)


def bids_for_measurement(levels: list, units_per_hour: float) -> tuple[list, tuple | None]:
    """Die Gebote, in die gemessen verkauft wird - und das weggelassene beste.

    **Braucht ein Stueck laenger als eine Stunde, zaehlt das beste Gebot nicht.**
    Bis das Stueck fertig ist, ist die Momentaufnahme Stunden oder Tage alt, und
    ein einzelner Bieter kann sein Gebot laengst zurueckgezogen haben. Gemessen
    wird deshalb, was bleibt, wenn er weg ist. Gefunden am 11.10.2026:
    otherworldly_shield (130 h je Stueck) stand auf Platz 2, getragen von genau
    einem Gebot zu 600 Mio. - das naechste lag bei 111 Mio. In einem tiefen Buch
    aendert das fast nichts (Oak: 92 g, darunter 91 g).

    Bleibt kein Gebot uebrig, ist das ein Buch ohne Gebot: der Rest geht an den
    NPC, wie bei jedem anderen leeren Buch.
    """
    if not levels or not 0 < units_per_hour < 1.0:
        return levels, None
    best = max(levels, key=lambda level: level[0])
    return [level for level in levels if level[0] != best[0]], best


def _flattering_top(entry: dict) -> tuple[bool, bool]:
    """``(Gebot zu hoch, Angebot zu billig)`` gegen den gehandelten Schnitt.

    Nur diese Richtung: ein Bestpreis-Ausreisser, der eine Zahl SCHOENT. Ein Gebot
    weit unter dem Schnitt ist ein echter, schlechter Preis - man kann jetzt dazu
    verkaufen, und schlechter als die Wahrheit macht es nichts. Beide Richtungen zu
    verwerfen war der erste Wurf: bronze_bar verlor sein Gebot von 25 g (Schnitt
    262 g) und stand beim NPC-Preis von 13,86 g; von 36 so verworfenen Bestpreisen
    war kein einziger einer, der etwas haette schoenen koennen.
    """
    avg = entry.get("avg", 0) or 0
    if avg <= 0:
        return False, False
    return (entry.get("buy", 0) > avg * OUTLIER_PRICE_FACTOR,
            0 < entry.get("sell", 0) < avg / OUTLIER_PRICE_FACTOR)


def implausible_top(entry: dict | None) -> bool:
    """Schoent das beste Gebot oder Angebot des Bulk-Endpoints die Rechnung?

    Der Bulk-Endpoint kennt nur die oberste Stufe. Ist sie ein Ausreisser, traegt
    ein einziges Stueck die ganze Rechnung: ein Gebot zu 464.650 g fuer EINEN
    Oak-Stamm stuende als Verkaufspreis fuer eine ganze Stunde Produktion da
    (1,56 Mrd. Gold/h), ein Angebot zu 1 g machte eine Zutat fast kostenlos.
    """
    return bool(entry) and any(_flattering_top(entry))


def corrected_top(entry: dict, depth: dict | None) -> dict:
    """Der Eintrag mit der naechsten ECHTEN Stufe statt des Ausreissers.

    Massstab ist derselbe Schnitt, an dem der Ausreisser erkannt wurde. Gibt das
    Buch keine plausible Stufe her (oder fehlt es), faellt die Seite weg (0): ein
    Item ohne echtes Gebot geht an den NPC, eine Zutat ohne echtes Angebot hat
    keinen bekannten Preis - beides sagt die Rechnung dann selbst.
    """
    out = dict(entry)
    avg = entry.get("avg", 0) or 0
    bid_too_high, ask_too_low = _flattering_top(entry)
    if bid_too_high:
        bids = buy_levels_from_depth(depth, avg)
        out["buy"], out["buyVol"] = max(bids) if bids else (0, 0)
    if ask_too_low:
        asks = sell_levels_from_depth(depth, avg)
        out["sell"], out["sellVol"] = min(asks) if asks else (0, 0)
    return out


# Kein eigenes Angebot moeglich: kein Buch, nichts produziert, kein Preis. Auch das
# Ergebnis fuer Items, bei denen es nichts zu verhandeln gibt (NPC-Verkauf) - nur
# lesen, `patience_analysis` gibt jedes Mal eine Kopie zurueck.
NO_PATIENCE = {"price": None, "revenue": None, "gold_h": None, "markup": None,
               "waiting_h": None, "per_piece": False, "offers_in_book": None}


def patience_analysis(depth: dict | None, top_bid: float, units_per_hour: float,
                      cost_per_unit: float, side_per_unit: float = 0.0) -> dict:
    """Berechnet Preis, Ertrag und Wartezeit eines eigenen Angebots.

    `side_per_unit` ist der Nebenertrag je Stueck (der rohe Rest beim Auto-Cook),
    derselbe, der in `Gold/h realistisch` steckt. Ohne ihn stand cooked_piranha
    mit Geduld bei 21.000 Gold/h und sofort bei 90.000 - das eigene Angebot sah
    schlechter aus als der Sofortverkauf, obwohl es mehr je Stueck bringt, und mit
    `RANKING_BASIS = "patience"` rutschte jede Auto-Cook-Kette nach hinten.
    """
    if not depth or units_per_hour <= 0:
        return dict(NO_PATIENCE)

    offers = sell_levels_from_depth(depth)
    if offers:
        price = max(min(p for p, _ in offers) - 1, top_bid)
    elif top_bid > 0:
        price = max(top_bid, depth.get(COMPREHENSIVE_AVG_FIELDS["Avg30D"]) or 0)
    else:
        return dict(NO_PATIENCE)
    if price <= 0:
        return dict(NO_PATIENCE)

    # Menge mitgeben: die Marktsteuer greift erst ab 100 Gold Gesamtwert, und
    # angeboten wird eine Stunde Produktion - mindestens aber ein ganzes Stueck.
    # Eine Kette mit 0,03 Stueck je Stunde bietet nie 0,03 Stueck an; mit der
    # Stundenmenge stand bei einem Barren, der 30 Stunden dauert, "1 h Produktion
    # ist in unter 1 h weg".
    lot = max(units_per_hour, 1.0)
    revenue = net_player_price(price, lot)
    daily_volume = depth.get(COMPREHENSIVE_VOLUME_FIELD) or 0
    waiting = lot / daily_volume * 24.0 if daily_volume > 0 else None
    net_bid = net_player_price(top_bid, lot) if top_bid > 0 else 0.0
    return {
        "price": price,
        "revenue": revenue,
        "gold_h": units_per_hour * (revenue + side_per_unit - cost_per_unit),
        "markup": revenue / net_bid - 1.0 if net_bid > 0 else None,
        "waiting_h": waiting,
        "per_piece": units_per_hour < 1.0,
        "offers_in_book": sum(amount for _, amount in offers),
    }


def day_verdict(gold_day: float | None, gold_now: float | None) -> str | None:
    """Laesst sich das Item 24 h lang farmen? "ok", "knapp" oder "nein".

    Gemessen am Anteil, der vom Stundenwert uebrig bleibt, wenn man eine ganze
    Tagesproduktion durchs Buch verkauft (`DAY_TEST_OK`, `DAY_TEST_TIGHT`). Ohne
    Messung oder bei einem Verlust schon in der ersten Stunde gibt es kein Urteil.
    """
    if gold_day is None or gold_now is None or gold_now <= 0:
        return None
    share = gold_day / gold_now
    return "ok" if share >= DAY_TEST_OK else "knapp" if share >= DAY_TEST_TIGHT else "nein"


def day_share(depth: dict | None, units_per_day: float) -> float | None:
    """Wie viel einer Tagesproduktion vom Tageshandel des Items ausmacht (1,0 = alles)."""
    volume = (depth or {}).get(COMPREHENSIVE_VOLUME_FIELD) or 0
    return units_per_day / volume if volume > 0 and units_per_day > 0 else None


# Tag, Woche, Monat - in dieser Reihenfolge, wie sie das Studio anbietet.
AVERAGE_KEYS = ("Avg1D", "Avg7D", "Avg30D")


def gold_at_averages(depth: dict | None, units_per_hour: float, cost_per_hour: float,
                     side_per_hour: float | dict = 0.0) -> dict:
    """Was eine Stunde brächte, wenn man zum 1-, 7- und 30-Tage-Schnitt verkaufte.

    ``{"Avg1D": (Preis, Gold/h), ...}``; ohne Schnitt (kein Handel) ``(None, None)``.
    Dieselbe Rechnung wie fürs Gebot - gleiche Menge, gleiche Kosten, gleiche
    Steuer auf ein Angebot von einer Stunde (mindestens ein Stück), derselbe
    Nebenertrag, solange er eine Zahl ist -, nur der Preis ist ein anderer. Ein **Was-wäre-wenn**: zum
    Schnitt wird nicht sofort verkauft, und wie tief das Buch dort ist, sagt er
    nicht. Er beantwortet die Frage "ist das Gebot gerade ungewöhnlich niedrig".

    `side_per_hour` darf ein ``{Schnitt: Nebenertrag}`` sein: dann zählen die
    Drops der Werkzeuge zu IHREM Schnitt (die Planke zum Planken-Schnitt), nicht
    zum heutigen Gebot (gewünscht am 03.12.2026; `_side_at_averages`).
    """
    out = {}
    lot = max(units_per_hour, 1.0)
    for key in AVERAGE_KEYS:
        price = float((depth or {}).get(COMPREHENSIVE_AVG_FIELDS[key]) or 0)
        side = (side_per_hour.get(key, 0.0) if isinstance(side_per_hour, dict)
                else side_per_hour)
        if price > 0 and units_per_hour > 0:
            out[key] = (price, units_per_hour * net_player_price(price, lot)
                        + side - cost_per_hour)
        else:
            out[key] = (None, None)
    return out


def price_position(reference: float, depth: dict | None) -> tuple[float | None, str]:
    """Position gegen 30-Tage-Schnitt und vorsichtiger 1/7/30-Tage-Trend.

    `reference` muss BRUTTO sein - die Durchschnitte aus der API kennen keine
    Marktsteuer. Wer einen Nettoerlös hineingibt, bekommt bei jedem Item dieselbe
    kuenstliche Abweichung von einem Prozent nach unten und haelt einen Messfehler
    fuer eine Marktlage.
    """
    if not depth or reference <= 0:
        return None, ""
    avg30 = depth.get(COMPREHENSIVE_AVG_FIELDS["Avg30D"]) or 0
    avg7 = depth.get(COMPREHENSIVE_AVG_FIELDS["Avg7D"]) or 0
    avg1 = depth.get(COMPREHENSIVE_AVG_FIELDS["Avg1D"]) or 0
    position = reference / avg30 - 1.0 if avg30 > 0 else None
    trend = ""
    if avg1 > 0 and avg7 > 0 and avg30 > 0:
        if avg1 > avg7 > avg30:
            trend = "steigend"
        elif avg1 < avg7 < avg30:
            trend = "fallend"
        else:
            trend = "seitwaerts"
    return position, trend
