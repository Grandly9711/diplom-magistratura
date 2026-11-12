package podobservation_test

import (
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/ed25519"
	"crypto/elliptic"
	"crypto/x509"
	"encoding/json"
	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	final "pipeline-tool/internal/aprime/application/podfinalization"
	outcome "pipeline-tool/internal/aprime/application/podoutcome"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
	"pipeline-tool/internal/aprime/plan"
	"slices"
	"strings"
	"testing"
	"time"
)

// podOutcomeLedger supplies explicit memory snapshots, not SQL lock/COMMIT
// evidence. The owned live runner separately exercises those real boundaries.
type podOutcomeLedger struct {
	f         *fixture
	snapshot  outcome.Snapshot
	before    func()
	saved     freeze.Candidate
	receipt   freeze.Receipt
	writes    int
	uncertain bool
}

func (l *podOutcomeLedger) LoadPodOutcome(context.Context, string, string) (outcome.Snapshot, error) {
	l.snapshot.Proof.Current.Context = l.f.store.info
	l.snapshot.Proof.Current.Signed = l.f.store.signed
	l.snapshot.Proof.Current.Receipt = l.f.store.receipt
	l.snapshot.IssuedAt = l.f.clock.now
	if l.writes > 0 {
		l.snapshot.IssuedAt = l.saved.IssuedAt
	}
	return l.snapshot, nil
}
func (l *podOutcomeLedger) CommitPodOutcome(ctx context.Context, e outcome.ExpectedFreeze, _ string, check func(context.Context, outcome.Snapshot) (freeze.Candidate, error)) (freeze.Receipt, error) {
	if l.before != nil {
		l.before()
	}
	live, _ := l.LoadPodOutcome(ctx, "", "")
	c, err := check(ctx, live)
	if err != nil {
		return freeze.Receipt{}, err
	}
	if l.writes > 0 {
		if !bytes.Equal(c.Payload, l.saved.Payload) {
			return freeze.Receipt{}, outcome.ErrOutcome
		}
		r := l.receipt
		r.Replayed = true
		return r, nil
	}
	l.saved = c
	l.writes++
	p := c.Authority.Policy
	l.receipt = freeze.Receipt{CommandID: e.CommandID, AttemptID: e.Outcome.Pod.Work.AttemptID, PayloadDigest: c.PayloadDigest, SigningInputDigest: c.SigningInputDigest, AuthorityID: p.AuthorityID, AuthorityEpoch: p.Epoch, AuthorityRevision: p.Revision, StoredAt: l.f.clock.now}
	if l.uncertain {
		return freeze.Receipt{}, outcome.ErrOutcome
	}
	return l.receipt, nil
}

