package observationstore

import (
	"context"
	"slices"

	outcome "pipeline-tool/internal/aprime/application/outcomepreparation"
)

// ReadAbsenceOutcome resolves one scoped qualified terminal proof, journal,
// selected exact bytes and frozen intake context through one RC SQL statement.
// It performs no data write or crypto; callers must re-verify independently.
func (s *Store) ReadAbsenceOutcome(ctx context.Context, id string) (outcome.Snapshot, error) {
	var wire struct {
		outcome.Snapshot
		Current  currentWire
		Template []byte
	}
	if err := s.queryBounded(ctx, "SELECT pipeline_api.read_absence_outcome($1::uuid)", &wire, 5<<20, id); err != nil || len(wire.Current.ResponseBody) == 0 || len(wire.Current.ResponseBody) > 1048576 || len(wire.Template) == 0 || len(wire.Template) > 1048576 {
		return outcome.Snapshot{}, ErrStore
	}
	wire.Snapshot.Current = wire.Current.current()
	wire.Context.Intent.Template = slices.Clone(wire.Template)
	return wire.Snapshot, nil
}
