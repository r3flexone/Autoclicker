/* Gemeinsame Ansichtseinstellungen. Sequenzen und Scans bleiben davon unberührt. */
"use strict";
const studio = {
  prefs:{favorites:{}, folders:{}, links:{}, scale:100}, pending:Promise.resolve(),
  group:"", onlyFavorites:false, query:"", kind:"", folded:new Set(), mini:false,
  changes:false, period:30, first:"", second:"", metric:"gold", history:[]
};
const studioGroups = [
  ["Start",["home"]],
  ["Automatisierung",["sequences","editor","scans"]],
  ["Ausführung",["run","report","market"]],
  ["Verwaltung",["tools","share","remote","settings"]]
];
function studioSave() {
  studio.pending = studio.pending.then(async () => {
    const answer = await ask("studio_preferences",studio.prefs);
    if (answer?.error) setStatus({kind:"err",text:answer.error});
  });
}
function studioAppearance() {
  const prefs = studio.prefs;
  document.documentElement.style.zoom = [90,100,110,125].includes(prefs.scale) ? prefs.scale+"%" : "100%";
  document.body.classList.toggle("studio-tight",!!prefs.compact);
  document.body.classList.toggle("studio-expert",!!prefs.expert);
  document.querySelector(".header .tabs").hidden = !!prefs.collapsed;
  for (const box of document.querySelectorAll(".ux-preferences")) {
    if (box.contains(document.activeElement)) continue;
    const updated=studioOptions();
    updated.open=box.open;
    box.replaceWith(updated);
  }
  $("studio-menu").textContent = prefs.collapsed ? "Menü" : "Suche · Strg+K";
}
function studioButton(label, action, attrs={}) {
  return el("button",{class:"btn quiet",onclick:action,...attrs},label);
}
function studioPref(key,value) {
  studio.prefs[key] = value;
  studioAppearance();
  studioSave();
}
function studioOptions() {
  const p = studio.prefs;
  return el("details",{class:"ux-options ux-preferences"},el("summary",{},"Darstellung & Start"),
    farmSelect("Größe",[[90,"90 %"],[100,"100 %"],[110,"110 %"],[125,"125 %"]],p.scale,
      v => studioPref("scale",Number(v))),
    farmCheck("Kompakte Ansicht",p.compact,v => {studioPref("compact",v); setBoardCompact(v);}),
    farmCheck("Navigation einklappen",p.collapsed,v => studioPref("collapsed",v)),
    farmCheck("Dashboard beim Start",p.home,v => studioPref("home",v)),
    farmCheck("Technische Feldnamen",p.expert,v => {p.mode=v?"expert":"normal";studioPref("expert",v);benchBar();}));
}
function studioNavigate(key) {
  if (key === "record") return toolsOpen("recording");
  if (key === "check") return toolsOpen("check");
  setView(key,true);
}
function studioPalette() {
  const dialog = $("studio-dialog");
  if (dialog.open) return dialog.close();
  const input = el("input",{type:"search",placeholder:"Ansicht, Sequenz, Block oder Einstellung …",
    "aria-label":"Studio durchsuchen",oninput:paint});
  const results = el("div",{class:"ux-results"});
  const entries = [];
  for (const [group,keys] of studioGroups) for (const key of keys) {
    const label = key === "home" ? "Dashboard" : document.querySelector('.tab[data-view="'+key+'"]').textContent;
    entries.push([group,label,()=>studioNavigate(key)]);
  }
  function paint() {
    const q = input.value.trim().toLowerCase();
    results.replaceChildren();
    let last = "", count = 0;
    for (const [group,label,action,extra] of entries) {
      if (!q && !studioGroups.some(g => g[0] === group)) continue;
      if (q && !(label+" "+group+" "+(extra||"")).toLowerCase().includes(q)) continue;
      if (last !== group) results.append(el("b",{},group));
      last = group;
      results.append(studioButton(label,()=>{dialog.close(); action();}));
      if (++count === 60) break;
    }
    if (!count) results.append("Keine Treffer");
  }
  dialog.replaceChildren(el("div",{class:"ux-line"},input,studioButton("Schließen",()=>dialog.close())),results,
    studioButton(studio.prefs.collapsed ? "Reiter einblenden" : "Reiter einklappen",()=>{
      studioPref("collapsed",!studio.prefs.collapsed); dialog.close();
    }));
  dialog.onkeydown = e => {
    e.stopPropagation();
    if (e.key === "Enter" && e.target === input) {
      e.preventDefault();
      results.querySelector("button")?.click();
    }
    if (["ArrowDown","ArrowUp"].includes(e.key)) {
      e.preventDefault();
      const list = [input,...results.querySelectorAll("button")];
      list[(list.indexOf(e.target)+(e.key==="ArrowUp"?-1:1)+list.length)%list.length].focus();
    }
  };
  paint(); dialog.showModal(); input.focus();
  Promise.all([ask("sequence_list"),ask("config_read")]).then(([seq,cfg])=>{
    if (!input.isConnected || !dialog.open) return;
    for (const s of seq||[]) if (!s.broken) entries.push(["Sequenz",s.name,()=>goTo({view:"editor",sequence:s.name})]);
    for (const phase of S.phases) for (const b of phase.blocks)
      entries.push(["Block",phase.name+" · "+(b.row+1)+" · "+(b.title||b.label),()=>{
        clearBlockFilters(); goTo({view:"editor",phase:phase.index,row:b.row});
      },b.label]);
    for (const [key,m] of Object.entries(cfg?.meta||{}))
      entries.push(["Einstellung",m.label||key,()=>{studio.changes=false;goTo({view:"settings",key});},key]);
    if (input.value && document.activeElement===input) paint();
  });
}
async function studioInit() {
  const p = await ask("studio_preferences");
  if (p?.error) setStatus({kind:"err",text:p.error});
  else if (p) {
    for (const key of ["links","folders","favorites"]) {
      p[key]=Object.assign(Object.create(null),p[key] && typeof p[key]==="object"?p[key]:{});
    }
    for (const [name,link] of Object.entries(p.links))
      if (!link || typeof link.item!=="string") delete p.links[name];
    Object.assign(studio.prefs,p);
  }
  studioAppearance();
  if (studio.prefs.compact) setBoardCompact(true);
  $("studio-menu").onclick = studioPalette;
  $("studio-home").onclick = ()=>setView("home",true);
  $("ux-changes").onchange=e=>{studio.changes=e.target.checked;renderSettings();};
  $("cfg-search").after(studioOptions());
  document.addEventListener("keydown",e=>{
    if ((e.ctrlKey||e.metaKey) && !e.altKey && e.key.toLowerCase()==="k" && !document.querySelector("dialog[open]")) {
      e.preventDefault(); e.stopImmediatePropagation(); studioPalette();
    }
  },true);
  const tabs = [...document.querySelectorAll(".header .tab")];
  tabs.forEach((tab,i)=>tab.addEventListener("keydown",e=>{
    const index = {ArrowLeft:(i+tabs.length-1)%tabs.length,ArrowRight:(i+1)%tabs.length,Home:0,End:tabs.length-1}[e.key];
    if (index === undefined) return;
    e.preventDefault(); e.stopPropagation(); tabs[index].focus(); tabs[index].click();
  }));
}
function studioBox(title,...children) {
  return el("section",{class:"share-card ux-box"},el("h3",{},title),...children.map(c=>typeof c==="string"?el("span",{},c):c));
}
function studioGold(n) { return Number.isFinite(n) ? repNumber(n)+" g/h" : "—"; }
function sessionRate(row) {
  return row?.gold != null && row.duration>0 ? row.gold*3600/row.duration : null;
}
async function studioHome() {
  const target = $("view-home");
  const marker = el("p",{role:"status"},"Lade Übersicht …");
  target.replaceChildren(marker);
  const [list,run,report,market] = await Promise.all([
    ask("sequence_list"),ask("run_status"),ask("studio_trends"),ask("studio_market")]);
  if (!marker.isConnected || view!=="home") return;
  const rows = (report?.rows||[]).sort((a,b)=>a.begin.localeCompare(b.begin)), last = rows.at(-1);
  const recent = [...(list||[])].sort((a,b)=> Number(!!studio.prefs.favorites[b.name])-Number(!!studio.prefs.favorites[a.name])
    || (b.last_run?.begin||b.changed)-(a.last_run?.begin||a.changed)).slice(0,5);
  const latest = market?.top?.[0];
  const warnings = (list||[]).filter(s=>s.broken || s.warnings?.length);
  const today = rows.filter(s=>sessionDay(s)===localDay(0) && s.gold!=null);
  const nav = (text,key)=>studioButton(text,()=>studioNavigate(key));
  const timedOut=last?.timeouts>0;
  const blocked=run?.orphaned || !run;
  const liveLabel=blocked?"Unbekannt":run.active?"Aktiv":run.countdown?"Geplant":"Inaktiv";
  target.replaceChildren(el("div",{class:"ux-line"},el("h2",{class:"grow"},"Übersicht"),
    studioButton("Aktualisieren",studioHome), nav("Aufnehmen","record")),
    el("div",{class:"mkt-tiles"},
      mktTile("Live-Run",liveLabel,blocked?"Status prüfen":run.sequence||"Kein aktiver Lauf"),
      mktTile("Letztes Protokoll",last ? repDuration(last.duration) : "—",last?.sequence||"Keine Sitzungen"),
      mktTile("Scanwert heute",today.length ? repNumber(today.reduce((a,s)=>a+s.gold,0))+" g":"—","Erkannte Items · Obergrenze"),
      mktTile("Letzte Timeouts",last ? String(last.timeouts) : "—",last?.begin || "Keine Sitzungen")),
    ...(report?.error ? [el("p",{class:"ux-warning"},report.error)] : []),
    ...(market?.error ? [el("p",{class:"ux-warning"},market.error)] : []),
    el("div",{class:"ux-grid"},
      studioBox("Favoriten & zuletzt verwendet",...recent.map(s=>el("div",{class:"ux-line"},
        el("b",{class:"grow"},s.name),s.broken ? "Nicht ladbar" : [
          studioButton("Öffnen",()=>goTo({view:"editor",sequence:s.name})),studioStartButton(s)])),
        nav("Alle Sequenzen","sequences")),
      studioBox("Nächste Schritte",
        run?.active ? nav("Lauf überwachen","run") : nav("Zum Live-Run","run"),
        timedOut ? studioButton("Timeouts im letzten Protokoll prüfen",()=>{
          setView("report",true,{file:last.file});
        }) : null,
        studioBest(rows),
        warnings.length ? el("span",{class:"warning"},countText(warnings.length,"Sequenz mit Hinweisen","Sequenzen mit Hinweisen")) : null,
        nav("Bestand prüfen","check"),nav("Bericht auswerten","report")),
      studioBox("Markt · letzter Stundenrang",latest ? el("b",{},marketTitle(latest.product||latest.item)+" · "+
        studioGold(latest.rank_gold??latest.gear)) : "Aktuellen Marktstand öffnen",
        market?.created ? farmAge(market.created) : "Kein Zeitstempel",nav("Markt öffnen","market")),
      studioBox("Erste Sequenz",nav("1 · Aufnahme vorbereiten","record"),nav("2 · Scans einrichten","scans"),
        nav("3 · Blöcke bearbeiten","editor"),nav("4 · Lauf kontrollieren","run"))),
    ...linkedTips(rows,market),studioOptions());
}
function studioStartButton(s) {
  if (s.broken) return null;
  return studioButton("Starten",async e=>{
    if (studio.starting) return;
    studio.starting=s.file;
    const button = e.currentTarget;
    button.disabled = true;
    try {
      const status = await ask("run_status");
      if (!status || status.active || status.countdown || status.orphaned) {
        setStatus({kind:"warn",text:"Bitte zuerst den Laufstatus prüfen."}); return;
      }
      if (SC?.dirty) {
        setStatus({kind:"warn",text:"Bitte zuerst die Scan-Änderungen speichern."});return;
      }
      if (!s.open) {
        if (S.dirty || S.tabs?.some(t=>t.name===s.name&&t.dirty)) {
          setStatus({kind:"warn",text:"Vor dem Start einer anderen Sequenz die offenen Änderungen speichern."});
          return;
        }
        await switchSequence("load",{name:s.name});
      }
      if (S.name!==s.name || S.file!==s.file || S.question || SC?.dirty) {
        setStatus({kind:"warn",text:"Bitte die Sequenz öffnen und Änderungen prüfen."}); return;
      }
      if (view==="sequences") renderSequenceList();
      await sendRun("start");
    } finally { studio.starting=null; button.disabled=false; }
  },{title:"„"+s.name+"“ starten",class:"btn launch"});
}

