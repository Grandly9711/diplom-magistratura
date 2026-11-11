//go:build linux

package truststatepublish

import (
	"os"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
	"syscall"
)

func privateFile(path string) error {
	s, err := os.Lstat(path)
	if err != nil || !s.Mode().IsRegular() || s.Mode().Perm() != 0600 {
		return pub.ErrPublication
	}
	st, ok := s.Sys().(*syscall.Stat_t)
	if !ok || st.Uid != uint32(os.Geteuid()) || st.Nlink != 1 {
		return pub.ErrPublication
	}
	return nil
}
