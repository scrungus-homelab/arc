package main

import (
	"context"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"strings"
	"testing"
	"time"

	"github.com/alexedwards/scs/v2/memstore"
)

// Use synthetic subjects and a loopback-only TLS server. The browser must
// generate its own Origin headers and enforce cookie scope, redirects and CSP.
func TestBrowserHandoff(t *testing.T) {
	if os.Getenv("ARC_TEST_BROWSER") != "1" {
		t.Skip("requires Node and Playwright")
	}
	a := &router{Config: Config{Admin: "owner", Routes: []Route{{"alice", "one", "http://unused", random(), true}, {"bob", "two", "http://unused", random(), true}, {"owner", "admin", "http://unused", random(), true}}}, isolated: true, githubApp: "demo", store: memstore.New()}
	ts := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/admin" && "https://"+r.Host == a.Origin {
			a.put(w, session{Subject: "admin", CSRF: random(), Until: time.Now().Add(time.Minute)})
			http.Redirect(w, r, adminPage, 303)
			return
		}
		if r.URL.Path == "/start" && "https://"+r.Host == a.Origin {
			dest := a.destination(a.Routes[0])
			a.put(w, session{Subject: "one", Bridge: dest, Until: time.Now().Add(time.Minute)})
			http.Redirect(w, r, dest+"/_arc/begin", 303)
			return
		}
		if r.URL.Path == "/" {
			r.URL.Path = "/_arc/session"
		}
		a.ServeHTTP(w, r)
	}))
	defer ts.Close()
	a.Origin = strings.Replace(ts.URL, "127.0.0.1", "arc.test", 1)
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, "node", "-e", `
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
(async()=>{
 const browser=await chromium.launch({args:["--no-proxy-server","--host-resolver-rules=MAP *.test 127.0.0.1"]});
 try {
 const page=await browser.newPage({ignoreHTTPSErrors:true});
 const root=process.argv[1];
 page.on("console",m=>{if(m.type()==="error")console.error(m.text())});
 await page.goto(root+"/start");
 await page.waitForURL(root.replace("arc.test","alice.arc.test")+"/",{timeout:8000});
 const session=JSON.parse(await page.locator("body").innerText());
 assert.equal(session.id,"alice");
 assert.equal(session.github,true);
 assert.equal(session.admin,false);
 assert.equal(await page.evaluate(()=>document.cookie),"");
 for(const host of ["bob.arc.test","arc.test"]){
   const r=await page.goto(root.replace("arc.test",host)+"/_arc/session");
   assert.equal(r.status(),401);
 }
 await page.goto(root+"/admin")
 await page.getByRole("heading",{name:"Admin",exact:true}).waitFor()
 const popup=page.context().waitForEvent("page")
 await page.getByRole("button",{name:/OPEN WORKSPACE/}).last().click()
 const child=await popup
 await child.waitForURL(root.replace("arc.test","bob.arc.test")+"/",{timeout:8000})
 const delegated=JSON.parse(await child.locator("body").innerText())
 assert.equal(delegated.id,"bob")
 assert.equal(delegated.admin,false)
 assert.equal(await child.evaluate(()=>window.opener===null),true)
 await page.goto(root+"/_arc/session")
 const owner=JSON.parse(await page.locator("body").innerText())
 assert.equal(owner.id,"owner")
 assert.equal(owner.admin,true)
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
`, a.Origin)
	if out, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("%s %v", out, err)
	}
}