function folderName(s) { return studio.prefs.folders[s.name] || ""; }
function studioLibrary(list) {
  const groups = [...new Set(list.map(folderName).filter(Boolean))].sort();
  if (!groups.includes(studio.group)) studio.group="";
  return el("div",{class:"ux-line ux-library"},
    farmSelect("Ordner",[["","Alle"],...groups.map(k=>[k,k])],studio.group,v=>{
      studio.group=v; renderSequenceList();
    }),farmCheck("Nur Favoriten",studio.onlyFavorites,v=>{studio.onlyFavorites=v;renderSequenceList();}),
    el("small",{},"Ordner gruppieren Sequenzen im Studio. Die Dateien bleiben an ihrem Platz."));
}
function studioCardTools(s) {
  const p = studio.prefs, fav=!!p.favorites[s.name];
  const field = el("input",{placeholder:"Ordner zuweisen",value:folderName(s),maxlength:60,
    "aria-label":"Ordner für "+s.name,onchange:e=>{
      p.folders[s.name]=e.target.value.trim();studioSave();renderSequenceList();
    }});
  return el("div",{class:"ux-line ux-card-tools"},
    studioButton(icon("star",16),()=>{p.favorites[s.name]=!fav;studioSave();renderSequenceList();},
      {class:"btn quiet ux-star","aria-pressed":String(fav),"aria-label":"Favorit "+s.name}),
    field,studioStartButton(s));
}
function clearBlockFilters() {
  studio.query=""; studio.kind=""; studio.folded.clear();
  $("ux-board").open=false;
  if (S) renderPhases();
}
function phaseTime(phase) {
  return phase.blocks.reduce((sum,b)=>sum+b.delay_seconds,0)*(phase.kind==="loop"?phase.repeat||1:1);
}
function studioBoard() {
  const box=$("ux-board");
  if (studio.file!==S.file) {
    studio.file=S.file;studio.folded.clear();studio.query="";studio.kind="";
  }
  const phases=S.phases.filter(p=>p.blocks.length);
  const summary=el("summary",{},"Blöcke suchen & Phasenübersicht");
  box.replaceChildren(summary);
  if (!box.open) return;
  const types=new Map(phases.flatMap(p=>p.blocks.map(b=>[b.type,b.label])));
  if (!types.has(studio.kind)) studio.kind="";
  const results=el("div",{class:"ux-results"});
  const search=el("input",{type:"search",placeholder:"Block suchen",value:studio.query,
    "aria-label":"Block suchen",oninput:e=>{studio.query=e.target.value;paint();}});
  const fold=(p,flag)=>{
    if (flag) studio.folded.add(p.index);else studio.folded.delete(p.index);
    renderPhases();
  };
  function paint() {
    results.replaceChildren();
    const q=studio.query.trim().toLowerCase();
    for (const p of phases) {
      const hits=p.blocks.filter(b=>(!studio.kind||b.type===studio.kind) &&
        [p.name,b.label,b.title,...(b.rows||[]).map(l=>l.text)].join(" ").toLowerCase().includes(q));
      if (!hits.length) continue;
      const closed=studio.folded.has(p.index);
      results.append(el("div",{class:"ux-line"},
        studioButton(p.name+" · "+hits.length+" · "+repDuration(phaseTime(p)),()=>scrollToPhase(p.index),
          {class:"btn quiet grow"}),
        studioButton(closed?"Ausklappen":"Einklappen",()=>fold(p,!closed))));
      if (q || studio.kind) for (const b of hits) results.append(studioButton(
        (b.row+1)+" · "+b.label+" "+b.title,()=>{
          studio.folded.delete(p.index);box.open=false;
          goTo({view:"editor",phase:p.index,row:b.row});
        }));
    }
    if (!results.childElementCount) results.append("Keine passenden Blöcke.");
  }
  const base=phases.reduce((n,p)=>n+phaseTime(p)*(p.kind==="loop"?S.cycles:1),0);
  box.append(el("div",{class:"ux-line"},search,farmSelect("Typ",[["","Alle"],...types],studio.kind,
    v=>{studio.kind=v;paint();}),studioButton("Zurücksetzen",clearBlockFilters)),
    el("small",{},(S.cycles?"Geplante Wartezeit gesamt "+repDuration(base):"Endlos")+
      " · Phasen je Durchlauf, ohne variable Wartezeiten und Aktionen."),results);
  paint();
}
// Ein Blockzähler gilt für genau einen Durchlauf seiner Phase.
// Start und Abschluss laufen nur einmal, Loop-Phasen in jedem Zyklus.
function studioProgress(z) {
  if (!z.cycles || !z.blocks || !z.block || z.started_from) return 0;
  const phases=z.phases?.length ? z.phases : [{kind:"loop",steps:z.blocks,repeat:z.repeat}];
  const index=z.phase_pos??0, phase=phases[index];
  if (!phase || phases.some(p=>p.start || !Number.isFinite(p.steps))) return 0;
  const size=p=>p.steps*(p.repeat||1);
  const cycleSize=phases.filter(p=>p.kind==="loop").reduce((s,p)=>s+size(p),0);
  const total=phases.reduce((s,p)=>s+size(p)*(p.kind==="loop"?z.cycles:1),0);
  let before=phases.slice(0,index).reduce((s,p)=>s+size(p),0);
  if (phase.kind==="end") before+=cycleSize*(z.cycles-1);
  else if (phase.kind==="loop") before+=cycleSize*Math.max(0,(z.cycle||1)-1);
  return total ? (before+((z.pass_index||1)-1)*z.blocks+z.block-1)/total : 0;
}
function studioRun(target,z,now,paused) {
  const stamp=z.start+"|"+z.sequence;
  if (stamp!==studio.runStamp) {studio.history=[];studio.runStamp=stamp;}
  const id=[z.cycle,z.phase_pos,z.pass_index,z.block,z.block_since].join("/");
  if (studio.history[0]?.id!==id) {
    studio.history.unshift({id,title:z.block_title||z.block_label||z.block_badge||"Block "+z.block});
    studio.history.length=Math.min(5,studio.history.length);
  }
  const pct=studioProgress(z);
  const remaining=pct>0 && pct<1 && !paused && !z.started_from && z.start ? (now-z.start)*(1-pct)/pct : null;
  const mini=studio.mini && !z.manual;
  target.classList.toggle("ux-mini",!!mini);
  target.querySelector(".run-header").append(studioButton(mini?"Details":"Mini-Monitor",()=>{
    studio.mini=!mini; renderRun();
  },{class:"btn quiet ux-mini-toggle"}));
  target.append(el("div",{class:"ux-progress"},
    el("span",{},remaining>0 ? "Grobe Schätzung nach Blockfortschritt · noch "+repDuration(remaining)+
      " · bis ca. "+new Date((now+remaining)*1000).toLocaleTimeString("de-DE") :
      z.cycles?"Noch keine Restzeitschätzung":"Endlos"),
    el("small",{},"Zuletzt beobachtet · "+studio.history.map(h=>h.title).join(" ‹ "))));
}
function studioScanSteps() {
  const root=$("scan-steps");
  $("ux-scan-end")?.remove();
  const ready=photoPresent()&&SC.slots.length>0;
  root.append(el("div",{id:"ux-scan-end",class:"ux-box"},
    el("b",{},"4 · Erkennung testen"),
    studioButton("Items erkennen",()=>callScan("scan_recognize"),{class:"btn wide",disabled:!ready}),
    el("small",{},SC.result ? SC.result.detected+" erkannt · "+SC.result.unknown+" unbekannt" :
      ready?"Treffer im Bild prüfen.":"Zuerst Aufnahme und Slots einrichten."),
    el("b",{},"5 · Speichern"),
    studioButton(SC.dirty?"Jetzt speichern":"Keine offenen Änderungen",()=>callScan("scan_save"),
      {class:"btn wide",disabled:!SC.dirty}),el("small",{},"Änderungen werden auch automatisch gespeichert.")));
}
function studioReset(section) {
  const keys=section.keys.filter(k=>k in C.defaults && !cfgEqual(cfgValue(k),C.defaults[k]));
  if (!keys.length) return null;
  return studioButton("Abschnitt zurücksetzen",()=>{
    for (const key of keys) {
      if (cfgEqual(C.defaults[key],C.values[key])) delete cfgChanged[key];
      else cfgChanged[key]=C.defaults[key];
    }
    cfgCorrections=[]; renderSettings();
  },{class:"btn quiet ux-reset",title:"Standardwerte vormerken. Erst Speichern übernimmt die Änderungen."});
}

