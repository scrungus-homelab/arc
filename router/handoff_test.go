package main

import (
	"github.com/alexedwards/scs/v2/memstore"
	"net/http"
	"net/http/httptest"
	"net/url"
	"regexp"
	"strings"
	"testing"
	"time"
)

func TestOriginBridge(t *testing.T) {
	a := &router{Config: Config{Origin: "https://demo.test", Admin: "owner", Routes: []Route{{"alice", "one", "http://unused", "secret", true}, {"bob", "two", "http://unused", "secret2", true}}}, isolated: true, store: memstore.New()}
	call := func(host, path, k, origin, proof string, status int) *httptest.ResponseRecorder {
		m := "GET"
		if proof != "" {
			m = "POST"
		}
		r := httptest.NewRequest(m, path, strings.NewReader(url.Values{"proof": []string{proof}}.Encode()))
		r.Host = host + ".demo.test"
		if host == "" {
			r.Host = "demo.test"
		}
		r.Header.Set("Content-Type", "application/x-www-form-urlencoded")
		r.Header.Set("Origin", origin)
		name := cookie
		if path == "/_arc/accept" {
			name = pendingCookie
		}
		r.AddCookie(&http.Cookie{Name: name, Value: k})
		w := httptest.NewRecorder()
		a.ServeHTTP(w, r)
		if w.Code != status {
			t.Fatalf("%s %s got %d expected %d", host, path, w.Code, status)
		}
		return w
	}
	read := func(w *httptest.ResponseRecorder) string {
		fields := regexp.MustCompile(`name="proof" value="([^"]+)"`).FindStringSubmatch(w.Body.String())
		if len(fields) != 2 || strings.Contains(w.Header().Get("Location"), fields[1]) {
			t.Fatal("missing or exposed proof")
		}
		return fields[1]
	}
	dest := "https://alice.demo.test"
	w := httptest.NewRecorder()
	a.put(w, session{Subject: "one", Bridge: dest, Until: time.Now().Add(time.Minute)})
	root := w.Result().Cookies()[0].Value
	call("", "/_arc/session", root, "", "", 403)
	b := call("alice", "/_arc/begin", "", "", "", 200)
	nonce := read(b)
	if b.Result().Cookies()[0].Name != pendingCookie || !strings.Contains(b.Body.String(), "<button hidden>") || !strings.Contains(b.Header().Get("Content-Security-Policy"), "style-src 'nonce-") {
		t.Fatal("missing isolated handoff or loader")
	}
	k := b.Result().Cookies()[0].Value
	call("", "/_arc/issue", root, "https://bob.demo.test", nonce, 403)
	proof := read(call("", "/_arc/issue", root, dest, nonce, 200))
	call("", "/_arc/issue", root, dest, nonce, 403)
	call("alice", "/_arc/accept", k, "https://bob.demo.test", proof, 403)
	accepted := call("alice", "/_arc/accept", k, a.Origin, proof, 303)
	scoped := accepted.Result().Cookies()[0].Value
	call("alice", "/_arc/accept", k, a.Origin, proof, 403)
	call("alice", "/_arc/begin", scoped, "", "", 200)
	call("alice", "/_arc/session", scoped, "", "", 200)
	call("bob", "/_arc/session", scoped, "", "", 403)
	call("", "/_arc/session", scoped, "", "", 403)
	call("unknown", "/_arc/session", scoped, "", "", 400)
	withdrawn := "u" + strings.Repeat("a", 19)
	call(withdrawn, "/_arc/session", scoped, "", "", 401)
	call(withdrawn, "/overview", scoped, "", "", 401)
	call(withdrawn, "/_arc/login", scoped, "", "", 302)
}

func TestSetupPage(t *testing.T) {
	w := httptest.NewRecorder()
	setupPage(w)
	b := w.Body.String()
	m := regexp.MustCompile(`<style nonce="([^"]+)"`).FindStringSubmatch(b)
	if len(m) != 2 || !strings.Contains(w.Header().Get("Content-Security-Policy"), "'nonce-"+m[1]+"'") || !strings.Contains(b, `http-equiv="refresh" content="15"`) {
		t.Fatal("missing protected setup page or refresh")
	}
}
