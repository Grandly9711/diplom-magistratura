//go:build linux

package podobservation_test

import (
	"context"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base32"
	"encoding/base64"
	"encoding/json"
	"encoding/pem"
	"net"
	"net/http/httptrace"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	i2pfixture "pipeline-tool/conformance/i2pacceptance/fixture"
	"pipeline-tool/internal/aprime/adapters/i2proute"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	"pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
)

const (
	generatedPair               = "generated pair"
	generatedForeignRoute       = "generated foreign route"
	generatedSAMRefused         = "generated SAM refused"
	generatedWrongServerPin     = "generated wrong server pin"
	generatedWrongReaderPin     = "generated wrong reader pin"
	generatedWrongDestination   = "generated wrong Destination"
	generatedReboundDestination = "generated rebound Destination"
	generatedWrongSAMAddress    = "generated wrong SAM address"
	generatedWrongCAFile        = "generated wrong CA file"
	generatedWrongReaderCert    = "generated wrong reader certificate"
	generatedWrongReaderKey     = "generated wrong reader key"
	generatedWrongReaderEKU     = "generated wrong reader EKU"
	generatedWrongFeedEKU       = "generated wrong feed EKU"
	generatedWrongServerName    = "generated wrong TLS ServerName"

	generatedWrongRouteDigest       = "generated wrong RouteDigest"
	generatedWrongCADigest          = "generated wrong CADigest"
	generatedWrongCredentialDigest  = "generated wrong CredentialDigest"
	generatedExpiredReaderCert      = "generated expired reader certificate"
	generatedExpiredFeedCert        = "generated expired feed certificate"
	generatedExpiredFeedCA          = "generated expired feed CA"
	generatedExpiredReaderCA        = "generated expired reader CA"
	generatedReaderBeforeValidity   = "generated reader before NotBefore"
	generatedFeedBeforeValidity     = "generated feed before NotBefore"
	generatedFeedCABeforeValidity   = "generated feed CA before NotBefore"
	generatedReaderCABeforeValidity = "generated reader CA before NotBefore"
)

// generatedFeed serves the fixture publication through an injected read callback and
// counts invocations. A read count identifies requests that reached the feed handler
// after the overlay and TLS stages.
type generatedFeed struct {
	read  func(context.Context) ([]byte, error)
	calls atomic.Int32
}

func (f *generatedFeed) Read(ctx context.Context) ([]byte, error) {
	f.calls.Add(1)
	return f.read(ctx)
}

// substituteGeneratedPin changes one peer pin in the test's generated JSON
// before the runtime loads it. Certificates, authorities and credentials stay
// valid. Rebinding the route digest lets the server pin fail at TLS handshake.
func substituteGeneratedPin(t *testing.T, generated, mode string) {
	t.Helper()
	feedPath, followPath := filepath.Join(generated, "feed.json"), filepath.Join(generated, "follow.json")
	feed, err := truststatedelivery.ReadServeConfig(feedPath)
	if err != nil {
		t.Fatal(err)
	}
	follow, err := bootstrap.ReadFollowConfig(followPath)
	if err != nil {
		t.Fatal(err)
	}
	route := &follow.Fetch.Feed.I2P
	if route.TLS.LeafSPKIDigest == feed.TLS.ClientSPKIDigest {
		t.Fatal("pin substitution requires distinct server and reader TLS keys")
	}
	path := feedPath
	var value any
	if mode == generatedWrongServerPin {
		route.TLS.LeafSPKIDigest = feed.TLS.ClientSPKIDigest
		route.RouteDigest = generatedRouteDigest(*route)
		path, value = followPath, follow
	} else {
		feed.TLS.ClientSPKIDigest = route.TLS.LeafSPKIDigest
		value = feed
	}
	writeGeneratedJSON(t, path, value)
}

func writeGeneratedJSON(t *testing.T, path string, value any) {
	t.Helper()
	body, err := json.Marshal(value)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, body, 0600); err != nil {
		t.Fatal(err)
	}
}

func generatedRouteDigest(route i2proute.Config) string {
	return outcomecrypto.Digest([]byte(strings.Join([]string{
		"aprime/i2p-destination-route/v1", "3.1", route.SAMAddress, route.Destination,
		route.TLS.ServerName, route.TLS.LeafSPKIDigest,
	}, "\n")))
}

