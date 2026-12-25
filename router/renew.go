package main

import (
	"context"
	"errors"
	"net"
	"net/http"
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
func (a *router) renewSession(k string) (session, int) {
	if k == "" {
		return session{}, http.StatusUnauthorized
	}
	lock := &a.renew[int(k[0])%len(a.renew)]
	lock.Lock()
	defer lock.Unlock()
	s := a.get(k, false)
	if s.Refresh == "" || s.Subject == "" || !s.Until.After(time.Now()) {
		return session{}, http.StatusUnauthorized
	}
	if time.Until(s.VerifyBy) >= 30*time.Second {
		return s, http.StatusOK
	}
	// Complete rotation even if the requesting tab closes.
	ctx, cancel := context.WithTimeout(context.Background(), 12*time.Second)
	defer cancel()
	t, err := a.oauth.TokenSource(ctx, &oauth2.Token{RefreshToken: s.Refresh}).Token()
	if err != nil {
		var remote *oauth2.RetrieveError
		var network net.Error
		if errors.As(err, &network) || (errors.As(err, &remote) && remote.Response != nil && (remote.Response.StatusCode == 429 || remote.Response.StatusCode >= 500)) {
			// Keep the grant while the issuer is unavailable. Never proxy a request
			// until the next rotation completes successfully.
			return session{}, http.StatusServiceUnavailable
		}
		a.get(k, true)
		return session{}, http.StatusUnauthorized
	}
	_, route, epoch, until, ok := a.verify(ctx, t, s.LoginNonce, s.Subject)
	if !ok || epoch != s.Epoch || !route.Ready || t.RefreshToken == "" || time.Until(until) <= 30*time.Second {
		a.get(k, true)
		return session{}, http.StatusUnauthorized
	}
	s.Refresh, s.VerifyBy = t.RefreshToken, until

	a.mu.Lock()
	defer a.mu.Unlock()
	if _, exists, _ := a.store.Find(k); !exists || a.epochs[s.Subject] != s.Epoch || !s.Until.After(time.Now()) {
		return session{}, http.StatusUnauthorized
	}
	if a.commitLocked(k, s) != nil {
		return session{}, http.StatusServiceUnavailable
	}
	return s, http.StatusOK
}
