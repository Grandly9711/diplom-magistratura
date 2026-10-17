package application

import (
	"context"
	"time"

	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
)

// WitnessFinalizationCommand is the immutable input retained with one historical
// completion. A future writer resolves these references under locks; this read
// API neither submits the command nor accepts a caller-selected verdict. Gate
// pins the store and registered physical parent; Scope and Identity select the
// complete work chain. The current reader's worker/epoch are intentionally absent.
type WitnessFinalizationCommand struct {
	ID                       string
	Gate                     GateKey
	Scope                    Scope
	Identity                 effect.Identity
	AttemptID                string
	ExpectedOperationVersion int64
	ExpectedEffectVersion    int64
	ExpectedAttemptVersion   int64
	ExpectedAttemptState     attempt.State
	VerificationRef          string
}

// WitnessFinalizationRecord is an immutable store fact, never a dispatch permit
// or externally verified attestation. The adapter resolves Outcome, proof/check
// bindings and journal versions from committed records, with the authenticated
// original WorkerID/Epoch and store CommittedAt. Those actor fields may differ
// from a later reader's current claim; the original epoch cannot exceed the
// current one, and equal epochs have the same holder. These consistency checks
// cannot authenticate either actor. ContentDigest and CheckedContentDigest
// are opaque stored digest metadata, not recomputed or cryptographically verified
// here. CheckedVerificationRef must identify Command.VerificationRef. A zero
// record denotes no Witness finalization in one successful read, not NO_EFFECT.
type WitnessFinalizationRecord struct {
	Command                WitnessFinalizationCommand
	Outcome                effect.Basis
	SignatureCheckRef      string
	CheckedVerificationRef string
	ContentDigest          string
	CheckedContentDigest   string
	State                  attempt.State
	EffectVersion          int64
	AttemptVersion         int64
	WorkerID               string
	Epoch                  int64
	CommittedAt            time.Time
}

// WitnessFinalizationSnapshot is one detached consistent primary read. Work
// retains the accepted context and current projection; Journal contains the full
// ordered Effect history, including the exact finalization transition. Gate is
// the registered parent actually resolved for this Placement, not enrollment
// from a caller assertion. Record is zero only when no completion is stored.
// The query checks consistency; authenticity and completeness need the adapter.
type WitnessFinalizationSnapshot struct {
	Work    AttemptSnapshot
	Gate    GateSnapshot
	Journal []effect.JournalEntry
	Record  WitnessFinalizationRecord
}

// WitnessFinalizationReader is the consumer-owned port for recovery inspection.
// The adapter authenticates/authorizes the current complete key and resolves its
// immutable parent membership under the supplied gate. A replaced key fails;
// lease expiry alone permits an otherwise authorized read, without renewal.
// Closed Operations/gates, incidents and later trust changes do not erase past
// records or grant fresh authority. Missing records are never created. A missing
// Effect, invalid history or read error returns an error and a zero snapshot.
// One consistent snapshot must include record, projection and full journal;
// separate unsynchronized loads are insufficient. No adapter is implemented.
type WitnessFinalizationReader interface {
	LoadWitnessFinalization(context.Context, AttemptKey, GateKey, string) (WitnessFinalizationSnapshot, error)
}

// WitnessFinalizationPresence describes a local committed metadata observation.
// It says nothing about the outcome of an in-flight transaction or external I/O.
type WitnessFinalizationPresence string

const (
	// WitnessFinalizationRecorded identifies a stored completion for this Attempt.
	WitnessFinalizationRecorded WitnessFinalizationPresence = "recorded"
	// WitnessFinalizationNotRecorded is not proof of rollback, absence or retry safety.
	WitnessFinalizationNotRecorded WitnessFinalizationPresence = "not_recorded"
)

// WitnessFinalizationReadResult combines the exact Attempt observation with its
// optional immutable completion. Snapshot.Record exposes the original command,
// not a newly issued capability. A successful missing-ID read keeps the other
// history; any error leaves this whole value zero. Journal is detached from the
// reader. Neither presence value authorizes finalize, release, retry or dispatch.
type WitnessFinalizationReadResult struct {
	Snapshot        WitnessFinalizationSnapshot
	AttemptID       string
	AttemptPresence AttemptPresence
	Attempt         effect.AttemptSnapshot
	Presence        WitnessFinalizationPresence
}
