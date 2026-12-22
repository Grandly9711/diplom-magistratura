//go:build unix

package podoutcomeverify

import (
	"os"
	"syscall"
)

// A substituted FIFO must not block the regular-file check at open. Symlinks
// used by read-only projected volumes can still resolve to regular files.
const publicReadFlags = os.O_RDONLY | syscall.O_NONBLOCK
