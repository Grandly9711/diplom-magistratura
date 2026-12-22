// Package podobservation_test composes real Ed25519/DSSE, qualification and
// closed Pod projection with explicit memory stores. SQL/TLS/Kubernetes claims
// belong only to the separate live runner; these fixtures prove no live property.
package podobservation_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/base64"
	"encoding/json"
	"os"
	"slices"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorpolicy"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/platformcrypto"
	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	"pipeline-tool/internal/aprime/plan"
)

// clock fixes the assessment time seen by the Pod protocol fixture so tests can vary
// signed evidence and time independently.
type clock struct{ now time.Time }

func (c *clock) Now(context.Context) (time.Time, error) { return c.now, nil }

// authority supplies the test policy head and qualification envelope and records
// authority reads. Its refusal flag and hook let separate checks observe loss or change
// of authority.
type authority struct {
	clock    *clock
	head     pod.Head
	envelope []byte
	expected q.Expected
	anchor   q.Anchor
	denied   bool
	calls    int
	hook     func(int)
}

func (a *authority) Current(ctx context.Context) (pod.Authority, error) {
	a.calls++
	if a.hook != nil {
		a.hook(a.calls)
	}
	if a.denied {
		return pod.Authority{}, pod.ErrProof
	}
	s, err := q.New(platformcrypto.Verifier{}, a.clock)
	if err != nil {
		return pod.Authority{}, err
	}
	v, err := s.Verify(ctx, a.envelope, a.expected, a.anchor)
	if err != nil {
		return pod.Authority{}, err
	}
	return pod.Authority{Head: a.head, Qualification: v, Reference: executorpolicy.QualificationRef(v.Binding())}, nil
}

// store models the Pod witness store's claim, charged reads, submission and inspection
// ports. Saved messages, counters, failures and hooks let the test distinguish a claimed
// request from a confirmed evidence receipt.
type store struct {
	info           pod.Context
	signed         pod.Signed
	receipt        pod.Receipt
	reads, submits int
	hook           func(string, int)
	fail           string
}

func (s *store) Claim(context.Context, string) (pod.Context, error) {
	if s.info.RequestState != "issued" || s.fail == "claim" {
		return pod.Context{}, pod.ErrProof
	}
	s.info.RequestState = "collecting"
	return s.info, nil
}
func (s *store) Step(_ context.Context, _ string, n int64) (pod.Context, error) {
	if s.info.RequestState != "collecting" || n != s.info.ContactCount+1 {
		return pod.Context{}, pod.ErrProof
	}
	s.info.ContactCount++
	if s.hook != nil {
		s.hook("step", int(n))
	}
	if s.fail == "charge" {
		return pod.Context{}, pod.ErrProof
	}
	return s.info, nil
}
func (s *store) Load(context.Context, string) (pod.Context, error) {
	if s.hook != nil {
		s.hook("load", 0)
	}
	return s.info, nil
}
func (s *store) Submit(_ context.Context, _ string, signed pod.Signed) (pod.Receipt, error) {
	if s.info.RequestState != "collecting" || s.info.ContactCount != 8 {
		return pod.Receipt{}, pod.ErrProof
	}
	s.signed = signed
	s.info.RequestState = "answered"
	s.submits++
	s.receipt = pod.Receipt{VerificationID: "99999999-1111-1111-1111-111111111111", ReceivedAt: s.info.DatabaseNow}
	if s.fail == "submit" {
		return pod.Receipt{}, pod.ErrProof
	}
	return s.receipt, nil
}
func (s *store) Current(context.Context, string) (pod.Stored, error) {
	s.reads++
	if s.hook != nil {
		s.hook("current", s.reads)
	}
	if s.info.RequestState != "answered" {
		return pod.Stored{}, pod.ErrProof
	}
	return pod.Stored{Context: s.info, Signed: pod.Signed{Payload: slices.Clone(s.signed.Payload), Envelope: slices.Clone(s.signed.Envelope), PayloadDigest: s.signed.PayloadDigest}, Receipt: s.receipt}, nil
}

// reader supplies a prepared Pod evidence bundle while tracking contacts and optionally
// failing a selected step. The protocol can exercise read-budget charging and partial
// acquisition without a live cluster.
type reader struct {
	bundle   pod.Bundle
	contacts int
	failAt   int
}

