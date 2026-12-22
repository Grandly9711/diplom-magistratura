package platformqualification_test

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"reflect"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/platformcrypto"
	"pipeline-tool/internal/aprime/application/executor"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// clock makes qualification time and clock failure controllable and records how many
// samples were requested. A later sample can be changed to exercise expiry during
// verification.
type clock struct {
	now   time.Time
	after time.Time
	calls int
	err   error
}

func (c *clock) Now(context.Context) (time.Time, error) {
	c.calls++
	if c.calls > 1 && !c.after.IsZero() {
		return c.after, c.err
	}
	return c.now, c.err
}

// fixture keeps one qualification document together with its expectations, authority
// anchor, private fixture key and clock. Test cases can sign altered claims under the
// same key and observe semantic rejection separately from cryptographic rejection.
type fixture struct {
	d   q.Document
	e   q.Expected
	a   q.Anchor
	key ed25519.PrivateKey
	clk *clock
}

func digest(b []byte) string { h := sha256.Sum256(b); return "sha256:" + hex.EncodeToString(h[:]) }
func hash(c string) string   { return "sha256:" + strings.Repeat(c, 64) }
func setup(t *testing.T) *fixture {
	t.Helper()
	now := time.Date(2026, 11, 9, 17, 0, 0, 0, time.UTC)
	pub, key, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	spec := q.Spec{Profile: executor.TemplateBytesV2, SchemaDigest: executor.TemplateBytesV2SchemaDigest, PolicyVersion: "running-pod-reference-1",
		Target:   q.Target{ClusterIdentity: hash("a"), EndpointDigest: hash("b"), CADigest: hash("c"), LeafSPKIDigest: hash("d"), Namespace: "app-ns", NamespaceUID: "10000000-0000-0000-0000-000000000001", Deployment: "app", Container: "app", OwnerAnnotation: "example.invalid/owner", OwnerRef: "owner", ServiceAccount: "app-runtime", ServiceAccountUID: "20000000-0000-0000-0000-000000000001", Image: "registry.example.test/app@" + hash("e"), ArtifactDigest: hash("e")},
		Platform: q.Platform{KubernetesVersion: "v1.37.0", RuntimeName: "containerd", RuntimeVersion: "v2.3.0", CNIName: "cilium", CNIVersion: "1.20.4", PSALevel: "restricted", PSAVersion: "v1.37", DeploymentAdmissionDigest: hash("1"), PodAdmissionDigest: hash("2"), NetworkPolicyDigest: hash("3"), QuotaDigest: hash("4"), ServiceAccountPolicyDigest: hash("5"), RuntimePolicyDigest: hash("6"), EvidenceDigest: hash("7")}}
	e := q.Expected{ControlDomainID: "domain-a", Binding: q.Binding{QualificationID: "qualification-app", Revision: 2}, Spec: spec}
	keys := reflect.ValueOf(&e.SeparateKeys).Elem()
	for i := 0; i < keys.NumField(); i++ {
		p, _, err := ed25519.GenerateKey(rand.Reader)
		if err != nil {
			t.Fatal(err)
		}
		keys.Field(i).SetString(digest(p))
	}
	a := q.Anchor{ControlDomainID: e.ControlDomainID, KeyID: "platform-key", Principal: "platform-operator", Purpose: "platform_qualification", Status: "active", TrustEpoch: 3, PublicKeyDigest: digest(pub), PublicKey: pub, NotBefore: now.Add(-time.Minute), NotAfter: now.Add(time.Hour)}
	d := q.Document{Version: q.Version, QualificationID: e.Binding.QualificationID, ControlDomainID: e.ControlDomainID, AuthorityKeyID: a.KeyID, Principal: a.Principal, TrustEpoch: a.TrustEpoch, Revision: 2, IssuedAt: now.Add(-time.Second), ExpiresAt: now.Add(60 * time.Second), Active: true, Spec: spec}
	return &fixture{d, e, a, key, &clock{now: now}}
}
func (f *fixture) sign(t *testing.T, payload []byte, kind string) []byte {
	t.Helper()
	if payload == nil {
		var err error
		payload, err = json.Marshal(f.d)
		if err != nil {
			t.Fatal(err)
		}
	}
	f.e.Binding.PayloadDigest = digest(payload)
	b, err := dsse.Sign(context.Background(), kind, payload, "untrusted-key-hint", f.key)
	if err != nil {
		t.Fatal(err)
	}
	// All semantic negatives must have an independently valid real signature.
	if _, err = (dsse.Backend{}).Verify(context.Background(), b, sig.Expected{PayloadType: kind, Digest: digest(payload), PublicKey: f.a.PublicKey}); err != nil {
		t.Fatal("signature positive control", err)
	}
	return b
}
func (f *fixture) verify(t *testing.T, b []byte) (q.Verified, error) {
	t.Helper()
	s, err := q.New(platformcrypto.Verifier{}, f.clk)
	if err != nil {
		t.Fatal(err)
	}
	return s.Verify(context.Background(), b, f.e, f.a)
}
func requireZero(t *testing.T, v q.Verified, err, want error) {
	t.Helper()
	if !errors.Is(err, want) || v.Valid() || v.Binding() != (q.Binding{}) || v.Spec() != (q.Spec{}) || !v.CheckedAt().IsZero() || !v.ValidUntil().IsZero() || v.ControlDomainID() != "" || v.AuthorityDigest() != "" || v.SeparateKeys() != (q.SeparateKeys{}) {
		t.Fatalf("failed check leaked qualification or wrong cause: %v %v", v.Binding(), err)
	}
}

