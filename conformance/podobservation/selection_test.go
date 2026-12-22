package podobservation_test

import (
	"context"
	"math"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	selection "pipeline-tool/internal/aprime/application/podselection"
	"pipeline-tool/internal/aprime/plan"
)

// selectionLedger supplies the Pod selection snapshot, lease and conditions and records
// an accepted binding. Hooks and an uncertain outcome let the test distinguish evaluation
// before the transaction from a confirmed selection.
type selectionLedger struct {
	f          *fixture
	conditions selection.Conditions
	lease      time.Time
	before     func()
	stored     []selection.Binding
	uncertain  bool
}

func (l *selectionLedger) LoadPodSelection(context.Context, string) (selection.Snapshot, error) {
	return selection.Snapshot{Current: pod.Stored{Context: l.f.store.info, Signed: l.f.store.signed, Receipt: l.f.store.receipt}, Conditions: l.conditions, LeaseUntil: l.lease}, nil
}
func (l *selectionLedger) CommitPodSelection(ctx context.Context, e selection.Expected, b selection.Binding, verify func(context.Context, selection.Snapshot) error) (selection.Receipt, error) {
	if l.before != nil {
		l.before()
	}
	snapshot, _ := l.LoadPodSelection(ctx, e.Pod.Work.AttemptID)
	if err := verify(ctx, snapshot); err != nil {
		return selection.Receipt{}, err
	}
	l.stored = append(l.stored, b)
	l.conditions.SelectionVersion++
	if l.uncertain {
		return selection.Receipt{}, selection.ErrSelection
	}
	return selection.Receipt{SelectionID: e.SelectionID, Kind: selection.Kind, VerificationID: b.VerificationID, Version: l.conditions.SelectionVersion, RecordedAt: l.f.clock.now}, nil
}
func selectionFixture(t *testing.T, inputs ...podFixtureInput) (*fixture, *selectionLedger, *selection.Service, selection.Expected) {
	t.Helper()
	f := setup(t, inputs...)
	f.collect(t)
	if f.profile == plan.I2PDestinationTLS || f.profile == plan.TorExitTLS {
		// Finalization and outcome use the public-only inspector composition.
		inspector, err := pod.New(f.store, f.authority, observationcrypto.PodVerifier{}, observationprojection.PodCodec{}, nil, nil, f.scope, f.trust)
		if err != nil {
			t.Fatal(err)
		}
		f.service = inspector
	}
	l := &selectionLedger{f: f, conditions: selection.Conditions{AttemptState: "verifying", AttemptVersion: 3, OperationVersion: 8, FenceEpoch: 2}, lease: f.clock.now.Add(50 * time.Second)}
	s, err := selection.New(l, f.service, observationcrypto.PodVerifier{})
	if err != nil {
		t.Fatal(err)
	}
	e := selection.Expected{SelectionID: "12345678-1111-1111-1111-111111111111", Pod: f.expected, Conditions: l.conditions}
	return f, l, s, e
}

func TestPodSelectionRecordsOnlyExactQualifiedProof(t *testing.T) {
	f, l, s, e := selectionFixture(t)
	p, err := s.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	b := p.Details()
	if b.Kind != selection.Kind || b.Profile != pod.Profile || b.Head != e.Pod.Head || b.Qualification != e.Pod.Qualification || b.EnvelopeDigest != observationcrypto.Digest(f.store.signed.Envelope) || b.DeploymentUID == "" || b.PodUID == "" || b.ValidUntil.After(l.lease) {
		t.Fatal("missing exact selection commitment", b)
	}
	// The proposal owns retained bytes; mutating the caller's body cannot change it.
	e.Pod.Work.Template[0] ^= 1
	r, err := s.Record(context.Background(), p)
	if err != nil || r.Version != 1 || len(l.stored) != 1 {
		t.Fatal(r, err)
	}
	if r, err = s.Record(context.Background(), p); err == nil || r != (selection.Receipt{}) || len(l.stored) != 1 {
		t.Fatal("Pod selection replay advanced head", r, err)
	}
	if r, err = s.Record(context.Background(), selection.Proposal{}); err == nil || r != (selection.Receipt{}) {
		t.Fatal("zero Pod selection proposal recorded")
	}
}