func (r *reader) Read(ctx context.Context, _ pod.Challenge, charge func(context.Context, int64) error) (pod.Bundle, error) {
	for i := 1; i <= 8; i++ {
		if charge(ctx, int64(i)) != nil {
			return pod.Bundle{}, pod.ErrProof
		}
		r.contacts++
		if r.failAt == i {
			return pod.Bundle{}, pod.ErrProof
		}
	}
	return r.bundle, nil
}

// fixture binds the Pod observation service to its witness key, scope, expected target,
// policy authority, reader and store. Helpers produce signed inputs and drive collection
// or inspection through the public service.
type fixture struct {
	service     *pod.Service
	store       *store
	authority   *authority
	reader      *reader
	expected    pod.Expected
	scope       obs.Scope
	trust       obs.Trust
	key         ed25519.PrivateKey
	clock       *clock
	profile     plan.TransportProfile
	trustBundle []byte
}

// witnessFixtureRoot is a synthetic test-only signing key for the public trust bundle.
func witnessFixtureRoot() ed25519.PrivateKey {
	return ed25519.NewKeyFromSeed(slices.Repeat([]byte{73}, 32))
}

// torWorkloadFixtureDigest pins a synthetic workload origin separately from
// the Tor trust-state feed.
func torWorkloadFixtureDigest() string {
	return observationcrypto.Digest([]byte("aprime/tor-exit-route/v1\nhttps://api.fixture.test\n127.0.0.1:9050"))
}

// podFixtureInput sets the transport and issuance time for all signatures in a fixture.
// A zero value selects the historical direct profile used by the protocol tests.
type podFixtureInput struct {
	profile plan.TransportProfile
	at      time.Time
}

