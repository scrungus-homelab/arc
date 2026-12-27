package main

import (
	"context"
	"crypto/rand"
	"crypto/rsa"
	"encoding/json"
	"fmt"
	"github.com/go-jose/go-jose/v4"
	"golang.org/x/oauth2"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"sync"
	"testing"
	"time"
)

func TestIsolation(t *testing.T) {
	key, _ := rsa.GenerateKey(rand.Reader, 2048)
	signer, _ := jose.NewSigner(jose.SigningKey{Algorithm: jose.RS256, Key: key}, nil)
	var issuer string
	var mu sync.Mutex
	codes := map[string]url.Values{}
	var rotations int
	var unavailable bool
	refreshAs := "owner"
	provider := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		out := json.NewEncoder(w)
		switch r.URL.Path {
		case "/.well-known/openid-configuration":
			out.Encode(map[string]string{"issuer": issuer, "authorization_endpoint": issuer + "/authorize", "token_endpoint": issuer + "/token", "jwks_uri": issuer + "/keys"})
		case "/keys":
			out.Encode(jose.JSONWebKeySet{Keys: []jose.JSONWebKey{{Key: &key.PublicKey}}})
		case "/authorize":
			q := r.URL.Query()
			code := random()
			mu.Lock()
			codes[code] = q
			mu.Unlock()
			http.Redirect(w, r, q.Get("redirect_uri")+"?state="+q.Get("state")+"&code="+code, 302)
		case "/token":
			id, secret, ok := r.BasicAuth()
			if !ok || id != "arc" || secret != "secret" {
				w.WriteHeader(401)
				return
			}
			if r.FormValue("grant_type") == "refresh_token" {
				mu.Lock()
				defer mu.Unlock()
				if unavailable {
					w.WriteHeader(503)
					return
				}
				subject, groups := refreshAs, []string{"users", "admins"}
				next := "alice-2"
				if r.FormValue("refresh_token") == "alice-1" {
					subject, groups = "alice", []string{"users"}
				} else {
					rotations++
					next = fmt.Sprintf("r%d", rotations+1)
					if r.FormValue("refresh_token") != fmt.Sprintf("r%d", rotations) {
						w.WriteHeader(400)
						return
					}
				}
				claims, _ := json.Marshal(map[string]any{"aud": "arc", "iss": issuer, "sub": subject, "exp": time.Now().Unix() + 300, "iat": time.Now().Unix(), "lab_access": groups})
				sig, _ := signer.Sign(claims)
				token, _ := sig.CompactSerialize()
				out.Encode(map[string]any{"access_token": "new", "token_type": "Bearer", "expires_in": 300, "id_token": token, "refresh_token": next})
				return
			}
			code := r.FormValue("code")
			mu.Lock()
			q := codes[code]
			delete(codes, code)
			mu.Unlock()
			if q == nil || q.Get("code_challenge_method") != "S256" || q.Get("code_challenge") != oauth2.S256ChallengeFromVerifier(r.FormValue("code_verifier")) {
				w.WriteHeader(400)
				return
			}
			sub := q.Get("person")
			groups := []string{"users"}
			aud := "arc"
			exp := time.Now().Unix() + 600
			switch sub {
			case "owner", "fake":
				groups = append(groups, "admins")
			case "renamed":
				sub = "alice"
			case "removed":
				sub = "alice"

				groups = nil
			case "wrong-issuer":
				q.Set("bad", "true")
			case "nonce":
				q.Set("nonce", "invalid")
			case "wrong":
				aud = "wrong"
			case "old":
				exp -= 700
			}
			iss := issuer
			if q.Has("bad") {
				iss += "/other"
			}
			b, _ := json.Marshal(map[string]any{"aud": aud, "iss": iss, "sub": sub, "nonce": q.Get("nonce"), "exp": exp, "iat": time.Now().Unix(), "lab_access": groups})
			sig, _ := signer.Sign(b)
			token, _ := sig.CompactSerialize()
			refresh := "r1"
			if sub == "alice" {
				refresh = "alice-1"
			}
			out.Encode(map[string]any{"access_token": "opaque", "refresh_token": refresh, "token_type": "Bearer", "expires_in": 600, "id_token": token})
		}
	}))
	defer provider.Close()
	issuer = provider.URL
	original := http.DefaultClient
	http.DefaultClient = provider.Client()
	defer func() { http.DefaultClient = original }()
	closed := make(chan bool, 1)
	backend := func(name string) *httptest.Server {
		return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.Host != "demo.test" || r.Header.Get("X-ARC-Upstream") != name || r.Header.Get("Cookie")+r.Header.Get("Authorization")+r.Header.Get("X-ARC-CSRF")+r.Header.Get("X-Forwarded-For") != "" {
				t.Error("unsafe upstream headers")
			}
			if r.URL.Path == "/stream" {
				w.(http.Flusher).Flush()
				<-r.Context().Done()
				closed <- true
				return
			}
			if r.URL.Path == "/redirect" {
				http.Redirect(w, r, "https://outside.test", 302)
				return
			}
			w.Header().Set("Set-Cookie", "bad=1")
			io.WriteString(w, name+r.URL.RequestURI())
		}))
	}
	one, two := backend("one"), backend("two")
	defer one.Close()
	defer two.Close()
	a, e := newRouter(context.Background(), Config{"https://demo.test", issuer, "secret", "users", "admins", "owner", []Route{{"owner", "owner", one.URL, "one", true}, {"alice", "alice", two.URL, "two", true}}})
	if e != nil {
		t.Fatal(e)
	}
	srv := httptest.NewServer(a)
	defer srv.Close()
	client := &http.Client{Transport: provider.Client().Transport, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }, Timeout: 5 * time.Second}
	call := func(path, k, csrf string, status int) *http.Response {
		method := "GET"
		if csrf != "" {
			method = "POST"
		}
		req, _ := http.NewRequest(method, srv.URL+path, strings.NewReader("{}"))
		req.Host = "demo.test"
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("X-ARC-Control", "1")
		req.AddCookie(&http.Cookie{Name: cookie, Value: k})
		req.Header.Set("Origin", a.Origin)
		req.Header.Set("X-ARC-CSRF", csrf)
		req.Header.Set("X-ARC-Upstream", "one")
		req.Header.Set("Authorization", "spoof")
		req.Header.Set("X-Forwarded-For", "spoof")
		res, e := client.Do(req)
		if e != nil {
			t.Fatal(e)
		}
		if res.StatusCode != status {
			t.Fatalf("%s got %d expected %d", req.URL.Path, res.StatusCode, status)
		}
		return res
	}
	login := func(sub string, status int) string {
		first := call("/_arc/login", "", "", 302)
		defer first.Body.Close()
		red, e := client.Get(first.Header.Get("Location") + "&person=" + sub)
		if e != nil {
			t.Fatal(e)
		}
		defer red.Body.Close()
		loc, _ := red.Location()
		k := first.Cookies()[0].Value
		resp := call(loc.RequestURI(), k, "", status)
		defer resp.Body.Close()
		call(loc.RequestURI(), k, "", 403).Body.Close()
		if status != 303 {
			return ""
		}
		return resp.Cookies()[0].Value
	}
	for _, bad := range []string{"fake", "removed", "wrong", "old", "nonce", "wrong-issuer"} {
		login(bad, 403)
	}
	call("/api", login("changed", 303), "", 409).Body.Close()
	call("/api", "", "", 401).Body.Close()
	call("/_arc/unknown", "", "", 404).Body.Close()
	call("/ready", "", "", 404).Body.Close()
	dir, keyBytes := t.TempDir(), []byte(random()[:32])
	if err := a.restore(dir, keyBytes); err != nil {
		t.Fatal(err)
	}
	x, y := login("owner", 303), login("alice", 303)
	token := func(k string) string {
		resp := call("/_arc/session", k, "", 200)
		defer resp.Body.Close()
		var s session
		json.NewDecoder(resp.Body).Decode(&s)
		return s.CSRF
	}
	tx, ty := token(x), token(y)
	originalDeadline := a.get(x, false).Until
	if time.Until(originalDeadline) < 59*time.Minute {
		t.Fatal("short session")
	}
	due := func(k string) {
		sess := a.get(k, false)
		sess.VerifyBy = time.Now().Add(-time.Second)
		b, _ := json.Marshal(sess)
		a.store.Commit(k, b, sess.Until)
	}
	// Restore into a fresh router. A first request must reverify with the issuer.
	fresh, err := newRouter(context.Background(), a.Config)
	if err != nil {
		t.Fatal(err)
	}
	if err = fresh.restore(dir, keyBytes); err != nil {
		t.Fatal(err)
	}
	// Use the existing HTTP fixture for later requests.
	restored := fresh.get(x, false)
	if restored.Subject != "owner" || restored.VerifyBy.After(time.Now()) {
		t.Fatal("owner not due for verification")
	}
	raw, _ := json.Marshal(restored)
	a.store.Commit(x, raw, restored.Until)
	mu.Lock()
	unavailable = true
	mu.Unlock()
	call("/_arc/session", x, "", 503).Body.Close()
	if a.get(x, false).Subject != "owner" {
		t.Fatal("temporary issuer outage discarded session")
	}
	mu.Lock()
	unavailable = false
	mu.Unlock()
	var group sync.WaitGroup
	for i := 0; i < 5; i++ {
		group.Add(1)
		go func() {
			defer group.Done()
			s, status := a.renewSession(x)
			if status != 200 || s.CSRF != tx || s.Refresh != "r2" || !s.Until.Equal(originalDeadline) {
				t.Error("rotation lost session binding")
			}
		}()
	}
	group.Wait()
	due(x)
	if token(x) != tx || a.get(x, false).Refresh != "r3" {
		t.Fatal("next rotation failed")
	}
	mu.Lock()
	n := rotations
	mu.Unlock()
	if n != 2 {
		t.Fatal("duplicate exchange")
	}

	// Reverify a restored regular session without inheriting the owner's privileges.
	regular := fresh.get(y, false)
	if regular.Subject != "alice" || regular.VerifyBy.After(time.Now()) {
		t.Fatal("regular session did not require revalidation")
	}
	raw, _ = json.Marshal(regular)
	a.store.Commit(y, raw, regular.Until)
	if token(y) != ty || a.get(y, false).Refresh != "alice-2" || !a.get(y, false).Until.Equal(regular.Until) {
		t.Fatal("regular rotation lost session binding")
	}
	call(adminPage, y, "", 403).Body.Close()
	call(directory, y, "", 403).Body.Close()
	call("/api", y, tx, 403).Body.Close()
	for k, name := range map[string]string{x: "one", y: "two"} {
		for _, path := range []string{"/assets/script.js", "/api?campaign=same", "/write"} {
			csrf := ""
			if path == "/write" {
				csrf = token(k)
			}
			res := call(path, k, csrf, 200)
			b, _ := io.ReadAll(res.Body)
			res.Body.Close()
			if string(b) != name+path || len(res.Cookies()) != 0 {
				t.Fatal("isolation")
			}
		}
	}
	call("/redirect", x, "", 503).Body.Close()
	switched := login("owner", 303)
	switchSession := a.get(switched, false)
	switchSession.Refresh = "r3"
	changed, _ := json.Marshal(switchSession)
	a.store.Commit(switched, changed, switchSession.Until)
	due(switched)
	mu.Lock()
	refreshAs = "fake"
	mu.Unlock()
	call("/_arc/session", switched, "", 401).Body.Close()
	if a.get(switched, false).Subject != "" {
		t.Fatal("different subject accepted")
	}
	stream := call("/stream", x, "", 200)
	defer stream.Body.Close()
	call("/_arc/logout", x, tx, 204).Body.Close()
	select {
	case <-closed:
	case <-time.After(time.Second):
		t.Fatal("stream open")
	}
	call("/api", x, "", 401).Body.Close()
	renamed := login("renamed", 303)
	call("/api", renamed, "", 200).Body.Close()
	short := a.get(renamed, false)
	short.Until = time.Now().Add(200 * time.Millisecond)
	data, _ := json.Marshal(short)
	a.store.Commit(renamed, data, short.Until)
	expiredStream := call("/stream", renamed, "", 200)
	defer expiredStream.Body.Close()
	select {
	case <-closed:
	case <-time.After(2 * time.Second):
		t.Fatal("expired stream open")
	}
	call("/api", renamed, "", 401).Body.Close()
	call("/_arc/logout", y, ty, 204).Body.Close()
	call("/api", y, "", 401).Body.Close()
	y = login("alice", 303)
	ty = token(y)
	two.Close()
	call("/api", y, ty, 503).Body.Close()
	s := a.get(y, false)
	s.Until = time.Now().Add(-time.Second)
	b, _ := json.Marshal(s)
	a.store.Commit(y, b, s.Until)
	call("/api", y, "", 401).Body.Close()
	login("removed", 403)
	first := call("/_arc/login", "", "", 302)
	red, err := client.Get(first.Header.Get("Location") + "&person=alice")
	if err != nil {
		t.Fatal(err)
	}
	loc, _ := red.Location()
	first.Body.Close()
	red.Body.Close()
	provider.Close()
	call(loc.RequestURI(), first.Cookies()[0].Value, "", 403).Body.Close()
}
