// Command projectionfixture creates privileged, UUID-native conformance seeds
// and independently checks SQL documents against domain proposals. The runner
// invokes it locally; it has no DB/Kubernetes credentials or runtime authority.
// It neither remaps opaque application IDs nor verifies Witness signatures.
package main

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"reflect"
	"time"

	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// fixture groups one projection case's historical snapshot, expected current value and
// database role. The harness can vary the caller or the stored history independently when
// exercising the reader.
type fixture struct {
	name     string
	snapshot app.WitnessFinalizationSnapshot
	current  string
	role     string
}

// descriptor identifies the generated projection case, attempt and gate keys, expected
// attempt ID, role and whether the setup requires a seeded record. It travels with
// fixture files so the runner requests the intended row.
type descriptor struct {
	Name      string
	Key       app.AttemptKey
	Gate      app.GateKey
	AttemptID string
	Role      string
	Seed      bool
}

func uuid(n, slot int) string { return fmt.Sprintf("00000000-0000-4000-8000-%012d", n*100+slot) }

// build supplies ORIGINAL typed proposals. Expected snapshots never come from
// SQL rows, a reassembled document, or Replay. All proof/checks are fixtures.
func build(n int, committed, update, prior, closed, empty, otherDomain bool) (fixture, error) {
	store := app.StoreIdentity{UUID: uuid(0, 90), SchemaVersion: 1, CanonicalizationVersion: 2}
	domain, physical := uuid(0, 91), uuid(0, 92)
	if otherDomain {
		store.UUID, domain, physical = uuid(9, 90), uuid(9, 91), uuid(9, 92)
	}
	if closed {
		physical = uuid(0, 93)
	}
	cluster := fmt.Sprintf("sha256:%x", sha256.Sum256([]byte("a-prime/physical-cluster/v1\n"+store.UUID+"\n"+physical)))
	id := effect.Identity{OperationID: uuid(n, 1), EffectID: uuid(n, 2), PlanID: uuid(n, 3)}
	key := app.AttemptKey{Store: store, Scope: app.Scope{ControlDomainID: domain, PlacementID: uuid(n, 4), CoordinationID: uuid(n, 5)},
		WorkerID: "projection-worker", Epoch: 7, Identity: id}
	t, err := target.New(target.Fields{ClusterIdentity: cluster, Namespace: "apps", APIVersion: "apps/v1",
		Kind: "Deployment", Name: fmt.Sprintf("service-%d", n), Container: "app"})
	if err != nil {
		return fixture{}, err
	}
	m := plan.Metadata{Identity: id, Target: t, IntentRef: uuid(n, 6), IntentRevision: math.MaxInt64,
		PrincipalRef: uuid(n, 7), ClientRequestID: uuid(n, 8), Transport: plan.TorExitTLS,
		OwnerRef: uuid(n, 9), ArtifactAuthorizationRef: uuid(n, 10), DesiredStateRef: uuid(n, 11)}
	p, err := plan.NewCreate(m, plan.AbsenceSnapshot{Target: t, ObservationRef: uuid(n, 12)})
	if err != nil {
		return fixture{}, err
	}
	if update {
		p, err = plan.NewUpdate(m, plan.ResourceSnapshot{Target: t, ObservationRef: uuid(n, 12), UID: "server/opaque-uid",
			ResourceVersion: "rv/9007199254740993", OwnerRef: m.OwnerRef},
			plan.BindingSnapshot{Target: t, BindingRef: uuid(n, 30), UID: "server/opaque-uid", OwnerRef: m.OwnerRef})
		if err != nil {
			return fixture{}, err
		}
	}
	s := app.WitnessFinalizationSnapshot{Work: app.AttemptSnapshot{Key: key,
		Placement: app.Placement{ClusterIdentity: cluster, Namespace: "apps", Deployment: t.Fields().Name},
		Operation: app.OperationSnapshot{ID: id.OperationID, Version: math.MaxInt64, State: app.OperationActive,
			Intent: app.AcceptedIntent{Target: t, IntentRef: m.IntentRef, IntentRevision: m.IntentRevision,
				PrincipalRef: m.PrincipalRef, ClientRequestID: m.ClientRequestID, Transport: m.Transport, OwnerRef: m.OwnerRef,
				ArtifactAuthorizationRef: m.ArtifactAuthorizationRef, DesiredStateRef: m.DesiredStateRef}}, Plan: p},
		Gate: app.GateSnapshot{Key: app.GateKey{Store: store, Cluster: app.PhysicalClusterID(physical)},
			Generation: app.GateGeneration{Version: 4, AdmissionEpoch: 2}, Stage: app.GateOpen, ProfileRef: uuid(0, 94),
			ScopeSetVersion: 2, MarkerTail: 3, UseLedgerVersion: 5}, Journal: []effect.JournalEntry{}}
	e, err := effect.New(id)
	if err != nil {
		return fixture{}, err
	}
	begin := func(aid string) error {
		var err error
		e, err = e.BeginAttempt(aid)
		if err == nil {
			s.Journal = append(s.Journal, effect.JournalEntry{Kind: effect.BeginAttemptEntry, AttemptID: aid, EffectVersion: e.Version()})
		}
		return err
	}
	advance := func(aid string, event attempt.Event, kind effect.BasisKind, slot int, reserve bool) error {
		in := effect.Input{Event: event}
		if kind != "" {
			in.Basis = effect.Basis{Kind: kind, Reference: uuid(n, slot), Binding: effect.Binding{Identity: id, AttemptID: aid}}
		}
		if reserve {
			in.ReservationRef = uuid(n, slot+1)
		}
		before, bv := e.Attempts()[len(e.Attempts())-1], e.Version()
		var err error
		e, err = e.Advance(aid, in)
		if err != nil {
			return err
		}
		a := e.Attempts()[len(e.Attempts())-1]
		s.Journal = append(s.Journal, effect.JournalEntry{Kind: effect.AdvanceEntry, AttemptID: aid,
			EffectVersion: e.Version(), AttemptVersion: a.Version, Input: in})
		if kind == effect.WitnessEffectRecord || kind == effect.WitnessAbsenceRecord {
			s.Record = app.WitnessFinalizationRecord{Command: app.WitnessFinalizationCommand{ID: uuid(n, 19), Gate: s.Gate.Key,
				Scope: key.Scope, Identity: id, AttemptID: aid, ExpectedOperationVersion: math.MaxInt64 - 1,
				ExpectedEffectVersion: bv, ExpectedAttemptVersion: before.Version, ExpectedAttemptState: before.State,
				VerificationRef: in.Basis.Reference}, Outcome: in.Basis, SignatureCheckRef: uuid(n, 20), CheckedVerificationRef: in.Basis.Reference,
				ContentDigest: "fixture-content-digest", CheckedContentDigest: "fixture-content-digest", State: a.State,
				EffectVersion: e.Version(), AttemptVersion: a.Version, WorkerID: key.WorkerID, Epoch: key.Epoch,
				CommittedAt: time.Date(2026, 10, 17, 12, 30, 1, 123456000, time.UTC)}
		}
		return nil
	}
	if prior {
		old := uuid(n, 40)
		if err := begin(old); err != nil {
			return fixture{}, err
		}
		for _, step := range []struct {
			event attempt.Event
			kind  effect.BasisKind
			slot  int
		}{
			{attempt.GuardAllow, effect.GuardDecisionRecord, 41},
			{attempt.DispatchCommitted, effect.AuthorizedCommandRecord, 43},
			{attempt.NoEffectProven, effect.NoEffectProofRecord, 44},
		} {
			if err := advance(old, step.event, step.kind, step.slot, step.event == attempt.GuardAllow); err != nil {
				return fixture{}, err
			}
		}
	}
	aid := uuid(n, 13)
	if !empty {
		if err := begin(aid); err != nil {
			return fixture{}, err
		}
		for _, step := range []struct {
			event attempt.Event
			kind  effect.BasisKind
			slot  int
		}{
			{attempt.GuardAllow, effect.GuardDecisionRecord, 14},
			{attempt.DispatchCommitted, effect.AuthorizedCommandRecord, 16},
			{attempt.ResponseReceived, effect.ReceiptRecord, 17},
		} {
			if err := advance(aid, step.event, step.kind, step.slot, step.event == attempt.GuardAllow); err != nil {
				return fixture{}, err
			}
		}
		if closed {
			if err := advance(aid, attempt.EvidenceUnavailable, "", 0, false); err != nil {
				return fixture{}, err
			}
			if err := advance(aid, attempt.ReconciliationStarted, "", 0, false); err != nil {
				return fixture{}, err
			}
		}
		if committed {
			event, kind := attempt.EffectObserved, effect.WitnessEffectRecord
			if closed {
				event, kind = attempt.CurrentAbsenceObserved, effect.WitnessAbsenceRecord
			}
			if err := advance(aid, event, kind, 18, false); err != nil {
				return fixture{}, err
			}
		}
	}
	s.Work.Effect = e
	role := "projection_main"
	if otherDomain {
		role = "projection_other_domain"
	}
	if closed {
		s.Work.Key.WorkerID, s.Work.Key.Epoch = "new-holder", 8
		s.Work.Operation.State, s.Work.Operation.CancelRequested, s.Work.Operation.Superseded = app.OperationSuperseded, true, true
		s.Gate.Stage, s.Gate.IncidentRef = app.GateSuspendedUntrusted, uuid(n, 32)
		s.Gate.Closure = app.GateClosure{ChangeID: uuid(n, 31), BarrierVersion: 3, MarkerTail: 3, ScopeSetVersion: 2, UseLedgerVersion: 5}
		role = "projection_new_holder"
	}
	return fixture{snapshot: s, current: aid, role: role}, nil
}

