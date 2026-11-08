package observationmatch_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/base64"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/application/executor"
	selection "pipeline-tool/internal/aprime/application/observationselection"
	outcome "pipeline-tool/internal/aprime/application/outcomepreparation"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
	"pipeline-tool/internal/aprime/application/releaseauth"
)

// outcomeReader supplies explicit coherent snapshots, not SQL guarantees. Real
// terminal selection/journal/read privileges are exercised in the live profile.
type outcomeReader struct {
	snapshot outcome.Snapshot
	err      error
}

func (r *outcomeReader) ReadAbsenceOutcome(context.Context, string) (outcome.Snapshot, error) {
	return r.snapshot, r.err
}

func outcomeFixture(t *testing.T) (*fixture, *outcomeReader, *outcome.Service, outcome.Expected) {
	t.Helper()
	f, l, _, se := selected(t)
	key := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{11}, ed25519.SeedSize))
	f.trust.PublicKey = key.Public().(ed25519.PublicKey)
	f.trust.KeyDigest = observationcrypto.Digest(f.trust.PublicKey)
	f.store.current.Stored.Context.KeyDigest = f.trust.KeyDigest
	f.signer, _ = observationcrypto.NewSigner(f.trust.KeyID, key)
	f.seal(t)
	l.snapshot.Current = f.store.current
	b, err := selection.Assess(context.Background(), se, l.snapshot, f.scope, f.trust, observationcrypto.Verifier{}, observationprojection.Codec{})
	if err != nil {
		t.Fatal(err)
	}
	now := f.store.current.Stored.Context.DatabaseNow
	ci := intake.Context{
		Expected: releaseauth.Expected{ControlDomainID: "domain-a", CanonicalizationVersion: executor.TemplateBytesV1, PredicateType: "https://example.invalid/release-authorization/v1", ArtifactDigest: "sha256:" + strings.Repeat("a", 64), SpecDigest: f.expected.TemplateDigest, ClusterIdentity: observationcrypto.Digest([]byte("cluster")), Namespace: f.scope.Namespace, ResourceName: "release", DeploymentName: f.scope.Deployment, Container: f.scope.Container, ClientRequestID: "ci-run-17", SourceRevision: strings.Repeat("a", 40), AuthorizationLocator: "release-17", TransportProfile: "direct_mtls", AllowedConfigRepositories: []string{"https://git.example.test/config"}, TrustEpoch: 1},
		Intent:   intake.Intent{ID: "bbbbbbbb-1111-1111-1111-111111111111", Revision: 1, Stream: "main", RequestKey: "ci-run-17", Principal: "release-bot", Transport: "direct_mtls", Name: f.scope.Deployment, Container: f.scope.Container, SpecDigest: f.expected.TemplateDigest, ArtifactDigest: "sha256:" + strings.Repeat("a", 64), AuthorizationID: "cccccccc-1111-1111-1111-111111111111", GuardPolicyDigest: observationcrypto.Digest([]byte("guard")), Template: bytes.Clone(f.expected.Template)},
	}
	e := outcome.Expected{FinalizationID: "dddddddd-1111-1111-1111-111111111111", PlanID: "eeeeeeee-1111-1111-1111-111111111111", PlanDigest: observationcrypto.Digest([]byte("plan")), AttemptVersion: 4, OperationVersion: 2, Context: ci, Work: f.expected}
	c := se.Conditions
	c.SelectionVersion = 1
	r := &outcomeReader{snapshot: outcome.Snapshot{Completion: outcome.Completion{CommandID: e.FinalizationID, SelectionID: se.SelectionID, VerificationID: b.VerificationID, State: "reconciled_absent", Version: 4, SelectionVersion: 1, FinalizedAt: now, Binding: b, Conditions: c}, Selected: selection.Recorded{Binding: b, Conditions: se.Conditions, Version: 1, RecordedAt: now}, Current: f.store.current, Context: intake.CopyContext(ci), PlanID: e.PlanID, PlanDigest: e.PlanDigest, TemplateDigest: f.expected.TemplateDigest, AttemptState: "reconciled_absent", AttemptVersion: 4, OperationState: "failed", OperationCode: "ReconciledAbsent", OperationVersion: 2}}
	s, err := outcome.New(r, observationcrypto.Verifier{}, observationprojection.Codec{}, outcomecodec.Codec{}, f.scope, f.trust)
	if err != nil {
		t.Fatal(err)
	}
	return f, r, s, e
}

