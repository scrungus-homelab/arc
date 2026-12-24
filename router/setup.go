package main

import (
	"io"
	"net/http"
)

func setupPage(w http.ResponseWriter) {
	nonce := random()
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.Header().Set("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; style-src 'nonce-"+nonce+"'")
	io.WriteString(w, `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="15"><title>Workspace setup · ARC</title>
<style nonce="`+nonce+`">
*{box-sizing:border-box}body{margin:0;background:#121416;color:#e7e6df;font:13px/1.55 'IBM Plex Mono',monospace}
header{background:#08090a;border-bottom:1px solid #303336;padding:14px 5vw;color:#a2a6a9}
b{color:#ff5c1a;font-size:16px;letter-spacing:.15em;margin-right:20px}
main{margin:clamp(32px,15vh,180px) auto;width:min(520px,92%);border:1px solid #303336;background:#191b1d}
section{padding:clamp(18px,5vw,32px)}small{color:#f3b94d;letter-spacing:.12em}
small:before{content:"";display:inline-block;background:currentColor;width:7px;height:7px;margin-right:10px}
h1{font:600 clamp(21px,4vw,26px)/1.25 system-ui;margin:16px 0 10px}p{color:#a2a6a9;margin:0}
footer{border-top:1px solid #303336;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:14px;padding:16px clamp(18px,5vw,32px);font-size:12px}
a{padding:7px 13px;color:#08090a;background:#ff5c1a;text-decoration:none;font-weight:bold;border-radius:2px}a:hover{background:#ff814e}
</style></head><body><header><b>ARC</b>Workspace setup</header>
<main><section><small>PROVISIONING</small><h1>Setting up your workspace</h1>
<p>Your dashboard will open automatically when it’s ready. If this takes more than a few minutes, ask your administrator to check your ARC access.</p></section>
<footer><p>Checking every 15 seconds</p><a href="/">Check again</a></footer></main></body></html>`)
}