func TestValidQualificationBindsExactIndependentEnrollment(t *testing.T) {
	f := setup(t)
	b := f.sign(t, nil, q.PayloadType)
	v, err := f.verify(t, b)
	if err != nil || !v.Valid() || v.Spec() != f.e.Spec || v.Binding() != f.e.Binding || !v.CheckedAt().Equal(f.clk.now) || !v.ValidUntil().Equal(f.d.ExpiresAt) || v.ControlDomainID() != f.e.ControlDomainID || v.AuthorityDigest() != f.a.PublicKeyDigest || v.SeparateKeys() != f.e.SeparateKeys {
		t.Fatal("valid qualification refused", err)
	}
	// Changing returned values cannot substitute the retained enrollment.
	s := v.Spec()
	s.Target.ServiceAccountUID = "foreign"
	r := v.Binding()
	r.Revision = 99
	if v.Spec() != f.e.Spec || v.Binding() != f.e.Binding {
		t.Fatal("mutable verified projection")
	}
}

// fields enumerates every signed enrollment scalar so adding a field cannot
// silently omit it from this cross-scope contract test. Context stays independent.
func fields(v reflect.Value, prefix string, out map[string][]int, path []int) {
	for i := 0; i < v.NumField(); i++ {
		p := append(append([]int{}, path...), i)
		n := v.Type().Field(i).Name
		if prefix != "" {
			n = prefix + "/" + n
		}
		if v.Field(i).Kind() == reflect.Struct {
			fields(v.Field(i), n, out, p)
		} else {
			out[n] = p
		}
	}
}
func TestCorrectlySignedForeignEnrollmentRefused(t *testing.T) {
	base := setup(t)
	names := map[string][]int{}
	fields(reflect.ValueOf(base.d.Spec), "", names, nil)
	for name, path := range names {
		t.Run(name, func(t *testing.T) {
			f := setup(t)
			positive := f.sign(t, nil, q.PayloadType)
			if _, err := f.verify(t, positive); err != nil {
				t.Fatal("positive", err)
			}
			value := reflect.ValueOf(&f.d.Spec).Elem().FieldByIndex(path)
			old := value.String()
			next := old + "-foreign"
			if strings.HasPrefix(old, "sha256:") {
				next = hash("f")
			} else if strings.Contains(name, "UID") {
				next = "ffffffff-ffff-ffff-ffff-ffffffffffff"
			} else if name == "Target/Image" {
				next = "foreign.example.test/app@" + f.d.Spec.Target.ArtifactDigest
			}
			if old == next {
				t.Fatal("unchanged negative")
			}
			value.SetString(next)
			v, err := f.verify(t, f.sign(t, nil, q.PayloadType))
			if err == nil && v.Valid() {
				t.Fatal("correctly signed foreign enrollment accepted:", name)
			}
			requireZero(t, v, err, q.ErrClaims)
		})
	}
}

