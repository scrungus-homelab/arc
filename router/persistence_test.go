package main

import (
	"bytes"
	"crypto/rand"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"

	"github.com/alexedwards/scs/v2/memstore"
)

func TestEncryptedSessions(t *testing.T) {
	key := make([]byte, 32)
	rand.Read(key)
	dir := t.TempDir()
	base := Config{"https://demo.test", "https://issuer.test", "secret", "users", "admins", "owner", []Route{{"owner", "admin", "http://arc-controller.arc-controller.svc:8080", random(), true}}}
	sub := "70000000-0000-0000-0000-000000000000"
	id := fmt.Sprintf("u%x", sha256.Sum256([]byte(sub)))[:20]
	route := Route{id, sub, "http://arc-controller.arc-" + id + "-controller.svc:8080", random(), true}
	at := time.Now()
	project := func(a *router, n int, routes ...Route) {
		if routes == nil {
			routes = []Route{}
		}
		b, _ := json.Marshal(snapshot{at.Unix() + int64(n), routes})
		if !a.refresh(b, at.Add(time.Duration(n)*time.Second)) {
			t.Fatal("projection failed")
		}
	}
	start := func() *router {
		a := &router{Config: base, store: memstore.New()}
		project(a, 0, route)
		if err := a.restore(dir, key); err != nil {
			t.Fatal(err)
		}
		return a
	}
	a := start()
	put := func(s session) string {
		w := httptest.NewRecorder()
		a.put(w, s)
		return w.Result().Cookies()[0].Value
	}
	_, epoch := a.binding(sub)
	deadline := at.Add(time.Hour)
	s := session{Subject: sub, Epoch: epoch, Until: deadline, Refresh: random(), CSRF: random(), LoginNonce: random(), VerifyBy: at.Add(time.Minute)}
	k := put(s)
	pending := put(session{State: random(), Until: deadline})
	s.Bridge = "https://sub.demo.test"
	bridge := put(s)
	raw, err := os.ReadFile(filepath.Join(dir, "sessions.v1"))
	if err != nil {
		t.Fatal(err)
	}
	for _, text := range []string{k, sub, s.Refresh, s.CSRF, route.Secret} {
		if bytes.Contains(raw, []byte(text)) {
			t.Fatal("plaintext in snapshot")
		}
	}
	a = start()
	if a.get(pending, false).State != "" || a.get(bridge, false).Subject != "" {
		t.Fatal("temporary flow persisted")
	}
	got := a.get(k, false)
	_, current := a.binding(sub)
	if got.Refresh != s.Refresh || got.Epoch != current || got.Epoch == epoch || got.VerifyBy.IsZero() || got.VerifyBy.After(at) || !got.Until.Equal(deadline) {
		t.Fatal("lost binding or renewal deadline")
	}
	project(a, 1)
	project(a, 2, route)
	a = start()
	if a.get(k, false).Subject != "" {
		t.Fatal("withdrawn grant revived")
	}
	s = session{Subject: "admin", Until: deadline, Refresh: random()}
	k = put(s)
	a.get(k, true)
	a = start()
	if a.get(k, false).Subject != "" {
		t.Fatal("logout lost")
	}
	k = put(s)
	if err := a.pruneLocked(deadline); err != nil {
		t.Fatal(err)
	}
	a = start()
	if a.get(k, false).Subject != "" {
		t.Fatal("expired grant revived")
	}
	k = put(s)
	base.Routes[0].Secret = random()
	a = start()
	if a.get(k, false).Subject != "" {
		t.Fatal("changed route restored")
	}
}
