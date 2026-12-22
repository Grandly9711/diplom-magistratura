package releasecrypto_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	codec "pipeline-tool/internal/aprime/adapters/releasecrypto"
	app "pipeline-tool/internal/aprime/application/releaseauth"
)

// clock supplies the fixed verification instant when testing release signature and
// authority validity. The test changes the envelope or timing inputs independently.
type clock struct{ now time.Time }

func (c clock) Now(context.Context) (time.Time, error) { return c.now, nil }

// fixture signs exact bytes with a deterministic test-only Ed25519 key. Registry,
// expected intake and clock are independent inputs, not read from that signature.
func fixture(t *testing.T) (app.Material, app.Authority, app.Expected, ed25519.PrivateKey, time.Time) {
	t.Helper()
	now := time.Date(2026, 11, 6, 12, 0, 0, 0, time.UTC)
	key := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{19}, 32))
	pub := key.Public().(ed25519.PublicKey)
	hash := "sha256:" + strings.Repeat("a", 64)
	a := app.Authority{ControlDomainID: "domain-1", KeyID: "release-key", Principal: "release-bot", Purpose: "release_authority", Status: "active", TrustEpoch: 3, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), PublicKeyDigest: codec.Digest(pub), PublicKey: pub}
	e := app.Expected{ControlDomainID: "domain-1", CanonicalizationVersion: "example-spec/v1", PredicateType: "https://example.invalid/release-authorization/v1", ArtifactDigest: hash, SpecDigest: hash, ClusterIdentity: hash, Namespace: "ns", ResourceName: "release", DeploymentName: "app", Container: "app", ClientRequestID: "request-1", SourceRevision: strings.Repeat("a", 40), AuthorizationLocator: "release-1", TransportProfile: "direct_mtls", AllowedConfigRepositories: []string{"https://git.example.test/config"}, TrustEpoch: 3}
	c := app.Claims{ControlDomainID: "domain-1", CanonicalizationVersion: "example-spec/v1", Principal: a.Principal, ReleaseAuthorityKeyID: a.KeyID, AuthorizationLocator: e.AuthorizationLocator, SourceRevision: e.SourceRevision, IntentRevision: strings.Repeat("b", 40), ConfigRepository: e.AllowedConfigRepositories[0], SpecDigest: hash, ClusterIdentity: hash, Namespace: e.Namespace, ResourceName: e.ResourceName, DeploymentName: e.DeploymentName, Container: e.Container, ClientRequestID: e.ClientRequestID, TransportProfile: e.TransportProfile, NotAfter: now.Add(11 * time.Minute), Action: "deploy"}
	statement := struct {
		Type          string     `json:"_type"`
		Subject       []any      `json:"subject"`
		PredicateType string     `json:"predicateType"`
		Predicate     app.Claims `json:"predicate"`
	}{app.StatementType, []any{map[string]any{"digest": map[string]string{"sha256": strings.Repeat("a", 64)}}}, e.PredicateType, c}
	payload, err := json.MarshalIndent(statement, "", "  ")
	if err != nil {
		t.Fatal(err)
	}
	return signed(t, payload, key), a, e, key, now
}
func signed(t *testing.T, payload []byte, key ed25519.PrivateKey) app.Material {
	t.Helper()
	envelope, err := dsse.Sign(context.Background(), app.PayloadType, payload, "untrusted-key-hint", key)
	if err != nil {
		t.Fatal(err)
	}
	return app.Material{Envelope: envelope, Payload: payload, PayloadDigest: codec.Digest(payload)}
}

func TestExactBytesAndInTotoExtensions(t *testing.T) {
	m, a, e, key, now := fixture(t)
	service, _ := app.New(codec.Verifier{}, clock{now})
	for _, extension := range []bool{false, true} {
		payload := m.Payload
		if extension {
			payload = []byte(strings.Replace(string(payload), `"_type":`, `"extra":null,"_type":`, 1))
		}
		material := signed(t, payload, key)
		got, err := service.Verify(context.Background(), material, e, a)
		if err != nil || !got.Valid() || !bytes.Equal(got.Material().Payload, payload) || !bytes.Equal(got.Material().Envelope, material.Envelope) {
			t.Fatalf("exact signed bytes changed/refused: %v", err)
		}
		if got.EnvelopeDigest() != codec.Digest(material.Envelope) {
			t.Fatal("envelope digest differs")
		}
	}
}

func TestValidSignatureCannotAuthorizeForeignContext(t *testing.T) {
	m, a, e, key, now := fixture(t)
	service, _ := app.New(codec.Verifier{}, clock{now})
	for _, field := range []string{"controlDomainID", "canonicalizationVersion", "principal", "clientRequestID", "deploymentName", "configRepository"} {
		t.Run(field, func(t *testing.T) {
			var doc map[string]any
			if err := json.Unmarshal(m.Payload, &doc); err != nil {
				t.Fatal(err)
			}
			doc["predicate"].(map[string]any)[field] = "other"
			payload, _ := json.Marshal(doc)
			got, err := service.Verify(context.Background(), signed(t, payload, key), e, a)
			if !errors.Is(err, app.ErrClaims) || got.Valid() {
				t.Fatal("valid foreign signature granted release")
			}
		})
	}
}

