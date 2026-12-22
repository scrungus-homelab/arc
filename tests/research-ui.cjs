// With Puppeteer 22 available: node --test tests/research-ui.cjs
// Intercept every request. No server, database, or credentials required.
const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const puppeteer=require("puppeteer");

const campaign=name=>({name,mode:"fixture",desired:"paused",activity:"idle",config:{objective:name},
  repository:"synthetic",package:"",blockers:[],budget:10,spent:1,ceiling:null});
const receipt="a".repeat(64);
const nodes=[
  {id:1,title:"First theory",kind:"hypothesis",confidence:"speculation",body:"<img src=x>",status:"open"},
  {id:2,title:"Negative result",kind:"observation",confidence:"measured",evidence:[receipt],
    metadata:{report:"kept"},operation:"op-2"},
];
const growth=[
  {kind:"acceptance",id:2,title:"Accepted revision",body:"a".repeat(40)},
  {kind:"evaluation",id:2,title:"Independent evaluation",body:'{"incumbent":1416,"candidate":125}',metadata:{verdict:"passed",cpu_ns:500000000,wall_ms:1234}},
  {kind:"evaluation",id:1,title:"Negative result",body:'{"truncated":',metadata:{verdict:"failed"}},
  ...Array.from({length:4},(_,i)=>({kind:i%2?"decision":"report",id:1,title:"<img src=x>",metadata:{tokens:i}}))
].map(row=>({created:"2026-01-01T12:00:00Z",status:"finished",...row}));
const frontier=Array.from({length:100},(_,i)=>({id:i+1,status:i?"queued":"paused",priority:i,
  title:"Test "+i,reason:"Novelty"}));
const edges=Array.from({length:21},(_,i)=>({source:i+2,target:1,relation:"contradicts"}));

