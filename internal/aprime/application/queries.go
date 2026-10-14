package application

import (
	"context"
	"fmt"

	"pipeline-tool/internal/aprime/effect"
)

// AttemptReader is the consumer-owned read port for AttemptQueryService. An
// existing AttemptStore satisfies it; the query cannot request a commit through
// this interface. LoadAttempt must return one detached consistent snapshot for
// the full key, authenticate/authorize its caller and create no missing records.
// WorkerID/Epoch retain their existing assertion semantics, not read credentials
// or a lease renewal. An authorized read under the current full key remains
// available after lease expiry; a replaced claim key refuses without a snapshot.
// Adapter errors, including missing Effect, remain errors. Actual authentication
// and scoped read grants are adapter responsibilities, not checked by this DTO.
type AttemptReader interface {
	LoadAttempt(context.Context, AttemptKey) (AttemptSnapshot, error)
}

// AttemptPresence describes only whether the requested ID was in the loaded
// Effect history. Neither value is proof of an external effect or its absence.
type AttemptPresence string

const (
	// AttemptRecorded identifies an existing metadata record, not a verified outcome.
	AttemptRecorded AttemptPresence = "recorded"
	// AttemptNotRecorded means the ID was absent from this successful scoped read.
	// It grants no retry permission and says nothing about another Attempt's I/O.
	AttemptNotRecorded AttemptPresence = "not_recorded"
)

// AttemptReadResult is a detached observation for one exact requested AttemptID.
// The query returns the complete context/history and the matching Attempt, even
// if its Operation is closed. NotRecorded leaves Attempt zero; every error leaves
// the entire result zero. Versions are read tokens, not a reservation or clock.
// A read may become stale immediately and is neither an attestation nor authority
// to retry, finalize, mutate or dispatch. Basis refs remain unverified assertions.
type AttemptReadResult struct {
	Snapshot  AttemptSnapshot
	AttemptID string
	Presence  AttemptPresence
	Attempt   effect.AttemptSnapshot
}

// AttemptQueryService is wired with a read port and externally pinned store
// metadata for inspection after an unconfirmed proposal commit. It has no write
// port or retry loop. The zero value is unusable; constructor failure does no I/O.
type AttemptQueryService struct {
	reader   AttemptReader
	expected StoreIdentity
}

// NewAttemptQueryService binds a read-only consumer to an explicitly configured
// store. It performs no discovery or initialization. A typed nil reader remains
// a composition-root error, as with NewAttemptService.
func NewAttemptQueryService(reader AttemptReader, expected StoreIdentity) (*AttemptQueryService, error) {
	if reader == nil || !expected.valid() {
		return nil, ErrConfiguration
	}
	return &AttemptQueryService{reader: reader, expected: expected}, nil
}

// ReadAttempt loads once and observes the requested ID without applying the
// Operation's new-work gate. Recovery can therefore inspect cancelled, completed
// or superseded work, including after lease expiry while its key remains current.
// It never renews a claim. Store/context/identity mismatches, load failure and context
// cancellation return a zero result without an automatic repeat. A missing ID is
// a read observation only; an explicit BeginAttempt still loads and checks its
// own eligibility before conditional commit. No referenced proof is verified.
func (s *AttemptQueryService) ReadAttempt(ctx context.Context, key AttemptKey, id string) (AttemptReadResult, error) {
	if s == nil || s.reader == nil || !s.expected.valid() {
		return AttemptReadResult{}, ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return AttemptReadResult{}, err
	}
	if key.Store != s.expected {
		return AttemptReadResult{}, ErrStoreIdentity
	}
	if !key.valid() || !reference(id) {
		return AttemptReadResult{}, ErrRequest
	}
	snapshot, err := s.reader.LoadAttempt(ctx, key)
	if err != nil {
		return AttemptReadResult{}, fmt.Errorf("read attempt: %w", err)
	}
	if err := ctx.Err(); err != nil {
		return AttemptReadResult{}, err
	}
	if err := validateAttemptSnapshot(key, snapshot); err != nil {
		return AttemptReadResult{}, err
	}
	result := AttemptReadResult{Snapshot: snapshot, AttemptID: id, Presence: AttemptNotRecorded}
	for _, recorded := range snapshot.Effect.Attempts() {
		if recorded.ID == id {
			result.Presence, result.Attempt = AttemptRecorded, recorded
			break
		}
	}
	return result, nil
}
