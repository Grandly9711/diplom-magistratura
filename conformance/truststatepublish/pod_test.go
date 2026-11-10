package truststatepublish_test

import (
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/ed25519"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/x509"
	"encoding/json"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	pod "pipeline-tool/internal/aprime/application/podoutcome"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

// podFixture enrolls an actual independently root-signed v2 policy and state.
// The event/commit ledger is a failure model; live029 qualifies actual SQL roles,
// atomic capture and locks. No DB label or signature hint replaces root crypto.
func podFixture(t *testing.T, version, media string, change func(*freeze.Policy)) *fixture {
	t.Helper()
	f := newFixture(t)
	k, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	spki, err := x509.MarshalPKIXPublicKey(&k.PublicKey)
	if err != nil {
		t.Fatal(err)
	}
	now := f.baseline.IssuedAt
	p := freeze.Policy{Version: version, AuthorityID: "00000000-0000-0000-0000-000000000007", ControlDomainID: f.baseline.ControlDomainID, ScopeID: f.baseline.ScopeID, Scope: f.baseline.Scope, Purpose: freeze.Purpose, Status: "active", Epoch: 1, Revision: 1, KeyID: f.baseline.KeyID, KeyRef: "kms://fixture/outcome/versions/1", Algorithm: freeze.Algorithm, PublicKeySPKI: spki, PublicKeyDigest: f.p.Codec.Digest(spki), PredicateType: pod.PredicateType, IssuedAt: now.Add(-time.Minute), NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour)}
	if change != nil {
		change(&p)
	}
	b, err := json.Marshal(p)
	if err != nil {
		t.Fatal(err)
	}
	f.c.Delegation, err = dsse.Sign(ctx, media, b, "no authority in hint", f.root)
	if err != nil {
		t.Fatal(err)
	}
	f.baseline.Purpose, f.baseline.KeyDigest, f.baseline.BundleDigest = freeze.Purpose, f.p.Codec.Digest(spki), f.p.Codec.Digest(f.c.Delegation)
	f.c.Anchor.Purpose, f.c.AuthorityID = freeze.Purpose, p.AuthorityID
	f.l.v.Baseline, f.l.v.AuthorityID = f.baseline, p.AuthorityID
	f.l.v.Source.Kind, f.l.v.Source.ID = "pod_outcome_authority", p.AuthorityID
	f.p.Authority = outcomecrypto.PodVerifier{}
	f.resealBaseline(t)
	return f
}

func (f *fixture) resealBaseline(t *testing.T) {
	t.Helper()
	b, err := f.p.Codec.EncodeState(f.baseline)
	if err != nil {
		t.Fatal(err)
	}
	f.c.BaselineEnvelope, err = dsse.Sign(ctx, offline.StatePayloadType, b, "ignored", f.root)
	if err != nil {
		t.Fatal(err)
	}
	f.c.Anchor.EnvelopeDigest = f.p.Codec.Digest(f.c.BaselineEnvelope)
}

func (f *fixture) publishPod(t *testing.T) (pub.Publication, error) {
	t.Helper()
	s, err := pub.NewPod(f.p, f.c)
	if err != nil {
		t.Fatal(err)
	}
	return s.Publish(ctx)
}

func TestPodPublisherDenyAndExactReplay(t *testing.T) {
	f := podFixture(t, pod.AuthorityVersion, pod.AuthorityPayloadType, nil)
	a, err := f.publishPod(t)
	if err != nil {
		t.Fatal(err)
	}
	b, err := f.publishPod(t)
	if err != nil || !bytes.Equal(a.Envelope, b.Envelope) || f.sign.calls != 1 || a.Source.Kind != "pod_outcome_authority" || a.State.BundleDigest != f.baseline.BundleDigest || a.State.Version != offline.StateVersion || a.State.Status != "revoked" || a.State.Revision != 4 {
		t.Fatal("v2 deny lost original bundle or replay changed signed bytes", err)
	}
}

