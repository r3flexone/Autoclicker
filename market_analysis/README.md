# Idle Clans – Gold/h Farming-Analyse

Zieht Marktpreise und Rezepte aus der Idle-Clans-API, rechnet für jedes farmbare Item
Gold/h unter Berücksichtigung der Account-Upgrades und exportiert das Ergebnis nach
Excel. Läuft eigenständig – kein Import aus `autoclicker/`, kein Windows nötig.

**Was soll ich jetzt farmen?** In der Bonusansicht des Studios und im ersten Excel-Blatt
steht auf Platz 1 das selbst farmbare Produkt mit dem höchsten gemessenen
Nettoertrag je Stunde. Die Rechnung berücksichtigt die Zeit aller Arbeitsschritte,
die in `config.py` eingestellten Boni, Nebenprodukte, Marktsteuer und Materialkosten.
Sie verkauft die Stundenproduktion in die aktuellen Gebote und nutzt bei Bedarf den NPC.
Das zweite Excel-Blatt „Farmen 24 h“ ordnet die Aktivitäten nach dem mittleren
Nettoertrag je Stunde, wenn du einen ganzen Tag farmst und in dieselben Gebote verkaufst.
Fehlt die Messung, erscheint die Stundenschätzung als „Papier“. Der Tagesrang bleibt leer.

## Im Studio planen

Nach dem ersten neuen Lauf öffnet **Markt → Planen** den vollständigen Vergleich
aller bewertbaren Produkte. Bei älteren Dateien bleiben Bonusansicht und Verlauf
verfügbar. Der Planer liest die Rezepte und verfügbaren Preisstufen des letzten
Laufs aus `output/zusammenfassung.json`. Das Alter steht links unter dem Startknopf.

- Wähle 1 bis 48 Stunden, voreingestellt sind 24. Alle Produkte werden für die gesamte Dauer neu bewertet.
  **Sofort** verkauft zuerst in lohnende Gebote, dann an den NPC. Unverkäuflicher
  Rest bringt 0 Gold. **Mit Geduld** schätzt einen eigenen Angebotspreis.
  **NPC** berücksichtigt ausschließlich den Händler als Käufer.
- Suche nach dem Produkt oder grenze die Liste nach Skill des letzten Schritts,
  höchstem benötigtem Level, Herstellung, Verkaufsweg, Risiko, Datengrundlage,
  Gold/h und Zahl der Schritte ein. Ein Stern merkt das Produkt. Ein Klick auf die
  Zeile zeigt getrennt, was du kaufst (mit dem höchsten Stückpreis, den die
  Menge braucht) und was du selbst machst, dazu XP, Preise und die Boni des Referenzwegs.
- **Die letzten Läufe reden mit** (`usual_gold()`). Bei Sofortverkauf zählt für selbst
  gefarmte Produkte der heutige Wert, höchstens aber der Median der letzten 30 Tage (ab
  drei Messtagen, letzter Lauf je Tag). `yew_log` stand am 29.12.2026 mit 260.238 Gold/h
  auf Platz 2, üblich waren rund 171.000; `titanium_bar` lag an zwölf Tagen immer
  zwischen 235.000 und 238.000. Rechts stehen Üblich, Spanne und Heute.
- Die Liste zeigt zuerst nur, was du **selbst** farmst. „Mit Zukauf“ nennt den Einsatz und
  den Anteil am sichtbaren Angebot der knappsten Zutat; ab der Hälfte steht „Nur einmal
  möglich“ dabei.
- Beim Schmelzen zählt die Kohle ohne Smelting Magic (`SMELTING_MAGIC_SAVES_COAL`, im
  Studio unter „Kontoboni“), solange der Verbrauch nicht gemessen ist (s. Offene Punkte).
- Pro Zutat vergleicht der Planer den kompletten Zukauf mit den möglichen
  Rezepten. Er berücksichtigt die verfügbare Menge je Preisstufe ohne Nachschub;
  dafür holt jeder Lauf auch die Orderbücher aller kaufbaren Zutaten.
  Ohne vollständiges Buch dienen die verfügbaren Spitzenpreise und Mengen als
  Schätzung. Stückzahlen sind Erwartungswerte. Gemischter Zukauf und Eigenbau
  derselben einzelnen Zutat werden nicht optimiert. Bei mehr als 4.096 Wegen pro
  Produkt weist das Studio auf die begrenzte Suche hin. Jeder Listeneintrag
  beschreibt einen eigenen Plan mit dem gesamten Zeitbudget.
- **Vergleich** zeigt für bis zu zwei Produkte den letzten Lauf pro Tag bzw.
  archivierte Tagesmittel aus `market_history.sqlite`. Die Messwerte beziehen
  sich auf die damaligen Läufe. Rang und Mengen sind nur für Detailtage verfügbar.
- Unter **Ritual Power** steht rechts jedes Ritual einmal, mit der Anzahl daneben.
  Mehrere Rituale lassen sich kombinieren, bereits vorhandene RP gehen ab. Der Einkaufsplan teilt sich die Sofortangebote
  aller berücksichtigten Opfergaben. Die Liste lässt sich abhaken und kopieren.

Das Studio speichert Filter, Favoriten und Kontoboni in `output/studio.json`.
Die Kontoboni ändern erst den nächsten im Studio gestarteten Lauf. Leere
Felder und die Auswahl „Standard“ übernehmen die Werte aus `config.py`.
Die Konsole verwendet weiterhin die Konfiguration aus der Datei.

```bash
pip install -r market_analysis/requirements.txt
python market_analysis/analysis.py
```

`matplotlib` ist optional (nur für den Chart). Alles Generierte landet in
`market_analysis/output/` und ist gitignored.

## Item-Katalog

Der Lauf erzeugt zusätzlich `output/catalog.json` aus demselben
`Configuration/game-data`-Abruf, der die Rezepte liefert. Die Datei enthält
auch nicht handelbare Items, ihre Kategorien und Grundwerte sowie die
Gegnernamen. Aktuelle Verkaufspreise stehen weiterhin in `marktwert.json`.
Eine leere Item-Liste oder ein Schreibfehler lässt die letzte gültige Datei
stehen. Das Studio meldet die Aktualisierung oder den Fehler im Markt-Reiter.

## Die Module

| Datei | Zweck |
|---|---|
| `analysis.py` | Hauptlauf: API → Rechnung → Excel + Chart |
| `item_catalog.py` | Erstellt den Item- und Gegnerkatalog aus den Spieldaten des Laufs |
| `planner.py` | Vergleicht Produktionswege, liest Tageswerte aus der Historie und kombiniert Ritual-Einkäufe ohne Netzabruf |
| `run.py` | Startet den Lauf für das Studio und sperrt parallele Analysen aus Studio und Konsole |
| `pricing.py` | Verkaufsweg, Zutatenpreise, Ketten, Verlässlichkeit – die rechnende Schicht – und die Marktwert-Datei für den Autoclicker (`export_market_values`) |
| `recipes.py` | Reine, separat getestete Rezept-Normalisierung |
| `activities.py` | Bezeichnungen und Anzahl der Tätigkeiten aus den aufgelösten Rezeptketten |
| `orderbook.py` | Reine Orderbuch-, Geduld- und Trendberechnungen |
| `ritual.py` | Ritual Power: RP je geopfertem Item, RP pro Gold und der billigste Einkauf je Ritual |
| `history.py` | Laufhistorie in SQLite: was das Überschreiben der Excel-Datei verliert |
| `verify.py` | Einzelne Items nachrechnen: jeder Zwischenschritt, dazu eine Ingame-Checkliste |
| `apicheck.py` | Prüft, ob die API noch die erwarteten Felder liefert |
| `extended_json.py` | Übersetzt das Mongo-Shell-JSON der Game-Data (`ObjectId(…)`, `NumberLong(…)`) in echtes JSON – und meldet, was es nicht kennt, statt abzubrechen |

`config.py` enthält alles Einstellbare – Skills, Upgrades, Schwellenwerte. Die anderen
Dateien musst du normalerweise nicht anfassen.

**Warum `pricing.py` und `history.py` eigene Module sind:** dort stehen die
Entscheidungen, an denen der ganze Lauf hängt – an wen wird verkauft, was kostet eine
Zutat, was kostet eine Kette. Solange sie in `analysis.py` zwischen DataFrames und
Excel-Formatierung lagen, waren sie nur mit pandas prüfbar. Beide Module
kommen ohne pandas, Excel und Netz aus und stehen deshalb in `test_market_analysis.py`.
Dasselbe gilt für das Schreiben von `marktwert.json`: `export_market_values` lag in
`analysis.py`, brauchte pandas aber nie – und sein Test hing deshalb an pandas und lief
in der schlanken Testumgebung nicht. Die volle CI-Variante installiert auch die
Analysepakete und prüft die Stundenrechnung, die Rangfolge und den Export.

```bash
python market_analysis/verify.py oak titanium_bar tuna   # beliebige Rezeptnamen
python market_analysis/apicheck.py                       # nach Game-Updates
```

## Die Excel-Sheets

