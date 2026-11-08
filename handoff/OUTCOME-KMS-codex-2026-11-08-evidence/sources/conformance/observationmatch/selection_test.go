package observationmatch_test

import (
	"context"
	"errors"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	selection "pipeline-tool/internal/aprime/application/observationselection"
)

// selectionLedger supplies explicit transaction snapshots; real row locking and
// COMMIT behavior are verified separately by the owned PostgreSQL profile.
type selectionLedger struct {
	snapshot selection.Snapshot
	writes   int
	err      error
}

func (l *selectionLedger) LoadSelection(context.Context, string) (selection.Snapshot, error) {
	return l.snapshot, l.err
}
func (l *selectionLedger) CommitSelection(ctx context.Context, e selection.Expected, b selection.Binding, check func(context.Context, selection.Snapshot) error) (selection.Receipt, error) {
	if l.err != nil {
		return selection.Receipt{}, l.err
	}
	if err := check(ctx, l.snapshot); err != nil {
		return selection.Receipt{}, err
	}
	l.writes++
	l.snapshot.Conditions.SelectionVersion++
	return selection.Receipt{SelectionID: b.SelectionID, Kind: b.Kind, VerificationID: b.VerificationID, Version: l.snapshot.Conditions.SelectionVersion, Round: b.Round, RecordedAt: l.snapshot.Current.Stored.Context.DatabaseNow}, nil
}
func selected(t *testing.T) (*fixture, *selectionLedger, *selection.Service, selection.Expected) {
	t.Helper()
	f := setup(t)
	f.response(t, []byte(`{"apiVersion":"v1","kind":"Status","reason":"NotFound","code":404,"details":{"group":"apps","kind":"deployments","name":"test-app"}}`), 404)
	c := selection.Conditions{AttemptState: "verifying", AttemptVersion: 3, OperationVersion: 1, FenceEpoch: 1, SelectionVersion: 0}
	l := &selectionLedger{snapshot: selection.Snapshot{Current: f.store.current, Conditions: c, TemplateDigest: f.expected.TemplateDigest}}
	s, err := selection.New(l, observationcrypto.Verifier{}, observationprojection.Codec{}, f.scope, f.trust)
	if err != nil {
		t.Fatal(err)
	}
	return f, l, s, selection.Expected{SelectionID: "aaaaaaaa-1111-1111-1111-111111111111", Work: f.expected, Conditions: c}
}

func TestTypedSelectionRequiresActualAbsenceAndOpaqueProposal(t *testing.T) {
	_, l, s, e := selected(t)
	p, err := s.Prepare(context.Background(), e)
	if err != nil || p.Details().Kind != selection.Kind {
		t.Fatal(p.Details(), err)
	}
	view := p.Details()
	view.Kind = "succeeded"
	if _, err = s.Record(context.Background(), selection.Proposal{}); err == nil || l.writes != 0 {
		t.Fatal("zero proposal recorded")
	}
	r, err := s.Record(context.Background(), p)
	if err != nil || r.Kind != selection.Kind || r.Version != 1 || l.writes != 1 {
		t.Fatal(r, err, l.writes)
	}
	if _, err = s.Record(context.Background(), p); err == nil || l.writes != 1 {
		t.Fatal("copied proposal bypassed selection CAS")
	}
	f, l, s, e := selected(t)
	f.response(t, []byte(object), 200)
	l.snapshot.Current = f.store.current
	if _, err = s.Prepare(context.Background(), e); err == nil {
		t.Fatal("present fields became an absence proposal")
	}
}

func TestSelectionRechecksLockedSnapshot(t *testing.T) {
	for _, fault := range []string{"round", "request", "state-version", "operation-version", "fence", "selection-version", "template", "key", "signature", "expired", "store-error"} {
		t.Run(fault, func(t *testing.T) {
			_, l, s, e := selected(t)
			p, err := s.Prepare(context.Background(), e)
			if err != nil {
				t.Fatal("positive proposal", err)
			}
			snapshot := &l.snapshot
			switch fault {
			case "round":
				snapshot.Current.Round++
			case "request":
				snapshot.Current.RequestID = "foreign"
			case "state-version":
				snapshot.Conditions.AttemptVersion++
			case "operation-version":
				snapshot.Conditions.OperationVersion++
			case "fence":
				snapshot.Conditions.FenceEpoch++
			case "selection-version":
				snapshot.Conditions.SelectionVersion++
			case "template":
				snapshot.TemplateDigest = "foreign"
			case "key":
				snapshot.Current.Stored.Context.KeyStatus = "revoked"
			case "signature":
				snapshot.Current.Stored.Signed.Envelope = []byte(`{"payloadType":"foreign"}`)
			case "expired":
				snapshot.Current.Stored.Context.DatabaseNow = snapshot.Current.Stored.Context.Challenge.ExpiresAt.Add(time.Second)
			case "store-error":
				l.err = errors.New("latest pending/unavailable")
			}
			if r, err := s.Record(context.Background(), p); err == nil || r.SelectionID != "" || l.writes != 0 {
				t.Fatalf("changed locked selection recorded: %s %+v %v writes=%d", fault, r, err, l.writes)
			}
		})
	}
}

func TestSelectionRetainsInputsAndSeparatesHistoricalEpoch(t *testing.T) {
	_, l, s, e := selected(t)
	l.snapshot.Conditions.FenceEpoch = 2
	e.Conditions.FenceEpoch = 2
	p, err := s.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal("old Attempt evidence cannot be inspected at new coordinator epoch", err)
	}
	e.Work.Template[0] ^= 1 // proposal owns its retained bytes
	if _, err = s.Record(context.Background(), p); err != nil {
		t.Fatal("retained proposal mutated by caller", err)
	}
}
