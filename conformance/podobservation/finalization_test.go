package podobservation_test

import (
	"context"
	"math"
	"slices"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/application/executor"
	final "pipeline-tool/internal/aprime/application/podfinalization"
	selection "pipeline-tool/internal/aprime/application/podselection"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
	"pipeline-tool/internal/aprime/application/releaseauth"
	"pipeline-tool/internal/aprime/plan"
)

// terminalLedger is a memory oracle only. SQL lock, scope, journal/receipt and
// uncertain transport-commit claims belong to the separate owned live runner.
type terminalLedger struct {
	f         *fixture
	snapshot  final.Snapshot
	before    func()
	writes    int
	uncertain bool
	complete  bool
}

func (l *terminalLedger) LoadPodFinalization(context.Context, string, string) (final.Snapshot, error) {
	if l.complete {
		return final.Snapshot{}, final.ErrFinalization
	}
	l.snapshot.Live.Current.Context = l.f.store.info
	l.snapshot.Live.Current.Signed = l.f.store.signed
	l.snapshot.Live.Current.Receipt = l.f.store.receipt
	return l.snapshot, nil
}
func (l *terminalLedger) CommitPodFinalization(ctx context.Context, e final.Expected, b selection.Binding, verify func(context.Context, final.Snapshot) error) (final.Receipt, error) {
	if l.before != nil {
		l.before()
	}
	snapshot, err := l.LoadPodFinalization(ctx, e.Pod.Work.AttemptID, e.SelectionID)
	if err != nil || verify(ctx, snapshot) != nil {
		return final.Receipt{}, final.ErrFinalization
	}
	l.writes++
	l.complete = true
	if l.uncertain {
		return final.Receipt{}, final.ErrFinalization
	}
	return final.Receipt{CommandID: e.CommandID, SelectionID: e.SelectionID, VerificationID: b.VerificationID, State: final.State, Version: e.Conditions.AttemptVersion + 1, OperationState: final.State, OperationVersion: e.Conditions.OperationVersion + 1, FinalizedAt: l.f.clock.now}, nil
}

func terminalFixture(t *testing.T, profiles ...plan.TransportProfile) (*fixture, *terminalLedger, *final.Service, final.Expected) {
	t.Helper()
	f, selected, selector, se := selectionFixture(t, profiles...)
	p, err := selector.Prepare(context.Background(), se)
	if err != nil {
		t.Fatal(err)
	}
	receipt, err := selector.Record(context.Background(), p)
	if err != nil {
		t.Fatal(err)
	}
	target := f.authority.expected.Spec.Target
	ci := intake.Context{
		Expected: releaseauth.Expected{ControlDomainID: "domain-a", CanonicalizationVersion: executor.TemplateBytesV2, PredicateType: "https://example.invalid/release-authorization/v1", ArtifactDigest: target.ArtifactDigest, SpecDigest: f.expected.Work.TemplateDigest, ClusterIdentity: target.ClusterIdentity, Namespace: f.scope.Namespace, ResourceName: "release", DeploymentName: f.scope.Deployment, Container: f.scope.Container, ClientRequestID: "ci-pod-17", SourceRevision: strings.Repeat("a", 40), AuthorizationLocator: "release-pod-17", TransportProfile: string(f.profile), AllowedConfigRepositories: []string{"https://git.example.test/config"}, TrustEpoch: 1},
		Intent:   intake.Intent{ID: "bbbbbbbb-1111-1111-1111-111111111111", Revision: 1, Stream: "main", RequestKey: "ci-pod-17", Principal: "release-bot", Transport: string(f.profile), Name: f.scope.Deployment, Container: f.scope.Container, SpecDigest: f.expected.Work.TemplateDigest, ArtifactDigest: target.ArtifactDigest, AuthorizationID: "cccccccc-1111-1111-1111-111111111111", GuardPolicyDigest: observationcrypto.Digest([]byte("guard")), Template: slices.Clone(f.expected.Work.Template)},
	}
	e := final.Expected{CommandID: "dddddddd-1111-1111-1111-111111111111", SelectionID: se.SelectionID, PlanID: "eeeeeeee-1111-1111-1111-111111111111", PlanDigest: observationcrypto.Digest([]byte("plan")), Pod: se.Pod, Context: ci, Conditions: selected.conditions}
	live, err := selected.LoadPodSelection(context.Background(), se.Pod.Work.AttemptID)
	if err != nil {
		t.Fatal(err)
	}
	l := &terminalLedger{f: f, snapshot: final.Snapshot{Selected: selection.Recorded{Binding: p.Details(), Conditions: se.Conditions, Version: receipt.Version, RecordedAt: receipt.RecordedAt}, Live: live, Context: intake.CopyContext(ci), PlanID: e.PlanID, PlanDigest: e.PlanDigest, TemplateDigest: e.Pod.Work.TemplateDigest}}
	s, err := final.New(l, f.service, observationcrypto.PodVerifier{})
	if err != nil {
		t.Fatal(err)
	}
	return f, l, s, e
}

