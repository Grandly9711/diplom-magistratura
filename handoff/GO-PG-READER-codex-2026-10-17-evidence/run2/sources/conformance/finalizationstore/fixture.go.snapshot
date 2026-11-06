package finalizationstore

import (
	"context"
	"testing"
	"time"

	attemptcontracts "pipeline-tool/conformance/attemptstore"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/effect"
)

// Seed is privileged fixture input, not a runtime request. Work contains the
// exact journal and immutable accepted context; Gate resolves its registered
// parent, and Record is optional stored completion metadata. A real factory
// installs backing proof/check/authority rows rather than fabricated signatures.
// These fields select no production schema and authorize no external operation.
type Seed struct {
	Work   attemptcontracts.Seed
	Gate   app.GateSnapshot
	Record app.WitnessFinalizationRecord
}

// Snapshot derives the expected projection from the exact seed journal. Factories
// may use it for setup; runtime reads must reconstruct their own authoritative
// persisted history. Invalid entries return an error and a zero snapshot.
func (s Seed) Snapshot() (app.WitnessFinalizationSnapshot, error) {
	work, err := s.Work.Snapshot()
	if err != nil {
		return app.WitnessFinalizationSnapshot{}, err
	}
	return app.WitnessFinalizationSnapshot{Work: work, Gate: s.Gate,
		Journal: append([]effect.JournalEntry(nil), s.Work.Journal...), Record: s.Record}, nil
}

// State is the independent fixture read of one stored work chain. LeaseExpiresAt
// retains the raw expiry, so extending even a still-live lease is visible;
// LeaseLive is the fixture/server's current eligibility assertion. Snapshot
// preserves raw projection and journal separately, even during deliberate damage.
// Neither field is a runtime permission or a trusted clock algorithm.
type State struct {
	Snapshot       app.WitnessFinalizationSnapshot
	LeaseExpiresAt time.Time
	LeaseLive      bool
}

// Fixture separates runtime clients from privileged setup/inspection. OpenReader
// opens a fresh authenticated fixture identity for workerID; that argument is
// operator fixture authority, never credentials supplied to runtime Load.
// Reopening must preserve work/claims/leases/history. A real factory must use its
// real credentials/adapter, not implement authorization in a wrapper mock.
// Inspect returns every fixture-owned record, including unexpected created rows,
// without runtime filtering or replay; it must return detached raw values.
// Hooks may enroll fixture clients but must never hide runtime mutations.
// SetJournal damages/restores history without repairing its projection. All hooks
// are required; unsupported functionality fails setup rather than skipping tests.
type Fixture struct {
	OpenReader      func(context.Context, string) (app.WitnessFinalizationReader, error)
	Inspect         func(context.Context) ([]State, error)
	ExpireClaim     func(context.Context, app.AttemptKey) error
	ReplaceClaim    func(context.Context, app.AttemptKey, string, int64) error
	SetOperation    func(context.Context, app.AttemptKey, app.OperationSnapshot) error
	SetGate         func(context.Context, app.GateSnapshot) error
	SetJournal      func(context.Context, app.AttemptKey, []effect.JournalEntry) error
	InjectReadError func(context.Context, error) error
}

// Factory creates isolated fixture records and cleanup for each scenario. The
// supplied seeds are authoritative test setup, never production admission. Each
// OpenReader identity must be backed by actual adapter credentials when testing
// a real store; the reference factory supplies only model identities.
type Factory func(*testing.T, []Seed) Fixture
