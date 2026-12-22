//go:build !linux

package truststatefile

import (
	"context"
	"time"

	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

// File represents the publication destination on platforms without the supported Linux
// locking and durability implementation. Opening, installing and reading fail with
// ErrPublication so callers cannot report a locally confirmed publication.
type File struct{}

// Open refuses unsupported platforms instead of weakening file durability.
func Open(string) (*File, error) { return nil, pub.ErrPublication }

// OpenWitnessPublisher refuses unsupported platforms before accepting a pin.
func OpenWitnessPublisher(string, time.Time) (*File, error) {
	return nil, pub.ErrPublication
}

// Install never confirms a publication on unsupported platforms.
func (*File) Install(context.Context, pub.Publication) error { return pub.ErrPublication }

// Read refuses unsupported file security instead of serving weaker public data.
func (*File) Read(context.Context) ([]byte, error) { return nil, pub.ErrPublication }
