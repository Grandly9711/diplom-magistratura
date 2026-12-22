package executor_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorpolicy"
	file "pipeline-tool/internal/aprime/adapters/executorpolicyfile"
	"pipeline-tool/internal/aprime/adapters/kubemutate"
	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/application/executor"
	q "pipeline-tool/internal/aprime/application/platformqualification"
)

// memoryHead is a unit authority fixture, not an independent database. Real
// SQL/mTLS/primary and LOGIN/OID properties are separate owned Docker tests.
type memoryHead struct {
	mu      sync.Mutex
	value   file.CurrentHead
	reads   int
	failure error
	onRead  func(int, *file.CurrentHead)
}

func (h *memoryHead) Current(ctx context.Context) (file.CurrentHead, error) {
	h.mu.Lock()
	defer h.mu.Unlock()
	h.reads++
	if h.onRead != nil {
		h.onRead(h.reads, &h.value)
	}
	if ctx.Err() != nil {
		return file.CurrentHead{}, ctx.Err()
	}
	return h.value, h.failure
}
func (h *memoryHead) change(fn func(*file.CurrentHead)) {
	h.mu.Lock()
	defer h.mu.Unlock()
	fn(&h.value)
}

// qualifiedCase assembles one executor capsule with its policy head, platform
// qualification, expected command, retained files and test signing keys. Its helpers save
// and reopen those inputs to exercise the same boundary across changes in authority.
type qualifiedCase struct {
	f                      *fixture
	e                      executor.Expected
	l                      *ledger
	head                   *memoryHead
	cfg                    file.V2Config
	doc                    file.DocumentV2
	qualification          q.Document
	policyKey, platformKey ed25519.PrivateKey
	capture                *kubesession.Captured
	source                 *file.SourceV2
}

