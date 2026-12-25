package main

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"log"
	"os"
	"regexp"
	"time"
)

type snapshot struct {
	Issued int64
	Routes []Route
}

var uid = regexp.MustCompile("^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$")

// Keep static routes independent from the short-lived directory projection.
func (a *router) refresh(raw []byte, now time.Time) bool {
	var s snapshot
	ok := len(raw) < 1<<20 && json.Unmarshal(raw, &s) == nil && s.Routes != nil && s.Issued <= now.Unix() && now.Unix()-s.Issued < 300
	candidate := a.Config
	candidate.Routes = append(append([]Route{}, a.Config.Routes...), s.Routes...)
	if ok {
		ok = valid(candidate)
		for _, route := range s.Routes {
			sum := sha256.Sum256([]byte(route.Subject))
			if !uid.MatchString(route.Subject) || !route.Ready || route.ID != fmt.Sprintf("u%x", sum)[:20] {
				ok = false
				break
			}
		}
	}
	a.mu.Lock()
	defer a.mu.Unlock()
	if !ok || s.Issued <= a.last {
		if now.Unix()-a.last < 300 {
			return false
		}
		s = snapshot{}
	} else {
		a.last = s.Issued
	}
	if a.epochs == nil {
		a.epochs = map[string]string{}
	}
	next := map[string]Route{}
	for _, r := range s.Routes {
		next[r.Subject] = r
	}
	for subject, old := range a.dynamic {
		if next[subject] == old {
			continue
		}
		delete(a.epochs, subject)
		for key, who := range a.streams {
			if who == subject {
				if cancel := a.active[key]; cancel != nil {
					cancel()
				}
			}
		}
	}
	for subject := range next {
		if a.epochs[subject] == "" {
			a.epochs[subject] = random()
		}
	}
	a.dynamic = next
	if err := a.pruneLocked(now); err != nil {
		log.Fatal("session withdrawal failed")
	}
	return ok
}

func (a *router) startFleet(ctx context.Context) {
	file := os.Getenv("ARC_PERSONAL_ROUTES")
	if file == "" {
		return
	}
	read := func() {
		raw, _ := os.ReadFile(file)
		a.refresh(raw, time.Now())
	}
	read()
	go func() {
		ticker := time.NewTicker(3 * time.Second)
		defer ticker.Stop()
		for {
			select {
			case <-ctx.Done():
				return
			case <-ticker.C:
				read()
			}
		}
	}()
}

func (a *router) binding(sub string) (Route, string) {
	a.mu.Lock()
	defer a.mu.Unlock()
	return a.bindingLocked(sub)
}
func (a *router) bindingLocked(sub string) (Route, string) {
	for _, v := range a.Config.Routes {
		if v.Subject == sub {
			return v, ""
		}
	}
	return a.dynamic[sub], a.epochs[sub]
}