func setup(t *testing.T, inputs ...podFixtureInput) *fixture {
	t.Helper()
	var data struct {
		Work      match.Expected
		Scope     obs.Scope
		Platform  q.Spec
		Head      pod.Head
		NodeName  string
		Responses pod.Bundle
	}
	b, err := os.ReadFile("testdata/bundle.json")
	if err != nil || json.Unmarshal(b, &data) != nil {
		t.Fatal("public fixture", err)
	}
	var input podFixtureInput
	if len(inputs) != 0 {
		input = inputs[0]
	}
	profile := input.profile
	if profile == "" {
		profile = plan.DirectMTLS
	}
	if input.at.IsZero() {
		input.at = time.Date(2026, 11, 9, 21, 0, 0, 0, time.UTC)
	}
	switch profile {
	case plan.I2PDestinationTLS:
		data.Scope.EndpointDigest = i2pFixtureRoute(data.Scope.LeafSPKIDigest, 1)
	case plan.TorExitTLS:
		data.Scope.EndpointDigest = torWorkloadFixtureDigest()
	}
	if profile == plan.I2PDestinationTLS || profile == plan.TorExitTLS {
		data.Platform.Target.EndpointDigest = data.Scope.EndpointDigest
	}
	ctx := context.Background()
	c := &clock{input.at.UTC()}
	pub, key, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	platformPub, platformKey, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	h := observationcrypto.Digest
	kid := "33333333-1111-1111-1111-111111111111"
	trust := obs.Trust{KeyID: kid, Purpose: "observation_witness", KeyDigest: h(pub), PublicKey: pub, Epoch: 1, NotBefore: c.now.Add(-time.Hour), NotAfter: c.now.Add(time.Hour)}
	trustDoc := observationcrypto.TrustDocument{Version: "aprime-witness-trust/v1", KeyID: trust.KeyID, Purpose: trust.Purpose,
		PublicKey: base64.StdEncoding.EncodeToString(trust.PublicKey), Epoch: trust.Epoch, NotBefore: trust.NotBefore, NotAfter: trust.NotAfter}
	trustPayload, err := json.Marshal(trustDoc)
	if err != nil {
		t.Fatal(err)
	}
	bundle, err := dsse.Sign(ctx, observationcrypto.TrustPayloadType, trustPayload, "hint", witnessFixtureRoot())
	if err != nil {
		t.Fatal(err)
	}
	trust.BundleDigest = h(bundle)
	doc := q.Document{Version: q.Version, QualificationID: "unit-pod-platform", ControlDomainID: "domain-a", AuthorityKeyID: "platform-key", Principal: "platform-issuer", TrustEpoch: 1, Revision: 1, IssuedAt: c.now.Add(-time.Second), ExpiresAt: c.now.Add(90 * time.Second), Active: true, Spec: data.Platform}
	payload, _ := json.Marshal(doc)
	envelope, err := dsse.Sign(ctx, q.PayloadType, payload, "hint", platformKey)
	if err != nil {
		t.Fatal(err)
	}
	binding := q.Binding{QualificationID: doc.QualificationID, Revision: 1, PayloadDigest: h(payload)}
	a := &authority{clock: c, head: data.Head, envelope: envelope, expected: q.Expected{ControlDomainID: "domain-a", Binding: binding, Spec: data.Platform, SeparateKeys: q.SeparateKeys{Release: h([]byte("release")), Artifact: h([]byte("artifact")), ExecutorPolicy: h([]byte("policy")), Witness: trust.KeyDigest, Outcome: h([]byte("outcome"))}}, anchor: q.Anchor{ControlDomainID: "domain-a", KeyID: doc.AuthorityKeyID, Principal: doc.Principal, Purpose: "platform_qualification", Status: "active", TrustEpoch: 1, PublicKeyDigest: h(platformPub), PublicKey: platformPub, NotBefore: c.now.Add(-time.Hour), NotAfter: c.now.Add(time.Hour)}}
	if _, err = a.Current(ctx); err != nil {
		t.Fatal("actual platform signature", err)
	}
	e := pod.Expected{Work: data.Work, NodeName: data.NodeName, Head: data.Head, Qualification: binding}
	identity := obs.Challenge{Version: pod.Version, StoreID: e.Work.StoreID, ClusterID: data.Scope.ClusterID, RequestID: "44444444-1111-1111-1111-111111111111", OperationID: e.Work.OperationID, EffectID: e.Work.EffectID, AttemptID: e.Work.AttemptID, ResourceID: e.Work.ResourceID, APIGroup: "apps", APIResource: "deployments", Namespace: data.Scope.Namespace, Name: data.Scope.Deployment, Container: data.Scope.Container, EndpointDigest: data.Scope.EndpointDigest, LeafSPKIDigest: data.Scope.LeafSPKIDigest, TargetDigest: e.Work.TargetDigest, ExpectedUID: e.Work.ExpectedUID, Nonce: strings.Repeat("1", 64), ExecutorEpoch: 1, TrustEpoch: 1, IssuedAt: c.now.Add(-time.Second), ExpiresAt: c.now.Add(time.Minute - time.Second)}
	s := &store{info: pod.Context{Challenge: pod.Challenge{Identity: identity, TemplateDigest: e.Work.TemplateDigest}, DatabaseNow: c.now, RequestState: "issued", BundleDigest: trust.BundleDigest, KeyID: kid, KeyDigest: trust.KeyDigest, KeyStatus: "active", CurrentTrustEpoch: 1, MaxAgeMilliseconds: 60000, QualificationRef: executorpolicy.QualificationRef(binding)}}
	r := &reader{bundle: data.Responses}
	signer, err := observationcrypto.NewPodSigner(kid, key)
	if err != nil {
		t.Fatal(err)
	}
	var service *pod.Service
	if profile == plan.I2PDestinationTLS || profile == plan.TorExitTLS {
		pin := pod.ObserveSession{ID: "55555555-1111-1111-1111-111111111111",
			Digest: h([]byte("overlay Observe grant")), CredentialDigest: h([]byte("overlay Observe certificate"))}
		s.info.ObserveSession = pin
		service, err = pod.NewPinnedCollector(s, a, observationcrypto.PodVerifier{}, observationprojection.PodCodec{}, r, signer, data.Scope, trust, pin)
	} else {
		service, err = pod.New(s, a, observationcrypto.PodVerifier{}, observationprojection.PodCodec{}, r, signer, data.Scope, trust)
	}
	if err != nil {
		t.Fatal(err)
	}
	return &fixture{service: service, store: s, authority: a, reader: r, expected: e, scope: data.Scope,
		trust: trust, key: key, clock: c, profile: profile, trustBundle: bundle}
}
func (f *fixture) collect(t *testing.T) {
	t.Helper()
	receipt, err := f.service.Collect(context.Background(), f.expected, f.store.info.Challenge.Identity.RequestID)
	if err != nil || receipt.VerificationID == "" || f.store.submits != 1 || f.reader.contacts != 8 || f.store.info.ContactCount != 8 {
		t.Fatalf("real-crypto Pod collection positive: %+v %v contacts=%d", receipt, err, f.reader.contacts)
	}
}
func (f *fixture) inspect() (pod.Result, error) {
	return f.service.Inspect(context.Background(), f.expected)
}
func (f *fixture) message(t *testing.T) pod.Message {
	t.Helper()
	m, err := (observationcrypto.PodVerifier{}).Verify(context.Background(), f.store.signed, f.trust)
	if err != nil {
		t.Fatal(err)
	}
	return m
}
func (f *fixture) sign(t *testing.T, m pod.Message) {
	t.Helper()
	s, err := observationcrypto.NewPodSigner(f.trust.KeyID, f.key)
	if err != nil {
		t.Fatal(err)
	}
	f.store.signed, err = s.Sign(context.Background(), m)
	if err != nil {
		t.Fatal(err)
	}
}

