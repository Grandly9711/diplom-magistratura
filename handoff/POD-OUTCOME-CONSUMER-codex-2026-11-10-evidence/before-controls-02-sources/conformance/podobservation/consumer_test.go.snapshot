package podobservation_test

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
	"slices"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/platformcrypto"
	shared "pipeline-tool/internal/aprime/application/outcomeverify"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"
)

// consumerFixture uses actual local signatures and explicit memory producer
// fixtures, never real SQL/provider evidence. The public Witness bundle replaces
// the old unit fixture's placeholder digest in an explicitly re-signed statement.
// Adversarial re-signatures below model valid crypto on semantically bad claims.
type consumerFixture struct {
	f                        *fixture
	p                        verify.Ports
	c                        verify.Config
	e                        verify.Expected
	document                 verify.Document
	envelope                 []byte
	outcomeRoot, witnessRoot ed25519.PrivateKey
}

func signState(t *testing.T, c *verify.Config, outcome bool, edit func(*shared.KeyState), root ed25519.PrivateKey) {
	t.Helper()
	a := &c.Trust.WitnessState
	raw := &c.Trust.WitnessStateEnvelope
	if outcome {
		a = &c.Trust.OutcomeState
		raw = &c.Trust.OutcomeStateEnvelope
	}
	var d shared.KeyState
	if json.Unmarshal(mustPayload(t, *raw), &d) != nil {
		t.Fatal("state decode")
	}
	edit(&d)
	payload, _ := json.Marshal(d)
	blob, err := dsse.Sign(context.Background(), shared.StatePayloadType, payload, "hint", root)
	if err != nil {
		t.Fatal(err)
	}
	*raw = blob
	a.EnvelopeDigest = outcomecrypto.Digest(blob)
}
func mustPayload(t *testing.T, raw []byte) []byte {
	t.Helper()
	var v struct {
		Payload string `json:"payload"`
	}
	if json.Unmarshal(raw, &v) != nil {
		t.Fatal("frame")
	}
	p, err := base64.StdEncoding.DecodeString(v.Payload)
	if err != nil {
		t.Fatal(err)
	}
	return p
}
func consumerSetup(t *testing.T) *consumerFixture {
	t.Helper()
	f, _, _, signer, e := podSignFixture(t)
	result, err := signer.Sign(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	root := ed25519.NewKeyFromSeed(slices.Repeat([]byte{72}, 32))
	wr := ed25519.NewKeyFromSeed(slices.Repeat([]byte{73}, 32))
	trustDoc := observationcrypto.TrustDocument{Version: "aprime-witness-trust/v1", KeyID: f.trust.KeyID, Purpose: f.trust.Purpose, PublicKey: base64.StdEncoding.EncodeToString(f.trust.PublicKey), Epoch: f.trust.Epoch, NotBefore: f.trust.NotBefore, NotAfter: f.trust.NotAfter}
	payload, _ := json.Marshal(trustDoc)
	trust, err := dsse.Sign(context.Background(), observationcrypto.TrustPayloadType, payload, "hint", wr)
	if err != nil {
		t.Fatal(err)
	}
	d, err := (outcomecodec.Codec{}).DecodePodOutcome(mustPayload(t, result.Envelope))
	if err != nil {
		t.Fatal("v2 exact decode", err)
	}
	d.Predicate.Terminal.Binding.BundleDigest = outcomecrypto.Digest(trust)
	anchor := shared.StateAnchor{ScopeID: d.Predicate.OutcomeAuthority.Policy.ScopeID, ControlDomainID: "domain-a", MinimumRevision: 3, RootNotBefore: f.clock.now.Add(-time.Hour), RootNotAfter: f.clock.now.Add(2 * time.Hour)}
	c := verify.Config{Trust: shared.Config{Scope: f.scope, AsOf: f.clock.now, MaxSnapshotAgeMilliseconds: 30000, MaxEvidenceAgeMilliseconds: 60000, AuthorityEnvelope: d.Predicate.AuthorityEnvelope, WitnessBundle: trust, WitnessBundleDigest: outcomecrypto.Digest(trust)}, QualificationAnchor: f.authority.anchor, QualificationExpected: f.authority.expected}
	policy := d.Predicate.OutcomeAuthority.Policy
	c.Trust.Authority.AuthorityID = policy.AuthorityID
	c.Trust.Authority.ScopeID = policy.ScopeID
	c.Trust.Authority.ControlDomainID = policy.ControlDomainID
	c.Trust.Authority.MinimumEpoch = policy.Epoch
	c.Trust.Authority.MinimumRevision = policy.Revision
	c.Trust.Authority.BundleDigest = outcomecrypto.Digest(d.Predicate.AuthorityEnvelope)
	c.Trust.Authority.RootPublicKey = root.Public().(ed25519.PublicKey)
	c.Trust.Authority.RootKeyDigest = outcomecrypto.Digest(c.Trust.Authority.RootPublicKey)
	c.Trust.Authority.RootNotBefore = anchor.RootNotBefore
	c.Trust.Authority.RootNotAfter = anchor.RootNotAfter
	for i, outcome := range []bool{true, false} {
		a := anchor
		key := wr
		keyID, keyDigest, bundle, epoch := f.trust.KeyID, f.trust.KeyDigest, c.Trust.WitnessBundleDigest, f.trust.Epoch
		a.SnapshotID = []string{"ab000000-1111-1111-1111-111111111111", "ac000000-1111-1111-1111-111111111111"}[i]
		a.Purpose = "observation_witness"
		if outcome {
			key = root
			keyID = policy.KeyID
			keyDigest = policy.PublicKeyDigest
			bundle = c.Trust.Authority.BundleDigest
			epoch = policy.Epoch
			a.Purpose = "outcome_attestation"
		}
		a.RootPublicKey = key.Public().(ed25519.PublicKey)
		a.RootKeyDigest = outcomecrypto.Digest(a.RootPublicKey)
		a.MinimumEpoch = epoch
		state := shared.KeyState{Version: shared.StateVersion, SnapshotID: a.SnapshotID, ControlDomainID: a.ControlDomainID, ScopeID: a.ScopeID, Scope: f.scope, Purpose: a.Purpose, Epoch: epoch, Revision: a.MinimumRevision, KeyID: keyID, KeyDigest: keyDigest, BundleDigest: bundle, Status: "active", IssuedAt: f.clock.now, NotBefore: f.clock.now.Add(-time.Second), NotAfter: f.clock.now.Add(30 * time.Second)}
		raw, _ := json.Marshal(state)
		frame, err := dsse.Sign(context.Background(), shared.StatePayloadType, raw, "hint", key)
		if err != nil {
			t.Fatal(err)
		}
		a.EnvelopeDigest = outcomecrypto.Digest(frame)
		if outcome {
			c.Trust.OutcomeState = a
			c.Trust.OutcomeStateEnvelope = frame
		} else {
			c.Trust.WitnessState = a
			c.Trust.WitnessStateEnvelope = frame
		}
	}
	p := verify.Ports{Authority: outcomecrypto.PodVerifier{}, WitnessAuthority: observationcrypto.Verifier{}, States: outcomecrypto.Verifier{}, Envelope: outcomecrypto.PodVerifier{}, Document: outcomecodec.Codec{}, Witness: observationcrypto.PodVerifier{}, Digester: observationcrypto.PodVerifier{}, Projection: observationprojection.PodCodec{}, Qualification: platformcrypto.Verifier{}}
	v := &consumerFixture{f: f, p: p, c: c, e: e.Outcome, document: d, outcomeRoot: root, witnessRoot: wr}
	v.envelope = v.resign(t, d)
	return v
}
func (v *consumerFixture) resignBytes(t *testing.T, payload []byte) []byte {
	t.Helper()
	pae, err := dsse.PAE("application/vnd.in-toto+json", payload)
	if err != nil {
		t.Fatal(err)
	}
	digest := outcomecrypto.Digest(pae)
	hash, _ := hex.DecodeString(digest[7:])
	x, y := elliptic.P256().ScalarBaseMult([]byte{33})
	key := &ecdsa.PrivateKey{PublicKey: ecdsa.PublicKey{Curve: elliptic.P256(), X: x, Y: y}, D: big.NewInt(33)}
	sig, err := ecdsa.SignASN1(rand.Reader, key, hash)
	if err != nil {
		t.Fatal(err)
	}
	raw, _ := json.Marshal(map[string]any{"payloadType": "application/vnd.in-toto+json", "payload": base64.StdEncoding.EncodeToString(payload), "signatures": []map[string]string{{"keyid": "not-authority", "sig": base64.StdEncoding.EncodeToString(sig)}}})
	return raw
}
func (v *consumerFixture) resign(t *testing.T, d verify.Document) []byte {
	t.Helper()
	payload, err := json.Marshal(d)
	if err != nil {
		t.Fatal(err)
	}
	return v.resignBytes(t, payload)
}
func TestPodConsumerOfflineExactSuccess(t *testing.T) {
	v := consumerSetup(t)
	s, err := verify.New(v.p, v.c)
	if err != nil {
		t.Fatal(err)
	}
	r, err := s.Verify(context.Background(), v.e, v.envelope)
	if err != nil || !r.CISuccess || r.CurrentTrust || r.Verdict != "succeeded" || r.ObservedState != "fields_match" || r.EffectHistory != "unknown" || r.Ownership != "unbound" || r.EnvelopeDigest != outcomecrypto.Digest(v.envelope) || r.Identity.AttemptID != v.e.Pod.Work.AttemptID || r.Head != v.e.Pod.Head || r.Qualification != v.e.Pod.Qualification || !r.ValidUntil.Equal(v.c.Trust.AsOf.Add(30*time.Second)) {
		t.Fatal("v2 offline consumer rejected valid exact request:", r, err)
	}
}

func TestPodConsumerIndependentExpectedRefusals(t *testing.T) {
	for _, fault := range []string{"client", "principal", "revision", "transport", "artifact", "attempt", "plan", "plan-digest", "terminal-version", "operation-version", "node", "head", "qualification", "physical-cluster", "template", "owned-uid"} {
		t.Run(fault, func(t *testing.T) {
			v := consumerSetup(t)
			e := v.e
			switch fault {
			case "client":
				e.Context.Expected.ClientRequestID = "other-ci"
				e.Context.Intent.RequestKey = "other-ci"
			case "principal":
				e.Context.Intent.Principal = "other-bot"
			case "revision":
				e.Context.Expected.SourceRevision = string(slices.Repeat([]byte{'b'}, 40))
			case "transport":
				e.Context.Expected.TransportProfile = "tor_onion_mtls"
				e.Context.Intent.Transport = "tor_onion_mtls"
			case "artifact":
				e.Context.Expected.ArtifactDigest = "sha256:" + string(slices.Repeat([]byte{'b'}, 64))
				e.Context.Intent.ArtifactDigest = e.Context.Expected.ArtifactDigest
			case "attempt":
				e.Pod.Work.AttemptID = "ba000000-1111-1111-1111-111111111111"
			case "plan":
				e.PlanID = "ba000000-1111-1111-1111-111111111111"
			case "plan-digest":
				e.PlanDigest = outcomecrypto.Digest([]byte("other-plan"))
			case "terminal-version":
				e.AttemptVersion++
			case "operation-version":
				e.OperationVersion++
			case "node":
				e.Pod.NodeName = "other-node"
			case "head":
				e.Pod.Head.Revision++
			case "qualification":
				e.Pod.Qualification.Revision++
			case "physical-cluster":
				e.Context.Expected.ClusterIdentity = outcomecrypto.Digest([]byte("foreign physical cluster"))
			case "template":
				e.Pod.Work.Template = append(e.Pod.Work.Template, ' ')
			case "owned-uid":
				e.Pod.Work.ExpectedUID = "ba000000-1111-1111-1111-111111111111"
			}
			s, err := verify.New(v.p, v.c)
			if err != nil {
				t.Fatal(err)
			}
			r, err := s.Verify(context.Background(), e, v.envelope)
			if err == nil || r != (verify.Result{}) {
				t.Fatal("foreign independently retained v2 request accepted:", fault, r)
			}
		})
	}
}

func TestPodConsumerSignedSemanticRefusals(t *testing.T) {
	for _, fault := range []string{"subject", "subjects", "verdict", "history", "ownership", "target", "identity", "plan", "client", "template", "terminal-context", "terminal-version", "terminal-kind", "terminal-uid", "terminal-bundle", "terminal-head", "terminal-expiry", "witness-type", "nested-signature", "foreign-Witness-attempt", "unsafe-Pod", "qualification-signature", "qualification-signed-foreign", "issuedAt", "v1-predicate", "noncanonical", "duplicate", "unknown", "non-JSON"} {
		t.Run(fault, func(t *testing.T) {
			v := consumerSetup(t)
			d := v.document
			p := &d.Predicate
			switch fault {
			case "subject":
				d.Subject[0].Digest.SHA256 = string(slices.Repeat([]byte{'b'}, 64))
			case "subjects":
				d.Subject = append(d.Subject, d.Subject[0])
			case "verdict":
				p.Verdict = "reconciled_absent"
			case "history":
				p.EffectHistory = "no_effect"
			case "ownership":
				p.Ownership = "owned"
			case "target":
				p.Target.Deployment = "foreign-app"
			case "identity":
				p.Identity.AttemptID = "ba000000-1111-1111-1111-111111111111"
			case "plan":
				p.Identity.PlanDigest = outcomecrypto.Digest([]byte("foreign plan"))
			case "client":
				p.Request.Expected.ClientRequestID = "foreign-ci"
				p.Request.Intent.RequestKey = "foreign-ci"
			case "template":
				p.Desired.Template = append(p.Desired.Template, ' ')
				p.Desired.TemplateDigest = outcomecrypto.Digest(p.Desired.Template)
			case "terminal-context":
				p.Terminal.Context.Intent.Principal = "foreign-bot"
			case "terminal-version":
				p.Terminal.Version++
			case "terminal-kind":
				p.Terminal.Binding.Kind = "observed_absent/v1"
			case "terminal-uid":
				p.Terminal.Binding.PodUID = "ba000000-1111-1111-1111-111111111111"
			case "terminal-bundle":
				p.Terminal.Binding.BundleDigest = outcomecrypto.Digest([]byte("DB valid label"))
			case "terminal-head":
				p.Terminal.Binding.Head.Revision++
			case "terminal-expiry":
				p.Terminal.Binding.ValidUntil = p.Terminal.Binding.ValidUntil.Add(time.Hour)
			case "witness-type":
				p.Witness.PayloadType = "application/vnd.aprime.observation.v1+json"
			case "nested-signature":
				var frame map[string]any
				json.Unmarshal(p.Witness.Envelope, &frame)
				item := frame["signatures"].([]any)[0].(map[string]any)
				sig, _ := base64.StdEncoding.DecodeString(item["sig"].(string))
				sig[0] ^= 1
				item["sig"] = base64.StdEncoding.EncodeToString(sig)
				p.Witness.Envelope, _ = json.Marshal(frame)
				p.Terminal.Binding.EnvelopeDigest = outcomecrypto.Digest(p.Witness.Envelope)
			case "foreign-Witness-attempt", "unsafe-Pod":
				var m pod.Message
				if json.Unmarshal(p.Witness.Payload, &m) != nil {
					t.Fatal("witness")
				}
				if fault == "foreign-Witness-attempt" {
					m.Challenge.Identity.AttemptID = "ba000000-1111-1111-1111-111111111111"
				} else {
					var obj map[string]any
					json.Unmarshal(m.Responses.Pod, &obj)
					obj["spec"].(map[string]any)["hostNetwork"] = true
					m.Responses.Pod, _ = json.Marshal(obj)
				}
				signer, _ := observationcrypto.NewPodSigner(v.f.trust.KeyID, v.f.key)
				signed, err := signer.Sign(context.Background(), m)
				if err != nil {
					t.Fatal(err)
				}
				p.Witness.Payload, p.Witness.Envelope = signed.Payload, signed.Envelope
				p.Terminal.Binding.PayloadDigest = signed.PayloadDigest
				p.Terminal.Binding.EnvelopeDigest = outcomecrypto.Digest(signed.Envelope)
			case "qualification-signature":
				p.QualificationEnvelope = slices.Clone(p.QualificationEnvelope)
				p.QualificationEnvelope[len(p.QualificationEnvelope)-7] ^= 1
			case "qualification-signed-foreign":
				var doc q.Document
				json.Unmarshal(mustPayload(t, p.QualificationEnvelope), &doc)
				doc.Spec.Target.Namespace = "foreign-ns"
				payload, _ := json.Marshal(doc)
				root := ed25519.NewKeyFromSeed(slices.Repeat([]byte{74}, 32))
				v.c.QualificationAnchor.PublicKey = root.Public().(ed25519.PublicKey)
				v.c.QualificationAnchor.PublicKeyDigest = outcomecrypto.Digest(v.c.QualificationAnchor.PublicKey)
				v.c.QualificationExpected.Binding.PayloadDigest = outcomecrypto.Digest(payload)
				v.e.Pod.Qualification = v.c.QualificationExpected.Binding
				p.Terminal.Binding.Qualification = v.e.Pod.Qualification
				p.QualificationEnvelope, _ = dsse.Sign(context.Background(), q.PayloadType, payload, "hint", root)
				var m pod.Message
				json.Unmarshal(p.Witness.Payload, &m)
				m.Qualification = v.e.Pod.Qualification
				signer, _ := observationcrypto.NewPodSigner(v.f.trust.KeyID, v.f.key)
				signed, _ := signer.Sign(context.Background(), m)
				p.Witness.Payload, p.Witness.Envelope = signed.Payload, signed.Envelope
				p.Terminal.Binding.PayloadDigest = signed.PayloadDigest
				p.Terminal.Binding.EnvelopeDigest = outcomecrypto.Digest(signed.Envelope)
			case "issuedAt":
				p.IssuedAt = v.c.Trust.AsOf.Add(time.Second)
			case "v1-predicate":
				d.PredicateType = "https://example.invalid/aprime/verified-outcome/v1"
			}
			raw, _ := json.Marshal(d)
			if fault == "noncanonical" {
				raw = append(raw, ' ')
			}
			if fault == "duplicate" {
				raw = bytes.Replace(raw, []byte(`"ownership":"unbound"`), []byte(`"ownership":"unbound","ownership":"unbound"`), 1)
			}
			if fault == "unknown" {
				raw = bytes.Replace(raw, []byte(`"ownership":"unbound"`), []byte(`"ownership":"unbound","unchecked":true`), 1)
			}
			if fault == "non-JSON" {
				raw = []byte("not JSON")
			}
			envelope := v.resignBytes(t, raw)
			s, err := verify.New(v.p, v.c)
			if err != nil {
				t.Fatal(err)
			}
			r, err := s.Verify(context.Background(), v.e, envelope)
			if err == nil || r != (verify.Result{}) {
				t.Fatal("actual outer signature waived invalid v2 proof:", fault, r)
			}
		})
	}
}

func TestPodConsumerSignedStateAndTimeRefusals(t *testing.T) {
	for _, fault := range []string{"outcome-revoked", "Witness-revoked", "state-stale", "floor", "wrong-purpose", "wrong-scope", "wrong-key", "epoch", "expired-proof-fresh-states", "expired-qualification", "qualification-domain", "root-reuse"} {
		t.Run(fault, func(t *testing.T) {
			v := consumerSetup(t)
			c := verify.CopyConfig(v.c)
			switch fault {
			case "outcome-revoked":
				signState(t, &c, true, func(d *shared.KeyState) { d.Status = "revoked" }, v.outcomeRoot)
			case "Witness-revoked":
				signState(t, &c, false, func(d *shared.KeyState) { d.Status = "revoked" }, v.witnessRoot)
			case "state-stale":
				signState(t, &c, true, func(d *shared.KeyState) {
					d.IssuedAt = d.IssuedAt.Add(-31 * time.Second)
					d.NotBefore = d.NotBefore.Add(-time.Minute)
				}, v.outcomeRoot)
			case "floor":
				c.Trust.OutcomeState.MinimumRevision++
			case "wrong-purpose":
				signState(t, &c, false, func(d *shared.KeyState) { d.Purpose = "release_authority" }, v.witnessRoot)
			case "wrong-scope":
				signState(t, &c, true, func(d *shared.KeyState) { d.Scope.Namespace = "foreign-ns" }, v.outcomeRoot)
			case "wrong-key":
				signState(t, &c, true, func(d *shared.KeyState) { d.KeyDigest = outcomecrypto.Digest([]byte("foreign key")) }, v.outcomeRoot)
			case "epoch":
				signState(t, &c, true, func(d *shared.KeyState) { d.Epoch++ }, v.outcomeRoot)
			case "expired-proof-fresh-states":
				c.Trust.AsOf = c.Trust.AsOf.Add(61 * time.Second)
				for _, outcome := range []bool{true, false} {
					root := v.witnessRoot
					if outcome {
						root = v.outcomeRoot
					}
					signState(t, &c, outcome, func(d *shared.KeyState) {
						d.IssuedAt = c.Trust.AsOf
						d.NotBefore = c.Trust.AsOf
						d.NotAfter = c.Trust.AsOf.Add(30 * time.Second)
					}, root)
				}
			case "expired-qualification":
				c.QualificationAnchor.NotAfter = c.Trust.AsOf
			case "qualification-domain":
				c.QualificationExpected.ControlDomainID = "foreign-domain"
			case "root-reuse":
				c.QualificationAnchor.PublicKey = slices.Clone(c.Trust.Authority.RootPublicKey)
				c.QualificationAnchor.PublicKeyDigest = c.Trust.Authority.RootKeyDigest
			}
			s, err := verify.New(v.p, c)
			if err == nil {
				var r verify.Result
				r, err = s.Verify(context.Background(), v.e, v.envelope)
				if err == nil || r != (verify.Result{}) {
					t.Fatal("invalid signed v2 trust/time accepted:", fault, r)
				}
			}
		})
	}
}

type countedDocument struct{ calls int }

func (d *countedDocument) DecodePodOutcome(b []byte) (verify.Document, error) {
	d.calls++
	return (outcomecodec.Codec{}).DecodePodOutcome(b)
}
func TestPodConsumerAuthenticatesBeforeParsing(t *testing.T) {
	v := consumerSetup(t)
	counter := &countedDocument{}
	v.p.Document = counter
	var frame map[string]any
	json.Unmarshal(v.envelope, &frame)
	sig := frame["signatures"].([]any)[0].(map[string]any)
	sig["sig"] = base64.StdEncoding.EncodeToString([]byte("accepted database label"))
	raw, _ := json.Marshal(frame)
	s, _ := verify.New(v.p, v.c)
	r, err := s.Verify(context.Background(), v.e, raw)
	if err == nil || counter.calls != 0 || r != (verify.Result{}) {
		t.Fatal("unauthenticated v2 Statement parsed or accepted:", counter.calls, r)
	}
}
