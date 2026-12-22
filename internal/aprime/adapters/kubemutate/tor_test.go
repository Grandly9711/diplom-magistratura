package kubemutate

import (
	"bufio"
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/adapters/securetls"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
)

const testTorHost = "cluster.lab.test"
const testTorOrigin = "https://" + testTorHost + ":8443"
const testTorProxy = "10.152.152.10:9153"

func torPKI(t *testing.T, serverName string) (securetls.Options, *tls.Config, string, time.Time) {
	t.Helper()
	now := time.Now()
	dir := t.TempDir()
	write := func(name, kind string, der []byte) string {
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, pem.EncodeToMemory(&pem.Block{Type: kind, Bytes: der}), 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	ca := &x509.Certificate{SerialNumber: big.NewInt(1), NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour),
		IsCA: true, BasicConstraintsValid: true, KeyUsage: x509.KeyUsageCertSign}
	caPub, caKey, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	sign := func(template, parent *x509.Certificate, pub ed25519.PublicKey) []byte {
		der, err := x509.CreateCertificate(rand.Reader, template, parent, pub, caKey)
		if err != nil {
			t.Fatal(err)
		}
		return der
	}
	caDER := sign(ca, ca, caPub)
	makeLeaf := func(serial int64, name string, usage x509.ExtKeyUsage) ([]byte, ed25519.PrivateKey) {
		pub, key, err := ed25519.GenerateKey(rand.Reader)
		if err != nil {
			t.Fatal(err)
		}
		leaf := &x509.Certificate{SerialNumber: big.NewInt(serial), NotBefore: ca.NotBefore, NotAfter: ca.NotAfter,
			ExtKeyUsage: []x509.ExtKeyUsage{usage}, DNSNames: []string{name}, KeyUsage: x509.KeyUsageDigitalSignature}
		return sign(leaf, ca, pub), key
	}
	serverDER, serverKey := makeLeaf(2, serverName, x509.ExtKeyUsageServerAuth)
	clientDER, clientKey := makeLeaf(3, "client.lab.test", x509.ExtKeyUsageClientAuth)
	server, err := x509.ParseCertificate(serverDER)
	if err != nil {
		t.Fatal(err)
	}
	root, err := x509.ParseCertificate(caDER)
	if err != nil {
		t.Fatal(err)
	}
	roots := x509.NewCertPool()
	roots.AddCert(root)
	keyDER, err := x509.MarshalPKCS8PrivateKey(clientKey)
	if err != nil {
		t.Fatal(err)
	}
	options := securetls.Options{CAFile: write("ca.pem", "CERTIFICATE", caDER),
		CertificateFile: write("client.pem", "CERTIFICATE", clientDER),
		KeyFile:         write("key.pem", "PRIVATE KEY", keyDER), ServerName: testTorHost,
		LeafSPKIDigest: digest(server.RawSubjectPublicKeyInfo)}
	serverTLS := &tls.Config{MinVersion: tls.VersionTLS13, ClientAuth: tls.RequireAndVerifyClientCert, ClientCAs: roots,
		Certificates: []tls.Certificate{{Certificate: [][]byte{serverDER}, PrivateKey: serverKey}}, NextProtos: []string{"http/1.1"}}
	return options, serverTLS, digest(clientDER), now
}

func torSession(options securetls.Options, credential string) executor.Session {
	return executor.Session{ID: "tor-session", Digest: "enrolled-session-digest", CredentialDigest: credential,
		Capability: "mutate_owned", ClusterIdentity: "tor-cluster", Profile: string(plan.TorExitTLS),
		EndpointDigest: digest([]byte("aprime/tor-exit-route/v1\n" + testTorOrigin + "\n" + testTorProxy)),
		LeafSPKIDigest: options.LeafSPKIDigest}
}

