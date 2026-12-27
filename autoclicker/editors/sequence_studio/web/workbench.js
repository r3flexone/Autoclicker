/* Werkzeuge am aktuellen Entwurf: Simulation, Versionen, Vorlagen, Ersetzen,
 * offene Reiter — und das kleine Menü, das Rechtsklick und „Mehr“ öffnen.
 *
 * Sie steckten mit vier fremden Themen in EINEM Dialog mit sieben Seiten. Jetzt
 * trägt jeder Dialog seinen Namen und zeigt nur sich; was nicht zum Entwurf
 * gehört, liegt dort, wo man es sucht: der Papierkorb bei den Sequenzen, der
 * Vergleich der Läufe im Bericht, die Ansicht in den Einstellungen. */
"use strict";
const bench = {past:[], future:[], files:[], origin:[0,0], order:[], epoch:0};
const benchPages = {plan:["Simulation",benchPlan], versions:["Versionen",benchVersions],
  library:["Vorlagen",benchLibrary], replace:["Suchen und ersetzen",benchReplace]};
function benchLine(...kids) {return el("div",{class:"ux-line"},...kids);}
function benchNote(text) {return el("p",{class:"bench-note"},text);}
function benchField(label) {return el("input",{placeholder:label,"aria-label":label});}
function benchMessage(text,kind="ok") {
  if (!$("bench").open) return setStatus({text,kind});
  $("bench-status").textContent=text;
  $("bench-status").dataset.kind=kind;
}
function benchStop() {
  clearInterval(bench.timer);
  bench.epoch++;
}
function benchClose() {
  benchStop();
  $("bench").close();
}
function benchConfirm(node,text,action,label="Bestätigen") {
  const row=benchLine(el("b",{},text),studioButton(label,()=>{
    row.remove();action();
  },{class:"btn primary"}),studioButton("Abbrechen",()=>row.remove()));
  node.replaceChildren(row);
  row.querySelector("button:last-child").focus();
  row.scrollIntoView({block:"nearest"});
}
async function benchOpen(page) {
  benchStop();
  const epoch=bench.epoch,[title,paint]=benchPages[page];
  const box=$("bench"),body=el("section",{class:"bench-body"});
  box.setAttribute("aria-label",title);
  box.replaceChildren(benchLine(el("h2",{class:"grow"},title,el("small",{},S.name)),
    studioButton("Schliessen",benchClose)),el("div",{id:"bench-status",role:"status"}),body);
  if (!box.open) box.showModal();
  box.scrollTop=0;
  try {
    await paint(body,epoch);
  } catch (e) {
    if (bench.epoch===epoch) benchMessage(String(e.message||e),"err");
  }
}

/* ------------------------------------------------------------- Kleines Menü */

