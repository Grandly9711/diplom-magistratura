package finalizationstore

import (
	"crypto/sha256"
	"fmt"
	"testing"
	"time"

	attemptcontracts "pipeline-tool/conformance/attemptstore"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

func fixtureID(n, slot int) string {
	return fmt.Sprintf("00000000-0000-4000-8000-%012d", n*100+slot)
}

// scenarioSeed constructs exact journal inputs independently of the factory.
// UUIDs and the RG-02 hash are fixture metadata, not real cluster registration;
// proof/check references likewise assert no signature verification.
func scenarioSeed(t *testing.T, n int, committed, absence, reconciling bool) Seed {
	t.Helper()
	store := app.StoreIdentity{UUID: fixtureID(0, 90), SchemaVersion: 1, CanonicalizationVersion: 1}
	physical := fixtureID(0, 1)
	if n == 3 {
		physical = fixtureID(0, 2)
	}
	cluster := fmt.Sprintf("sha256:%x", sha256.Sum256([]byte("a-prime/physical-cluster/v1\n"+store.UUID+"\n"+physical)))
	id := effect.Identity{OperationID: fixtureID(n, 1), EffectID: fixtureID(n, 2), PlanID: fixtureID(n, 3)}
	key := app.AttemptKey{Store: store, Scope: app.Scope{ControlDomainID: fixtureID(0, 91),
		PlacementID: fixtureID(n, 4), CoordinationID: fixtureID(n, 5)},
		WorkerID: fmt.Sprintf("reader-worker-%d", n), Epoch: 7, Identity: id}
	targetSpec, err := target.New(target.Fields{ClusterIdentity: cluster, Namespace: "workloads",
		APIVersion: "apps/v1", Kind: "Deployment", Name: fmt.Sprintf("service-%d", n), Container: "app"})
	setup(t, err)
	metadata := plan.Metadata{Identity: id, Target: targetSpec, IntentRef: fixtureID(n, 6), IntentRevision: 42,
		PrincipalRef: fixtureID(n, 7), ClientRequestID: fixtureID(n, 8), Transport: plan.DirectMTLS,
		OwnerRef: fixtureID(n, 9), ArtifactAuthorizationRef: fixtureID(n, 10), DesiredStateRef: fixtureID(n, 11)}
	p, err := plan.NewCreate(metadata, plan.AbsenceSnapshot{Target: targetSpec, ObservationRef: fixtureID(n, 12)})
	setup(t, err)
	op := app.OperationSnapshot{ID: id.OperationID, Version: 10, State: app.OperationActive,
		Intent: app.AcceptedIntent{Target: metadata.Target, IntentRef: metadata.IntentRef, IntentRevision: metadata.IntentRevision,
			PrincipalRef: metadata.PrincipalRef, ClientRequestID: metadata.ClientRequestID, Transport: metadata.Transport,
			OwnerRef: metadata.OwnerRef, ArtifactAuthorizationRef: metadata.ArtifactAuthorizationRef, DesiredStateRef: metadata.DesiredStateRef}}
	attemptID := fixtureID(n, 13)
	binding := effect.Binding{Identity: id, AttemptID: attemptID}
	entries := []effect.JournalEntry{{Kind: effect.BeginAttemptEntry, AttemptID: attemptID, EffectVersion: 1}}
	advance := func(event attempt.Event, kind effect.BasisKind, ref, reservation string) {
		input := effect.Input{Event: event, ReservationRef: reservation}
		if kind != "" {
			input.Basis = effect.Basis{Kind: kind, Reference: ref, Binding: binding}
		}
		entries = append(entries, effect.JournalEntry{Kind: effect.AdvanceEntry, AttemptID: attemptID,
			EffectVersion: int64(len(entries) + 1), AttemptVersion: int64(len(entries)), Input: input})
	}
	advance(attempt.GuardAllow, effect.GuardDecisionRecord, fixtureID(n, 14), fixtureID(n, 15))
	advance(attempt.DispatchCommitted, effect.AuthorizedCommandRecord, fixtureID(n, 16), "")
	advance(attempt.ResponseReceived, effect.ReceiptRecord, fixtureID(n, 17), "")
	beforeState := attempt.Verifying
	if reconciling {
		advance(attempt.EvidenceUnavailable, "", "", "")
		advance(attempt.ReconciliationStarted, "", "", "")
		beforeState = attempt.Reconciling
	}
	gate := app.GateSnapshot{Key: app.GateKey{Store: store, Cluster: app.PhysicalClusterID(physical)},
		Generation: app.GateGeneration{Version: 2, AdmissionEpoch: 1}, Stage: app.GateOpen, ProfileRef: fixtureID(0, 92)}
	var record app.WitnessFinalizationRecord
	if committed {
		event, kind, state := attempt.EffectObserved, effect.WitnessEffectRecord, attempt.Succeeded
		if absence {
			event, kind, state = attempt.CurrentAbsenceObserved, effect.WitnessAbsenceRecord, attempt.ReconciledAbsent
		}
		before := int64(len(entries))
		advance(event, kind, fixtureID(n, 18), "")
		record = app.WitnessFinalizationRecord{Command: app.WitnessFinalizationCommand{ID: fixtureID(n, 19),
			Gate: gate.Key, Scope: key.Scope, Identity: id, AttemptID: attemptID, ExpectedOperationVersion: op.Version,
			ExpectedEffectVersion: before, ExpectedAttemptVersion: before - 1, ExpectedAttemptState: beforeState, VerificationRef: fixtureID(n, 18)},
			Outcome: entries[len(entries)-1].Input.Basis, SignatureCheckRef: fixtureID(n, 20), CheckedVerificationRef: fixtureID(n, 18),
			ContentDigest: "fixture-content-digest", CheckedContentDigest: "fixture-content-digest", State: state,
			EffectVersion: before + 1, AttemptVersion: before, WorkerID: key.WorkerID, Epoch: key.Epoch,
			CommittedAt: time.Date(2026, 10, 16, 12, 0, 0, 0, time.UTC)}
	}
	s := Seed{Work: attemptcontracts.Seed{Key: key, Placement: app.Placement{ClusterIdentity: cluster,
		Namespace: "workloads", Deployment: fmt.Sprintf("service-%d", n)}, Operation: op, Plan: p,
		EffectVersion: int64(len(entries)), Journal: entries}, Gate: gate, Record: record}
	_, err = s.Snapshot()
	setup(t, err)
	return s
}

func setup(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatalf("fixture setup: %v", err)
	}
}