func TestOutcomePreparationDeterministicAndExact(t *testing.T) {
	_, r, s, e := outcomeFixture(t)
	first, err := s.Prepare(context.Background(), e)
	if err != nil || first.Digest != observationcrypto.Digest(first.Statement) || first.PayloadType != outcome.PayloadType {
		t.Fatal(first, err)
	}
	r.snapshot.Current.Stored.Context.DatabaseNow = r.snapshot.Current.Stored.Context.DatabaseNow.Add(time.Second)
	second, err := s.Prepare(context.Background(), e)
	if err != nil || !bytes.Equal(first.Statement, second.Statement) || first.Digest != second.Digest {
		t.Fatal("verification time changed frozen statement", err)
	}
	var wire struct {
		Type    string `json:"_type"`
		Subject []struct {
			Digest map[string]string `json:"digest"`
		} `json:"subject"`
		Predicate struct {
			Verdict, ObservedState, EffectHistory string
			Target                                map[string]any
			Witness                               struct{ Payload, Envelope, ResponseBody []byte }
		}
	}
	if json.Unmarshal(first.Statement, &wire) != nil || wire.Type != "https://in-toto.io/Statement/v1" || len(wire.Subject) != 1 || wire.Subject[0].Digest["sha256"] != strings.Repeat("a", 64) || wire.Predicate.Verdict != "reconciled_absent" || wire.Predicate.ObservedState != "currently_absent" || wire.Predicate.EffectHistory != "unknown" || wire.Predicate.Target["presence"] != "absent" || wire.Predicate.Target["uid"] != nil || !bytes.Equal(wire.Predicate.Witness.Payload, r.snapshot.Current.Stored.Signed.Payload) || !bytes.Equal(wire.Predicate.Witness.Envelope, r.snapshot.Current.Stored.Signed.Envelope) || !bytes.Equal(wire.Predicate.Witness.ResponseBody, r.snapshot.Current.ResponseBody) {
		t.Fatal("unsigned profile lost exact proof or invented success/incarnation")
	}
	golden, err := os.ReadFile(filepath.Join("testdata", "absence-statement.json"))
	if err != nil || !bytes.Equal(bytes.TrimSpace(golden), first.Statement) {
		t.Fatalf("statement golden mismatch: %v; got %s", err, first.Statement)
	}
	wantDigest, err := os.ReadFile(filepath.Join("testdata", "absence-statement.sha256"))
	if err != nil || strings.TrimSpace(string(wantDigest)) != first.Digest {
		t.Fatal("statement golden digest mismatch", err)
	}
	first.Statement[0] ^= 1
	again, err := s.Prepare(context.Background(), e)
	if err != nil || !bytes.Equal(second.Statement, again.Statement) {
		t.Fatal("caller changed later payload", err)
	}
}