func TestCorrectlySignedIdentityAndRevocationRefused(t *testing.T) {
	for _, field := range []string{"Version", "QualificationID", "ControlDomainID", "AuthorityKeyID", "Principal", "TrustEpoch", "Revision", "Active"} {
		t.Run(field, func(t *testing.T) {
			f := setup(t)
			v := reflect.ValueOf(&f.d).Elem().FieldByName(field)
			switch v.Kind() {
			case reflect.String:
				v.SetString(v.String() + "-foreign")
			case reflect.Int64:
				v.SetInt(v.Int() + 1)
			case reflect.Bool:
				v.SetBool(false)
			}
			verified, err := f.verify(t, f.sign(t, nil, q.PayloadType))
			requireZero(t, verified, err, q.ErrClaims)
		})
	}
}

func TestIndependentRootCannotReuseOtherTrustDomain(t *testing.T) {
	for _, domain := range []string{"Release", "Artifact", "ExecutorPolicy", "Witness", "Outcome"} {
		t.Run(domain, func(t *testing.T) {
			f := setup(t)
			reflect.ValueOf(&f.e.SeparateKeys).Elem().FieldByName(domain).SetString(f.a.PublicKeyDigest)
			v, err := f.verify(t, f.sign(t, nil, q.PayloadType))
			if err == nil && v.Valid() {
				t.Fatal("reused trust-domain root accepted:", domain)
			}
			requireZero(t, v, err, q.ErrTrust)
		})
	}
}

func TestTrustedPinsCannotFollowRollbackOrFork(t *testing.T) {
	f := setup(t)
	old := f.sign(t, nil, q.PayloadType)
	f.d.Revision++
	f.e.Binding.Revision = f.d.Revision
	next := f.sign(t, nil, q.PayloadType)
	binding := f.e.Binding
	if _, err := f.verify(t, next); err != nil {
		t.Fatal(err)
	}
	// A valid old signature does not move the independently retained new pin.
	v, err := f.verify(t, old)
	requireZero(t, v, err, q.ErrSignature)
	// The same revision with different signed bytes is also not the pinned head.
	f.d.Spec.Target.Image = "foreign.example.test/app@" + f.d.Spec.Target.ArtifactDigest
	fork := f.sign(t, nil, q.PayloadType)
	f.e.Binding = binding
	v, err = f.verify(t, fork)
	requireZero(t, v, err, q.ErrSignature)
}

func TestQualificationTimeAndFinalClock(t *testing.T) {
	for _, fault := range []string{"expired", "future", "long-lease", "zero-issued", "past-anchor", "beyond-anchor", "during-crypto", "clock-backwards", "anchor-expired"} {
		t.Run(fault, func(t *testing.T) {
			f := setup(t)
			switch fault {
			case "expired":
				f.d.ExpiresAt = f.clk.now
			case "future":
				f.d.IssuedAt = f.clk.now.Add(time.Second)
			case "long-lease":
				f.d.ExpiresAt = f.d.IssuedAt.Add(121 * time.Second)
			case "zero-issued":
				f.d.IssuedAt = time.Time{}
			case "past-anchor":
				f.d.IssuedAt = f.a.NotBefore.Add(-time.Second)
			case "beyond-anchor":
				f.a.NotAfter = f.d.ExpiresAt.Add(-time.Second)
			case "during-crypto":
				f.clk.after = f.d.ExpiresAt
			case "clock-backwards":
				f.clk.after = f.clk.now.Add(-time.Nanosecond)
			case "anchor-expired":
				f.a.NotAfter = f.clk.now
			}
			v, err := f.verify(t, f.sign(t, nil, q.PayloadType))
			if fault == "during-crypto" && err == nil && v.Valid() {
				t.Fatal("expired qualification released after crypto")
			}
			requireZero(t, v, err, q.ErrTime)
		})
	}
}

