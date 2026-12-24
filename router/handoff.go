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

var transferForm = template.Must(template.New("bridge").Parse(`<!doctype html><meta charset="utf-8"><title>Opening ARC</title><form action="{{.To}}" method="post"><input type="hidden" name="proof" value="{{.Proof}}"><button>Continue to ARC</button></form><script nonce="{{.Nonce}}">document.forms[0].submit()</script>`))

func bridgeForm(w http.ResponseWriter, to, proof string) {
	nonce := random()
	// A no-referrer form POST can send Origin: null. Send only the origin.
	w.Header().Set("Referrer-Policy", "origin")
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.Header().Set("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action "+strings.Split(to, "/_arc/")[0]+"; script-src 'nonce-"+nonce+"'")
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
func (a *router) bridge(w http.ResponseWriter, r *http.Request, k, origin string) {
	deny := func() { w.WriteHeader(http.StatusForbidden) }
	path := r.URL.Path
	if path == "/_arc/begin" && r.Method == "GET" && a.personal(origin) {
		a.get(k, true)
		nonce := random()
		a.put(w, session{Nonce: nonce, Bridge: origin, Until: time.Now().Add(time.Minute)})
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
		pending := a.get(k, true)
		s := a.get("handoff:"+proof, true)
		v, epoch := a.binding(s.Subject)
		if epoch != s.Epoch || pending.Bridge != origin || pending.Subject != "" || pending.Nonce == "" || pending.Nonce != s.Nonce || s.Bridge != origin || !v.Ready || a.destination(v) != origin || !s.Until.After(time.Now()) {
			deny()
			return
		}
		s.Nonce, s.Bridge = "", ""
		a.put(w, s)
		http.Redirect(w, r, "/", 303)
		return
	}
	deny()
}
