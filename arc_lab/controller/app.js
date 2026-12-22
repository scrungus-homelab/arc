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
  if(c.capacity) fields.configure.push("resources");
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
    el.value = el.name==="resources"?JSON.stringify(values.resources||{}):values[el.name]??"";
  }
  form.elements.mode.querySelector('[value=fixture]').disabled = !overview.fixtures;
  dialog.showModal();
}
function gitReview(card,c,opened) {
  const panel=add(card,"details");
  panel.dataset.name=c.name+"-git";
  panel.open=opened.has(panel.dataset.name);
  const u=c.upstream;
  const sha=value=>typeof value==="string" && /^[0-9a-f]{40}$/.test(value);
  const validRepo=typeof c.repository==="string" &&
    /^[a-zA-Z0-9_-]+\/[a-zA-Z0-9_.-]+$/.test(c.repository) &&
    ![".",".."].includes(c.repository.split("/")[1]);
  const links=add(panel,"div",undefined,"review-links");
  function link(label,path) {
    if(!validRepo) return;
    const a=add(links,"a",label+" ↗");
    a.href="https://github.com/"+c.repository+"/"+path;
    a.target="_blank";
    a.rel="noopener noreferrer";
    a.referrerPolicy="no-referrer";
  }
  const summary=add(panel,"summary",!u?"Git review · no upstream check recorded":
    u.observed===u.integrated?"Git review · main integrated at last check":"Git review · pending changes on main");
  panel.prepend(summary);
  if(u) {
    add(panel,"small","Last check "+new Date(u.updated).toLocaleString());
    for(const [key,label] of [["observed","Main"],["research","Research"],["reviewed","Reviewed"],
                               ["integrated","Integrated"],["action","Decision"]])
      add(panel,"div",label+" · "+(u[key]||"none"));
    if(u.package_changed) add(panel,"p","Upstream package changed. Activation requires independent review.","warning");
    if(sha(u.integrated) && sha(u.observed) && u.integrated!==u.observed)
      link("Incoming changes", "compare/"+u.integrated+"..."+u.observed);
    if(sha(u.observed) && sha(u.research) && u.observed!==u.research)
      link("Research changes", "compare/"+u.observed+"..."+u.research);
  } else {
    add(panel,"small","Branch links show live GitHub state. ARC checks upstream on resume and before planning.");
  }
  const proposal=c.proposal;
  if(proposal && sha(proposal.research)) {
    const created=proposal.action==="draft-opened";
    add(panel,"p",(created?"Draft verified":"Draft publication unconfirmed")+" · "+
      proposal.research.slice(0,12)+" · "+new Date(proposal.created).toLocaleString());
    const pr=created && proposal.url?.match(/\/pull\/([1-9][0-9]*)$/);
    if(pr) link("Review PR #"+pr[1],"pull/"+pr[1]);
  }
  const b=c.benchmark;
  if(b && sha(b.main) && sha(b.research)) {
    const outcome=b.state==="finished"?(b.qualified?"Qualified at completion":"Did not qualify"):b.state;
    add(panel,"p","Promotion benchmark · "+outcome+" · "+new Date(b.updated).toLocaleString());
    link("Benchmark comparison", "compare/"+b.main+"..."+b.research);
    if(b.state==="finished" && /^[a-f0-9]{64}$/.test(b.evidence)) {
      const receipt=add(links,"a","Benchmark receipt");
      receipt.href="/receipts/"+b.evidence;
      receipt.download=b.evidence+".json";
    }
  }
  if(sha(c.package)) link("Bound package","tree/"+c.package+"/.arc");
  link("Research branch","tree/arc/research");
  link("Open drafts in repository","pulls?q=is%3Apr+is%3Aopen+draft%3Atrue");
  panel.append(links);
}
function draw(data) {
  overview=data;
  for(const item of byId("models").options) item.disabled=(item.value!=="subscription-default" && !data.fixtures);
  byId("release").textContent="Release "+data.framework;
  byId("status").textContent=(data.fixtures?"Staging · Synthetic trials use one test unit each. ":"")+
    (data.subscription==="configured"?"Subscription runtime configured. Each campaign requires approval.":"Subscription inference blocked. No provider calls.");
  if(data.profile && !data.fixtures) {
    const p=data.profile;
    byId("status").textContent+=" "+(p.recovery?.status?"Last recorded turn needed authentication.":p.action)+
      (p.verified?" Last metered turn "+new Date(p.verified).toLocaleString()+".":"")+
      (p.state?" Latest observation "+p.campaign+" · "+p.role+" · "+p.state+" · "+new Date(p.updated).toLocaleString():"");
  }
  const recovery=byId("recovery"), auth=data.profile?.recovery;
  recovery.replaceChildren();
  if(auth) {
    const messages={renewing:"Renewing the existing subscription.",queued:"Session refresh queued.",submitted:"Checking existing subscription.",
      account_detected:"Codex detected the account after the refresh request. No turn was retried.",
      login_required:"The existing session needs a new sign-in. Contact the cluster operator.",
      unavailable:"Session refresh could not be verified.",blocked:"Check the subscription journal before retrying."};
    if(auth.status) add(recovery,"p",messages[auth.status]);
    if(auth.allowed) {
      const button=add(recovery,"button","Refresh existing session");
      button.onclick=async()=>{
        button.disabled=true;
        try {
          const r=await fetch("/refresh",{method:"POST",headers:{"Content-Type":"application/json","X-ARC-Control":"1"},
            body:JSON.stringify({request:crypto.randomUUID(),observed:auth.observed})});
          if(!r.ok) throw Error();
        } catch { byId("notice").textContent="Refresh request could not be confirmed. Check current status."; }
        await refresh();
      };
    }
  }
  const fleet=byId("fleet");
  fleet.replaceChildren();
  if(data.fleet) {
    const f=data.fleet;
    const metric=(label,value,detail)=>{
      const tile=add(fleet,"div");
      add(tile,"small",label);
      add(tile,"b",value);
      add(tile,"small",detail);
    };
    metric("Controller",f.controller_ready?"Ready":"Tick overdue","Database read "+new Date(f.observed).toLocaleTimeString());
    metric("Agent turns",fmt(f.agents),f.token_reservation==null?"No recorded reservation":fmt(f.token_reservation)+" tokens reserved");
    metric("Reserved trials",fmt(f.reserved),f.oldest_seconds==null?"Queue empty":"Oldest trial "+fmt(f.oldest_seconds)+"s");
    metric("Unresolved trials",fmt(f.unresolved),"Since migration");
  }
  const cards=byId("cards"), trials=byId("trials"), audit=byId("audit");
  const focused=cards.contains(document.activeElement)?document.activeElement:null;
  const focusPanel=focused?.closest("details")?.dataset.name;
  const focusCard=focused?.closest("article")?.dataset.campaign;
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
    card.dataset.campaign=c.name;
    add(bar,"h2",c.name);
    const state=c.blockers.length?"blocked":c.activity;
    add(bar,"strong",state).dataset.state=state;
    add(card,"small",[c.repository,c.mode,c.desired,c.package.slice(0,10)].join(" · "));
    add(card,"p",c.config.objective||"Objective pending review");
    for (const msg of c.blockers) add(card,"p",msg,"warning");
    const limit=Math.min(c.ceiling??c.budget,c.budget);
    const meter=add(card,"progress"); meter.max=limit||1; meter.value=c.spent;
    add(card,"p",fmt(c.spent)+" / "+fmt(c.budget)+(c.mode==="fixture"||c.synthetic?" test units":" tokens"));
    if (c.ceiling!==null || c.unknowns) add(card,"small","Effective limit "+fmt(limit)+" · "+c.unknowns+" unknown receipts · "+fmt(c.waived_unknowns||0)+" historical waivers");
    if(c.history_counts) {
      const history=add(card,"details");
      history.dataset.name=c.name;
      history.open=opened.has(c.name);
      add(history,"summary","Imported history");
      for(const [kind,count] of Object.entries(c.history_counts)) add(history,"div",kind+" · "+fmt(count));
      add(history,"small","Snapshot "+c.source_digest);
    }
    if(c.mode==="subscription") {
      gitReview(card,c,opened);
      if(c.capacity) {
        const panel=add(card,"details");
        panel.dataset.name=c.name+"-limits";
        panel.open=opened.has(panel.dataset.name);
        add(panel,"summary","Evaluator resources");
        for(const [name,val] of Object.entries(c.capacity.effective)) {
          add(panel,"div",[name,"requested "+(c.config.resources?.[name]??"default"),"effective "+val,"reviewed "+c.capacity.ceiling[name]].join(" · "));
        }
      }
      for(const job of (data.gpu||[]).filter(j=>j.campaign===c.name)) {
        const entry=add(card,"p",[job.part?"GPU batch "+job.part:"GPU",job.phase,job.wait_seconds==null?"wait unknown":"queue "+job.wait_seconds+"s",new Date(job.observed).toLocaleString(),job.job_uid||"UID unavailable"].join(" · "));
        if(job.reason) add(entry,"small","Reason · "+job.reason);
        if(/^[0-9a-f]{64}$/.test(job.receipt)) add(entry,"a","Trial receipt").href="/receipts/"+job.receipt;
      }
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
  if(focusCard && !dialog.open) {
    const card=[...cards.children].find(el=>el.dataset.campaign===focusCard);
    const control=card && [...card.querySelectorAll("button,a,summary")].find(el=>
      el.tagName===focused.tagName && el.textContent===focused.textContent &&
      el.closest("details")?.dataset.name===focusPanel && el.href===focused.href);
    control?.focus({preventScroll:true});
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
  for(const a of data.audit) {
    const title=[a.campaign,a.action,a.reason,new Date(a.created).toLocaleString()].join(" · ");
    if(!a.current) {add(audit,"div",title);continue;}
    const item=add(audit,"details");
    add(item,"summary",title);
    for(const [field,value] of Object.entries(a.current)) {
      const before=a.prior?.[field];
      if(JSON.stringify(before)===JSON.stringify(value)) continue;
      if(before===undefined && a.action!=="create") continue;
      add(item,"pre",field+" · "+(before===undefined?"unset":JSON.stringify(before))+" → "+JSON.stringify(value),"prose");
    }
  }
  for(const name of ["work","audit"]) historyNav(name,data.older?.[name]);
  if(!data.audit.length) add(audit,"p","No actions yet.");
}
const historyPages={work:[],audit:[]};
function historyNav(name,next) {
  const nav=byId(name+"Pages"), pages=historyPages[name];
  const focus=nav.contains(document.activeElement)?document.activeElement.textContent:null;
  nav.replaceChildren();
  if(!pages.length && !next) return;
  const back=add(nav,"button","Newer");
  back.disabled=!pages.length;
  back.onclick=()=>{pages.pop();refresh();};
  const page=add(nav,"span","Page "+(pages.length+1));
  page.tabIndex=-1;
  const forward=add(nav,"button","Older");
  forward.disabled=!next;
  forward.onclick=()=>{pages.push(next);refresh();};
  if(focus) ([back,forward].find(b=>b.textContent===focus && !b.disabled)||page).focus({preventScroll:true});
}
let refreshIndex=0;
async function refresh() {
  const index=++refreshIndex;
  try {
    const params=new URLSearchParams();
    for(const [name,pages] of Object.entries(historyPages)) if(pages.length) params.set(name,pages.at(-1));
    const r=await fetch(params.size?"/api?"+params:"/api");
    if(!r.ok) throw Error();
    const data=await r.json();
    if(index===refreshIndex) draw(data);
  } catch {
    if(index!==refreshIndex) return;
    byId("fleet").replaceChildren();
    byId("status").textContent="Controller unavailable. Displayed data may be stale.";
    overview=null;
    byId("recovery").replaceChildren();
    for(const button of byId("cards").querySelectorAll("nav button")) button.disabled=true;
  }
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
  if("resources" in body) {
    try {body.resources=JSON.parse(body.resources);}
    catch {byId("error").textContent="Enter a JSON object of resource limits.";return;}
    const old=overview.campaigns.find(c=>c.name===body.name);
    if(!old?.capacity || !window.confirm("Replace evaluator overrides for "+body.name+" from "+JSON.stringify(old.config.resources||{})+" to "+JSON.stringify(body.resources)+"? Omitted limits revert to reviewed defaults.")) return;
  }
  if (body.action==="budget") {
    const old=overview.campaigns.find(c=>c.name===body.name);
    if(!old || !window.confirm("Change "+body.name+" budget from "+fmt(old.budget)+" to "+fmt(body.budget)+"?")) return;
  }
  byId("confirm").disabled=true;
  try {
    const r=await fetch("/api",{method:"POST", headers:{"Content-Type":"application/json","X-ARC-Control":"1"},body:JSON.stringify(body)});
    if(!r.ok) throw Error((await r.json()).error||"Request denied");
    historyPages.audit.length=0;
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
  show("objective",c.config.objective||"Objective pending review");
  const imported=byId("imported");
  imported.replaceChildren();
  imported.hidden=!c.history_counts;
  if(c.history_counts) {
    add(imported,"summary","Imported history by category");
    add(imported,"p","These counts describe the original import. The graph below contains records created by the shared controller.");
    for(const [kind,count] of Object.entries(c.history_counts)) add(imported,"div",kind+" · "+fmt(count));
    add(imported,"small","Import fingerprint · "+c.source_digest);
  }
  for(const id of ["timeline","record","abstract","usage","history","atlas","loaded","frontier","pages"]) show(id,"");
  byId("digest").hidden=true;
  byId("digest").open=false;
  byId("more").hidden=true;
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
                           frontier:data.frontier,offset:data.frontier_next,loading:false,snapshot:read});
      lookup.elements.q.value=q;
      if(data.objective) show("objective",data.objective);
      show("abstract",describe(data.summary||""));
      byId("digest").hidden=!data.summary;
      renderHistory(data.usage||{},data.growth||[],data.week||[]);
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
  research.start=start;
  show("pages","");
  byId("more").hidden=research.offset==null;
  byId("more").disabled=!!research.loading;
  show("loaded",research.frontier.length+" loaded · "+items.length+" matching");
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
  if(nodes.length) renderRecord(nodes[0].id,research,[""],nodes);
  else {
    show("record","Try another search or clear the filters.");
    show("atlas","No records on this page.");
  }
}
function inspect(id) {
  loadResearch("",[""],id);
}
function renderRecord(id,data,cursors=[""],visibleNodes=data.nodes) {
  const nodes=new Map(data.nodes.map(n=>[key(n.id),n]));
  const current=key(id), n=nodes.get(current), panel=byId("record");
  for(const button of byId("timeline").children)
    button.setAttribute("aria-current",String(button.dataset.node===current));
  research.selected=id;
  renderMap(visibleNodes,data.edges,id);
  panel.replaceChildren();
  if(research.trail.length) {
    add(panel,"button","← Previous record").onclick=()=>loadResearch("",[""],research.trail.at(-1),"",true);
  }
  add(panel,"small",[n.kind,n.status,n.created&&new Date(n.created).toLocaleString()].filter(Boolean).join(" · "));
  add(panel,"h2",n.title);
  add(panel,"small",["#"+id,n.author,"Confidence · "+(n.confidence??"Unspecified")].filter(Boolean).join(" · "));
  if(n.operation) add(panel,"small","Operation · "+n.operation);
  if(n.kind==="evaluation") compareMeasurements(panel,n);
  else if(n.body) add(panel,"div",n.body,"prose");
  add(panel,"h3","Evidence");
  const refs=Array.isArray(n.evidence)?n.evidence:n.evidence?[n.evidence]:[];
  if(!refs.length) add(panel,"small",n.kind==="acceptance"?"Follow the evaluation link below for the independent measurement.":"No direct attachment. Check related records for provenance.");
  for(const ref of refs) {
    const digest=typeof ref==="string"?ref:ref?.digest;
    if(["evaluation","implementation","citation"].includes(n.kind) && typeof digest==="string" && /^[a-f0-9]{64}$/.test(digest)) {
      const link=add(panel,"a","Open original artifact ↗");
      link.href="/research?"+new URLSearchParams({campaign:research.campaign,artifact:id});
      link.target="_blank";
      link.rel="noopener";
      const download=add(panel,"a","Download JSON");
      download.href=link.href;
      download.download=digest+".json";
    }
    add(panel,"pre",describe(ref),"prose");
  }
  if(n.trial_evidence?.length) {
    const group=add(panel,"nav");
    group.setAttribute("aria-label","Evidence from the same trial");
    for(const ref of n.trial_evidence)
      add(group,"button","View "+ref.kind+" #"+ref.id).onclick=()=>inspect(ref.id);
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
  pending={campaign:research.campaign,action,node:item?.id??null,revision:item?.revision};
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
  const payload={campaign:pending.campaign,action:pending.action,node:pending.node,revision:pending.revision,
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

byId("more").onclick=async()=>{
  const state=research, {snapshot,offset,campaign}=state;
  if(state.loading || offset==null) return;
  state.loading=true;
  byId("more").disabled=true;
  const active=()=>state===research && snapshot===state.snapshot;
  try {
    const r=await fetch("/research?"+new URLSearchParams({campaign,frontier_offset:offset}));
    if(!r.ok) throw Error();
    const data=await r.json();
    if(!active()) return;
    const phase=byId("phase").value;
    const matching=()=>state.frontier.filter(n=>!phase||phase===n.status).length;
    const before=matching();
    // Priority may change between requests. Keep each investigation selectable once.
    const items=new Map(state.frontier.map(n=>[key(n.id),n]));
    for(const n of data.frontier) items.set(key(n.id),n);
    state.frontier=[...items.values()];
    state.offset=data.frontier_next;
    options("phase",[phase,...state.frontier.map(n=>n.status)],"All states");
    byId("phase").value=phase;
    const count=matching();
    const start=count>before?Math.floor(before/6)*6:Math.min(state.start,Math.floor(Math.max(0,count-1)/6)*6);
    renderFrontier(start);
    if(count>before) byId("frontier").children[before-start].querySelector("button").focus();
  } catch {
    if(active()) show("loaded","Could not load more investigations. Try again.");
  } finally {
    if(active()) state.loading=byId("more").disabled=false;
  }
};

function duration(ms) {
  if(!Number.isFinite(ms)) return "Unknown";
  if(ms<1 && ms>0) return fmt(ms*1000)+" µs";
  if(ms<1000) return fmt(ms)+" ms";
  if(ms<60000) return fmt(ms/1000)+" s";
  return Math.floor(ms/60000)+" min "+fmt(ms%60000/1000)+" s";
}
function compareMeasurements(panel,n) {
  let evidence;
  try {evidence=JSON.parse(n.body);} catch {add(panel,"pre",n.body,"prose");return;}
  const batches=evidence?.profile==="batched-measurement" && Array.isArray(evidence.batches);
  const reports=batches?evidence.batches.flatMap(b=>Array.isArray(b?.evidence?.measurements)?
    b.evidence.measurements.map(m=>({...m,profile:"GPU batch "+b.part})) : []):
    Array.isArray(evidence?.measurements)?evidence.measurements:[evidence];
  const rows=[];
  function pairs(a,b,path,seed,label,depth=0) {
    if(depth>8 || rows.length>=1000) return;
    if(Number.isFinite(a) && Number.isFinite(b)) {
      rows.push([label,seed??"Unspecified",path||"Value",a,b,b-a]);
      return;
    }
    if(!a||!b||typeof a!=="object"||typeof b!=="object") return;
    if(Array.isArray(a) && Array.isArray(b)) {
      const id=v=>v?.seed??v?.config?.seed;
      const keyed=new Map(b.map(v=>[id(v),v]));
      if(keyed.size!==b.length || new Set(a.map(id)).size!==a.length) return;
      for(const v of a) if(id(v)!=null && keyed.has(id(v)))
        pairs(v,keyed.get(id(v)),path,id(v),label,depth+1);
      return;
    }
    for(const k of Object.keys(a)) if(!["config","seed"].includes(k) && Object.hasOwn(b,k))
      pairs(a[k],b[k],path?path+"."+k:k,seed,label,depth+1);
  }
  reports.forEach((r,i)=>{
    if(!r || typeof r!=="object") return;
    const label=[i+1,r.profile??evidence.profile??"Unspecified",r.evaluator].filter(Boolean).join(" · ");
    pairs(r.baseline??r.incumbent??r.before,r.candidate??r.after,"",r.seed,label);
  });
  add(panel,"small",n.metadata?.stale?"Stale evaluation":n.status==="measured"?"Measurement only":"Research evaluation");
  if(rows.length) {
    add(panel,"h3","Paired measurements");
    const table=add(panel,"div","", "scroll");
    const page=start=>{
      table.replaceChildren();
      const grid=add(table,"table");
      const head=add(add(grid,"thead"),"tr");
      for(const name of ["Run","Seed","Metric","Baseline","Candidate","Change"]) add(head,"th",name).scope="col";
      const body=add(grid,"tbody");
      for(const values of rows.slice(start,start+10)) {
        const row=add(body,"tr");
        for(const value of values) add(row,"td",String(value));
      }
      pager(table,rows,start,10,page);
    };
    page(0);
    if(rows.length>=1000) add(panel,"small","Showing up to 1,000 pairs. See the artifact for all measurements.");
  }
  const raw=add(panel,"details");
  add(raw,"summary","Recorded evidence");
  raw.ontoggle=()=>{if(raw.open && raw.children.length===1) add(raw,"pre",describe(evidence),"prose");};
}
function performanceLabel(row) {
  if(row.kind==="acceptance") return row.body?.slice(0,12);
  if(row.kind!=="evaluation") return "";
  try {
    const metrics=JSON.parse(row.body);
    const baseline=metrics.incumbent??metrics.baseline;
    if(Number.isFinite(baseline)&&Number.isFinite(metrics.candidate))
      return "Reference "+fmt(baseline)+" → candidate "+fmt(metrics.candidate);
    return Object.entries(metrics).filter(([,v])=>Number.isFinite(v))
      .slice(0,2).map(([k,v])=>k+" "+fmt(v)).join(" · ");
  } catch {return "";}
}
function renderHistory(usage,rows,week) {
  const units=usage.synthetic===true?"test units":"tokens";
  const total=n=>Number.isFinite(n)?fmt(n):"Unknown";
  const cpu=n=>duration(n==null?null:n/1e6);
  show("usage","");
  function tile(label,value,detail) {
    const el=add(byId("usage"),"div");
    add(el,"small",label);
    add(el,"b",value);
    if(detail) add(el,"small",detail);
  }
  tile(usage.synthetic===true?"Synthetic · test units":"Tokens",total(usage.tokens)+" / "+total(usage.budget),
       usage.ceiling!=null?"Ceiling "+total(usage.ceiling):"");
  tile("CPU time",cpu(usage.cpu_ns),total(usage.cpu_samples)+" samples");
  tile("Wall time",duration(usage.wall_ms));
  const missing=Object.entries(usage).filter(([,value])=>value!==0).filter(([k])=>/missing|unknown/.test(k));
  if(missing.length) tile("Missing data",missing.map(([k,v])=>k.replaceAll("_"," ")+" "+total(v)).join(" · "));
  const root=byId("history");
  root.replaceChildren();
  if(week?.length && usage.synthetic!==true) {
    const panel=add(root,"details");
    const sum=key=>week.reduce((n,r)=>n+r[key],0);
    add(panel,"summary","7 days · "+total(sum("tokens"))+" metered tokens · "+
      total(sum("evaluations"))+" evaluations · "+total(sum("accepted"))+" accepted");
    add(panel,"small","Controller records only. Today is partial. Imported charges are included in the lifetime total above.");
    const wrapper=add(panel,"div",undefined,"scroll");
    wrapper.tabIndex=0;
    const table=add(wrapper,"table");
    add(table,"caption","Daily research activity in UTC");
    const header=add(add(table,"thead"),"tr");
    for(const label of ["Date","Metered tokens","Receipts","Unknown charges","Evaluations","Accepted"])
      add(header,"th",label).scope="col";
    const body=add(table,"tbody");
    const max=Math.max(1,...week.map(r=>r.tokens));
    for(const d of week) {
      const row=add(body,"tr");
      add(row,"th",d.day).scope="row";
      const cell=add(row,"td",total(d.tokens));
      const bar=add(cell,"meter");
      bar.max=max;
      bar.value=d.tokens;
      bar.setAttribute("aria-hidden","true");
      for(const key of ["receipts","unresolved","evaluations","accepted"]) add(row,"td",total(d[key]));
    }
  }
  if(!rows.length) {
    add(root,"small","No progress history available.");
    return;
  }
  const counts=kind=>rows.filter(r=>r.kind===kind).length;
  add(root,"small","Latest "+rows.length+" events · "+counts("evaluation")+" evaluations · "+
    counts("acceptance")+" accepted "+(counts("acceptance")===1?"revision":"revisions"));
  const runs=rows.filter(r=>r.kind!=="acceptance");
  const agents=runs.filter(r=>r.kind==="report"||r.kind==="decision");
  if(runs.length) add(root,"small","Missing in this history · "+
    runs.filter(r=>r.metadata?.cpu_ns==null).length+" CPU times · "+
    runs.filter(r=>r.metadata?.wall_ms==null).length+" wall times · "+
    agents.filter(r=>r.metadata?.tokens==null).length+" missing "+units+" records");
  const filter=add(root,"select");
  filter.setAttribute("aria-label","History events");
  filter.add(new Option("All events",""));
  filter.add(new Option("Performance & acceptance","performance"));
  filter.add(new Option("Reports & decisions","agents"));
  const list=add(root,"div");
  function page(start=0) {
    list.replaceChildren();
    const items=rows.filter(r=>!filter.value ||
      (filter.value==="performance")===["evaluation","acceptance"].includes(r.kind));
    if(!items.length) add(list,"small","No matching events.");
    for(const r of items.slice(start,start+5)) {
      const m=r.metadata||{}, button=add(list,"button",undefined,"event");
      const when=add(button,"span");
      add(when,"b",r.kind);
      add(when,"small",new Date(r.created).toLocaleString(undefined,{dateStyle:"short",timeStyle:"short"}));
      const info=add(button,"span");
      add(info,"b",r.title);
      add(info,"small",[m.verdict||r.status,performanceLabel(r)].filter(Boolean).join(" · "));
      const cost=[];
      if(m.tokens!=null) cost.push(fmt(m.tokens)+" "+units);
      if(m.cpu_ns!=null) cost.push(cpu(m.cpu_ns)+" CPU");
      if(m.wall_ms!=null) cost.push(duration(m.wall_ms)+" wall");
      add(button,"small",cost.join(" · ")||(r.kind==="acceptance"?"":"Usage unavailable"));
      button.onclick=()=>inspect(r.id);
    }
    pager(list,items,start,5,page);
  }
  filter.onchange=()=>page();
  page();
}

// Keep labels at a readable physical size even in narrow viewports.
function svg(parent,tag,attrs={},text) {
  const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [name,value] of Object.entries(attrs)) el.setAttribute(name,value);
  if(text!=null) el.textContent=text;
  parent.append(el);
  return el;
}
function renderMap(nodes,relations,id) {
  const root=byId("atlas"), current=key(id);
  root.replaceChildren();
  const records=new Map(nodes.map(n=>[key(n.id),n]));
  const focus=records.get(current);
  const edges=relations.filter(e=>records.has(key(e.source))&&records.has(key(e.target)));
  const neighbors=new Set();
  for(const e of edges) {
    if(key(e.source)===current) neighbors.add(key(e.target));
    if(key(e.target)===current) neighbors.add(key(e.source));
  }
  const others=nodes.filter(n=>key(n.id)!==current)
    .sort((a,b)=>Number(neighbors.has(key(b.id)))-Number(neighbors.has(key(a.id))));
  const chart=add(root,"div");
  const caption=add(root,"div",undefined,"bar");
  const preview=add(caption,"span");
  preview.setAttribute("aria-live","polite");
  const open=add(caption,"button","Inspect record");
  let selected;
  open.onclick=()=>inspect(selected.id);
  const controls=add(root,"div");
  function draw(start) {
    chart.replaceChildren();
    controls.replaceChildren();
    const width=Math.max(260,chart.clientWidth), compact=width<580;
    // Pin the inspected record across pages so high-degree nodes retain their links.
    const size=compact?5:9;
    if(start==null) start=Math.floor(Math.max(0,others.indexOf(selected))/size)*size;
    const subset=[focus,...others.slice(start,start+size)];
    const box=Math.min(300,Math.floor(width*(compact ? .36 : .32)));
    const points=new Map();
    subset.forEach((n,i)=>points.set(key(n.id),{
      x:i%2?width-box-5:5,y:6+Math.floor(i/2)*67,right:i%2
    }));
    const visible=edges.filter(e=>points.has(key(e.source))&&points.has(key(e.target)));
    add(chart,"small",nodes.length+" records on this page · "+visible.length+" links in view · Dashed lines indicate conflict or replacement");
    const net=svg(chart,"svg",{width:"100%",height:Math.ceil(subset.length/2)*67,
      role:"group","aria-label":"Evidence links. Select a record to highlight its relationships."});
    const marker=svg(svg(net,"defs"),"marker",{id:"arrow",markerWidth:7,markerHeight:7,refX:6,refY:3,orient:"auto",markerUnits:"userSpaceOnUse"});
    svg(marker,"path",{d:"M0 0L6 3L0 6Z",fill:"#456566"});
    const links=visible.map(e=>{
      const a=points.get(key(e.source)),b=points.get(key(e.target));
      const x=p=>p.right?p.x:p.x+box;
      const bend=a.right===b.right?(a.right?-1:1)*Math.min(width*.17,40+Math.abs(a.y-b.y)/3):0;
      const center=bend?x(a)+bend:width/2;
      const path=svg(net,"path",{d:"M"+x(a)+" "+(a.y+19)+" C"+center+" "+(a.y+19)+" "+
        center+" "+(b.y+34)+" "+x(b)+" "+(b.y+34),"marker-end":"url(#arrow)",
        class:/contradict|reject|supersed/i.test(e.relation)?"conflict":""});
      svg(path,"title",{},records.get(key(e.source)).title+" → "+e.relation+" → "+records.get(key(e.target)).title);
      return {path,e};
    });
    function select(n) {
      selected=n;
      const relations=[];
      for(const {path,e} of links) {
        const out=key(e.source)===key(n.id), incoming=key(e.target)===key(n.id);
        path.classList.toggle("lit",out||incoming);
        if(out||incoming) relations.push(out?e.relation+" → #"+e.target:"#"+e.source+" → "+e.relation);
      }
      for(const g of net.querySelectorAll("g")) g.setAttribute("aria-pressed",String(g.dataset.id===key(n.id)));
      preview.replaceChildren();
      add(preview,"b","#"+n.id+" · "+n.title);
      add(preview,"small",relations.join("   ·   ")||"No links in view");
    }
    for(const n of subset) {
      const p=points.get(key(n.id));
      const g=svg(net,"g",{transform:"translate("+p.x+" "+p.y+")",role:"button",tabindex:0,
        "aria-label":n.kind+" #"+n.id+" "+n.title,"data-id":n.id});
      svg(g,"title",{},n.title);
      svg(g,"rect",{width:box,height:52,rx:9});
      for(const [y,label] of [[20,"#"+n.id+" · "+n.kind],[39,n.title]]) {
        const chars=Array.from(label.slice(0,120));
        const el=svg(g,"text",{x:10,y},chars.join(""));
        if(el.getComputedTextLength()>box-20) {
          let lo=0, hi=chars.length;
          while(hi-lo>1) {
            const mid=Math.floor((lo+hi)/2);
            if(el.getSubStringLength(0,mid)<box-34) lo=mid;
            else hi=mid;
          }
          el.textContent=chars.slice(0,lo).join("")+"…";
        }
      }
      g.onclick=()=>select(n);
      g.onkeydown=e=>{
        if(e.key==="Enter"||e.key===" ") {e.preventDefault();select(n);}
      };
    }
    select(subset.includes(selected)?selected:subset[0]);
    if(others.length>size) add(controls,"small","Record #"+id+" stays visible as you page through other records.");
    pager(controls,others,start,size,draw);
  }
  research.drawMap=draw;
  draw();
}
let mapWidth=0;
new ResizeObserver(([entry])=>{
  const width=entry.contentRect.width;
  if(width!==mapWidth && width && research?.selected!=null) research.drawMap();
  mapWidth=width;
}).observe(byId("atlas"));
