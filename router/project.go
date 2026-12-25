package main

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net"
	"regexp"
	"time"
)

func verifyProject(ctx context.Context, socket, subject, stack, repository, id string) (string, error) {
	invalid := errors.New("invalid selection")
	if len(repository) > 150 || !regexp.MustCompile(`^[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+$`).MatchString(repository) || !regexp.MustCompile(`^[1-9][0-9]{0,18}$`).MatchString(id) {
		return "", invalid
	}
	conn, err := (&net.Dialer{Timeout: time.Second}).DialContext(ctx, "unix", socket)
	if err != nil {
		return "", err
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(20 * time.Second))
	if err = json.NewEncoder(conn).Encode(map[string]string{"subject": subject, "stack": stack, "repository": repository, "id": id}); err != nil {
		return "", err
	}
	var result map[string]string
	if json.NewDecoder(io.LimitReader(conn, 1024)).Decode(&result) != nil || result["repository"] != repository || result["id"] != id {
		return "", invalid
	}
	raw, err := json.Marshal(result)
	return string(raw), err
}

// The source companion serializes refreshes with background inventory updates.
func refreshInventory(ctx context.Context, subject, stack string) bool {
	conn, err := (&net.Dialer{Timeout: time.Second}).DialContext(ctx, "unix", "/inventory/selection.sock")
	if err != nil {
		return false
	}
	defer conn.Close()
	conn.SetDeadline(time.Now().Add(16 * time.Second))
	if json.NewEncoder(conn).Encode(map[string]string{"subject": subject, "stack": stack, "action": "refresh"}) != nil {
		return false
	}
	var result struct{ Refreshed bool }
	return json.NewDecoder(io.LimitReader(conn, 1024)).Decode(&result) == nil && result.Refreshed
}
