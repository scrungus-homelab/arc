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
    add(nav,"button","Research").onclick=()=>openResearch(c);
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

// Research reads are explicit snapshots. Ignore late responses after navigation.
const actions={guidance:"Give guidance",hypothesis:"Add hypothesis",investigation:"Queue investigation",
               prioritize:"Set priority",pause:"Pause direction",resume:"Resume direction"};
const proposal=byId("proposal"), lookup=byId("lookup");
const show=(id,value)=>{byId(id).textContent=value;};
const describe=value=>typeof value==="object"?JSON.stringify(value,null,2):String(value);
const key=id=>String(id);
let research, pending;
function notice(message,failed=false) {
  show("notice",message);
  byId("notice").classList.toggle("failed",failed);
}
function options(id,values,label) {
  const select=byId(id);
  select.replaceChildren(new Option(label,""));
  for(const value of [...new Set(values.filter(Boolean))].sort()) select.add(new Option(value,value));
}
function openResearch(c) {
  research={campaign:c.name,q:"",cursors:[""],nodes:[],frontier:[],read:0};
  byId("overview").hidden=true;
  byId("research").hidden=false;
  show("campaign",c.name);
  show("objective",c.config.objective);
  for(const id of ["timeline","record","abstract","usage","frontier","pages"]) show(id,"");
  byId("digest").hidden=true;
  byId("digest").open=false;
  lookup.reset();
  options("phase",[],"All states");
  options("kind",[],"All kinds on page");
  renderTimeline();
  window.scrollTo(0,0);
  loadResearch();
}
byId("back").onclick=()=>{
  research=null;
  byId("research").hidden=true;
  byId("overview").hidden=false;
  window.scrollTo(0,0);
};
async function loadResearch(q="",cursors=[""],node=null,message="",back=false) {
  const state=research, read=++state.read;
  const params=new URLSearchParams({campaign:state.campaign});
  if(node!=null) params.set("node",node);
  if(q) params.set("q",q);
  if(cursors.at(-1)!=="") params.set("before",cursors.at(-1));
  notice(message+"Loading research…");
  try {
    const response=await fetch("/research?"+params);
    if(!response.ok) throw Error("Research unavailable ("+response.status+").");
    const data=await response.json();
    if(research!==state || state.read!==read) return;
    if(node!=null) {
      if(!data.nodes.some(n=>key(n.id)===key(node))) throw Error("Record unavailable.");
      if(back) state.trail.pop();
      else if(state.selected!=null && key(node)!==key(state.selected)) {
        state.trail.push(state.selected);
      }
      renderRecord(node,data,cursors);
      byId("record").focus();
    } else {
      Object.assign(state,{q,cursors,nodes:data.nodes,edges:data.edges,next:data.next,
                           frontier:data.frontier});
      lookup.elements.q.value=q;
      if(data.objective) show("objective",data.objective);
      show("abstract",describe(data.summary||""));
      byId("digest").hidden=!data.summary;
      show("usage","");
      for(const [label,value] of Object.entries(data.usage||{})) {
        const tile=add(byId("usage"),"div");
        add(tile,"small",label.replaceAll("_"," "));
        add(tile,"b",value==null?"Unknown":typeof value==="number"?fmt(value):describe(value));
      }
      options("phase",data.frontier.map(n=>n.status),"All states");
      options("kind",data.nodes.map(n=>n.kind),"All kinds on page");
      renderFrontier();
      renderTimeline();
    }
    notice(message+"Snapshot at "+new Date().toLocaleTimeString());
  } catch(error) {
    if(research===state && read===state.read) notice(message+error.message+" Displayed data may be stale.",true);
  }
}
lookup.onsubmit=e=>{e.preventDefault();loadResearch(lookup.elements.q.value.trim());};
byId("clear").onclick=()=>loadResearch();
byId("reload").onclick=()=>loadResearch(research.q);
byId("older").onclick=()=>loadResearch(research.q,[...research.cursors,research.next]);
byId("newer").onclick=()=>loadResearch(research.q,research.cursors.slice(0,-1));
byId("phase").onchange=()=>renderFrontier();
byId("kind").onchange=()=>{research.read++;notice("");renderTimeline();};

