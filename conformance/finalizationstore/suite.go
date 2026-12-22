package finalizationstore

import (
	"context"
	"errors"
	"fmt"
	"reflect"
	"slices"
	"strings"
	"testing"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/effect"
)

// Run checks a read adapter with isolated authoritative fixtures. Adapter tests
// call it explicitly; missing setup/inspection hooks fail, never skip. Each case
// compares runtime observations with seeded facts and independent raw inspection.
// A pass covers only the supplied factory, not other implementations or C5.
func Run(t *testing.T, factory Factory) {
	t.Helper()
	if factory == nil {
		t.Fatal("fixture factory is required")
	}
	t.Run("ReopenOutcomes", func(t *testing.T) { reopenOutcomes(t, factory) })
	t.Run("CurrentClaim", func(t *testing.T) { currentClaim(t, factory) })
	t.Run("ClosedWork", func(t *testing.T) { closedWork(t, factory) })
	t.Run("ExactAuthority", func(t *testing.T) { exactAuthority(t, factory) })
	t.Run("ReadErrors", func(t *testing.T) { readErrors(t, factory) })
	t.Run("Cancellation", func(t *testing.T) { cancellation(t, factory) })
	t.Run("AuthoritativeJournal", func(t *testing.T) { authoritativeJournal(t, factory) })
	t.Run("DetachedSnapshots", func(t *testing.T) { detachedSnapshots(t, factory) })
	t.Run("ConcurrentReads", func(t *testing.T) { concurrentReads(t, factory) })
	t.Run("MultipleAttempts", func(t *testing.T) { multipleAttempts(t, factory) })
}

func newFixture(t *testing.T, factory Factory, seeds ...Seed) (context.Context, Fixture) {
	t.Helper()
	inputs := slices.Clone(seeds)
	for i := range inputs {
		inputs[i].Work.Journal = slices.Clone(inputs[i].Work.Journal)
	}
	f := factory(t, inputs)
	if f.OpenReader == nil || f.Inspect == nil || f.ExpireClaim == nil || f.ReplaceClaim == nil ||
		f.SetOperation == nil || f.SetGate == nil || f.SetJournal == nil || f.InjectReadError == nil {
		t.Fatal("every fixture hook is required")
	}
	ctx, cancel := context.WithCancel(context.Background())
	t.Cleanup(cancel)
	states := capture(t, ctx, f)
	if len(states) != len(seeds) {
		t.Fatal("fixture inventory differs from supplied seeds")
	}
	for _, s := range seeds {
		want, err := s.Snapshot()
		setup(t, err)
		found := false
		for _, state := range states {
			if reflect.DeepEqual(state.Snapshot, want) && state.LeaseLive && !state.LeaseExpiresAt.IsZero() {
				found = true
			}
		}
		if !found {
			t.Fatal("raw fixture does not retain exact seed and live lease")
		}
	}
	return ctx, f
}

// capture preserves raw journal order, independently of the runtime read. Only
// outer inventory order is normalized; unexpected rows and lease changes remain.
func capture(t *testing.T, ctx context.Context, f Fixture) []State {
	t.Helper()
	states, err := f.Inspect(ctx)
	setup(t, err)
	states = slices.Clone(states)
	for i := range states {
		states[i].Snapshot.Journal = slices.Clone(states[i].Snapshot.Journal)
	}
	slices.SortFunc(states, func(a, b State) int {
		return strings.Compare(fmt.Sprint(a.Snapshot.Work.Key), fmt.Sprint(b.Snapshot.Work.Key))
	})
	return states
}

func unchanged(t *testing.T, ctx context.Context, f Fixture, before []State) {
	t.Helper()
	if !reflect.DeepEqual(before, capture(t, ctx, f)) {
		t.Fatal("read changed independent raw inventory, journal, record or lease")
	}
}