test("research graph, isolation, pagination and authenticated operator actions",async t=>{
  const browser=await puppeteer.launch({pipe:true,args:process.env.ARC_UI_CONTAINER?["--no-sandbox"]:[]});
  t.after(()=>browser.close());
  const page=await browser.newPage();
  page.setDefaultTimeout(4000);
  const errors=[], posts=[], reads=[];
  page.on("pageerror",error=>errors.push(error.message));
  let delayed, deny=true;
  await page.setRequestInterception(true);
  page.on("request",async r=>{
    const {pathname,searchParams}=new URL(r.url());
    const json=(value,status=200)=>r.respond({status,contentType:"application/json",body:JSON.stringify(value)});
    const types={"/":"text/html","/app.js":"application/javascript","/style.css":"text/css"};
    if(types[pathname]) return r.respond({contentType:types[pathname],
      headers:{"Content-Security-Policy":"default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"},
      body:fs.readFileSync(path.join(__dirname,"../arc_lab/controller",pathname==="/"?"index.html":pathname))});
    if(pathname==="/api") return json({campaigns:["Alpha","Beta"].map(campaign),work:[],audit:[],fixtures:true});
    if(pathname!=="/research") return r.abort();
    if(r.method()==="POST") {
      posts.push({header:r.headers()["x-arc-control"],...JSON.parse(r.postData())});
      if(deny) {deny=false;return json({error:"Try again"},409);}
      return json({});
    }
    const query=Object.fromEntries(searchParams);
    reads.push(query);
    const data={objective:query.campaign+" objective",usage:{
      tokens:10,budget:20,synthetic:query.campaign==="Alpha",cpu_ns:4000000000,wall_ms:null,cpu_samples:2,missing_cpu:3},
      growth:query.campaign==="Alpha"?growth:undefined,summary:"Summary",
      nodes:query.before?[nodes[1]]:nodes,edges,
      frontier:query.frontier_offset?[frontier[0],{id:101,status:"paused",title:"Later trial"}]:frontier,
      frontier_next:query.frontier_offset?null:100,next:query.before?null:"a+b&c"};
    if(query.campaign==="Beta") data.nodes=nodes.concat(Array.from({length:11},(_,i)=>({
      id:i+3,kind:"report",title:"Report "+i+" long title ".repeat(20)})));
    if(query.q==="slow") {delayed=()=>json(data);return;}
    return json(data);
  });
  const click=selector=>page.click(selector);
  const wait=selector=>page.waitForSelector(selector,{visible:true});
  const content=selector=>page.$eval(selector,el=>el.textContent);
  await page.goto("https://arc.test/");
  await wait("#cards nav button");
  await click("#cards nav button");
  await wait(".neighbor");
  assert.equal(await content("#objective"),"Alpha objective");
  assert.equal(await page.$("#record img"),null);
  assert.equal(await content("#record .prose"),"<img src=x>");
  assert.equal(await page.$$eval(".neighbor",els=>els.length),10);
  assert.equal(await page.$$eval("#frontier article",els=>els.length),6);
  assert.match(await content("#usage"),/Synthetic · test units/);
  assert.match(await content("#usage"),/4 s.*2 samples.*Unknown.*missing cpu 3/);
  assert.match(await content("#history"),/passed.*candidate 125.*500 ms CPU.*1.234 s wall/);
  assert.match(await content("#history"),/0 test units/);
  assert.match(await content("#history"),/5 CPU times/);
  assert.equal(await page.$("#history img"),null);
  await click("#history .pager button:last-child");
  assert.match(await content("#history"),/3 test units/);
  await page.select("#history select","performance");
  assert.equal((await page.$$("#history .event")).length,3);
  await click("#history .event");
  await wait("#record a");
  await click("#record > button");
  await wait("#atlas path.conflict.lit");
  await click('#atlas g[data-id="2"]');
  assert.match(await content("#atlas .bar"),/Negative result.*contradicts/);
  await page.$eval('#atlas g[data-id="1"]',el=>el.focus());
  await page.keyboard.press("Enter");
  await wait('#atlas g[data-id="1"][aria-pressed="true"]');
  await click("#record .pager button:last-child");
  assert.match(await content("#record .pager"),/11–20/);
  await click("#record .pager button");
  await click(".neighbor");
  await wait("#record a");
  assert.equal(reads.at(-1).node,"2");
  assert.equal(await page.$eval("#record a",a=>a.pathname+a.search),"/research?campaign=Alpha&artifact=2");
  await click("#record nav button");
  await page.waitForFunction(()=>document.querySelector("#record nav")?.textContent==="Newer connections");
  assert.equal(reads.at(-1).before,"a+b&c");
  assert.equal(reads.at(-1).node,"2");
  await click("#record summary");
  await wait("#record details pre");
  assert.match(await content("#record details"),/kept/);
  await click("#record > button");
  await wait(".neighbor");
  assert.equal(await content("#record h2"),"First theory");
  await click("#older");
  await wait("#newer:enabled");
  assert.equal(reads.at(-1).before,"a+b&c");
  await click("#newer");
  await wait("#older:enabled");
  await page.select("#kind","observation");
  assert.equal(await content("#record h2"),"Negative result");
  await page.select("#phase","paused");
  assert.equal(await page.$$eval("#frontier article",els=>els.length),1);
  await click("#more");
  await page.waitForFunction(()=>document.querySelector("#loaded").textContent.includes("101 loaded"));
  assert.equal(reads.at(-1).frontier_offset,"100");
  assert.equal(await page.$eval("#phase",el=>el.value),"paused");
  assert.equal((await page.$$("#frontier article")).length,2);
  assert.match(await content("#frontier"),/Later trial/);
  assert.equal(await page.$eval("#more",el=>el.hidden),true);
  for(const [i,action] of ["guidance","hypothesis","investigation","prioritize","resume","pause"].entries()) {
    const selector=i<3?"#contribute button:nth-child("+(i+1)+")":
      "#frontier article:nth-child("+(i===5?2:1)+") button:nth-child("+(i===3?2:3)+")";
    await click(selector);
    if(i<3) await page.type("#proposal input[name=title]","New idea");
    if(i===3) {
      await page.click("#proposal input[name=priority]",{clickCount:3});
      await page.keyboard.type("17");
    }
    await page.type("#proposal textarea","Reason");
    await click("#submit");
    if(!i) {
      await page.waitForFunction(()=>document.querySelector("#denied").textContent==="Try again");
      await click("#submit");
    }
    await page.waitForFunction(()=>document.querySelector("#notice").textContent.startsWith("Saved. Snapshot") &&
      !document.querySelector("#input").open);
    const post=posts.at(-1);
    assert.equal(post.action,action);
    assert.equal(post.header,"1");
    assert.equal(post.campaign,"Alpha");
    assert.equal(post.node,i<3?null:i===5?2:1);
    assert.equal(post.body,"Reason");
    if(i===3) assert.equal(post.priority,17);
    assert.ok(post.request);
  }
  assert.deepEqual(posts[0],posts[1]);
  await click('#atlas g[data-id="2"]');
  await page.setViewport({width:375,height:760});
  await page.waitForFunction(()=>document.querySelector("#atlas rect").getBoundingClientRect().width<130);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.match(await content("#atlas .bar"),/Negative result/);
  await click('#atlas g[data-id="2"]');
  await click("#atlas .bar button");
  await wait("#record a");
  assert.equal(reads.at(-1).node,"2");
  await page.type("#lookup input","slow");
  await click("#lookup button");
  await click("#back");
  await click("#cards article:nth-child(2) nav button");
  await wait(".neighbor");
  await delayed();
  await page.waitForNetworkIdle();
  assert.equal(await content("#objective"),"Beta objective");
  assert.match(await content("#usage"),/Tokens/);
  assert.doesNotMatch(await content("#usage"),/test units|synthetic/i);
  assert.match(await content("#history"),/No progress history/);
  await click("#atlas .pager button:last-child");
  assert.equal((await page.$$("#atlas path.lit")).length,5);
  await click('#atlas g[data-id="8"]');
  assert.match(await content("#atlas .bar"),/Report 5.*contradicts/);
  await click("#map summary");
  await click("#map summary");
  await wait('#atlas g[data-id="8"]');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.deepEqual(errors,[]);
});