func TestTorCaptureRejectsForeignRouteAndCredentials(t *testing.T) {
	options, _, credential, _ := torPKI(t, testTorHost)
	session := torSession(options, credential)
	for _, tc := range []struct{ name, origin, proxy string }{
		{"proxy-pin", testTorOrigin, "10.152.152.11:9153"},
		{"proxy-dns", testTorOrigin, "proxy.lab.test:9153"},
		{"target-port", "https://" + testTorHost + ":443", testTorProxy},
		{"target-path", testTorOrigin + "/", testTorProxy},
		{"target-query", testTorOrigin + "?", testTorProxy},
		{"target-fragment", testTorOrigin + "#", testTorProxy},
		{"target-userinfo", "https://user@" + testTorHost + ":8443", testTorProxy},
	} {
		t.Run(tc.name, func(t *testing.T) {
			if got, err := kubesession.CaptureTorExit(tc.origin, tc.proxy, options, session); err == nil || got != nil {
				t.Fatal("accepted a foreign route")
			}
		})
	}
	for _, host := range []string{"127.0.0.1", "service.onion", "service.b32.i2p"} {
		origin := "https://" + host
		opts, s := options, session
		opts.ServerName = host
		s.EndpointDigest = digest([]byte("aprime/tor-exit-route/v1\n" + origin + "\n" + testTorProxy))
		if got, err := kubesession.CaptureTorExit(origin, testTorProxy, opts, s); err == nil || got != nil {
			t.Fatalf("accepted unsupported Tor exit target %q", host)
		}
	}
	for _, mutate := range []func(*executor.Session){
		func(s *executor.Session) { s.Profile = string(plan.DirectMTLS) },
		func(s *executor.Session) { s.Capability = "observe" },
		func(s *executor.Session) { s.CredentialDigest = "foreign" },
		func(s *executor.Session) { s.LeafSPKIDigest = "foreign" },
	} {
		s := session
		mutate(&s)
		if _, err := kubesession.CaptureTorExit(testTorOrigin, testTorProxy, options, s); err == nil {
			t.Fatal("accepted a foreign session binding")
		}
	}
	capture, err := kubesession.CaptureTorExit(testTorOrigin, testTorProxy, options, session)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := NewCaptured(capture); err == nil {
		t.Fatal("direct transport accepted Tor capture")
	}
	if _, err := NewTorExitTLS(capture, nil); err == nil {
		t.Fatal("Tor transport accepted missing authority")
	}
}

// torLedger supplies the enrolled executor snapshot and clock to the Tor mutation
// fixture. Its consume and recheck methods let the real transport exercise authorization
// before a request reaches the HTTP server.
type torLedger struct {
	snapshot executor.Snapshot
	now      time.Time
}

func (l *torLedger) Now(context.Context) (time.Time, error) { return l.now, nil }
func (l *torLedger) Consume(ctx context.Context, e executor.Expected, check func(context.Context, executor.Snapshot, executor.Clock) error) error {
	if l.snapshot.UseState != app.DispatchUnused {
		return executor.ErrConsumed
	}
	if err := check(ctx, l.snapshot, l); err != nil {
		return err
	}
	l.snapshot.UseState, l.snapshot.InvocationID = app.DispatchUseAuthorized, e.InvocationID
	return nil
}
func (l *torLedger) Recheck(context.Context, executor.Expected) (executor.Snapshot, error) {
	return l.snapshot, nil
}

// torChecks supplies the prerequisite executor check for a transport-focused test. The
// fixture uses the real route and TLS handshake to observe the result after those
// prerequisites.
type torChecks struct{}

func (torChecks) Check(context.Context, executor.Command, executor.Snapshot, executor.Clock) error {
	return nil
}

// torGate counts dispatch-fence burns and can return a configured refusal. The test can
// correlate consumption with the attempted send on the enrolled route.
type torGate struct {
	burns atomic.Int32
	err   error
}

func (g *torGate) Hold(context.Context) (executor.DispatchFence, func(), error) {
	return g, func() {}, nil
}
func (g *torGate) Burn(context.Context, executor.Expected) error {
	g.burns.Add(1)
	return g.err
}

// torAuthority fulfills the Create authority check used by the local transport fixture.
// The route test can then vary the transport and inspect what reaches its server.
type torAuthority func(context.Context, executor.Wire) error

func (a torAuthority) CheckCreate(ctx context.Context, w executor.Wire) error { return a(ctx, w) }

func torWork(body []byte, s executor.Session, namespace string) executor.Expected {
	cmd := executor.Command{
		Key: app.AttemptKey{Store: app.StoreIdentity{UUID: "store", SchemaVersion: 1, CanonicalizationVersion: 2},
			Scope:    app.Scope{ControlDomainID: "domain", PlacementID: "placement", CoordinationID: "coordination"},
			WorkerID: "worker", Epoch: 1, Identity: effect.Identity{OperationID: "operation", EffectID: "effect", PlanID: "plan"}},
		AttemptID: "attempt", CommandRef: "command", GuardRef: "guard", ReservationRef: "reservation",
		Generation: app.GateGeneration{Version: 1, AdmissionEpoch: 1}, RosterVersion: 1, ClusterGeneration: 1,
		PlanDigest: "plan-digest", ActionDigest: "action-digest", PreconditionDigest: "precondition-digest",
		Kind: "create", OwnerRef: "candidate-owner", OwnerAnnotation: "example.invalid/owner", Session: s,
	}
	e := &cmd.Context.Expected
	e.ControlDomainID, e.ClusterIdentity, e.TransportProfile = "domain", s.ClusterIdentity, s.Profile
	e.Namespace, e.DeploymentName, e.Container = namespace, "app", "app"
	e.CanonicalizationVersion = executor.TemplateBytesV2
	e.ArtifactDigest = "sha256:aaaf606c8f1c8e7a42f207066aee82de6d68b20e7a2d70b0dba3cd7cb547c323"
	e.SpecDigest = digest(body)
	i := &cmd.Context.Intent
	i.ID, i.Revision, i.Stream, i.AuthorizationID, i.GuardPolicyDigest, i.Principal = "intent", 1, "stream", "auth", "policy", "release-bot"
	i.Name, i.Container, i.Transport, i.ArtifactDigest, i.SpecDigest, i.Template = e.DeploymentName, e.Container, e.TransportProfile, e.ArtifactDigest, e.SpecDigest, body
	return executor.Expected{Marker: app.DispatchMarkerRef{Gate: app.GateKey{Store: cmd.Key.Store, Cluster: "physical"}, MarkerID: "marker"},
		InvocationID: "invoke", Command: cmd}
}

