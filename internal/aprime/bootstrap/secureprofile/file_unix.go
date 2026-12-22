//go:build unix

package secureprofile

import (
	"os"
	"syscall"
)

// Opening a substituted pipe must not block the regular-file check.
const profileReadFlags = os.O_RDONLY | syscall.O_NONBLOCK
