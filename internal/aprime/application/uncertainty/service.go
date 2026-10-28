// Package uncertainty coordinates recording a first dispatched attempt's unknown
// outcome. It is an application use case over consumer-owned ports; it performs
// no Kubernetes I/O, proof verification, claim renewal or automatic retry.
package uncertainty

import (
	"context"
	"errors"
	"fmt"
	"strings"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
)

// Request names the possibly dispatched attempt whose uncertainty the caller
// wants to record. Gate is a membership assertion, checked by the store under
// lock; it is not learned from the target's textual cluster identity. No caller
// supplies a next state, CAS version, proof or replacement aggregate.
type Request struct {
	Key       app.AttemptKey
	Gate      app.GateKey
	AttemptID string
}

// Commit carries versions derived from one validated historical read. The writer
// rechecks them against locked authoritative records. This first-attempt profile
// supports only Executing (Effect v3, Attempt v2) -> Indeterminate (v4, v3).
type Commit struct {
	Key                      app.AttemptKey
	Gate                     app.GateKey
	AttemptID                string
	ExpectedOperationVersion int64
	ExpectedEffectVersion    int64
	ExpectedAttemptVersion   int64
}

// Writer is the service's conditional write port. Implementations authenticate
// the principal and write grant, resolve exact parent membership, lock gate then
// claim/Operation/Effect/Attempt, and recheck live lease, current claim and CAS.
// They validate the exact journal prefix and append one basis-free uncertainty
// event atomically with the projection. Cancelled/superseded operations and closed
// gates may still record uncertainty; retired registrations may not. The write
// preserves command, guard, reservation and possible dispatch, and grants neither
// another send nor hold release. Nil confirms durable metadata commit only.
// An error cannot supply a usable result; no ambiguous commit may be retried
// internally. The caller resolves metadata through a separate authorized read.
type Writer interface {
	RecordDispatchUncertainty(context.Context, Commit) error
}

var (
	// ErrUnsupported rejects absent, non-executing or later attempts before writing.
	// An already indeterminate attempt is an observation, not a new commit success.
	ErrUnsupported = errors.New("uncertainty: unsupported attempt history")
	// ErrWriteUnconfirmed accompanies every writer error and observed cancellation
	// after invocation. It conservatively withholds confirmation, including known
	// store refusals; the wrapped cause remains available. It never permits retry.
	ErrWriteUnconfirmed = errors.New("uncertainty: write result unconfirmed")
)

// Service is constructed by a composition root with separately scoped read/write
// adapters and pinned store metadata. It loads once, derives one transition and
// writes at most once. Its zero value cannot run; typed nil ports are a caller
// wiring error, as in the existing application query service.
type Service struct {
	query    *app.AttemptQueryService
	writer   Writer
	expected app.StoreIdentity
}

// New checks configuration without I/O or store discovery. The caller owns the
// ports and their credentials/lifecycle; a matching store ID is not authentication.
func New(reader app.AttemptReader, writer Writer, expected app.StoreIdentity) (*Service, error) {
	if writer == nil {
		return nil, app.ErrConfiguration
	}
	query, err := app.NewAttemptQueryService(reader, expected)
	if err != nil {
		return nil, err
	}
	return &Service{query: query, writer: writer, expected: expected}, nil
}

// Record derives Indeterminate through the domain aggregate and requests one
// conditional commit. A successful return describes that committed transition,
// not a fresh database snapshot or proof of Kubernetes outcome. Every error
// returns a zero Effect, preserves its cause and triggers no automatic read or
// retry. In particular, cancellation observed after a nil writer response cannot
// be turned into a confirmed result. Use a separate read with a usable context
// to inspect the current state after a failed call; do not repeat external I/O.
func (s *Service) Record(ctx context.Context, in Request) (effect.Effect, error) {
	if s == nil || s.query == nil || s.writer == nil {
		return effect.Effect{}, app.ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return effect.Effect{}, err
	}
	if in.Key.Store != s.expected || in.Gate.Store != s.expected {
		return effect.Effect{}, app.ErrStoreIdentity
	}
	if in.Gate.Cluster == "" || strings.TrimSpace(string(in.Gate.Cluster)) != string(in.Gate.Cluster) {
		return effect.Effect{}, app.ErrRequest
	}
	read, err := s.query.ReadAttempt(ctx, in.Key, in.AttemptID)
	if err != nil {
		return effect.Effect{}, fmt.Errorf("uncertainty read: %w", err)
	}
	current := read.Snapshot.Effect
	if read.Presence != app.AttemptRecorded || len(current.Attempts()) != 1 || current.Version() != 3 ||
		read.Attempt.Number != 1 || read.Attempt.Version != 2 || read.Attempt.State != attempt.Executing ||
		read.Attempt.Dispatch != effect.MayHaveBeenSent {
		return effect.Effect{}, ErrUnsupported
	}
	switch read.Snapshot.Operation.State {
	case app.OperationActive, app.OperationCancelled, app.OperationSuperseded:
	default:
		return effect.Effect{}, app.ErrOperationInactive
	}
	next, err := current.Advance(in.AttemptID, effect.Input{Event: attempt.DispatchUncertain})
	if err != nil {
		return effect.Effect{}, err
	}
	if err := ctx.Err(); err != nil {
		return effect.Effect{}, err
	}
	commit := Commit{Key: in.Key, Gate: in.Gate, AttemptID: in.AttemptID,
		ExpectedOperationVersion: read.Snapshot.Operation.Version,
		ExpectedEffectVersion:    current.Version(), ExpectedAttemptVersion: read.Attempt.Version}
	if err := s.writer.RecordDispatchUncertainty(ctx, commit); err != nil {
		return effect.Effect{}, fmt.Errorf("%w: %w", ErrWriteUnconfirmed, err)
	}
	if err := ctx.Err(); err != nil {
		return effect.Effect{}, fmt.Errorf("%w: %w", ErrWriteUnconfirmed, err)
	}
	return next, nil
}
