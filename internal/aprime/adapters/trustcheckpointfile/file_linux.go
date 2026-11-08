//go:build linux

package trustcheckpointfile

import (
	"context"
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"syscall"
	"time"

	"pipeline-tool/internal/aprime/adapters/strictjson"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// File owns an explicit preprovisioned 0700 directory and regular 0600 head/lock
// under the effective UID. Missing/unsafe state refuses; there is no initializer
// or fallback to a process-local cache. Trusted ancestors/owner are required.
type File struct{ directory string }

// Open validates provisioning without creating or resetting a floor. The
// application authenticates both stored state signatures under independent roots.
func Open(directory string) (*File, error) {
	if !filepath.IsAbs(directory) || filepath.Clean(directory) != directory || securePath(directory, true) != nil || securePath(filepath.Join(directory, "head.json"), false) != nil || securePath(filepath.Join(directory, "lock"), false) != nil {
		return nil, current.ErrCurrent
	}
	return &File{directory}, nil
}

// Update keeps flock through the callback, exact sequence/time checks and
// fsync/rename/directory-fsync. It returns zero on cancellation or uncertain I/O,
// including after rename. A deny possibly installed is never rolled back.
func (f *File) Update(ctx context.Context, change func(context.Context, current.Head) (current.Head, error)) (current.Head, error) {
	return f.update(ctx, change, false)
}

// Restore installs only a separately authenticated forward head under the same
// lock/durability protocol. Equal sequence requires identical canonical bytes;
// missing state, foreign enrollment and backward sequence/time still refuse.
func (f *File) Restore(ctx context.Context, change func(context.Context, current.Head) (current.Head, error)) (current.Head, error) {
	return f.update(ctx, change, true)
}

func (f *File) update(ctx context.Context, change func(context.Context, current.Head) (current.Head, error), restore bool) (current.Head, error) {
	if f == nil || change == nil || securePath(f.directory, true) != nil {
		return current.Head{}, current.ErrCurrent
	}
	lock, err := os.OpenFile(filepath.Join(f.directory, "lock"), os.O_RDWR|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if err != nil {
		return current.Head{}, current.ErrCurrent
	}
	defer lock.Close()
	if secureFile(lock, false) != nil {
		return current.Head{}, current.ErrCurrent
	}
	for {
		err = syscall.Flock(int(lock.Fd()), syscall.LOCK_EX|syscall.LOCK_NB)
		if err == nil {
			break
		}
		if err != syscall.EWOULDBLOCK && err != syscall.EAGAIN {
			return current.Head{}, current.ErrCurrent
		}
		select {
		case <-ctx.Done():
			return current.Head{}, current.ErrCurrent
		case <-time.After(10 * time.Millisecond):
		}
	}
	defer syscall.Flock(int(lock.Fd()), syscall.LOCK_UN)
	if ctx.Err() != nil || securePath(filepath.Join(f.directory, "head.json"), false) != nil {
		return current.Head{}, current.ErrCurrent
	}
	data, err := readRegular(filepath.Join(f.directory, "head.json"), 65536)
	var old current.Head
	if err != nil || strictjson.Decode(data, &old, 65536) != nil {
		return current.Head{}, current.ErrCurrent
	}
	next, err := change(ctx, cloneHead(old))
	if err != nil || ctx.Err() != nil || old.Sequence < 1 || old.Sequence == math.MaxInt64 || next.Sequence >= math.MaxInt64 || (!restore && next.Sequence != old.Sequence+1) || (restore && next.Sequence < old.Sequence) || next.Version != old.Version || next.CheckpointID != old.CheckpointID || next.EnrollmentID != old.EnrollmentID || next.CheckedAt.IsZero() || next.CheckedAt.Before(old.CheckedAt) {
		return current.Head{}, current.ErrCurrent
	}
	if restore && next.Sequence == old.Sequence {
		a, e := (Codec{}).HeadDigest(old)
		b, failure := (Codec{}).HeadDigest(next)
		if e != nil || failure != nil || a != b {
			return current.Head{}, current.ErrCurrent
		}
	}
	next.CheckedAt = next.CheckedAt.UTC()
	data, err = json.Marshal(next)
	if err != nil || len(data) > 65536 {
		return current.Head{}, current.ErrCurrent
	}
	file, err := os.CreateTemp(f.directory, ".head-*")
	if err != nil {
		return current.Head{}, current.ErrCurrent
	}
	defer os.Remove(file.Name())
	defer file.Close()
	if file.Chmod(0600) != nil {
		return current.Head{}, current.ErrCurrent
	}
	if n, err := file.Write(data); err != nil || n != len(data) {
		return current.Head{}, current.ErrCurrent
	}
	if file.Sync() != nil || file.Close() != nil || ctx.Err() != nil {
		return current.Head{}, current.ErrCurrent
	}
	if os.Rename(file.Name(), filepath.Join(f.directory, "head.json")) != nil {
		return current.Head{}, current.ErrCurrent
	}
	dir, err := os.Open(f.directory)
	if err != nil {
		return current.Head{}, current.ErrCurrent
	}
	defer dir.Close()
	if dir.Sync() != nil || ctx.Err() != nil {
		return current.Head{}, current.ErrCurrent
	}
	return cloneHead(next), nil
}