// editGeneratedRoute reloads the edited follow.json through the runtime.
// A rejected route is also passed directly to Open to check both entry points.
func editGeneratedRoute(t *testing.T, path string, original bootstrap.FollowConfig, wantRefused bool, edit func(*i2proute.Config)) bootstrap.FollowConfig {
	t.Helper()
	follow, err := bootstrap.ReadFollowConfig(path)
	if err != nil {
		t.Fatal(err)
	}
	edit(&follow.Fetch.Feed.I2P)
	writeGeneratedJSON(t, path, follow)
	reloaded, err := bootstrap.ReadFollowConfig(path)
	if (err != nil) != wantRefused {
		t.Fatalf("reading modified follow config: error=%v, want refusal=%t", err, wantRefused)
	}
	if err == nil {
		follow = reloaded
	}
	tls := &follow.Fetch.Feed.I2P.TLS
	mounted := original.Fetch.Feed.I2P.TLS
	tls.CAFile, tls.CertificateFile, tls.KeyFile = mounted.CAFile, mounted.CertificateFile, mounted.KeyFile
	return follow
}

func generatedDestinationName(t *testing.T, destination string) string {
	t.Helper()
	raw, err := base64.NewEncoding("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-~").Strict().DecodeString(destination)
	if err != nil {
		t.Fatal(err)
	}
	sum := sha256.Sum256(raw)
	label := base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(sum[:])
	return strings.ToLower(label) + ".b32.i2p"
}

// requireCAWithCurrentLeaf checks the fixture's trust anchor and current leaf
// before the run-next transport exercises the CA validity boundary.
func requireCAWithCurrentLeaf(t *testing.T, caPEM []byte, leaf *x509.Certificate, now time.Time) *x509.Certificate {
	t.Helper()
	block, _ := pem.Decode(caPEM)
	if block == nil || block.Type != "CERTIFICATE" {
		t.Fatal("expected the fixture's CA certificate")
	}
	ca, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		t.Fatal(err)
	}
	if !ca.IsCA || now.Before(leaf.NotBefore) || now.After(leaf.NotAfter) {
		t.Fatal("CA validity case requires a CA certificate and a current leaf")
	}
	return ca
}

