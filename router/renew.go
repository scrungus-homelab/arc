package main

import (
	"context"
	"encoding/json"
	"strings"
	"time"

	"github.com/coreos/go-oidc/v3/oidc"
	"golang.org/x/oauth2"
)

// Verify every new grant, including group claims. Refresh may omit the original
// nonce, but may never change it or move a session to a different subject.
func (a *router) verify(ctx context.Context, t *oauth2.Token, nonce, subject string) (*oidc.IDToken, Route, string, time.Time, bool) {
	raw, _ := t.Extra("id_token").(string)
	id, err := a.provider.Verifier(&oidc.Config{ClientID: "arc"}).Verify(ctx, raw)
	if err != nil || strings.TrimSpace(id.Subject) == "" || len(id.Audience) != 1 ||
		(subject != "" && id.Subject != subject) || ((subject == "" || id.Nonce != "") && id.Nonce != nonce) {
		return nil, Route{}, "", time.Time{}, false
	}
	var claims struct {
		Access     []string `json:"lab_access"`
		Authorized string   `json:"azp"`
	}
	if id.Claims(&claims) != nil || (claims.Authorized != "" && claims.Authorized != "arc") {
		return nil, Route{}, "", time.Time{}, false
	}
	user, admin := false, false
	for _, g := range claims.Access {
		user = user || g == a.Users
		admin = admin || g == a.Admins
	}
	route, epoch := a.binding(id.Subject)
	until := time.Now().Add(5 * time.Minute)
	for _, d := range []time.Time{id.Expiry, t.Expiry} {
		if d.Before(until) {
			until = d
		}
	}
	return id, route, epoch, until, user && admin == (route.ID == a.Admin) && until.After(time.Now())
}

// Serialize single-use refresh tokens across tabs. Never hold the route lock
// during network I/O. Logout and route withdrawal win over an in-flight grant.
func (a *router) renewSession(k string) (session, bool) {
	if k == "" {
		return session{}, false
	}
	lock := &a.renew[int(k[0])%len(a.renew)]
	lock.Lock()
	defer lock.Unlock()
	s := a.get(k, false)
	if s.Refresh == "" || s.Subject == "" || !s.Until.After(time.Now()) {
		return session{}, false
	}
	if time.Until(s.VerifyBy) >= 30*time.Second {
		return s, true
	}
	// Complete rotation even if the requesting tab closes.
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	t, err := a.oauth.TokenSource(ctx, &oauth2.Token{RefreshToken: s.Refresh}).Token()
	if err != nil {
		a.get(k, true)
		return session{}, false
	}
	_, route, epoch, until, ok := a.verify(ctx, t, s.LoginNonce, s.Subject)
	if !ok || epoch != s.Epoch || !route.Ready || t.RefreshToken == "" || time.Until(until) <= 30*time.Second {
		a.get(k, true)
		return session{}, false
	}
	s.Refresh, s.VerifyBy = t.RefreshToken, until
	b, _ := json.Marshal(s)
	a.mu.Lock()
	defer a.mu.Unlock()
	if _, exists, _ := a.store.Find(k); !exists || a.epochs[s.Subject] != s.Epoch || !s.Until.After(time.Now()) {
		return session{}, false
	}
	return s, a.store.Commit(k, b, s.Until) == nil
}
