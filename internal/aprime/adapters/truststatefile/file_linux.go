//go:build linux

// Package truststatefile installs public state bundles in a preprovisioned
// operator-owned monotonic stream. The filesystem/owner and initial floor are
// trusted; restoring the entire directory is outside this protection.
package truststatefile

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"syscall"
	"time"

	"pipeline-tool/internal/aprime/adapters/strictjson"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

// File owns one explicit 0700 directory and its 0600 lock/head.json. It neither
// initializes a missing stream nor discovers/fetches trust. Open requires the
// current effective UID, regular files, no leaf symlinks or hard links.
type File struct {
	directory    string
	witnessUntil time.Time
}

// Open checks operator provisioning; malformed/missing state never resets a
// revision floor. Caller retains responsibility for trusted path ancestors.
func Open(directory string) (*File, error) {
	if !filepath.IsAbs(directory) || filepath.Clean(directory) != directory || securePath(directory, true) != nil || securePath(filepath.Join(directory, "lock"), false) != nil || securePath(filepath.Join(directory, "head.json"), false) != nil {
		return nil, pub.ErrPublication
	}
	return &File{directory: directory}, nil
}

// OpenWitnessPublisher binds the v2 publisher sink to the operator's Witness
// registration deadline. Only a newer revision of the same enrolled stream
// may extend that deadline. The publisher still authenticates each envelope.
func OpenWitnessPublisher(directory string, rootNotAfter time.Time) (*File, error) {
	if rootNotAfter.IsZero() {
		return nil, pub.ErrPublication
	}
	file, err := Open(directory)
	if err != nil {
		return nil, err
	}
	file.witnessUntil = rootNotAfter
	return file, nil
}