func TestQualificationSignatureAndStrictEncoding(t *testing.T) {
	for _, fault := range []string{"foreign-signature", "payload-type", "duplicate", "alias", "null", "unknown", "trailing", "bom", "missing-spec", "empty", "oversize"} {
		t.Run(fault, func(t *testing.T) {
			f := setup(t)
			payload, err := json.Marshal(f.d)
			if err != nil {
				t.Fatal(err)
			}
			kind := q.PayloadType
			switch fault {
			case "payload-type":
				kind = "application/vnd.aprime.executor-policy.v1+json"
			case "duplicate":
				payload = append([]byte(`{"active":true,`), payload[1:]...)
			case "alias":
				payload = append([]byte(`{"Active":true,`), payload[1:]...)
			case "null":
				payload = append([]byte(`{"extra":null,`), payload[1:]...)
			case "unknown":
				payload = append([]byte(`{"valid":true,`), payload[1:]...)
			case "trailing":
				payload = append(payload, []byte(`{}`)...)
			case "bom":
				payload = append([]byte{0xef, 0xbb, 0xbf}, payload...)
			case "missing-spec":
				var value map[string]json.RawMessage
				json.Unmarshal(payload, &value)
				delete(value, "spec")
				payload, _ = json.Marshal(value)
			}
			// Encoding refusals are separate from correctly signed policy negatives.
			f.e.Binding.PayloadDigest = digest(payload)
			b, err := dsse.Sign(context.Background(), kind, payload, "platform-key", f.key)
			if err != nil {
				t.Fatal(err)
			}
			want := q.ErrSignature
			switch fault {
			case "foreign-signature":
				_, wrong, _ := ed25519.GenerateKey(rand.Reader)
				b, err = dsse.Sign(context.Background(), kind, payload, f.a.KeyID, wrong)
				if err != nil {
					t.Fatal(err)
				}
			case "empty":
				b = nil
				want = q.ErrExpected
			case "oversize":
				b = make([]byte, q.MaxEnvelopeBytes+1)
				want = q.ErrExpected
			case "missing-spec":
				want = q.ErrClaims
			}
			v, err := f.verify(t, b)
			requireZero(t, v, err, want)
		})
	}
}

func TestInvalidIndependentPinsAndCurrentAnchorRefused(t *testing.T) {
	for _, fault := range []string{"empty-binding", "zero-revision", "missing-digest", "wrong-profile", "wrong-schema", "missing-SA-UID", "wrong-SA", "tagged-image", "missing-evidence", "weak-PSA", "missing-other-root", "duplicate-other-root", "revoked-root", "wrong-purpose", "wrong-domain", "zero-epoch", "missing-key", "key-hash"} {
		t.Run(fault, func(t *testing.T) {
			f := setup(t)
			b := f.sign(t, nil, q.PayloadType)
			want := q.ErrExpected
			switch fault {
			case "empty-binding":
				f.e.Binding.QualificationID = ""
			case "zero-revision":
				f.e.Binding.Revision = 0
			case "missing-digest":
				f.e.Binding.PayloadDigest = ""
			case "wrong-profile":
				f.e.Spec.Profile = executor.TemplateBytesV1
			case "wrong-schema":
				f.e.Spec.SchemaDigest = hash("f")
			case "missing-SA-UID":
				f.e.Spec.Target.ServiceAccountUID = ""
			case "wrong-SA":
				f.e.Spec.Target.ServiceAccount = "default"
			case "tagged-image":
				f.e.Spec.Target.Image = "registry.example.test/app:latest"
			case "missing-evidence":
				f.e.Spec.Platform.EvidenceDigest = ""
			case "weak-PSA":
				f.e.Spec.Platform.PSALevel = "privileged"
			case "missing-other-root":
				f.e.SeparateKeys.Witness = ""
			case "duplicate-other-root":
				f.e.SeparateKeys.Outcome = f.e.SeparateKeys.Witness
			case "revoked-root":
				f.a.Status = "revoked"
				want = q.ErrTrust
			case "wrong-purpose":
				f.a.Purpose = "artifact"
				want = q.ErrTrust
			case "wrong-domain":
				f.a.ControlDomainID = "foreign"
				want = q.ErrTrust
			case "zero-epoch":
				f.a.TrustEpoch = 0
				want = q.ErrTrust
			case "missing-key":
				f.a.PublicKey = nil
				want = q.ErrTrust
			case "key-hash":
				f.a.PublicKeyDigest = hash("f")
				want = q.ErrSignature
			}
			v, err := f.verify(t, b)
			requireZero(t, v, err, want)
		})
	}
}