func TestPodTerminalQualifiedSuccessAndOneCompletion(t *testing.T) {
	_, l, s, e := terminalFixture(t)
	a, err := s.Authorize(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	if a.Details() != l.snapshot.Selected.Binding {
		t.Fatal("authorization changed the selected exact proof")
	}
	e.Context.Intent.Template[0] ^= 1
	e.Context.Expected.AllowedConfigRepositories[0] = "mutated-repo"
	r, err := s.Finalize(context.Background(), a)
	if err != nil || r.State != "succeeded" || r.Version != 4 || r.OperationVersion != 9 || l.writes != 1 {
		t.Fatal("qualified Pod terminal failed", r, err)
	}
	if r, err = s.Finalize(context.Background(), a); err == nil || r != (final.Receipt{}) || l.writes != 1 {
		t.Fatal("terminal authorization reopened/replayed", r, err)
	}
	if _, err = s.Finalize(context.Background(), final.Authorization{}); err == nil {
		t.Fatal("zero terminal authorization accepted")
	}
}

func TestPodTerminalRetainedAndSelectedRefusals(t *testing.T) {
	for _, fault := range []string{"command", "plan", "plan-digest", "context", "client", "principal", "revision", "transport", "artifact", "physical-cluster", "control-domain", "profile", "owned-uid", "template", "selected-kind", "selected-version", "selected-state", "selected-fence", "proof-ref", "overflow", "record-time", "head", "signature", "qualification"} {
		t.Run(fault, func(t *testing.T) {
			f, l, s, e := terminalFixture(t)
			switch fault {
			case "command":
				e.CommandID = "bad"
			case "plan":
				l.snapshot.PlanID = "aaaaaaaa-1111-1111-1111-111111111111"
			case "plan-digest":
				l.snapshot.PlanDigest = observationcrypto.Digest([]byte("foreign"))
			case "context":
				l.snapshot.Context.Intent.AuthorizationID = "foreign"
			case "client":
				l.snapshot.Context.Expected.ClientRequestID = "foreign"
			case "principal":
				l.snapshot.Context.Intent.Principal = "foreign"
			case "revision":
				l.snapshot.Context.Expected.SourceRevision = strings.Repeat("b", 40)
			case "transport":
				l.snapshot.Context.Expected.TransportProfile = "tor_onion_mtls"
			case "artifact":
				e.Context.Expected.ArtifactDigest = "sha256:" + strings.Repeat("f", 64)
				e.Context.Intent.ArtifactDigest = e.Context.Expected.ArtifactDigest
				l.snapshot.Context = intake.CopyContext(e.Context)
			case "physical-cluster":
				e.Context.Expected.ClusterIdentity = "sha256:" + strings.Repeat("f", 64)
				l.snapshot.Context = intake.CopyContext(e.Context)
			case "control-domain":
				e.Context.Expected.ControlDomainID = "foreign-domain"
				l.snapshot.Context = intake.CopyContext(e.Context)
			case "profile":
				e.Context.Expected.CanonicalizationVersion = executor.TemplateBytesV1
			case "owned-uid":
				e.Pod.Work.ExpectedUID = "existing-uid"
			case "template":
				e.Context.Intent.Template = []byte("foreign")
			case "selected-kind":
				l.snapshot.Selected.Binding.Kind = "observed_current_absence/v1"
			case "selected-version":
				l.snapshot.Selected.Version++
			case "selected-state":
				l.snapshot.Selected.Conditions.AttemptVersion++
			case "selected-fence":
				l.snapshot.Selected.Conditions.FenceEpoch++
			case "proof-ref":
				l.snapshot.Selected.Binding.EnvelopeDigest = "sha256:" + strings.Repeat("0", 64)
			case "overflow":
				e.Conditions.AttemptVersion = math.MaxInt64
				l.snapshot.Live.Conditions.AttemptVersion = math.MaxInt64
				l.snapshot.Selected.Conditions.AttemptVersion = math.MaxInt64
			case "record-time":
				l.snapshot.Selected.RecordedAt = f.clock.now.AddDate(0, 0, 1)
			case "head":
				f.authority.head.Revision++
			case "signature":
				f.store.signed.Envelope = []byte(`{}`)
			case "qualification":
				f.authority.envelope = []byte(`{}`)
			}
			if a, err := s.Authorize(context.Background(), e); err == nil || a.Details() != (selection.Binding{}) || l.writes != 0 {
				t.Fatalf("unsafe Pod terminal authorized: %s %v", fault, err)
			}
		})
	}
}

func TestPodTerminalRechecksBeforeStateWrite(t *testing.T) {
	for _, fault := range []string{"client", "plan", "attempt-version", "operation-version", "fence", "selection-version", "proof-ref", "head", "key", "signature", "pending", "qualification"} {
		t.Run(fault, func(t *testing.T) {
			f, l, s, e := terminalFixture(t)
			a, err := s.Authorize(context.Background(), e)
			if err != nil {
				t.Fatal(err)
			}
			l.before = func() {
				switch fault {
				case "client":
					l.snapshot.Context.Expected.ClientRequestID = "foreign"
				case "plan":
					l.snapshot.PlanDigest = observationcrypto.Digest([]byte("foreign"))
				case "attempt-version":
					l.snapshot.Live.Conditions.AttemptVersion++
				case "operation-version":
					l.snapshot.Live.Conditions.OperationVersion++
				case "fence":
					l.snapshot.Live.Conditions.FenceEpoch++
				case "selection-version":
					l.snapshot.Live.Conditions.SelectionVersion++
				case "proof-ref":
					l.snapshot.Selected.Binding.EnvelopeDigest = "sha256:" + strings.Repeat("0", 64)
				case "head":
					f.authority.head.Revision++
				case "key":
					f.store.info.KeyStatus = "revoked"
				case "signature":
					f.store.signed.Envelope = []byte(`{}`)
				case "pending":
					f.store.info.RequestState = "issued"
				case "qualification":
					f.authority.envelope = []byte(`{}`)
				}
			}
			if r, err := s.Finalize(context.Background(), a); err == nil || r != (final.Receipt{}) || l.writes != 0 {
				t.Fatalf("stale Pod terminal committed: %s %v", fault, err)
			}
		})
	}
}

func TestPodTerminalUncertainCommitWithholdsReceipt(t *testing.T) {
	_, l, s, e := terminalFixture(t)
	a, err := s.Authorize(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	l.uncertain = true
	if r, err := s.Finalize(context.Background(), a); err == nil || r != (final.Receipt{}) || l.writes != 1 {
		t.Fatal("uncertain terminal COMMIT returned receipt", r, err)
	}
	if _, err = s.Finalize(context.Background(), a); err == nil || l.writes != 1 {
		t.Fatal("uncertain terminal COMMIT reopened attempt")
	}
}
