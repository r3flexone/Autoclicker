/* Werkbank – Dialoge arbeiten auf dem aktuellen Entwurf. */
"use strict";
const bench = {past:[], future:[], files:[], origin:[0,0], page:"", epoch:0};
const benchPages = {guide:"Assistent", plan:"Bild & Simulation", versions:"Versionen",
  library:"Bausteine", tabs:"Reiter & Ersetzen", reports:"Laufvergleich", layout:"Bedienung"};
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
async function benchOpen(page="guide") {
  benchStop();
  const epoch=bench.epoch;
  bench.page=page;
  const box=$("bench"), body=el("section",{class:"bench-body"});
  box.replaceChildren(benchLine(el("strong",{},S.name),el("span",{class:"grow"}),
    studioButton("Schließen",benchClose)),benchLine(Object.entries(benchPages).map(([k,title])=>
      studioButton(title,()=>benchOpen(k),{class:"btn "+(k===page?"on":"quiet")}))),
    el("div",{id: "bench-status",role:"status"}),body);
  if (!box.open) box.showModal();
  box.scrollTop=0;
  benchMessage("Wird geladen …");
  try {
    await ({guide:benchGuide,plan:benchPlan,versions:benchVersions,library:benchVersions,
      tabs:benchTabs,reports:benchReports,layout:benchLayout,context:benchContext})[page](body,epoch);
    if (bench.epoch===epoch && $("bench-status").textContent==="Wird geladen …") benchMessage("");
  } catch (e) {
    if (bench.epoch===epoch) benchMessage(String(e.message||e),"err");
  }
}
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
function benchLayout(body) {
  const p=studio.prefs;
  body.append(studioBox("Persönliche Ansicht",benchLine(
    farmSelect("Modus",[["begin","Einsteiger"],["normal","Standard"],["expert","Experte"]],
      p.mode|| (p.expert?"expert":"normal"),v=>{
        p.mode=v;studioPref("expert",v==="expert");benchBar();
      }),studioButton("Spalten zurücksetzen",()=>{studioPref("layout",{});benchResize();benchOpen("layout");})),
    benchNote("Ziehe die Kanten der Seitenleisten oder benutze dort die Pfeiltasten. Breiten und Editorposition werden lokal gespeichert."),
    benchNote("Einsteiger zeigt den nächsten Schritt im Editor. Experte zeigt technische Feldnamen und direkte Werkzeugzugriffe."),studioOptions()),
    studioBox("Tastatur",benchNote("Alt + Links / Rechts · zurück und vor   |   Strg + Umschalt + P · Simulation   |   Strg + Umschalt + H · Ersetzen"),
      benchNote("Umschalt + F10 · Blockmenü   |   Strg + K · Suche   |   Esc · Schließen und Simulation stoppen")));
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
  } finally {bench.restoring=false;}
}
function benchBar() {
  const bar=$("bench-bar");
  bar.replaceChildren(studioButton("Werkbank",()=>benchOpen(),{class:"btn on"}),
    studioButton("Simulation",()=>benchOpen("plan")),
    studio.prefs.mode==="begin"?studioButton(S.phases.some(p=>p.blocks.length)?"Ablauf prüfen":"Ersten Block anlegen",
      ()=>benchOpen(S.phases.some(p=>p.blocks.length)?"plan":"guide")):"",
    studio.prefs.mode==="expert"?studioButton("Versionen",()=>benchOpen("versions")):"",
    studioButton("Reiter +",()=>benchOpen("tabs")),
    ...(S.tabs||[]).map(t=>studioButton(t.name+(t.dirty?" *":""),()=>benchSwitch(t.name))));
}
async function benchSwitch(name) {
  benchClose();
  benchRemember();
  await switchSequence("work_tab",{name});
  setView("editor",true);
  await benchResume(false);
}
function benchContext(body) {
  const context=bench.context;
  if (context?.point) {
    const p=context.point;
    const name=benchField("Punktname");
    name.value=p.name;
    body.append(benchLine(el("b",{},"Punkt #"+p.id),name,studioButton("Umbenennen",()=>{
      benchClose();call("point_set",{point:p.id,field:"name",value:name.value});
    }),studioButton("Im Bild",()=>benchOpen("plan"))),
    benchLine(S.phases.map(phase=>studioButton("Klick in "+phase.name,()=>{
      benchClose();call("point_insert",{phase:phase.index,point:p.id});
    }))));
    return;
  }
  if (context?.phase) {
    const phase=context.phase.index;
    const action=(text,cmd)=>studioButton(text,()=>{benchClose();call(cmd,{phase});});
    body.append(benchLine(el("b",{},context.phase.name),action("Block ergänzen","block_append"),
      action("Auswahl umschalten","phase_selection"),action("Duplizieren","phase_duplicate")));
    return;
  }
  if (context?.sequence) {
    const name=context.sequence;
    body.append(benchLine(el("b",{},name),studioButton("Im Editor öffnen",()=>{
      if (name!==S.name) return benchSwitch(name);
      benchClose();setView("editor",true);
    }),studioButton("Offene Reiter",()=>benchOpen("tabs"))));
    return;
  }
  function act(label,cmd) {
    return studioButton(label,()=>{benchClose();call(cmd);});
  }
  body.append(benchLine(el("b",{},S.selection.count+" ausgewählt"),
    act("Duplizieren","selection_duplicate"),studioButton("Als Vorlage",()=>benchOpen("library")),
    studioButton("Im Bild",()=>benchOpen("plan")),act("Löschen","selection_delete")));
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
  document.addEventListener("contextmenu",e=>{
    const p=e.target.closest("#points .point"),h=e.target.closest(".phase-header"),
      s=e.target.closest("#view-sequences .seq-card:not(.broken)");
    if (!p&&!h&&!s||e.target.closest("input,textarea,select")) return;
    e.preventDefault();
    bench.context={point:p&&S.points.find(q=>q.id===+p.dataset.id),
      phase:h&&S.phases[h.closest(".phase").dataset.phase],sequence:s?.querySelector(".seq-name")?.textContent};
    benchOpen("context");
  });
  $("board").addEventListener("contextmenu",async e=>{
    const c=e.target.closest(".card[data-row]");
    if (!c) return;
    e.preventDefault();
    bench.context=null;
    if (!S.phases[c.dataset.phase].blocks[c.dataset.row].selected)
      await call("select",{phase:+c.dataset.phase,row:+c.dataset.row,mode:"single"});
    benchOpen("context");
  });
  document.addEventListener("keydown",e=>{
    if (document.querySelector("dialog[open]")||e.defaultPrevented) return;
    const key=e.key.toLowerCase();
    if (e.altKey && ["arrowleft","arrowright"].includes(key)) benchGo(key==="arrowleft");
    else if (e.ctrlKey && e.shiftKey && ["p","h"].includes(key)) benchOpen(key==="p"?"plan":"tabs");
    else if (e.shiftKey && key==="f10" && view==="editor" && S.selection.count) {bench.context=null;benchOpen("context");}
    else return;
    e.preventDefault();e.stopImmediatePropagation();
  },true);
  benchResize();benchBar();benchHistory(view);
  return benchResume(true);
}

