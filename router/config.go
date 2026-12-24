package main

import (
	"bytes"
	"encoding/json"
	"io"
	"net/url"
	"regexp"
	"slices"
	"strings"
)

func valid(c Config) bool {
	u, e := url.Parse(c.Origin)
	if e != nil || u.Host == "" || c.Origin != "https://"+u.Host || !strings.HasPrefix(c.Issuer, "https://") || c.Users == "" || c.Admins == "" || c.Users == c.Admins || c.ClientSecret == "" {
		return false
	}
	seen := map[string]bool{"": true}
	admin := false
	for _, r := range c.Routes {
		if !regexp.MustCompile("^[a-z][a-z0-9]{0,23}$").MatchString(r.ID) || strings.TrimSpace(r.Subject) == "" || !regexp.MustCompile("^[a-zA-Z0-9_-]{32,128}$").MatchString(r.Secret) {
			return false
		}
		prefix := "arc-" + r.ID
		if r.ID == c.Admin {
			admin = r.Ready
			prefix = "arc"
		}
		if r.Target != "http://arc-controller."+prefix+"-controller.svc:8080" {
			return false
		}
		for _, k := range []string{r.ID, r.Subject, r.Target, r.Secret} {
			if seen[k] {
				return false
			}
			seen[k] = true
		}
	}
	return admin
}

// encoding/json normally accepts duplicate and case-folded keys. Reject them
// before decoding the mounted projection, including inside each route.
func decode(r io.Reader, c *Config) bool {
	raw, err := io.ReadAll(io.LimitReader(r, 1<<20))
	if err != nil || len(raw) >= 1<<20 {
		return false
	}
	d := json.NewDecoder(bytes.NewReader(raw))
	var object func(bool) bool
	object = func(root bool) bool {
		t, err := d.Token()
		if err != nil || t != json.Delim('{') {
			return false
		}
		allowed := []string{"ID", "Subject", "Target", "Secret", "Ready"}
		if root {
			allowed = []string{"Issuer", "Origin", "ClientSecret", "Users", "Admins", "Admin", "Routes"}
		}
		seen := map[string]bool{}
		for d.More() {
			token, err := d.Token()
			k, ok := token.(string)
			if err != nil || !ok || seen[k] || !slices.Contains(allowed, k) {
				return false
			}
			seen[k] = true
			v, err := d.Token()
			if err != nil {
				return false
			}
			switch k {
			case "Routes":
				if v != json.Delim('[') {
					return false
				}
				for d.More() {
					if !object(false) {
						return false
					}
				}
				if end, e := d.Token(); e != nil || end != json.Delim(']') {
					return false
				}
			case "Ready":
				if _, ok := v.(bool); !ok {
					return false
				}
			default:
				if _, ok := v.(string); !ok {
					return false
				}
			}
		}
		end, e := d.Token()
		return len(seen) == len(allowed) && e == nil && end == json.Delim('}')
	}
	return object(true) && json.Unmarshal(raw, c) == nil && valid(*c)
}
