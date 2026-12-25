package main

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/sha256"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"time"
)

// One writer (Recreate). All operations are serialized by router.mu.
// The snapshot includes only completed, refreshable workspace sessions.
type savedSession struct {
	Grant   session
	Binding [32]byte
}
type sessionFile struct {
	dir    string
	box    cipher.AEAD
	grants map[string]savedSession
}

func (a *router) bindingDigest(r Route) [32]byte {
	b, _ := json.Marshal([]any{a.Origin, a.Issuer, a.Users, a.Admins, a.Admin, a.isolated, r})
	return sha256.Sum256(b)
}

func (a *router) restore(dir string, key []byte) error {
	if len(key) != 32 {
		return errors.New("missing session encryption key")
	}
	block, err := aes.NewCipher(key)
	if err != nil {
		return err
	}
	box, err := cipher.NewGCMWithRandomNonce(block)
	if err != nil {
		return err
	}
	f := &sessionFile{dir, box, make(map[string]savedSession)}
	a.mu.Lock()
	defer a.mu.Unlock()
	raw, err := os.ReadFile(filepath.Join(dir, "sessions.v1"))
	if err != nil && !os.IsNotExist(err) {
		return err
	}
	if err == nil {
		data, err := box.Open(nil, nil, raw, []byte("arc-router-v1"))
		if err != nil {
			return err
		}
		if err = json.Unmarshal(data, &f.grants); err != nil {
			return err
		}
	}
	for k, entry := range f.grants {
		s := entry.Grant
		r, epoch := a.bindingLocked(s.Subject)
		if !s.Until.After(time.Now()) || s.Refresh == "" || s.Bridge != "" || !r.Ready || entry.Binding != a.bindingDigest(r) {
			delete(f.grants, k)
			continue
		}
		// The first protected request must rotate and verify the grant, including
		// current group claims. Keep the original cookie and absolute deadline.
		s.Epoch = epoch
		s.VerifyBy = time.Unix(1, 0)
		b, _ := json.Marshal(s)
		if err = a.store.Commit(k, b, s.Until); err != nil {
			return err
		}
	}
	a.sessions = f
	return f.save()
}

func (f *sessionFile) save() error {
	data, err := json.Marshal(f.grants)
	if err != nil {
		return err
	}
	blob := f.box.Seal(nil, nil, data, []byte("arc-router-v1"))
	file, err := os.CreateTemp(f.dir, ".sessions-")
	if err != nil {
		return err
	}
	defer os.Remove(file.Name())
	if _, err = file.Write(blob); err == nil {
		err = file.Sync()
	}
	if e := file.Close(); err == nil {
		err = e
	}
	if err != nil {
		return err
	}
	if err = os.Rename(file.Name(), filepath.Join(f.dir, "sessions.v1")); err != nil {
		return err
	}
	dir, err := os.Open(f.dir)
	if err != nil {
		return err
	}
	defer dir.Close()
	return dir.Sync()
}

func (a *router) commitLocked(k string, s session) error {
	if f := a.sessions; f != nil && s.Refresh != "" && s.Bridge == "" {
		r, epoch := a.bindingLocked(s.Subject)
		if !r.Ready || epoch != s.Epoch || !s.Until.After(time.Now()) {
			return errors.New("stale session")
		}
		f.grants[k] = savedSession{s, a.bindingDigest(r)}
		if err := f.save(); err != nil {
			delete(f.grants, k)
			a.store.Delete(k)
			return err
		}
	}
	b, _ := json.Marshal(s)
	return a.store.Commit(k, b, s.Until)
}

func (a *router) pruneLocked(now time.Time) error {
	f := a.sessions
	if f == nil {
		return nil
	}
	dirty := false
	for k, entry := range f.grants {
		s := entry.Grant
		r, _ := a.bindingLocked(s.Subject)
		if !s.Until.After(now) || !r.Ready || entry.Binding != a.bindingDigest(r) {
			a.store.Delete(k)
			delete(f.grants, k)
			dirty = true
		}
	}
	if dirty {
		return f.save()
	}
	return nil
}
