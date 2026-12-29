"use strict";

/* ------------------------------------------------------------------ Werkzeug */

const $ = (id) => document.getElementById(id);

/* HTML-Attribute, die allein durch ihr DASEIN wirken: `disabled="0"` sperrt
 * genauso wie `disabled="1"`. Ein falsy Wert muss sie deshalb weglassen, sonst
 * bewirkt eine Zahl das Gegenteil dessen, was dasteht.
 *
 * Genau das ist passiert: `disabled: punkt.verwendungen.length` im Werkzeug
 * „Punkte verwalten". Bei 0 Verwendungen (also genau dann, wenn man loeschen
 * DARF) wurde `setAttribute("disabled", 0)` gesetzt — und bei 3 ebenso. Der
 * Loeschen-Knopf war dauerhaft tot, in einem Werkzeug, das „sicher loeschen"
 * verspricht. */
const PRESENCE_ONLY = new Set(["disabled", "checked", "hidden", "readonly",
                            "required", "selected", "multiple", "open"]);

/** Kleiner DOM-Bauer: el("div", {class:"x", onclick:f}, kind, "text") */
function el(tag, attrs, ...children) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (PRESENCE_ONLY.has(k) && !v) continue;
    if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "style") n.setAttribute("style", v);
    else if (k === "text") n.textContent = v;
    else if (v === true) n.setAttribute(k, "");
    else n.setAttribute(k, v);
  }
  for (const kind of children.flat()) {
    if (kind === null || kind === undefined || kind === false) continue;
    n.appendChild(typeof kind === "object" ? kind : document.createTextNode(String(kind)));
  }
  return n;
}

/* Die Symbole als Inline-SVG auf einem 16er-Raster, nicht als Unicode-Glyphen:
 * „▶", „●", „↶" kommen aus der Systemschrift und stehen je nach Fenster
 * verschieden gross und hoch — das ⓘ ist aus demselben Grund laengst ein SVG.
 * `currentColor`, damit sie die Schriftfarbe des Knopfs erben, in dem sie
 * stehen. Wer ein neues braucht, traegt es hier ein, nicht als Zeichen. */
const ICONS = {
  star: '<path d="M8 1.3l2.1 4.2 4.6.7-3.35 3.25.8 4.6L8 11.9l-4.15 2.15.8-4.6L1.3 6.2l4.6-.7z"/>',
  play: '<path d="M4 2.5v11l9-5.5z" fill="currentColor" stroke="none"/>',
  stop: '<rect x="3.5" y="3.5" width="9" height="9" rx="1.5" fill="currentColor" stroke="none"/>',
  pause: '<path d="M5.5 3v10M10.5 3v10"/>',
  record: '<circle cx="8" cy="8" r="4.5" fill="currentColor" stroke="none"/>',
  save: '<path d="M3 2.5h8l2.5 2.5v8.5H3z"/><path d="M5 2.5v4h5v-4"/><path d="M5.5 13.5v-4h5v4"/>',
  undo: '<path d="M3.5 6.5h5.5a3.5 3.5 0 0 1 0 7H6"/><path d="M6 4L3.5 6.5 6 9"/>',
  redo: '<path d="M12.5 6.5H7a3.5 3.5 0 0 0 0 7h2.5"/><path d="M10 4l2.5 2.5L10 9"/>',
  refresh: '<path d="M13 8a5 5 0 1 1-1.6-3.7"/><path d="M13 2.5v3.3h-3.3"/>',
  reset: '<path d="M3 8a5 5 0 1 0 1.6-3.7"/><path d="M3 2.5v3.3h3.3"/>',
  sort: '<path d="M5 3v10M3 11l2 2 2-2"/><path d="M11 13V3M9 5l2-2 2 2"/>',
  check: '<path d="M3 8.5l3.5 3.5L13 4.5"/>',
  warn: '<path d="M8 2.5l6 11H2z"/><path d="M8 7v3"/><circle cx="8" cy="12.2" r=".5" fill="currentColor"/>',
  cross: '<path d="M4 4l8 8M12 4l-8 8"/>',
  arrow: '<path d="M3 8h10M9 4l4 4-4 4"/>',
  drop: '<path d="M8 2v9M4.5 7.5L8 11l3.5-3.5"/><path d="M3 13.5h10"/>',
  plus: '<path d="M8 3v10M3 8h10"/>',
  // Vier Knoepfe trugen ihr Symbol bis hierher als Unicode-Zeichen (◷ ◎ ⧉ ✛):
  // aus der Systemschrift, je nach Fenster verschieden gross und hoch. Dieselbe
  // Regel wie beim ⓘ — Symbole sind SVG.
  clock: '<circle cx="8" cy="8" r="5.5"/><path d="M8 4.5V8l2.5 1.5"/>',
  target: '<circle cx="8" cy="8" r="5.5"/><circle cx="8" cy="8" r="2"/><path d="M8 1v2M8 13v2M1 8h2M13 8h2"/>',
  detach: '<rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5V3.5a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2"/>',
  crosshair: '<path d="M8 2v4M8 10v4M2 8h4M10 8h4"/><circle cx="8" cy="8" r="1" fill="currentColor" stroke="none"/>',
  spark: '<path d="M8 2l1.6 4.4L14 8l-4.4 1.6L8 14l-1.6-4.4L2 8l4.4-1.6z" fill="currentColor" stroke="none"/>',
  sidebar: '<rect x="2.5" y="3" width="11" height="10" rx="1.5"/><path d="M6.5 3v10"/>',
  rows: '<path d="M3 4h10M3 8h10M3 12h10"/>',
  search: '<circle cx="7" cy="7" r="4"/><path d="M10 10l3.5 3.5"/>',
  down: '<path d="M4 6l4 4 4-4"/>',
  left: '<path d="M10 3.5L5.5 8l4.5 4.5"/>',
  right: '<path d="M6 3.5L10.5 8 6 12.5"/>',
  trash: '<path d="M3 4.5h10M6.5 4.5V3h3v1.5"/><path d="M4.5 4.5l.7 9h5.6l.7-9"/>',
};

function icon(name, size) {
  const n = svgEl("svg", {viewBox: "0 0 16 16", width: size || 12, height: size || 12,
    fill: "none", stroke: "currentColor", "stroke-width": 1.8,
    "stroke-linecap": "round", "stroke-linejoin": "round",
    class: "icon icon-" + name, "aria-hidden": "true"});
  n.innerHTML = ICONS[name] || "";
  return n;
}

/* Welche Erklaerungen aufgeklappt sind — als Schluessel, nicht als DOM-Verweis:
 * der Inspektor wird bei jeder Aenderung neu gebaut. */
const openHelps = new Set();

/** Das kleine ⓘ hinter einer Beschriftung. Klick klappt den Text auf, Klick zu.
 *
 * Kein nativer Tooltip: der verschwindet nach Sekunden und taugt zum Nachlesen
 * nicht. Der Text landet HINTER dem Bedienelement — keine Positionsrechnung,
 * kein Overlay.
 *
 * `key` ist die Identitaet ueber Neuaufbauten hinweg; der Text taugt
 * dafuer nicht, weil Beschriftungen die Punkt-Nummer bzw. den Block-Typ tragen. */
function info(text, key) {
  if (!text) return null;
  // Kein Schriftzeichen und kein CSS-Kreis: WebView2 kann beides auf zwei
  // verschiedenen Pixelrastern rendern, wodurch zwei versetzte Konturen
  // entstehen. Kreis, Punkt und Strich kommen gemeinsam aus EINEM SVG.
  const image = svgEl("svg", {class: "info-glyph", viewBox: "0 0 16 16",
    "aria-hidden": "true"});
  image.append(
    svgEl("circle", {cx: "8", cy: "8", r: "6.5", fill: "none",
      stroke: "currentColor", "stroke-width": "1"}),
    svgEl("circle", {cx: "8", cy: "5", r: ".8", fill: "currentColor"}),
    svgEl("path", {d: "M8 7.5v4", fill: "none", stroke: "currentColor",
      "stroke-width": "1.3", "stroke-linecap": "round"}));
  // **Mit der Tastatur erreichbar und benannt** (`tabindex`, `role`,
  // `aria-label`): ein klickbares <span> mit tabIndex −1 erreichte kein
  // Tabulator, und eine Hilfe, die man nur mit der Maus öffnen kann, fehlt
  // genau dem, der ohne sie arbeitet.
  const glyph = el("span", {class: "info", "data-help": key || text, tabindex: "0",
    role: "button", "aria-expanded": "false",
    "aria-label": "Erklärung: " + text.slice(0, 60) + (text.length > 60 ? " …" : "")}, image);
  glyph._text = text;
  glyph.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    glyph.click();
  });
  glyph.addEventListener("click", (e) => {
    // Das ⓘ steckt in einem <label>; ohne das hier wuerde der Klick das Feld
    // fokussieren bzw. den Schalter umlegen.
    e.preventDefault();
    e.stopPropagation();
    const helpId = glyph.getAttribute("data-help");
    if (openHelps.has(helpId)) openHelps.delete(helpId);
    else openHelps.add(helpId);
    renderHelp(glyph);
  });
  return glyph;
}

/** Bringt EIN ⓘ auf den Stand von `openHelps` — auf- oder zugeklappt. */
function renderHelp(glyph) {
  const open = openHelps.has(glyph.getAttribute("data-help"));
  const host = glyph.closest("label") || glyph.parentNode;
  const sibling = host.nextElementSibling;
  const present = sibling && sibling.classList.contains("help-text") ? sibling : null;
  glyph.classList.toggle("on", open);
  glyph.setAttribute("aria-expanded", String(open));
  if (open && !present) {
    host.parentNode.insertBefore(el("p", {class: "hint help-text"}, glyph._text),
                                 host.nextSibling);
  } else if (!open && present) {
    present.remove();
  }
}

/** Nach dem Neuaufbau: alles wieder aufklappen, was aufgeklappt war. */
function applyHelps(root) {
  for (const glyph of root.querySelectorAll(".info")) renderHelp(glyph);
}

/** Beschriftung, ggf. mit ⓘ dahinter. */
function labeled(text, help, key) {
  return help ? el("span", {class: "with-info"}, text, info(help, key)) : text;
}

/** Eingabefeld (auch als Zahlenfeld, s. `numberField`), das seinen Wert erst
 * beim Verlassen meldet.
 *
 * `change` und nicht `input`: jede Meldung baut die Ansicht neu, und ein Neuaufbau
 * mitten in der Eingabe nimmt das Feld weg, in das gerade getippt wird. */
function field(caption, value, onSet, extra, help, key) {
  const inputEl = el("input", Object.assign({value: value === null || value === undefined ? "" : value,
                                             autocomplete: "off"}, extra || {}));
  inputEl.addEventListener("change", () => onSet(inputEl.value));
  inputEl.addEventListener("keydown", (e) => { if (e.key === "Enter") inputEl.blur(); });
  return el("label", {class: "field"}, labeled(caption, help, key), inputEl);
}

/** Kategorie als echtes Kombinationsfeld: vorhandene Namen lassen sich aus der
 *  Browser-Liste anklicken, das Feld bleibt aber frei beschreibbar. Ein <select>
 *  waere hier zu streng, weil neue Kategorien ohne einen zweiten Bedienweg
 *  angelegt werden koennen sollen. */
function categoryValues(extra) {
  const values = [];
  const seen = new Set();
  for (const raw of SC.categories.concat(extra || [])) {
    const value = String(raw || "").trim();
    const key = value.toLocaleLowerCase("de");
    if (value && !seen.has(key)) {
      seen.add(key);
      values.push(value);
    }
  }
  return values;
}

/* ------------------------------------------------------------ Kategorie wählen
 *
 * Vorhandene anklicken, neue tippen — und die neue ist beim naechsten Item gleich
 * anklickbar. Ein freies Textfeld allein macht aus „Helme", „helme" und „Helmr"
 * drei Kategorien, und Items derselben Kategorie konkurrieren miteinander: eine
 * vertippte trennt ein Item still von seiner Gruppe. Ein <select> allein waere zu
 * streng — neue Kategorien muessen ohne zweiten Bedienweg entstehen koennen. */
const CATEGORY_NEW = "\u0000neu";   // als Kategoriename nicht eingebbar

/* Welche Kategorie-Felder gerade im Tippen stehen — als Schluessel, nicht als
 * DOM-Verweis. Der Modus muss den Neuaufbau ueberleben: der Entwurf speichert
 * 900 ms nach der letzten Aenderung, und das Feld wuerde sonst mitten im Wort
 * wieder zur Auswahlliste. Dieselbe Mechanik wie `openHelps` und `collapsed`. */
const categoryFree = new Set();

/** Was in der Lern-Vorschau schon getippt, aber noch nicht uebernommen ist.
 *
 * Eine Kategorie, die in Zeile 1 entsteht, muss in Zeile 2 waehlbar sein —
 * sonst tippt man sie zwanzigmal und beim einundzwanzigsten Mal anders. */
function categoryNote() {
  return [...document.querySelectorAll(".category-chooser")]
    .map((n) => (n.value ? n.value() : "")).filter(Boolean);
}

/** Zieht die Auswahllisten aller Kategorie-Bedienelemente nach. */
function refreshCategoryOptions() {
  for (const n of document.querySelectorAll(".category-chooser")) {
    if (n.refreshOptions) n.refreshOptions();
  }
}

function categoryChooser(value, onSet, opts) {
  opts = opts || {};
  const wrapper = el("span", {class: "category-chooser"
    + (opts.cls ? " " + opts.cls : "")});
  // Woran der Tipp-Modus haengt. Ohne Schluessel gibt es ihn nicht — dann
  // entscheidet allein, ob es etwas zu waehlen gibt.
  const key = opts.key || "";
  let current = String(value || "");
  let locked = false;

  const values = () => categoryValues(categoryNote().concat(current));
  const add_finding = (v) => {
    current = v;
    // Ein uebernommener Name steht beim naechsten Aufbau in der Liste — also
    // ist das Tippen hier zu Ende. Bleibt das Feld leer, bleibt es offen:
    // sonst waere ein Vertipper („Enter" auf nichts) ein Rueckwurf in die
    // Auswahl, und man faengt von vorn an.
    if (key && v) categoryFree.delete(key);
    onSet(v);
  };

  const selectEl = () => {
    const s = el("select", {title: opts.title
      || "Vorhandene Kategorie wählen — oder unten eine neue anlegen"});
    s.rebuildOptions = () => {
      const old = current;
      s.replaceChildren(
        el("option", {value: ""}, opts.empty || "— ohne Kategorie —"),
        ...values().map((k) => el("option", {value: k}, k)),
        el("option", {value: CATEGORY_NEW}, "＋ neue Kategorie …"));
      s.value = old;
    };
    s.rebuildOptions();
    s.addEventListener("change", () => {
      if (s.value === CATEGORY_NEW) return swap(true, "");
      add_finding(s.value);
    });
    return s;
  };

  const textEl = (default_value) => {
    const e = el("input", {value: default_value, autocomplete: "off",
      placeholder: opts.placeholder || "Neue Kategorie",
      title: "Neuen Namen tippen — beim nächsten Item steht er in der Liste"});
    e.addEventListener("change", () => add_finding(e.value.trim()));
    e.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter") e.blur();
      // ESC fuehrt zurueck in die Liste, sonst waere das Tippen eine Falltuer:
      // hinein kommt man mit einem Klick, heraus nur ueber einen Umweg.
      if (ev.key === "Escape" && values().length) { ev.stopPropagation(); swap(false); }
    });
    return e;
  };

  function swap(free, default_value, remember) {
    if (key && remember !== false) {
      if (free) categoryFree.add(key);
      else categoryFree.delete(key);
    }
    const next = free ? textEl(default_value === undefined ? current : default_value)
                     : selectEl();
    next.disabled = locked;
    wrapper.replaceChildren(next);
    wrapper.value = () => (free ? next.value.trim() : next.value);
    wrapper.refreshOptions = free ? null : next.rebuildOptions;
    if (free && remember !== false) next.focus();
  }

  // **Getippt wird nur, wenn es nichts zu waehlen gibt** — oder wenn der
  // aktuelle Wert (ein Vorschlag der Lern-Vorschau) noch in keiner Liste steht,
  // oder wenn hier vor dem Neuaufbau schon getippt wurde.
  const presentNames = categoryValues(categoryNote());
  swap(!presentNames.length
          || (key && categoryFree.has(key))
          || (!!current && !presentNames.some((k) => k === current)),
          undefined, false);
  wrapper.lock = (on) => {
    locked = on;
    for (const n of wrapper.children) n.disabled = on;
  };
  wrapper.locked = () => locked;
  // Von aussen setzen (Sammel-Aktion der Lern-Vorschau). Steht der Wert nicht
  // in der Liste, muss das Feld dafuer ins Tippen wechseln — sonst schluckt
  // ein <select> ihn stillschweigend.
  wrapper.set_value = (v) => {
    current = String(v || "");
    const present = categoryValues(categoryNote());
    swap(!!current && !present.some((k) => k === current), current);
    if (wrapper.refreshOptions) wrapper.refreshOptions();
    onSet(current);
  };
  return wrapper;
}

function itemsOfCategory(category) {
  return SC.items.filter((i) => (i.category || "") === (category || ""))
    .slice().sort((a, b) => a.priority - b.priority || a.name.localeCompare(b.name, "de"));
}

/** Wer belegt welchen Rang — Luecken eingeschlossen.
 *
 * **„Welche Prioritaet ist noch frei" war aus einer Zahl im Feld nicht zu
 * beantworten.** Die Uebersicht zeigte nur die vergebenen; ob P2 belegt ist
 * oder fehlt, sah man erst, wenn man P1, P3, P4 las und selbst nachzaehlte.
 *
 * Liefert `[{prio, namen}]` von 1 bis zum hoechsten belegten Rang plus eins —
 * der naechste freie steht also immer da. Eine getippte P99 spannt das nicht
 * auf hundert Kacheln auf: ueber `PRIO_MAX_SHOW` bleiben nur die belegten. */
const PRIO_MAX_SHOW = 24;

function priorityAllocation(category) {
  const items = itemsOfCategory(category);
  const taken = new Map();
  const active = new Map();          // eingeschaltete je Rang — nur die konkurrieren
  for (const i of items) {
    if (!taken.has(i.priority)) taken.set(i.priority, []);
    taken.get(i.priority).push(i.name);
    if (i.active) active.set(i.priority, (active.get(i.priority) || 0) + 1);
  }
  const highestRank = items.length ? Math.max(...items.map((i) => i.priority)) : 0;
  if (highestRank + 1 > PRIO_MAX_SHOW) {
    const ranks = [...taken.keys()].sort((a, b) => a - b);
    // Der naechste freie gehoert dazu — sonst nennt die Uebersicht keinen,
    // und genau den sucht man.
    let free = 1;
    while (taken.has(free)) free += 1;
    if (!ranks.includes(free)) ranks.push(free);
    ranks.sort((a, b) => a - b);
    return ranks.map((p) => ({rank: p, names: taken.get(p) || [],
                              duplicate: (active.get(p) || 0) > 1}));
  }
  const all = [];
  for (let p = 1; p <= highestRank + 1; p += 1) {
    all.push({rank: p, names: taken.get(p) || [], duplicate: (active.get(p) || 0) > 1});
  }
  return all;
}

/** Die Prioritaet, die dieses Item bekaeme, wenn niemand etwas einstellt:
 *  der erste freie Rang seiner Kategorie. */
function nextFreePriority(category, exceptName) {
  const assigned = new Set(itemsOfCategory(category)
    .filter((i) => i.name !== exceptName).map((i) => i.priority));
  let p = 1;
  while (assigned.has(p)) p += 1;
  return p;
}

/** Teilt sich dieses Item seinen Rang mit einem anderen seiner Kategorie?
 *
 * **Nur eingeschaltete zählen.** Ein ausgeschaltetes Item nimmt am Scan gar
 * nicht teil (`execute_item_scan` vergleicht nur die eingeschalteten), also
 * konkurriert es mit niemandem. Vorher stand an jedem geparkten Auto-Item
 * „P99 doppelt" — alle tragen P99, und die Warnung war an der Stelle, an der
 * sie nichts bedeutet, am lautesten. */
function priorityDuplicate(item) {
  if (!item.category || !item.active) return [];
  return itemsOfCategory(item.category)
    .filter((i) => i.active && i.name !== item.name && i.priority === item.priority)
    .map((i) => i.name);
}

/** Sichtbare Rangfolge statt einer Zahl ohne Zusammenhang. Prioritaeten gelten
 *  innerhalb einer Kategorie; deshalb waere eine globale Liste irrefuehrend. */
function priorityOverview(category, currentName) {
  if (!category) {
    return el("p", {class: "hint priority-hint"},
      "Ohne Kategorie konkurriert dieses Item mit keinem anderen Item.");
  }
  const allocation = priorityAllocation(category);
  return el("div", {class: "priority-overview"},
    el("span", {class: "small"}, "Rangfolge in „" + category + "“"),
    el("div", {class: "priority-chips"}, allocation.map((r) => {
      const thisOne = r.names.includes(currentName);
      const free = !r.names.length;
      return el("span", {
        // Ein freier Rang ist kein Eintrag, sondern eine Luecke — gestrichelt
        // und ohne Namen. Sonst zaehlt man die vergebenen ab, um ihn zu finden.
        class: "priority-chip" + (thisOne ? " current" : "")
               + (free ? " free" : "") + (r.duplicate ? " duplicate" : ""),
        title: free ? "Priorität " + r.rank + " ist frei"
                    : r.names.join(", ") + " · Priorität " + r.rank
                      + (r.duplicate ? " — doppelt vergeben" : ""),
      }, "P" + r.rank + " · " + (free ? "frei" : r.names.join(", ")));
    })),
    el("small", {class: "input-help"},
      "Kleinere Zahl gewinnt. Jede Zahl nur einmal vergeben."));
}

/** Vergebene Ränge je Kategorie. Ausgeschaltete Items konkurrieren mit niemandem:
 *  48 geparkte „P99 Auto …“ schoben hier die echten Kategorien aus dem Blick. */
function allPriorities() {
  const groups = SC.categories.map((k) => [k, itemsOfCategory(k).filter((i) => i.active)])
    .filter(([, items]) => items.length);
  if (!groups.length) return null;
  return el("div", {class: "priorities-all"},
    el("span", {class: "small"}, "Bereits gesetzte Prioritäten"),
    groups.map(([k, items]) => el("div", {class: "priorities-category"},
      el("b", {}, k),
      el("span", {}, items.map((i) => "P" + i.priority + " " + i.name).join(" · ")))));
}

/** Noch nicht uebernommene Kategorien gehoeren bereits zur aktuellen Eingabe.
 *  Die Vorschau darf nicht erst nach „Ausgewaehlte uebernehmen" von ihnen
 *  erfahren, sonst muss derselbe freie Text in jeder Zeile neu getippt werden. */
/** Eine in einer Zeile entstandene Kategorie in allen anderen waehlbar machen.
 *
 * Ohne das tippt man dieselbe Kategorie in zwanzig Zeilen — und beim
 * einundzwanzigsten Mal anders. */
function scanReviewRefreshCategories() {
  refreshCategoryOptions();
}

function scanReviewCategoryToSelection(inputEl) {
  const value = inputEl.value();
  if (!value) return;
  for (const row of document.querySelectorAll(".scan-review-row")) {
    const checkbox = row.querySelector(".scan-review-check");
    const category = row.querySelector(".scan-review-category");
    if (checkbox && checkbox.checked && category && !category.locked()) {
      category.set_value(value);
    }
  }
}

function numberField(caption, value, onSet, extra, help, key) {
  return field(caption, value, (v) => onSet(Number(v) || 0),
              Object.assign({type: "number"}, extra || {}), help, key);
}

/** Farbwähler mit Hex daneben. Ohne gemessene Farbe bleibt er leer statt eine
 *  zu behaupten — dieselbe Regel wie beim Quadrat in der Punkte-Palette. */
function color_swatch(caption, hex, onSet, help, key) {
  const choice = el("input", {type: "color", value: hex || "#000000",
                            style: "width:44px;height:28px;padding:2px"});
  const text = el("span", {class: "small mono"}, hex || "keine Farbe aufgenommen");
  choice.addEventListener("change", () => onSet(choice.value.toUpperCase()));
  return el("label", {class: "field"}, labeled(caption, help, key),
    el("div", {class: "row"}, choice, text));
}

/** Ein Schalter — mit ⓘ statt eines Erklaerungsabsatzes darunter.
 *
 * **Erklaerungen gehoeren ins ⓘ, nicht neben das Bedienelement.** Fuenf
 * Absaetze untereinander sind eine Textwand, in der das Bedienelement
 * untergeht; wer die Regel schon kennt, liest sie trotzdem jedes Mal mit. Das
 * ⓘ zeigt sie auf Wunsch, und `openHelps` merkt sich, welche offen sind. */
function toggle(caption, on, onSet, help, key) {
  const box = el("input", {type: "checkbox"});
  box.checked = !!on;
  box.addEventListener("change", () => onSet(box.checked));
  return el("label", {class: "on"}, box, labeled(caption, help, key));
}

function selection(caption, values, current, onSet, help, key) {
  const s = el("select");
  for (const w of values) {
    const o = el("option", {value: String(w.value)}, w.text);
    if (String(w.value) === String(current)) o.selected = true;
    s.appendChild(o);
  }
  s.addEventListener("change", () => onSet(s.value));
  if (key) s.dataset.key = key;
  return caption ? el("label", {class: "field"}, labeled(caption, help, key), s) : s;
}

/* ---------------------------------------------------- Fokus ueber den Neuaufbau
 *
 * Tipp-Felder melden beim Verlassen, also loest genau der TAB-Sprung den
 * Neuaufbau aus — bis die Bruecke antwortet, steht der Fokus im naechsten Feld,
 * und `replaceChildren()` wirft es weg.
 *
 * Gemerkt wird die POSITION unter den Eingabefeldern des naechsten Elements mit
 * `id`: das Element selbst gibt es danach nicht mehr, und einen eigenen
 * Schluessel je Feld muesste jeder Bauer mitschleppen.
 *
 * **Deshalb traegt jede Maske eine eigene `id`.** Ohne die klettert `closest`
 * bis zur ganzen Spalte, und die Position zaehlt dann ueber ALLE Masken
 * hinweg — bei sechzig Items rund zweihundert Felder. Genau die drei Angaben,
 * die man dort tippt, sortieren die Liste aber um (Kategorie, Prioritaet,
 * Name): nach dem Neuaufbau steht an derselben Position das Feld eines
 * FREMDEN Items, und wer weitertippt, aendert das falsche. Mit der Maske als
 * Anker zaehlt die Position nur noch in ihr, und dort verschiebt sich
 * nichts. */
function rememberFocus() {
  // Ein Umbenennen aendert die Identitaet und damit die id. Wer umbenennt, sagt
  // es vorher; hier wird es einmal eingeloest und danach vergessen.
  const renamed = focusRenamed;
  focusRenamed = null;
  const a = document.activeElement;
  if (!a || !["INPUT", "SELECT", "TEXTAREA"].includes(a.tagName)) return null;
  const boxEl = a.closest("[id]");
  if (!boxEl) return null;
  const fields = [...boxEl.querySelectorAll("input, select, textarea")];
  const i = fields.indexOf(a);
  if (i < 0) return null;
  // Zahl- und Farbfelder haben keine Auswahl - dann bleibt nur der Fokus.
  let start = null, end = null;
  try { start = a.selectionStart; end = a.selectionEnd; } catch (e) { /* egal */ }
  const next = renamed && renamed.fromName === boxEl.id ? renamed.toName : boxEl.id;
  // Beide ids: lehnt die Bruecke den neuen Namen ab (schon vergeben), heisst
  // die Maske danach weiter wie vorher — und der Fokus soll trotzdem stehen.
  //
  // Den noch nicht gemeldeten WERT braucht es hier NICHT, und das ist einen
  // Satz wert, weil es nach einer Luecke aussieht: Tipp-Felder melden erst
  // beim Verlassen, ein Neuaufbau mitten in der Eingabe muesste das Getippte
  // also verlieren. Tut er nicht — wird ein fokussiertes, geaendertes `input`
  // aus dem Dokument entfernt, feuert der Browser vorher sein `change`, und
  // der Wert ist gemeldet, bevor der Knoten verschwindet. Ihn hier zusaetzlich
  // zu retten waere nicht nur ueberfluessig, sondern falsch: bei einem
  // abgelehnten Namen (schon vergeben) stuende danach der abgelehnte Text im
  // Feld, waehrend die Daten den alten tragen.
  // Ein Zahlenfeld verraet seine Markierung nicht (`selectionStart` wirft).
  // Ist es noch unberuehrt, stand es nach TAB ganz markiert — genau so soll es
  // nach dem Neuaufbau wieder stehen, sonst haengt die naechste Ziffer an die
  // alte Prioritaet an statt sie zu ersetzen.
  const untouchedNumber = a.type === "number" && a.value === a.defaultValue;
  return {id: next, old: boxEl.id, i: i, start: start, end: end,
          selectAll: untouchedNumber};
}

/** Vor einem Umbenennen: unter welcher id die Maske danach steht. */
function focusRename(fromName, toName) {
  focusRenamed = fromName && toName && fromName !== toName ? {fromName: fromName, toName: toName} : null;
}
let focusRenamed = null;

function restoreFocus(memo) {
  if (!memo) return;
  const boxEl = document.getElementById(memo.id)
              || document.getElementById(memo.old);
  if (!boxEl) return;
  const target = [...boxEl.querySelectorAll("input, select, textarea")][memo.i];
  if (!target) return;
  target.focus();
  if (memo.selectAll && target.type === "number") {
    target.select();
  } else if (memo.start !== null) {
    try { target.setSelectionRange(memo.start, memo.end); } catch (e) { /* egal */ }
  }
}

function segment(values, current, onSet) {
  return el("div", {class: "segment"}, values.map((w) =>
    el("button", {class: w.value === current ? "on" : "", onclick: () => onSet(w.value)},
       w.text)));
}

function heading(text, help, key) {
  return el("span", {class: "heading with-info"}, text, info(help, key));
}

/* -------------------------------------------------------------------- Brücke */

let S = null;             // letzte Momentaufnahme
let drag = null;        // was gerade gezogen wird
let activeDropZone = null;  // hervorgehobene Einfügestelle
let openQuestion = null;
// Die angeklickte Phase: rechts steht ihr Menü, Entf löscht eine Loop-Phase.
// Oberflächenzustand; nach einem Phasen-Befehl sagt die Brücke, welche es ist
// (`S.phase_focus`), denn Duplizieren und Verschieben ändern die Indizes.
let selectedPhase = null;
const openSpecialPhases = new Set(); // leere Start-/Abschlussphasen auf Wunsch

// Einfüge-Aufnahme ("Ab hier aufnehmen"): reiner Oberflächenzustand wie
// toolsRecordingStarted — die Brücke weiss nur ueber die Datei RECORD_STATUS_FILE
// (poll_record_status), dass ueberhaupt aufgenommen wird, nicht WOFUER.
let insertRecordingActive = false;
let insertRecordingLabel = "";
let insertRecordingPoll = 0;
// Wohin eingefügt wird: Phase, gewählter Block und Blockzahl VOR der Aufnahme.
// Nach dem Neuladen ergibt die Differenz, welche Blöcke neu sind — die werden
// die Auswahl (`select_range`), so wie nach dem Duplizieren.
let insertRecordingTarget = null;
// Die Live-Ausgabe der Einfüge-Aufnahme — dieselben Daten und dieselbe
// Zeichenfunktion wie im Werkzeuge-Reiter (`toolsFillRecordingOutput`), nur ein
// zweiter Einbauort. Ohne sie sagte die Tafel nur „läuft", und ob der Hook
// wirklich mitschreibt, sah man erst nach dem Stoppen.
let insertRecordingLive = {active: false, paused: false, count: 0, events: []};
// Wie lange auf das erste Lebenszeichen gewartet wird (Versuche à 500 ms).
const INSERT_RECORDING_START_ATTEMPTS = 20;

function waitForBridge() {
  return new Promise((done) => {
    if (window.pywebview && window.pywebview.api) return done();
    window.addEventListener("pywebviewready", () => done(), {once: true});
  });
}

/** Ein Befehl an die Brücke. Antwort ist immer die neue Momentaufnahme. */
async function call(name, data) {
  try {
    const before = S ? S.file : null;
    const answer = await window.pywebview.api[name](data === undefined ? null : data);
    // Ein gelungenes „Speichern & weiter" ist ein Wechsel wie `load`/`new`; ein
    // abgewiesenes lässt die Sequenz stehen — dann bleibt auch alles andere.
    const switched = !!answer && !answer.question && answer.status?.kind !== "err" &&
      (name === "work_tab" && answer.file !== before ||
       name === "load" && answer.name === data?.name ||
       name === "new" && answer.file !== before ||
       name === "save_and_continue" && (answer.file !== before || !answer.dirty));
    if (switched) {
      clearTimeout(scanAutoSaveTimer);
      scanGeneration++;
      SC = null;
      selectedPhase = null;
      openSpecialPhases.clear();
    }
    adopt(answer);
    // **Der offene Reiter muss dem Wechsel folgen.** Scans, Teilen und
    // Werkzeuge lesen alle aus `sequences/<name>/` — ihre Ansicht haengt aber
    // an eigenem Zustand (`SC`, `T`, `W`), den `render()` nicht anfasst. Seit
    // die Auswahl in JEDEM Reiter steht, kann der Wechsel auch von dort
    // kommen, und dann stuenden dort die Slots, Zahlen und Punkte der VORIGEN
    // Sequenz — mit dem Namen der neuen im Kopf. Genau die Sorte stiller
    // Fehlanzeige, bei der man den Fehler in den Daten sucht.
    //
    // Nur bei einem WIRKLICHEN Wechsel: hat die Bruecke stattdessen nach
    // ungespeicherten Aenderungen gefragt, ist noch gar nichts geladen —
    // `proceed()` kommt danach ohnehin hier vorbei.
    if (switched && S && !S.question && view !== "editor") setView(view);
    return switched;
  } catch (e) {
    setStatus({text: String(e && e.message ? e.message : e), kind: "err"});
  }
}

/* ------------------------------------------------------------ Sprungmarken
 *
 * Ein Befund kennt das Ding, das er meint (Scan-Name, Block, Punkt), und die
 * Ansicht kann es oeffnen — verbunden waren beide nicht: „Block 5" hiess
 * scrollen und zaehlen, „Item-Scan 'Inventar'" hiess Reiter wechseln und
 * suchen. `goTo()` ist die EINE Funktion, die alle Ziele kennt; die Bruecke
 * haengt das Ziel als `target` an jeden Befund (Pruefen, Bericht, Karte). */
async function goTo(t) {
  if (!t || !t.view) return;
  // Ein Feld in den Einstellungen: hinscrollen, kurz aufleuchten, Fokus hinein.
  // Leere Zustände anderer Reiter („Marktwert-Datei prüfen") schicken
  // hierher, statt den Config-Schlüssel zu nennen und einen suchen zu lassen.
  if (t.view === "settings") {
    studio.changes=false;
    if ($("ux-changes")) $("ux-changes").checked=false;
    setView("settings", true);
    await renderSettings(true);
    if (!C || view !== "settings") return;
    cfgSearch = "";
    $("cfg-search").value = "";
    const i = C.sections.findIndex((a) => a.keys.includes(t.key));
    if (i >= 0) cfgSection = i;
    cfgFlashKey = t.key || null;
    renderSettings();
    const row = t.key && document.getElementById("cfg-row-" + t.key);
    if (row) {
      cfgSpyPausedUntil = Date.now() + 900;
      // Sofort, nicht weich: ein zweiter, noch laufender Neuaufbau (setView
      // liest ebenfalls frisch) setzte die Scrollposition mitten im Gleiten.
      row.scrollIntoView({block: "center"});
      const input = row.querySelector("input, select, textarea");
      if (input) input.focus({preventScroll: true});
    }
    setTimeout(() => {
      cfgFlashKey = null;
      const again = t.key && document.getElementById("cfg-row-" + t.key);
      if (again) again.classList.remove("flash");
    }, 1600);
    return;
  }
  if (t.view === "scans") {
    setView("scans", true);
    if (!SC) await renderScans(true);
    if (t.kind && t.kind !== scanKind) scanSetKind(t.kind);
    const open = {item: "scan_open", boss: "boss_scan_open",
                  icon: "icon_scan_open"}[t.kind || "item"];
    // Ein leerer Name meint die Boss-Bibliothek: sie ist kein Scan, sondern
    // die Sammlung — sichtbar, sobald die Art offen ist.
    if (t.name) await callScan(open, {name: t.name});
    return;
  }
  // Ein Ziel in einer anderen Sequenz: erst laden — mit derselben Rueckfrage
  // wie ueber die Auswahl. Bleibt sie offen, ist noch nichts geladen.
  if (t.sequence && S && t.sequence !== S.name) {
    await switchSequence("load", {name: t.sequence});
    if (!S || S.name !== t.sequence) return;
  }
  setView("editor", true);
  if (t.point !== undefined && t.point !== null) return pointFlash(t.point);
  if (t.field && $(t.field)) return $(t.field).focus();
  if (t.phase !== undefined && t.row !== undefined) {
    selectedPhase = null;
    studio.folded.delete(t.phase);
    await call("select", {phase: t.phase, row: t.row, mode: "single"});
    const card = document.querySelector(".card.selected");
    if (card) card.scrollIntoView({block: "center", behavior: "smooth"});
    // Und den Fokus ins Feld, das fehlt (`data-key`, die Brücke nennt es).
    if (t.focus) {
      const field = document.querySelector('#inspector [data-key="' + t.focus + '"]');
      if (field) { field.scrollIntoView({block: "nearest"}); field.focus(); }
    }
  }
}

/** Ein kleiner Sprungknopf mit Pfeil, fuer Befunde und Rangzeilen. */
function jumpButton(t, text) {
  if (!t) return null;
  return el("button", {class: "btn quiet jump", title: "Dorthin springen",
    onclick: (e) => { e.stopPropagation(); goTo(t); }},
    text, icon("arrow"));
}

/** Zeigt einen Punkt in der Liste: Filter leeren, hinscrollen, einmal blinken. */
function pointFlash(id) {
  const filter = $("point-filter");
  if (filter.value) { filter.value = ""; renderPoints(); }
  const row = document.querySelector('.point[data-id="' + id + '"]');
  if (!row) return;
  row.scrollIntoView({block: "center", behavior: "smooth"});
  row.classList.add("flash");
  setTimeout(() => row.classList.remove("flash"), 1600);
}

/** Wie call(), aber die Antwort ersetzt NICHT die Momentaufnahme.
 *
 * Für alles, was gefragt und nicht befohlen wird: Sequenzliste, Laufstatus.
 * Über `call()` geholt würde ihre Antwort in `S` landen und den Editor-Zustand
 * zerschiessen — ein Blick in die Übersicht wäre dann ein Datenverlust. */
async function ask(name, data) {
  try {
    return await window.pywebview.api[name](data === undefined ? null : data);
  } catch (e) {
    setStatus({text: String(e && e.message ? e.message : e), kind: "err"});
    return null;
  }
}

function adopt(next) {
  if (!next) return;
  const changedFile = S && S.file !== next.file;
  if (changedFile) benchRemember();
  S = next;
  // Nach einem Phasen-Befehl sagt die Brücke, welche Phase gewählt bleibt —
  // Duplizieren, Umstellen und Verschieben ändern die Indizes.
  if (S.phase_focus !== null && S.phase_focus !== undefined) selectedPhase = S.phase_focus;
  render();
  if (changedFile && bench.ready) benchResume(true);
  else if (!changedFile) benchRemember();
  if (S.question) showQuestion(S.question);
}

/* ----------------------------------------------------------------- Ansichten */

let view = "editor";

/* Reiter, die nicht an der offenen Sequenz hängen: sie lesen config.json, die
 * Session-Logs, die Marktanalyse bzw. remote.json. */
const GLOBAL_VIEWS = ["home", "report", "market", "remote", "settings"];

/** Schaltet zwischen Editor, Übersicht und Live-Run um.
 *
 * Reiner Oberflächenzustand: die Brücke erfährt davon nichts, und in der
 * Momentaufnahme steht er auch nicht — er ändert ja nichts an der Sequenz.
 * Der Editor bleibt dabei im Dokument stehen (nur `hidden`), damit
 * Scrollstand und ungespeicherte Eingaben den Ausflug überleben. */
function setView(next, navigated, reportChoice) {
  benchHistory(next);
  const switched = next !== view;
  $("studio-home").setAttribute("aria-pressed",String(next==="home"));
  view = next;
  // Die Meldung des vorigen Reiters raeumen — nur bei reiner Navigation (ein
  // Reiter, „Zum Live-Run", ein Werkzeug öffnen, eine Sprungmarke; s.
  // `setStatus`). Der Editor bekommt seine letzte zurueck: sie beschreibt das,
  // was man dort gerade sieht, und kaeme mit dem naechsten Klick ohnehin.
  if (switched && navigated) {
    const own = next === "editor" && S ? S.status : null;
    paintStatus(own);
    statusFromEditor = !!own;
    if (S) renderUndo(S.undo);
  }
  for (const t of document.querySelectorAll(".tab")) {
    t.classList.toggle("on", t.dataset.view === next);
    // Der aktive Reiter stand nur als CSS-Klasse da — für Sprachausgaben
    // unsichtbar. `aria-selected` trägt denselben Zustand für sie.
    t.setAttribute("aria-selected", String(t.dataset.view === next));
  }
  $("view-home").hidden = next !== "home";
  if (next==="home") studioHome();
  $("editor-body").hidden = next !== "editor";
  $("view-sequences").hidden = next !== "sequences";
  $("view-run").hidden = next !== "run";
  $("view-settings").hidden = next !== "settings";
  $("view-scans").hidden = next !== "scans";
  $("view-share").hidden = next !== "share";
  $("view-tools").hidden = next !== "tools";
  $("view-report").hidden = next !== "report";
  $("view-market").hidden = next !== "market";
  $("view-remote").hidden = next !== "remote";
  // Die Sequenz-Bedienelemente im Kopf gehoeren nur zur Sequenz. Die anderen
  // Reiter bearbeiten andere Dateien und haben ihren eigenen Knopf. Unsichtbar
  // statt `hidden`: der Platz bleibt, und der Kopf springt beim Wechsel nicht.
  for (const n of document.querySelectorAll("[data-sequence]"))
    n.classList.toggle("off-view", ["settings", "scans", "share", "tools", "home",
                                    "report", "market", "remote"].includes(next));
  // Die Auswahl bleibt in jedem Reiter stehen (sonst springt der Kopf), aber in
  // denen, die für ALLE Sequenzen gelten, wird sie blass und sagt es: dort
  // ändert ein Wechsel nichts an dem, was man sieht.
  const global = GLOBAL_VIEWS.includes(next);
  document.querySelector(".seq-chip").classList.toggle("global", global);
  document.querySelector(".seq-chip").title = global
    ? "Dieser Reiter gilt für alle Sequenzen — die Auswahl wirkt hier nicht." : "";
  // Versteckt hat das Board keine Masse — die Leiste rechnet erst, wenn es da ist.
  if (next === "editor") requestAnimationFrame(updateBoardEdges);
  if (next === "scans") renderScans(!SC);
  if (next === "sequences") renderSequenceList();
  if (next === "share") renderShare();
  // Frisch beim Oeffnen: der Bericht der letzten Sitzung beschriebe einen Stand,
  // den es nach einem Speichern nicht mehr gibt.
  if (next === "tools") renderTools(true);
  // Bei jedem Oeffnen frisch: waehrend das Fenster offensteht, schreibt ein
  // Lauf im Hauptprozess weiter in dieselbe CSV.
  if (next === "report") renderReport(reportChoice);
  // Frisch beim Oeffnen: die Analyse kann inzwischen von der Kommandozeile
  // gelaufen sein. Solange sie von hier aus laeuft, fragt der Reiter nach.
  if (next === "market") renderMarket();
  else clearTimeout(marketTimer);
  // Bei jedem Oeffnen frisch von Platte: der Hauptprozess schreibt dieselbe
  // Datei (Debug-Stufen, Import, Factory Reset).
  if (next === "settings") renderSettings(true);
  // Frisch beim Oeffnen und danach alle drei Sekunden die rechte Spalte:
  // was im Kanal passiert, schreibt der Bot im Hauptprozess mit.
  setRemotePolling(next === "remote");
  setRunPolling(next === "run");
}

/* ------------------------------------------------------------------ Zeichnen */

function render() {
  if (!S) return;
  // Nur renderScans darf die gemerkte Umbenennung einer Scan-Maske verbrauchen.
  const memo = view === "scans" ? null : rememberFocus();
  $("footer-file").textContent = S.file || "";
  $("footer-points").textContent = countText(S.points.length, "Punkt", "Punkte");
  $("dirty-dot").hidden = !S.dirty;
  $("footer-lamp").classList.toggle("open", !!S.dirty);
  $("footer-lamp").title = S.dirty ? "ungespeicherte Änderungen" : "gespeichert";
  // Der Fenstertitel bleibt schlicht: in der Titelleiste steht sonst der
  // Sequenzname doppelt (er steht schon im Kopf der Seite), und das Fenster
  // findet sich in der Taskleiste besser über einen gleichbleibenden Namen.
  document.title = "Sequenz-Studio";
  // Nur eine NEUE Meldung wird gezeigt. Die Momentaufnahme traegt die letzte
  // bei jedem Befehl wieder mit; sie jedes Mal zu zeichnen hiesse, dass ein
  // Klick auf eine Karte die Meldung von vor einer Stunde zurueckholt — oder
  // die eines anderen Reiters ueberschreibt, wenn von dort aus `call()` laeuft.
  const status = S.status || {};
  if (status.id !== statusEditorId) {
    statusEditorId = status.id;
    setStatus(status);
    statusFromEditor = true;
  }
  // NACH setStatus: das versteckt den Rueckweg an der Meldung, renderUndo
  // schaltet ihn wieder an, wenn die Momentaufnahme ihn anbietet.
  renderUndo(S.undo);
  renderHeader();
  benchBar();
  renderSequence();
  renderPoints();
  renderPhases();
  renderInspector();
  restoreFocus(memo);
}

/* Zurueck / Wieder im Kopf und der Rueckgaengig-Knopf an der Meldung. Beide
 * lesen denselben Stand aus der Momentaufnahme (`undo`); die Bruecke
 * entscheidet, wann die Meldung den Knopf traegt (`offer`). */
function renderUndo(u) {
  u = u || {};
  const back = $("btn-undo");
  back.disabled = !u.can;
  back.title = u.can ? "Rückgängig (STRG+Z): " + u.what : "Nichts zum Rückgängigmachen";
  const again = $("btn-redo");
  again.disabled = !u.redo;
  again.title = u.redo ? "Wiederherstellen (STRG+Y): " + u.redo_what
                       : "Nichts zum Wiederherstellen";
  // Nur neben der Editor-Meldung, zu der er gehoert: steht unten gerade die
  // Meldung eines anderen Reiters, naehme der Knopf etwas zurueck, wovon dort
  // gar nicht die Rede ist.
  $("status-action").hidden = !(u.can && u.offer && statusFromEditor && view === "editor");
}

/* Wie oft der Status seit Programmstart geschrieben wurde. Ein verzoegerter
 * Schreiber (s. `mailboxFollowUp`) merkt sich den Stand und schweigt,
 * wenn inzwischen jemand anders etwas gemeldet hat — eine zwei Sekunden alte
 * Warnung darf keine frische Meldung begraben. */
let statusStamp = 0;

/* Was die Kachel vor der Meldung sagt: Symbol und Wort je Art. „info" hat
 * keine — ein Hinweis braucht keine Einordnung, nur eine Warnung und ein
 * Fehler muessen sich vom Normalfall abheben. */
const STATUS_KIND = {
  ok: ["check", "OK"], warn: ["warn", "Achtung"], err: ["cross", "Fehler"],
};

/* **Eine Meldung gehoert dem Reiter, in dem sie entstand.** Die Statusleiste
 * liegt unter allen Reitern, und vorher blieb dort stehen, was zuletzt
 * irgendwo gemeldet wurde: „15 von 15 Slot(s) erkannt" aus den Scans stand
 * danach unter Live-Run, Bericht und Werkzeuge und las sich wie eine Aussage
 * ueber DIESEN Reiter. Ein Klick auf einen Reiter raeumt sie deshalb weg.
 * Wechselt dagegen der CODE den Reiter (Starten springt in den Live-Run, ein
 * Befund springt in den Editor), ist die Meldung das Ergebnis genau dieses
 * Wechsels und geht mit. Eine Uhr („frisch = mitnehmen") war die falsche
 * Regel: wer schnell durch die Reiter klickt, nahm die Meldung trotzdem mit.
 * Die Reiter mit eigener Aufnahme (Scans, Teilen) zeichnen ihre Meldung beim
 * Oeffnen ohnehin neu, der Editor bekommt seine in `setView()` zurueck. */
// Die Nummer der zuletzt gezeigten Editor-Meldung (`S.status.id`) und ob das,
// was gerade unten steht, vom Editor kommt — nur dann gehoert der
// Rueckgaengig-Knopf daneben.
let statusEditorId = -1;
let statusFromEditor = false;

function setStatus(status) {
  statusStamp += 1;
  statusFromEditor = false;
  paintStatus(status);
}

/** Zeichnet eine Meldung, ohne sie als NEUE zu zaehlen (Reiterwechsel). */
function paintStatus(status) {
  // Eine neue Meldung ohne Momentaufnahme (ask-Kanal, Nachfassen) traegt
  // keinen Rueckweg — render() schaltet ihn danach wieder an, wenn es ihn gibt.
  $("status-action").hidden = true;
  const n = $("status");
  const text = (status && status.text) || "";
  n.textContent = text;
  // Mit Praefix: „info" allein ist die Klasse des ⓘ-Knopfes (13px, rund), und ein
  // Status mit dieser Art bekam dessen Gestalt — ein leerer Kreis neben dem
  // Start-Knopf, den niemand zuordnen konnte.
  const kind = (status && status.kind) || "info";
  n.className = "status kind-" + kind;
  const pill = $("status-kind");
  const mark = STATUS_KIND[kind];
  pill.hidden = !(mark && text);
  if (mark) {
    pill.className = "status-kind kind-" + kind;
    pill.replaceChildren(icon(mark[0], 11), mark[1]);
  }
}

function renderHeader() {
  const s = $("seq-select");
  s.replaceChildren();
  if (!S.sequences.length) s.appendChild(el("option", {value: ""}, "(keine gespeichert)"));
  // Eine frisch angelegte Sequenz steht noch in keiner Datei — ohne diesen Eintrag
  // zeigte die Liste einen fremden Namen an, während man an ihr arbeitet.
  if (S.name && !S.sequences.includes(S.name)) {
    const o = el("option", {value: S.name}, S.name + " (ungespeichert)");
    o.selected = true;
    s.appendChild(o);
  }
  for (const name of S.sequences) {
    const o = el("option", {value: name}, name);
    if (name === S.name) o.selected = true;
    s.appendChild(o);
  }
  // Der Knopf nennt, was er speichert: im Live-Run läuft womöglich eine
  // andere Sequenz als die offene, und „Speichern“ meint immer die offene.
  $("btn-save").title = "„" + (S.name || "Sequenz") + "“ speichern";
}

function renderSequence() {
  if (document.activeElement !== $("seq-name")) $("seq-name").value = S.name;
  if (document.activeElement !== $("seq-cycles")) $("seq-cycles").value = S.cycles;
  if (document.activeElement !== $("seq-info")) $("seq-info").value = S.description;
  $("seq-blocks").textContent = S.phases.reduce((n, p) => n + p.blocks.length, 0);
  renderNextSequence();
}

/* Folgesequenz: eine Auswahl aus den vorhandenen Sequenzen. Ein Name, den es
 * nicht (mehr) gibt, bleibt als „(fehlt)" stehen — still auf „keine"
 * zurueckzuspringen hiesse, eine kaputte Verkettung zu verstecken. */
function renderNextSequence() {
  const s = $("seq-next");
  if (document.activeElement !== s) {
    const names = S.sequences.includes(S.name) ? S.sequences : [...S.sequences, S.name];
    const options = [el("option", {value: ""}, "(keine)")];
    for (const name of names) {
      options.push(el("option", {value: name},
        name === S.name ? name + " (diese nochmal)" : name));
    }
    if (S.next_sequence && !names.includes(S.next_sequence)) {
      options.push(el("option", {value: S.next_sequence}, S.next_sequence + " (fehlt)"));
    }
    s.replaceChildren(...options);
    s.value = S.next_sequence || "";
  }
  const delay = $("seq-next-delay");
  if (document.activeElement !== delay) delay.value = S.next_delay;
  delay.disabled = !S.next_sequence;
  s.title = "Startet, wenn alle Zyklen durch sind oder mit CTRL+ALT+F beendet wurde. Nach einem " +
    "Stopp nicht. CTRL+ALT+S bricht die Pause davor ab.";
}

/* Der Punkt, dessen Verwendungen im Board gerade markiert sind. Ein Klick
 * auf die Zeile setzt ihn, ein zweiter Klick (oder ESC) nimmt ihn zurueck —
 * es ist eine Anzeige, keine Auswahl. */
let pointHighlight = null;

/** Die Punkte, an denen die gewaehlten Bloecke haengen — fuer die Gegenrichtung. */
function selectedPoints() {
  const out = new Set();
  for (const phase of S.phases)
    for (const b of phase.blocks)
      if (b.selected) (b.points || []).forEach((id) => out.add(id));
  return out;
}

function renderPoints() {
  const filter = $("point-filter").value.trim().toLowerCase();
  // „ungenutzt" ist ein Filterwort: die Reste einer Aufnahme auf einen Blick.
  const onlyUnused = filter === "ungenutzt";
  const listEl = S.points.filter((p) => onlyUnused ? !p.usages : (!filter ||
      (p.name + " #" + p.id + " " + p.x + "," + p.y).toLowerCase().includes(filter)));
  const unused = S.points.filter((p) => !p.usages).length;
  $("points-count").textContent = (filter ? listEl.length + "/" : "") + S.points.length;
  const badge = $("points-unused");
  badge.hidden = !unused;
  badge.textContent = unused + " ungenutzt";
  const target = $("points");
  target.replaceChildren();
  if (!S.points.length) {
    target.appendChild(el("p", {class: "hint"},
      "Noch keine Punkte. Sie entstehen beim Aufnehmen und beim Setzen einer Stelle."));
    return;
  }
  const inUse = selectedPoints();
  for (const p of listEl) {
    target.appendChild(el("div", {
      class: "point" + (p.usages ? "" : " unused")
             + (p.id === pointHighlight ? " highlight" : "")
             + (inUse.has(p.id) ? " in-use" : ""),
      draggable: "true", "data-id": String(p.id),
      // Mit TAB erreichbar, ENTER/LEER wie der Klick — und danach steht der
      // Fokus wieder auf derselben Zeile, obwohl die Liste neu gezeichnet ist.
      tabindex: "0", role: "button", "aria-pressed": String(p.id === pointHighlight),
      "aria-label": "Punkt #" + p.id + " " + p.name + ", " + p.usages + "× verwendet",
      title: (p.source ? p.source + " · " : "") + "Klick zeigt die Blöcke, die diesen Punkt benutzen",
      onclick: () => { pointHighlight = pointHighlight === p.id ? null : p.id;
                       renderPoints(); renderPhases(); },
      onkeydown: (e) => {
        if ((e.key !== "Enter" && e.key !== " ") || e.target !== e.currentTarget) return;
        e.preventDefault();
        pointHighlight = pointHighlight === p.id ? null : p.id;
        renderPoints(); renderPhases();
        const again = document.querySelector('#points .point[data-id="' + p.id + '"]');
        if (again) again.focus();
      },
      ondragstart: (e) => { drag = {kind: "point", point: p.id};
                            e.dataTransfer.effectAllowed = "copy"; },
      ondragend: () => { drag = null; clearDropZone(); },
    },
      // Ohne aufgenommene Farbe bleibt das Feld LEER (nur Rahmen). Vorher stand
      // dort die Linienfarbe als Füllung — das behauptete eine Farbe, die nie
      // gemessen wurde, und der Farb-Trigger hängt an derselben Quelle.
      el("span", {class: "dot" + (p.color ? "" : " without"),
                  title: p.color ? "" : "keine Farbe aufgenommen",
                  style: p.color ? "background:" + p.color : ""}),
      el("span", {class: "nr"}, "#" + p.id),
      el("span", {class: "name", title: p.name}, p.name),
      el("span", {class: "xy"}, p.x + "," + p.y),
      // Der Zaehler: „4×" heisst, vier Bloecke ziehen mit, wenn der Punkt
      // umzieht; „0×" heisst, er ist ein Rest.
      el("span", {class: "uses" + (p.usages ? "" : " none"),
                  title: p.usages
                    ? p.usages + "× verwendet — löschen geht erst, wenn kein Block ihn mehr benutzt"
                    : "0× verwendet — ein Rest, der sich löschen lässt"}, p.usages + "×"),
      // Loeschen nur, woran nichts haengt: ein verwendeter Punkt liesse seine
      // Bloecke ins Leere zeigen. Dieselbe Regel wie im Werkzeug
      // (`_point_remove`); hier gibt es den Knopf deshalb gar nicht erst —
      // eine Kachel, die nichts tut, gibt es nicht. Eigener Klick, nicht der
      // der Zeile: der hebt die Verwendungen hervor. Verwendete Zeilen halten
      // den Platz frei, sonst stuenden Koordinaten und Zaehler je nach Zeile
      // an einer anderen Kante.
      p.usages ? el("span", {class: "point-delete-slot"}) : el("button", {
        class: "point-delete", title: "Punkt #" + p.id + " löschen",
        "aria-label": "Punkt #" + p.id + " löschen", draggable: "false",
        onclick: (e) => {
          e.stopPropagation();
          if (pointHighlight === p.id) pointHighlight = null;
          call("point_delete", {point_id: p.id});
        }}, icon("cross", 10))));
  }
  // Die Geste steht dran: `cursor: grab` liest niemand als Hinweis.
  target.appendChild(el("div", {class: "points-hint"},
    icon("drop"), "Ins Board ziehen = neuer Klick-Block · Klick = Verwendung zeigen"));
}

/* --------------------------------------------------------------------- Board */

/** Genau eine Karte ist mit TAB erreichbar: die gewählte, sonst die erste. */
function cardTabStop() {
  const cards = [...document.querySelectorAll("#phases .card")];
  const stop = cards.find((c) => c.classList.contains("selected")) || cards[0];
  for (const c of cards) c.tabIndex = c === stop ? 0 : -1;
  // Hatte eine Karte den Fokus, bekommt ihn nach dem Neuaufbau die gewählte —
  // sonst fiele er bei jeder Auswahl per Tastatur auf den Seitenanfang zurück.
  if (cardFocusOwed && stop) { cardFocusOwed = false; stop.focus(); }
}

let cardFocusOwed = false;

/* Pfeile wandern durch das Board (↑/↓ in der Phase, ←/→ in die Nachbarphase,
 * gleiche Zeile oder die letzte), ENTER/LEER wählt die Karte. Die Auswahl wandert
 * beim Pfeil gleich mit: der Inspektor rechts zeigt dann den Block, auf dem man
 * steht — Fokus ohne Auswahl wäre eine zweite Markierung, die nichts bedeutet. */
function cardKey(e, phase, block) {
  if (e.target !== e.currentTarget || e.altKey || e.ctrlKey || e.metaKey) return;
  let card = e.currentTarget;
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    const row = block.row + (e.key === "ArrowDown" ? 1 : -1);
    card = document.querySelector('#phases .card[data-phase="' + phase.index
                                  + '"][data-row="' + row + '"]');
  } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
    const lanes = [...new Set([...document.querySelectorAll("#phases .card")]
      .map((c) => Number(c.dataset.phase)))];
    const next = lanes[lanes.indexOf(phase.index) + (e.key === "ArrowRight" ? 1 : -1)];
    const rows = next === undefined ? []
      : [...document.querySelectorAll('#phases .card[data-phase="' + next + '"]')];
    card = rows[Math.min(block.row, rows.length - 1)] || null;
  } else if (e.key !== "Enter" && e.key !== " ") {
    return;
  }
  e.preventDefault();
  if (!card) return;
  selectedPhase = null;
  cardFocusOwed = true;
  return call("select", {phase: Number(card.dataset.phase), row: Number(card.dataset.row),
                         mode: "single"});
}

function renderPhases() {
  const target = $("phases");
  studioBoard();
  target.replaceChildren();
  if (!S.phases.some((p) => p.index === selectedPhase)) selectedPhase = null;
  // **Ein leeres Board sagt, wie man anfaengt.** Vorher stand links als
  // einziger Hinweis der umstaendlichste der drei Wege (CTRL+ALT+A im
  // Hauptprozess); die Aufnahme, die das Studio selbst starten kann, kam nicht
  // vor. Die Karte steht nur, solange keine Phase Bloecke hat.
  if (!S.phases.some((phase) => phase.blocks.length)) target.appendChild(startCard());
  const visible = S.phases.filter((phase) => phase.kind === "loop" ||
    phase.blocks.length || openSpecialPhases.has(phase.kind));
  for (const phase of visible) target.appendChild(renderPhase(phase));
  cardTabStop();

  const hiddenOne = S.phases.filter((phase) => phase.kind !== "loop" &&
    !phase.blocks.length && !openSpecialPhases.has(phase.kind));
  const creator = el("div", {class: "phase phases-create"},
    el("button", {class: "empty-zone", onclick: () => call("phase_append")}, "+ Phase"));
  for (const phase of hiddenOne) {
    const title = phase.kind === "init" ? "+ Startphase (einmal davor)"
                                       : "+ Abschlussphase (einmal danach)";
    creator.appendChild(el("button", {class: "empty-zone", onclick: () => {
      openSpecialPhases.add(phase.kind);
      renderPhases();
    }}, title));
  }
  target.appendChild(creator);
  renderPhaseNav(visible);
}

/* ------------------------------------------------------------ Phasenleiste */

/** Die Leiste über dem Board: jede sichtbare Phase als Kachel, ein Klick
 * scrollt hin. Dieselbe Menge wie im Board (`visible` aus `renderPhases`) —
 * eine leere START-Phase, die das Board ausblendet, steht auch hier nicht. */
function renderPhaseNav(visible) {
  const nav = $("phase-nav");
  const closed = $("editor-body").classList.contains("left-closed");
  nav.replaceChildren(
    el("button", {class: "btn quiet icon-only sidebar-toggle",
      title: closed ? "Sequenz und Punkte einblenden" : "Sequenz und Punkte ausblenden",
      "aria-label": "Linke Spalte", "aria-pressed": closed ? "true" : "false",
      onclick: () => setLeftClosed(!closed)},
      icon("sidebar", 14)),
    // **Kompakt oder Details — eine Wahl, keine Folge der Fensterbreite.** Bei
    // 1399 px standen sechs Phasen nebeneinander, bei 1400 px zwei: wer eine
    // lange Sequenz umsortiert, verlor beim Vergrössern des Fensters genau die
    // Übersicht, für die er es vergrössert hatte. Unter 1400 px ist das Board
    // ohnehin kompakt; der Knopf steht deshalb nur darüber.
    el("button", {class: "btn quiet icon-only density-toggle" + (boardCompact ? " on" : ""),
      title: boardCompact ? "Blöcke wieder mit Ziel und Wartezeit zeigen"
                          : "Kompakt: nur Kopfzeilen, mehr Phasen nebeneinander",
      "aria-label": "Kompakt", "aria-pressed": boardCompact ? "true" : "false",
      onclick: () => setBoardCompact(!boardCompact)},
      icon("rows", 14)),
    el("span", {class: "phase-nav-sep"}));
  for (const phase of visible) {
    const label = phase.name;
    nav.appendChild(el("button", {
      class: "phase-nav-chip" + (phase.index === selectedPhase ? " selected" : ""),
      "data-kind": phase.kind, "data-phase": String(phase.index),
      title: label + " · " + countText(phase.blocks.length, "Block", "Blöcke")
             + (phase.kind === "loop" && phase.repeat > 1 ? " · ×" + phase.repeat + " je Zyklus" : "")
             + (phase.start ? " · ab " + phase.start : "") + " — anklicken scrollt hin",
      onclick: () => scrollToPhase(phase.index),
    },
      el("span", {class: "p-dot"}),
      el("span", {class: "p-label"}, label),
      el("span", {class: "p-count"}, String(phase.blocks.length))));
  }
  // Nur das „+": mit „Phase" daneben lief die Leiste bei vier Phasen im
  // Standardfenster über, und hinter den Phasen ist klar, was dazukommt.
  nav.appendChild(el("button", {class: "phase-nav-chip add",
    title: "Neue Loop-Phase am Ende anlegen", "aria-label": "Phase hinzufügen",
    onclick: async () => {
      await call("phase_append");
      const last = S.phases.filter((p) => p.kind === "loop").pop();
      if (last) scrollToPhase(last.index);
    }}, icon("plus", 10)));
  updateBoardEdges();
}

/** Scrollt das Board so, dass die Phase ganz zu sehen ist, und laesst ihren
 * Kopf kurz aufleuchten. */
function scrollToPhase(index) {
  const column = document.querySelector('.phase[data-phase="' + index + '"]');
  if (!column) return;
  const board = $("board");
  const left = column.offsetLeft - 20;
  board.scrollTo({left: Math.max(0, left), behavior: "smooth"});
  column.classList.remove("flash");
  void column.offsetWidth;   // Animation neu anstossen, auch beim zweiten Klick
  column.classList.add("flash");
  setTimeout(() => column.classList.remove("flash"), 1300);
}

/** Welche Phasen gerade zu sehen sind — fuer die Leiste und die Kanten. */
function updateBoardEdges() {
  const board = $("board");
  if (!board || $("editor-body").hidden) return;
  const box = board.getBoundingClientRect();
  const columns = [...document.querySelectorAll("#phases > .phase[data-phase]")];
  for (const column of columns) {
    const r = column.getBoundingClientRect();
    // „Zu sehen" heisst: mindestens ein nennenswerter Streifen, nicht ein
    // Pixel am Rand.
    const seen = r.right > box.left + 40 && r.left < box.right - 40;
    const chip = document.querySelector('.phase-nav-chip[data-phase="' + column.dataset.phase + '"]');
    if (chip) chip.classList.toggle("off", !seen);
  }
  // **Die Kanten sagen „da liegen noch PHASEN“** — gefragt werden deshalb die
  // Phasen, nicht die Bildlaufbreite. Hinter der letzten steht noch die
  // Spalte „+ Phase“; seit vier Phasen ins Standardfenster passen, stand der
  // Knopf ihretwegen auf der vierten und verdeckte deren Blockzahl, obwohl
  // keine Phase fehlte. Anlegen geht auch über das „+“ in der Leiste.
  const inner = board.clientWidth ? box.left + board.clientWidth : box.right;
  const moreLeft = columns.some((c) => c.getBoundingClientRect().left < box.left - 2);
  const moreRight = columns.some((c) => c.getBoundingClientRect().right > inner + 2);
  $("board-edge-left").hidden = !moreLeft;
  $("board-edge-right").hidden = !moreRight;
}

/** Eine Phase weiter nach links bzw. rechts — die erste, die nicht ganz zu sehen ist. */
function stepBoard(direction) {
  const board = $("board");
  const box = board.getBoundingClientRect();
  const columns = [...document.querySelectorAll("#phases > .phase")];
  const target = direction > 0
    ? columns.find((c) => c.getBoundingClientRect().right > box.right + 2)
    : columns.slice().reverse().find((c) => c.getBoundingClientRect().left < box.left - 2);
  if (!target) return;
  if (target.dataset.phase !== undefined) return scrollToPhase(Number(target.dataset.phase));
  board.scrollTo({left: target.offsetLeft - 20, behavior: "smooth"});
}

let boardCompact = false;

/* **Gemerkt wird über die Brücke, nie im Browser.** Das Fenster läuft im privaten
 * Modus: `localStorage` war beim nächsten Start leer, und Kompakt, Seitenleiste und
 * Markt-Legende standen jedes Mal wieder auf Anfang. */

/** Kompaktes Board auch im grossen Fenster. */
function setBoardCompact(compact) {
  studio.prefs.board = compact;
  studioSave();
  boardRemembered();
  if (S) render();
}

/** Seitenleiste des Editors ein- und ausblenden. */
function setLeftClosed(closed) {
  studio.prefs.left = closed;
  studioSave();
  boardRemembered();
  if (S) renderPhases();
}

/** Was von Board und Legende gemerkt ist, auf die Seite bringen. */
function boardRemembered() {
  const p = studio.prefs;
  boardCompact = !!(p.board ?? p.compact);
  $("editor-body").classList.toggle("board-compact", boardCompact);
  $("editor-body").classList.toggle("left-closed", !!p.left);
  marketHidden = new Set(Array.isArray(p.legend) ? p.legend : []);
}

/** Name und die beiden Eigenschaften einer Loop-Phase als Felder — im
 * Phasen-Menü rechts. Der Kopf im Board zeigt nur, was sie ergeben (s.
 * `renderPhase`). */
function phaseFields(phase) {
  if (phase.kind !== "loop") return null;
  const name = el("input", {value: phase.name, title: "Name der Phase"});
  name.addEventListener("change", () => call("phase_set",
    {phase: phase.index, field: "name", value: name.value}));
  const reps = el("input", {type: "number", min: "1", value: phase.repeat,
                           title: "Wie oft diese Phase je Zyklus läuft — 1 = einmal"});
  reps.addEventListener("change", () => call("phase_set",
    {phase: phase.index, field: "repeat", value: Number(reps.value) || 1}));
  const start = el("input", {value: phase.start, placeholder: "HH:MM",
                             title: "Start erst ab dieser Uhrzeit"});
  start.addEventListener("change", () => call("phase_set",
    {phase: phase.index, field: "start", value: start.value}));
  // Das „×" wandert vor das Feld: ohne die Marke daneben muss die Zahl selbst
  // sagen, was sie ist. Gedämpft, nicht in Akzentfarbe — es beschriftet nur.
  //
  // Und es ist das EINZIGE „×" in dieser Zeile. Der Löschknopf trug einmal
  // eines, was hier schon als Verwechslung notiert war — der Skalieren-Knopf
  // hiess danach aber „Wartezeiten ×" und brachte es an derselben Stelle
  // wieder zurück: ein „×" am ENDE einer Beschriftung liest sich als
  // „wegmachen", nicht als „mal". Er steht jetzt unten bei den Sammel-Aktionen
  // und sagt, was er tut (s. u.); hier bleiben nur die beiden Eigenschaften
  // der Phase.
  //
  // **Beide Zeilen liegen auf DEMSELBEN Raster** (`auto-fit`, min. 118 px —
  // dieselbe Regel wie `button-pair` darunter). Vorher war das hier ein
  // `flex` mit fest getippten 70 und 74 px: die Zeile hörte bei rund 60 % auf,
  // während die Knopfzeile darunter über die volle Breite ging. Zwei Zeilen
  // mit verschiedenen Kanten übereinander lesen sich als Versehen, und die
  // beiden Felder waren ausserdem *fast* gleich breit — nah genug, dass es
  // wie ein Rundungsfehler aussieht, statt wie eine Absicht.
  //
  // Damit die halbe Breite auch etwas trägt, bekommen sie ihre Beschriftung:
  // „× 1" und ein leeres „HH:MM" sagten bis dahin nur im Tooltip, was sie
  // sind — und ein Tooltip ist keine Beschriftung.
  //
  // Der Name steht darüber über die ganze Breite: er ist länger als eine Zahl,
  // und im Kopf wird er gekürzt — hier soll er ganz zu lesen sein.
  return el("div", {class: "column"},
    el("label", {class: "field"}, "Name der Phase", name),
    el("div", {class: "phase-tool"},
      el("label", {class: "field"}, "Läufe je Zyklus", reps),
      el("label", {class: "field"}, "Start ab Uhrzeit", start)));
}

/** Die Sammel-Aktionen einer Phase. Ort wie bei `phaseFields()`: im
 * Phasen-Menü rechts. */
function phaseBulk(phase) {
  // **Was auf ALLE Blöcke der Phase wirkt, steht beieinander** — und nur, wenn
  // es welche gibt. Das Skalieren stand vorher zwischen Wiederholungen und
  // Startzeit, also zwischen zwei Feldern, die die Phase BESCHREIBEN, während
  // es selbst jeden Block darin ändert. Ohne Blöcke hatte es ausserdem nichts
  // zu tun und stand trotzdem da.
  if (!phase.blocks.length) return null;
  // Gefragt wird jede Karte, nicht `S.selection.phase`: die Auswahl darf über
  // mehrere Phasen reichen, und eine ganz gewählte Phase muss nicht die sein,
  // in der zuletzt geklickt wurde.
  const all = phase.blocks.every((b) => b.selected);
  // `button-pair`, nicht `row` mit `grow`: für „mehrere Knöpfe teilen sich
  // eine Zeile" gibt es genau eine Antwort im Haus, und sie bricht um, statt
  // die Beschriftung abzuschneiden, sobald eine Spalte unter 118 px fiele.
  const bulk = el("div", {class: "button-pair phase-all"},
    el("button", {class: "btn quiet",
      title: all ? "Nur diese Phase abwählen"
                 : "Alle Blöcke dieser Phase wählen · STRG+Klick nimmt sie dazu",
      onclick: (e) => call("phase_selection",
                           {phase: phase.index, add: e.ctrlKey || e.metaKey})},
      all ? "Auswahl aufheben" : "Alle Blöcke wählen"));
  // In JEDER Phase dieselbe Knopfzeile: auch die Zeiten von START und
  // ABSCHLUSS lassen sich skalieren, und seit Phasen ihre Art wechseln
  // können, wäre eine Zeile, die je nach Art anders aussieht, eine Sonderform.
  bulk.appendChild(el("button", {
    class: "btn quiet",
    title: "Alle Wartezeiten dieser Phase mit einem Faktor multiplizieren",
    onclick: () => {
      const factor = window.prompt("Wartezeiten mit welchem Faktor multiplizieren?", "1.0");
      if (factor !== null) call("phase_scale", {phase: phase.index, factor: factor});
    }}, "Zeiten skalieren …"));
  return bulk;
}

function renderPhase(phase) {
  // **Jeder Phasenkopf ist anklickbar, auch START und ABSCHLUSS** — rechts
  // steht dann das Phasen-Menü (`renderPhaseInspector`): Art umstellen,
  // duplizieren, verschieben, löschen. Die Art stand kurz als Auswahl IM Kopf
  // und nahm dem Namen den Platz („Sammeln Ev…"); was man selten tut, gehört
  // in den Inspektor, nicht in jede Spalte.
  //
  // **Der Kopf ist EINE Zeile und als Ganzes ein Knopf** (Design vom
  // 06.12.2026, Vorschlag „Mehr Dichte"). Er trug Namensfeld, „Läufe je
  // Zyklus", „Start ab Uhrzeit", „Alle Blöcke wählen" und „Zeiten skalieren"
  // — rund 130 px hoch, und im Standardfenster (1600 × 1000) waren damit nur
  // sieben Blöcke je Phase zu sehen und die dritte Phase angeschnitten. Was
  // man selten tut, steht jetzt im Phasen-Menü rechts (`renderPhaseInspector`),
  // auch der Name: als Feld im Kopf war er fast die ganze Fläche, und ein
  // Klick darauf setzte den Cursor, statt das Menü zu öffnen, in dem die
  // übrigen Felder stehen.
  const phaseSelected = phase.index === selectedPhase;
  const choose = () => { selectedPhase = phase.index; call("selection_clear"); };
  const label = phase.name + (phase.kind === "init" ? " · einmal davor"
                              : phase.kind === "end" ? " · einmal danach" : "");
  const count = countText(phase.blocks.length, "Block", "Blöcke");
  // Kein „×N" als Marke neben einem Feld: bei einer Loop-Phase stünde der
  // Wert sonst zweimal da. Die Zusammenfassung ist nur zum Lesen, gesetzt wird
  // im Phasen-Menü. Das „×" steht VOR der Zahl — am Ende einer Beschriftung
  // liest es sich als Schliesskreuz.
  // Bei START und ABSCHLUSS steht dort „einmal“: hinter dem Namen schnitt der
  // Zusatz ihn im kompakten Board ab („ABSCHLUSS · ein…“).
  const summary = phase.kind !== "loop" ? "einmal"
    : [phase.repeat > 1 ? "×" + phase.repeat : "", phase.start ? "ab " + phase.start : ""]
        .filter(Boolean).join(" · ");
  const head = el("div", {
    class: "phase-header " + phase.kind + (phaseSelected ? " selected" : ""),
    role: "button", tabindex: "0", "aria-pressed": String(phaseSelected),
    "aria-label": label + " · " + count + (summary && phase.kind === "loop" ? " · " + summary : ""),
    title: label + " · " + count
           + (phase.kind === "loop" && phase.repeat > 1 ? " · ×" + phase.repeat + " je Zyklus" : "")
           + (phase.start ? " · ab " + phase.start : "")
           + "\nKlick: rechts umbenennen, Läufe und Startzeit setzen, umstellen, verschieben"
           + (phase.kind === "loop" ? " · Entf löscht sie" : ""),
    onclick: choose,
    onkeydown: (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      e.preventDefault();
      choose();
    }},
    el("span", {class: "phase-name"}, phase.name),
    summary ? el("span", {class: "phase-summary"}, summary) : null,
    // Die nackte Zahl wie in der Phasenleiste darüber; ausgeschrieben nahm
    // „Blöcke" dem Namen ein Drittel der Zeile. Im kompakten Board steht die
    // Zahl in einer eigenen Zeile, dort ist Platz für das Wort.
    el("span", {class: "phase-count"}, String(phase.blocks.length),
       el("span", {class: "phase-count-unit"},
          phase.blocks.length === 1 ? " Block" : " Blöcke")));

  const column = el("div", {class: "phase", "data-phase": String(phase.index)}, head);
  if (studio.folded.has(phase.index)) {
    column.classList.add("ux-folded");
    column.append(studioButton("Ausklappen",()=>{studio.folded.delete(phase.index);renderPhases();}));
    return column;
  }
  phase.blocks.forEach((block, i) => {
    column.appendChild(dropZone(phase.index, i));
    column.appendChild(renderCard(phase, block));
  });
  column.appendChild(dropZone(phase.index, phase.blocks.length));
  column.appendChild(el("button", {
    class: "empty-zone",
    onclick: () => call("block_append", {phase: phase.index}),
    ondragover: (e) => { if (drag) { e.preventDefault(); highlight(e.currentTarget); } },
    ondragleave: () => clearDropZone(),
    ondrop: (e) => drop(e, phase.index, phase.blocks.length),
  }, phase.blocks.length ? "+ Block" : "leer — Block anlegen oder Punkt herziehen"));
  return column;
}

/** Einfügestelle zwischen zwei Karten: nur ein Strich, der aufleuchtet. */
function dropZone(phase, row) {
  return el("div", {
    class: "dropzone",
    ondragover: (e) => { if (drag) { e.preventDefault(); highlight(e.currentTarget); } },
    ondragleave: () => clearDropZone(),
    ondrop: (e) => drop(e, phase, row),
  });
}

function highlight(n) {
  if (activeDropZone === n) return;
  clearDropZone();
  activeDropZone = n;
  n.classList.add("active");
}

function clearDropZone() {
  if (activeDropZone) activeDropZone.classList.remove("active");
  activeDropZone = null;
}

function drop(e, phase, row) {
  e.preventDefault();
  e.stopPropagation();
  clearDropZone();
  const what = drag;
  drag = null;
  if (!what) return;
  if (what.kind === "point") call("point_insert", {phase: phase, row: row, point: what.point});
  else call("drag", {from_phase: what.phase, from_row: what.row,
                      to_phase: phase, to_row: row});
}

/** Das Etikett einer Kartenzeile (`_lines` in der Brücke) als Tooltip. */
const ROW_TITLES = {STELLE: "Stelle", WARTE: "Wartezeit vor dem Block", TASTE: "Taste",
                    SCAN: "Scan", BEREICH: "Bereich"};
function rowTitle(key) {
  return ROW_TITLES[key] || key;
}

function renderCard(phase, block) {
  // Der Titel steht in der Kopfzeile, nicht im Leib: dort traegt er die Typfarbe
  // mit und steht NEBEN dem Typ statt darunter — eine Zeile weniger pro Karte,
  // und bei 50 Karten untereinander ist das der Unterschied.
  // Die Farbe des Punkts steht an seiner Stelle (erste Zeile) — bei JEDEM
  // Block, der einen Punkt hat, nicht nur an der Farb-Bedingung. Beim
  // Überfliegen unterscheidet man Karten an der Farbe des Knopfs, nicht an
  // vierstelligen Koordinaten.
  //
  // **Ziel und Wartezeit teilen sich EINE Zeile, ohne Etikettenspalte**
  // (Design vom 06.12.2026). Vorher stand jede Zeile mit Etikett (STELLE,
  // WARTE, …) in einem zweispaltigen Raster: eine Karte war rund 90 px hoch,
  // und im Standardfenster passten sieben Blöcke je Phase untereinander. Die
  // Etiketten sagten dabei fast nur Bekanntes noch einmal: die Art des Ziels
  // (Stelle, Taste, Scan, Bereich) steht schon im farbigen Kopf, „wartet
  // bis …" und „sonst: …" sagen selbst, was sie sind. Die einzige Zahl, die
  // ohne Etikett rätselhaft wäre — „0.5s" —, bekommt die Uhr davor. Das
  // Etikett bleibt als Tooltip und für Sprachausgaben (`title`) an der Zeile.
  const body = el("div", {class: "card-body"});
  const waitRow = block.rows.find((z) => z.label === "WARTE");
  const mainRow = block.rows.find((z) => z.label !== "WARTE");
  const line = el("div", {class: "card-line"});
  if (mainRow) {
    // Die Farbe des Punkts steht vor der ersten Zeile, und die Brücke gibt
    // sie nur, wenn diese Zeile die STELLE ist (`_block_json`).
    if (block.point_color) {
      line.appendChild(el("span", {class: "swatch", style: "background:" + block.point_color,
                                   title: "Farbe des Punkts " + block.point_color}));
    }
    line.appendChild(el("span", {class: "card-main", title: rowTitle(mainRow.label)},
                        mainRow.text));
  }
  if (waitRow) {
    line.appendChild(el("span", {class: "card-wait", title: rowTitle(waitRow.label)},
                        icon("clock", 11), waitRow.text));
  }
  if (mainRow || waitRow) body.appendChild(line);

  if (block.color_swatch) {
    body.appendChild(el("div", {class: "card-color", title: "Farb-Bedingung"},
      el("span", {class: "swatch", style: "background:" + block.color_swatch}),
      block.color_text));
  }
  if (block.else_text) {
    // Ein ELSE ohne Bedingung feuert nie — auf der Karte stuende es sonst als
    // Zusage da („sonst: Schritt überspringen"), die nichts einloest.
    body.appendChild(el("div", {class: "card-else" + (block.else_applies ? "" : " dead"),
                                title: "ELSE — was statt dessen passiert"},
      block.else_text + (block.else_applies ? "" : " · greift nie")));
  }

  // **Kein Auswahl-Häkchen mehr.** Es sagte dasselbe wie der Amber-Ring um die
  // Karte, nur kleiner — und es konnte nichts, was STRG+Klick nicht auch kann
  // („dazu" ist derselbe Befehl). Dazu kam eine Zweideutigkeit über den ganzen
  // Baum: im Scans-Reiter heisst ein Kästchen „gehört dazu" bzw. „ist an", hier
  // hiess es „ist gerade gewählt". Zwei Bedeutungen für dasselbe Bedienelement,
  // und die Karte trug beide Zeichen gleichzeitig. Was die Gesten sind, steht
  // jetzt am Titel der Karte statt in einem Kästchen, das man erst anfassen
  // muss, um es zu verstehen.
  // Ein Ring in Punktfarbe — nicht Amber, denn es ist keine Auswahl —, wenn
  // dieser Block den in der Liste angeklickten Punkt benutzt.
  const usesPoint = pointHighlight !== null && (block.points || []).includes(pointHighlight);
  const ring = usesPoint ? ((S.points.find((p) => p.id === pointHighlight) || {}).color
                            || "var(--muted)") : "";
  return el("div", {
    class: "card" + (block.selected ? " selected" : "") + (usesPoint ? " uses-point" : ""),
    style: usesPoint && !block.selected ? "box-shadow:0 0 0 2px " + ring : null,
    // **Das Board ist EIN Tabstopp** (s. `cardTabStop()`): die gewählte Karte,
    // sonst die erste. Pfeile wandern, ENTER/LEER wählt — so bleibt auch eine
    // Sequenz mit fünfzig Blöcken mit wenigen Tabstopps bedienbar.
    tabindex: "-1", role: "button", "aria-pressed": String(!!block.selected),
    "aria-label": block.label + (block.title ? ": " + block.title : "")
      + " · " + phase.name + ", Block " + (block.row + 1),
    "data-phase": String(phase.index), "data-row": String(block.row),
    onkeydown: (e) => cardKey(e, phase, block),
    // Typ und Titel vorneweg: im kleinen Fenster ist der Titel gekürzt und
    // die Typ-Marke weg, und der Tooltip ist dann der Ort, an dem beides steht.
    title: block.label + (block.title ? " · " + block.title : "") + "\n"
           + "Klick wählt · STRG+Klick nimmt dazu oder heraus · "
           + "SHIFT+Klick wählt bis hierher · Ziehen sortiert um",
    draggable: "true",
    onclick: (e) => {
      selectedPhase = null;
      return call("select", {
        phase: phase.index, row: block.row,
        mode: e.ctrlKey || e.metaKey ? "add" : (e.shiftKey ? "area" : "single")});
    },
    ondragstart: (e) => { drag = {kind: "block", phase: phase.index, row: block.row};
                          e.dataTransfer.effectAllowed = "move"; },
    ondragend: () => { drag = null; clearDropZone(); },
    ondragover: (e) => {
      if (!drag) return;
      e.preventDefault();
      const r = e.currentTarget.getBoundingClientRect();
      const bottom = e.clientY > r.top + r.height / 2;
      const line = bottom ? e.currentTarget.nextElementSibling
                           : e.currentTarget.previousElementSibling;
      if (line && line.classList.contains("dropzone")) highlight(line);
    },
    ondrop: (e) => {
      const r = e.currentTarget.getBoundingClientRect();
      drop(e, phase.index, block.row + (e.clientY > r.top + r.height / 2 ? 1 : 0));
    },
  },
    // Die Schriftfarbe kommt mit der Typfarbe aus der Bruecke (`ink`): fest
    // dunkel fiel sie auf den dunklen Typfarben durch (Boss-Watcher 2,2:1).
    //
    // `titled` und das Quadrat gelten nur im kleinen Fenster (styles.css,
    // „Kleines Fenster"): dort fällt der Leib weg, und mit ihm die Farbe des
    // Punkts — sie wandert als Quadrat in den Kopf, und die Typ-Marke weicht
    // dem Titel, weil die Kopffarbe den Typ schon sagt. Ohne Titel bleibt sie
    // stehen, sonst stünde dort gar nichts.
    el("div", {class: "card-header" + (block.title ? " titled" : ""),
               style: "background:" + block.color + ";color:" + block.ink},
      block.point_color ? el("span", {class: "swatch card-point",
                                      style: "background:" + block.point_color}) : null,
      el("span", {class: "card-type"}, block.label),
      block.title ? el("span", {class: "card-title"}, block.title) : null,
      block.checks ? el("span", {class: "badge-small", title: "prüft nach der Aktion nach"},
                        "prüft") : null,
      // Der Haltepunkt steht auf der Karte, nicht nur im Inspektor: „wo hält
      // es an" ist die Frage, die man beim Überfliegen von fünfzig Karten hat.
      block.breakpoint ? el("span", {class: "badge-small breakpoint",
                                     title: "Haltepunkt — der Lauf hält vor diesem Block an"},
                            icon("pause", 10), "halt") : null,
      // Die Warnmarke ist die Sprungmarke: sie waehlt den Block UND stellt
      // den Fokus ins Feld, das fehlt — einen Klick von der Reparatur, nicht drei.
      block.warning ? el("button", {class: "badge-small warn jump",
        title: "Klick: Block wählen und das fehlende Feld öffnen",
        onclick: (e) => { e.stopPropagation();
          goTo({view: "editor", phase: phase.index, row: block.row, focus: block.focus}); }},
        block.warning, " →") : null,
      el("span", {class: "card-nr"}, pad2(block.row + 1))),
    body);
}

/** Zwei Wege zu einer Sequenz, der erste ist der schnellere. Der Knopf links öffnet
 *  das Werkzeug: er hiess „Aufnahme starten“, und gestartet wurde nichts. */
function startCard() {
  const loop = S.phases.find((p) => p.kind === "loop");
  return el("div", {class: "start-card"},
    el("div", {class: "start-head"}, el("b", {}, "Noch keine Blöcke")),
    el("div", {class: "start-ways"},
      el("div", {class: "start-way primary"},
        el("div", {class: "start-way-title"}, icon("record"), el("b", {}, "Aufnehmen")),
        el("span", {}, "Einmal im Spiel vorspielen: Klicks, Tasten und Wartezeiten " +
                       "werden zu Blöcken."),
        el("button", {class: "btn primary", onclick: () => toolsOpen("recording")},
          icon("record"), "Zur Aufnahme")),
      el("div", {class: "start-way"},
        el("div", {class: "start-way-title"}, icon("plus"), el("b", {}, "Von Hand bauen")),
        el("span", {}, "Block anlegen, dann rechts die Stelle mit der Maus setzen."),
        el("button", {class: "btn", onclick: () => loop
            ? call("block_append", {phase: loop.index}) : call("phase_append")},
          icon("plus"), loop ? "Ersten Block anlegen" : "Erste Phase anlegen"))),
    el("button", {class: "btn quiet start-import", onclick: () => setView("share", true)},
      "Oder eine Sequenz importieren"));
}

/* -------------------------------------------------------- Ansicht: Sequenzen */

/** Zeitstempel (Sekunden) als „TT.MM.JJJJ HH:MM“.
 *
 * Von Hand statt `toLocaleString()`: das Fenster erbt seine Locale von der
 * WebView, und die muss nicht die der Konsole sein. Ein Datum, das mal
 * deutsch und mal amerikanisch herum steht, liest man zweimal falsch. */
function timestamp(seconds) {
  if (!seconds) return "—";
  const d = new Date(seconds * 1000);
  return pad2(d.getDate()) + "." + pad2(d.getMonth() + 1) + "." + d.getFullYear() +
         " " + pad2(d.getHours()) + ":" + pad2(d.getMinutes());
}

/** Eine Phasenfarbe aus dem Stylesheet (`--init` / `--loop` / `--end`).
 *
 * Der Balken setzt seine Segmente per Inline-Stil (die Breite ist gerechnet).
 * Die Farbe trotzdem aus `:root` zu holen haelt die Palette an einer Stelle;
 * gemerkt, weil `getComputedStyle` sonst je Sequenzkarte dreimal liefe. */
const _phaseColors = {};
function phaseColor(kind) {
  if (!(kind in _phaseColors)) {
    _phaseColors[kind] = getComputedStyle(document.documentElement)
      .getPropertyValue("--" + kind).trim() || "#64748B";
  }
  return _phaseColors[kind];
}

/** START / Loop-Phasen / ABSCHLUSS als Segmente, Breite nach Blockzahl.
 *
 * Leere Phasen fallen raus: ein Segment der Breite 0 sagt nichts, kostet aber
 * eine Luecke. Die Phasenfarben sind dieselben wie ueberall sonst. */
function phaseBar(s) {
  const parts = [{n: s.init, color: phaseColor("init"), what: "START: " + s.init}]
    .concat((s.phases || []).map((p) => ({n: p.steps, color: phaseColor("loop"),
      what: p.name + ": " + p.steps + (p.steps === 1 ? " Block ×" : " Blöcke ×") + p.repeat +
           (p.start ? " ab " + p.start : "")})))
    .concat([{n: s.end, color: phaseColor("end"), what: "ABSCHLUSS: " + s.end}]);
  const totalSum = parts.reduce((a, t) => a + t.n, 0) || 1;
  return el("div", {class: "bar"}, parts.filter((t) => t.n).map((t) =>
    el("span", {style: "flex:" + t.n / totalSum + ";background:" + t.color, title: t.what})));
}

/* Filter und Sortierung der Uebersicht — Oberflaechenzustand wie `view`:
 * sie aendern nichts an den Daten und ueberleben den Reiterwechsel. */
let seqFilter = "";
let seqOrder = "changed";
const SEQ_ORDERS = [["changed", "zuletzt geändert"], ["run", "zuletzt gelaufen"],
                    ["name", "Name"]];

function seqSorted(listEl) {
  const wanted = seqFilter.trim().toLowerCase();
  const rows = listEl.filter((s) => !wanted ||
    (s.name + " " + (s.description || "")).toLowerCase().includes(wanted));
  const by = {
    changed: (a, b) => (b.changed || 0) - (a.changed || 0),
    run: (a, b) => ((b.last_run && b.last_run.begin) || 0)
                 - ((a.last_run && a.last_run.begin) || 0),
    name: (a, b) => a.name.localeCompare(b.name, "de", {numeric: true}),
  }[seqOrder] || (() => 0);
  return rows.sort(by);
}

/** „1 Klick", „2 Klicks" — Zahl und Wort in der passenden Form. Ein festes
 *  „Klicks" las sich bei 1 falsch, eine Klammer („Stelle(n)") bei jeder Zahl
 *  holprig; beides stand an rund dreissig Stellen der Seite. */
function countText(n, one, many) {
  return n + " " + (n === 1 ? one : many);
}

/** „vor 2 Stunden" — die Frage an ein Datum in der Uebersicht ist „ist das
 *  die aktuelle?", und die beantwortet eine Spanne schneller als ein Stempel.
 *  Der genaue Zeitpunkt steht im Tooltip. */
function sinceText(seconds) {
  if (!seconds) return "—";
  const diff = Math.max(0, Date.now() / 1000 - seconds);
  if (diff < 60) return "gerade eben";
  if (diff < 3600) return "vor " + Math.round(diff / 60) + " Min.";
  if (diff < 86400) { const h = Math.round(diff / 3600); return "vor " + h + (h === 1 ? " Stunde" : " Stunden"); }
  if (diff < 86400 * 14) { const d = Math.round(diff / 86400); return "vor " + d + (d === 1 ? " Tag" : " Tagen"); }
  return timestamp(seconds).slice(0, 10);
}

async function renderSequenceList() {
  const target = $("view-sequences");
  const listEl = await ask("sequence_list");
  // Zwischen Frage und Antwort kann umgeschaltet worden sein — dann gehoert
  // die Antwort in eine Ansicht, die niemand mehr ansieht.
  if (view !== "sequences") return;
  target.replaceChildren();
  if (!listEl || !listEl.length) {
    // grid-column: sonst stünde der Text in der ersten Spalte des Rasters und
    // wäre auf einem breiten Fenster in die linke Ecke gequetscht.
    target.append(emptyState("Noch keine Sequenz", "Im Spiel vorspielen oder Block für Block bauen.",
      el("button", {class: "btn primary", onclick: () => toolsOpen("recording")}, icon("record"), "Aufnehmen"),
      el("button", {class: "btn", onclick: () => { setView("editor", true); switchSequence("new"); }},
         icon("plus"), "Von Hand bauen")), studioRestore());
    return;
  }
  // Ab einem Dutzend Sequenzen braucht die Uebersicht Filter und Ordnung;
  // die Leiste steht immer, damit sie nicht erst auftaucht, wenn es eng ist.
  const filter = el("input", {placeholder: "filtern…", autocomplete: "off",
    value: seqFilter, oninput: (e) => { seqFilter = e.target.value; renderSequenceList(); }});
  target.appendChild(el("div", {class: "seq-toolbar"},
    filter,
    el("div", {class: "segment"}, SEQ_ORDERS.map(([key, text]) =>
      el("button", {class: key === seqOrder ? "on" : "",
        onclick: () => { seqOrder = key; renderSequenceList(); }}, text)))));
  target.append(studioLibrary(listEl));
  const rows = seqSorted(listEl).filter(s=>(!studio.group||folderName(s)===studio.group)
    && (!studio.onlyFavorites||studio.prefs.favorites[s.name]));
  if (!rows.length) {
    target.appendChild(el("p", {class: "empty", style: "grid-column:1/-1"},
      "Keine Sequenz passt zu „" + seqFilter + "“."));
  }
  for (const s of rows) target.appendChild(seqCard(s));
  target.append(studioRestore());
  // Der Fokus bleibt im Filter — jeder Tastendruck baut die Liste neu.
  if (document.activeElement !== filter && seqFilter) {
    filter.focus();
    filter.setSelectionRange(filter.value.length, filter.value.length);
  }
}

/** Eine Sequenz als Karte — mit FESTEN Zeilen, damit die Karten sich einmessen.
 *
 * **Jede Karte legt dieselben fünf Zeilen an, auch leere.** Vorher liess eine
 * fehlende Notiz alles darunter hochrutschen: bei drei Karten nebeneinander lag
 * dann der Phasenbalken der einen auf Höhe der Kennzahlen der anderen, und die
 * Übersicht war keine mehr. Mit `subgrid` teilen sich alle Karten einer Reihe
 * die Zeilenhöhen (siehe `.seq-card` im Stylesheet) — dafür muss jede Zeile
 * aber DA sein, sonst rutscht der Rest wieder eine Stelle nach oben. */
function seqCard(s) {
  const cardEl = el("div", {class: "seq-card" + (s.open ? " open" : "") +
                                  (s.broken ? " broken" : "")});
  cardEl.appendChild(el("div", {class: "seq-header"},
    el("span", {class: "seq-name"}, s.name),
    s.open ? el("span", {class: "num", style: "color:var(--accent)"}, "offen") : null));

  // Zeile 2: Notiz bzw. Warnung. Eine defekte Datei hat weder Balken noch
  // Kennzahlen — die Zeilen bleiben trotzdem stehen, damit die Nachbarkarten
  // nicht verrutschen.
  const text = el("div", {class: "seq-text"});
  if (s.broken) {
    text.appendChild(el("p", {class: "seq-warn"},
      "Nicht ladbar, die Datei ist beschädigt: " + s.file));
  } else {
    if (s.description) text.appendChild(el("p", {class: "seq-note"}, s.description));
    if (s.warnings && s.warnings.length) {
      text.appendChild(el("p", {class: "seq-warn"},
        "Scan fehlt: " + s.warnings[0] +
        (s.warnings.length > 1 ? " und " + (s.warnings.length - 1) + " weitere" : "")));
    }
  }
  cardEl.appendChild(text);
  cardEl.appendChild(el("div", {class: "seq-bar"},
    s.broken ? null : phaseBar(s)));
  cardEl.appendChild(el("div", {class: "seq-numbers"}, s.broken ? null : [
    el("span", {class: "num"}, s.steps + (s.steps === 1 ? " Block" : " Blöcke")),
    el("span", {class: "num"}, s.phases.length + (s.phases.length === 1 ? " Loop-Phase" : " Loop-Phasen")),
    // „1 Zyklen" stand hier — der Plural sass im Code, dieselbe Falle wie
    // einmal „Item-Scann".
    el("span", {class: "num"}, s.cycles ? s.cycles + (s.cycles === 1 ? " Zyklus" : " Zyklen") : "endlos")]));

  // Wann geaendert, wann zuletzt gelaufen und wie es ausging — das Datum stand
  // vorher HINTER dem Pfad, also bei jedem realen Pfad hinter dem „…".
  const run = s.last_run;
  cardEl.appendChild(el("div", {class: "seq-history"}, s.broken ? null : [
    el("span", {class: "seq-history-label"}, "GEÄNDERT"),
    el("span", {title: timestamp(s.changed)}, sinceText(s.changed)),
    el("span", {class: "seq-history-label"}, "LETZTER LAUF"),
    run ? el("span", {title: run.file},
            sinceText(run.begin) + " · " + repDuration(run.duration) + " · " +
            run.clicks + (run.clicks === 1 ? " Klick " : " Klicks "),
            el("span", {class: "seq-run-badge" + (run.timeouts ? " warn" : " ok")},
              run.timeouts ? run.timeouts + "× Timeout" : "ohne Timeout"))
        : el("span", {class: "small"}, "kein Session-Log")]));

  // Zwei Knöpfe teilen sich gleiche Spalten (`button-pair`): „Öffnen" und
  // „Löschen" sind verschieden lang, und zwei verschieden breite Knöpfe
  // nebeneinander lesen sich als zwei Rangstufen. Bei einer defekten Datei
  // bleibt die erste Spalte leer statt zu verschwinden — sonst säße das
  // Löschen dort, wo bei den Nachbarkarten das Öffnen steht.
  // Der Pfad schrumpft auf den Ordnernamen: der Rest ist bei jeder Karte
  // derselbe, und ganz steht er im Tooltip.
  const folder = String(s.file).replace(/[\\/]sequence\.json$/, "").split(/[\\/]/).pop();
  cardEl.appendChild(el("div", {class: "seq-footer"},
    el("span", {class: "small mono grow", title: s.file}, folder + "/"),
    el("div", {class: "button-pair"},
      // Kopieren = Ordner kopieren, samt Scans und Vorlagen. Der Fall ist
      // „dasselbe Spiel in einem zweiten Fenster".
      s.broken ? el("span", {}) : el("button", {class: "btn quiet",
        title: "Ordner samt Scans, Vorlagen und Bildern kopieren",
        onclick: async () => {
          const answer = await ask("sequence_duplicate", {name: s.name});
          if (answer) setStatus({text: answer.message, kind: answer.ok ? "ok" : "warn"});
          renderSequenceList();
        }}, "Duplizieren"),
      // Öffnen geht über den vorhandenen Befehl, nicht über einen neuen: dann
      // greift auch die vorhandene Rückfrage bei ungespeicherten Änderungen.
      s.broken ? el("span", {}) : el("button", {
        class: "btn" + (s.open ? "" : " primary"), disabled: s.open,
        onclick: async () => {
          if (await switchSequence("load", {name: s.name})) setView("editor");
        },
      }, s.open ? "geöffnet" : "Öffnen"),
      el("button", {
        class: "btn danger quiet", disabled: s.open,
        title: s.open
          ? "Erst eine andere Sequenz laden — sonst legt der nächste Druck auf "
            + "Speichern den Ordner wieder an."
          : "In den Papierkorb, samt Scans und Bildern",
        onclick: () => askDelete(s),
      }, "Löschen"))));
  if (!s.broken) cardEl.append(studioCardTools(s));
  return cardEl;
}

/** Die Rückfrage vor dem Löschen — mit dem, was wirklich weggeht.
 *
 * Eine Sequenz ist eine Besitzeinheit: Scans, Vorlagen und gemerkte Bildschirme
 * liegen in ihrem Ordner. „Sequenz löschen?" allein verschwiege den halben
 * Umfang, und der ist genau das, was man hinterher vermisst. */
function askDelete(s) {
  // Das Wort kommt fertig gebeugt aus der Bruecke. Ein angehaengtes "n" ergab
  // "2× Item-Scann" — deutsche Mehrzahl ist keine Regel fuer eine Zeile hier.
  const parts = (s.scope || []).map((u) => u.count + "× " + u.word);
  showQuestion({
    kind: "seq_delete",
    target: s.name,
    title: "„" + s.name + "“ löschen?",
    text: "Kommt" + (parts.length ? " samt " + parts.join(", ") : "")
      + " in den Papierkorb unten auf dieser Seite.",
    proceed_label: "Löschen",
  });
}

/* --------------------------------------------------------- Ansicht: Live-Run */

let runPolling = null;
let runWasRunning = false;

/** Der schnelle Takt läuft nur, solange der Reiter offen ist.
 *
 * Ein Fenster, das im Hintergrund alle 500 ms eine Datei liest, tut das die
 * ganze Nacht — und die Datei liegt auf derselben Platte, auf die der Worker
 * gerade schreibt. Daneben gibt es den langsamen Puls (s.u.), der nur die eine
 * Frage stellt: hat gerade ein Lauf angefangen? */
function setRunPolling(on) {
  if (runPolling) { clearInterval(runPolling); runPolling = null; }
  if (!on) return;
  renderRun();
  runPolling = setInterval(renderRun, 500);
}

/** Springt beim Start eines Laufs von selbst in die Live-Ansicht — aber nur,
 * wenn DIESES Fenster ihn gestartet hat (`z.own`, entschieden in der Brücke).
 *
 * Nur auf der Flanke (nichts → laeuft), nicht solange etwas laeuft: sonst kaeme
 * man waehrend eines Durchgangs nicht mehr in den Editor zurueck. Ein Lauf aus
 * einem Zeitplan, dem Fernstart oder per Hotkey riss einen vorher mitten aus
 * der Eingabe; er zeigt sich jetzt an der Lampe, am Tooltip des Reiters und
 * einmal in der Statuszeile. */
function runEdge(z) {
  const active = !!(z && z.active);
  if (active && !runWasRunning && view !== "run") {
    if (z.own) setView("run");
    else setStatus({kind: "info", text: "„" + (z.sequence || "?") + "“ läuft — "
                                         + "zu sehen im Reiter Live-Run."});
  }
  runWasRunning = active;
  const tab = document.querySelector('.tab[data-view="run"]');
  if (tab) tab.title = active ? "Live-Run — läuft: " + (z.sequence || "?") : "Live-Run";
  const button = $("btn-run");
  // Die Beschriftung steht in einem eigenen Element: bei kleinem Fenster
  // bleibt nur das Symbol (`.btn-text`), und der Tooltip sagt den Rest.
  // Speichern meint die OFFENE Sequenz, Stoppen den LAUFENDEN Durchgang —
  // läuft eine andere als die offene, trägt der Knopf deren Namen, damit vor
  // dem Klick klar ist, was angehalten wird.
  const open = (S && S.name) || "";
  const running = active ? (z.sequence || "") : "";
  const label = !active ? "Starten"
    : running && running !== open ? "„" + running + "“ stoppen" : "Stoppen";
  button.replaceChildren(icon(active ? "stop" : "play"),
                         el("span", {class: "btn-text"}, label));
  button.title = active ? "Lauf von „" + (running || "?") + "“ stoppen"
                        : "„" + (open || "Sequenz") + "“ starten";
  button.classList.toggle("danger", active);
  button.setAttribute("aria-label",button.title);
  if (running && running!==open) button.append(el("span",{class:"ux-running"},running));
  // Die Lampe am Reiter: dass etwas laeuft, sieht man auch aus dem Editor.
  $("tab-run-lamp").classList.toggle("on", active);
}

/** Einen Lauf-Befehl abschicken, nachfassen — und melden, wenn niemand zuhört. */
async function sendRun(command, extra) {
  if (["start", "start_manual", "schedule"].includes(command)
      && !await startCheck(command, extra)) return;
  await launchRun(command, extra);
}

async function launchRun(command, extra) {
  await call("run_command", Object.assign({command: command}, extra || {}));
  runFollowUp();
  mailboxFollowUp();
}

/** Vor dem Start: geht es gar nicht, springt die Ansicht zur Lücke. Geht es mit
 * Lücken, fragt sie. Beides aus derselben Liste wie der Überblick (`S.issues`).
 *
 * Hier öffnete sich die ganze Simulation mit zwei Hauptknöpfen, der Grund stand
 * ganz unten — und „Trotzdem starten" lehnte danach die Brücke ab. */
async function startCheck(command, extra) {
  const say = (text) => setStatus({kind: "warn", text: text});
  if (!S.phases.some((p) => p.blocks.length)) {
    setView("editor", true);
    say("Noch keine Blöcke zum Starten.");
    return false;
  }
  const stop = S.issues.find((i) => i.level === "stop");
  if (stop) {
    await goTo(stop.target);
    say(stop.where + ": " + stop.text + ".");
    return false;
  }
  const gaps = S.issues.filter((i) => i.level === "ask");
  if (!gaps.length) return true;
  const lines = gaps.slice(0, 4).map((i) => i.where + " — " + i.text);
  if (gaps.length > 4) lines.push("… und " + (gaps.length - 4) + " mehr");
  showQuestion({kind: "start", title: "Trotzdem " + (command === "schedule" ? "planen?" : "starten?"),
    text: lines.join("\n"), proceed_label: command === "schedule" ? "Trotzdem planen" : "Trotzdem starten",
    save: true, save_label: "Dorthin", target: gaps[0].target, run: [command, extra]});
  return false;
}

/** Was wurde aus dem Befehl? Abgelehnt, oder hört gar niemand zu?
 *
 * Der Hauptprozess leert den Briefkasten beim Lesen. Liegt der Befehl nach zwei
 * Sekunden immer noch da, ist keiner da — dann darf im Fenster nicht
 * „gestartet" stehen bleiben. Sagt er Nein, stand der Grund bis dahin nur in
 * seiner Konsole, und die ist ausgeblendet.
 *
 * Steht als eigener Baustein da, weil es **jeden** Briefkasten-Befehl betrifft
 * und nicht nur die Laufsteuerung. Bei der Klick-Runde fehlte er, und dort ist
 * die Folge die unangenehmste: die Statuszeile meldete „gestartet", die Ansicht
 * blieb auf „NICHT GESTARTET" — und man steht im Spiel und klickt eine Runde
 * lang gegen niemanden. */
function mailboxFollowUp() {
  const stamp = statusStamp;
  for (const ms of [300, 700, 1300, 2000]) {
    setTimeout(async () => {
      if (statusStamp !== stamp) return;
      const answer = await ask("command_answer");
      // Hat inzwischen jemand anders etwas gemeldet, wuerde diese Antwort die
      // frischere Meldung ueberschreiben.
      if (!answer || statusStamp !== stamp) return;
      if (answer.refused) setStatus({kind: "warn", text: answer.refused + "."});
      else if (answer.pending && ms === 2000) {
        setStatus({kind: "warn", text: "Kein Hauptprozess erreichbar. Der Befehl verfällt."});
      }
    }, ms);
  }
}

/** Sofort nachsehen, statt auf den nächsten Puls zu warten.
 *
 * Der Hauptprozess holt seinen Briefkasten alle 250 ms; bis der Lauf steht und
 * die Statusdatei liegt, vergeht knapp eine Sekunde. Ohne dieses Nachfassen
 * bliebe die Ansicht nach einem Druck auf „Starten" bis zu zwei Sekunden
 * unbeeindruckt stehen — und genau in dieser Lücke drückt man ein zweites Mal.
 */
function runFollowUp() {
  for (const ms of [400, 900, 1600]) {
    setTimeout(async () => runEdge(await ask("run_status")), ms);
  }
}

function edgePulse() {
  setInterval(async () => {
    if (view === "run") return;      // dort fragt schon der schnelle Takt
    runEdge(await ask("run_status"));
  }, 2000);
}

/** Zwei Stellen, vorn mit Null aufgefüllt: 5 → „05“. */
function pad2(n) {
  return String(n).padStart(2, "0");
}

/** Ganze Sekunden als „2:05“ bzw. „1:23:45“. Gerundet wird beim Aufrufer: eine
 *  laufende Uhr rundet ab (`duration`), eine Summe aus dem Log rundet
 *  (`repDuration`) — dieselbe Form, zwei Rundungen. */
function clockText(whole) {
  const h = Math.floor(whole / 3600), m = Math.floor((whole % 3600) / 60), s = whole % 60;
  return h ? h + ":" + pad2(m) + ":" + pad2(s) : m + ":" + pad2(s);
}

/** Sekunden als „2:05“ bzw. „1:23:45“, abgerundet — wie eine laufende Uhr. */
function duration(seconds) {
  return clockText(Math.max(0, Math.floor(seconds)));
}

/** Restzeit knapp: unter zehn Sekunden mit Zehntel, darüber ganze Sekunden. */
function remainingTime(seconds) {
  const s = Math.max(0, seconds);
  return (s < 10 ? s.toFixed(1) : String(Math.round(s))) + " s";
}

function hexColor(rgb) {
  return "#" + rgb.map((n) => pad2(Math.max(0, Math.min(255, Math.round(n)))
                                   .toString(16))).join("");
}

/** Ein Farbfeld mit Beschriftung — schraffiert, wenn nichts gemessen wurde. */
function colorChip(text, rgb) {
  return el("div", {class: "piece"},
    el("span", {class: "swatch" + (rgb ? "" : " empty"),
                style: rgb ? "background:" + hexColor(rgb) : ""}),
    el("span", {class: "mono"}, text + (rgb ? " " + rgb.join(",") : " —")));
}

/** Worauf der laufende Block gerade wartet.
 *
 * „seit 12 s" allein beantwortet die Frage nicht: bei 15 s Wartezeit ist das
 * fast geschafft, bei 300 s Timeout gerade erst angefangen.
 *
 * Heruntergezaehlt wird hier, aus den absoluten Zeitstempeln der Statusdatei —
 * mit Restwerten aus dem Worker ruckelte die Anzeige in dessen Sekundentakt. */
function waitBox(w, now) {
  if (!w) return null;
  const remaining = w.until ? Math.max(0, w.until - now) : null;
  // „Knapp" meint knapp vor dem TIMEOUT — eine Warnung. Eine ablaufende
  // Wartezeit ist keine: die soll ablaufen, und amber daneben hiesse Alarm, wo
  // alles nach Plan läuft.
  const tight = w.kind === "color" && remaining !== null && remaining <= 5;
  const boxEl = el("div", {class: "waiting kind-" + (w.kind === "color" ? "color" : "time") +
                                   (tight ? " tight" : "")});

  if (w.kind === "color") {
    boxEl.appendChild(el("div", {class: "header"},
      el("span", {class: "grow"},
         (w.until_gone ? "wartet, bis die Farbe weg ist" : "wartet auf die Farbe") +
         " bei (" + w.point.join(",") + ")"),
      el("span", {class: "small mono"}, "seit " + duration(now - w.since))));
    boxEl.appendChild(livePixelBox(w, "soll"));
  } else {
    boxEl.appendChild(el("div", {class: "header"},
      el("span", {class: "grow"}, (w.text || "wartet") +
         (w.point ? " · (" + w.point.join(",") + ")" : "")),
      el("span", {class: "remainder"}, remaining === null ? "" : "noch " + remainingTime(remaining))));
    // Auch bei einer reinen Wartezeit steht der Ausschnitt um die Stelle da,
    // die danach dran ist — dieselbe Frage wie beim Farb-Warten („steht da,
    // wo gleich geklickt wird, das Richtige?"), nur ohne Urteil über den
    // Ablauf: gewartet wird so oder so die volle Zeit. Deshalb heisst die
    // Soll-Farbe hier „Punkt" und nicht „soll".
    if (w.point) boxEl.appendChild(livePixelBox(w, "Punkt"));
  }

  if (remaining !== null) {
    boxEl.appendChild(bar(now - w.since, w.until - w.since));
  }
  if (w.kind === "color") {
    boxEl.appendChild(el("span", {class: "small"}, remaining === null
      ? "ohne Timeout — wartet, bis die Farbe stimmt"
      : "Timeout in " + remainingTime(remaining) + " · danach " + (w.after_value || "—")));
  } else if (remaining !== null) {
    boxEl.appendChild(el("span", {class: "small"}, "von " + remainingTime(w.total || 0)));
  }
  return boxEl;
}

/** Live-Ausschnitt plus Soll/Ist-Farbe einer Stelle — für Farb- UND Zeitwarten.
 *
 * Eine Funktion für beide Kästen: sonst zeigte das Zeitwarten dieselbe Stelle
 * in einer zweiten Gestalt, und eine Korrektur am einen ginge am anderen
 * vorbei. Ohne Bild (kein Pillow) bleiben die Zahlen allein stehen. */
function livePixelBox(w, targetLabel) {
  const match = w.distance !== null && w.distance !== undefined &&
                  w.distance <= w.tolerance;
  // Das Ziel hängt an der Richtung: bei `until_gone` ist ein Treffer genau das,
  // worauf NICHT gewartet wird — dieselbe Zahl, umgekehrte Bedeutung.
  const fulfilled = w.until_gone ? !match : match;
  const details = el("div", {class: "grow"},
    el("div", {class: "color-pair"},
      colorChip(targetLabel, w.target),
      colorChip("jetzt", w.actual),
      w.distance === null || w.distance === undefined
        ? el("span", {class: "small"}, w.target ? "nicht messbar" : "keine Punktfarbe")
        : el("span", {class: "badge-match" + (fulfilled ? "" : " beside")},
             "Δ " + w.distance + " · " +
             (match ? "im Toleranzbereich" : "ausserhalb") + " (" + w.tolerance + ")")));
  // Das Bild steht links neben den Zahlen: es beantwortet die Anschlussfrage
  // („was ist da statt dessen zu sehen?"), nicht dieselbe.
  return w.image
    ? el("div", {class: "pixel-box"},
        el("div", {class: "live-pixel"},
          el("div", {class: "frame"}, el("img", {src: w.image, alt: ""})),
          el("span", {class: "sign"}, "LIVE-PIXEL")),
        details)
    : details;
}

function bar(actual, target) {
  const share_pct = target > 0 ? Math.max(0, Math.min(1, actual / target)) : 0;
  return el("div", {class: "progress"}, el("span", {style: "width:" + share_pct * 100 + "%"}));
}

/** Alle Phasen des Laufs nebeneinander, die laufende breit.
 *
 * Die Liste kommt aus dem Laufstatus, nicht aus der geoeffneten Sequenz: laufen
 * kann eine ganz andere. Fehlt sie, bleibt es bei der einen laufenden Phase.
 *
 * „Abgeschlossen" gilt innerhalb des laufenden Zyklus — im naechsten Durchgang
 * sind dieselben Loop-Phasen wieder ausstehend. */
function phaseStrip(z, finished) {
  const currentOne = z.phase_pos;
  const listEl = Array.isArray(z.phases) && z.phases.length
    ? z.phases
    : [{name: z.phase || "—", kind: "loop", repeat: z.repeat || 1}];
  const pos = currentOne === undefined || currentOne === null || !Array.isArray(z.phases)
    ? 0 : currentOne;

  return el("div", {class: "phase-strip"}, listEl.map((p, i) => {
    // In der Zusammenfassung laeuft nichts mehr: die Stelle, an der Schluss
    // war, ist markiert, nicht "gerade dran". Sonst behauptete die Leiste einen
    // Lauf, den es nicht mehr gibt.
    const running = i === pos && !finished;
    const tile = el("div", {
      class: "phase-tile" + (running ? " running" : (i < pos ? " done" : ""))
             + (finished && i === pos ? " end-mark" : ""),
      "data-kind": p.kind || "loop",
    }, el("div", {class: "p-name"}, p.name || "—"));

    if (running) {
      tile.appendChild(el("div", {class: "row"},
        el("span", {class: "small mono grow"},
           "Durchlauf " + (z.pass_index || 1) + " / " + (z.repeat || 1)),
        el("span", {class: "small mono"},
           "Block " + (z.block || 0) + " / " + (z.blocks || 0))));
      tile.appendChild(bar(z.pass_index || 0, z.repeat || 1));
    } else if (finished && i === pos) {
      // Die Phase, in der Schluss war. „ausstehend" waere hier falsch (sie lief
      // ja) und „abgeschlossen" auch (sie kam nicht durch) — ausser der Lauf
      // ist regulaer bis zum Ende gekommen.
      tile.appendChild(el("div", {class: "p-position"},
        (z.reason || "").startsWith("alle Zyklen") ? "abgeschlossen" : "hier war Schluss"));
    } else if (i < pos) {
      tile.appendChild(el("div", {class: "p-position"}, "abgeschlossen"));
    } else {
      // Eine zeitgesteuerte Phase wartet nicht auf ihren Vorgänger, sondern auf
      // die Uhr — das ist der Unterschied zwischen „gleich" und „um 07:00".
      tile.appendChild(el("div", {class: "p-position"},
        p.start ? "wartet auf " + p.start : "ausstehend"));
    }
    return tile;
  }));
}

async function renderRun() {
  const z = await ask("run_status");
  runEdge(z);   // auch hier mitfuehren, sonst kippt die Flanke
  if (view !== "run") return;
  const target = $("view-run");
  target.classList.remove("ux-mini");
  target.replaceChildren();
  if (!z || !z.active) {
    if (z && z.countdown) {
      const now = Date.now() / 1000;
      target.appendChild(el("div", {class: "run-header"},
        el("span", {class: "lamp on"}),
        el("span", {class: "run-name"}, z.sequence || "(ohne Namen)"),
        el("span", {class: "num"}, "startet in " +
          remainingTime((z.target_time || now) - now))));
      target.appendChild(el("p", {class: "hint"},
        (z.after ? "Folgesequenz: '" + z.after + "' ist fertig. " : "") +
        "Geplant für " + new Date((z.target_time || now) * 1000).toLocaleString("de-CH")));
      target.appendChild(controls(false, z));
      return;
    }
    if (z && z.end) return renderSummary(target, z);
    // Leerzustand ehrlich beschriften statt mit Nullen füllen: eine Tafel voller
    // Nullen sieht aus wie ein Lauf, der nichts tut.
    target.appendChild(el("div", {class: "run-header"},
      el("span", {class: "lamp"}),
      el("span", {class: "run-name"},
         z && z.orphaned ? "Nicht sauber beendet" : "Es läuft gerade keine Sequenz")));
    // EIN Satz, nicht zwei: daneben stand am Knopf noch einmal fast dasselbe
    // („startet die gespeicherte Fassung …"), und man las beide, um den
    // Unterschied zu finden, den es nicht gab.
    target.appendChild(el("p", {class: "hint"}, z && z.orphaned
      ? "Der letzte Lauf wurde hart beendet. Ein neuer Start räumt das auf."
      : "Startet „" + (S ? S.name : "") + "“ und speichert vorher."));
    target.appendChild(controls(false, z));
    // **Die leere Fläche zeigt, was gleich laufen wird.** Vorher stand unter
    // den Knöpfen nichts — genau dort, wo im Lauf die Phasenleiste steht. Die
    // Vorschau hat dieselbe Gestalt, also erkennt man sie beim Start wieder.
    if (S && S.phases.some((p) => p.blocks.length)) target.appendChild(runPreview());
    return;
  }

  const now = Date.now() / 1000;
  // Die Pause steht im Warte-Zustand (`kind: pause`) — der Worker schreibt sie
  // von dort, wo er wartet. Vorher stand sie nirgends, und weil in der Pause
  // kein Lebenszeichen kam, hiess der Lauf nach fuenf Sekunden „KEIN HAUPTPROZESS".
  const paused = !!(z.waiting && z.waiting.kind === "pause");
  target.appendChild(el("div", {class: "run-header"},
    el("span", {class: "lamp on"}),
    el("span", {class: "run-name"}, z.sequence || "(ohne Namen)"),
    paused ? el("span", {class: "num summary-warn"}, "PAUSIERT") : null,
    // Ein Lauf, der mitten in der Sequenz eingestiegen ist, sagt es — sonst
    // sucht man die uebersprungenen Bloecke im Log.
    z.started_from ? el("span", {class: "num", title: "Alles davor wurde übersprungen"},
                        "ab " + z.started_from) : null,
    el("span", {class: "num"},
       "Zyklus " + (z.cycle || 0) + " / " + (z.cycles ? z.cycles : "∞")),
    el("span", {class: "num"}, "läuft " + duration(now - (z.start || now)))));

  // **Wartet der Lauf auf eine Entscheidung, steht die Tafel oben** — direkt
  // unter dem Kopf, vor allem anderen. Unter Block, Scan und Zählern lag sie bei
  // 960×540 ausser Sicht, und unter der Phasenleiste reichte eine breitere
  // Schrift, damit ihre Knöpfe hinter der Steuerleiste lagen.
  if (z.manual) target.appendChild(manualControls(z.manual));
  studioRun(target,z,now,paused);
  target.appendChild(phaseStrip(z));

  // Kopfzeile in der Typfarbe des laufenden Blocks — dieselbe Gestalt wie seine
  // Karte im Board, damit man ihn wiedererkennt statt ihn zu lesen. Ohne Typ
  // (alte Statusdatei) bleibt sie neutral statt eine Farbe zu erfinden.
  const counters = z.counters || {};
  // Links Block und darunter der letzte Scan — die Zähler rechts sind hoch,
  // und der Platz unter dem Block stand sonst leer, während die Karte erst
  // unterhalb der Zähler kam.
  target.appendChild(el("div", {class: "run-middle"},
    el("div", {class: "run-left"}, el("div", {class: "panel with-header"},
      el("div", {class: "card-header",
                 style: "background:" + (z.block_color || "#2A3245") +
                        ";color:" + (z.block_ink || "var(--text)")},
        el("span", {class: "card-type"}, z.block_badge || "AKTUELLER BLOCK"),
        el("span", {class: "card-title"}, z.block_title || "(ohne Namen)"),
        el("span", {class: "card-nr"},
           "Block " + (z.block || 0) + " / " + (z.blocks || 0))),
      el("div", {class: "panel-body"},
        el("div", {class: "card-row"}, z.block_label || ""),
        bar(z.block || 0, z.blocks || 1),
        el("span", {class: "small mono"},
           "seit " + duration(now - (z.block_since || now))),
        waitBox(z.waiting, now))),
      z.last_scan ? lastScanPanel(z.last_scan, now) : null),
    el("div", {class: "tile"},
      [["Klicks", "clicks"], ["Items", "items"], ["Tasten", "keys"],
       ["Timeouts", "timeouts"], ["Übersprungen", "skipped"],
       ["Neustarts", "restarts"]].map(([text, key]) =>
        el("div", {}, el("b", {}, String(counters[key] || 0)),
                      el("small", {}, text.toUpperCase()))))));

  target.appendChild(controls(true, z));
}

/** Die Phasen der offenen Sequenz, wie sie gleich laufen werden — dieselben
 * Kacheln wie die Phasenleiste im Lauf, nur alle „ausstehend". Gelesen wird
 * die Momentaufnahme des Editors: das ist die Sequenz, die „Starten" meint. */
function runPreview() {
  const phases = S.phases.filter((p) => p.blocks.length);
  const cycles = S.cycles ? S.cycles + (S.cycles === 1 ? " Zyklus" : " Zyklen")
                          : "endlos viele Zyklen";
  return el("section", {class: "run-preview"},
    el("div", {class: "row"},
      el("span", {class: "heading grow"}, "SO LÄUFT „" + S.name.toUpperCase() + "“"),
      el("span", {class: "small"}, cycles
        + (S.next_sequence ? " · danach „" + S.next_sequence + "“" : ""))),
    el("div", {class: "phase-strip"}, phases.map((p) => {
      const when = p.kind === "init" ? "einmal davor"
                 : p.kind === "end" ? "einmal danach"
                 : p.start ? "ab " + p.start
                 : p.repeat > 1 ? p.repeat + "× je Zyklus" : "einmal je Zyklus";
      return el("div", {class: "phase-tile", "data-kind": p.kind},
        el("div", {class: "p-name"}, p.name),
        el("div", {class: "p-position"},
           p.blocks.length + (p.blocks.length === 1 ? " Block" : " Blöcke") + " · " + when));
    })),
    S.dirty ? el("p", {class: "hint"},
      "Ungespeicherte Änderungen werden beim Starten gespeichert.") : null);
}

/** Das Bild, das der Scan ausgewertet hat, mit einem Rahmen je Slot.
 *
 * Dieselben Farben wie im Scans-Reiter, denn es ist dieselbe Frage auf
 * demselben Spielbild: grün erkannt, rot nichts erkannt; geklickt ist
 * zusätzlich gefüllt. Die Rahmen stehen in Prozent des Bildes, damit sie
 * mitskalieren, egal wie gross das Bild gezeichnet wird. */
function lastScanPicture(p) {
  const w = p.width || 1, h = p.height || 1;
  const pct = (v, total) => (v / total * 100).toFixed(3) + "%";
  return el("div", {class: "last-scan-picture"},
    el("img", {src: p.image, alt: "Was der Scan gesehen hat"}),
    ...(p.boxes || []).map((b) => el("div", {
      class: "last-scan-box " + (b.item ? "match" : "empty") + (b.clicked ? " clicked" : ""),
      style: "left:" + pct(b.x, w) + ";top:" + pct(b.y, h)
             + ";width:" + pct(b.w, w) + ";height:" + pct(b.h, h),
      title: b.slot + ": " + (b.item || "nichts erkannt") + (b.clicked ? " · geklickt" : ""),
    })));
}

/** Was der letzte Item-Scan gesehen hat — bis der nächste ihn überschreibt.
 *
 * Je Item eine Kachel, nicht je Slot: zwanzig Slots Erz sind „20×". Gezählt
 * wird alles Erkannte, auch was der Modus danach wegfiltert; ob geklickt
 * wurde, steht daneben und ist grün umrandet. Die Frage beim Hinsehen ist
 * „erkennt er, was da liegt?" — und die beantwortet die Kachel, der Klick ist
 * die zweite. */
function lastScanPanel(ls, now) {
  const missing = (ls.slots || 0) - (ls.recognized || 0);
  const panel = el("section", {class: "panel last-scan"},
    el("div", {class: "last-scan-head"},
      el("span", {class: "heading"}, "LETZTER ITEM-SCAN"),
      el("b", {}, ls.name || "(ohne Namen)"),
      el("span", {class: "small mono", title: timestamp(ls.at)},
         "vor " + duration(Math.max(0, now - (ls.at || now))))),
    el("p", {class: "hint"},
      countText(ls.slots || 0, "Slot", "Slots") + " gescannt · " + (ls.recognized || 0) + " erkannt"
      + (missing > 0 ? " · " + missing + " ohne Treffer" : "")
      + " · " + (ls.clicked || 0) + " geklickt"));
  const items = ls.items || [];
  const body = el("div", {class: "last-scan-body"});
  panel.appendChild(body);
  if (ls.picture && ls.picture.image) body.appendChild(lastScanPicture(ls.picture));
  if (!items.length) {
    body.appendChild(el("p", {class: "hint"},
      "Nichts erkannt — leer, oder die Items dort sind nicht gelernt."));
    return panel;
  }
  body.appendChild(el("div", {class: "last-scan-grid"}, items.map((e) =>
    el("div", {class: "last-scan-item" + (e.clicked ? " clicked" : ""),
               title: "Slots: " + (e.slots || []).join(", ")},
      e.image ? el("img", {src: e.image, alt: ""}) : el("span", {class: "last-scan-noimg"}),
      el("span", {class: "last-scan-name"}, e.item),
      el("span", {class: "small"},
        (e.slots || []).length + "×"
        + (e.clicked ? " · " + e.clicked + " geklickt" : "")
        + (e.category ? " · " + e.category : "") + " · P" + e.priority)))));
  return panel;
}

/** Der letzte Lauf, nachdem er fertig ist.
 *
 * Der Stand bleibt stehen, bis der naechste Start ihn ueberschreibt — sonst
 * waere die Ansicht genau dann leer, wenn man hinsieht. Dieselben Kacheln wie
 * im Lauf, nur mit festen statt mitlaufenden Zeitangaben. */
function renderSummary(target, z) {
  const counters = z.counters || {};
  // Warum es zu Ende ist, entscheidet die Farbe: durchgelaufen ist gruen,
  // von Hand gestoppt neutral, Notbremse rot. Eine Zusammenfassung, die bei
  // jedem Ausgang gleich aussieht, muss man lesen statt anzusehen.
  const reason = z.reason || "";
  const kind = reason.startsWith("Notbremse") ? "err"
            : reason.startsWith("alle Zyklen") ? "ok" : "warn";
  target.appendChild(el("div", {class: "run-header"},
    el("span", {class: "lamp done"}),
    el("span", {class: "run-name"}, z.sequence || "(ohne Namen)"),
    el("span", {class: "num summary-" + kind}, "beendet"),
    el("span", {class: "num"}, timestamp(z.end)),
    el("span", {class: "num"}, "lief " + duration(z.duration || 0))));

  target.appendChild(el("p", {class: "hint summary-" + kind},
    reason + " · " + (z.elapsed_cycles || 0) + " von " +
    (z.cycles ? countText(z.cycles, "Zyklus", "Zyklen") : "∞ Zyklen")));

  if (z.phases && z.phases.length) target.appendChild(phaseStrip(z, true));
  if (z.last_scan) target.appendChild(lastScanPanel(z.last_scan, Date.now() / 1000));

  target.appendChild(el("div", {class: "tile"},
    [["Klicks", "clicks"], ["Items", "items"], ["Tasten", "keys"],
     ["Timeouts", "timeouts"], ["Übersprungen", "skipped"],
     ["Neustarts", "restarts"]].map(([text, key]) =>
      el("div", {}, el("b", {}, String(counters[key] || 0)),
                    el("small", {}, text.toUpperCase())))));

  target.appendChild(controls(false, z));
}

/** Der Worker wartet wirklich auf diese Antworten; keine Konsolentaste.
 *
 * Dieselbe Tafel für zwei Anlässe: den manuellen Modus (hält vor JEDEM Block)
 * und einen Haltepunkt (hält vor DIESEM). Der Unterschied ist die dritte
 * Kachel — im Schrittmodus schaltet sie ihn aus („Normal weiter"), am
 * Haltepunkt schaltet sie ihn ein („Ab hier schrittweise"). Das Weiterlaufen
 * heisst am Haltepunkt „Weiter", denn es fragt danach nicht wieder.
 * „Stoppen“ steht in der Steuerleiste darunter, wo es immer steht. */
function manualControls(m) {
  const button = (text, action, cls, sym) => el("button", {
    class: "btn" + (cls ? " " + cls : ""),
    onclick: () => sendRun("manual_action", {action: action}),
  }, sym ? icon(sym) : null, text);
  const atBreakpoint = !!m.breakpoint;
  return el("section", {class: "panel manual-panel"},
    el("span", {class: "heading"}, atBreakpoint ? "HALTEPUNKT" : "MANUELLER SCHRITTMODUS"),
    el("b", {}, m.title || "Aktueller Block"),
    el("p", {class: "hint"}, m.action || ""),
    el("div", {class: "row", style: "gap:8px;flex-wrap:wrap"},
      button(atBreakpoint ? "Weiter" : "Ausführen", "run", "primary", "play"),
      button("Überspringen", "skip"),
      atBreakpoint ? button("Ab hier schrittweise", "step") : button("Normal weiter", "continue")));
}

/** Start/Pause/Stopp.
 *
 * Die Knöpfe führen nichts aus — dieses Fenster hat keinen Zugriff auf
 * `state.stop_event`. Sie legen einen Befehl ab, den der Hauptprozess in
 * derselben Schleife abholt wie seine Hotkeys (`mailbox.py`). Deshalb trägt
 * jeder Knopf sein Hotkey-Kürzel im Tooltip: es ist derselbe Weg, nur ohne
 * Fensterwechsel. Daneben stand „oder CTRL+ALT+S / CTRL+ALT+G“ — ohne zu
 * sagen, welches Kürzel zu welchem Knopf gehört, und drei von fünf fehlten.
 *
 * Die Knöpfe teilen sich gleiche Spalten (`run-buttons`): fünf Breiten nach
 * Textlänge nebeneinander lesen sich wie fünf Rangstufen.
 */
function controls(running, stamp) {
  const button = (text, command, cls, sym, title) => el("button", {
    class: "btn" + (cls ? " " + cls : ""),
    title: title || null,
    onclick: () => sendRun(command),
  }, sym ? icon(sym) : null, text);
  // Das sanfte Ende ist ein Zustand, kein einmaliger Befehl: bis der Zyklus
  // durch ist, läuft der Lauf scheinbar unverändert weiter. Der Knopf rastet
  // deshalb ein (`on`, derselbe Ring wie überall) — gesetzt aus dem
  // Laufstatus, also auch nach CTRL+ALT+F. Nicht gesperrt: `disabled` blasst
  // ihn auf 40 % ab, und genau dann sähe man den Zustand nicht.
  const finishing = !!(running && stamp && stamp.finishing);
  // **Fragt die Tafel gerade, entfallen Pause und Überspringen.** „Block
  // überspringen“ tat dort nichts, bis man „Weiter“ drückte, und dann fiel der
  // Block aus; „Pause“ hiess in dem Moment „weiter“.
  const going = running && !(stamp && stamp.manual);
  // **Starten sieht hier aus wie oben im Kopf** — gruen umrandet (`launch`).
  // Es stand hier amber gefuellt und oben gruen: zwei Gestalten fuer denselben
  // Befehl, und man fragt sich, ob sie Verschiedenes tun.
  const idle = !running && !(stamp && stamp.countdown);
  const buttons = el("div", {class: "button-pair run-buttons"},
    idle ? button("Starten", "start", "launch", "play",
                  "Startet die Sequenz und speichert vorher (CTRL+ALT+S)") : null,
    idle ? button("Schrittweise", "start_manual", "", "play",
                  "Startet und hält vor jedem Block an — du bestätigst jeden einzeln") : null,
    going ? button("Pause", "pause", "", "pause", "Anhalten und fortsetzen (CTRL+ALT+G)") : null,
    going ? button("Warten überspringen", "skip", "", null,
                     "Die laufende Wartezeit abkürzen (CTRL+ALT+K)") : null,
    going ? button("Block überspringen", "skip_step", "", null,
                     "Den ganzen Block samt Klick, Taste oder Scan überspringen "
                     + "(CTRL+ALT+SHIFT+K)") : null,
    running ? (finishing
      ? button("Wird abgeschlossen …", "finish", "on", "check",
               "Der Zyklus läuft noch zu Ende, dann die Abschlussphase. Stoppen bricht sofort " +
                 "ab.")
      : button("Zyklus abschliessen", "finish", "", "check",
               "Zyklus zu Ende führen, dann Abschlussphase und Stopp (CTRL+ALT+F)")) : null,
    running ? button("Stoppen", "stop", "danger", "stop", "Sofort anhalten (CTRL+ALT+S)") : null,
    !running && stamp && stamp.countdown ? button("Zeitplan abbrechen", "stop", "danger", "stop",
                                                  "Den geplanten Start verwerfen (CTRL+ALT+S)") : null);
  // `run-controls` klebt unten an der Ansicht (styles.css): bei kleinem
  // Fenster lag die Leiste zwei Bildschirmhöhen tiefer, und Pause oder Stopp
  // sind genau die Knöpfe, die man im Lauf nicht erst suchen darf.
  // Nur im Lauf: im Leerlauf stehen die Knöpfe ohnehin oben.
  const row = el("div", {class: "row" + (running ? " run-controls" : ""),
                         style: "gap:8px;flex-wrap:wrap"}, buttons);
  if (idle) {
    const time = el("input", {placeholder: "14:30 oder +30m", autocomplete: "off",
      style: "width:150px"});
    const plan = el("button", {class: "btn", onclick: () => {
      if (!time.value.trim()) {
        setStatus({kind: "warn", text: "Bitte eine Startzeit eingeben."});
        return;
      }
      sendRun("schedule", {time: time.value.trim()});
    }}, icon("clock"), "Start planen");
    row.append(el("span", {class: "divider"}), time, plan);
  }
  return row;
}

/* ----------------------------------------------------------------- Inspektor */

function pointList(current, withEmpty) {
  const values = S.points.map((p) => ({value: p.id, text: "#" + p.id + " " + p.name +
                                                        " (" + p.x + "," + p.y + ")"}));
  if (withEmpty || current === null || current === undefined) {
    values.unshift({value: "", text: "(kein Punkt)"});
  }
  return values;
}

/* Entf bzw. „löschen" auf der gewählten Phase. Bei START und ABSCHLUSS leert
 * die Brücke die Phase — und leer ist sie unsichtbar, also fällt sie hier auch
 * aus `openSpecialPhases`, sonst stünde eine leere Hülle da, die sich nicht
 * mehr wegbekommen lässt. */
function deleteSelectedPhase() {
  const phase = selectedPhase;
  const kind = S && S.phases[phase] ? S.phases[phase].kind : null;
  if (kind && kind !== "loop") openSpecialPhases.delete(kind);
  selectedPhase = null;
  return call("phase_delete", {phase: phase});
}

/* Steht rechts das Menü einer Phase? Nur, solange kein Block gewählt ist — ein
 * Klick auf einen Block ist die jüngere Absicht. */
function phaseInInspector() {
  return selectedPhase !== null && !!S && !S.block && !(S.selection && S.selection.count)
    && !!S.phases[selectedPhase];
}

/* Das Phasen-Menü: was man mit einer GANZEN Phase tut — selten genug, dass es
 * nicht in jeden Kopf gehört. Dort stand die Art kurz als Auswahl und nahm dem
 * Namen den Platz. Oben duplizieren und löschen: dieselben Knöpfe wie beim
 * Block, weil es dieselbe Frage ist, nur mit einem grösseren Gegenstand. */
function renderPhaseInspector(target, phase) {
  const kinds = S.phase_kinds || [];
  const own = kinds.find((k) => k.key === phase.kind) || {label: "", when: ""};
  const loop = phase.kind === "loop";
  $("insp-point").style.background = "var(--" + phase.kind + ")";
  $("insp-title").textContent = "PHASE · " + (loop ? phase.name.toUpperCase() : own.label);
  const copyBtn = $("btn-block-copy"), deleteBtn = $("btn-block-delete");
  copyBtn.disabled = !loop && !phase.blocks.length;
  copyBtn.title = "Phase duplizieren (STRG+D) — die Kopie ist eine Loop-Phase "
                  + "mit eigenen Punkten";
  deleteBtn.disabled = false;
  deleteBtn.title = loop ? "Phase löschen (Entf)"
    : own.label + " löschen (Entf) — die Blöcke gehen weg, die leere Phase "
      + "verschwindet; neu anlegen über „+ " + (phase.kind === "init"
        ? "Startphase" : "Abschlussphase") + "“";

  target.appendChild(el("p", {class: "hint"},
    countText(phase.blocks.length, "Block", "Blöcke") + " · läuft " + own.when
    + (loop && phase.repeat > 1 ? ", " + phase.repeat + "× je Zyklus" : "")
    + (loop && phase.start ? ", ab " + phase.start : "")));

  // **Name, Läufe, Startzeit und die Sammel-Aktionen stehen HIER, in jeder
  // Fenstergrösse.** Der Phasenkopf im Board zeigt nur, was sie ergeben, damit
  // man sieht, wie die Sequenz aussieht. Bis zum 06.12.2026 standen sie bei
  // voller Breite im Kopf und nur im kleinen Fenster hier (`.compact-only`) —
  // ein Kopf von 130 px, und dieselben Felder an zwei Orten je nach Breite.
  const fields = phaseFields(phase), bulk = phaseBulk(phase);
  if (fields || bulk) target.appendChild(el("div", {class: "column phase-props"}, fields, bulk));

  // Feste kurze Auswahl als Kacheln — dieselbe Regel wie beim Block-Typ. Die
  // markierte ist die eigene Art; ein belegtes START/ABSCHLUSS ist gesperrt.
  target.appendChild(heading("ART",
    "START läuft einmal am Anfang, ABSCHLUSS einmal am Ende. Beide gibt es nur einmal: ist eine " +
      "schon belegt, bleibt ihre Kachel gesperrt.", "phase-type"));
  target.appendChild(el("div", {class: "grid3"}, kinds.map((kind) => {
    const current = kind.key === phase.kind;
    const other = S.phases.find((p) => p.kind === kind.key);
    const busy = !current && kind.key !== "loop" && !!other && other.blocks.length > 0;
    return el("button", {
      class: "type-chip",
      style: "border-color:var(--" + kind.key + ")" + (current
        ? ";background:var(--" + kind.key + ");color:#0C0F14;font-weight:600" : ""),
      disabled: busy || (!current && !phase.blocks.length),
      title: current ? "läuft " + kind.when
        : busy ? kind.label + " hat schon Blöcke — erst dort umstellen oder leeren"
        : "Umstellen — läuft danach " + kind.when,
      onclick: () => { if (!current) call("phase_convert", {phase: phase.index, to: kind.key}); },
    }, kind.label);
  })));

  if (loop) {
    const loops = S.phases.filter((p) => p.kind === "loop");
    const at = loops.findIndex((p) => p.index === phase.index);
    target.appendChild(heading("REIHENFOLGE",
      "Die Loop-Phasen laufen von links nach rechts — das ist der Ablauf eines " +
      "Zyklus. START läuft immer davor, ABSCHLUSS immer danach; an ihnen vorbei " +
      "geht es nicht.", "phase-order"));
    target.appendChild(el("div", {class: "button-pair"},
      el("button", {class: "btn", disabled: at <= 0, title: "läuft danach früher im Zyklus",
                    onclick: () => call("phase_move", {phase: phase.index, delta: -1})},
         "← nach links"),
      el("button", {class: "btn", disabled: at >= loops.length - 1,
                    title: "läuft danach später im Zyklus",
                    onclick: () => call("phase_move", {phase: phase.index, delta: 1})},
         "nach rechts →")));
  }
  applyHelps(target);
}

/* **Ohne gewählten Block zeigt die rechte Spalte, was die Sequenz ausmacht.**
 * Vorher stand dort „Block anklicken, um ihn zu bearbeiten" über 700 px leerer
 * Fläche, daneben zwei gesperrte Knöpfe. Jetzt: die Blocktypen der Sequenz
 * (zugleich die Legende zu den Farben im Board), was Aufmerksamkeit braucht —
 * jeder Eintrag springt zum Block —, und die drei Gesten, die man kennen muss. */
function renderOverview(target) {
  const blocks = S.phases.flatMap((p) => p.blocks.map((b) => ({phase: p, block: b})));
  if (!blocks.length) {
    target.appendChild(el("div", {class: "empty"},
      el("span", {}, "Noch keine Blöcke")));
    return;
  }
  const counts = new Map();
  for (const {block} of blocks) counts.set(block.type, (counts.get(block.type) || 0) + 1);
  target.appendChild(heading("BLOCKTYPEN",
    "Dieselben Farben wie die Kopfzeilen der Karten im Board.", "overview-types"));
  target.appendChild(el("div", {class: "overview-types"},
    S.types.filter((t) => counts.has(t.key)).map((t) => el("div", {class: "overview-type"},
      el("span", {class: "overview-swatch", style: "background:" + t.color}),
      el("span", {class: "grow"}, t.label),
      el("span", {class: "mono small"}, String(counts.get(t.key)))))));

  // Was fehlt — dieselbe Liste, die der Start liest (`_issues` in der Brücke).
  const unused = S.points.filter((p) => !p.usages).length;
  target.appendChild(heading("BRAUCHT AUFMERKSAMKEIT",
    "Was Blöcken fehlt, und Punkte, die keiner benutzt.", "overview-issues"));
  if (!S.issues.length && !unused) {
    target.appendChild(el("p", {class: "hint overview-ok"}, icon("check"), " Nichts offen."));
  }
  for (const issue of S.issues) {
    target.appendChild(el("button", {class: "overview-issue", title: "Dorthin springen",
      onclick: () => goTo(issue.target)},
      icon("warn"), el("span", {class: "grow"}, el("b", {}, issue.where), " — " + issue.text),
      icon("arrow")));
  }
  if (unused) {
    target.appendChild(el("button", {class: "overview-issue",
      title: "In der Punkteliste nur die ungenutzten zeigen",
      onclick: () => {
        if ($("editor-body").classList.contains("left-closed")) setLeftClosed(false);
        $("point-filter").value = "ungenutzt";
        renderPoints();
        $("point-filter").focus();
      }},
      icon("warn"), el("span", {class: "grow"},
        el("b", {}, unused + (unused === 1 ? " Punkt" : " Punkte")), " ohne Verwendung"),
      icon("arrow")));
  }

  target.appendChild(heading("SO GEHT'S", "", "overview-how"));
  target.appendChild(el("div", {class: "overview-how"},
    el("div", {}, el("b", {}, "Klick"), " auf eine Karte — rechts bearbeiten"),
    el("div", {}, el("b", {}, "Ziehen"), " — umsortieren, auch in eine andere Phase"),
    el("div", {}, el("b", {}, "Punkt aus der Liste ins Board ziehen"), " — neuer Klick-Block"),
    el("div", {}, el("b", {}, "STRG+Klick"), " — mehrere wählen, dann alle auf einmal ändern"),
    el("button", {class: "btn quiet", onclick: () => toggleShortcuts(true)},
       "Alle Tastenkürzel (?)")));
  applyHelps(target);
}

function renderInspector() {
  const target = $("inspector");
  target.replaceChildren();
  const b = S.block;
  // Gezählt wird über ALLE Phasen: `rows` beschreibt nur die, in der zuletzt
  // geklickt wurde.
  const selected = S.selection.count || 0;

  $("btn-block-delete").disabled = selected === 0;
  $("btn-block-copy").disabled = selected === 0;
  // Im Überblick (nichts gewählt) gibt es nichts zu duplizieren oder zu
  // löschen — zwei gesperrte Knöpfe dort sind nur Rauschen.
  const nothing = selected === 0 && !phaseInInspector();
  $("btn-block-delete").hidden = nothing;
  $("btn-block-copy").hidden = nothing;
  $("btn-block-copy").title = "Auswahl duplizieren (STRG+D)";
  $("btn-block-delete").title = "Auswahl löschen (Entf)";
  if (phaseInInspector()) return renderPhaseInspector(target, S.phases[selectedPhase]);
  if (!b) {
    $("insp-point").style.background = "#2A3245";
    $("insp-title").textContent = selected > 1 ? selected + " BLÖCKE GEWÄHLT" : "ÜBERBLICK";
    if (selected > 1) {
      target.appendChild(el("div", {class: "bulk-editor"}, renderBulkEditor(selected)));
      applyHelps(target);
      return;
    }
    renderOverview(target);
    return;
  }

  const phase = S.phases[b.phase];
  $("insp-point").style.background = b.color;
  $("insp-title").textContent = "BLOCK " + pad2(b.row + 1) +
                                " · " + phase.name.toUpperCase();

  // --- Typ ---
  // Jede Kachel traegt ihre Farbe, nicht nur die gewaehlte: damit ist das Raster
  // zugleich die Legende zu den Farben im Board. Ringsum statt als Streifen
  // links, die gewaehlte zusaetzlich ausgefuellt. `border-color` steht im
  // style-Attribut und damit NACH dem `border`-Kurzformat aus .type-chip —
  // andersherum raeumte die Kurzform die Farbe wieder weg.
  target.appendChild(heading("BLOCK-TYP",
    "Die Farbe der Kachel ist auch die Farbe der Karte im Board.", "block-type"));
  target.appendChild(el("div", {class: "grid3"}, S.types.map((t) =>
    el("button", {
      class: "type-chip",
      style: "border-color:" + t.color +
             (t.key === b.type
               ? ";background:" + t.color + ";color:" + t.ink + ";font-weight:600"
               : ""),
      onclick: () => call("block_set_type", {type: t.key}),
    }, t.label))));

  // Die drei Klick-/Warte-Typen unterscheiden sich in genau zwei Eigenschaften.
  // Als Schalter steht diese Tabelle auf dem Schirm, statt im Kopf zu sein.
  if (b.type === "click" || b.type === "wait_click" || b.type === "wait") buildAction(target, b);

  // --- Gemeinsames ---
  if (b.type !== "screenshot") {
    // Der Name steht nur hier, wenn er dem SCHRITT gehört. Hat der Block einen
    // Punkt, gehört der Name dem Punkt — und dann steht er unten bei der Stelle,
    // zusammen mit Auswahl, Farbe und Koordinaten. Vorher stand oben „Name
    // (Punkt #1)" und weiter unten nochmal „Punkt": zweimal dieselbe Sache an
    // zwei Stellen, und man musste raten, welche die führende ist.
    if (b.point_id === null || b.point_id === undefined) {
      target.appendChild(field("Name", b.name, (v) => call("block_set", {field: "name", value: v})));
    }
    target.appendChild(el("div", {class: "grid2"},
      numberField("Wartezeit (s)", b.delay_before,
               (v) => call("block_set", {field: "delay_before", value: v}),
               {step: "0.1", min: "0"}),
      numberField("bis (0 = fest)", b.delay_max,
               (v) => call("block_set", {field: "delay_max", value: v}),
               {step: "0.1", min: "0"})));
  }

  // Der Haltepunkt gilt für JEDEN Typ — auch ein Screenshot kann die Stelle
  // sein, an der man einmal hinsehen will, bevor es weitergeht.
  target.appendChild(toggle("Haltepunkt — vor diesem Block anhalten", b.breakpoint,
    (on) => call("block_set", {field: "breakpoint", value: on}),
    "Der Lauf hält vor diesem Block an und fragt, im Live-Run oder in der Konsole. "
    + "CTRL+ALT+G heisst „weiter“. In einer Loop-Phase hält er in jedem Zyklus.", "breakpoint"));

  // Ein Warte-Block ohne Trigger beobachtet nichts — dann gibt es auch keine
  // Stelle zu zeigen.
  if (b.type === "click" || b.type === "wait_click" ||
      (b.type === "wait" && b.trigger !== "none")) buildPosition(target, b);
  if (b.type === "key") {
    target.appendChild(field("Taste", b.key_press,
      (v) => call("block_set", {field: "key_press", value: v}),
      {placeholder: "enter, space, f1", "data-key": "key"}));
  }
  buildScan(target, b);
  if (b.type === "screenshot") buildScreenshot(target, b);

  // Der Farb-Trigger fragt VOR dem Schritt und steht nur da, wo die Laufzeit ihn
  // auswertet: Klick, Warten und Taste. Scans und Screenshot kehren vorher um.
  //
  // Haengt trotzdem schon eine Bedingung dran, bleibt der Abschnitt sichtbar —
  // sonst waere sie unerreichbar.
  const withTrigger = b.type === "click" || b.type === "wait_click" ||
                     b.type === "wait" || b.type === "key";
  if (withTrigger || b.trigger !== "none") buildTrigger(target, b, withTrigger);
  buildVerification(target, b);
  buildElse(target, b);
  buildProbe(target, b);

  // Zuletzt, wenn alles im Dokument haengt: was aufgeklappt war, bleibt es. Der
  // Inspektor wird bei jeder Aenderung komplett neu gebaut — ohne diese Zeile
  // verschwindet eine gerade gelesene Erklaerung beim naechsten Klick irgendwo.
  applyHelps(target);
}

/** „Sitzt der Punkt da, wo ich denke?" — die Maus faehrt hin und sagt es.
 *
 * Nur bei Bloecken mit Stelle. Das Fenster sieht den Bildschirm nicht; der
 * Hauptprozess bewegt die Maus, misst die Farbe und schreibt das Ergebnis in
 * seine eigene Konsole. */
function buildProbe(target, b) {
  // Ein Block hat bis zu drei Stellen — Klick, Prüf-Pixel des Triggers und
  // ELSE-Klick —, und „sitzt das noch?" fragt man bei jeder. Angeboten wird
  // nur, was der Block wirklich hat.
  const positions = [];
  if (b.point_id !== null && b.point_id !== undefined)
    positions.push(["click", "Stelle", b.point_id]);
  if (b.trigger !== "none" && b.trigger_point !== null && b.trigger_point !== undefined)
    positions.push(["trigger", "Prüf-Pixel", b.trigger_point]);
  if (b.verify !== "none" && b.verify_point !== null && b.verify_point !== undefined)
    positions.push(["verify", "Nachprüf-Pixel", b.verify_point]);
  if (b.else_action === "click" && b.else_point !== null && b.else_point !== undefined)
    positions.push(["else", "ELSE-Klick", b.else_point]);
  const footer = el("div", {class: "insp-footer"});
  // Waehrend eine Aufnahme laeuft — diese oder die aus dem Werkzeuge-Reiter —
  // teilen sich Maus- und Tastatur-Hook nur EINEN Vorgang (`_block_if_recording`
  // auf der Hauptprozess-Seite lehnt eine zweite ab). Testen und Starten
  // wuerden ausserdem echte Klicks mitten in die Aufnahme setzen.
  const recording = insertRecordingActive || toolsRecordingStarted;
  if (insertRecordingActive) {
    footer.appendChild(el("div", {class: "tools-recording-state running"},
      el("span", {class: "tools-rec-point"}),
      el("div", {}, el("b", {}, "Aufnahme läuft"),
        el("span", {}, insertRecordingLabel)),
      el("button", {class: "btn danger", onclick: blockRecordStop},
        icon("stop"), "Stoppen")));
    const output = el("div", {class: "tools-recording-output", id: "insert-recording-output"});
    footer.appendChild(output);
    toolsFillRecordingOutput(output, insertRecordingLive, true);
  }
  footer.appendChild(el("button", {
    class: "btn wide",
    disabled: recording,
    title: "Führt diesen Block sofort aus — Wartezeit und Farb-Trigger werden übersprungen",
    onclick: () => call("block_test"),
  }, icon("play"), "Block einmal testen"));
  // Der Einstieg mitten in der Sequenz: alles davor wird uebersprungen (bei
  // einem Loop-Block auch INIT), ab hier laeuft sie wie ein normaler Start —
  // der zweite Zyklus wieder von vorn. Derselbe Nachlauf wie beim Start-Knopf:
  // die Lampe soll kippen, und ein fehlender Hauptprozess soll sich melden.
  footer.appendChild(el("button", {
    class: "btn wide launch",
    disabled: recording,
    title: "Startet bei diesem Block. Der nächste Zyklus beginnt wieder von vorn.",
    onclick: async () => { await call("block_start"); runFollowUp(); mailboxFollowUp(); },
  }, icon("play"), "Ab hier starten"));
  // Nimmt weitere Klicks/Tasten/Marker auf und fuegt sie genau zwischen diesen
  // Block und den naechsten ein — dieselbe Aufnahme wie CTRL+ALT+J, nur dass
  // stop_recording() sie in die bestehende Datei spleisst statt eine neue zu
  // bauen. Waehrend sie laeuft steht hier stattdessen die Tafel oben.
  if (!insertRecordingActive) {
    footer.appendChild(el("button", {
      class: "btn wide",
      disabled: toolsRecordingStarted,
      title: "Nimmt Klicks und Tasten auf und fügt sie hinter diesem Block ein",
      onclick: blockRecordStart,
    }, icon("record"), "Ab hier aufnehmen"));
  }
  // Blöcke einer anderen Sequenz dahinter einfügen — eine bewusste, einmalige
  // Kopie mit eigenen Punkten (`block_import`), kein Aufruf. Wer den Weg zur
  // Bank in drei Sequenzen braucht, baut ihn einmal und holt ihn sich.
  const others = (S.sequences || []).filter((n) => n !== S.name);
  if (others.length) {
    const source = el("select", {title: "Sequenz, deren Blöcke hinter diesem eingefügt werden"},
      el("option", {value: ""}, "aus Sequenz …"),
      ...others.map((n) => el("option", {value: n}, n)));
    footer.appendChild(el("div", {class: "button-pair"}, source,
      el("button", {
        class: "btn",
        disabled: recording,
        title: "Kopiert alle Blöcke der gewählten Sequenz hinter diesen, ohne ihre Scans",
        onclick: () => call("block_import", {name: source.value}),
      }, "Blöcke einfügen")));
  }
  for (const [which, text, point] of positions) {
    footer.appendChild(el("button", {
      class: "btn wide",
      onclick: () => call("point_show", {which: which}),
    }, icon("target"), text + " zeigen (#" + point + ")"));
  }
  target.appendChild(footer);
}

/** Startet die Einfüge-Aufnahme fuer den gewaehlten Block ("Ab hier aufnehmen").
 *
 * `block_record_start` prueft und speichert wie `block_start` (position ueber
 * `_selected_position()`) und legt dann denselben Maus-/Tastatur-Hook wie
 * jede Aufnahme an — nur dass `stop_recording()` die Bloecke am Ende in DIESE
 * Datei spleisst statt eine neue Sequenz zu bauen. */
async function blockRecordStart() {
  const phase = S && S.selection ? S.selection.phase : null;
  const lane = phase !== null && phase !== undefined ? S.phases[phase] : null;
  insertRecordingTarget = lane && S.selection.count === 1
    ? {phase: phase, row: S.selection.rows[0], before: lane.blocks.length} : null;
  await call("block_record_start");
  if (S && S.status && (S.status.kind === "err" || S.status.kind === "warn")) return;
  insertRecordingActive = true;
  insertRecordingLabel = "Ins Spiel wechseln — CTRL+ALT+J oder „Stoppen“ beendet und fügt "
    + "die Blöcke ein.";
  insertRecordingLive = {active: true, paused: false, count: 0, events: []};
  render();
  mailboxFollowUp();
  watchInsertRecording();
}

async function blockRecordStop() {
  const answer = await ask("recording_stop");
  if (!answer) return;
  setStatus({text: answer.message || "", kind: answer.ok ? "ok" : "err"});
  if (answer.ok) watchInsertRecording(true);
}

function endInsertRecording() {
  ++insertRecordingPoll;
  insertRecordingActive = false;
  insertRecordingLabel = "";
}

/** Wählt nach dem Neuladen die Blöcke, die die Aufnahme eingefügt hat.
 *
 * Nicht nur Bequemlichkeit: wer aus dem Spiel zurückkommt, dessen erster Klick
 * ins Fenster aktiviert es womöglich nur. In einer STRG-Auswahl über die neuen
 * Blöcke fehlte dann genau der erste — an einer echten Einfügung gemessen:
 * von drei eingefügten Blöcken wurden die letzten zwei gelöscht, der erste
 * blieb stehen. Steht die Auswahl schon, braucht es diesen Klick gar nicht. */
async function selectInsertedBlocks() {
  const target = insertRecordingTarget;
  insertRecordingTarget = null;
  if (!target || !S || !S.phases || S.question) return;
  const lane = S.phases[target.phase];
  const added = lane ? lane.blocks.length - target.before : 0;
  if (added > 0) {
    await call("select_range", {phase: target.phase, row: target.row + 1, count: added});
    setStatus({text: added + (added === 1 ? " Block" : " Blöcke")
      + " eingefügt und gewählt — verschieben, duplizieren oder Entf.", kind: "ok"});
  }
}

/** Folgt der Einfüge-Aufnahme bis zu ihrem Ende und lädt dann neu — die
 * neuen Blöcke stehen erst auf der Platte, nicht im offenen Board.
 *
 * Erst wenn die Aufnahme einmal als LAUFEND gemeldet wurde, heisst „nicht
 * aktiv" auch „fertig". Vorher heisst es „noch nicht angelaufen": der
 * Hauptprozess holt den Briefkasten alle 250 ms und legt erst dann den Hook
 * an — die erste Fassung sah beim ersten Blick nach 500 ms oft noch nichts,
 * erklärte die Aufnahme für beendet und liess sie unsichtbar weiterlaufen.
 * Kommt gar kein Lebenszeichen, wird das gesagt statt still aufgegeben.
 * Und „nicht aktiv" allein heisst noch nicht „geschrieben": solange `busy`
 * steht, baut der Hauptprozess die Blöcke noch zusammen.
 * `quick` (nach „Stoppen") weiss schon, dass sie lief. */
function watchInsertRecording(quick) {
  const number = ++insertRecordingPoll;
  let seen = !!quick;
  let attempts = 0;
  const poll = async () => {
    if (number !== insertRecordingPoll) return;
    const status = await ask("recording_status");
    if (number !== insertRecordingPoll) return;
    if (status && status.active) {
      seen = true;
      insertRecordingLive = status;
      toolsFillRecordingOutput($("insert-recording-output"), insertRecordingLive, true);
      return void setTimeout(poll, quick ? 300 : 500);
    }
    // Gestoppt, aber noch nicht geschrieben: jetzt neu zu laden hiesse, die
    // Datei VOR dem Einfügen zu lesen — die Konsole meldete die Blöcke, das
    // Board zeigte sie nicht (s. `busy` in `stop_recording()`).
    if (status && status.busy) {
      seen = true;
      return void setTimeout(poll, 200);
    }
    if (!seen) {
      if (++attempts < INSERT_RECORDING_START_ATTEMPTS) return void setTimeout(poll, 500);
      endInsertRecording();
      render();
      setStatus({text: "Keine laufende Aufnahme — hört der Hauptprozess zu?", kind: "warn"});
      return;
    }
    endInsertRecording();
    if (S && S.name) {
      if (await switchSequence("load", {name: S.name})) await selectInsertedBlocks();
    }
    else render();
  };
  setTimeout(poll, quick ? 200 : 300);
}

/** Schnellwahl der Wartezeit im Sammel-Inspektor. Das Feld darunter nimmt
 * jeden Wert; die Kacheln sind die, die man beim Aufräumen einer Aufnahme
 * wirklich tippt. Drei Stück (0/0,5/1 s) deckten nur das Ende der Skala ab —
 * die Pausen zwischen zwei Durchläufen liegen bei 30 oder 60 Sekunden. */
const BULK_WAIT_PRESETS = [0, 0.5, 1, 2, 5, 10, 30, 60];

function renderBulkEditor(count) {
  const timeField = (caption, fieldName, value, mixed) => {
    const inputEl = el("input", {
      type: "number", min: "0", step: "0.1",
      value: mixed ? "" : (value === null || value === undefined ? 0 : value),
      placeholder: mixed ? "verschieden" : "",
    });
    inputEl.addEventListener("change", () => {
      if (inputEl.value.trim() !== "") {
        call("selection_set", {field: fieldName, value: Number(inputEl.value)});
      }
    });
    inputEl.addEventListener("keydown", (e) => { if (e.key === "Enter") inputEl.blur(); });
    return el("label", {class: "field"}, caption, inputEl);
  };
  const phases = S.selection.phases || 1;
  // Die Kachel, die dem gemeinsamen Wert entspricht, ist markiert — bei
  // verschiedenen Werten keine: eine Markierung, die nur für einen Teil der
  // Auswahl stimmt, wäre eine Behauptung.
  const current = S.selection.delay_before_mixed ? null : S.selection.delay_before;
  return el("div", {},
    el("p", {class: "hint"},
      countText(count, "Block", "Blöcke") + (phases > 1 ? " in " + phases + " Phasen" : "")
      + " gemeinsam bearbeiten. Verschieben: ALT+↑/↓"
      + (phases > 1 ? " (je Phase)" : "") + ", löschen: Entf."),
    el("span", {class: "heading"}, "WARTEZEIT FÜR AUSWAHL"),
    el("div", {class: "bulk-quick"}, BULK_WAIT_PRESETS.map((seconds) =>
      el("button", {class: "btn quiet" + (current === seconds ? " on" : ""),
                    onclick: () => call("selection_set",
        {field: "delay_before", value: seconds})}, String(seconds).replace(".", ",") + " s"))),
    el("div", {class: "grid2"},
      timeField("Wartezeit (s)", "delay_before", S.selection.delay_before,
               S.selection.delay_before_mixed),
      timeField("bis (0 = fest)", "delay_max", S.selection.delay_max,
               S.selection.delay_max_mixed)));
}

function buildAction(target, b) {
  const clicks = b.type === "click" || b.type === "wait_click";
  const color = b.trigger !== "none";

  // Der Schluessel bleibt "action" und haengt bewusst NICHT am Block-Typ: der
  // wechselt hier ja gerade, und eine Erklaerung, die man aufklappt und die beim
  // ersten Schalten verschwindet, ist keine.
  target.appendChild(heading("AKTION",
    "Beide Schalter bestimmen den Block-Typ oben: klicken, auf eine Farbe warten oder beides.", "action"));
  target.appendChild(toggle("klickt an der Stelle", clicks, (on) =>
    call("block_set_type", {type: on ? (color ? "wait_click" : "click") : "wait"})));
  target.appendChild(toggle("wartet auf eine Farbe", color, (on) => {
    // Bei einem Warte-Block aendert die Farbe den Typ nicht — WARTEN heisst mit
    // und ohne Trigger WARTEN. Bei den Klick-Typen ist sie der Unterschied
    // zwischen KLICK und FARBE+KLICK, laeuft dort also ueber den Typ.
    if (!clicks) call("block_trigger", {choice: on ? "present" : "none"});
    else call("block_set_type", {type: on ? "wait_click" : "click"});
  }));
}

function buildPosition(target, b) {
  // Beides an der Ueberschrift: der Zusatz fuer WARTEN-Bloecke erklaert, warum
  // hier ueberhaupt eine Stelle steht, obwohl nicht geklickt wird.
  target.appendChild(heading(b.type === "wait" ? "BEOBACHTETE STELLE" : "KLICK-POSITION",
    "Verschiebt den Punkt für alle Blöcke, die ihn benutzen. ‚Stelle mit der Maus setzen‘: " +
    "im Spiel hinzeigen und ENTER drücken, ESC bricht ab. Die Farbe wird mitgemessen." +
    (b.type === "wait" ? " Dieser Block beobachtet die Stelle nur, er klickt nicht." : ""),
    "position"));
  const open = b.point_id === null || b.point_id === undefined;
  if (S.points.length || !open) {
    target.appendChild(selection("Punkt", pointList(b.point_id), open ? "" : b.point_id,
      (v) => v && call("block_point", {point: Number(v)})));
  }
  // Alles, was dem Punkt gehört, steht beieinander: welcher, wie er heisst,
  // welche Farbe er trägt, wo er liegt.
  if (b.point_id !== null && b.point_id !== undefined) {
    const p = S.points.find((q) => q.id === b.point_id);
    target.appendChild(field("Name des Punkts", b.name,
      (v) => call("point_set", {point: b.point_id, field: "name", value: v}), null,
      "Gilt überall, wo dieser Punkt benutzt wird.", "point-name"));
    target.appendChild(color_swatch("Farbe des Punkts", p && p.color,
      (hex) => call("point_set", {point: b.point_id, field: "color", value: hex}),
      "Auf genau diese Farbe wartet ein Farb-Trigger. Beim Aufnehmen gemessen.", "point-color"));
    // Zustand, kein ⓘ: WER den Punkt sonst noch benutzt, sieht man sonst erst,
    // wenn ein anderer Block woanders hinklickt. Und der Rueckweg steht dabei:
    // ein eigener Punkt fuer diesen Block, die anderen bleiben, wo sie sind.
    // Eine Zeile je Phase, jeder Block einmal (`_point_usage_groups`): als
    // Fliesstext standen neun Bloecke als achtzehn Eintraege da.
    const others = b.point_others || {count: 0, lines: []};
    if (others.count) {
      target.appendChild(el("div", {class: "hint point-others"},
        el("div", {}, "Punkt #" + b.point_id + " benutzen auch " +
          (others.count === 1 ? "1 weiterer Block:" : others.count + " weitere:")),
        others.lines.map((g) => el("div", {class: "point-others-line"},
          el("span", {class: "point-others-where"}, g.where), g.what))));
      target.appendChild(el("button", {
        class: "btn wide",
        title: "Dieser Block bekommt eine Kopie des Punkts; die anderen Blöcke behalten #"
               + b.point_id + ". Danach lässt sich seine Stelle ändern, ohne die anderen zu verstellen.",
        onclick: () => call("point_detach"),
      }, icon("detach"), "Eigenen Punkt für diesen Block"));
    }
  }
  target.appendChild(el("div", {class: "grid2"},
    numberField("X", open ? "" : b.x, (v) => setPosition(b, v, b.y), {step: "1"}),
    numberField("Y", open ? "" : b.y, (v) => setPosition(b, b.x, v), {step: "1"})));
  // Die Stelle anfahren statt sie zu tippen — derselbe Weg wie beim
  // Screenshot-Bereich. Die Zahlenfelder bleiben daneben stehen, für den Fall,
  // dass man eine Koordinate abschreibt.
  target.appendChild(el("button", {
    // Ohne Stelle ist das der nächste Handgriff, also der Hauptknopf.
    class: "btn wide" + (open ? " primary" : ""), "data-key": "position",
    title: "Maus an die Stelle bewegen und ENTER drücken (ESC bricht ab)",
    onclick: () => withWait("call", "point_capture"),
  }, icon("crosshair"), "Stelle mit der Maus setzen"));
  // Hier stand ein Schalter "nur warten (kein Klick)". Er setzte `wait_only` —
  // also genau das, was der Typ-Chip WARTEN oben schon setzt: ein Zustand, zwei
  // Bedienelemente. Das rächte sich, weil er sich bei "warten" selbst ausblendete
  // und damit eine Falltuer war. Die Chips koennen alles, was er konnte:
  // WARTEN hin, FARBE+KLICK verlustfrei zurueck (der Trigger bleibt), KLICK
  // zurueck ohne Trigger — und das ist keine Nebenwirkung, sondern die Bedeutung
  // von KLICK. Was seine Beschriftung erklaerte, steht am ⓘ der Ueberschrift.
}

function setPosition(b, x, y) {
  if (b.point_id === null || b.point_id === undefined) {
    call("point_create", {x: x, y: y});
  } else {
    // Zwei Felder, ein Punkt: nur die geänderte Achse schicken.
    if (x !== b.x) call("point_set", {point: b.point_id, field: "x", value: x});
    if (y !== b.y) call("point_set", {point: b.point_id, field: "y", value: y});
  }
}

function buildScan(target, b) {
  const scans = {item_scan: ["ITEM-SCAN", "item_scan"], icon_scan: ["ICON-SCAN", "icon_scan"],
                 boss_scan: ["BOSS-SCAN", "boss_scan"], boss_watcher: ["BOSS-WATCHER", "boss_watcher"]};
  const entry = scans[b.type];
  if (!entry) return;
  const [title, fieldName] = entry;
  const existing = (S.scan_names && S.scan_names[b.type]) || [];
  const value = b[fieldName];
  target.appendChild(heading(title));

  if (!existing.length && !value) {
    // Nichts zum Auswählen — dann ist ein leeres Feld die falsche Antwort. Es
    // gäbe nur einen Namen her, der auf keine Datei zeigt, und der Block liefe
    // still ins Leere. Also sagen, wo die Konfiguration herkommt.
    // CTRL+ALT+N fuer alle drei: Boss- und Icon-Scans sind Untermenues des
    // Item-Scan-Menues, eigene Hotkeys haben sie nicht.
    target.appendChild(el("p", {class: "hint"},
      "Noch kein passender Scan. Im Reiter „Scans“ anlegen, dann steht er hier zur Auswahl."));
    return;
  }

  // Der gespeicherte Name bleibt wählbar, auch wenn seine Datei fehlt: sonst
  // würde ein Öffnen mit gelöschter Konfiguration den Namen stillschweigend auf
  // den ersten Eintrag der Liste ändern.
  const values = [{value: "", text: "(keine)"}].concat(existing.map(
    (n) => ({value: n, text: n})));
  if (value && !existing.includes(value)) values.push({value: value, text: value + " — fehlt"});
  target.appendChild(selection("Scan", values, value,
    (v) => call("block_set", {field: fieldName, value: v}),
    "Angelegt wird er im Reiter „Scans“.", "scan"));
  if (b.type === "item_scan") {
    target.appendChild(selection("Was geklickt wird", S.scan_modes,
      b.item_scan_mode, (v) => call("block_set", {field: "item_scan_mode", value: v})));
  }
  // Der Schalter sagt OB, die Einstellung WOHIN — und das Wohin steht dabei,
  // damit „an" nicht erst nachgesehen werden muss.
  target.appendChild(toggle("Maus danach absetzen: "
      + (b.mouse_return_target || "zurück an die Stelle davor"),
    b.mouse_return, (on) => call("block_set", {field: "mouse_return", value: on}),
    "Nimmt die Maus nach dem Scan vom letzten Treffer weg, damit dessen Infotext nichts " +
      "verdeckt. Wohin, steht in den Einstellungen (Maus nach dem Scan).",
    "mouse-return"));
}

function buildScreenshot(target, b) {
  target.appendChild(heading("SCREENSHOT"));
  const hasArea = !!b.screenshot_region;
  target.appendChild(toggle("Bereich statt Vollbild", hasArea,
    (on) => call("block_area", {values: on ? (b.screenshot_region || [0, 0, 100, 100]) : null})));
  if (!hasArea) return;
  const r = b.screenshot_region.slice();
  const setter = (i) => (v) => { r[i] = v; call("block_area", {values: r}); };

  // Der eigentliche Weg: die Ecke anfahren statt sie auszurechnen. Vier Zahlen
  // sagen niemandem, wo der Bereich liegt — sie bleiben trotzdem stehen, fuer
  // den Fall, dass man eine Koordinate abschreibt.
  target.appendChild(el("button", {class: "btn", onclick: (e) => {
    // blur() ist Pflicht, nicht Kosmetik: ein Knopf behaelt nach dem Klick den
    // Fokus, und das ENTER, mit dem die Ecke bestaetigt wird, wuerde ihn gleich
    // nochmal ausloesen — also mitten in der Aufnahme eine zweite starten.
    e.currentTarget.blur();
    // Sofortige Rueckmeldung, bevor die Bruecke blockiert: von dort kommt bis
    // zum zweiten Tastendruck nichts, und ein Fenster, das schweigt, sieht aus
    // wie eines, das den Klick verschluckt hat.
    setStatus({text: "Ecke 1 anfahren + ENTER, dann Ecke 2 + ENTER (ESC bricht ab)",
                 kind: "warn"});
    withWait("call", "area_capture");
  }}, "Bereich mit der Maus aufnehmen ⌖"));

  target.appendChild(el("div", {class: "grid2"},
    numberField("X1", r[0], setter(0)), numberField("Y1", r[1], setter(1)),
    numberField("X2", r[2], setter(2)), numberField("Y2", r[3], setter(3))));
  target.appendChild(el("p", {class: "hint"},
    "Grösse: " + Math.abs(r[2] - r[0]) + " × " + Math.abs(r[3] - r[1]) + " Pixel"));
}

// Richtungen einer Farb-Bedingung. Das Aus steht nur dort mit im Segment, wo es
// kein eigenes Bedienelement dafuer gibt — bei den Klick-/Warte-Typen macht das
// der Schalter im Abschnitt AKTION, und zwei Wege zum selben Aus waeren einer zu viel.
const DIRECTION_OFF = {value: "none", text: "kein"};
const DIRECTIONS = [{value: "present", text: "bis Farbe DA"}, {value: "gone", text: "bis Farbe WEG"}];

function buildTrigger(target, b, withTrigger) {
  // Bei TASTE gibt es keine Aktions-Schalter, dort bleibt das Aus im Segment.
  const withoutOff = b.type === "click" || b.type === "wait_click" || b.type === "wait";
  // Ist der Trigger bei diesen Typen aus, hat der Abschnitt keinen Inhalt: das Ein
  // und Aus macht der Schalter in AKTION, Stelle und „nur prüfen" hängen an einer
  // Bedingung, die es nicht gibt. Eine Überschrift ohne alles darunter sieht aus
  // wie ein Stück Oberfläche, das nicht geladen hat — also gar nichts zeigen.
  if (withoutOff && b.trigger === "none") return;
  target.appendChild(heading("FARB-TRIGGER (VOR DEM BLOCK)",
    withTrigger
      ? "Wartet vor dem Block darauf, dass die Farbe des Punkts da ist (oder weg)."
      : "Dieser Block-Typ prüft keine Farbe, die Bedingung wirkt hier nicht. Du kannst sie " +
        "abschalten.",
    "color-trigger"));
  target.appendChild(segment(withoutOff ? DIRECTIONS : [DIRECTION_OFF].concat(DIRECTIONS),
    b.trigger, (w) => call("block_trigger", {choice: w})));
  if (b.trigger !== "none") {
    target.appendChild(selection("Geprüfte Stelle", pointList(b.trigger_point), b.trigger_point,
      (v) => v && call("block_trigger", {choice: b.trigger, point: Number(v)}),
      "Farbe und Stelle kommen aus dem Punkt. Für eine andere Farbe an derselben Stelle einen " +
        "eigenen Punkt anlegen.", "trigger"));
    target.appendChild(toggle("nur prüfen, nicht warten", b.trigger_check,
      (on) => call("block_trigger", {choice: b.trigger, check_only: on})));
    // Die Zeitgrenze DIESES Blocks. Leer = die Einstellung; der Platzhalter
    // nennt ihren Wert, damit man nicht nachsehen muss, was „leer" gerade heisst.
    // Beim „nur prüfen" wird nicht gewartet — dort gäbe es nichts zu begrenzen.
    if (!b.trigger_check) {
      const standard = (S.without_else || {}).seconds;
      target.appendChild(field("Timeout (s)", b.trigger_timeout,
        (v) => call("block_trigger", {choice: b.trigger, timeout: v === "" ? null : v}),
        {type: "number", min: "0", step: "1",
         placeholder: standard > 0 ? "Einstellung: " + standard + " s"
                    : standard === 0 ? "Einstellung: ohne Timeout" : "Einstellung"},
        "So lange wartet dieser Block auf die Farbe, danach greift ELSE. Leer = Wert aus den " +
          "Einstellungen, 0 = ohne Grenze.", "trigger-timeout"));
    }
  }
}

function buildVerification(target, b) {
  // Bleibt bei JEDEM Typ: „hat die Aktion gewirkt?" ergibt auch bei einer Taste
  // und bei einem Scan Sinn — anders als der Trigger davor.
  const directions = [DIRECTION_OFF].concat(DIRECTIONS);
  target.appendChild(heading("NACHPRÜFUNG (NACH DEM BLOCK)",
    "Prüft, ob die Aktion gewirkt hat. Wenn nicht, wird sie wiederholt, danach greift ELSE.", "verify"));
  target.appendChild(segment(directions, b.verify,
    (w) => call("block_trigger", {which: "verify", choice: w})));
  if (b.verify !== "none") {
    target.appendChild(selection("Geprüfte Stelle", pointList(b.verify_point), b.verify_point,
      (v) => v && call("block_trigger", {which: "verify", choice: b.verify, point: Number(v)}),
      null, "verify"));
  }
}

/** Was ohne ELSE passiert — aus der Config des Hauptprozesses, nicht geraten.
 *
 * Hier stand „die Sequenz macht weiter", und das war schlicht falsch: die
 * Voreinstellung `pixel_timeout_action: "skip_cycle"` bricht den ganzen Zyklus
 * ab. Der Unterschied entscheidet, ob man ELSE ueberhaupt braucht — also gehoert
 * die echte Einstellung hierher und nicht ein allgemeiner Satz.
 */
function withoutElseText(ownTimeout) {
  const o = S.without_else || {};
  if (!o.consequence) return "Ohne ELSE gilt nach dem Timeout die Einstellung „Nach dem " +
    "Timeout“.";
  // Hat der Block eine EIGENE Zeitgrenze, gilt die — sonst die Einstellung.
  const seconds = ownTimeout !== null && ownTimeout !== undefined ? ownTimeout : o.seconds;
  const time = seconds > 0 ? seconds + " s" : "ohne Timeout";
  return "Ohne ELSE wartet der Block bis zum Timeout (" + time + "), danach: " +
         o.consequence + "." +
         (o.emergency_stop > 0 ? " Nach " + countText(o.emergency_stop, "Timeout", "Timeouts") + " in Folge greift " +
                            "die Notbremse." : "");
}

const ELSE_DESCRIPTIONS = {
  skip: "Nur diesen Block überspringen.",
  skip_cycle: "Den laufenden Zyklus abbrechen und den nächsten beginnen.",
  restart: "Die Sequenz von vorn beginnen.",
  click: "Stattdessen einen anderen Punkt klicken.",
  key: "Stattdessen eine Taste drücken.",
};

function buildElse(target, b) {
  // Kein Ausloeser, kein Abschnitt: an einem reinen Klick (Taste, Warten,
  // Screenshot, Boss-Watcher) kann ELSE nie feuern.
  //
  // Ist trotzdem eine Aktion gesetzt (Trigger entfernt, Typ umgestellt, Import),
  // bleibt der Abschnitt stehen — sonst stuende das ELSE unsichtbar in der Datei
  // und waere nicht mehr loszuwerden.
  if (!b.else_applies && !b.else_action) return;
  // Kein ELSE heisst: keine Kachel markiert. Eine Kachel „(keine)" saehe aus wie
  // eine sechste Aktion, obwohl sie die Abwesenheit von allen ist.
  //
  // Der Rueckweg ist die markierte Kachel selbst — und weil man ein Umschalten
  // nicht sieht, steht es im Hinweis darunter und im Tooltip der Kachel.
  const effect = b.else_action
    ? ELSE_DESCRIPTIONS[b.else_action]
    : withoutElseText(b.trigger_timeout);
  target.appendChild(heading("ELSE — WENN DIE BEDINGUNG NICHT GREIFT",
    "ELSE passiert statt der Aktion des Blocks. " + effect +
    (b.else_action ? " Kachel nochmal klicken = ELSE aus." : ""),
    "else"));
  // Kacheln statt Klappmenü: die Auswahl ist fest und kurz (fünf Aktionen), und
  // im Inspektor ist der Platz da. Ein Klappmenü versteckt vier von fünf
  // Möglichkeiten hinter einem Klick — hier sieht man auf einen Blick, was es
  // überhaupt gibt. Dieselbe Form wie das Typ-Raster darüber, damit beide als
  // dasselbe Bedienelement zu erkennen sind.
  // Der Block kann gar nichts ausloesen: das gehoert VOR die Kacheln, sonst
  // stellt man erst eine Aktion ein und liest danach, dass sie nie drankommt.
  if (!b.else_applies) {
    target.appendChild(el("p", {class: "hint warning"},
      "ELSE greift hier nie. Nötig: Farb-Trigger, Nachprüfung oder Scan."));
  }
  target.appendChild(el("div", {class: "grid3"}, S.else_actions.map((a) =>
    el("button", {
      // Eigene Klasse trotz gleicher Form: eine Typ-Kachel schaltet den Block-Typ,
      // eine ELSE-Kachel die Ersatzaktion. Wer eine davon später anders gestalten
      // will, soll nicht beide erwischen.
      class: "type-chip else-chip" + (a === b.else_action ? " on" : ""),
      title: ELSE_DESCRIPTIONS[a] +
             (a === b.else_action ? " Nochmal klicken = kein ELSE." : ""),
      // Dieselbe Kachel nochmal: das leere Kommando entfernt die Aktion. Eine
      // andere Kachel wechselt sie wie gewohnt.
      onclick: () => call("block_else", {action: a === b.else_action ? "" : a}),
    }, S.action_short[a]))));
  if (b.else_action === "click") {
    target.appendChild(selection("ELSE-Punkt", pointList(b.else_point), b.else_point,
      (v) => v && call("block_else", {action: "click", point: Number(v)}), null, "else"));
  }
  if (b.else_action === "key") {
    target.appendChild(field("ELSE-Taste", b.else_key,
      (v) => call("block_else", {action: "key", action_key: v})));
  }
}

/* ------------------------------------------------------------ Tastenkuerzel
 *
 * EINE Tabelle fuer die Tafel. Die Scan-Modi kommen aus `SCAN_MODES` (dort
 * steht der Buchstabe, den `keyboard()` liest); alles andere steht hier, und
 * ein Test haelt die Tafel gegen `keyboard()`. Ein Kuerzel, das nur in einem
 * Tooltip steht, findet niemand — hier stehen sie beisammen. */
function shortcutTable() {
  const modes = SCAN_MODES.map((m) => m.text + " (" + m.shortcut + ")").join(" · ");
  return [
    ["Überall", [
      ["Alles durchsuchen", "STRG+K"],
      ["Speichern — was, sagt der offene Reiter", "STRG+S"],
      ["Rückgängig · Wiederherstellen", "STRG+Z · STRG+Y"],
      ["Vorige · nächste Ansicht", "ALT+← · ALT+→"],
      ["Schliessen · Auswahl aufheben", "ESC"],
      ["Diese Tafel", "?"],
    ]],
    ["Editor", [
      ["Löschen · duplizieren (Blöcke oder Phase)", "ENTF · STRG+D"],
      ["Auswahl verschieben", "ALT+↑ · ALT+↓"],
      ["Dazu wählen · bis hierher wählen", "STRG+Klick · SHIFT+Klick"],
      ["Menü am Block, Punkt oder Phasenkopf", "Rechtsklick · SHIFT+F10"],
      ["Simulation · Suchen und ersetzen", "STRG+SHIFT+P · STRG+SHIFT+H"],
    ]],
    ["Scans · Items", [
      ["Modus: " + modes, SCAN_MODES.map((m) => m.shortcut).join(" · ")],
      ["Auswahl schieben (SHIFT = 10 px)", "↑ ↓ ← →"],
      ["Slot löschen", "ENTF"],
      ["Hintergrund messen · Klickpunkt setzen", "ALT+Klick · Doppelklick"],
      ["Zoom", "STRG+Rad"],
    ]],
    ["Scans · Bosse / Icons", [
      ["Region aufziehen · Klickpunkt", "R · K"],
      ["Testen", "T"],
      ["Boss löschen", "ENTF"],
    ]],
  ];
}

function toggleShortcuts(open) {
  const veil = $("shortcuts");
  const show = open === undefined ? !veil.open : open;
  if (show) {
    // `...`: replaceChildren nimmt Knoten, keine Liste — mit einer Liste stand
    // „[object HTMLDivElement]" in der Tafel.
    $("shortcut-columns").replaceChildren(...shortcutTable().map(([title, rows]) =>
      el("div", {class: "shortcut-group"},
        el("span", {class: "heading"}, title.toUpperCase()),
        rows.map(([what, keys]) => el("div", {class: "shortcut-row"},
          el("span", {}, what), el("kbd", {}, keys))))));
    veil.showModal();
  } else {
    veil.close();
  }
}

/* -------------------------------------------------------------------- Dialog */

function showQuestion(ask) {
  // Titel, Text und Knopfbeschriftungen kommen aus der Brücke: die Fälle
  // unterscheiden sich zu sehr, um sie hier zusammenzusetzen (bei „ausserhalb
  // geändert" gibt es nichts zu verwerfen und nichts vorher zu speichern).
  openQuestion = ask;
  $("dialog-title").textContent = ask.title || "Rückfrage";
  $("dialog-text").textContent = ask.text || "";
  $("dialog-discard").textContent = ask.proceed_label || "Weiter";
  $("dialog-save").hidden = !ask.save;
  $("dialog-save").textContent = ask.save_label || "Speichern & weiter";
  $("veil").showModal();
}

function closeQuestion() {
  openQuestion = null;
  $("veil").close();
  // Die Auswahl im Kopf laedt direkt — wer die Rueckfrage abbricht, hat die
  // Liste schon auf dem anderen Namen stehen, waehrend die alte Sequenz offen
  // bleibt. Zurueck auf das, was wirklich offen ist.
  if (S) renderHeader();
}

/* Die lokale Variable hiess `ask` und verdeckte damit den gleichnamigen
 * Bruecken-Helfer — solange hier nur `call()` vorkam, fiel das nicht auf. Sie
 * heisst jetzt `open`, damit der fragende Kanal von hier aus erreichbar ist. */
async function proceed(discard) {
  const open = openQuestion;
  closeQuestion();
  if (!open) return;
  // Löschen geht über den fragenden Kanal: es ändert Dateien, nicht die offene
  // Sequenz — eine Momentaufnahme als Antwort zerschösse den Editor-Zustand.
  // Steht vorn, weil es weder speichern noch laden will.
  if (open.kind === "start") return discard ? launchRun(...open.run) : goTo(open.target);
  if (open.kind === "seq_delete") {
    const answer = await ask("sequence_delete", {name: open.target});
    if (answer) setStatus({text: answer.message, kind: answer.ok ? "ok" : "warn"});
    return renderSequenceList();
  }
  // „Trotzdem speichern" einer Rückfrage, die beim Speichern & Weiter kam:
  // der Wechsel reist mit (`then`) und findet nach dem Speichern statt.
  if (open.kind === "save" && open.then)
    return switchSequence("save_and_continue", {then: open.then, target: open.target, force: true});
  if (open.kind === "save") return call("save", {force: true});
  // **Gewechselt wird nur nach einem gelungenen Speichern** — das entscheidet
  // die Brücke. Hier stand `save`, gefolgt von `load`/`new` mit `discard`, auch
  // wenn das Speichern abgewiesen war: der Entwurf war danach verloren.
  if (!discard) return switchSequence("save_and_continue", {then: open.kind, target: open.target});
  if (open.kind === "load") await switchSequence("load", {name: open.target, discard: true});
  else await switchSequence("new", {discard: true});
}

/* ------------------------------------------------------------ Ansicht: Scans */

/* Slots, Items und Item-Scans auf einem eingefrorenen Screenshot. Eigener
 * Zustand neben `S`: der Reiter bearbeitet andere Dateien (die Item-Scans
 * unter `item_scans/`, Slots und Items stehen darin).
 *
 * Gezeichnet wird ein <img> mit einem <svg> darueber; dessen viewBox steht in
 * BILD-Pixeln, also muessen nur Strichstaerken und Schriftgroessen gegen den
 * Zoom gerechnet werden. */
let SC = null;
/* Welche Liste links offen ist — `null` heisst „noch nicht entschieden", dann
 * gilt `scanActiveList()`.
 *
 * Mit offenem Scan sind die Items die Arbeit: der Scan ist die Klammer, nicht
 * der Inhalt. Dieselbe Regel wie bei `collapsed` — die Vorgabe gilt, bis jemand
 * einen Reiter anfasst. */
let scanList = null;
/* Wohin der Reiter nach dem naechsten `scan_open` springt. `null` heisst
 * „zurueck auf die Vorgabe" — bei offenem Scan sind das seine Items, also das,
 * weswegen man ihn geoeffnet hat. Wer ihn aus der Scan-Liste heraus oeffnet,
 * bleibt dort stehen: sonst verschwindet die Maske, die sich gerade
 * aufgeklappt hat, samt ihren Einstellungen. */
let scanTabAfterOpen = null;
/* Was zuletzt gewaehlt war (Art + Name). Ein Klick INS BILD waehlt einen Slot,
 * und der steht in der Slot-Liste — ohne das Nachziehen passiert nach dem
 * Klick sichtbar nichts, weil gerade die Item-Liste offen ist. Nur beim
 * WECHSEL, sonst kaeme man aus der Liste nicht mehr heraus. */
let scanLastChoice = null;
let scanZoom = 1;
// Hat der Nutzer den Zoom selbst gesetzt (1:1 oder STRG+Rad)? Dann fasst ihn
// die Fenstergroesse nicht mehr an — sonst raeumte ein Verschieben des Fensters
// die gerade eingestellte Vergroesserung weg.
let scanZoomManual = false;
let scanPhotoStamp = 0;
let scanPreviews = new Map();   // Item-Name -> data:-URL des Templates
let scanPointer = null;            // letzte Mausposition im Bild (fuer die Vorschau)
let scanCategory = "";           // Kategorie-Filter der Item-Liste
let scanGuided = true;
let scanAutoSaveTimer = 0;
let scanSaving = null;
let scanGeneration = 0;
let scanWizardStep = null;

/* Welche Abschnitte der linken Spalte zugeklappt sind. `null` heisst „noch
 * nichts entschieden" — dann gilt `collapseDefault()`; sobald jemand einen Kopf
 * anfasst, steht dort seine Entscheidung und die Automatik schweigt.
 *
 * Reiner Oberflaechenzustand, deshalb hier und nicht in der Bruecke. */
let collapsed = {modes: null};

/* Der zuletzt in die Sichtbarkeit geholte Slot. Ohne das scrollte die Buehne
 * bei JEDEM Neuzeichnen zum gewaehlten Slot zurueck — auch dann, wenn man
 * gerade woanders hinsieht. */
let scanShown = "";

/* Ziehen eines gewaehlten Slots im Bild: Startpunkt und laufender Versatz.
 * Der Versatz wird nur GEZEICHNET; geschrieben wird einmal beim Loslassen. Ein
 * Aufruf je Mausbewegung waere ein Dutzend Brueckenaufrufe pro Sekunde und ein
 * Rueckgaengig-Stapel voll mit Ein-Pixel-Schritten. */
let scanDragStart = null;
let scanDragOffset = null;
let scanDragDone = false;
/* Wann zuletzt mit den Pfeiltasten verschoben wurde. Eine gehaltene Taste ist
 * EIN Verschieben, nicht dreissig — nur der erste Schritt kommt auf den
 * Rueckgaengig-Stapel (`counts`). */
let scanNudgeTime = 0;

/* Die Zustandsfarben aus dem Stylesheet, damit SVG-Text und Listen dieselbe
 * Quelle benutzen wie Umriss und Fuellung. `fill` im SVG nimmt kein
 * `var(--x)` aus einer fremden Regel entgegen, also einmal auslesen. */
const SLOT_COLOR = (() => {
  const s = getComputedStyle(document.documentElement);
  return {match: s.getPropertyValue("--slot-ok").trim(),
          empty: s.getPropertyValue("--slot-empty").trim()};
})();

/* Die Reihenfolge ist die Rangfolge und dieselbe wie in `MODES` (`scan_contract.py`;
 * ein Test haelt beide Zug um Zug gegeneinander). „Slots finden" steht direkt
 * hinter „Auswaehlen", weil das Automatische der Normalfall ist und das Aufziehen
 * von Hand der Ausweichweg. */
const SCAN_MODES = [
  {key: "choice", text: "Auswählen", shortcut: "V", primary: true,
   help: "Slot anklicken — daneben zieht ein Rechteck um mehrere"},
  {key: "find", text: "Slots finden", shortcut: "G", primary: true,
   help: "Bereich aufziehen, dann leeren Slot-Hintergrund anklicken"},
  {key: "slot", text: "Neuer Slot", shortcut: "S", primary: true,
   help: "zwei Ecken anklicken — wenn Finden nicht greift"},
  {key: "measure", text: "Hintergrundfarbe", shortcut: "F", help: "Stelle im Slot anklicken"},
  {key: "click", text: "Klickpunkt", shortcut: "K", help: "wohin geklickt wird"},
  {key: "area", text: "Bereich", shortcut: "B", help: "zwei Ecken um den Teil, der zählt"},
  {key: "regrid", text: "Nachziehen", shortcut: "N",
   help: "vorhandene Slots aufs neue Raster — nach einem Fenster-Umbau"},
];

/* Beide suchen mit derselben Geste (Bereich, dann Hintergrund): „finden" legt
 * neue Slots an, „nachziehen" rueckt die vorhandenen aufs gefundene Raster. */
function scanSearching() {
  return !!SC && (SC.mode === "find" || SC.mode === "regrid");
}

async function renderScans(fresh) {
  // Nach Laden oder Umbenennen einer Sequenz darf die Scan-Aufnahme der zuvor
  // offenen Sequenz nicht weiter im Reiter stehen. Der Name ist ein billiger,
  // eindeutiger Besitzerwechsel und erzwingt dann eine frische Aufnahme.
  if (SC && S && SC.sequence !== S.name) fresh = true;
  if (fresh || !SC) {
    const generation = scanGeneration;
    const answer = await ask("scan_data");
    if (!answer || view !== "scans" || generation !== scanGeneration) return;
    SC = answer;
  }
  const memo = rememberFocus();
  const current = SC;
  await scanMaintainImage();
  if (SC !== current) return;
  scanTools();
  // Erst die Art, dann alles Weitere: sie entscheidet, welche Bloecke der
  // linken Spalte ueberhaupt gelten und wo die Aufnahme-Karte gerade haengt.
  scanMaintainKind();
  scanCanvasTools();
  scanRenderResult();
  scanFollowTab();
  detRenderLibrary();
  scanOverlay();
  scanShowSelected();
  scanInspector();
  setStatus(SC.status);
  restoreFocus(memo);
}

/** Ein Befehl an den Scan-Teil der Brücke. Antwort ist die neue Scan-Aufnahme. */
async function callScan(name, data) {
  const generation = scanGeneration, before = SC ? SC.slots.length : 0;
  const answer = name === "scan_save" ? await saveScans(data) : await ask(name, data);
  if (!answer || generation !== scanGeneration) return;
  SC = answer;
  const renamed = data?.field === "name" && ["scan_set", "boss_scan_set", "icon_set"].includes(name);
  if (name === "scan_undo" || name === "scan_reload" || renamed)
    await call("snapshot");
  // Frisch von Platte heisst frisch sortiert — dort gibt es keine Zeile, in
  // der jemand gerade tippt.
  if (name === "scan_reload" || name === "scan_learn_preview_apply")
    scanOrderForget();
  // **Einen Scan zu oeffnen ist ein Wechsel des Zusammenhangs.** Danach gilt
  // wieder die Vorgabe — und die sind bei offenem Scan seine Items, also das,
  // weswegen man ihn geoeffnet hat. Vorher landete man auf der Scan-Liste und
  // sah den Namen, den man gerade angeklickt hatte, ein zweites Mal.
  if (name === "scan_open") {
    scanList = scanTabAfterOpen;
    scanTabAfterOpen = null;
    scanOrderForget();
  }
  if (name === "scan_screenshot")
    scanWizardStep = !SC.steps[1].done ? 2 : SC.steps[2].done ? 4 : 3;
  else if (name === "scan_learn_preview" || name === "scan_click" && !before && SC.slots.length > 1)
    scanWizardStep = 3;            // die ersten Slots sind gefunden: weiter geht es mit den Items
  else if (name === "scan_recognize" || name === "scan_learn_preview_apply" && SC.steps[2].done)
    scanWizardStep = 4;
  else if (name === "scan_mode_set" && data &&
           (data.mode === "find" || data.mode === "slot" || data.mode === "regrid"))
    scanWizardStep = 2;
  await renderScans();
  scanScheduleAutosave(name);
  return answer;
}

// Klick, Zeitgeber und Reiterwechsel warten auf dasselbe laufende Speichern.
function saveScans(data) {
  clearTimeout(scanAutoSaveTimer);
  if (scanSaving) return scanSaving;
  const current = SC;
  scanSaving = (async () => {
    const answer = await ask("scan_save", data);
    if (!answer || SC !== current) return null;
    SC = answer;
    if (!answer.dirty) await call("snapshot");
    return SC === answer ? answer : null;
  })().finally(() => { scanSaving = null; });
  return scanSaving;
}

function scanScheduleAutosave(cause) {
  clearTimeout(scanAutoSaveTimer);
  if (!SC || !SC.dirty || cause === "scan_save") return;
  const generation = scanGeneration;
  scanAutoSaveTimer = setTimeout(async () => {
    if (generation !== scanGeneration || !SC?.dirty) return;
    const answer = await saveScans();
    if (!answer || generation !== scanGeneration || view !== "scans") return;
    // Speichern aendert nichts, was dasteht — nur den Knopf und die Kopfzeile.
    if (scanEditing()) {
      scanRefreshSaveState();
      setStatus(SC.status);
      scanRenderOwed = true;
      return;
    }
    await renderScans();
  }, 900);
}

/* **Kein Neuaufbau unter dem Cursor, wenn ihn niemand bestellt hat.**
 *
 * Gemeldet als „ich markiere den Namen bzw. die Priorität, und es wird immer
 * wieder zurückgesetzt". Zwei Anlässe bauten die rechte Spalte neu, ohne dass
 * sich für den Nutzer etwas geändert hätte: das Auto-Speichern (900 ms nach
 * jeder Änderung, also genau dann, wenn man im nächsten Feld steht) und das
 * Nachladen der Vorschaubilder. Das ersetzte Feld verlor seine Markierung — bei
 * Zahlenfeldern lässt sie sich gar nicht wiederherstellen —, und ein Feld, in
 * dem gerade getippt wurde, meldete beim Entfernen sein `change`: ein halber
 * Name wurde übernommen und umbenannt.
 *
 * Beide Anlässe warten deshalb, solange ein Feld der Spalte den Fokus hat, und
 * holen den Neuaufbau beim Verlassen nach. Der Neuaufbau nach dem EIGENEN
 * Feldwechsel bleibt — er zeigt das Ergebnis dessen, was man gerade getippt
 * hat, und `restoreFocus()` bringt den Cursor hinüber. */
let scanRenderOwed = false;

function scanEditing() {
  const a = document.activeElement;
  return !!(a && ["INPUT", "SELECT", "TEXTAREA"].includes(a.tagName)
            && a.closest("#scan-insp"));
}

/** Nur Knopf und Kopfzeile nachziehen — die Felder bleiben unberührt. */
function scanRefreshSaveState() {
  const old = $("scan-save");
  if (old) old.replaceWith(scanSaveButton());
  const title = $("scan-column-title");
  if (title) title.textContent = SC.dirty ? "NICHT GESPEICHERT" : scanColumnTitle();
  const dot = $("scan-dirty-dot");
  if (dot) dot.hidden = !SC.dirty;
}

document.addEventListener("focusout", () => {
  // Erst nach dem Fokuswechsel nachsehen: springt der Fokus nur ins naechste
  // Feld derselben Spalte, wartet der Neuaufbau weiter.
  setTimeout(() => {
    if (!scanRenderOwed || scanEditing() || view !== "scans") return;
    scanRenderOwed = false;
    renderScans();
  }, 0);
});

function scanCanvasTools() {
  const ready = scanConfigOpen();
  const viewName = $("view-scans");
  viewName.classList.toggle("guided", scanGuided);
  $("scan-free").textContent = scanGuided ? "Alle Werkzeuge" : "Nur Assistent";
  document.querySelectorAll("[data-scan-tool]").forEach((button) => {
    button.classList.toggle("on", SC.mode === button.dataset.scanTool);
    button.disabled = (!ready || !SC.pillow) && button.dataset.scanTool !== "choice";
  });
  const mode = SCAN_MODES.find((m) => m.key === SC.mode);
  const det = {region: "Region aufziehen",
               action: scanKind === "item" ? "Bestätigungsklick setzen"
                                          : "Klickpunkt setzen"}[SC.mode];
  // Ohne Scan sagt es die leere Bühne, mit Knopf.
  $("scan-tool-state").textContent = !ready ? ""
    : SC.mode === "choice"
    // Bei null Slots gibt es nichts anzuklicken: dann steht dort, wie der erste
    // entsteht — die Anweisung zum Bearbeiten setzte einen voraus.
    ? (scanKind !== "item" ? "Werkzeug wählen oder rechts ein Feld ändern"
       : SC.slots.length ? "Slot anklicken zum Bearbeiten"
       : SC.photo ? "Noch keine Slots — weiter links in Schritt 2" : "")
    // Beim Aufziehen steht der STAND dabei, nicht nur der Name des Werkzeugs:
    // ohne ihn sieht man dem Bild nicht an, ob schon eine Ecke gesetzt ist.
    : "Aktiv: " + (det || (mode ? mode.text : SC.mode))
      + (SC.corner ? " — erste Ecke gesetzt, zweite Ecke anklicken · ESC bricht ab" : "");
  $("scan-tool-state").classList.toggle("kind-warn", !!SC.corner);
  // Bei schmaler Bühne ist die Zeile gekürzt — der Tooltip trägt sie ganz.
  $("scan-tool-state").title = $("scan-tool-state").textContent;
  $("scan-pin").classList.toggle("on", !!SC.tool_pinned);
  $("scan-pin").hidden = SC.mode === "choice";
  $("scan-pin").setAttribute("aria-pressed", String(!!SC.tool_pinned));
  $("scan-pin-long").textContent = SC.tool_pinned ? "Angeheftet" : "Anheften";
  $("scan-pin-short").textContent = "Pin";
}

function scanRenderResult() {
  const target = $("scan-result");
  target.replaceChildren();
  // Boss und Icon haben ein anderes Ergebnis als ein Item-Scan: EIN Treffer
  // statt 45. Dieselbe Leiste, weil es dieselbe Frage ist — „was hat der Test
  // ergeben" —, aber ein anderer Inhalt.
  if (scanKind !== "item") {
    target.hidden = !detTestBar(target);
    return;
  }
  const e = SC.result;
  target.hidden = !e;
  if (!e) return;
  target.append(
    el("b", {}, "Testergebnis"),
    el("span", {class: "metric", style: "color:var(--ok)"}, e.detected + " erkannt"),
    el("span", {class: "metric", style: "color:var(--accent)"}, e.unknown + " unbekannt"),
    el("span", {class: "grow"})
  );
  if (e.unknown) target.appendChild(el("button", {class: "btn quiet",
    onclick: () => scanResultNext("unknown_slots")}, "Nächsten unbekannten zeigen"));
}

function scanResultNext(field) {
  const names = (SC.result && SC.result[field]) || [];
  if (!names.length) return;
  const current = names.indexOf(SC.choice.name);
  const name = names[(current + 1) % names.length];
  callScan("scan_select", {kind: "slot", name: name});
}

/** Gibt es ein echtes Bild — oder nur die aus den Slots gerechnete Flaeche? */
function photoPresent() { return !!(SC && SC.photo && SC.photo.image); }

/** Hat die aktuelle Art ein eindeutiges Ziel für Bild, Slots und Regionen? */
function scanConfigOpen() {
  return !!(SC && SC.recording_ready && SC.recording_ready[scanKind]);
}

/* Das Bild der leeren Buehne: ein gestricheltes Raster mit Zeiger, in den
 * Panelfarben. Ein Bild sagt „hier kommt ein Screenshot hin" schneller als
 * der Satz darunter — und die Buehne ist die groesste leere Flaeche der Seite. */
function emptyStageArt() {
  const art = svgEl("svg", {viewBox: "0 0 72 56", width: 72, height: 56, fill: "none",
    stroke: "var(--dim)", "stroke-width": 1.5, "stroke-linecap": "round",
    "stroke-linejoin": "round", "aria-hidden": "true"});
  art.appendChild(svgEl("rect", {x: 4, y: 4, width: 64, height: 44, rx: 4,
                                 "stroke-dasharray": "4 3"}));
  for (const [x, y, hot] of [[14, 14, true], [30, 14], [46, 14], [14, 30], [30, 30]])
    art.appendChild(svgEl("rect", {x: x, y: y, width: 12, height: 12, rx: 2,
                                   stroke: hot ? "var(--accent)" : null}));
  art.appendChild(svgEl("path", {d: "M52 34l6 14 2.5-5.5L66 40z",
                                 fill: "var(--accent)", stroke: "var(--accent)"}));
  return art;
}

/** Legt einen Scan der offenen Art an — links wie auf der leeren Bühne. */
function scanCreate() {
  if (scanKind === "item") scanWizardStep = 1;
  else scanDetStep = 2;
  return callScan(scanKind === "item" ? "scan_new" : detCommand("new"));
}

/** Holt das Bild nur, wenn es ein neues gibt — es ist der grosse Brocken. */
async function scanMaintainImage() {
  const image = $("scan-image");
  const empty = $("scan-empty");
  if (!SC.photo) {
    $("scan-surface").hidden = true;
    $("scan-no-image").hidden = true;
    empty.hidden = false;
    // **Die Aktion steht dort, wo die Luecke ist.** Vorher nannte der Text
    // einen Knopf, der 400 px weiter links in Schritt 1 des Assistenten
    // liegt. Der Knopf hier ist DERSELBE Befehl (`scan_screenshot`), kein
    // zweiter Zustand — und er steht nur da, wenn er auch druecken kann.
    const canShoot = scanConfigOpen() && SC.pillow;
    const own = {item: SC.scans, boss: SC.boss_scans, icon: SC.icon_scans}[scanKind];
    empty.replaceChildren(
      emptyStageArt(),
      el("b", {}, !scanConfigOpen() ? (own.length ? "Kein Scan offen" : "Noch kein Scan")
                  : SC.pillow ? "Noch kein Bild" : "Kein Bild ohne Pillow"),
      el("span", {}, !scanConfigOpen()
        ? {item: "Findet Items im Inventar und klickt sie an.",
           boss: "Erkennt den Boss und löst die passende Aktion aus.",
           icon: "Erkennt ein Symbol und löst eine Aktion aus."}[scanKind]
        : SC.pillow
        ? "Auf dem Screenshot zeichnest du danach die Slots."
        : "Für Bilder fehlt Pillow: pip install pillow"));
    if (!scanConfigOpen()) {
      empty.append(el("button", {class: "btn primary", onclick: scanCreate}, icon("plus"), "Neuen Scan anlegen"));
      if (own.length) empty.append(el("small", {}, "oder links einen auswählen"));
    }
    if (canShoot) {
      empty.append(el("button", {class: "btn primary",
                                 onclick: () => callScan("scan_screenshot", {kind: scanKind})},
                      "Screenshot aufnehmen"),
                   el("small", {}, "oder links in Schritt 1 ein Fenster wählen"));
    }
    return;
  }
  $("scan-surface").hidden = false;
  empty.hidden = true;
  // Ohne Bild bleibt die Flaeche leer, aber sie hat die Groesse und die Lage
  // der Slots — man sieht also, was der Scan hat, und kann es anfassen.
  $("scan-surface").classList.toggle("no-image", !photoPresent());
  $("scan-no-image").hidden = photoPresent();
  // Woran man merkt, dass eine ANDERE Flaeche dasteht: beim Bild der
  // Zeitstempel, sonst ihre Groesse. Ohne diese Marke passte entweder gar
  // nichts mehr ein (Zoom vom vorigen Scan) oder bei jedem Neuzeichnen wieder,
  // was jedes Hineinzoomen sofort zuruecksetzte.
  const badge = photoPresent() ? SC.photo.stamp
                         : -(SC.photo.width * 100000 + SC.photo.height);
  if (badge !== scanPhotoStamp) {
    scanPhotoStamp = badge;
    if (photoPresent()) {
      const url = await ask("scan_image");
      if (url) image.src = url;
    } else {
      image.removeAttribute("src");
    }
    scanFit();
  }
  $("scan-size").textContent = photoPresent()
    ? SC.photo.width + "×" + SC.photo.height
    : "kein Bild";
}

function scanFit() {
  if (!SC || !SC.photo) return;
  const stageWidth = $("scan-stage").clientWidth - 24;
  // Ein Bild wird nie vergroessert — jedes Pixel darueber waere erfunden, und
  // gemessen wird ohnehin im Original. Die aus den Slots gerechnete Flaeche hat
  // keine Pixel, die man faelschen koennte: sie darf die Buehne fuellen, sonst
  // haengt ein Inventar von 300 px verloren in einer Ecke.
  const limit = photoPresent() ? 1 : 4;
  scanZoom = Math.max(0.05, Math.min(limit, stageWidth / SC.photo.width));
  scanZoomManual = false;
  scanApplyZoom();
}

function scanApplyZoom() {
  if (!SC || !SC.photo) return;
  const f = $("scan-surface");
  f.style.width = Math.round(SC.photo.width * scanZoom) + "px";
  // Die Hoehe kommt sonst vom Bild. Ohne eines waere sie 0, und die Flaeche
  // haette weder Platz fuer die Slots noch etwas zum Anklicken.
  f.style.height = photoPresent() ? "" : Math.round(SC.photo.height * scanZoom) + "px";
  $("scan-zoom").textContent = Math.round(scanZoom * 100) + " %";
  scanOverlay();
}

/* ---- Umrechnung: Bildschirm <-> Bild. Die einzige Stelle, die das darf. ---- */

function scanToImage(x, y) {
  const f = SC.photo;
  return [(x - f.left) * f.scale, (y - f.top) * f.scale];
}

function scanToScreen(bx, by) {
  const f = SC.photo;
  return [Math.round(f.left + bx / f.scale), Math.round(f.top + by / f.scale)];
}

function scanTools() {
  $("scan-sequence").textContent = SC.sequence || "— keine Sequenz —";
  const choice = $("scan-open");
  choice.replaceChildren();
  choice.appendChild(el("option", {value: ""}, SC.scans.length
    ? "— keiner (ganzer Bestand) —" : "— noch kein Item-Scan —"));
  for (const c of SC.scans) {
    const o = el("option", {value: c.name}, c.name);
    if (c.name === SC.open) o.selected = true;
    choice.appendChild(o);
  }
  const open = SC.scans.find((c) => c.name === SC.open);
  const ready = scanConfigOpen();
  $("scan-stage").classList.toggle("search-active", scanSearching());
  const nameField = $("scan-name");
  nameField.value = open ? open.name : "";
  nameField.closest("label").hidden = !open;
  $("scan-scope").hidden = !open;
  $("scan-scope").textContent = open
    ? countText(open.slots.length, "Slot", "Slots") + " · " + countText(open.items.length, "Item", "Items")
    : countText(SC.slots.length, "Slot", "Slots") + " · " + countText(SC.items.length, "Item", "Items");

  const target = $("scan-modes");
  target.replaceChildren();
  for (const m of SCAN_MODES) {
    const on = SC.mode === m.key;
    target.appendChild(el("button", {
      class: "scan-mode" + (on ? " on" : ""),
      disabled: !ready,
      // Ein Umschalten sieht man einem Bedienelement nicht an — dieselbe Regel
      // wie bei der ELSE-Kachel im Inspektor. Es steht deshalb im Tooltip der
      // markierten Kachel UND im Hinweis unter dem Raster.
      title: on && m.key !== "choice"
        ? "Nochmal klicken = zurück zum Auswählen" : "",
      onclick: () => callScan("scan_mode_set", {mode: m.key, kind: scanKind}),
    },
      el("span", {}, m.text),
      el("span", {class: "key"}, m.shortcut),
      el("span", {class: "small"}, m.help)));
  }
  $("scan-modes-back").hidden = SC.mode === "choice";
  // **Was man ZWISCHENDURCH tut, braucht keinen Modus** — und die Erklaerung
  // dazu keinen eigenen Absatz. Sie stand als vier Zeilen Text unter den
  // Kacheln; das ⓘ zeigt sie auf Wunsch und merkt sich, ob es offen war.
  $("scan-photo-info").replaceChildren("Woher das Bild kommt", info(
    "Items werden aus diesem eingefrorenen Bild gelernt. Beim Lauf wird "
    + "dasselbe Fenster mit derselben Aufnahmemethode neu aufgenommen; die "
    + "Slots folgen seiner Position automatisch.", "recording"));
  $("scan-modes-direct").replaceChildren("Ohne Moduswechsel", info(
    "ALT+Klick misst den Hintergrund eines Slots, Doppelklick setzt seinen "
    + "Klickpunkt — beides wählt ihn gleich mit aus. Ein gewählter Slot lässt "
    + "sich mit der Maus ziehen oder mit den Pfeiltasten verschieben "
    + "(SHIFT = 10 px).", "direct"));
  const mode = SCAN_MODES.find((m) => m.key === SC.mode);
  $("scan-mode-short").textContent = mode ? mode.text : "";
  maintainCollapse();
  scanSteps();
  $("scan-photo").disabled = !SC.pillow || !ready;
  const windowSource = !!(SC.window_title || SC.window_id);
  $("scan-photo").textContent = windowSource ? "Fenster aufnehmen"
    : (SC.area ? "Bereich aufnehmen" : "Screenshot aufnehmen");

  // Der Bereich gilt fuer JEDE weitere Aufnahme dieses Scans — er muss also
  // dastehen, nicht nur in der Statuszeile aufblitzen.
  const sourceInfo = $("scan-source-info");
  const sourceName = $("scan-source-name");
  const bz = $("scan-area");
  const size = SC.area
    ? (SC.area[2] - SC.area[0]) + "×" + (SC.area[3] - SC.area[1])
    : "";
  sourceName.textContent = windowSource
    ? "Fenster „" + (SC.window_title || "gewählt") + "“"
    : (SC.area ? "Eigener Bildschirmausschnitt" : "Ganzer Bildschirm");
  const sourceDetails = [];
  if (windowSource) sourceDetails.push("Slots relativ");
  if (size) sourceDetails.push(size);
  if (!windowSource && SC.area) {
    sourceDetails.push("Position " + SC.area[0] + ", " + SC.area[1]);
  }
  if (!SC.window_available && SC.window_title) {
    sourceDetails.push("Fenster nicht geöffnet");
  }
  bz.textContent = sourceDetails.join(" · ");
  bz.hidden = !sourceDetails.length;
  // Bei einem gewaehlten Fenster steht dabei, was das bedeutet: es wird direkt
  // abgebildet, also darf das Studio davor liegen.
  sourceInfo.title = windowSource
    ? "Editor und Live-Scan verwenden dieselbe Aufnahmequelle. Verschieben wird automatisch ausgeglichen; beim Desktop-Fallback muss das Fenster sichtbar sein."
    : (SC.area ? "Ausschnitt vom Bildschirm — hier darf nichts davor liegen." : "");
  sourceInfo.classList.toggle("on", !!SC.area || windowSource);
  $("scan-fullscreen").disabled = !ready || (!SC.area && !windowSource) || !SC.pillow;
  // Aufziehen geht nur auf einem Bild — vorher gibt es nichts anzuklicken.
  const up = $("scan-draw-area");
  up.disabled = !ready || !photoPresent();
  up.classList.toggle("on", SC.mode === "area");
  scanMaintainWindows();
}

/** Nur die technischen Sonderwerkzeuge sind noch ein klassischer Klappbereich. */
function collapseDefault(key) { return false; }

function maintainCollapse() {
  for (const [key, id] of [["modes", "sec-modes"]]) {
    const closed = collapsed[key] === null ? collapseDefault(key)
                                            : collapsed[key];
    $(id).classList.toggle("closed", closed);
  }
}

/** Ein Assistent mit genau einer offenen Aufgabe und jederzeit erreichbaren Schritten. */
function scanSteps() {
  // Ohne Scan ist noch kein Schritt dran: der erste stand hervorgehoben da,
  // und jeder Knopf darin war gesperrt.
  const ready = scanConfigOpen();
  if (!ready) scanWizardStep = null;
  else if (!scanWizardStep) scanWizardStep = (SC.steps.find((s) => !s.done) || SC.steps.at(-1)).nr;
  for (const s of SC.steps) {
    const cardEl = $("scan-wizard-" + s.nr);
    const open = scanWizardStep === s.nr;
    cardEl.querySelector(".scan-wizard-header").disabled = !ready;
    cardEl.classList.toggle("open", open);
    cardEl.classList.toggle("done", s.done);
    $("scan-step-" + s.nr + "-nr").replaceChildren(s.done ? icon("check", 11) : String(s.nr));
    $("scan-step-" + s.nr + "-body").hidden = !open;
  }
  const scan = SC.scans.find((c) => c.name === SC.open);
  const slots = scan ? scan.slots.length : SC.slots.length;
  const items = scan ? scan.items.length : SC.items.length;
  $("scan-step-1-status").textContent = photoPresent()
    ? "Bild gespeichert · " + SC.photo.width + "×" + SC.photo.height : "Noch kein Bild";
  $("scan-step-2-status").textContent = slots
    ? slots + (slots === 1 ? " Slot" : " Slots") : "Noch keine Slots";
  $("scan-step-3-status").textContent = items
    ? items + (items === 1 ? " Item" : " Items") : "Noch keine Items";
  $("scan-step-4-status").textContent = SC.result
    ? SC.result.detected + " erkannt · " + SC.result.unknown + " unbekannt" : "Noch nicht getestet";
  $("scan-slots-find").disabled = !ready || !photoPresent() || !SC.pillow;
  $("scan-slot-new").disabled = !ready || !photoPresent() || !SC.pillow;
  // Nachziehen gibt es erst, wenn es etwas nachzuziehen gibt.
  $("scan-slots-regrid").hidden = slots < 2;
  $("scan-slots-regrid").disabled = !ready || !photoPresent() || !SC.pillow;
  $("scan-test").disabled = !ready || !photoPresent() || !slots;
  $("scan-learn").disabled = !ready || !photoPresent() || !slots;
}

let scanWindows = [];

/** Die offenen Fenster zur Auswahl — nur nachgeholt, wenn Pillow da ist. */
async function scanMaintainWindows() {
  const choice = $("scan-window");
  const next = $("scan-window-capture");
  const ready = scanConfigOpen();
  next.disabled = !SC.pillow || !ready;
  if (!SC.pillow) { choice.hidden = true; return; }
  choice.disabled = !ready;
  scanWindows = (await ask("scan_windows")) || [];
  choice.hidden = false;
  choice.replaceChildren();
  choice.appendChild(el("option", {value: ""}, scanWindows.length
    ? "— kein Fenster (ganzer Bildschirm) —" : "— keine Fenster gefunden —"));
  scanWindows.forEach((f, i) => {
    // Die Lage steht dabei, weil sie das einzige Unterscheidungsmerkmal ist,
    // wenn dasselbe Programm mehrmals offen ist.
    const b = f.area;
    const o = el("option", {value: String(i)},
      f.title + "  ·  " + (b[2] - b[0]) + "×" + (b[3] - b[1])
      + " ab (" + b[0] + ", " + b[1] + ")");
    // **Die Wahl bleibt stehen.** Seit die Auswahl nicht mehr selbst aufnimmt,
    // liegt zwischen "Fenster gewaehlt" und "Bild da" ein zweiter Klick — und
    // in dieser Zeit muss ablesbar sein, WAS aufgenommen wird.
    if (SC.window_id && f.id === SC.window_id) o.selected = true;
    choice.appendChild(o);
  });
  if (SC.window_title && !scanWindows.some((f) => f.id === SC.window_id)) {
    choice.appendChild(el("option", {
      value: "__nicht_offen__", selected: true, disabled: true,
    }, "„" + SC.window_title + "“ · momentan nicht geöffnet"));
  }
}

/** Stehen die Masken in der rechten Spalte?
 *
 * **Der ganze Listen-Block wandert, nicht nur die Eintraege.** Reiter, Filter
 * und Liste gehoeren zusammen; als der Reiter links stand und die Masken
 * rechts erschienen, aenderte die linke Spalte bei jedem Umschalten ihre
 * Hoehe, und ein Hinweis musste erklaeren, wohin der Inhalt verschwunden ist.
 *
 * Die Aufteilung ist damit nach VERANTWORTUNG geschnitten: links, wie der Scan
 * entsteht (Auswahl, Assistent, Modus-Kacheln), rechts, was drin ist.
 *
 * Boss- und Icon-Scans bleiben davon unberuehrt. Dort sind es nicht Dutzende
 * gleichartiger Dinge, sondern EIN Scan mit Region, Erkennung und Aktion — eine
 * Maske traegt das nicht, und die Liste ist drei Zeilen lang. */
function scanCardsRight() {
  return scanKind === "item";
}

/* **Die Liste steht rechts — die ganze, samt Reitern und Filter.**
 *
 * Der Schnitt geht nach VERANTWORTUNG, nicht nach Scan-Art: links, wie der
 * Scan entsteht (Auswahl, Assistent, Werkzeuge), rechts, was drin ist.
 *
 * Hier stand bis zum Umbau ein zweiter Listen-Block in der LINKEN Spalte, und
 * eine Funktion entschied je Reiter, welcher der beiden ihn fuellt. Das war
 * die Naht, an der die linke Spalte bei jedem Umschalten ihre Groesse aenderte
 * — und ein Hinweistext musste erklaeren, wohin der Inhalt verschwunden ist.
 * Ein Ort, ein Bauplan (`scanListBlock`).
 *
 * Als Masken kommen nur die Item-Listen (`scanCardsRight()`): dort stehen
 * Dutzende gleichartiger Dinge nebeneinander. Ein Boss- oder Icon-Scan ist
 * EINES — Region, Erkennung, Aktion —, das traegt keine Maske, und seine Liste
 * ist drei Zeilen lang. */

/** Welche Liste gilt: die gewaehlte, sonst die zur Lage passende Vorgabe. */
function scanActiveList() {
  if (scanList) return scanList;
  if (scanKind === "boss") return "bosses";
  if (scanKind === "icon") return "icons";
  return SC && SC.open ? "items" : "scans";
}

/** Namen so vergleichen, wie man sie liest: „Slot 2" vor „Slot 10".
 *
 * Ein reiner Zeichenvergleich sortiert „Slot 10" zwischen „Slot 1" und
 * „Slot 2" — bei fünfundvierzig durchnummerierten Slots ist die Liste damit
 * unbrauchbar, obwohl sie sortiert ist. */
function byName(a, b) {
  return String(a).localeCompare(String(b), "de", {numeric: true});
}

/** Der Anker, an dem der Fokus einen Neuaufbau ueberlebt — eine id je Maske.
 *
 * Ohne sie zaehlt `rememberFocus()` die Position ueber die ganze Spalte, und die
 * drei Felder, die man dort tippt, sortieren die Liste gerade um. */
function cardId(kind, name) { return "card:" + kind + ":" + name; }

/** Der Reiter folgt der Auswahl — aber nur, wenn sie sich geaendert hat.
 *
 * Ein Klick im Bild waehlt einen Slot. Steht gerade die Item-Liste offen,
 * geschieht rechts sonst nichts, und der Klick sieht wirkungslos aus. Beim
 * blossen Neuzeichnen darf dagegen nichts umschalten: sonst waere der Weg aus
 * der Slot-Liste heraus versperrt, solange ein Slot gewaehlt ist. */
function scanFollowTab() {
  if (!SC || scanKind !== "item") return;
  const now = SC.choice.kind + ":" + SC.choice.name;
  if (now === scanLastChoice) return;
  const first = scanLastChoice === null;
  scanLastChoice = now;
  // Der Scan hat seinen eigenen Weg (`scanTabAfterOpen`); und beim
  // allerersten Zeichnen gibt es keinen Wechsel, nur einen Anfangszustand.
  if (first) return;
  const target = {slot: "slots", item: "items"}[SC.choice.kind];
  if (target && scanActiveList() !== target) scanList = target;
}

/** Reiter, Filter und Liste — ein Bauplan, ein Ort. */
function scanListBlock(tabs, filter, target) {
  const open = scanActiveList();
  // Kopf und Liste werden getrennt gebaut (der Kopf klebt oben, die Liste
  // scrollt) — gerufen wird dieselbe Funktion zweimal, damit die Zuordnung
  // Reiter -> Inhalt an EINER Stelle steht und nicht an zweien auseinanderlaeuft.
  const on = (whereTo, kind) => { if (whereTo) whereTo.appendChild(kind); };
  if (scanKind !== "item") {
    if (scanKind === "icon") {
      on(tabs, el("button", {class: "tab on"},
        "Icon-Scans " + SC.icon_scans.length));
      return target ? detListIcons(target) : undefined;
    }
    // Zwei Listen, weil es zwei Orte sind: die Bosse DIESES Scans und die,
    // die in jedem gelten. Sie zusammenzuwerfen hiesse, den Unterschied zu
    // verlieren, an dem alles haengt.
    for (const [key, text, number] of [["bosses", "Bosse", detBosses().length],
                                     ["library", "Bibliothek",
                                      SC.boss_library.length]]) {
      on(tabs, el("button", {class: "tab" + (open === key ? " on" : ""),
        onclick: () => { scanList = key; renderScans(); }}, text + " " + number));
    }
    if (!target) return undefined;
    return open === "library" ? detListLibrary(target) : detListBosses(target);
  }
  // Die Zahl am Reiter ist die der SICHTBAREN Eintraege — sonst stuende dort 40,
  // waehrend zwei in der Liste stehen, und man sucht den Rest.
  // Reihenfolge = Rangfolge: der Scan ist das Uebergeordnete, Slots und Items
  // haengen an ihm.
  const groups = [["scans", "Scans", SC.scans.length, SC.scans.length],
                   ["slots", "Slots", scanVisible(SC.slots, false, "slot").length, SC.slots.length],
                   ["items", "Items", scanVisible(SC.items, true, "item").length, SC.items.length]];
  for (const [key, text, visible, total] of groups) {
    on(tabs, el("button", {
      class: "tab" + (open === key ? " on" : ""),
      title: visible === total ? "" : total + " insgesamt",
      onclick: () => { scanList = key;
                       scanOrderForget(); renderScans(); },
    }, text + " " + visible + (visible === total ? "" : "/" + total)));
  }
  if (filter) scanFilterRow(filter, open);
  if (!target) return undefined;
  if (open === "scans") return scanListScans(target);
  if (open === "slots") scanListSlots(target);
  else scanListItems(target);
  scanDeleteAll(target, open);
  return undefined;
}

/* **Alles löschen steht am Ende der Liste, nicht im Kopf.** Dort stand es
 * zwischen den Reitern und „Sortieren", genauso gestaltet wie Sortieren
 * (rot wurde es erst beim Zeigen) — der gefährlichste Knopf der Spalte lag
 * also da, wo man am häufigsten klickt, und sah aus wie der harmloseste. Man
 * braucht ihn selten, und wer ihn braucht, hat die Liste davor gesehen. */
function scanDeleteAll(target, open) {
  if (!SC.open) return;
  const kind = open === "slots" ? "slot" : "item";
  const total = open === "slots" ? SC.slots : SC.items;
  if (!total.length) return;
  target.appendChild(el("div", {class: "scan-delete-all"},
    el("button", {class: "btn danger", disabled: !total.length,
      title: "Löscht alle " + total.length + " " + (kind === "slot" ? "Slots" : "Items")
        + " aus „" + SC.open + "“ — nicht nur aus der Mitgliedschaft. "
        + "STRG+Z nimmt es zurück.",
      onclick: () => callScan("scan_delete_all", {kind: kind})},
      icon("trash"), "Alle " + total.length + " " + (kind === "slot" ? "Slots" : "Items")
        + " löschen")));
}

/** Was die Liste einschraenkt: Kategorie; Bestand gehoert immer zum Scan. */
function scanFilterRow(filter, open) {
  if (open === "items" && SC.categories.length) {
    filter.appendChild(selection("", [{value: "", text: "alle Kategorien"}].concat(
      SC.categories.map((k) => ({value: k, text: k}))), scanCategory,
      (v) => { scanCategory = v; renderScans(); }));
  }
}

/* **Sortiert wird beim Laden und auf Knopfdruck — nicht bei jedem Tastendruck.**
 *
 * Die Liste ordnet nach Kategorie, Prioritaet und Name. Sortierte sie sich nach
 * JEDER Aenderung neu, springt genau das Item weg, an dem man gerade tippt: man
 * tippt eine 2, die Zeile rutscht drei Plaetze hoch, das naechste Feld ist ein
 * anderes. Gemerkt wird deshalb die Reihenfolge, in der zuletzt sortiert wurde;
 * neu Dazugekommenes und alles, was seine Kategorie gewechselt hat, haengt sich
 * ans Ende seiner Gruppe.
 *
 * Aufgefrischt wird sie beim Laden, beim Wechsel des Zusammenhangs (anderer
 * Scan, anderer Reiter) und durch „Sortieren". Reiner Oberflaechenzustand — die
 * Datei kennt keine Reihenfolge. */
let scanOrder = {item: null, slot: null};

function scanOrderForget() {
  scanOrder = {item: null, slot: null};
}

/** Die eingefrorene Gruppe eines Namens — oder `null`, wenn er neu ist.
 *
 * **Die Kategorie war der erste Sortierschluessel und damit das letzte Feld,
 * das die Zeile noch wegspringen liess.** Sie beim Tippen auszuwerten heisst:
 * ein Item, das gerade „Helme" bekommt, wandert im selben Moment in eine andere
 * Gruppe — mitten in der Bearbeitung, und der naechste TAB landet woanders.
 *
 * Eingefroren wird sie deshalb zusammen mit dem Rang. Die Ueberschriften kommen
 * aus dieser Momentaufnahme, nicht aus dem aktuellen Wert; damit bleibt die
 * Gliederung genau die, die zuletzt sortiert wurde. Was die Kategorie
 * inzwischen gewechselt hat, sagt seine Maske (`i.kategorie` steht im
 * Bedienelement) und die Zustandszeile. */
function scanOrderGroup(kind) {
  const memo = scanOrder[kind];
  if (!memo) return null;
  const groups = new Map();
  for (const e of memo) groups.set(e.name, e.group);
  return (name) => (groups.has(name) ? groups.get(name) : null);
}

/** Umbenennen aendert den Namen, nicht den Rang.
 *
 * Die gemerkte Reihenfolge haengt am Namen — ohne das Nachziehen ist ein gerade
 * umbenanntes Item „unbekannt" und rutscht ans Ende seiner Gruppe. Genau beim
 * Namen tippt man aber, und beim TAB aus dem Feld sprang die Zeile weg: dieselbe
 * Beschwerde wie beim Sortieren nach jedem Tastendruck, nur an einem Feld.
 *
 * Eingetragen werden BEIDE Namen (neu vor alt). Lehnt die Bruecke den neuen ab
 * — schon vergeben —, heisst das Item weiter wie vorher und behaelt trotzdem
 * seinen Platz; die Raenge verschieben sich dabei gleichmaessig, verglichen
 * werden sie ohnehin nur gegeneinander. */
function scanOrderRename(kind, old, next) {
  const memo = scanOrder[kind];
  if (!memo || !next || old === next) return;
  const i = memo.findIndex((e) => e.name === old);
  if (i >= 0) memo.splice(i, 1, {name: next, group: memo[i].group}, memo[i]);
}

/** Die gemerkte Vorschau auf den neuen Namen mitnehmen.
 *
 * Der Zwischenspeicher haengt am ITEM-Namen, das Bild aber an der
 * Template-DATEI — und die heisst nach dem Umbenennen genauso wie vorher. Ohne
 * das Mitnehmen galt die Vorschau als fehlend: die Maske wurde einmal ohne Bild
 * gezeichnet, `scanFetchPreviews()` holte dieselben Bytes noch einmal aus
 * Python und baute die Spalte danach ein zweites Mal auf. Sichtbar war das als
 * kurzes Flackern beim Umbenennen — dasselbe Bild, zwei Neuaufbauten.
 *
 * Der alte Eintrag bleibt stehen, aus demselben Grund wie bei
 * `scanOrderRename()`: lehnt die Bruecke den neuen Namen ab (Dublette,
 * leer), zeigt die Maske weiter unter dem alten Namen — und braucht dort ihr
 * Bild.
 */
function scanPreviewRename(kind, old, next) {
  if (kind !== "item" || !next || old === next) return;
  const image = scanPreviews.get(old);
  if (image) scanPreviews.set(next, image);
}

/** Die gemerkte Reihenfolge als Rang je Name; unbekannt = ans Ende. */
function scanOrderRank(kind) {
  const memo = scanOrder[kind];
  if (!memo) return null;
  const rankNr = new Map();
  memo.forEach((e, i) => rankNr.set(e.name, i));
  return (name) => (rankNr.has(name) ? rankNr.get(name) : Number.MAX_SAFE_INTEGER);
}

/** Was die Liste zeigt: gefiltert nach offenem Scan und Kategorie.
 *
 * **„Gehoert dazu ODER wird gerade gesehen"** — die zweite Haelfte ist die
 * nuetzlichere: ein Item, das ein anderes Spiel schon kennt, steht da, bevor
 * jemand auf die Idee kommt, es neu zu lernen. Slots tragen das Merkmal nicht,
 * sie sind Bildschirm-Koordinaten und gehoeren immer genau einem Spiel.
 *
 * Dazu, was gerade abgewaehlt wurde (s. o.) — sonst nimmt der Filter einem den
 * Rueckweg. */
function scanVisible(entries, withCategory, kind) {
  let listEl = entries;
  if (withCategory && scanCategory)
    listEl = listEl.filter((e) => (e.category || "") === scanCategory);
  return listEl;
}

/** Ein Namensfeld in einer Maske — mit dem Fokus-Anker fuer das Umbenennen. */
function cardName(kind, name, title, setter) {
  const field = el("input", {value: name, autocomplete: "off", title: title});
  field.addEventListener("change", () => {
    const next = field.value.trim();
    // DREI Dinge haengen am Namen: der Anker fuer den Fokus, der Rang in der
    // Liste und die gemerkte Vorschau. Wer umbenennt, sagt allen dreien vorher
    // Bescheid — wer eines vergisst, sieht es sofort: der Fokus springt weg,
    // die Zeile wandert, oder das Bild blinkt.
    focusRename(cardId(kind, name), cardId(kind, next));
    scanOrderRename(kind, name, next);
    scanPreviewRename(kind, name, next);
    setter(field.value);
  });
  field.addEventListener("keydown", (e) => { if (e.key === "Enter") field.blur(); });
  return field;
}

/** Das Gehaeuse einer Maske: id, Auswahl-Ring, Klick zum Waehlen, Detailteil.
 *
 * **Eine Bauform fuer Scans, Slots und Items.** Sie unterscheiden sich in dem,
 * was drinsteht — nicht darin, wie man sie anfasst. Vorher waren es drei
 * Formen an zwei Orten, und ein Slot liess sich nur ueber vier Zahlenfelder
 * bearbeiten, waehrend ein Item eine Maske hatte. */
function buildCard(kind, name, selected, parts, detail, onChoose) {
  const card = el("div", {class: "scan-card" + (selected ? " on" : ""),
                           id: cardId(kind, name)});
  for (const part of parts) card.appendChild(part);
  if (selected && detail) {
    const boxEl = el("div", {class: "scan-card-detail"});
    detail(boxEl);
    card.appendChild(boxEl);
  }
  // Ein Klick auf die Maske waehlt sie; ein zweiter klappt ein offenes Item
  // wieder zu. Felder und Knoepfe sind davon ausgenommen, sonst wuerde schon
  // das Bearbeiten den Detailteil unter der Hand schliessen.
  card.addEventListener("click", (e) => {
    if (e.target.closest("input, label, button, select, summary, details")) return;
    if (selected && kind === "item") {
      callScan("scan_select", {kind: "item", name: ""});
    } else if (!selected) {
      onChoose();
    }
  });
  return card;
}

function scanListSlots(target) {
  // **Die stabile ID ist die Reihenfolge.** Scan-Position, Name und Reihenfolge
  // in der Datei koennen sich aendern; die ID bezeichnet den Slot dauerhaft.
  // Deshalb gilt sie auch ueber die Grenze „gehoert zum offenen Scan" hinweg.
  // Alte oder ungueltige IDs landen am Ende und werden dort nach Namen stabil
  // geordnet — die Ansicht erfindet keine Reparatur fuer Bestandsdaten.
  const rankNr = scanOrderRank("slot");
  const listEl = scanVisible(SC.slots, false, "slot").slice().sort((a, b) =>
    rankNr ? (rankNr(a.name) - rankNr(b.name))
         : (((Number(a.id) > 0 ? Number(a.id) : Number.MAX_SAFE_INTEGER)
              - (Number(b.id) > 0 ? Number(b.id) : Number.MAX_SAFE_INTEGER))
             || byName(a.name, b.name)));
  if (!rankNr) scanOrder.slot = listEl.map((s) => ({name: s.name, group: ""}));
  if (!listEl.length) {
    target.appendChild(el("p", {class: "hint"}, SC.slots.length
      ? "Dieser Scan benutzt keinen Slot. Filter ausschalten und Slots anhaken."
      : "Noch keine Slots. Links „Slots automatisch finden“ oder „Einzelnen Slot zeichnen“."));
    return;
  }
  for (const s of listEl) target.appendChild(scanSlotCard(s));
}

/** Ein Slot als Maske — dieselbe Bauform wie beim Item.
 *
 * **Was man an einem Slot tippt, ist sein Name; alles andere zieht man im
 * Bild.** Deshalb traegt die zweite Zeile keinen Regler, sondern den Stand:
 * Groesse, Klickpunkt und was zuletzt darin erkannt wurde. Die Zahlen dazu
 * klappen im Detailteil auf, wie beim Item die Konfidenz. */
function scanSlotCard(s) {
  const setter = (field, value) => callScan("scan_slot_set",
                                        {name: s.name, field: field, value: value});
  const selected = SC.selection.includes(s.name)
                || (SC.choice.kind === "slot" && SC.choice.name === s.name);
  const name = cardName("slot", s.name,
    "Name — zugleich die Referenz in jedem Scan", (v) => setter("name", v));
  // **Die ID ist eine reine Anzeige-Kachel, kein Knopf.** Sie bleibt gleich,
  // auch wenn der Slot im offenen Scan ab- und wieder angeschaltet wird — DAS
  // ändert nur seine STELLE (er wandert ans Ende der Mitgliederliste), nicht
  // seine Identität. Die Stelle steht deshalb nur noch im Tooltip, nicht mehr
  // in der Zahl selbst.
  const id = el("span", {class: "num",
    title: s.number
      ? "Slot-ID #" + s.id + " — bleibt gleich, auch beim Ab-/Wieder-Anschalten. "
        + "Läuft in „" + SC.open + "“ als " + s.run_index + ". von " + s.total + "."
        + (s.run_index !== s.number ? " (rückwärts)" : "")
      : "Slot-ID #" + s.id + " — bleibt gleich, auch beim Ab-/Wieder-Anschalten."},
    "#" + s.id);
  const box = el("input", {type: "checkbox",
    "aria-label": s.name + " ein- oder ausschalten"});
  box.checked = !!s.active;
  box.addEventListener("change", () => setter("active", box.checked));
  const onOff = el("label", {class: "on scan-slot-toggle",
    title: s.active ? "Slot ist aktiv — ausschalten" : "Slot ist aus — einschalten"}, box);
  const fields = el("div", {class: "scan-card-fields"}, name, scanSlotState(s));
  const card = buildCard("slot", s.name, selected,
    [el("div", {class: "scan-badge"}, onOff, id),
     el("span", {class: "dot" + (s.color ? "" : " without"),
                  title: s.color ? "Hintergrund " + s.color : "Hintergrund nicht gemessen",
                  style: s.color ? "background:" + s.color : ""}),
     fields],
    (boxEl) => scanSlotDetails(boxEl, s),
    () => callScan("scan_select", {kind: "slot", name: s.name}));
  card.classList.toggle("off", !s.active);
  return card;
}

/** Die Zustandszeile eines Slots: Groesse, Warnung, letzter Treffer. */
function scanSlotState(s) {
  // Die Groesse ist ein gemessener WERT, kein Satz — also dieselbe Kachel wie
  // die Nummer daneben. Was daneben steht („Item 1", „unbekannt", „→ Helme"),
  // ist eine Aussage und bleibt Text.
  const parts = [el("span", {class: "num"}, s.width + "×" + s.height)];
  if (!s.active) parts.push(el("span", {class: "small slot-off"}, "aus"));
  // Ein winziger Slot ist im Bild kaum zu treffen — in der Liste ist er so
  // gross wie jeder andere. Deshalb steht die Warnung HIER: das ist der Weg,
  // ihn auszuwaehlen und zu loeschen.
  if (s.tiny) {
    parts.push(el("span", {class: "small", style: "color:var(--err)",
      title: "Zu klein zum Erkennen — hier auswählen und löschen"}, icon("warn"), " zu klein"));
  } else if (s.match && s.match.name) {
    parts.push(el("span", {class: "small", style: "color:var(--slot-ok)"}, s.match.name));
  } else if (s.match) {
    // Nichts erkannt = hier ist noch zu lernen. Dieselbe Farbe wie sein
    // Rechteck im Bild, damit Liste und Bild zusammengehen.
    parts.push(el("span", {class: "small", style: "color:var(--slot-empty)"},
                  "unbekannt"));
  }
  return el("div", {class: "scan-card-state"}, parts);
}

function scanListItems(target) {
  // **Gesortiert wird nur auf Ansage.** Steht eine gemerkte Reihenfolge, gilt
  // ausschliesslich sie — auch fuer die Gruppen, denn die Kategorie war als
  // erster Schluessel das letzte Feld, das die Zeile noch wegspringen liess.
  // Ohne Merkposten (erster Aufbau, „Sortieren", Neu laden) wird frisch geordnet.
  const rankNr = scanOrderRank("item");
  const group = scanOrderGroup("item");
  const fresh = (a, b) =>
    (SC.open ? Number(!!b.included) - Number(!!a.included) : 0) ||
    Number(!!b.active) - Number(!!a.active) ||
    a.priority - b.priority || a.name.localeCompare(b.name, "de");
  // **Gruppen, in denen nichts eingeschaltet ist, stehen hinten.** Selbst gelernte
  // Items kommen ausgeschaltet in „Auto“, und A steht im Alphabet vorn: an einem
  // echten Scan lagen 48 davon vor den 21, die er benutzt.
  const used = new Set(SC.items.filter((i) => i.active).map((i) => i.category || ""));
  const place = (i) => used.has(i.category || "") ? 0 : 1;
  const listEl = scanVisible(SC.items, true, "item").slice().sort((a, b) =>
    rankNr ? (rankNr(a.name) - rankNr(b.name)) || fresh(a, b)
         : (place(a) - place(b) || (a.category || "").localeCompare(b.category || "", "de")
            || fresh(a, b)));
  if (!rankNr) {
    scanOrder.item = listEl.map((i) => ({name: i.name, group: i.category || ""}));
  }
  if (!listEl.length) {
    target.appendChild(el("p", {class: "hint"}, SC.items.length
      ? "Kein Item passt zum Filter. Der Bestand hat " + SC.items.length + " Stück."
      : SC.slots.length
      ? "Noch keine Items. Einen Slot wählen und „Item lernen“, oder alle auf einmal."
      : "Noch keine Items. Zuerst links die Slots festlegen (Schritt 2)."));
    return;
  }
  scanFetchPreviews(listEl.map((i) => i.name));
  let lastCategory = null;
  for (const i of listEl) {
    // Die Ueberschrift kommt aus der EINGEFRORENEN Gruppe, nicht aus dem
    // aktuellen Wert: sonst reisst ein gerade geaendertes Item eine zweite
    // Ueberschrift mitten in die Liste. Wo es hinwandert, sagt seine Maske.
    const frozen = group ? group(i.name) : null;
    const category = (frozen === null ? (i.category || "") : frozen)
                      || "Ohne Kategorie";
    if (category !== lastCategory) {
      target.appendChild(scanCategoryHeader(category, listEl));
      lastCategory = category;
    }
    target.appendChild(scanItemCard(i, frozen));
  }
}

/** Die Gruppenueberschrift — und zugleich der Weg, die Kategorie umzubenennen.
 *
 * **Die Kategorie ist kein eigenes Objekt**, sondern ein Feld an jedem Item;
 * zwei Gruppen zusammenzulegen hiess deshalb, jede Maske einzeln anzufassen.
 * Der Katalog ordnet bewusst ENG ein (dreizehn Kategorien mit je einem Item bei
 * einem echten Bestand), Zusammenlegen ist also der Normalfall und kein
 * Sonderfall.
 *
 * Getippt wird in der Ueberschrift selbst: sie traegt den Namen ohnehin, und
 * ein zweites Feld daneben waere dieselbe Sache an zwei Stellen. Gemeldet wird
 * bei `change`, nicht bei jedem Tastendruck — sonst zoege jedes Zeichen alle
 * Items mit.
 */
function scanCategoryHeader(category, listEl) {
  const empty = category === "Ohne Kategorie";
  const value = empty ? "" : category;
  const count = listEl.filter((i) => (i.category || "") === value).length;
  const field = el("input", {class: "scan-category-field", value: value,
    placeholder: "ohne Kategorie",
    title: "Gilt für alle Items der Gruppe. Leer = ohne Kategorie, Name einer anderen Gruppe = " +
      "zusammenlegen."});
  field.addEventListener("change", () => {
    if (field.value.trim() === value) return;
    callScan("scan_category_rename", {old: value, new: field.value.trim()});
  });
  field.addEventListener("keydown", (e) => { if (e.key === "Enter") field.blur(); });
  return el("div", {class: "scan-category-header"}, field,
            el("span", {class: "num"}, String(count)));
}

/** Ein Item als kleine Maske: Haken, Name, Kategorie, Prioritaet — in der Liste.
 *
 * Ein Ein-Aus-Knopf war zu wenig: alles andere kostete einen Klick in die Liste,
 * einen Blick nach rechts und einen Weg zurueck, bei sechzig Items sechzig Mal.
 *
 * Was selten gebraucht wird (Vorlagen, Marker, Konfidenz, Loeschen), klappt
 * darunter auf. Name, Kategorie und Prioritaet stehen NUR hier — dieselbe Sache
 * an zwei Stellen waeren zwei Wahrheiten. */
function scanItemCard(i, frozen) {
  const setter = (field, value) => callScan("scan_item_set",
                                        {name: i.name, field: field, value: value});
  const selected = SC.choice.kind === "item" && SC.choice.name === i.name;
  const image = scanPreviews.get(i.name);

  const box = el("input", {type: "checkbox",
    "aria-label": i.name + " ein- oder ausschalten"});
  box.checked = !!i.active;
  box.addEventListener("change", () => setter("active", box.checked));
  const onOff = el("label", {class: "on scan-slot-toggle",
    title: i.active ? "Item ist aktiv — ausschalten" : "Item ist aus — einschalten"}, box);

  const name = cardName("item", i.name,
    "Name — zugleich die Referenz in jedem Scan", (v) => setter("name", v));

  // Vorhandene anklicken, neue tippen — dasselbe Bedienelement wie in der
  // Lern-Vorschau. Ein freies Textfeld allein macht aus „Helme" und „helme"
  // zwei Kategorien, und Items derselben Kategorie konkurrieren miteinander.
  const cat = categoryChooser(i.category || "", (v) => setter("category", v),
    {title: "Items derselben Kategorie konkurrieren; die kleinere Priorität gewinnt",
     empty: "— ohne —", key: "item:" + i.name});

  // **Die Zahl allein sagt nicht, ob sie frei ist.** Teilt sich das Item seinen
  // Rang mit einem anderen derselben Kategorie, entscheidet die Scan-Reihenfolge
  // — also der Zufall. Das steht am Feld, nicht erst im aufgeklappten Detail:
  // getippt wird hier.
  const collision = priorityDuplicate(i);
  const rank = el("input", {
    type: "number", value: i.priority, min: 0, step: 1,
    class: collision.length ? "duplicate" : "",
    title: collision.length
      ? "P" + i.priority + " hat auch: " + collision.join(", ")
        + " — bei gleicher Zahl entscheidet der Zufall"
      : "Priorität — kleiner gewinnt" + (i.category
          ? " (frei in „" + i.category + "“: P"
            + nextFreePriority(i.category, i.name) + ")"
            + "; 0 = ganz nach vorn, die anderen rücken um eins"
          : ", zählt nur innerhalb einer Kategorie")});
  rank.addEventListener("change", () => {
    if (rank.value.trim() !== "") setter("priority", Number(rank.value));
  });
  rank.addEventListener("keydown", (e) => { if (e.key === "Enter") rank.blur(); });

  const fields = el("div", {class: "scan-card-fields"}, name,
    el("div", {class: "scan-card-bottom"}, cat, rank), scanItemState(i, frozen));

  const card = buildCard("item", i.name, selected,
    [el("div", {class: "scan-badge"}, onOff),
     image ? el("img", {class: "mini", src: image, alt: ""})
          : el("span", {class: "dot" + (i.marker.length ? "" : " without"),
                        style: i.marker.length ? "background:" + i.marker[0] : ""}),
     fields],
    // **Das Gewaehlte klappt seine Einstellungen hier auf**, statt sie in eine
    // andere Spalte zu legen: Vorlage, Marker, Konfidenz und Loeschen gehoeren
    // diesem Item, und man sieht beim Arbeiten daran nicht zwischen zwei Orten
    // hin und her. Nur beim gewaehlten — sechzig aufgeklappte Bloecke waeren
    // keine Liste mehr.
    (boxEl) => scanItemDetails(boxEl, i),
    () => callScan("scan_select", {kind: "item", name: i.name}));
  card.classList.add("scan-item-card");
  card.classList.toggle("off", !i.active);
  return card;
}

/** Die Zustandszeile einer Item-Maske: erkannt, stumm, fehlende Vorlage.
 *
 * **„Items erkennen" war in dieser Liste unsichtbar.** Der Knopf faerbte die
 * Rechtecke im Bild und fuellte die Ergebnisleiste — wer aber in der Item-Liste
 * stand (und das ist die Liste, in der man arbeitet), sah nach dem Klick
 * nichts und hielt ihn fuer wirkungslos. Hier steht jetzt, WO das Item gerade
 * gefunden wurde. */
function scanItemState(i, frozen) {
  const parts = [];
  // Die Kategorie ist gewechselt, die Zeile steht aber noch unter der alten
  // Ueberschrift — das muss dastehen, sonst liest sich die Liste falsch.
  if (frozen !== null && frozen !== undefined
      && (i.category || "") !== frozen) {
    parts.push(el("span", {style: "color:var(--accent)",
      title: "Beim nächsten „Sortieren“ rutscht das Item in diese Gruppe"},
      "→ " + (i.category || "ohne Kategorie")));
  }
  if ((i.detected_in || []).length) {
    parts.push(el("span", {style: "color:var(--slot-ok)"},
      "erkannt in " + i.detected_in.slice(0, 2).join(", ")
      + (i.detected_in.length > 2 ? " +" + (i.detected_in.length - 2) : "")));
  }
  if (i.silent) {
    parts.push(el("span", {style: "color:var(--err)",
      title: "Weder Template noch Marker — dieses Item wird nie erkannt"}, "stumm"));
  } else if (!(i.templates || []).length) {
    parts.push(el("span", {class: "mono"}, i.marker.length + " Marker"));
  }
  if ((i.missing_scan_sizes || []).length) {
    parts.push(el("span", {style: "color:var(--accent)",
      title: "Für die Slot-Grössen dieses Scans gibt es noch keine Vorlage"},
      "Vorlage fehlt"));
  }
  const collision = priorityDuplicate(i);
  if (collision.length) {
    parts.push(el("span", {style: "color:var(--accent)",
      title: "Gleiche Priorität wie " + collision.join(", ")
             + " — welches zuerst geklickt wird, entscheidet der Zufall"},
      "P" + i.priority + " doppelt"));
  }
  if (i.confirmation) {
    parts.push(el("span", {class: "mono", title: "Nach dem Klick wird bestätigt: "
      + i.confirmation.text}, "+ Bestätigung"));
  }
  return el("div", {class: "scan-card-state"}, parts);
}

function scanListScans(target) {
  if (!SC.scans.length) {
    target.appendChild(el("p", {class: "hint"},
      "Noch kein Item-Scan."));
  }
  for (const c of SC.scans) target.appendChild(scanScanCard(c));
}

/** Ein Item-Scan als Maske: Name, Umfang — und seine Einstellungen darunter.
 *
 * **Hier lag die Luecke, durch die ein Scan gar nicht mehr zu loeschen war.**
 * Ein Klick auf die Zeile oeffnete ihn, das Oeffnen schaltete auf die
 * Item-Liste um, und die Scan-Einstellungen standen in einer Spalte, die man
 * damit gerade verlassen hatte. Jetzt bleibt der Reiter stehen, und alles, was
 * dem Scan gehoert, klappt in seiner Maske auf. */
function scanScanCard(c) {
  const open = SC.open === c.name;
  const name = el("span", {class: "scan-card-name",
    title: "Ein Block vom Typ ITEM-SCAN verweist per Name hierauf"}, c.name);
  const stamp = el("div", {class: "scan-card-state"},
    el("span", {class: "small mono"},
       countText(c.slots.length, "Slot", "Slots") + " · " + countText(c.items.length, "Item", "Items")),
    open ? el("span", {class: "small", style: "color:var(--slot-ok)"}, "offen") : null,
    c.missing_items.length
      ? el("span", {class: "small", style: "color:var(--err)",
                    title: "Zeigt ins Leere: " + c.missing_items.join(", ")},
           c.missing_items.length + "× fehlt")
      : null);
  return buildCard("scan", c.name, open,
    [el("span", {}),
     el("span", {class: "dot" + (open ? "" : " without"),
                 style: open ? "background:var(--slot-ok)" : ""}),
     el("div", {class: "scan-card-fields"}, name, stamp)],
    (boxEl) => scanScanDetails(boxEl, c),
    // Waehlen und Oeffnen sind hier dasselbe: ein Scan, den man ansieht, ist
    // der, an dem man arbeitet. Der Reiter bleibt dabei stehen — sonst
    // verschwindet die Maske, die sich gerade aufgeklappt hat.
    () => { scanTabAfterOpen = "scans";
            callScan("scan_open", {name: c.name}); });
}

/** Template-Bilder nachholen, die wir noch nicht haben — in EINEM Aufruf. */
async function scanFetchPreviews(names) {
  const missing_items = names.filter((n) => !scanPreviews.has(n));
  if (!missing_items.length) return;
  // Vormerken, damit ein zweiter Aufbau nicht nochmal fragt.
  for (const n of missing_items) scanPreviews.set(n, "");
  const answer = await ask("scan_preview", {names: missing_items});
  if (!answer) return;
  let next = false;
  for (const [name, url] of Object.entries(answer)) {
    if (url) { scanPreviews.set(name, url); next = true; }
  }
  if (!next || view !== "scans") return;
  // Ein Vorschaubild ist kein Grund, das Feld unter dem Cursor zu ersetzen
  // (s. `scanEditing`) — es kommt beim Verlassen des Felds.
  if (scanEditing()) { scanRenderOwed = true; return; }
  scanInspector();
}

/* ------------------------------------------------------------------ Overlay */

function scanOverlay() {
  const svg = $("scan-overlay");
  if (!SC || !SC.photo) { svg.replaceChildren(); return; }
  const f = SC.photo;
  svg.setAttribute("viewBox", "0 0 " + f.width + " " + f.height);
  svg.replaceChildren();
  // Schrift und Punktgroessen werden gegen den Zoom gerechnet, damit sie in
  // jeder Vergroesserung gleich gross auf dem Schirm stehen. Striche erledigt
  // `vector-effect` im CSS.
  const px = 1 / Math.max(scanZoom, 0.001);
  // Bei offenem Item-Scan: seine Slots normal, alle anderen gestrichelt und
  // blass. Ohne das muss man Liste und Bild im Kopf zusammenbringen.
  // Was gerade gezogen wird, wird SCHON VERSCHOBEN gezeichnet — sonst zieht man
  // blind und sieht das Ergebnis erst beim Loslassen. Nur eine Zeichnung: die
  // Daten aendert erst der Aufruf beim Loslassen.
  const dragState = scanDragOffset || [0, 0];
  const dragged = dragState[0] || dragState[1]
    ? new Set(scanSelectedSlots().map((s) => s.name)) : null;

  // Slots gehoeren dem Item-Scan. Auf einem Boss-Bild waeren 45 Rechtecke kein
  // Ueberblick, sondern ein Gitter ueber der einen Region, um die es geht.
  for (const s of (scanKind === "item" ? SC.slots : [])) {
    const v = dragged && dragged.has(s.name) ? dragState : [0, 0];
    const [x1, y1] = scanToImage(s.region[0] + v[0], s.region[1] + v[1]);
    const [x2, y2] = scanToImage(s.region[2] + v[0], s.region[3] + v[1]);
    // Gewaehlt ist, was in der Auswahl steht — bei einem Rechteck sind das
    // dreissig. `SC.choice` bleibt der eine, den der Inspektor bearbeitet.
    const selected = SC.selection.includes(s.name)
      || (SC.choice.kind === "slot" && SC.choice.name === s.name);
    // Gruen = hier liegt ein Item, das der Scan kennt; Rot = nichts erkannt,
    // hier ist zu tun. Ein drittes („erkannt, aber nicht in diesem Scan") gibt
    // es nicht mehr: der Scan besitzt seine Items, fremde sieht er nicht an.
    const state = s.match ? (s.match.name ? " match" : " empty") : "";
    const off = s.active ? "" : " off";
    // Die Fuellung traegt denselben Zustand wie der Umriss: auf einem bunten
    // Spielbild ist die Flaeche das, was man sieht, der Strich schaerft nur.
    svg.appendChild(svgEl("rect", {x: x1, y: y1, width: x2 - x1, height: y2 - y1,
      class: "scan-fill" + state + off + (selected ? " selected" : "")}));
    svg.appendChild(svgEl("rect", {x: x1, y: y1, width: x2 - x1, height: y2 - y1,
      class: "scan-slot" + state + off + (selected ? " selected" : "")}));
    // **Ein Name je Slot, und er steht IN seinem Rechteck.** Vorher stand der
    // Slot-Name darueber und das erkannte Item darunter — bei einem Raster
    // lagen damit „Item 1" (unter Reihe 1) und „Slot 6" (ueber Reihe 2) direkt
    // aufeinander, und welcher Name zu welchem Rechteck gehoert, musste man
    // raten. Jetzt: das erkannte Item unten im Slot (das ist die Auskunft, um
    // die es beim Hinsehen geht), der Slot-Name nur beim gewaehlten und beim
    // Slot unter dem Zeiger — er steht ohnehin in der Liste rechts.
    //
    // Nur, wenn er hineinpasst: die Schrift steht in SCHIRM-Pixeln (gegen den
    // Zoom gerechnet), der Slot in Bild-Pixeln. Der gewaehlte behaelt seinen immer.
    const wideMode = (x2 - x1) * scanZoom;      // Breite auf dem Schirm
    const pointedAt = s.name === scanHover;
    if (selected || pointedAt) {
      svg.appendChild(svgEl("text", {x: x1, y: y1 - 3 * px, class: "scan-badge" + off,
        "font-size": 11 * px, "stroke-width": 3 * px}, s.name));
    }
    if (s.match && s.match.name && (wideMode >= 34 || selected || pointedAt)) {
      // Dieselbe Quelle wie der Umriss — sonst laeuft die Marke von ihrem
      // eigenen Rechteck farblich weg. Gekuerzt auf die Slotbreite: ein
      // langer Name liefe sonst in den Nachbarn hinein.
      const fits = Math.max(3, Math.floor(wideMode / 6.2) - 1);
      const text = s.match.name.length > fits && !(selected || pointedAt)
        ? s.match.name.slice(0, fits - 1) + "…" : s.match.name;
      svg.appendChild(svgEl("text", {x: x1 + 3 * px, y: y2 - 4 * px, class: "scan-badge",
        "font-size": 10 * px, "stroke-width": 3 * px,
        fill: SLOT_COLOR.match}, text));
    }
    const [kx, ky] = scanToImage(s.click_pos[0] + v[0], s.click_pos[1] + v[1]);
    const arm = 4 * px;
    svg.appendChild(svgEl("path", {class: "scan-cross" + off,
      d: `M${kx - arm} ${ky}H${kx + arm}M${kx} ${ky - arm}V${ky + arm}`}));
  }

  if (scanKind !== "item") detOverlay(svg, px);

  // Der Suchbereich der Slot-Erkennung steht, bis die Farbe gezeigt ist. Ohne
  // ihn klickt man den Hintergrund an, ohne zu sehen, worin gesucht wird — und
  // ein zu eng gezogener Bereich saehe genauso aus wie ein zu weiter.
  if (SC.search_area) {
    const [ax, ay] = scanToImage(SC.search_area[0], SC.search_area[1]);
    const [bx, by] = scanToImage(SC.search_area[2], SC.search_area[3]);
    svg.appendChild(svgEl("rect", {class: "scan-search-area",
      x: ax, y: ay, width: bx - ax, height: by - ay}));
    svg.appendChild(svgEl("text", {x: ax, y: ay - 4 * px, class: "scan-badge",
      "font-size": 11 * px, "stroke-width": 3 * px, fill: "#7C9CF5"},
      "Suchbereich — jetzt leeren Slot-Hintergrund anklicken"));
  }

  // Die erste Ecke und das entstehende Rechteck: ohne die sieht man beim
  // Aufziehen nicht, was man gerade baut.
  if (SC.corner) {
    const [ex, ey] = scanToImage(SC.corner[0], SC.corner[1]);
    svg.appendChild(svgEl("circle", {cx: ex, cy: ey, r: 3 * px, class: "scan-corner"}));
    if (scanPointer) {
      const [zx, zy] = scanToImage(scanPointer[0], scanPointer[1]);
      svg.appendChild(svgEl("rect", {class: "scan-preview",
        x: Math.min(ex, zx), y: Math.min(ey, zy),
        width: Math.abs(zx - ex), height: Math.abs(zy - ey)}));
    }
  }
}

/* Der Slot unter dem Zeiger — nur fuer seine Beschriftung. Welcher Slot bei
 * einem KLICK gemeint ist, entscheidet weiterhin `_slot_under()` in Python;
 * das hier zeichnet nur einen Namen und darf deshalb einfach sein. */
let scanHover = null;

function scanSlotAt(position) {
  if (!position || !SC || scanKind !== "item") return null;
  const [x, y] = position;
  let best = null, area = Infinity;
  for (const s of SC.slots) {
    const [a, b, c, d] = s.region;
    if (x < a || x > c || y < b || y > d) continue;
    const size = (c - a) * (d - b);
    if (size < area) { best = s.name; area = size; }
  }
  return best;
}

/** Wie el(), aber im SVG-Namensraum — sonst zeichnet der Browser nichts. */
function svgEl(tag, attrs, text) {
  const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined) continue;
    n.setAttribute(k, String(v));
  }
  if (text !== undefined) n.textContent = text;
  return n;
}

/** Die gewaehlten Slots — die Auswahl, sonst der eine im Inspektor.
 *
 * Dieselbe Frage wie `_selection_slots()` in der Bruecke, und sie muss dieselbe
 * Antwort geben: was man ziehen kann, ist genau das, worauf „loeschen" und
 * „Groesse angleichen" wirken. Die Seite beantwortet sie nur fuer die Geste
 * (was liegt unter dem Zeiger), gerechnet wird weiterhin drueben. */
function scanSelectedSlots() {
  if (!SC) return [];
  const names = SC.selection.length ? SC.selection
    : (SC.choice.kind === "slot" && SC.choice.name ? [SC.choice.name] : []);
  return SC.slots.filter((s) => names.includes(s.name));
}

function scanInSlot(slot, position) {
  return position[0] >= slot.region[0] && position[0] <= slot.region[2]
      && position[1] >= slot.region[1] && position[1] <= slot.region[3];
}

/** Holt den gewaehlten Slot in die Sichtbarkeit der Buehne.
 *
 * Einen Slot in der Liste anzuklicken markiert ihn im Bild — bei 45 Slots auf
 * 1:1 liegt er dabei aber meist ausserhalb.
 *
 * Gescrollt wird NUR, wenn er wirklich draussen liegt, und nur beim Wechsel der
 * Auswahl: eine Buehne, die bei jedem Neuzeichnen springt, nimmt einem die
 * Stelle weg, die man gerade ansieht. */
function scanShowSelected() {
  if (!SC || !SC.photo || SC.choice.kind !== "slot") { scanShown = ""; return; }
  const name = SC.choice.name;
  if (!name || name === scanShown) return;
  scanShown = name;
  const slot = SC.slots.find((s) => s.name === name);
  if (!slot) return;
  const stage = $("scan-stage");
  const [bx1, by1] = scanToImage(slot.region[0], slot.region[1]);
  const [bx2, by2] = scanToImage(slot.region[2], slot.region[3]);
  // Bild-Pixel -> Pixel auf der Buehne. Der Rand haelt den Slot von der Kante
  // weg: dicht am Rand sieht man ihn zwar, aber nicht, was um ihn herum liegt.
  const margin = 60;
  const l = bx1 * scanZoom, o = by1 * scanZoom;
  const r = bx2 * scanZoom, u = by2 * scanZoom;
  if (l < stage.scrollLeft + margin || r > stage.scrollLeft + stage.clientWidth - margin)
    stage.scrollLeft = Math.max(0, (l + r) / 2 - stage.clientWidth / 2);
  if (o < stage.scrollTop + margin || u > stage.scrollTop + stage.clientHeight - margin)
    stage.scrollTop = Math.max(0, (o + u) / 2 - stage.clientHeight / 2);
}

function scanPositionFromEvent(e, atImageEdge = false) {
  const margin = $("scan-overlay").getBoundingClientRect();
  if (!margin.width || !margin.height || !SC || !SC.photo) return null;
  let bx = (e.clientX - margin.left) / margin.width * SC.photo.width;
  let by = (e.clientY - margin.top) / margin.height * SC.photo.height;
  if (atImageEdge) {
    bx = Math.max(0, Math.min(SC.photo.width, bx));
    by = Math.max(0, Math.min(SC.photo.height, by));
  }
  return scanToScreen(bx, by);
}

/** Eine Ecke ausserhalb des Screenshots gehoert beim automatischen Finden
 * trotzdem zur mittleren Arbeitsflaeche. Sie wird auf den naechsten Bildrand
 * geklemmt: dort enden die Pixel, in denen OpenCV suchen kann. Seitenleisten,
 * Werkzeugleiste und Ergebnisboxen sind keine Zeichenflaeche. */
function scanSearchPositionFromStage(e) {
  const surface = $("scan-surface");
  if (!scanSearching() || surface.contains(e.target)) return null;
  if (e.target.closest("#scan-canvas-bar, #scan-result, #scan-library")) return null;
  return scanPositionFromEvent(e, true);
}

/* --------------------------------------------------------------- Inspektor */

/** Die rechte Spalte neu bauen — und dabei den Fokus selbst hinüberretten.
 *
 * **Der Schutz sitzt HIER, nicht bei den Aufrufern.** `renderScans()` hatte
 * ihn, aber es gibt einen zweiten Weg: `scanFetchPreviews()` baut die Spalte
 * direkt neu, sobald ein nachgeladenes Template ankommt. Genau das passiert beim
 * UMBENENNEN — unter dem neuen Namen gibt es noch keine Vorschau —, und dort
 * ging der Fokus verloren, während er beim Tippen einer Priorität stehen blieb.
 * Ein Schutz, an den jeder Aufrufer denken muss, ist einer, den einer vergisst. */
function scanInspector() {
  const memo = rememberFocus();
  scanBuildInspector();
  restoreFocus(memo);
}

/* **Der Knopf zeigt, ob es etwas zu speichern GIBT.** Der Reiter speichert
 * 900 ms nach jeder Änderung von selbst (`scanScheduleAutosave`) und meldet
 * dabei unten „… gespeichert." — ein Klick danach schrieb dieselbe Meldung
 * noch einmal, und der Knopf blieb, wie er war: amber, „Speichern". Vorher
 * und nachher sahen gleich aus, also sah das Speichern aus, als täte es
 * nichts. Den Zustand trug nur ein Stempel in der Bildleiste, und der war ab
 * 900 px Bühnenbreite ausgeblendet — also bei jeder gewöhnlichen Fenstergröße.
 *
 * Jetzt steht der Zustand AM Knopf: amber „Speichern", solange etwas offen
 * ist (auch nach einem gescheiterten Schreiben — dann ist er der Weg zum
 * erneuten Versuch), sonst ruhig „✓ Gespeichert". Klickbar bleibt er in
 * beiden Fällen: ein zweites Schreiben schadet nicht, und ein gesperrter
 * Knopf liest sich wie ein kaputter. */
function scanSaveButton() {
  const dirty = !!SC.dirty;
  return el("button", {
    class: dirty ? "btn primary" : "btn", id: "scan-save",
    title: dirty
      ? "Jetzt schreiben (STRG+S) — sonst speichert der Reiter kurz nach der letzten Änderung von selbst"
      : "Alles ist auf Platte. Ein Klick schreibt trotzdem noch einmal (STRG+S).",
    onclick: () => callScan("scan_save")},
    icon(dirty ? "save" : "check"), dirty ? "Speichern" : "Gespeichert");
}

function scanBuildInspector() {
  const target = $("scan-insp");
  target.replaceChildren();
  if (SC.review) return scanReview(target);
  const head = el("div", {class: "section scan-header"},
    el("div", {class: "row"},
      el("span", {class: "heading grow", id: "scan-column-title"},
         SC.dirty ? "NICHT GESPEICHERT" : scanColumnTitle()),
      el("span", {class: "dirty-dot", id: "scan-dirty-dot", hidden: !SC.dirty})),
    // **Der Hauptprozess schreibt dieselben Dateien.** Ein Lauf mit
    // Auto-Lernen legt Items an und speichert sie; ohne diesen Hinweis sucht
    // man sie hier vergeblich und haelt es fuer einen Fehler beim Lernen.
    // Bei ungespeicherten Änderungen zwei Knöpfe statt einer Rückfrage: was
    // passiert, steht dann VOR dem Klick da und nicht danach.
    SC.foreign ? el("div", {class: "foreign-hint"},
      el("span", {}, "Die Datei wurde ausserhalb geändert, vermutlich hat ein Lauf Items " +
        "gelernt."),
      el("div", {class: "row"},
        SC.dirty ? el("button", {class: "btn primary", onclick: async () => {
          const result = await callScan("scan_save", {force_scans: true});
          if (result && result.status.kind === "ok") await callScan("scan_reload");
        }}, "Plattenstand mit Studio-Stand überschreiben") : null,
        el("button", {class: "btn", onclick: () => callScan("scan_reload",
                                                           {discard: true})},
           SC.dirty ? "Änderungen verwerfen & neu laden" : "Neu laden"))) : null,
    // **Speichern und Zurück teilen sich eine Zeile.** Vorher nahm Speichern
    // eine ganze Zeile, darunter „Items erkennen | Zurück", darunter je eine
    // Zeile für Katalog und LLM, dann Reiter, dann „löschen", „Sortieren" und
    // „Alle aus" untereinander: sieben Zeilen Bedienung, rund 330 von 830 px,
    // bevor die erste Maske kam — und der Kopf klebt oben, also blieb der
    // Liste nur der Rest. Jetzt sind es drei Knopfzeilen plus Reiter.
    el("div", {class: "button-pair"},
      scanSaveButton(),
      // **Der Knopf heisst „Rückgängig", die Beschreibung steht im Tooltip.** Er
      // trug den letzten Schritt im Namen („↶ 'Bogen Zeus': Priorität") — das
      // ist die genauere Auskunft und die schlechtere Beschriftung: sie wurde
      // zweizeilig, wechselte bei jeder Änderung ihre Länge, und was der Knopf
      // TUT, musste man aus ihr heraussuchen. Was zurückgenommen wird, liest,
      // wer nachfragt; dass es überhaupt etwas gibt, sagt der aktive Zustand.
      el("button", {class: "btn scan-undo", disabled: !SC.undo.depth,
                    title: SC.undo.depth
                      ? "STRG+Z — nimmt zurück: " + SC.undo.what
                        + " (" + SC.undo.depth + " Schritte gemerkt)"
                      : "Nichts zum Rückgängigmachen",
                    onclick: () => callScan("scan_undo")}, icon("undo"), "Rückgängig")));
  // Was über der Liste steht, gehört zu ihr: „Alle benennen“ und „Alle aus“ standen
  // auch über den Scans und meinten dort die Items, die man gerade nicht sah.
  const shown = scanActiveList();
  const work = el("div", {class: "button-pair"},
    scanKind === "item"
      // **Derselbe Befehl heisst ueberall gleich.** Er stand hier als „Items
      // erkennen" und im Assistenten als „Erkennung testen" — zwei Namen fuer
      // einen Knopf, und man probiert beide aus, weil man annimmt, sie taeten
      // Verschiedenes.
      ? el("button", {class: "btn", disabled: !photoPresent() || !SC.slots.length,
                      title: "Hält jeden Slot gegen die Item-Profile und schreibt "
                             + "das Ergebnis an Bild und Item-Liste",
                      onclick: () => callScan("scan_recognize")}, "Items erkennen")
      : el("button", {class: "btn", disabled: !photoPresent() || !detScan(),
                      title: "Erkennen, anzeigen — die Aktion wird NICHT ausgeführt",
                      onclick: () => detTest()},
           scanKind === "boss" ? "Boss-Scan testen" : "Icon-Scan testen"));
  if (scanKind !== "item" || shown === "items") head.appendChild(work);
  // **Sechsundfuenfzig Masken aufzuklappen ist kein Bedienweg.** Den Knopf gab
  // es nur AM einzelnen Item — richtig fuer die Korrektur eines Namens, falsch
  // fuer den Normalfall: nach dem Lernen heissen sie alle „Item 1“ … „Item 56“,
  // und genau dann will man einmal ueber alle. Er steht deshalb neben „Items
  // erkennen", mit derselben Bezugsregel (der offene Scan). Kurz beschriftet,
  // damit er in die halbe Zeile passt; woher die Namen kommen, sagt der Tooltip.
  if (scanKind === "item" && shown === "items" && SC.llm_on) {
    const withTemplate = (SC.items || []).filter((i) => (i.templates || []).length).length;
    if (withTemplate) {
      work.appendChild(el("button", {class: "btn",
        title: "Das Modell benennt " + countText(withTemplate, "Item", "Items")
               + " mit Vorlage, eins nach dem anderen. "
               + (SC.catalog_on
                  ? "Jeder Name wird aus dem Katalog gewählt, danach werden "
                    + "Kategorie und Priorität gesetzt."
                  : "Ohne Katalog sind die Namen nur Vorschläge des Modells.")
               + " Das dauert; STRG+Z nimmt den ganzen Durchgang zurück.",
        onclick: () => scanAutonameRun({all_items: true})},
        icon("spark"), "Alle benennen"));
    }
  }
  // **Der Katalog-Knopf braucht KEIN eingeschaltetes LLM.** Die Kategorie haengt
  // am Namen: heisst ein Item „Citadel Helmet", steht im Katalog „Helm" — ob den
  // Namen ein Mensch getippt oder ein Modell vorgeschlagen hat, ist gleichgueltig.
  // Er steht deshalb neben „Items erkennen" und nicht bei den LLM-Sachen — und
  // bekommt eine eigene Zeile, wenn dort schon „Alle benennen" steht.
  if (scanKind === "item" && shown === "items" && SC.catalog_on) {
    const catalog = el("button", {class: work.childNodes.length > 1 ? "btn wide" : "btn",
      title: "Setzt Kategorie und Priorität bei allen Items, deren Name im Katalog steht. Das " +
        "teuerste einer Kategorie bekommt P1.",
      onclick: () => callScan("scan_catalog_apply")},
      "Aus Katalog einordnen");
    if (work.childNodes.length > 1) head.appendChild(catalog);
    else work.appendChild(catalog);
  }
  // **Reiter und Filter gehoeren zum Kopf, nicht zur Liste.** Der Kopf bleibt
  // beim Scrollen stehen (`.scan-header` ist `sticky`) — bei sechzig Masken war
  // die Reiterleiste sonst nach drei Umdrehungen weg, und mit ihr der Weg
  // zurueck in eine andere Liste.
  const tabs = el("div", {class: "tabs small wide"});
  const filter = el("div", {class: "scan-filter"});
  scanListBlock(tabs, filter, null);
  head.appendChild(tabs);
  if (scanCardsRight() && shown !== "scans") {
    // **Sortieren ist ein Knopf, kein Nebeneffekt des Tippens.** Sortierte sich
    // die Liste nach jeder Aenderung neu, springt genau die Zeile weg, an der
    // man gerade arbeitet.
    const kind = shown === "slots" ? "slot" : "item";
    const entries = shown === "slots" ? SC.slots : SC.items;
    const anyOn = entries.some((e) => !!e.active);
    // Zwei Knoepfe, eine Zeile: beide ordnen die Liste, keiner veraendert
    // etwas Unwiederbringliches — sie gehoeren nebeneinander, nicht
    // untereinander mit je einer eigenen Zeile.
    filter.appendChild(el("div", {class: "button-pair"},
      el("button", {class: "btn quiet",
        title: "Sortiert nach Kategorie, Priorität und Name.",
        onclick: () => { scanOrderForget(); renderScans(); }}, icon("sort"), "Sortieren"),
      el("button", {class: "btn quiet", disabled: !entries.length,
        title: "Schaltet alle " + (kind === "slot" ? "Slots" : "Items")
               + (anyOn ? " aus." : " ein."),
        onclick: () => callScan("scan_toggle_all",
                               {kind: kind, active: !anyOn})},
        anyOn ? "Alle aus" : "Alle ein")));
  }
  if (filter.childNodes.length) head.appendChild(filter);
  target.appendChild(head);

  const bodyEl = el("div", {class: "section growing"});
  // **Hier steht die ganze Liste, nicht ein einzelnes Ding.** Was zum
  // GEWAEHLTEN gehoert, klappt in seiner Maske auf statt daneben zu stehen.
  // Eine Mehrfachauswahl meint etwas anderes als eine Maske: sie hat keinen
  // Namen und keine Einzelfelder, nur das, was auf alle wirkt. Deshalb steht
  // sie ueber der Liste und nicht in ihr.
  if (scanCardsRight() && SC.selection.length > 1) {
    const bulk = el("div", {class: "scan-bulk"});
    scanInspSelection(bulk);
    bodyEl.appendChild(bulk);
  }
  const listEl = el("div", {class: "column", style: "gap:3px"});
  scanListBlock(null, null, listEl);
  bodyEl.appendChild(listEl);
  // Boss und Icon tragen keine Masken — was zum Gewaehlten gehoert, steht
  // deshalb UNTER der Liste statt in ihr. Abgesetzt, damit man sieht, wo die
  // Liste aufhoert und das eine Ding anfaengt.
  if (!scanCardsRight()) {
    const insp = el("div", {class: "column det-insp"});
    detInspector(insp);
    if (insp.childNodes.length) bodyEl.appendChild(insp);
  }
  if (!bodyEl.childNodes.length) {
    bodyEl.appendChild(el("p", {class: "hint"},
      "Nichts gewählt. Links eine Zeile anklicken — oder im Bild einen Slot."));
  }
  target.appendChild(bodyEl);
}

/** Was in der Kopfzeile der rechten Spalte steht: die offene Liste.
 *
 * Sie stand als feste Aufzaehlung da („SCANS · SLOTS · ITEMS"), auch wenn nur
 * eine davon zu sehen war. Eine Ueberschrift, die drei Dinge nennt und eines
 * zeigt, beschreibt das Fenster statt den Inhalt. */
function scanColumnTitle() {
  if (scanKind === "icon") return "ICON-SCANS";
  if (scanKind === "boss") return detLibrary() ? "BOSS-BIBLIOTHEK" : "BOSS-SCANS";
  return {scans: "ITEM-SCANS", slots: "SLOTS", items: "ITEMS"}[scanActiveList()]
         || "SCANS";
}

function scanReview(target) {
  const itemsId = "review-items";
  const knownNames = new Set((SC.review.item_names || []).map(String));
  const head = el("div", {class: "section"},
    el("span", {class: "heading"}, "ITEMS PRÜFEN"),
    el("p", {class: "hint"}, "Angehakt = im Scan. Je Kategorie gewinnt P1."));
  const existing = allPriorities();
  if (existing) head.appendChild(existing);
  const bulkCategory = categoryChooser("", scanReviewRefreshCategories, {
    empty: "— Kategorie —",
    placeholder: "Kategorie",
    key: "review-sammel",
  });
  head.appendChild(el("div", {class: "scan-review-bulk"}, bulkCategory,
    el("button", {class: "btn quiet", type: "button",
      onclick: () => scanReviewCategoryToSelection(bulkCategory)},
    "Für alle angehakten")));
  target.appendChild(head);
  const listEl = el("div", {class: "section growing scan-review"});
  for (const z of SC.review.rows) {
    const where = [z.slot, ...z.also].join(", ");
    const checkbox = el("input", {type: "checkbox", class: "scan-review-check"});
    const defaultChoice = !!z.ticked;
    const existingName = String(z.existing || "");
    let asOther = false;
    let previousChoice = defaultChoice;
    checkbox.checked = defaultChoice;
    checkbox.title = "Abgehakt: wird übersprungen, nichts ändert sich";
    const name = el("input", {class: "scan-review-name",
      value: z.name, list: itemsId, autocomplete: "off",
      placeholder: "Item-Name", title: "Vorhandenes Item auswählen oder neuen Namen eingeben"});
    // Dasselbe Bedienelement wie in der Item-Maske: waehlen ist der Normalfall,
    // tippen die Ausnahme. Gerade hier entstehen die Kategorien, und gerade
    // hier tippt man sie sonst zwanzigmal — beim einundzwanzigsten Mal anders.
    const cat = categoryChooser(z.category || "", scanReviewRefreshCategories,
      {cls: "scan-review-category", key: "review:" + z.slot});
    const rank = el("input", {
      class: "scan-review-prio",
      type: "number", value: z.priority ?? 1, min: 0, step: 1,
      title: "Kleinere Zahl gewinnt; 0 setzt das Item in seiner Kategorie nach vorn",
    });
    const status = el("span", {class: "small mono scan-review-status"});
    const switched = existingName ? el("button", {
      class: "btn quiet scan-review-action", type: "button",
      title: "Nur verwenden, wenn die automatische Erkennung falsch war",
    }, "Als anderes Item lernen") : null;
    let row;
    const sync = () => {
      const existingOne = knownNames.has(name.value.trim());
      const normalMatch = !!existingName && !asOther;
      name.disabled = normalMatch;
      // Kategorie und Priorität des erkannten Profils sind direkt änderbar.
      // Wird ein anderer vorhandener Name gewählt, schützen wir dagegen dessen
      // Werte vor den leeren Standards der Aktion „Als anderes Item lernen“.
      cat.lock(existingOne && !normalMatch);
      rank.disabled = existingOne && !normalMatch;
      row.dataset.asOther = asOther ? "true" : "false";
      row.classList.toggle("skip", !checkbox.checked);
      if (!checkbox.checked) {
        status.textContent = where + " · wird nicht gelernt oder geändert";
      } else if (asOther) {
        status.textContent = where + (existingOne
          ? " · vorhandenes „" + name.value.trim() + "“ gewählt · Vorlage ergänzen"
          : " · wird als neues Item gelernt");
      } else if (z.variant) {
        status.textContent = where + " · „" + existingName +
          "“ erkannt · neue Vorlage für diese Slot-Grösse";
      } else if (z.duplicate) {
        status.textContent = where + " · „" + existingName +
          "“ erkannt · bereits in diesem Scan eingerichtet";
      } else {
        status.textContent = where + (existingOne
          ? " · neue Vorlage für „" + name.value.trim() + "“" : " · neues Item");
      }
    };
    name.addEventListener("input", sync);
    row = el("div", {class: "scan-review-row" +
        (z.variant ? " variant" : z.duplicate ? " duplicate done" : ""),
      "data-slot": z.slot, "data-existing": existingName,
      "data-as-other": "false"}, checkbox, status,
      z.image ? el("img", {class: "scan-review-image", src: z.image, alt: ""})
             : el("span", {class: "scan-review-image empty"}),
      el("div", {class: "fields"},
        name, el("div", {class: "scan-review-order"}, cat,
          // Eigene Klasse: hiess das Label wie das Feld, fand das Auslesen das
          // Label zuerst — ohne Wert. Jede getippte Priorität ging so verloren,
          // und erkannte Items fielen beim Übernehmen auf P1 zurück.
          el("label", {class: "scan-review-rank", title: rank.title}, "P", rank)),
        switched));
    row._reviewSync = sync;
    const setSameChoice = () => {
      if (!existingName || asOther) {
        sync();
        return;
      }
      // Dasselbe Item kann in mehreren Slots liegen. Ein Häkchen steht für die
      // Item-Zuordnung, deshalb bewegen sich alle Vorkommen gemeinsam.
      for (const other of document.querySelectorAll(".scan-review-row")) {
        if (other.dataset.existing !== existingName ||
            other.dataset.asOther === "true") continue;
        const otherCheckbox = other.querySelector('input[type="checkbox"]');
        if (otherCheckbox) otherCheckbox.checked = checkbox.checked;
        if (other._reviewSync) other._reviewSync();
      }
    };
    checkbox.addEventListener("change", setSameChoice);
    if (switched) switched.addEventListener("click", () => {
      asOther = !asOther;
      if (asOther) {
        previousChoice = checkbox.checked;
        name.value = z.new_name || "Item";
        cat.value = "";
        rank.value = 1;
        checkbox.checked = true;
        switched.textContent = "Treffer „" + existingName + "“ verwenden";
      } else {
        name.value = z.name;
        cat.value = z.category || "";
        rank.value = z.priority ?? 1;
        checkbox.checked = previousChoice;
        switched.textContent = "Als anderes Item lernen";
      }
      row.classList.toggle("other", asOther);
      sync();
      if (!asOther) setSameChoice();
      scanReviewRefreshCategories();
    });
    sync();
    listEl.appendChild(row);
  }
  listEl.appendChild(el("datalist", {id: itemsId},
    [...knownNames].map((name) => el("option", {value: name}))));
  // Klebt unten: am Ende der Liste lag der Knopf bei fünfzehn Items 1200 px tiefer.
  target.append(listEl, el("div", {class: "section scan-review-footer button-pair"},
    el("button", {class: "btn", onclick: () => callScan("scan_learn_preview_cancel")}, "Abbrechen"),
    el("button", {class: "btn primary", onclick: scanReviewApply}, "Übernehmen")));
}

function scanReviewApply() {
  // **Gelesen wird ueber Klassen, nicht ueber Positionen.** Vorher wurden die
  // Felder einer Zeile durchnummeriert aus `querySelectorAll` gegriffen — wer
  // eines dazwischen einbaut (oder ein Textfeld durch eine Auswahlliste
  // ersetzt, wie es die Kategorie jetzt ist), verschiebt still alle folgenden.
  // Ein Import, der die Prioritaet als Kategorie liest, faellt niemandem auf.
  const rows = [...document.querySelectorAll(".scan-review-row")].map((n) => ({
    slot: n.dataset.slot,
    ticked: n.querySelector(".scan-review-check").checked,
    existing: n.dataset.existing || "",
    as_other: n.dataset.asOther === "true",
    name: n.querySelector(".scan-review-name").value.trim(),
    category: n.querySelector(".scan-review-category").value(),
    priority: n.querySelector(".scan-review-prio").value.trim(),
  }));
  callScan("scan_learn_preview_apply", {rows: rows});
}

/** Was zum gewaehlten Slot gehoert — im Detailteil seiner Maske.
 *
 * **Der Name steht in der Maske, nicht hier.** Dieselbe Regel wie beim Item und
 * beim Klick-Block im Sequenz-Editor: was dem Ding GEHOERT (seine Identitaet),
 * steht beim Ding; hier bleibt, was man daran EINSTELLT. */
function scanSlotDetails(target, s) {
  const setter = (field, value) => callScan("scan_slot_set", {name: s.name, field: field, value: value});

  target.appendChild(el("div", {class: "button-pair"},
    el("button", {class: "btn quiet",
      title: "Wohin geklickt wird, wenn in diesem Slot ein gesuchtes Item liegt",
      onclick: () => callScan("scan_mode_set", {mode: "click"})},
      "Klickpunkt setzen"),
    el("button", {class: "btn quiet", disabled: !photoPresent(),
      title: "Farbe des leeren Slots. Sie zählt beim Lernen nicht zum Item.",
      onclick: () => callScan("scan_mode_set", {mode: "measure"})},
      "Hintergrund messen")));

  const advanced = el("details", {class: "scan-advanced"},
    el("summary", {}, "Koordinaten und Hintergrund"));
  advanced.appendChild(heading("FLÄCHE",
    "Bildschirm-Koordinaten. Einfacher: den Slot im Bild ziehen.", "area"));
  advanced.appendChild(el("div", {class: "grid2"},
    numberField("Links", s.region[0], (v) => setter("x1", v)),
    numberField("Oben", s.region[1], (v) => setter("y1", v)),
    numberField("Rechts", s.region[2], (v) => setter("x2", v)),
    numberField("Unten", s.region[3], (v) => setter("y2", v))));
  advanced.appendChild(heading("KLICKPUNKT",
    "Wohin geklickt wird, wenn in diesem Slot ein gesuchtes Item liegt.", "click-point"));
  advanced.appendChild(el("div", {class: "grid2"},
    numberField("X", s.click_pos[0], (v) => setter("kx", v)),
    numberField("Y", s.click_pos[1], (v) => setter("ky", v))));
  advanced.appendChild(color_swatch("Hintergrund", s.color, (v) => setter("color", v),
    "Farbe des leeren Slots. Sie zählt beim Lernen nicht zum Item.", "background"));
  target.appendChild(advanced);

  target.appendChild(el("div", {class: "button-pair"},
    el("button", {class: "btn", disabled: !photoPresent(),
                  onclick: () => callScan("scan_item_learn", {slot: s.name})},
       "Item lernen"),
    el("button", {class: "btn danger", onclick: () => callScan("scan_slot_delete")},
       "löschen")));
  if (photoPresent()) {
    // „Alle" heisst: alle Slots des offenen Scans, nicht des ganzen Bestands
    // (`_scan_slots()` in scan_state.py). Das steht im Knopf, weil es vorher
    // stillschweigend anders war — und die Meldung danach ratlos machte.
    target.appendChild(el("button", {class: "btn quiet",
      title: SC.open ? "Alle Slots aus „" + SC.open + "“ — nicht der ganze Bestand"
                      : "Alle Slots im Bestand (kein Scan offen)",
      onclick: () => callScan("scan_learn_preview", {scope: "all"})},
      SC.open ? "Items dieses Scans prüfen & lernen" : "alle Items prüfen & lernen"));
  }
  // Der Treffer ist ein Vorschlag, keine Festlegung. Stimmt er nicht, lernt
  // man aus demselben Slot ein zweites Item („Item lernen" oben); gehoert er
  // nur noch nicht zum Scan, ist es ein Klick.
}

/** Mehrere Slots gewaehlt — nur, was auf alle wirkt.
 *
 * **Eine Mehrfachauswahl konnte bis hierher genau eines: geloescht werden.**
 * Damit war das Rechteck ein Werkzeug zum Wegraeumen und sonst nichts —
 * obwohl gerade die Handgriffe nach dem Finden fast immer viele Slots auf
 * einmal betreffen (die Reihe sitzt drei Pixel zu hoch, die Haelfte gehoert
 * nicht in diesen Scan, aus den fuenf orangen soll gelernt werden). */
function scanInspSelection(target) {
  target.appendChild(heading("AUSWAHL",
    "STRG+Klick nimmt einzelne dazu oder heraus. STRG+Z macht Änderungen rückgängig.", "selection"));
  target.appendChild(el("p", {class: "hint"}, countText(SC.selection.length, "Slot", "Slots") + " gewählt"));
  // Die Namen stehen da, nicht nur die Zahl: was man loescht, soll man vorher
  // lesen koennen. Bei dreissig wird die Liste lang - dafuer scrollt sie.
  target.appendChild(el("div", {class: "column", style: "gap:2px;max-height:160px;"
    + "overflow-y:auto;font-family:var(--mono);font-size:11px;color:var(--muted)"},
    ...SC.selection.map((n) => el("span", {}, n))));

  target.appendChild(heading("LAGE UND GRÖSSE",
    "Im Bild ziehen oder Pfeiltasten (SHIFT = 10 px), der Klickpunkt geht mit. Angleichen setzt " +
      "alle auf die mittlere Grösse.", "selection-position"));
  target.appendChild(el("button", {class: "btn wide",
    onclick: () => callScan("scan_align_size")}, "Grösse angleichen"));

  target.appendChild(heading("HINTERGRUND UND ITEMS",
    "Jeder Slot bekommt seine eigene gemessene Hintergrundfarbe.", "selection-learn"));
  target.appendChild(el("button", {class: "btn wide", disabled: !photoPresent(),
    onclick: () => callScan("scan_selection_color")}, "Hintergrund neu messen"));
  target.appendChild(el("button", {class: "btn wide", disabled: !photoPresent(),
    title: "Aus jedem gewählten Slot ein Item — Doppelte werden übersprungen",
    onclick: () => callScan("scan_learn_preview", {scope: "selection"})},
    countText(SC.selection.length, "Item", "Items") + " prüfen & lernen"));

  target.appendChild(el("div", {class: "button-pair", style: "margin-top:14px"},
    el("button", {class: "btn", onclick: () => callScan("scan_cancel")},
       "Auswahl aufheben"),
    el("button", {class: "btn danger", onclick: () => callScan("scan_slot_delete")},
       SC.selection.length + " löschen")));
}

/** Was man an einem Item selten ändert: Vorlagen, Marker, Konfidenz, Löschen.
 *
 * **Steht IN der Maske des gewählten Items**, nicht daneben: sonst sieht man
 * beim Arbeiten an einem Ding zwischen zwei Orten hin und her, und die Maske
 * trägt seine Identität ohnehin schon. Dieselbe Regel wie „was dem Punkt
 * gehört, steht beim Punkt" im Sequenz-Editor. */
function scanItemDetails(target, i) {
  const setter = (field, value) => callScan("scan_item_set", {name: i.name, field: field, value: value});
  const image = scanPreviews.get(i.name);
  if (image) target.appendChild(el("img", {class: "scan-large", src: image}));
  if (i.catalog_name) target.appendChild(el("p", {class:"hint"},
    "Katalog · " + [i.german_name, i.catalog_name].filter(Boolean).join(" / ")));
  if ((i.detected_in || []).length) {
    target.appendChild(el("p", {class: "hint", style: "color:var(--slot-ok)"},
      "Gerade erkannt in: " + i.detected_in.join(", ")));
  }
  target.appendChild(priorityOverview(i.category, i.name));
  const advanced = el("details", {class: "scan-advanced"},
    el("summary", {}, "Erweiterte Erkennungseinstellungen"));
  advanced.appendChild(numberField("Konfidenz", i.confidence, (v) => setter("confidence", v),
      {min: 0, max: 1, step: "any"},
      "Wie gut das Template passen muss (0–1).", "item-confidence"));
  advanced.appendChild(el("p", {class: "hint"},
    (i.template_sizes || []).length
      ? "Gelernte Slot-Grössen: " + i.template_sizes.map((g) => g[0] + "×" + g[1]).join(", ")
      : "Keine Bildvorlage — nur Marker-Farben."));
  if ((i.templates || []).length) {
    advanced.appendChild(el("div", {class: "column", style: "gap:5px"},
      (i.templates || []).map((v) => el("div", {class: "row"},
        el("span", {class: "hint mono grow"}, v),
        el("button", {class: "btn quiet", title: "Nur vom Item lösen; Datei bleibt erhalten",
          onclick: () => callScan("scan_item_remove_template", {name: i.name, file: v})},
          "Vorlage entfernen")))));
  }
  if ((i.missing_scan_sizes || []).length) {
    advanced.appendChild(el("p", {class: "hint", style: "color:var(--accent)"},
      "Für diesen Scan noch nicht gelernt: " +
      i.missing_scan_sizes.map((g) => g[0] + "×" + g[1]).join(", ") +
      ". Beim Lernen diesen Item-Namen auswählen, um die Vorlage zu ergänzen."));
  }
  if (i.marker.length) {
    advanced.appendChild(heading("MARKER-FARBEN",
      "Die häufigsten Farben des Items, ohne Slot-Hintergrund.",
      "marker"));
    advanced.appendChild(el("div", {class: "scan-marker"},
      i.marker.map((c) => el("span", {style: "background:" + c, title: c}))));
  }
  target.appendChild(advanced);
  // Der Knopf hing einmal an `kategorie === "Auto"` — also genau an den Items,
  // die schon einen Namen vom Auto-Lernen haben. Wer 56 Vorlagen von Hand als
  // „item_1“ … angelegt hat, fand ihn deshalb nie, obwohl das der Fall ist, für
  // den man ihn sucht. Gebraucht wird eine Vorlage, sonst gibt es nichts zu sehen.
  if ((i.templates || []).length) {
    target.appendChild(el("button", {class: "btn wide", style: "margin-top:10px",
      title: SC.catalog_on
        ? "Wählt einen der echten Item-Namen aus dem Katalog und ordnet danach ein."
        : "Lässt das LLM einen Namen vorschlagen. Mit Katalog wählt es aus den echten " +
          "Item-Namen.",
      onclick: () => scanAutonameRun({names: [i.name]})},
      icon("spark"), SC.catalog_on ? "Aus Katalog benennen" : "Mit LLM benennen"));
  }
  target.appendChild(scanItemConfirmation(i));
  if (i.silent) {
    target.appendChild(el("p", {class: "hint", style: "color:var(--err)"},
      "Weder Template noch Marker — dieses Item wird nie erkannt."));
  }
  target.appendChild(el("button", {class: "btn danger", style: "margin-top:14px",
    onclick: () => callScan("scan_item_delete")}, "Item löschen"));
}

/** Der Klick NACH dem Klick: „wirklich verkaufen?" wegdrücken.
 *
 * **Das Feld gab es im Modell und in den Konsolen-Editoren seit jeher** — im
 * Studio war es die einzige Item-Eigenschaft ohne Bedienelement, und wer es
 * suchte, fand nichts. Ohne die Bestätigung bleibt das Popup stehen, und der
 * Scan erreicht den nächsten Slot gar nicht mehr.
 *
 * Gesetzt wird über einen PUNKT, nie über zwei Zahlen: die Koordinate steht in
 * der Punktliste in `sequence.json` und sonst nirgends. Zwei Wege dorthin, beide vorhanden — einen
 * bekannten Punkt wählen, oder die Stelle im Bild anklicken (dasselbe Werkzeug,
 * das Boss und Icon schon benutzen). */
function scanItemConfirmation(i) {
  const setter = (field, value) => callScan("scan_item_set",
                                        {name: i.name, field: field, value: value});
  const boxEl = el("div", {class: "column", style: "gap:7px"});
  boxEl.appendChild(heading("BESTÄTIGUNGSKLICK",
    "Klickt nach dem Item noch auf eine Rückfrage des Spiels („wirklich verkaufen?“).", "confirmation"));
  const choice = selection("Punkt", [{value: "", text: "— keine Bestätigung —"}].concat(
    SC.points.map((p) => ({value: p.id, text: "#" + p.id + " " + p.name}))),
    i.confirmation ? i.confirmation.point_id : "", (v) => setter("confirmation", v));
  boxEl.appendChild(choice);
  // Ein Punkt, den es nicht mehr gibt, wird GESAGT statt verschwiegen: der
  // Lauf klickt sonst nichts, und man sucht den Fehler bei der Erkennung.
  if (i.confirmation && i.confirmation.missing) {
    boxEl.appendChild(el("p", {class: "hint", style: "color:var(--err)"},
      i.confirmation.text + " — die Bestätigung greift nicht."));
  }
  boxEl.appendChild(el("button", {class: "btn quiet", disabled: !photoPresent(),
    title: "Die Stelle im Bild anklicken",
    onclick: () => callScan("region_mode", {kind: "item", mode: "action"})},
    "Stelle im Bild anklicken"));
  if (i.confirmation) {
    boxEl.appendChild(numberField("Wartezeit (s)", i.confirmation_delay,
      (v) => setter("confirmation_delay", v), {min: 0, step: "any"},
      "Zeit, bis die Rückfrage des Spiels da ist.", "confirmation-delay"));
  }
  return boxEl;
}

/** Was zum offenen Item-Scan gehoert — im Detailteil seiner Maske. */
function scanScanDetails(target, c) {
  const setter = (field, value) => callScan("scan_set", {name: c.name, field: field, value: value});

  target.appendChild(heading("EINSTELLUNGEN",
    "Hier steht, wie gesucht wird. Welche Slots und Items dazugehören, sagen die Haken in den " +
      "Reitern daneben.", "item-scan"));

  target.appendChild(numberField("Farb-Toleranz", c.tolerance, (v) => setter("tolerance", v),
    {min: 0, step: 1},
    "Wie weit eine Marker-Farbe abweichen darf, damit sie noch als gefunden gilt.",
    "tolerance"));
  target.appendChild(toggle("Unbekanntes lernen", c.learn, (v) => setter("learn", v),
    "Unbekannte Slot-Inhalte werden als Items gelernt, aber ausgeschaltet. Geklickt werden sie " +
      "erst, wenn du sie einschaltest.",
    "learn"));
  target.appendChild(toggle("Slots rückwärts", c.reverse, (v) => setter("reverse", v),
    "Slots von hinten nach vorn (4, 3, 2, 1). Sinnvoll, wenn das Spiel Items nach vorn aufrückt.", "reverse"));
  target.appendChild(toggle("Item-Katalog benutzen", c.use_catalog,
    (v) => setter("use_catalog", v),
    "„Aus Katalog einordnen“ über den Items setzt Kategorie und Priorität nach dem "
    + "Namen. Die LLM-Benennung wählt dann aus den echten Namen. Welche Datei gilt, "
    + "steht in den Einstellungen.", "catalog"));

  if (c.missing_items.length) {
    target.appendChild(el("p", {class: "hint", style: "color:var(--err)"},
      "Fehlt: " + c.missing_items.join(", ") + ". Der Scan läuft ohne sie weiter."));
  }
  target.appendChild(el("button", {class: "btn danger",
    title: "Löscht den Scan. STRG+Z holt ihn zurück, sein Screenshot ist weg.",
    onclick: () => callScan("scan_delete", {name: c.name})}, "Diesen Scan löschen"));
}

/* ------------------------------------------- Ansicht: Bosse und Icon-Scans */

/* Dieselbe Buehne, eine andere Frage: ein Boss-Scan ist ein Rechteck auf einem
 * Bild und eine Aktion dahinter, ein Icon-Scan dasselbe ohne Bosse-Liste.
 *
 * Welche Art offen ist, ist reiner Oberflaechenzustand wie `view` und
 * `scanList` — die Bruecke bekommt bei jedem Befehl gesagt, worauf er wirkt
 * (`{kind: "boss"}`). */
let scanKind = "item";
/* Welcher Assistent-Schritt der Erkennungs-Arten offen ist. Eigene Variable
 * neben `scanWizardStep`: die Arten haben verschieden viele Schritte, und
 * ein gemeinsamer Zaehler stuende beim Umschalten auf einem, den es nicht gibt. */
let scanDetStep = null;

const SCAN_KINDS = ["item", "boss", "icon"];

/* Welche Bruecken-Methode zu welcher Art gehoert — als Tabelle.
 *
 * Als Ternaeroperator an jeder Aufrufstelle waeren die Namen sechsmal da, und
 * der Test „jeder Aufruf der Seite passt zur Bruecke" faende keinen davon: er
 * sucht den Methodennamen direkt hinter der oeffnenden Klammer. Hier stehen sie
 * einmal und sind messbar (`tests/contract/studio_detection.py`). */
const DET_COMMAND = {
  boss: {open: "boss_scan_open", new: "boss_scan_new",
         scan_field: "boss_scan_set", field: "boss_set",
         delete: "boss_scan_delete", test: "boss_test"},
  icon: {open: "icon_scan_open", new: "icon_scan_new",
         scan_field: "icon_set", field: "icon_set",
         delete: "icon_scan_delete", test: "icon_test"},
};

/** Der Befehlsname fuer die offene Art. */
function detCommand(key) {
  return (DET_COMMAND[scanKind] || DET_COMMAND.boss)[key];
}

/** Der offene Boss- bzw. Icon-Scan — oder null. */
function detScan() {
  if (!SC) return null;
  if (scanKind === "boss") return SC.boss_scans.find((c) => c.name === SC.boss.open) || null;
  if (scanKind === "icon") return SC.icon_scans.find((c) => c.name === SC.icon.open) || null;
  return null;
}

/** Die Bosse, die dieser Scan sieht: seine eigenen plus die Bibliothek.
 *
 * Genau diese Liste sieht auch der Lauf (`execute_boss_scan` merged lokal +
 * Bibliothek, lokale gewinnen bei Namensgleichheit). Nur die lokalen zu zeigen
 * hiesse, die Haelfte der Erkennung zu verschweigen — und man sucht dann, warum
 * ein Boss erkannt wird, der gar nicht in der Liste steht. */
function detBosses() {
  const c = detScan();
  const local = c ? c.bosses : [];
  const names = new Set(local.map((b) => b.name));
  return local.concat(SC.boss_library.filter((b) => !names.has(b.name)));
}

/** Der gewaehlte Boss — der eine, den die rechte Spalte bearbeitet. */
function detBoss() {
  if (!SC || scanKind !== "boss" || !SC.boss.choice) return null;
  const listEl = SC.boss.choice_in_library ? SC.boss_library : ((detScan() || {}).bosses || []);
  return listEl.find((b) => b.name === SC.boss.choice) || null;
}

/** Steht die Bibliothek statt eines Scans im Vordergrund? */
function detLibrary() { return scanKind === "boss" && scanActiveList() === "library"; }

function scanSetKind(kind) {
  if (!SCAN_KINDS.includes(kind) || kind === scanKind) return;
  scanKind = kind;
  scanDetStep = null;
  // Eine andere Art ist ein anderer Zusammenhang: die Vorgabe gilt wieder.
  scanList = null;
  // Ein Werkzeug der alten Art wuerde in der neuen etwas anderes tun.
  callScan("scan_cancel");
}

/** Welche Bloecke der linken Spalte gelten — und wo die Aufnahme gerade haengt. */
function scanMaintainKind() {
  for (const k of document.querySelectorAll("[data-scan-kind]"))
    k.classList.toggle("on", k.dataset.scanKind === scanKind);
  const item = scanKind === "item";
  $("sec-item-choice").hidden = !item;
  $("sec-steps").hidden = !item;
  $("sec-modes").hidden = !item;
  $("sec-det-choice").hidden = item;
  $("sec-det-steps").hidden = item;
  for (const button of document.querySelectorAll("[data-det-tool]")) {
    button.hidden = item;
    button.disabled = !SC.pillow || !detScan();
    button.classList.toggle("on", SC.mode === button.dataset.detTool);
  }
  // **Die Aufnahme-Karte wandert, also muss sie auch zurueck.** Sie gehoert
  // allen drei Arten und existiert deshalb nur EINMAL im Dokument; blieb sie
  // beim Umschalten im versteckten Erkennungs-Block liegen, fehlte dem
  // Item-Assistenten sein erster Schritt — und mit ihm der einzige Weg zu
  // einem Screenshot.
  if (item) {
    const home = $("scan-steps");
    const cardEl = $("scan-wizard-1");
    if (cardEl.parentElement !== home) home.insertBefore(cardEl, home.firstChild);
    return;
  }
  detRenderChoice();
  detRenderSteps();
}

/* ----------------------------------------------------- Auswahl und Name */

/** Oben in der linken Spalte: welcher Scan, wie er heisst, ein neuer.
 *
 * **Der Name steht da, wo der Scan gewaehlt wird** — dieselbe Regel wie beim
 * Item-Scan und beim Klick-Block: was dem Ding gehoert, steht beim Ding; rechts
 * bleibt, was man daran einstellt. */
function detRenderChoice() {
  const target = $("sec-det-choice");
  const boss = scanKind === "boss";
  const listEl = boss ? SC.boss_scans : SC.icon_scans;
  const open = detScan();
  const children = [el("span", {class: "heading"}, boss ? "BOSS-SCAN" : "ICON-SCAN")];
  children.push(selection("", [{value: "", text: listEl.length
      ? "— keiner gewählt —" : (boss ? "— noch kein Boss-Scan —" : "— noch kein Icon-Scan —")}]
    .concat(listEl.map((c) => ({value: c.name, text: c.name}))),
    open ? open.name : "",
    (v) => callScan(detCommand("open"), {name: v})));
  // Dieselbe Gestalt wie beim Item-Scan: „Scan-Name“, der Knopf über die volle
  // Breite, der Umfang als eigene Zeile darunter. Hier stand „Name“, ein Knopf
  // so breit wie sein Wort und die Zahl rechts daneben — beim Umschalten der
  // Scan-Art sprang die linke Spalte von einer Gestalt in die andere.
  if (open) {
    children.push(field("Scan-Name", open.name,
      (v) => callScan(detCommand("scan_field"),
                     {name: open.name, field: "name", value: v})));
  }
  children.push(el("button", {class: "btn quiet wide", onclick: scanCreate}, "+ neuer Scan"));
  children.push(el("span", {class: "small mono scan-scope"}, open
    ? (boss ? countText(detBosses().length, "Boss", "Bosse") : detHowText(open.detection))
    : countText(listEl.length, "Scan", "Scans")));
  target.replaceChildren(...children);
}

/* ------------------------------------------------------------- Assistent */

/** Woran ein Scan erkennt — als Wort, nicht als Schluessel. */
function detHowText(how) {
  return {template: "per Vorlage", marker: "per Farben",
          none: "ohne Erkennung"}[how] || how;
}

/** Eine Schrittkarte des Assistenten — dieselbe Gestalt wie beim Item-Scan. */
function detCard(nr, title, stamp, done, content) {
  const open = scanDetStep === nr;
  return el("div", {class: "scan-wizard-step" + (open ? " open" : "")
                           + (done ? " done" : "")},
    el("button", {class: "scan-wizard-header", onclick: () => {
      // Ein Schritt bleibt jederzeit wieder aufklappbar — er ist kein
      // Fortschrittsbalken, sondern ein Weg, den man auch rueckwaerts geht.
      scanDetStep = open ? null : nr;
      renderScans();
    }},
      el("span", {class: "nr"}, done && !open ? icon("check", 11) : String(nr)),
      el("span", {class: "grow"}, el("b", {}, title), el("small", {}, stamp)),
      el("span", {class: "arrow"}, "›")),
    el("div", {class: "scan-wizard-body", hidden: !open}, content));
}

function detRenderSteps() {
  const target = $("sec-det-steps");
  const boss = scanKind === "boss";
  const c = detScan();
  // Erst alles bauen, dann umhaengen. **Die Aufnahme-Karte existiert genau
  // einmal im Dokument** — sie gehoert allen drei Arten, und sie zweimal zu
  // bauen waeren zwei Stellen, an denen eine Aenderung an der Aufnahme
  // vergessen werden kann. Genau deshalb darf sie erst wandern, wenn nichts
  // mehr schiefgehen kann: bricht der Aufbau vorher ab, haengt sie in einem
  // Baum, den niemand mehr sieht — und mit ihr der einzige Weg zu einem Bild.
  const more = [];
  if (c) {
    more.push(detRegionStep(c));
    if (boss) {
      more.push(detBossesStep(c), detWaysStep(c), detFallbackStep(c));
    } else {
      more.push(detDetectionStep(c), detActionStep(c, "icon"));
    }
  }
  const steps = el("div", {class: "scan-wizard"});
  const recording = $("scan-wizard-1");
  recording.classList.toggle("open", scanDetStep === 1);
  recording.classList.toggle("done", photoPresent());
  $("scan-step-1-nr").replaceChildren(photoPresent() && scanDetStep !== 1 ? icon("check", 11) : "1");
  $("scan-step-1-body").hidden = scanDetStep !== 1;
  steps.append(recording, ...more);

  if (!c) {
    target.replaceChildren(
      el("span", {class: "heading"}, boss ? "BOSS-SCAN EINRICHTEN" : "ICON-SCAN EINRICHTEN"),
      steps);
    return;
  }
  const children = [el("span", {class: "heading"},
                     boss ? "BOSS-SCAN EINRICHTEN" : "ICON-SCAN EINRICHTEN")];
  // **Fehlende Voraussetzung blendet nichts aus, sondern erklaert sich.** Ohne
  // OpenCV ist die Template-Erkennung aus — Farb-Marker, OCR und LLM gehen
  // trotzdem. Amber, nicht rot: es ist ein Zustand, kein Defekt.
  if (!SC.opencv) {
    children.push(el("div", {class: "foreign-hint"},
      el("span", {}, "OpenCV fehlt: Vorlagen gehen nicht, Farben, OCR und LLM schon."),
      el("span", {class: "mono small"}, "pip install opencv-python")));
  }
  children.push(steps);
  target.replaceChildren(...children);
}

/** Schritt 2: die Region. Aufziehen ODER vier Zahlen — beides bleibt. */
function detRegionStep(c) {
  const r = c.region;
  const placed = (r[2] - r[0]) > 0 && (r[3] - r[1]) > 0
    && !(r[0] === 0 && r[1] === 0 && r[2] === 100 && r[3] === 100);
  const setter = (i, v) => {
    const next = r.slice();
    next[i] = Number(v) || 0;
    detField("region", next);
  };
  return detCard(2, "Region", placed
    ? "(" + r[0] + "," + r[1] + ") → (" + r[2] + "," + r[3] + ")  ·  "
      + (r[2] - r[0]) + "×" + (r[3] - r[1])
    : "Noch nicht gesetzt", placed, [
    el("p", {class: "hint"}, scanKind === "boss"
      ? "Wo der Name oder das Bild des Bosses erscheint. So eng wie möglich."
      : "Eng um das Symbol. Alles im Rechteck wird mitgelernt."),
    el("div", {class: "grid2"},
      numberField("Links", r[0], (v) => setter(0, v), {step: 1}),
      numberField("Oben", r[1], (v) => setter(1, v), {step: 1}),
      numberField("Rechts", r[2], (v) => setter(2, v), {step: 1}),
      numberField("Unten", r[3], (v) => setter(3, v), {step: 1})),
    el("button", {class: "btn primary scan-wizard-main", disabled: !photoPresent(),
      onclick: () => callScan("region_mode", {kind: scanKind, mode: "region"})},
      "Region im Bild aufziehen"),
  ]);
}

/** Schritt 3 (Boss): die Bosse dieses Scans. */
function detBossesStep(c) {
  const local = c.bosses.length;
  const library = SC.boss_library.length;
  return detCard(3, "Bosse", local || library
    ? local + " lokal · " + library + " aus der Bibliothek"
    : "Noch kein Boss · die Bibliothek ist leer", local > 0 || library > 0, [
    el("p", {class: "hint"}, "Jeder Boss hat eigene Erkennung und Aktion. Der oberste Treffer " +
      "gewinnt."),
    el("button", {class: "btn primary scan-wizard-main",
      onclick: () => callScan("boss_new")}, "+ Boss anlegen"),
    el("button", {class: "btn quiet scan-wizard-main", disabled: !photoPresent()
        || !detBosses().length,
      onclick: () => callScan("boss_test_all")}, "Alle gegen dieses Bild halten"),
  ]);
}

/** Schritt 4 (Boss): OCR und LLM. */
function detWaysStep(c) {
  const b = SC.ready;
  const on = [c.use_ocr ? "OCR" : null, c.use_llm ? "LLM" : null].filter(Boolean);
  const lamp = !b.llm_state ? "" : (b.llm_state.reachable ? " on" : " off");
  return detCard(4, "LLM & OCR", on.length ? on.join(" + ") + " aktiv" : "aus",
    on.length > 0, [
    el("span", {class: "heading"}, "OCR TEXTERKENNUNG"),
    toggle("OCR benutzen", c.use_ocr, (v) => detField("use_ocr", v)),
    c.use_ocr ? segment([{value: true, text: "als Fallback"}, {value: false, text: "primär"}],
      c.ocr_fallback, (v) => detField("ocr_fallback", v)) : null,
    // **Gefragt, nicht mitgeliefert.** `import easyocr` zieht Torch nach und
    // dauert Sekunden; in einer Momentaufnahme, die nach jedem Klick neu
    // entsteht, hat das nichts verloren. Dieselbe Lampe wie beim LLM.
    el("div", {class: "row"},
      el("span", {class: "scan-lamp" + (!b.ocr_state ? ""
        : (b.ocr_state.present ? " on" : " off"))}),
      el("span", {class: "small grow"}, !b.ocr_state
        ? "noch nicht geprüft"
        : (b.ocr_state.present ? b.ocr_state.backends.join(", ")
                          : "kein Backend installiert")),
      el("button", {class: "btn quiet", onclick: () => callScan("ocr_check")},
         "prüfen")),
    el("p", {class: "hint"}, !b.ocr_on
      ? "OCR ist in den Einstellungen aus. Erst dort einschalten."
      : (b.ocr_state && !b.ocr_state.present
          ? "pip install easyocr (oder pytesseract)"
          : b.ocr_backend + " · " + (b.ocr_languages.join(",") || "en")
            + " · min " + b.ocr_min.toFixed(2))),
    el("span", {class: "heading"}, "LLM VISION"),
    toggle("LLM benutzen", c.use_llm, (v) => detField("use_llm", v)),
    c.use_llm ? segment([{value: true, text: "als Fallback"}, {value: false, text: "primär"}],
      c.llm_fallback, (v) => detField("llm_fallback", v)) : null,
    el("div", {class: "row"},
      el("span", {class: "scan-lamp" + lamp}),
      // Ohne Probe steht hier „noch nicht geprueft", nicht der Endpunkt: ein
      // leeres Feld (die Voreinstellung ist leer) saehe aus wie ein Fehler.
      // Der Endpunkt gehoert in den Tooltip — dort sucht man ihn, wenn die
      // Lampe rot ist.
      el("span", {class: "small grow", title: b.llm_endpoint || ""},
        !b.llm_state ? "noch nicht geprüft"
          : (b.llm_state.reachable ? "erreichbar (" + b.llm_state.duration + " ms)"
                                    : "nicht erreichbar")),
      el("button", {class: "btn quiet", onclick: () => callScan("llm_check")}, "testen")),
    el("p", {class: "hint"}, b.llm_on
      ? detOrder(c)
      : "LLM ist in den Einstellungen aus. Erst dort einschalten."),
  ]);
}

/** In welcher Reihenfolge erkannt wird — als ein Satz.
 *
 * Bei gleicher Einstellung laeuft OCR VOR LLM: OCR ist lokal und schnell, das
 * LLM kostet bis `llm_timeout`. Dieselbe Reihenfolge steht in
 * `runtime/boss_detection.py`; hier wird sie nur vorgelesen. */
function detOrder(c) {
  const front = [], back = [];
  for (const [name, on, fallback] of [["OCR", c.use_ocr, c.ocr_fallback],
                                      ["LLM", c.use_llm, c.llm_fallback]])
    if (on) (fallback ? back : front).push(name);
  return "Reihenfolge: " + front.concat(["Template/Marker"], back).join(" → ");
}

/** Schritt 5 (Boss): was passiert, wenn KEIN Boss erkannt wird. */
function detFallbackStep(c) {
  const text = (SC.actions.boss_default.find((a) => a.value === c.default_action) || {}).text
    || c.default_action;
  return detCard(5, "Fallback", "wenn kein Boss erkannt: " + text, true, [
    el("p", {class: "hint"}, "Greift, wenn kein Boss erkannt wird."),
    // Nur, was die Laufzeit ohne erkannten Boss ausfuehren kann: kein Klick,
    // keine Taste — die haetten keinen Punkt. Die Kachel dafuer gab es, und
    // sie speicherte einen Wert, der zur Laufzeit nichts tat.
    detActionTiles(SC.actions.boss_default, c.default_action,
                      (v) => detField("default_action", v)),
    c.default_action === "item_scan"
      ? selection("Item-Scan", [{value: "", text: "— keiner —"}].concat(
          SC.item_scan_names.map((n) => ({value: n, text: n}))), c.default_scan || "",
          (v) => detField("default_scan", v))
      : null,
  ]);
}

/** Schritt 3 (Icon): Template oder Farb-Marker. */
function detDetectionStep(c) {
  return detCard(3, "Erkennung", c.detection === "template"
    ? "Vorlage · min " + c.confidence.toFixed(2)
    : (c.detection === "marker" ? c.marker.length + " Marker · Toleranz " + c.tolerance
                                : "Noch nichts gesetzt"),
    c.detection !== "none", detDetectionFields(c, "icon"));
}

/** Die Erkennungs-Felder — dieselben fuer Boss und Icon.
 *
 * Beide erkennen ueber Template ODER Farb-Marker; das sind dieselben Felder und
 * dieselben Knoepfe. Zwei Fassungen davon waeren zwei Stellen, an denen ein
 * Griff fehlt — und „Vorlage neu aufnehmen" ist genau der Griff, der heute den
 * ganzen Konsolen-Ablauf kostet. */
function detDetectionFields(obj, kind, name) {
  const over = DET_COMMAND[kind].field;
  const setter = (field, value) => callScan(over, Object.assign(
    {field: field, value: value}, name ? {name: name} : {}));
  const template = obj.detection !== "marker";
  return [
    segment([{value: "template", text: "Vorlage"}, {value: "marker", text: "Farb-Marker"}],
      obj.detection === "marker" ? "marker" : "template",
      // Umschalten heisst hier: das andere loswerden. Beides stehen zu lassen
      // waere `_check_profile_match`s UND — dann muessen BEIDE stimmen, und
      // niemand rechnet damit.
      (v) => setter(v === "marker" ? "template" : "marker", v === "marker" ? "" : [])),
    template ? el("div", {class: "row", style: "align-items:flex-start"},
      obj.preview
        ? el("img", {class: "scan-template", src: obj.preview, alt: ""})
        : el("div", {class: "scan-template empty"}, "keine Vorlage"),
      el("div", {class: "column grow"},
        el("span", {class: "small mono"}, obj.template || "—"),
        numberField("Min. Konfidenz", obj.confidence, (v) => setter("confidence", v),
          {min: 0.05, max: 1, step: 0.01},
          "Ab welcher Übereinstimmung es ein Treffer ist. Zu hoch findet nichts, zu tief alles.", "confidence"))) : null,
    template ? el("button", {class: "btn scan-wizard-main",
      disabled: !photoPresent() || !SC.opencv,
      title: SC.opencv ? "Lernt die Region aus dem eingefrorenen Bild"
                       : "Ohne OpenCV gibt es kein Template-Matching",
      onclick: () => callScan("template_capture", Object.assign(
        {kind: kind}, name ? {name: name} : {}))}, "Vorlage neu aufnehmen") : null,
    !template ? el("div", {class: "scan-marker"},
      obj.marker.map((h) => el("span", {class: "scan-color-swatch", style: "background:" + h,
                                           title: h})),
      el("span", {class: "scan-color-swatch empty", title: "noch Platz"})) : null,
    !template ? el("div", {class: "grid2"},
      numberField("Toleranz", obj.tolerance === undefined ? 30 : obj.tolerance,
        (v) => setter("tolerance", v), {min: 0, step: 1},
        "Wie weit eine Marker-Farbe abweichen darf.", "detection-tolerance"),
      el("div", {class: "field-quiet"}, "gemessen",
        el("span", {class: "mono"}, obj.marker.length + " Farben"))) : null,
    !template ? el("button", {class: "btn scan-wizard-main", disabled: !photoPresent(),
      onclick: () => callScan("marker_measure", Object.assign(
        {kind: kind}, name ? {name: name} : {}))}, "Marker im Bild neu messen") : null,
    !template ? el("p", {class: "hint"}, "„Pixel je Marker“ in den Einstellungen über 1 "
      + "halten, sonst genügt ein Störpixel (gerade " + SC.ready.marker_min_pixel + ").") : null,
  ];
}

/** Aktions-Kacheln: feste kurze Auswahl, also Kacheln statt Klappliste.
 *
 * Die Werte kommen aus `models.py` (ueber die Momentaufnahme) — die Ansicht
 * erfindet keine Aktionsnamen. Ein getipptes "skipcycle" waere ein Wert, den
 * `__post_init__` beim Speichern still auf den Standard hebt: der Klick saehe
 * aus, als haette er gewirkt. */
function detActionTiles(values, current, onSet) {
  // Dasselbe Raster wie beim Block-Typ im Sequenz-Editor — die Kacheln sollen
  // sich gleich anfuehlen. Auf der Kachel steht das Schlagwort, im Tooltip der
  // Satz: „Zyklus abbrechen" ist auf 9,5 px zweizeilig und unlesbar.
  return el("div", {class: "grid3"}, values.map((a) =>
    el("button", {class: "type-chip" + (a.value === current ? " on" : ""),
      title: a.text, onclick: () => onSet(a.value)}, a.short)));
}

/** Die Felder hinter einer Aktion — Punkt, Taste, Verzoegerung, Item-Scan. */
function detActionFields(obj, kind, name) {
  const over = DET_COMMAND[kind].field;
  const setter = (field, value) => callScan(over, Object.assign(
    {field: field, value: value}, name ? {name: name} : {}));
  const fields = [];
  if (obj.action === "item_scan") {
    fields.push(selection("Item-Scan", [{value: "", text: "— keiner —"}].concat(
      SC.item_scan_names.map((n) => ({value: n, text: n}))), obj.scan || "",
      (v) => setter("scan", v)));
    fields.push(selection("Was geklickt wird", SC.actions.scan_modes, obj.scan_mode,
      (v) => setter("scan_mode", v)));
  }
  if (obj.action === "click") {
    fields.push(selection("Punkt", [{value: "", text: "— keiner —"}].concat(
      SC.points.map((p) => ({value: p.id, text: "#" + p.id + " " + p.name}))),
      obj.point_id === null || obj.point_id === undefined ? "" : obj.point_id,
      (v) => setter("point", v === "" ? null : Number(v))));
    fields.push(el("button", {class: "btn quiet", disabled: !photoPresent(),
      onclick: () => callScan("region_mode", {kind: kind, mode: "action"})},
      "Stelle im Bild anklicken"));
  }
  if (obj.action === "key")
    fields.push(field("Taste", obj.action_key || "", (v) => setter("action_key", v)));
  fields.push(numberField("Verzögerung vor Aktion (s)", obj.delay,
    (v) => setter("delay", v), {min: 0, step: 0.1}));
  return fields;
}

/** Schritt 4 (Icon): die Aktion bei Fund. */
function detActionStep(c, kind) {
  const text = (SC.actions.icon.find((a) => a.value === c.action) || {}).text || c.action;
  return detCard(4, "Aktion", text + (c.delay ? " · " + c.delay + " s" : ""),
    true, [
    detActionTiles(SC.actions.icon, c.action, (v) => detField("action", v)),
    // Ausgebreitet, nicht als Liste in der Liste: `el()` flacht genau EINE
    // Ebene ab, und ein Array als Kind landet als solches in `appendChild` —
    // was den ganzen Aufbau abbricht.
    ...detActionFields(c, kind),
  ]);
}

/** Ein Feld des OFFENEN Scans setzen — Boss-Scan oder Icon-Scan. */
function detField(field, value) {
  const c = detScan();
  if (!c) return;
  callScan(detCommand("scan_field"), {name: c.name, field: field, value: value});
}

/* -------------------------------------------------------------- Testleiste */

/** Was der letzte Test ergeben hat — und was die Aktion WAERE.
 *
 * **Der Test fuehrt die Aktion nicht aus.** Er erkennt, zeigt und benennt; das
 * steht auch als Nachsatz in der Leiste. Ein Testknopf, der im Editor eines
 * Autoclickers wirklich klickt, ist die schlechteste denkbare Ueberraschung. */
function detTestBar(target) {
  const t = scanKind === "boss" ? SC.boss.test : SC.icon.test;
  if (!t) return false;
  const color = t.ok ? "var(--ok)" : "var(--err)";
  target.append(
    el("b", {style: "color:" + color},
      t.ok ? "Test: " + t.name + " erkannt" : "Test: " + t.name + " nicht erkannt"));
  if (t.method && t.confidence !== null && t.method === "Template")
    target.appendChild(el("span", {class: "metric"}, "Vorlage · " + t.confidence.toFixed(2)));
  if (t.marker_total)
    target.appendChild(el("span", {class: "metric"},
      t.marker_found + " von " + t.marker_total + " Markern · nötig " + t.marker_required));
  if (t.tolerance) target.appendChild(el("span", {class: "metric"}, "Toleranz " + t.tolerance));
  if (t.duration) target.appendChild(el("span", {class: "metric"}, t.duration + " ms"));
  target.appendChild(el("span", {class: "grow"}));
  target.appendChild(el("span", {class: "small"},
    t.ok ? "Aktion wäre: " + t.action + " (wird nicht ausgeführt)" : t.reason));
  // **Der Vorschlag ist der Kern.** Ein Test, der nur „fehlgeschlagen" sagt,
  // laesst einen genau dort stehen, wo man vorher war.
  if (t.proposal)
    target.appendChild(el("button", {class: "btn on",
      onclick: () => detField(t.proposal.field, t.proposal.value)}, t.proposal.text));
  target.appendChild(el("button", {class: "btn quiet", onclick: () => detTest()},
    "nochmal testen"));
  return true;
}

function detTest() { return callScan(detCommand("test")); }

/* ------------------------------------------------------------------ Listen */

function detListBosses(target) {
  const c = detScan();
  if (!c) {
    target.appendChild(el("p", {class: "hint"}, SC.boss_scans.length
      ? "Kein Boss-Scan offen. Links einen wählen." : "Noch kein Boss-Scan."));
    return;
  }
  const local = c.bosses;
  if (!local.length && !SC.boss_library.length) {
    target.appendChild(el("p", {class: "hint"},
      "Noch kein Boss. Er braucht ein Bild oder ein paar Farben und eine Aktion."));
  }
  for (const b of local) target.appendChild(detBossRow(b, false));
  if (SC.boss_library.length) {
    target.appendChild(el("div", {class: "scan-category-header"},
      "AUS DER BIBLIOTHEK · GILT ZUSÄTZLICH"));
    const names = new Set(local.map((x) => x.name));
    for (const b of SC.boss_library) {
      // Ein lokaler Boss gleichen Namens hat Vorrang — dann steht der aus der
      // Bibliothek hier blass, statt so zu tun, als wuerde er benutzt.
      target.appendChild(detBossRow(b, true, names.has(b.name)));
    }
  }
  target.appendChild(el("button", {class: "empty-zone",
    onclick: () => { scanList = "library"; renderScans(); }},
    "Boss-Bibliothek · " + SC.boss_library.length));
}

function detBossRow(b, inLibrary, covered) {
  const test = SC.boss.tests[b.name];
  const selected = SC.boss.choice === b.name && SC.boss.choice_in_library === !!inLibrary;
  return el("button", {
    class: "scan-row" + (selected ? " on" : ""),
    style: covered ? "opacity:.5" : null,
    title: covered ? "Ein lokaler Boss gleichen Namens hat Vorrang" : "",
    onclick: () => callScan("boss_select", {name: b.name, in_library: !!inLibrary}),
  },
    b.preview ? el("img", {class: "mini", src: b.preview})
               : el("span", {class: "dot" + (b.marker.length ? "" : " without"),
                             style: b.marker.length ? "background:" + b.marker[0] : ""}),
    el("span", {class: "name"}, b.name),
    b.detection === "none"
      ? el("span", {class: "small", style: "color:var(--accent)",
                    title: "Weder Vorlage noch Marker — nur OCR/LLM können ihn finden"},
           icon("warn"), " keine Vorlage")
      : (test
          ? el("span", {class: "small", style: "color:var(" + (test.ok ? "--slot-ok" : "--err") + ")"},
               test.ok ? "erkannt" : "nein")
          : el("span", {class: "small mono"},
               (SC.actions.boss.find((a) => a.value === b.action) || {}).text || b.action)));
}

function detListIcons(target) {
  if (!SC.icon_scans.length) {
    target.appendChild(el("p", {class: "hint"},
      "Noch kein Icon-Scan."));
  }
  for (const c of SC.icon_scans) {
    const test = SC.icon.test && SC.icon.test.name === c.name ? SC.icon.test : null;
    target.appendChild(el("button", {
      class: "scan-row" + (SC.icon.open === c.name ? " on" : ""),
      onclick: () => callScan("icon_scan_open", {name: c.name}),
    },
      c.preview ? el("img", {class: "mini", src: c.preview})
                 : el("span", {class: "dot" + (c.marker.length ? "" : " without"),
                               style: c.marker.length ? "background:" + c.marker[0] : ""}),
      el("span", {class: "name"}, c.name),
      c.detection === "none"
        ? el("span", {class: "small", style: "color:var(--accent)"}, icon("warn"), " ohne Erkennung")
        : (test ? el("span", {class: "small",
                              style: "color:var(" + (test.ok ? "--slot-ok" : "--err") + ")"},
                     test.ok ? "erkannt" : "nein")
                : el("span", {class: "small mono"},
                     (c.region[2] - c.region[0]) + "×" + (c.region[3] - c.region[1])))));
  }
}

/** Die Bibliothek in der Liste: dieselben Bosse, die in der Mitte als Karten
 *  stehen. Die Knoepfe („+ Boss", „zurueck") stehen NICHT hier, sondern rechts
 *  — sonst gaebe es sie zweimal, und man raet, welcher der fuehrende ist. */
function detListLibrary(target) {
  target.appendChild(el("p", {class: "hint"},
    "Diese Bosse gelten in jedem Boss-Scan. Bei gleichem Namen gewinnt der Boss im Scan."));
  if (!SC.boss_library.length) {
    target.appendChild(el("p", {class: "hint"},
      "Noch leer. Rechts einen Boss anlegen oder aus einem Scan hierher verschieben."));
    return;
  }
  for (const b of SC.boss_library) target.appendChild(detBossRow(b, true));
}

/* ---------------------------------------------- Bibliothek als Kartenraster */

function detRenderLibrary() {
  const target = $("scan-library");
  const show = detLibrary();
  target.hidden = !show;
  $("scan-surface").hidden = show || !SC.photo;
  $("scan-empty").hidden = show || !!SC.photo;
  // Der Hinweis „kein Bild gemerkt" gilt nur fuer eine Ersatzflaeche (Slots
  // ohne Bild) — ohne jede Flaeche steht die leere Buehne da, und der Hinweis
  // darueber sagte dasselbe ein zweites Mal, nur falsch („die Slots stehen an
  // ihrer Stelle", wo es keine gibt).
  $("scan-no-image").hidden = show || !SC.photo || photoPresent();
  if (!show) return;
  target.replaceChildren();
  if (!SC.boss_library.length) {
    target.appendChild(el("p", {class: "hint"},
      "Noch leer. Bosse von hier gelten in jedem Boss-Scan."));
    return;
  }
  for (const b of SC.boss_library) target.appendChild(detLibraryCard(b));
}

function detLibraryCard(b) {
  // Ein vom LLM entdeckter Boss wird als `skip` angelegt: er ist erkannt, aber
  // es ist noch nicht entschieden, was mit ihm passieren soll. Das ist keine
  // Warnung, sondern eine offene Aufgabe — deshalb Amber und ein Hauptknopf.
  const open = b.action === "skip" && b.detection === "none";
  const cardEl = el("div", {class: "seq-card" + (open ? " new-from-llm" : "")},
    el("div", {class: "scan-card-header"},
      b.preview ? el("img", {class: "mini", src: b.preview})
                 : el("span", {class: "dot" + (b.marker.length ? "" : " without"),
                               style: b.marker.length ? "background:" + b.marker[0] : ""}),
      el("b", {class: "grow"}, b.name),
      el("span", {class: "num"}, open ? "neu vom LLM" : detHowText(b.detection))));
  if (b.marker.length) {
    cardEl.appendChild(el("div", {class: "scan-marker"},
      b.marker.map((h) => el("span", {class: "scan-color-swatch", style: "background:" + h}))));
  }
  if (open) {
    cardEl.appendChild(el("p", {class: "hint"},
      "Er wird erkannt, tut aber noch nichts. Unten eine Aktion wählen."));
  } else {
    cardEl.appendChild(el("div", {class: "scan-card-numbers"},
      el("span", {class: "num"}, "konf " + b.confidence.toFixed(2)),
      el("span", {class: "num"}, (SC.actions.boss.find((a) => a.value === b.action)
        || {}).text || b.action),
      b.scan ? el("span", {class: "num"}, "scan → " + b.scan) : null,
      b.delay ? el("span", {class: "num"}, "delay " + b.delay + " s") : null));
  }
  cardEl.appendChild(el("div", {class: "button-pair"},
    el("button", {class: open ? "btn primary" : "btn quiet",
      onclick: () => { scanList = "bosses";
                       callScan("boss_select", {name: b.name, in_library: true}); }},
      open ? "Aktion zuweisen" : "bearbeiten"),
    el("button", {class: "btn quiet",
      onclick: () => callScan("boss_delete", {name: b.name, in_library: true})}, "löschen")));
  return cardEl;
}

/* ------------------------------------------------------- Rechte Spalte */

function detInspector(target) {
  if (detLibrary()) return detInspLibrary(target);
  const c = detScan();
  if (!c) return;                  // die Liste darüber sagt es schon
  if (scanKind === "icon") return detInspIcon(target, c);
  const b = detBoss();
  return b ? detInspBoss(target, c, b) : detInspBossScan(target, c);
}

/** Ohne gewaehlten Boss gehoert die Spalte dem Scan: Region, Toleranz, Fallback. */
function detInspBossScan(target, c) {
  target.appendChild(heading("BOSS-SCAN „" + c.name + "“",
    "Ein Block BOSS-SCAN oder BOSS-WATCHER benutzt diesen Scan.", "boss-scan"));
  target.appendChild(numberField("Farb-Toleranz", c.tolerance,
    (v) => detField("tolerance", v), {min: 0, step: 1},
    "Gilt für die Marker-Farben aller Bosse dieses Scans.", "boss-tolerance"));
  target.appendChild(heading("WENN KEIN BOSS ERKANNT",
    "Greift auch dann, wenn OCR und LLM nichts finden.", "boss-fallback"));
  target.appendChild(detActionTiles(SC.actions.boss_default, c.default_action,
    (v) => detField("default_action", v)));
  if (c.default_action === "item_scan") {
    target.appendChild(selection("Item-Scan", [{value: "", text: "— keiner —"}].concat(
      SC.item_scan_names.map((n) => ({value: n, text: n}))), c.default_scan || "",
      (v) => detField("default_scan", v)));
  }
  if (Object.keys(SC.boss.tests).length) {
    target.appendChild(heading("ALLE BOSSE GEGEN DIESES BILD",
      "Was jeder einzelne ergeben hat — und woran es lag.", "boss-tests"));
    for (const [name, t] of Object.entries(SC.boss.tests)) {
      target.appendChild(el("div", {class: "scan-result-row" + (t.ok ? " ok" : "")},
        el("span", {}, name),
        el("span", {class: "mono small",
                    style: "color:var(" + (t.ok ? "--ok" : "--dim") + ")"},
           t.ok ? "erkannt" : "nein"),
        el("span", {class: "reason"}, t.reason)));
    }
  }
  target.appendChild(el("p", {class: "hint"}, "Im Editor: BOSS-SCAN prüft einmal, BOSS-WATCHER " +
    "wartet auf einen Boss."));
  target.appendChild(el("button", {class: "btn danger", style: "margin-top:14px",
    onclick: () => callScan(detCommand("delete"))}, "Boss-Scan löschen"));
}

/** Der wichtigste Fall: einen bestehenden Boss aendern, ohne den Assistenten
 *  noch einmal zu durchlaufen. Jedes Feld steht hier und ist einzeln setzbar. */
function detInspBoss(target, c, b) {
  target.appendChild(el("div", {class: "button-pair"},
    el("button", {class: "btn quiet",
      onclick: () => callScan("boss_select", {name: ""})}, "‹ zurück zum Scan"),
    el("button", {class: "btn quiet",
      onclick: () => callScan("boss_delete")}, "löschen")));
  target.appendChild(el("button", {class: "btn primary", disabled: !photoPresent(),
    onclick: () => callScan("boss_test")}, "Diesen Boss testen"));
  target.appendChild(heading("BOSS", "So wie im Spiel schreiben: danach suchen OCR und LLM.", "boss-name"));
  target.appendChild(field("Name", b.name, (v) => callScan("boss_set",
    {name: b.name, in_library: b.in_library, field: "name", value: v})));
  if (b.in_library) {
    target.appendChild(el("p", {class: "hint"},
      "Aus der Bibliothek — Änderungen gelten in jedem Boss-Scan."));
  }
  target.appendChild(heading("ERKENNUNG", "Bild oder Farben. Ist beides gesetzt, muss beides " +
    "stimmen.", "boss-detection"));
  for (const part of detDetectionFields(b, "boss", b.name))
    if (part) target.appendChild(part);
  target.appendChild(heading("AKTION BEI TREFFER",
    "Was passiert, wenn genau dieser Boss erkannt wird.", "boss-action"));
  target.appendChild(detActionTiles(SC.actions.boss, b.action,
    (v) => callScan("boss_set", {name: b.name, in_library: b.in_library,
                                   field: "action", value: v})));
  for (const part of detActionFields(b, "boss", b.name))
    if (part) target.appendChild(part);
  target.appendChild(el("button", {class: "btn quiet", style: "margin-top:14px",
    title: "Bosse der Bibliothek gelten in jedem Boss-Scan",
    onclick: () => callScan("boss_move_library", {name: b.name, in_library: b.in_library})},
    b.in_library ? "In diesen Scan holen" : "In die Bibliothek verschieben"));
}

function detInspIcon(target, c) {
  target.appendChild(el("button", {class: "btn primary", disabled: !photoPresent(),
    onclick: () => callScan("icon_test")}, "Icon-Scan testen"));
  target.appendChild(heading("ICON-SCAN „" + c.name + "“",
    "Erkennt ein Symbol und führt dann eine Aktion aus. Benutzt wird er vom Block ICON-SCAN.", "icon-scan"));
  // **Der Ausschnitt zeigt, was der Scan sieht.** Vier Zahlen sagen nicht, ob
  // die Region sitzt; ein Bild von 104 px sagt es in einer Sekunde.
  target.appendChild(c.crop_image
    ? el("img", {class: "scan-template square", src: c.crop_image, alt: ""})
    : el("div", {class: "scan-template square empty"}, "kein Bild"));
  target.appendChild(el("p", {class: "hint"},
    "Der Ausschnitt zeigt, was der Scan sieht — "
    + (c.region[2] - c.region[0]) + "×" + (c.region[3] - c.region[1])
    + " ab (" + c.region[0] + ", " + c.region[1] + ")."));
  target.appendChild(el("button", {class: "btn", disabled: !photoPresent(),
    onclick: () => callScan("region_mode", {kind: "icon", mode: "region"})},
    "Region neu aufziehen"));
  target.appendChild(heading("AKTION BEI FUND",
    "Was passiert, wenn das Symbol da ist.", "icon-action"));
  target.appendChild(detActionTiles(SC.actions.icon, c.action,
    (v) => detField("action", v)));
  for (const part of detActionFields(c, "icon"))
    if (part) target.appendChild(part);
  // **Das ELSE gehoert dem Block, nicht dem Scan.** `IconScanConfig` hat kein
  // else-Feld, und eins hier einzufuehren hiesse, dieselbe Sache an zwei
  // Stellen zu haben: der Sequenz-Editor setzt sie am Block, wo sie auch fuer
  // Item- und Boss-Scans steht.
  target.appendChild(heading("WENN NICHTS ERKANNT"));
  target.appendChild(el("p", {class: "hint"}, "Das steht am Block in der Sequenz (ELSE)."));
  target.appendChild(el("button", {class: "btn danger", style: "margin-top:14px",
    onclick: () => callScan(detCommand("delete"))}, "Icon-Scan löschen"));
}

function detInspLibrary(target) {
  target.appendChild(heading("BOSS-BIBLIOTHEK",
    "Gilt in jedem Boss-Scan. Bei gleichem Namen gewinnt der Boss im Scan.", "boss-library"));
  target.appendChild(el("p", {class: "hint"},
    countText(SC.boss_library.length, "Boss", "Bosse") + ". Neu entdeckte landen nur hier, wenn "
    + "„Neue Bosse in der Bibliothek lernen“ an ist."));
  target.appendChild(el("button", {class: "btn primary",
    onclick: () => callScan("boss_new", {in_library: true})}, "+ Boss anlegen"));
  target.appendChild(el("button", {class: "btn quiet",
    onclick: () => { scanList = "bosses"; renderScans(); }}, "zurück zum Scan"));
}

/* ------------------------------------------------------------------ Overlay */

/** Die Region des offenen Erkennungs-Scans und ihr Klickpunkt.
 *
 * Gezeichnet wird nur die des OFFENEN Scans, nicht jede vorhandene: zwanzig
 * Rechtecke auf einem Bild sind kein Ueberblick, sondern ein Gitter. */
function detOverlay(svg, px) {
  const c = detScan();
  if (!c) return;
  const t = scanKind === "boss" ? SC.boss.test : SC.icon.test;
  const state = !t ? "" : (t.ok ? " ok" : " miss");
  const [x1, y1] = scanToImage(c.region[0], c.region[1]);
  const [x2, y2] = scanToImage(c.region[2], c.region[3]);
  svg.appendChild(svgEl("rect", {x: x1, y: y1, width: x2 - x1, height: y2 - y1,
    class: "scan-region-f" + state}));
  svg.appendChild(svgEl("rect", {x: x1, y: y1, width: x2 - x1, height: y2 - y1,
    class: "scan-region" + state}));
  const badge = (t && t.ok && t.confidence !== null && t.method === "Template")
    ? t.name + " · " + t.confidence.toFixed(2)
    : (t ? (t.ok ? t.name + " erkannt" : "nicht erkannt")
         : "Region · " + (c.region[2] - c.region[0]) + "×" + (c.region[3] - c.region[1]));
  svg.appendChild(svgEl("text", {x: x1, y: y2 + 13 * px, class: "scan-badge",
    "font-size": 11 * px, "stroke-width": 3 * px,
    fill: !t ? null : (t.ok ? SLOT_COLOR.match : "#EF4444")}, badge));

  // Der Klickpunkt der Aktion: gestrichelt und in Amber — er ist ein
  // Handlungsort, keine Erkennung.
  const obj = scanKind === "boss" ? detBoss() : c;
  const point = obj && obj.point_id !== null && obj.point_id !== undefined
    ? SC.points.find((p) => p.id === obj.point_id) : null;
  if (!point || obj.action !== "click") return;
  const [ax, ay] = scanToImage(point.x, point.y);
  const arm = 9 * px;
  svg.appendChild(svgEl("rect", {class: "scan-action", x: ax - arm, y: ay - arm,
    width: arm * 2, height: arm * 2}));
  svg.appendChild(svgEl("text", {x: ax - arm, y: ay - arm - 4 * px, class: "scan-badge",
    "font-size": 10 * px, "stroke-width": 3 * px, fill: "#F59E0B"},
    "Klickpunkt Aktion"));
}

/* ------------------------------------------------------------ Ansicht: Teilen
 *
 * Ein Bündel schreiben und eines einlesen. Beide Seiten arbeiten auf dem
 * GESPEICHERTEN Stand — was im Fenster offen ist, liegt nicht auf Platte. */
let T = null;
let shareExport = {};    // welche Teile ins Bündel kommen
// Der getippte Dateiname. Das Feld wird bei jedem Neuaufbau neu gebaut — ein
// Haken oder „Nur die offene" leerte es, und der Export trug danach den
// Vorschlag statt des getippten Namens.
let shareName = "";
let shareImport = {};    // welche Teile eingelesen werden
let shareSeqs = {};      // welche Sequenzen ins Bündel kommen (Name → an/aus)
let shareMode = "auto";
let shareMerge = true;

async function renderShare(fresh) {
  const answer = await ask("share_data");
  if (!answer || view !== "share") return;
  T = answer;
  for (const t of T.parts) {
    if (shareExport[t.key] === undefined) shareExport[t.key] = true;
    if (shareImport[t.key] === undefined) shareImport[t.key] = true;
  }
  // Neue Sequenzen sind angehakt, verschwundene fallen aus der Merkliste.
  const known = {};
  for (const s of T.sequences) known[s.name] = shareSeqs[s.name] !== false;
  shareSeqs = known;
  const memo = rememberFocus();
  shareRenderExport();
  shareRenderMiddle();
  shareRenderImport();
  setStatus(T.status);
  restoreFocus(memo);
}

/** Ein Befehl an den Teilen-Teil. Antwort ist die neue Teilen-Aufnahme. */
async function callShare(name, data) {
  const answer = await ask(name, data);
  if (!answer) return;
  T = answer;
  await renderShare();
}

/* `below` hängt an einen Teil, was zu ihm gehört — direkt unter seine Zeile.
 * Die Sequenzliste stand zuerst hinter allen Teilen und las sich damit als
 * Unterpunkt von „Einstellungen". */
function shareCheckbox(target, selection, numbers, below) {
  for (const t of T.parts) {
    const row = el("label", {class: "share-row on"});
    const box = el("input", {type: "checkbox"});
    box.checked = !!selection[t.key];
    box.addEventListener("change", () => { selection[t.key] = box.checked; renderShare(); });
    row.append(box, el("span", {}, t.text),
      el("span", {class: "num"}, String(numbers[t.key] ?? 0)));
    target.appendChild(row);
    if (below && below[t.key]) below[t.key](target);
  }
}

/** Die angehakten Sequenzen, in der Reihenfolge der Liste. */
function shareChosen() {
  return T.sequences.filter((s) => shareSeqs[s.name]).map((s) => s.name);
}

/** Je Sequenz ein Haken — darunter „alle" und „nur die offene" als Abkürzung. */
function shareSequenceList(target) {
  const listEl = el("div", {class: "share-list share-seqs"});
  for (const s of T.sequences) {
    const row = el("label", {class: "share-row on"});
    const box = el("input", {type: "checkbox"});
    box.checked = !!shareSeqs[s.name];
    box.addEventListener("change", () => { shareSeqs[s.name] = box.checked; renderShare(); });
    row.append(box, el("span", {}, s.name),
      s.open ? el("span", {class: "num"}, "offen") : el("span"));
    listEl.appendChild(row);
  }
  target.appendChild(listEl);
  const setAll = (fn) => { for (const s of T.sequences) shareSeqs[s.name] = fn(s); renderShare(); };
  listEl.appendChild(el("div", {class: "button-pair"},
    el("button", {class: "btn quiet", onclick: () => setAll(() => true)}, "Alle"),
    el("button", {class: "btn quiet", disabled: !T.sequences.some((s) => s.open),
      onclick: () => setAll((s) => s.open)}, "Nur die offene")));
}

function shareRenderExport() {
  const target = $("share-export");
  const head = el("div", {class: "section"},
    heading("EXPORTIEREN",
      (T.folder.set ? "Schreibt ein ZIP in den Teilen-Ordner. "
                    : "Schreibt ein ZIP nach exports/. ")
      + "Enthält nur Gespeichertes. Ein neuer Export ersetzt den alten gleichen Namens.", "export"));
  // **Die Warnung trägt ihren Ausweg.** Sie sagte „erst speichern" — in einem
  // Reiter, in dem es keinen Speichern-Knopf gibt (der steht im Editor bzw.
  // rechts im Scans-Reiter). Man musste den Reiter verlassen, speichern und
  // zurückkommen, um einen Satz zu befolgen, den dieser Reiter selbst sagt.
  if (T.open) {
    head.appendChild(el("div", {class: "foreign-hint"},
      el("span", {}, "Ungespeicherte Änderungen kommen nicht mit."),
      el("button", {class: "btn primary", onclick: saveEverythingForShare},
        icon("save"), "Jetzt speichern")));
  }
  target.replaceChildren(head);

  const bodyEl = el("div", {class: "section growing"});
  const chosen = shareChosen();
  shareCheckbox(bodyEl, shareExport,
    Object.assign({}, T.inventory, {sequences: chosen.length}),
    {sequences: (t) => { if (shareExport.sequences && T.sequences.length) shareSequenceList(t); }});
  bodyEl.appendChild(field(chosen.length === 1 && shareExport.sequences
      ? "Dateiname (leer = " + chosen[0] + ")" : "Dateiname (leer = mit Zeitstempel)", shareName,
    () => {}, {id: "share-name", oninput: (e) => { shareName = e.target.value; }}));
  // **Die Referenzpunkte kommen aus dem Spielfenster.** Ist es offen, rechnet
  // der Empfänger die Koordinaten selbst um; sonst setzt er zwei Punkte von Hand.
  bodyEl.appendChild(el("p", {class: "hint"}, T.window && T.window.found
    ? "Spielfenster „" + T.window.title + "“: " + T.window.width + "×"
      + T.window.height + " px. Der Empfänger rechnet damit automatisch um."
    : (T.window
        ? "Spielfenster „" + T.window.title + "“ ist nicht offen — der Empfänger "
          + "setzt beim Import zwei Punkte von Hand."
        : "Kein Fenstertitel eingestellt (window_focus_title) — der Empfänger "
          + "setzt beim Import zwei Punkte von Hand.")));
  bodyEl.appendChild(el("button", {class: "btn primary",
    disabled: !T.folder.found,
    title: T.folder.found ? "" : "Der Teilen-Ordner ist gerade nicht da.",
    onclick: () => callShare("export_start",
      {parts: shareExport, sequences: chosen,
       name: shareName})},
    "Exportieren"));
  target.appendChild(bodyEl);
}

/** Wohin der Export schreibt — und der Griff, das zu ändern. */
function shareFolderCard() {
  const f = T.folder;
  // Dieselbe Überschrift wie die Karten darunter (`h3`), das Warum im ⓘ.
  const cardEl = el("div", {class: "share-card"},
    el("h3", {}, labeled("Teilen-Ordner",
      "Ein gemeinsamer Ordner, etwa in OneDrive. Bündel von allen PCs erscheinen unter " +
        "„Gespeicherte Exporte“. Beim Import werden die Stellen auf diesen PC umgerechnet.", "share-folder")));
  // Derselbe Aufbau wie „Datei wählen …" beim Import: der Dialog als Knopf,
  // darunter das Feld für den, der den Pfad schon kennt.
  cardEl.appendChild(el("div", {class: "button-pair"},
    el("button", {class: "btn", onclick: () => callShare("share_folder_choose")},
      "Ordner wählen …"),
    el("button", {class: "btn quiet", disabled: !f.set,
      onclick: () => callShare("share_folder_set", {path: ""})}, "Entfernen")));
  cardEl.appendChild(field("oder Pfad", f.set ? f.path : "",
    (v) => callShare("share_folder_set", {path: v}), {id: "share-folder"}));
  cardEl.appendChild(f.set && !f.found
    ? el("p", {class: "hint warning"},
        "Ordner nicht erreichbar, so lange geht kein Export.")
    : el("p", {class: "hint"}, f.set
        ? "Neue Bündel landen hier, die der anderen PCs stehen darunter."
        : "Keiner gewählt. Bündel bleiben auf diesem PC."));
  return cardEl;
}

/** Sequenz und Scans schreiben — was der Export gleich lesen soll. Dieselben
 * Befehle wie die beiden Speichern-Knöpfe im Editor bzw. Scans-Reiter. */
async function saveEverythingForShare() {
  // Erst die Sequenz über `call()`, damit der Editor seinen Stand mitbekommt
  // (und eine Rückfrage „ausserhalb geändert" dort erscheint, wo sie hingehört).
  if (S && S.dirty) await call("save");
  if (S && S.dirty) return;
  if (SC && SC.dirty) {
    const answer = await saveScans();
    if (!answer) return;
    if (SC.dirty) return setStatus(SC.status);
  }
  await renderShare();
  if (T && !T.open) setStatus({text: "Gespeichert — der Export nimmt jetzt alles mit.", kind: "ok"});
}

function shareRenderMiddle() {
  const target = $("share-middle");
  target.replaceChildren(shareFolderCard());
  const cardEl = el("div", {class: "share-card"}, el("h3", {}, "Gespeicherte Exporte"));
  if (!T.exports.length) {
    cardEl.appendChild(el("p", {class: "hint"}, T.folder.set
      ? "Noch keins — weder im Teilen-Ordner noch unter exports/."
      : "Noch keins. „Exportieren“ legt eines unter exports/ an."));
  }
  const listEl = el("div", {class: "share-list"});
  for (const e of T.exports) {
    // Woher es kommt, steht als Wort: ein Symbol für „geteilt" müsste man kennen.
    listEl.appendChild(el("div", {class: "share-row", title: e.path},
      el("span", {class: "mono"}, e.name),
      el("span", {class: "num"}, e.shared ? "Teilen-Ordner" : "exports"),
      el("span", {class: "num mono"}, e.kb + " KB"),
      // „Vorschau öffnen" und „Jetzt importieren" statt „einlesen" und „Bündel
      // einlesen": zwei fast gleiche Namen für einen folgenlosen Blick und einen
      // Schritt, der Dateien schreibt.
      el("button", {class: "btn quiet",
        onclick: () => callShare("import_check", {path: e.path})},
        "Vorschau öffnen")));
  }
  cardEl.appendChild(listEl);
  target.appendChild(cardEl);

  target.appendChild(el("div", {class: "share-card"},
    el("h3", {}, "Weitergeben"),
    el("p", {class: "hint"}, T.folder.set
      ? "Die anderen PCs sehen das Bündel nach dem Synchronisieren hier und lesen es ein."
      : "ZIP-Datei verschicken. Der Empfänger legt sie in seinen Autoclicker-Ordner und liest " +
        "sie hier ein.")));
}

function shareRenderImport() {
  const target = $("share-import");
  const i = T.import;
  const head = el("div", {class: "section"},
    heading("IMPORTIEREN",
      "Liest ein Bündel ein und rechnet die Koordinaten um.", "import"),
    // EIN Knopf ueber die volle Breite heisst `btn wide` — `grow` in einer
    // `row` war dasselbe mit einer zweiten Schreibweise.
    el("button", {class: "btn wide", onclick: () => callShare("file_choose")},
      "Datei wählen …"),
    field("oder Pfad", i ? i.path : "",
      (v) => callShare("import_check", {path: v})));
  target.replaceChildren(head);

  const bodyEl = el("div", {class: "section growing"});
  if (!i) {
    bodyEl.appendChild(el("p", {class: "hint"},
      "Noch keine Datei gewählt."));
    target.appendChild(bodyEl);
    return;
  }
  bodyEl.appendChild(el("div", {class: "field-quiet"}, i.file,
    el("span", {class: "mono"}, i.created || "")));
  shareCheckbox(bodyEl, shareImport, i.content);

  bodyEl.appendChild(heading("KOORDINATEN",
    "Wie die Stellen des Absenders auf deinen Bildschirm kommen.", "import-coordinates"));
  // Ohne beidseitig bekanntes Fenster gibt es nichts zu wählen — eine Kachel,
  // die nichts tut, ist schlechter als keine.
  const modesList = (i.auto ? [{value: "auto", text: "aus Fenstergrösse"}] : [])
    .concat([{value: "identity", text: "1:1 übernehmen"}]);
  bodyEl.appendChild(segment(modesList, i.auto ? shareMode : "identity",
    (v) => { shareMode = v; renderShare(); }));
  bodyEl.appendChild(el("p", {class: "hint"}, i.auto
    ? "Die Stellen werden automatisch auf dein Fenster umgerechnet."
    : "Umrechnen geht hier nicht, die Stellen werden 1:1 übernommen. Mit zwei Punkten " +
      "umrechnen: CTRL+ALT+I."));

  bodyEl.appendChild(toggle("Vorhandenes behalten und ergänzen", shareMerge,
    (v) => { shareMerge = v; renderShare(); }));
  // Hier stand „Gleiche Namen werden übersprungen“ — der Import legt aber
  // eine zweite Sequenz mit Nummer an. Was genau passiert, sagt die Liste
  // darunter; die Brücke rechnet sie mit derselben Regel wie der Import.
  bodyEl.appendChild(el("p", {class: "hint"}, shareMerge
    ? "Nichts wird überschrieben. Doppelte Namen bekommen eine Nummer."
    : "Achtung: Sequenzen mit gleichem Namen werden ersetzt."));
  shareImportPlan(bodyEl, i);
  bodyEl.appendChild(el("button", {class: "btn primary",
    onclick: () => callShare("import_start",
      {parts: shareImport, mode: shareMode, merge: shareMerge})},
    "Jetzt importieren"));
  target.appendChild(bodyEl);
}

/* Was „Jetzt importieren“ tut, Zeile für Zeile — bevor man es tut. Je
 * Sequenz eine Zeile mit Marke, darunter die Einstellungen. */
const SHARE_PLAN = {
  new: ["neu", "summary-ok"],
  renamed: ["mit Nummer", "summary-warn"],
  replace: ["ersetzt", "summary-err"],
  unreadable: ["nicht lesbar", "summary-err"],
};

function shareImportPlan(target, i) {
  target.appendChild(heading("WAS PASSIERT",
    "Verglichen mit den Sequenzen auf diesem PC.", "import-plan"));
  const listEl = el("div", {class: "share-list"});
  const plan = (i.plan || {})[shareMerge ? "merge" : "replace"] || [];
  if (shareImport.sequences) {
    const replaced=plan.filter(p=>p.action==="replace");
    if (replaced.length) target.append(el("p",{class:"ux-warning",role:"status"},
      "Vorhandene Sequenzen werden ersetzt · "+replaced.map(p=>p.name).join(", ")));
    for (const p of plan) {
      const [badge, kind] = SHARE_PLAN[p.action] || ["?", ""];
      const name = p.action === "renamed" ? p.name + " → " + p.target : p.name;
      listEl.appendChild(el("div", {class: "share-row", title: shareImportPlanTitle(p)},
        el("span", {}, name), el("span", {class: "num " + kind}, badge)));
    }
    if (!plan.length) listEl.appendChild(el("p", {class: "hint"}, "Keine Sequenz im Bündel."));
  } else if (plan.length) {
    listEl.appendChild(el("p", {class: "hint"}, "Sequenzen werden nicht eingelesen."));
  }
  const settings = !i.content.config ? ["nicht im Bündel", ""]
    : shareImport.config ? ["werden übernommen", "summary-warn"] : ["bleiben", ""];
  listEl.appendChild(el("div", {class: "share-row"},
    el("span", {}, "Einstellungen (programmweit)"),
    el("span", {class: "num " + settings[1]}, settings[0])));
  target.appendChild(listEl);
  if (i.content.config && shareImport.config && (i.kept_settings || []).length)
    target.appendChild(el("p", {class: "hint"},
      "Bleiben wie auf diesem PC: " + i.kept_settings.join(", ") + "."));
  if (shareImport.sequences && plan.some((p) => p.action === "unreadable"))
    target.appendChild(el("p", {class: "hint"},
      "Eine Sequenz ist nicht lesbar. Der Import würde abbrechen und nichts einlesen."));
}

function shareImportPlanTitle(p) {
  if (p.action === "renamed") return "„" + p.name + "“ gibt es schon — die neue heisst „" + p.target + "“.";
  if (p.action === "replace") return "Die vorhandene „" + p.name + "“ wird ersetzt.";
  if (p.action === "unreadable") return "Im Ordner " + p.name + " fehlt eine lesbare sequence.json.";
  return "Kommt neu dazu.";
}

/* ------------------------------------------------------------ Ansicht: Bericht
 *
 * Der Live-Run zeigt das Jetzt, dieser Reiter das Gestern. Eigener Zustand
 * neben `S`, wie bei Teilen und Werkzeugen: er liest `logs/`, nicht die
 * geoeffnete Sequenz.
 *
 * Gezeichnet wird mit denselben Bausteinen wie der Werkzeuge-Reiter
 * (`tools-metrics`, `tools-subheader`, `section`) statt mit eigenen. Ein
 * achter Reiter, der sich seine eigene Gestalt gibt, kostet mehr als er
 * einbringt — und die Kennzahlen-Kacheln koennen genau das schon: gleiche
 * Spalten ueber `auto-fit`, gleiche Hoehe, gleiche Schrift. */

let B = null;

async function renderReport(data) {
  const answer = await ask("report_data", data === undefined ? null : data);
  if (!answer || view !== "report") return;
  B = answer;
  const memo = rememberFocus();
  reportRenderLeft();
  reportRenderMiddle();
  reportRenderRight();
  restoreFocus(memo);
}

/** Sekunden als h:mm:ss, gerundet — dieselbe Form wie in `tools/log_report.py`. */
function repDuration(sec) {
  return clockText(Math.max(0, Math.round(sec || 0)));
}

/** Beginn einer Sitzung kurz: „20.09.26 20:15“ statt des vollen Stempels
 *  mit Millisekunden. Unlesbares bleibt, wie es kam. */
function repBegin(stamp) {
  const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(stamp || "");
  return m ? m[3] + "." + m[2] + "." + m[1].slice(2) + " " + m[4] + ":" + m[5]
           : (stamp || "");
}

/** „2026-12-27“ → „27.12.26“. */
function repDay(stamp) { return repBegin(String(stamp).slice(0, 10) + " 00:00").slice(0, 8); }

/** Grosse Zahlen mit Tausenderpunkten. Gold geht in die Millionen, und
 *  „143920771" liest niemand. */
function repNumber(n, positions) {
  return (n || 0).toLocaleString("de-DE", {maximumFractionDigits: positions || 0});
}

/* Eine Rangzeile: Name links, Anzahl rechts, darunter ein Balken im Verhaeltnis
 * zum groessten Wert der Liste. VIER Listen benutzen sie (Timeouts, Items,
 * Erkanntes, Nachpruefung) — eine Bauform fuer alle, sonst hat dieselbe Sache
 * vier Gestalten. */
function repRank(name, value, share_pct, extra, kind, target) {
  const row = el("div", {class: "rep-rank" + (kind ? " " + kind : "")},
    el("span", {class: "rep-rank-name", title: name}, name),
    target ? jumpButton(target, "Block öffnen") : null,
    el("span", {class: "rep-rank-value mono"}, value),
    el("div", {class: "rep-bar"},
      el("div", {class: "rep-bar-fill",
        style: "width:" + Math.max(2, Math.round(share_pct * 100)) + "%"})));
  if (extra) row.appendChild(el("span", {class: "rep-rank-extra"}, extra));
  return row;
}

function repList(title, help, key, entries) {
  const boxEl = el("div", {class: "share-card"},
    heading(title, help, key));
  const highest = entries.reduce((m, e) => Math.max(m, e.value), 0) || 1;
  for (const e of entries)
    boxEl.appendChild(repRank(e.name, e.text || repNumber(e.value), e.value / highest,
      e.extra, e.kind, e.target));
  return boxEl;
}

/* Die Laufzeit aufgeteilt: was eingestellt war (Wartezeit am Block), worauf
 * das Spiel warten liess (Farb-Trigger), Pause und der Rest. Ein Balken statt
 * vier Kacheln, weil die Frage das Verhaeltnis ist — „20 min auf Farbe" sagt
 * erst neben „34 min Laufzeit" etwas. */
const WAIT_PARTS = [
  ["planned", "geplant", "Wartezeit am Block"],
  ["color", "auf Farbe", "bis der Farb-Trigger aufging"],
  ["pause", "Pause", "CTRL+ALT+G"],
  ["rest", "Rest", "Klicks, Scans, Erkennung"],
];

function repWaitSplit(w, sessions) {
  const boxEl = el("div", {class: "share-card"},
    heading("WARTEZEITEN",
      "Geplant = am Block eingestellt. Auf Farbe = Warten auf das Spiel; ein grosser Anteil " +
        "heisst meist, dass eine Farbe lange nicht kommt.", "report-waits"));
  if (!w || !w.measured_sessions) {
    boxEl.appendChild(el("p", {class: "hint"},
      "Diese Logs enthalten noch keine Wartezeiten. Der nächste Lauf misst sie."));
    return boxEl;
  }
  const span = w.measured_duration || 0;
  const seconds = {planned: w.planned, color: w.color, pause: w.pause,
                   rest: Math.max(0, span - w.planned - w.color - w.pause)};
  const bar = el("div", {class: "rep-split"});
  const legend = el("div", {class: "rep-split-legend"});
  for (const [key, label, what] of WAIT_PARTS) {
    const share = span ? seconds[key] / span : 0;
    if (share > 0)
      bar.appendChild(el("div", {class: "rep-split-part wait-" + key,
        style: "width:" + (share * 100).toFixed(2) + "%",
        title: label + ": " + repDuration(seconds[key])}));
    legend.appendChild(el("div", {class: "rep-split-row"},
      el("span", {class: "rep-split-swatch wait-" + key}),
      el("span", {title: what}, label),
      el("span", {class: "mono"}, repDuration(seconds[key])),
      el("span", {class: "mono rep-split-share"},
        span ? Math.round(share * 100) + " %" : "—")));
  }
  boxEl.appendChild(bar);
  boxEl.appendChild(legend);
  if (w.measured_sessions < sessions) {
    boxEl.appendChild(el("p", {class: "hint"},
      "Gemessen in " + w.measured_sessions + " von "
      + countText(sessions, "Sitzung", "Sitzungen") + " — die übrigen Logs sind älter als die Erfassung."));
  }
  return boxEl;
}

/** Eine Warte-Rangliste: Block, Summe, darunter wie oft und wie lang. */
function repWaitList(title, help, key, rows, kind) {
  return repList(title, help, key, rows.map(([name, sec, n, longest, timeouts]) => ({
    name: name, value: sec, text: repDuration(sec), kind: kind,
    target: (B.targets || {})[name],
    extra: n + "× · längste " + repDuration(longest)
      + (timeouts ? " · " + timeouts + "× Timeout" : ""),
  })));
}

/* ------------------------------------------------------------------- links */

/** Ein leerer Zustand, der sagt, was hier einmal steht — und den Handgriff
 * dorthin anbietet. Ein grauer Satz oben links in einer leeren Fläche las
 * sich wie ein Rest, nicht wie eine Auskunft. */
function emptyState(title, text, ...actions) {
  const buttons = actions.filter(Boolean);
  return el("div", {class: "empty-state"},
    el("b", {}, title),
    el("p", {class: "hint"}, text),
    buttons.length ? el("div", {class: "row empty-state-actions"}, ...buttons) : null);
}

/** Schaltet das Session-Log ein — derselbe Weg wie „Einstellungen speichern"
 * in den Einstellungen, nur für genau diesen einen Wert. */
async function enableSessionLog() {
  const answer = await ask("config_write", {values: {session_log_enabled: true}});
  if (!answer) return;
  if (!answer.ok) return setStatus({text: answer.message || "Nicht gespeichert.", kind: "err"});
  // Die Einstellungen lesen beim nächsten Öffnen ohnehin frisch von Platte.
  C = null;
  setStatus({text: "Session-Log ist an — der nächste Lauf schreibt ein Protokoll, "
                   + "das hier erscheint.", kind: "ok"});
  renderReport();
}

function reportRenderLeft() {
  const target = $("rep-left");
  const head = el("div", {class: "section sticky"},
    heading("SITZUNGEN",
      "Ein Eintrag je Lauf, neueste oben. „Alle zusammen“ zeigt am besten, wo es immer wieder " +
        "hängt.", "report-sessions"));
  // **Ein Leerzustand nennt den Handgriff, nicht den Config-Schlüssel.** Hier
  // stand „session_log_enabled ist aus" — richtig, aber ein Satz, mit dem man
  // erst in den Einstellungen suchen geht. Der Knopf schaltet es direkt ein.
  if (!B.active) {
    head.appendChild(el("div", {class: "foreign-hint"},
      el("span", {}, "Das Session-Log ist aus. Neue Läufe werden nicht protokolliert."),
      el("button", {class: "btn primary", onclick: enableSessionLog},
        "Session-Log einschalten")));
  }
  target.replaceChildren(head);

  const bodyEl = el("div", {class: "section growing"});
  if (!B.available) {
    bodyEl.appendChild(el("p", {class: "hint"}, B.error));
    target.appendChild(bodyEl);
    return;
  }
  if (!B.sessions.length) {
    bodyEl.appendChild(el("p", {class: "hint"}, B.folder
      ? "Keine Protokolle in " + B.folder + "."
      : "Noch keine Protokolle. Der nächste Lauf mit Session-Log legt eines an."));
    target.appendChild(bodyEl);
    return;
  }

  bodyEl.appendChild(repSession({
    file: "", title: "Alle zusammen",
    bottom: B.sessions.length + (B.sessions.length === 1 ? " Sitzung" : " Sitzungen"),
  }));
  for (const s of B.sessions) {
    // Die Sequenz ist der Titel, das Datum steht darunter: beim Suchen fragt
    // man zuerst „welcher Lauf“, und eine Liste aus lauter Zeitstempeln
    // beantwortet das erst nach dem Anklicken.
    bodyEl.appendChild(repSession({
      file: s.file,
      title: s.sequence || s.file,
      bottom: [repBegin(s.begin), repDuration(s.duration),
               repNumber(s.clicks) + (s.clicks === 1 ? " Klick" : " Klicks")]
                 .filter(Boolean).join(" · "),
      warning: s.timeouts ? s.timeouts + "× Timeout" : "",
    }));
  }
  if (B.skipped_files) {
    bodyEl.appendChild(el("p", {class: "hint"},
      countText(B.skipped_files, "ältere Datei", "ältere Dateien") + " nicht gelesen — der Reiter liest die "
      + "neuesten 50."));
  }
  target.appendChild(bodyEl);
}

function repSession(s) {
  const on = (B.selected || "") === s.file;
  const row = el("button", {
    class: "rep-session" + (on ? " on" : ""),
    onclick: () => renderReport({file: s.file}),
  },
    el("span", {class: "rep-session-title"}, s.title),
    el("span", {class: "rep-session-bottom"}, s.bottom));
  if (s.warning)
    row.appendChild(el("span", {class: "rep-session-warn"}, s.warning));
  return row;
}

/* ------------------------------------------------------------------- Mitte */

function reportRenderMiddle() {
  const target = $("rep-middle");
  target.replaceChildren();
  const b = B.brief;
  if (B.sessions?.length) {
    for (const [cls, title, fill] of [["ux-trends", "Verlauf, Vergleich & Marktziele", studioTrends],
                                      ["ux-versions", "Versionen vergleichen", studioVersions]]) {
      const panel=el("details",{class:"ux-options "+cls},el("summary",{},title));
      panel.ontoggle=()=>{if(panel.open && panel.childElementCount===1) fill(panel);};
      target.append(panel);
    }
  }
  if (!b || !b.sessions) {
    target.appendChild(emptyState("Noch nichts auszuwerten",
      "Der Bericht zeigt, wo Läufe hängen, wie lange sie warten und was sie finden. Dafür " +
        "braucht es das Session-Log.",
      B.active ? null : el("button", {class: "btn primary", onclick: enableSessionLog},
                           "Session-Log einschalten"),
      el("button", {class: "btn", onclick: () => setView("run", true)},
         icon("play"), "Zum Live-Run")));
    return;
  }

  target.appendChild(el("div", {class: "tools-metrics"},
    toolsMetric(repDuration(b.duration), "Laufzeit", "neutral"),
    toolsMetric(repNumber(b.clicks), "Klicks", "neutral"),
    toolsMetric(repNumber(b.items_total), "Items", "neutral"),
    toolsMetric(repNumber(b.timeouts_total), "Timeouts",
      b.timeouts_total ? "hint" : "neutral"),
    toolsMetric(repNumber(b.verify_miss_total), "ohne Wirkung",
      b.verify_miss_total ? "error" : "neutral")));

  // DIE Frage, fuer die es den Reiter gibt — deshalb steht sie oben und nicht
  // zwischen den Item-Zahlen.
  if (b.timeouts.length) {
    target.appendChild(repList("TIMEOUTS — WO DIE SEQUENZ HÄNGT",
      "Hier kam eine Farbe nicht rechtzeitig. Den obersten Block zuerst reparieren.", "report-timeouts",
      // Welcher Block das ist, sagt `targets` (gegen die offene Sequenz
      // aufgeloest) — die Rangzeile oeffnet ihn, statt ihn nur zu nennen.
      b.timeouts.map(([name, n]) => ({name: name, value: n, kind: "warn",
                                      target: (B.targets || {})[name]}))));
  } else {
    target.appendChild(el("div", {class: "tools-success"}, toolsIcon("ok"),
      el("div", {}, el("b", {}, "Keine Timeouts"),
        el("span", {}, "Jede Farb-Bedingung ist aufgegangen."))));
  }

  target.appendChild(repWaitSplit(b.waits, b.sessions));
  if (b.color_waits && b.color_waits.length) {
    target.appendChild(repWaitList("AUF FARBE GEWARTET — NACH BLOCK",
      "Summe je Block, längste zuerst. Timeouts zählen mit.", "report-color-waits", b.color_waits, "color-wait"));
  }
  if (b.planned_waits && b.planned_waits.length) {
    target.appendChild(repWaitList("GEPLANTE WARTEZEIT — NACH BLOCK",
      "Eingestellte Wartezeiten zusammen. Kürzer einstellen macht den Lauf schneller.", "report-planned-waits", b.planned_waits, "planned-wait"));
  }

  if (b.verify_miss.length) {
    target.appendChild(repList("NACHPRÜFUNG — KLICKS OHNE WIRKUNG",
      "Oft ohne Wirkung? Dann sitzt die Stelle falsch oder das Spiel braucht länger („Wirkung " +
        "abwarten“).", "report-verify",
      b.verify_miss.map(([name, n, good]) => ({
        name: name, value: n, kind: "error",
        extra: "bestätigt " + good + "/" + (good + n),
      }))));
  }

  if (b.items.length) {
    target.appendChild(repList("GEFUNDENE ITEMS", "", "report-items",
      b.items.map(([name, n]) => ({name: name, value: n}))));
  }
  if (b.detected.length) {
    target.appendChild(repList("ERKANNT (BOSS/ICON)", "", "report-detected",
      b.detected.map(([name, n]) => ({name: name, value: n}))));
  }
  if (b.disturbances.length) {
    target.appendChild(repList("UNTERBRECHUNGEN",
      "Das Spielfenster war nicht vorn, oder eine Humanize-Pause lief.", "report-disturbances",
      b.disturbances.map(([name, n]) => ({name: name, value: n}))));
  }

  for (const [file, error] of b.unreadable) {
    target.appendChild(el("p", {class: "hint warning"},
      file + ": nicht lesbar (" + error + ")"));
  }
  if (b.unknown.length) {
    // Dieselbe Meldung wie in der Konsole: eine neue Ereignisart soll auffallen,
    // nicht stillschweigend fehlen.
    target.appendChild(el("p", {class: "hint"},
      "Nicht ausgewertete Ereignisarten: " + b.unknown.join(", ")));
  }
}

/* ------------------------------------------------------------------- rechts */

function reportRenderRight() {
  const target = $("rep-right");
  const head = el("div", {class: "section sticky"},
    heading("ERTRAG",
      "Gefundene Items mal Marktwert aus der Marktanalyse.", "report-yield"));
  target.replaceChildren(head);

  const bodyEl = el("div", {class: "section growing"});
  const e = B.yield_value;
  if (!e) {
    bodyEl.appendChild(el("p", {class: "hint"},
      "Noch kein Ertrag. Nötig: Analyse im Reiter „Markt“ und ein Lauf mit Item-Scan."));
    // Der Pfad ist voreingestellt — fehlt die Bewertung, fehlt meist der Lauf
    // der Analyse, nicht ein Eintrag. Unter dem Feld steht, was dahinter liegt.
    bodyEl.appendChild(el("button", {class: "btn wide",
      title: "Zeigt Pfad und Stand der Marktwert-Datei („scan_market_value_file“)",
      onclick: () => goTo({view: "settings", key: "scan_market_value_file"})},
      "Marktwert-Datei prüfen", icon("arrow")));
    target.appendChild(bodyEl);
    return;
  }
  if (!e.readable) {
    bodyEl.appendChild(el("p", {class: "hint warning"},
      "Marktwert-Datei nicht lesbar: " + e.file));
    target.appendChild(bodyEl);
    return;
  }

  // Ab zehn Millionen gekürzt: in der schmalen Spalte lief die Zahl aus der Kachel.
  const gold = (n, label) => {
    const tile = toolsMetric(n === null ? "—" : n < 1e7 ? repNumber(n) : repNumber(n / 1e6, 1) + " Mio.",
                             label, "neutral");
    if (n !== null) tile.title = repNumber(n) + " " + label;
    return tile;
  };
  bodyEl.appendChild(el("div", {class: "tools-metrics"},
    gold(e.gold, "Gold gesamt"), gold(e.per_hour, "Gold/h")));
  // **Obergrenze, keine Abrechnung.** `item_found` heisst „erkannt", nicht
  // „eingesammelt und verkauft". Das steht hier und nicht im ⓘ: wer die Zahl
  // liest, muss es lesen, ohne danach zu fragen.
  bodyEl.appendChild(el("p", {class: "hint warning"},
    "Obergrenze: zählt erkannte Items, nicht verkaufte."));

  const highest = e.rows.reduce((m, z) => Math.max(m, z[3]), 0) || 1;
  const listEl = el("div", {class: "share-card"});
  for (const [name, count, value, totalSum] of e.rows) {
    listEl.appendChild(repRank(name, repNumber(totalSum), totalSum / highest,
      count + "× à " + repNumber(value)));
  }
  bodyEl.appendChild(listEl);

  if (e.without_value.length) {
    bodyEl.appendChild(el("p", {class: "hint"},
      countText(e.without_value.length, "Item", "Items") + " ohne Marktwert: "
      + e.without_value.map(([name, n]) => name + " (" + n + "×)").join(", ")));
  }
  target.appendChild(bodyEl);
}

/* ------------------------------------------------------------- Ansicht: Markt
 *
 * Zusammenfassung und Verlauf der Marktanalyse (`market_analysis/`), und ihr
 * Start. Eigener Zustand neben `S`, wie Bericht und Teilen: der Reiter liest
 * `zusammenfassung.json`, nicht die geoeffnete Sequenz. Gerechnet wird nichts —
 * die Zahlen sind die der Blaetter „Zusammenfassung“ und „Verlauf“; welches Item
 * der Verlauf zeigt, entscheidet die Bruecke (`market_data({item})`).
 *
 * Gebaut aus denselben Bausteinen wie der Bericht (`tools-metrics`,
 * `share-card`, `rep-rank`); eigen ist nur die Zeile mit drei Balken je Item. */

// Die Brücke rechnet je Marktstand und Dauer. Suche und Filter bleiben lokal.
/* Die lange Dauer zuerst: wer farmt, farmt einen Tag. Über eine Stunde gewann, was genau
 * einmal geht (29.12.2026: 18,5 Mio. Gold/h mit fast allem Erz, das im Angebot lag). */
const FARM_HOURS = [48,24,12,8,4,1];
const farm = {hours:24, mode:"instant", filters:{}, stars:{}, account:{}, days:30, metric:"gold", request:0, busy:false, body:null};
const MKT_MAX_LEVEL = 120;      // höchstes Skill-Level im Spiel (Stand 27.12.2026)
let farmWrites = Promise.resolve();
function marketSave() {
  // Überholende Schreibvorgänge bei schnellen Eingaben vermeiden.
  farmWrites = farmWrites.then(async () => {
    const {stars,account,filters} = farm;
    const saved = await ask("market_preferences", {stars,account,filters});
    if (saved?.error) setStatus({kind:"err",text:saved.error});
  });
}
function marketTitle(name) {
  return String(name || "").replace(/_/g, " ").replace(/(^|\s)\S/g, x => x.toUpperCase());
}
function farmSelect(label, choices, value, change) {
  return el("label", {}, label, el("select", {"aria-label":label, onchange:e => change(e.target.value)},
    choices.map(([k,text]) => el("option", {value:k, selected:String(k) === String(value ?? "")}, text))));
}
function farmNumber(label, value, max, change, min=0) {
  return el("label", {}, label, el("input", {type:"number", min, max, value, "aria-label":label,
    onchange:e => {
      if (!e.target.reportValidity()) { e.target.value = value; return; }
      value = e.target.value;      // das Feld kann stehen bleiben: zurück geht es zur letzten gültigen Zahl
      change(value === "" ? "" : Number(value));
    }}));
}
function farmCheck(text, checked, change) {
  return el("label", {class:"farm-check"}, el("input", {type:"checkbox", checked:!!checked,
    onchange:e => change?.(e.target.checked)}), text);
}
function farmAccount() {
  const box = el("details", {class:"farm-fields", open:farm.accountOpen,
    ontoggle:e => { if (e.target.isConnected) farm.accountOpen = e.target.open; }},
    el("summary", {}, "Kontoboni" + (Object.keys(farm.account).length ? " · angepasst" : "")),
    el("span", {class:"hint"}, "Gilt ab dem nächsten Start im Studio. Leere Felder übernehmen die Konfiguration."));
  function set(key, v) {
    if (v === "") delete farm.account[key];
    else farm.account[key] = v;
    marketSave();
    box.firstChild.textContent = "Kontoboni" + (Object.keys(farm.account).length ? " · angepasst" : "");
  }
  for (const [k,label] of Object.entries({EQUIPMENT_BASE_BOOST:"Ausrüstung", EQUIPPED_TOOL_BONUS:"Werkzeug",
    CLAN_GATHERERS_SPEED_BOOST:"Sammler", GLOVES_DOUBLE_CHANCE:"Doppelte Beute",
    XP_BOOST_TOTAL:"XP-Bonus", AUTO_COOK_CHANCE:"Auto-Kochen"}))
    box.append(farmNumber(label + " (%)", farm.account[k] ?? "", 100, v => set(k,v)));
  for (const [k,label] of Object.entries({SEED_STORAGE_ACTIVE:"Samenlager", ORE_STORAGE_ACTIVE:"Erzlager",
    SMELTING_MAGIC_ACTIVE:"Schmelzmagie", FARMING_TRICKERY_ACTIVE:"Farming Trickery",
    DAILY_BOOST_ACTIVE:"Tagesbonus", OFFER_THEY_CANT_REFUSE_ACTIVE:"NPC-Clanbonus",
    POTION_OF_NEGOTIATION_ACTIVE:"Verhandlungstrank", TRICKERY_GOLD_IN_GOLD_H:"Goldtrank"}))
    box.append(farmSelect(label, [["","Standard"],["true","An"],["false","Aus"]], farm.account[k],
      v => set(k, v === "" ? "" : v === "true")));
  box.append(el("button", {class:"btn wide", onclick:() => {
    farm.account = {}; marketSave(); marketRenderLeft();
  }}, "Kontoboni zurücksetzen"));
  return box;
}
function farmActive() { return M.planning && marketTopic === "plan"; }
function farmRefresh() {
  marketRenderMiddle();
  marketRenderRight();
}
function farmFilters() {
  const f = farm.filters;
  const set = (key, v) => { f[key] = v; marketSave(); $("mkt-middle").scrollTop = 0; farmRefresh(); };
  const skills = [...new Set((farm.result?.rows || []).map(r => r.skill).concat(f.skill || []))].sort();
  return el("div", {class:"section farm-fields"},
    el("b", {}, "Produkte filtern"),
    el("input", {type:"search", placeholder:"Item suchen …", "aria-label":"Item suchen",
      value:f.search || "", oninput:e => set("search", e.target.value)}),
    farmCheck("Nur Favoriten", f.only, v => set("only",v)),
    farmSelect("Skill", [["","Alle"], ...skills.map(k => [k,k])], f.skill, v => set("skill",v)),
    farmNumber("Max. Level", f.level ?? "", MKT_MAX_LEVEL, v => set("level",v)),
    farmSelect("Herstellung", [["","Nur selbst"],["buy","Mit Zukauf"],["any","Alle Wege"]], f.route, v => set("route",v)),
    farmSelect("Verkauf", [["","Alle"],["NPC","Nur NPC"],["player","Mit Spielern"]], f.sale, v => set("sale",v)),
    farmSelect("Absatzrisiko", [["","Alle"],["low","Gering"],["high","Erhöht"]], f.risk, v => set("risk",v)),
    farmSelect("Preisgrundlage", [["","Alle"],["real","Gemessen / NPC"],["est","Geschätzt"]], f.source, v => set("source",v)),
    farmNumber("Min. Gold/h", f.gold ?? "", 1e12, v => set("gold",v), -1e12),
    farmNumber("Max. Schritte", f.steps ?? "", 1000, v => set("steps",v), 1),
    el("button", {class:"btn wide", onclick:() => {
      farm.filters = {}; marketSave(); marketRenderLeft(); farmRefresh();
    }}, "Filter zurücksetzen"));
}
/** Der Handel eines Tages trägt über 48 h zweimal, unter einem Tag bleibt es einer. */
function farmDays() { return Math.max(1, (farm.result?.hours || 24) / 24); }
/** Die eigene Menge gegen das, was sie aufnimmt: sofort verkauft wird an die offenen
 * Gebote, erst mit Geduld zählt der Tageshandel. Gegen den Tageshandel stand beim
 * Sofortverkauf „1.587 %“, obwohl die Gebote das Fünffache abnahmen. */
function farmAbsorb(r) {
  const daily = r.channel === "Angebot", base = daily ? r.volume : r.demand;
  const share = base ? r.units / base / (daily ? farmDays() : 1) : 0;
  return {daily, base, text: !base ? "" : share < .01 ? "< 1 %" : share <= 1 ? repNumber(share * 100) + " %"
    : repNumber(share, 1) + "×"};
}
function farmVolumeLine(r) {
  const {daily, base, text} = farmAbsorb(r);
  if (r.channel === "NPC") return "NPC kauft unbegrenzt";
  if (!base) return daily ? "Kein Handel bekannt" : "Keine Gebote";
  return (daily ? "Handel " + mktShort(base) + "/Tag" : "Gesucht " + mktShort(base)) + " · du " + text;
}
/* Vier Mengen auf einer Skala. Als blosse Zahl stand das Tagesvolumen ganz unten bei den
 * Preisen und sagte nicht, ob die eigene Menge dagegen viel ist (Wunsch vom 27.12.2026). */
function farmVolume(r) {
  const rows = [["Deine Menge in " + farm.result.hours + " h", r.units, true], ["Gehandelt am Tag", r.volume],
    ["Kaufgebote jetzt", r.demand], ["Angebote jetzt", r.supply]];
  const {daily, text} = farmAbsorb(r), npc = r.channel === "NPC";
  const most = Math.max(1, ...rows.map((z) => z[1]));
  return el("div", {class: "farm-part farm-volume"},
    el("h4", {class: "farm-pair"}, "Marktvolumen", el("b", {}, npc || !text ? "" : text + (daily ? " des Handels" : " der Gebote"))),
    npc ? el("small", {}, "Der NPC kauft unbegrenzt, hier zählt der Markt nicht.")
      : !daily && r.volume && r.units > r.volume * farmDays() && !farmRisk(r)
        ? el("small", {}, "Die Gebote reichen jetzt. Am Tag wird aber weniger gehandelt, als du herstellst.") : null,
    ...rows.map(([label, n, own]) => el("div", {class: own ? "own" : ""},
      el("span", {class: "farm-pair"}, label, el("b", {}, n ? repNumber(n < 1 ? 1 : Math.floor(n)) : "—")),
      el("span", {class: "farm-track"}, el("i", {style: "width:" + n / most * 100 + "%"})))));
}
function farmRisk(r) { return r.estimate || r.coverage < .999999 || farmScarce(r) || !!r.high; }
/** Wer den halben Vorrat einer Zutat leerkauft, kann das nicht gleich noch einmal. */
function farmScarce(r) { return !!r.scarce && r.scarce[1] >= .5; }
/** Was dieser Weg voraussetzt: das Geld beim Zukauf, sonst wie sicher der Ertrag ist. */
function farmBasis(r) {
  if (r.buy.length) return "Einsatz " + mktShort(r.cost) + " g · " + repNumber(Math.max(1, r.scarce[1] * 100))
    + " % vom Angebot";
  const u = r.usual;
  return u ? "Meist " + mktGold(u.low) + " bis " + mktGold(u.high) + " g · " + farmTrend(u.trend) : "";
}
/** Letzte sieben Handelstage gegen die davor. Unter 5 % ist es das übliche Auf und Ab. */
function farmTrend(trend) {
  return Math.abs(trend) < .05 ? "stabil" : (trend > 0 ? "steigt " : "fällt ") + repNumber(Math.abs(trend) * 100) + " %";
}
function farmRoute(r) { return r.buy.length ? "mit Zukauf" : "selbst gefarmt"; }
function farmWarning(r) {
  if (farmScarce(r)) return "Nur einmal möglich";
  if (r.high) return "Preis gerade hoch";
  if (r.channel === "Angebot") return "Angebot · geschätzt";
  if (r.channel === "NPC") return r.estimate ? "Kosten geschätzt" : "NPC · sicher";
  if (r.coverage < .999999) return Math.floor(r.coverage*100) + "% Gebote" + (r.npc ? " + NPC" : " · Rest offen");
  return r.estimate ? "Schätzung" : "Gebote reichen";
}
function farmVisible() {
  const f = farm.filters, seen = new Set();
  return farm.result.rows.filter(r => {
    if (seen.has(r.id) || (f.only && !farm.stars[r.id]) || (f.skill && f.skill !== r.skill)
        || (f.search && !marketTitle(r.name).toLowerCase().includes(marketTitle(f.search).trim().toLowerCase()))
        || (f.route !== "any" && (f.route === "buy") !== !!r.buy.length)
        || (f.sale && (f.sale === "NPC") !== (r.channel === "NPC"))
        || (f.risk && (f.risk === "high") !== farmRisk(r))
        || (f.source && (f.source === "est") !== r.estimate)
        || (f.level != null && f.level !== "" && r.level > f.level)
        || (f.gold != null && f.gold !== "" && r.gold < f.gold)
        || (f.steps && r.steps.length > f.steps)) return false;
    seen.add(r.id);
    return true;
  });
}
/** Rechnet neu; bis dahin bleibt das alte Ergebnis stehen (s. `ritualFarmLoad`). Es trägt
 * seine eigene Dauer und Verkaufsart, sonst stünden alte Zahlen unter der neuen Stundenzahl. */
async function farmLoad() {
  farm.request++;
  if (farm.busy) return;
  farm.busy = true;
  let seq;
  do {
    seq = farm.request;
    const {hours, mode} = farm;
    const answer = await ask("market_query", {action:"rank", hours, mode});
    farm.result = {...(answer || {error:"Keine Antwort vom Planer."}), hours, mode};
  } while (seq !== farm.request);
  farm.busy = false;
  if (view !== "market" || !M.planning || !(farmActive() || marketTopic === "history")) return;
  const memo = rememberFocus();
  marketRenderLeft();
  restoreFocus(memo);
  if (farmActive() && farm.body?.isConnected) { farmFill(); marketRenderRight(); }
  else farmRefresh();
}
// Erwartungswerte auch bei kleinen Mengen und mehr als 100 Stück ablesbar halten.
/* Ab 100 ohne Nachkommastellen: „222,222 Stück“ las sich wie eine Tausenderzahl.
 * Beim Einkauf wird aufgerundet, sonst fehlt am Ende ein Stück. */
function farmAmount(q, buying) {
  return (q < 100 ? q : buying ? Math.ceil(q - 1e-6) : Math.floor(q + 1e-6)).toLocaleString("de-DE",
    q < 1 ? {maximumSignificantDigits:3} : {maximumFractionDigits:2}) + " Stück";
}
function farmRender(target) {
  const update = (k,v) => { farm[k] = v; farmLoad(); farmRefresh(); };
  const hours = () => segment(FARM_HOURS.map(value => ({value, text:value + " h"})), farm.hours, h => update("hours",h));
  let buttons = hours();
  // Beim Zählen im Feld bleibt das Feld selbst stehen, nur die Knöpfe daneben ziehen nach.
  const count = h => {
    farm.hours = h || 24;
    farmLoad();
    const next = hours();
    buttons.replaceWith(next);
    buttons = next;
    farmFill();
  };
  farm.body = el("div", {class:"farm-body"});
  target.append(el("div", {class:"farm-controls"}, buttons,
    farmNumber("Stunden", farm.hours, FARM_HOURS[0], count, 1),
    segment([{value:"instant",text:"Sofort"},{value:"patience",text:"Mit Geduld"},{value:"npc",text:"NPC"}],
      farm.mode, v => update("mode",v))), farm.body);
  farmFill();
}
/** Das Ergebnis in seinen stehenden Behälter setzen; die Bedienung darüber bleibt unberührt. */
function farmFill() {
  const target = farm.body;
  target.ariaBusy = String(farm.busy);
  target.replaceChildren();
  farm.selected = null;
  if (!farm.result?.rows) {
    target.append(el("p", {role:"status"}, farm.result?.error || "Produktionswege werden berechnet …"));
    return;
  }
  const rows = farmVisible(), best = rows[0];
  if (!best) {
    target.append(el("p", {role:"status"}, "Keine passenden Produkte. Ändere die Filter oder die Verkaufsart."));
    return;
  }
  farm.selected = rows.find(r => r.id === farm.id) || best;
  // Der Planer rechnet Zukauf mit, die Rangliste der Läufe links nicht: ohne das Wort
  // daneben standen zwei verschiedene „beste“ auf derselben Seite.
  target.append(el("div", {class:"mkt-tiles"},
    mktTile("Beste Farm · Gold/h", mktGold(best.gold), marketTitle(best.name) + " · " + farmRoute(best)),
    mktTile("Gewinn in " + farm.result.hours + " h", mktGold(best.total) + " g", farmAmount(best.units)),
    mktTile("Absatzrisiko", farmRisk(best) ? "Erhöht" : "Gering", farmWarning(best))));
  if (farm.result.limited.length) target.append(el("p", {class:"hint warning"},
    "Nur die ersten 4.096 Wege geprüft für " + farm.result.limited.map(marketTitle).join(", ")));
  target.append(el("p", {class:"hint"}, rows.length + (rows.length === 1 ? " Produkt" : " Produkte") + " · " +
    (farm.result.mode === "patience" ? "Angebotspreis geschätzt, Verkauf nicht garantiert." :
    (rows.some(r => r.usual) ? "Gebote zählen höchstens zum üblichen Preis. " : "") + "Unverkauftes zählt mit 0 g.")));
  const list = el("div", {class:"farm-list"});
  const scale = Math.max(1, best.gold);
  for (const r of rows) {
    const title = marketTitle(r.name);
    list.append(el("div", {class:"farm-entry" + (farm.selected === r ? " selected" : "")},
      el("button", {class:"farm-star", "aria-label":"Favorit " + title, "aria-pressed":String(!!farm.stars[r.id]),
        onclick:() => { farm.stars[r.id] = !farm.stars[r.id]; marketSave(); farmRefresh(); }},
        icon("star", 18)),
      el("button", {class:"farm-item", onclick:() => {
        farm.id = r.id; farm.selected = r; $("mkt-right").scrollTop = 0;
        list.querySelector(".selected")?.classList.remove("selected");
        entry.classList.add("selected"); marketRenderRight();
      }}, el("span", {}, el("b", {}, title), el("small", {}, r.skill + " · Level " + r.level +
        " · " + (r.buy.length ? farmRoute(r) : countText(r.steps.length, "Arbeitsgang", "Arbeitsgänge")))),
      el("span", {class:"farm-middle"},
        el("span", {class:"farm-track"}, el("i", {style:"width:" + Math.max(0,r.gold/scale*100) + "%"})),
        el("small", {title:"Wie viel Käufer gerade suchen (mit Geduld: was am Tag gehandelt wird), und deine Menge davon"},
          farmVolumeLine(r)), farmBasis(r) ? el("small", {}, farmBasis(r)) : null),
      el("span", {class:"farm-value"}, el("b", {}, mktGold(r.gold) + " Gold/h"),
        el("small", {class:farmRisk(r) ? "risky" : "safe"}, farmWarning(r))))));
    const entry = list.lastChild;
  }
  target.append(list);
}
function farmDetail(target) {
  const r = farm.selected;
  target.replaceChildren();
  if (!r) return;
  const line = (key,value) => el("div", {class:"farm-pair"}, key, el("b", {}, value));
  // Kaufen und selbst machen standen ohne Trennung unter "Herstellung"; was davon zu
  // kaufen ist, war nur zu erraten (Rückfrage vom 25.12.2026).
  const block = (title,sum,rows,none) => el("div", {class:"farm-part"},
    el("h4", {class:"farm-pair"}, title, el("b", {}, sum)),
    ...(rows.length ? rows : [el("small", {}, none)]));
  const part = (name,note,value) => el("div", {class:"farm-pair"},
    el("span", {}, name, el("small", {}, note)), el("b", {}, value));
  const buying = r.buy.map(([n,q,g,top]) => part(marketTitle(n), farmAmount(q, true) + " · bis " + mktGold(top) + " g", mktGold(g) + " g"));
  const fee = r.cost - r.buy.reduce((sum,z) => sum + z[2], 0);
  if (fee >= 1) buying.push(part("Gold", "verlangt das Rezept", mktGold(fee) + " g"));
  const card = el("div", {class:"section farm-detail"},
    el("h3", {}, marketTitle(r.name)), el("b", {}, mktGold(r.total) + " g in " + farm.result.hours + " h"),
    block("Das kaufst du", buying.length ? mktGold(r.cost) + " g" : "", buying, "Nichts, du machst alles selbst."),
    block("Das machst du selbst", "", r.steps.map(([s,n,l,q],i) =>
      part((i+1) + ". " + marketTitle(n), s + " · Level " + l, farmAmount(q)))),
    r.usual ? block("Preis über 30 Tage", farmTrend(r.usual.trend), [line("Üblich", mktGold(r.usual.price) + " g"),
      line("Meist", mktGold(r.usual.low) + " bis " + mktGold(r.usual.high) + " g"),
      line("Höchstgebot heute", mktGold(r.bid) + " g"),
      r.today - r.gold >= 1 ? line("Zu heutigen Geboten", mktGold(r.today) + " g/h") : null]) : null,
    farmVolume(r),
    el("h4", {}, "Verkauf und Preise"),
    line("Produktion", farmAmount(r.units)), line("XP/h gesamt", repNumber(r.xp)),
    line("Nebenprodukte", mktGold(r.side) + " g"),
    line("Verkauf", r.channel), line("Stückpreis ab Start", mktGold(r.price) + " g"),
    line("NPC", r.npc ? mktGold(r.npc) + " g" : "—"), line("Höchstgebot", r.bid ? mktGold(r.bid) + " g" : "—"),
    line("Angebot", r.ask ? mktGold(r.ask) + " g" : "—"),
    line("Ø 30 Tage", r.month ? mktGold(r.month) + " g" : "—"),
    el("span", {class:r.estimate ? "risky" : "hint"}, r.estimate ? "Schätzung" : "Orderbuch / NPC"),
    el("h4", {}, "Boni je Stunde"),
    line(farm.result.potion ? "Goldtrank inklusive" : "Goldtrank optional", mktGold(r.potion) + " g"),
    el("small", {}, "Vergleich aus dem ursprünglichen Analyseweg"),
    line("Ohne Ausrüstung", mktGold(r.bonuses.standard)), line("Werkzeug", mktPlus(r.bonuses.tools)),
    line("Lager", mktPlus(r.bonuses.storage)),
    el("button", {class:"btn", onclick:() => {farm.first = r.id; marketSwitch("history");}}, "Verlauf vergleichen"));
  target.append(card);
}

function marketSwitch(key) {
  marketTopic = key;
  $("mkt-middle").scrollTop = $("mkt-right").scrollTop = 0;
  marketRenderLeft();
  farmRefresh();
}
function farmAge(stamp) {
  const minutes = Math.floor((Date.now() - Date.parse(stamp.replace(" ", "T"))) / 60000);
  if (!Number.isFinite(minutes) || minutes < 0) return stamp;
  return "Preise · " + (minutes < 60 ? minutes + " min" : minutes < 1440 ?
    Math.floor(minutes / 60) + " h" : Math.floor(minutes / 1440) + (minutes < 2880 ? " Tag" : " Tage")) + " alt";
}
async function farmHistory(target) {
  const choices = (farm.result?.items || []).map(([id,n]) => [id,marketTitle(n)])
    .sort((a,b) => a[1].localeCompare(b[1]));
  const valid = id => choices.some(c => c[0] === id);
  if (!valid(farm.first)) farm.first = farm.selected?.id ?? choices[0]?.[0];
  if (!valid(farm.second) || farm.second === farm.first) farm.second = "";
  const metrics = [["gold","Gold/h"],["bid","Kaufgebot"],["ask","Verkaufspreis"],["demand","Gebotsmenge"],
    ["supply","Angebotsmenge"],["cost","Kosten/h"],["place","Rang"]];
  const choose = k => v => { farm[k] = v === "" ? "" : +v; farmRefresh(); };
  const plot = el("div", {class:"share-card farm-plot"}, "Lade Verlauf …");
  target.append(el("div", {class:"farm-controls"},
    farmSelect("Produkt", choices, farm.first, choose("first")),
    farmSelect("Vergleich", [["","Keiner"], ...choices.filter(c => c[0] !== farm.first)], farm.second, choose("second")),
    farmSelect("Messwert", metrics, farm.metric, v => {farm.metric = v; marketRenderMiddle();}),
    segment([7,30,90,365].map(value => ({value,text:value + " T"})),farm.days,choose("days"))), plot);
  if (!choices.length) { plot.textContent = farm.result?.error || "Noch keine Produkte."; return; }
  const ids = [farm.first, farm.second].filter(i => i !== "");
  const data = await ask("market_query", {action:"history", ids, days:farm.days});
  if (!plot.isConnected) return;
  const points = (data?.points || []).filter(p => Number.isFinite(p[farm.metric]));
  if (!points.length) {
    plot.textContent = data?.error || "Keine Messwerte für diese Auswahl. Zeitraum oder Messwert ändern.";
    return;
  }
  const vals = points.map(p => p[farm.metric]), low = Math.min(...vals), high = Math.max(...vals);
  const start = Date.parse(points[0].date), end = Date.parse(points.at(-1).date);
  const svg = (tag,attrs,parent) => {
    const node = document.createElementNS("http://www.w3.org/2000/svg",tag);
    for (const [k,v] of Object.entries(attrs)) node.setAttribute(k,v);
    parent.append(node);
    return node;
  };
  const tip = el("p", {role:"status"}, "Messpunkt für Tageswert auswählen.");
  plot.replaceChildren();
  const chart = svg("svg",{viewBox:"0 0 640 250",role:"group","aria-label":"Tageswerte"},plot);
  for (const i of [0,.5,1]) {
    const y = 20 + 200*i;
    svg("line",{x1:86,x2:626,y1:y,y2:y,stroke:"var(--line)"},chart);
    svg("text",{x:0,y:y+4},chart).textContent = mktGold(low + (high-low)*(farm.metric === "place" ? i : 1-i));
  }
  for (const [index,id] of ids.entries()) {
    const color = index ? "#e29837" : "var(--accent)";
    const name = choices.find(c => c[0] === id)[1];
    const series = points.filter(p => p.id === id);
    plot.append(el("b",{style:"color:" + color}, name + " · " + series.length + " Tage"));
    const coords = series.map(p => {
      const x = start === end ? 356 : 86 + (Date.parse(p.date)-start)/(end-start)*540;
      const ratio = high === low ? .5 : (p[farm.metric]-low)/(high-low);
      return [x,20+200*(farm.metric === "place" ? ratio : 1-ratio)];
    });
    svg("polyline",{points:coords.join(" "),stroke:color,"stroke-width":2,fill:"none"},chart);
    coords.forEach(([cx,cy],i) => {
      const p = series[i], text = name + " · " + repDay(p.date) + " · " + mktGold(p[farm.metric]);
      const dot = svg("circle",{cx,cy,r:4,tabindex:0,fill:color,"aria-label":text},chart);
      dot.onfocus = dot.onmouseenter = dot.onclick = () => { tip.textContent = text; };
    });
  }
  const pointsInChart=[...chart.querySelectorAll("circle")];
  pointsInChart.forEach((d,i)=>studioDataPoint(pointsInChart,i));
  // Je ein eigenes Element: zwei Texte nebeneinander sind im Flex-Kasten EINER, und
  // dort stand „2026-12-032026-12-27“.
  plot.append(el("div",{class:"farm-pair"},...[points[0],points.at(-1)].map(p => el("span",{},repDay(p.date)))),tip,
    el("small",{},"Letzter Lauf je Tag oder Tagesmittel, mit den damaligen Boni und Preisen."));
}
function marketShopping(lines) {
  const box = el("div",{class:"share-card farm-detail"},el("b",{},"EINKAUFSLISTE"));
  const texts = lines.map(z => repNumber(z.pieces) + " Stück " + marketTitle(z.item) +
    " bis " + mktGold(z.up_to) + " g · " + mktGold(z.gold) + " g");
  const status = el("small",{role:"status"});
  const copy = async () => {
    const text = texts.join("\n");
    try { await navigator.clipboard.writeText(text); }
    catch {
      const input = el("textarea",{"aria-label":"Liste zum Kopieren"},text);
      box.append(input); input.select();
      if (!document.execCommand("copy")) {status.textContent = "Mit STRG+C kopieren."; return;}
      input.remove();
    }
    status.textContent = "Liste kopiert.";
  };
  box.append(...texts.map(t => farmCheck(t,false)),el("button",{class:"btn",onclick:copy},"Liste kopieren"),status);
  return box;
}
let M = null;
let marketTimer = 0;

async function renderMarket(data) {
  const answer = await ask("market_data", data === undefined ? null : data);
  if (!answer || view !== "market") return;
  marketPaint(answer);
}

function marketPaint(answer) {
  if (!farm.initialized) {
    Object.assign(farm, answer.preferences || {});
    // Das Feld liess früher mehr zu; so ein gespeicherter Wert gilt als das Höchste.
    if (farm.filters.level > MKT_MAX_LEVEL) farm.filters.level = MKT_MAX_LEVEL;
    farm.initialized = true;
  }
  const reload = answer.planning && (!M?.planning || M.created !== answer.created ||
    (M.run?.running && !answer.run?.running));
  M = answer;
  if (reload) farmLoad();
  const memo = rememberFocus();
  marketRenderLeft();
  marketRenderMiddle();
  marketRenderRight();
  restoreFocus(memo);
  // Nachfragen nur, solange die Analyse laeuft: sie schreibt ihr Protokoll
  // weiter, und am Ende die Datei, die dieser Reiter zeigt.
  clearTimeout(marketTimer);
  if (M.run && M.run.running)
    marketTimer = setTimeout(() => { if (view === "market") renderMarket(); }, 2000);
}

async function marketStart() {
  marketLogScroll = null;
  const answer = await ask("market_run", {account:farm.account});
  if (!answer) return;
  if (answer.message)
    setStatus({text: answer.message, kind: answer.run && answer.run.running ? "ok" : "err"});
  if (view === "market") marketPaint(answer);
}

/** Gold je Stunde, gerundet mit Tausenderpunkten; leer bleibt „—“. */
function mktGold(n) {
  return n === null || n === undefined ? "—" : repNumber(n);
}

/** Der Trank-Bonus mit Vorzeichen — ohne Wert (Lauf von davor) nur „—“. */
function mktPlus(n) {
  return n === null || n === undefined ? "—" : "+" + repNumber(n);
}

/** Die letzten Zeilen der Analyse. Die Spalte wird alle zwei Sekunden neu
 * gebaut, und eine neue Box stand oben, bei den ältesten Zeilen: das Log
 * sprang bei jedem Nachladen hoch. Sie klebt deshalb unten, ausser man hat
 * selbst hochgescrollt — dann bleibt sie, wo man war. */
let marketLogScroll = null;   // null: unten kleben, sonst gemerkter Abstand von oben

function marketLog(lines) {
  const old = document.querySelector("#mkt-left .mkt-log");
  if (old) marketLogScroll =
    old.scrollTop + old.clientHeight >= old.scrollHeight - 4 ? null : old.scrollTop;
  const box = el("pre", {class: "mkt-log mono"}, lines.join("\n"));
  requestAnimationFrame(() => {
    box.scrollTop = marketLogScroll === null ? box.scrollHeight : marketLogScroll;
  });
  return box;
}

function marketRenderLeft() {
  const target = $("mkt-left");
  const run = M.run || {};
  const head = el("div", {class: "section sticky"},
    heading("ANALYSE",
      "Holt Preise und Rezepte aus dem Spiel und rechnet Gold/h je Item. Dauert einige Minuten.", "market-run"));
  head.appendChild(el("button", {
    class: "btn primary wide", disabled: !!run.running, onclick: marketStart,
    title: "Startet die Marktanalyse mit den konfigurierten Spielboni"},
    icon("play"), run.running ? "Läuft … " + repDuration(run.seconds) : "Analyse starten"));
  if (run.running) head.append(studioButton(run.cancelling?"Abbruch angefordert":"Analyse abbrechen",async()=>{
    const result=await ask("market_cancel");
    if (!result) return;
    setStatus({kind:result.error?"err":"ok",text:result.error||
      "Abbruch angefordert. Aktive Abrufe und ein begonnener Export dürfen fertig werden."});
    if (view==="market") renderMarket();
  },{disabled:run.cancelling}));
  target.replaceChildren(head);
  if (M.created && !M.selected_run)
    head.append(el("p",{class:"hint",title:M.created}, farmAge(M.created)));
  target.append(farmAccount());
  if (farmActive()) target.append(farmFilters());

  // Was der letzte Start ergeben hat. **Durchgelaufen ist grün und ohne
  // Ausgabe** — die Zeilen der Analyse braucht man nur, solange sie läuft
  // oder wenn sie abgebrochen ist; danach waren sie eine Wand aus ⚠/ℹ, unter
  // der „Fertig“ kaum zu sehen war.
  if (run.started && !run.running && run.ok) {
    head.appendChild(el("div", {class: "tools-success mkt-done"}, toolsIcon("ok"),
      el("div", {}, el("b", {}, "Analyse durchgelaufen"),
        el("span", {}, "nach " + repDuration(run.seconds) + " — die Mitte zeigt den neuen Lauf."),
        run.catalog ? el("span", {}, run.catalog) : null)));
  } else if (run.started && !run.running) {
    head.appendChild(el("p", {class: "hint warning"},
      "Abgebrochen nach " + repDuration(run.seconds) + " — die letzten Zeilen stehen darunter."));
  }
  if (run.hint) head.appendChild(el("p", {class: "hint warning"}, run.hint));
  // Der Stand steht als eigene Zeile: im Log rutscht er zwischen den
  // Wartemeldungen des API-Limits aus dem Bild.
  const p = run.running && run.progress;
  if (p) head.appendChild(el("div", {class: "mkt-progress"},
    el("div", {class: "mkt-progress-text"}, el("span", {}, p.what),
      el("b", {class: "mono"}, p.done + " / " + p.total)),
    bar(p.done, p.total)));
  if (run.tail && run.tail.length && (run.running || run.ok === false))
    head.appendChild(marketLog(run.tail));
  if (M.error) head.appendChild(el("p", {class: "hint warning"}, M.error));

  // Die Läufe zum Anklicken — derselbe Baustein wie die Sitzungen im Bericht.
  const bodyEl = el("div", {class: "section growing"},
    heading("LÄUFE",
      "Alle Läufe, neueste oben. Ein Klick zeigt das Ergebnis von damals.", "market-runs"));
  const runs = M.runs_list || [];
  bodyEl.appendChild(el("p", {class: "hint"},
    runs.length ? "Bestes Item, selbst gefarmt." : "Noch kein Lauf."));
  for (const r of runs) {
    const on = (M.selected_run || "") === r.id;
    bodyEl.appendChild(el("button", {
      class: "rep-session" + (on ? " on" : ""),
      onclick: () => renderMarket({run: r.id})},
      el("span", {class: "rep-session-title"},
        (r.id ? "" : "Letzter Lauf · ") + repBegin(r.stamp)),
      el("span", {class: "rep-session-bottom"},
        r.best ? "1. " + mktName(r.best) + " · " + mktGold(r.rank_gold) + mktSource(r)
               : countText(r.items, "Item", "Items"))));
  }
  target.appendChild(bodyEl);
}

/* Drei Stufen je Item: ohne Ausruestung (rot), mit Ausruestung (blau) und
 * was der Trank obendrauf bringt (gold, am Ende des blauen Balkens). Eine
 * Legende fuer alle Zeilen, statt die Bedeutung in jeder Zeile zu wiederholen. */
const MKT_PARTS = [
  ["standard", "Standard", "Ohne Ausrüstung: dieselbe Kette ohne Ausrüstung, die Zeit spart"],
  ["gear", "Ausrüstung", "Mit deiner Ausrüstung, ohne Trank"],
  ["tools", "Werkzeuge", "Guardian-Werkzeuge (Mallet, Lamp, Spoon) — fest ausgerüstet, im Rang"],
  ["storage", "Lager", "Seed und Material Storage — fest gebaut, im Rang"],
  ["potion", "Trank", "Zusätzliches Gold je Stunde mit Potion of Trickery"],
];

/* Die Legende schaltet Zuschläge weg (gewünscht am 03.12.2026): Ausrüstung,
 * Werkzeuge, Lager und Trank — aus heisst, ihr Stück fällt aus jedem Balken, er
 * wird kürzer. Der Standard ist der Sockel und immer da; sein Eintrag ist kein
 * Schalter. Reihenfolge und Achse bleiben, damit die Längen vergleichbar bleiben.
 * Gemerkt wie die übrige Ansicht. Zweimal anders gebaut und verworfen: Stücke,
 * die beim Ausschalten blau wurden, änderten den Balken nicht. */
const MKT_FIXED = "standard";
let marketHidden = new Set();

function mktShown(key) {
  return key === MKT_FIXED || !marketHidden.has(key);
}

function mktToggle(key) {
  if (marketHidden.has(key)) marketHidden.delete(key); else marketHidden.add(key);
  studioPref("legend", [...marketHidden]);
  marketRenderMiddle();
}

function mktLegend() {
  return el("div", {class: "mkt-legend"},
    ...MKT_PARTS.map(([key, label, what]) => key === MKT_FIXED
      ? el("span", {class: "mkt-legend-item fixed", title: what + "\nImmer da: der Sockel"},
           el("span", {class: "mkt-swatch mkt-" + key}), label)
      : el("button", {
        class: "mkt-legend-item" + (mktShown(key) ? "" : " off"), type: "button",
        "aria-pressed": mktShown(key) ? "true" : "false",
        title: what + "\nKlick: " + (mktShown(key) ? "ausblenden" : "einblenden"),
        onclick: () => mktToggle(key)},
        el("span", {class: "mkt-swatch mkt-" + key}), label)));
}

/** Der angezeigte Name: das Produkt (`magical_log`), wo das Rezept anders heisst
 *  (`magical`) — gefragt am 03.12.2026: „was ist magical?“. Adressiert wird
 *  weiter mit dem Rezeptnamen, an ihm hängt der Verlauf. */
function mktName(item) {
  return marketTitle((M.names && M.names[item]) || item);
}

function mktSource(z) {
  return z.source === "Papier" ? " · Schätzung" : "";
}

/** Eine Kachel: was, wie viel, welches Item. */
function mktTile(label, value, sub) {
  return el("div", {class: "mkt-tile"},
    el("span", {class: "mkt-tile-label"}, label),
    el("strong", {class: "mkt-tile-value mono"}, value),
    el("span", {class: "mkt-tile-sub"}, sub));
}

/** Eine runde Schrittweite für die Achse (1, 2, 2,5 oder 5 mal einer
 *  Zehnerpotenz), so dass etwa sechs Striche entstehen. */
function mktStep(highest) {
  const raw = Math.max(1, highest / 6);
  const power = Math.pow(10, Math.floor(Math.log10(raw)));
  return [1, 2, 2.5, 5, 10].map((f) => f * power).find((s) => s >= raw);
}

/** Gold kurz für die Achse: 250000 → „250k“. */
function mktShort(n) {
  return n >= 1e6 ? repNumber(n / 1e6, 1) + "M" : n >= 1e3 ? repNumber(n / 1e3) + "k" : repNumber(n);
}

/* Welcher Preis die Balken trägt: das Gebot (was man JETZT bekommt, die Zahl
 * des Rangs) oder einer der gehandelten Schnitte (was eine Stunde dazu
 * brächte — ein Was-wäre-wenn, nicht im Rang). Reiner Ansichtszustand. */
/* Kurz beschriftet (eine Zeile auch bei 960 px); was „Jetzt“ und „24 h“ heissen,
 * steht im Hinweis darunter und im ⓘ der Karte. 24 h steht hinten: es ist kein
 * Preis des Markts, sondern ein Test darauf (gewünscht am 03.12.2026).
 * [Schlüssel, Beschriftung, Gold/h-Feld, Stückpreis-Feld, Endung von tools_…/storage_…] */
const MKT_BASES = [
  ["now", "Jetzt", "gear", "bid", ""],
  ["day", "Ø Tag", "gold_day", "avg_day", "_day"],
  ["week", "Ø Woche", "gold_week", "avg_week", "_week"],
  ["month", "Ø Monat", "gold_month", "avg_month", "_month"],
  ["day24", "24 h", "gold_24h", "price_24h", "_24h"],
];
let marketBasis = "now";

function mktBasis() {
  return MKT_BASES.find((b) => b[0] === marketBasis) || MKT_BASES[0];
}

/** Gold/h einer Zeile zur gewählten Preisbasis — `null`, wenn es dafür keinen
 *  Schnitt gibt (Item nicht gemessen, NPC-Verkauf, Lauf von davor). */
function mktValue(z) {
  const v = z[mktBasis()[2]];
  return v === null || v === undefined ? null : v;
}

/** Werkzeug- oder Lager-Bonus zur gewählten Basis — die Analyse rechnet ihn zum
 *  selben Preis wie das Gold/h (die Planke zum Planken-Schnitt). Ein Lauf von
 *  davor kennt ihn nur zum Gebot. */
function mktPart(z, key) {
  const v = z[key + mktBasis()[4]];
  return v === null || v === undefined ? z[key] || 0 : v;
}

/** Der Stückpreis zur gewählten Basis, brutto: Gebot oder Schnitt — bei 24 h die
 *  Spanne, durch die ein Tag Produktion das Buch hinunterläuft (gewünscht am
 *  03.12.2026), das Mittel im Tooltip. Beim NPC-Verkauf steht keiner. */
function mktPrice(z) {
  const v = z[mktBasis()[3]];
  const fmt = (n) => repNumber(n, n < 100 ? 1 : 0);
  if (v === null || v === undefined || z.sold_to === "NPC-Vendor")
    return el("span", {class: "mkt-price mono"});
  const low = z.price_24h_low, high = z.price_24h_high;
  if (marketBasis === "day24" && low !== null && low !== undefined && high !== null
      && high !== undefined && low !== high)
    return el("span", {class: "mkt-price mono",
      title: "Ein Tag Produktion: bestes Gebot " + fmt(high) + " g bis " + fmt(low)
        + " g (darunter der NPC), im Mittel " + fmt(v) + " g je Stück"},
      fmt(low) + "–" + fmt(high) + " g");
  return el("span", {class: "mkt-price mono", title: "Preis je Stück (" + mktBasis()[1] + ")"},
    fmt(v) + " g");
}

function mktBasisSwitch(top) {
  const available = MKT_BASES.filter(([key, , field]) =>
    key === "now" || top.some((z) => z[field] != null));
  if (!available.some(([key]) => key === marketBasis)) marketBasis = "now";
  if (available.length === 1) return null;
  return el("div", {},
    el("div", {class: "mkt-basis"},
      el("span", {class: "hint"}, "Preis:"),
      segment(available.map(([key, label]) => ({value: key, text: label})), marketBasis,
              (key) => { marketBasis = key; marketRenderMiddle(); })),
    marketBasis === "now" ? null : el("p", {class: "hint mkt-which",
      title: marketBasis === "day24"
        ? "Ein Tag Produktion durchs Orderbuch, der Rest an den NPC, je Stunde gemittelt."
        : "Dieselbe Stunde zum Schnitt verkauft — zum Schnitt verkauft man nicht sofort. "
          + "Blasse Zeilen: kein Schnitt (nicht gemessen oder NPC)."},
      marketBasis === "day24" ? "Ein ganzer Tag durchs Buch — nicht im Rang."
                              : "Was-wäre-wenn zum " + mktBasis()[1] + " — nicht im Rang."));
}

/** „−15 % ↗“: wie weit das Gebot vom Monatsschnitt weg ist, und wohin der
 *  Markt läuft (Tag gegen Woche gegen Monat). */
const MKT_TREND = {steigend: "↗", fallend: "↘", seitwaerts: "→"};

/* Der 24-h-Test als Zeichen: ✓ ein Tag geht, ~ knapp, ✗ nicht (s. DAY_TEST_* in der
 * Analyse). Ohne Messung kein Zeichen. */
const MKT_DAY = {ok: ["check", "ok"], knapp: ["warn", "tight"], nein: ["cross", "no"]};

function mktDayMark(z) {
  const mark = MKT_DAY[z.day_verdict];
  if (!mark) return el("span", {class: "mkt-day"});
  const share = z.day_share === null || z.day_share === undefined ? ""
    : " — ein Tag Produktion sind " + Math.round(z.day_share * 100) + " % des Tageshandels";
  return el("span", {
    class: "mkt-day mono " + mark[1],
    title: "24 h farmen: " + {ok: "geht", knapp: "knapp", nein: "nicht ohne Preisverfall"}[z.day_verdict]
      + "\n" + mktGold(z.gold_24h) + " Gold/h über den Tag gegen " + mktGold(z.gear)
      + " in der ersten Stunde" + share}, icon(mark[0], 11),
    {ok:"24 h gut", knapp:"24 h knapp", nein:"24 h riskant"}[z.day_verdict]);
}

function mktBadge(z) {
  if (z.source === "Papier")
    return el("span", {class: "mkt-badge", title: "Papierwert aus dem besten Preis. "
      + "Der Verkauf einer ganzen Stunde wurde nicht durchs Orderbuch gemessen."}, "Schätzung");
  const day = mktDayMark(z);
  if (z.vs_month === null || z.vs_month === undefined) return el("span", {class: "mkt-badge"}, day);
  const pct = Math.round(z.vs_month * 100);
  const text = (pct > 0 ? "+" : pct < 0 ? "−" : "±") + Math.abs(pct) + " % "
    + (MKT_TREND[z.trend] || "");
  return el("span", {class: "mkt-badge"}, day, el("span", {
    class: "mono" + (pct <= -10 ? " low" : pct >= 10 ? " high" : ""),
    title: "Gebot " + repNumber(z.bid) + " g gegen Ø Monat " + repNumber(z.avg_month)
      + " g (Ø Woche " + repNumber(z.avg_week) + ", Ø Tag " + repNumber(z.avg_day) + ")"
      + "\nTrend: " + (z.trend || "—") + " — Tag gegen Woche gegen Monat"}, text));
}

function mktRow(z, scale) {
  const width = (n) => Math.max(0, (n || 0) / scale * 100).toFixed(2) + "%";
  // Ausgeblendete Stücke (Legende) haben keine Breite; gerechnet wird wie immer.
  const part = (key, n) => mktShown(key) ? width(n) : "0%";
  const value = mktValue(z);
  // Der Standard ist zum GEBOT gerechnet. Ohne Ausrüstung entstehen weniger Stück je
  // Stunde, die Marge je Stück ist dieselbe — also steht er zu jedem Preis im selben
  // Verhältnis zum Wert mit Ausrüstung (gewünscht am 03.12.2026: Rot bei jedem Knopf).
  // Fehlt er (Lauf von davor), ist der ganze Balken blau.
  const gear = value || 0;
  const ratio = z.gear > 0 && z.standard > 0 ? Math.min(1, z.standard / z.gear) : 0;
  const plain = gear > 0 ? gear * ratio : 0;
  // Die Lager stecken IM Wert mit Ausrüstung (sie sind fest gebaut): ihr Stück
  // ist das Ende des blauen Teils, nicht etwas obendrauf wie der Trank.
  // Beide zum selben Preis wie der Balken (gewünscht am 03.12.2026), s. mktPart().
  const storage = value === null ? 0
    : Math.max(0, Math.min(mktPart(z, "storage"), gear - plain));
  // Ebenso die Guardian-Werkzeuge: was ihre Drops einbringen, steckt im Blau.
  const tools = value === null ? 0
    : Math.max(0, Math.min(mktPart(z, "tools"), gear - plain - storage));
  return el("button", {
    class: "mkt-row" + (z.item === M.item ? " on" : "") + (value === null ? " no-value" : ""),
    title: mktName(z.item) + mktSource(z) + (z.activity ? "\n" + z.activity : "") + "\nohne Ausrüstung: " + mktGold(z.standard)
      + "\nmit Ausrüstung (" + mktBasis()[1] + "): " + mktGold(value)
      + "\ndavon Lager: " + mktPlus(storage)
      + "\ndavon Guardian-Werkzeuge: " + mktPlus(tools)
      + "\nTrank: " + mktPlus(z.potion)
      + (z.avg_month ? "\nzum Ø Tag / Woche / Monat: " + mktGold(z.gold_day) + " / "
         + mktGold(z.gold_week) + " / " + mktGold(z.gold_month) : "")
      + (z.sold_to ? "\nVerkauf an: " + z.sold_to : "") + "\n\nKlick: Verlauf zeigen",
    onclick: () => renderMarket({item: z.item})},
    el("span", {class: "mkt-name"}, mktName(z.item) + (z.sold_to === "NPC-Vendor" ? " (NPC)" : ""),
       el("small", {}, mktGold(value) + " Gold/h")),
    // EIN Balken je Item, gestapelt: rot bis zum Standard, blau und türkis bis
    // zur Zahl mit Ausrüstung (türkis ist der Teil, den die Lager einbringen),
    // gold der Trank obendrauf. Die ganze Länge ist also „mit Ausrüstung und
    // Trank“, und wo das Rot endet, steht der Standard.
    el("span", {class: "mkt-bars"},
      el("span", {class: "mkt-bar"},
        el("span", {class: "mkt-fill mkt-standard", style: "width:" + part("standard", plain)}),
        el("span", {class: "mkt-fill mkt-gear",
                    style: "width:" + part("gear", gear - plain - storage - tools)}),
        el("span", {class: "mkt-fill mkt-tools", style: "width:" + part("tools", tools)}),
        el("span", {class: "mkt-fill mkt-storage", style: "width:" + part("storage", storage)}),
        el("span", {class: "mkt-fill mkt-potion",
                    style: "width:" + part("potion", value === null ? 0 : z.potion)}))),
    mktPrice(z), mktBadge(z));
}

function mktChart(top) {
  // Die Achse hängt an ALLEN Preisbasen, nicht an der gewählten: sonst skaliert sie
  // beim Umschalten mit, und ein Balken, der über 24 h schrumpft, bliebe gleich lang.
  const highest = top.reduce((m, z) => Math.max(m, z.standard || 0,
    ...MKT_BASES.map((b) => (z[b[2]] || 0) + (z.potion || 0))), 0) || 1;
  const step = mktStep(highest);
  const ticks = Math.ceil(highest / step);
  const scale = ticks * step;
  // Bei 24 h steht eine Spanne statt eines Preises: die Spalte wird breiter.
  const chart = el("div", {class: "mkt-chart" + (marketBasis === "day24" ? " range" : ""),
                           style: "--ticks:" + ticks});
  for (const z of top) chart.appendChild(mktRow(z, scale));
  const axis = el("span", {class: "mkt-ticks"});
  for (let i = 0; i <= ticks; i++)
    axis.appendChild(el("span", {class: "mkt-tick mono", style: "left:" + (i / ticks * 100) + "%"},
      mktShort(i * step)));
  chart.appendChild(el("div", {class: "mkt-axis"}, el("span"), axis, el("span"), el("span")));
  return chart;
}

/* Ritual Power: welches Item gibt am meisten RP fuer das wenigste Gold. Ein
 * zweites Thema im selben Reiter, mit derselben Aufteilung: Mitte die Rangliste,
 * rechts der Einkauf fuer ein Ritual statt des Verlaufs. Reiner Ansichtszustand. */
let marketTopic = "plan";
let marketRitualBasis = "now";

function mktHasRitual() {
  return !!(M.ritual && (M.ritual.items?.length || M.ritual.rituals?.length));
}

/** Ohne RP-Daten (älterer Lauf) steht dort wieder die Farm-Rangliste. */
function mktRitualOpen() {
  return marketTopic === "ritual" && mktHasRitual();
}

function mktTopicSwitch() {
  if (!M.planning && !mktHasRitual()) return null;
  const options = M.planning ? [{value:"plan",text:"Planen"}, {value:"history",text:"Vergleich"}] : [];
  options.push({value:"farm",text:M.planning ? "Boni" : "Farmen"});
  if (mktHasRitual()) options.push({value:"ritual",text:"Ritual Power"});
  const key = options.some(o => o.value === marketTopic) ? marketTopic : "farm";
  return el("div", {class:"mkt-topic"}, segment(options,key,marketSwitch));
}

/* [Schlüssel, Beschriftung, RP-je-Gold-Feld, Preis-Feld, Spaltenkopf Preis,
 *  RP-Mengen-Feld, Spaltenkopf Menge, Hinweis] */
const MKT_RITUAL_BASES = [
  ["now", "Sofort kaufen", "now_rp_per_gold", "now_price", "Preis", "power_now", "RP im Angebot",
   "Was gerade wirklich im Angebot steht, gerechnet für das kleinste Ritual."],
  ["order", "Kaufgebot", "order_rp_per_gold", "order_price", "Gebot", "power_day", "RP am Tag",
   "Billiger, aber du wartest auf Verkäufer: 1 g über dem besten Gebot, mindestens der Tagesschnitt."],
];

/** Billiger, als der NPC das Item ankauft: dann lohnt es sich auch ohne Ritual. */
function mktBelowNpc(z, price) {
  return z.npc_price && z[price] < z.npc_price;
}

function mktRitualTable(rows, basis) {
  const [, , perGold, price, priceLabel, amount, amountLabel] = basis;
  const cell = (text, title, kind) =>
    el("span", {class: "mono" + (kind ? " " + kind : ""), title: title || null}, text);
  const about = (z) => [
    marketRitualBasis === "order" ? "Bestes Gebot gerade: " + repNumber(z.bid || 0) + " g, Ø Tag: "
      + repNumber(z.avg_day || 0) + " g" : "",
    z.npc_price ? "Der NPC zahlt " + repNumber(z.npc_price) + " g" : ""].filter(Boolean).join(" · ");
  const table = el("div", {class: "mkt-ritual"},
    el("div", {class: "mkt-ritual-row head"}, ...["Item", "RP", priceLabel, amountLabel, "RP pro Gold"]
      .map((text) => el("span", {}, text))));
  for (const z of rows)
    table.appendChild(el("div", {class: "mkt-ritual-row",
      title: z.item + " · " + amountLabel + ": " + repNumber(z[amount])},
      el("span", {class: "mkt-ritual-name"}, marketTitle(z.item)),
      cell(repNumber(z.power), "RP je geopfertem Stück"),
      cell(repNumber(z[price]) + " g", about(z), mktBelowNpc(z, price) ? "below-npc" : ""),
      cell(mktShort(z[amount])),
      el("b", {class: "mono"}, mktRpPerGold(z[perGold]))));
  return table;
}

function mktRpPerGold(n) {
  return n === null || n === undefined ? "—"
    : n.toLocaleString("de-DE", {minimumFractionDigits: 2, maximumFractionDigits: 2});
}

/* Dritte Frage neben den zwei Einkaufswegen: was selbst farmen? Gerechnet im
 * Planer (`ritual_farm`), zwei Wege, beide in RP/h. `route` ist der angeklickte
 * Weg ("power" = direkt opfern, "bought" = über den Markt); leer gilt der bessere. */
const ritualFarm = {route: "", key: "", result: null, busy: false, body: null};

/** Rechnet neu, wenn sich Lauf, Dauer oder Level geändert haben. Bis die Antwort da
 * ist, bleiben die alten Zahlen stehen, und danach wird nur das Ergebnis getauscht:
 * vorher war die Kachel bei jedem Schritt im Level-Feld kurz leer, und das Feld
 * verlor den Fokus. Es läuft immer nur eine Rechnung, am Ende gilt die letzte Eingabe. */
async function ritualFarmLoad() {
  const level = () => Number.isFinite(farm.filters.level) ? farm.filters.level : null;
  const wanted = () => [M.created, farm.hours, level()].join("|");
  if (ritualFarm.busy || ritualFarm.key === wanted()) return;
  ritualFarm.busy = true;
  while (ritualFarm.key !== wanted()) {
    ritualFarm.key = wanted();
    const answer = await ask("market_query", {action: "ritual_farm", hours: farm.hours, level: level()});
    ritualFarm.result = answer || {error: "Keine Antwort vom Planer."};
  }
  ritualFarm.busy = false;
  if (ritualFarm.body?.isConnected) ritualFarmFill();
}

function mktRitualFarmTable(rows, route) {
  const cell = (z, key, title) => el("span", {title, class: "mono" + (key === route ? " chosen" : "")
    + (z[key] >= Math.max(z.power, z.bought) ? " better" : "")}, mktGold(z[key]));
  const table = el("div", {class: "mkt-ritual farm"},
    el("div", {class: "mkt-ritual-row head"}, el("span", {}, "Was du farmst"),
      el("span", {}, "RP/h direkt"), el("span", {}, "RP/h über den Markt")));
  for (const z of rows)
    table.appendChild(el("div", {class: "mkt-ritual-row"},
      el("span", {class: "mkt-ritual-name", title: marketTitle(z.name)}, marketTitle(z.name),
        el("small", {}, z.skill + " · Level " + z.level)),
      cell(z, "power", "Farmen und alles selbst opfern"),
      cell(z, "bought", "Farmen, für " + mktGold(z.gold) + " g/h verkaufen, davon Opfergaben kaufen und opfern")));
  return table;
}

/** Ein Weg als Karte zum Anklicken: oben die RP, darunter was der Reihe nach zu tun ist. */
function mktFarmRoute(key, title, way, hours, steps, best, chosen) {
  return el("button", {class: "mkt-route" + (chosen ? " on" : ""), "aria-pressed": String(chosen),
    onclick: () => { ritualFarm.route = key; ritualFarmFill(); }},
    el("span", {class: "mkt-route-title"}, title, best ? el("span", {class: "mkt-route-best"}, "Bringt mehr RP") : null),
    el("strong", {class: "mono"}, mktGold(way.power) + " RP/h"),
    hours > 1 ? el("small", {}, mktGold(way.power * hours) + " RP in " + hours + " h") : null,
    el("ol", {}, steps.map(([verb, ...lines]) =>
      el("li", {}, el("b", {}, verb), el("span", {}, lines.map((text) => el("span", {}, text)))))));
}

function marketRenderRitualFarm(target) {
  const card = el("div", {class: "share-card mkt-card"},
    heading("RITUAL POWER — WAS FARMEN?",
      "Direkt: du opferst, was du farmst. Über den Markt: du verkaufst es und kaufst vom Erlös " +
        "höchstens drei Opfergaben. Ein Klick auf einen Weg sortiert danach.", "market-ritual-farm"));
  if (!M.planning || !M.ritual.can_farm) {
    card.append(el("p", {class: "hint"}, "Dafür die Analyse einmal neu starten."));
    target.append(card);
    return;
  }
  ritualFarm.body = el("div", {class: "mkt-farm-body"});
  const duration = (h) => { farm.hours = h || 24; farmLoad(); marketRenderMiddle(); };
  card.append(el("div", {class: "farm-controls"},
    segment(FARM_HOURS.map(value => ({value, text: value + " h"})), farm.hours, duration),
    farmNumber("Max. Level", farm.filters.level ?? "", MKT_MAX_LEVEL,
      (v) => { farm.filters.level = v; marketSave(); ritualFarmLoad(); ritualFarmFill(); })),
    ritualFarm.body);
  target.append(card);
  ritualFarmLoad();
  ritualFarmFill();
}

/** Wege und Tabelle in ihren stehenden Behälter setzen; die Bedienung bleibt unberührt. */
function ritualFarmFill() {
  const {body, result, busy} = ritualFarm;
  body.ariaBusy = String(busy);
  if (!result?.rows?.length) {
    body.replaceChildren(el("p", {role: "status"}, result?.error
      || (result ? "Bis zu diesem Level gibt es nichts zu farmen." : "Farmwege werden berechnet …")));
    return;
  }
  const {give, trade, hours, rows} = result;
  const best = trade.power > give.power ? "bought" : "power", route = ritualFarm.route || best;
  const pieces = (n, name) => repNumber(Math.floor(n)) + " " + marketTitle(name);
  body.replaceChildren(el("div", {class: "mkt-routes"},
    mktFarmRoute("power", "Direkt opfern", give, hours, [
      ["Farmen", pieces(give.units, give.name)], ["Opfern", "alles"]], best === "power", route === "power"),
    mktFarmRoute("bought", "Über den Markt", trade, hours, [
      ["Farmen", pieces(trade.units, trade.name)],
      ["Verkaufen", (trade.channel === "NPC" ? "alles an den NPC, " : "alles sofort, ") + mktGold(trade.gold) + " g"],
      ["Kaufen", ...trade.buy.map((z) => pieces(z.pieces, z.item) + " bis " + mktGold(z.up_to) + " g")],
      ["Opfern", "das Gekaufte"]], best === "bought", route === "bought")));
  const both = rows.reduce((m, z) => z.balance > m.balance ? z : m);
  body.append(el("p", {class: "mkt-verdict"}, "Auf beiden Wegen gut: ", el("b", {}, marketTitle(both.name))));
  body.append(mktRitualFarmTable([...rows].sort((a, b) => b[route] - a[route]).slice(0, 20), route));
}

function mktRitualBasisSwitch() {
  return el("div", {class: "mkt-basis ritual"}, segment(
    [...MKT_RITUAL_BASES.map(([key, label]) => ({value: key, text: label})), {value: "farm", text: "Selbst farmen"}],
    marketRitualBasis, (key) => { marketRitualBasis = key; marketRenderMiddle(); }));
}

function marketRenderRitual(target) {
  // Vor allem anderen: in der Karte sass der Umschalter je nach Ansicht auf anderer Höhe.
  target.append(mktRitualBasisSwitch());
  if (marketRitualBasis === "farm") { marketRenderRitualFarm(target); return; }
  // Schon hier rechnen: der erste Wechsel auf „Farmen“ baute sich sonst sichtbar in zwei Schritten auf.
  if (M.planning && M.ritual.can_farm) ritualFarmLoad();
  const basis = MKT_RITUAL_BASES.find((b) => b[0] === marketRitualBasis) || MKT_RITUAL_BASES[0];
  const ranked = (key) => M.ritual.items.filter((z) => z[key] !== null && z[key] !== undefined)
    .sort((a, b) => b[key] - a[key]);
  const order = ranked("order_rp_per_gold")[0], now = ranked("now_rp_per_gold")[0];
  target.appendChild(el("div", {class: "mkt-tiles"},
    now ? mktTile("Bestes sofort gekauft", mktRpPerGold(now.now_rp_per_gold) + " RP/g", marketTitle(now.item)) : null,
    order ? mktTile("Bestes per Kaufgebot", mktRpPerGold(order.order_rp_per_gold) + " RP/g", marketTitle(order.item)) : null));
  const rows = ranked(basis[2]).slice(0, 20);
  target.appendChild(el("div", {class: "share-card mkt-card"},
    heading("RITUAL POWER — RP PRO GOLD",
      "Ritual Power je Gold, das beste Item oben. Beim Kaufgebot fehlen Items, die kaum " +
        "gehandelt werden.", "market-ritual"),
    el("p", {class: "hint mkt-which"}, "Letzter Lauf vom " + repBegin(M.created) + "."),
    el("p", {class: "hint mkt-which"}, basis[7], rows.some((z) => mktBelowNpc(z, basis[3]))
      ? el("span", {class: "below-npc"}, " Grün: billiger, als der NPC dafür zahlt.") : null),
    rows.length ? mktRitualTable(rows, basis)
                : el("p", {class: "hint"}, "Dafür gab es in diesem Lauf keinen Preis.")));
}

/* Anzahl je Ritual, dazu eigene RP. Überlebt den Neuaufbau, solange das Fenster offen ist. */
const ritualBuy = {counts: null, owned: 0, serial: 0};

/** Rechts: welche Rituale, was sie sofort kosten und was dafür zu kaufen ist.
 *
 * EINE Liste: vorher standen dieselben Rituale zweimal da, oben als Zahlenfelder in einem
 * Aufklapper und darunter als Karten, mit zwei getrennten Ergebnissen (27.12.2026). */
function marketRenderPurchase(target) {
  const rituals = M.ritual.rituals, plan = M.ritual.can_plan;
  if (!ritualBuy.counts) ritualBuy.counts = rituals.length ? {[rituals[0].ritual]: 1} : {};
  const result = el("div", {class: "mkt-rite-result", role: "status"});
  const rows = rituals.map((r) => {
    const name = marketTitle(r.ritual);
    const field = plan ? el("input", {type: "number", min: 0, max: 100000, "aria-label": name,
      title: "Wie viele davon", onchange: (e) => {
        if (e.target.reportValidity()) ritualBuy.counts[r.ritual] = Number(e.target.value);
        update();
      }}) : null;
    const row = el("div", {class: "rep-session mkt-rite"},
      el("button", {title: "Nur " + name + " · " + mktRpPerGold(r.rp_per_gold) + " RP/g",
        onclick: () => { ritualBuy.counts = {[r.ritual]: 1}; update(); }},
        el("span", {class: "rep-session-title"}, name),
        el("span", {class: "rep-session-bottom"}, mktShort(r.required) + " RP · "
          + (r.gold === null ? "zu wenig Angebote" : mktGold(r.gold) + " g"))), field);
    return {r, row, field};
  });
  const update = () => {
    for (const {r, row, field} of rows) {
      const count = ritualBuy.counts[r.ritual] || 0;
      row.classList.toggle("on", count > 0);
      if (field) field.value = count;
    }
    ritualPurchase(rituals, result);
  };
  target.replaceChildren(el("div", {class: "section sticky"},
    heading("EINKAUF FÜR RITUALE", "Die günstigste Kombination aus den Angeboten von jetzt."
      + (plan ? " Klick auf ein Ritual = nur dieses. Mit der Zahl daneben planst du mehrere." : ""),
      "market-purchase")),
    el("div", {class: "section growing"}, ...rows.map((z) => z.row),
      plan ? el("div", {class: "farm-fields mkt-rite-owned"},
        farmNumber("Schon vorhandene RP", ritualBuy.owned, 1e12, (v) => { ritualBuy.owned = v || 0; update(); })) : null,
      result));
  update();
}

/** Füllt den Einkauf. Ein einzelnes Ritual steht fertig im Lauf, alles andere rechnet der Planer;
 * bis er antwortet, bleibt die alte Liste blass stehen. */
async function ritualPurchase(rituals, target) {
  const serial = ++ritualBuy.serial;
  const wanted = rituals.filter((r) => ritualBuy.counts[r.ritual] > 0);
  const show = (gold, power, buy) => target.replaceChildren(
    el("b", {class: "farm-pair"}, el("span", {}, mktGold(gold) + " g"), el("span", {}, repNumber(power) + " RP")),
    marketShopping(buy));
  target.ariaBusy = "false";
  if (!wanted.length) { target.replaceChildren("Wähle oben ein Ritual."); return; }
  if (wanted.length === 1 && ritualBuy.counts[wanted[0].ritual] === 1 && !ritualBuy.owned) {
    const r = wanted[0];
    if (r.buy?.length) show(r.gold, r.power ?? r.required, r.buy);
    else target.replaceChildren("Zu wenig Angebote.");
    return;
  }
  target.ariaBusy = "true";
  const answer = await ask("market_query", {action: "purchase", counts: {...ritualBuy.counts},
    owned: ritualBuy.owned});
  if (serial !== ritualBuy.serial) return;
  target.ariaBusy = "false";
  if (!answer || answer.error) target.replaceChildren(answer?.error || "Keine Antwort.");
  else if (answer.result) show(answer.result.gold, answer.result.power, answer.result.buy);
  else target.replaceChildren(answer.remaining ? "Zu wenig Angebote für " + repNumber(answer.remaining) + " RP."
    : "Deine RP reichen schon.");
}

function marketRenderMiddle() {
  const target = $("mkt-middle");
  target.replaceChildren();
  const topic = mktTopicSwitch();
  if (topic) target.appendChild(topic);
  if (farmActive()) { farmRender(target); return; }
  if (M.planning && marketTopic === "history") { farmHistory(target); return; }
  if (mktRitualOpen()) { marketRenderRitual(target); return; }
  const top = M.top || [];
  if (!top.length) {
    target.appendChild(emptyState("Noch keine Marktanalyse",
      "Hier stehen gleich die besten Items mit ihrem Gold/h. Dafür links die Analyse starten.",
      M.run && M.run.running ? null
        : el("button", {class: "btn primary", onclick: marketStart},
             icon("play"), "Analyse starten")));
    return;
  }
  const most = (key) => top.reduce((m, z) => (z[key] || 0) > (m[key] || 0) ? z : m, top[0]);
  const best = top[0], plain = most("standard"), potion = most("with_potion"),
        bonus = most("potion");
  target.appendChild(el("div", {class: "mkt-tiles"},
    mktTile("Standard (bestes)", mktGold(plain.standard), mktName(plain.item)),
    mktTile("Gold/h auf Platz 1", mktGold(best.rank_gold ?? best.gear),
            mktName(best.item) + mktSource(best)),
    mktTile("Mit Trank (bestes)", mktGold(potion.with_potion),
            mktName(potion.item) + (potion.potion === null || potion.potion === undefined ? "" : " " + mktPlus(potion.potion))),
    mktTile("Grösster Trank-Bonus", mktPlus(bonus.potion), mktName(bonus.item))));

  const card = el("div", {class: "share-card mkt-card"},
    heading("BESTE ITEMS — GOLD PRO STUNDE",
      "Die besten Items, die du ganz selbst farmst, mit deinen Boni. Ein Klick zeigt rechts den " +
        "Verlauf.", "market-top"),
    // Welcher Lauf hier steht — sonst sieht ein alter aus wie der heutige.
    el("p", {class: "hint mkt-which"},
      (M.selected_run ? "Lauf vom " : "Letzter Lauf vom ") + repBegin(top[0].date || M.created)
      + (top.some((z) => z.standard !== null && z.standard !== undefined) ? "."
         : " — damals ohne Standard und Trank erfasst.")),
    !M.planning && !M.selected_run ? el("p",{class:"hint"},
      "Für Planung und Preisvergleich die Analyse einmal neu starten.") : null,
    mktBasisSwitch(top), mktLegend(), mktChart(top));
  target.appendChild(card);
}

function marketRenderRight() {
  const target = $("mkt-right");
  if (farmActive()) { farmDetail(target); return; }
  if (M.planning && marketTopic === "history") {
    const values = (farm.result?.items || []).filter(([id]) => id === farm.first || id === farm.second);
    target.replaceChildren(el("div",{class:"section farm-detail"}, el("b",{},"Produkte im Vergleich"),
      ...values.map(([id,name]) => el("button",{class:"btn",onclick:() => {
        farm.id = id; marketSwitch("plan");
      }},marketTitle(name))),
      el("small",{},"Klick öffnet das Produkt im Planer.")));
    return;
  }
  if (mktRitualOpen()) { marketRenderPurchase(target); return; }
  // Der Name steht im Titel: „VERLAUF“ allein liess offen, WESSEN Verlauf
  // das ist — gefragt am 02.12.2026.
  const head = el("div", {class: "section sticky"},
    heading(M.item ? "VERLAUF VON " + mktName(M.item).toUpperCase() : "VERLAUF",
      "Wie sich ein Item über die gespeicherten Läufe entwickelt hat, jüngster "
      + "oben. Ältere Läufe kennen den Standard und den Trank noch nicht; dort "
      + "steht „—“. Ein Sprung kann auch eine geänderte Rechnung sein, nicht nur "
      + "der Markt.", "market-history"));
  const items = M.items || [];
  if (items.length) {
    const select = el("select", {onchange: (e) => renderMarket({item: e.target.value})},
      ...items.map((name) => el("option", {value: name}, mktName(name))));
    select.value = M.item;
    head.appendChild(select);
  }
  target.replaceChildren(head);

  const bodyEl = el("div", {class: "section growing"});
  const series = M.series || [];
  if (!series.length) {
    bodyEl.appendChild(el("p", {class: "hint"}, items.length
      ? "Für dieses Item gibt es keinen gespeicherten Lauf."
      : "Der Verlauf entsteht mit jedem Lauf der Analyse."));
    target.appendChild(bodyEl);
    return;
  }
  const highest = series.reduce((m, z) => Math.max(m, z.rank_gold ?? z.gear ?? 0), 0) || 1;
  const card = el("div", {class: "share-card"});
  for (const z of series) {
    const gold = z.rank_gold ?? z.gear;
    card.appendChild(repRank(repBegin(z.date), mktGold(gold), (gold || 0) / highest,
      // Kurz: Platz und Standard. Die Boni stehen im Diagramm des gewählten Laufs.
      "Platz " + z.place + mktSource(z) + " · Standard " + mktGold(z.standard)));
  }
  bodyEl.appendChild(card);
  target.appendChild(bodyEl);
}

/* ----------------------------------------------------- Ansicht: Einstellungen */

/* --------------------------------------------------------------- Werkzeuge
 *
 * Was bisher nur im Punkte-Menue der Konsole ging: pruefen (`check`),
 * kalibrieren (`fix`) und Nachklicken (`reclick`). Eigener Zustand neben `S`,
 * wie bei Einstellungen und Teilen — der Reiter arbeitet auf `sequence.json` und
 * dem ganzen Bestand, nicht auf der geoeffneten Sequenz.
 *
 * `toolsOpenKey` ist reiner Oberflaechenzustand (welches Werkzeug in der Mitte
 * steht), `W` die Antwort der Bruecke, `toolsReport` das Ergebnis der letzten
 * Pruefung. Die Pruefung steht bewusst NICHT in `W`: sie kostet einen Durchlauf
 * ueber den ganzen Bestand, und den will man auf Knopfdruck, nicht bei jedem
 * Neuzeichnen. */
let W = null;
let toolsOpenKey = "check";
let toolsReport = null;
let toolsScopeState = {};
// Der Hauptprozess besitzt die Aufnahme. Dieser Merker sagt nicht mehr als das,
// was das Studio sicher weiss: der Startauftrag wurde erfolgreich abgelegt.
let toolsRecordingStarted = false;
let toolsRecordingName = "";
let toolsRecordingCycles = 0;
let toolsRecordingDescription = "";
let toolsRecordingPoll = 0;
let toolsRecordingLivePoll = 0;
let toolsRecordingLive = {active: false, paused: false, count: 0, events: []};
/* Der Live-Stand der Klick-Runde. Sie laeuft im HAUPTPROZESS (dort haengt der
 * Maus-Hook), also weiss dieses Fenster von sich aus nichts ueber sie — der
 * Stand kommt ueber `.reclick.json`. Ohne ihn stand hier nur „gestartet",
 * waehrend die Konsole jeden Schritt einzeln meldete. */
let toolsReclickPoll = 0;
let toolsReclickLive = {active: false, index: 0, total: 0, history: [], point: {}};
/* Eine offene Farb-Rueckfrage: die Stelle ist angefahren, aber die Farbe dort
 * weicht von der gespeicherten ab. Bis das jemand bestaetigt, ist NICHTS gesetzt
 * - der Zustand lebt nur hier, nicht in der Bruecke. */
let toolsColorQuestion = null;
let toolsPointId = null;
let toolsColorAnalysis = null;

/* Jedes Werkzeug sagt, WORAUF es wirkt. Ein einzelner Sequenzname oben im Reiter
 * waere fuer zwei davon schlicht falsch: Pruefen und Kalibrieren gehen ueber
 * den GANZEN Bestand (alle Sequenzen, Slots, Scans, Punkte), nur das Nachklicken
 * meint genau eine Sequenz — die hier offene. Die Aufnahme erzeugt dagegen wie
 * im TUI eine NEUE Sequenz. */
/* ------------------------------------------------- Griffe mit der Maus warten */

/* **Jeder Aufruf, der die Bruecke blockiert, steht hier.** Diese Methoden warten
 * per `_await_position()` bzw. `area_capture()` global auf ENTER — bis zu
 * `wait_timeout` Sekunden. Solange kommt keine Antwort zurueck; die Seite kann
 * also nichts anzeigen, was aus der Bruecke kaeme, und muss VOR dem Aufruf
 * sagen, worauf gewartet wird. Ohne das sah es aus, als tue das Fenster nichts —
 * und zwar eine Minute lang.
 *
 * Der zweite Wert ist die Zahl der Tastendruecke. Ihn mitzuzaehlen geht NICHT:
 * beide Ecken sind EIN Aufruf (die Hand soll zwischendurch nicht zum Fenster
 * zurueck), und die Seite erfaehrt vom ersten ENTER nichts. Sie sagt deshalb
 * vorher, wie viele kommen, statt einen Fortschritt zu erfinden.
 *
 * Ein Test haelt die Tabelle gegen die Bruecke: eine wartende Methode, die hier
 * fehlt, ist genau die, bei der das Fenster wieder stumm ist. */
const WAIT_ACTIONS = {
  point_capture: ["Stelle aufnehmen", 1],
  area_capture: ["Screenshot-Bereich aufziehen", 2],
  mouse_position: ["Parkposition setzen", 1],
  tool_point_capture: ["Punkt aufnehmen", 1],
  tool_colors: ["Farbe messen", 1],
  calib_reference: ["Referenzpunkt setzen", 1],
};

let waitCounter = null;
let workClock = null;
let workLine = null;
let workEsc = null;

/** Blendet ein, worauf gerade gewartet wird — mit Countdown bis zum Zeitablauf. */
function showWait(name) {
  const [what, press] = WAIT_ACTIONS[name] || ["Stelle setzen", 1];
  const limit = (S && S.wait_timeout) || (W && W.wait_timeout) || 60;
  let remainder = Math.round(limit);
  const number = el("span", {class: "wait-remaining"}, remainder + " s");
  const boxEl = el("div", {class: "wait-box"},
    el("div", {class: "wait-title"}, what),
    el("div", {class: "wait-text"},
      "Fahre mit der Maus an die Stelle im Spiel und drücke ",
      el("b", {}, "ENTER"),
      press > 1 ? " — " + press + "× nacheinander, eine Ecke je Druck." : "."),
    el("div", {class: "wait-footer"},
      el("span", {}, "ESC bricht ab"), number));
  hideWait();
  document.body.appendChild(
    el("div", {class: "wait-shell", id: "wait-shell"}, boxEl));
  // Der Countdown ist die zweite Haelfte der Auskunft: DASS gewartet wird, sagt
  // der Kasten — wie lange noch, nur die Zahl. Laeuft sie ab, endet der Aufruf
  // von selbst, und die Bruecke meldet „Nichts gedrueckt".
  waitCounter = setInterval(() => {
    remainder -= 1;
    number.textContent = Math.max(0, remainder) + " s";
    if (remainder <= 0) clearInterval(waitCounter);
  }, 1000);
}

function hideWait() {
  clearInterval(waitCounter);
  waitCounter = null;
  clearInterval(workClock);
  workClock = null;
  workLine = null;
  if (workEsc) document.removeEventListener("keydown", workEsc);
  workEsc = null;
  const old = $("wait-shell");
  if (old) old.remove();
}

/** Zeigt, dass ein langer Aufruf LAEUFT — mit hochzaehlender Uhr.
 *
 * Der Unterschied zu `showWait()` ist die Frage dahinter: dort wartet die
 * Bruecke auf einen ENTER-Druck und hat eine feste Grenze, hier arbeitet sie
 * und niemand weiss, wie lange. Ein Countdown waere hier eine erfundene Zahl —
 * die hochzaehlende Uhr sagt nur, dass es weitergeht, und genau das ist die
 * Frage bei sechsundfuenfzig Modell-Aufrufen hintereinander.
 */
function showWork(title, text, cancel) {
  const number = el("span", {class: "wait-remaining"}, "0 s");
  const row = el("div", {class: "wait-text"}, text);
  let sec = 0;
  const boxEl = el("div", {class: "wait-box"},
    el("div", {class: "wait-title"}, title), row,
    // **Ein Abbruch nur da, wo es einen gibt.** Ein Knopf, der einen
    // einzelnen HTTP-Aufruf nicht stoppen kann, waere ein Bedienelement, das
    // nichts tut — dieselbe Regel wie bei den Kacheln im Teilen-Reiter.
    cancel ? el("button", {class: "btn quiet wide", style: "margin-top:10px",
                            id: "work-cancel",
                            onclick: () => cancelWork(cancel)}, "Abbrechen") : null,
    el("div", {class: "wait-footer"},
      el("span", {}, cancel ? "ESC bricht ab" : "läuft …"), number));
  hideWait();
  document.body.appendChild(
    el("div", {class: "wait-shell", id: "wait-shell"}, boxEl));
  workLine = row;
  workClock = setInterval(() => { sec += 1; number.textContent = sec + " s"; }, 1000);
  if (cancel) {
    workEsc = (e) => { if (e.key === "Escape") cancelWork(cancel); };
    document.addEventListener("keydown", workEsc);
  }
}

/** Der Abbruch-Klick, und zwar SICHTBAR.
 *
 * **Hier war das „geht nicht".** Der Abbruch wirkt erst, wenn die laufende
 * Vorlage zurueck ist — und das dauert bis zu `llm_timeout` (Standard 60 s).
 * Bis dahin stand im Kasten unveraendert „Vorlage 3 von 56", der Knopf sah
 * unberuehrt aus, und man klickte ihn noch dreimal. Die Wartezeit laesst sich
 * nicht abkuerzen (die Antwort ist schon unterwegs), die Auskunft darueber
 * sehr wohl.
 */
function cancelWork(cancel) {
  cancel();
  const button = $("work-cancel");
  if (button) {
    button.disabled = true;
    button.textContent = "Bricht ab …";
  }
  sayWork("Wartet noch auf die laufende Vorlage — die Antwort ist schon "
              + "unterwegs und lässt sich nicht zurückholen.");
}

/** Die Zeile im Arbeits-Kasten austauschen, ohne ihn neu aufzubauen.
 *
 * Neu gebaut ginge auch und faenge die Uhr jedes Mal wieder bei 0 an — bei
 * sechsundfuenfzig Schritten also eine Uhr, die nie ueber drei Sekunden kommt
 * und damit nichts mehr sagt. */
function sayWork(text) {
  if (workLine) workLine.textContent = text;
}

let autonameCancel = false;

/** Treibt einen Benenn-Durchgang: einmal starten, dann Schritt fuer Schritt.
 *
 * **Die Schleife steht hier und nicht in der Bruecke, damit es ein Abbrechen
 * gibt.** Als EIN Aufruf blockierte der Durchgang bei sechsundfuenfzig Items
 * knapp drei Minuten, und von aussen laesst sich das nicht stoppen: ein
 * Abbruch-Flag brauchte einen zweiten Aufruf NEBEN dem laufenden.
 *
 * Entschieden wird trotzdem drueben — die Seite fragt nur nach dem naechsten
 * Schritt und zeigt an, was zurueckkommt. Der Zustand (was ist offen, was ist
 * benannt) liegt vollstaendig in der Bruecke.
 */
async function scanAutonameRun(data) {
  autonameCancel = false;
  await callScan("scan_autoname_start", data);
  // Kein Durchgang in der Momentaufnahme heisst: abgelehnt (LLM aus, nichts
  // mit Vorlage). Die Statuszeile sagt bereits, warum.
  if (!SC.autoname) return;
  showWork("Items benennen", "", () => { autonameCancel = true; });
  try {
    while (SC.autoname && SC.autoname.open > 0 && !autonameCancel) {
      const a = SC.autoname;
      sayWork("Vorlage " + (a.done + 1) + " von " + a.total
                  + " — " + a.renamed + " benannt");
      await callScan("scan_autoname_step", null);
    }
  } finally {
    hideWait();
    await callScan("scan_autoname_end", {cancelled: autonameCancel});
  }
}

/** Wie `withWait`, nur fuer Aufrufe, die selbst RECHNEN statt auf ENTER zu warten.
 *
 * `kind` waehlt denselben Kanal, den der Aufruf ohnehin haette: `scan` ersetzt
 * die Scan-Momentaufnahme, `ask` fragt nur. Der Einstellungen-Reiter braucht
 * den zweiten — seine Antwort ist keine Momentaufnahme, und ueber `callScan`
 * geholt zerschoesse sie den Scans-Reiter.
 */
async function withWork(kind, name, data, title, text) {
  showWork(title, text);
  try {
    return kind === "scan" ? await callScan(name, data) : await ask(name, data);
  } finally {
    hideWait();
  }
}

/** Ruft eine blockierende Methode und zeigt so lange, worauf gewartet wird.
 *
 * `kind` waehlt den Kanal, den der Aufruf ohnehin haette: `call` ersetzt die
 * Momentaufnahme, `tool` zeichnet den Reiter neu, `ask` fragt nur. Das
 * Overlay aendert daran nichts — es legt sich nur davor.
 */
async function withWait(kind, name, data) {
  showWait(name);
  try {
    return kind === "call" ? await call(name, data)
         : kind === "tool" ? await callTool(name, data)
         : await ask(name, data);
  } finally {
    hideWait();
  }
}

/* `command` steht nur, wo es in der Konsole wirklich einen gleichnamigen
 * Befehl gibt (Punkte-Menü: check, fix, reclick). Hier standen auch „rec",
 * „points" und „color" — Wörter, die die Konsole gar nicht kennt. */
const TOOLS = [
  {key: "recording", name: "Sequenz aufnehmen", scopeKind: "new",
   short: "Echtes Spielen als neue Sequenz aufzeichnen",
   words: "aufnahme record hotkey"},
  {key: "check", name: "Bestand prüfen", command: "check", scopeKind: "inventory",
   short: "Fehler und unvollständige Verknüpfungen finden",
   words: "diagnose fehler"},
  {key: "points", name: "Punkte verwalten", scopeKind: "sequence",
   short: "Aufnehmen, nachmessen, umbenennen und sicher löschen",
   words: "punkt"},
  // `none` ist kein fehlender Wert, sondern eine eigene Aussage: dieses
  // Werkzeug MISST nur den Bildschirm und schreibt nirgends hin. Es stand hier
  // auf „bestand" und war damit schlicht falsch — und die Zeile wurde als
  // einzige gar nicht erst gezeichnet, womit die Unwahrheit nicht auffiel.
  {key: "colors", name: "Farben analysieren", scopeKind: "none",
   short: "Pixel und häufigste Bildschirmfarben sichtbar machen",
   words: "farbe pixel"},
  {key: "calibrate", name: "Kalibrieren", command: "fix", scopeKind: "inventory",
   short: "Koordinaten an ein neues Bildschirm-Layout anpassen",
   words: "kalibrierung verschoben versatz monitor"},
  {key: "reclick", name: "Punkte nachklicken", command: "reclick", scopeKind: "sequence",
   short: "Sequenz einmal abspielen, geänderte Klickstellen neu setzen",
   words: "klick-runde nachklicken update"},
];

/** Kleine, lokale Linien-Icons. Keine Schriftzeichen und keine externe Datei:
 *  dadurch bleiben Strichstärke und Ausrichtung in jedem System identisch. */
function toolsIcon(kind) {
  const paths = {
    recording: ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18", "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8"],
    check: ["M9 11l2 2 4-5", "M12 3a9 9 0 1 0 9 9", "M16 4l5-1-1 5"],
    calibrate: ["M12 2v4M12 18v4M2 12h4M18 12h4", "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8"],
    reclick: ["M5 3l12 9-6 1 3 6-3 2-3-6-4 4z"],
    points: ["M12 2v5M12 17v5M2 12h5M17 12h5", "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8"],
    colors: ["M12 3c-4 4-7 7-7 11a7 7 0 0 0 14 0c0-4-3-7-7-11z", "M9 15h6"],
    info: ["M12 11v6M12 7h.01", "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20"],
    ok: ["M4 12l5 5L20 6"],
    error: ["M6 6l12 12M18 6L6 18"],
    hint: ["M12 3L2 21h20z", "M12 9v5M12 18h.01"],
    folder: ["M3 6h7l2 2h9v11H3z"],
  };
  const svg = svgEl("svg", {class: "tools-symbol", viewBox: "0 0 24 24",
    fill: "none", stroke: "currentColor", "stroke-width": "1.8",
    "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true"});
  for (const d of paths[kind] || paths.info) svg.appendChild(svgEl("path", {d}));
  return svg;
}

/* **Ein Werkzeug hat EINEN Namen.** Der Kopf trug seinen eigenen: links in der
 * Liste stand „Bestand prüfen", rechts darüber „Setup prüfen" — und
 * „Kalibrieren" hiess drüben „Koordinaten kalibrieren". Man fragt sich dann,
 * ob man im richtigen Werkzeug gelandet ist. Der Name kommt deshalb aus
 * `TOOLS`, derselben Zeile, aus der die Liste ihn liest. */
function toolsHeader(key, text) {
  const tool = TOOLS.find((w) => w.key === key) || {name: key};
  return el("section", {class: "tools-hero " + key},
    el("div", {class: "tools-hero-icon"}, toolsIcon(key)),
    el("div", {class: "tools-hero-copy"},
      el("div", {class: "tools-kicker"}, "WERKZEUG"),
      el("h2", {}, tool.name),
      el("p", {}, text)));
}

function toolsInfo(title, text) {
  // Erklaerungen bleiben aus dem Arbeitsfluss, bis jemand sie braucht. Das
  // Studio verwendet dafuer bereits ueberall dasselbe kleine i; ein eigener
  // Infokasten im Werkzeuge-Reiter war nicht nur unruhig, sondern drueckte bei
  // schmaler Mitte auch die eigentlichen Bedienelemente zusammen.
  //
  // **Der Titel steht daneben, nicht im Tooltip.** Bis hierher wurde er zum
  // `title`-Attribut gemacht, und uebrig blieb ein nackter Kreis in der
  // Flaeche — an zwoelf Stellen, in „pruefen" und „kalibrieren" mitten im
  // Leeren, wo er wie ein Rest aussah. Ueberall sonst im Studio haengt ein ⓘ an
  // einer BESCHRIFTUNG (`labeled()`), und die ist es, die sagt, worueber
  // es sich lohnt nachzufragen. Eine Zeile kleiner Schrift kostet die Breite
  // nicht, um die es dem Kompakt-Umbau ging — ein Kasten waere das gewesen.
  // **Der Kasten hiess `tools-info-compact info`** — und `.info` ist der runde
  // ⓘ-Knopf: 13 px breit, `flex:none`, zentriert. Der Kasten erbte dessen
  // Gestalt, war 13 px breit statt so breit wie die Spalte, und sein Inhalt
  // stand mittig darüber hinaus — nach links aus dem Fenster heraus. Dieselbe
  // Falle wie einmal beim Status („Zustandsklassen bekommen ein Präfix"), nur
  // hier unsichtbar, solange der Kasten NUR das ⓘ enthielt: 13 px sahen dann
  // richtig aus.
  //
  // Das `kind`-Argument ist ersatzlos weg statt auf `art-…` umgeschrieben: es
  // hatte in zwölf Aufrufen keinen einzigen Nutzer und in der CSS-Datei keine
  // einzige Variante. Ein Präfix hätte einen toten Zweig gepflegt.
  return el("div", {class: "tools-info-compact"},
    el("span", {class: "with-info"}, title, info(text, "tool-" + title)));
}

/** Die Zeile „worauf wirkt das hier" — als eigener Baustein, damit sie an jedem
 *  Werkzeug gleich aussieht und keines sie vergessen kann. */
function toolsScope(key) {
  const w = TOOLS.find(x => x.key === key);
  const boxEl = el("div", {class: "tools-scope"});
  if (w && w.scopeKind === "new") {
    boxEl.classList.add("single");
    boxEl.append(el("span", {class: "tools-scope-badge"}, "Bezug"),
      el("span", {}, "eine neue Sequenz — die offene Sequenz "),
      el("b", {}, W ? W.sequence : "—"),
      el("span", {}, " bleibt unverändert"));
    return boxEl;
  }
  if (w && w.scopeKind === "none") {
    boxEl.classList.add("single");
    boxEl.append(el("span", {class: "tools-scope-badge"}, "Bezug"),
      el("span", {}, "nichts — es misst nur den Bildschirm und ändert keine Datei"));
    return boxEl;
  }
  if (!w || w.scopeKind === "inventory") {
    boxEl.append(el("span", {class: "tools-scope-badge"}, "Bezug"),
      el("span", {}, "alle gespeicherten Sequenzen und Scans, nicht nur die offene"));
    return boxEl;
  }
  boxEl.classList.add("single");
  boxEl.append(el("span", {class: "tools-scope-badge"}, "Bezug"),
    el("span", {}, "die offene Sequenz "),
    el("b", {}, W ? W.sequence : "—"),
    el("span", {class: "hint"}, W ? " (" + W.file + ")" : ""));
  if (W && W.open)
    boxEl.append(el("span", {class: "kind-warn"}, " — ungespeichert"));
  return boxEl;
}

async function renderTools(fresh) {
  const answer = await ask("tool_data");
  if (!answer || view !== "tools") return;
  W = answer;
  for (const u of W.scope)
    if (toolsScopeState[u.key] === undefined) toolsScopeState[u.key] = u.default_value;
  if (fresh) { toolsReport = null; toolsColorQuestion = null; }
  const memo = rememberFocus();
  toolsRenderLeft();
  toolsRenderMiddle();
  toolsRenderRight();
  restoreFocus(memo);
}

// Werkzeuge, die die Punkte der Sequenz aendern. Die stehen in `sequence.json`
// — also im Editor-Zustand `S`, den `ask()` nicht anfasst.
const TOOL_POINT_COMMANDS = new Set(["tool_point_capture", "tool_point_set",
  "tool_point_delete", "tool_points_prune"]);

/** Ein Werkzeug-Befehl. Antwort ist ein Ergebnis, KEINE Momentaufnahme —
 *  deshalb `ask()` und danach neu zeichnen, statt `S` zu ersetzen. */
async function callTool(name, data) {
  const answer = await ask(name, data);
  if (!answer) return null;
  // **Die Punkte gehoeren der Sequenz, nicht dem Reiter.** Ohne das Nachholen
  // stand ein hier geloeschter Punkt im Editor weiter in der Liste, der
  // Ungespeichert-Punkt fehlte — und weil dieser Reiter keinen Speichern-Knopf
  // hat, sah das Loeschen aus, als haette es nicht gewirkt. Beim Schliessen
  // landete es dann nur in der Notsicherung.
  const points = TOOL_POINT_COMMANDS.has(name) && answer.ok;
  if (points) await call("snapshot");
  if (answer.message)
    setStatus({text: answer.message + (points && S && S.dirty
                ? " Noch nicht gespeichert — im Editor speichern." : ""),
               kind: answer.kind || (answer.ok ? "ok" : "err")});
  await renderTools();
  return answer;
}

function toolsRenderLeft() {
  const target = $("tools-left");
  // Hier stand „offene Sequenz <Name>". Der Block hatte einen Grund: die
  // Kopfleiste blendete ihre Sequenz-Bedienelemente in diesem Reiter aus, und
  // damit war auch der Name weg — bei der Klick-Runde genau die Frage, die man
  // sich stellt. Seit die AUSWAHL in jedem Reiter steht, ist der Grund weg und
  // der Name stand dreimal gleichzeitig auf dem Schirm: oben in der Auswahl,
  // hier, und in der Bezugszeile des Werkzeugs. Von den dreien ist die
  // Bezugszeile die genaueste — sie sagt nicht nur WELCHE Sequenz offen ist,
  // sondern ob das Werkzeug sie überhaupt meint.
  const head = el("div", {class: "section"},
    el("span", {class: "heading"}, "WERKZEUGE"));
  const listEl = el("div", {class: "section growing", style: "gap:6px"});
  for (const w of TOOLS) {
    const button = el("button", {
      class: "tools-nav " + w.key + (toolsOpenKey === w.key ? " on" : ""),
      onclick: () => toolsOpen(w.key),
      // Der Konsolen-Befehl steht im Tooltip — wer das Werkzeug aus dem
      // Punkte-Menue kennt, findet es so wieder. Als Marke neben dem Titel
      // drueckte er jeden Namen auf zwei Zeilen („Sequenz / aufnehmen"), und
      // wer nur das Fenster benutzt, las ein Wort, das ihm nichts sagt.
      title: w.short + (w.command ? " · in der Konsole: Punkte-Menü (CTRL+ALT+P) → "
                                    + w.command : ""),
    }, el("span", {class: "tools-nav-icon"}, toolsIcon(w.key)),
       el("span", {class: "tools-nav-copy"},
         el("span", {class: "tools-nav-title"}, w.name),
         el("span", {class: "tools-nav-short"}, w.short)),
       el("span", {class: "tools-nav-arrow"}, "›"));
    listEl.appendChild(button);
  }
  listEl.appendChild(toolsInfo("Slots exakt reparieren",
    "CTRL+ALT+N → Slots → repair misst die Flächen pixelgenau neu."));
  target.replaceChildren(head, listEl);
  applyHelps(target);
}

/** Ein Werkzeug öffnen — auch als Sprungziel aus dem Editor heraus. */
function toolsOpen(key) {
  if (!TOOLS.some(w => w.key === key)) return;
  toolsOpenKey = key;
  if (view !== "tools") {
    setView("tools", true);
    return;
  }
  toolsRenderMiddle();
  toolsRenderRight();
  toolsRenderLeft();
}

function toolsRenderMiddle() {
  const target = $("tools-middle");
  const content = toolsOpenKey === "recording" ? toolsBuildRecording()
    : toolsOpenKey === "check" ? toolsBuildCheck()
    : toolsOpenKey === "points" ? toolsBuildPoints()
    : toolsOpenKey === "colors" ? toolsBuildColors()
    : toolsOpenKey === "calibrate" ? toolsBuildCalib() : toolsBuildReclick();
  target.replaceChildren(...content);
  // Offene i-Texte ueberleben den Neuaufbau nach einer Werkzeug-Aktion.
  applyHelps(target);
}

/* ------------------------------------------------------------------ Prüfen */

function toolsBuildCheck() {
  const out = [toolsHeader("check",
    "Findet Fehler in allen gespeicherten Sequenzen und Scans.")];
  out.push(toolsScope("check"));
  out.push(toolsInfo("Was wird geprüft?",
    "Fehlende Bilder, Items ohne Erkennung, tote Verweise und Stellen ausserhalb der Monitore. " +
      "Geprüft wird der gespeicherte Stand."));
  out.push(el("div", {class: "tools-action row"},
    el("button", {class: "btn primary tools-main-action", onclick: toolsCheck},
      toolsIcon("check"), el("span", {}, "Jetzt prüfen"))));

  if (!toolsReport) return out;
  if (!toolsReport.ok) {
    out.push(el("p", {class: "kind-err"}, toolsReport.message || "Prüfung fehlgeschlagen."));
    return out;
  }
  if (!toolsReport.findings.length) {
    out.push(el("div", {class: "tools-success"}, toolsIcon("ok"),
      el("div", {}, el("b", {}, "Alles in Ordnung"),
        el("span", {}, toolsReport.checked.length + " Bereiche ohne Befund geprüft."))));
    return out;
  }
  out.push(el("div", {class: "tools-metrics"},
    toolsMetric(String(toolsReport.errors || 0), "Fehler", "error"),
    toolsMetric(String(toolsReport.hints || 0), toolsReport.hints===1?"Hinweis":"Hinweise", "hint"),
    toolsMetric(String(toolsReport.checked.length), "Bereiche", "neutral")));
  // Fehler zuerst: „laeuft so nicht" schlaegt „ist vermutlich nicht gewollt".
  for (const level of ["error", "hint"]) {
    const match = toolsReport.findings.filter(b => b.level === level);
    if (!match.length) continue;
    out.push(el("h3", {style: "margin-top:16px"},
      level === "error" ? "Fehler (" + match.length + ")"
                         : "Hinweise (" + match.length + ")"));
    for (const b of match) out.push(toolsFinding(b, level));
  }
  return out;
}

/* ------------------------------------------------------ Punkte verwalten */

function toolsBuildPoints() {
  const out = [toolsHeader("points",
    "Jede Änderung gilt für alle Blöcke, die den Punkt benutzen.")];
  out.push(toolsScope("points"));
  const points = (W && W.points) || [];
  if (!points.some(p => p.id === toolsPointId)) toolsPointId = points.length ? points[0].id : null;
  const point = points.find(p => p.id === toolsPointId);
  const newName = el("input", {placeholder: "Name des neuen Punkts", value: "Neuer Punkt",
    autocomplete: "off"});
  out.push(el("div", {class: "tools-action grid2"}, newName,
    el("button", {class: "btn primary", onclick: async () => {
      setStatus({kind: "info", text: "Ins Spiel wechseln, Maus platzieren und ENTER drücken …"});
      const a = await withWait("tool", "tool_point_capture",
                                {name: newName.value});
      if (a && a.ok) toolsPointId = a.point_id;
    }}, "＋ Neuen Punkt aufnehmen")));
  if (!point) {
    out.push(el("p", {class: "empty"}, "Noch keine Punkte in dieser Sequenz."));
    return out;
  }
  // Die Reste einer Aufnahme in einem Griff — statt einzeln zu suchen, was
  // 0× dasteht. STRG+Z im Editor holt sie zurueck.
  const unusedCount = points.filter((p) => !p.usages.length).length;
  if (unusedCount) {
    out.push(el("div", {class: "tools-action row"},
      el("button", {class: "btn quiet danger", id: "tools-points-prune",
        onclick: () => callTool("tool_points_prune")},
        unusedCount + " ungenutzte löschen"),
      el("span", {class: "small"}, "Punkte ohne einen einzigen Verweis")));
  }
  out.push(selection("Punkt", points.map(p => ({value: p.id,
    text: "#" + p.id + " " + p.name + " (" + p.x + ", " + p.y + ")"})), point.id,
    (v) => { toolsPointId = Number(v); toolsRenderMiddle(); toolsRenderRight(); }));
  const setter = (field, value) => callTool("tool_point_set",
    {point_id: point.id, field: field, value: value});
  out.push(field("Name", point.name, (v) => setter("name", v)));
  out.push(el("div", {class: "grid2"},
    numberField("X", point.x, (v) => setter("x", v), {step: "1"}),
    numberField("Y", point.y, (v) => setter("y", v), {step: "1"})));
  out.push(color_swatch("Gespeicherte Farbe", point.color ? hexColor(point.color) : "",
    (v) => setter("color", v)));
  out.push(el("div", {class: "row", style: "gap:8px;flex-wrap:wrap"},
    el("button", {class: "btn", onclick: () => callTool("tool_point_show",
      {point_id: point.id})}, icon("target"), "Zeigen & Farbe prüfen"),
    el("button", {class: "btn", onclick: () => withWait("tool",
      "tool_point_capture", {point_id: point.id})}, icon("crosshair"), "Neu messen"),
    // Ausdruecklich ein Boolean, nicht die Anzahl: die Absicht ist „gesperrt,
    // SOLANGE er benutzt wird" — als Zahl gelesen hiess sie das Gegenteil.
    el("button", {class: "btn danger", disabled: point.usages.length > 0,
      title: point.usages.length ? "Erst die aufgeführten Verwendungen entfernen" : "",
      onclick: () => callTool("tool_point_delete", {point_id: point.id})},
      "Löschen")));
  if (point.usages.length) out.push(el("p", {class: "hint"},
    "Löschen ist gesperrt: Dieser Punkt wird noch " + point.usages.length + "× verwendet."));
  return out;
}

/* ------------------------------------------------------ Farben analysieren */

function toolsBuildColors() {
  const out = [toolsHeader("colors",
    "Farbe an einer Stelle oder die häufigsten Farben eines Bereichs.")];
  // Fuenf Werkzeuge trugen ihre Bezugszeile, dieses nicht — obwohl „jedes
  // Werkzeug sagt, WORAUF es wirkt" die Regel des Reiters ist. Gerade hier ist
  // die Antwort die beruhigende: es fasst nichts an.
  out.push(toolsScope("colors"));
  out.push(toolsInfo("Aufnahme ohne Studio im Bild",
    "Nach dem Klick ins Spiel wechseln. Punkt und Vollbild starten mit ENTER; bei einer Region " +
    "werden obere linke und untere rechte Ecke jeweils mit ENTER bestätigt."));
  const startBtn = async (kind) => {
    setStatus({kind: "info", text: "Ins Spiel wechseln und mit ENTER bestätigen …"});
    toolsColorAnalysis = await withWait("tool", "tool_colors", {kind: kind});
    toolsRenderMiddle(); toolsRenderRight();
  };
  // `button-pair`, nicht `grid3`: drei feste Spalten liefen bei schmaler Mitte
  // rechts aus dem Bild („Vollbild analysiere…“); das Knopfpaar bricht um.
  out.push(el("div", {class: "button-pair tools-action"},
    el("button", {class: "btn primary", onclick: () => startBtn("point")}, "Pixel unter Maus"),
    el("button", {class: "btn", onclick: () => startBtn("region")}, "Bereich analysieren"),
    el("button", {class: "btn", onclick: () => startBtn("fullscreen")}, "Vollbild analysieren")));
  if (toolsColorAnalysis && !toolsColorAnalysis.ok)
    out.push(el("p", {class: "kind-err"}, toolsColorAnalysis.message || "Analyse fehlgeschlagen."));
  if (toolsColorAnalysis && toolsColorAnalysis.ok) {
    const listEl = el("div", {class: "tools-color-list"});
    for (const f of toolsColorAnalysis.colors || []) listEl.appendChild(el("div", {class: "tools-color-row"},
      el("span", {class: "tools-color-sample", style: "background:" + f.hex}),
      el("b", {class: "mono"}, f.hex),
      el("span", {}, "RGB " + f.rgb.join(", ")),
      el("span", {class: "grow hint"}, f.name || ""),
      el("span", {class: "mono"}, f.share_pct + "%")));
    out.push(listEl);
  }
  return out;
}

/* --------------------------------------------------------------- Aufnehmen */

function toolsNewRecordingName() {
  const d = new Date();
  // Ein Name, den man stehen lassen kann; der Ordner wird daraus abgeleitet.
  return "Aufnahme " + pad2(d.getHours()) + ":" + pad2(d.getMinutes()) + ":" + pad2(d.getSeconds());
}

function toolsBuildRecording() {
  if (!toolsRecordingName) toolsRecordingName = toolsNewRecordingName();
  const out = [toolsHeader("recording",
    "Einmal vorspielen, jeder Klick und Tastendruck wird ein Block.")];
  out.push(toolsScope("recording"));

  const form = el("div", {class: "tools-recording-form"});
  const name = el("input", {value: toolsRecordingName, autocomplete: "off",
    disabled: toolsRecordingStarted});
  name.addEventListener("input", () => { toolsRecordingName = name.value; });
  const cycles = el("input", {type: "number", min: "0", step: "1",
    value: String(toolsRecordingCycles), disabled: toolsRecordingStarted});
  cycles.addEventListener("input", () => { toolsRecordingCycles = Math.max(0, Number(cycles.value) || 0); });
  const note = el("textarea", {rows: "3", disabled: toolsRecordingStarted,
    placeholder: "optional — wofür ist diese Sequenz?"}, toolsRecordingDescription);
  note.addEventListener("input", () => { toolsRecordingDescription = note.value; });
  form.append(
    el("label", {class: "field"}, "Name", name),
    el("label", {class: "field"}, "Zyklen · 0 = endlos", cycles),
    el("label", {class: "field tools-recording-note"}, "Notiz", note));
  out.push(form);

  const stamp = el("div", {class: "tools-recording-state" +
    (toolsRecordingStarted ? " running" : "")},
    el("span", {class: "tools-rec-point"}),
    el("div", {}, el("b", {}, toolsRecordingStarted ? "Aufnahme läuft" : "Bereit zur Aufnahme"),
      el("span", {}, toolsRecordingStarted
        ? "Jetzt im Spiel vorspielen. Beenden mit CTRL+ALT+J oder „Stoppen“."
        : "Starten, ins Spiel wechseln und einmal vorspielen.")));
  const action = el("button", {
    class: "btn " + (toolsRecordingStarted ? "danger" : "primary") + " tools-recording-button",
    onclick: toolsRecordingStarted ? toolsStopRecording : toolsStartRecording,
  }, icon(toolsRecordingStarted ? "stop" : "record"),
     toolsRecordingStarted ? "Aufnahme stoppen" : "Aufnahme starten");
  stamp.appendChild(action);
  out.push(stamp);

  const output = el("div", {class: "tools-recording-output", id: "tools-recording-output"});
  out.push(output);
  toolsFillRecordingOutput(output);

  out.push(el("div", {class: "tools-subheader"}, "HOTKEYS WÄHREND DER AUFNAHME"));
  out.push(toolsKeyTable((W && W.recording_keys) || []));
  out.push(toolsInfo("TUI bleibt verfügbar",
    "CTRL+ALT+J nimmt auch ohne Studio auf. Name und Zyklen fragt dann die Konsole."));
  return out;
}

async function toolsStartRecording() {
  const name = toolsRecordingName.trim();
  if (!name) {
    setStatus({text: "Bitte zuerst einen Namen eingeben.", kind: "err"});
    return;
  }
  const answer = await ask("recording_start", {
    name: name, cycles: toolsRecordingCycles, description: toolsRecordingDescription});
  if (!answer) return;
  setStatus({text: answer.message || "", kind: answer.ok ? "ok" : "err"});
  if (!answer.ok) return;
  toolsRecordingName = answer.name || name;
  toolsRecordingStarted = true;
  toolsRecordingLive = {active: true, paused: false, count: 0, events: []};
  toolsWatchRecording();
  toolsRenderMiddle();
  toolsRenderRight();
  toolsStartRecordingLive();
}

/** Drei feste Zeilen statt eines wachsenden Logs: neuestes Ereignis unten. */
function toolsFillRecordingOutput(target, live = toolsRecordingLive, started = toolsRecordingStarted) {
  if (!target) return;
  const data = live || {};
  const events = Array.isArray(data.events) ? data.events.slice(-3) : [];
  const headText = data.paused ? "PAUSIERT" : started ? "LIVE" : "LETZTE EREIGNISSE";
  target.replaceChildren(el("div", {class: "tools-output-header"},
    el("span", {}, headText),
    el("span", {class: "tools-output-counter"}, countText(data.count || 0, "Ereignis", "Ereignisse"))));
  const rows = el("div", {class: "tools-output-rows"});
  if (!events.length) {
    rows.appendChild(el("div", {class: "tools-output-empty"},
      started ? "Warte auf das erste Ereignis …" : "Noch nichts aufgenommen."));
  } else {
    events.forEach((e, i) => {
      const color = e.color
        ? el("span", {class: "tools-output-color",
            style: "color:rgb(" + e.color.join(",") + ")"}, "█") : null;
      rows.appendChild(el("div", {class: "tools-output-row" +
          (i === events.length - 1 ? " new" : "")},
        el("span", {class: "tools-output-nr"}, String(e.number || "")),
        el("span", {class: "tools-output-text"}, e.text || "—"),
        el("span", {class: "tools-output-time"}, e.time || ""),
        el("span", {class: "tools-output-color-text"}, color, e.color_text || "")));
    });
  }
  target.appendChild(rows);
  // Gezaehlt, nicht aufgezeichnet: wer im Spiel rechts geklickt hat, soll es
  // hier sehen und nicht erst an der Sequenz merken, dass ein Schritt fehlt.
  if (data.right_clicks) {
    target.appendChild(el("div", {class: "hint rc-hint"},
      countText(data.right_clicks, "Rechtsklick", "Rechtsklicks") + " nicht aufgezeichnet — der Autoclicker "
      + "kann keine ausführen."));
  }
}

function toolsStartRecordingLive() {
  const number = ++toolsRecordingLivePoll;
  const read = async () => {
    if (number !== toolsRecordingLivePoll || !toolsRecordingStarted) return;
    const status = await ask("recording_status");
    if (status) {
      toolsRecordingLive = status;
      toolsFillRecordingOutput($("tools-recording-output"));
    }
    setTimeout(read, 300);
  };
  setTimeout(read, 150);
}

async function toolsStopRecording() {
  const answer = await ask("recording_stop");
  if (!answer) return;
  setStatus({text: answer.message || "", kind: answer.ok ? "ok" : "err"});
  if (answer.ok) toolsWatchRecording(true);
}

/** Findet die vom Hauptprozess gespeicherte Datei und öffnet ihre fertigen Blöcke.
 *
 * **Gefragt wird erst, wenn es etwas zu finden gibt.** `sequence_list()` laedt
 * JEDE Sequenzdatei einzeln (Migration und Punkt-Aufloesung inklusive) — genau
 * deshalb zieht `render()` sie nicht nach. Der langsame Zweig rief sie
 * trotzdem im Sekundentakt, unbegrenzt, ab dem Druck auf „Aufnahme starten":
 * also waehrend der ganzen Aufnahme, und die dauert per Definition lange, weil
 * der Nutzer so lange im Spiel ist. Solange die Aufnahme laeuft, kann die Datei
 * aber gar nicht da sein — `stop_recording()` schreibt sie. Der billige
 * Live-Stand (eine kleine JSON-Datei) sagt, wann das so weit ist.
 *
 * Die Wartezeit selbst bleibt unbegrenzt: eine Stunde aufzunehmen ist erlaubt.
 * Begrenzt wird nur der Fall, in dem die Aufnahme NIE anlaeuft — dann hoert
 * niemand zu, und das ist eine Meldung wert statt eines stillen Dauerlaufs. */
function toolsWatchRecording(quick = false) {
  const number = ++toolsRecordingPoll;
  let attempts = 0;
  const poll = async () => {
    if (number !== toolsRecordingPoll || !toolsRecordingStarted) return;
    if (!quick) {
      // Laeuft sie noch, gibt es nichts zu holen: billig warten statt fragen.
      if (toolsRecordingLive && toolsRecordingLive.active) {
        attempts = 0;
        return void setTimeout(poll, 1000);
      }
      // Der Zaehler steht nur still, solange die Aufnahme laeuft (oben auf 0
      // gesetzt). Eine Minute Suchen ohne laufende Aufnahme heisst also
      // entweder „nie angelaufen" oder „gestoppt, aber nichts geschrieben" —
      // beides gehoert gesagt statt still weitergedreht.
      if (attempts >= 60) {
        toolsRecordingStarted = false;
        ++toolsRecordingLivePoll;
        toolsRenderMiddle();
        setStatus({text: "Keine laufende Aufnahme — hört der Hauptprozess zu?",
                     kind: "warn"});
        return;
      }
    }
    const listEl = (await ask("sequence_list")) || [];
    if (listEl.some(s => s.name === toolsRecordingName)) {
      toolsRecordingStarted = false;
      ++toolsRecordingLivePoll;
      if (!await switchSequence("load", {name: toolsRecordingName})) return;
      setView("editor");
      setStatus({text: "Aufnahme gespeichert — die erzeugten Blöcke sind geöffnet.", kind: "ok"});
      return;
    }
    attempts += 1;
    if (quick && attempts >= 12) {
      toolsRecordingStarted = false;
      ++toolsRecordingLivePoll;
      toolsRenderMiddle();
      setStatus({text: "Keine gespeicherte Aufnahme gefunden — wurde etwas aufgezeichnet?", kind: "warn"});
      return;
    }
    setTimeout(poll, quick ? 350 : 1000);
  };
  setTimeout(poll, quick ? 350 : 1000);
}

function toolsMetric(value, label, kind) {
  return el("div", {class: "tools-metric " + kind},
    el("strong", {}, value), el("span", {}, label));
}

function toolsFinding(b, level) {
  const boxEl = el("div", {class: "tools-finding " + level});
  boxEl.appendChild(el("div", {class: "tools-finding-icon"}, toolsIcon(level)));
  const copy = el("div", {class: "tools-finding-copy"},
    el("div", {class: "tools-area"}, b.area), el("div", {}, b.text));
  if (b.tip) copy.appendChild(el("div", {class: "hint", style: "white-space:normal"}, b.tip));
  boxEl.appendChild(copy);
  // Das Ziel des Befunds: Scan im Scans-Reiter, Block im Editor, Punkt in der
  // Liste. Ohne Ziel (unlesbare Datei) gibt es keinen Knopf — statt eines, der
  // nirgendwohin fuehrt.
  const t = b.target;
  const where = !t ? "" : t.view === "scans"
    ? (t.name ? "Im Scans-Reiter öffnen" : "Bibliothek öffnen")
    : (t.point !== undefined && t.point !== null) ? "Punkt zeigen" : "Block öffnen";
  if (t) boxEl.appendChild(el("div", {class: "tools-finding-jump"}, jumpButton(t, where)));
  return boxEl;
}

function toolsBuildChecked() {
  const head = el("div", {class: "section"},
    el("span", {class: "heading"}, "GEPRÜFT"));
  const listEl = el("div", {class: "section growing", style: "gap:4px"});
  if (!toolsReport || !toolsReport.ok) {
    listEl.appendChild(el("div", {class: "hint", style: "white-space:normal"},
      "Noch nichts geprüft."));
  } else {
    const clear = !toolsReport.findings.length;
    listEl.append(el("small",{},clear ? "Keine Befunde." : "Prüfumfang · Befunde stehen in der Mitte."));
    for (const b of toolsReport.checked)
      listEl.appendChild(el("div", {class: "tools-checked"}, clear ? toolsIcon("ok") : null, el("span", {}, b)));
  }
  return [head, listEl];
}

async function toolsCheck() {
  setStatus({text: "Prüfe…", kind: "info"});
  toolsReport = await ask("tool_check");
  if (!toolsReport) return;
  const n = toolsReport.errors || 0, h = toolsReport.hints || 0;
  setStatus({
    text: !toolsReport.ok ? (toolsReport.message || "Prüfung fehlgeschlagen.")
        : (n || h) ? n + " Fehler, " + countText(h, "Hinweis", "Hinweise") + "."
        : "Alles in Ordnung.",
    kind: !toolsReport.ok || n ? "err" : h ? "warn" : "ok",
  });
  toolsRenderMiddle();
  // **Auch rechts.** Hier stand nur `toolsRenderMiddle()`, und damit blieb in der
  // rechten Spalte „Noch nichts geprüft." stehen, während in der Mitte längst
  // der Bericht lag. Ausgerechnet dort: die Spalte listet, WAS geprüft wurde,
  // und ohne sie ist „Alles in Ordnung" eine Behauptung — genau die Begründung,
  // mit der sie gebaut wurde. Jeder andere Werkzeug-Befehl zeichnet beides
  // (`callTool` über `renderTools`); dieser eine ging seinen eigenen
  // Weg, weil er `ask()` direkt ruft.
  toolsRenderRight();
}

/* ------------------------------------------------------------- Kalibrieren */

function toolsBuildCalib() {
  const K = (W && W.calibration) || {};
  const out = [toolsHeader("calibrate",
    "Einen Punkt neu anfahren, alle anderen Stellen ziehen mit.")];
  out.push(toolsScope("calibrate"));
  out.push(toolsInfo("Wann brauche ich das?",
    "Nach geänderten Monitoren oder Auflösung. Punkt 1 verschiebt alles, Punkt 2 passt bei " +
      "Bedarf die Grösse an."));

  if (!W || !W.points.length) {
    out.push(el("p", {class: "kind-err"}, "Keine Punkte vorhanden — es gibt nichts zu kalibrieren."));
    return out;
  }

  out.push(toolsRefRow(1, K.ref1));
  // Der zweite Punkt erst anbieten, wenn der erste steht: ohne Verschiebung
  // gibt es keine Skalierung, und zwei leere Felder nebeneinander sehen aus,
  // als muesste man beide ausfuellen.
  if (K.ref1) {
    out.push(toolsInfo("Zweiter Referenzpunkt",
      "Nur bei geänderter Auflösung. Möglichst weit weg vom ersten Punkt."));
    out.push(toolsRefRow(2, K.ref2));
  }

  if (K.ref1) {
    out.push(el("div", {class: "tools-subheader"}, "BERECHNETE VERSCHIEBUNG"));
    const v = K.offset || {x: 0, y: 0};
    const values = el("div", {class: "tools-metrics"},
      toolsMetric(toolsSign(v.x), "X-Versatz", "neutral"),
      toolsMetric(toolsSign(v.y), "Y-Versatz", "neutral"));
    if (K.scaling && (K.scaling.x !== 1 || K.scaling.y !== 1))
      values.appendChild(toolsMetric(K.scaling.x + "×" + K.scaling.y,
        "Skalierung X/Y", "hint"));
    out.push(values);
    out.push(toolsOffsetFields(v));
    if (K.identity)
      out.push(el("p", {class: "kind-warn"},
        "Der Transform ändert nichts — der Punkt sitzt schon richtig."));
    out.push(toolsScopeBox());
    const strip = el("div", {style: "display:flex;gap:8px;margin-top:14px"});
    strip.appendChild(el("button", {
      class: "btn primary", disabled: !!K.identity,
      onclick: () => callTool("calib_apply", {...toolsScopeState}),
    }, "Umrechnen und speichern"));
    strip.appendChild(el("button", {
      class: "btn", onclick: () => callTool("calib_cancel"),
    }, "Verwerfen"));
    out.push(strip);
    out.push(toolsInfo("Sicherung und laufende Sequenz",
      "Vorher wird ein Export-ZIP als Sicherung angelegt. Während eines Laufs gesperrt."));
  }
  return out;
}

function toolsSign(n) { return (n > 0 ? "+" : "") + n; }

function toolsColor(rgb) {
  return el("span", {class: "tools-color",
                     style: "background:rgb(" + rgb.join(",") + ")"});
}

/** Die Rueckfrage bei abweichender Farbe: beide Farben nebeneinander, dann
 *  entscheiden. Gesperrt wird nichts — manchmal hat sich das Spiel geaendert und
 *  die neue Farbe ist die richtige. Es soll nur nicht aus Versehen gehen. */
function toolsBuildColorQuestion() {
  const f = toolsColorQuestion;
  const boxEl = el("div", {class: "tools-color-question"});
  boxEl.appendChild(el("div", {class: "kind-warn"}, f.message));
  const series = el("div", {class: "tools-color-series"});
  series.append(el("span", {class: "hint"}, "gespeichert"), toolsColor(f.expected),
               el("span", {class: "hint"}, "dort gemessen"), toolsColor(f.measured),
               el("span", {class: "hint"},
                  "(" + f.position[0] + ", " + f.position[1] + ")"));
  boxEl.appendChild(series);
  const strip = el("div", {style: "display:flex;gap:8px"});
  strip.appendChild(el("button", {
    class: "btn", onclick: async () => {
      const n = f.number, id = f.point_id;
      toolsColorQuestion = null;
      // Auch „Trotzdem setzen" misst die Stelle NEU — calib_reference wartet
      // in jedem Fall auf ENTER. Ohne den Hinweis sieht der Knopf aus, als
      // habe er nichts getan.
      await withWait("tool", "calib_reference",
                      {number: n, point_id: id, confirmed: true});
    },
  }, "Trotzdem setzen"));
  strip.appendChild(el("button", {
    class: "btn primary", onclick: () => {
      toolsColorQuestion = null;
      setStatus({text: "Verworfen — nichts gesetzt.", kind: "info"});
      renderTools();
    },
  }, "Nochmal anfahren"));
  boxEl.appendChild(strip);
  boxEl.appendChild(el("div", {class: "hint", style: "white-space:normal"},
    "Nur „Trotzdem setzen“, wenn sich das Spiel hier geändert hat. Ein falscher Punkt " +
      "verschiebt alle Stellen."));
  return boxEl;
}

/** Der Punkt mit dem groessten Abstand zum ersten Referenzpunkt.
 *
 * Zwei nah beieinander liegende Punkte machen die Skalierung unbrauchbar: der
 * Messfehler der Maus (ein paar Pixel) verteilt sich dann auf eine kurze
 * Strecke und wird zum Faktor hochgerechnet. */
function toolsFarthestPoint(ref1) {
  let best = W.points[0], wide = -1;
  for (const p of W.points) {
    if (ref1 && p.id === ref1.point_id) continue;
    const d = Math.hypot(p.x - (ref1 ? ref1.old[0] : 0), p.y - (ref1 ? ref1.old[1] : 0));
    if (d > wide) { wide = d; best = p; }
  }
  return best.id;
}

/** Eine Referenzpunkt-Zeile: welchen Punkt, und der Knopf zum Anfahren. */
function toolsRefRow(number, placed) {
  const boxEl = el("div", {class: "tools-ref"});
  boxEl.appendChild(el("div", {class: "tools-area"},
    number === 1 ? "1. Referenzpunkt (Verschiebung)"
                 : "2. Referenzpunkt (Skalierung, optional)"));
  const choice = el("select");
  for (const p of W.points)
    choice.appendChild(el("option", {value: String(p.id)},
      "#" + p.id + " " + p.name + " (" + p.x + ", " + p.y + ")"));
  if (placed) choice.value = String(placed.point_id);
  // Der zweite Punkt soll WEIT weg vom ersten liegen — genau das steht als
  // Hinweis darueber. Der erste Eintrag der Liste ist aber der erste Punkt
  // selbst, und den lehnt die Bruecke ab: ein Vorschlag, der garantiert eine
  // Fehlermeldung ergibt, ist schlimmer als gar keiner.
  else if (number === 2) choice.value = String(toolsFarthestPoint(W.calibration.ref1));
  boxEl.appendChild(choice);
  boxEl.appendChild(el("button", {
    class: "btn",
    onclick: async () => {
      setStatus({text: "Maus auf die Stelle, dann ENTER (ESC bricht ab)…", kind: "info"});
      const answer = await withWait("ask", "calib_reference",
        {number, point_id: Number(choice.value)});
      // Die Farbe passt nicht: nachfragen statt setzen. Ein Referenzpunkt, der
      // danebenliegt, verschiebt nicht sich selbst, sondern ALLES.
      if (answer && answer.confirm) { toolsColorQuestion = {...answer, number}; }
      else if (answer && answer.message)
        setStatus({text: answer.message, kind: answer.ok ? "ok" : "err"});
      await renderTools();
    },
  }, placed ? "Neu anfahren" : "Stelle anfahren"));
  if (toolsColorQuestion && toolsColorQuestion.number === number)
    boxEl.appendChild(toolsBuildColorQuestion());
  if (placed)
    boxEl.appendChild(el("div", {class: "hint"},
      "(" + placed.old[0] + ", " + placed.old[1] + ") → ("
      + placed.new[0] + ", " + placed.new[1] + ")"));
  return boxEl;
}

/** Versatz von Hand nachziehen — mit der Maus trifft man den Pixel nicht genau. */
function toolsOffsetFields(v) {
  const boxEl = el("div", {class: "tools-ref"});
  boxEl.appendChild(el("div", {class: "tools-area"}, "Versatz von Hand"));
  const fields = {};
  for (const axis of ["x", "y"]) {
    const field = el("input", {type: "number", step: "1", value: String(v[axis]),
                              style: "width:90px"});
    fields[axis] = field;
    boxEl.append(el("span", {}, axis.toUpperCase()), field);
  }
  boxEl.appendChild(el("button", {
    class: "btn", onclick: () => callTool("calib_offset",
      {x: fields.x.value, y: fields.y.value}),
  }, "Übernehmen"));
  boxEl.appendChild(toolsInfo("Achse stimmt schon?",
    "Stimmt eine Achse sicher, hier 0 eintragen."));
  return boxEl;
}

function toolsScopeBox() {
  const boxEl = el("div", {class: "tools-ref", style: "flex-direction:column;align-items:stretch"});
  boxEl.appendChild(el("div", {class: "tools-area"}, "Was mitgerechnet wird"));
  boxEl.appendChild(toolsInfo("Punkte",
    "Punkte werden immer mitgerechnet — daran hängt alles andere."));
  for (const u of W.scope) {
    const row = el("label", {class: "share-row on"});
    const box = el("input", {type: "checkbox"});
    box.checked = !!toolsScopeState[u.key];
    box.addEventListener("change", () => { toolsScopeState[u.key] = box.checked; });
    row.append(box, el("span", {}, u.text));
    boxEl.appendChild(row);
  }
  boxEl.appendChild(toolsInfo("Warum Slots standardmässig aus sind",
    "Nur einschalten, wenn du die Slots nicht schon mit repair neu vermessen hast."));
  return boxEl;
}

/* --------------------------------------------------------- Punkte nachklicken */

/* Die Griffe während der Runde — dieselbe Liste wie `KEYS` in
 * `editors/reclick.py`. Sie steht hier als Tabelle und nicht als Absatz, weil
 * man sie MITTEN im Klicken nachschlägt: Fliesstext zwingt zum Lesen von vorn,
 * und dann liest ihn niemand. */
const TOOLS_KEYS = [
  ["ESC", "Stelle lassen", "bleibt, wie sie war, der Lauf geht weiter"],
  ["CTRL+ALT+SHIFT+E", "Klick fehlt", "Lauf hält an — den neuen Knopf anklicken"],
  ["CTRL+ALT+SHIFT+W", "Klick weg", "diesen Knopf gibt es nicht mehr"],
  ["CTRL+ALT+K", "überspringen", "die Wartezeit — am Punkt selbst wie ESC"],
  ["CTRL+ALT+U", "zurück", "den letzten Eintrag zurücknehmen"],
  ["CTRL+ALT+H", "pausieren", "Lauf anhalten, im Spiel navigieren"],
  ["CTRL+ALT+J", "fertig", "Liste zeigen — noch einmal: alles übernehmen"],
];

/* Was die Runde tut, in der Reihenfolge, in der es passiert. Drei Schritte statt
 * langer Absätze: der Ablauf IST die Erklärung. */
const TOOLS_STEPS = [
  ["Starten", "Die Sequenz läuft einmal ganz normal ab."],
  ["Anpassen", "Vor jedem Klick hast du 2 Sekunden. Stimmt die Stelle, nichts tun. Sonst Maus " +
    "bewegen und richtig klicken."],
  ["Umbauen", "Neuer Knopf im Spiel: CTRL+ALT+SHIFT+E und anklicken. Knopf gibt es nicht mehr: " +
    "CTRL+ALT+SHIFT+W."],
  ["Scans", "Verschobene Slots richtet die Runde selbst aus. Klappt ein Scan nicht, siehst du " +
    "warum."],
  ["Prüfen", "Am Ende kommt eine Liste mit Bildern. Du wählst, was übernommen wird."],
];

function toolsKeyTable(keys = TOOLS_KEYS) {
  const bodyEl = el("tbody");
  for (const [combo, what, why] of keys)
    bodyEl.appendChild(el("tr", {},
      el("td", {}, el("span", {class: "tools-key"}, combo)),
      el("td", {class: "tools-what"}, what),
      el("td", {class: "tools-why"}, why)));
  return el("table", {class: "tools-keys"}, bodyEl);
}

/* Was ein erledigter Punkt geworden ist. Vier Ausgaenge, weil die Runde vier
 * kennt — und „bestaetigt" von „uebersprungen" zu unterscheiden ist der ganze
 * Grund fuer `reclick_history`: beide aendern nichts, aber nur einer heisst
 * „ich habe hingesehen". */
const TOOLS_RECLICK_KIND = {
  auto: ["check", "rc-fits", "stimmt noch — selbst bestätigt"],
  fits: ["check", "rc-fits", "von dir bestätigt"],
  placed: ["→", "rc-set", "neu gesetzt"],
  skipped: ["↷", "rc-skip", "gelassen, wie sie war"],
  missing: ["cross", "rc-missing", "Punkt gibt es nicht mehr"],
  added: ["plus", "rc-set", "neuer Klick"],
  removed: ["cross", "rc-missing", "Klick entfernt"],
  moved: ["→", "rc-set", "Stelle verschoben"],
  color: ["check", "rc-fits", "Stelle stimmt, neue Farbe"],
  slots: ["→", "rc-set", "Slots neu ausgerichtet"],
  problem: ["warn", "rc-missing", "Scan braucht dich"],
  hint: ["·", "rc-skip", "Hinweis zum Scan"],
};

/** In welchem der vier Zustände die Runde ist — EIN Wort, EINE Farbe, und der
 * eine Satz dazu, was man tun kann. Gewünscht am 16.12.2026: auf einen Blick
 * sehen, ob der Lauf normal läuft oder man schon reagieren darf. */
function toolsReclickState(d) {
  const p = d.point || {};
  if (d.orphaned) return ["off", "Kein Hauptprozess",
    "Das Konsolenprogramm antwortet nicht mehr — die Runde ist weg."];
  if (d.paused) return ["off", "Pausiert",
    "Klicks setzen keinen Punkt, und nichts wird selbst geklickt. CTRL+ALT+H macht weiter."];
  if (d.phase === "add") return ["place", "Klick den neuen Knopf",
    "Der Lauf steht. Dein nächster Klick im Spiel wird ein eigener Schritt"
    + (p.name ? " vor „" + p.name + "“" : "") + ". ESC = doch nicht."];
  if (d.phase === "react") return ["react", "Jetzt reagieren",
    "Maus bewegen hält den Countdown an. Nichts tun: der Lauf klickt selbst."];
  if (d.phase === "place") return ["place", "Du platzierst — Countdown angehalten",
    "Klick, wenn die Stelle sitzt. ESC = sie bleibt, wie sie war."];
  if (d.phase === "ask") return ["ask", "Wartet auf deinen Klick",
    p.changed && p.color ? "Geändert: die Farbe an der alten Stelle passt nicht mehr"
        + (p.seen ? " (jetzt rgb(" + p.seen.join(", ") + "))" : "")
        + ". Klick die richtige Stelle. ESC = lassen, wie sie war."
    : p.wait && !p.hand ? "Die Farbe kam nicht. Klick die richtige Stelle. ESC = stimmt, weiter " +
      "warten."
    : p.hand ? "Du wolltest diesen Punkt noch einmal setzen. ESC = lassen, wie er war."
    : "Ohne gespeicherte Farbe lässt sich die Stelle nicht prüfen. Klick sie. "
        + "ESC = lassen, wie sie war."];
  return ["run", "Läuft",
    d.phase === "wait" ? "Wartezeit vor dem Klick. Du kannst die Stelle jetzt schon anklicken."
    : d.phase === "color" ? "Der Block wartet auf seine Farbe. Ein Klick setzt die Stelle neu."
    : d.phase === "check" ? "Prüft die Farbe an der Stelle."
    : "Die Sequenz läuft normal weiter."];
}

/* Was zuletzt gezeichnet wurde: gepollt wird fünfmal pro Sekunde, und ein
 * Neuaufbau ohne Änderung liesse Bilder flackern und den Balken neu anlaufen. */
let toolsReclickShown = "";
/* Welcher Punkt seine Bilder gross zeigt. null = der zuletzt erledigte. */
let toolsReclickSelected = null;
/* Die offene Liste: was abgewählt ist und welche Wartezeiten geändert sind.
 * Gehört zu EINER Runde (`of`) — die nächste fängt mit allem angehakt an. */
let toolsReclickChoice = {of: "", off: new Set(), delays: {}};
/* Geholte Bilder am Dateinamen — jeder Name kommt nur einmal vor. */
const toolsReclickImages = new Map();

/** Der Live-Stand der Runde: wo sie steht, was dran ist, was war. */
function toolsFillReclickOutput(target) {
  if (!target) return;
  const d = toolsReclickLive || {};
  const total = d.total || 0;
  const done = Math.min(d.index || 0, total);
  const running = !!d.active && !d.orphaned;
  const review = Array.isArray(d.review) && d.review.length > 0 && !d.orphaned;
  const shown = JSON.stringify([{...d, stamp: 0}, toolsReclickSelected]);
  if (shown === toolsReclickShown && target.firstChild) return;
  toolsReclickShown = shown;
  if (target.parentNode) {
    target.parentNode.classList.toggle("has-round", !!total);
    target.parentNode.classList.toggle("live", running);
    target.parentNode.classList.toggle("review", review);
    target.parentNode.classList.toggle("nothing", review && !toolsReclickPending(d.review));
  }

  target.replaceChildren(el("div", {class: "tools-output-header"},
    el("span", {}, d.active ? "KLICK-RUNDE" : total
      ? "BEENDET" + (d.reason ? " — " + d.reason : "") : "NICHT GESTARTET"),
    el("span", {class: "tools-output-counter"},
      total ? done + " von " + countText(total, "Punkt", "Punkten")
              + (running ? "" : " geprüft") : "—")));

  if (!total) {
    target.appendChild(el("div", {class: "tools-output-rows"},
      el("div", {class: "tools-output-empty"},
        "Noch keine Runde gelaufen.")));
    return;
  }

  // Ein Balken statt einer zweiten Zahl: wie weit die Runde ist, sieht man
  // beim Klicken aus dem Augenwinkel — eine Zahl muss man lesen.
  target.appendChild(el("div", {class: "rc-bar"},
    el("div", {class: "rc-bar-fill",
               style: "width:" + Math.round(done / total * 100) + "%"})));
  if (review) { target.appendChild(toolsReclickReview(d)); return; }
  target.appendChild(d.active ? toolsReclickPanel(d) : toolsReclickSummary(d));
  if (Array.isArray(d.scans) && d.scans.length) target.appendChild(toolsReclickScans(d.scans));

  const history = Array.isArray(d.history) ? d.history : [];
  // Nach dem Platz im Verlauf, nicht nach der Punkt-ID: derselbe Punkt kann
  // zweimal darin stehen (bestätigt, später entfernt).
  const chosen = history[toolsReclickSelected]
    || history[history.length - 1];
  if (chosen) target.appendChild(toolsReclickShots(chosen));
  target.appendChild(toolsReclickHistory(history, chosen));
  if (d.others)
    target.appendChild(el("div", {class: "hint rc-hint"},
      countText(d.others, "Stelle", "Stellen") + " kommen in der Runde nicht vor (Nachprüfung, ELSE, "
      + "einmalige Farbprüfung)."));
  toolsReclickTick();
}

/** Der grosse Kasten: Zustand, Restzeit, Punkt. */
function toolsReclickPanel(d) {
  const [cls, title, text] = toolsReclickState(d);
  const p = d.point || {};
  const counts = d.until && (d.phase === "react" || d.phase === "wait") && !d.paused;
  const panel = el("div", {class: "rc-state " + cls},
    el("div", {class: "rc-state-head"},
      el("span", {class: "rc-state-title"}, title),
      counts ? el("span", {class: "rc-left", "data-until": d.until}) : null),
    el("div", {class: "rc-state-text"}, text));
  // Zwischen zwei Punkten ist keiner dran: den vorigen als „jetzt" zu zeigen
  // waere falsch.
  if (p.id !== undefined && d.phase)
    panel.appendChild(el("div", {class: "rc-now"},
      el("span", {class: "num"}, "#" + p.id),
      el("span", {class: "rc-now-name"}, p.name || ""),
      el("span", {class: "rc-now-pos"}, "(" + p.x + ", " + p.y + ")"),
      p.color ? el("span", {class: "tools-output-color",
                            style: "color:rgb(" + p.color.join(",") + ")"}, "█") : null));
  if (d.phase === "react" && counts) {
    const span = Math.max(0.1, d.react || 2);
    const rest = Math.max(0, d.until - Date.now() / 1000);
    panel.appendChild(el("div", {class: "rc-count"},
      el("div", {class: "rc-count-fill", style: "--from:" + Math.min(1, rest / span)
                                               + ";animation-duration:" + rest + "s"})));
  }
  return panel;
}

/** Zählt die Restzeit herunter, ohne den Kasten neu zu bauen. */
function toolsReclickTick() {
  const left = document.querySelector("#tools-reclick-output .rc-left");
  if (!left) return;
  const rest = Math.max(0, Number(left.dataset.until) - Date.now() / 1000);
  left.textContent = "noch " + (rest < 10 ? rest.toFixed(1).replace(".", ",")
                                          : Math.ceil(rest)) + " s";
  clearTimeout(toolsReclickTick.timer);
  if (rest > 0) toolsReclickTick.timer = setTimeout(toolsReclickTick, 100);
}

/** Steht in der Liste etwas zum Übernehmen — oder nur, woran ein Scan scheiterte? */
function toolsReclickPending(rows) {
  return rows.some((v) => v.kind !== "problem" && v.kind !== "hint");
}

/** Kennzeichen eines Eintrags: Symbol, Farbe, und im Tooltip das Wort dazu. */
function toolsReclickMark(kind) {
  const [glyph, cls, what] = TOOLS_RECLICK_KIND[kind] || ["·", "", kind];
  return el("span", {class: "rc-kind " + cls, title: what}, ICONS[glyph] ? icon(glyph) : glyph);
}

/** Was die Item-Scans gemeldet haben, der jüngste zuerst. */
function toolsReclickScans(notes) {
  return el("div", {class: "rc-scans"}, ...notes.slice().reverse().map((v) =>
    el("div", {class: "rc-scan"}, toolsReclickMark(v.kind),
      el("span", {}, el("b", {}, v.name), " — " + v.text))));
}

/** Zum Scan, in der Sequenz der Runde. */
async function toolsReclickOpenScan(sequence, name) {
  if (S && sequence && S.name !== sequence) {
    await switchSequence("load", {name: sequence});
    if (!S || S.name !== sequence) return;
  }
  await goTo({view: "scans", kind: "item", name});
}

/** Was die Runde ändern würde — mit Bildern, jede Zeile einzeln abwählbar. */
function toolsReclickReview(d) {
  const key = JSON.stringify(d.review);
  if (toolsReclickChoice.of !== key)
    toolsReclickChoice = {of: key, off: new Set(), delays: {}};
  const {off, delays} = toolsReclickChoice;
  const rows = d.review.map((v) => {
    if (v.kind === "problem" || v.kind === "hint") return toolsReclickScanRow(d, v);
    const box = el("input", {type: "checkbox", title: "Übernehmen"});
    box.checked = !off.has(v.key);
    const slots = v.kind === "slots";
    const row = el("div", {class: "rc-item" + (slots ? " rc-item-scan" : "")
                                  + (box.checked ? "" : " off")},
      el("label", {class: "rc-item-what"}, box,
        toolsReclickMark(v.kind),
        el("span", {class: "rc-item-text"},
          el("span", {class: "rc-item-name"}, el("span", {class: "num"}, toolsReclickLabel(v)),
            el("span", {}, v.name)),
          el("span", {class: "rc-item-change"}, v.text, toolsReclickColors(v.color)))),
      ...(slots ? toolsReclickStrips(v)
        : [toolsReclickThumb(v, "before", "Vorher"), toolsReclickThumb(v, "after", "Nachher")]),
      v.delay === undefined ? null : toolsReclickDelay(v, delays));
    box.addEventListener("change", () => {
      if (box.checked) off.delete(v.key); else off.add(v.key);
      row.classList.toggle("off", !box.checked);
    });
    return row;
  });
  const pending = toolsReclickPending(d.review);
  return el("div", {class: "rc-review"},
    el("div", {class: "rc-state " + (pending ? "react" : "ask")},
      el("div", {class: "rc-state-title"}, pending ? "Noch nichts gespeichert"
        : "Ein Scan braucht dich"),
      el("div", {class: "rc-state-text"}, pending ? "Haken weg heisst: das bleibt, "
        + "wie es war. Dann „Übernehmen“."
        : "Zu speichern gibt es nichts. Scan richten, dann die Runde neu starten."),
      d.note ? el("div", {class: "rc-note"}, icon("warn", 14), d.note) : null),
    ...rows);
}

/** „#12“ beim Punkt, „Scan“ beim Scan. */
function toolsReclickLabel(v) {
  return v.id === null || v.id === undefined ? "Scan" : "#" + v.id;
}

/** Woran ein Scan scheiterte: Grund, Bild und der Weg dorthin. Nichts zum
 * Anhaken — zu übernehmen gibt es daran nichts. */
function toolsReclickScanRow(d, v) {
  return el("div", {class: "rc-item rc-item-scan"},
    el("div", {class: "rc-item-what"}, toolsReclickMark(v.kind),
      el("span", {class: "rc-item-text"},
        el("span", {class: "rc-item-name"}, el("span", {class: "num"}, "Scan"),
          el("span", {}, v.name)),
        el("span", {class: "rc-item-change"}, v.text),
        v.kind === "problem" ? el("button", {class: "btn rc-item-open", type: "button",
          onclick: () => toolsReclickOpenScan(d.name, v.name)}, "Scan öffnen") : null)),
    ...toolsReclickStrips(v));
}

/* Wie die Bilder eines Scans heissen. */
const TOOLS_RECLICK_STRIPS = {
  slots: {before: "Slots vorher", after: "Slots nachher"},
  problem: {before: "Wo der Scan sucht"},
};

/** Die Bilder eines Scans. Ein Inventar ist sechsmal so breit wie hoch: neben
 * dem Text blieben davon zwei Dutzend Pixel Höhe, also untereinander. */
function toolsReclickStrips(v) {
  return Object.entries(TOOLS_RECLICK_STRIPS[v.kind] || {})
    .filter(([kind]) => (v.shots || {})[kind])
    .map(([kind, label]) => el("figure", {class: "rc-shot rc-strip"},
      el("figcaption", {}, label),
      el("button", {class: "rc-shot-open", type: "button", title: label + " — vergrössern",
                    onclick: () => toolsReclickEnlarge(v)},
        toolsReclickImage(v.shots[kind], label))));
}

/** Vorher- und Nachher-Farbe als zwei Felder — nur, wenn sie sich ändert. */
function toolsReclickColors(pair) {
  if (!pair || !pair[0] || !pair[1]) return null;
  const field = (c) => el("span", {class: "rc-color", title: "rgb(" + c.join(", ") + ")",
                                   style: "background:rgb(" + c.join(",") + ")"});
  return el("span", {class: "rc-colors"}, field(pair[0]), "→", field(pair[1]));
}

function toolsReclickDelay(v, delays) {
  const input = el("input", {type: "text", inputmode: "decimal", class: "num"});
  input.value = delays[v.key] !== undefined ? delays[v.key] : String(v.delay).replace(".", ",");
  input.addEventListener("input", () => { delays[v.key] = input.value; });
  return el("label", {class: "rc-item-delay", title: "Wartezeit vor dem neuen Klick"},
    "Wartezeit", input, "s");
}

function toolsReclickThumb(v, kind, label) {
  const name = (v.shots || {})[kind];
  return name ? el("button", {class: "rc-shot-open", type: "button", title: label + " — vergrössern",
                              onclick: () => toolsReclickEnlarge(v)}, toolsReclickImage(name, label))
    : el("div", {class: "rc-shot-none"}, kind === "after" && v.kind === "removed" ? "entfällt" : "kein Bild");
}

function toolsReclickSummary(d) {
  const recolored = d.recolored || 0;
  return el("div", {class: "hint rc-hint"},
    countText(d.changed || 0, "Stelle", "Stellen") + " geändert"
    + (d.added ? ", " + countText(d.added, "Klick", "Klicks") + " neu" : "")
    + (d.removed ? ", " + countText(d.removed, "Klick", "Klicks") + " entfernt" : "")
    + (d.slots ? ", " + countText(d.slots, "Scan", "Scans") + " neu ausgerichtet" : "")
    + (recolored ? ", " + countText(recolored, "Farbe", "Farben") + " erneuert" : "")
    + (d.auto ? ", " + countText(d.auto, "Punkt", "Punkte") + " selbst bestätigt" : "")
    + (d.applied ? ". Übernommen und gespeichert."
      : d.discarded ? ". Verworfen — nichts geschrieben." : ". Es gab nichts zu übernehmen.")
    + " Eine neue Runde fängt von vorn an.");
}

/** Vorher und Nachher nebeneinander — ob der Klick gewirkt hat, sieht man. */
function toolsReclickShots(entry) {
  const shots = entry.shots || {};
  const frame = (kind, label, missing) => el("figure", {class: "rc-shot"},
    el("figcaption", {}, label),
    shots[kind]
      ? el("button", {class: "rc-shot-open", type: "button", title: "Vergrössern",
                      onclick: () => toolsReclickEnlarge(entry)},
          toolsReclickImage(shots[kind], label))
      : el("div", {class: "rc-shot-none"}, missing));
  return el("div", {class: "rc-shots"},
    el("div", {class: "rc-shots-head"},
      el("span", {class: "num"}, "#" + entry.id),
      el("span", {class: "rc-name"}, entry.name || ""),
      el("span", {class: "rc-legend"},
        entry.kind === "removed" ? [el("span", {class: "rc-key-old"}, icon("cross")), "war hier"]
          : [el("span", {class: "rc-key-hit"}), "geklickt"],
        entry.old ? [el("span", {class: "rc-key-old"}, icon("cross")), "vorher dort"] : null)),
    frame("before", "Vor dem Klick", "kein Bild"),
    frame("after", "Nach dem Klick", entry.kind === "removed" ? "wird nicht mehr geklickt"
      : shots.before ? "kommt gleich …" : "kein Bild"));
}

/** Ein Bild, das sich selbst holt — aus dem Merker, wenn es schon da war. */
function toolsReclickImage(name, label) {
  const img = el("img", {alt: label});
  const known = toolsReclickImages.get(name);
  if (known) { img.src = known; return img; }
  ask("reclick_shot", {name}).then((r) => {
    if (!r || !r.image) return;
    toolsReclickImages.set(name, r.image);
    img.src = r.image;
  });
  return img;
}

function toolsReclickEnlarge(entry) {
  const shots = entry.shots || {};
  const close = () => { shell.remove(); document.removeEventListener("keydown", onKey, true); };
  const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } };
  const picture = (name, label) => name ? el("figure", {class: "rc-shot"},
    el("figcaption", {}, label), toolsReclickImage(name, label)) : null;
  const strips = TOOLS_RECLICK_STRIPS[entry.kind];
  const labels = strips || {before: "Vor dem Klick", after: "Nach dem Klick"};
  const shell = el("div", {class: "rc-large" + (strips ? " rc-large-strips" : ""), onclick: close},
    picture(shots.before, labels.before), picture(shots.after, labels.after));
  document.addEventListener("keydown", onKey, true);
  document.body.appendChild(shell);
}

/** Alle erledigten Punkte, der letzte zuerst. Ein Klick zeigt seine Bilder. */
function toolsReclickHistory(history, chosen) {
  const rows = el("div", {class: "tools-output-rows rc-rows"});
  if (!history.length)
    rows.appendChild(el("div", {class: "tools-output-empty"}, "Noch kein Punkt erledigt."));
  for (const v of history.slice().reverse()) {
    const what = (TOOLS_RECLICK_KIND[v.kind] || ["", "", v.kind])[2];
    rows.appendChild(el("button", {
      class: "rc-row" + (v === chosen ? " selected" : ""), type: "button",
      title: "Bilder zu diesem Punkt zeigen",
      onclick: () => {
        const at = history.indexOf(v);
        toolsReclickSelected = at === history.length - 1 ? null : at;
        toolsFillReclickOutput($("tools-reclick-output"));
      }},
      toolsReclickMark(v.kind),
      el("span", {class: "num"}, "#" + v.id),
      el("span", {class: "rc-name"}, v.name || ""),
      el("span", {class: "rc-target"}, v.old && v.new
        ? "(" + v.old[0] + ", " + v.old[1] + ") → (" + v.new[0] + ", " + v.new[1] + ")"
        : what + (v.where ? " · " + v.where : "") + (v.recolored ? ", neue Farbe" : ""))));
  }
  return rows;
}

/* Gepollt wird, solange der Reiter offen ist — nicht nur nach dem eigenen
 * Startknopf. Die Runde kann aus dem Punkte-Menue gestartet worden sein, und
 * dann ist dieses Fenster trotzdem der bequemere Platz, um ihr zuzusehen.
 * Nach dem Ende laeuft der Poll aus (`quiet`), damit ein offener Reiter nicht
 * dauerhaft alle 400 ms eine Datei liest. */
function toolsStartReclickLive() {
  const number = ++toolsReclickPoll;
  let quiet = 0;
  const read = async () => {
    if (number !== toolsReclickPoll || toolsOpenKey !== "reclick") return;
    const stamp = await ask("reclick_status");
    if (number !== toolsReclickPoll || toolsOpenKey !== "reclick") return;
    if (stamp) {
      const was = toolsReclickLive;
      const open = (s) => !!(s.review && s.review.length);
      toolsReclickLive = stamp;
      toolsFillReclickOutput($("tools-reclick-output"));
      // Endet die Runde, sagt es die Statuszeile — sonst merkt man es nur,
      // wenn man gerade hinsieht.
      if (was.active && !stamp.active)
        setStatus(open(stamp)
          ? {text: "Klick-Runde zu Ende — prüf die Liste, gespeichert ist noch nichts.", kind: "warn"}
          : {text: "Klick-Runde zu Ende — nichts zu ändern.", kind: "ok"});
      if (open(was) && stamp.applied) await toolsReclickApplied(stamp);
      else if (stamp.note && stamp.note !== was.note) setStatus({text: stamp.note, kind: "err"});
      quiet = stamp.active || open(stamp) ? 0 : quiet + 1;
    } else {
      quiet += 1;
    }
    if (quiet > 12) return;
    // Die Reagierphase dauert zwei Sekunden: ein Stand, der eine halbe davon
    // zu spaet kommt, naehme einem ein Viertel der Zeit.
    setTimeout(read, toolsReclickLive.active ? 200 : 1000);
  };
  setTimeout(read, 100);
}

/** Übernommen: was der Editor offen hat, ist von gestern — neu laden. */
async function toolsReclickApplied(stamp) {
  const same = S && S.name === stamp.name;
  if (same && !S.dirty && !await switchSequence("load", {name: S.name})) return;
  setStatus(same && S.dirty
    ? {text: "Übernommen. Die Sequenz im Editor neu laden, sonst überschreibt dein Speichern " +
      "die Runde.", kind: "warn"}
    : {text: "Übernommen und gespeichert.", kind: "ok"});
}

function toolsBuildReclick() {
  const out = [toolsHeader("reclick",
    "Die offene Sequenz einmal abspielen und falsche Klickstellen berichtigen.")];
  out.push(toolsScope("reclick"));

  const intro = el("div", {class: "rc-intro"});
  const steps = el("div", {class: "tools-steps"});
  TOOLS_STEPS.forEach(([title, text], i) => {
    steps.append(el("div", {class: "tools-number"}, String(i + 1)),
      el("div", {class: "tools-step-text"}, el("b", {}, title + ": "), text));
  });
  intro.append(steps);

  // Die eine Regel, an der alles haengt — als Kasten, nicht als Satz im Absatz.
  intro.append(el("div", {class: "tools-rule"},
    el("span", {}, icon("warn", 14)),
    el("span", {}, el("b", {}, "Nichts wird geschrieben, bis du übernimmst. "),
      "„Verwerfen“ oder Fenster zu lässt alles, wie es war.")));

  const strip = el("div", {class: "rc-actions"});
  strip.appendChild(el("button", {
    class: "btn primary rc-idle",
    // Wie beim Start einer Sequenz: der Befehl geht in den Briefkasten, und ob
    // ihn jemand abholt, sieht man erst daran, dass er verschwindet.
    onclick: async () => { await callTool("reclick_start"); mailboxFollowUp(); },
    title: "Startet die Runde im Hauptprozess — geklickt wird danach im Spiel",
  }, "Runde starten"));
  // Waehrend der Runde stehen an derselben Stelle die zwei Griffe, die sie
  // umbauen. Dieselben wie die Hotkeys.
  for (const [what, label, title] of [
    ["add", "Klick fehlt", "Das Spiel fragt neu nach: Lauf anhalten, den neuen "
                           + "Knopf anklicken (= CTRL+ALT+SHIFT+E)"],
    ["remove", "Klick weg", "Den Knopf, auf dem der Zeiger steht, gibt es nicht "
                            + "mehr (= CTRL+ALT+SHIFT+W)"]])
    strip.appendChild(el("button", {class: "btn rc-busy", title,
      onclick: () => callTool("reclick_edit", {what})}, label));
  // Beenden speichert nie: erst kommt die Liste, dann die Entscheidung. Welche
  // Knoepfe gerade gelten, sagt der Stand des Hauptprozesses (`live`, `review`).
  strip.appendChild(el("button", {
    class: "btn rc-busy", onclick: () => callTool("reclick_end"),
    title: "Beendet den Lauf und zeigt, was sich ändern würde (= CTRL+ALT+J)",
  }, "Fertig"));
  strip.appendChild(el("button", {
    class: "btn primary rc-pending",
    onclick: () => callTool("reclick_end",
      {apply: true, off: [...toolsReclickChoice.off], delays: {...toolsReclickChoice.delays}}),
    title: "Schreibt alles Angehakte in die Sequenz",
  }, "Übernehmen"));
  strip.appendChild(el("button", {
    class: "btn rc-busy rc-pending", onclick: () => callTool("reclick_end", {discard: true}),
    title: "Wirft alles weg — sequence.json bleibt, wie sie war",
  }, "Verwerfen"));
  // Nur ein Scan, der den Lauf beendet hat: nichts zu übernehmen, nichts zu
  // verwerfen. Man richtet ihn und startet neu.
  strip.appendChild(el("button", {
    class: "btn rc-close", onclick: () => callTool("reclick_end", {discard: true}),
  }, "Schliessen"));
  // Der Live-Stand steht bei den Knoepfen: was das Programm gerade macht, sucht
  // man dort, wo man es gerade gestartet hat. Sobald es etwas zu sehen gibt,
  // rutscht die Anleitung darunter (`has-round`) — waehrend der Runde sieht man
  // nur aus dem Augenwinkel her, da darf nichts gescrollt werden muessen.
  const output = el("div", {id: "tools-reclick-output"});
  out.push(el("div", {class: "rc-view"}, intro, strip, output));
  toolsReclickShown = "";
  toolsFillReclickOutput(output);

  toolsStartReclickLive();
  out.push(toolsKeyTable());
  out.push(toolsInfo("Bedienung im Spiel",
    "Die Tasten wirken überall, auch mit dem Spiel im Vordergrund. Gezählt wird nur, "
    + "was im Spielfenster geklickt wird."));
  return out;
}

/* ------------------------------------------------------------------- rechts */

function toolsRenderRight() {
  const target = $("tools-right");
  // Beim Pruefen steht hier, WAS geprueft wurde. „Alles in Ordnung" ist ohne
  // diese Liste eine Behauptung: man weiss nicht, ob der Bereich sauber war
  // oder gar nicht angesehen wurde.
  if (toolsOpenKey === "check") return target.replaceChildren(...toolsBuildChecked());
  if (toolsOpenKey === "recording")
    return target.replaceChildren(el("div", {class: "section"},
      el("span", {class: "heading"}, "SO ENTSTEHEN DIE BLÖCKE"),
      el("div", {class: "tools-recording-flow"},
        el("b", {}, "1 · Starten"), el("span", {}, "Das Studio schickt Name und Einstellungen mit."),
        el("b", {}, "2 · Spielen"), el("span", {}, "Klicks, Tasten und Marker werden gesammelt."),
        el("b", {}, "3 · Stoppen"), el("span", {}, "Die Sequenz wird gespeichert und automatisch im Editor geöffnet."))));
  if (toolsOpenKey === "points") {
    const point = W && W.points.find(p => p.id === toolsPointId);
    const head = el("div", {class: "section"},
      el("span", {class: "heading"}, "VERWENDUNGEN"),
      el("span", {class: "hint"}, point ? "Punkt #" + point.id : "kein Punkt gewählt"));
    const listEl = el("div", {class: "section growing", style: "gap:5px"});
    if (!point || !point.usages.length)
      listEl.appendChild(el("p", {class: "hint"}, "Dieser Punkt wird nirgends verwendet und kann sicher gelöscht werden."));
    else for (const v of point.usages)
      listEl.appendChild(el("div", {class: "tools-checked"}, toolsIcon("points"), el("span", {}, v)));
    return target.replaceChildren(head, listEl);
  }
  if (toolsOpenKey === "colors")
    return target.replaceChildren(el("div", {class: "section"},
      el("span", {class: "heading"}, "MESSUNG"),
      el("p", {class: "hint"}, toolsColorAnalysis && toolsColorAnalysis.ok
        ? (toolsColorAnalysis.message || "Analyse abgeschlossen.")
        : "Noch keine Analyse. Die Farbfelder erscheinen nach der Aufnahme in der Mitte.")));
  if (toolsOpenKey === "reclick")
    // Als einziges Werkzeug stand hier keine Ueberschrift — die anderen fuenf
    // haben GEPRUEFT, SO ENTSTEHEN DIE BLOECKE, VERWENDUNGEN, MESSUNG und
    // VORSCHAU. Uebrig blieb ein Hinweis ohne Dach in einer sonst leeren
    // Spalte, und der sah aus, als sei die Spalte kaputt.
    return target.replaceChildren(el("div", {class: "section"},
      el("span", {class: "heading"}, "GRENZEN DER RUNDE"),
      toolsInfo("Was die Runde nicht erreicht",
        "Nur beobachtete Stellen, Nachprüfungen und ELSE-Klicks kommen nicht vor. Dafür gibt es " +
          "„walk“ im Punkte-Menü der Konsole.")));
  if (!W || !W.calibration.ref1)
    return target.replaceChildren(el("div", {class: "section"},
      el("span", {class: "heading"}, "VORSCHAU"),
      el("div", {class: "hint", style: "white-space:normal"},
        "Sobald der erste Referenzpunkt steht, steht hier, was sich ändern würde.")));

  const rows = W.calibration.preview || [];
  const head = el("div", {class: "section"},
    el("span", {class: "heading"}, "VORSCHAU"),
    el("div", {class: "hint"}, countText(rows.length, "Stelle", "Stellen") + ", Auszug"));
  const listEl = el("div", {class: "section growing", style: "gap:4px"});
  for (const z of rows) {
    listEl.appendChild(el("div", {class: "tools-preview"},
      el("div", {}, z.what),
      el("div", {class: "hint"},
        "(" + z.before.join(", ") + ") → (" + z.after.join(", ") + ")")));
  }
  if (!rows.length)
    listEl.appendChild(el("div", {class: "hint"}, "Nichts, was sich ändern würde."));
  target.replaceChildren(head, listEl);
}

/* ------------------------------------------------------------- Fernstart
 *
 * Was ein Wort im gemeinsamen Discord-Kanal auf DIESEM PC startet. `R` ist die
 * Antwort von `remote_data()` — den Token enthaelt sie nie, nur ob einer
 * eingetragen ist. Jede Aenderung geht sofort nach `remote.json`: es gibt
 * keinen Lauf, den eine halbe Eingabe stoeren koennte, und der Bot im
 * Hauptprozess liest die Datei von selbst neu.
 *
 * Jeder Aufruf steht als `ask("remote_…")` da und nicht hinter einem eigenen
 * Helfer — so sieht ihn der Test, der die Seite gegen die Bruecke haelt. */
let R = null;
let remPolling = null;
// Der Token wird ersetzt: das Feld ist offen, obwohl schon einer eingetragen ist.
let remTokenOpen = false;

const REM_SETUP_HELP =
  "Einmal, von dem, der den Bot anlegt: discord.com/developers → New Application → "
  + "Bot: „Reset Token“ und kopieren, „Message Content Intent“ EIN, „Public Bot“ AUS. "
  + "Dann OAuth2 → URL Generator: Scope „bot“, Rechte „View Channels“, „Send Messages“, "
  + "„Read Message History“, „Add Reactions“ — den Link öffnen und den Bot in euren "
  + "Server holen. Jeder PC trägt danach denselben Token und die Kanal-ID ein "
  + "(Discord: Einstellungen → Erweitert → Entwicklermodus, dann Rechtsklick auf den "
  + "Kanal → „Kanal-ID kopieren“).";

function setRemotePolling(on) {
  if (remPolling) { clearInterval(remPolling); remPolling = null; }
  if (!on) return;
  renderRemote();
  remPolling = setInterval(remRefreshRight, 3000);
}

async function renderRemote() {
  const answer = await ask("remote_data");
  if (!answer || view !== "remote") return;
  remAdopt(answer);
}

/** Uebernimmt eine Antwort der Bruecke und zeichnet alle drei Spalten. */
function remAdopt(answer) {
  if (!answer) return;
  R = answer;
  const memo = rememberFocus();
  remRenderLeft();
  remRenderMiddle();
  remRenderRight();
  restoreFocus(memo);
  if (answer.message) setStatus({text: answer.message, kind: answer.kind || "ok"});
}

/** Nur die rechte Spalte nachziehen — links und in der Mitte wird getippt. */
async function remRefreshRight() {
  if (view !== "remote") return;
  const answer = await ask("remote_data");
  if (!answer || view !== "remote") return;
  R = answer;
  remRenderRight();
}

function remClock(at) {
  return new Date(at * 1000).toLocaleTimeString("de-DE");
}

function remAgo(at) {
  const sec = Math.max(0, Math.round(Date.now() / 1000 - at));
  if (sec < 90) return "vor " + sec + " s";
  if (sec < 5400) return "vor " + Math.round(sec / 60) + " min";
  if (sec < 172800) return "vor " + Math.round(sec / 3600) + " h";
  return "vor " + Math.round(sec / 86400) + " Tagen";
}

/* -------------------------------------------------------------- links */

function remRenderLeft() {
  const s = R.settings;
  const head = el("div", {class: "section sticky"},
    heading("VERBINDUNG", REM_SETUP_HELP, "rem-setup"),
    toggle(s.enabled ? "Fernstart an" : "Fernstart aus", s.enabled,
      async (v) => remAdopt(await ask("remote_set", {field: "enabled", value: v})),
      "Aus: nichts startet aus der Ferne. An: nur mit den Wörtern und Personen in der Mitte.",
      "rem-enabled"));
  if (R.error) head.appendChild(el("p", {class: "hint warning"}, R.error));

  const body = el("div", {class: "section", id: "rem-connection"},
    remTokenField(s),
    remTextField("Kanal-ID", s.channel_id, "z. B. 123456789012345678", "channel_id",
      "Alle PCs lesen denselben Kanal. In Discord: Entwicklermodus an, Rechtsklick auf den " +
        "Kanal, „Kanal-ID kopieren“."),
    remTextField("Name dieses PCs", s.pc_name, s.pc_default, "pc_name",
      "So meldet sich dieser PC im Kanal. Leer = Benutzername."),
    el("button", {class: "btn wide", onclick: remCheck}, icon("refresh"),
      "Verbindung prüfen"));
  $("rem-left").replaceChildren(head, body, remChecklist());
}

function remTokenField(s) {
  const help = "Zugang zum Kanal. Bleibt auf diesem PC, wird nie exportiert und nicht mehr " +
    "angezeigt.";
  if (s.token_set && !remTokenOpen) {
    // Die beiden Knoepfe teilen sich gleiche Spalten unter dem Zustand: neben
    // „eingetragen“ waren sie so breit wie ihr Wort und standen schief.
    return el("div", {class: "field"}, labeled("Bot-Token", help, "rem-token"),
      el("span", {class: "overview-ok"}, icon("check"), "eingetragen"),
      el("div", {class: "button-pair"},
        el("button", {class: "btn quiet",
          onclick: () => { remTokenOpen = true; remRenderLeft(); }}, "ersetzen"),
        el("button", {class: "btn quiet", onclick: async () =>
          remAdopt(await ask("remote_token", {token: ""}))}, "entfernen")));
  }
  const input = el("input", {type: "password", autocomplete: "off",
                             placeholder: "Token aus dem Developer-Portal"});
  const save = async () => {
    const answer = await ask("remote_token", {token: input.value});
    input.value = "";
    if (answer && answer.kind === "ok") remTokenOpen = false;
    remAdopt(answer);
  };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); });
  return el("div", {class: "field"}, labeled("Bot-Token", help, "rem-token"),
    el("div", {class: "row"}, input, el("button", {class: "btn", onclick: save}, "speichern")));
}

function remTextField(caption, value, placeholder, name, help) {
  const input = el("input", {autocomplete: "off", placeholder: placeholder || ""});
  input.value = value || "";
  input.addEventListener("change", async () =>
    remAdopt(await ask("remote_set", {field: name, value: input.value.trim()})));
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") input.blur(); });
  return el("label", {class: "field"}, labeled(caption, help, "rem-" + name), input);
}

/** Was noch fehlt, damit aus der Ferne etwas startet — als Liste zum Abhaken.
 *
 * Sieben Bedingungen, und jede einzelne verhindert den Start still: ohne die
 * Liste sucht man bei „es passiert nichts" an der falschen. */
function remChecklist() {
  const s = R.settings, st = R.status || {};
  const items = [
    [s.token_set, "Bot-Token eingetragen"],
    [!!s.channel_id, "Kanal eingetragen"],
    [s.enabled, "Fernstart eingeschaltet"],
    [!!(st.alive && st.connected), "Bot liest den Kanal"],
    [s.words.some((w) => w.exists), "mindestens ein Wort freigegeben"],
    [s.users.length > 0, "mindestens eine Person freigegeben"],
    [R.focus_check, "Fensterfokus-Prüfung an"],
  ];
  return el("div", {class: "section growing", id: "rem-ready"},
    heading("BEREIT?", "Erst wenn alles abgehakt ist, startet !start hier etwas.", "rem-ready-help"),
    ...items.map(([done, text]) => el("div", {class: "tools-checked rem-check" + (done ? " ok" : "")},
      icon(done ? "check" : "cross"), el("span", {}, text))));
}

async function remCheck() {
  const answer = await withWork("ask", "remote_check", null, "Verbindung prüfen",
    "Frage Discord, ob Token und Kanal stimmen.");
  if (!answer) return;
  setStatus({text: answer.message, kind: answer.kind || (answer.ok ? "ok" : "err")});
  remRefreshRight();
}

/* -------------------------------------------------------------- Mitte */

function remRenderMiddle() {
  const target = $("rem-middle");
  target.replaceChildren();
  if (!R.focus_check) {
    target.appendChild(el("div", {class: "foreign-hint rem-wide"},
      el("span", {}, "Ohne Fensterfokus-Prüfung startet hier nichts aus der Ferne, "
        + "sonst klickt die Sequenz ins falsche Fenster."),
      el("button", {class: "btn primary",
        onclick: () => goTo({view: "settings", key: "window_focus_check"})},
        "Fensterfokus-Prüfung einschalten", icon("arrow"))));
  }
  target.appendChild(remWordsCard());
  target.appendChild(remUsersCard());
}

function remCardHead(title, help, key) {
  return el("div", {class: "row rem-card-head"},
    el("h3", {class: "grow"}, labeled(title, help, key)));
}

function remWordsCard() {
  const s = R.settings;
  const card = el("div", {class: "share-card", id: "rem-words"},
    remCardHead("Freigegebene Wörter",
      "„!start raid“ im Kanal startet die Sequenz hinter „raid“, "
      + countText(R.lead, "Sekunde", "Sekunden") + " später und auf allen PCs gleichzeitig. "
      + "Jeder PC hat seine eigene Zuordnung.", "rem-words-help"));
  const choices = R.sequences.map((n) => ({value: n, text: n}));
  for (const w of s.words) {
    const options = w.exists ? choices
      : [{value: w.sequence, text: w.sequence + " (fehlt)"}].concat(choices);
    // Liste und Eingabezeile stehen auf DEMSELBEN Raster (`rem-words-grid`):
    // Pfeil, Auswahl und Knopf lagen in der Liste woanders als darunter, wo
    // man das naechste Wort eintippt — zwei Zeilen, die fast fluchten.
    card.appendChild(el("div", {class: "rem-row rem-grid rem-words-grid"
                                       + (w.exists ? "" : " missing")},
      el("code", {class: "rem-word"}, "!start " + w.word),
      icon("arrow"),
      selection(null, options, w.sequence, async (v) =>
        remAdopt(await ask("remote_word", {action: "set", word: w.word, sequence: v}))),
      el("button", {class: "btn quiet rem-action", title: "Freigabe entfernen", onclick: async () =>
        remAdopt(await ask("remote_word", {action: "remove", word: w.word}))}, icon("trash"))));
  }
  if (!s.words.length) {
    card.appendChild(el("p", {class: "hint"},
      "Noch kein Wort freigegeben. Ohne eines startet hier nichts."));
  }
  const word = el("input", {autocomplete: "off", placeholder: "wort"});
  const sequence = selection(null, [{value: "", text: "Sequenz wählen …"}].concat(choices), "",
    () => {});
  const add = async () => remAdopt(await ask("remote_word",
    {action: "set", word: word.value, sequence: sequence.value}));
  word.addEventListener("keydown", (e) => { if (e.key === "Enter") add(); });
  card.appendChild(el("div", {class: "rem-row rem-grid rem-words-grid rem-add", id: "rem-word-add"},
    el("span", {class: "rem-word-cell"}, el("span", {class: "rem-word"}, "!start"), word),
    icon("arrow"), sequence,
    el("button", {class: "btn rem-action", onclick: add}, icon("plus"), "freigeben")));
  return card;
}

function remUsersCard() {
  const s = R.settings;
  const card = el("div", {class: "share-card", id: "rem-users"},
    remCardHead("Wer darf starten",
      "Es zählt die Discord-ID, nicht der Name. Trag auch dich selbst ein.", "rem-users-help"));
  for (const u of s.users) {
    card.appendChild(el("div", {class: "rem-row rem-grid rem-users-grid"},
      el("span", {}, u.name || "ohne Namen"),
      el("span", {class: "small mono"}, u.id),
      el("button", {class: "btn quiet rem-action", title: "nicht mehr erlauben", onclick: async () =>
        remAdopt(await ask("remote_user", {action: "remove", id: u.id}))}, icon("trash"))));
  }
  if (!s.users.length) {
    card.appendChild(el("p", {class: "hint"},
      "Noch niemand. Im Kanal etwas schreiben lassen, dann rechts „erlauben“ klicken."));
  }
  // Dieselbe Reihenfolge wie die Liste darueber: Name, dann ID. Die
  // Eingabezeile fragte erst die ID und dann den Namen — umgekehrt zu dem, was
  // direkt darueber stand.
  const name = el("input", {autocomplete: "off", placeholder: "Name (nur Anzeige)"});
  const id = el("input", {autocomplete: "off", placeholder: "Discord-ID"});
  card.appendChild(el("div", {class: "rem-row rem-grid rem-users-grid rem-add", id: "rem-user-add"},
    name, id,
    el("button", {class: "btn rem-action", onclick: async () => remAdopt(await ask("remote_user",
      {action: "add", id: id.value, name: name.value}))}, icon("plus"), "erlauben")));
  return card;
}

/* -------------------------------------------------------------- rechts */

function remRenderRight() {
  const st = R.status || {};
  const head = el("div", {class: "section", id: "rem-state"},
    heading("IM KANAL", "Letzte Meldung des Bots. Er liest alle fünf Sekunden, solange das " +
      "Programm läuft.",
      "rem-state-help"),
    ...remConnection(st));
  const seen = el("div", {class: "section", id: "rem-seen"},
    heading("ZULETZT IM KANAL", "Wer zuletzt geschrieben hat. „erlauben“ gibt die Person frei.", "rem-seen-help"));
  for (const p of st.seen || []) {
    seen.appendChild(el("div", {class: "rem-row"},
      el("span", {class: "grow"}, p.name), el("span", {class: "small"}, remAgo(p.at)),
      p.allowed
        ? el("span", {class: "overview-ok small"}, icon("check"), "darf")
        : el("button", {class: "btn quiet", onclick: async () => remAdopt(
            await ask("remote_user", {action: "add", id: p.id, name: p.name}))},
            icon("plus"), "erlauben")));
  }
  if (!(st.seen || []).length)
    seen.appendChild(el("p", {class: "hint"}, "Noch niemand gesehen."));
  const log = el("div", {class: "section", id: "rem-log"},
    heading("LETZTE BEFEHLE", "Was aus dem Kanal kam und was daraus wurde, neueste "
      + "oben.", "rem-log-help"));
  for (const e of st.log || []) {
    log.appendChild(el("div", {class: "rem-log" + (e.ok ? "" : " refused")},
      el("span", {class: "small mono"}, remClock(e.at)),
      el("span", {class: "grow"}, e.who + ": " + e.text)));
  }
  if (!(st.log || []).length) log.appendChild(el("p", {class: "hint"}, "Noch nichts."));
  const commands = el("div", {class: "section growing"},
    heading("IN DISCORD", "Gross-/Kleinschreibung egal. Jeder PC antwortet einzeln.", "rem-commands-help"),
    remCommand("!start <wort>", "startet nach " + R.lead + " s, auf allen PCs gleichzeitig"),
    remCommand("!stop  oder  \u{1F6D1}", "hält Lauf oder Countdown an (\u{1F6D1} unter dem !start)"),
    remCommand("!status", "jeder PC sagt, was läuft und welche Wörter er kennt"));
  $("rem-right").replaceChildren(head, seen, log, commands);
}

function remCommand(text, what) {
  return el("div", {class: "rem-row"}, el("code", {class: "rem-word"}, text),
    el("span", {class: "small grow"}, what));
}

/** Lampe und Satz: verbunden, aus, Fehler — oder gar kein Hauptprozess. */
function remConnection(st) {
  let lamp = "", text;
  if (!st.alive) {
    text = "Das Programm läuft nicht, deshalb liest der Bot nicht.";
  } else if (!st.enabled) {
    text = "Fernstart ist aus.";
  } else if (st.error) {
    lamp = "err"; text = st.error;
  } else if (st.connected) {
    lamp = "on";
    text = "Bot „" + st.bot_name + "“ liest #" + st.channel_name
      + (st.last_poll ? " · zuletzt " + remAgo(st.last_poll) : "");
  } else {
    text = st.ready ? "verbindet …" : "Token oder Kanal fehlt.";
  }
  const out = [el("div", {class: "row"}, el("span", {class: "lamp " + lamp}),
    el("span", {class: "grow"}, text))];
  if (st.alive && st.content_missing) {
    out.push(el("p", {class: "hint warning"}, "Nachrichten kommen leer an — im "
      + "Developer-Portal unter „Bot“ den „Message Content Intent“ einschalten."));
  }
  if (st.alive && st.clock_offset !== null && st.clock_offset !== undefined
      && Math.abs(st.clock_offset) > 2) {
    out.push(el("p", {class: "hint warning"}, "Die Uhr dieses PCs weicht um "
      + Math.round(st.clock_offset) + " s von Discord ab — Windows-Zeit "
      + "synchronisieren, sonst startet er versetzt."));
  }
  return out;
}

/* Der Reiter bearbeitet `config.json` — eine ANDERE Datei als der Editor, also
 * liegt sein Zustand neben `S`: `C` ist die Antwort von `config_read()`,
 * `cfgChanged` sammelt, was noch nicht geschrieben ist.
 *
 * Gespeichert wird auf Knopfdruck: die Werte greifen in einen laufenden Lauf,
 * und eine halb getippte Zahl darf nicht schon gelten. */
let C = null;
let cfgChanged = {};
let cfgSection = 0;
let cfgSearch = "";
let cfgCorrections = [];

async function renderSettings(fresh) {
  if (fresh || !C) {
    const answer = await ask("config_read");
    // Zwischen Frage und Antwort kann umgeschaltet worden sein.
    if (!answer || view !== "settings") return;
    C = answer;
    // Was inzwischen von aussen genauso gesetzt wurde, ist keine Aenderung mehr.
    for (const k of Object.keys(cfgChanged))
      if (cfgEqual(cfgChanged[k], C.values[k])) delete cfgChanged[k];
  }
  const memo = rememberFocus();
  renderCfgList();
  renderCfgFields();
  renderCfgRight();
  restoreFocus(memo);
  // Der Entwurf überlebt den Reiterwechsel, gilt aber noch nicht: das muss man
  // auch sehen, wenn man woanders ist.
  const open = Object.keys(cfgChanged).length, tab = document.querySelector('.tab[data-view="settings"]');
  tab.classList.toggle("pending", !!open);
  tab.title = open ? countText(open, "Änderung", "Änderungen") + " nicht gespeichert" : "";
}

/** Gleicher Wert? Arrays über ihre Darstellung, alles andere strikt. */
function cfgEqual(a, b) {
  if (Array.isArray(a) || Array.isArray(b)) return JSON.stringify(a) === JSON.stringify(b);
  return a === b;
}

function cfgValue(key) {
  return Object.prototype.hasOwnProperty.call(cfgChanged, key)
    ? cfgChanged[key] : C.values[key];
}

function cfgSet(key, value) {
  if (cfgEqual(value, C.values[key])) delete cfgChanged[key];
  else cfgChanged[key] = value;
  // Eine neue Eingabe macht die Korrekturmeldung von vorhin gegenstandslos.
  cfgCorrections = [];
  renderSettings();
}

/** Wirkt das Feld überhaupt — oder hängt es an einem Schalter, der aus ist? */
function cfgActive(key) {
  const m = C.meta[key] || {};
  if (m.dep && !cfgValue(m.dep)) return false;
  if (m.dep_not && cfgValue(m.dep_not)) return false;
  if (m.dep_min && !(Number(cfgValue(m.dep_min)) > 0)) return false;
  return true;
}

function cfgWhy(m) {
  const otherKind = m.dep || m.dep_not || m.dep_min;
  const name = (C.meta[otherKind] && C.meta[otherKind].label) || otherKind;
  if (m.dep) return "Wirkt nur, wenn „" + name + "“ an ist.";
  if (m.dep_not) return "Wirkt nur, wenn „" + name + "“ aus ist.";
  return "Wirkt nur, wenn „" + name + "“ grösser als 0 ist.";
}

function cfgMatches(key) {
  if (studio.changes && !(key in cfgChanged) && cfgEqual(C.values[key],C.defaults[key])) return false;
  if (!cfgSearch) return true;
  const m = C.meta[key] || {};
  return (key + " " + (m.label || "") + " " + (m.help || ""))
    .toLowerCase().includes(cfgSearch);
}

/** Ein Wert als Text — für „Standard: …" und die Änderungskarten. */
function cfgText(value, m) {
  m = m || {};
  if (value === null || value === undefined || value === "")
    return m.empty || (value === "" ? "(leer)" : "keiner");
  if (value === true) return "an";
  if (value === false) return "aus";
  if (Array.isArray(value)) return "(" + value.join(", ") + ")";
  if (m.options) {
    const t = m.options.find((o) => cfgEqual(o.value, value));
    if (t) return t.text;
  }
  if (value === 0 && m.empty) return "0 — " + m.empty;
  return String(value) + (m.unit ? " " + m.unit : "");
}

function renderCfgList() {
  const target = $("cfg-list");
  target.replaceChildren();
  C.sections.forEach((a, i) => {
    const open = a.keys.filter((k) => k in cfgChanged).length;
    const match = cfgSearch || studio.changes ? a.keys.filter(cfgMatches).length : 0;
    if (studio.changes && !match) return;
    target.appendChild(el("button", {
      class: "cfg-nav" + (!cfgSearch && i === cfgSection ? " on" : ""),
      "data-section": String(i),
      onclick: () => {
        const searching = !!cfgSearch;
        cfgSearch = ""; $("cfg-search").value = ""; cfgSection = i;
        if (searching) renderSettings(); else cfgMarkSection();
        cfgScrollTo(i);
      },
    },
      el("span", {class: "grow"}, a.title),
      cfgSearch ? el("span", {class: "small mono"}, match ? match + "×" : "") : null,
      open ? el("span", {class: "num"}, open) : null));
  });
}

function cfgLlmStatistics() {
  const content = el("div", {class: "llm-metrics", "aria-live": "polite"});
  const refresh = el("button", {class: "btn quiet", onclick: update}, "Aktualisieren");
  const title = el("span", {class: "grow heading"}, "LLM-Statistik");
  const model = el("div", {class: "hint"});
  async function update() {
    refresh.disabled = true;
    const stats = await ask("llm_statistics");
    refresh.disabled = false;
    if (!stats || stats.error) {
      content.textContent = stats?.error || "Statistik nicht verfügbar.";
      return;
    }
    const number = n => n.toLocaleString("de-DE");
    const metric = (label, value) => el("div", {}, el("strong", {}, value), el("span", {}, label));
    model.textContent = (stats.model || stats.provider) + " · seit Beginn der Aufzeichnung";
    content.replaceChildren(
      metric("Anfragen", number(stats.requests)),
      metric("Ø Antwortzeit", stats.average_ms == null ? "–" : number(stats.average_ms / 1000) + " s"),
      metric("Tokens gemeldet", stats.reported ? number(stats.tokens) : "–"),
      metric("Timeouts", number(stats.timeouts)),
      metric("Erkennungsquote", stats.rate == null ? "–" : number(stats.rate) + " %"),
      metric("Bildtreffer", number(stats.image_hits)),
      el("p", {class: "hint"}, number(stats.recognized) + " von " + number(stats.checks) +
        " Versuchen lieferten einen Namen. Die Quote bewertet keine inhaltliche Richtigkeit. " +
        number(stats.warmups) + " Aufwärmanfragen · " + number(stats.errors) + " Fehler inkl. Timeouts · " +
        number(stats.reported) + " Anfragen mit Tokenangabe."));
  }
  update();
  return el("section", {id: "llm-stats"}, el("div", {class: "row"}, title, refresh), model, content);
}

function renderCfgFields() {
  const target = $("cfg-fields");
  // VOR dem Leeren lesen: danach ist die Mitte kurz leer, und wer dann nach
  // `scrollTop` fragt, bekommt 0.
  const scrolled = target.scrollTop;
  target.replaceChildren();
  if (C.error) {
    target.appendChild(el("p", {class: "empty", style: "color:var(--err)"}, C.error));
    return;
  }
  // **Alle Abschnitte stehen auf EINER Seite, die Liste links springt nur.**
  // Vorher zeigte die Mitte genau einen Abschnitt — bei „Programmstart" also
  // ein einziges Feld über einer leeren Fläche, und wer einen Wert suchte,
  // klickte sich durch vierzehn Seiten. Jetzt scrollt man durch, und die
  // Liste zeigt mit, wo man steht (`cfgSpy`). Bei einer Suche bleiben nur die
  // Abschnitte mit Treffern — wer sucht, weiss ja gerade nicht, wo der Wert steht.
  const groups = C.sections.map((a, i) => [a, i])
    .filter(([a]) => (!cfgSearch && !studio.changes) || a.keys.some(cfgMatches));
  if (!groups.length) {
    target.appendChild(el("p", {class: "empty"}, studio.changes && !cfgSearch ?
      "Alle Einstellungen entsprechen dem Standard." : "Kein Feld passt zu „" + cfgSearch + "“."));
    return;
  }
  for (const [a, i] of groups) {
    target.appendChild(el("div", {class: "cfg-group", id: "cfg-sec-" + i}, a.title, studioReset(a)));
    if (a.keys.includes("llm_enabled")) target.appendChild(cfgLlmStatistics());
    for (const key of a.keys) if (cfgMatches(key)) target.appendChild(cfgRow(key));
  }
  // Ein Neuaufbau nach einer Änderung darf die Stelle nicht verlieren, an der
  // man gerade liest.
  target.scrollTop = scrolled;
}

/** Scrollt die Mitte zum Abschnitt `i`. */
function cfgScrollTo(i) {
  const head = document.getElementById("cfg-sec-" + i);
  if (!head) return;
  cfgSpyPausedUntil = Date.now() + 700;
  $("cfg-fields").scrollTo({top: head.offsetTop - 8, behavior: "smooth"});
}

/** Welcher Abschnitt oben steht — die Liste links folgt dem Scrollen. */
let cfgSpyPausedUntil = 0;
function cfgSpy() {
  if (!C || cfgSearch || Date.now() < cfgSpyPausedUntil) return;
  const box = $("cfg-fields");
  // Ganz unten bleibt der gewählte stehen: die letzten, kurzen Abschnitte
  // erreichen den oberen Rand nie, und ein Klick darauf soll nicht sofort vom
  // vorletzten überschrieben werden.
  if (box.scrollTop + box.clientHeight >= box.scrollHeight - 2) return;
  let current = 0;
  for (const head of box.querySelectorAll(".cfg-group[id^='cfg-sec-']")) {
    if (head.offsetTop - box.scrollTop <= 40) current = Number(head.id.slice(8));
  }
  if (current !== cfgSection) { cfgSection = current; cfgMarkSection(); }
}

/** Markiert den aktuellen Abschnitt in der Liste, ohne sie neu zu bauen. */
function cfgMarkSection() {
  for (const n of document.querySelectorAll(".cfg-nav"))
    n.classList.toggle("on", !cfgSearch && Number(n.dataset.section) === cfgSection);
}

/* Welches Feld gerade angesprungen wurde (Sprungmarke aus einem anderen
 * Reiter). Als Schlüssel, nicht als Element: die Zeilen werden bei jeder
 * Antwort neu gebaut. */
let cfgFlashKey = null;

function cfgRow(key) {
  const m = C.meta[key] || {label: key, kind: "text"};
  const active = cfgActive(key);
  const left = el("div", {},
    el("div", {class: "cfg-name"}, m.label),
    el("div", {class: "cfg-key"}, key),
    m.help ? el("p", {class: "hint", style: "margin-top:5px"}, m.help) : null,
    active ? null : el("p", {class: "hint", style: "margin-top:5px;color:var(--accent)"},
                      cfgWhy(m)));
  const right = el("div", {class: "cfg-rights"},
    cfgControl(key, m), cfgEmpty(key, m), cfgDefault(key, m),
    cfgAction(key, m));
  return el("div", {class: "cfg-row" + (key in cfgChanged ? " changed" : "") +
                           (active ? "" : " faded") + (key === cfgFlashKey ? " flash" : ""),
                    id: "cfg-row-" + key}, left, right);
}

/** Der Knopf UNTER einem Feld, wenn die Meta-Tabelle einen anmeldet.
 *
 * **Es gibt genau einen, und der Grund steht in `config_meta.py`:** den
 * Katalog konnte bis hierhin nur `python tools/catalog.py` anlegen — also
 * ausgerechnet die Datei, ohne die das LLM frei raet und die Kategorie leer
 * bleibt, liess sich im Fenster nicht beschaffen. Generisch statt als
 * Sonderfall, damit der naechste Fall keinen zweiten Bedienweg erfindet.
 */
function cfgAction(key, m) {
  const stamp = (C.states || {})[key];
  if (!m.action && !stamp) return null;
  return el("div", {class: "column", style: "gap:4px;margin-top:6px"},
    m.action ? el("button", {class: "btn quiet wide",
      onclick: () => cfgCallAction(key, m)}, m.action.text) : null,
    // **Der Pfad sagt nicht, ob die Datei da ist und wie alt sie ist.** Bei
    // einer Liste, die man holt, ist genau das die Frage — und ohne Antwort
    // holt man sie entweder nie wieder oder jedes Mal.
    stamp ? el("p", {class: "hint", style: "margin:0"}, stamp) : null);
}

async function cfgCallAction(key, m) {
  // Ein Netzabruf dauert, und der Reiter zeichnet sich danach neu: ohne den
  // Kasten saehe das Fenster in der Zwischenzeit tot aus.
  const answer = await withWork("ask", m.action.command, null,
    m.action.text, "Das kann ein paar Sekunden dauern.");
  if (!answer) return;
  // Geklappt, aber mit Vorbehalt (ein Konstrukt in der Antwort, das das
  // Werkzeug nicht kannte): dann sagt die Bruecke die Art selbst.
  setStatus({text: answer.message || "Fertig.",
               kind: answer.kind || (answer.ok ? "ok" : "err")});
  // Der Wert im Feld kann sich dabei geaendert haben (der Pfad wird
  // eingetragen) — frisch lesen statt den alten Stand stehen zu lassen.
  if (answer.ok) renderSettings(true);
}

function cfgControl(key, m) {
  const value = cfgValue(key);
  const setter = (v) => cfgSet(key, v);
  if (m.kind === "bool") return toggle(value ? "an" : "aus", value, setter);
  if (m.kind === "enum") return cfgTiles(key, m, value);
  if (m.kind === "xy") return cfgPosition(key, m, value);
  if (m.kind === "area") {
    const field = el("textarea", {});
    field.value = value === null || value === undefined ? "" : String(value);
    field.addEventListener("change", () => setter(field.value.trim() || null));
    return field;
  }
  if (m.kind === "text") {
    const field = el("input", {autocomplete: "off",
                              value: value === null || value === undefined ? "" : String(value)});
    field.addEventListener("change", () => {
      const raw = field.value.trim();
      setter(raw === "" && (C.optional || []).includes(key) ? null : raw);
    });
    field.addEventListener("keydown", (e) => { if (e.key === "Enter") field.blur(); });
    return field;
  }
  return cfgNumber(key, m, value);
}

function cfgNumber(key, m, value) {
  const optional = (C.optional || []).includes(key);
  const field = el("input", {type: "number", step: m.kind === "int" ? "1" : "any",
                            value: value === null || value === undefined ? "" : value});
  if (m.kind === "ratio") { field.setAttribute("min", "0"); field.setAttribute("max", "1"); }
  field.addEventListener("change", () => {
    const raw = field.value.trim();
    // Leer heisst `null`, wo die Dataclass das erlaubt, und sonst 0. Der
    // Unterschied ist nicht kosmetisch: click_max_total = 0 waere „nach null
    // Klicks stoppen", null dagegen „unbegrenzt".
    if (raw === "") return cfgSet(key, optional ? null : 0);
    let z = Number(raw);
    // Fehleingabe wiederholen statt uebernehmen — dieselbe Regel wie in den
    // Konsolen-Editoren. Der Neuaufbau stellt den alten Wert wieder her.
    if (!isFinite(z)) return renderSettings();
    if (m.kind === "int") z = Math.round(z);
    if (m.kind === "ratio") z = Math.max(0, Math.min(1, z));
    cfgSet(key, z);
  });
  field.addEventListener("keydown", (e) => { if (e.key === "Enter") field.blur(); });
  // Ein Prozentwert liest sich als Prozent, nicht als 0.8 — die Datei traegt
  // trotzdem die Zahl, mit der der Vergleich rechnet.
  const extra = m.kind === "ratio" ? "= " + Math.round((Number(value) || 0) * 100) + " %"
                                   : (m.unit || "");
  if (!extra) return field;
  return el("div", {class: "cfg-unit"}, field, el("span", {class: "unit"}, extra));
}

/** Feste kurze Auswahl als Kacheln — dieselbe Regel wie beim Block-Typ. */
function cfgTiles(key, m, value) {
  return el("div", {class: "cfg-chips"}, (m.options || []).map((o) =>
    el("button", {class: "type-chip" + (cfgEqual(o.value, value) ? " on" : ""),
                  onclick: () => cfgSet(key, o.value)}, o.text)));
}

/** `scan_park_mouse`: aus (`false`) oder eine Stelle (`[x, y]`). */
function cfgPosition(key, m, value) {
  const on = Array.isArray(value);
  const xy = on ? value : [0, 0];
  const setXY = (i, v) => {
    const next = [Number(xy[0]) || 0, Number(xy[1]) || 0];
    next[i] = Math.round(Number(v) || 0);
    cfgSet(key, next);
  };
  const number = (i) => {
    const f = el("input", {type: "number", step: "1", value: xy[i], disabled: !on});
    f.addEventListener("change", () => setXY(i, f.value));
    return f;
  };
  return el("div", {class: "column", style: "gap:6px"},
    toggle(on ? "parken" : "aus", on, (v) => cfgSet(key, v ? [xy[0], xy[1]] : false)),
    on ? el("div", {class: "grid2"}, number(0), number(1)) : null,
    // Eine Stelle faehrt man an, statt sie zu tippen — derselbe Weg wie beim
    // Klick-Block. Messen kann das nur ein Prozess auf demselben Rechner, und
    // das ist dieser hier.
    on ? el("button", {class: "btn quiet", onclick: () => cfgCapturePosition(key)},
            icon("crosshair"), "mit der Maus setzen") : null,
    on ? el("p", {class: "hint"}, "Maus im Spiel an die Stelle, dann ENTER.") : null);
}

async function cfgCapturePosition(key) {
  setStatus({text: "Maus an die Stelle bewegen und ENTER drücken (ESC bricht ab).",
               kind: "warn"});
  const answer = await withWait("ask", "mouse_position");
  if (!answer) return;
  if (!answer.ok) return setStatus({text: answer.message || "Abgebrochen.", kind: "warn"});
  cfgSet(key, [answer.x, answer.y]);
  setStatus({text: "Parkposition: (" + answer.x + ", " + answer.y + ")", kind: "ok"});
}

/** Was ein leeres Feld bzw. eine 0 hier bedeutet — nur dann, wenn es so steht.
 *
 * Ohne diese Zeile liest sich eine 0 wie „aus", und bei `click_max_total` heisst
 * sie das Gegenteil. Sie steht deshalb am Wert und nicht in der Erklaerung: dort
 * las man sie erst, wenn man schon zweifelte. */
function cfgEmpty(key, m) {
  const value = cfgValue(key);
  const empty = value === null || value === undefined || value === "" || value === 0;
  if (!m.empty || !empty) return null;
  return el("span", {class: "cfg-default"}, "= " + m.empty);
}

/** Wie lang der Standardwert IM KNOPF stehen darf, bevor er in den Tooltip
 *  wandert. Eine Zahl, „an", ein Enum-Text passen; ein Satz nicht. */
const DEFAULT_MAX = 24;

function cfgDefault(key, m) {
  const defaultValue = C.defaults[key];
  if (cfgEqual(cfgValue(key), defaultValue))
    return el("span", {class: "cfg-default"}, "Standard");
  // **Ein Knopf sagt, was er TUT** — dieselbe Regel wie beim Rückgängig im
  // Scans-Reiter. `cfgText()` gibt bei einem leeren Standardwert den
  // `empty`-Satz zurück ("Kategorie und Namen bleiben Handarbeit"), und der
  // stand hier als Beschriftung: der Knopf war breiter als seine Spalte und
  // lief rechts aus dem Fenster. Der Satz steht ohnehin schon eine Zeile
  // höher an `cfgEmpty()` — hier gehört hin, worauf zurückgesetzt wird.
  const raw = (defaultValue === null || defaultValue === undefined || defaultValue === "")
    ? "(leer)" : cfgText(defaultValue, m);
  const short = raw.length > DEFAULT_MAX;
  return el("button", {class: "btn quiet cfg-default",
                       title: "auf den Standardwert zurücksetzen"
                              + (short ? ": " + raw : ""),
                       onclick: () => cfgSet(key, defaultValue)},
            icon("reset"), "Standard" + (short ? "" : ": " + raw));
}

function renderCfgRight() {
  const target = $("cfg-right");
  const keys = Object.keys(cfgChanged);
  target.replaceChildren();

  const head = el("div", {class: "section"},
    el("div", {class: "row"},
      el("span", {class: "heading grow"}, "ÄNDERUNGEN"),
      keys.length ? el("span", {class: "num"}, keys.length) : null),
    // Der Knopf sagt, was er TUT; wohin, steht im Tooltip. „In config.json
    // schreiben" nannte die Datei statt des Zwecks.
    el("button", {class: "btn primary", disabled: !keys.length, onclick: cfgSave,
                  title: "Schreibt die Änderungen nach config.json — sie gelten für alle Sequenzen"},
       "Einstellungen speichern"),
    keys.length ? el("button", {class: "btn", onclick: () => {
      cfgChanged = {}; cfgCorrections = []; renderSettings();
    }}, "Änderungen verwerfen") : null);
  target.appendChild(head);

  const listEl = el("div", {class: "section growing"});
  if (!keys.length && !cfgCorrections.length) {
    listEl.appendChild(el("p", {class: "hint"},
      "Nichts geändert."));
  }
  for (const key of keys) {
    const m = C.meta[key] || {};
    listEl.appendChild(el("div", {class: "cfg-card"},
      el("div", {class: "row"},
        // Ein Klick auf den Namen springt zum Feld — bei vierzehn Abschnitten
        // auf einer Seite sucht man es sonst.
        el("button", {class: "grow cfg-jump", title: "Zum Feld springen",
                      onclick: () => goTo({view: "settings", key: key})}, m.label || key),
        el("button", {class: "btn quiet", title: "diese Änderung zurücknehmen",
                      onclick: () => cfgSet(key, C.values[key])}, "zurück")),
      el("div", {class: "cfg-key"}, key),
      el("div", {class: "row small"},
        el("span", {class: "cfg-old"}, cfgText(C.values[key], m)), "→",
        el("span", {class: "cfg-new"}, cfgText(cfgChanged[key], m)))));
  }
  // Korrekturen stehen, bis der naechste Wert angefasst wird: die Datei enthaelt
  // dann etwas anderes als eingegeben, und das darf nicht stillschweigend
  // passieren.
  for (const k of cfgCorrections) {
    const m = C.meta[k.key] || {};
    listEl.appendChild(el("div", {class: "cfg-card warn"},
      el("div", {style: "font-size:12px;color:var(--accent)"}, "korrigiert beim Speichern"),
      el("div", {class: "cfg-key"}, k.key),
      el("div", {class: "row small"},
        el("span", {class: "cfg-old"}, cfgText(k.sent, m)), "→",
        el("span", {class: "cfg-new"}, cfgText(k.became, m)))));
  }
  target.appendChild(listEl);

  target.appendChild(el("div", {class: "section"},
    el("p", {class: "hint"},
      "Gilt nach dem Speichern sofort, auch für einen laufenden Lauf."),
    el("p", {class: "cfg-key path-text"}, ...pathWithBreaks(C.path || ""))));
}

/** Ein Pfad, der an seinen Trennern umbricht statt mitten im Wort.
 *
 * `word-break:break-all` brach „config.json" in „c" und „onfig.json" — ein
 * Pfad liest sich in Stücken zwischen den Schrägstrichen, also darf er genau
 * dort umbrechen. */
function pathWithBreaks(text) {
  const out = [];
  for (const piece of String(text).split(/(?<=[\\/])/)) {
    out.push(piece);
    out.push(el("wbr"));
  }
  return out;
}

async function cfgSave() {
  // Ein Feld, in dem gerade getippt wird, meldet erst beim Verlassen.
  if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
  const values = Object.assign({}, cfgChanged);
  const count = Object.keys(values).length;
  if (!count) return;
  const answer = await ask("config_write", {values: values});
  if (!answer) return;
  if (!answer.ok)
    return setStatus({text: answer.message || "Nicht gespeichert.", kind: "err"});
  C.values = answer.values;
  cfgChanged = {};
  cfgCorrections = answer.corrections || [];
  setStatus({
    text: count + (count === 1 ? " Einstellung" : " Einstellungen") + " gespeichert." +
          (cfgCorrections.length ? "  " + cfgCorrections.length + " davon korrigiert." : ""),
    kind: cfgCorrections.length ? "warn" : "ok"});
  renderSettings();
}

/** Die Sequenz wechseln — erst offene Scan-Änderungen wegschreiben.
 *
 * Die Rückfrage nach ungespeicherten Änderungen kennt nur die SEQUENZ
 * (`_dirty`); die Scans haben ihren eigenen Merker (`_scan_dirty`), und
 * `load` wirft sie über `_scan_init()` wortlos weg. Erreichbar war das kaum,
 * solange die Auswahl nur im Editor stand — jetzt steht sie im Scans-Reiter
 * selbst, also direkt neben der Arbeit, die verlorenginge.
 *
 * Gefragt wird trotzdem nicht: der Reiter speichert ohnehin von selbst (900 ms
 * nach der letzten Änderung), ein Verwerfen-Modell gibt es dort gar nicht. Das
 * hier ist derselbe Griff, nur sofort statt nach der Wartezeit. Scheitert er —
 * etwa weil die Sequenzdatei ausserhalb geändert wurde —, bleibt es beim
 * bisherigen Stand, statt die Arbeit im Vorbeigehen mitzunehmen.
 */
async function switchSequence(command, data) {
  clearTimeout(scanAutoSaveTimer);
  if (scanSaving || SC?.dirty) {
    const answer = await saveScans();
    if (!answer) return false;
    if (answer.dirty) {
      setStatus(answer.status);
      if (view === "scans") await renderScans();
      return false;
    }
  }
  return call(command, data);
}

/* --------------------------------------------------------------- Verdrahtung */

function wire() {
  for (const t of document.querySelectorAll(".tab"))
    t.addEventListener("click", () => setView(t.dataset.view, true));

  // Die Auswahl laedt — es gibt keinen Laden-Knopf mehr, der nur bestaetigt,
  // was die Auswahl schon gesagt hat. Die Rueckfrage bei ungespeicherten
  // Aenderungen kommt wie bisher aus der Bruecke (`S.question`).
  $("seq-select").addEventListener("change",
    () => switchSequence("load", {name: $("seq-select").value}));
  $("btn-new").addEventListener("click", () => switchSequence("new"));
  $("btn-save").addEventListener("click", saveSequence);
  $("btn-save").prepend(icon("save"));
  $("btn-undo").addEventListener("click", () => call("undo"));
  $("btn-undo").prepend(icon("undo"));
  $("btn-redo").addEventListener("click", () => call("redo"));
  $("btn-redo").prepend(icon("redo"));
  $("status-action").addEventListener("click", () => call("undo"));
  $("status-action").prepend(icon("undo"));
  $("btn-help").addEventListener("click", () => toggleShortcuts());
  $("shortcuts-close").addEventListener("click", () => toggleShortcuts(false));
  $("shortcuts").addEventListener("click", (e) => {
    if (e.target === $("shortcuts")) toggleShortcuts(false);
  });
  $("btn-run").prepend(icon("play"));
  $("btn-recording").addEventListener("click", () => toolsOpen("recording"));
  $("btn-recording").prepend(icon("record"));
  $("scan-window-capture").prepend(icon("refresh"));
  // Ein Knopf, zwei Bedeutungen — er trägt die aktuelle als Beschriftung, damit
  // niemand raten muss, was ein Druck jetzt tut.
  $("btn-run").addEventListener("click", () => sendRun(runWasRunning ? "stop" : "start"));
  // Dieselben zwei Knöpfe für Blöcke und Phasen: was sie meinen, sagt das,
  // was rechts gerade steht.
  $("btn-block-delete").addEventListener("click", () =>
    phaseInInspector() ? deleteSelectedPhase() : call("selection_delete"));
  $("btn-block-copy").addEventListener("click", () =>
    phaseInInspector() ? call("phase_duplicate", {phase: selectedPhase})
                       : call("selection_duplicate"));

  // Phasenleiste und Kanten folgen dem Scrollen und der Fenstergroesse. Ein
  // Frame reicht als Takt — die Rechnung liest nur ein paar Rechtecke.
  let edgeFrame = 0;
  const edgesSoon = () => {
    if (edgeFrame) return;
    edgeFrame = requestAnimationFrame(() => { edgeFrame = 0; updateBoardEdges(); });
  };
  $("board").addEventListener("scroll", edgesSoon, {passive: true});
  $("cfg-fields").addEventListener("scroll", cfgSpy, {passive: true});
  $("board-search").append(icon("search", 14));
  $("board-search").addEventListener("click", () => {
    $("ux-board").hidden = !$("ux-board").hidden;
    studioBoard();
    $("ux-board").querySelector("input")?.focus();
  });
  $("board-more").append(icon("down", 11));
  $("bench-back").append(icon("left", 13));
  $("bench-forward").append(icon("right", 13));
  window.addEventListener("resize", edgesSoon);
  $("board-step-left").appendChild(icon("left", 14));
  $("board-step-right").appendChild(icon("right", 14));
  $("board-step-left").addEventListener("click", () => stepBoard(-1));
  $("board-step-right").addEventListener("click", () => stepBoard(1));

  $("seq-name").addEventListener("change", (e) =>
    call("sequence_set", {field: "name", value: e.target.value}));
  $("seq-cycles").addEventListener("change", (e) =>
    call("sequence_set", {field: "cycles", value: Number(e.target.value) || 0}));
  $("seq-info").addEventListener("change", (e) =>
    call("sequence_set", {field: "description", value: e.target.value}));
  $("seq-next").addEventListener("change", (e) =>
    call("sequence_set", {field: "next_sequence", value: e.target.value}));
  $("seq-next-delay").addEventListener("change", (e) =>
    call("sequence_set", {field: "next_delay", value: Number(e.target.value) || 0}));
  $("point-filter").addEventListener("input", renderPoints);
  // Das Feld selbst wird beim Neuaufbau nicht ersetzt (es steht fest im
  // Dokument), deshalb darf es bei jedem Tastendruck melden.
  $("cfg-search").addEventListener("input", (e) => {
    cfgSearch = e.target.value.trim().toLowerCase();
    renderSettings();
  });

  for (const button of document.querySelectorAll("[data-scan-kind]"))
    button.addEventListener("click", () => scanSetKind(button.dataset.scanKind));
  for (const button of document.querySelectorAll("[data-det-tool]"))
    button.addEventListener("click", () => callScan("region_mode",
      {kind: scanKind, mode: button.dataset.detTool}));

  $("scan-open").addEventListener("change", (e) => {
    scanWizardStep = null;
    callScan("scan_open", {name: e.target.value});
  });
  $("scan-name").addEventListener("change", (e) => {
    if (!SC || !SC.open) return;
    callScan("scan_set", {name: SC.open, field: "name", value: e.target.value});
  });
  $("scan-name").addEventListener("keydown", (e) => {
    if (e.key === "Enter") e.target.blur();
  });
  $("scan-new").addEventListener("click", scanCreate);
  $("scan-free").addEventListener("click", () => {
    scanGuided = !scanGuided;
    renderScans();
  });
  document.querySelectorAll("[data-scan-step]").forEach((button) =>
    button.addEventListener("click", () => {
      scanWizardStep = Number(button.dataset.scanStep);
      scanSteps();
    }));
  $("scan-slots-find").addEventListener("click", () =>
    callScan("scan_mode_set", {mode: "find", kind: scanKind}));
  $("scan-slot-new").addEventListener("click", () =>
    callScan("scan_mode_set", {mode: "slot", kind: scanKind}));
  $("scan-slots-regrid").addEventListener("click", () =>
    callScan("scan_mode_set", {mode: "regrid", kind: scanKind}));
  $("scan-test").addEventListener("click", () => callScan("scan_recognize"));
  $("scan-learn").addEventListener("click", () =>
    callScan("scan_learn_preview", {scope: "all"}));
  document.querySelectorAll("[data-scan-tool]").forEach((button) =>
    button.addEventListener("click", () =>
      callScan("scan_mode_set", {mode: button.dataset.scanTool, kind: scanKind})));
  $("scan-pin").addEventListener("click", () =>
    callScan("scan_mode_set", {mode: SC.mode, kind: scanKind,
                                   pinned: !SC.tool_pinned}));
  $("scan-photo").addEventListener("click", () => callScan("scan_screenshot", {kind: scanKind}));
  $("scan-fullscreen").addEventListener("click", () =>
    callScan("scan_area_set", {kind: scanKind}));
  $("scan-draw-area").addEventListener("click",
    () => callScan("scan_mode_set", {mode: "area", kind: scanKind}));
  $("scan-window-capture").addEventListener("click", scanMaintainWindows);
  $("scan-window").addEventListener("change", (e) => {
    const choice = scanWindows[Number(e.target.value)];
    // Waehlen nimmt NICHT auf — das tut der Knopf darueber. Vorher stand hier
    // beides in einem Griff, und dann sah es aus, als handele die Liste von
    // selbst und der Knopf gar nicht (er holte dasselbe Bild noch einmal).
    if (choice) callScan("scan_area_set",
      {kind: scanKind, area: choice.area, window: choice.id});
    else callScan("scan_area_set", {kind: scanKind});
  });
  $("scan-fit").addEventListener("click", scanFit);
  $("scan-actual-size").addEventListener("click", () => {
    // 1:1 heisst: ein Bildschirm-Pixel ist ein Bildschirm-Pixel. Das Bild ist
    // fuer die Uebertragung verkleinert, also muss der Zoom das ausgleichen.
    scanZoom = SC && SC.photo ? 1 / SC.photo.scale : 1;
    scanZoomManual = true;
    scanApplyZoom();
  });
  for (const head of document.querySelectorAll(".collapse-header")) {
    head.addEventListener("click", () => {
      const s = head.dataset.collapse;
      // Beim ersten Griff die Vorgabe uebernehmen und umdrehen — sonst taete der
      // erste Klick auf einen automatisch zugeklappten Abschnitt nichts.
      collapsed[s] = !(collapsed[s] === null ? collapseDefault(s) : collapsed[s]);
      maintainCollapse();
    });
  }

  const surface = $("scan-overlay");
  const stage = $("scan-stage");
  surface.addEventListener("click", (e) => {
    // Ein Klick, der ein Ziehen beendet hat, ist kein Klick. Ohne das waehlte
    // das Loslassen den Slot gleich noch einmal neu aus.
    if (scanDragDone) { scanDragDone = false; return; }
    const position = scanPositionFromEvent(e);
    if (!position) return;
    // ALT misst den Hintergrund des Slots unter dem Zeiger — ohne den Umweg
    // ueber die Modus-Kachel. Der haeufigste Handgriff nach dem Finden.
    if (e.altKey) return callScan("scan_direct", {x: position[0], y: position[1],
                                                 what: "measure", kind: scanKind});
    // STRG nimmt einen einzelnen Slot zur Auswahl dazu oder heraus — dieselbe
    // Geste wie im Sequenz-Editor.
    callScan("scan_click", {x: position[0], y: position[1], kind: scanKind,
                           additive: e.ctrlKey || e.metaKey});
  });
  // Beim automatischen Finden darf eine Ecke auch im freien Teil der MITTLEREN
  // Buehne liegen. Der Helfer klemmt sie an den Bildrand; die Seitenleisten
  // liegen ausserhalb dieses Elements und koennen die Geste nie ausloesen.
  stage.addEventListener("click", (e) => {
    const position = scanSearchPositionFromStage(e);
    if (position) callScan("scan_click", {x: position[0], y: position[1], kind: scanKind});
  });
  surface.addEventListener("dblclick", (e) => {
    const position = scanPositionFromEvent(e);
    if (position) callScan("scan_direct",
      {x: position[0], y: position[1], what: "click", kind: scanKind});
  });

  // **Einen gewaehlten Slot zieht man, statt vier Zahlen zu tippen.** Gepackt
  // wird nur, was schon gewaehlt IST — damit braucht die Seite keine eigene
  // Trefferregel (die liegt in `_slot_under()` in Python und soll dort bleiben),
  // und die Geste liest sich wie ueberall sonst: erst auswaehlen, dann ziehen.
  surface.addEventListener("mousedown", (e) => {
    if (e.button !== 0 || !SC || SC.mode !== "choice" || SC.corner) return;
    const position = scanPositionFromEvent(e);
    if (!position || !scanSelectedSlots().some((s) => scanInSlot(s, position))) return;
    scanDragStart = position;
    scanDragOffset = [0, 0];
  });
  surface.addEventListener("mousemove", (e) => {
    if (scanDragStart) {
      const position = scanPositionFromEvent(e);
      if (!position) return;
      const dx = position[0] - scanDragStart[0], dy = position[1] - scanDragStart[1];
      // **Ein wackliger Klick ist kein Ziehen.** Unter der Schwelle bleibt es
      // ein Klick (also eine Auswahl); ohne sie verschöbe jedes Anklicken eines
      // gewählten Slots ihn um ein, zwei Pixel — und weil das aussieht wie
      // nichts, fiele es erst beim Erkennen auf.
      if (!scanDragOffset && Math.abs(dx) < 2 && Math.abs(dy) < 2) return;
      scanDragOffset = [dx, dy];
      // Nur zeichnen: geschrieben wird einmal beim Loslassen.
      scanOverlay();
      return;
    }
    // Ausserhalb des Aufziehens nur der Slot unter dem Zeiger — und gezeichnet
    // wird nur, wenn er wechselt, nicht bei jeder Mausbewegung.
    if (!SC || !SC.corner) {
      const hovered = scanSlotAt(scanPositionFromEvent(e));
      if (hovered !== scanHover) { scanHover = hovered; scanOverlay(); }
      return;
    }
    scanPointer = scanPositionFromEvent(e);
    scanOverlay();
  });
  surface.addEventListener("mouseleave", () => {
    if (scanHover !== null) { scanHover = null; scanOverlay(); }
  });
  stage.addEventListener("mousemove", (e) => {
    if (!SC || !SC.corner || !scanSearching()) return;
    const position = scanSearchPositionFromStage(e);
    if (!position) return;
    scanPointer = position;
    scanOverlay();
  });
  // Am Fenster, nicht an der Flaeche: wer ueber den Bildrand hinauszieht,
  // liesse sonst einen Slot am Zeiger kleben.
  window.addEventListener("mouseup", () => {
    if (!scanDragStart) return;
    const [dx, dy] = scanDragOffset || [0, 0];
    scanDragStart = scanDragOffset = null;
    if (!dx && !dy) return;
    scanDragDone = true;
    callScan("scan_move", {dx: dx, dy: dy});
  });
  // Mit STRG zoomen, wie in jedem Bildbetrachter; ohne STRG scrollt die Buehne.
  $("scan-stage").addEventListener("wheel", (e) => {
    if (!e.ctrlKey || !SC || !SC.photo) return;
    e.preventDefault();
    scanZoom = Math.max(0.05, Math.min(4, scanZoom * (e.deltaY < 0 ? 1.15 : 0.87)));
    scanZoomManual = true;
    scanApplyZoom();
  }, {passive: false});

  // **Die Buehne aendert ihre Groesse mit dem Fenster, das Bild tat es nicht.**
  // Wer klein aufnimmt und dann gross zieht, sah sein Bild in einer Ecke kleben;
  // wer gross aufnimmt und klein zieht, musste scrollen. Beides ist derselbe
  // fehlende Handgriff. Ein von Hand gesetzter Zoom bleibt stehen — der ist eine
  // Ansage, die Fenstergroesse nicht.
  let scanFrame = 0;
  window.addEventListener("resize", () => {
    if (view !== "scans" || !SC || !SC.photo || scanZoomManual) return;
    // Gebuendelt: waehrend des Ziehens am Fensterrand feuert das im Dutzend,
    // und jeder Aufruf baut das Overlay neu.
    clearTimeout(scanFrame);
    scanFrame = setTimeout(scanFit, 120);
  });

  $("dialog-cancel").addEventListener("click", closeQuestion);
  $("veil").addEventListener("cancel", (e) => {
    e.preventDefault();
    closeQuestion();
  });
  $("dialog-discard").addEventListener("click", () => proceed(true));
  $("dialog-save").addEventListener("click", () => proceed(false));

  // Ziehen über dem Board darf nicht als "Datei öffnen" enden.
  document.addEventListener("dragover", (e) => { if (drag) e.preventDefault(); });
  document.addEventListener("drop", (e) => e.preventDefault());
  document.addEventListener("keydown", keyboard);
}

async function saveSequence() {
  // Ein Feld, in dem gerade getippt wird, meldet seinen Wert erst beim Verlassen.
  // Ohne das Blur ginge die letzte Eingabe beim Speichern verloren.
  if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
  await call("save");
  // Nur hier nachziehen, nicht in `render()`: die Liste liest jede Sequenzdatei
  // einmal, und `render()` läuft nach JEDEM Befehl. Ändern kann sich die Liste
  // ohnehin nur durch ein Speichern (Umbenennen legt eine neue Datei an).
  if (view === "sequences") renderSequenceList();
}

function inTextField() {
  const a = document.activeElement;
  return a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA" || a.tagName === "SELECT");
}

function keyboard(e) {
  const save = (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s";
  if ($("shortcuts").open || openQuestion) {
    if (save) e.preventDefault();
    if (e.key === "?" && !openQuestion) toggleShortcuts(false);
    return;
  }
  if (e.key === "Escape") {
    if (inTextField()) return document.activeElement.blur();
    if (view === "scans") return callScan("scan_cancel");
    if (view === "settings") return;
    if (selectedPhase !== null) {
      selectedPhase = null;
      return renderPhases();
    }
    if (pointHighlight !== null) {
      pointHighlight = null;
      renderPoints();
      return renderPhases();
    }
    return call("selection_clear");
  }
  if (save) {
    e.preventDefault();
    // Derselbe Griff, drei Dateien: welche gemeint ist, sagt der offene Reiter.
    if (view === "settings") return cfgSave();
    if (view === "scans") return callScan("scan_save");
    return saveSequence();
  }
  if (inTextField()) return;
  if (e.key === "?") { e.preventDefault(); return toggleShortcuts(); }
  if (view === "scans") {
    // STRG+Z steht NACH der Textfeld-Abfrage: in einem Eingabefeld gehoert das
    // Rueckgaengig dem Feld, nicht dem Reiter.
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      return callScan("scan_undo");
    }
    // **Pfeiltasten schieben die Auswahl.** Ein Slot, der drei Pixel daneben
    // liegt, war vorher nur ueber vier Zahlenfelder zu retten — und dreissig
    // gar nicht.
    const nudge = {ArrowLeft: [-1, 0], ArrowRight: [1, 0],
                   ArrowUp: [0, -1], ArrowDown: [0, 1]}[e.key];
    if (nudge && SC && (SC.selection.length || SC.choice.kind === "slot")) {
      e.preventDefault();
      const wide = e.shiftKey ? 10 : 1;
      // Eine GEHALTENE Taste ist ein Verschieben, nicht dreissig: nur der erste
      // Schritt einer Serie kommt auf den Rueckgaengig-Stapel.
      const now = Date.now();
      const inSeries = now - scanNudgeTime < 900;
      scanNudgeTime = now;
      return callScan("scan_move",
                     {dx: nudge[0] * wide, dy: nudge[1] * wide, counts: !inSeries});
    }
    // **Ein Buchstabe ist erst ohne Modifikator ein Werkzeug.** Die Kacheln
    // liegen auf V/G/S/F/K/B, die Erkennungs-Werkzeuge auf R/K/T — und geprueft
    // wurde nur der Buchstabe. Damit schaltete STRG+F (Reflex „suchen") auf
    // „Hintergrundfarbe", STRG+B auf „Bereich" und STRG+R auf „Region": nichts
    // sichtbar passiert, aber der NAECHSTE Klick im Bild tut etwas anderes als
    // erwartet. Genau die Sorte Falle, die ein Modus haben darf und ein
    // Tastendruck nicht. STRG+S und STRG+Z sind vorher schon abgefangen.
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    // **Die Modus-Buchstaben gehoeren der Item-Art.** Ein „S" in der Boss-Ansicht
    // legte sonst einen Slot an — ein Werkzeug fuer etwas, das dort gar nicht
    // vorkommt, und der naechste Klick im Bild haette eine andere Wirkung als
    // die Leiste behauptet.
    if (scanKind === "item") {
      const mode = SCAN_MODES.find((m) => m.shortcut.toLowerCase() === e.key.toLowerCase());
      if (mode) { e.preventDefault(); return callScan("scan_mode_set",
        {mode: mode.key, kind: scanKind}); }
      if (e.key === "Delete" && SC && SC.choice.kind === "slot") {
        e.preventDefault();
        return callScan("scan_slot_delete");
      }
      return;
    }
    // Dieselbe Idee eine Ebene weiter: R und K sind die beiden Werkzeuge der
    // Erkennungs-Scans, T testet. Testen liegt auf einer Taste, weil man beim
    // Einstellen einer Toleranz zehnmal hintereinander testet.
    const tool = {r: "region", k: "action"}[e.key.toLowerCase()];
    if (tool) {
      e.preventDefault();
      return callScan("region_mode", {kind: scanKind, mode: tool});
    }
    if (e.key.toLowerCase() === "t" && SC && detScan()) {
      e.preventDefault();
      return detTest();
    }
    if (e.key === "Delete" && scanKind === "boss" && SC && SC.boss.choice) {
      e.preventDefault();
      return callScan("boss_delete");
    }
    return;
  }
  // Alles Weitere arbeitet auf der Block-Auswahl, die es hier nicht gibt.
  if (view === "settings") return;
  // STRG+Z / STRG+Y gehoeren der Sequenz — auch aus der Uebersicht oder dem
  // Live-Run heraus, denn dort ist dieselbe Sequenz offen.
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
    e.preventDefault();
    return call(e.shiftKey ? "redo" : "undo");
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
    e.preventDefault();
    return call("redo");
  }
  // **Löschen, Duplizieren und Verschieben nur, wo man die Auswahl sieht.** Hier
  // galt „alles ausser Scans und Einstellungen": wer im Bericht oder in der
  // Übersicht Entf drückte, löschte den zuletzt im Editor gewählten Block — ohne
  // ihn zu sehen, und der Hinweis kam erst hinterher. Zurück und Wieder bleiben
  // überall: dort ist dieselbe Sequenz offen, und sie machen nur rückgängig.
  if (view !== "editor") return;
  if (e.key === "Delete" && selectedPhase !== null) {
    e.preventDefault();
    return deleteSelectedPhase();
  }
  if (e.key === "Delete") { e.preventDefault(); return call("selection_delete"); }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "d") {
    e.preventDefault();          // sonst legt der Browser ein Lesezeichen an
    if (phaseInInspector()) return call("phase_duplicate", {phase: selectedPhase});
    return call("selection_duplicate");
  }
  if (e.altKey && e.key === "ArrowUp") { e.preventDefault(); return call("selection_move", {delta: -1}); }
  if (e.altKey && e.key === "ArrowDown") { e.preventDefault(); return call("selection_move", {delta: 1}); }
}

waitForBridge().then(async () => {
  wire();
  edgePulse();
  await call("snapshot");
  // CTRL+ALT+V startet denselben Prozess wie CTRL+ALT+B, nur mit vorgewaehltem
  // Reiter. Erst NACH der ersten Momentaufnahme, weil sie den Wunsch mitbringt.
  await studioInit();
  await benchInit();
  if (S && S.start_view && S.start_view !== "editor") setView(S.start_view);
  else if (studio.prefs.home) setView("home",true);
});
