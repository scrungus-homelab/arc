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
	"regexp"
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
	Parent                                           string
	Picker                                           bool
	Refresh                                          string
	VerifyBy                                         time.Time
	LoginNonce                                       string
	Epoch                                            string
	Bridge                                           string
	State, Nonce, Verifier, Subject, CSRF, Reference string
	Until                                            time.Time
}

var upstreamTransport = &http.Transport{ResponseHeaderTimeout: 15 * time.Second, DisableCompression: true, IdleConnTimeout: time.Minute}

type router struct {
	labels          map[string]string
	sessions        *sessionFile
	renew           [64]sync.Mutex
	dynamic         map[string]Route
	epochs, streams map[string]string
	last            int64
	isolated        bool
	githubApp       string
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
	endpoint := p.Endpoint()
	endpoint.AuthStyle = oauth2.AuthStyleInHeader
	if strings.HasPrefix(c.Issuer, "https://") {
		var metadata struct {
			Keys string `json:"jwks_uri"`
		}
		if p.Claims(&metadata) != nil {
			return nil, http.ErrNotSupported
		}
		for _, u := range []string{metadata.Keys, endpoint.AuthURL, endpoint.TokenURL} {
			if !strings.HasPrefix(u, "https://") {
				return nil, http.ErrNotSupported
			}
		}
	}
	return &router{
		Config: c, provider: p, store: memstore.New(), active: map[string]context.CancelFunc{},
		oauth: oauth2.Config{ClientID: "arc", ClientSecret: c.ClientSecret, Endpoint: endpoint,
			Scopes: []string{"openid"}, RedirectURL: c.Origin + "/_arc/callback"},
	}, nil
}
func (a *router) put(w http.ResponseWriter, s session) {
	k := random()
	a.mu.Lock()
	err := a.commitLocked(k, s)
	a.mu.Unlock()
	if err != nil {
		panic(http.ErrAbortHandler)
	}
	http.SetCookie(w, &http.Cookie{Name: cookie, Value: k, Secure: true, HttpOnly: true, SameSite: http.SameSiteLaxMode, Path: "/", Expires: s.Until})
}
func (a *router) get(k string, consume bool) (s session) {
	a.mu.Lock()
	defer a.mu.Unlock()
	b, ok, _ := a.store.Find(k)
	if consume {
		if f := a.sessions; f != nil {
			if entry, exists := f.grants[k]; exists {
				delete(f.grants, k)
				if err := f.save(); err != nil {
					f.grants[k] = entry
					panic(http.ErrAbortHandler)
				}
			}
		}
		a.store.Delete(k)
		for key, cancel := range a.active {
			if strings.HasPrefix(key, k+".") || strings.Contains(key, "."+k+".") {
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
	q, err := url.ParseQuery(r.URL.RawQuery)
	deny := func() { http.Error(w, "Sign-in denied", 403) }
	if err != nil || s.State == "" || len(q["state"]) != 1 || q.Get("state") != s.State || len(q["code"]) != 1 || q.Get("code") == "" || q.Has("error") || (q.Has("iss") && (len(q["iss"]) != 1 || q.Get("iss") != a.Issuer)) {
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
	id, route, epoch, until, valid := a.verify(ctx, t, s.Nonce, "")
	if !valid {
		deny()
		return
	}
	ref := ""
	if route.ID == "" {
		ref = random()
		f, e := os.OpenFile("/enrollment/pending", os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0600)
		if e == nil {
			e = json.NewEncoder(f).Encode([]string{ref, a.Issuer, id.Subject})
			f.Close()
		}
		if e != nil {
			log.Print("Enrollment reference unavailable")
			ref = ""
		}
	}
	next := session{Epoch: epoch, Subject: id.Subject, Reference: ref, CSRF: random(), Until: until}
	if t.RefreshToken != "" && route.Ready {
		next.Refresh, next.VerifyBy, next.LoginNonce = t.RefreshToken, until, s.Nonce
		next.Until = time.Now().Add(time.Hour)
	}
	if dest := a.destination(route); dest != a.Origin && route.Ready {
		next.Bridge = dest
		a.put(w, next)
		http.Redirect(w, r, dest+"/_arc/begin", 303)
		return
	}
	a.put(w, next)
	if s.Picker && a.isAdmin(next) {
		http.Redirect(w, r, adminPage, 303)
		return
	}
	http.Redirect(w, r, "/", 303)
}
func (a *router) lookup(sub string) Route {
	r, _ := a.binding(sub)
	return r
}
func private(h http.Header) {
	h.Set("Cache-Control", "private, no-store")
	h.Set("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; worker-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
	h.Set("Referrer-Policy", "no-referrer")
}

var personalLabel = regexp.MustCompile("^u[a-f0-9]{19}$")

func (a *router) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	private(w.Header())
	path := r.URL.Path
	origin := "https://" + r.Host
	if origin != a.Origin && !a.personal(origin) {
		// A withdrawn host must expire the old dashboard, including a tab
		// which is still polling. Never proxy traffic for an unknown host.
		suffix := "." + strings.TrimPrefix(a.Origin, "https://")
		if a.isolated && strings.HasSuffix(r.Host, suffix) && personalLabel.MatchString(strings.TrimSuffix(r.Host, suffix)) {
			if path == "/_arc/login" && r.Method == "GET" {
				http.Redirect(w, r, a.Origin+"/_arc/login", 302)
				return
			}
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		w.WriteHeader(http.StatusBadRequest)
		return
	}
	if r.URL.IsAbs() || strings.HasPrefix(path, "//") || strings.Contains(path, "..") || r.Header.Get("Sec-Fetch-Dest") == "serviceworker" || r.Header.Get("Service-Worker") != "" {
		w.WriteHeader(400)
		return
	}
	k := ""
	if c, e := r.Cookie(cookie); e == nil {
		if !strings.Contains(c.Value, ":") {
			k = c.Value
		}
	}
	if path == supportPath {
		a.acceptSupport(w, r, origin)
		return
	}
	adminPath := origin == a.Origin && directoryPath(path)
	if path == "/_arc/begin" || path == "/_arc/issue" || path == "/_arc/accept" {
		a.bridge(w, r, k, origin)
		return
	}
	if origin != a.Origin && r.Method == "GET" && path == "/_arc/login" {
		http.Redirect(w, r, a.Origin+"/_arc/login", 302)
		return
	}
	if origin == a.Origin && r.Method == "GET" {
		switch path {
		case "/_arc/login":
			a.get(k, true)
			s := session{Picker: r.URL.RawQuery == "workspaces=1", State: random(), Nonce: random(), Verifier: oauth2.GenerateVerifier(), Until: time.Now().Add(5 * time.Minute)}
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
	github := a.githubApp != "" && r.Method == "GET" && r.URL.RawPath == "" && r.URL.RawQuery == "" && (path == "/_arc/github/status" || path == "/_arc/github")
	if strings.HasPrefix(path, "/_arc") && !adminPath && !info && !logout && !github || path == "/health" || path == "/ready" {
		http.NotFound(w, r)
		return
	}
	s := a.get(k, false)
	html := r.Method == "GET" && strings.Contains(r.Header.Get("Accept"), "text/html")
	if s.Reference != "" && origin == a.Origin && r.Method == "GET" && path == "/" && a.lookup(s.Subject).Ready {
		http.Redirect(w, r, "/_arc/login", 302)
		return
	}
	if s.Subject != "" && (s.Bridge != "" || a.destination(a.lookup(s.Subject)) != origin) {
		w.WriteHeader(403)
		return
	}
	if s.Subject == "" {
		if html && adminPath && directoryIndex(path) {
			http.Redirect(w, r, "/_arc/login?workspaces=1", 302)
			return
		}
		if html && !info && origin != a.Origin {
			http.Redirect(w, r, a.Origin+"/_arc/login", 302)
			return
		}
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
	if !adminPath && r.Method != "GET" && r.Method != "HEAD" {
		single := func(name, want string) bool { return len(r.Header.Values(name)) == 1 && r.Header.Get(name) == want }
		control := single("Content-Type", "application/json") && single("X-ARC-Control", "1")
		if r.Method != "POST" || !single("Origin", origin) || !single("X-ARC-CSRF", s.CSRF) || (!logout && !control) {
			w.WriteHeader(403)
			return
		}
	}
	if !logout && r.Method == "POST" {
		limit := int64(8192)
		// The controller checks the action before admitting a large /api request.
		if path == "/api" || path == "/research" || path == "/agent-secrets" {
			limit = 262144
		}
		if path == "/api" && r.Header.Get("X-ARC-Attachments") == "1" {
			limit = 28 << 20
		}
		if r.ContentLength <= 0 || r.ContentLength > limit {
			w.WriteHeader(413)
			return
		}
	}
	if logout {
		a.get(k, true)
		http.SetCookie(w, &http.Cookie{Name: cookie, Secure: true, HttpOnly: true, Path: "/", MaxAge: -1, SameSite: http.SameSiteLaxMode})
		if s.Parent == "" {
			w.Header().Set("Clear-Site-Data", `"cache", "storage", "cookies"`)
		} else {
			w.Header().Set("Clear-Site-Data", `"cache", "storage"`)
		}
		w.WriteHeader(204)
		return
	}
	if !s.VerifyBy.IsZero() && time.Until(s.VerifyBy) < 30*time.Second {
		var status int
		s, status = a.renewSession(k)
		if status != http.StatusOK {
			w.WriteHeader(status)
			return
		}
	}
	if adminPath {
		a.workspaces(w, r, k, s)
		return
	}
	if s.Parent != "" {
		parent, status := a.supportParent(s.Parent)
		if status != 200 {
			w.WriteHeader(status)
			return
		}
		s.VerifyBy = parent.VerifyBy
	}
	v, epoch := a.binding(s.Subject)
	if epoch != s.Epoch || github && !v.Ready {
		w.WriteHeader(401)
		return
	}
	if !v.Ready {
		if info {
			w.WriteHeader(401)
			return
		}
		status := 409
		if html {
			if s.Reference != "" && path == "/" {
				setupPage(w)
				return
			}
			status = 200
		}
		http.Error(w, strings.TrimSpace("Deployment pending "+s.Reference), status)
		return
	}
	if github {
		if path == "/_arc/github" {
			http.Redirect(w, r, "https://github.com/apps/"+a.githubApp+"/installations/new", 303)
			return
		}
		if r.Header.Get("X-ARC-Refresh") == "1" && r.Header.Get("X-ARC-CSRF") == s.CSRF && s.CSRF != "" {
			if !refreshInventory(r.Context(), s.Subject, v.ID) || a.lookup(s.Subject) != v {
				w.WriteHeader(503)
				return
			}
		}
		raw, err := os.ReadFile("/inventory/repositories.json")
		if err != nil || !writeProjects(w, raw, s.Subject, time.Now().Unix()) {
			w.WriteHeader(503)
		}
		return
	}
	if info {
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(map[string]any{"id": v.ID, "admin": origin == a.Origin && a.isAdmin(s), "csrf": s.CSRF, "expires": s.Until, "github": a.githubApp != "", "githubApp": a.githubApp})
		return
	}
	deadline := s.Until
	if !s.VerifyBy.IsZero() && s.VerifyBy.Before(deadline) {
		deadline = s.VerifyBy
	}
	ctx, cancel := context.WithDeadline(r.Context(), deadline)
	defer cancel()
	key := k + "." + random()
	if s.Parent != "" {
		key = s.Parent + "." + key
	}
	a.mu.Lock()
	_, valid, _ := a.store.Find(k)
	if s.Parent != "" {
		_, ok, _ := a.store.Find(s.Parent)
		valid = valid && ok
	}
	valid = valid && a.epochs[s.Subject] == s.Epoch
	if valid {
		if a.streams == nil {
			a.streams = map[string]string{}
		}
		a.streams[key] = s.Subject
		a.active[key] = cancel
	}
	a.mu.Unlock()
	if !valid {
		w.WriteHeader(401)
		return
	}
	defer func() { a.mu.Lock(); delete(a.active, key); delete(a.streams, key); a.mu.Unlock() }()
	selection := ""
	if r.Method == "POST" && path == "/api" && r.Header.Get("X-ARC-Project") != "" {
		var err error
		selection, err = verifyProject(ctx, "/inventory/selection.sock", s.Subject, v.ID, r.Header.Get("X-ARC-Project"), r.Header.Get("X-ARC-Repository-ID"))
		if err != nil || a.lookup(s.Subject) != v {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(409)
			io.WriteString(w, `{"error":"Could not verify GitHub access. Check the selected repositories and retry."}`)
			return
		}
	}
	if s.Parent != "" && r.Method == "POST" {
		log.Printf("admin workspace operation actor=%s target=%s endpoint=%q", a.Admin, v.ID, path)
	}
	target, _ := url.Parse(v.Target)
	proxy := httputil.ReverseProxy{Transport: upstreamTransport, ErrorLog: log.New(io.Discard, "", 0),
		Rewrite: func(p *httputil.ProxyRequest) {
			p.SetURL(target)
			p.Out.Host = r.Host
			p.Out.Header = http.Header{}
			for _, name := range []string{"Accept", "Content-Type", "Origin", "X-ARC-Control", "X-ARC-Attachments", "Range"} {
				for _, value := range r.Header.Values(name) {
					p.Out.Header.Add(name, value)
				}
			}
			p.Out.Header.Set("X-ARC-Upstream", v.Secret)
			if selection != "" {
				p.Out.Header.Set("X-ARC-Verified-Project", selection)
			}
		},
		ModifyResponse: func(res *http.Response) error {
			for _, name := range []string{"Set-Cookie", "Clear-Site-Data", "Service-Worker-Allowed", "Refresh", "Cache-Control", "Content-Security-Policy", "Referrer-Policy"} {
				res.Header.Del(name)
			}
			for h := range res.Header {
				if strings.HasPrefix(strings.ToLower(h), "access-control-") {
					res.Header.Del(h)
				}
			}
			res.Trailer = nil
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
	if !decode(f, &c) {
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
	for retry := 0; e != nil && retry < 5; retry++ {
		time.Sleep(2 * time.Second)
		a, e = newRouter(oidc.ClientContext(context.Background(), client), c)
	}
	if e != nil {
		log.Fatal("discovery failed")
	}
	if slug := os.Getenv("ARC_GITHUB_APP"); slug != "" && len(slug) <= 100 && strings.Trim(slug, "abcdefghijklmnopqrstuvwxyz0123456789-") == "" {
		a.githubApp = slug
	}
	if names := os.Getenv("ARC_WORKSPACE_LABELS"); names != "" {
		if json.Unmarshal([]byte(names), &a.labels) != nil {
			log.Fatal("invalid workspace labels")
		}
	}
	a.isolated = os.Getenv("ARC_ISOLATED_ORIGINS") == "1"
	a.startFleet(context.Background())
	if dir := os.Getenv("ARC_SESSION_DIR"); dir != "" {
		key, err := os.ReadFile("/session-key/key")
		if err != nil || a.restore(dir, key) != nil {
			log.Fatal("session storage unavailable")
		}
		go func() {
			for now := range time.Tick(time.Minute) {
				a.mu.Lock()
				err := a.pruneLocked(now)
				a.mu.Unlock()
				if err != nil {
					log.Fatal("session cleanup failed")
				}
			}
		}()
	}
	srv := http.Server{Addr: ":8080", Handler: a, ReadHeaderTimeout: 5 * time.Second, IdleTimeout: time.Minute, ErrorLog: log.New(io.Discard, "", 0)}
	log.Fatal(srv.ListenAndServe())
}

func writeProjects(w http.ResponseWriter, raw []byte, subject string, now int64) bool {
	var snapshot struct {
		Issued int64
		Users  map[string]json.RawMessage
	}
	if len(raw) > 1<<20 || json.Unmarshal(raw, &snapshot) != nil || snapshot.Users == nil || now < snapshot.Issued || now-snapshot.Issued >= 90 {
		return false
	}
	entry, ok := snapshot.Users[subject]
	if !ok {
		entry = json.RawMessage(`{"state":"unmapped","projects":[]}`)
	}
	w.Header().Set("Content-Type", "application/json")
	var public map[string]json.RawMessage
	if json.Unmarshal(entry, &public) != nil {
		return false
	}
	delete(public, "targets")
	json.NewEncoder(w).Encode(public)
	return true
}