func TestPodSignedBundleAndOneUseContacts(t *testing.T) {
	f := setup(t)
	f.collect(t)
	r, err := f.inspect()
	if err != nil || r.Profile != pod.Profile || r.DesiredState != "fields_match" || r.EffectHistory != "unknown" || r.DeploymentUID == "" || r.ReplicaSetUID == "" || r.PodUID == "" || r.ImageID != f.authority.expected.Spec.Target.Image {
		t.Fatalf("signed Pod inspection positive: %+v %v", r, err)
	}
	if _, err = f.service.Collect(context.Background(), f.expected, f.store.info.Challenge.Identity.RequestID); err == nil || f.reader.contacts != 8 || f.store.submits != 1 {
		t.Fatal("Pod nonce resumed/replayed")
	}
	if bytes.Contains(f.store.signed.Payload, []byte("succeeded")) || bytes.Contains(f.store.signed.Payload, []byte("fields_match")) {
		t.Fatal("Witness signed a desired/terminal verdict instead of facts")
	}
}

func TestPodTypedListItemsOmitOnlyTheTypePair(t *testing.T) {
	f := setup(t)
	for _, body := range []*[]byte{&f.reader.bundle.ReplicaSets, &f.reader.bundle.Pods} {
		*body = editBody(t, *body, func(v map[string]any) {
			for _, item := range v["items"].([]any) {
				m := item.(map[string]any)
				delete(m, "kind")
				delete(m, "apiVersion")
			}
		})
	}
	f.collect(t)
	if r, err := f.inspect(); err != nil || r.DesiredState != "fields_match" {
		t.Fatal("actual typed-list omission rejected", r, err)
	}
	for _, fault := range []string{"partial", "foreign", "null"} {
		t.Run(fault, func(t *testing.T) {
			m := f.message(t)
			m.Responses.Pods = editBody(t, m.Responses.Pods, func(v map[string]any) {
				item := v["items"].([]any)[0].(map[string]any)
				switch fault {
				case "partial":
					item["kind"] = "Pod"
				case "foreign":
					item["kind"] = "Secret"
					item["apiVersion"] = "v1"
				case "null":
					item["kind"] = nil
					item["apiVersion"] = nil
				}
			})
			f.sign(t, m)
			if r, err := f.inspect(); err == nil || r != (pod.Result{}) {
				t.Fatal("explicit foreign/incomplete list type accepted", r, err)
			}
		})
	}
}

