// Package executor_test composes real crypto/codecs/HTTP with a fake use ledger.
// It proves loopback mTLS wire behavior, never PostgreSQL, kind or production qualification.
package executor_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"io"
	"log"
	"math/big"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorpolicy"
	"pipeline-tool/internal/aprime/adapters/kubemutate"
	"pipeline-tool/internal/aprime/adapters/securetls"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/application/releaseauth"
	"pipeline-tool/internal/aprime/effect"
)

func digest(data []byte) string {
	h := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(h[:])
}

func badSignature(t *testing.T, envelope []byte) []byte {
	t.Helper()
	var frame map[string]any
	if json.Unmarshal(envelope, &frame) != nil {
		t.Fatal("bad signature fixture")
	}
	item := frame["signatures"].([]any)[0].(map[string]any)
	signature, err := base64.StdEncoding.DecodeString(item["sig"].(string))
	if err != nil || len(signature) != 64 {
		t.Fatal("bad signature fixture")
	}
	signature[0] ^= 1
	item["sig"] = base64.StdEncoding.EncodeToString(signature)
	data, _ := json.Marshal(frame)
	return data
}

// ledger models the executor's consume and recheck ports and supplies the test clock. It
// can return an uncertain commit or alter state after consumption so the suite can count
// what reached the transport.
type ledger struct {
	s         executor.Snapshot
	now       time.Time
	consumed  int
	commitErr error
	after     func()
}

func (l *ledger) Now(context.Context) (time.Time, error) { return l.now, nil }
func (l *ledger) Consume(ctx context.Context, e executor.Expected, check func(context.Context, executor.Snapshot, executor.Clock) error) error {
	if l.s.UseState != app.DispatchUnused {
		return executor.ErrConsumed
	}
	if err := check(ctx, l.s, l); err != nil {
		return err
	}
	if l.commitErr != nil {
		return l.commitErr
	}
	l.consumed++
	l.s.UseState = app.DispatchUseAuthorized
	l.s.InvocationID = e.InvocationID
	if l.after != nil {
		l.after()
	}
	return nil
}
func (l *ledger) Recheck(context.Context, executor.Expected) (executor.Snapshot, error) {
	return l.s, nil
}

// source supplies the test's current executor policy, tracks reads and can simulate
// revocation. This lets successive authorization checks observe a policy change.
type source struct {
	policy  executorpolicy.Policy
	revoked atomic.Bool
	calls   atomic.Int32
}

func (s *source) Current(context.Context, executor.Command) (executorpolicy.Policy, error) {
	s.calls.Add(1)
	if s.revoked.Load() {
		return executorpolicy.Policy{}, executorpolicy.ErrPolicy
	}
	return s.policy, nil
}

// fixture owns the local TLS server, runtime session and counters for HTTP requests and
// handshakes. A test hook can change state during TLS so the suite can distinguish a
// completed handshake from a dispatched request.
type fixture struct {
	server     *httptest.Server
	options    securetls.Options
	session    executor.Session
	hits       atomic.Int32
	handshakes atomic.Int32
	duringTLS  atomic.Pointer[func()]
}

