//go:build !unix

package secureprofile

import "os"

const profileReadFlags = os.O_RDONLY
