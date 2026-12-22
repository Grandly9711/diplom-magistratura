package outcomehybrid

import (
	"context"
	"crypto/rand"
	"crypto/x509/pkix"
	"encoding/asn1"
	"strings"
	"testing"

	"github.com/cloudflare/circl/sign/mldsa/mldsa44"
	"pipeline-tool/internal/aprime/adapters/dsse"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

// This unit port isolates the additional ML-DSA requirement. The CLI suite
// uses an actual archived P-256 signature and verifies both algorithms.
type classicalFixture struct{ reject bool }

func (c classicalFixture) AuthenticateEnvelope(ctx context.Context, _ freeze.Authority, envelope []byte) (offline.Material, error) {
	if c.reject {
		return offline.Material{}, errTrust
	}
	f, err := dsse.DecodeFrame(envelope)
	return offline.Material{PayloadType: f.PayloadType, Payload: f.Payload}, err
}

func fixtureKey(t *testing.T) ([]byte, *mldsa44.PrivateKey) {
	t.Helper()
	pub, key, err := mldsa44.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	raw, err := pub.MarshalBinary()
	if err != nil {
		t.Fatal(err)
	}
	der, err := asn1.Marshal(struct {
		Algorithm pkix.AlgorithmIdentifier
		PublicKey asn1.BitString
	}{pkix.AlgorithmIdentifier{Algorithm: asn1.ObjectIdentifier{2, 16, 840, 1, 101, 3, 4, 3, 17}}, asn1.BitString{Bytes: raw, BitLength: len(raw) * 8}})
	if err != nil {
		t.Fatal(err)
	}
	return der, key
}

func signature(t *testing.T, key *mldsa44.PrivateKey, message []byte) []byte {
	t.Helper()
	out := make([]byte, SignatureSize)
	if err := mldsa44.SignTo(key, message, nil, false, out); err != nil {
		t.Fatal(err)
	}
	return out
}

func TestRequiredSignatures(t *testing.T) {
	root, rootKey := fixtureKey(t)
	signer, signerKey := fixtureKey(t)
	_, foreignKey := fixtureKey(t)
	a := freeze.Authority{BundleDigest: "sha256:" + strings.Repeat("1", 64)}
	delegation, err := DelegationInput(a.BundleDigest, signer)
	if err != nil {
		t.Fatal(err)
	}
	e := Enrollment{RootSPKI: root, SignerSPKI: signer, Delegation: signature(t, rootKey, delegation)}
	original := []byte(`{"payload":"aGVsbG8=","payloadType":"example","signatures":[{"sig":"AQ=="}]}`)
	pae, err := SigningInput(original)
	if err != nil {
		t.Fatal(err)
	}
	good := signature(t, signerKey, pae)
	damaged := append([]byte(nil), good...)
	damaged[0] ^= 1
	for _, tc := range []struct {
		name                     string
		sig                      []byte
		classicalRefusal, accept bool
	}{
		{"valid", good, false, true}, {"missing", nil, false, false}, {"damaged", damaged, false, false},
		{"foreign", signature(t, foreignKey, pae), false, false}, {"classical-refusal", good, true, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			v, err := New(e, a.BundleDigest, classicalFixture{reject: tc.classicalRefusal})
			if err != nil {
				t.Fatal(err)
			}
			envelope := original
			if tc.sig != nil {
				envelope, err = Attach(original, tc.sig)
				if err != nil {
					t.Fatal(err)
				}
			}
			got, err := v.AuthenticateEnvelope(t.Context(), a, envelope)
			if (err == nil) != tc.accept || (tc.accept && string(got.Payload) != "hello") || (!tc.accept && len(got.Payload) != 0) {
				t.Fatalf("accept=%v, payload=%q, err=%v", tc.accept, got.Payload, err)
			}
		})
	}
	for _, tc := range []struct {
		name   string
		e      Enrollment
		digest string
	}{
		{"wrong-authority", e, "sha256:" + strings.Repeat("2", 64)}, {"self-delegated", Enrollment{root, root, e.Delegation}, a.BundleDigest},
		{"wrong-root", Enrollment{signer, root, e.Delegation}, a.BundleDigest}, {"malformed-key", Enrollment{root, []byte{42}, e.Delegation}, a.BundleDigest},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if v, err := New(tc.e, tc.digest, classicalFixture{}); err == nil || v != nil {
				t.Fatal("accepted invalid enrollment")
			}
		})
	}
}