func open(t *testing.T, ctx context.Context, f Fixture, worker string) app.WitnessFinalizationReader {
	t.Helper()
	r, err := f.OpenReader(ctx, worker)
	setup(t, err)
	if r == nil {
		t.Fatal("OpenReader returned nil")
	}
	return r
}

// countedReader wraps the configured finalization reader and counts invocations. The
// suite can assert that a rejected input stopped before storage or that a valid request
// performed the expected lookup.
type countedReader struct {
	app.WitnessFinalizationReader
	calls int
}

// LoadWitnessFinalization increments the observation count and forwards the attempt, gate
// and finalization ID unchanged to the real reader under test.
func (r *countedReader) LoadWitnessFinalization(ctx context.Context, key app.AttemptKey, gate app.GateKey, id string) (app.WitnessFinalizationSnapshot, error) {
	r.calls++
	return r.WitnessFinalizationReader.LoadWitnessFinalization(ctx, key, gate, id)
}

func query(t *testing.T, r app.WitnessFinalizationReader, store app.StoreIdentity) (*app.WitnessFinalizationQueryService, *countedReader) {
	t.Helper()
	counted := &countedReader{WitnessFinalizationReader: r}
	q, err := app.NewWitnessFinalizationQueryService(counted, store)
	setup(t, err)
	return q, counted
}

func attemptID(s Seed) string { return s.Work.Journal[0].AttemptID }

func readExact(t *testing.T, ctx context.Context, r app.WitnessFinalizationReader, s Seed, id string) {
	t.Helper()
	want, err := s.Snapshot()
	setup(t, err)
	if want.Record.Command.AttemptID != id {
		want.Record = app.WitnessFinalizationRecord{}
	}
	raw, err := r.LoadWitnessFinalization(ctx, s.Work.Key, s.Gate.Key, id)
	if err != nil || !reflect.DeepEqual(raw, want) {
		t.Fatalf("raw read lost exact historical context: %v", err)
	}
	q, calls := query(t, r, s.Work.Key.Store)
	got, err := q.ReadWitnessFinalization(ctx, s.Work.Key, s.Gate.Key, id)
	expected := app.WitnessFinalizationReadResult{Snapshot: want, AttemptID: id,
		AttemptPresence: app.AttemptNotRecorded, Presence: app.WitnessFinalizationNotRecorded}
	for _, a := range want.Work.Effect.Attempts() {
		if a.ID == id {
			expected.Attempt, expected.AttemptPresence = a, app.AttemptRecorded
		}
	}
	if want.Record != (app.WitnessFinalizationRecord{}) {
		expected.Presence = app.WitnessFinalizationRecorded
	}
	if err != nil || calls.calls != 1 || !reflect.DeepEqual(got, expected) {
		t.Fatalf("query lost exact historical observation or loaded more than once: %v (calls=%d)", err, calls.calls)
	}
}

func rawRejected(t *testing.T, ctx context.Context, r app.WitnessFinalizationReader, key app.AttemptKey, gate app.GateKey, id string) {
	t.Helper()
	got, err := r.LoadWitnessFinalization(ctx, key, gate, id)
	if err == nil || !reflect.DeepEqual(got, app.WitnessFinalizationSnapshot{}) {
		t.Fatal("raw rejected read exposed data or succeeded")
	}
}

func queryRejected(t *testing.T, ctx context.Context, r app.WitnessFinalizationReader, key app.AttemptKey, gate app.GateKey, id string, wantCalls int) {
	t.Helper()
	q, calls := query(t, r, key.Store)
	got, err := q.ReadWitnessFinalization(ctx, key, gate, id)
	if err == nil || !reflect.DeepEqual(got, app.WitnessFinalizationReadResult{}) || calls.calls != wantCalls {
		t.Fatalf("query rejection exposed data or retried: %v (calls=%d)", err, calls.calls)
	}
}

