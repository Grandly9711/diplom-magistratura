//go:build linux

package executorpolicyfile

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"syscall"
	"time"

	"pipeline-tool/internal/aprime/adapters/strictjson"
)

// FileCheckpoint owns one pre-provisioned 0700 directory with 0600 head.json and
// lock files. It never initializes missing state or uses PostgreSQL. Protection
// assumes the filesystem/owner is trusted; restoring that whole state is not fenced.
type FileCheckpoint struct{ directory string }

var headDigest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// OpenCheckpoint validates operator provisioning without creating or resetting
// state. A symlink, foreign owner, broad permissions or missing head/lock refuses.
func OpenCheckpoint(directory string) (*FileCheckpoint, error) {
	if !filepath.IsAbs(directory) || filepath.Clean(directory) != directory || securePath(directory, true) != nil || securePath(filepath.Join(directory, "lock"), false) != nil || securePath(filepath.Join(directory, "head.json"), false) != nil {
		return nil, ErrSource
	}
	return &FileCheckpoint{directory}, nil
}

// Accept locks across processes, rereads the floor and durably advances before
// policy may return. Same revision/digest reconfirms durability; forks, rollback
// and missing state refuse. A persistence error grants no policy.
func (c *FileCheckpoint) Accept(ctx context.Context, head Head) error {
	if c == nil || head.PolicyID == "" || head.Revision < 1 || !headDigest.MatchString(head.Digest) || securePath(c.directory, true) != nil {
		return ErrSource
	}
	lock, err := os.OpenFile(filepath.Join(c.directory, "lock"), os.O_RDWR|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if err != nil {
		return ErrSource
	}
	defer lock.Close()
	if secureFile(lock, false) != nil {
		return ErrSource
	}
	for {
		if err = syscall.Flock(int(lock.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); err == nil {
			break
		}
		if err != syscall.EWOULDBLOCK && err != syscall.EAGAIN {
			return ErrSource
		}
		select {
		case <-ctx.Done():
			return ErrSource
		case <-time.After(10 * time.Millisecond):
		}
	}
	defer syscall.Flock(int(lock.Fd()), syscall.LOCK_UN)
	if ctx.Err() != nil || securePath(filepath.Join(c.directory, "head.json"), false) != nil {
		return ErrSource
	}
	data, err := readRegular(filepath.Join(c.directory, "head.json"), 4096)
	var previous Head
	if err != nil || strictjson.Decode(data, &previous, 4096) != nil || previous.PolicyID != head.PolicyID || previous.Revision < 1 || !headDigest.MatchString(previous.Digest) || head.Revision < previous.Revision || head.Revision == previous.Revision && head.Digest != previous.Digest {
		return ErrSource
	}
	if head.Revision == previous.Revision {
		// Reconfirm durability even after a prior uncertain rename/directory sync
		// or an operator's initial provisioning. Seeing the name is not fsync.
		f, err := os.OpenFile(filepath.Join(c.directory, "head.json"), os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
		if err != nil {
			return ErrSource
		}
		defer f.Close()
		if secureFile(f, false) != nil || f.Sync() != nil {
			return ErrSource
		}
		dir, err := os.Open(c.directory)
		if err != nil {
			return ErrSource
		}
		defer dir.Close()
		if dir.Sync() != nil || ctx.Err() != nil {
			return ErrSource
		}
		return nil
	}
	data, err = json.Marshal(head)
	if err != nil {
		return ErrSource
	}
	f, err := os.CreateTemp(c.directory, ".head-*")
	if err != nil {
		return ErrSource
	}
	name := f.Name()
	defer os.Remove(name)
	defer f.Close()
	if f.Chmod(0600) != nil {
		return ErrSource
	}
	if n, err := f.Write(data); err != nil || n != len(data) {
		return ErrSource
	}
	if f.Sync() != nil || f.Close() != nil || ctx.Err() != nil {
		return ErrSource
	}
	if os.Rename(name, filepath.Join(c.directory, "head.json")) != nil {
		return ErrSource
	}
	dir, err := os.Open(c.directory)
	if err != nil {
		return ErrSource
	}
	defer dir.Close()
	if dir.Sync() != nil || ctx.Err() != nil {
		return ErrSource
	}
	return nil
}

func securePath(path string, directory bool) error {
	s, err := os.Lstat(path)
	if err != nil || s.Mode()&os.ModeSymlink != 0 {
		return ErrSource
	}
	return secureInfo(s, directory)
}
func secureFile(f *os.File, directory bool) error {
	s, err := f.Stat()
	if err != nil {
		return ErrSource
	}
	return secureInfo(s, directory)
}
func secureInfo(s os.FileInfo, directory bool) error {
	stat, ok := s.Sys().(*syscall.Stat_t)
	mode := os.FileMode(0600)
	if directory {
		mode = 0700
	}
	if !ok || stat.Uid != uint32(os.Geteuid()) || s.Mode().Perm() != mode || s.IsDir() != directory || !directory && !s.Mode().IsRegular() {
		return ErrSource
	}
	return nil
}

func readRegular(path string, limit int64) ([]byte, error) {
	f, err := os.OpenFile(path, os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if err != nil {
		return nil, ErrSource
	}
	defer f.Close()
	s, err := f.Stat()
	if err != nil || !s.Mode().IsRegular() || s.Size() > limit {
		return nil, ErrSource
	}
	data, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(data)) > limit {
		return nil, ErrSource
	}
	return data, nil
}