func owned(t *testing.T, handler http.HandlerFunc) *fixture {
	t.Helper()
	now := time.Now()
	pub, key, _ := ed25519.GenerateKey(rand.Reader)
	ca := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: "PEP test root"}, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), IsCA: true, BasicConstraintsValid: true, KeyUsage: x509.KeyUsageCertSign}
	caDER, err := x509.CreateCertificate(rand.Reader, ca, ca, pub, key)
	if err != nil {
		t.Fatal(err)
	}
	ca, _ = x509.ParseCertificate(caDER)
	issue := func(serial int64, cn string, usage x509.ExtKeyUsage) ([]byte, ed25519.PrivateKey) {
		p, k, _ := ed25519.GenerateKey(rand.Reader)
		c := &x509.Certificate{SerialNumber: big.NewInt(serial), Subject: pkix.Name{CommonName: cn}, DNSNames: []string{cn}, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: []x509.ExtKeyUsage{usage}}
		der, e := x509.CreateCertificate(rand.Reader, c, ca, p, key)
		if e != nil {
			t.Fatal(e)
		}
		return der, k
	}
	serverDER, serverKey := issue(2, "api.fixture.test", x509.ExtKeyUsageServerAuth)
	clientDER, clientKey := issue(3, "executor", x509.ExtKeyUsageClientAuth)
	keyPEM := func(k ed25519.PrivateKey) []byte {
		der, e := x509.MarshalPKCS8PrivateKey(k)
		if e != nil {
			t.Fatal(e)
		}
		return pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: der})
	}
	certPEM := func(b []byte) []byte { return pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: b}) }
	dir := t.TempDir()
	write := func(name string, data []byte) string {
		p := filepath.Join(dir, name)
		if os.WriteFile(p, data, 0600) != nil {
			t.Fatal("fixture write")
		}
		return p
	}
	f := &fixture{options: securetls.Options{CAFile: write("ca.pem", certPEM(caDER)), CertificateFile: write("executor.pem", certPEM(clientDER)), KeyFile: write("executor.key", keyPEM(clientKey)), ServerName: "api.fixture.test"}}
	leaf, _ := x509.ParseCertificate(serverDER)
	f.options.LeafSPKIDigest = digest(leaf.RawSubjectPublicKeyInfo)
	roots := x509.NewCertPool()
	roots.AddCert(ca)
	pair, _ := tls.X509KeyPair(certPEM(serverDER), keyPEM(serverKey))
	f.server = httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { f.hits.Add(1); handler(w, r) }))
	f.server.Config.ErrorLog = log.New(io.Discard, "", 0)
	f.server.TLS = &tls.Config{MinVersion: tls.VersionTLS13, Certificates: []tls.Certificate{pair}, ClientCAs: roots, ClientAuth: tls.RequireAndVerifyClientCert, GetConfigForClient: func(*tls.ClientHelloInfo) (*tls.Config, error) {
		f.handshakes.Add(1)
		if hook := f.duringTLS.Load(); hook != nil {
			(*hook)()
		}
		return nil, nil
	}}
	f.server.StartTLS()
	t.Cleanup(f.server.Close)
	f.session = executor.Session{ID: "session", Digest: "session-digest", CredentialDigest: digest(clientDER), Capability: "mutate_owned", ClusterIdentity: "sha256:" + strings.Repeat("c", 64), EndpointDigest: digest([]byte(f.server.URL)), LeafSPKIDigest: f.options.LeafSPKIDigest, Profile: "direct_mtls"}
	return f
}