function pager(parent,items,start,size,render) {
  if(items.length<=size) return;
  const bar=add(parent,"div",undefined,"pager");
  const prev=add(bar,"button","Previous");
  prev.disabled=start===0;
  prev.onclick=()=>render(start-size);
  add(bar,"small",(start+1)+"–"+Math.min(items.length,start+size)+" of "+items.length);
  const next=add(bar,"button","Next");
  next.disabled=start+size>=items.length;
  next.onclick=()=>render(start+size);
}
function renderFrontier(start=0) {
  const phase=byId("phase").value;
  const items=research.frontier.filter(n=>!phase||n.status===phase);
  show("frontier",items.length?"":"No investigations here.");
  show("pages",research.frontier.length>=100?"Showing the first 100 investigations. Filters apply to this set.":"");
  pager(byId("pages"),items,start,6,renderFrontier);
  for(const item of items.slice(start,start+6)) {
    const card=add(byId("frontier"),"article");
    add(card,"small",item.status+" · Priority "+(item.priority??"unset"));
    add(card,"b",item.title);
    if(item.reason) {
      const why=add(card,"details");
      add(why,"summary","Priority rationale");
      add(why,"p",item.reason);
    }
    const nav=add(card,"nav");
    add(nav,"button","Inspect").onclick=()=>inspect(item.id);
    if(["queued","paused"].includes(item.status)) {
      for(const action of ["prioritize",item.status==="paused"?"resume":"pause"])
        add(nav,"button",actions[action]).onclick=()=>propose(action,item);
    }
  }
}
function renderTimeline() {
  research.trail=[];
  research.selected=null;
  const kind=byId("kind").value;
  const nodes=research.nodes.filter(n=>!kind||n.kind===kind);
  show("timeline",nodes.length?"":"No records on this page.");
  byId("timeline").scrollTop=0;
  byId("newer").disabled=research.cursors.length===1;
  byId("older").disabled=research.next==null||research.next==="";
  show("page","Page "+research.cursors.length);
  for(const n of nodes) {
    const button=add(byId("timeline"),"button");
    button.dataset.node=n.id;
    add(button,"small",[n.kind,n.status,n.created&&new Date(n.created).toLocaleDateString()].filter(Boolean).join(" · "));
    add(button,"span",n.title);
    button.title=n.title;
    button.onclick=()=>inspect(n.id);
  }
  if(nodes.length) renderRecord(nodes[0].id,research);
  else show("record","Try another search or clear the filters.");
}
function inspect(id) {
  loadResearch("",[""],id);
}
function renderRecord(id,data,cursors=[""]) {
  const nodes=new Map(data.nodes.map(n=>[key(n.id),n]));
  const current=key(id), n=nodes.get(current), panel=byId("record");
  for(const button of byId("timeline").children)
    button.setAttribute("aria-current",String(button.dataset.node===current));
  research.selected=id;
  panel.replaceChildren();
  if(research.trail.length) {
    add(panel,"button","← Previous record").onclick=()=>loadResearch("",[""],research.trail.at(-1),"",true);
  }
  add(panel,"small",[n.kind,n.status,n.created&&new Date(n.created).toLocaleString()].filter(Boolean).join(" · "));
  add(panel,"h2",n.title);
  add(panel,"small",["#"+id,n.author,"Confidence · "+(n.confidence??"Unspecified")].filter(Boolean).join(" · "));
  if(n.operation) add(panel,"small","Operation · "+n.operation);
  if(n.body) add(panel,"div",n.body,"prose");
  add(panel,"h3","Evidence");
  const refs=Array.isArray(n.evidence)?n.evidence:n.evidence?[n.evidence]:[];
  if(!refs.length) add(panel,"small","No evidence attached.");
  for(const ref of refs) {
    const digest=typeof ref==="string"?ref:ref?.digest;
    if(typeof digest==="string" && /^[a-f0-9]{64}$/.test(digest)) {
      const link=add(panel,"a","Open original artifact ↗");
      link.href="/research?"+new URLSearchParams({campaign:research.campaign,artifact:id});
      link.target="_blank";
      link.rel="noopener";
    }
    add(panel,"pre",describe(ref),"prose");
  }
  if(n.metadata && Object.keys(n.metadata).length) {
    const details=add(panel,"details");
    add(details,"summary","Metadata & artifacts");
    details.ontoggle=()=>{
      if(details.open && details.children.length===1) add(details,"pre",describe(n.metadata),"prose");
    };
  }
  const edges=data.edges.filter(e=>key(e.source)===current||key(e.target)===current);
  add(panel,"h3","Relationships on this page · "+edges.length);
  if(data===research) {
    add(panel,"button","Explore neighborhood").onclick=()=>inspect(id);
  } else if(data.next!=null || cursors.length>1) {
    const navigation=add(panel,"nav");
    if(cursors.length>1) add(navigation,"button","Newer connections").onclick=()=>
      loadResearch("",cursors.slice(0,-1),id);
    if(data.next!=null) add(navigation,"button","Older connections").onclick=()=>
      loadResearch("",[...cursors,data.next],id);
  }
  if(!edges.length) {
    if(data!==research) add(panel,"small","No connected records returned.");
    return;
  }
  const graph=add(panel,"div");
  function drawEdges(start=0) {
    graph.replaceChildren();
    const net=add(graph,"div",undefined,"network");
    const incoming=add(net,"div");
    add(net,"div",n.title,"hub");
    const outgoing=add(net,"div");
    for(const edge of edges.slice(start,start+10)) {
      const out=key(edge.source)===current;
      const other=out?edge.target:edge.source;
      const title=nodes.get(key(other))?.title||"Record "+other;
      const button=add(out?outgoing:incoming,"button",undefined,"neighbor");
      button.classList.toggle("conflict",/contradict|reject|supersed/i.test(edge.relation));
      add(button,"b",(out?"To · ":"From · ")+edge.relation);
      add(button,"span",title);
      button.title=out?n.title+" → "+edge.relation+" → "+title:title+" → "+edge.relation+" → "+n.title;
      button.onclick=()=>inspect(other);
    }
    pager(graph,edges,start,10,drawEdges);
  }
  drawEdges();
}