// generatedI2PTransport generates and loads a pair pinned to this test's SAM
// peer and signed stream. SAM stays reserved during generation. Fault cases
// alter temporary config or TLS material, or refuse the SAM stream.
// Both peers bind loopback.
func generatedI2PTransport(t *testing.T, ctx context.Context, fixture string, scope job.Scope, floor current.Floor, policy cycle.Policy,
	read func(context.Context) ([]byte, error), mode string) (context.Context, func(context.Context) ([]byte, error), func(int32)) {
	t.Helper()
	listenSAM := func() *net.TCPListener {
		listener, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
		if err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() { _ = listener.Close() })
		return listener
	}
	sam := listenSAM()

	follow, err := bootstrap.ReadFollowConfig(filepath.Join(fixture, "generated", "follow.json"))
	if err != nil {
		t.Fatal(err)
	}
	peer := sam.Addr().String()
	follow.Policy, follow.Fetch.Feed.I2P.SAMAddress = policy, peer
	consumer := &follow.Fetch.Consumer
	consumer.Floor = floor
	consumer.FloorAuthority.ServiceID, consumer.FloorAuthority.IncarnationID = scope.ServiceID, scope.IncarnationID
	consumer.Verification.Trust.Outcome.State.SnapshotID = scope.SnapshotID
	dir := t.TempDir()
	seedPath, generated := filepath.Join(dir, "follow-seed.json"), filepath.Join(dir, "generated")
	writeGeneratedJSON(t, seedPath, follow)
	feedDestination := filepath.Join(fixture, "feed.b64")
	workloadDestination := filepath.Join(fixture, "workload.b64")
	generateCtx, cancel := context.WithTimeout(ctx, 20*time.Second)
	defer cancel()
	command := exec.CommandContext(generateCtx, "python3", "-I", "-B", "../../conformance/i2pacceptance/check-feed-tunnel.py",
		"--feed", filepath.Join(fixture, "generated", "feed.json"), "--follow", seedPath,
		"--feed-destination", feedDestination, "--workload-destination", workloadDestination,
		"--feed-tls-dir", filepath.Join(fixture, "server-public"), "--reader-tls-dir", filepath.Join(fixture, "reader-public"),
		"--output-dir", generated)
	if output, err := command.CombinedOutput(); err != nil {
		t.Fatalf("generate loopback feed pair: %v\n%s", err, output)
	}
	if mode == generatedWrongServerPin || mode == generatedWrongReaderPin {
		substituteGeneratedPin(t, generated, mode)
	}
	server, follower, err := i2pfixture.Load(fixture, generated)
	if err != nil {
		t.Fatal(err)
	}
	exported, err := os.ReadFile(feedDestination)
	if err != nil {
		t.Fatal(err)
	}
	destination := strings.TrimSpace(string(exported))
	loaded := follower.Fetch.Consumer
	if follower.Policy != policy || follower.Fetch.Feed.I2P.SAMAddress != peer ||
		follower.Fetch.Feed.I2P.Destination != destination ||
		follower.SnapshotID(scope.Purpose) != scope.SnapshotID || loaded.Floor != floor ||
		loaded.FloorAuthority.ServiceID != scope.ServiceID || loaded.FloorAuthority.IncarnationID != scope.IncarnationID {
		t.Fatal("generated pair lost the enrolled job scope, floor or SAM peer")
	}
	rebind := mode == generatedReboundDestination
	noSAM := mode == generatedWrongDestination || mode == generatedWrongSAMAddress ||
		mode == generatedWrongCAFile || mode == generatedWrongReaderCert || mode == generatedWrongServerName ||
		mode == generatedWrongRouteDigest || mode == generatedWrongCADigest || mode == generatedWrongCredentialDigest ||
		mode == generatedWrongReaderKey || mode == generatedWrongReaderEKU
	followPath := filepath.Join(generated, "follow.json")
	var substitutePeer string
	switch mode {
	case generatedWrongDestination, generatedReboundDestination, generatedWrongServerName:
		foreign, err := os.ReadFile(workloadDestination)
		if err != nil {
			t.Fatal(err)
		}
		foreignDestination := strings.TrimSpace(string(foreign))
		if destination == foreignDestination {
			t.Fatal("route substitution requires a distinct public Destination")
		}
		follower = editGeneratedRoute(t, followPath, follower, !rebind, func(route *i2proute.Config) {
			if mode != generatedWrongServerName {
				route.Destination = foreignDestination
			}
			if rebind || mode == generatedWrongServerName {
				route.TLS.ServerName = generatedDestinationName(t, foreignDestination)
				route.RouteDigest = generatedRouteDigest(*route)
			}
		})
		destination = follower.Fetch.Feed.I2P.Destination
	case generatedWrongSAMAddress:
		// Keep both numeric endpoints available. The generated digest still
		// pins the original peer, so neither socket should receive a dial.
		substitutePeer = listenSAM().Addr().String()
		follower = editGeneratedRoute(t, followPath, follower, true, func(route *i2proute.Config) {
			route.SAMAddress = substitutePeer
		})
	case generatedWrongRouteDigest:
		follower = editGeneratedRoute(t, followPath, follower, true, func(route *i2proute.Config) {
			route.RouteDigest = outcomecrypto.Digest([]byte("foreign I2P route fixture"))
		})
	case generatedWrongCADigest, generatedWrongCredentialDigest:
		follower = editGeneratedRoute(t, followPath, follower, false, func(route *i2proute.Config) {
			if mode == generatedWrongCADigest {
				route.CADigest = outcomecrypto.Digest([]byte("foreign I2P CA digest fixture"))
			} else {
				route.CredentialDigest = outcomecrypto.Digest([]byte("foreign I2P reader credential digest fixture"))
			}
		})
	case generatedWrongCAFile:
		// Model substituted reader-side mount bytes with the original CADigest.
		follower.Fetch.Feed.I2P.TLS.CAFile = filepath.Join(fixture, "replacement-public", "ca.pem")
	case generatedWrongReaderCert:
		// The replacement retains the original key but changes the leaf DER.
		follower.Fetch.Feed.I2P.TLS.CertificateFile = filepath.Join(fixture, "replacement-public", "reader.pem")
	case generatedWrongReaderKey:
		// Use a valid, distinct fixture key with the original reader certificate.
		follower.Fetch.Feed.I2P.TLS.KeyFile = server.TLS.KeyFile
	case generatedWrongReaderEKU:
		// Keep the enrolled key and pin the exact DER of the serverAuth leaf.
		follower.Fetch.Feed.I2P.TLS.CertificateFile = filepath.Join(fixture, "replacement-public", "reader-server-auth.pem")
		route := follower.Fetch.Feed.I2P
		identity, caDigest, err := securetls.Capture(route.TLS)
		if err != nil {
			t.Fatal(err)
		}
		leaf, err := x509.ParseCertificate(identity.Certificates[0].Certificate[0])
		if err != nil {
			t.Fatal(err)
		}
		if caDigest != route.CADigest || outcomecrypto.Digest(leaf.RawSubjectPublicKeyInfo) != server.TLS.ClientSPKIDigest {
			t.Fatal("reader EKU case requires the enrolled CA digest and reader SPKI")
		}
		if len(leaf.ExtKeyUsage) != 1 || leaf.ExtKeyUsage[0] != x509.ExtKeyUsageServerAuth {
			t.Fatal("reader EKU case requires a serverAuth-only certificate")
		}
		follower = editGeneratedRoute(t, followPath, follower, false, func(route *i2proute.Config) {
			route.CredentialDigest = outcomecrypto.Digest(leaf.Raw)
		})
	case generatedExpiredFeedCert:
		// Keep the generated trust and the feed key. Present the expired leaf.
		server.TLS.CertificateFile = filepath.Join(fixture, "replacement-public", "expired-server.pem")
	case generatedWrongFeedEKU:
		// Present a clientAuth-only leaf with the enrolled feed key and SAN.
		server.TLS.CertificateFile = filepath.Join(fixture, "replacement-public", "feed-client-auth.pem")
	case generatedFeedBeforeValidity:
		// The future leaf uses the original feed key, CA and exact DNS SAN.
		server.TLS.CertificateFile = filepath.Join(fixture, "replacement-public", "future-server.pem")
	case generatedExpiredReaderCA:
		// Only the feed's reader trust anchor is expired. Keep both leaf
		// certificates, their keys and the generated route and leaf pins.
		server.TLS.CAFile = filepath.Join(fixture, "replacement-public", "expired-reader-ca.pem")
	case generatedReaderCABeforeValidity:
		// Present the original reader leaf to the feed's future trust anchor.
		server.TLS.CAFile = filepath.Join(fixture, "replacement-public", "future-reader-ca.pem")
	}
	tls, err := securetls.Server(server.TLS)
	if err != nil {
		t.Fatal(err)
	}
	if mode == generatedExpiredFeedCA || mode == generatedFeedCABeforeValidity {
		// Keep the regular leaf and pin the test CA bytes in follow.json so
		// route capture passes before TLS validates the chain.
		caPath := filepath.Join(fixture, "replacement-public", "expired-feed-ca.pem")
		if mode == generatedFeedCABeforeValidity {
			caPath = filepath.Join(fixture, "replacement-public", "future-feed-ca.pem")
		}
		caPEM, err := os.ReadFile(caPath)
		if err != nil {
			t.Fatal(err)
		}
		leaf, err := x509.ParseCertificate(tls.Certificates[0].Certificate[0])
		if err != nil {
			t.Fatal(err)
		}
		now := time.Now()
		ca := requireCAWithCurrentLeaf(t, caPEM, leaf, now)
		switch mode {
		case generatedExpiredFeedCA:
			if !now.After(ca.NotAfter) {
				t.Fatal("expiry case requires an expired feed CA")
			}
		case generatedFeedCABeforeValidity:
			if !now.Before(ca.NotBefore) {
				t.Fatal("NotBefore case requires a feed CA whose validity has not begun")
			}
		}
		if outcomecrypto.Digest(leaf.RawSubjectPublicKeyInfo) != follower.Fetch.Feed.I2P.TLS.LeafSPKIDigest {
			t.Fatal("CA validity case requires the enrolled feed SPKI")
		}
		follower = editGeneratedRoute(t, followPath, follower, false, func(route *i2proute.Config) {
			route.CADigest = outcomecrypto.Digest(caPEM)
		})
		follower.Fetch.Feed.I2P.TLS.CAFile = caPath
	}
	if mode == generatedExpiredFeedCert || mode == generatedFeedBeforeValidity || mode == generatedWrongFeedEKU {
		leaf, err := x509.ParseCertificate(tls.Certificates[0].Certificate[0])
		if err != nil {
			t.Fatal(err)
		}
		if outcomecrypto.Digest(leaf.RawSubjectPublicKeyInfo) != follower.Fetch.Feed.I2P.TLS.LeafSPKIDigest {
			t.Fatal("feed certificate case requires the enrolled feed SPKI")
		}
		now := time.Now()
		switch mode {
		case generatedExpiredFeedCert:
			if !now.After(leaf.NotAfter) {
				t.Fatal("expiry case requires an expired feed certificate")
			}
		case generatedFeedBeforeValidity:
			if !now.Before(leaf.NotBefore) {
				t.Fatal("NotBefore case requires a feed certificate whose validity has not begun")
			}
		case generatedWrongFeedEKU:
			if now.Before(leaf.NotBefore) || now.After(leaf.NotAfter) ||
				len(leaf.ExtKeyUsage) != 1 || leaf.ExtKeyUsage[0] != x509.ExtKeyUsageClientAuth {
				t.Fatal("feed EKU case requires a current clientAuth-only certificate")
			}
		}
	}
	if mode == generatedExpiredReaderCert || mode == generatedExpiredReaderCA || mode == generatedReaderBeforeValidity ||
		mode == generatedReaderCABeforeValidity {
		route := follower.Fetch.Feed.I2P
		reader, _, err := securetls.Capture(route.TLS)
		if err != nil {
			t.Fatal(err)
		}
		leaf, err := x509.ParseCertificate(reader.Certificates[0].Certificate[0])
		if err != nil {
			t.Fatal(err)
		}
		if outcomecrypto.Digest(leaf.Raw) != route.CredentialDigest ||
			outcomecrypto.Digest(leaf.RawSubjectPublicKeyInfo) != server.TLS.ClientSPKIDigest {
			t.Fatal("validity case requires the enrolled reader certificate and SPKI")
		}
		switch mode {
		case generatedExpiredReaderCA, generatedReaderCABeforeValidity:
			caPEM, err := os.ReadFile(server.TLS.CAFile)
			if err != nil {
				t.Fatal(err)
			}
			now := time.Now()
			ca := requireCAWithCurrentLeaf(t, caPEM, leaf, now)
			if mode == generatedReaderCABeforeValidity {
				if !now.Before(ca.NotBefore) {
					t.Fatal("NotBefore case requires a reader CA whose validity has not begun")
				}
			} else if !now.After(ca.NotAfter) {
				t.Fatal("expiry case requires an expired reader CA")
			}
		case generatedExpiredReaderCert, generatedReaderBeforeValidity:
			// Move only the feed's TLS clock across the reader leaf boundary.
			boundary := leaf.NotAfter
			verifyAt := boundary.Add(time.Second)
			if mode == generatedReaderBeforeValidity {
				boundary = leaf.NotBefore
				verifyAt = boundary.Add(-time.Second)
			}
			chains, err := leaf.Verify(x509.VerifyOptions{
				Roots: tls.ClientCAs, CurrentTime: boundary,
				KeyUsages: []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth},
			})
			if err != nil {
				t.Fatalf("reader chain invalid at the leaf validity boundary: %v", err)
			}
			for _, issuer := range chains[0][1:] {
				if verifyAt.Before(issuer.NotBefore) || verifyAt.After(issuer.NotAfter) {
					t.Fatal("reader issuer must be valid at the feed verification time")
				}
			}
			tls.Time = func() time.Time { return verifyAt }
		}
	}
	feed := &generatedFeed{read: read}
	options := truststatehttp.ServerOptions{
		Address: server.Address, AuthorityPort: server.AuthorityPort,
		ServerName: server.ServerName, StreamID: server.StreamID, TLS: tls,
	}
	port := startLoopbackFeed(t, options, feed, !noSAM)
	samDone := make(chan error, 1)
	// Before-SAM refusals keep the endpoint bound for the dial trace.
	// They never need to run the HTTPS server or race its startup with cleanup.
	if !noSAM {
		if err := sam.SetDeadline(time.Now().Add(4 * time.Second)); err != nil {
			t.Fatal(err)
		}
		go func() {
			samDone <- i2pfixture.ServeSAM(sam, destination, port, rebind || mode == generatedSAMRefused)
		}()
	}

	var samDials, substitutedDials, otherDials, lookups atomic.Int32
	trace := &httptrace.ClientTrace{
		DNSStart: func(httptrace.DNSStartInfo) { lookups.Add(1) },
		ConnectStart: func(_, address string) {
			switch address {
			case peer:
				samDials.Add(1)
			case substitutePeer:
				substitutedDials.Add(1)
			default:
				otherDials.Add(1)
			}
		},
	}
	var opens int
	var openErr error
	fetch := func(ctx context.Context) ([]byte, error) {
		opens++
		client, err := follower.Fetch.Feed.Open(follower.SnapshotID(scope.Purpose))
		openErr = err
		if err != nil {
			return nil, err
		}
		return client.Fetch(ctx)
	}
	return httptrace.WithClientTrace(ctx, trace), fetch, func(want int32) {
		t.Helper()
		wantSAM := int32(0)
		if !noSAM {
			wantSAM = 2
			select {
			case err := <-samDone:
				if err != nil {
					t.Fatalf("local SAM did not observe the expected session and Destination: %v", err)
				}
			case <-time.After(5 * time.Second):
				t.Fatal("local SAM did not finish")
			}
		}
		if dns, direct := lookups.Load(), otherDials.Load(); dns != 0 || direct != 0 {
			t.Fatalf("I2P fetch attempted direct fallback: DNS lookups=%d, non-SAM dials=%d", dns, direct)
		}
		if got := substitutedDials.Load(); got != 0 {
			t.Fatalf("I2P fetch dialed the substituted SAM address %d time(s)", got)
		}
		if got := samDials.Load(); got != wantSAM {
			t.Fatalf("SAM dials = %d, want %d", got, wantSAM)
		}
		if opens != 1 || (openErr != nil) != noSAM {
			t.Fatalf("unexpected I2P route capture: attempts=%d, error=%v", opens, openErr)
		}
		if got := feed.calls.Load(); got != want {
			t.Fatalf("local mTLS feed read count = %d, want %d", got, want)
		}
	}
}

