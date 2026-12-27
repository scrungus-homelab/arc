// After npm ci and npm run build in frontend, install Playwright Chromium and run
// node --test tests/research-ui.cjs from the repository root.
// Intercept every request. No server, database, or credentials required.
const {test}=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const frontend=path.resolve(__dirname,"../frontend");
const {chromium}=require("node:module").createRequire(path.join(frontend,"package.json"))("playwright");

const campaign=name=>({name,mode:"fixture",desired:"paused",activity:"idle",revision:3,config:{objective:name,model:"fixture",turns:1},
  repository:"synthetic",package:"",blockers:[],budget:10,spent:1,ceiling:null});
const receipt="a".repeat(64);
const nodes=[
  {id:1,title:"First theory",kind:"hypothesis",confidence:"speculation",body:"<img src=x>",status:"open"},
  {id:2,title:"Negative result",kind:"evaluation",confidence:"measured",body:'{"incumbent":1416,"candidate":125}',evidence:[receipt],
    invocations:[{role:'worker',requested_model:'astra',effort:'low',state:'finished',updated:1,cpu_ns:300000000,wall_ms:500,tokens:9,input_tokens:8,output_tokens:1,telemetry:{weekly_before:{used:21},weekly_after:{used:22},weekly_points:1}}],metadata:{report:"kept"},operation:"op-2"},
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
  const browser=await chromium.launch();
  t.after(()=>browser.close());
  const page=await browser.newPage();
  page.setDefaultTimeout(4000);
  const errors=[], posts=[], reads=[], controls=[], reviews=[];
  page.on("pageerror",error=>errors.push(error.message));
  let release, deny=true;
  const delayed=new Promise(resolve=>{release=resolve;});
  await page.route("**/*",async route=>{
    const r=route.request();
    const {pathname,searchParams}=new URL(r.url());
    const json=(value,status=200)=>route.fulfill({status,contentType:"application/json",body:JSON.stringify(value)});
    const types={".js":"application/javascript",".css":"text/css",".woff2":"font/woff2",".woff":"font/woff"};
    const mime=pathname==="/"?"text/html":types[path.extname(pathname)];
    if(mime && (pathname==="/" || /^\/assets\/[\w.-]+$/.test(pathname))) return route.fulfill({contentType:mime,
      headers:{"Content-Security-Policy":"default-src 'self'; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"},
      body:fs.readFileSync(path.join(frontend,"dist",pathname==="/"?"index.html":pathname))});
    if(pathname==="/topology") return json({version:1,campaign:searchParams.get("campaign"),nodes:[],edges:[]});
    if(pathname==="/api" && r.method()==="POST") {
      controls.push({header:r.headers()["x-arc-control"],...JSON.parse(r.postData())});
      if(controls.length===1) return json({error:"Retry control"},409);
      return json({});
    }
    if(pathname==="/api") return json({framework:"test",subscription:"offline",campaigns:["Alpha","Beta"].map(campaign),work:[],audit:[],fixtures:true});
    if(pathname!=="/research") return route.abort();
    if(r.method()==="POST") {
      if(JSON.parse(r.postData()).action.startsWith("knowledge.")){
        reviews.push(JSON.parse(r.postData()));
        return json({id:42});
      }
      posts.push({header:r.headers()["x-arc-control"],...JSON.parse(r.postData())});
      if(deny) {deny=false;return json({error:"Try again"},409);}
      return json({});
    }
    const query=Object.fromEntries(searchParams);
    if(query.tool?.startsWith("data.")) {
      const product={name:"build_times",input:{name:"measurements",version:3},report:2,version:7,schema_version:1,row_count:2,
        published:"2026-01-01T12:00:00Z",columns:[{name:"target"},{name:"elapsed",unit:"ms"}]};
      if(query.name==="archive") Object.assign(product,{name:"archive",snapshot:{bytes:300},digest:"a".repeat(64),input:null,report:null});
      if(query.tool==="data.list") return json({items:[product,{...product,name:"archive"}]});
      if(query.tool==="data.versions") return json({items:[product]});
      if(query.tool==="data.status")return json({refresh:{schedule:"daily",runnable:true,state:"invalid output"}});
      if(query.tool==="data.describe") return json({product});
      if(query.tool==="data.read" && query.version==="7") return json(query.cursor==="more"
        ? {rows:[{target:"large",elapsed:200}]} : {rows:[{target:"<img src=x>",elapsed:0}],next_cursor:"more"});
      return json({},400);
    }
    if(query.tool) {
      const d={id:42,revision:3,type:"result",author:"worker",subject:"Input ordering",claim:"<img src=x>",conditions:"Ordered only",
        group:"current",status:"validated",dependencies:{},evidence_ids:[2],history:[],base:"a".repeat(40)};
      if(query.tool==="knowledge.read")return json({record:d});
      if(query.tool==="knowledge.search")return json({items:[d]});
      return json({items:[{id:11,source:2,step:1,summary:"Ordered and shuffled",event:"input_order",created:"today"}]})
    }
    reads.push(query);
    const data={profiles:[{role:'worker',model:'astra',effort:'low',tasks:2,attempts:3,failed:1,finished:2,unresolved:0,tokens:900,passed:1,evaluated:1,samples:2,points:0}],objective:query.campaign+" objective",usage:{
      tokens:10,budget:20,synthetic:query.campaign==="Alpha",cpu_ns:4000000000,wall_ms:null,cpu_samples:2,missing_cpu:3},
      growth:query.campaign==="Alpha"?growth:undefined,summary:"Summary",
      nodes:query.before?[nodes[1]]:nodes,edges,
      frontier:query.frontier_offset?[frontier[0],{id:101,status:"paused",title:"Later trial"}]:frontier,
      frontier_next:query.frontier_offset?null:100,next:query.before?null:"a+b&c"};
    if(query.campaign==="Beta") data.nodes=nodes.concat(Array.from({length:11},(_,i)=>({
      id:i+3,kind:"report",title:"Report "+i+" long title ".repeat(20)})));
    if(query.q==="slow") {release(()=>json(data));return;}
    return json(data);
  });
  const click=selector=>page.locator(selector).first().click();
  const wait=selector=>page.locator(selector).first().waitFor({state:"visible"});
  const content=selector=>page.$eval(selector,el=>el.textContent);
  await page.goto("https://arc.test/");
  await wait("[data-research]");
  await click(".meter");
  await page.fill('#controls input[name=budget]',"20");
  const confirmations=[];
  page.on("dialog",async dialog=>{
    confirmations.push(dialog.message());
    await dialog.dismiss();
  });
  await click("#confirm");
  await page.locator("#error").filter({hasText:"Retry control"}).waitFor();
  await click("#confirm");
  await page.locator("#editor").waitFor({state:"hidden"});
  assert.deepEqual(confirmations,[]);
  assert.ok(controls[0].request);
  assert.deepEqual(controls,Array(2).fill({header:"1",action:"budget",name:"Alpha",
    budget:20,request:controls[0].request,revision:3}));
  await page.getByText("More",{exact:true}).click();
  await page.getByRole("button",{name:"Stop permanently",exact:true}).click();
  await page.keyboard.press("Escape");
  assert.equal(controls.length,2);
  await click("#add");
  await page.fill("#controls input[name=name]","synthetic");
  await page.fill("#controls input[name=repository]","example/synthetic");
  await page.fill("#controls textarea[name=objective]","Try a measurement");
  await click("#confirm");
  await page.locator("#editor").waitFor({state:"hidden"});
  assert.equal(controls.length,3);
  assert.equal(controls[2].action,"create");
  assert.equal(controls[2].mode,"fixture");
  assert.equal(controls[2].budget,0);
  assert.equal(controls[2].name,"synthetic");
  assert.equal(controls[2].turns,undefined);
  await click("[data-research]");
  await page.getByRole("heading",{name:"Campaign knowledge"}).waitFor();
  await page.waitForFunction(()=>document.querySelector("#objective").textContent==="Alpha objective");
  assert.equal(await page.locator("#activity").isVisible(),false);
  await click("[data-tab=products]");
  await page.getByRole("button",{name:"build_times"}).click();
  await wait("#products td");
  assert.equal(await content("#products td"),"<img src=x>");
  assert.equal(await page.$("#products img"),null);
  assert.match(await content("#products"),/Daily refresh .*invalid output/);
  assert.match(await content("#products"),/measurements .*v3/);
  await page.getByRole("button",{name:"Next rows"}).click();
  await wait("#products td");
  assert.equal(await content("#products td"),"large");
  await page.getByRole("button",{name:"Version history"}).click();
  await page.getByRole("button",{name:"Version 7"}).click();
  await wait("#products td");
  await page.getByRole("button",{name:"All products"}).click();
  await page.getByRole("button",{name:"archive",exact:true}).click();
  await wait("#products td");
  assert.match(await content("#products"),/External snapshot .*aaaaaaaaaaaa/);
  assert.doesNotMatch(await content("#products"),/Source report/);
  await click("[data-tab=findings]");
  await click("#claims summary");
  await wait("#claimDetail .hub");
  assert.equal(await content("#claimDetail .hub"),"K42");
  assert.equal(await page.$("#claimDetail img"),null);
  await click("#claimDetail .claimEdge");
  await page.locator("#record h2").filter({hasText:"Negative result"}).waitFor();
  assert.equal(reads.at(-1).node,"2");
  await click("#record > button");
  await page.locator("#record h2").filter({hasText:"First theory"}).waitFor();
  await click('[data-tab=findings]');
  await page.getByRole("button",{name:"Challenge",exact:true}).click();
  await page.getByRole("button",{name:"Request review"}).click();
  await wait("#claimDetail .hub");
  assert.ok(!("reason" in reviews[0].args));
  assert.equal(reviews[0].campaign,"Alpha");
  assert.equal(reviews[0].action,"knowledge.challenge");
  assert.equal(reviews[0].args.expected_revision,3);
  await click("#claims summary");
  await click('[data-tab=activity]');
  await click("#growth summary");
  await click("#map summary");
  await click("#observations summary");
  await wait("#events button");
  assert.match(await content("#events"),/Ordered and shuffled/);
  await click("#observations summary");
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
  await page.selectOption("#history select","performance");
  assert.equal((await page.$$("#history .event")).length,3);
  await click("#history .event");
  await wait("#record a");
  assert.match(await content("#record .invocation"),/astra.*low.*8 in.*1 out.*300 ms CPU.*21% → 22%.*1 pp/);
  assert.deepEqual((await page.locator("#record table tbody td").allTextContents()).slice(-3),["1416","125","-1291"]);
  await click("#record > button");
  await page.locator("#record h2").filter({hasText:"First theory"}).waitFor();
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
  assert.match(await content("#record details"),/incumbent/);
  await page.getByText("Metadata & artifacts",{exact:true}).click();
  await wait("#record details:last-of-type pre");
  assert.match(await content("#record details:last-of-type"),/kept/);
  await click("#record > button");
  await page.locator("#record h2").filter({hasText:"First theory"}).waitFor();
  await wait(".neighbor");
  assert.equal(await content("#record h2"),"First theory");
  await click("#older");
  await wait("#newer:enabled");
  assert.equal(reads.at(-1).before,"a+b&c");
  await click("#newer");
  await wait("#older:enabled");
  await page.selectOption("#kind","evaluation");
  assert.equal(await content("#record h2"),"Negative result");
  await click('[data-tab=investigations]');
  await page.selectOption("#phase","paused");
  assert.equal(await page.$$eval("#frontier article",els=>els.length),1);
  await click("#more");
  await page.waitForFunction(()=>document.querySelector("#loaded").textContent.includes("101 loaded"));
  assert.equal(reads.at(-1).frontier_offset,"100");
  assert.equal(await page.$eval("#phase",el=>el.value),"paused");
  assert.equal((await page.$$("#frontier article")).length,2);
  assert.match(await content("#frontier"),/Later trial/);
  assert.equal(await page.$eval("#more",el=>el.hidden),true);
  for(const [i,action] of ["guidance","hypothesis","investigation","prioritize","resume","pause"].entries()) {
    if(i<2){
      await click("#back");
      await click(".campaign-footer summary");
    }
    const selector=i<2?".campaign-footer details button:nth-child("+(i+1)+")":i===2?"#contribute":
      "#frontier article:nth-child("+(i===5?2:1)+") button:nth-child("+(i===3?2:3)+")";
    await click(selector);
    if(i<3) await page.fill("#proposal input[name=title]","New idea");
    if(i===3) {
      await page.click("#proposal input[name=priority]",{clickCount:3});
      await page.keyboard.type("17");
    }
    if(i<3) await page.fill("#proposal textarea","Details");
    await click("#submit");
    if(!i) {
      await page.waitForFunction(()=>document.querySelector("#denied").textContent==="Try again");
      await click("#submit");
    }
    if(i<2){
      await page.locator("#input").waitFor({state:"hidden"});
      await click("[data-research]");
      await click('[data-tab=investigations]');
      await wait("#frontier article")
    }else await page.waitForFunction(()=>document.querySelector("#notice").textContent.startsWith("Saved. Snapshot") &&
      !document.querySelector("#input").open);
    const post=posts.at(-1);
    assert.equal(post.action,action);
    assert.equal(post.header,"1");
    assert.equal(post.campaign,"Alpha");
    assert.equal(post.node,i<3?null:i===5?2:1);
    assert.equal(post.body,i<3?"Details":undefined);
    if(i===3) assert.equal(post.priority,17);
    assert.ok(post.request);
  }
  assert.deepEqual(posts[0],posts[1]);
  await click('[data-tab=activity]');
  if(!await page.$eval('#map',el=>el.open))await click("#map summary");
  await click('#atlas g[data-id="2"]');
  await page.setViewportSize({width:375,height:760});
  await page.waitForFunction(()=>document.querySelector("#atlas rect").getBoundingClientRect().width<130);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.match(await content("#atlas .bar"),/Negative result/);
  await click('#atlas g[data-id="2"]');
  await click("#atlas .bar button");
  await wait("#record a");
  assert.equal(reads.at(-1).node,"2");
  await page.fill("#lookup input","slow");
  await click("#lookup button");
  const sendDelayed=await delayed;
  await click("#back");
  await page.selectOption('.switch-campaign select','Beta');
  await click("[data-research]");
  await click('[data-tab=activity]');
  if(!await page.$eval('#growth',el=>el.open))await click("#growth summary");
  if(!await page.$eval('#map',el=>el.open))await click("#map summary");
  await wait(".neighbor");
  await sendDelayed();
  await page.waitForLoadState("networkidle");
  assert.equal(await content("#objective"),"Beta objective");
  assert.match(await content("#usage"),/Tokens/);
  assert.doesNotMatch(await content("#usage"),/test units|synthetic/i);
  assert.match(await content("#history"),/No progress history/);
  await click(".modelAnalytics summary");
  assert.match(await content(".modelAnalytics thead"),/worker · low.*astra/);
  assert.ok(await page.locator(".modelAnalytics .scroll").evaluate(el=>el.scrollWidth<=el.clientWidth));
  assert.deepEqual(await page.locator(".modelAnalytics tbody td").allTextContents(),["2","3","2 / 1 / 0","1.5","900","450","1 / 1","900","—","0","2 / 3","—"]);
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