func podOutcomeFixture(t *testing.T, profiles ...plan.TransportProfile) (*fixture, *podOutcomeLedger, *outcome.Service, outcome.ExpectedFreeze, freeze.Anchor, []byte, freeze.Policy) {
	t.Helper()
	f, terminal, service, e := terminalFixture(t, profiles...)
	a, err := service.Authorize(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	receipt, err := service.Finalize(context.Background(), a)
	if err != nil {
		t.Fatal(err)
	}
	saved := terminal.snapshot
	completion := final.Completion{Receipt: receipt, Binding: saved.Selected.Binding, Conditions: e.Conditions, SelectionVersion: saved.Selected.Version, PlanID: e.PlanID, PlanDigest: e.PlanDigest, TemplateDigest: e.Pod.Work.TemplateDigest, Context: intake.CopyContext(e.Context)}
	p := outcome.Proof{Completion: completion, Selected: saved.Selected, Current: saved.Live.Current, Context: intake.CopyContext(e.Context), PlanID: e.PlanID, PlanDigest: e.PlanDigest, TemplateDigest: e.Pod.Work.TemplateDigest, AttemptState: "succeeded", OperationState: "succeeded", OperationCode: "Succeeded", AttemptVersion: receipt.Version, OperationVersion: receipt.OperationVersion}
	root := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{72}, 32))
	pub := root.Public().(ed25519.PublicKey)
	f.authority.expected.SeparateKeys.Outcome = outcomecrypto.Digest(pub)
	x, y := elliptic.P256().ScalarBaseMult([]byte{33})
	spki, err := x509.MarshalPKIXPublicKey(&ecdsa.PublicKey{Curve: elliptic.P256(), X: x, Y: y})
	if err != nil {
		t.Fatal(err)
	}
	now := f.clock.now
	policy := freeze.Policy{Version: outcome.AuthorityVersion, AuthorityID: "ffffffff-1111-1111-1111-111111111111", ControlDomainID: "domain-a", ScopeID: "aaaa0000-1111-1111-1111-111111111111", Scope: f.scope, Purpose: freeze.Purpose, Status: "active", Epoch: 9, Revision: 1, KeyID: "bbbb0000-1111-1111-1111-111111111111", KeyRef: "kms://unit/pod-outcome/versions/1", Algorithm: freeze.Algorithm, PublicKeySPKI: spki, PublicKeyDigest: outcomecrypto.Digest(spki), PredicateType: outcome.PredicateType, IssuedAt: now.Add(-time.Second), NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour)}
	payload, _ := json.Marshal(policy)
	envelope, err := dsse.Sign(context.Background(), outcome.AuthorityPayloadType, payload, "untrusted-hint", root)
	if err != nil {
		t.Fatal(err)
	}
	anchor := freeze.Anchor{AuthorityID: policy.AuthorityID, ScopeID: policy.ScopeID, ControlDomainID: "domain-a", BundleDigest: outcomecrypto.Digest(envelope), RootKeyDigest: outcomecrypto.Digest(pub), MinimumEpoch: 9, MinimumRevision: 1, RootNotBefore: now.Add(-time.Hour), RootNotAfter: now.Add(2 * time.Hour), RootPublicKey: pub}
	verified, err := (outcomecrypto.PodVerifier{}).VerifyAuthority(context.Background(), envelope, anchor)
	if err != nil {
		t.Fatal(err)
	}
	l := &podOutcomeLedger{f: f, snapshot: outcome.Snapshot{Proof: p, Registry: outcome.Registry(verified)}}
	s, err := outcome.New(l, f.service, observationcrypto.PodVerifier{}, outcomecodec.Codec{}, outcomecrypto.PodVerifier{}, anchor, envelope)
	if err != nil {
		t.Fatal(err)
	}
	expected := outcome.ExpectedFreeze{CommandID: "cccc0000-1111-1111-1111-111111111111", Outcome: outcome.Expected{FinalizationID: e.CommandID, PlanID: e.PlanID, PlanDigest: e.PlanDigest, AttemptVersion: receipt.Version, OperationVersion: receipt.OperationVersion, Context: intake.CopyContext(e.Context), Pod: e.Pod}}
	expected.Outcome.Pod.Work.Template = slices.Clone(e.Pod.Work.Template)
	return f, l, s, expected, anchor, envelope, policy
}