func cases() (map[string]fixture, error) {
	defs := []struct {
		name                                           string
		n                                              int
		committed, update, prior, closed, empty, other bool
	}{
		{"pending", 1, false, false, false, false, false, false},
		{"succeeded", 2, true, false, false, false, false, false},
		{"update_multi", 3, true, true, true, false, false, false},
		{"closed_absence", 4, true, true, true, true, false, false},
		{"empty", 5, false, false, false, false, true, false},
		{"collision", 2, true, false, false, false, false, true},
		{"race_after", 1, true, false, false, false, false, false},
	}
	result := make(map[string]fixture)
	for _, d := range defs {
		f, err := build(d.n, d.committed, d.update, d.prior, d.closed, d.empty, d.other)
		if err != nil {
			return nil, err
		}
		f.name = d.name
		result[d.name] = f
	}
	return result, nil
}

// reader gives the application query a prepared witness-finalization snapshot for a
// projection check. It performs the in-memory half of the experiment using the same query
// contract as the database adapter.
type reader struct {
	snapshot app.WitnessFinalizationSnapshot
}

// LoadWitnessFinalization returns the snapshot captured by the projection fixture for the
// current case. No additional store transaction occurs in this adapter.
func (r reader) LoadWitnessFinalization(context.Context, app.AttemptKey, app.GateKey, string) (app.WitnessFinalizationSnapshot, error) {
	return r.snapshot, nil
}

