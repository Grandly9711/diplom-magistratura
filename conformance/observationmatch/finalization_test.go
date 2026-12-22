package observationmatch_test

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	absence "pipeline-tool/internal/aprime/application/absencefinalization"
	selection "pipeline-tool/internal/aprime/application/observationselection"
)

// finalLedger supplies an absence-finalization snapshot and counts attempted writes. A
// configured error lets the test check which decision and receipt, if any, the caller can
// observe.
type finalLedger struct {
	snapshot absence.Snapshot
	writes   int
	err      error
}

func (l *finalLedger) LoadAbsenceFinalization(context.Context, string, string) (absence.Snapshot, error) {
	return l.snapshot, l.err
}
func (l *finalLedger) CommitAbsenceFinalization(ctx context.Context, e absence.Expected, b selection.Binding, verify func(context.Context, absence.Snapshot) error) (absence.Receipt, error) {
	if l.err != nil {
		return absence.Receipt{}, l.err
	}
	if err := verify(ctx, l.snapshot); err != nil {
		return absence.Receipt{}, err
	}
	l.writes++
	l.snapshot.Live.Conditions.AttemptState = absence.State
	l.snapshot.Live.Conditions.AttemptVersion++
	return absence.Receipt{CommandID: e.CommandID, SelectionID: e.SelectionID, VerificationID: b.VerificationID, State: absence.State, Version: l.snapshot.Live.Conditions.AttemptVersion, OperationState: "failed", OperationVersion: e.Conditions.OperationVersion + 1, FinalizedAt: l.snapshot.Live.Current.Stored.Context.DatabaseNow}, nil
}
func finalizer(t *testing.T) (*fixture, *finalLedger, *absence.Service, absence.Expected) {
	t.Helper()
	f, l, selector, e := selected(t)
	p, err := selector.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	snapshot := absence.Snapshot{Selected: selection.Recorded{Binding: p.Details(), Conditions: e.Conditions, Version: 1, RecordedAt: l.snapshot.Current.Stored.Context.DatabaseNow}, Live: l.snapshot}
	snapshot.Live.Conditions.SelectionVersion = 1
	ledger := &finalLedger{snapshot: snapshot}
	service, err := absence.New(ledger, observationcrypto.Verifier{}, observationprojection.Codec{}, f.scope, f.trust)
	if err != nil {
		t.Fatal(err)
	}
	return f, ledger, service, absence.Expected{CommandID: "bbbbbbbb-1111-1111-1111-111111111111", SelectionID: e.SelectionID, Work: e.Work, Conditions: snapshot.Live.Conditions}
}
func TestQualifiedAbsenceDerivesOnlyReconciledAbsent(t *testing.T) {
	_, l, s, e := finalizer(t)
	a, err := s.Authorize(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = s.Finalize(context.Background(), absence.Authorization{}); err == nil || l.writes != 0 {
		t.Fatal("zero terminal authorization used")
	}
	r, err := s.Finalize(context.Background(), a)
	if err != nil || r.State != "reconciled_absent" || r.Version != 4 || l.writes != 1 {
		t.Fatal(r, err)
	}
	if _, err = s.Finalize(context.Background(), a); err == nil || l.writes != 1 {
		t.Fatal("copied terminal authorization applied twice")
	}
}
func TestFinalizerRechecksSelectedCurrentProof(t *testing.T) {
	for _, fault := range []string{"selection-head", "selected-binding", "selected-version", "recorded-state", "Attempt-CAS", "Operation-CAS", "epoch", "body", "signature", "revoked", "expired", "store"} {
		t.Run(fault, func(t *testing.T) {
			_, l, s, e := finalizer(t)
			a, err := s.Authorize(context.Background(), e)
			if err != nil {
				t.Fatal("positive authorization", err)
			}
			snapshot := &l.snapshot
			switch fault {
			case "selection-head":
				snapshot.Live.Conditions.SelectionVersion++
			case "selected-binding":
				snapshot.Selected.Binding.RequestID = "foreign"
			case "selected-version":
				snapshot.Selected.Version++
			case "recorded-state":
				snapshot.Selected.Conditions.AttemptVersion++
			case "Attempt-CAS":
				snapshot.Live.Conditions.AttemptVersion++
			case "Operation-CAS":
				snapshot.Live.Conditions.OperationVersion++
			case "epoch":
				snapshot.Live.Conditions.FenceEpoch++
			case "body":
				snapshot.Live.Current.ResponseBody = []byte("foreign")
			case "signature":
				snapshot.Live.Current.Stored.Signed.Envelope = []byte("foreign")
			case "revoked":
				snapshot.Live.Current.Stored.Context.KeyStatus = "revoked"
			case "expired":
				snapshot.Live.Current.Stored.Context.DatabaseNow = snapshot.Selected.Binding.ValidUntil.Add(time.Second)
			case "store":
				l.err = errors.New("new round or store unavailable")
			}
			if r, err := s.Finalize(context.Background(), a); err == nil || r.CommandID != "" || l.writes != 0 {
				t.Fatalf("stale terminal proof applied: %s %+v %v writes=%d", fault, r, err, l.writes)
			}
		})
	}
}
func TestForgedSelectionAndValidLabelCannotReplaceSignature(t *testing.T) {
	_, l, s, e := finalizer(t)
	signed := &l.snapshot.Live.Current.Stored.Signed
	var frame map[string]any
	if json.Unmarshal(signed.Envelope, &frame) != nil {
		t.Fatal("fixture")
	}
	signature := frame["signatures"].([]any)[0].(map[string]any)
	bytes, err := base64.StdEncoding.DecodeString(signature["sig"].(string))
	if err != nil {
		t.Fatal(err)
	}
	bytes[0] ^= 1
	signature["sig"] = base64.StdEncoding.EncodeToString(bytes)
	signed.Envelope, _ = json.Marshal(frame)
	signed.SignatureDigest = observationcrypto.Digest(bytes)
	l.snapshot.Selected.Binding.SignatureDigest = signed.SignatureDigest
	if _, err = s.Authorize(context.Background(), e); err == nil {
		t.Fatal("forged selection authorized invalid actual signature")
	}
}

func TestFinalizerRejectsForeignRecordedBinding(t *testing.T) {
	_, l, s, e := finalizer(t)
	l.snapshot.Selected.Binding.PayloadDigest = "foreign"
	if _, err := s.Authorize(context.Background(), e); err == nil {
		t.Fatal("foreign recorded binding authorized")
	}
}

func TestPresentFactsNeverDeriveAbsenceTerminal(t *testing.T) {
	f, l, s, e := finalizer(t)
	f.response(t, []byte(object), 200)
	l.snapshot.Live.Current = f.store.current
	signed := f.store.current.Stored.Signed
	l.snapshot.Selected.Binding.PayloadDigest = signed.PayloadDigest
	l.snapshot.Selected.Binding.SignatureDigest = signed.SignatureDigest
	l.snapshot.Selected.Binding.ResponseDigest = f.message.Snapshot.ResponseDigest
	if _, err := s.Authorize(context.Background(), e); err == nil {
		t.Fatal("present signed facts authorized an absence terminal")
	}
}
