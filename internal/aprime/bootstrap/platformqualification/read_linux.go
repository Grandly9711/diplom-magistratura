//go:build linux

package platformqualification

import (
	"io"
	"os"
	"syscall"

	q "pipeline-tool/internal/aprime/application/platformqualification"
)

// read refuses special/symlink inputs before a bounded read; opening an attacker
// supplied FIFO must not defeat the command's context deadline.
func read(path string, limit int) ([]byte, error) {
	f, err := os.OpenFile(path, os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if err != nil {
		return nil, q.ErrConfiguration
	}
	defer f.Close()
	s, err := f.Stat()
	if err != nil || !s.Mode().IsRegular() || s.Size() > int64(limit) {
		return nil, q.ErrConfiguration
	}
	b, err := io.ReadAll(io.LimitReader(f, int64(limit)+1))
	if err != nil || len(b) > limit {
		return nil, q.ErrConfiguration
	}
	return b, nil
}