for(const action of ["guidance","hypothesis","investigation"])
  add(byId("contribute"),"button",actions[action]).onclick=()=>propose(action);
function propose(action,item) {
  pending={campaign:research.campaign,action,node:item?.id??null};
  proposal.reset();
  show("intent",actions[action]);
  show("target",[research.campaign,item?.title].filter(Boolean).join(" · "));
  show("denied","");
  const {title,priority}=proposal.elements;
  title.parentElement.hidden=!!item;
  title.disabled=!!item;
  priority.disabled=!["prioritize","investigation"].includes(action);
  priority.parentElement.hidden=priority.disabled;
  priority.value=item?.priority??0;
  byId("body-caption").textContent=item?"Reason":"Details";
  byId("input").showModal();
}
byId("dismiss").onclick=()=>byId("input").close();
byId("input").oncancel=e=>{if(byId("submit").disabled) e.preventDefault();};
proposal.onsubmit=async event=>{
  event.preventDefault();
  if(byId("submit").disabled) return;
  const fields=proposal.elements;
  const payload={campaign:pending.campaign,action:pending.action,node:pending.node,
                 title:fields.title.value.trim(),body:fields.body.value.trim(),
                 priority:fields.priority.valueAsNumber};
  if(!payload.body || (!fields.title.disabled && !payload.title)) {
    show("denied","Complete all visible fields.");
    return;
  }
  // Reuse the same operation identity on an ambiguous network failure.
  const signature=JSON.stringify(payload);
  if(signature!==pending.signature) {
    pending.signature=signature;
    pending.request=crypto.randomUUID();
  }
  payload.request=pending.request;
  byId("submit").disabled=byId("dismiss").disabled=true;
  show("denied","");
  try {
    const response=await fetch("/research",{method:"POST",
      headers:{"Content-Type":"application/json","X-ARC-Control":"1"},body:JSON.stringify(payload)});
    if(!response.ok) throw Error((await response.json()).error||"Request denied");
    byId("input").close();
    loadResearch("",[""],null,"Saved. ");
  } catch(error) {show("denied",error.message);}
  finally {byId("submit").disabled=byId("dismiss").disabled=false;}
};
