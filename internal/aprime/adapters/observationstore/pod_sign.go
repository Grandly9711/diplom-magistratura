package observationstore

import (
	"context"

	"github.com/jackc/pgx/v5"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	signing "pipeline-tool/internal/aprime/application/outcomesign"
)

// PodSigningStore owns one v2 signing transaction connection; inspector clock
// and independent head checks must use separate connections. SQL requires a
// separate enrolled signer and never grants it freeze/terminal/funding writes.
type PodSigningStore struct{ base *PodStore }

// ConnectPodSigning captures explicit current-store and verified mTLS identity
// paths. No provider call, role enrollment or credential discovery occurs.
func ConnectPodSigning(ctx context.Context, o Options, storeID string) (*PodSigningStore, error) {
	base, err := ConnectPod(ctx, o, storeID)
	if err != nil {
		return nil, signing.ErrSigning
	}
	return &PodSigningStore{base}, nil
}

// Close releases the connection without retrying an uncertain marker/acceptance.
func (s *PodSigningStore) Close(ctx context.Context) error {
	if s == nil {
		return nil
	}
	return s.base.Close(ctx)
}

// podSigningWire captures the inputs to one Pod signing decision from storage. It keeps
// the proof context, frozen bytes, any saved envelope and the count and limit of signing
// rounds together for rechecking.
type podSigningWire struct {
	Context                 podOutcomeWire
	Frozen                  freeze.FrozenPayload
	Envelope                []byte
	RoundsUsed, RoundsLimit int64
}

func (w podSigningWire) snapshot() (signing.PodSnapshot, error) {
	p, err := w.Context.snapshot()
	if err != nil || w.Frozen.PayloadType != freeze.PayloadType || len(w.Frozen.Payload) == 0 || len(w.Frozen.Payload) > freeze.MaxPayloadBytes || len(w.Envelope) > 2<<20 {
		return signing.PodSnapshot{}, signing.ErrSigning
	}
	return signing.PodSnapshot{Context: p, Frozen: w.Frozen, Envelope: w.Envelope, RoundsUsed: w.RoundsUsed, RoundsLimit: w.RoundsLimit}, nil
}
func (s *PodSigningStore) loadPodSigning(ctx context.Context, e signing.PodExpected, authority string, completion bool) (signing.PodSnapshot, error) {
	var w podSigningWire
	var err error
	if completion {
		err = s.base.base.queryBounded(ctx, "SELECT pipeline_api.load_pod_outcome_signature_completion($1::uuid,$2::uuid,$3::uuid)", &w, 5<<20, e.Outcome.FinalizationID, e.CommandID, authority)
	} else {
		err = s.base.base.queryBounded(ctx, "SELECT pipeline_api.load_pod_outcome_signing($1::uuid,$2::uuid)", &w, 5<<20, e.Outcome.FinalizationID, authority)
	}
	if err != nil {
		return signing.PodSnapshot{}, err
	}
	snapshot, err := w.snapshot()
	if err != nil || !s.base.certificates(snapshot.Context.Proof.Current.Context.DatabaseNow) {
		return signing.PodSnapshot{}, signing.ErrSigning
	}
	return snapshot, nil
}

// BeginPodOutcomeSigning verifies under RC locks, then commits a new marker and
// two-contact charge before returning New=true. A duplicate/lost marker COMMIT
// returns no grant. Existing accepted data is verified by check, with no charge.
func (s *PodSigningStore) BeginPodOutcomeSigning(ctx context.Context, e signing.PodExpected, authority string, check func(context.Context, signing.PodSnapshot) error) (signing.Start, error) {
	if s == nil || s.base == nil || s.base.base.conn == nil || check == nil {
		return signing.Start{}, ErrStore
	}
	tx, err := s.base.base.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return signing.Start{}, ErrStore
	}
	defer signingRollback(tx)
	snapshot, err := s.loadPodSigning(ctx, e, authority, false)
	if err != nil {
		return signing.Start{}, err
	}
	if err = check(ctx, snapshot); err != nil {
		return signing.Start{}, err
	}
	var start signing.Start
	if err = s.base.base.queryBounded(ctx, "SELECT pipeline_api.begin_pod_outcome_signature($1::uuid,$2::uuid,$3::uuid)", &start, 3<<20, e.Outcome.FinalizationID, e.CommandID, authority); err != nil {
		return signing.Start{}, err
	}
	if start.CommandID != e.CommandID || (start.New && len(start.Envelope) > 0) || (!start.New && len(start.Envelope) == 0) || ctx.Err() != nil {
		return signing.Start{}, ErrStore
	}
	if tx.Commit(ctx) != nil || ctx.Err() != nil {
		return signing.Start{}, ErrStore
	}
	if _, err := s.base.Now(ctx); err != nil {
		return signing.Start{}, signing.ErrSigning
	}
	return start, nil
}

