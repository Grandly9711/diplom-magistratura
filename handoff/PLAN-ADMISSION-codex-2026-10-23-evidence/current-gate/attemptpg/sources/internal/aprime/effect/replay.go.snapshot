package effect

import (
	"errors"
	"fmt"
)

// JournalKind distinguishes attempt creation from a lifecycle fact in the
// persisted order. Unknown kinds are rejected; no transition is inferred.
type JournalKind string

const (
	// BeginAttemptEntry records a successful BeginAttempt with no Input.
	BeginAttemptEntry JournalKind = "begin_attempt"
	// AdvanceEntry records a successful Advance with its exact original Input.
	AdvanceEntry JournalKind = "advance"
)

// JournalEntry records one accepted proposal in an Effect's ordered journal.
// The adapter appends it with the projection and CAS in the same transaction.
// Versions are the resulting counters, including basis-free events; they are
// checked during Replay, never used to invent missing events. The journal must
// come from authoritative records: these metadata do not authenticate history.
type JournalEntry struct {
	Kind           JournalKind
	AttemptID      string
	EffectVersion  int64
	AttemptVersion int64
	Input          Input
}

// ErrJournal rejects inconsistent order, versions, entry shape or domain facts.
// Replay wraps the underlying domain error, when present, for errors.Is callers.
var ErrJournal = errors.New("effect: invalid journal")

// Replay reconstructs a detached Effect from an authoritative ordered journal.
// A driven store adapter supplies the immutable identity, exact entries and
// committed Effect version; New, BeginAttempt and Advance enforce the same
// structural rules as live proposals. Any error returns a zero Effect, never a
// usable prefix. This performs no I/O, resolves no Basis record and verifies no
// proof, signature or authority. A coherent substituted journal cannot be
// distinguished without independent integrity/authenticity controls.
func Replay(identity Identity, entries []JournalEntry, expectedVersion int64) (Effect, error) {
	current, err := New(identity)
	if err != nil {
		return Effect{}, fmt.Errorf("%w: %w", ErrJournal, err)
	}
	for index, entry := range entries {
		var next Effect
		switch entry.Kind {
		case BeginAttemptEntry:
			if entry.Input != (Input{}) {
				return Effect{}, fmt.Errorf("%w: entry %d: begin contains input", ErrJournal, index)
			}
			next, err = current.BeginAttempt(entry.AttemptID)
		case AdvanceEntry:
			next, err = current.Advance(entry.AttemptID, entry.Input)
		default:
			return Effect{}, fmt.Errorf("%w: entry %d: unknown kind", ErrJournal, index)
		}
		if err != nil {
			return Effect{}, fmt.Errorf("%w: entry %d: %w", ErrJournal, index, err)
		}
		latest := next.attempts[len(next.attempts)-1]
		if entry.EffectVersion != next.Version() || entry.AttemptVersion != latest.Version {
			return Effect{}, fmt.Errorf("%w: entry %d: version mismatch", ErrJournal, index)
		}
		current = next
	}
	if current.Version() != expectedVersion {
		return Effect{}, fmt.Errorf("%w: committed version mismatch", ErrJournal)
	}
	return current, nil
}