/** Ein Menü an einer Stelle. `entries` sind [Text, Aktion, Kürzel] oder fertige Knoten. */
function openMenu(x,y,title,entries) {
  const menu=$("menu"),zoom=(studio.prefs.scale||100)/100;
  bench.menuFrom=document.activeElement;
  menu.setAttribute("aria-label",title);
  menu.replaceChildren(el("b",{},title),...entries.map(entry=>Array.isArray(entry)
    ? el("button",{role:"menuitem",onclick:()=>{closeMenu();entry[1]();}},el("span",{},entry[0]),
        entry[2]?el("kbd",{},entry[2]):null)
    : entry));
  menu.style.left=menu.style.top="0";
  menu.showPopover();
  // Am Rand rückt es herein statt hinauszuragen. Die Seite kann vergrössert sein
  // (`prefs.scale`); Mausposition und Masse sind dann schon mitgerechnet, left nicht.
  const size=menu.getBoundingClientRect();
  menu.style.left=Math.max(4,Math.min(x,innerWidth-size.width-8))/zoom+"px";
  menu.style.top=Math.max(4,Math.min(y,innerHeight-size.height-8))/zoom+"px";
  menu.querySelector("input,button")?.focus();
}
function closeMenu() {
  const menu=$("menu"),open=menu.matches(":popover-open");
  if (open) menu.hidePopover();
  return open;
}
function menuKeys(e) {
  e.stopPropagation();
  const items=[...$("menu").querySelectorAll("input,button")],at=items.indexOf(document.activeElement);
  const step={ArrowDown:1,ArrowUp:-1}[e.key];
  if (e.key==="Escape" || e.key==="Tab") {closeMenu();bench.menuFrom?.focus();}
  else if (step) items[(at+step+items.length)%items.length].focus();
  else return;
  e.preventDefault();
}
function blockMenu(x,y) {
  openMenu(x,y,countText(S.selection.count,"Block","Blöcke"),[
    ["Duplizieren",()=>call("selection_duplicate"),"STRG+D"],
    ["Als Vorlage speichern",()=>benchOpen("library")],
    ["Löschen",()=>call("selection_delete"),"ENTF"]]);
}
function phaseMenu(x,y,phase) {
  const at={phase:phase.index};
  openMenu(x,y,phase.name,[["Block anlegen",()=>call("block_append",at)],
    ...(phase.blocks.length?[["Alle Blöcke wählen",()=>call("phase_selection",at)],
      ["Duplizieren",()=>call("phase_duplicate",at)]]:[])]);
}
function pointMenu(x,y,point) {
  const name=el("input",{value:point.name,"aria-label":"Name des Punkts",onkeydown:e=>{
    if (e.key==="Enter") {closeMenu();call("point_set",{point:point.id,field:"name",value:name.value});}
  }});
  openMenu(x,y,"Punkt #"+point.id,[name,...S.phases.map(phase=>
    ["Klick in "+phase.name,()=>call("point_insert",{phase:phase.index,point:point.id})])]);
}
function sequenceMenu(x,y,name) {
  openMenu(x,y,name,name===S.name ? [["Zum Editor",()=>setView("editor",true)]] : [
    ["Öffnen",async()=>{if (await switchSequence("load",{name})) setView("editor");}],
    ["In eigenem Reiter öffnen",()=>benchSwitch(name)]]);
}
/** „Mehr“ über dem Board: was man am Entwurf seltener braucht, beim Namen. */
function editorMenu() {
  // Der Druck auf den Knopf hat das offene Menü gerade geschlossen — dann war es das.
  if (bench.menuShut) {bench.menuShut=false;return;}
  const at=$("board-more").getBoundingClientRect();
  const opened=[S.name,...S.tabs.map(t=>t.name)],others=S.sequences.filter(n=>!opened.includes(n));
  openMenu(at.left,at.bottom+4,"Entwurf",[
    ["Simulation",()=>benchOpen("plan"),"STRG+SHIFT+P"],
    ["Versionen",()=>benchOpen("versions")],
    ["Vorlagen",()=>benchOpen("library")],
    ["Suchen und ersetzen",()=>benchOpen("replace"),"STRG+SHIFT+H"],
    ...(others.length?[["Weitere Sequenz öffnen …",()=>
      openMenu(at.left,at.bottom+4,"In eigenem Reiter öffnen",others.map(n=>[n,()=>benchSwitch(n)]))]]:[])]);
}
async function contextMenu(e) {
  const at=choice=>e.target.closest(choice);
  if (at("input,textarea,select,#menu")) return;
  const card=at("#board .card[data-row]"),head=at("#board .phase-header"),point=at("#points .point"),
    sequence=at("#view-sequences .seq-card:not(.broken)");
  if (!card&&!head&&!point&&!sequence) return;
  e.preventDefault();
  const x=e.clientX,y=e.clientY;
  if (point) return pointMenu(x,y,S.points.find(p=>p.id===+point.dataset.id));
  if (head) return phaseMenu(x,y,S.phases[head.closest(".phase").dataset.phase]);
  if (sequence) return sequenceMenu(x,y,sequence.querySelector(".seq-name").textContent);
  const phase=+card.dataset.phase,row=+card.dataset.row;
  if (!S.phases[phase].blocks[row].selected) await call("select",{phase,row,mode:"single"});
  blockMenu(x,y);
}

/* ----------------------------------------------- Spalten, Verlauf, Reiter */

