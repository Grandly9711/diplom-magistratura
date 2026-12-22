package observationstore

import (
	"context"

	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
)

// storedWire is the database JSON shape for one saved witness observation. It keeps
// original payload and envelope bytes beside their digests, receipt and projected
// Kubernetes identity. A consumer verifies the bytes before using the projection as
// evidence.
type storedWire struct {
	Context                                               obs.Context
	Payload, Envelope                                     []byte
	PayloadDigest, SignatureDigest                        string
	Receipt                                               obs.Receipt
	Verdict, Presence, UID, ResourceVersion, ActualDigest string
}

func (w storedWire) stored() obs.Stored {
	normalize(&w.Context)
	w.Receipt.ReceivedAt = w.Receipt.ReceivedAt.UTC()
	return obs.Stored{Context: w.Context, Signed: obs.Signed{Payload: w.Payload, Envelope: w.Envelope, PayloadDigest: w.PayloadDigest, SignatureDigest: w.SignatureDigest}, Receipt: w.Receipt, Verdict: w.Verdict, Presence: w.Presence, UID: w.UID, ResourceVersion: w.ResourceVersion, ActualDigest: w.ActualDigest}
}

// capturedStore selects the collector path that also retains the exact Kubernetes
// response body. The embedded Store supplies the enrolled database connection for
// submitting the observation.
type capturedStore struct{ *Store }

// currentWire joins the latest round number and request identity to a stored observation
// and its separately captured response body. The adapter reconstructs the matching input
// used to reassess that round.
type currentWire struct {
	Round        int64
	RequestID    string
	Saved        storedWire
	ResponseBody []byte
}

func (w currentWire) current() match.Current {
	return match.Current{Round: w.Round, RequestID: w.RequestID, Stored: w.Saved.stored(), ResponseBody: w.ResponseBody}
}

// Captured selects the explicit body-preserving collector capability. It never
// falls back to the older body-less API on missing schema, error or lost reply.
// SQL still authenticates the Witness LOGIN; Controller cannot use this method.
func (s *Store) Captured() obs.CollectorStore { return capturedStore{s} }

// Submit records the signed observation and bounded, nonempty response body through the
// capture procedure. It returns the procedure's receipt on success. A missing body or a
// failed database call yields no usable receipt.
func (s capturedStore) Submit(ctx context.Context, signed obs.Signed) (obs.Receipt, error) {
	if len(signed.ResponseBody) == 0 || len(signed.ResponseBody) > 1048576 {
		return obs.Receipt{}, ErrStore
	}
	vid, err := uuid()
	if err != nil {
		return obs.Receipt{}, err
	}
	eid, err := uuid()
	if err != nil {
		return obs.Receipt{}, err
	}
	m := signed.Message
	q, n := m.Challenge, m.Snapshot
	var receipt obs.Receipt
	err = s.query(ctx, `SELECT pipeline_api.submit_captured_observation($1::uuid,$2::uuid,$3::uuid,$4::uuid,$5::text,$6::text,$7::text,$8::text,$9::text,$10::timestamptz,$11::bytea,$12::bytea,$13::text,$14::bytea)`, &receipt, q.RequestID, m.KeyID, vid, eid, q.Nonce, n.Presence, n.UID, n.ResourceVersion, n.ResponseDigest, n.ObservedAt, signed.Payload, signed.Envelope, signed.SignatureDigest, signed.ResponseBody)
	receipt.ReceivedAt = receipt.ReceivedAt.UTC()
	return receipt, err
}

// Current reads one locked, latest-issued round through the Controller gateway.
// Pending/body-less rounds are errors; callers cannot supply an older proof ID.
// The result is detached metadata, not a durable selection/finalization token.
func (s *Store) Current(ctx context.Context, attempt string) (match.Current, error) {
	var wire currentWire
	if err := s.queryBounded(ctx, "SELECT pipeline_api.read_current_observation($1::uuid)", &wire, 3<<20, attempt); err != nil || len(wire.ResponseBody) == 0 || len(wire.ResponseBody) > 1048576 {
		return match.Current{}, ErrStore
	}
	return wire.current(), nil
}