// Install serializes processes with flock, compares the same stream/key/root
// and monotonic epoch/revision, then durably replaces the file. Same revision
// requires identical whole bundle bytes and reconfirms durability. A fork,
// registration rollback or uncertain persistence returns failure.
// The application must actually authenticate the bundle before calling here.
func (f *File) Install(ctx context.Context, next pub.Publication) error {
	if f == nil || next.State.Revision < 1 || next.State.Epoch < 1 || (next.State.Status != "revoked" && next.State.Status != "suspected") || next.Anchor.MinimumRevision != next.State.Revision || next.Anchor.MinimumEpoch != next.State.Epoch || len(next.Envelope) == 0 || len(next.Envelope) > 16384 || securePath(f.directory, true) != nil {
		return pub.ErrPublication
	}
	lock, err := os.OpenFile(filepath.Join(f.directory, "lock"), os.O_RDWR|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if err != nil {
		return pub.ErrPublication
	}
	defer lock.Close()
	if secureFile(lock, false) != nil {
		return pub.ErrPublication
	}
	for {
		err = syscall.Flock(int(lock.Fd()), syscall.LOCK_EX|syscall.LOCK_NB)
		if err == nil {
			break
		}
		if err != syscall.EWOULDBLOCK && err != syscall.EAGAIN {
			return pub.ErrPublication
		}
		select {
		case <-ctx.Done():
			return pub.ErrPublication
		case <-time.After(10 * time.Millisecond):
		}
	}
	defer syscall.Flock(int(lock.Fd()), syscall.LOCK_UN)
	if ctx.Err() != nil || securePath(filepath.Join(f.directory, "head.json"), false) != nil {
		return pub.ErrPublication
	}
	data, err := readRegular(filepath.Join(f.directory, "head.json"), 65536)
	var old pub.Publication
	if err != nil || strictjson.Decode(data, &old, 65536) != nil || !sameStream(old, next) || !f.acceptsRegistration(old, next) || old.State.Revision < 1 || old.State.Epoch < 1 || next.State.Revision < old.State.Revision || next.State.Epoch < old.State.Epoch {
		return pub.ErrPublication
	}
	want, err := json.Marshal(next)
	if err != nil || len(want) > 65536 {
		return pub.ErrPublication
	}
	if next.State.Revision == old.State.Revision {
		previous, err := json.Marshal(old)
		if err != nil || !bytes.Equal(previous, want) {
			return pub.ErrPublication
		}
		file, err := os.OpenFile(filepath.Join(f.directory, "head.json"), os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
		if err != nil {
			return pub.ErrPublication
		}
		defer file.Close()
		if secureFile(file, false) != nil || file.Sync() != nil {
			return pub.ErrPublication
		}
		return syncDirectory(ctx, f.directory)
	}
	file, err := os.CreateTemp(f.directory, ".head-*")
	if err != nil {
		return pub.ErrPublication
	}
	defer os.Remove(file.Name())
	defer file.Close()
	if file.Chmod(0600) != nil {
		return pub.ErrPublication
	}
	if n, err := file.Write(want); err != nil || n != len(want) {
		return pub.ErrPublication
	}
	if file.Sync() != nil || file.Close() != nil || ctx.Err() != nil {
		return pub.ErrPublication
	}
	if os.Rename(file.Name(), filepath.Join(f.directory, "head.json")) != nil {
		return pub.ErrPublication
	}
	return syncDirectory(ctx, f.directory)
}

func sameStream(a, b pub.Publication) bool {
	x, y := a.State, b.State
	p, q := a.Anchor, b.Anchor
	return x.Version == y.Version && x.SnapshotID == y.SnapshotID && x.ScopeID == y.ScopeID && x.ControlDomainID == y.ControlDomainID && x.Scope == y.Scope && x.Purpose == y.Purpose && x.KeyID == y.KeyID && x.KeyDigest == y.KeyDigest && x.BundleDigest == y.BundleDigest &&
		p.SnapshotID == q.SnapshotID && p.ScopeID == q.ScopeID && p.ControlDomainID == q.ControlDomainID && p.Purpose == q.Purpose && p.RootKeyDigest == q.RootKeyDigest && p.RootNotBefore.Equal(q.RootNotBefore)
}

func (f *File) acceptsRegistration(old, next pub.Publication) bool {
	before, after := old.Anchor.RootNotAfter, next.Anchor.RootNotAfter
	if f.witnessUntil.IsZero() {
		return before.Equal(after)
	}
	if next.State.Purpose != "observation_witness" || next.Anchor.Purpose != next.State.Purpose || !after.Equal(f.witnessUntil) {
		return false
	}
	return before.Equal(after) || after.After(before) && next.State.Revision > old.State.Revision
}

func syncDirectory(ctx context.Context, path string) error {
	d, err := os.Open(path)
	if err != nil {
		return pub.ErrPublication
	}
	defer d.Close()
	if d.Sync() != nil || ctx.Err() != nil {
		return pub.ErrPublication
	}
	return nil
}

// Read captures a single complete public head without taking a writable lock or
// modifying revision/TTL. Atomic publisher rename supplies one version. This
// read-only feed path checks file/transport shape, not root/latest authority;
// every consumer must actually authenticate the returned envelope at adoption.
func (f *File) Read(ctx context.Context) ([]byte, error) {
	if f == nil || ctx.Err() != nil || securePath(f.directory, true) != nil {
		return nil, pub.ErrPublication
	}
	file, err := os.OpenFile(filepath.Join(f.directory, "head.json"), os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if err != nil {
		return nil, pub.ErrPublication
	}
	defer file.Close()
	if secureFile(file, false) != nil {
		return nil, pub.ErrPublication
	}
	info, err := file.Stat()
	if err != nil || info.Size() > 65536 {
		return nil, pub.ErrPublication
	}
	b, err := io.ReadAll(io.LimitReader(file, 65537))
	var p pub.Publication
	if err != nil || ctx.Err() != nil || len(b) == 0 || len(b) > 65536 || strictjson.Decode(b, &p, 65536) != nil || len(p.Envelope) == 0 || len(p.Envelope) > 16384 {
		return nil, pub.ErrPublication
	}
	return b, nil
}