function benchResize() {
  const prefs=studio.prefs.layout||{};
  document.querySelectorAll(".body,.scans,.share,.cfg").forEach(body=>{
    for (const side of ["left","right"]) {
      const pane=body.querySelector(":scope > .page."+side);
      if (!pane) continue;
      const px=Number(prefs[side]);
      pane.style.width=px?Math.min(Math.max(170,px),Math.floor(document.documentElement.clientWidth*0.32))+"px":"";
    }
  });
}
function benchHistory(next) {
  if (!bench.navigating && next!==view) {
    bench.past.push(view);
    if (bench.past.length>80) bench.past.shift();
    bench.future=[];
  }
  $("bench-back").disabled=!bench.past.length;
  $("bench-forward").disabled=!bench.future.length;
}
function benchGo(back) {
  const src=back?bench.past:bench.future;
  if (!src.length) return;
  (back?bench.future:bench.past).push(view);
  bench.navigating=true;
  try {setView(src.pop(),true);} finally {bench.navigating=false;}
}
function benchRemember() {
  if (!bench.ready || !S || view!=="editor" || bench.restoring) return;
  const positions=studio.prefs.positions ||= {};
  positions[S.file]={x:$("board").scrollLeft,y:$("board").scrollTop,
    phase:S.selection.phase,row:S.selection.rows[0]};
  clearTimeout(bench.saveTimer);
  bench.saveTimer=setTimeout(studioSave,300);
}
async function benchResume(initial) {
  const pos=studio.prefs.positions?.[S.file];
  if (!pos) return;
  bench.restoring=true;
  try {
    if (initial && S.phases[pos.phase]?.blocks[pos.row] && !S.selection.count)
      await call("select",{phase:pos.phase,row:pos.row,mode:"single"});
    $("board").scrollTo(pos.x,pos.y);
    // Der gemerkte Block ist gewählt, die gemerkte Stelle kann ihn aber verfehlen:
    // rechts stand dann ein Block, den man links nicht sah.
    document.querySelector("#phases .card.selected")?.scrollIntoView({block:"nearest",inline:"nearest"});
  } finally {bench.restoring=false;}
}
/** Die offenen Sequenzen als Reiter — nur, wenn es mehr als eine ist. */
function benchBar() {
  const bar=$("bench-bar"),open=[{name:S.name,dirty:S.dirty,own:true},...(S.tabs||[])];
  bar.hidden=open.length<2;
  // Jeder behält seinen Platz; die Brücke nennt die offene Sequenz immer zuerst.
  bench.order=bench.order.filter(n=>open.some(t=>t.name===n));
  for (const t of open) if (!bench.order.includes(t.name)) bench.order.push(t.name);
  open.sort((a,b)=>bench.order.indexOf(a.name)-bench.order.indexOf(b.name));
  bar.replaceChildren(...open.map(t=>el("span",{class:"bench-tab"+(t.own?" on":"")},
    el("button",{"aria-current":t.own?"page":null,title:t.dirty?"ungespeicherte Änderungen":null,
      onclick:()=>t.own||benchSwitch(t.name)},t.name,t.dirty?el("span",{class:"dirty-dot"}):null),
    t.own?null:el("button",{title:"Schliessen","aria-label":t.name+" schliessen",
      onclick:()=>call("work_close_tab",{name:t.name})},icon("cross",9)))));
}
async function benchSwitch(name) {
  benchRemember();
  if (!await switchSequence("work_tab",{name})) return;
  setView("editor",true);
  await benchResume(false);
}
function benchInit() {
  bench.ready=true;
  $("bench").onkeydown=e=>e.stopPropagation();
  $("bench").oncancel=benchStop;
  $("bench-back").onclick=()=>benchGo(true);
  $("bench-forward").onclick=()=>benchGo(false);
  $("board").addEventListener("scroll",benchRemember);
  document.querySelectorAll(":is(.body,.scans,.share,.cfg) > .page:is(.left,.right)").forEach(pane=>{
    const side=pane.classList.contains("left")?"left":"right", sign=side==="left"?1:-1;
    const grip=el("div",{class:"bench-grip "+side,role:"separator",tabindex:0,
      title:"Ziehen ändert die Spaltenbreite",
      "aria-label":side==="left"?"Linke Spaltenbreite":"Rechte Spaltenbreite","aria-orientation":"vertical"});
    const resize=width=>{
      (studio.prefs.layout ||= {})[side]=Math.max(170,Math.min(700,Math.round(width)));
      benchResize();
    };
    grip.onpointerdown=e=>{
      const start=e.clientX,w=pane.offsetWidth;
      grip.setPointerCapture(e.pointerId);
      grip.onpointermove=m=>resize(w+sign*(m.clientX-start));
      grip.onlostpointercapture=()=>{grip.onpointermove=null;studioSave();};
    };
    grip.onkeydown=e=>{
      if (!["ArrowLeft","ArrowRight"].includes(e.key)) return;
      e.preventDefault();e.stopPropagation();
      resize(pane.offsetWidth+(e.key==="ArrowRight"?10:-10)*sign);studioSave();
    };
    if (sign===1) pane.after(grip);else pane.before(grip);
  });
  window.addEventListener("resize",benchResize);
  const menu=$("menu");
  menu.onkeydown=menuKeys;
  // Ein Klick daneben schliesst — ohne `popover=auto`: das nähme unter Linux schon
  // das Loslassen der Maustaste, die das Menü geöffnet hat, als Klick daneben.
  document.addEventListener("pointerdown",e=>{
    if (!menu.contains(e.target)) bench.menuShut=closeMenu() && $("board-more").contains(e.target);
  },true);
  menu.addEventListener("focusout",e=>{if (e.relatedTarget && !menu.contains(e.relatedTarget)) closeMenu();});
  window.addEventListener("blur",closeMenu);
  document.addEventListener("contextmenu",contextMenu);
  $("board-more").onclick=editorMenu;
  document.addEventListener("keydown",e=>{
    if (document.querySelector("dialog[open]")||e.defaultPrevented) return;
    const key=e.key.toLowerCase();
    if (e.altKey && ["arrowleft","arrowright"].includes(key)) benchGo(key==="arrowleft");
    else if (e.ctrlKey && e.shiftKey && ["p","h"].includes(key)) benchOpen(key==="p"?"plan":"replace");
    else if (e.shiftKey && key==="f10" && view==="editor" && S.selection.count) {
      const card=document.querySelector("#phases .card.selected")?.getBoundingClientRect();
      if (card) blockMenu(card.left+20,card.top+20);
    } else return;
    e.preventDefault();e.stopImmediatePropagation();
  },true);
  benchResize();benchBar();benchHistory(view);
  return benchResume(true);
}