func TestPodOutcomeExactFrozenBytesAndReplay(t *testing.T) {
	f, l, s, e, _, _, _ := podOutcomeFixture(t)
	p, err := s.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal("v2 outcome positive", err)
	}
	c := p.Details()
	pae, err := dsse.PAE(outcome.PayloadType, c.Payload)
	if err != nil || c.PayloadDigest != outcomecrypto.Digest(c.Payload) || c.SigningInputDigest != outcomecrypto.Digest(pae) || c.PayloadDigest == c.SigningInputDigest || l.writes != 0 {
		t.Fatal("exact v2 payload/PAE or no-write preparation")
	}
	var doc struct {
		PredicateType string `json:"predicateType"`
		Predicate     struct {
			Verdict, ObservedState, EffectHistory, Ownership string
			QualificationEnvelope                            []byte
		}
	}
	if json.Unmarshal(c.Payload, &doc) != nil || doc.PredicateType != outcome.PredicateType || doc.Predicate.Verdict != "succeeded" || doc.Predicate.ObservedState != "fields_match" || doc.Predicate.EffectHistory != "unknown" || doc.Predicate.Ownership != "unbound" || !bytes.Equal(doc.Predicate.QualificationEnvelope, f.authority.envelope) {
		t.Fatal("wrong v2 profile or exact qualification bytes")
	}
	c.Payload[0] ^= 1
	e.Outcome.Context.Expected.AllowedConfigRepositories[0] = "changed"
	e.Outcome.Pod.Work.Template[0] ^= 1
	r, err := s.Freeze(context.Background(), p)
	if err != nil || r.Replayed || l.writes != 1 {
		t.Fatal("freeze failed", r, err)
	}
	f.clock.now = f.clock.now.Add(time.Millisecond)
	f.store.info.DatabaseNow = f.clock.now
	// A fresh request uses detached original retained input, with a new command.
	e = pExpected(l)
	e.CommandID = "cccc0000-2222-1111-1111-111111111111"
	p2, err := s.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(p.Details().Payload, p2.Details().Payload) {
		t.Fatal("retry regenerated payload time")
	}
	r, err = s.Freeze(context.Background(), p2)
	if err != nil || !r.Replayed || l.writes != 1 || r.CommandID != l.receipt.CommandID {
		t.Fatal("immutable replay differs", r, err)
	}
	if _, err = s.Freeze(context.Background(), outcome.Proposal{}); err == nil {
		t.Fatal("zero outcome proposal accepted")
	}
}
func pExpected(l *podOutcomeLedger) outcome.ExpectedFreeze {
	p := l.snapshot.Proof
	c := p.Completion
	pod := l.f.expected
	pod.Work.Template = slices.Clone(p.Context.Intent.Template)
	return outcome.ExpectedFreeze{CommandID: l.receipt.CommandID, Outcome: outcome.Expected{FinalizationID: c.CommandID, PlanID: p.PlanID, PlanDigest: p.PlanDigest, AttemptVersion: p.AttemptVersion, OperationVersion: p.OperationVersion, Context: intake.CopyContext(p.Context), Pod: pod}}
}

func TestPodOutcomeRefusals(t *testing.T) {
	for _, fault := range []string{"finalization", "attempt-version", "operation-version", "CI", "physical-cluster", "domain", "plan", "selected-bytes", "head", "signature", "qualification", "terminal-state", "terminal-receipt", "terminal-version", "selected-version", "selected-conditions", "unconfirmed-receipt", "expired", "key-revoked", "pending", "outcome-epoch", "outcome-status", "outcome-bundle", "separate-root", "v1-body"} {
		t.Run(fault, func(t *testing.T) {
			f, l, s, e, _, _, _ := podOutcomeFixture(t)
			switch fault {
			case "finalization":
				e.Outcome.FinalizationID = "dddddddd-2222-1111-1111-111111111111"
			case "attempt-version":
				e.Outcome.AttemptVersion++
			case "operation-version":
				e.Outcome.OperationVersion++
			case "CI":
				e.Outcome.Context.Expected.ClientRequestID = "foreign"
				e.Outcome.Context.Intent.RequestKey = "foreign"
			case "physical-cluster":
				e.Outcome.Context.Expected.ClusterIdentity = observationcrypto.Digest([]byte("foreign"))
				l.snapshot.Proof.Context = e.Outcome.Context
				l.snapshot.Proof.Completion.Context = e.Outcome.Context
			case "domain":
				e.Outcome.Context.Expected.ControlDomainID = "foreign"
				l.snapshot.Proof.Context = e.Outcome.Context
				l.snapshot.Proof.Completion.Context = e.Outcome.Context
			case "plan":
				e.Outcome.PlanDigest = observationcrypto.Digest([]byte("foreign"))
			case "selected-bytes":
				l.snapshot.Proof.Completion.Binding.EnvelopeDigest = observationcrypto.Digest([]byte("foreign"))
				l.snapshot.Proof.Selected.Binding = l.snapshot.Proof.Completion.Binding
			case "head":
				f.authority.denied = true
			case "signature":
				f.store.signed.Envelope = slices.Clone(f.store.signed.Envelope)
				f.store.signed.Envelope[len(f.store.signed.Envelope)-7] ^= 1
			case "qualification":
				f.authority.envelope[len(f.authority.envelope)-7] ^= 1
			case "terminal-state":
				l.snapshot.Proof.AttemptState = "verifying"
			case "terminal-receipt":
				l.snapshot.Proof.Completion.OperationVersion = 1
			case "terminal-version":
				l.snapshot.Proof.Completion.Conditions.AttemptVersion++
			case "selected-version":
				l.snapshot.Proof.Selected.Version++
			case "selected-conditions":
				l.snapshot.Proof.Selected.Conditions.FenceEpoch++
			case "unconfirmed-receipt":
				l.snapshot.Proof.Completion.FinalizedAt = time.Time{}
			case "expired":
				f.clock.now = f.clock.now.Add(61 * time.Second)
				f.store.info.DatabaseNow = f.clock.now
			case "key-revoked":
				f.store.info.KeyStatus = "revoked"
			case "pending":
				f.store.info.RequestState = "issued"
			case "outcome-epoch":
				l.snapshot.Registry.Epoch++
			case "outcome-status":
				l.snapshot.Registry.Status = "revoked"
			case "outcome-bundle":
				l.snapshot.Registry.BundleDigest = observationcrypto.Digest([]byte("foreign"))
			case "separate-root":
				f.authority.expected.SeparateKeys.Outcome = observationcrypto.Digest([]byte("foreign"))
			case "v1-body":
				e.Outcome.Context.Expected.CanonicalizationVersion = "aprime/deployment-template-bytes/v1"
			}
			if _, err := s.Prepare(context.Background(), e); err == nil || l.writes != 0 {
				t.Fatal("unsafe Pod outcome accepted:", fault)
			}
		})
	}
}

