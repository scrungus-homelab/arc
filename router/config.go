package main

import (
	"net/url"
	"regexp"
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
		if !regexp.MustCompile("^[a-z][a-z0-9]{0,23}$").MatchString(r.ID) || len(r.Secret) < 32 {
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