func makeQualified(t *testing.T, f *fixture) *qualifiedCase {
	t.Helper()
	e, l, p, releaseKey, _ := command(t, f)
	body := runtimeV2Body(t)
	signProfileBody(t, &e, l, p, releaseKey, executor.TemplateBytesV2, body)
	cap, err := kubesession.Capture(f.server.URL, f.options, f.session)
	if err != nil {
		t.Fatal(err)
	}
	policyPub, policyKey, _ := ed25519.GenerateKey(rand.Reader)
	platformPub, platformKey, _ := ed25519.GenerateKey(rand.Reader)
	witness, _, _ := ed25519.GenerateKey(rand.Reader)
	outcome, _, _ := ed25519.GenerateKey(rand.Reader)
	hash := func(s string) string { return "sha256:" + strings.Repeat(s, 64) }
	spec := q.Spec{Profile: executor.TemplateBytesV2, SchemaDigest: executor.TemplateBytesV2SchemaDigest, PolicyVersion: "unit-reference-1",
		Target:   q.Target{ClusterIdentity: e.Command.Session.ClusterIdentity, EndpointDigest: e.Command.Session.EndpointDigest, CADigest: cap.Describe().CADigest, LeafSPKIDigest: e.Command.Session.LeafSPKIDigest, Namespace: "ns", NamespaceUID: "10000000-0000-0000-0000-000000000001", Deployment: "app", Container: "app", OwnerAnnotation: "example.invalid/owner", OwnerRef: "owner", ServiceAccount: "app-runtime", ServiceAccountUID: "20000000-0000-0000-0000-000000000001", Image: "registry.example.test/app@" + e.Command.Context.Expected.ArtifactDigest, ArtifactDigest: e.Command.Context.Expected.ArtifactDigest},
		Platform: q.Platform{KubernetesVersion: "loopback-fixture", RuntimeName: "fixture", RuntimeVersion: "1", CNIName: "fixture", CNIVersion: "1", PSALevel: "restricted", PSAVersion: "v1.37", DeploymentAdmissionDigest: hash("1"), PodAdmissionDigest: hash("2"), NetworkPolicyDigest: hash("3"), QuotaDigest: hash("4"), ServiceAccountPolicyDigest: hash("5"), RuntimePolicyDigest: hash("6"), EvidenceDigest: hash("7")}}
	root := q.Anchor{ControlDomainID: "domain", KeyID: "platform-root", Principal: "platform-issuer", Purpose: "platform_qualification", Status: "active", TrustEpoch: 1, PublicKey: platformPub, PublicKeyDigest: digest(platformPub), NotBefore: l.now.Add(-time.Hour), NotAfter: l.now.Add(time.Hour)}
	qualification := q.Document{Version: q.Version, QualificationID: "qualification", ControlDomainID: "domain", AuthorityKeyID: root.KeyID, Principal: root.Principal, TrustEpoch: 1, Revision: 1, IssuedAt: l.now.Add(-time.Second), ExpiresAt: l.now.Add(time.Minute), Active: true, Spec: spec}
	data, _ := json.Marshal(qualification)
	envelope, err := dsse.Sign(context.Background(), q.PayloadType, data, "not-authority", platformKey)
	if err != nil {
		t.Fatal(err)
	}
	binding := q.Binding{QualificationID: qualification.QualificationID, Revision: 1, PayloadDigest: digest(data)}
	p.policy.ProfileRef = executor.TemplateBytesV2
	p.policy.QualificationRef = executorpolicy.QualificationRef(binding)
	l.s.ProfileRef, l.s.QualificationRef = p.policy.ProfileRef, p.policy.QualificationRef
	doc := file.DocumentV2{Version: "aprime-executor-policy/v2", PolicyID: "policy", ControlDomainID: "domain", AuthorityKeyID: "policy-root", Principal: "policy-issuer", TrustEpoch: 1, Revision: 1, IssuedAt: l.now.Add(-time.Second), ExpiresAt: l.now.Add(45 * time.Second), Active: true, Command: e.Command, BodyDigest: digest(body), CADigest: cap.Describe().CADigest, ServerName: f.options.ServerName, Policy: file.KeyedPolicy{Value: p.policy, ReleasePublicKey: p.policy.Release.PublicKey, ArtifactPublicKey: p.policy.Artifact.Authority.PublicKey}, Qualification: binding, QualificationEnvelope: envelope, PlatformRoot: file.PlatformRootPin{KeyID: root.KeyID, PublicKeyDigest: root.PublicKeyDigest, TrustEpoch: 1}}
	cfg := file.V2Config{PolicyFile: filepath.Join(t.TempDir(), "capsule"), Anchor: file.AnchorV2{PolicyID: "policy", ControlDomainID: "domain", KeyID: "policy-root", Principal: "policy-issuer", Purpose: "executor_policy", Status: "active", TrustEpoch: 1, PublicKey: policyPub, NotBefore: l.now.Add(-time.Hour), NotAfter: l.now.Add(time.Hour)}, Head: file.HeadPin{ServiceID: "30000000-0000-0000-0000-000000000001", IncarnationID: "30000000-0000-0000-0000-000000000002", EnrollmentID: "30000000-0000-0000-0000-000000000003", PolicyID: "policy", MinimumRevision: 1}, PlatformAnchor: root, ExpectedPlatform: spec, WitnessKeyDigest: digest(witness), OutcomeKeyDigest: digest(outcome)}
	v := &qualifiedCase{f: f, e: e, l: l, head: &memoryHead{}, cfg: cfg, doc: doc, qualification: qualification, policyKey: policyKey, platformKey: platformKey, capture: cap}
	v.save(t)
	v.cfg.Head.MinimumDigest = v.head.value.Digest
	v.reopen(t)
	return v
}
func (v *qualifiedCase) save(t *testing.T) {
	t.Helper()
	data, err := json.Marshal(v.doc)
	if err != nil {
		t.Fatal(err)
	}
	envelope, err := dsse.Sign(context.Background(), file.PayloadTypeV2, data, "untrusted", v.policyKey)
	if err != nil {
		t.Fatal(err)
	}
	if os.WriteFile(v.cfg.PolicyFile, envelope, 0600) != nil {
		t.Fatal("write capsule")
	}
	p := v.cfg.Head
	v.head.change(func(h *file.CurrentHead) {
		*h = file.CurrentHead{ServiceID: p.ServiceID, IncarnationID: p.IncarnationID, EnrollmentID: p.EnrollmentID, PolicyID: p.PolicyID, Revision: v.doc.Revision, Digest: digest(data), Active: true}
	})
}
func (v *qualifiedCase) reopen(t *testing.T) {
	t.Helper()
	s, err := file.NewV2(v.cfg, v.e.Command, v.capture, v.l, v.head)
	if err != nil {
		t.Fatal(err)
	}
	v.source = s
}
func (v *qualifiedCase) service(t *testing.T) *executor.Service {
	t.Helper()
	checks, err := executorpolicy.NewQualified(v.source)
	if err != nil {
		t.Fatal(err)
	}
	transport, err := kubemutate.NewQualifiedCaptured(v.capture, v.source)
	if err != nil {
		t.Fatal(err)
	}
	s, err := executor.New(v.l, checks, transport)
	if err != nil {
		t.Fatal(err)
	}
	return s
}