| Sheet | Bedeutung |
|---|---|
| **Zusammenfassung** | Alle selbst farmbaren Kandidaten nach Netto-Gold/h für eine Stunde. Messungen stehen vor Schätzungen. |
| **Farmen 24 h** | Dieselben Kandidaten nach dem mittleren Netto-Gold/h über 24 Stunden. Aktivitäten mit fehlendem Tageswert stehen am Ende ohne Platz. |
| **Verlauf** | Die besten `SUMMARY_TOP_N` (15) der Stundenrangliste je Lauf, für die letzten `SUMMARY_HISTORY_RUNS` (30) Läufe. Der neueste steht oben. |
| **Empfehlung** | Vergleich aller Kandidaten mit Verkaufsweg, Zukauf und Verlässlichkeit. Die Sortierung berücksichtigt auch die eingestellte Verkaufsstrategie. |
| **Begruendung** | Erlös beim Verkauf einer Stunde Produktion durch die echten Kaufgebote, dazu Preisvergleiche und 24-h-Rechnung |
| **Ritual_Power** | Welches Item gibt am meisten Ritual Power für das wenigste Gold – sofort gekauft, dazu per Kaufgebot |
| **Ritual_Einkauf** | Je Ritual der billigste Sofortkauf: welche Items, wie viele, bis zu welchem Preis |
| **Ketten** | Zeit, Produktion, Nebenprodukte und nötiger Zukauf je Herstellungskette |
| **Realistisch_Farmbar** | Nur Ketten mit `FullySelfSufficient` – keine Zutat muss gekauft werden |
| **Nach_Skill_Level** | Verkaufbare Items sortiert nach Skill und Level |
| **Rohdaten** | Jedes Rezept einzeln, Zutaten zum Ask-Preis gekauft. Ungefiltert |
| **Preis_Sensitivitaet** | Gold/h über die 10 aktuellen Orderbook-Preispunkte je Item, plus NPC-Vergleichswert |

Der Link oberhalb jeder Rangliste wechselt den Zeitraum. Für eine einzige
Tätigkeit im Spielfenster wähle im Spaltenfilter **Farm-Schritte** den Wert
**1**. Beim Angeln zählt Auto-Cook zum selben Schritt. Wo es mehr bringt, den rohen
Rest selbst zu kochen, steht das Kochen als zweiter Schritt da. Bei Titanbarren zeigt die
Spalte **Farmaktivität** Titanerz abbauen → Kohle abbauen → Titanbarren schmelzen.
Der Marktstand steht in der Titelzeile. Die **+**-Zeichen über den Spalten öffnen
Preisvergleiche, Bonuswerte und technische Angaben. „Absatz über 24 h“ bewertet
den Verkauf in die Gebote dieses Marktstands.

### Empfehlung lesen