func TestSignedMalformedStatementsRefuse(t *testing.T) {
	m, a, _, key, _ := fixture(t)
	for name, change := range map[string]func(string) string{
		"alias":         func(s string) string { return strings.Replace(s, `"principal":`, `"Principal":`, 1) },
		"unicode-alias": func(s string) string { return strings.Replace(s, `"specDigest":`, `"ſpecDigest":`, 1) },
		"duplicate": func(s string) string {
			return strings.Replace(s, `"principal":`, `"principal":"other","principal":`, 1)
		},
		"subject-duplicate": func(s string) string { return strings.Replace(s, `"sha256":`, `"sha256":"other","sha256":`, 1) },
		"null":              func(s string) string { return strings.Replace(s, `"release-bot"`, `null`, 1) },
		"missing":           func(s string) string { return strings.Replace(s, ",\n    \"action\": \"deploy\"", ``, 1) },
		"wrong-type": func(s string) string {
			return strings.Replace(s, app.StatementType, "https://in-toto.io/Statement/v0.1", 1)
		},
		"unknown-predicate": func(s string) string { return strings.Replace(s, `"principal":`, `"extra":true,"principal":`, 1) },
		"uid-null": func(s string) string {
			return strings.Replace(s, `"principal":`, `"expectedDeploymentUID":null,"principal":`, 1)
		},
		"uid-empty": func(s string) string {
			return strings.Replace(s, `"principal":`, `"expectedDeploymentUID":"","principal":`, 1)
		},
		"surrogate": func(s string) string { return strings.Replace(s, `"release-bot"`, `"\ud800"`, 1) },
		"utf8":      func(s string) string { return strings.Replace(s, `"release-bot"`, "\"bad\xff\"", 1) },
		"depth": func(s string) string {
			return strings.Replace(s, `"_type":`, `"extension":`+strings.Repeat("[", 65)+"0"+strings.Repeat("]", 65)+`,"_type":`, 1)
		},
		"trailing": func(s string) string { return s + `{}` },
	} {
		t.Run(name, func(t *testing.T) {
			payload := []byte(change(string(m.Payload)))
			if bytes.Equal(payload, m.Payload) {
				t.Fatal("negative fixture did not change the payload")
			}
			got, err := (codec.Verifier{}).Verify(context.Background(), signed(t, payload, key), a)
			if err == nil || len(got.Payload) > 0 {
				t.Fatalf("ambiguous signed statement accepted: %s", name)
			}
		})
	}
}

func TestEnvelopeBindingAndKey(t *testing.T) {
	for _, fault := range []string{"payload", "envelope", "digest", "key", "payload-type", "two-signatures"} {
		t.Run(fault, func(t *testing.T) {
			m, a, _, key, _ := fixture(t)
			switch fault {
			case "payload":
				m.Payload[0] ^= 1
			case "envelope":
				m.Envelope[0] ^= 1
			case "digest":
				m.PayloadDigest = "sha256:" + strings.Repeat("0", 64)
			case "key":
				a.PublicKey = ed25519.NewKeyFromSeed(bytes.Repeat([]byte{23}, 32)).Public().(ed25519.PublicKey)
			case "payload-type":
				m.Envelope, _ = dsse.Sign(context.Background(), "application/other", m.Payload, "hint", key)
			case "two-signatures":
				var frame map[string]any
				json.Unmarshal(m.Envelope, &frame)
				signatures := frame["signatures"].([]any)
				frame["signatures"] = append(signatures, signatures[0])
				m.Envelope, _ = json.Marshal(frame)
			}
			if got, err := (codec.Verifier{}).Verify(context.Background(), m, a); err == nil || len(got.Payload) > 0 {
				t.Fatal("wrong byte/key binding accepted")
			}
		})
	}
}

func TestExternalConfigurationRejectsAmbiguity(t *testing.T) {
	_, a, e, _, _ := fixture(t)
	expected, _ := json.Marshal(e)
	authority, _ := json.Marshal(a)
	if _, err := codec.ParseExpected(expected); err != nil {
		t.Fatal(err)
	}
	if _, err := codec.ParseAuthority(authority); err != nil {
		t.Fatal(err)
	}
	for _, bad := range []string{`{"predicateType":"a","predicateType":"b"}`, `{"PredicateType":"https://example.test/v1"}`, `{"predicateType":null}`, `{"predicateType":"not a URI"}`, `{"predicateType":"https://example.test/v1","extra":true}`} {
		if _, err := codec.ParseExpected([]byte(bad)); err == nil {
			t.Fatal("ambiguous expected context accepted")
		}
	}
	if _, err := codec.ParseAuthority([]byte(`{"PublicKeyDigest":"x"}`)); err == nil {
		t.Fatal("authority alias accepted")
	}
}