func reopenOutcomes(t *testing.T, factory Factory) {
	for _, committed := range []bool{false, true} {
		for _, absence := range []bool{false, true} {
			for _, reconciling := range []bool{false, true} {
				t.Run(fmt.Sprintf("recorded=%t/absence=%t/reconciling=%t", committed, absence, reconciling), func(t *testing.T) {
					s := scenarioSeed(t, 1, committed, absence, reconciling)
					ctx, f := newFixture(t, factory, s)
					before := capture(t, ctx, f)
					old, cancel := context.WithCancel(ctx)
					_ = open(t, old, f, s.Work.Key.WorkerID)
					cancel()
					// Seeded states model possible observations after unknown completion;
					// opening/cancelling a reader is not an injected COMMIT failure.
					r := open(t, ctx, f, s.Work.Key.WorkerID)
					setup(t, f.InjectReadError(ctx, errors.New("one interrupted recovery read")))
					queryRejected(t, ctx, r, s.Work.Key, s.Gate.Key, attemptID(s), 1)
					readExact(t, ctx, open(t, ctx, f, s.Work.Key.WorkerID), s, attemptID(s))
					readExact(t, ctx, r, s, fixtureID(9, 99))
					projection, err := s.Snapshot()
					setup(t, err)
					if _, err := projection.Work.Effect.BeginAttempt(fixtureID(1, 99)); !errors.Is(err, effect.ErrRetry) {
						t.Fatal("pending or Witness-terminal history unexpectedly allows retry")
					}
					unchanged(t, ctx, f, before)
				})
			}
		}
	}
}

func currentClaim(t *testing.T, factory Factory) {
	for _, committed := range []bool{false, true} {
		for _, sameWorker := range []bool{false, true} {
			t.Run(fmt.Sprintf("recorded=%t/same-worker=%t", committed, sameWorker), func(t *testing.T) {
				s := scenarioSeed(t, 1, committed, false, true)
				ctx, f := newFixture(t, factory, s)
				r := open(t, ctx, f, s.Work.Key.WorkerID)
				setup(t, f.ExpireClaim(ctx, s.Work.Key))
				expired := capture(t, ctx, f)
				if len(expired) != 1 || expired[0].LeaseLive {
					t.Fatal("ExpireClaim did not expire fixture lease")
				}
				readExact(t, ctx, r, s, attemptID(s))
				readExact(t, ctx, open(t, ctx, f, s.Work.Key.WorkerID), s, attemptID(s))
				unchanged(t, ctx, f, expired)
				old := s.Work.Key
				worker := "replacement-worker"
				if sameWorker {
					worker = old.WorkerID
				}
				setup(t, f.ReplaceClaim(ctx, old, worker, old.Epoch+1))
				s.Work.Key.WorkerID, s.Work.Key.Epoch = worker, old.Epoch+1
				before := capture(t, ctx, f)
				expected, err := s.Snapshot()
				setup(t, err)
				if len(before) != 1 || !reflect.DeepEqual(before[0].Snapshot, expected) || !before[0].LeaseLive {
					t.Fatal("ReplaceClaim changed history or failed to replace key")
				}
				rawRejected(t, ctx, r, old, s.Gate.Key, attemptID(s))
				queryRejected(t, ctx, r, old, s.Gate.Key, attemptID(s), 1)
				if !sameWorker {
					// A valid new key is not a credential for the old authenticated client.
					rawRejected(t, ctx, r, s.Work.Key, s.Gate.Key, attemptID(s))
				}
				readExact(t, ctx, open(t, ctx, f, worker), s, attemptID(s))
				unchanged(t, ctx, f, before)
			})
		}
	}
}

