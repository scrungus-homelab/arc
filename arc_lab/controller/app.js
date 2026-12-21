"use strict";
const byId = id => document.getElementById(id);
const form = byId("controls"), dialog = byId("editor");
const titles = {create:"New campaign", configure:"Configure", budget:"Change budget", approve:"Approve and start",
                pause:"Pause", resume:"Resume", stop:"Stop permanently"};
const fmt = n => n.toLocaleString();
let request, overview;
function add(parent, tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  parent.appendChild(el);
  return el;
}
function edit(action, c = {}) {
  const fields = {create:["name","repository","mode","package","objective","model","turns","budget"],
                  configure:["objective","model","turns"],budget:["budget"]};
  request = {action, name:c.name, revision:c.revision, request:crypto.randomUUID()};
  byId("heading").textContent = titles[action];
  byId("context").textContent = c.name ?
    [c.name,c.repository,c.mode,c.package,c.config.objective,c.config.model,
     (c.config.turns||0)+" trials",fmt(c.budget)+" current budget"].filter(Boolean).join(" · ") :
    "New campaigns start paused.";
  if(action==="create" && !overview.fixtures)
    byId("context").textContent="First enroll a dedicated product deploy key. New campaigns start paused and require a reviewed policy.";
  byId("error").textContent = "";
  const values = {model:overview.fixtures?"fixture":"subscription-default",mode:overview.fixtures?"fixture":"subscription",turns:1,budget:c.budget??0,...c.config};
  for (const el of form.querySelectorAll("[name]")) {
    el.disabled = ![...(fields[action]||[]),"reason"].includes(el.name);
    el.parentElement.hidden = el.disabled;
    el.value = values[el.name]??"";
  }
  form.elements.mode.querySelector('[value=fixture]').disabled = !overview.fixtures;
  dialog.showModal();
}
function draw(data) {
  overview=data;
  for(const item of byId("models").options) item.disabled=(item.value!=="subscription-default" && !data.fixtures);
  byId("release").textContent="Release "+data.framework;
  byId("status").textContent=(data.fixtures?"Staging · Synthetic trials use one test unit each. ":"")+
    (data.subscription==="configured"?"Subscription runtime configured. Each campaign requires approval.":"Subscription inference blocked. No provider calls.");
  const cards=byId("cards"), trials=byId("trials"), audit=byId("audit");
  const opened=new Set([...cards.querySelectorAll("details[open]")].map(el=>el.dataset.name));
  for (const area of [cards,trials,audit]) area.replaceChildren();
  if (!data.campaigns.length) add(cards,"article","No campaigns registered.");
  const complete=c=>c.mode==="fixture" && (c.activity==="completed" || c.desired==="stopped");
  byId("filters").hidden=!data.campaigns.some(complete);
  const visible=new Set();
  const ordered=[...data.campaigns].sort((a,b)=>b.mode.localeCompare(a.mode));
  for (const c of ordered) {
    if(complete(c) && !byId("include").checked) continue;
    visible.add(c.name);
    const card=add(cards,"article"), bar=add(card,"div",undefined,"bar");
    add(bar,"h2",c.name);
    const state=c.blockers.length?"blocked":c.activity;
    add(bar,"strong",state).dataset.state=state;
    add(card,"small",[c.repository,c.mode,c.desired,c.package.slice(0,10)].join(" · "));
    add(card,"p",c.config.objective||"Objective pending review");
    for (const msg of c.blockers) add(card,"p",msg,"warning");
    const limit=Math.min(c.ceiling??c.budget,c.budget);
    const meter=add(card,"progress"); meter.max=limit||1; meter.value=c.spent;
    add(card,"p",fmt(c.spent)+" / "+fmt(c.budget)+(c.mode==="fixture"?" test units":" tokens"));
    if (c.ceiling!==null || c.unknowns) add(card,"small","Effective limit "+fmt(limit)+" · "+c.unknowns+" unknown receipts");
    if(c.history_counts) {
      const history=add(card,"details");
      history.dataset.name=c.name;
      history.open=opened.has(c.name);
      add(history,"summary","Imported history");
      for(const [kind,count] of Object.entries(c.history_counts)) add(history,"div",kind+" · "+fmt(count));
      add(history,"small","Snapshot "+c.source_digest);
    }
    if(c.mode==="subscription") {
      add(card,"small",c.key_registered?"Repository key mounted":"Repository key required");
      if(c.desired==="paused" && !c.eligible) add(card,"p","Live start unavailable. Check policy, unresolved work and allowance.","warning");
    }
    const nav=add(card,"nav");
    const actions=c.desired==="running"?["pause","stop"]:c.desired==="stopped"?[]:["configure","budget","stop"];
    if(c.desired==="paused" && !c.blockers.length && ((c.mode==="fixture" && data.fixtures) || c.eligible))
      actions.unshift(c.approved?"resume":"approve");
    for(const action of actions) add(nav,"button",titles[action]).onclick=()=>edit(action,c);
  }
  for(const w of data.work) {
    if(!visible.has(w.campaign)) continue;
    const row=add(trials,"tr");
    add(row,"td",w.campaign);
    const op=add(row,"td",w.operation);
    add(op,"small"," · "+new Date(w.created).toLocaleString());
    const stage=add(row,"td",w.state);
    for(const role of ["mastermind","worker"]) {
      if(w.agents?.[role]) add(stage,"div",role+" · "+w.agents[role]);
    }
    add(row,"td",w.release.slice(0,12)).title=w.release;
    const td=add(row,"td");
    if(w.evidence) add(td,"a",w.evidence.slice(0,16)).href="/receipts/"+w.evidence;
    else td.textContent="No receipt";
  }
  if(!trials.children.length) add(add(trials,"tr"),"td","No trials yet").colSpan=5;
  for(const a of data.audit) add(audit,"div",[a.campaign,a.action,a.reason,new Date(a.created).toLocaleString()].join(" · "));
  if(!data.audit.length) add(audit,"p","No actions yet.");
}
let refreshIndex=0;
async function refresh() {
  const index=++refreshIndex;
  try {
    const r=await fetch("/api");
    if(!r.ok) throw Error();
    const data=await r.json();
    if(index===refreshIndex) draw(data);
  } catch {byId("status").textContent="Controller unavailable. Displayed data may be stale.";}
}
byId("include").checked=localStorage.getItem("arc.rehearsals")==="show";
byId("include").onchange=()=>{
  localStorage.setItem("arc.rehearsals",byId("include").checked?"show":"hide");
  if(overview) draw(overview);
};
byId("cancel").onclick=()=>dialog.close();
byId("add").onclick=()=>{if(overview) edit("create");};
form.onsubmit=async event=>{
  event.preventDefault();
  const body={...request,...Object.fromEntries(new FormData(form))};
  for(const k of ["budget","turns"]) if(k in body) body[k]=Number(body[k]);
  if (body.action==="budget") {
    const old=overview.campaigns.find(c=>c.name===body.name);
    if(!old || !window.confirm("Change "+body.name+" budget from "+fmt(old.budget)+" to "+fmt(body.budget)+"?")) return;
  }
  byId("confirm").disabled=true;
  try {
    const r=await fetch("/api",{method:"POST", headers:{"Content-Type":"application/json","X-ARC-Control":"1"},body:JSON.stringify(body)});
    if(!r.ok) throw Error((await r.json()).error||"Request denied");
    await refresh();
    dialog.close();
  } catch(e) {byId("error").textContent=e.message;}
  finally {byId("confirm").disabled=false;}
};
refresh();
setInterval(()=>{if(!dialog.open) refresh();},5000);