/* ------------------------------------------------------------- Simulation */

function benchSteps(plan) {
  let number=0;
  return S.phases.flatMap(p=>p.blocks.map(b=>{
    const info=plan[p.index][b.row], issues=[...info.issues], img=bench.files[0];
    const markers=info.markers.map(m=>({...m,...S.points.find(q=>q.id===m.point),
      number:m.role==="Klick"?++number:null}));
    if (img && bench.file===S.file) {
      const [x,y]=bench.origin,w=img.naturalWidth,h=img.naturalHeight;
      for (const m of markers)
        if (m.x<x||m.x>=x+w||m.y<y||m.y>=y+h) issues.push(m.role+" ausserhalb des Bildes");
      const r=info.region;
      if (r && (r[0]<x||r[1]<y||r[2]>x+w||r[3]>y+h)) issues.push("Bereich ausserhalb des Bildes");
    }
    return {p,b,info,markers,issues,label:p.name+" · "+(b.row+1)+" · "+(b.title||b.label)};
  }));
}
function benchJump(step) {
  benchClose();
  goTo({view:"editor",phase:step.p.index,row:step.b.row});
}
function benchImage(index) {
  return el("label",{},index?"Zweites Bild":"Bild",el("input",{type:"file",accept:"image/png,image/jpeg,image/webp",
    onchange:async e=>{
      const file=e.target.files[0];
      if (!file) return;
      const request=bench.epoch, img=new Image(), url=URL.createObjectURL(file);
      try {
        img.src=url;await img.decode();
        if (request!==bench.epoch) return;
        if (!index && bench.files[1] && (bench.files[1].naturalWidth!==img.naturalWidth ||
          bench.files[1].naturalHeight!==img.naturalHeight)) bench.files[1]=null;
        if (index && (!bench.files[0]||img.naturalWidth!==bench.files[0].naturalWidth ||
            img.naturalHeight!==bench.files[0].naturalHeight)) return benchMessage("Beide Bilder müssen gleich gross sein.","err");
        bench.files[index]=img;
        benchOpen("plan");
      } catch {benchMessage("Bild nicht lesbar.","err");}
      finally {URL.revokeObjectURL(url);}
    }}));
}
function benchCanvas(steps) {
  const [img,overlay]=bench.files;
  const stage=el("div",{class:"bench-stage"},img,overlay), actions=el("div");
  if (overlay) {overlay.className="bench-overlay";overlay.style.opacity="0.5";}
  const [ox,oy]=bench.origin;
  let active;
  const pick=m=>{
    active=m;
    benchMessage(m.name+" · neue Stelle im Bild anklicken.");
  };
  for (const s of steps) for (const m of s.markers) {
    const x=(m.x-ox)/img.naturalWidth*100,y=(m.y-oy)/img.naturalHeight*100;
    if (x<0||x>=100||y<0||y>=100) continue;
    const title=s.label+" · "+m.role+" · "+m.x+", "+m.y;
    stage.append(el("button",{class:"bench-pin",style:"left:"+x+"%;top:"+y+"%",
      title,"aria-label":title,"data-step":steps.indexOf(s),onclick:e=>{e.stopPropagation();pick(m);}},
      m.number||m.role[0]));
  }
  stage.onclick=e=>{
    if (!active) return benchMessage("Erst einen Punkt anklicken, dann seine neue Stelle.","warn");
    const rect=img.getBoundingClientRect(),m=active;
    const x=ox+Math.floor((e.clientX-rect.left)*img.naturalWidth/rect.width);
    const y=oy+Math.floor((e.clientY-rect.top)*img.naturalHeight/rect.height);
    benchConfirm(actions,"„"+m.name+"“ nach "+x+", "+y+" verschieben?"+
      (m.usages>1?" "+m.usages+" Blöcke ziehen mit.":""),async()=>{
      await call("work_move",{point:m.point,x,y});await benchOpen("plan");benchMessage(S.status.text,S.status.kind);
    });
  };
  return {pick,node:el("div",{},benchLine(
    farmNumber("Ursprung X",ox,100000,v=>{bench.origin[0]=+v;benchOpen("plan");},-100000),
    farmNumber("Y",oy,100000,v=>{bench.origin[1]=+v;benchOpen("plan");},-100000),
    overlay?el("label",{},"Überblenden",el("input",{type:"range",value:50,"aria-label":"Zweites Bild einblenden",
      oninput:e=>overlay.style.opacity=e.target.value/100})):null,
    studioButton("Bilder entfernen",()=>{bench.files=[];benchOpen("plan");})),actions,stage)};
}
function benchSimulate(steps,list,progress) {
  clearInterval(bench.timer);
  const cycles=S.cycles||1;
  function* order() {
    const lanes=S.phases.map(p=>steps.filter(s=>s.p===p));
    yield* lanes[0];
    if (lanes.slice(1,-1).some(a=>a.length))
      for (let i=0;i<cycles;i++) for (const lane of lanes.slice(1,-1))
        if (lane.length) for (let j=0;j<(lane[0].p.repeat||1);j++) yield* lane;
    if (S.cycles) yield* lanes.at(-1);
  }
  const iter=order();
  progress.value=0;
  bench.timer=setInterval(()=>{
    const s=iter.next().value;
    if (!s) {clearInterval(bench.timer);benchMessage("Durchgespielt.");return;}
    const index=steps.indexOf(s);
    for (const node of $("bench").querySelectorAll("[data-step]"))
      node.classList.toggle("current",+node.dataset.step===index);
    const row=list.children[index];
    list.scrollTop=row.offsetTop-list.clientHeight/3;
    progress.value++;
    benchMessage(progress.value+" / "+progress.max+" · "+s.label);
  },550);
}
async function benchPlan(body,epoch) {
  if (bench.file!==S.file) {bench.files=[];bench.file=S.file;bench.origin=[0,0];}
  const plan=await ask("work_plan");
  if (!plan||epoch!==bench.epoch) return;
  const steps=benchSteps(plan);
  const canvas=bench.files[0]?benchCanvas(steps):null;
  let low=0,high=0,count=0;
  const list=el("div",{class:"bench-list"});
  steps.forEach((s,i)=>{
    const factor=s.p.kind==="loop"?(s.p.repeat||1)*(S.cycles||1):s.p.kind==="end"&&!S.cycles?0:1;
    low+=factor*s.b.delay_seconds;high+=factor*(s.info.maximum??s.b.delay_seconds);count+=factor;
    // Stelle und Wartezeit stehen schon in der Zeile; von der Karte kommt nur der Rest.
    const facts=[s.b.delay_seconds?s.b.delay_seconds+" s":"",
      s.info.timeout!=null?"wartet höchstens "+s.info.timeout+" s":"",
      ...s.b.rows.filter(r=>!["STELLE","WARTE"].includes(r.label)).map(r=>r.text)].filter(Boolean);
    list.append(el("div",{"data-step":i},benchLine(studioButton(s.label,()=>benchJump(s),{title:"Block öffnen"}),
      s.markers.map(m=>studioButton(m.role+" "+(m.number||"")+" #"+m.point,()=>canvas.pick(m),
        {disabled:!canvas,title:m.name+" · "+m.x+", "+m.y})),el("small",{},facts.join(" · "))),
      s.issues.length?el("div",{class:"bench-warning"},s.issues.join(" · ")):null));
  });
  const wait=repDuration(low)+(low===high?"":"–"+repDuration(high));
  const progress=el("progress",{max:count||1,value:0,"aria-label":"Simulation"});
  body.append(benchLine(studioButton("Durchspielen",()=>benchSimulate(steps,list,progress),{disabled:!count,class:"btn primary"}),
    studioButton("Anhalten",()=>{clearInterval(bench.timer);benchMessage("Angehalten.");}),
    progress,el("b",{},countText(count,"Aktion","Aktionen")+" · "+wait+" Wartezeit"+(S.cycles?"":" je Zyklus"))),
    benchNote("Zeigt die Reihenfolge und klickt nichts. Mit einem Bildschirmfoto siehst du die Stellen und kannst sie verschieben."),
    benchLine(benchImage(0),canvas?benchImage(1):null),canvas?canvas.node:"",list);
  const warnings=steps.filter(s=>s.issues.length).length;
  if (warnings) benchMessage(countText(warnings,"Block mit Lücke","Blöcke mit Lücken")+", unten markiert.","warn");
}