func TestPodConservativeReadAndCommitFailures(t *testing.T) {
	for _, fault := range []string{"claim", "charge", "read", "submit", "revoke-mid-read", "head-mid-read"} {
		t.Run(fault, func(t *testing.T) {
			f := setup(t)
			switch fault {
			case "claim", "charge", "submit":
				f.store.fail = fault
			case "read":
				f.reader.failAt = 4
			case "revoke-mid-read":
				f.store.hook = func(phase string, n int) {
					if phase == "step" && n == 4 {
						f.store.info.KeyStatus = "revoked"
					}
				}
			case "head-mid-read":
				f.store.hook = func(phase string, n int) {
					if phase == "step" && n == 4 {
						f.authority.denied = true
					}
				}
			}
			r, err := f.service.Collect(context.Background(), f.expected, f.store.info.Challenge.Identity.RequestID)
			if err == nil || r != (pod.Receipt{}) {
				t.Fatal("uncertain Pod work yielded receipt", r, err)
			}
			contacts := f.reader.contacts
			if _, err = f.service.Collect(context.Background(), f.expected, f.store.info.Challenge.Identity.RequestID); err == nil || f.reader.contacts != contacts {
				t.Fatal("failed Pod work resumed")
			}
			if fault == "charge" && (f.store.info.ContactCount != 1 || contacts != 0) {
				t.Fatal("unconfirmed charge permitted HTTP")
			}
			if fault == "submit" && f.store.submits != 1 {
				t.Fatal("lost submit fixture did not persist")
			}
		})
	}
}

func TestPodCurrentAuthorityAndSignature(t *testing.T) {
	for _, fault := range []string{"signature", "wrong-key", "head", "qualification", "epoch", "revoked", "expired", "pending", "receipt", "foreign-attempt", "newer-during-inspect", "head-during-inspect", "clock-during-inspect"} {
		t.Run(fault, func(t *testing.T) {
			f := setup(t)
			f.collect(t)
			if _, err := f.inspect(); err != nil {
				t.Fatal("positive before fault", err)
			}
			f.store.reads = 0
			switch fault {
			case "signature":
				var frame map[string]any
				_ = json.Unmarshal(f.store.signed.Envelope, &frame)
				signature := frame["signatures"].([]any)[0].(map[string]any)
				b, _ := base64.StdEncoding.DecodeString(signature["sig"].(string))
				b[0] ^= 1
				signature["sig"] = base64.StdEncoding.EncodeToString(b)
				f.store.signed.Envelope, _ = json.Marshal(frame)
			case "wrong-key":
				m := f.message(t)
				_, key, _ := ed25519.GenerateKey(rand.Reader)
				s, _ := observationcrypto.NewPodSigner(f.trust.KeyID, key)
				f.store.signed, _ = s.Sign(context.Background(), m)
			case "head":
				f.authority.head.Revision++
			case "qualification":
				f.authority.envelope = []byte(`{}`)
			case "epoch":
				f.store.info.CurrentTrustEpoch++
			case "revoked":
				f.store.info.KeyStatus = "revoked"
			case "expired":
				f.clock.now = f.store.info.Challenge.Identity.ExpiresAt
			case "pending":
				f.store.info.RequestState = "issued"
			case "receipt":
				f.store.receipt.ReceivedAt = f.clock.now.Add(time.Second)
			case "foreign-attempt":
				f.expected.Work.AttemptID = "ffffffff-1111-1111-1111-111111111111"
			case "newer-during-inspect":
				f.store.hook = func(phase string, n int) {
					if phase == "current" && n == 2 {
						f.store.info.Challenge.Identity.RequestID = "ffffffff-1111-1111-1111-111111111111"
					}
				}
			case "head-during-inspect":
				f.store.hook = func(phase string, n int) {
					if phase == "current" && n == 2 {
						f.authority.head.Revision++
					}
				}
			case "clock-during-inspect":
				f.store.hook = func(phase string, n int) {
					if phase == "current" && n == 2 {
						f.clock.now = f.store.info.Challenge.Identity.ExpiresAt
					}
				}
			}
			if r, err := f.inspect(); err == nil || r != (pod.Result{}) {
				t.Fatalf("untrusted Pod proof accepted: %+v %v", r, err)
			}
		})
	}
}

func editBody(t *testing.T, body []byte, edit func(map[string]any)) []byte {
	t.Helper()
	var v map[string]any
	if json.Unmarshal(body, &v) != nil {
		t.Fatal("fixture body")
	}
	edit(v)
	out, _ := json.Marshal(v)
	return out
}
func editPod(t *testing.T, b *pod.Bundle, edit func(map[string]any)) {
	t.Helper()
	b.Pod = editBody(t, b.Pod, edit)
	b.Pods = editBody(t, b.Pods, func(v map[string]any) { var p any; _ = json.Unmarshal(b.Pod, &p); v["items"] = []any{p} })
}