func TestQualifiedCapsuleOneFrozenCreateAndNoReplay(t *testing.T) {
	bodies := make(chan []byte, 1)
	f := owned(t, func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "POST" || r.Header.Get("User-Agent") != "aprime-executor/v2" {
			t.Error("wrong qualified call")
		}
		got, _ := io.ReadAll(r.Body)
		bodies <- got
		w.WriteHeader(201)
	})
	v := makeQualified(t, f)
	s := v.service(t)
	result, err := s.Execute(context.Background(), v.e)
	var got []byte
	select {
	case got = <-bodies:
	default:
	}
	if err != nil || !result.UseCommitted || result.Response.StatusCode != 201 || f.hits.Load() != 1 || !bytes.Equal(got, v.e.Command.Context.Intent.Template) {
		t.Fatalf("qualified Create failed: %+v %v", result, err)
	}
	if _, err = s.Execute(context.Background(), v.e); err == nil || f.hits.Load() != 1 {
		t.Fatal("qualified command replay sent HTTP")
	}
}

func TestQualifiedTransportRequiresCurrentAuthorityBeforeTLS(t *testing.T) {
	f := owned(t, func(http.ResponseWriter, *http.Request) { t.Error("inactive current authority reached HTTP") })
	v := makeQualified(t, f)
	v.head.change(func(h *file.CurrentHead) { h.Active = false })
	transport, err := kubemutate.NewQualifiedCaptured(v.capture, v.source)
	if err != nil {
		t.Fatal(err)
	}
	s, err := executor.New(v.l, acceptingChecks{}, transport)
	if err != nil {
		t.Fatal(err)
	}
	result, err := s.Execute(context.Background(), v.e)
	if err == nil || !result.UseCommitted || v.l.consumed != 1 || f.handshakes.Load() != 0 || f.hits.Load() != 0 {
		t.Fatalf("unqualified transport entered TLS: %+v %v", result, err)
	}
}

func TestQualifiedTransportRequiresCurrentAuthorityAfterTLS(t *testing.T) {
	f := owned(t, func(http.ResponseWriter, *http.Request) { t.Error("revoked transport authority reached HTTP") })
	v := makeQualified(t, f)
	hook := func() { v.head.change(func(h *file.CurrentHead) { h.Revision++; h.Active = false }) }
	f.duringTLS.Store(&hook)
	transport, err := kubemutate.NewQualifiedCaptured(v.capture, v.source)
	if err != nil {
		t.Fatal(err)
	}
	s, err := executor.New(v.l, acceptingChecks{}, transport)
	if err != nil {
		t.Fatal(err)
	}
	result, err := s.Execute(context.Background(), v.e)
	if err == nil || !result.UseCommitted || v.l.consumed != 1 || f.handshakes.Load() != 1 || f.hits.Load() != 0 {
		t.Fatalf("post-TLS transport authority was bypassed: %+v %v", result, err)
	}
}

func TestQualifiedCurrentHeadRefusesBeforeConsume(t *testing.T) {
	for _, fault := range []string{"inactive", "old-file", "fork", "service", "incarnation", "enrollment", "unavailable", "changes-during-check"} {
		t.Run(fault, func(t *testing.T) {
			f := owned(t, func(http.ResponseWriter, *http.Request) { t.Error("current-head refusal sent HTTP") })
			v := makeQualified(t, f)
			switch fault {
			case "inactive":
				v.head.change(func(h *file.CurrentHead) { h.Active = false })
			case "old-file":
				v.head.change(func(h *file.CurrentHead) { h.Revision++; h.Digest = digest([]byte("new externally approved bytes")) })
			case "fork":
				v.head.change(func(h *file.CurrentHead) { h.Digest = digest([]byte("fork")) })
			case "service":
				v.head.change(func(h *file.CurrentHead) { h.ServiceID = "foreign" })
			case "incarnation":
				v.head.change(func(h *file.CurrentHead) { h.IncarnationID = "foreign" })
			case "enrollment":
				v.head.change(func(h *file.CurrentHead) { h.EnrollmentID = "foreign" })
			case "unavailable":
				v.head.failure = errors.New("unavailable")
			case "changes-during-check":
				v.head.onRead = func(n int, h *file.CurrentHead) {
					if n == 2 {
						h.Revision++
					}
				}
			}
			result, err := v.service(t).Execute(context.Background(), v.e)
			if err == nil || result.UseCommitted || v.l.consumed != 0 || f.handshakes.Load() != 0 || f.hits.Load() != 0 {
				t.Fatalf("unapproved head consumed or sent: %+v %v", result, err)
			}
		})
	}
}

