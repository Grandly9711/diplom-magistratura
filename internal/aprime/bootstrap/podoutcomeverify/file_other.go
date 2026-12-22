//go:build !unix

package podoutcomeverify

import "os"

const publicReadFlags = os.O_RDONLY