// command constructs only test authority: distinct real signing keys and exact
// signed lab-profile bytes. Qualification/claims/Guard are synthetic ledger data.
func command(t *testing.T, f *fixture) (executor.Expected, *ledger, *source, ed25519.PrivateKey, ed25519.PrivateKey) {
	t.Helper()
	now := time.Now().UTC()
	artifact := "sha256:" + strings.Repeat("a", 64)
	body := []byte(`{"apiVersion":"apps/v1","kind":"Deployment","metadata":{"name":"app","namespace":"ns","annotations":{"example.invalid/owner":"owner"}},"spec":{"replicas":1,"selector":{"matchLabels":{"app":"sample"}},"template":{"metadata":{"labels":{"app":"sample"}},"spec":{"containers":[{"name":"app","image":"registry.example.test/app@` + artifact + `"}]}}}}`)
	c := executor.Command{Key: app.AttemptKey{Store: app.StoreIdentity{UUID: "store", SchemaVersion: 1, CanonicalizationVersion: 1}, Scope: app.Scope{ControlDomainID: "domain", PlacementID: "placement", CoordinationID: "coord"}, WorkerID: "worker", Epoch: 1, Identity: effect.Identity{OperationID: "operation", EffectID: "effect", PlanID: "plan"}}, AttemptID: "attempt", CommandRef: "command", GuardRef: "guard", ReservationRef: "reservation", Generation: app.GateGeneration{Version: 1, AdmissionEpoch: 1}, RosterVersion: 1, ClusterGeneration: 1, PlanDigest: "plan-digest", ActionDigest: "action-digest", PreconditionDigest: "precondition-digest", Kind: "create", OwnerRef: "owner", OwnerAnnotation: "example.invalid/owner", Session: f.session}
	e := releaseauth.Expected{ControlDomainID: "domain", CanonicalizationVersion: executor.TemplateBytesV1, PredicateType: "https://example.invalid/release/v1", ArtifactDigest: artifact, SpecDigest: digest(body), ClusterIdentity: f.session.ClusterIdentity, Namespace: "ns", ResourceName: "release", DeploymentName: "app", Container: "app", ClientRequestID: "request", SourceRevision: strings.Repeat("a", 40), AuthorizationLocator: "locator", TransportProfile: "direct_mtls", AllowedConfigRepositories: []string{"https://git.example.test/config"}, TrustEpoch: 1}
	c.Context.Expected = e
	c.Context.Intent.Template = body
	c.Context.Intent.Principal = "release-bot"
	i := &c.Context.Intent
	i.ID = "intent"
	i.Revision = 1
	i.Stream = "stream"
	i.RequestKey = e.ClientRequestID
	i.Transport = e.TransportProfile
	i.Name = e.DeploymentName
	i.Container = e.Container
	i.SpecDigest = e.SpecDigest
	i.ArtifactDigest = e.ArtifactDigest
	i.AuthorizationID = "authorization"
	i.GuardPolicyDigest = "policy"
	makeAuthority := func(purpose, principal, id string) (releaseauth.Authority, ed25519.PrivateKey) {
		pub, key, _ := ed25519.GenerateKey(rand.Reader)
		return releaseauth.Authority{ControlDomainID: "domain", KeyID: id, Principal: principal, Purpose: purpose, Status: "active", TrustEpoch: 1, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), PublicKeyDigest: digest(pub), PublicKey: pub}, key
	}
	release, releaseKey := makeAuthority("release_authority", "release-bot", "release-key")
	art, artifactKey := makeAuthority("artifact", "artifact-issuer", "artifact-key")
	claims := releaseauth.Claims{ControlDomainID: "domain", CanonicalizationVersion: e.CanonicalizationVersion, Principal: release.Principal, ReleaseAuthorityKeyID: release.KeyID, AuthorizationLocator: e.AuthorizationLocator, SourceRevision: e.SourceRevision, IntentRevision: strings.Repeat("b", 40), ConfigRepository: e.AllowedConfigRepositories[0], SpecDigest: e.SpecDigest, ClusterIdentity: e.ClusterIdentity, Namespace: "ns", ResourceName: "release", DeploymentName: "app", Container: "app", ClientRequestID: "request", TransportProfile: "direct_mtls", NotAfter: now.Add(10 * time.Minute), Action: "deploy"}
	statement := func(predicateType string, predicate any) []byte {
		data, _ := json.Marshal(map[string]any{"_type": releaseauth.StatementType, "subject": []any{map[string]any{"digest": map[string]string{"sha256": strings.TrimPrefix(artifact, "sha256:")}}}, "predicateType": predicateType, "predicate": predicate})
		return data
	}
	payload := statement(e.PredicateType, claims)
	envelope, _ := dsse.Sign(context.Background(), releaseauth.PayloadType, payload, "untrusted-hint", releaseKey)
	artifactPayload := statement("https://example.invalid/artifact-permission/v1", map[string]any{"controlDomainID": "domain", "issuer": art.Principal, "authorityKeyID": art.KeyID, "policyVersion": "artifact-policy/v1", "trustEpoch": 1, "notAfter": now.Add(10 * time.Minute), "action": "deploy"})
	artifactEnvelope, _ := dsse.Sign(context.Background(), releaseauth.PayloadType, artifactPayload, "misleading-hint", artifactKey)
	policy := executorpolicy.Policy{Release: release, Artifact: executorpolicy.ArtifactGrant{Authority: art, Envelope: artifactEnvelope, PayloadDigest: digest(artifactPayload), PredicateType: "https://example.invalid/artifact-permission/v1", PolicyVersion: "artifact-policy/v1"}, Session: f.session, ProfileRef: "profile", QualificationRef: "synthetic-qualified-profile"}
	wanted := executor.Expected{Marker: app.DispatchMarkerRef{Gate: app.GateKey{Store: c.Key.Store, Cluster: "physical-cluster"}, MarkerID: "marker"}, InvocationID: "invocation", Command: c}
	l := &ledger{now: now, s: executor.Snapshot{Marker: wanted.Marker, Command: c, GateStage: app.GateOpen, GuardDecision: "allow", CurrentGeneration: c.Generation, CurrentRosterVersion: 1, CurrentClusterGeneration: 1, CurrentWorker: "worker", CurrentEpoch: 1, ProfileRef: policy.ProfileRef, QualificationRef: policy.QualificationRef, UseState: app.DispatchUnused, LeaseUntil: now.Add(time.Hour), GuardNotAfter: now.Add(time.Minute), SessionNotAfter: now.Add(time.Hour), Release: releaseauth.Material{Envelope: envelope, Payload: payload, PayloadDigest: digest(payload)}}}
	return wanted, l, &source{policy: policy}, releaseKey, artifactKey
}

