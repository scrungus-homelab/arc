package main

import (
	"encoding/json"
	"html/template"
	"log"
	"net/http"
	"sort"
	"strings"
	"time"
)

const adminPage = "/_arc/admin"
const directory = "/_arc/workspaces"
const supportPath = "/_arc/support"

type workspace struct{ ID, Label string }

var picker = template.Must(template.New("picker").Parse(`<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Admin · ARC</title>
<style nonce="{{.Nonce}}">
:root{background:#121416;color:#e7e6df;color-scheme:dark;font:14px/1.5 monospace}
body{margin:0}header{background:#090a0b;border-bottom:1px solid #303336;padding:14px 5vw;display:flex;align-items:center;gap:20px}
b{color:#ff5c1a;font-size:17px}main{max-width:680px;margin:6vh auto;padding:0 5vw}
h1{font:600 30px system-ui;margin:0}h2{margin:32px 0 0;font-size:17px}form div{min-width:0;overflow-wrap:anywhere}p,small{color:#b4b7b8}a{color:#ff783e;margin-left:auto}
form{background:#191b1d;border:1px solid #393d40;padding:18px;margin-top:12px;display:flex;gap:14px;flex-wrap:wrap;align-items:center;justify-content:space-between}
strong,small{display:block}strong{font-size:16px}
button{background:#ff5c1a;color:#090a0b;padding:9px 15px;font:bold 13px monospace;border:0;cursor:pointer}button:hover{background:#ff814e}
</style></head><body><header><b>ARC</b> ADMIN <a href="/">My dashboard</a></header>
<main><h1>Admin</h1><h2>Active workspaces ({{len .Rows}})</h2><p>Open a live deployment in a new tab. Changes affect that user's campaigns and settings. Admin access ends when you sign out of your own workspace.</p>
{{range .Rows}}<form action="/_arc/workspaces/{{.ID}}" method="post" target="_blank" rel="noopener">
<div>{{if .Label}}<strong>{{.Label}}</strong><small>{{.ID}}</small>{{else}}<strong>{{.ID}}</strong>{{end}}</div>
<input type="hidden" name="proof" value="{{$.CSRF}}"><button>OPEN WORKSPACE ↗</button></form>
{{else}}<p>No personal workspaces are ready.</p>{{end}}</main></body></html>`))

// Admin privileges are established only by the verified owner login on the
// trusted origin. A delegated session is never itself a source of authority.
func (a *router) isAdmin(s session) bool {
	if !a.isolated || s.Parent != "" || s.Subject == "" || s.Bridge != "" || s.CSRF == "" || !s.Until.After(time.Now()) {
		return false
	}
	v, epoch := a.binding(s.Subject)
	return v.Ready && v.ID == a.Admin && epoch == s.Epoch
}

func (a *router) workspaces(w http.ResponseWriter, r *http.Request, k string, s session) {
	if !a.isAdmin(s) || r.URL.RawQuery != "" || r.URL.RawPath != "" {
		w.WriteHeader(403)
		return
	}
	a.mu.Lock()
	routes := append([]Route(nil), a.Routes...)
	for _, v := range a.dynamic {
		routes = append(routes, v)
	}
	a.mu.Unlock()
	var rows []workspace
	for _, v := range routes {
		if !v.Ready || v.ID == a.Admin {
			continue
		}
		rows = append(rows, workspace{v.ID, a.labels[v.ID]})
		if r.URL.Path != directory+"/"+v.ID {
			continue
		}
		if r.Header.Get("Origin") != a.Origin || bridgeProof(w, r) != s.CSRF {
			w.WriteHeader(403)
			return
		}
		current, epoch := a.binding(v.Subject)
		if current != v {
			w.WriteHeader(409)
			return
		}
		// Never give the destination the admin cookie, CSRF proof or refresh grant.
		child := session{Subject: v.Subject, Epoch: epoch, Parent: k, CSRF: random(), Until: s.Until}
		b, _ := json.Marshal(child)
		proof := random()
		if a.store.Commit("support:"+proof, b, time.Now().Add(30*time.Second)) != nil {
			w.WriteHeader(503)
			return
		}
		bridgeForm(w, a.destination(v)+supportPath, proof)
		return
	}
	if !directoryIndex(r.URL.Path) || r.Method != "GET" {
		http.NotFound(w, r)
		return
	}
	sort.Slice(rows, func(i, j int) bool { return rows[i].ID < rows[j].ID })
	nonce := random()
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	w.Header().Set("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; style-src 'nonce-"+nonce+"'")
	w.Header().Set("Referrer-Policy", "origin")
	_ = picker.Execute(w, struct {
		Nonce, CSRF string
		Rows        []workspace
	}{nonce, s.CSRF, rows})
}

// Verify the parent on every request, including refresh rotation and logout.
func (a *router) supportParent(k string) (session, int) {
	p := a.get(k, false)
	if !a.isAdmin(p) {
		return session{}, 401
	}
	if !p.VerifyBy.IsZero() && time.Until(p.VerifyBy) < 30*time.Second {
		return a.renewSession(k)
	}
	return p, 200
}

func (a *router) acceptSupport(w http.ResponseWriter, r *http.Request, origin string) {
	proof := bridgeProof(w, r)
	if origin == a.Origin || r.Header.Get("Origin") != a.Origin || proof == "" {
		w.WriteHeader(403)
		return
	}
	s := a.get("support:"+proof, true)
	v, epoch := a.binding(s.Subject)
	if s.Parent == "" || !s.Until.After(time.Now()) || !v.Ready || epoch != s.Epoch || a.destination(v) != origin {
		w.WriteHeader(403)
		return
	}
	if _, status := a.supportParent(s.Parent); status != 200 {
		w.WriteHeader(status)
		return
	}
	a.put(w, s)
	log.Printf("admin workspace opened actor=%s target=%s", a.Admin, v.ID)
	http.Redirect(w, r, "/", 303)
}

func directoryIndex(path string) bool {
	return path == adminPage || path == directory
}

func directoryPath(path string) bool {
	return directoryIndex(path) || strings.HasPrefix(path, directory+"/")
}
