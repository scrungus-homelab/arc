package main

import (
	"encoding/json"
	"html/template"
	"net/http"
	"strings"
	"time"
)

// The owner and all OIDC traffic stay on the trusted entry point.
// A browser must possess both host-only cookies to finish the transfer.
func (a *router) destination(v Route) string {
	if !a.isolated || v.ID == "" || v.ID == a.Admin {
		return a.Origin
	}
	return "https://" + v.ID + "." + strings.TrimPrefix(a.Origin, "https://")
}
func (a *router) personal(origin string) bool {
	if !a.isolated || origin == a.Origin {
		return false
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	for _, r := range a.dynamic {
		if r.Ready && a.destination(r) == origin {
			return true
		}
	}
	for _, r := range a.Routes {
		if r.Ready && a.destination(r) == origin {
			return true
		}
	}
	return false
}

var transferForm = template.Must(template.New("bridge").Parse(`<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#121416"><title>Opening ARC</title>
<style nonce="{{.Nonce}}">
html{background:#121416;color:#e7e6df;color-scheme:dark}
body{margin:0;min-height:100dvh;display:grid;place-items:center;font:13px monospace}
form{text-align:center}
[role=status]{margin:auto;width:22px;height:22px;border:2px solid #303336;border-top-color:#ff5c1a;border-radius:50%;animation:spin .85s linear infinite;animation-delay:.2s}
@keyframes spin{to{transform:rotate(360deg)}}
@media(prefers-reduced-motion:reduce){[role=status]{animation:none}}
button{margin-top:24px;padding:10px 16px;color:#e7e6df;background:#191b1d;border:1px solid #505458;font:inherit;cursor:pointer}
</style></head><body>
<form action="{{.To}}" method="post"><input type="hidden" name="proof" value="{{.Proof}}">
<div role="status" aria-label="Opening ARC"></div>
<button hidden>Continue to ARC</button><noscript><button>Continue to ARC</button></noscript></form>
<script nonce="{{.Nonce}}">setTimeout(()=>document.querySelector('button').hidden=false,6000);document.forms[0].submit()</script>
</body></html>`))

func bridgeForm(w http.ResponseWriter, to, proof string) {
	nonce := random()
	// A no-referrer form POST can send Origin: null. Send only the origin.
	w.Header().Set("Referrer-Policy", "origin")
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.Header().Set("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action "+strings.Split(to, "/_arc/")[0]+"; style-src 'nonce-"+nonce+"'; script-src 'nonce-"+nonce+"'")
	_ = transferForm.Execute(w, struct{ To, Proof, Nonce string }{to, proof, nonce})
}
func bridgeProof(w http.ResponseWriter, r *http.Request) string {
	if r.Method != "POST" || len(r.Header.Values("Origin")) != 1 || r.Header.Get("Content-Type") != "application/x-www-form-urlencoded" || r.URL.RawQuery != "" {
		return ""
	}
	r.Body = http.MaxBytesReader(w, r.Body, 256)
	if r.ParseForm() != nil || len(r.PostForm) != 1 || len(r.PostForm["proof"]) != 1 {
		return ""
	}
	s := r.PostForm.Get("proof")
	if len(s) != 43 {
		return ""
	}
	return s
}

const pendingCookie = "__Host-arc-transfer"

func (a *router) bridge(w http.ResponseWriter, r *http.Request, k, origin string) {
	deny := func() { w.WriteHeader(http.StatusForbidden) }
	path := r.URL.Path
	if path == "/_arc/begin" && r.Method == "GET" && a.personal(origin) {
		// Opening another tab must not overwrite a live workspace session
		// with an unauthenticated, intermediate handoff.
		nonce := random()
		pending := random()
		until := time.Now().Add(time.Minute)
		b, _ := json.Marshal(session{Nonce: nonce, Bridge: origin, Until: until})
		if a.store.Commit("pending:"+pending, b, until) != nil {
			deny()
			return
		}
		http.SetCookie(w, &http.Cookie{Name: pendingCookie, Value: pending, Secure: true, HttpOnly: true, SameSite: http.SameSiteLaxMode, Path: "/", Expires: until})
		bridgeForm(w, a.Origin+"/_arc/issue", nonce)
		return
	}
	proof := bridgeProof(w, r)
	if proof == "" {
		deny()
		return
	}
	from := r.Header.Get("Origin")
	if path == "/_arc/issue" && origin == a.Origin && a.personal(from) {
		s := a.get(k, false)
		if s.Bridge != from || s.Subject == "" || a.destination(a.lookup(s.Subject)) != from {
			deny()
			return
		}
		s = a.get(k, true)
		if s.Subject == "" || s.Bridge != from {
			deny()
			return
		}
		s.Nonce = proof
		token := random()
		b, _ := json.Marshal(s)
		expiry := time.Now().Add(30 * time.Second)
		if s.Until.Before(expiry) {
			expiry = s.Until
		}
		if a.store.Commit("handoff:"+token, b, expiry) != nil {
			deny()
			return
		}
		bridgeForm(w, from+"/_arc/accept", token)
		return
	}
	if path == "/_arc/accept" && from == a.Origin && a.personal(origin) {
		c, err := r.Cookie(pendingCookie)
		if err != nil {
			deny()
			return
		}
		pending := a.get("pending:"+c.Value, true)
		s := a.get("handoff:"+proof, true)
		v, epoch := a.binding(s.Subject)
		if epoch != s.Epoch || pending.Bridge != origin || pending.Subject != "" || pending.Nonce == "" || pending.Nonce != s.Nonce || s.Bridge != origin || !v.Ready || a.destination(v) != origin || !s.Until.After(time.Now()) {
			deny()
			return
		}
		s.Nonce, s.Bridge = "", ""
		a.get(k, true)
		a.put(w, s)
		http.SetCookie(w, &http.Cookie{Name: pendingCookie, Secure: true, HttpOnly: true, Path: "/", MaxAge: -1, SameSite: http.SameSiteLaxMode})
		http.Redirect(w, r, "/", 303)
		return
	}
	deny()
}