// startLoopbackFeed binds the production HTTPS feed at a free test port.
// Before-network refusals keep the port bound without serving requests.
func startLoopbackFeed(t *testing.T, options truststatehttp.ServerOptions, feed *generatedFeed, serve bool) uint16 {
	t.Helper()
	var http *truststatehttp.Server
	// OpenServer binds a nonzero port itself. Another local test can take a
	// released candidate before that bind. Retry with a fresh loopback port.
	for range 4 {
		reserved, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
		if err != nil {
			t.Fatal(err)
		}
		options.Port = uint16(reserved.Addr().(*net.TCPAddr).Port)
		if err := reserved.Close(); err != nil {
			t.Fatal(err)
		}
		http, err = truststatehttp.OpenServer(options, feed)
		if err == nil {
			break
		}
	}
	if http == nil {
		t.Fatal("could not bind the generated loopback HTTPS feed after four port candidates")
	}
	port := options.Port
	t.Cleanup(func() { _ = http.Close() })
	if serve {
		serveCtx, stop := context.WithCancel(context.Background())
		serverDone := make(chan error, 1)
		go func() { serverDone <- http.Serve(serveCtx) }()
		t.Cleanup(func() {
			stop()
			select {
			case err := <-serverDone:
				if err != nil {
					t.Error(err)
				}
			case <-time.After(4 * time.Second):
				t.Error("local feed failed to stop")
			}
		})
	}
	return port
}