// withPriorAttempt installs a legal retry prefix, preserving original inputs and
// current Attempt counters while advancing Effect counters by the prefix length.
// Dispatched history needs NoEffectProof; current absence cannot permit retry.
func withPriorAttempt(t *testing.T, s Seed, dispatched bool) Seed {
	t.Helper()
	id := fixtureID(8, 40)
	binding := effect.Binding{Identity: s.Work.Key.Identity, AttemptID: id}
	prefix := []effect.JournalEntry{{Kind: effect.BeginAttemptEntry, AttemptID: id, EffectVersion: 1}}
	advance := func(event attempt.Event, kind effect.BasisKind, ref, reservation string) {
		input := effect.Input{Event: event, ReservationRef: reservation}
		if kind != "" {
			input.Basis = effect.Basis{Kind: kind, Reference: ref, Binding: binding}
		}
		prefix = append(prefix, effect.JournalEntry{Kind: effect.AdvanceEntry, AttemptID: id,
			EffectVersion: int64(len(prefix) + 1), AttemptVersion: int64(len(prefix)), Input: input})
	}
	advance(attempt.GuardAllow, effect.GuardDecisionRecord, fixtureID(8, 41), fixtureID(8, 42))
	if dispatched {
		advance(attempt.DispatchCommitted, effect.AuthorizedCommandRecord, fixtureID(8, 43), "")
		advance(attempt.DispatchUncertain, "", "", "")
		advance(attempt.ReconciliationStarted, "", "", "")
		advance(attempt.NoEffectProven, effect.NoEffectProofRecord, fixtureID(8, 44), "")
	} else {
		advance(attempt.CancelBeforeDispatch, effect.CancellationRecord, fixtureID(8, 45), "")
	}
	offset := int64(len(prefix))
	for _, entry := range s.Work.Journal {
		entry.EffectVersion += offset
		prefix = append(prefix, entry)
	}
	s.Work.Journal, s.Work.EffectVersion = prefix, s.Work.EffectVersion+offset
	if s.Record.Command.ID != "" {
		s.Record.Command.ExpectedEffectVersion += offset
		s.Record.EffectVersion += offset
	}
	_, err := s.Snapshot()
	setup(t, err)
	return s
}
