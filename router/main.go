package main

import (
	"context"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"
	"github.com/alexedwards/scs/v2/memstore"
	"github.com/coreos/go-oidc/v3/oidc"
	"golang.org/x/oauth2"
	"io"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"strings"
	"sync"
	"time"
)

const cookie = "__Host-arc"

type Route struct {
	ID, Subject, Target, Secret string
	Ready                       bool
}
type Config struct {
	Origin, Issuer, ClientSecret, Users, Admins, Admin string
	Routes                                             []Route
}
type session struct {
	State, Nonce, Verifier, Subject, CSRF string
	Until                                 time.Time
}
type router struct {
	Config
	provider *oidc.Provider
	oauth    oauth2.Config
	store    *memstore.MemStore
	mu       sync.Mutex
	active   map[string]context.CancelFunc
}

func random() string {
	b := make([]byte, 32)
	rand.Read(b)
	return base64.RawURLEncoding.EncodeToString(b)
}
func newRouter(ctx context.Context, c Config) (*router, error) {
	p, e := oidc.NewProvider(ctx, c.Issuer)
	if e != nil {
		return nil, e
	}
	return &router{Config: c, provider: p, oauth: oauth2.Config{ClientID: "arc", ClientSecret: c.ClientSecret, Endpoint: p.Endpoint(), Scopes: []string{"openid"}, RedirectURL: c.Origin + "/_arc/callback"}, store: memstore.New(), active: map[string]context.CancelFunc{}}, nil
}
func (a *router) put(w http.ResponseWriter, s session) {
	k := random()
	b, _ := json.Marshal(s)
	a.store.Commit(k, b, s.Until)
	http.SetCookie(w, &http.Cookie{Name: cookie, Value: k, Secure: true, HttpOnly: true, SameSite: http.SameSiteLaxMode, Path: "/", Expires: s.Until})
}
func (a *router) get(k string, consume bool) (s session) {
	a.mu.Lock()
	defer a.mu.Unlock()
	b, ok, _ := a.store.Find(k)
	if consume {
		a.store.Delete(k)
		for key, cancel := range a.active {
			if strings.HasPrefix(key, k+".") {
				cancel()
				delete(a.active, key)
			}
		}
	}
	if ok {
		json.Unmarshal(b, &s)
	}
	return
}
func (a *router) callback(w http.ResponseWriter, r *http.Request, s session) {
	q := r.URL.Query()
	deny := func() { http.Error(w, "Sign-in denied", 403) }
	if s.State == "" || len(q["state"]) != 1 || q.Get("state") != s.State || len(q["code"]) != 1 || q.Get("code") == "" || q.Has("error") || (q.Has("iss") && q.Get("iss") != a.Issuer) {
		deny()
		return
	}
	ctx, cancel := context.WithTimeout(r.Context(), 12*time.Second)
	defer cancel()
	t, e := a.oauth.Exchange(ctx, q.Get("code"), oauth2.VerifierOption(s.Verifier))
	if e != nil || t.Expiry.IsZero() {
		deny()
		return
	}
	raw, _ := t.Extra("id_token").(string)
	id, e := a.provider.Verifier(&oidc.Config{ClientID: "arc"}).Verify(ctx, raw)
	if e != nil || id.Subject == "" || id.Nonce != s.Nonce || len(id.Audience) != 1 {
		deny()
		return
	}
	var claims struct {
		Access     []string `json:"lab_access"`
		Authorized string   `json:"azp"`
	}
	if id.Claims(&claims) != nil || claims.Authorized != "" && claims.Authorized != "arc" {
		deny()
		return
	}
	user, admin := false, false
	for _, g := range claims.Access {
		user = user || g == a.Users
		admin = admin || g == a.Admins
	}
	route := a.lookup(id.Subject)
	if !user || admin != (route.ID == a.Admin) {
		log.Print("ARC entitlement mismatch")
		deny()
		return
	}
	until := time.Now().Add(5 * time.Minute)
	for _, d := range []time.Time{id.Expiry, t.Expiry} {
		if d.Before(until) {
			until = d
		}
	}
	if !until.After(time.Now()) {
		deny()
		return
	}
	if route.ID == "" {
		ref := random()
		f, e := os.OpenFile("/enrollment/pending", os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0600)
		if e == nil {
			json.NewEncoder(f).Encode([]string{ref, a.Issuer, id.Subject})
			f.Close()
			w.Header().Set("X-ARC-Reference", ref)
		}
	}
	a.put(w, session{Subject: id.Subject, CSRF: random(), Until: until})
	http.Redirect(w, r, "/", 303)
}
func (a *router) lookup(sub string) Route {
	for _, v := range a.Routes {
		if v.Subject == sub {
			return v
		}
	}
	return Route{}
}
func private(h http.Header) {
	h.Set("Cache-Control", "private, no-store")
	h.Set("Content-Security-Policy", "worker-src 'none'; frame-ancestors 'none'")
	h.Set("Referrer-Policy", "no-referrer")
}
func (a *router) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	private(w.Header())
	path := r.URL.Path
	if "https://"+r.Host != a.Origin || r.URL.IsAbs() || strings.HasPrefix(path, "//") || strings.Contains(path, "..") || r.Header.Get("Sec-Fetch-Dest") == "serviceworker" {
		w.WriteHeader(400)
		return
	}
	k := ""
	if c, e := r.Cookie(cookie); e == nil {
		k = c.Value
	}
	if r.Method == "GET" {
		switch path {
		case "/_arc/login":
			a.get(k, true)
			s := session{State: random(), Nonce: random(), Verifier: oauth2.GenerateVerifier(), Until: time.Now().Add(5 * time.Minute)}
			a.put(w, s)
			http.Redirect(w, r, a.oauth.AuthCodeURL(s.State, oidc.Nonce(s.Nonce), oauth2.S256ChallengeOption(s.Verifier)), 302)
			return
		case "/_arc/callback":
			a.callback(w, r, a.get(k, true))
			return
		}
	}
	info := path == "/_arc/session" && r.Method == "GET"
	logout := path == "/_arc/logout" && r.Method == "POST"
	if strings.HasPrefix(path, "/_arc") && !info && !logout || path == "/health" || path == "/ready" {
		http.NotFound(w, r)
		return
	}
	s := a.get(k, false)
	html := r.Method == "GET" && strings.Contains(r.Header.Get("Accept"), "text/html")
	if s.Subject == "" {
		if html && !info {
			http.Redirect(w, r, "/_arc/login", 302)
		} else {
			w.WriteHeader(401)
		}
		return
	}
	if supplied := r.Header.Get("X-ARC-CSRF"); supplied != "" && supplied != s.CSRF {
		w.WriteHeader(403)
		return
	}
	if r.Method != "GET" && r.Method != "HEAD" {
		if r.Method != "POST" || len(r.Header.Values("Origin")) != 1 || r.Header.Get("Origin") != a.Origin || len(r.Header.Values("X-ARC-CSRF")) != 1 || r.Header.Get("X-ARC-CSRF") != s.CSRF {
			w.WriteHeader(403)
			return
		}
	}
	if logout {
		a.get(k, true)
		http.SetCookie(w, &http.Cookie{Name: cookie, Secure: true, HttpOnly: true, Path: "/", MaxAge: -1, SameSite: http.SameSiteLaxMode})
		w.Header().Set("Clear-Site-Data", `"cache", "storage", "cookies"`)
		w.WriteHeader(204)
		return
	}
	v := a.lookup(s.Subject)
	if !v.Ready {
		status := 409
		if html {
			status = 200
		}
		http.Error(w, "Deployment pending", status)
		return
	}
	if info {
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(map[string]any{"id": v.ID, "csrf": s.CSRF, "expires": s.Until})
		return
	}
	ctx, cancel := context.WithDeadline(r.Context(), s.Until)
	defer cancel()
	key := k + "." + random()
	a.mu.Lock()
	_, valid, _ := a.store.Find(k)
	if valid {
		a.active[key] = cancel
	}
	a.mu.Unlock()
	if !valid {
		w.WriteHeader(401)
		return
	}
	defer func() { a.mu.Lock(); delete(a.active, key); a.mu.Unlock() }()
	target, _ := url.Parse(v.Target)
	proxy := httputil.ReverseProxy{ErrorLog: log.New(io.Discard, "", 0),
		Rewrite: func(p *httputil.ProxyRequest) {
			p.SetURL(target)
			p.Out.Host = r.Host
			p.Out.Header = http.Header{}
			for _, name := range []string{"Accept", "Content-Type", "Origin", "X-ARC-Control", "Range"} {
				for _, value := range r.Header.Values(name) {
					p.Out.Header.Add(name, value)
				}
			}
			p.Out.Header.Set("X-ARC-Upstream", v.Secret)
		},
		ModifyResponse: func(res *http.Response) error {
			for _, name := range []string{"Set-Cookie", "Clear-Site-Data", "Service-Worker-Allowed", "Refresh", "Cache-Control", "Content-Security-Policy", "Referrer-Policy"} {
				res.Header.Del(name)
			}
			if loc := res.Header.Get("Location"); loc != "" && (!strings.HasPrefix(loc, "/") || strings.HasPrefix(loc, "//") || strings.Contains(loc, "\\")) {
				return http.ErrNotSupported
			}
			return nil
		},
		ErrorHandler: func(w http.ResponseWriter, r *http.Request, e error) { http.Error(w, "Deployment unavailable", 503) }}
	proxy.ServeHTTP(w, r.WithContext(ctx))
}
func main() {
	var c Config
	f, e := os.Open("/config/router.json")
	if e != nil {
		log.Fatal("missing configuration")
	}
	d := json.NewDecoder(f)
	d.DisallowUnknownFields()
	if d.Decode(&c) != nil || d.Decode(&struct{}{}) != io.EOF || !valid(c) {
		log.Fatal("invalid configuration")
	}
	pem, _ := os.ReadFile("/config/ca.pem")
	pool := x509.NewCertPool()
	if !pool.AppendCertsFromPEM(pem) {
		log.Fatal("missing CA")
	}
	client := &http.Client{Timeout: 12 * time.Second, Transport: &http.Transport{TLSClientConfig: &tls.Config{RootCAs: pool}}, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	http.DefaultClient = client
	a, e := newRouter(oidc.ClientContext(context.Background(), client), c)
	if e != nil {
		log.Fatal("discovery failed")
	}
	srv := http.Server{Addr: ":8080", Handler: a, ReadHeaderTimeout: 5 * time.Second, IdleTimeout: time.Minute, ErrorLog: log.New(io.Discard, "", 0)}
	log.Fatal(srv.ListenAndServe())
}