| Spalte | Bedeutung |
|---|---|
| `Rang` | Platz in der Reihenfolge; die Begründung trägt dieselbe Nummer |
| `Item`, `Skills` | das Endprodukt und die Skills seiner Kette |
| `Gold/h realistisch` | **Sortierspalte:** eine Stunde Produktion durchs echte Orderbuch verkauft; bei Items ohne Messung der Papier-Wert |
| `Gold/h Quelle` | `Orderbuch` (gemessen, gelb) oder `Papier` (nicht gemessen, grau und kursiv) |
| `Gold/h gewichtet` | Sortierwert der Empfehlung aus dem gewählten Verkaufsweg und seiner Verlässlichkeit. Ohne Messung zählt der Papierwert. |
| `Gold/h` | der echte Ertrag pro Stunde, alles selbst gefarmt |
| `Trank-Bonus/h` | was Potion of Trickery beim Sammeln dazubrächte – nicht im Rang (s. „Geklärte Abweichungen") |
| `Gold/h ohne Ausrüstung` | der Standard: dieselbe Kette ohne Ausrüstung, die Zeit spart (Kleidung, Schmuck, Werkzeug). Clan-Bonus, Handschuhe und Perks bleiben. Papier-Wert, nicht gemessen, nicht im Rang |
| `Verlässlichkeit` | 1,0 = planbar farmbar, kleiner = Nachschub nur zufällig oder ein Teil des Erlöses geht an den Zukauf |
| `Gold/h (ungünstigster Fall)` | wie `Gold/h`, aber mit dem schlechteren Fall der Smelting-Magic-Reichweite (s. „Offene Punkte") |
| `Hinweis` | warum abgewertet wurde |
| `Sek pro Stück`, `Stück/h` | wie lange ein Stück von Grund auf dauert, und wie viele daraus pro Stunde werden |
| `Gold pro Stück` | Gewinn je Stück nach Materialkosten |
| `Verkauf an` | Spieler oder NPC-Vendor – der bessere der beiden Wege |
| `Erlös pro Stück` | was wirklich ankommt, beim Player Shop **nach** 1 % Marktsteuer |
| `Spieler-Gebot (brutto)` / `NPC-Preis` | beide Wege nebeneinander, leer wenn nicht möglich |
| `Vorteil` | wie deutlich der gewählte Weg besser ist |
| `Alles selbst farmbar` | `False` heisst: eine Zutat muss gekauft werden |
| `Warnung` | knapper Absatz, breiter Spread, untypischer Preis |

#### Verlässlichkeit

Manche Ketten rechnen sich auf dem Papier hervorragend, lassen sich aber nicht auf Zuruf
farmen. Papaya ist das Musterbeispiel: die Samen fallen nur als Zufallsdrop an, du kannst
also nicht einfach „eine Stunde Papaya machen".

`SKILL_RELIABILITY` in `config.py` dämpft solche Skills:

```python
SKILL_RELIABILITY = {
    "Farming": (0.5, "Samen nur als Zufallsdrop"),
}
```

**Zukauf ist der zweite Grund**, und dafür gibt es keinen Schalter, weil der Faktor
gerechnet wird: Muss eine Zutat gekauft werden, ist er der Anteil des Erlöses, der nach
dem Einkauf bleibt (`purchase_buffer` in `pricing.py`). Dieselbe Zahl sagt, um wie viel
der Verkaufspreis fallen darf, bevor die Kette nichts mehr bringt – eine Kette ohne
Zukauf verliert mit dem Preis, wird aber nie negativ.
Bei einer Messung zählt der Erlös der gewählten Verkaufsart einschließlich
Nebenprodukten. So kann sich ein eigenes Angebot mit Geduld auch dann lohnen,
wenn das Sofortgebot den Einkauf nicht deckt.

> Gefunden am 11.10.2026: `otherworldly_bar` stand mit 1,17 Mio. Gold/h auf Platz 1,
> mehr als dreimal so viel wie Platz 2. Dahinter: rund 114 Mio. Zukauf je Barren,
> 30 Stunden je Stück, neun Gebote im ganzen Buch – 77 % des Erlöses gingen an den
> Einkauf. Das Gebot fiel zwischen zwei Läufen um 11 %, eine Woche später lag das
> beste bei 20 statt 151 Mio., und die Kette rechnete −2,9 Mio. Gold/h. Mit dem
> Faktor 0,23 steht sie im selben Lauf auf Platz 6, die Astronomical-Teile rutschen
> von 7–29 auf 27–56.

Das wirkt **ausschliesslich auf die Rangfolge der Empfehlung**. `Gold/h` bleibt der echte
Wert, und Ketten, Rohdaten, Begründung und der Chart bleiben unverändert – dort willst du
ja die ungeschönte Zahl sehen. Es zählt der schwächste Grund (Minimum, nicht Produkt):
zwei zufallsabhängige Skills machen eine Kette nicht doppelt so unplanbar, und Farming
mit etwas Zukauf ist so unplanbar wie das Schwächere von beiden. **Ein Verlust wird nicht
gewichtet** – mit dem Faktor mal genommen stünde eine verlustreiche Kette mit Zukauf
(Faktor 0) über jedem anderen Verlust.

Die Konsole druckt dieselbe Farmrangliste wie das erste Excel-Blatt und die Bonusansicht.
Die Gewichtung für Verlässlichkeit und die konfigurierbare Geduldsstrategie stehen
im separaten Blatt „Empfehlung“.

### Preis-Sensitivität und Chart

`output/price_sensitivity_chart.png` zeigt für die Top-N-Items den Gold/h-Verlauf über
die zehn aktuellen Orderbook-Preispunkte – links die fünf Kaufgebote, rechts die fünf
Verkaufsangebote. Alles netto: Materialkosten und die 1 % Marktsteuer sind abgezogen.

**Rote Punkte** markieren Preisstufen, auf denen der NPC-Vendor mindestens genauso viel
bringt – dort lohnt der Player Shop nicht mehr. Verglichen wird gegen `NPC_Gold_h`,
also den NPC-Erlös desselben Items bei gleichem Zeitaufwand. Items ohne NPC-Verkauf
haben keine roten Punkte.

### Begründung lesen

Die Gold/h-Werte aller anderen Sheets unterstellen, dass du beliebig viel zum **besten**
Gebot los wirst. Das stimmt nur, solange dort genug Volumen liegt. Dieses Sheet verkauft
eine Stunde Produktion tatsächlich durchs Orderbuch.

| Spalte | Bedeutung |
|---|---|
| `Bestes Gebot (brutto)` / `Menge am besten Gebot` | oberste Stufe im Player Shop |
| `Deckt Stunden` | wie lange deine Produktion auf dieser Stufe Platz hat |
| `Schnitt bei 1h Produktion (netto)` | Durchschnittspreis, wenn du eine Stunde Ertrag ins Buch verkaufst – mindestens ein ganzes Stück: eine Kette mit 0,03 Stück je Stunde bietet nie 0,03 Stück an. Bei mehr als einer Stunde je Stück ohne das beste Gebot (s. u.) |
| `Preisverlust` | wie weit das unter dem Listenpreis liegt |
| `Gold/h realistisch` | Gold/h mit diesem Schnitt statt mit dem Top-Gebot |
| `NPC besser` | der Vendor zahlt mehr als der Schnitt |
| `Kaufgebote (Stufen)` | die obersten fünf Stufen als Text |
| `Bewertung` | ein Satz Klartext, warum das Item taugt oder nicht |

Deckt das Top-Gebot mehrere Stunden, kannst du sofort verkaufen. Ist es nach Minuten
leer, rutschst du auf die nächste Stufe – dann steht die Wahrheit in `Gold/h realistisch`.

**Braucht ein Stück länger als eine Stunde, zählt das beste Gebot nicht**
(`bids_for_measurement` in `orderbook.py`). Bis das Stück fertig ist, ist die
Momentaufnahme Stunden oder Tage alt, und ein einzelner Bieter kann sein Gebot längst
zurückgezogen haben. Gerechnet wird deshalb mit dem, was bleibt, wenn er weg ist;
`Bestes Gebot (brutto)` und `Kaufgebote (Stufen)` zeigen weiter das Buch, wie es ist, und die
Bewertung sagt, warum anders gerechnet wurde. Bleibt kein Gebot übrig, geht das Stück an
den NPC wie bei jedem leeren Buch.

> Gefunden am 11.10.2026: `otherworldly_shield` (130 h je Stück, rund 430 Mio. Zukauf)
> stand auf Platz 2 – getragen von genau einem Gebot zu 600 Mio., das nächste lag bei
> 111 Mio. In einem tiefen Buch ändert die Regel fast nichts (Oak: 92 g, darunter 91 g).
> Sie hilft nicht gegen einen Preissturz bei vielen eng beieinander liegenden Geboten:
> `otherworldly_bar` hatte am 04.10. neun davon (151/150/150 Mio.), und eine Woche später
> lag das beste bei 20 Mio.
Weicht das Orderbuch stark vom Listenpreis ab, sagt die Bewertung das dazu: Bulk-Endpoint
und Orderbuch sind zwei Momentaufnahmen.

Standardmäßig misst die Analyse alle auf dem Papier rentablen Kandidaten
(`REASON_CANDIDATES = 0`). Mit `RANKING_BASIS = "patience"` prüft sie auch
Ketten mit einem Sofortverlust und handelbare Produkte ohne Gebot, wenn es ein
Verkaufsangebot gibt. Ist das beste Gebot nach wenigen Stücken aufgebraucht,
kann ein zunächst niedriger platziertes Farmziel gewinnen. Abgerufen wird
im Takt (`ORDERBOOK_REQUEST_INTERVAL_S`, 1,5 s), ein voller Lauf dauert so gut sechs
Minuten und lässt vom API-Limit etwas für das Spiel übrig. Ein positiver
Wert für `REASON_CANDIDATES` begrenzt die Anzahl. `SHOW_REASON_ANALYSIS = False`
liefert eine ausdrücklich als Papier gekennzeichnete Rangliste.

**`Gold/h realistisch` ist in der Empfehlung bei jeder Zeile gefüllt.** Bei den gemessenen
steht die Messung (gelb), bei allen anderen der Papier-Wert (grau, kursiv), und die Spalte
`Gold/h Quelle` sagt, welches von beiden. Hier stand einmal „leer bei allem Ungemessenen –
eine Zahl dort wäre eine Behauptung, die niemand geprüft hat": das ergab zehn Zahlen und
184 leere Zellen, weil dazu noch die Begründung auf `REASON_TOP_N = 10` gekürzt wurde und
die Empfehlung ihre Zahl aus der gekürzten Liste zog. Jede Messung bleibt jetzt, und der
Rest ist als Papier gekennzeichnet statt weggelassen.

**Auch der Nebenertrag geht durchs Buch.** Beim Auto-Cook fällt zu jedem gekochten Fisch
ein roher an, und der stand lange zum Papier-Wert in der Messung. Am 04.10.2026 kam
`cooked_piranha` so auf Platz 5 (278.964 Gold/h), und 92 % davon waren der rohe Rest zu
134 g – am Gebot lagen 321 Stück, die Stunde liefert 1.943, darunter stehen 16 g. Durchs
Buch sind es 68.971 statt 257.800 Gold/h. Die Kette sagt dafür, welches Nebenprodukt in
welcher Menge anfällt (Spalte `Nebenprodukte` im Ketten-Sheet); fehlt eines seiner
Bücher, gibt es für das Item keine Messung.

**Verkauft wird nur in Gebote, die mehr bringen als der NPC.** Wer an den Vendor
unbegrenzt für 6 g verkaufen kann, verkauft nicht ins Gebot zu 5 g. Die Messung lief
früher in jedes Gebot hinein und schickte erst den Rest an den NPC.

### Steuer

Der Player Shop zieht **1 % vom Verkaufserlös** ab, aber **erst ab 100 Gold
Gesamtwert** eines Angebots; der NPC-Vendor nie. Beides ist überall eingerechnet: im
Gold/h, in den Ø-Preis-Spalten, in der Preis-Sensitivität und beim Durchrechnen des
Orderbuchs. Materialkosten bleiben unberührt – Kaufangebote sind steuerfrei.

**Die Untergrenze hängt an der Menge, nicht am Stückpreis.** `net_player_price(preis,
menge)` bekommt deshalb die Stückzahl mit – typisch eine Stunde Produktion, denn das
ist die Menge, die man am Stück anbietet. Ein einzelner Eichenstamm zu 76 g ist
steuerfrei, dieselben 76 g mal 500 Stück in einem Angebot nicht. Vorher wurde die
Grenze schlicht ignoriert („ein Stundenertrag liegt immer darüber"), und damit verlor
jedes billige Item bei jedem Vergleich 1 %, die es im Spiel nie zahlt.

**Netto wird nur mit Netto verglichen und Brutto nur mit Brutto.** Spalten mit
`(brutto)` zeigen den Preis wie im Spiel, alles andere ist der Nettoerlös. Der
Vergleich Spieler gegen NPC läuft netto gegen netto, sonst wäre er zugunsten des Player
Shops verzerrt. Umgekehrt sind die 1-/7-/30-Tage-Durchschnitte aus der API **Brutto**
– `price_position()` bekommt deshalb den Bruttopreis. Mit dem Nettoerlös gefüttert
meldete es bei jedem Item dieselben −1 %, also einen Messfehler, der wie eine Marktlage
aussieht.

Satz und Untergrenze änderbar über `PLAYER_MARKET_TAX` und
`PLAYER_MARKET_TAX_MIN_TOTAL` in `config.py`.

**Rohdaten vs. Ketten:** Rohdaten kauft Zutaten am Markt, Ketten farmt sie selbst. Für
`titanium_bar` heisst das: Rohdaten zieht 3 Erz + 9 Kohle vom Umsatz ab, Ketten rechnet
stattdessen die Minenzeit dazu. Beim echten Farmen zählt die Kette.

**Rohdaten filtert nichts weg.** Fällt ein Item aus den anderen Sheets, steht der Grund
im Klartext in `AusschlussGrund`, die Zeile ist orange markiert, das verantwortliche
Feld rot.

**`InKetten` heisst nur „verkaufbar".** Ein Item kann `InKetten=True` haben und trotzdem
im Ketten-Tab fehlen – nämlich wenn ein anderes, schnelleres Rezept desselben Items den
Platz belegt (pro ItemId kennt die Kettenanalyse nur einen Weg).

**Best/Worst-Case (`_Worst`-Spalten):** betrifft nur die Reichweite von Smelting Magic,
siehe unten. Wo Best = Worst, ist nichts unklar.

## Ritual Power: RP pro Gold

Rituale (Skill Invocation) verbrauchen Ritual Power, und die gibt es fürs Opfern von
Items. Die Spiel-API nennt keinen RP-Wert je Item, aber die Kurve
(`RitualPowerCurveSettings`) und je Item, ob es sich opfern lässt und mit welchem
Faktor (`InvocationData`). `ritual.py` rechnet daraus:

```
Faktor = 0,3 + 0,7 × (Grundwert / 1000) ^ −0,368      begrenzt auf 0,3 … 2,5
RP     = Grundwert × Faktor × 0,75 × Modifier         abgerundet, je Stück
```

Alle Zahlen kommen bei jedem Lauf aus der API. Geprüft ist die Form an den drei
Beispielen der Patchnotes vom 24.03.2026 (6 → 15, 105 → 199, 15.600 → 8.653; damals
noch ohne die 0,75) und am Tooltip im Spiel (Enchanted Robe, Grundwert 95 → **139 RP**,
09.12.2026). Nicht handelbare Items geben laut Wiki das Fünffache; ohne Marktpreis
stehen sie nicht in der Liste.

**Der Standard ist, was gerade wirklich zu kaufen ist.** *Sofort* kauft die Angebote von
unten durchs Buch, bis das kleinste Ritual (20.000 RP) bezahlt ist; das beste Angebot
allein täuscht, davon liegen oft nur ein paar Stück da. Danach ist die Liste sortiert.

**Das Kaufgebot ist der Zusatz**: billiger, aber man wartet auf Verkäufer. Gerechnet wird
mit dem Gebot, das vorne steht – 1 g über dem besten, mindestens der Tagesschnitt. Der
Schnitt allein war zu schön: `green_leather_trousers` standen am 09.12.2026 bei 111 g,
und vor einem Gebot zu 111 g warteten schon 32.000 Stück bei 1.000 verkauften am Tag.
Gezeigt wird ein Kaufgebot erst, wenn am Tag Items für `RITUAL_MIN_DAY_POWER` (100.000)
RP umgesetzt wurden – `bronze_platebody` stand bei 5,6 RP pro Gold, getragen von 66 Stück.

**NPC zahlt** steht dabei, weil ein Preis darunter auffällt: wer zu 113 g kauft, was der
NPC für 250 g nimmt, verdient auch ohne Ritual daran. Verkauft wird trotzdem zu dem Preis
(die `green_leather_trousers` lagen auch im 30-Tage-Schnitt bei 131 g).

**Selbst farmen** (nur im Studio, Ritual Power → „Selbst farmen") beantwortet, was sich für RP
zu farmen lohnt. Zwei Wege stehen nebeneinander, beide in RP je Stunde und mit ihren Schritten:
**direkt** (farmen, samt Nebenprodukten opfern) oder **über den Markt** (farmen, sofort verkaufen,
vom Erlös Opfergaben aus den geprüften Angeboten kaufen, höchstens drei verschiedene
(`MAX_OFFERINGS`), opfern). Zum Farmen
selbst wird nie etwas gekauft. „Auf beiden Wegen gut" ist das Item mit dem höchsten schwächeren
Anteil am jeweils Besten. Am 26.12.2026 brachte
`cooked_carp` verkauft rund 326.000 RP/h, `magical_log` geopfert 172.000.
Die RP-Werte aller Items (`ritual.power`) schreibt erst ein Lauf ab diesem Datum.

**Ritual_Einkauf** minimiert die Goldkosten für das jeweilige Ritual über alle
geprüften Angebote. Dabei zählen nur ganze Stücke und die tatsächlich angebotenen
Mengen. Reichen die Angebote nicht, steht dort kein Preis.

Angesehen werden die Bücher der `RITUAL_CANDIDATES` (40) billigsten Items je Weg. Was
davon nicht ohnehin schon für die Farm-Rechnung geholt wurde, kostet je Item einen
Abruf. `SHOW_RITUAL_POWER = False` lässt den Teil weg. In der Historie steht Ritual
Power nicht.

## Ingame verifiziert

Speed-Formel, per Anzeige im Skill-Panel gegengeprüft – Clan- und Equipment-Boost wirken
**multiplikativ**, nicht additiv:

| Aktion | Basiszeit | gerechnet | additiv wäre | ingame |
|---|---|---|---|---|
| oak | 6,0 s | 2,223 s | 2,040 s | **2,2 s** |
| coal_ore | 7,5 s | 2,779 s | 2,550 s | **2,8 s** |
| titanium_ore | 35,0 s | 12,967 s | 11,900 s | **13 s** |
| titanium_bar | 30,0 s | 13,500 s | *(gleich)* | **13,5 s** |

Weiter bestätigt:

- **`BaseTime` kommt in Millisekunden** (Median 12000 = 12 s/Aktion)
- **1 % Marktsteuer** auf Verkaufsangebote ab 100 Gold Gesamtwert im Player Shop;
  Kaufangebote und der NPC-Vendor sind steuerfrei
- **NPC-Verkaufsboost 1,155x** – „An offer they can't refuse" (+10 %) × Potion of
  negotiation (+5 %), laut Wiki exakt dieser Wert
- **Gatherers +5 %** auf Gathering-Skills, **Clan house + House = 55 %** XP (neues Clanhaus:
  30 statt 25 %, 25.12.2026)
- **XP-Faktor 1,55** für Mining und Smithing (titanium_bar 93.013 XP/h bei 266,7 Barren;
  vor dem neuen Clanhaus 1,50, damals auf die Kommastelle geprüft)
- **Equipment: 55 % Grundausrüstung, +6 % durch das Werkzeug des aktiven Skills.** Die
  Loadouts wechseln automatisch mit der Tätigkeit, deshalb zählt `has_tool`
  (= Werkzeug vorhanden) und nicht der Momentanwert im Boosts-Screen – der kann immer
  nur einen Skill auf 61 % zeigen.

### Per Wiki gegengeprüft (Juli 2026)

Abgleich der Config gegen das offizielle Wiki – alles unten **stimmt mit dem Code überein**:

| Wert | Config | Wiki |
|---|---|---|
| Gatherers | `CLAN_GATHERERS_SPEED_BOOST = 0.05` | +5 % Speed auf alle Gathering-Skills |
| NPC-Boost | `1.10 × 1.05 = 1.155` | „An offer they can't refuse" +10 %, Potion of negotiation +5 % |
| Marktsteuer | `PLAYER_MARKET_TAX = 0.01`, nur beim Verkauf | 1 % ab 100 Gold, Kaufangebote steuerfrei |
| Skilling-Handschuhe | `GLOVES_DOUBLE_CHANCE = 0.05`, multiplikativ zum `yield_multiplier` | 5 % doppelte Beute, **stapelt auf** Fisherman/Lumberjack; gibt **keine** XP |
| Smelting Magic | `SMELTING_MAGIC_SAVE = 0.30` (höchster Tier) | 10–30 % je Tier, Tiers stapeln **nicht**, neuester überschreibt |
| Astronomical ore | `SMELTING_MAGIC_EXCLUDED_ITEM_NAMES` | vom Perk ausgenommen |
| Fisherman/Lumberjack | XP wird **nicht** mit `yield_factor` multipliziert | „XP is only given for ONE fish/log" |

**Nicht per Wiki belegbar** (Seiten liefern 403, Werte sind account-/tierabhängig): die
Tier-Prozente von The fisherman / The lumberjack / Power forager (Config nimmt
100 %/100 %/50 %) sowie `AUTO_COOK_CHANCE`.

### Material-Ersparnisse (Stand 18.08.2026)

Drei Upgrades sparen Material, und **jedes ist ein eigener Schalter** – wer Trickery
hat, hat deshalb noch lange kein Seed Storage. Ein gemeinsamer „Materialkosten"-Prozent
wäre kürzer und liesse sich für den eigenen Account nicht mehr richtig einstellen.

| Upgrade | Schalter | spart | wirkt auf |
|---|---|---|---|
| Farming trickery (Konto-Upgrade) | `FARMING_TRICKERY_ACTIVE` | 50 % | Saatgut beim Farming – stand bis 02.12.2026 als „Potion of Trickery 25 %“ falsch da |
| Plank bargain | `PLANK_BARGAIN_SAVE` | 100 % | Gold in allen Carpentry-Rezepten |
| Delicate manufacturing | `DELICATE_MANUFACTURING_SAVE` | 20 % | magical, enchanted und cursed flax in Crafting-Rezepten (`DELICATE_MANUFACTURING_FLAX`, Spieltext 12.12.2026); Astronomical, Mystical Plume und Otherworldly zahlen voll |
| Potion of Trickery | `TRICKERY_GOLD_IN_GOLD_H` (aus) | 25 % Chance | Verkaufspreis (Grundwert) obendrauf beim Sammeln – immer als `Trank-Bonus/h` sichtbar |
| Seed Storage | `SEED_STORAGE_ACTIVE` | 10 % | Saatgut beim Farming |
| Material Storage (intern Ore Storage) | `ORE_STORAGE_ACTIVE` | 10 % | Erz-Zeilen der `*_bar`-Rezepte **und** die Stämme beim Planken-Schneiden (Carpentry-Block `planks`); Gold, Barren und Planken nie |
| Smelting Magic | `SMELTING_MAGIC_ACTIVE` | 30 % | Erz-Zeile der `*_bar`-Rezepte |

**Was die Lager einbringen, steht als eigene Zahl da** (`Lager-Bonus/h` in Empfehlung,
Zusammenfassung und Historie, `storage` in der JSON): jede Kette wird ein zweites Mal ohne
Seed und Material Storage gerechnet (`without_storage`), die Differenz ist der Bonus. Er
steckt im Gold/h und damit im Rang – anders als der Trank sind die Lager fest gebaut.
Selbst gefarmt heisst er weniger Sammelzeit je Stück (titanium_bar: 51,8 statt 56,1 s).

**Seit dem 02.12.2026 sind Seed und Material Storage eingeschaltet** – alle
Lager-Upgrades sind gebaut. Die übrigen Lager sind geprüft (Spieltexte, 02.12.2026) und
ändern kein Gold/h: Food (Essen heilt 10 % mehr), Ammunition (+5 % Bogenschaden) und Key
(10 % Schlüssel behalten) wirken nur im Kampf, Potion (Tränke halten 10 % länger) trifft
keine Rezept-Kosten. „Seed Storage“ heisst im Spiel **Farming storage**.

**Kombiniert wird multiplikativ** (`saving_factor`): zwei Upgrades, die je 10 % sparen,
sparen zusammen 19 %, nicht 20 % – jedes greift auf das, was nach dem vorigen noch
übrig ist. Dieselbe Regel wie bei Clan- und Equipment-Boost auf der Zeitseite, und dort
per Stoppuhr bestätigt.

- Trickery + Seed Storage → **0,675** der Samen (`FARMING_COST_MULTIPLIER`)
- Smelting Magic + Ore Storage → **0,63** des Erzes (`SMITHING_SMELTING_COST_MULTIPLIER`)

**Wo Smelting Magic nicht greift, greift das Lager trotzdem.** Astronomical ore ist vom
Perk ausgenommen, und im Worst Case wirkt er womöglich nur auf die erste Kostenzeile –
Ore Storage ist ein eigenes Upgrade und hört dort nicht auf zu wirken
(`ORE_STORAGE_COST_MULTIPLIER`, siehe `cost_factor` in `recipes.py`).

### „Better fisherman" / „Better lumberjack"

Diese Perks geben **25 % XP für die zusätzlich erbeutete Ware** zurück – genau die XP, die
Fisherman/Lumberjack sonst unterschlagen. Schalter: `extra_yield_xp=True` beim jeweiligen
Skill in `SKILLS`, Anteil über `EXTRA_YIELD_XP_SHARE`.

Ein eigener Kauf – wer The fisherman hat, hat nicht zwangsläufig auch Better
fisherman. **In diesem Account sind beide an** (Fishing, Woodcutting): das Spiel zeigt
das +25 % am 02.12.2026 in den Detailfenstern von oak und sea_serpent. Der Zuschlag hängt am `yield_multiplier`, nicht an den
Handschuhen (der Perk ist laut Wiki an The fisherman/The lumberjack gekoppelt):

| Skill | `yield_multiplier` | XP-Faktor mit Schalter |
|---|---|---|
| Fishing, Woodcutting | 2,0 | ×1,25 |
| Foraging | 1,5 | ×1,125 |

Betrifft **nur die XP-Spalten, nicht Gold/h.**

### Wonach die Empfehlung sortiert ist

Nicht nach dem gerechneten Gold/h, sondern nach **`Gold/h realistisch`**: eine Stunde
Produktion wird durch das echte Orderbuch verkauft, Marktsteuer abgezogen, der Rest an den
NPC. Sortiert wird über die eine Zahl, die im Blatt steht – Messung, wo gemessen wurde,
sonst der Papier-Wert –, jeweils mit der `Verlässlichkeit` (Zufallsdrop, Zukauf): ein
Papaya-Feld mit tiefem Buch steht trotzdem nicht über planbar farmbaren Stämmen, und eine
Kette, die vor allem Zukauf weiterreicht, nicht über einer ohne. „Gemessene zuerst"
stand hier früher, und das stellte ein Item, das die Messung auf 50k drückte, über
ungemessene mit 200k – eine Reihenfolge, die man dem Blatt nicht ansieht.

Das gilt für `RANKING_BASIS = "instant"` (Standard). Bei `"patience"` folgt die Reihenfolge
stattdessen `Gold/h mit Geduld` aus der Begründung – wo es fehlt (NPC-Verkauf: nichts zu
verhandeln), der Sofort-Zahl, bei Ungemessenen weiter dem Papier-Wert – und das in
Empfehlung **und** Begründung. Die gelb markierte Spalte `Gold/h realistisch` zeigt auch
dann die Sofort-Zahl; nur die Reihenfolge ändert sich.

Der Unterschied ist keine Kosmetik – das gerechnete Gold/h unterstellt, dass du beliebig
viel zum besten Gebot los wirst:

| | Papier | realistisch | Buch |
|---|---|---|---|
| dünnes Top-Gebot | 1.000.000 | **332.145** | nach 3 min leer |
| tiefes Buch | 700.000 | **699.930** | trägt 5 h |

Vorher wurde `Gold/h realistisch` erst **nach** der Rangfolge für die schon feststehende
Top-10 berechnet und konnte die Reihenfolge gar nicht mehr beeinflussen.

Items ohne Messung stehen mit ihrem Papier-Wert da, grau und in `Gold/h Quelle` als
`Papier` gekennzeichnet (s. „Begründung lesen").

**Gemessen wird mit der ungerundeten Stückzahl der Kette**, wie die Kosten daneben. Die
Messung las einmal die Spalte `Stück/h` der Empfehlung, und die ist für die Anzeige
gerundet: `astronomical_platebody` (0,065 Stk/h) wurde mit 0,1 verkauft und stand mit
414.248 statt 212.645 Gold/h auf Platz 1, `otherworldly_bar` (0,034 Stk/h) mit 0,0 – er
verkaufte nichts, zahlte die vollen Zutaten und stand bei −3,9 Mio. Die Anzeige zeigt
unter 10 Stück/h drei gültige Ziffern statt `0,0`.

### Was du verlangen kannst, wenn du warten kannst

Der Rest der Analyse rechnet mit dem **Sofortverkauf** ins beste Gebot. Wer das Gold nicht
sofort braucht, stellt stattdessen ein eigenes Angebot ein und bekommt die Spanne zwischen
Gebot und Angebot:

| Spalte | Bedeutung |
|---|---|
| `Ansetzbarer Preis` | tiefstes fremdes Angebot −1 (unterbieten), nie unter dem besten Gebot |
| `Erlös dabei (netto)` | davon nach 1 % Marktsteuer |
| `Gold/h mit Geduld` | Stück/h × (Erlös − Materialkosten) |
| `Aufschlag vs Sofort` | wie viel mehr als beim Reinverkaufen ins Gebot |
| `Wartezeit (h)` | wie lange der Markt braucht, um **eine Stunde** Produktion aufzunehmen – mindestens ein Stück |
| `Angebot im Buch` | wie viele Stück schon auf Käufer warten |

Der Unterschied kann die Rangfolge umdrehen:

```
Item              sofort      mit Geduld    Aufschlag   Wartezeit
dünnes Gebot     332.145      1.385.010        +39 %        20 h
tiefes Buch      699.930        703.890         +1 %       2,7 h
```

Beim ersten Item ist Geduld viermal so viel wert – aber eine Stunde Produktion liegt dann
20 Stunden im Buch. Sortieren lässt sich nach beidem: `RANKING_BASIS = "instant"` (Standard)
oder `"patience"` in `config.py`. Bis zum 11.10.2026 hiessen die Werte „sofort" und
„geduld", der Code prüfte aber auf `"patience"` – „geduld" wirkte also nie. Ein
unbekannter Wert bricht den Lauf jetzt ab, statt still auf den Sofortverkauf zu fallen.

Auch danach verpuffte `"patience"` noch: die Begründung wurde nach `Gold/h mit Geduld`
sortiert, aber `sort_by_measurement` ordnete die Empfehlung (und den Rang der Begründung)
anschließend wieder allein nach `Gold/h realistisch` – im fertigen Blatt änderte die
Einstellung nichts. Seit dem 30.10.2026 liest eine einzige Stelle die Basis
(`_ranking_values` in `analysis.py`), und beide Sortierungen nehmen ihre Zahl von dort.

**Was die Wartezeit nicht modelliert:** Warteschlangen. Wer unterbietet, liegt vorn – aber
der Nächste unterbietet zurück. Übrig bleibt die belastbare Frage, ob der Tagesumsatz die
Menge überhaupt hergibt. `Angebot im Buch` steht als rohe Zahl daneben, ohne Modell.

### Preis-Position: ist die Momentaufnahme repräsentativ?

Gold/h sagt nur, was der Markt **heute** zahlt. Die Spalten `Preis vs 30-Tage-Schnitt` und
`Markt-Trend` ordnen das ein: liegt der Kurs 23 % unter seinem 30-Tage-Schnitt, verkauft
man in eine Delle; liegt er darüber, ist der ausgewiesene Wert eher die Ausnahme.

Das ist **keine Prognose**, nur Kontext. Der Trend wird nur ausgesprochen, wenn 1-, 7- und
30-Tage-Schnitt in dieselbe Richtung zeigen – zwei Stützstellen sind wenig, ein Wackler
soll nicht wie ein Trend aussehen. Beides kommt aus derselben Antwort wie das Orderbuch
und kostet keinen zusätzlichen Request.

### Ausreißer im Buch

Im Oak-Buch vom 04.10.2026 stand ein Angebot über **ein** Stück zu 464.650 g, bei einem
gehandelten Schnitt von 95 g, und ein Gebot über ein Stück zu 1 g. Das Angebot zeichnete
der Chart als 1,56 Mrd. Gold/h, alle anderen Linien lagen auf der Nulllinie. Auf der
anderen Seite des Buchs wäre es schlimmer gewesen: als **Gebot** hätte dasselbe Stück als
Verkaufspreis für eine ganze Stunde Produktion gegolten, und Oak stünde auf Platz 1.

**Ein Eintrag, der um mehr als `OUTLIER_PRICE_FACTOR` (10) vom gehandelten Schnitt
abweicht, zählt im Buch nicht** – nicht beim Verkauf durchs Buch, nicht beim eigenen
Angebot, nicht im Chart, nicht in der Historie. **Massstab ist der Schnitt, nicht das
Buch:** ein Eintrag, den niemand annimmt, bewegt ihn nicht, er kommt aus Abschlüssen.
Genommen wird der 1-Tage-Schnitt, sonst 7, sonst 30 Tage; ohne jeden Abschluss gibt es
keinen Massstab, dann bleibt das Buch, wie es ist.

**Beim Bestpreis des Bulk-Endpoints nur in der Richtung, die schönt:** ein Gebot über,
ein Angebot unter dem Faktor. Ein Gebot weit unter dem Schnitt ist ein echter, schlechter
Preis – man kann jetzt dazu verkaufen –, und schlechter als die Wahrheit macht es nichts.
Der erste Wurf verwarf beide Richtungen: `bronze_bar` verlor sein Gebot von 25 g
(Schnitt 262 g) und stand beim NPC-Preis von 13,86 g, und von den 36 so verworfenen
Bestpreisen war kein einziger einer, der etwas hätte schönen können.

- **Ersetzt, nicht verworfen.** Für Items, die in einem Rezept vorkommen, holt der Lauf
  das Orderbuch und nimmt die nächste echte Stufe (`drop_outlier_listings`). Bei allen
  übrigen – nur für die Marktwert-Tabelle von Belang – fällt die Seite ohne Abruf weg.
  Gibt es keine echte Stufe, fällt sie ebenfalls weg: ein Item ohne echtes Gebot geht an
  den NPC, eine Zutat ohne echtes Angebot hat keinen bekannten Preis. Die Konsole
  listet, was sich geändert hat.
- **Warum nicht für alle:** die API lässt 50 Abrufe je Minute zu. Ein Zwischenstand holte
  für 36 Items ein Buch, zusammen mit den 30 der Begründung lief der Lauf ins Limit, und
  18 Bücher fehlten. Bei HTTP 429 wartet der Lauf jetzt bis zum nächsten Fenster
  (`ORDERBOOK_QUOTA_RETRIES`); ein Buch, das trotzdem nicht ankommt, ist **keine
  Messung** – das Item behält in der Begründung seinen Papier-Wert, statt wie ein Buch
  ohne Gebot mit 0 Gold/h dazustehen.

Ein echtes, nur tiefes Gebot (Oak: 245.185 Stück zu 27 g) liegt innerhalb des Faktors
und bleibt.

## Historie

Excel und Chart werden bei **jedem Lauf überschrieben** – das bleibt so, sie beantworten
„was farme ich jetzt", und dafür ist ein Stand genug. Was dabei verloren ging, ist die
zweite Frage: **„war das gestern auch schon so?"** Ein Preissturz sieht in einer
Momentaufnahme genauso aus wie ein dauerhaft schlechtes Item.

Deshalb liegt neben den Dateien eine SQLite-Datenbank, `output/market_history.sqlite`.
Datierte Excel-Kopien wären der naheliegende und der falsche Weg: hundert `.xlsx` im
Ordner beantworten keine einzige Frage, ohne dass man sie alle öffnet.

| Tabelle | Inhalt |
|---|---|
| `runs` | Zeitpunkt, Codeversion, Config-Hash, Anzahl Items und die ausgegebene Farmübersicht mit Lauf-ID und allen gemessenen Preisbasen |
| `items` | je Item und Lauf: Gebot, Angebot, gehandelter Tagesschnitt (`avg`), Volumen an beiden Bestpreisen, NPC-Preis, Kosten, Gold/h, gemessenes Gold/h, Verkaufsweg, Rang, Warnungen, Trank-Bonus (`trank_h`) und Standard ohne Ausrüstung (`gold_h_standard`) |
| `orderbook` | Gebots- und Angebotsstufen – nur für die `HISTORY_ORDERBOOK_TOP_N` besten Kandidaten |
| `daily` | verdichtete Tageswerte, wenn die Detailzeilen zu alt geworden sind |

Drei Regeln tragen das:

- **Nur erfolgreiche Läufe.** Geschrieben wird ganz am Ende, nach dem Excel-Export, in
  **einer Transaktion**. Bricht der Lauf vorher ab, steht nichts in der Datenbank – ein
  halber Lauf sähe in der Zeitreihe wie ein Markteinbruch aus. Keine Statusspalte, die
  jemand auswerten müsste, sondern gar kein Eintrag.
- **Jeder Lauf trägt Codeversion und Config-Hash.** Der Hash geht über die rechen­
  relevanten Werte (`CONFIG_HASH_KEYS`), nicht über die ganze Datei – Pfade und Farben
  ändern keine Zahl. Ohne die beiden vergleicht man Zahlen, die unter verschiedenen
  Annahmen entstanden sind, und hält eine geänderte Ersparnis für eine Marktbewegung.
- **Alte Details werden zu Tageswerten und verschwinden.** Erst zusammenfassen, dann
  löschen – in der anderen Reihenfolge wären die Tageswerte für genau die Tage leer,
  die man aufhebt, und aufgefallen wäre es nach 90 Tagen.

| Was | Wie lange | Schalter |
|---|---|---|
| Detailzeilen je Item | 90 Tage, danach zu Tageswerten verdichtet | `HISTORY_DETAIL_DAYS` |
| Orderbuchstufen | 30 Tage | `HISTORY_ORDERBOOK_DAYS` |
| Tageswerte | 365 Tage | `HISTORY_DAILY_DAYS` |
| Laufprotokolle | die jüngsten 100, ältere erst nach der Detailfrist | `HISTORY_RUN_LIMIT` |

**Das Lauflimit löscht keine jungen Messwerte.** Details und Orderbuchstufen hängen
am Lauf und gingen mit ihm: wer mehrmals täglich laufen liess, verlor mit dem 101. Lauf
die Details von gestern, ohne Tageswert. Ein Lauf über dem Limit geht deshalb erst, wenn
er älter ist als die Detailfrist — dann ist er schon zu Tageswerten verdichtet.

**`avg` und `ask_vol` sind erst seit dem 11.10.2026 gefüllt.** Davor standen sie in
`history_rows()` fest auf leer – die ersten 17 Läufe tragen keinen Handelsschnitt, nur
Gebot und Angebot. Für „war das letzte Woche auch so?" ist der Schnitt aber die
Zahl, die zählt: ein Gebot zeigt, was gerade oben steht, der Schnitt, was gehandelt
wurde.

**`trank_h` und `gold_h_standard` sind erst seit dem 02.12.2026 gefüllt.** Eine
Datenbank von davor bekommt die Spalten beim Öffnen angehängt (`_add_missing`), alte
Zeilen bleiben dort leer – „damals nicht erfasst", nicht 0.

**Ohne Gebot oder Angebot bleibt der Preis leer.** Bis zum 26.12.2026 stand dort 0,
und der Vergleich im Studio zeigte das als Preissturz.

### Das Blatt „Verlauf"

Die Historie zum Nachschauen in Excel, ohne SQL: je Lauf die besten `SUMMARY_TOP_N`
selbst farmbaren Items mit Datum, Platz, Standard ohne Ausrüstung, mit Ausrüstung,
Trank-Bonus und mit Trank – jüngster Lauf oben, mit Filter (z. B. auf ein Item, um
seinen Verlauf zu sehen). Das Blatt wird bei jedem Lauf neu aus der Datenbank gebaut,
die Excel-Datei darf also weiter überschrieben werden.

- **Der aktuelle Lauf kommt aus dem Lauf selbst, die alten aus der Datenbank** – die
  Historie wird erst nach dem Export geschrieben (nur erfolgreiche Läufe, s. o.), sonst
  stünde er doppelt da.
- **Ketten mit Zukauf fehlen**, in der Zusammenfassung wie im Verlauf: beide beantworten
  „was farme ich", und otherworldly_bar mit 0,03 Stück je Stunde stünde sonst immer oben.
  Der Platz zählt unter den selbst farmbaren, nicht der Rang der Empfehlung.
- **Ein alter Lauf zeigt die Zahl von damals.** Seine Werte sind mit dem Code und der
  Config jenes Tages entstanden (Codeversion und Config-Hash stehen in `runs`) – ein
  Sprung im Verlauf kann also auch eine geänderte Rechnung sein, nicht nur der Markt.
- **Ein Lauf ohne gespeicherte Übersicht** (`runs.uebersicht` leer, also vor dieser
  Spalte) wird aus seinen Detailzeilen gebaut: Gold/h als „mit Ausrüstung“, der
  Trank-Bonus daneben, der Standard, wie er gespeichert ist. Aus dem Config-Hash
  wird dabei nichts geschlossen. Bis zum 06.12.2026 stand dort ein Rückschluss auf
  `TRICKERY_GOLD_IN_GOLD_H`, und nach jeder Änderung an einer anderen Annahme in
  `CONFIG_HASH_KEYS` glich der Hash keinem der beiden Werte mehr. Bei 35 von 45
  Läufen standen Standard und Trank dann leer. Der Schalter war in keinem dieser
  Läufe an.

Das Orderbuch kostet **keinen zusätzlichen Request**: gespeichert wird, was das Sheet
„Begruendung" ohnehin schon abgerufen hat. Abschalten mit `HISTORY_ENABLED = False`;
schlägt das Schreiben fehl, kostet das nur die Historie – die Excel-Datei steht da schon.

```python
from market_analysis import history
conn = history.open_db()
history.trend_rows(conn, "yew_log")      # Preise, Mengen, Gold/h, Rang, Warnungen über die Zeit (jüngste 30 Zeilen, limit=...)
history.last_runs(conn, 5)        # wann, mit welchem Code, welcher Config
```

## Zusammenfassung für das Sequenz-Studio

Neben der Excel-Datei entsteht `output/zusammenfassung.json`. Sie enthält die
Stunden-Topliste und den Verlauf mit englischen Schlüsseln (`date`, `place`,
`item`, `standard`, `gear`, `potion`, `with_potion`, `sold_to`) – leer bleibt `null`.
Seit dem 02.12.2026 trägt jede gemessene Zeile dazu **Gebot gegen Schnitt**: die drei
gehandelten Schnitte (`avg_day`, `avg_week`, `avg_month`), wie weit das Gebot unter oder
über dem Monatsschnitt liegt (`vs_month`), den Trend (Tag gegen Woche gegen Monat) und
was dieselbe Stunde zum jeweiligen Schnitt brächte (`gold_day` …, `gold_at_averages()` in
`orderbook.py`: gleiche Menge, Kosten und Steuer, nur der Preis anders). Vom Nebenertrag
zählen seit dem 03.12.2026 die **Drops der Werkzeuge** (Planke, Kohle) zu ihrem eigenen
Schnitt, alles andere wie durchs Buch gemessen (`_side_at_averages`) – ein roher Rest,
den das Buch nicht nimmt, würde zum Schnitt sonst wieder voll gezählt.
Ein **Was-wäre-wenn**, nicht im Rang – zum Schnitt verkauft man nicht sofort; im Blatt
„Begründung" stehen dieselben Werte als Spalten `Ø …` und `Gold/h zum Ø …`.

Dazu **Werkzeug- und Lager-Bonus zum selben Preis** (`tools_day`, `tools_week`,
`tools_month`, `tools_24h`, ebenso `storage_…`; im Blatt „Begründung" `Werkzeuge zum Ø …`
und `Lager zum Ø …`, `_bonus_cells`). Jede Gegenrechnung verkauft die Produktion
ohne das betreffende Upgrade in dasselbe Orderbuch. Die Differenz zum Ertrag mit
Upgrade ergibt den Bonus. Haben Haupt- und Nebenprodukt dieselbe Item-ID, teilen sie
sich die verfügbaren Gebote. Der Trank bringt direkt Gold. `product` enthält den Namen, unter dem das Item verkauft
wird, wo er vom Rezept abweicht (`oak` → `oak_log`, `product_names()`); `item_id` unterscheidet
gleichnamige Rezepte. Das Studio zeigt bei Namenskollisionen die ID mit an.
Ältere Daten ohne ID behalten ihren Rezeptnamen.

**Der 24-h-Test** (`gold_24h`, `price_24h` samt `_low`/`_high`, `day_share`, `day_verdict`;
im Blatt „Begründung" die Spalten „Gold/h über 24 h", „Ø/Tiefster/Höchster Preis über
24 h", „24 h vom Tageshandel", „24 h machbar"): eine ganze Tagesproduktion
wird durchs Orderbuch verkauft, der Rest an den NPC, und je Stunde gemittelt. Bleiben
davon ≥ 90 % des Stundenwerts, heisst das „ok", ab 70 % „knapp", darunter „nein"
(`DAY_TEST_*`). Anlass war chestnut am 02.12.2026: eine Stunde ging zu 152 g weg, nach
~8 h war der eine Käufer bedient (238.111 statt 322.155 Gold/h über den Tag). Der Rang
bleibt bei einer Stunde. Der mittlere Stückpreis gilt für die verkauften Stücke.
Ein Rest ohne Käufer bringt im Stundenertrag null Gold.

Reicht nur eine Kombination mehrerer Items für das kleinste Ritual, bleibt der
Einkauf auch ohne Einzelrangliste in Excel und im Studio sichtbar.

Unter `ritual` steht **RP pro Gold** des Laufs (`items`, `rituals`; s. „Ritual Power").
Es ist dieselbe Auswertung wie in den beiden Excel-Blättern, ohne Verlauf.

Der Reiter **„Markt"** des Sequenz-Studios zeigt sie grafisch (Kacheln, Balken je Item,
Verlauf eines Items) und startet die Analyse auf Knopfdruck als eigenen Prozess
(`python -m market_analysis.run --studio`, Ausgabe in `output/analyse.log`). CLI
und Studio teilen eine Prozesssperre für die Ausgabedateien.

Kann `zusammenfassung.json` nicht geschrieben werden (etwa weil die Datei gesperrt
ist), endet der Lauf mit Status 1, und der Reiter meldet ihn als fehlgeschlagen.
Historie, Laufkennzahlen und `marktwert.json` werden trotzdem geschrieben, denn
der Lauf ist durchgerechnet und hängt nicht an dieser Datei.

## Marktwert-Tabelle für den Autoclicker

Neben der Excel-Datei entsteht `output/marktwert.json`: **Item-Name → was ein Stück beim
Verkauf bringt**, netto und über den besseren Weg (Spielergebot nach Steuer oder NPC),
für jedes Item mit Preis – nicht nur für Rezept-Ergebnisse, denn der Autoclicker findet
auch Beute. Der Autoclicker liest sie von selbst: `scan_market_value_file` in seiner
`config.json` zeigt standardmässig genau auf diese Datei, und sein Item-Scan sortiert
die Klicks danach. Importiert wird in keine Richtung; die Datei ist die ganze
Verbindung — wer `output/` verlegt, zieht den Standard im Autoclicker mit (die
Vertragssuite prüft, dass beide auf dieselbe Datei zeigen). Geschrieben wird sie von
`export_market_values` in `pricing.py`, ohne pandas – deshalb steht ihr Test in
`test_market_analysis.py` und läuft auch in der CI.

Hier stand bis zum 04.10.2026 die Spalte `Gold pro Stück` der Rohdaten, also die Marge
beim Herstellen aus gekauften Zutaten, und zwar unter dem **Rezept**namen. Das passte
dreifach nicht: `titanium_platebody` stand bei −2.430, obwohl es für rund 18.000
weggeht, 105 von 194 Einträgen waren negativ (die wertvollsten Items wären zuletzt
geklickt worden), und `oak` ist kein Item – das Item heisst `oak_log`. Geschrieben
werden die Namen der Spiel-API; der Autoclicker vergleicht ohne Gross-/Kleinschreibung
und mit Unterstrich gleich Leerzeichen, findet `oak_log` also auch als `Oak Log`.

## Offene Punkte

**Reichweite von Smelting Magic.** Der Perk spart 30 % Erz beim Ore→Bar-Schmelzen. Unklar
ist, ob der Rabatt auch auf Nebenzutaten wirkt. Beide Varianten laufen parallel, die
Differenz steht in den `_Worst`-Spalten. Bei `titanium_bar` sind das 41 % Unterschied.

> Auflösen: 100 Bars schmelzen und den Verbrauch notieren. Bei titanium_bar wären es
> 210 Erz + **630** Kohle (best) gegen 210 Erz + **900** Kohle (worst). Bei 630
> `SMELTING_MAGIC_SAVES_COAL` einschalten; bis dahin rechnet der Farmplaner mit 900.

**Guardian's trowel.** Sie zeigt ein „+5 %“ bei Farming; was die 5 % sind, ist nicht
belegt, eingerechnet ist sie nicht.

## Geklärte Abweichungen zum Spiel

**Planken beim Holzfällen sind Guardian's mallet** („10% chance to receive planks on top
of logs“). Je **Aktion**, nicht je Stamm: oak zeigte ~162 Planken bei 1.619 Aktionen/h,
die Analyse rechnet 161,9 – die doppelte Ausbeute des Lumberjacks verdoppelt sie nicht.
Verkauft wird die Planke desselben Holzes als Nebenprodukt, auch durchs Orderbuch
(`attach_plank_drops`, `GUARDIAN_MALLET_PLANK_CHANCE`). Guardian's brewing spoon spart
10 % der Brau-Zutaten (`GUARDIAN_SPOON_INGREDIENT_SAVE`); der chisel gibt nur XP.
Guardian's lamp gibt je Aktion 20 % Chance auf Kohle bei allem über dem Mining-Level von Kohle (titanium_ore:
+55,5 Kohle bei 278 Aktionen, amethyst +34,7 bei 174, `attach_coal_drops`) samt deren XP.
Braucht die Kette selbst Kohle (titanium_bar), vergleicht die Analyse Eigenverbrauch
und Verkauf im selben Orderbuch (`use_own_drops`). Fehlt eine Messung, vergleicht
sie beide Wege zum Listenpreis. Was die Werkzeuge zusammen einbringen,
steht als `Werkzeug-Bonus/h` (JSON `tools`) da – wie beim Lager-Bonus aus einer zweiten
Rechnung ohne sie (`without_tools`: keine Drops, kein Spoon). Fest ausgerüstet, also im
Rang; im Markt-Reiter ein violettes Stück im blauen Balken.

**+4 % XP sind Resin, nicht der Normalfall.** Die Detailfenster zeigten am 02.12.2026
auf jedem Skill ein +4 % mit skillspezifischem Symbol – das war auch die alte Lücke bei
oak (27,2 statt 26,25 XP je Aktion). Es kommt von Bonus-XP-Items (Resin), die nicht
immer vorhanden sind; gerechnet wird deshalb **ohne** (`DAILY_BOOST_ACTIVE = False`).
Ingame liegt XP/h dann 4 % über der Analyse. Betrifft nur die XP-Spalten, nicht Gold/h.

**Gold-Beute beim Sammeln ist Potion of Trickery** (`GATHERING_GOLD_SHARE`). Der Trank
gibt mit 25 % Chance den Verkaufspreis des gesammelten Items obendrauf. Die
Detailfenster der Gathering-Skills zeigen das als Gold, gemessen **25 % des
Grundwerts** je Stück (oak 11.000/h, coal_ore 3.742, titanium_ore 11.200, sea_serpent
14.100 – je ±0,1 %); titanium_bar (Smithing) zeigt keins.

Der Trank ist ein Verbrauchsgut wie Resin, deshalb zählt er **standardmässig nicht**
ins Gold/h (`TRICKERY_GOLD_IN_GOLD_H = False`). Was er brächte, steht trotzdem bei
jedem Item in der Spalte `Trank-Bonus/h` (Empfehlung, Ketten, Rohdaten) – auch für die
Sammelschritte in Ketten (Erz im titanium_bar). Er geht nie durchs Orderbuch: er ist
schon Gold. Mit `True` zählt er zusätzlich ins Gold/h und in die Rangfolge.

**Was die Spiel-Schätzung anders rechnet** (kein Fehler hier): „Player market value"
im Detailfenster ist der 1-Tages-Schnitt (titanium_bar: 909.135 / 267 = 3.405 g), die
Analyse verkauft ins Gebot. Und „Estimated material loss" zieht die Smelting-Magic-
Ersparnis nicht ab (titanium_bar: 3 × 154,7 + 9 × 11 = 563 g Grundwert je Aktion, genau
150.400 / 267), während „Materials will last" sie anrechnet (57.900 / (3 × 0,7) ≈ 27.571
Aktionen).

## Bekannte Vereinfachungen

**„Handelbar" und „liquide genug" sind zwei verschiedene Dinge.** Ob ein Item im Player
Shop gehandelt werden *darf*, sagt das API-Flag `CanNotBeTraded`. Ob sich ein
Sofortverkauf *lohnt*, hängt am Volumen am besten Gebot. Die Empfehlung zeigt deshalb das
Spielergebot immer an, wenn der Handel erlaubt ist – auch wenn die Preiswahl am Ende auf
den NPC fällt. Ein dünnes Top-Gebot erscheint als Warnung `Top-Gebot dünn (N Stk)`, nicht
als „kein Spielerverkauf".

> Beispiel Titanium platebody: Top-Gebot 18.006 g für **6** Stück, eine Stufe tiefer
> 53.139 Stück zu 18.005 g. Der NPC gewinnt hier trotzdem knapp (18.018 g gegen 17.826 g
> netto) – aber eben mit 1 % Vorsprung, nicht weil Spielerverkauf unmöglich wäre.

Die Flags einzelner Items prüfst du mit `python market_analysis/apicheck.py`
(Abschnitt 2b, Liste in `ITEM_FLAG_CHECKS`).

**Ein dünnes Top-Gebot ist eine Warnung, kein Ausschluss** (war einmal umgekehrt).
Das API-Feld `buyVol` ist die Menge *am besten Gebot*, nicht die Tiefe des Buchs.
Beispiel Oak: bestes Gebot 76 g für 6.178 Stück, während direkt darunter 327.915 Stück
zu 70 g liegen und das Tagesvolumen bei 174.303 steht.

Früher verlangte `MIN_SELL_VOLUME = 10000` genau diese Spitze und warf alles darunter
auf den NPC-Preis – Oak fiel damit von 258.462 auf 51.063 Gold/h, `yew_log` und
`yew_plank` genauso, obwohl alle drei bestens handelbar sind. Die Grenze war ausserdem
eine feste Stückzahl ohne Bezug zur Produktion: 10.000 Stück sind bei 200 Stk/h zwei
Tage Vorrat und bei 40.000 Stk/h eine Viertelstunde.

Heute gilt: **verkauft wird ins Gebot, also zählt nur die Gebotsseite** – `buy` und
`buyVol`, nie `sell`/`sellVol` (`valid_sell_market`). Es muss überhaupt ein Gebot geben
(`MIN_SELL_BID_VOLUME`), mehr nicht. Deckt das Top-Gebot weniger als `THIN_BID_HOURS`
Stunden Produktion, steht das als Warnung `Top-Gebot dünn` in Empfehlung und Rohdaten.
Wie tief das Buch wirklich ist, weiss der Bulk-Endpoint gar nicht – das misst das Sheet
**Begruendung**, indem es eine Stunde Produktion durch die echten Gebotsstufen verkauft.

Umgekehrt zählt beim **Einkauf** von Zutaten nur die Angebotsseite
(`valid_buy_market`, `MIN_BUY_ASK_VOLUME`). Beides in einem Filter zu vermischen war
der eigentliche Fehler.

**Auto-Cook verkauft den rohen Rest mit** (war einmal umgekehrt). Ein Fischzug liefert
je zur Hälfte gekochten und rohen Fisch. Die Kette rechnete lange nur eine Hälfte und
war damit rund ein Drittel zu pessimistisch – bei tuna 154.170 statt ~198.800 Gold/h.

Der rohe Rest geht jetzt als `Nebenertrag/h` in die Kette ein, über denselben
Verkaufsweg wie jedes andere Item (Gebot oder NPC, je nachdem was mehr bringt). Auf
`AUTO_COOK_SELL_REST = False` zählt nur der gefragte Teil des Fangs.

**Oder er wird selbst gekocht – je nachdem, was mehr bringt.** Die Rangliste kannte
lange nur das Verkaufen, der Farmplaner im Studio prüfte beides: am 25.12.2026 standen
acht Fische dort mit einer höheren Zahl (pufferfish 270.222 statt 259.109). Jetzt
verkauft `choose_fish_routes` eine Stunde auf beiden Wegen durchs Orderbuch und behält
den besseren; das Kochen kostet dabei Zeit, in der nicht gefischt wird. Welcher Weg es
ist, sagt die Spalte **Farmaktivität**. Entschieden wird an der ersten Stunde, auch für
die 24-h-Rangliste. Fisch als *Zutat* eines anderen Rezepts rechnet weiter ohne
Selbstkochen.

**Die Steuergrenze gilt für eine Stunde Fischen, nicht für ein Stück.** Gerechnet wurde
der Rest je gekochtem Stück – ein roher Fisch –, und damit lag billiger Fisch unter der
100-Gold-Grenze: carp, trout, piranha & Co. galten als steuerfrei, obwohl eine Stunde
Fang (über tausend Stück) ein steuerpflichtiges Angebot ist. Das waren bis zu 465
Gold/h zu viel.

**Roher Fisch ist derselbe Fischzug, nur andersherum gefragt.** Lange kannte nur der
gekochte Fisch den Auto-Cook; roher Fisch rechnete, als käme der ganze Fang roh an.
`raw_piranha` stand deshalb mit 61.564 Gold/h über dem, was derselbe Fischzug real
bringt (52.256), und `sea_serpent_scale` (Crafting) bekam je Zug doppelt so viele rohe
Seeschlangen, wie es gibt. Jetzt kommt auch roher Fisch nur zum rohen Anteil, der
gekochte ist Nebenertrag. Im Ketten-Sheet steht der Fischzug **einmal**, beim gekochten
Fisch: roh und gekocht hätten dasselbe Gold/h und stünden sonst doppelt in der
Empfehlung. Rohdaten zeigt das Fischrezept weiter einzeln, ohne Auto-Cook.

**Gold ist ein Item, kein Sonderfall der Rechnung.** Die API führt Gold als
`ItemId 19`, und Carpentry-Rezepte zahlen damit (Nägel, Leim). Ein Markteintrag
existiert dafür natürlich nicht – die Zeile fiel deshalb unter „Preis unbekannt" und
kostete **nichts**, womit die betroffenen Rezepte billiger aussahen, als sie sind. Ein
Gold kostet ein Gold (`GOLD_ITEM_ID`, `GOLD_ITEM_PRICE`).

Es zählt voll in die Kosten, lässt die Kette aber **autark**: Gold kauft man nicht am
Markt und farmt es auch nicht als Zutat. Sonst trüge jedes Carpentry-Rezept die Warnung
„Zutat muss gekauft werden" für seine Nägel – und eine Warnung, die immer ansteht,
warnt nicht mehr.

**Ein unbekannter Zutatenpreis ist keine kostenlose Zutat.** Findet sich für eine
Kostenzeile kein Preis (kein Markteintrag, kein Angebot), bleibt `Gold/h` **leer** statt
0, und die fehlende Zutat steht beim Namen in `FehlendeZutaten` und in
`AusschlussGrund`. Vorher rutschte die Zeile stillschweigend mit 0 durch, und das
Rezept stand mit vollem Gewinn in der Rangliste – genau dort, wo man am wenigsten
nachrechnet. Solche Items können nicht ranken und fehlen deshalb in **Empfehlung** und
**Begruendung**; im Ketten- und Rohdaten-Sheet stehen sie mit Grund.

**Rezeptauswahl rein nach Zeit.** Produzieren mehrere Skills dasselbe Item, nimmt die
Kettenanalyse den schnellsten Weg – der kann teurer und in Summe schlechter sein. Im
Rohdaten-Tab sind alle Wege einzeln sichtbar.

**Nur der letzte Schritt zählt XP.** `XP/h (letzter Schritt)` ignoriert die XP der
Vorstufen. Wird der rohe Rest verkauft, ist der letzte Schritt das *Fischen*, nicht das
Kochen – der Kochschritt findet ja nie statt. `FinalSkill` und `Level` kommen dort deshalb ebenfalls
vom Fisch-Rezept, sonst stünde „FinalSkill: Cooking" neben „ChainSkills: Fishing".

## Wenn etwas nicht stimmt

Der Lauf meldet sich selbst, wenn Annahmen brechen:

- Unplausible Aktionszeiten → `BaseTime` kommt nicht mehr in Millisekunden
- Fehlende Avg-Felder → API hat Feldnamen geändert, die echten Keys stehen in der Meldung
- API-Skills ohne Eintrag in `SKILLS` → laufen sonst still ohne Boosts mit
- Kennzahlen-Einbruch gegenüber dem letzten Lauf (`output/run_stats_history.json`)
- Unbekanntes Extended-JSON-Konstrukt in der Game-Data → wird als Wert übernommen und
  gemeldet, der Lauf geht weiter (s. u.)

Bei Verdacht auf ein Game-Update: `python market_analysis/apicheck.py` prüft alle
Feldnamen und Strukturannahmen gegen die Live-API.

**Ein Spiel-Update darf den Lauf nicht beenden.** Die Game-Data kommt nicht als JSON,
sondern in der Schreibweise der Mongo-Shell – Funktionsaufrufe um Werte herum wie
`ObjectId("…")` oder `NumberLong(0)`. Lange kannte der Parser genau das erste davon,
und als die Achievements das zweite mitbrachten, brach die Analyse an einem Feld ab,
das sie nie liest. `extended_json.py` übersetzt seither alle bekannten Hüllen, nimmt
ein unbekanntes `Name(…)` als seinen Wert (bzw. als Text, wenn mehrere Argumente
darin stehen) und meldet es mit `⚠` – neue Items, Skills oder Felder brauchen gar
nichts: Items kommen aus der API, unbekannte Skills bekommen `DEFAULT_SKILL_CONFIG`.
Taucht die Meldung auf, trägt man den Namen in `NUMBER_WRAPPERS` oder `TEXT_WRAPPERS` ein;
`apicheck.py` listet alle Konstrukte der aktuellen Antwort auf. Dasselbe Modul liegt
als Kopie in `tools/catalog.py` (der Katalog-Knopf des Autoclickers liest dieselbe
API) – die beiden Teile importieren einander bewusst nicht.

## Anpassen

Neues Werkzeug für einen Skill:

```python
"Brewing": SkillConfig(equipment_speed_boost=equip(), has_tool=True),
```

Skill komplett ignorieren: `excluded=True`. Andere Smelting-Magic-Stufe:
`SMELTING_MAGIC_SAVE`. Material-Ersparnisse ein- und ausschalten:
`FARMING_TRICKERY_ACTIVE`, `SEED_STORAGE_ACTIVE`, `ORE_STORAGE_ACTIVE`.
Langzeit-Durchschnitte in den Rohdaten: `SHOW_LONGTERM_AVERAGES = True` – kostet einen
Request pro Item, also Minuten.

Die Ersparnis-Schalter sind der Teil, den man nach jedem Upgrade-Kauf anfasst; sie
gehen in den Config-Hash der Historie ein, damit ein Sprung im Gold/h später als
Config-Änderung erkennbar bleibt und nicht als Marktbewegung.
