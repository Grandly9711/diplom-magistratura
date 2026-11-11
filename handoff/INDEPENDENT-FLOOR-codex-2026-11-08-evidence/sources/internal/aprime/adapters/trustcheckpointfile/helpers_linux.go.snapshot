//go:build linux

package trustcheckpointfile

import (
	"io"
	"os"
	"syscall"

	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

func securePath(path string, directory bool) error {
	s, err := os.Lstat(path)
	if err != nil || s.Mode()&os.ModeSymlink != 0 {
		return current.ErrCurrent
	}
	return secureInfo(s, directory)
}
func secureFile(f *os.File, directory bool) error {
	s, err := f.Stat()
	if err != nil {
		return current.ErrCurrent
	}
	return secureInfo(s, directory)
}
func secureInfo(s os.FileInfo, directory bool) error {
	stat, ok := s.Sys().(*syscall.Stat_t)
	mode := os.FileMode(0600)
	if directory {
		mode = 0700
	}
	if !ok || stat.Uid != uint32(os.Geteuid()) || s.Mode().Perm() != mode || s.IsDir() != directory || !directory && (!s.Mode().IsRegular() || stat.Nlink != 1) {
		return current.ErrCurrent
	}
	return nil
}

func readRegular(path string, limit int64) ([]byte, error) {
	f, err := os.OpenFile(path, os.O_RDONLY|syscall.O_NOFOLLOW|syscall.O_NONBLOCK, 0)
	if err != nil {
		return nil, current.ErrCurrent
	}
	defer f.Close()
	s, err := f.Stat()
	if err != nil || !s.Mode().IsRegular() || s.Size() > limit {
		return nil, current.ErrCurrent
	}
	data, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(data)) > limit {
		return nil, current.ErrCurrent
	}
	return data, nil
}
