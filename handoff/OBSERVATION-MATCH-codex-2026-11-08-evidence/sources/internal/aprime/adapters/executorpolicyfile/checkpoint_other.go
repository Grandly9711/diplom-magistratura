//go:build !linux

package executorpolicyfile

import "context"

// FileCheckpoint is unsupported outside the explicitly tested Linux profile.
// Construction and use fail closed rather than weakening lock/durability rules.
type FileCheckpoint struct{}

// OpenCheckpoint refuses provisioning outside the supported Linux profile.
func OpenCheckpoint(string) (*FileCheckpoint, error) { return nil, ErrSource }

// Accept never confirms a rollback floor on an unsupported platform.
func (*FileCheckpoint) Accept(context.Context, Head) error { return ErrSource }
func readRegular(string, int64) ([]byte, error)            { return nil, ErrSource }