func TestPodSelectionRefusesBeforePrepare(t *testing.T) {
	for _, fault := range []string{"state", "attempt-version", "operation-version", "fence", "selection-version", "overflow", "expired-lease", "bad-id", "head", "key", "signature", "qualification", "differs", "wrong-envelope"} {
		t.Run(fault, func(t *testing.T) {
			f, l, s, e := selectionFixture(t)
			switch fault {
			case "state":
				e.Conditions.AttemptState = "succeeded"
				l.conditions = e.Conditions
			case "attempt-version":
				e.Conditions.AttemptVersion++
			case "operation-version":
				e.Conditions.OperationVersion++
			case "fence":
				e.Conditions.FenceEpoch++
			case "selection-version":
				e.Conditions.SelectionVersion++
			case "overflow":
				e.Conditions.SelectionVersion = math.MaxInt64
				l.conditions = e.Conditions
			case "expired-lease":
				l.lease = f.clock.now
			case "bad-id":
				e.SelectionID = "bad"
			case "head":
				f.authority.head.Revision++
			case "key":
				f.store.info.KeyStatus = "revoked"
			case "signature":
				f.store.signed.Envelope[len(f.store.signed.Envelope)-4] ^= 1
			case "qualification":
				f.authority.envelope = []byte(`{}`)
			case "differs":
				m := f.message(t)
				editPod(t, &m.Responses, func(v map[string]any) { v["spec"].(map[string]any)["nodeName"] = "unapproved-node" })
				f.sign(t, m)
			case "wrong-envelope":
				f.store.signed.Envelope = []byte(`{}`)
			}
			if p, err := s.Prepare(context.Background(), e); err == nil || p.Details() != (selection.Binding{}) || len(l.stored) != 0 {
				t.Fatalf("unsafe Pod proof selection prepared: %s %v", fault, err)
			}
		})
	}
}

func TestPodSelectionReverifiesUnderCommitLocks(t *testing.T) {
	for _, fault := range []string{"state", "attempt-version", "operation-version", "fence", "selection-version", "newer-round", "lease", "lease-during-crypto", "head", "key", "signature", "qualification", "different-proof"} {
		t.Run(fault, func(t *testing.T) {
			f, l, s, e := selectionFixture(t)
			p, err := s.Prepare(context.Background(), e)
			if err != nil {
				t.Fatal(err)
			}
			l.before = func() {
				switch fault {
				case "state":
					l.conditions.AttemptState = "indeterminate"
				case "attempt-version":
					l.conditions.AttemptVersion++
				case "operation-version":
					l.conditions.OperationVersion++
				case "fence":
					l.conditions.FenceEpoch++
				case "selection-version":
					l.conditions.SelectionVersion++
				case "newer-round":
					f.store.info.RequestState = "issued"
				case "lease":
					l.lease = f.clock.now
				case "lease-during-crypto":
					f.clock.now = l.lease
				case "head":
					f.authority.head.Revision++
				case "key":
					f.store.info.KeyStatus = "revoked"
				case "signature":
					f.store.signed.Envelope = []byte(`{}`)
				case "qualification":
					f.authority.envelope = []byte(`{}`)
				case "different-proof":
					f.store.receipt.VerificationID = "aaaaaaaa-1111-1111-1111-111111111111"
				}
			}
			if r, err := s.Record(context.Background(), p); err == nil || r != (selection.Receipt{}) || len(l.stored) != 0 {
				t.Fatalf("stale Pod selection recorded under locks: %s %v", fault, err)
			}
		})
	}
}

func TestPodSelectionUncertainCommitReturnsNoReceipt(t *testing.T) {
	_, l, s, e := selectionFixture(t)
	p, err := s.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	l.uncertain = true
	if r, err := s.Record(context.Background(), p); err == nil || r != (selection.Receipt{}) || len(l.stored) != 1 {
		t.Fatal("lost Pod selection commit returned a receipt", r, err)
	}
	if _, err = s.Record(context.Background(), p); err == nil || len(l.stored) != 1 {
		t.Fatal("uncertain Pod selection replayed mutation")
	}
}
