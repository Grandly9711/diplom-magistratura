// Package observationmatch_test composes actual signing/verification and JSON
// projection with an explicit read snapshot. Real SQL/Kubernetes are separate
// opt-in profiles; these tests never call a fixture a live cluster.
package observationmatch_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/kubeobserve"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
)

const template = `{"apiVersion":"apps/v1","kind":"Deployment","metadata":{"name":"test-app","namespace":"test-ns","annotations":{"example.invalid/owner":"owned"}},"spec":{"replicas":0,"selector":{"matchLabels":{"app":"sample"}},"template":{"metadata":{"labels":{"app":"sample"}},"spec":{"containers":[{"name":"app","image":"registry.test/app@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}]}}}}`
const object = `{"apiVersion":"apps/v1","kind":"Deployment","metadata":{"name":"test-app","namespace":"test-ns","uid":"uid-current","resourceVersion":"opaque-rv","generation":1,"creationTimestamp":"2026-11-08T00:00:00Z","annotations":{"example.invalid/owner":"owned","deployment.kubernetes.io/revision":"1"},"managedFields":[{"manager":"a-prime-executor"}]},"spec":{"replicas":0,"revisionHistoryLimit":10,"selector":{"matchLabels":{"app":"sample"}},"template":{"metadata":{"creationTimestamp":null,"labels":{"app":"sample"}},"spec":{"containers":[{"name":"app","image":"registry.test/app@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","imagePullPolicy":"IfNotPresent"}],"restartPolicy":"Always"}}},"status":{}}`

// store supplies a configured current observation or error to the matching service. Each
// case controls which stored round is visible to the application.
type store struct {
	current match.Current
	err     error
}

func (s *store) Current(context.Context, string) (match.Current, error) { return s.current, s.err }

// fixture binds the matching service, store, expected scope and witness trust to a test
// signer. Helpers can change a response and sign the resulting message to distinguish
// signature validity from a matching observation.
type fixture struct {
	service  *match.Service
	store    *store
	scope    obs.Scope
	trust    obs.Trust
	expected match.Expected
	message  obs.Message
	signer   *observationcrypto.Signer
}

func setup(t *testing.T) *fixture {
	t.Helper()
	now := time.Date(2026, 11, 8, 0, 1, 0, 0, time.UTC)
	id := func(c string) string { return strings.Repeat(c, 8) + "-1111-1111-1111-111111111111" }
	pub, key, _ := ed25519.GenerateKey(rand.Reader)
	h := observationcrypto.Digest
	scope := obs.Scope{StoreID: id("1"), ClusterID: id("2"), Namespace: "test-ns", Deployment: "test-app", Container: "app", EndpointDigest: h([]byte("endpoint")), LeafSPKIDigest: h([]byte("pin"))}
	trust := obs.Trust{KeyID: id("3"), Purpose: "observation_witness", BundleDigest: h([]byte("bundle")), KeyDigest: h(pub), PublicKey: pub, Epoch: 1, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour)}
	q := obs.Challenge{Version: obs.Version, StoreID: scope.StoreID, ClusterID: scope.ClusterID, RequestID: id("4"), OperationID: id("5"), EffectID: id("6"), AttemptID: id("7"), ResourceID: id("8"), APIGroup: "apps", APIResource: "deployments", Namespace: scope.Namespace, Name: scope.Deployment, Container: scope.Container, EndpointDigest: scope.EndpointDigest, LeafSPKIDigest: scope.LeafSPKIDigest, Nonce: strings.Repeat("n", 64), TargetDigest: "independent-effect-scope", ExecutorEpoch: 1, TrustEpoch: 1, IssuedAt: now.Add(-time.Second), ExpiresAt: now.Add(time.Minute)}
	e := match.Expected{StoreID: q.StoreID, OperationID: q.OperationID, EffectID: q.EffectID, AttemptID: q.AttemptID, ResourceID: q.ResourceID, TargetDigest: q.TargetDigest, TemplateDigest: h([]byte(template)), OwnerAnnotation: "example.invalid/owner", OwnerRef: "owned", Template: []byte(template)}
	signer, err := observationcrypto.NewSigner(trust.KeyID, key)
	if err != nil {
		t.Fatal(err)
	}
	f := &fixture{store: &store{}, scope: scope, trust: trust, expected: e, message: obs.Message{Challenge: q, KeyID: trust.KeyID}, signer: signer}
	f.response(t, []byte(object), 200)
	f.store.current.Stored.Context = obs.Context{Challenge: q, DatabaseNow: now, RequestState: "answered", BundleDigest: trust.BundleDigest, KeyID: trust.KeyID, KeyDigest: trust.KeyDigest, KeyStatus: "active", CurrentTrustEpoch: 1, MaxAgeMilliseconds: 60000}
	f.store.current.Stored.Receipt = obs.Receipt{VerificationID: id("9"), ReceivedAt: now}
	f.service, err = match.New(f.store, observationcrypto.Verifier{}, observationprojection.Codec{}, scope, trust)
	if err != nil {
		t.Fatal(err)
	}
	return f
}
func (f *fixture) seal(t *testing.T) {
	t.Helper()
	signed, err := f.signer.Sign(context.Background(), f.message)
	if err != nil {
		t.Fatal(err)
	}
	f.store.current.Stored.Signed = signed
	f.store.current.Stored.Presence = f.message.Snapshot.Presence
	f.store.current.Stored.UID = f.message.Snapshot.UID
	f.store.current.Stored.ResourceVersion = f.message.Snapshot.ResourceVersion
	f.store.current.Stored.ActualDigest = f.message.Snapshot.ResponseDigest
	f.store.current.Stored.Verdict = "unavailable"
	if f.message.Snapshot.Presence == "absent" {
		f.store.current.Stored.Verdict = "currently_absent"
	}
}
func (f *fixture) response(t *testing.T, body []byte, status int) {
	t.Helper()
	snapshot, err := kubeobserve.ParseResponse(status, body, f.message.Challenge, time.Date(2026, 11, 8, 0, 1, 0, 0, time.UTC))
	if err != nil {
		t.Fatal(err)
	}
	f.message.Snapshot = snapshot
	f.store.current.Round = 2
	f.store.current.RequestID = f.message.Challenge.RequestID
	f.store.current.ResponseBody = body
	f.seal(t)
}
func inspect(f *fixture) (match.Result, error) {
	return f.service.Inspect(context.Background(), f.expected)
}

