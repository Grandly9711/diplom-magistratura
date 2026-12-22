//go:build !linux

package trustcheckpointfile

import (
	"context"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// File represents the checkpoint store on systems outside the supported Linux durability
// profile. Open, Update and Restore return ErrCurrent so the consumer cannot acknowledge
// a checkpoint that this implementation cannot persist.
type File struct{}

// Restore never weakens the unsupported-platform persistence refusal.
func (*File) Restore(context.Context, func(context.Context, current.Head) (current.Head, error)) (current.Head, error) {
	return current.Head{}, current.ErrCurrent
}

// Open refuses unsupported platforms without a weaker persistence fallback.
func Open(string) (*File, error) { return nil, current.ErrCurrent }

// Update never confirms persistence on unsupported platforms.
func (*File) Update(context.Context, func(context.Context, current.Head) (current.Head, error)) (current.Head, error) {
	return current.Head{}, current.ErrCurrent
}