func TestOutcomePreparationRejectsForeignProof(t *testing.T) {
	for _, fault := range []string{"client", "principal", "revision", "transport", "intent", "plan", "template", "attempt-phase", "attempt-version", "operation-code", "selection", "binding", "proof-ref", "final-time", "body", "expired", "revoked", "epoch", "pending"} {
		t.Run(fault, func(t *testing.T) {
			_, r, s, e := outcomeFixture(t)
			if _, err := s.Prepare(context.Background(), e); err != nil {
				t.Fatal("positive control", err)
			}
			p := &r.snapshot
			switch fault {
			case "client":
				p.Context.Expected.ClientRequestID = "ci-foreign"
			case "principal":
				p.Context.Intent.Principal = "foreign"
			case "revision":
				p.Context.Expected.SourceRevision = strings.Repeat("b", 40)
			case "transport":
				p.Context.Expected.TransportProfile = "tor_onion_mtls"
			case "intent":
				p.Context.Intent.Revision++
			case "plan":
				p.PlanDigest = observationcrypto.Digest([]byte("other plan"))
			case "template":
				p.Context.Intent.Template = []byte("other template")
			case "attempt-phase":
				p.AttemptState = "verifying"
			case "attempt-version":
				p.AttemptVersion++
			case "operation-code":
				p.OperationCode = "Succeeded"
			case "selection":
				p.Selected.Version++
			case "binding":
				p.Completion.Binding.ResponseDigest = observationcrypto.Digest([]byte("foreign"))
				p.Selected.Binding = p.Completion.Binding
			case "proof-ref":
				p.Completion.VerificationID = "00000000-0000-0000-0000-000000000000"
			case "final-time":
				p.Completion.FinalizedAt = p.Current.Stored.Receipt.ReceivedAt.Add(-time.Second)
				p.Selected.RecordedAt = p.Completion.FinalizedAt
			case "body":
				p.Current.ResponseBody = append(bytes.Clone(p.Current.ResponseBody), ' ')
			case "expired":
				p.Current.Stored.Context.DatabaseNow = p.Current.Stored.Context.Challenge.ExpiresAt
			case "revoked":
				p.Current.Stored.Context.KeyStatus = "revoked"
			case "epoch":
				p.Current.Stored.Context.CurrentTrustEpoch++
			case "pending":
				r.err = errors.New("no qualified current proof")
			}
			if m, err := s.Prepare(context.Background(), e); err == nil || len(m.Statement) != 0 || m.Digest != "" {
				t.Fatalf("foreign outcome preparation accepted: %s %v", fault, err)
			}
		})
	}
}

func TestOutcomePreparationReverifiesForgedTerminalSignature(t *testing.T) {
	_, r, s, e := outcomeFixture(t)
	var frame map[string]any
	_ = json.Unmarshal(r.snapshot.Current.Stored.Signed.Envelope, &frame)
	sig := frame["signatures"].([]any)[0].(map[string]any)
	data, _ := base64.StdEncoding.DecodeString(sig["sig"].(string))
	data[0] ^= 1
	sig["sig"] = base64.StdEncoding.EncodeToString(data)
	r.snapshot.Current.Stored.Signed.Envelope, _ = json.Marshal(frame)
	r.snapshot.Current.Stored.Signed.SignatureDigest = observationcrypto.Digest(data)
	r.snapshot.Completion.Binding.SignatureDigest = observationcrypto.Digest(data)
	r.snapshot.Selected.Binding = r.snapshot.Completion.Binding
	if m, err := s.Prepare(context.Background(), e); err == nil || len(m.Statement) != 0 {
		t.Fatal("forged terminal valid metadata replaced actual Witness signature")
	}
}

func TestOutcomePreparationNeverPromotesPresentOrWrongArtifact(t *testing.T) {
	t.Run("present", func(t *testing.T) {
		f, r, s, e := outcomeFixture(t)
		f.response(t, []byte(object), 200)
		r.snapshot.Current = f.store.current
		b := &r.snapshot.Completion.Binding
		b.PayloadDigest = f.store.current.Stored.Signed.PayloadDigest
		b.SignatureDigest = f.store.current.Stored.Signed.SignatureDigest
		b.ResponseDigest = f.store.current.Stored.ActualDigest
		r.snapshot.Selected.Binding = *b
		if m, err := s.Prepare(context.Background(), e); err == nil || len(m.Statement) != 0 {
			t.Fatal("present evidence promoted to absence statement")
		}
	})
	t.Run("artifact", func(t *testing.T) {
		_, r, s, e := outcomeFixture(t)
		e.Context.Expected.ArtifactDigest = "sha256:" + strings.Repeat("b", 64)
		e.Context.Intent.ArtifactDigest = e.Context.Expected.ArtifactDigest
		r.snapshot.Context = intake.CopyContext(e.Context)
		if m, err := s.Prepare(context.Background(), e); err == nil || len(m.Statement) != 0 {
			t.Fatal("subject artifact differs from exact retained Create template")
		}
	})
}