func service(t *testing.T, f *fixture, l *ledger, source *source) *executor.Service {
	t.Helper()
	checks, _ := executorpolicy.New(source)
	transport, err := kubemutate.New(f.server.URL, f.options, f.session)
	if err != nil {
		t.Fatal(err)
	}
	s, err := executor.New(l, checks, transport)
	if err != nil {
		t.Fatal(err)
	}
	return s
}

func TestOneExactCreateAndNoReplay(t *testing.T) {
	t.Setenv("HTTPS_PROXY", "http://127.0.0.1:1")
	bodies := make(chan []byte, 1)
	f := owned(t, func(w http.ResponseWriter, r *http.Request) {
		if r.Method != "POST" || r.RequestURI != "/apis/apps/v1/namespaces/ns/deployments?fieldManager=a-prime-executor" || r.Header.Get("Content-Type") != "application/json" || r.Header.Get("Authorization") != "" {
			t.Error("foreign method/URI/headers")
		}
		body, _ := io.ReadAll(r.Body)
		bodies <- body
		w.WriteHeader(201)
		io.WriteString(w, `{"kind":"Deployment"}`)
	})
	e, l, p, _, _ := command(t, f)
	s := service(t, f, l, p)
	result, err := s.Execute(context.Background(), e)
	var body []byte
	select {
	case body = <-bodies:
	default:
	}
	if err != nil || !result.UseCommitted || result.Response.StatusCode != 201 || f.hits.Load() != 1 || !bytes.Equal(body, e.Command.Context.Intent.Template) || p.calls.Load() != 3 {
		t.Fatalf("exact Create failed: %+v %v hits=%d checks=%d", result, err, f.hits.Load(), p.calls.Load())
	}
	if _, err = s.Execute(context.Background(), e); err == nil || f.hits.Load() != 1 {
		t.Fatal("replay sent another HTTP request")
	}
}