func TestRealSignedOwnedFieldsRemainNonterminal(t *testing.T) {
	f := setup(t)
	r, err := inspect(f)
	if err != nil || r.DesiredState != "fields_match" || r.Incarnation != "unbound" || r.EffectHistory != "unknown" || r.Round != 2 {
		t.Fatalf("actual signed fields lost: %+v %v", r, err)
	}
	if bytes.Contains(f.store.current.Stored.Signed.Payload, []byte("ResponseBody")) || bytes.Contains(f.store.current.Stored.Signed.Payload, []byte("responseBody")) {
		t.Fatal("body altered v1 signed schema")
	}
	var message obs.Message
	if json.Unmarshal(f.store.current.Stored.Signed.Payload, &message) != nil || message.Snapshot.ResponseBody != nil {
		t.Fatal("retained body leaked into v1 schema")
	}
}
func TestDesiredFieldDrift(t *testing.T) {
	for name, edit := range map[string][2]string{
		"image":    {"registry.test/app@sha256:", "registry.test/foreign@sha256:"},
		"owner":    {"\"owned\"", "\"foreign\""},
		"replicas": {"\"replicas\":0", "\"replicas\":1"},
		"selector": {"\"matchLabels\":{\"app\":\"sample\"}", "\"matchLabels\":{\"app\":\"foreign\"}"},
		"labels":   {"\"labels\":{\"app\":\"sample\"}", "\"labels\":{\"app\":\"foreign\"}"},
		"sidecar":  {"\"imagePullPolicy\":\"IfNotPresent\"}", "\"imagePullPolicy\":\"IfNotPresent\"},{\"name\":\"sidecar\",\"image\":\"foreign\"}"},
	} {
		t.Run(name, func(t *testing.T) {
			f := setup(t)
			f.response(t, []byte(strings.Replace(object, edit[0], edit[1], 1)), 200)
			r, err := inspect(f)
			if err != nil || r.DesiredState != "differs" {
				t.Fatalf("field drift accepted: %+v %v", r, err)
			}
		})
	}
}
func TestForeignAndUnboundIncarnations(t *testing.T) {
	f := setup(t)
	f.expected.ExpectedUID = "prior-uid"
	f.message.Challenge.ExpectedUID = "prior-uid"
	f.store.current.Stored.Context.Challenge = f.message.Challenge
	f.seal(t)
	r, err := inspect(f)
	if err != nil || r.Incarnation != "foreign" || r.DesiredState != "differs" {
		t.Fatalf("foreign incarnation matched: %+v %v", r, err)
	}
	f.expected.ExpectedUID = "uid-current"
	f.message.Challenge.ExpectedUID = "uid-current"
	f.store.current.Stored.Context.Challenge = f.message.Challenge
	f.seal(t)
	r, err = inspect(f)
	if err != nil || r.Incarnation != "expected_uid" || r.DesiredState != "fields_match" || r.EffectHistory != "unknown" {
		t.Fatal(r, err)
	}
}
func TestAuthenticatedAbsenceNeverHistoricalNoEffect(t *testing.T) {
	f := setup(t)
	body := []byte(`{"apiVersion":"v1","kind":"Status","reason":"NotFound","code":404,"details":{"group":"apps","kind":"deployments","name":"test-app"}}`)
	f.response(t, body, 404)
	r, err := inspect(f)
	if err != nil || r.DesiredState != "currently_absent" || r.EffectHistory != "unknown" {
		t.Fatal(r, err)
	}
}
func TestForeignStaleOrAmbiguousEvidenceRefuses(t *testing.T) {
	for _, fault := range []string{"signature", "body", "signed-metadata", "template", "effect-scope", "attempt", "resource", "request", "round", "receipt", "expired-challenge", "revoked", "no-answer", "missing-body", "duplicate-image", "case-alias", "unicode"} {
		t.Run(fault, func(t *testing.T) {
			f := setup(t)
			if _, err := inspect(f); err != nil {
				t.Fatal("positive control", err)
			}
			s := &f.store.current.Stored
			switch fault {
			case "signature":
				var frame map[string]any
				if json.Unmarshal(s.Signed.Envelope, &frame) != nil {
					t.Fatal("fixture envelope")
				}
				signature := frame["signatures"].([]any)[0].(map[string]any)
				data, err := base64.StdEncoding.DecodeString(signature["sig"].(string))
				if err != nil {
					t.Fatal(err)
				}
				data[0] ^= 1
				signature["sig"] = base64.StdEncoding.EncodeToString(data)
				s.Signed.Envelope, _ = json.Marshal(frame)
				s.Signed.SignatureDigest = observationcrypto.Digest(data)
			case "body":
				f.store.current.ResponseBody = []byte(strings.Replace(object, `"status":{}`, `"status":{"observedGeneration":99}`, 1))
			case "signed-metadata":
				f.message.Snapshot.UID = "false-uid"
				f.seal(t)
			case "template":
				f.expected.Template = []byte(strings.Replace(template, "\"replicas\":0", "\"replicas\":1", 1))
			case "effect-scope":
				f.expected.TargetDigest = "foreign"
			case "attempt":
				f.expected.AttemptID = "foreign"
			case "resource":
				f.expected.ResourceID = "foreign"
			case "request":
				f.store.current.RequestID = "foreign"
			case "round":
				f.store.current.Round = 0
			case "receipt":
				s.Context.DatabaseNow = s.Receipt.ReceivedAt.Add(61 * time.Second)
			case "expired-challenge":
				s.Context.DatabaseNow = s.Context.Challenge.ExpiresAt
			case "revoked":
				s.Context.KeyStatus = "revoked"
			case "no-answer":
				f.store.err = errors.New("latest round unanswered")
			case "missing-body":
				f.store.current.ResponseBody = nil
			case "duplicate-image":
				f.response(t, []byte(strings.Replace(object, "\"imagePullPolicy\":", "\"image\":\"foreign\",\"imagePullPolicy\":", 1)), 200)
			case "case-alias":
				f.response(t, []byte(strings.Replace(object, "\"imagePullPolicy\":", "\"IMAGE\":\"foreign\",\"imagePullPolicy\":", 1)), 200)
			case "unicode":
				f.response(t, []byte(strings.Replace(object, "\"status\":{}", "\"status\":{\"message\":\"\\ud800\"}", 1)), 200)
			}
			if r, err := inspect(f); err == nil || r.Profile != "" {
				t.Fatalf("foreign/stale/ambiguous evidence accepted: %s %+v %v", fault, r, err)
			}
		})
	}
}