function localDay(offset) {
  const d=new Date();
  d.setDate(d.getDate()-offset);
  return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");
}
function sessionDay(s) {
  const stamp=String(s.begin||"");
  const match=stamp.match(/^(\d\d)\.(\d\d)\.(\d{4})/);
  return match ? match[3]+"-"+match[2]+"-"+match[1] : stamp.slice(0,10);
}
function studioBest(rows) {
  const groups=new Map();
  for (const row of rows) {
    if (row.missing || row.gold==null || row.duration<=0) continue;
    if (!groups.has(row.sequence)) groups.set(row.sequence,[]);
    groups.get(row.sequence).push(row);
  }
  if (groups.size<2) return null;
  const sorted=[...groups].map(([name,runs])=>({name,rate:studioRate(runs),runs:runs.length}))
    .sort((a,b)=>b.rate-a.rate);
  const best=sorted[0];
  const leaders=sorted.filter(r=>r.rate===best.rate);
  return el("p",{class:"ux-best"},el("b",{},"Höchster Scanwert pro Stunde · "+
    leaders.map(r=>r.name).join(" und ")+" · "+studioGold(best.rate)),
    el("small",{},"Nach Laufzeit gewichtet · "+countText(leaders.reduce((n,r)=>n+r.runs,0),"Lauf","Läufe")+
      " · nur Sitzungen mit vollständig bewerteten Funden. Der tatsächliche Verkauf kann abweichen."));
}
function studioRate(rows) {
  const measured=rows.filter(r=>r.gold!=null && r.duration>0);
  const time=measured.reduce((n,r)=>n+r.duration,0);
  return time ? measured.reduce((n,r)=>n+r.gold,0)*3600/time : null;
}
function linkedTips(rows,market) {
  if (!market || market.selected_run) return [];
  const result=[];
  for (const [name,link] of Object.entries(studio.prefs.links)) {
    const product=market.top?.find(p=>p.item===link.item);
    const relevant=rows.filter(r=>r.sequence===name);
    const rate=studioRate(relevant);
    const gold=product?.rank_gold??product?.gear;
    const alerts=[];
    if (!product) alerts.push("Produkt außerhalb der letzten Rangliste.");
    if (link.price && product && product.bid==null) alerts.push("Kein Gebot im aktuellen Marktstand.");
    if (link.price && product?.bid!=null && product.bid<link.price) alerts.push("Gebot unter "+repNumber(link.price)+" g.");
    if (relevant.some(r=>r.missing)) alerts.push("Scanwert unvollständig. Für einzelne Items fehlt ein Preis.");
    else if (link.goal && rate!=null && rate<link.goal) alerts.push("Scanwert unter dem Ziel von "+studioGold(link.goal)+".");
    result.push(studioBox(name+" · "+marketTitle(product?.product||link.item),
      "Farmmodell "+studioGold(gold)+" · Scanwert "+studioGold(rate),
      el("small",{},"Scanwert aller erkannten Items zu aktuellen Preisen, vor Kosten. Kein Verkaufsnachweis."),
      ...alerts.map(a=>el("b",{class:"ux-warning"},a))));
  }
  return result;
}
function studioLinkEditor(name,market,refresh) {
  if (!name) return null;
  const links=studio.prefs.links;
  const link=links[name]||{};
  const change=(key,value)=>{
    if (key==="item") {
      if (!value) delete links[name]; else links[name]={item:value};
    } else links[name]={...link,[key]:value};
    studioSave();refresh();
  };
  const options=(market?.selected_run?[]:market?.top||[]).map(r=>[r.item,marketTitle(r.product||r.item)]);
  if (link.item&&!options.some(([k])=>k===link.item)) options.push([link.item,marketTitle(link.item)]);
  return studioBox("Marktziele für "+name,
    farmSelect("Produkt",[["","Keine Zuordnung"],...options],link.item,v=>change("item",v)),
    link.item ? farmNumber("Mindestgebot (g)",link.price||"",1e12,v=>change("price",v)):null,
    link.item ? farmNumber("Scanwert-Ziel (g/h)",link.goal||"",1e12,v=>change("goal",v)):null,
    el("small",{},"Aus der letzten Stundenrangliste. Hinweise erscheinen beim Öffnen der Übersicht oder des Vergleichs."));
}
function studioProblems(rows) {
  const total = key=>rows.reduce((n,r)=>n+(r[key]||0),0);
  const problems=new Map();
  for (const r of rows) for (const [label,n] of Object.entries(r.problems||{}))
    problems.set(label,(problems.get(label)||0)+n);
  const worst=[...problems].sort((a,b)=>b[1]-a[1])[0];
  const measured=rows.filter(r=>r.waits_measured).reduce((n,r)=>n+r.duration,0);
  const wait=measured ? Math.round(total("color")/measured*100) : null;
  const notes=[];
  if (worst) notes.push("„"+(worst[0]||"Ohne Namen")+"“ verursacht "+worst[1]+" Zeitüberschreitungen. Prüfe die Position und die Farbbedingung.");
  if (wait>=25) notes.push(wait+" % der gemessenen Zeit entfallen auf Farbwartezeiten. Prüfe die längsten Warteblöcke im Bericht.");
  if (total("verify_miss")) notes.push("Nachprüfung ohne Wirkung bei "+total("verify_miss")+" Aktionen. Kontrolliere das Zielfenster.");
  return studioBox(rows[0].sequence,
    countText(rows.length,"Lauf","Läufe")+" · Ø "+repDuration(total("duration")/rows.length)+" · "+studioGold(studioRate(rows)),
    total("timeouts")+" Timeouts · "+(wait==null?"Wartezeit unbekannt":wait+" % Farbwartezeit"),
    ...notes.map(t=>el("span",{class:"ux-warning"},t)),
    studioButton("Letztes Protokoll öffnen",()=>renderReport({file:rows.at(-1).file})));
}
function studioDataPoint(nodes,index) {
  const node=nodes[index];
  node.setAttribute("tabindex",index===0?"0":"-1");
  node.addEventListener("keydown",e=>{
    const next={ArrowLeft:index-1,ArrowRight:index+1,Home:0,End:nodes.length-1}[e.key];
    if (next===undefined) return;
    e.preventDefault();e.stopPropagation();
    if (nodes[next]) {
      node.setAttribute("tabindex","-1");nodes[next].setAttribute("tabindex","0");nodes[next].focus();
    }
  });
}
function studioPlot(rows,names) {
  const val=r=>studio.metric==="gold"?sessionRate(r):r[studio.metric];
  const data=rows.filter(r=>Number.isFinite(val(r)));
  if (!data.length) return el("p",{},"Keine Messwerte. Für Gold/h werden erkannte Items mit Marktpreisen und Laufzeit benötigt.");
  const peak=Math.max(1,...data.map(val));
  const chart=svgEl("svg",{viewBox:"0 0 540 170",role:"group","aria-label":"Sitzungen nach Startzeit"});
  const tip=el("div",{role:"status"});
  const dates=data.map(r=>Date.parse(r.begin.replace(" ","T")));
  const timeScale=dates.every(Number.isFinite) && dates.at(-1)>dates[0];
  const x=i=>30+485*(timeScale?(dates[i]-dates[0])/(dates.at(-1)-dates[0]):(i+.5)/data.length);
  const box=studioBox("Laufverlauf",chart,el("div",{class:"farm-pair"},sessionDay(data[0]),el("span",{},sessionDay(data.at(-1)))),tip);
  const dots=[];
  for (const fraction of [0,.5,1]) {
    const y=145-125*fraction;
    chart.append(svgEl("line",{x1:30,x2:515,y1:y,y2:y,stroke:"var(--line)"}));
    chart.append(svgEl("text",{x:32,y:y-5,fill:"var(--muted)","font-size":11},
      studio.metric==="duration"?repDuration(peak*fraction):repNumber(peak*fraction,1)));
  }
  names.forEach((name,n)=>{
    const color=n?"#50C9C4":"var(--accent)";
    const coords=[];
    data.forEach((r,i)=>{
      if (r.sequence!==name) return;
      const cx=x(i),cy=145-125*val(r)/peak;
      const text=name+" · "+r.begin+" · "+(studio.metric==="duration"?repDuration(val(r)):
        studio.metric==="gold"?studioGold(val(r)):val(r)+" Timeouts");
      coords.push([cx,cy]);
      const dot=svgEl("circle",{cx,cy,r:5,fill:color,"aria-label":text});
      dot.onmouseenter=dot.onfocus=dot.onclick=()=>{tip.textContent=text;};
      dots.push(dot);
    });
    chart.append(svgEl("polyline",{points:coords.join(" "),stroke:color,fill:"none","stroke-width":2}));
    box.append(el("b",{style:"color:"+color},name+" · "+countText(coords.length,"Messwert","Messwerte")));
  });
  chart.append(...dots);
  dots.sort((a,b)=>+a.getAttribute("cx")-b.getAttribute("cx"));
  dots.forEach((d,i)=>studioDataPoint(dots,i));
  dots.at(-1).onfocus();
  return box;
}
async function studioTrends(target) {
  const pending=el("p",{},"Lade Sitzungen …");
  target.append(pending);
  const [report,market]=await Promise.all([ask("studio_trends"),ask("studio_market")]);
  if (!pending.isConnected) return;
  const host=el("div",{class:"ux-stack"});
  pending.replaceWith(host);
  const rows=(report?.rows||[]).sort((a,b)=>a.begin.localeCompare(b.begin));
  const names=[...new Set(rows.map(r=>r.sequence))];
  if (!names.length) {host.textContent=report?.error||"Noch keine Sitzungen.";return;}
  function show() {
    if (!names.includes(studio.first)) studio.first=rows.at(-1).sequence;
    if (!names.includes(studio.second)||studio.second===studio.first) studio.second="";
    const pair=[studio.first,studio.second].filter(Boolean);
    const selected=rows.filter(r=>pair.includes(r.sequence)&&(!studio.period||sessionDay(r)>=localDay(studio.period-1)));
    const best=studioBest(selected);
    const set=k=>v=>{studio[k]=v;show();};
    const opts=names.map(n=>[n,n]);
    host.replaceChildren(el("div",{class:"farm-controls"},
      farmSelect("Sequenz",opts,studio.first,set("first")),
      farmSelect("Vergleich",[["","Keiner"],...opts.filter(([n])=>n!==studio.first)],studio.second,set("second")),
      farmSelect("Zeitraum",[[1,"Heute"],[7,"7 Tage"],[30,"30 Tage"],[0,"Alle"]],studio.period,v=>set("period")(+v)),
      farmSelect("Messwert",[["gold","Scanwert/h"],["duration","Laufzeit"],["timeouts","Timeouts"]],studio.metric,set("metric"))),
      el("small",{},"Bis zu "+report.limit+" Protokolle · "+report.unreadable+" unlesbar. Scanwerte sind Obergrenzen zu heutigen Preisen. "+
        (selected.some(r=>r.missing)?"Einige Items haben keinen Preis.":"")),
      ...(best ? [best] : []),
      selected.length?studioPlot(selected,pair):el("p",{},"Keine Sitzungen im Zeitraum."),
      ...pair.map(name=>{
        const group=selected.filter(r=>r.sequence===name);
        return group.length?studioProblems(group):el("p",{},name+" · keine Daten im Zeitraum");
      }),studioLinkEditor(studio.first,market,show),...linkedTips(selected,market));
  }
  show();
}