/* ---------------------------------------- Ersetzen, Versionen, Vorlagen */

async function benchReplace(body) {
  const old=benchField("Suchen"),replacement=benchField("Ersetzen durch"),preview=el("div");
  async function search() {
    const data={old:old.value,new:replacement.value};
    const result=await ask("work_replace",data);
    if (!result?.hits) return benchMessage(result?.error||"Suche fehlgeschlagen.","err");
    const hits=result.hits;
    benchMessage(hits.length+" Treffer");
    preview.replaceChildren(...hits.map(([n,label,a,b])=>benchNote(n+" · "+label+" · "+a+" → "+b)));
    if (hits.length) preview.prepend(studioButton("Ersetzen",async()=>{
      const answer=await ask("work_replace",{...data,preview:hits});
      if (!answer?.count) return benchMessage(answer?.error||"Ersetzen fehlgeschlagen.","err");
      await call("snapshot");
      await benchOpen("replace");
      benchMessage(countText(answer.count,"Stelle","Stellen")+" ersetzt, noch nicht gespeichert.");
    },{class:"btn primary"}));
  }
  old.oninput=replacement.oninput=()=>preview.replaceChildren();
  body.append(benchNote("Durchsucht Beschreibung, Phasen- und Punktnamen"+
    (S.tabs.length?" aller offenen Sequenzen":"")+". Gross- und Kleinschreibung zählt."),
    benchLine(old,replacement,studioButton("Vorschau",search)),preview);
}
function benchVersionName(v) {
  return (v.good?"Bewährt · ":"")+v.title+" · "+repBegin(v.date);
}
async function benchRestore(data) {
  benchClose();setView("editor",true);await call("work_restore",data);
}
/** Feld und Knopf zum Sichern — für einen Stand wie für eine Vorlage. */
function benchSave(label,button,page) {
  const title=benchField(label);
  return benchLine(title,studioButton(button,async()=>{
    const res=await ask("work_checkpoint",{title:title.value,template:page==="library"});
    if (!res?.id) return benchMessage(res?.error||"Speichern fehlgeschlagen.","err");
    await benchOpen(page);benchMessage("Gesichert.");
  }));
}
async function benchLibrary(body,epoch) {
  const result=await ask("work_list");
  if (bench.epoch!==epoch||!result) return;
  const templates=result.items.filter(v=>v.kind==="template");
  body.append(S.selection.count?benchSave("Name der Vorlage",
      countText(S.selection.count,"Block","Blöcke")+" speichern","library")
    :benchNote("Zum Speichern erst Blöcke im Editor wählen."),
    ...templates.map(v=>benchLine(el("b",{class:"grow"},v.title),
      el("small",{},countText(v.count,"Block","Blöcke")+" aus "+v.name),
      studioButton("Einfügen",()=>benchRestore({id:v.id})))),
    templates.length?benchNote("Eingefügt wird eine Kopie mit eigenen Punkten. Scans kommen nicht mit."):"");
}
/** Der Unterschied zweier Stände: − steht nur im linken, + nur im rechten. */
function benchDiff(text) {
  return el("div",{class:"bench-diff"},text.split("\n").map(line=>
    el("div",{class:{"+":"plus","-":"minus"}[line[0]]},line)));
}
async function benchVersions(body,epoch) {
  const result=await ask("work_list");
  if (bench.epoch!==epoch||!result) return;
  const versions=result.items.filter(v=>v.kind!=="template"&&v.name===S.name);
  const detail=el("div"),confirm=el("div");
  body.append(benchSave("Name des Stands","Stand sichern","versions"),
    benchNote("Vor jedem Speichern wird der alte Stand von selbst gesichert. Scans gehören nicht dazu."),
    detail,confirm);
  if (result.broken) benchMessage(countText(result.broken,"Stand ist","Stände sind")+" nicht lesbar.","warn");
  if (versions.length) {
    const options=versions.map(v=>[v.id,benchVersionName(v)]);
    let id=versions[0].id,other="",revision=0;
    const paint=async()=>{
      const ticket=++revision;
      const res=await ask("work_compare",{id,other});
      if (ticket!==revision) return;
      if (!res?.lanes) return benchMessage(res?.error||"Stand nicht lesbar.","err");
      const v=versions.find(v=>v.id===id);
      const selected=id;
      detail.replaceChildren(studioBox("Vergleichen und übernehmen",
        benchLine(farmSelect("Stand (−)",options,id,k=>{id=k;paint();}),
          farmSelect("gegen (+)",[["","Aktueller Entwurf"],...options],other,k=>{other=k;paint();})),
        res.diff?benchDiff(res.diff):"Keine Unterschiede.",
        benchLine(studioButton("Ganz übernehmen",()=>benchConfirm(confirm,"Entwurf durch „"+v.title+"“ ersetzen?",
            ()=>benchRestore({id:selected}))),
          studioButton(v.good?"Nicht mehr bewährt":"Als bewährt markieren",async()=>{
            const answer=await ask("work_compare",{id:selected,good:!v.good});
            if (answer?.error) return benchMessage(answer.error,"err");
            await benchOpen("versions");
          })),
        el("details",{},el("summary",{},"Nur Teile übernehmen"),
          ...res.lanes.map((lane,phase)=>!lane.steps.length?null:el("details",{},
            el("summary",{},lane.name+" · "+countText(lane.steps.length,"Block","Blöcke")),
            benchLine(studioButton("Als neue Phase",()=>benchRestore({id:selected,phase,lane:true})),
              studioButton("Hinter die Auswahl",()=>benchRestore({id:selected,phase})),
              lane.steps.map((s,row)=>studioButton((row+1)+" · "+s,()=>benchRestore({id:selected,phase,row})))))))));
    };
    await paint();
  }
  const drafts=result.items.filter(v=>v.kind==="draft"&&v.name!==S.name);
  if (drafts.length) body.append(el("details",{},el("summary",{},"Entwürfe anderer Sequenzen"),
    ...drafts.map(v=>benchLine(el("span",{class:"grow"},v.name+" · "+benchVersionName(v)),
      studioButton("Hierher kopieren",()=>benchConfirm(confirm,"Aktuellen Entwurf durch „"+v.name+"“ ersetzen?",
        ()=>benchRestore({id:v.id})))))));
}