func closedWork(t *testing.T, factory Factory) {
	for _, state := range []app.OperationState{app.OperationCancelled, app.OperationSuperseded} {
		for _, stage := range []app.GateStage{app.GateClosed, app.GateQuiescing, app.GateSuspendedUntrusted} {
			t.Run(string(state)+"/"+string(stage), func(t *testing.T) {
				s, other := scenarioSeed(t, 1, true, false, false), scenarioSeed(t, 2, true, true, false)
				ctx, f := newFixture(t, factory, s, other)
				r := open(t, ctx, f, s.Work.Key.WorkerID)
				readExact(t, ctx, r, s, attemptID(s))
				s.Work.Operation.State, s.Work.Operation.Version = state, s.Work.Operation.Version+1
				s.Work.Operation.CancelRequested, s.Work.Operation.Superseded = true, state == app.OperationSuperseded
				setup(t, f.SetOperation(ctx, s.Work.Key, s.Work.Operation))
				s.Gate.Stage, s.Gate.Generation.Version = stage, s.Gate.Generation.Version+1
				s.Gate.IncidentRef = fixtureID(0, 93)
				setup(t, f.SetGate(ctx, s.Gate))
				other.Gate = s.Gate
				before := capture(t, ctx, f)
				readExact(t, ctx, r, s, attemptID(s))
				readExact(t, ctx, open(t, ctx, f, s.Work.Key.WorkerID), s, attemptID(s))
				readExact(t, ctx, open(t, ctx, f, other.Work.Key.WorkerID), other, attemptID(other))
				unchanged(t, ctx, f, before)
			})
		}
	}
}

func exactAuthority(t *testing.T, factory Factory) {
	s, sibling, foreign := scenarioSeed(t, 1, true, false, false), scenarioSeed(t, 2, true, true, false), scenarioSeed(t, 3, true, false, true)
	ctx, f := newFixture(t, factory, s, sibling, foreign)
	before := capture(t, ctx, f)
	for _, seed := range []Seed{s, sibling, foreign} {
		readExact(t, ctx, open(t, ctx, f, seed.Work.Key.WorkerID), seed, attemptID(seed))
	}
	r := open(t, ctx, f, s.Work.Key.WorkerID)
	rawRejected(t, ctx, open(t, ctx, f, sibling.Work.Key.WorkerID), s.Work.Key, s.Gate.Key, attemptID(s))
	for _, edit := range []struct {
		name string
		key  func(*app.AttemptKey)
	}{
		{"store", func(k *app.AttemptKey) { k.Store.UUID = fixtureID(9, 1) }},
		{"schema", func(k *app.AttemptKey) { k.Store.SchemaVersion++ }},
		{"canonicalization", func(k *app.AttemptKey) { k.Store.CanonicalizationVersion++ }},
		{"domain", func(k *app.AttemptKey) { k.Scope.ControlDomainID = fixtureID(9, 2) }},
		{"placement", func(k *app.AttemptKey) { k.Scope.PlacementID = sibling.Work.Key.Scope.PlacementID }},
		{"coordination", func(k *app.AttemptKey) { k.Scope.CoordinationID = fixtureID(9, 3) }},
		{"operation", func(k *app.AttemptKey) { k.Identity.OperationID = fixtureID(9, 4) }},
		{"effect", func(k *app.AttemptKey) { k.Identity.EffectID = fixtureID(9, 5) }},
		{"plan", func(k *app.AttemptKey) { k.Identity.PlanID = fixtureID(9, 6) }},
		{"worker", func(k *app.AttemptKey) { k.WorkerID = sibling.Work.Key.WorkerID }},
		{"epoch", func(k *app.AttemptKey) { k.Epoch++ }},
	} {
		t.Run(edit.name, func(t *testing.T) {
			key := s.Work.Key
			edit.key(&key)
			rawRejected(t, ctx, r, key, s.Gate.Key, attemptID(s))
		})
	}
	for _, edit := range []struct {
		name string
		gate app.GateKey
	}{
		{"foreign-parent", foreign.Gate.Key},
		{"foreign-store-parent", app.GateKey{Store: foreign.Work.Key.Store, Cluster: s.Gate.Key.Cluster}},
	} {
		t.Run(edit.name, func(t *testing.T) {
			gate := edit.gate
			if edit.name == "foreign-store-parent" {
				gate.Store.UUID = fixtureID(9, 7)
			}
			rawRejected(t, ctx, r, s.Work.Key, gate, attemptID(s))
		})
	}
	unchanged(t, ctx, f, before)
}