// CompletePodOutcomeSigning holds current proof/authority and marker locks while
// run performs the bounded provider sequence. Refresh re-reads DB time and exact
// context in the SAME transaction for post-TLS/pre-write and post-KMS checks.
// Acceptance+audit commit once; error returns no envelope, leaving prior charges.
func (s *PodSigningStore) CompletePodOutcomeSigning(ctx context.Context, e signing.PodExpected, authority string, run func(context.Context, signing.PodSnapshot, func(context.Context) (signing.PodSnapshot, error)) ([]byte, error)) (signing.Result, error) {
	if s == nil || s.base == nil || s.base.base.conn == nil || run == nil {
		return signing.Result{}, ErrStore
	}
	tx, err := s.base.base.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return signing.Result{}, ErrStore
	}
	defer signingRollback(tx)
	snapshot, err := s.loadPodSigning(ctx, e, authority, true)
	if err != nil {
		return signing.Result{}, err
	}
	envelope, err := run(ctx, snapshot, func(call context.Context) (signing.PodSnapshot, error) {
		return s.loadPodSigning(call, e, authority, true)
	})
	if err != nil {
		return signing.Result{}, err
	}
	if len(envelope) == 0 || len(envelope) > 2<<20 || ctx.Err() != nil {
		return signing.Result{}, ErrStore
	}
	var result signing.Result
	if err = s.base.base.queryBounded(ctx, "SELECT pipeline_api.accept_pod_outcome_envelope($1::uuid,$2::uuid,$3::uuid,$4::bytea,$5::text)", &result, 3<<20, e.Outcome.FinalizationID, e.CommandID, authority, envelope, envelopeHash(envelope)); err != nil {
		return signing.Result{}, err
	}
	if result.AttemptID != e.Outcome.Pod.Work.AttemptID || result.PayloadDigest != snapshot.Frozen.PayloadDigest || result.EnvelopeDigest != envelopeHash(result.Envelope) || len(result.Envelope) == 0 || len(result.Envelope) > 2<<20 || result.StoredAt.IsZero() || (!result.Replayed && result.CommandID != e.CommandID) || ctx.Err() != nil {
		return signing.Result{}, ErrStore
	}
	if tx.Commit(ctx) != nil || ctx.Err() != nil {
		return signing.Result{}, ErrStore
	}
	if _, err := s.base.Now(ctx); err != nil {
		return signing.Result{}, signing.ErrSigning
	}
	result.StoredAt = result.StoredAt.UTC()
	if len(result.Envelope) == 0 || len(result.Envelope) > 2<<20 || result.EnvelopeDigest != envelopeHash(result.Envelope) {
		return signing.Result{}, signing.ErrSigning
	}
	return result, nil
}

// ReadPodOutcomeAttestation recovers exact historical envelope bytes by stable
// Attempt after uncertain COMMIT. It performs no current crypto/trust check and
// grants neither KMS contacts nor external CI success. Missing is inconclusive.
func (s *PodSigningStore) ReadPodOutcomeAttestation(ctx context.Context, attempt string) (signing.Result, error) {
	var result signing.Result
	if s == nil || s.base == nil {
		return signing.Result{}, signing.ErrSigning
	}
	if _, err := s.base.Now(ctx); err != nil {
		return signing.Result{}, signing.ErrSigning
	}
	if err := s.base.queryPod(ctx, "SELECT pipeline_api.read_pod_outcome_attestation($1::uuid)", &result, attempt); err != nil {
		return signing.Result{}, err
	}
	if len(result.Envelope) == 0 || len(result.Envelope) > 2<<20 || result.EnvelopeDigest != envelopeHash(result.Envelope) {
		return signing.Result{}, signing.ErrSigning
	}
	return result, nil
}