// The SOCKS peer and TLS target share a memory pipe. The first application
// bytes observed after SOCKS must be the TLS handshake for the pinned origin.
func serveTorPipe(raw net.Conn, server *tls.Config, gate *torGate, status int, refuseSOCKS, loseReply bool, body []byte) (bool, error) {
	defer raw.Close()
	_ = raw.SetDeadline(time.Now().Add(3 * time.Second))
	greeting := make([]byte, 3)
	if _, err := io.ReadFull(raw, greeting); err != nil || !bytes.Equal(greeting, []byte{5, 1, 0}) {
		return false, fmt.Errorf("wrong SOCKS greeting: %x %v", greeting, err)
	}
	if _, err := raw.Write([]byte{5, 0}); err != nil {
		return false, err
	}
	want := append([]byte{5, 1, 0, 3, byte(len(testTorHost))}, testTorHost...)
	want = append(want, 0x20, 0xfb) // 8443
	got := make([]byte, len(want))
	if _, err := io.ReadFull(raw, got); err != nil || !bytes.Equal(got, want) {
		return false, fmt.Errorf("wrong domain CONNECT: %x %v", got, err)
	}
	if refuseSOCKS {
		_, err := raw.Write([]byte{5, 5, 0, 1})
		return false, err
	}
	if _, err := raw.Write([]byte{5, 0, 0, 1, 0, 0, 0, 0, 0, 0}); err != nil {
		return false, err
	}
	conn := tls.Server(raw, server)
	if err := conn.Handshake(); err != nil {
		return false, nil
	}
	if conn.ConnectionState().ServerName != testTorHost {
		return false, fmt.Errorf("incorrect SNI %q", conn.ConnectionState().ServerName)
	}
	request, err := http.ReadRequest(bufio.NewReader(conn))
	if err != nil {
		return false, nil
	}
	payload, err := io.ReadAll(request.Body)
	_ = request.Body.Close()
	if err != nil || request.Host != testTorHost+":8443" || request.Method != http.MethodPost ||
		request.URL.RequestURI() != "/apis/apps/v1/namespaces/aprime-pod-v2/deployments?fieldManager=a-prime-executor" ||
		!bytes.Equal(payload, body) || gate.burns.Load() != 1 {
		return true, fmt.Errorf("incorrect target/body or HTTP preceded the independent burn: %s %s", request.Host, request.URL)
	}
	if loseReply {
		return true, nil
	}
	_, err = fmt.Fprintf(conn, "HTTP/1.1 %d %s\r\nLocation: https://foreign.lab.test/\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}", status, http.StatusText(status))
	return true, err
}

