package main

import (
	"bufio"
	"context"
	"encoding/json"
	"github.com/alexedwards/scs/v2/memstore"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"strings"
	"testing"
	"time"
)

func TestProjection(t *testing.T) {
	c := Config{"https://demo.test", "https://issuer.test", "client", "users", "admins", "owner", []Route{{"owner", "subject", "http://arc-controller.arc-controller.svc:8080", random(), true}}}
	b, _ := json.Marshal(c)
	var loaded Config
	if !decode(strings.NewReader(string(b)), &loaded) {
		t.Fatal("valid projection rejected")
	}
	for _, bad := range []string{strings.Replace(string(b), "{", `{"Users":"extra",`, 1), strings.Replace(string(b), "Subject", "Unrecognized", 1), strings.Replace(string(b), "true", "false", 1), strings.Replace(string(b), "subject", " ", 1)} {
		if decode(strings.NewReader(bad), &loaded) {
			t.Fatal("unsafe projection")
		}
	}
}

// Start only the controller HTTP handler, without a scheduler, provider or DB.
func TestController(t *testing.T) {
	if os.Getenv("ARC_TEST_HANDLER") != "1" {
		t.Skip("requires controller Python dependencies")
	}
	secret := random()
	cmd := exec.Command("python3", "-B", "-u", "-c", `
from http.server import ThreadingHTTPServer
from unittest.mock import Mock
from arc_lab.controller import pairing,server
driver = Mock()
driver.run.return_value = False
with ThreadingHTTPServer(("127.0.0.1",0),server.Handler) as http:
    http.origin="https://demo.test"
    http.pairing=pairing.Pairing(driver,"registry.lab/arc/subscription@sha256:"+"f"*64)
    worker = http.pairing.worker
    if worker: worker.join(1)
    print(http.server_port)
    http.serve_forever()
`)
	cmd.Dir = ".."
	cmd.Env = append(os.Environ(), "ARC_ROUTED=1", "ARC_UPSTREAM="+secret)
	stdout, _ := cmd.StdoutPipe()
	if err := cmd.Start(); err != nil {
		t.Fatal(err)
	}
	defer func() { cmd.Process.Kill(); cmd.Wait() }()
	port, e := bufio.NewReader(stdout).ReadString('\n')
	if e != nil {
		t.Fatal("controller startup failed")
	}
	target := "http://127.0.0.1:" + strings.TrimSpace(port)
	a := &router{Config: Config{Origin: "https://demo.test", Routes: []Route{{"alice", "alice", target, secret, true}}}, store: memstore.New(), active: map[string]context.CancelFunc{}}
	w := httptest.NewRecorder()
	s := session{Subject: "alice", CSRF: random(), Until: time.Now().Add(time.Minute)}
	a.put(w, s)
	srv := httptest.NewServer(a)
	defer srv.Close()
	client := http.Client{Timeout: 3 * time.Second}
	send := func(host, path string, auth bool, status int) {
		req, _ := http.NewRequest("POST", host+path, strings.NewReader("{}"))
		req.Host = "demo.test"
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("X-ARC-Control", "1")
		req.Header.Set("X-ARC-CSRF", s.CSRF)
		req.Header.Set("X-ARC-Upstream", "spoof")
		req.AddCookie(w.Result().Cookies()[0])
		if auth {
			req.Header.Set("Origin", a.Origin)
		}
		res, err := client.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		defer res.Body.Close()
		if res.StatusCode != status {
			t.Fatalf("got %d expected %d", res.StatusCode, status)
		}
	}
	send(target, "/codex/connect", true, 403)
	send(srv.URL, "/codex/connect", false, 403)
	send(srv.URL, "/codex/connect", true, 202)
	send(srv.URL, "/codex/connect", true, 409)
}

func TestGitHubBoundary(t *testing.T) {
	a := &router{githubApp: "demo", Config: Config{Origin: "https://demo.test"}, store: memstore.New(), active: map[string]context.CancelFunc{}}
	for _, tc := range []struct {
		method, path string
		code         int
	}{
		{"GET", "/_arc/github/status", 401}, {"GET", "/_arc/github/connect", 404},
		{"GET", "/_arc/github/callback?code=x", 404}, {"POST", "/_arc/github", 404},
		{"GET", "/_arc/github/unlisted", 404}, {"GET", "/_arc/github%2fstatus", 404},
	} {
		req := httptest.NewRequest(tc.method, tc.path, nil)
		req.Host = "demo.test"
		req.Header.Set("X-ARC-Subject", "forged")
		w := httptest.NewRecorder()
		a.ServeHTTP(w, req)
		if w.Code != tc.code {
			t.Fatalf("%s: %d", tc.path, w.Code)
		}
	}
}

func TestProjectIsolation(t *testing.T) {
	raw := []byte(`{"issued":100,"users":{"first":{"projects":["private/repo"]}}}`)
	for _, uid := range []string{"first", "other"} {
		w := httptest.NewRecorder()
		if !writeProjects(w, raw, uid, 105) || strings.Contains(w.Body.String(), "private/repo") != (uid == "first") || writeProjects(w, raw, uid, 190) {
			t.Fatal("wrong subject or stale listing")
		}
	}
}
