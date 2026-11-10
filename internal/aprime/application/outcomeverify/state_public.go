package outcomeverify

import (
	obs "pipeline-tool/internal/aprime/application/observation"
	"time"
)

// ValidAt shares the unchanged signed key-state policy with explicit versioned
// consumers. Callers must actually authenticate this state first; data alone
// never establishes authority or knowledge of an unseen newer snapshot.
func (d KeyState) ValidAt(a StateAnchor, scope obs.Scope, at time.Time, maxAge int64) bool {
	return d.valid(a, scope, at, maxAge)
}