func TestTLSRefusalHasNoHTTPRequest(t *testing.T) {
	for _, fault := range []string{"pin", "name", "ca", "credential"} {
		t.Run(fault, func(t *testing.T) {
			f := owned(t, func(http.ResponseWriter, *http.Request) { t.Error("trust refusal reached HTTP") })
			e, l, p, _, _ := command(t, f)
			switch fault {
			case "pin":
				f.options.LeafSPKIDigest = digest([]byte("other"))
				f.session.LeafSPKIDigest = f.options.LeafSPKIDigest
				e.Command.Session = f.session
				l.s.Command.Session = f.session
				p.policy.Session = f.session
			case "name":
				f.options.ServerName = "other.fixture.test"
			case "ca":
				other := owned(t, func(http.ResponseWriter, *http.Request) {})
				f.options.CAFile = other.options.CAFile
			case "credential":
				f.session.CredentialDigest = digest([]byte("other"))
			}
			creator, err := kubemutate.New(f.server.URL, f.options, f.session)
			if fault == "credential" {
				if err == nil {
					t.Fatal("foreign client credential accepted")
				}
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			checks, _ := executorpolicy.New(p)
			s, _ := executor.New(l, checks, creator)
			result, err := s.Execute(context.Background(), e)
			if err == nil || !result.UseCommitted || f.hits.Load() != 0 {
				t.Fatalf("TLS refusal sent HTTP: %+v %v", result, err)
			}
		})
	}
}

func TestRevocationDuringTLSStopsHTTP(t *testing.T) {
	f := owned(t, func(http.ResponseWriter, *http.Request) { t.Error("revoked authority reached HTTP") })
	e, l, p, _, _ := command(t, f)
	hook := func() { p.revoked.Store(true) }
	f.duringTLS.Store(&hook)
	s := service(t, f, l, p)
	result, err := s.Execute(context.Background(), e)
	if err == nil || !result.UseCommitted || f.handshakes.Load() != 1 || f.hits.Load() != 0 {
		t.Fatalf("missing final use-site check: %+v %v", result, err)
	}
}

func TestRedirectAlreadyExistsAndLostReplyNeverRetry(t *testing.T) {
	for _, fault := range []string{"redirect", "exists", "lost-reply"} {
		t.Run(fault, func(t *testing.T) {
			f := owned(t, func(w http.ResponseWriter, r *http.Request) {
				switch fault {
				case "redirect":
					w.Header().Set("Location", "/should-not-follow")
					w.WriteHeader(307)
				case "exists":
					w.WriteHeader(409)
				case "lost-reply":
					conn, _, err := w.(http.Hijacker).Hijack()
					if err != nil {
						t.Error(err)
						return
					}
					conn.Close()
				}
			})
			e, l, p, _, _ := command(t, f)
			s := service(t, f, l, p)
			result, err := s.Execute(context.Background(), e)
			if !result.UseCommitted || f.hits.Load() != 1 || f.handshakes.Load() != 1 {
				t.Fatal("retry/redirect opened another call")
			}
			if fault == "lost-reply" && err == nil {
				t.Fatal("lost reply yielded success")
			}
			if fault != "lost-reply" && err != nil {
				t.Fatal(err)
			}
			if _, err = s.Execute(context.Background(), e); err == nil || f.hits.Load() != 1 {
				t.Fatal("uncertain/rejected call replayed")
			}
		})
	}
}

func TestRealSignaturesRejectForeignOrRevokedAuthority(t *testing.T) {
	for _, fault := range []string{"release-signature", "foreign-request", "artifact-signature", "artifact-purpose", "artifact-subject", "artifact-revoked", "template-digest"} {
		t.Run(fault, func(t *testing.T) {
			f := owned(t, func(http.ResponseWriter, *http.Request) { t.Error("unverified authority reached HTTP") })
			e, l, p, releaseKey, artifactKey := command(t, f)
			switch fault {
			case "release-signature":
				l.s.Release.Envelope = badSignature(t, l.s.Release.Envelope)
			case "foreign-request":
				payload := bytes.Replace(l.s.Release.Payload, []byte(`"clientRequestID":"request"`), []byte(`"clientRequestID":"foreign"`), 1)
				l.s.Release.Envelope, _ = dsse.Sign(context.Background(), releaseauth.PayloadType, payload, "hint", releaseKey)
				l.s.Release.Payload = payload
				l.s.Release.PayloadDigest = digest(payload)
			case "artifact-signature":
				p.policy.Artifact.Envelope = badSignature(t, p.policy.Artifact.Envelope)
			case "artifact-purpose":
				p.policy.Artifact.Authority.Purpose = "release_authority"
			case "artifact-revoked":
				p.policy.Artifact.Authority.Status = "revoked"
			case "artifact-subject":
				var frame struct{ Payload []byte }
				json.Unmarshal(p.policy.Artifact.Envelope, &frame)
				payload := bytes.Replace(frame.Payload, []byte(strings.Repeat("a", 64)), []byte(strings.Repeat("b", 64)), 1)
				p.policy.Artifact.Envelope, _ = dsse.Sign(context.Background(), releaseauth.PayloadType, payload, "hint", artifactKey)
				p.policy.Artifact.PayloadDigest = digest(payload)
			case "template-digest":
				e.Command.Context.Intent.Template = append(e.Command.Context.Intent.Template, ' ')
				l.s.Command.Context.Intent.Template = e.Command.Context.Intent.Template
			}
			s := service(t, f, l, p)
			result, err := s.Execute(context.Background(), e)
			if err == nil || result.UseCommitted || l.consumed != 0 || f.hits.Load() != 0 {
				t.Fatalf("bad/foreign authority sent a request: %+v %v", result, err)
			}
		})
	}
}