func TestPodOutcomeLockedRecheck(t *testing.T) {
	for _, fault := range []string{"CI", "head", "outcome-epoch", "key", "bytes", "time"} {
		t.Run(fault, func(t *testing.T) {
			f, l, s, e, _, _, _ := podOutcomeFixture(t)
			p, err := s.Prepare(context.Background(), e)
			if err != nil {
				t.Fatal(err)
			}
			l.before = func() {
				switch fault {
				case "CI":
					l.snapshot.Proof.Context.Intent.Principal = "foreign"
				case "head":
					f.authority.denied = true
				case "outcome-epoch":
					l.snapshot.Registry.Epoch++
				case "key":
					f.store.info.KeyStatus = "revoked"
				case "bytes":
					l.snapshot.Proof.Completion.Binding.EnvelopeDigest = observationcrypto.Digest([]byte("foreign"))
				case "time":
					f.clock.now = f.clock.now.Add(61 * time.Second)
					f.store.info.DatabaseNow = f.clock.now
				}
			}
			if r, err := s.Freeze(context.Background(), p); err == nil || r != (freeze.Receipt{}) || l.writes != 0 {
				t.Fatal("stale Pod outcome frozen:", fault)
			}
		})
	}
}

func TestPodOutcomeVerifyFrozenRefusesPoison(t *testing.T) {
	for _, fault := range []string{"none", "bytes", "hash", "PAE", "authority", "CI", "head", "wrong-key-DB-succeeded"} {
		t.Run(fault, func(t *testing.T) {
			f, l, s, e, _, _, _ := podOutcomeFixture(t)
			p, err := s.Prepare(context.Background(), e)
			if err != nil {
				t.Fatal(err)
			}
			r, err := s.Freeze(context.Background(), p)
			if err != nil {
				t.Fatal(err)
			}
			stored := freeze.FrozenPayload{Receipt: r, PayloadType: outcome.PayloadType, Payload: slices.Clone(p.Details().Payload)}
			live, _ := l.LoadPodOutcome(context.Background(), "", "")
			switch fault {
			case "bytes":
				stored.Payload = append(stored.Payload, ' ')
				stored.PayloadDigest = outcomecrypto.Digest(stored.Payload)
				pae, _ := dsse.PAE(outcome.PayloadType, stored.Payload)
				stored.SigningInputDigest = outcomecrypto.Digest(pae)
			case "hash":
				stored.PayloadDigest = "sha256:" + strings.Repeat("0", 64)
			case "PAE":
				stored.SigningInputDigest = "sha256:" + strings.Repeat("0", 64)
			case "authority":
				stored.AuthorityRevision++
			case "CI":
				e.Outcome.Context.Intent.Principal = "foreign"
			case "head":
				f.authority.denied = true
			case "wrong-key-DB-succeeded":
				f.store.signed.Envelope[len(f.store.signed.Envelope)-7] ^= 1
				live.Proof.Current.Signed = f.store.signed
			}
			_, err = s.VerifyFrozen(context.Background(), e.Outcome, live, stored)
			if (err == nil) != (fault == "none") {
				t.Fatal("poisoned Pod payload received future signing material:", fault, err)
			}
		})
	}
}

