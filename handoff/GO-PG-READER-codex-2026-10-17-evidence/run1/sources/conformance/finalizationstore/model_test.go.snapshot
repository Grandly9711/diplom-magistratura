package finalizationstore_test

import (
	"context"
	"errors"
	"reflect"
	"slices"
	"sync"
	"testing"
	"time"

	contracts "pipeline-tool/conformance/finalizationstore"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/effect"
)

// modelWorkKey locates immutable work; worker/epoch remain a separately checked
// current claim. Every field participates in lookup, including the store pin.
type modelWorkKey struct {
	store    app.StoreIdentity
	scope    app.Scope
	identity effect.Identity
}

func workKey(k app.AttemptKey) modelWorkKey {
	return modelWorkKey{store: k.Store, scope: k.Scope, identity: k.Identity}
}

// memory is an intentionally test-only factory: principals, leases and one-shot
// errors are assertions, not SQL credentials, trusted time or transaction faults.
// Independent inspection exposes raw projection/journal even during corruption.
type memory struct {
	mu      sync.Mutex
	rows    map[modelWorkKey]contracts.State
	readErr error
}

// client captures the fixture's authenticated principal at OpenReader. Supplying
// another worker's current key to Load cannot change this session identity.
type client struct {
	memory    *memory
	principal string
}

func cloneSnapshot(s app.WitnessFinalizationSnapshot) app.WitnessFinalizationSnapshot {
	s.Journal = slices.Clone(s.Journal)
	return s
}

func (c *client) LoadWitnessFinalization(ctx context.Context, key app.AttemptKey, gate app.GateKey, id string) (app.WitnessFinalizationSnapshot, error) {
	m := c.memory
	m.mu.Lock()
	defer m.mu.Unlock()
	if err := ctx.Err(); err != nil {
		return app.WitnessFinalizationSnapshot{}, err
	}
	if m.readErr != nil {
		err := m.readErr
		m.readErr = nil
		return app.WitnessFinalizationSnapshot{}, err
	}
	state, found := m.rows[workKey(key)]
	if !found || state.Snapshot.Work.Key != key || state.Snapshot.Gate.Key != gate || c.principal != key.WorkerID {
		return app.WitnessFinalizationSnapshot{}, app.ErrConflict
	}
	// Lease/gate/Operation eligibility is deliberately absent: inspection grants
	// no new work and must preserve historical completion after closure/expiry.
	replayed, err := effect.Replay(key.Identity, state.Snapshot.Journal, state.Snapshot.Work.Effect.Version())
	if err != nil || !reflect.DeepEqual(replayed, state.Snapshot.Work.Effect) {
		return app.WitnessFinalizationSnapshot{}, effect.ErrJournal
	}
	snapshot := cloneSnapshot(state.Snapshot)
	if snapshot.Record.Command.AttemptID != id {
		snapshot.Record = app.WitnessFinalizationRecord{}
	}
	return snapshot, nil
}

func modelFactory(t *testing.T, seeds []contracts.Seed) contracts.Fixture {
	t.Helper()
	m := &memory{rows: make(map[modelWorkKey]contracts.State)}
	for _, seed := range seeds {
		snapshot, err := seed.Snapshot()
		if err != nil {
			t.Fatalf("model setup: %v", err)
		}
		key := workKey(seed.Work.Key)
		if _, duplicate := m.rows[key]; duplicate {
			t.Fatal("duplicate model seed")
		}
		m.rows[key] = contracts.State{Snapshot: snapshot, LeaseLive: true,
			LeaseExpiresAt: time.Date(2030, 1, 1, 0, 0, 0, 0, time.UTC)}
	}
	// All mutations below are fixture authority. Runtime readers expose none of
	// these hooks; Inspect does no replay, repair, filtering or lease changes.
	update := func(ctx context.Context, key app.AttemptKey, change func(*contracts.State)) error {
		m.mu.Lock()
		defer m.mu.Unlock()
		if err := ctx.Err(); err != nil {
			return err
		}
		state, found := m.rows[workKey(key)]
		if !found || state.Snapshot.Work.Key != key {
			return errors.New("fixture key not current")
		}
		change(&state)
		m.rows[workKey(key)] = state
		return nil
	}
	return contracts.Fixture{
		OpenReader: func(ctx context.Context, workerID string) (app.WitnessFinalizationReader, error) {
			if err := ctx.Err(); err != nil {
				return nil, err
			}
			return &client{memory: m, principal: workerID}, nil
		},
		Inspect: func(ctx context.Context) ([]contracts.State, error) {
			m.mu.Lock()
			defer m.mu.Unlock()
			if err := ctx.Err(); err != nil {
				return nil, err
			}
			states := make([]contracts.State, 0, len(m.rows))
			for _, state := range m.rows {
				state.Snapshot = cloneSnapshot(state.Snapshot)
				states = append(states, state)
			}
			return states, nil
		},
		ExpireClaim: func(ctx context.Context, key app.AttemptKey) error {
			return update(ctx, key, func(s *contracts.State) {
				s.LeaseLive = false
				s.LeaseExpiresAt = time.Date(2000, 1, 1, 0, 0, 0, 0, time.UTC)
			})
		},
		ReplaceClaim: func(ctx context.Context, key app.AttemptKey, worker string, epoch int64) error {
			return update(ctx, key, func(s *contracts.State) {
				s.Snapshot.Work.Key.WorkerID, s.Snapshot.Work.Key.Epoch = worker, epoch
				s.LeaseLive = true
				s.LeaseExpiresAt = time.Date(2031, 1, 1, 0, 0, 0, 0, time.UTC)
			})
		},
		SetOperation: func(ctx context.Context, key app.AttemptKey, op app.OperationSnapshot) error {
			return update(ctx, key, func(s *contracts.State) { s.Snapshot.Work.Operation = op })
		},
		SetGate: func(ctx context.Context, gate app.GateSnapshot) error {
			m.mu.Lock()
			defer m.mu.Unlock()
			if err := ctx.Err(); err != nil {
				return err
			}
			found := false
			for key, state := range m.rows {
				if state.Snapshot.Gate.Key == gate.Key {
					state.Snapshot.Gate = gate
					m.rows[key] = state
					found = true
				}
			}
			if !found {
				return errors.New("fixture gate missing")
			}
			return nil
		},
		SetJournal: func(ctx context.Context, key app.AttemptKey, entries []effect.JournalEntry) error {
			return update(ctx, key, func(s *contracts.State) { s.Snapshot.Journal = slices.Clone(entries) })
		},
		InjectReadError: func(ctx context.Context, err error) error {
			m.mu.Lock()
			defer m.mu.Unlock()
			if ctx.Err() != nil {
				return ctx.Err()
			}
			m.readErr = err
			return nil
		},
	}
}

func TestReferenceModelSatisfiesFinalizationReadContract(t *testing.T) {
	contracts.Run(t, modelFactory)
}
