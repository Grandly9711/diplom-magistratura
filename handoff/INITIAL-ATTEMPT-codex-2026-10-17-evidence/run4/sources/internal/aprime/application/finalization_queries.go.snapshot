package application

import (
	"context"
	"fmt"
	"math"
	"slices"

	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
)

// WitnessFinalizationQueryService inspects a stored completion after an unknown
// write result. The composition root supplies only a read port and externally
// pinned store identity. It performs no retry, write, trust renewal or dispatch;
// its zero value is unusable. No runtime adapter or composition root is provided.
type WitnessFinalizationQueryService struct {
	reader   WitnessFinalizationReader
	expected StoreIdentity
}

// NewWitnessFinalizationQueryService pins an inspection service without I/O or
// store discovery. A nil port or malformed identity fails configuration; typed
// nil implementations remain the composition root's responsibility.
func NewWitnessFinalizationQueryService(reader WitnessFinalizationReader, expected StoreIdentity) (*WitnessFinalizationQueryService, error) {
	if reader == nil || !expected.valid() {
		return nil, ErrConfiguration
	}
	return &WitnessFinalizationQueryService{reader: reader, expected: expected}, nil
}

// ReadWitnessFinalization loads once by exact Attempt, so a new current holder
// can discover a previous holder's completion without knowing its command ID.
// It checks context, pinned store/parent/work, full journal, selected proof/check
// metadata and the exact terminal transition. Closed work remains readable;
// historical actor and CAS values are not replaced with the current key. Errors
// return no observation, including when a reader also returned a populated value.
// NotRecorded never resolves an ambiguous COMMIT or authorizes an automatic retry.
func (s *WitnessFinalizationQueryService) ReadWitnessFinalization(ctx context.Context, key AttemptKey, gate GateKey, id string) (WitnessFinalizationReadResult, error) {
	if s == nil || s.reader == nil || !s.expected.valid() {
		return WitnessFinalizationReadResult{}, ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return WitnessFinalizationReadResult{}, err
	}
	if key.Store != s.expected || gate.Store != s.expected {
		return WitnessFinalizationReadResult{}, ErrStoreIdentity
	}
	if !key.valid() || !reference(string(gate.Cluster)) || !reference(id) {
		return WitnessFinalizationReadResult{}, ErrRequest
	}
	snapshot, err := s.reader.LoadWitnessFinalization(ctx, key, gate, id)
	if err != nil {
		return WitnessFinalizationReadResult{}, fmt.Errorf("read witness finalization: %w", err)
	}
	if err := ctx.Err(); err != nil {
		return WitnessFinalizationReadResult{}, err
	}
	if err := validateAttemptSnapshot(key, snapshot.Work); err != nil {
		return WitnessFinalizationReadResult{}, err
	}
	if snapshot.Gate.Key.Store != gate.Store {
		return WitnessFinalizationReadResult{}, ErrStoreIdentity
	}
	if snapshot.Gate.Key != gate {
		return WitnessFinalizationReadResult{}, ErrSnapshot
	}
	snapshot.Journal = slices.Clone(snapshot.Journal)
	replayed, err := effect.Replay(key.Identity, snapshot.Journal, snapshot.Work.Effect.Version())
	if err != nil {
		return WitnessFinalizationReadResult{}, fmt.Errorf("read finalization journal: %w", err)
	}
	if !slices.Equal(replayed.Attempts(), snapshot.Work.Effect.Attempts()) {
		return WitnessFinalizationReadResult{}, ErrSnapshot
	}
	result := WitnessFinalizationReadResult{Snapshot: snapshot, AttemptID: id,
		AttemptPresence: AttemptNotRecorded, Presence: WitnessFinalizationNotRecorded}
	for _, recorded := range replayed.Attempts() {
		if recorded.ID == id {
			result.AttemptPresence, result.Attempt = AttemptRecorded, recorded
			break
		}
	}
	if snapshot.Record == (WitnessFinalizationRecord{}) {
		if result.Attempt.State == attempt.Succeeded || result.Attempt.State == attempt.ReconciledAbsent {
			return WitnessFinalizationReadResult{}, ErrSnapshot
		}
	} else {
		if result.AttemptPresence != AttemptRecorded {
			return WitnessFinalizationReadResult{}, ErrSnapshot
		}
		if err := validateWitnessFinalizationRecord(key, gate, id, snapshot, result.Attempt); err != nil {
			return WitnessFinalizationReadResult{}, err
		}
		result.Presence = WitnessFinalizationRecorded
	}
	if err := ctx.Err(); err != nil {
		return WitnessFinalizationReadResult{}, err
	}
	return result, nil
}