function benchGuide(body) {
  const colored=S.points.filter(p=>p.color);
  let id=colored[0]?.id;
  const append=async type=>{
    benchClose();setView("editor",true);
    if (!S.phases.some(p=>p.kind==="loop")) await call("phase_append");
    const lane=S.phases.find(p=>p.index===selectedPhase&&p.kind==="loop")||S.phases.find(p=>p.kind==="loop");
    if (!lane) return;
    await call("block_append",{phase:lane.index});
    if (type) await call("block_set_type",{type});
    if (type==="wait") await call("block_trigger",{choice:"gone",point:id});
    scrollToPhase(lane.index);
  };
  body.append(benchNote("Beginne mit einer neuen Sequenz oder ergänze die gewählte Loop-Phase. Prüfe anschließend den Ablauf in der Simulation."),
    benchLine(studioButton("Neue Sequenz",()=>{benchClose();setView("editor",true);switchSequence("new");}),
      studioButton("Komplette Diagnose",()=>{benchClose();studioNavigate("check");})),
    el("div",{class:"bench-grid"},
      studioBox("Mausaktionen aufzeichnen",benchNote("Namen vergeben, Aufnahme starten und anschließend die aufgenommenen Punkte prüfen."),
        studioButton("Zur Aufnahme",()=>{benchClose();studioNavigate("record");})),
      studioBox("Inventar auslesen",benchNote("Lege einen Item-Scan an oder wähle einen vorhandenen Scan im neuen Block."),
        benchLine(studioButton("Scans einrichten",()=>{benchClose();setView("scans",true);}),
          studioButton("Item-Scan einfügen",()=>append("item_scan")))),
      studioBox("Auf Veränderung warten",benchNote("Warten, bis die gespeicherte Farbe verschwindet. Im Inspektor das Zeitlimit einstellen."),
        colored.length?farmSelect("Farbpunkt",colored.map(p=>[p.id,p.name]),id,v=>id=+v):benchNote("Zuerst einen Punkt mit Farbe aufnehmen."),
        studioButton("Warteblock einfügen",()=>append("wait"),{disabled:!colored.length})),
      studioBox("Eigene Sequenz",benchNote("Block einfügen und rechts die Aktion, den Zielpunkt und die Wartezeit festlegen."),
        studioButton("Block einfügen",()=>append("")))));
}
function benchSteps(plan) {
  let number=0;
  return S.phases.flatMap(p=>p.blocks.map(b=>{
    const info=plan[p.index][b.row], issues=[...info.issues], img=bench.files[0];
    const markers=info.markers.map(m=>({...m,...S.points.find(q=>q.id===m.point),
      number:m.role==="Klick"?++number:null}));
    if (img && bench.file===S.file) {
      const [x,y]=bench.origin,w=img.naturalWidth,h=img.naturalHeight;
      for (const m of markers)
        if (m.x<x||m.x>=x+w||m.y<y||m.y>=y+h) issues.push(m.role+" außerhalb des Bildes");
      const r=info.region;
      if (r && (r[0]<x||r[1]<y||r[2]>x+w||r[3]>y+h)) issues.push("Aufnahmebereich außerhalb des Bildes");
    }
    return {p,b,info,markers,issues,label:p.name+" · "+(b.row+1)+" · "+(b.title||b.label)};
  }));
}
function benchJump(step) {
  benchClose();
  goTo({view:"editor",phase:step.p.index,row:step.b.row});
}
async function benchCheck(command,extra) {
  const plan=await ask("work_plan");
  if (!plan) return false;
  const problems=benchSteps(plan).filter(s=>s.issues.length);
  if (!problems.length) return true;
  await benchOpen("plan");
  const confirm=el("div");
  $("bench-status").after(confirm);
  benchConfirm(confirm,"Trotz "+problems.length+" auffälliger Blöcke starten?",async()=>{
    benchClose();
    await call("run_command",{command,...extra});runFollowUp();mailboxFollowUp();
  },command==="schedule"?"Trotzdem planen":"Trotzdem starten");
  return false;
}
function benchImage(index) {
  return el("label",{},index?"Fehlerbild":"Referenzbild",el("input",{type:"file",accept:"image/png,image/jpeg,image/webp",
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
            img.naturalHeight!==bench.files[0].naturalHeight)) return benchMessage("Zwei gleich große Bilder wählen.","err");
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
    benchMessage(m.role+" · "+m.name+" · "+m.usages+" Verwendungen. Neue Position im Bild anklicken.");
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
    if (!active) return benchMessage("Erst einen Punkt im Bild oder in der Liste wählen.","warn");
    const rect=img.getBoundingClientRect(),m=active;
    const x=ox+Math.floor((e.clientX-rect.left)*img.naturalWidth/rect.width);
    const y=oy+Math.floor((e.clientY-rect.top)*img.naturalHeight/rect.height);
    benchConfirm(actions,m.name+" nach "+x+", "+y+" verschieben? Alle Verwendungen folgen.",async()=>{
      await call("work_move",{point:m.point,x,y});await benchOpen("plan");benchMessage(S.status.text,S.status.kind);
    });
  };
  return {pick,node:el("div",{},benchLine(
    farmNumber("Ursprung X",ox,100000,v=>{bench.origin[0]=+v;benchOpen("plan");},-100000),
    farmNumber("Y",oy,100000,v=>{bench.origin[1]=+v;benchOpen("plan");},-100000),
    overlay?el("label",{},"Fehlerbild",el("input",{type:"range",value:50,"aria-label":"Fehlerbild einblenden",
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
    if (!s) {clearInterval(bench.timer);benchMessage("Simulation abgeschlossen.");return;}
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
    list.append(el("div",{"data-step":i},benchLine(studioButton(s.label,()=>benchJump(s)),
      el("small",{},s.b.delay_seconds+" s"+(s.info.timeout!=null?" · Limit "+s.info.timeout+" s":"")),
      s.markers.map(m=>studioButton(m.role+" "+(m.number||"")+" #"+m.point,()=>canvas.pick(m),
        {disabled:!canvas,title:m.name+" · "+m.x+", "+m.y}))),
      s.b.rows.map(r=>el("small",{},r.label+" "+r.text+" ")),
      s.issues.length?el("div",{class:"bench-warning"},s.issues.join(" · ")):null));
  });
  const projection=benchNote("Laufzeiten werden geladen …");
  ask("studio_trends").then(logs=>{
    if (bench.epoch!==epoch) return;
    const rows=(logs?.rows||[]).filter(r=>r.sequence===S.name && r.duration>0);
    const seconds=rows.reduce((sum,r)=>sum+r.duration,0), items=rows.reduce((sum,r)=>sum+r.items,0);
    projection.textContent=rows.length?"Bisherige Produktion · Ø "+repDuration(seconds/rows.length)+
      " je Sitzung über "+rows.length+" Läufe"+(items?" · Ø "+repDuration(seconds/items)+" je Item-Fund":""):
      "Noch keine gemessenen Laufzeiten für diese Sequenz.";
  });
  const progress=el("progress",{max:count||1,value:0,"aria-label":"Simulation"});
  body.append(benchLine(studioButton("Simulieren",()=>benchSimulate(steps,list,progress),{disabled:!count,class:"btn primary"}),
    studioButton("Abbrechen",()=>{clearInterval(bench.timer);benchMessage("Simulation abgebrochen.");}),
    progress,el("b",{},count+" Aktionen · Wartezeit "+low.toFixed(1)+"–"+high.toFixed(1)+" s")),
    benchNote("Ohne Eingaben · 0,55 s je Aktion. "+(!S.cycles?"Endlosschleife, Vorschau eines Zyklus. ":"")+
      "Zeitspanne ohne Trigger, Termine und Spielreaktionen. Tatsächliche Produktionszeiten siehe Laufvergleich."),
    projection,benchLine(benchImage(0),benchImage(1)),canvas?.node||benchNote("Optional ein lokales Bildschirmbild wählen. Für den Vergleich ein gleich großes Fehlerbild ergänzen."),
    list);
  const warnings=steps.filter(s=>s.issues.length);
  benchMessage(warnings.length+" auffällige Blöcke · Zum Bearbeiten den Blocknamen wählen.",warnings.length?"warn":"ok");
}

async function benchTabs(body) {
  const old=benchField("Suchen"),replacement=benchField("Ersetzen durch"),preview=el("div");
  const opened=[S.name,...S.tabs.map(t=>t.name)];
  const names=S.sequences.filter(n=>!opened.includes(n));
  let name=names[0];
  async function search() {
    const data={old:old.value,new:replacement.value};
    const result=await ask("work_replace",data);
    if (!result?.hits) return benchMessage(result?.error||"Suche fehlgeschlagen.","err");
    const hits=result.hits;
    benchMessage(hits.length+" Treffer");
    preview.replaceChildren(...hits.map(([n,label,a,b])=>benchNote(n+" · "+label+" · "+a+" → "+b)));
    if (hits.length) preview.prepend(studioButton("In Entwürfen ersetzen",async()=>{
      const answer=await ask("work_replace",{...data,preview:hits});
      if (answer?.count) {
        await call("snapshot");
        await benchOpen("tabs");
        benchMessage(answer.count+" Änderungen. Je Reiter speichern oder rückgängig machen.");
      } else benchMessage(answer?.error||"Ersetzen fehlgeschlagen.","err");
    }));
  }
  old.oninput=replacement.oninput=()=>preview.replaceChildren();
  body.append(studioBox("Offene Sequenzen",benchLine(el("strong",{},S.name+" · aktiv"),
    names.length?farmSelect("Weitere Sequenz",names.map(n=>[n,n]),name,v=>name=v):null,
    names.length?studioButton("Als Reiter öffnen",()=>benchSwitch(name)):null),
    ...S.tabs.map(t=>benchLine(studioButton(t.name+(t.dirty?" · geändert":""),()=>benchSwitch(t.name)),
      studioButton(t.dirty?"Als Stand sichern und schließen":"Schließen",async()=>{
        await call("work_close_tab",{name:t.name});await benchOpen("tabs");benchMessage(S.status.text,S.status.kind);
      }))),
    benchNote("Beim Wechsel bleiben Auswahl und Rückgängig erhalten. Geänderte Entwürfe findest du zusätzlich unter Versionen.")),
    studioBox("In offenen Sequenzen suchen und ersetzen",
      benchNote("Beschreibungen, Phasen- und Punktnamen · exakte Schreibweise. Jede Sequenz wird separat gespeichert."),
      benchLine(old,replacement,studioButton("Vorschau",search)),preview));
}
function benchVersionName(v) {
  return (v.good?"Bewährt · ":"")+v.title+" · "+v.date.slice(0,19).replace("T"," ");
}
async function benchVersions(body,epoch) {
  const library=bench.page==="library",page=bench.page;
  const result=await ask("work_list");
  if (bench.epoch!==epoch||!result) return;
  const versions=result.items.filter(v=>library?v.kind==="template":v.kind!=="template"&&v.name===S.name);
  const title=benchField(library?"Vorlagenname":"Name des Sicherungspunkts");
  const detail=el("div"),confirm=el("div");
  const save=async()=>{
    const res=await ask("work_checkpoint",{title:title.value,template:library});
    if (!res?.id) return benchMessage(res?.error||"Speichern fehlgeschlagen.","err");
    await benchOpen(page);benchMessage("Gesichert.");
  };
  const restore=async data=>{
    benchClose();setView("editor",true);await call("work_restore",data);
  };
  body.append(studioBox(library?"Blockvorlagen & Teilabläufe":"Sicherungspunkte",
    benchNote(library?"Auswahl als Kopie mit eigenen Punkten speichern. Scans separat einrichten.":
      "Vor dem Überschreiben wird der alte Stand automatisch gesichert. Stände enthalten Sequenz und Punkte. Scans bleiben separat."),
    benchLine(title,studioButton(library?"Auswahl speichern":"Stand sichern",save))),detail,confirm);
  if (result.broken) benchMessage(result.broken+" unlesbare Stände.","warn");
  if (library) {
    for (const v of versions) detail.append(benchLine(benchNote(v.title+" · "+v.name+" · "+v.count+" Blöcke"),
      studioButton("Einfügen",()=>restore({id:v.id}))));
    return;
  }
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
        benchLine(farmSelect("Stand",options,id,k=>{id=k;paint();}),
          farmSelect("Vergleich",[["","Aktueller Entwurf"],...options],other,k=>{other=k;paint();})),
        benchLine(studioButton(v.good?"Markierung entfernen":"Als bewährt markieren",async()=>{
          const answer=await ask("work_compare",{id:selected,good:!v.good});
          if (answer?.error) return benchMessage(answer.error,"err");
          await benchOpen("versions");
        }),studioButton("Ganz übernehmen",()=>benchConfirm(confirm,"Entwurf durch "+v.title+" ersetzen?",()=>restore({id:selected})))),
        el("pre",{},res.diff||"Keine Unterschiede"),
        benchNote("Teilweise übernehmen fügt Kopien hinter der Auswahl oder in der ersten Loop-Phase ein."),
        ...res.lanes.map((lane,phase)=>!lane.steps.length?null:el("details",{},
          el("summary",{},lane.name+" · "+lane.steps.length+" Blöcke"),
          benchLine(studioButton("Als neue Loop-Phase",()=>restore({id:selected,phase,lane:true})),
            studioButton("Phase als Blockfolge einfügen",()=>restore({id:selected,phase})),
            lane.steps.map((s,row)=>studioButton((row+1)+" · "+s,()=>restore({id:selected,phase,row}))))))));
    };
    await paint();
  }
  const drafts=result.items.filter(v=>v.kind==="draft"&&v.name!==S.name);
  if (drafts.length) body.append(el("details",{},el("summary",{},"Entwürfe anderer Sequenzen"),
    benchNote("Als Kopie in den aktuellen Entwurf übernehmen. Dateiname und lokale Scans bleiben erhalten."),
    ...drafts.map(v=>benchLine(benchNote(v.name+" · "+benchVersionName(v)),
      studioButton("Kopie übernehmen",()=>benchConfirm(confirm,"Aktuellen Entwurf durch "+v.name+" ersetzen?",
        ()=>restore({id:v.id})))))));
  body.append(studioBox("Papierkorb",result.trash.length?null:"Keine gelöschten Sequenzen.",
    ...result.trash.map(id=>benchLine(el("span",{},id),studioButton("Zurückholen",async()=>{
      const answer=await ask("work_recover",{id});
      if (!answer?.name) return benchMessage(answer?.error||"Wiederherstellung fehlgeschlagen.","err");
      await call("snapshot");await benchOpen("versions");benchMessage(answer.name+" wiederhergestellt.");
    })))));
}
async function benchReports(body,epoch) {
  const [logs,archive]=await Promise.all([ask("studio_trends"),ask("work_list")]);
  if (epoch!==bench.epoch) return;
  const rows=(logs?.rows||[]).filter(r=>r.sequence===S.name);
  if (!rows.length) return body.append(benchNote(logs?.error||"Keine Laufberichte für diese Sequenz."));
  const versions=archive.items.filter(v=>v.kind!=="template"&&v.name===S.name);
  const links=studio.prefs.reports ||= {};
  const key=r=>JSON.stringify([S.name,r.file,r.begin]);
  const groups=el("div");
  function compare() {
    groups.replaceChildren();
    for (const v of versions) {
      const runs=rows.filter(r=>links[key(r)]===v.id);
      if (!runs.length) continue;
      const total=k=>runs.reduce((n,r)=>n+(r[k]||0),0);
      groups.append(benchNote(benchVersionName(v)+" · "+runs.length+" Läufe · Ø "+
        repDuration(total("duration")/runs.length)+" · "+total("timeouts")+" Timeouts · "+
        total("verify_miss")+" Fehlprüfungen · "+studioGold(studioRate(runs))));
    }
  }
  compare();
  const cases=new Map();
  for (const r of rows) {
    for (const label of new Set([...Object.keys(r.problems||{}),...Object.keys(r.misses||{})])) {
      if (!cases.has(label)) cases.set(label,[]);
      cases.get(label).push({date:r.begin,n:r.problems?.[label]||0,miss:r.misses?.[label]||0});
    }
  }
  const measured=rows.filter(r=>r.waits_measured);
  const sum=k=>measured.reduce((a,r)=>a+(r[k]||0),0);
  const issues=studioBox("Fehler je Block · "+rows.length+" Läufe",
    benchNote("Bei Timeouts zuerst Punkt und Farbe im Bild vergleichen, dann Zeitlimit und ELSE prüfen."),
    benchLine(studioButton("Bilder vergleichen",()=>benchOpen("plan")),studioButton("Diagnose",()=>{benchClose();studioNavigate("check");})));
  if (measured.length) issues.append(benchNote("Geplante Wartezeit "+repDuration(sum("planned"))+
    " · Farbwartezeit "+repDuration(sum("color"))+". "+(sum("planned")>sum("color")?
      "Lange feste Pausen auf einen Farbtrigger prüfen.":"Bei langen Farbwartezeiten Punkt und Toleranz kontrollieren.")));
  for (const [label,events] of cases) {
    const targets=S.phases.flatMap(p=>p.blocks.filter(b=>b.title===label||p.name+"["+(b.row+1)+"]"===label).map(b=>({p,b})));
    issues.append(el("details",{},el("summary",{},label+" · "+events.reduce((n,e)=>n+e.n,0)+" Timeouts · "+
      events.reduce((n,e)=>n+e.miss,0)+" Fehlprüfungen"+
      (events.length>1?" · wiederholt in "+events.length+" Läufen":"")),
      ...events.map(e=>benchNote(e.date+" · "+e.n+" Timeouts · "+e.miss+" Fehlprüfungen")),
      benchNote(events.some(e=>e.miss)?"Nachprüfung öffnen und erwartete Farbe mit dem Fehlerbild abgleichen.":
        "Trigger öffnen, Zeitlimit mit der Wartezeit im Bericht vergleichen und den Fehlerfall mit ELSE behandeln."),
      benchLine(targets.map(s=>studioButton(s.p.name+" · Block "+(s.b.row+1)+" prüfen",()=>benchJump(s))))));
  }
  body.append(issues,studioBox("Versionen anhand echter Läufe vergleichen",
    benchNote("Protokolle enthalten keine Versionskennung. Ordne nur bekannte Läufe zu. Die Zuordnung bleibt lokal."),groups,
    ...rows.map(r=>benchLine(farmSelect(r.begin+" · "+repDuration(r.duration),
      [["","Nicht zugeordnet"],...versions.map(v=>[v.id,benchVersionName(v)])],links[key(r)],v=>{
        links[key(r)]=v;studioSave();compare();
      }),el("small",{},r.timeouts+" Timeouts · "+r.clicks+" Klicks")))));
}