func TestTorExitTransportThroughPEP(t *testing.T) {
	body, err := os.ReadFile("../executorcodec/testdata/create-v2.json")
	if err != nil {
		t.Fatal(err)
	}
	for _, tc := range []struct {
		name                                                                                               string
		status, dials, burns                                                                               int
		write, refused, badName, badPin, foreign, wrongSession, direct, lost, stale, v1, mismatchedProfile bool
		burnErr                                                                                            error
	}{
		{name: "created", status: 201, dials: 1, burns: 1, write: true},
		{name: "redirect", status: 302, dials: 1, burns: 1, write: true},
		{name: "lost-response", dials: 1, burns: 1, write: true, lost: true},
		{name: "SOCKS-refused", dials: 1, refused: true},
		{name: "wrong-TLS-name", dials: 1, badName: true},
		{name: "wrong-SPKI", dials: 1, badPin: true},
		{name: "foreign-workload", foreign: true},
		{name: "foreign-session", wrongSession: true},
		{name: "direct-PEP", direct: true},
		{name: "v1-work", v1: true},
		{name: "foreign-release-profile", mismatchedProfile: true},
		{name: "post-TLS-fence-refusal", dials: 1, burns: 1, burnErr: executor.ErrDispatchRollback},
		{name: "post-TLS-policy-refusal", dials: 1, burns: 1, stale: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			t.Setenv("HTTPS_PROXY", "http://ambient.lab.test:8080")
			host := testTorHost
			if tc.badName {
				host = "foreign.lab.test"
			}
			options, server, credential, now := torPKI(t, host)
			if tc.badPin {
				options.LeafSPKIDigest = digest([]byte("foreign SPKI"))
			}
			session := torSession(options, credential)
			captured, err := kubesession.CaptureTorExit(testTorOrigin, testTorProxy, options, session)
			if err != nil {
				t.Fatal(err)
			}
			var authorityChecks atomic.Int32
			authority := torAuthority(func(_ context.Context, w executor.Wire) error {
				check := authorityChecks.Add(1)
				if w.Namespace != "aprime-pod-v2" || w.Name != "app" || w.Container != "app" ||
					!bytes.Equal(w.Body, body) || tc.stale && check == 2 {
					return ErrSend
				}
				return nil
			})
			adapter, err := NewTorExitTLS(captured, authority)
			if err != nil {
				t.Fatal(err)
			}
			gate := &torGate{err: tc.burnErr}
			var dials atomic.Int32
			// peerResult reports what the local peer observed during this fixture
			// exchange and any protocol error, allowing the test to compare it with
			// the client result.
			type peerResult struct {
				write bool
				err   error
			}
			peer := make(chan peerResult, 1)
			adapter.dialProxy = func(_ context.Context, network, address string) (net.Conn, error) {
				if dials.Add(1) != 1 || network != "tcp" || address != testTorProxy {
					return nil, ErrSend
				}
				client, proxy := net.Pipe()
				t.Cleanup(func() { _ = client.Close(); _ = proxy.Close() })
				go func() {
					write, err := serveTorPipe(proxy, server, gate, tc.status, tc.refused, tc.lost, body)
					peer <- peerResult{write, err}
				}()
				return client, nil
			}
			work, namespace := body, "aprime-pod-v2"
			if tc.foreign {
				work = bytes.ReplaceAll(body, []byte(namespace), []byte("foreign-scope"))
				namespace = "foreign-scope"
			}
			if tc.wrongSession {
				session.ID = "foreign-session"
			}
			e := torWork(work, session, namespace)
			if tc.v1 {
				e.Command.Context.Expected.CanonicalizationVersion = executor.TemplateBytesV1
			}
			if tc.mismatchedProfile {
				e.Command.Context.Expected.TransportProfile = string(plan.DirectMTLS)
				e.Command.Context.Intent.Transport = string(plan.DirectMTLS)
			}
			l := &torLedger{now: now, snapshot: executor.Snapshot{
				Marker: e.Marker, Command: e.Command, GateStage: app.GateOpen, GuardDecision: "allow",
				CurrentGeneration: e.Command.Generation, CurrentRosterVersion: 1, CurrentClusterGeneration: 1,
				CurrentWorker: "worker", CurrentEpoch: 1, ProfileRef: "profile", QualificationRef: "qual",
				UseState: app.DispatchUnused, LeaseUntil: now.Add(time.Minute), GuardNotAfter: now.Add(time.Minute), SessionNotAfter: now.Add(time.Minute),
			}}
			makePEP := executor.NewTorExitTLS
			if tc.direct {
				makePEP = executor.NewRecoverable
			}
			pep, err := makePEP(l, torChecks{}, adapter, gate)
			if err != nil {
				t.Fatal(err)
			}
			ctx, cancel := context.WithTimeout(context.Background(), 4*time.Second)
			defer cancel()
			got, err := pep.Execute(ctx, e)
			blockedBeforeConsume := tc.direct || tc.v1 || tc.mismatchedProfile
			if blockedBeforeConsume && !errors.Is(err, executor.ErrContext) {
				t.Fatalf("PEP did not reject the work context: %v", err)
			}
			if got.UseCommitted == blockedBeforeConsume || got.Response.StatusCode != tc.status || (err == nil) != (tc.status != 0) ||
				tc.burnErr != nil && !errors.Is(err, tc.burnErr) || int(dials.Load()) != tc.dials || int(gate.burns.Load()) != tc.burns {
				t.Fatalf("unexpected dispatch %+v, err=%v dials=%d burns=%d", got, err, dials.Load(), gate.burns.Load())
			}
			if tc.status != 0 && got.Response.BodyDigest != digest([]byte("{}")) {
				t.Fatal("incorrect response digest")
			}
			if tc.dials != 0 {
				select {
				case p := <-peer:
					if p.err != nil || p.write != tc.write {
						t.Fatalf("peer writes=%v err=%v", p.write, p.err)
					}
				case <-ctx.Done():
					t.Fatal("peer did not finish")
				}
			}
			if _, err := pep.Execute(ctx, e); err == nil || int(dials.Load()) != tc.dials {
				t.Fatal("repeat reached the route")
			}
		})
	}
}
