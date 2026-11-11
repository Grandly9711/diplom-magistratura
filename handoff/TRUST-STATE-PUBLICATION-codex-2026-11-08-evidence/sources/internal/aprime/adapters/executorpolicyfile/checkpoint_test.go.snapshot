//go:build linux

package executorpolicyfile

import (
	"context"
	"os"
	"path/filepath"
	"syscall"
	"testing"
	"time"
)

func TestMissingBroadAndSymlinkCheckpointRefused(t *testing.T) {
	for _, fault := range []string{"missing", "permissions", "directory", "symlink-head", "symlink-lock"} {
		t.Run(fault, func(t *testing.T) {
			f := setup(t)
			switch fault {
			case "missing":
				os.Remove(filepath.Join(f.dir, "head.json"))
			case "permissions":
				os.Chmod(filepath.Join(f.dir, "head.json"), 0644)
			case "directory":
				os.Chmod(f.dir, 0755)
			case "symlink-head":
				os.Rename(filepath.Join(f.dir, "head.json"), filepath.Join(f.dir, "old"))
				os.Symlink("old", filepath.Join(f.dir, "head.json"))
			case "symlink-lock":
				os.Rename(filepath.Join(f.dir, "lock"), filepath.Join(f.dir, "old"))
				os.Symlink("old", filepath.Join(f.dir, "lock"))
			}
			if _, err := OpenCheckpoint(f.dir); err == nil {
				t.Fatal("unsafe checkpoint provisioning accepted")
			}
		})
	}
}

func TestBlockedCheckpointAndFIFOStopBoundedly(t *testing.T) {
	f := setup(t)
	lock, err := os.OpenFile(filepath.Join(f.dir, "lock"), os.O_RDWR, 0)
	if err != nil {
		t.Fatal(err)
	}
	defer lock.Close()
	if syscall.Flock(int(lock.Fd()), syscall.LOCK_EX) != nil {
		t.Fatal("flock")
	}
	defer syscall.Flock(int(lock.Fd()), syscall.LOCK_UN)
	ctx, cancel := context.WithTimeout(context.Background(), 50*time.Millisecond)
	defer cancel()
	if _, err := f.source.Current(ctx, f.command); err == nil {
		t.Fatal("locked floor ignored context")
	}
	os.Remove(f.path)
	if syscall.Mkfifo(f.path, 0600) != nil {
		t.Fatal("fifo")
	}
	done := make(chan error, 1)
	go func() { _, err := f.source.Current(context.Background(), f.command); done <- err }()
	select {
	case err := <-done:
		if err == nil {
			t.Fatal("FIFO capsule accepted")
		}
	case <-time.After(time.Second):
		t.Fatal("FIFO policy source blocked before regular-file check")
	}
}