func run() error {
	mode := flag.String("mode", "", "generate privileged fixtures or verify one returned SQL document")
	dir := flag.String("dir", "", "new absolute export directory")
	name := flag.String("case", "", "original fixture name for independent verification")
	file := flag.String("file", "", "returned SQL JSON document")
	missing := flag.Bool("missing", false, "read a nonexistent ID while keeping complete history")
	newClaim := flag.Bool("new-claim", false, "fixture takeover by new-holder at epoch 8; preserve original completion actor")
	flag.Parse()
	all, err := cases()
	if err != nil {
		return err
	}
	switch *mode {
	case "generate":
		if !filepath.IsAbs(*dir) {
			return fmt.Errorf("new absolute export directory required")
		}
		if err := os.Mkdir(*dir, 0700); err != nil {
			return err
		}
		var descriptors []descriptor
		for name, f := range all {
			data, err := finalizationcodec.Encode(f.snapshot)
			if err != nil {
				return err
			}
			if err := os.WriteFile(filepath.Join(*dir, name+".json"), data, 0600); err != nil {
				return err
			}
			descriptors = append(descriptors, descriptor{Name: name, Key: f.snapshot.Work.Key, Gate: f.snapshot.Gate.Key,
				AttemptID: f.current, Role: f.role, Seed: name != "race_after"})
		}
		data, err := json.Marshal(descriptors)
		if err != nil {
			return err
		}
		return os.WriteFile(filepath.Join(*dir, "descriptors.json"), data, 0600)
	case "verify":
		f, ok := all[*name]
		if !ok {
			return fmt.Errorf("unknown expected fixture")
		}
		if *newClaim {
			f.snapshot.Work.Key.WorkerID, f.snapshot.Work.Key.Epoch = "new-holder", 8
		}
		data, err := os.ReadFile(*file)
		if err != nil {
			return err
		}
		got, err := finalizationcodec.Decode(data)
		if err != nil {
			return fmt.Errorf("decode: %w", err)
		}
		aid := f.current
		if *missing {
			aid, f.snapshot.Record = uuid(99, 13), app.WitnessFinalizationRecord{}
		}
		query, err := app.NewWitnessFinalizationQueryService(reader{got}, f.snapshot.Work.Key.Store)
		if err != nil {
			return err
		}
		result, err := query.ReadWitnessFinalization(context.Background(), f.snapshot.Work.Key, f.snapshot.Gate.Key, aid)
		if err != nil {
			if !reflect.DeepEqual(result, app.WitnessFinalizationReadResult{}) {
				return fmt.Errorf("query error exposed metadata")
			}
			return fmt.Errorf("query: %w", err)
		}
		if !reflect.DeepEqual(result.Snapshot, f.snapshot) {
			return fmt.Errorf("materialization differs from original domain proposal")
		}
		fmt.Println("verified " + *name)
		return nil
	default:
		return fmt.Errorf("mode generate or verify required")
	}
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
