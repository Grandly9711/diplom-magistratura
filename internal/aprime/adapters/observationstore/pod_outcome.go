package observationstore

import (
	"context"
	"github.com/jackc/pgx/v5"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	outcome "pipeline-tool/internal/aprime/application/podoutcome"
	"slices"
	"time"
)

// PodOutcomeStore owns only the separately enrolled v2 outcome connection.
// Actual inspector clock/head work uses another connection; no signer is wired.
type PodOutcomeStore struct{ base *PodStore }

// ConnectPodOutcome captures explicit mTLS/current-store pins without discovery,
// role enrollment, ambient credentials or write retries.
func ConnectPodOutcome(ctx context.Context, o Options, storeID string) (*PodOutcomeStore, error) {
	base, err := ConnectPod(ctx, o, storeID)
	if err != nil {
		return nil, outcome.ErrOutcome
	}
	return &PodOutcomeStore{base}, nil
}

// Close releases this connection without replaying an unconfirmed operation.
func (s *PodOutcomeStore) Close(ctx context.Context) error {
	if s == nil {
		return nil
	}
	return s.base.Close(ctx)
}

// podOutcomeWire combines a Pod outcome proof and its retained template with the
// authority registry and recorded issue time. A transactional reader converts these
// fields into the snapshot consumed by the outcome verifier.
type podOutcomeWire struct {
	Proof struct {
		outcome.Proof
		Template []byte
	}
	Registry freeze.Registry
	IssuedAt time.Time
}

func (w podOutcomeWire) snapshot() (outcome.Snapshot, error) {
	p := w.Proof.Proof
	if len(w.Proof.Template) == 0 || len(w.Proof.Template) > 1<<20 {
		return outcome.Snapshot{}, outcome.ErrOutcome
	}
	p.Context.Intent.Template = slices.Clone(w.Proof.Template)
	p.Completion.Context.Intent.Template = slices.Clone(w.Proof.Template)
	normalizePod(&p.Current.Context)
	p.Current.Receipt.ReceivedAt = p.Current.Receipt.ReceivedAt.UTC()
	p.Completion.FinalizedAt = p.Completion.FinalizedAt.UTC()
	p.Completion.Binding.ValidUntil = p.Completion.Binding.ValidUntil.UTC()
	p.Selected.RecordedAt = p.Selected.RecordedAt.UTC()
	p.Selected.Binding.ValidUntil = p.Selected.Binding.ValidUntil.UTC()
	return outcome.Snapshot{Proof: p, Registry: w.Registry, IssuedAt: w.IssuedAt.UTC()}, nil
}

// LoadPodOutcome returns a confirmed primary RC proof/head snapshot. Released
// read locks grant no future storage/sign right; Freeze reloads inside its own tx.
func (s *PodOutcomeStore) LoadPodOutcome(ctx context.Context, fid, auth string) (outcome.Snapshot, error) {
	var wire podOutcomeWire
	if s == nil || s.base == nil || s.base.queryPod(ctx, "SELECT pipeline_api.load_pod_outcome_freeze($1::uuid,$2::uuid)", &wire, fid, auth) != nil {
		return outcome.Snapshot{}, outcome.ErrOutcome
	}
	return wire.snapshot()
}

// CommitPodOutcome reloads and invokes real proof/CI/root verification under
// parent/terminal/trust/outcome-head locks, then atomically stores exact bytes
// and one audit event. Lost COMMIT returns zero; stable Attempt read recovers.
func (s *PodOutcomeStore) CommitPodOutcome(ctx context.Context, e outcome.ExpectedFreeze, auth string, check func(context.Context, outcome.Snapshot) (freeze.Candidate, error)) (freeze.Receipt, error) {
	if s == nil || s.base == nil || check == nil {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	if _, err := s.base.Now(ctx); err != nil {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	tx, err := s.base.base.conn.BeginTx(ctx, pgx.TxOptions{IsoLevel: pgx.ReadCommitted})
	if err != nil {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = tx.Rollback(cleanup)
	}()
	var wire podOutcomeWire
	if selectionQuery(ctx, tx, "SELECT pipeline_api.load_pod_outcome_freeze($1::uuid,$2::uuid)", &wire, e.Outcome.FinalizationID, auth) != nil {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	live, err := wire.snapshot()
	if err != nil || !s.base.certificates(live.Proof.Current.Context.DatabaseNow) {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	candidate, err := check(ctx, live)
	if err != nil {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	var receipt freeze.Receipt
	if selectionQuery(ctx, tx, "SELECT pipeline_api.freeze_pod_outcome($1::uuid,$2::uuid,$3::uuid,$4::bytea,$5::text,$6::text)", &receipt, e.Outcome.FinalizationID, e.CommandID, auth, candidate.Payload, candidate.PayloadDigest, candidate.SigningInputDigest) != nil {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	var clock struct {
		StoreID     string
		DatabaseNow time.Time
	}
	policy := candidate.Authority.Policy
	if selectionQuery(ctx, tx, "SELECT pipeline_api.pod_clock()", &clock) != nil || clock.StoreID != s.base.storeID || !s.base.certificates(clock.DatabaseNow) || !clock.DatabaseNow.Before(live.Proof.Completion.Binding.ValidUntil) || !clock.DatabaseNow.Before(policy.NotAfter) || clock.DatabaseNow.Before(receipt.StoredAt) || receipt.StoredAt.Before(live.Proof.Current.Context.DatabaseNow) && !receipt.Replayed || receipt.CommandID == "" || !receipt.Replayed && receipt.CommandID != e.CommandID || receipt.AttemptID != e.Outcome.Pod.Work.AttemptID || receipt.PayloadDigest != candidate.PayloadDigest || receipt.SigningInputDigest != candidate.SigningInputDigest || receipt.AuthorityID != policy.AuthorityID || receipt.AuthorityEpoch != policy.Epoch || receipt.AuthorityRevision != policy.Revision {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	if tx.Commit(ctx) != nil || ctx.Err() != nil {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	after, err := s.base.Now(ctx)
	if err != nil || after.Before(clock.DatabaseNow) {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	receipt.StoredAt = receipt.StoredAt.UTC()
	return receipt, nil
}

// ReadFrozenPodOutcome returns only scoped historical unsigned bytes, including
// after authority/proof revocation. Its digests/receipt cannot authorize KMS.
func (s *PodOutcomeStore) ReadFrozenPodOutcome(ctx context.Context, attempt string) (freeze.FrozenPayload, error) {
	var stored freeze.FrozenPayload
	if s == nil || s.base == nil || s.base.queryPod(ctx, "SELECT pipeline_api.read_frozen_pod_outcome($1::uuid)", &stored, attempt) != nil || stored.PayloadType != outcome.PayloadType || len(stored.Payload) == 0 || len(stored.Payload) > outcome.MaxPayloadBytes {
		return freeze.FrozenPayload{}, outcome.ErrOutcome
	}
	stored.StoredAt = stored.StoredAt.UTC()
	return stored, nil
}
