package observationmatch_test

import (
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/ed25519"
	"crypto/elliptic"
	"crypto/rand"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"math/big"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

// offlineFixture has actual Ed25519 roots/Witness and ECDSA signatures, but no
// KMS/DB/cluster. Its deterministic private keys are synthetic unit data only.
type offlineFixture struct {
	expected offline.Expected
	config   offline.Config
	doc      offline.Document
	state    [2]offline.KeyState
	root     [2]ed25519.PrivateKey
	auth     freeze.Authority
	envelope []byte
}

func offlinePorts() offline.Ports {
	return offline.Ports{Authority: outcomecrypto.Verifier{}, WitnessAuthority: observationcrypto.Verifier{}, States: outcomecrypto.Verifier{}, Envelope: outcomecrypto.Verifier{}, Document: outcomecodec.Codec{}, Witness: observationcrypto.Verifier{}, Projection: observationprojection.Codec{}}
}

func newOfflineFixture(t *testing.T) *offlineFixture {
	t.Helper()
	f, l, _, e, anchor, authorityEnvelope, policy := frozenFixture(t)
	x := &offlineFixture{expected: e.Outcome, root: [2]ed25519.PrivateKey{ed25519.NewKeyFromSeed(bytes.Repeat([]byte{21}, 32)), ed25519.NewKeyFromSeed(bytes.Repeat([]byte{31}, 32))}}
	now := l.snapshot.Proof.Current.Stored.Context.DatabaseNow
	trustDoc := observationcrypto.TrustDocument{Version: "aprime-witness-trust/v1", KeyID: f.trust.KeyID, Purpose: f.trust.Purpose, PublicKey: base64.StdEncoding.EncodeToString(f.trust.PublicKey), Epoch: f.trust.Epoch, NotBefore: f.trust.NotBefore, NotAfter: f.trust.NotAfter}
	trustPayload, _ := json.Marshal(trustDoc)
	trustEnvelope, err := dsse.Sign(context.Background(), observationcrypto.TrustPayloadType, trustPayload, "hint", x.root[1])
	if err != nil {
		t.Fatal(err)
	}
	f.trust.BundleDigest = outcomecrypto.Digest(trustEnvelope)
	l.snapshot.Proof.Current.Stored.Context.BundleDigest = f.trust.BundleDigest
	l.snapshot.Proof.Completion.Binding.BundleDigest = f.trust.BundleDigest
	l.snapshot.Proof.Selected.Binding.BundleDigest = f.trust.BundleDigest
	checks, err := freeze.New(l, observationcrypto.Verifier{}, observationprojection.Codec{}, outcomecodec.Codec{}, outcomecodec.Codec{}, outcomecrypto.Verifier{}, f.scope, f.trust, anchor, authorityEnvelope)
	if err != nil {
		t.Fatal(err)
	}
	proposal, err := checks.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	x.auth = proposal.Details().Authority
	x.doc, err = (outcomecodec.Codec{}).DecodeOutcome(proposal.Details().Payload)
	if err != nil {
		t.Fatal("actual frozen profile failed offline decode", err)
	}
	x.config = offline.Config{Scope: f.scope, AsOf: now, MaxSnapshotAgeMilliseconds: 30000, MaxEvidenceAgeMilliseconds: 60000, Authority: anchor, AuthorityEnvelope: authorityEnvelope, WitnessBundleDigest: f.trust.BundleDigest, WitnessBundle: trustEnvelope}
	for i, purpose := range []string{freeze.Purpose, "observation_witness"} {
		pub := x.root[i].Public().(ed25519.PublicKey)
		sid := "00000000-0000-0000-0000-00000000f001"
		keyID, keyDigest, bundleDigest, epoch := policy.KeyID, policy.PublicKeyDigest, anchor.BundleDigest, policy.Epoch
		if i == 1 {
			sid = "00000000-0000-0000-0000-00000000f002"
			keyID, keyDigest, bundleDigest, epoch = f.trust.KeyID, f.trust.KeyDigest, f.trust.BundleDigest, f.trust.Epoch
		}
		a := offline.StateAnchor{SnapshotID: sid, ScopeID: anchor.ScopeID, ControlDomainID: anchor.ControlDomainID, Purpose: purpose, RootKeyDigest: outcomecrypto.Digest(pub), MinimumEpoch: epoch, MinimumRevision: 3, RootNotBefore: now.Add(-time.Hour), RootNotAfter: now.Add(time.Hour), RootPublicKey: pub}
		x.state[i] = offline.KeyState{Version: offline.StateVersion, SnapshotID: sid, ControlDomainID: a.ControlDomainID, ScopeID: a.ScopeID, Scope: f.scope, Purpose: purpose, Epoch: epoch, Revision: 3, KeyID: keyID, KeyDigest: keyDigest, BundleDigest: bundleDigest, Status: "active", IssuedAt: now.Add(-time.Millisecond), NotBefore: a.RootNotBefore, NotAfter: now.Add(30 * time.Second)}
		if i == 0 {
			x.config.OutcomeState = a
		} else {
			x.config.WitnessState = a
		}
		x.sealState(t, i)
	}
	x.seal(t)
	return x
}

func (x *offlineFixture) sealState(t *testing.T, i int) {
	t.Helper()
	data, _ := json.Marshal(x.state[i])
	envelope, err := dsse.Sign(context.Background(), offline.StatePayloadType, data, "untrusted-hint", x.root[i])
	if err != nil {
		t.Fatal(err)
	}
	if i == 0 {
		x.config.OutcomeStateEnvelope = envelope
		x.config.OutcomeState.EnvelopeDigest = outcomecrypto.Digest(envelope)
	} else {
		x.config.WitnessStateEnvelope = envelope
		x.config.WitnessState.EnvelopeDigest = outcomecrypto.Digest(envelope)
	}
}

func (x *offlineFixture) sealBytes(t *testing.T, data []byte) {
	t.Helper()
	pae, err := dsse.PAE(freeze.PayloadType, data)
	if err != nil {
		t.Fatal(err)
	}
	hash, _ := hex.DecodeString(outcomecrypto.Digest(pae)[7:])
	px, py := elliptic.P256().ScalarBaseMult([]byte{19})
	key := &ecdsa.PrivateKey{PublicKey: ecdsa.PublicKey{Curve: elliptic.P256(), X: px, Y: py}, D: big.NewInt(19)}
	sig, err := ecdsa.SignASN1(rand.Reader, key, hash)
	if err != nil {
		t.Fatal(err)
	}
	c := freeze.Candidate{Payload: data, PayloadDigest: outcomecrypto.Digest(data), SigningInputDigest: outcomecrypto.Digest(pae), Authority: x.auth}
	x.envelope, err = (outcomecrypto.Verifier{}).BuildEnvelope(context.Background(), c, sig)
	if err != nil {
		t.Fatal(err)
	}
}
func (x *offlineFixture) seal(t *testing.T) {
	t.Helper()
	data, _ := json.Marshal(x.doc)
	x.sealBytes(t, data)
}
func (x *offlineFixture) verify(t *testing.T) (offline.Result, error) {
	t.Helper()
	s, err := offline.New(offlinePorts(), x.config)
	if err != nil {
		return offline.Result{}, err
	}
	return s.Verify(context.Background(), x.expected, x.envelope)
}

func TestOfflineVerifiedAsOfWithoutCISuccess(t *testing.T) {
	x := newOfflineFixture(t)
	r, err := x.verify(t)
	if err != nil || r.Verdict != "reconciled_absent" || r.ObservedState != "currently_absent" || r.EffectHistory != "unknown" || r.CISuccess || !r.AsOf.Equal(x.config.AsOf) || r.OutcomeEpoch != 9 || r.WitnessEpoch != 1 || r.PayloadDigest != outcomecrypto.Digest(mustPayload(t, x.envelope)) {
		t.Fatal("offline qualified absence rejected or promoted to success", r, err)
	}
	if !r.ValidUntil.After(r.AsOf) || r.OutcomeSnapshotDigest != x.config.OutcomeState.EnvelopeDigest || r.WitnessSnapshotDigest != x.config.WitnessState.EnvelopeDigest {
		t.Fatal("offline snapshot/time provenance missing")
	}
}
func mustPayload(t *testing.T, envelope []byte) []byte {
	t.Helper()
	f, err := dsse.DecodeFrame(envelope)
	if err != nil {
		t.Fatal(err)
	}
	return f.Payload
}

func TestOfflineForeignIndependentCI(t *testing.T) {
	for _, fault := range []string{"client", "principal", "revision", "transport", "attempt", "artifact", "plan-version"} {
		t.Run(fault, func(t *testing.T) {
			x := newOfflineFixture(t)
			switch fault {
			case "client":
				x.expected.Context.Expected.ClientRequestID = "another-ci-request"
				x.expected.Context.Intent.RequestKey = "another-ci-request"
			case "principal":
				x.expected.Context.Intent.Principal = "another-principal"
			case "revision":
				x.expected.Context.Expected.SourceRevision = strings.Repeat("b", 40)
			case "transport":
				x.expected.Context.Expected.TransportProfile = "tor_onion_mtls"
				x.expected.Context.Intent.Transport = "tor_onion_mtls"
			case "attempt":
				x.expected.Work.AttemptID = "00000000-0000-0000-0000-00000000ffff"
			case "artifact":
				x.expected.Context.Expected.ArtifactDigest = "sha256:" + strings.Repeat("b", 64)
				x.expected.Context.Intent.ArtifactDigest = x.expected.Context.Expected.ArtifactDigest
			case "plan-version":
				x.expected.AttemptVersion++
			}
			if r, err := x.verify(t); err == nil || r.PayloadDigest != "" {
				t.Fatal("foreign offline CI accepted:", fault)
			}
		})
	}
}

func TestOfflineSignedSemanticForgeries(t *testing.T) {
	for _, fault := range []string{"type", "predicate", "subject", "verdict", "history", "target", "endpoint", "identity", "principal", "plan", "terminal-state", "terminal-version", "selection", "body", "nested-signature", "window", "received-at", "max-age", "authority", "authority-envelope"} {
		t.Run(fault, func(t *testing.T) {
			x := newOfflineFixture(t)
			p := &x.doc.Predicate
			switch fault {
			case "type":
				x.doc.Type = "https://in-toto.io/Statement/v0.1"
			case "predicate":
				x.doc.PredicateType = "https://example.invalid/other/v1"
			case "subject":
				x.doc.Subject[0].Digest.SHA256 = strings.Repeat("b", 64)
			case "verdict":
				p.Verdict = "succeeded"
			case "history":
				p.EffectHistory = "no_effect"
			case "target":
				p.Target.Deployment = "another-app"
			case "endpoint":
				p.Target.EndpointDigest = outcomecrypto.Digest([]byte("another-endpoint"))
			case "identity":
				p.Identity.AttemptID = "00000000-0000-0000-0000-00000000ffff"
			case "principal":
				p.Request.Intent.Principal = "another-principal"
			case "plan":
				p.Identity.PlanDigest = outcomecrypto.Digest([]byte("another-plan"))
			case "terminal-state":
				p.Terminal.State = "succeeded"
			case "terminal-version":
				p.Terminal.Conditions.AttemptVersion++
			case "selection":
				p.Terminal.SelectionID = "00000000-0000-0000-0000-00000000ffff"
			case "body":
				p.Witness.ResponseBody = []byte(`{"kind":"Status","reason":"NotFound","details":{"name":"another-app","kind":"deployments"},"code":404}`)
			case "nested-signature":
				var frame struct {
					Payload     string `json:"payload"`
					PayloadType string `json:"payloadType"`
					Signatures  []struct {
						KeyID string `json:"keyid"`
						Sig   string `json:"sig"`
					} `json:"signatures"`
				}
				_ = json.Unmarshal(p.Witness.Envelope, &frame)
				sig, _ := base64.StdEncoding.DecodeString(frame.Signatures[0].Sig)
				sig[0] ^= 1
				frame.Signatures[0].Sig = base64.StdEncoding.EncodeToString(sig)
				p.Witness.Envelope, _ = json.Marshal(frame)
				p.Terminal.Binding.SignatureDigest = outcomecrypto.Digest(sig) // forged matching labels too
			case "window":
				p.Terminal.Binding.ValidUntil = p.Terminal.Binding.ValidUntil.Add(time.Minute)
			case "received-at":
				p.Witness.ReceivedAt = x.config.AsOf.Add(time.Second)
			case "max-age":
				p.Witness.MaxAgeMilliseconds = 600000
			case "authority":
				p.OutcomeAuthority.Policy.KeyRef = "kms://another/key/versions/1"
			case "authority-envelope":
				p.AuthorityEnvelope = []byte("not the external rooted bundle")
			}
			x.seal(t) // real valid ECDSA under the delegated fixture outcome key
			if r, err := x.verify(t); err == nil || r.PayloadDigest != "" {
				t.Fatal("signed offline forgery accepted:", fault)
			}
		})
	}
}

func TestOfflineSignedStateRefusals(t *testing.T) {
	for _, fault := range []string{"outcome-revoked", "witness-revoked", "suspected", "epoch", "purpose", "scope", "bundle", "key", "snapshot-stale", "snapshot-future", "snapshot-expired", "floor", "wrong-root"} {
		t.Run(fault, func(t *testing.T) {
			x := newOfflineFixture(t)
			i := 0
			if fault == "witness-revoked" {
				i = 1
			}
			d := &x.state[i]
			switch fault {
			case "outcome-revoked", "witness-revoked":
				d.Status = "revoked"
			case "suspected":
				d.Status = "suspected"
			case "epoch":
				d.Epoch++
			case "purpose":
				d.Purpose = "release_authority"
			case "scope":
				d.Scope.Namespace = "other-ns"
			case "bundle":
				d.BundleDigest = outcomecrypto.Digest([]byte("different-bundle"))
			case "key":
				d.KeyDigest = outcomecrypto.Digest([]byte("different-key"))
			case "snapshot-stale":
				d.IssuedAt = x.config.AsOf.Add(-30001 * time.Millisecond)
			case "snapshot-future":
				d.IssuedAt = x.config.AsOf.Add(time.Millisecond)
			case "snapshot-expired":
				d.NotAfter = x.config.AsOf
			case "floor":
				x.config.OutcomeState.MinimumRevision++
			case "wrong-root":
				x.root[i] = ed25519.NewKeyFromSeed(bytes.Repeat([]byte{32}, 32))
			}
			x.sealState(t, i)
			if r, err := x.verify(t); err == nil || r.PayloadDigest != "" {
				t.Fatal("offline state refusal missing:", fault)
			}
		})
	}
}

// decodeSpy counts attempts to decode an outcome document. It makes the order of
// authentication and interpretation observable when the input is rejected.
type decodeSpy struct{ calls int }

func (s *decodeSpy) DecodeOutcome(b []byte) (offline.Document, error) {
	s.calls++
	return (outcomecodec.Codec{}).DecodeOutcome(b)
}

func TestOfflineAuthenticatesBeforeStatementParsing(t *testing.T) {
	x := newOfflineFixture(t)
	var frame map[string]any
	_ = json.Unmarshal(x.envelope, &frame)
	frame["signatures"].([]any)[0].(map[string]any)["sig"] = base64.StdEncoding.EncodeToString([]byte("invalid DER"))
	x.envelope, _ = json.Marshal(frame)
	spy := &decodeSpy{}
	ports := offlinePorts()
	ports.Document = spy
	s, err := offline.New(ports, x.config)
	if err != nil {
		t.Fatal(err)
	}
	if r, err := s.Verify(context.Background(), x.expected, x.envelope); err == nil || r.PayloadDigest != "" || spy.calls != 0 {
		t.Fatal("Statement parsed before actual outcome signature", spy.calls, err)
	}
}

func TestOfflineSignedNoncanonicalProfileRefused(t *testing.T) {
	x := newOfflineFixture(t)
	data, _ := json.MarshalIndent(x.doc, "", " ")
	x.sealBytes(t, data)
	if _, err := x.verify(t); err == nil {
		t.Fatal("noncanonical offline profile accepted")
	}
}

func TestOfflineActualAssessmentTimeRefusesExpiredProof(t *testing.T) {
	x := newOfflineFixture(t)
	x.config.AsOf = x.config.AsOf.Add(61 * time.Second)
	// Fresh status snapshots at the later assessment do not renew old evidence.
	for i := range x.state {
		x.state[i].IssuedAt = x.config.AsOf.Add(-time.Millisecond)
		x.state[i].NotAfter = x.config.AsOf.Add(30 * time.Second)
		x.sealState(t, i)
	}
	if _, err := x.verify(t); err == nil {
		t.Fatal("fresh status renewed expired offline proof")
	}
}

func TestOfflineSnapshotAgeBoundary(t *testing.T) {
	x := newOfflineFixture(t)
	x.state[0].IssuedAt = x.config.AsOf.Add(-time.Duration(x.config.MaxSnapshotAgeMilliseconds) * time.Millisecond)
	x.sealState(t, 0)
	if _, err := x.verify(t); err == nil {
		t.Fatal("offline snapshot accepted at exclusive freshness boundary")
	}
}

func TestOfflineResultCapsSnapshotFreshness(t *testing.T) {
	x := newOfflineFixture(t)
	x.config.MaxSnapshotAgeMilliseconds = 100
	r, err := x.verify(t)
	if err != nil {
		t.Fatal(err)
	}
	bound := x.state[0].IssuedAt.Add(100 * time.Millisecond)
	if r.ValidUntil.After(bound) {
		t.Fatal("offline result extends beyond snapshot freshness")
	}
}