func TestPodOutcomeLostCommitIsNotReceipt(t *testing.T) {
	_, l, s, e, _, _, _ := podOutcomeFixture(t)
	p, err := s.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	l.uncertain = true
	if r, err := s.Freeze(context.Background(), p); err == nil || r != (freeze.Receipt{}) || l.writes != 1 {
		t.Fatal("unconfirmed outcome commit returned receipt")
	}
}

func TestPodOutcomeAuthorityProfilesStaySeparate(t *testing.T) {
	_, _, _, _, anchor, envelope, policy := podOutcomeFixture(t)
	if _, err := (outcomecrypto.Verifier{}).VerifyAuthority(context.Background(), envelope, anchor); err == nil {
		t.Fatal("v1 accepted v2 authority")
	}
	policy.Version = freeze.AuthorityVersion
	policy.PredicateType = freeze.PredicateType
	root := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{72}, 32))
	payload, _ := json.Marshal(policy)
	old, _ := dsse.Sign(context.Background(), freeze.AuthorityPayloadType, payload, "hint", root)
	anchor.BundleDigest = outcomecrypto.Digest(old)
	if _, err := (outcomecrypto.PodVerifier{}).VerifyAuthority(context.Background(), old, anchor); err == nil {
		t.Fatal("v2 accepted v1 authority")
	}
}

func TestPodOutcomeSignedForeignPolicyRefusals(t *testing.T) {
	for _, fault := range []string{"noncanonical", "version", "predicate", "purpose", "status", "scope", "domain", "epoch", "revision", "expiry", "key-ref", "SPKI"} {
		t.Run(fault, func(t *testing.T) {
			f, l, _, e, anchor, _, policy := podOutcomeFixture(t)
			switch fault {
			case "version":
				policy.Version = freeze.AuthorityVersion
			case "predicate":
				policy.PredicateType = freeze.PredicateType
			case "purpose":
				policy.Purpose = "observation_witness"
			case "status":
				policy.Status = "revoked"
			case "scope":
				policy.Scope.Deployment = "foreign"
			case "domain":
				policy.ControlDomainID = "foreign"
			case "epoch":
				policy.Epoch--
			case "revision":
				policy.Revision--
			case "expiry":
				policy.NotAfter = f.clock.now
			case "key-ref":
				policy.KeyRef = "alias\n"
			case "SPKI":
				policy.PublicKeySPKI = []byte("foreign")
				policy.PublicKeyDigest = outcomecrypto.Digest(policy.PublicKeySPKI)
			}
			payload, _ := json.Marshal(policy)
			if fault == "noncanonical" {
				payload = append(payload, '\n')
			}
			root := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{72}, 32))
			envelope, err := dsse.Sign(context.Background(), outcome.AuthorityPayloadType, payload, "hint", root)
			if err != nil {
				t.Fatal(err)
			}
			anchor.BundleDigest = outcomecrypto.Digest(envelope)
			l.snapshot.Registry = outcome.Registry(freeze.Authority{Policy: policy, BundleDigest: anchor.BundleDigest, RootKeyDigest: anchor.RootKeyDigest})
			s, err := outcome.New(l, f.service, observationcrypto.PodVerifier{}, outcomecodec.Codec{}, outcomecrypto.PodVerifier{}, anchor, envelope)
			if err != nil {
				t.Fatal(err)
			}
			if _, err = s.Prepare(context.Background(), e); err == nil || l.writes != 0 {
				t.Fatal("foreign signed Pod outcome policy accepted:", fault)
			}
		})
	}
}

func TestPodOutcomeQualificationEnvelopeDetached(t *testing.T) {
	f, l, _, _, _, _, _ := podOutcomeFixture(t)
	checked, err := f.service.Assess(context.Background(), f.expected, l.snapshot.Proof.Current)
	if err != nil {
		t.Fatal(err)
	}
	original := slices.Clone(f.authority.envelope)
	copy := checked.Qualification.Envelope()
	copy[0] ^= 1
	f.authority.envelope[0] ^= 1
	if !bytes.Equal(checked.Qualification.Envelope(), original) {
		t.Fatal("qualified envelope aliases caller/source memory")
	}
}