func TestPodPublisherDelegationProfiles(t *testing.T) {
	for _, name := range []string{"rooted-v1", "v1-media", "v1-version", "v1-predicate", "foreign-scope", "foreign-store", "foreign-domain", "foreign-key", "expired-delegation", "wrong-root", "bad-signature"} {
		t.Run(name, func(t *testing.T) {
			version, media := pod.AuthorityVersion, pod.AuthorityPayloadType
			if name == "rooted-v1" {
				version, media = freeze.AuthorityVersion, freeze.AuthorityPayloadType
			}
			if name == "v1-media" {
				media = freeze.AuthorityPayloadType
			}
			if name == "v1-version" {
				version = freeze.AuthorityVersion
			}
			f := podFixture(t, version, media, func(p *freeze.Policy) {
				switch name {
				case "rooted-v1", "v1-predicate":
					p.PredicateType = freeze.PredicateType
				case "foreign-scope":
					p.Scope.Namespace = "foreign"
				case "foreign-store":
					p.Scope.StoreID = "00000000-0000-0000-0000-000000000099"
				case "foreign-domain":
					p.ControlDomainID = "foreign"
				case "foreign-key":
					p.KeyID = "00000000-0000-0000-0000-000000000099"
				case "expired-delegation":
					p.NotAfter = p.IssuedAt
				}
			})
			if name == "wrong-root" || name == "bad-signature" {
				frame, err := dsse.DecodeFrame(f.c.Delegation)
				if err != nil {
					t.Fatal(err)
				}
				other := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{17}, 32))
				f.c.Delegation, err = dsse.Sign(ctx, frame.PayloadType, frame.Payload, "ignored", other)
				if err != nil {
					t.Fatal(err)
				}
				if name == "bad-signature" {
					var raw map[string]any
					if json.Unmarshal(f.c.Delegation, &raw) != nil {
						t.Fatal("decode fixture")
					}
					raw["signatures"].([]any)[0].(map[string]any)["sig"] = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=="
					f.c.Delegation, _ = json.Marshal(raw)
				}
				f.baseline.BundleDigest = f.p.Codec.Digest(f.c.Delegation)
				f.l.v.Baseline = f.baseline
				f.resealBaseline(t)
			}
			p, err := f.publishPod(t)
			if err == nil || len(p.Envelope) > 0 || f.sign.calls != 0 || f.sink.calls != 0 {
				t.Fatal("v2 publisher accepted invalid rooted delegation:", name)
			}
		})
	}
}

func TestPodPublisherSourceAndFailureBoundaries(t *testing.T) {
	for _, name := range []string{"legacy-source", "foreign-source", "source-actor", "expired", "freeze-commit", "accept-commit", "delivery-commit", "superseded", "signed-wrong-root"} {
		t.Run(name, func(t *testing.T) {
			f := podFixture(t, pod.AuthorityVersion, pod.AuthorityPayloadType, nil)
			switch name {
			case "legacy-source":
				f.l.v.Source.Kind = "outcome_authority"
			case "foreign-source":
				f.l.v.Source.ID = "00000000-0000-0000-0000-000000000099"
			case "source-actor":
				f.l.v.Source.ActorOID = 0
			case "expired":
				f.l.v.DatabaseNow = f.l.v.NotAfter
			case "freeze-commit":
				f.l.failFreeze = true
			case "accept-commit":
				f.l.failAccept = true
			case "delivery-commit":
				f.l.failDelivery = true
			case "superseded":
				f.l.beforeAccept = func(v *pub.Snapshot) { v.Revision++; v.Source.Revision++ }
			case "signed-wrong-root":
				f.sign.inner = &foreignSigner{ed25519.NewKeyFromSeed(bytes.Repeat([]byte{19}, 32))}
			}
			p, err := f.publishPod(t)
			if err == nil || len(p.Envelope) > 0 {
				t.Fatal("v2 publication crossed failed boundary:", name)
			}
			if (name == "legacy-source" || name == "foreign-source" || name == "source-actor" || name == "expired" || name == "freeze-commit") && f.sign.calls != 0 {
				t.Fatal("v2 invalid/uncommitted payload reached signer:", name)
			}
			if (name == "accept-commit" || name == "superseded" || name == "signed-wrong-root") && f.sink.calls != 0 {
				t.Fatal("v2 unaccepted publication reached sink:", name)
			}
		})
	}
}

// foreignSigner is a deliberately miswired capability to test actual root
// validation at acceptance, independent of the signer's construction checks.
type foreignSigner struct{ key ed25519.PrivateKey }

func (s *foreignSigner) SignState(c context.Context, b []byte) ([]byte, error) {
	return dsse.Sign(c, offline.StatePayloadType, b, "", s.key)
}

func TestPodPublisherWitnessRemainsIndependent(t *testing.T) {
	f := newFixture(t)
	f.l.v.Status = "suspected"
	p, err := f.publishPod(t)
	if err != nil || p.State.Status != "suspected" || p.Source.Kind != "witness_key" || p.State.BundleDigest != f.baseline.BundleDigest {
		t.Fatal("v2 changed independent Witness profile", err)
	}
}

func TestLegacyPublisherCannotInterpretPodDelegation(t *testing.T) {
	f := podFixture(t, pod.AuthorityVersion, pod.AuthorityPayloadType, nil)
	f.l.v.Source.Kind = "outcome_authority"
	p, err := f.service(t).Publish(ctx)
	if err == nil || len(p.Envelope) > 0 || f.sign.calls != 0 {
		t.Fatal("legacy publisher reinterpreted v2 delegation")
	}
}
