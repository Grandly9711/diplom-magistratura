package observationstore

import (
	"context"

	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// PodPublicationDispatch uses the relay reader's dedicated scoped SQL gateway.
// The caller owns the connection and serializes its reads.
type PodPublicationDispatch struct {
	Store               *Store
	SnapshotID, Purpose string
}

// Confirmed returns the exact current pin only after the read transaction
// confirms. A committed pending result is distinct from a refused read.
func (s PodPublicationDispatch) Confirmed(ctx context.Context) (current.DeliveryPin, bool, error) {
	const query = "SELECT coalesce(pipeline_api.read_pod_trust_state_dispatch($1::uuid,$2::text),'null'::jsonb)"
	var pin *current.DeliveryPin
	if err := s.Store.confirmedJobQuery(ctx, query, &pin, s.SnapshotID, s.Purpose); err != nil {
		return current.DeliveryPin{}, false, err
	}
	if pin == nil {
		return current.DeliveryPin{}, false, nil
	}
	return *pin, true, nil
}