func TestQualifiedRevocationAfterTLSAndRestoredFiles(t *testing.T) {
	f := owned(t, func(http.ResponseWriter, *http.Request) { t.Error("revoked qualified command sent HTTP") })
	v := makeQualified(t, f)
	old, err := os.ReadFile(v.cfg.PolicyFile)
	if err != nil {
		t.Fatal(err)
	}
	hook := func() {
		v.head.change(func(h *file.CurrentHead) { h.Revision++; h.Digest = digest([]byte("revocation")); h.Active = false })
	}
	f.duringTLS.Store(&hook)
	result, err := v.service(t).Execute(context.Background(), v.e)
	if err == nil || !result.UseCommitted || v.l.consumed != 1 || f.handshakes.Load() != 1 || f.hits.Load() != 0 {
		t.Fatalf("post-TLS head revocation was not enforced: %+v %v", result, err)
	}
	// Simulate a fresh process with restored local files/config and an unused
	// local ledger fixture; the independent current head must still refuse.
	if os.WriteFile(v.cfg.PolicyFile, old, 0600) != nil {
		t.Fatal("restore")
	}
	v.reopen(t)
	if _, _, err = v.source.CurrentQualified(context.Background(), v.e.Command); err == nil {
		t.Fatal("restored local capsule bypassed current head")
	}
}

func TestQualifiedBothSignaturesScopeAndCapturedSession(t *testing.T) {
	for _, fault := range []string{"policy-signature", "platform-signature", "platform-epoch", "capsule-version", "capsule-command", "body-digest", "CA", "server-name", "qualification-ref", "exact-image", "namespace-UID", "reused-policy-root"} {
		t.Run(fault, func(t *testing.T) {
			f := owned(t, func(http.ResponseWriter, *http.Request) { t.Error("invalid dual-root command sent HTTP") })
			v := makeQualified(t, f)
			v.doc.Revision++
			switch fault {
			case "platform-signature":
				v.doc.QualificationEnvelope = badSignature(t, v.doc.QualificationEnvelope)
			case "platform-epoch":
				v.doc.PlatformRoot.TrustEpoch++
			case "capsule-version":
				v.doc.Version = "aprime-executor-policy/v1"
			case "capsule-command":
				v.doc.Command.CommandRef = "foreign"
			case "body-digest":
				v.doc.BodyDigest = digest([]byte("foreign"))
			case "CA":
				v.doc.CADigest = digest([]byte("foreign"))
			case "server-name":
				v.doc.ServerName = "foreign"
			case "qualification-ref":
				v.doc.Policy.Value.QualificationRef = "matching-label-only"
			case "exact-image":
				v.cfg.ExpectedPlatform.Target.Image = "foreign.example.test/app@" + v.e.Command.Context.Expected.ArtifactDigest
			case "namespace-UID":
				v.cfg.ExpectedPlatform.Target.NamespaceUID = "ffffffff-ffff-ffff-ffff-ffffffffffff"
			case "reused-policy-root":
				v.cfg.PlatformAnchor.PublicKey = v.cfg.Anchor.PublicKey
				v.cfg.PlatformAnchor.PublicKeyDigest = digest(v.cfg.Anchor.PublicKey)
				v.platformKey = v.policyKey
				v.doc.PlatformRoot.PublicKeyDigest = v.cfg.PlatformAnchor.PublicKeyDigest
			}
			if fault == "exact-image" || fault == "reused-policy-root" {
				// Actual valid platform signature under the selected root and exact
				// new binding; only independent body/root relationships should fail.
				v.qualification.Spec = v.cfg.ExpectedPlatform
				data, _ := json.Marshal(v.qualification)
				envelope, err := dsse.Sign(context.Background(), q.PayloadType, data, "hint", v.platformKey)
				if err != nil {
					t.Fatal(err)
				}
				v.doc.QualificationEnvelope = envelope
				v.doc.Qualification.PayloadDigest = digest(data)
				v.doc.Policy.Value.QualificationRef = executorpolicy.QualificationRef(v.doc.Qualification)
				v.l.s.QualificationRef = v.doc.Policy.Value.QualificationRef
			}
			v.save(t)
			v.reopen(t)
			if fault == "policy-signature" {
				b, _ := os.ReadFile(v.cfg.PolicyFile)
				if os.WriteFile(v.cfg.PolicyFile, badSignature(t, b), 0600) != nil {
					t.Fatal("corrupt")
				}
			}
			result, err := v.service(t).Execute(context.Background(), v.e)
			if err == nil || result.UseCommitted || v.l.consumed != 0 || f.handshakes.Load() != 0 || f.hits.Load() != 0 {
				t.Fatalf("invalid dual-root context consumed or sent: %+v %v", result, err)
			}
		})
	}
}