func readErrors(t *testing.T, factory Factory) {
	for _, committed := range []bool{false, true} {
		for _, fault := range []error{errors.New("read transport unavailable"), context.Canceled, context.DeadlineExceeded} {
			t.Run(fmt.Sprintf("recorded=%t/%v", committed, fault), func(t *testing.T) {
				s := scenarioSeed(t, 1, committed, false, false)
				ctx, f := newFixture(t, factory, s)
				before := capture(t, ctx, f)
				r := open(t, ctx, f, s.Work.Key.WorkerID)
				setup(t, f.InjectReadError(ctx, fault))
				rawRejected(t, ctx, r, s.Work.Key, s.Gate.Key, attemptID(s))
				setup(t, f.InjectReadError(ctx, fault))
				queryRejected(t, ctx, r, s.Work.Key, s.Gate.Key, attemptID(s), 1)
				readExact(t, ctx, open(t, ctx, f, s.Work.Key.WorkerID), s, attemptID(s))
				unchanged(t, ctx, f, before)
			})
		}
	}
}

func cancellation(t *testing.T, factory Factory) {
	s := scenarioSeed(t, 1, true, false, false)
	ctx, f := newFixture(t, factory, s)
	before := capture(t, ctx, f)
	r := open(t, ctx, f, s.Work.Key.WorkerID)
	cancelled, cancel := context.WithCancel(ctx)
	cancel()
	rawRejected(t, cancelled, r, s.Work.Key, s.Gate.Key, attemptID(s))
	queryRejected(t, cancelled, r, s.Work.Key, s.Gate.Key, attemptID(s), 0)
	readExact(t, ctx, open(t, ctx, f, s.Work.Key.WorkerID), s, attemptID(s))
	unchanged(t, ctx, f, before)
}

func authoritativeJournal(t *testing.T, factory Factory) {
	for _, variant := range []string{"truncated", "out-of-order", "coherent-replacement"} {
		t.Run(variant, func(t *testing.T) {
			s := scenarioSeed(t, 1, true, false, true)
			ctx, f := newFixture(t, factory, s)
			r := open(t, ctx, f, s.Work.Key.WorkerID)
			readExact(t, ctx, r, s, attemptID(s))
			journal := slices.Clone(s.Work.Journal)
			switch variant {
			case "truncated":
				journal = journal[:len(journal)-1]
			case "out-of-order":
				journal[1], journal[2] = journal[2], journal[1]
			case "coherent-replacement":
				journal[1].Input.Basis.Reference = fixtureID(9, 98)
			}
			setup(t, f.SetJournal(ctx, s.Work.Key, journal))
			before := capture(t, ctx, f)
			if len(before) != 1 || !reflect.DeepEqual(before[0].Snapshot.Journal, journal) ||
				!reflect.DeepEqual(before[0].Snapshot.Work, mustSnapshot(t, s).Work) {
				t.Fatal("SetJournal repaired or hid deliberately damaged raw state")
			}
			if variant != "coherent-replacement" {
				rawRejected(t, ctx, r, s.Work.Key, s.Gate.Key, attemptID(s))
				queryRejected(t, ctx, r, s.Work.Key, s.Gate.Key, attemptID(s), 1)
			} else {
				// A valid substituted journal cannot be authenticated here. The adapter
				// may fail on projection mismatch, or replay all substituted facts;
				// it must never silently serve the stale original projection.
				got, err := r.LoadWitnessFinalization(ctx, s.Work.Key, s.Gate.Key, attemptID(s))
				if err != nil {
					if !reflect.DeepEqual(got, app.WitnessFinalizationSnapshot{}) {
						t.Fatal("replacement rejection exposed partial snapshot")
					}
				} else {
					replaced := s
					replaced.Work.Journal = journal
					if !reflect.DeepEqual(got, mustSnapshot(t, replaced)) {
						t.Fatal("read served cached projection instead of exact replacement history")
					}
				}
			}
			unchanged(t, ctx, f, before)
			setup(t, f.SetJournal(ctx, s.Work.Key, s.Work.Journal))
			readExact(t, ctx, r, s, attemptID(s))
		})
	}
}