// validateWitnessFinalizationRecord binds the original command to the selected
// journal transition and its predecessor. Current Operation version may have
// advanced; it must not be substituted for a historical CAS token or actor.
// Claim epoch grows with every claim in this scope: an earlier actor is valid,
// a future epoch or another holder of the same epoch is inconsistent metadata.
// Digest equality checks stored structure only, without verifying a signature.
func validateWitnessFinalizationRecord(key AttemptKey, gate GateKey, id string, snapshot WitnessFinalizationSnapshot, recorded effect.AttemptSnapshot) error {
	r, c := snapshot.Record, snapshot.Record.Command
	if !reference(c.ID) || c.Gate != gate || c.Scope != key.Scope || c.Identity != key.Identity ||
		c.AttemptID != id || !reference(c.VerificationRef) ||
		c.ExpectedOperationVersion < 0 || c.ExpectedOperationVersion > snapshot.Work.Operation.Version ||
		c.ExpectedEffectVersion < 0 || c.ExpectedEffectVersion == math.MaxInt64 ||
		c.ExpectedAttemptVersion < 0 || c.ExpectedAttemptVersion == math.MaxInt64 ||
		(c.ExpectedAttemptState != attempt.Verifying && c.ExpectedAttemptState != attempt.Reconciling) ||
		r.Epoch > key.Epoch || (r.Epoch == key.Epoch && r.WorkerID != key.WorkerID) || !reference(r.WorkerID) ||
		r.Epoch <= 0 || r.CommittedAt.IsZero() ||
		!reference(r.SignatureCheckRef) || !reference(r.CheckedVerificationRef) ||
		!reference(r.ContentDigest) || !reference(r.CheckedContentDigest) {
		return ErrSnapshot
	}
	if r.CheckedVerificationRef != c.VerificationRef || r.CheckedContentDigest != r.ContentDigest {
		return ErrSnapshot
	}
	if r.Outcome.Binding != (effect.Binding{Identity: c.Identity, AttemptID: id}) ||
		r.Outcome.Reference != c.VerificationRef {
		return ErrSnapshot
	}
	var event attempt.Event
	switch r.Outcome.Kind {
	case effect.WitnessEffectRecord:
		event = attempt.EffectObserved
	case effect.WitnessAbsenceRecord:
		event = attempt.CurrentAbsenceObserved
	default:
		return ErrSnapshot
	}
	state, err := attempt.Transition(c.ExpectedAttemptState, event)
	if err != nil || r.State != state || r.AttemptVersion != c.ExpectedAttemptVersion+1 ||
		r.EffectVersion != c.ExpectedEffectVersion+1 || recorded.State != state ||
		recorded.Version != r.AttemptVersion || recorded.Outcome != r.Outcome ||
		c.ExpectedEffectVersion >= int64(len(snapshot.Journal)) {
		return ErrSnapshot
	}
	entry := snapshot.Journal[c.ExpectedEffectVersion]
	if entry.Kind != effect.AdvanceEntry || entry.AttemptID != id || entry.EffectVersion != r.EffectVersion ||
		entry.AttemptVersion != r.AttemptVersion || entry.Input.Event != event || entry.Input.Basis != r.Outcome {
		return ErrSnapshot
	}
	before, err := effect.Replay(key.Identity, snapshot.Journal[:c.ExpectedEffectVersion], c.ExpectedEffectVersion)
	if err != nil {
		return fmt.Errorf("%w: finalization predecessor: %w", ErrSnapshot, err)
	}
	attempts := before.Attempts()
	if len(attempts) == 0 {
		return ErrSnapshot
	}
	previous := attempts[len(attempts)-1]
	if previous.ID != id || previous.Version != c.ExpectedAttemptVersion || previous.State != c.ExpectedAttemptState {
		return ErrSnapshot
	}
	return nil
}
