package main

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"os"
	"testing"
	"time"
)

func TestFleet(t *testing.T) {
	owner := Route{"owner", "owner-sub", "http://arc-controller.arc-controller.svc:8080", random(), true}
	a := &router{Config: Config{"https://demo.test", "https://issuer.test", "secret", "users", "admins", "owner", []Route{owner}}}
	id := "70000000-0000-0000-0000-000000000000"
	key := fmt.Sprintf("u%x", sha256.Sum256([]byte(id)))[:20]
	r := Route{key, id, "http://arc-controller.arc-" + key + "-controller.svc:8080", random(), true}
	file := t.TempDir() + "/routes.json"
	t.Setenv("ARC_PERSONAL_ROUTES", file)
	raw, _ := json.Marshal(snapshot{time.Now().Unix() - 1, []Route{r}})
	if err := os.WriteFile(file, raw, 0600); err != nil {
		t.Fatal(err)
	}
	ctxFleet, stop := context.WithCancel(context.Background())
	defer stop()
	initial := &router{Config: a.Config}
	initial.startFleet(ctxFleet)
	if initial.lookup(id) != r {
		t.Fatal("mounted routes missing on startup")
	}
	at := time.Now()
	load := func(n int, routes []Route) bool {
		now := at.Add(time.Duration(n) * time.Second)
		b, _ := json.Marshal(snapshot{now.Unix(), routes})
		return a.refresh(b, now)
	}
	if !load(0, []Route{r}) {
		t.Fatal("initial")
	}
	_, epoch := a.binding(id)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	a.streams = map[string]string{"stream": id}
	a.active = map[string]context.CancelFunc{"stream": cancel}
	if load(1, []Route{r, r}) || load(2, []Route{owner}) || !load(3, []Route{r}) || ctx.Err() != nil {
		t.Fatal("invalid update or needless interruption")
	}
	if !load(4, []Route{}) || ctx.Err() == nil || a.lookup(id).Ready {
		t.Fatal("withdrawal")
	}
	if !load(5, []Route{r}) {
		t.Fatal("restore")
	}
	if _, fresh := a.binding(id); fresh == epoch || fresh == "" {
		t.Fatal("session revived")
	}
	a.refresh(nil, at.Add(306*time.Second))
	if a.lookup(id).Ready || a.lookup(owner.Subject) != owner {
		t.Fatal("stale projection")
	}
}