func mustSnapshot(t *testing.T, s Seed) app.WitnessFinalizationSnapshot {
	t.Helper()
	snapshot, err := s.Snapshot()
	setup(t, err)
	return snapshot
}

func detachedSnapshots(t *testing.T, factory Factory) {
	s := scenarioSeed(t, 1, true, false, true)
	ctx, f := newFixture(t, factory, s)
	before := capture(t, ctx, f)
	r := open(t, ctx, f, s.Work.Key.WorkerID)
	got, err := r.LoadWitnessFinalization(ctx, s.Work.Key, s.Gate.Key, attemptID(s))
	setup(t, err)
	if len(got.Journal) < 2 {
		t.Fatal("raw read omitted history")
	}
	got.Journal[1].Input.Basis.Reference = "caller-edited-history"
	got.Record.WorkerID = "caller-edited-actor"
	got.Work.Operation.State = app.OperationRejected
	got.Gate.Stage = app.GateClosed
	unchanged(t, ctx, f, before)
	readExact(t, ctx, r, s, attemptID(s))
}

func concurrentReads(t *testing.T, factory Factory) {
	s := scenarioSeed(t, 1, true, false, true)
	ctx, f := newFixture(t, factory, s)
	before := capture(t, ctx, f)
	r := open(t, ctx, f, s.Work.Key.WorkerID)
	q, err := app.NewWitnessFinalizationQueryService(r, s.Work.Key.Store)
	setup(t, err)
	want := mustSnapshot(t, s)
	results := make(chan error, 12)
	for range 12 {
		go func() {
			got, err := q.ReadWitnessFinalization(ctx, s.Work.Key, s.Gate.Key, attemptID(s))
			if err == nil && (!reflect.DeepEqual(got.Snapshot, want) || got.Presence != app.WitnessFinalizationRecorded) {
				err = errors.New("concurrent read lost exact completion")
			}
			if err == nil {
				got.Snapshot.Journal[1].Input.Basis.Reference = "caller-edited-concurrent-result"
			}
			results <- err
		}()
	}
	for range 12 {
		if err := <-results; err != nil {
			t.Errorf("concurrent read: %v", err)
		}
	}
	unchanged(t, ctx, f, before)
}

func multipleAttempts(t *testing.T, factory Factory) {
	for _, dispatched := range []bool{false, true} {
		for _, outcome := range []string{"pending", "success", "absence"} {
			t.Run(fmt.Sprintf("previous-dispatched=%t/%s", dispatched, outcome), func(t *testing.T) {
				s := withPriorAttempt(t, scenarioSeed(t, 1, outcome != "pending", outcome == "absence", true), dispatched)
				ctx, f := newFixture(t, factory, s)
				before := capture(t, ctx, f)
				r := open(t, ctx, f, s.Work.Key.WorkerID)
				attempts := mustSnapshot(t, s).Work.Effect.Attempts()
				if len(attempts) != 2 {
					t.Fatal("multi-Attempt setup lost prefix")
				}
				for _, a := range attempts {
					readExact(t, ctx, r, s, a.ID)
				}
				readExact(t, ctx, open(t, ctx, f, s.Work.Key.WorkerID), s, fixtureID(9, 99))
				unchanged(t, ctx, f, before)
			})
		}
	}
}