func TestPodCorrectSignatureDoesNotWaiveProtectedFields(t *testing.T) {
	for _, fault := range []string{"token", "serviceaccount", "privileged", "capability", "pod-user", "image-id", "node", "toleration", "unready", "unknown-default", "namespace-uid", "sa-uid"} {
		t.Run(fault, func(t *testing.T) {
			f := setup(t)
			f.collect(t)
			m := f.message(t)
			if fault == "namespace-uid" {
				m.Responses.Namespace = editBody(t, m.Responses.Namespace, func(v map[string]any) { v["metadata"].(map[string]any)["uid"] = "foreign" })
			} else if fault == "sa-uid" {
				m.Responses.ServiceAccount = editBody(t, m.Responses.ServiceAccount, func(v map[string]any) { v["metadata"].(map[string]any)["uid"] = "foreign" })
			} else {
				editPod(t, &m.Responses, func(v map[string]any) {
					spec := v["spec"].(map[string]any)
					c := spec["containers"].([]any)[0].(map[string]any)
					sc := c["securityContext"].(map[string]any)
					status := v["status"].(map[string]any)
					cs := status["containerStatuses"].([]any)[0].(map[string]any)
					switch fault {
					case "token":
						spec["automountServiceAccountToken"] = true
					case "serviceaccount":
						spec["serviceAccountName"] = "foreign"
					case "privileged":
						sc["privileged"] = true
					case "capability":
						sc["capabilities"].(map[string]any)["add"] = []any{"NET_ADMIN"}
					case "pod-user":
						cs["user"].(map[string]any)["linux"].(map[string]any)["uid"] = 0
					case "image-id":
						cs["imageID"] = "registry.invalid/foreign@sha256:" + strings.Repeat("f", 64)
					case "node":
						spec["nodeName"] = "foreign-node"
					case "toleration":
						spec["tolerations"].([]any)[0].(map[string]any)["tolerationSeconds"] = 3600
					case "unready":
						cs["ready"] = false
					case "unknown-default":
						spec["futurePrivilege"] = nil
					}
				})
			}
			f.sign(t, m)
			r, err := f.inspect()
			if err != nil || r.DesiredState != "differs" || r.EffectHistory != "unknown" {
				t.Fatalf("unsafe signed Pod fields accepted: %+v %v", r, err)
			}
		})
	}
}

func TestPodUIDGraphAndReadWindowRefuse(t *testing.T) {
	for _, fault := range []string{"foreign-pod-owner", "foreign-rs-owner", "pod-rv", "root-rv", "extra-pod", "extra-rs", "pagination", "duplicate-body", "unknown-frame", "legacy-frame", "head-commitment"} {
		t.Run(fault, func(t *testing.T) {
			f := setup(t)
			f.collect(t)
			m := f.message(t)
			switch fault {
			case "foreign-pod-owner":
				editPod(t, &m.Responses, func(v map[string]any) {
					v["metadata"].(map[string]any)["ownerReferences"].([]any)[0].(map[string]any)["uid"] = "foreign"
				})
			case "foreign-rs-owner":
				m.Responses.ReplicaSets = editBody(t, m.Responses.ReplicaSets, func(v map[string]any) {
					v["items"].([]any)[0].(map[string]any)["metadata"].(map[string]any)["ownerReferences"].([]any)[0].(map[string]any)["uid"] = "foreign"
				})
			case "pod-rv":
				m.Responses.Pod = editBody(t, m.Responses.Pod, func(v map[string]any) { v["metadata"].(map[string]any)["resourceVersion"] = "new-rv" })
			case "root-rv":
				m.Responses.DeploymentAfter = editBody(t, m.Responses.DeploymentAfter, func(v map[string]any) { v["metadata"].(map[string]any)["resourceVersion"] = "new-rv" })
			case "extra-pod":
				m.Responses.Pods = editBody(t, m.Responses.Pods, func(v map[string]any) { v["items"] = append(v["items"].([]any), v["items"].([]any)[0]) })
			case "extra-rs":
				m.Responses.ReplicaSets = editBody(t, m.Responses.ReplicaSets, func(v map[string]any) { v["items"] = append(v["items"].([]any), v["items"].([]any)[0]) })
			case "pagination":
				m.Responses.Pods = editBody(t, m.Responses.Pods, func(v map[string]any) { v["metadata"].(map[string]any)["continue"] = "next-page" })
			case "duplicate-body":
				m.Responses.Pod = bytes.Replace(m.Responses.Pod, []byte(`"apiVersion":"v1"`), []byte(`"apiVersion":"v1","apiVersion":"v1"`), 1)
			case "legacy-frame":
				m.Version = obs.Version
			case "head-commitment":
				m.Head.Revision++
			}
			if fault == "unknown-frame" || fault == "legacy-frame" {
				payload, _ := json.Marshal(m)
				if fault == "unknown-frame" {
					payload = append([]byte(`{"unknown":1,`), payload[1:]...)
				}
				envelope, err := dsse.Sign(context.Background(), pod.PayloadType, payload, f.trust.KeyID, f.key)
				if err != nil {
					t.Fatal(err)
				}
				f.store.signed = pod.Signed{Payload: payload, Envelope: envelope, PayloadDigest: observationcrypto.Digest(payload)}
			} else {
				f.sign(t, m)
			}
			if r, err := f.inspect(); err == nil || r != (pod.Result{}) {
				t.Fatalf("foreign/ambiguous signed Pod graph accepted: %+v %v", r, err)
			}
		})
	}
}

