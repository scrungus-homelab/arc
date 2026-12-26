package main

import (
	"context"
	"github.com/alexedwards/scs/v2/memstore"
	"net/http"
	"net/http/httptest"
	"net/url"
	"regexp"
	"strings"
	"testing"
	"time"
)

func TestWorkspaceDelegation(t *testing.T) {
	a := &router{Config: Config{Origin: "https://arc.test", Admin: "owner", Routes: []Route{
		{"owner", "admin", "http://unused", random(), true},
		{"alice", "one", "http://unused", random(), true},
		{"bob", "two", "http://unused", random(), true},
		{"off", "three", "http://unused", random(), false},
	}}, isolated: true, store: memstore.New(), labels: map[string]string{"alice": "Alice"}}
	call := func(host, path, k, origin, proof string, status int) *httptest.ResponseRecorder {
		method := "GET"
		if proof != "" {
			method = "POST"
		}
		r := httptest.NewRequest(method, path, strings.NewReader(url.Values{"proof": {proof}}.Encode()))
		r.Host = host + "arc.test"
		r.Header.Set("Content-Type", "application/x-www-form-urlencoded")
		r.Header.Set("Origin", origin)
		r.AddCookie(&http.Cookie{Name: cookie, Value: k})
		w := httptest.NewRecorder()
		a.ServeHTTP(w, r)
		if w.Code != status {
			t.Fatalf("%s%s got %d want %d", host, path, w.Code, status)
		}
		return w
	}
	login := func(sub string) string {
		w := httptest.NewRecorder()
		a.put(w, session{Subject: sub, CSRF: random(), Until: time.Now().Add(time.Minute)})
		return w.Result().Cookies()[0].Value
	}
	owner, user := login("admin"), login("one")
	csrf := a.get(owner, false).CSRF
	call("", adminPage, "", "", "", 401)
	call("", adminPage, user, "", "", 403)
	call("alice.", adminPage, user, "", "", 404)
	call("", adminPage, owner, "", "", 200)
	call("", directory, "", "", "", 401)
	call("", directory, user, "", "", 403)
	call("alice.", directory, user, "", "", 404)
	w := call("", directory, owner, "", "", 200)
	if !strings.Contains(w.Body.String(), "Alice") || strings.Contains(w.Body.String(), "/off") || strings.Contains(w.Body.String(), a.Routes[1].Secret) {
		t.Fatal("invalid directory")
	}
	target := directory + "/alice"
	call("", target, owner, a.Origin, random(), 403)
	call("", target, owner, "https://alice.arc.test", csrf, 403)
	call("", directory+"/off", owner, a.Origin, csrf, 404)
	issue := func() string {
		w := call("", target, owner, a.Origin, csrf, 200)
		if strings.Contains(w.Body.String(), csrf) || strings.Contains(w.Body.String(), owner) {
			t.Fatal("owner session leaked")
		}
		return regexp.MustCompile(`name="proof" value="([^"]+)"`).FindStringSubmatch(w.Body.String())[1]
	}
	call("bob.", supportPath, "", a.Origin, issue(), 403)
	proof := issue()
	call("alice.", supportPath, "", "https://bob.arc.test", proof, 403)
	child := call("alice.", supportPath, "", a.Origin, proof, 303).Result().Cookies()[0].Value
	call("alice.", supportPath, "", a.Origin, proof, 403)
	call("alice.", "/_arc/session", child, "", "", 200)
	call("bob.", "/_arc/session", child, "", "", 403)
	call("", directory, child, "", "", 403)
	call("", adminPage, child, "", "", 403)
	if a.get(child, false).CSRF == csrf || a.get(child, false).Refresh != "" {
		t.Fatal("grant copied")
	}
	backend := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("X-ARC-Upstream") != a.Routes[1].Secret || r.Header.Get("Cookie") != "" || r.Header.Get("X-ARC-CSRF") != "" {
			t.Error("invalid delegated headers")
		}
		w.WriteHeader(204)
	}))
	defer backend.Close()
	a.Routes[1].Target = backend.URL
	post := func(token string, status int) {
		r := httptest.NewRequest("POST", "/api", strings.NewReader("{}"))
		r.Host = "alice.arc.test"
		r.Header.Set("Content-Type", "application/json")
		r.Header.Set("X-ARC-Control", "1")
		r.Header.Set("X-ARC-CSRF", token)
		r.Header.Set("Origin", "https://alice.arc.test")
		r.AddCookie(&http.Cookie{Name: cookie, Value: child})
		w := httptest.NewRecorder()
		a.ServeHTTP(w, r)
		if w.Code != status {
			t.Fatalf("delegated action got %d want %d", w.Code, status)
		}
	}
	a.active = map[string]context.CancelFunc{}
	childCSRF := a.get(child, false).CSRF
	post(csrf, 403)
	post(childCSRF, 204)
	a.get(owner, true)
	post(childCSRF, 401)
	call("alice.", "/_arc/session", child, "", "", 401)
	call("alice.", "/_arc/session", user, "", "", 200)
}