// The live gateway's unsigned pin must equal the independently retained
// session before any GET, including after a successful ordinal charge.
func TestPodPinnedObserveSessionAtEveryContact(t *testing.T) {
	pin := pod.ObserveSession{ID: "55555555-1111-1111-1111-111111111111",
		Digest:           observationcrypto.Digest([]byte("issued Observe session")),
		CredentialDigest: observationcrypto.Digest([]byte("Observe credential"))}
	for _, name := range []string{"exact", "direct with pinned round", "missing", "foreign ID", "foreign digest", "foreign credential", "changed after charge", "changed before submit"} {
		t.Run(name, func(t *testing.T) {
			f := setup(t)
			f.store.info.ObserveSession = pin
			signer, err := observationcrypto.NewPodSigner(f.trust.KeyID, f.key)
			if err != nil {
				t.Fatal(err)
			}
			wantContacts := 0
			if name != "direct with pinned round" {
				f.service, err = pod.NewPinnedCollector(f.store, f.authority, observationcrypto.PodVerifier{}, observationprojection.PodCodec{}, f.reader, signer, f.scope, f.trust, pin)
				if err != nil {
					t.Fatal(err)
				}
			}
			switch name {
			case "exact":
				f.collect(t)
				return
			case "missing":
				f.store.info.ObserveSession = pod.ObserveSession{}
			case "foreign ID":
				f.store.info.ObserveSession.ID = "66666666-1111-1111-1111-111111111111"
			case "foreign digest":
				f.store.info.ObserveSession.Digest = observationcrypto.Digest([]byte("other session"))
			case "foreign credential":
				f.store.info.ObserveSession.CredentialDigest = observationcrypto.Digest([]byte("other credential"))
			case "changed after charge":
				wantContacts = 1
				f.store.hook = func(stage string, ordinal int) {
					if stage == "step" && ordinal == 2 {
						f.store.info.ObserveSession = pod.ObserveSession{}
					}
				}
			case "changed before submit":
				wantContacts = 8
				loads := 0
				f.store.hook = func(stage string, _ int) {
					if stage == "load" {
						loads++
						if loads == 2 {
							f.store.info.ObserveSession = pod.ObserveSession{}
						}
					}
				}
			}
			receipt, err := f.service.Collect(context.Background(), f.expected, f.store.info.Challenge.Identity.RequestID)
			if err == nil || receipt.VerificationID != "" || f.reader.contacts != wantContacts || f.store.submits != 0 {
				t.Fatalf("foreign session: receipt=%+v err=%v contacts=%d submits=%d", receipt, err, f.reader.contacts, f.store.submits)
			}
		})
	}
}
