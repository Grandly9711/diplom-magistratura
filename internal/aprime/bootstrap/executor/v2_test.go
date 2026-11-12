package executor

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base32"
	"encoding/base64"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"math/big"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dispatchfencestore"
	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/adapters/securetls"
	app "pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/plan"
)

func TestV2TransportBootstrap(t *testing.T) {
	for _, entry := range os.Environ() {
		key, _, _ := strings.Cut(entry, "=")
		if strings.HasPrefix(key, "PG") {
			t.Setenv(key, "")
		}
	}
	const (
		endpoint = "https://api.fixture.test:6443"
		socks    = "127.0.0.1:9050"
		id       = "00000000-0000-0000-0000-000000000101"
	)
	digest := func(b []byte) string { return fmt.Sprintf("sha256:%x", sha256.Sum256(b)) }
	tls, cert := writeV2Identity(t, "api.fixture.test")
	var cfg ConfigV2
	cfg.Version = "aprime-executor/v2"
	cfg.PlatformPublicKey = make([]byte, ed25519.PublicKeySize)
	cfg.Policy.Anchor.PublicKey = make([]byte, ed25519.PublicKeySize)
	cfg.Session.ID, cfg.Session.Digest, cfg.Session.ClusterIdentity = id, digest([]byte("issued session")), digest([]byte("cluster"))
	cfg.Session.Capability, cfg.Session.Profile = "mutate_owned", string(plan.TorExitTLS)
	cfg.Session.CredentialDigest = digest(cert)
	cfg.Session.LeafSPKIDigest = tls.LeafSPKIDigest
	cfg.Session.EndpointDigest = digest([]byte("aprime/tor-exit-route/v1\n" + endpoint + "\n" + socks))
	cfg.Kubernetes.Endpoint, cfg.Kubernetes.SOCKSAddress, cfg.Kubernetes.TLS = endpoint, socks, tls

	template, err := os.ReadFile("../../adapters/executorcodec/testdata/create-v2.json")
	if err != nil {
		t.Fatal(err)
	}
	request := Request{Template: template}
	command := &request.Expected.Command
	command.Session = cfg.Session
	command.OwnerRef, command.OwnerAnnotation = "candidate-owner", "example.invalid/owner"
	expected := &command.Context.Expected
	expected.CanonicalizationVersion = app.TemplateBytesV2
	expected.Namespace, expected.DeploymentName, expected.Container = "aprime-pod-v2", "app", "app"
	expected.ArtifactDigest = "sha256:aaaf606c8f1c8e7a42f207066aee82de6d68b20e7a2d70b0dba3cd7cb547c323"
	expected.TransportProfile = cfg.Session.Profile
	expected.AllowedConfigRepositories = []string{}
	command.Context.Intent.Transport = cfg.Session.Profile
	cfg.Policy.ExpectedPlatform.Target.Image = "docker.io/library/aprime-running-pod-candidate@" + expected.ArtifactDigest

	connection := func(name string, port uint16) Connection {
		tls, _ := writeV2Identity(t, name+".fixture.test")
		return Connection{Address: "127.0.0.1", Port: port, Name: name, User: name, TLS: tls}
	}
	// Missing DB TLS is the positive preflight sentinel. Reaching it requires
	// the actual CLI composition and session capture, but never opens a socket.
	cfg.Database.Address, cfg.Database.Port = "127.0.0.1", 4101
	cfg.Authority.Address, cfg.Authority.Port = "127.0.0.1", 4102
	fence := connection("fence", 4103)
	anchor := connection("anchor", 4104)
	registry := connection("registry", 4105)
	pin := dispatchfencestore.Pin{AuthorityID: id, LineageID: id, ScopeID: "scope", WorkID: id, Epoch: 1}
	proxy := ProxyConfigV3{Version: "aprime-dispatch-proxy/v3", Executor: cfg, Fence: fence, Work: pin,
		Anchor: RecoverableAnchor{ID: id, Incarnation: id, Instance: "1:16384", Database: anchor, Continuity: registry}}

	dir := t.TempDir()
	write := func(t *testing.T, name string, value any) string {
		t.Helper()
		data, err := json.Marshal(value)
		if err != nil {
			t.Fatal(err)
		}
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, data, 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	direct, directRequest := cfg, request
	direct.Kubernetes.Endpoint, direct.Kubernetes.SOCKSAddress = "https://127.0.0.1:6443", ""
	direct.Session.EndpointDigest = digest([]byte(direct.Kubernetes.Endpoint))
	direct.Session.Profile = string(plan.DirectMTLS)
	directRequest.Expected.Command.Session = direct.Session
	directRequest.Expected.Command.Context.Expected.TransportProfile = direct.Session.Profile
	directRequest.Expected.Command.Context.Intent.Transport = direct.Session.Profile
	assertRun := func(t *testing.T, run func(context.Context, string, string) (app.Result, error), config any, request Request, want error) {
		t.Helper()
		got, err := run(context.Background(), write(t, "config.json", config), write(t, "request.json", request))
		if !errors.Is(err, want) || got.UseCommitted {
			t.Fatalf("result=%+v, err=%v, want %v before consume", got, err, want)
		}
	}
	t.Run("executor direct", func(t *testing.T) { assertRun(t, RunV2, direct, directRequest, securetls.ErrTrust) })
	t.Run("direct with SOCKS address", func(t *testing.T) {
		bad := direct
		bad.Kubernetes.SOCKSAddress = socks
		assertRun(t, RunV2, bad, directRequest, ErrConfiguration)
	})
	t.Run("executor Tor v3", func(t *testing.T) { assertRun(t, RunV2, proxy, request, securetls.ErrTrust) })
	t.Run("proxy Tor v3", func(t *testing.T) { assertRun(t, RunProxy, proxy, request, securetls.ErrTrust) })
	t.Run("executor Tor without gate", func(t *testing.T) { assertRun(t, RunV2, cfg, request, ErrConfiguration) })
	t.Run("proxy Tor v1", func(t *testing.T) {
		assertRun(t, RunProxy, ProxyConfig{Version: "aprime-dispatch-proxy/v1", Executor: cfg, Fence: fence, Work: pin}, request, ErrConfiguration)
	})
	t.Run("proxy Tor v2", func(t *testing.T) {
		assertRun(t, RunProxy, ProxyConfigV2{Version: "aprime-dispatch-proxy/v2", Executor: cfg, Fence: fence, Work: pin,
			Anchor: JournalAnchor{ID: id, Database: anchor}}, request, ErrConfiguration)
	})
	for _, change := range []struct {
		name string
		edit func(*ConfigV2, *Request)
		want error
	}{
		{"SOCKS substitution", func(c *ConfigV2, _ *Request) { c.Kubernetes.SOCKSAddress = "127.0.0.1:9051" }, kubesession.ErrCapture},
		{"HTTPS substitution", func(c *ConfigV2, _ *Request) { c.Kubernetes.Endpoint = "https://api.fixture.test:6444" }, kubesession.ErrCapture},
		{"retained session substitution", func(_ *ConfigV2, r *Request) { r.Expected.Command.Session.ID = "foreign" }, ErrConfiguration},
		{"release profile substitution", func(_ *ConfigV2, r *Request) {
			r.Expected.Command.Context.Expected.TransportProfile = string(plan.DirectMTLS)
		}, ErrConfiguration},
		{"intent profile substitution", func(_ *ConfigV2, r *Request) { r.Expected.Command.Context.Intent.Transport = string(plan.DirectMTLS) }, ErrConfiguration},
	} {
		t.Run(change.name, func(t *testing.T) {
			badProxy, badRequest := proxy, request
			change.edit(&badProxy.Executor, &badRequest)
			assertRun(t, RunProxy, badProxy, badRequest, change.want)
		})
	}

	t.Run("I2P", func(t *testing.T) {
		raw := make([]byte, 391)
		copy(raw[384:], []byte{5, 0, 4, 0, 7, 0, 4})
		destination := base64.NewEncoding("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-~").EncodeToString(raw)
		hash := sha256.Sum256(raw)
		name := strings.ToLower(base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(hash[:])) + ".b32.i2p"
		const sam = "127.0.0.1:7656"
		opts, der := writeV2Identity(t, name)
		ca, err := os.ReadFile(opts.CAFile)
		if err != nil {
			t.Fatal(err)
		}
		i2pCfg, retained := cfg, request
		i2pCfg.Kubernetes.SOCKSAddress = ""
		i2pCfg.Kubernetes.SAMAddress, i2pCfg.Kubernetes.Destination = sam, destination
		i2pCfg.Kubernetes.Endpoint, i2pCfg.Kubernetes.TLS = "https://"+name, opts
		i2pCfg.Session.Profile = string(plan.I2PDestinationTLS)
		i2pCfg.Session.CredentialDigest, i2pCfg.Session.LeafSPKIDigest = digest(der), opts.LeafSPKIDigest
		i2pCfg.Session.EndpointDigest = digest([]byte(strings.Join([]string{"aprime/i2p-destination-route/v1", "3.1", sam, destination, name, opts.LeafSPKIDigest}, "\n")))
		target := &i2pCfg.Policy.ExpectedPlatform.Target
		target.CADigest, target.EndpointDigest, target.LeafSPKIDigest = digest(ca), i2pCfg.Session.EndpointDigest, opts.LeafSPKIDigest
		retained.Expected.Command.Session = i2pCfg.Session
		retained.Expected.Command.Context.Expected.TransportProfile = i2pCfg.Session.Profile
		retained.Expected.Command.Context.Intent.Transport = i2pCfg.Session.Profile
		selected := proxy
		selected.Executor = i2pCfg
		t.Run("executor v3", func(t *testing.T) { assertRun(t, RunV2, selected, retained, securetls.ErrTrust) })
		t.Run("proxy v3", func(t *testing.T) { assertRun(t, RunProxy, selected, retained, securetls.ErrTrust) })
		t.Run("without continuity", func(t *testing.T) {
			assertRun(t, RunV2, i2pCfg, retained, ErrConfiguration)
			assertRun(t, RunProxy, ProxyConfigV2{Version: "aprime-dispatch-proxy/v2", Executor: i2pCfg, Fence: fence, Work: pin,
				Anchor: JournalAnchor{ID: id, Database: anchor}}, retained, ErrConfiguration)
		})
		for _, test := range []struct {
			name string
			edit func(*ConfigV2, *Request)
			want error
		}{
			{"foreign SAM", func(c *ConfigV2, _ *Request) { c.Kubernetes.SAMAddress = "127.0.0.1:7657" }, kubesession.ErrCapture},
			{"foreign Destination", func(c *ConfigV2, _ *Request) { c.Kubernetes.Destination = "B" + destination[1:] }, kubesession.ErrCapture},
			{"foreign HTTPS port", func(c *ConfigV2, _ *Request) { c.Kubernetes.Endpoint += ":443" }, kubesession.ErrCapture},
			{"mixed routes", func(c *ConfigV2, _ *Request) { c.Kubernetes.SOCKSAddress = socks }, ErrConfiguration},
			{"foreign session", func(_ *ConfigV2, r *Request) { r.Expected.Command.Session.ID = "other" }, ErrConfiguration},
			{"foreign release profile", func(_ *ConfigV2, r *Request) {
				r.Expected.Command.Context.Expected.TransportProfile = string(plan.TorExitTLS)
			}, ErrConfiguration},
			{"foreign qualification route", func(c *ConfigV2, _ *Request) { c.Policy.ExpectedPlatform.Target.EndpointDigest = "other" }, ErrConfiguration},
		} {
			t.Run(test.name, func(t *testing.T) {
				bad, req := selected, retained
				test.edit(&bad.Executor, &req)
				assertRun(t, RunProxy, bad, req, test.want)
			})
		}
	})
}

func writeV2Identity(t *testing.T, serverName string) (securetls.Options, []byte) {
	t.Helper()
	pub, key, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	ca := x509.Certificate{SerialNumber: big.NewInt(1), BasicConstraintsValid: true, IsCA: true, KeyUsage: x509.KeyUsageCertSign}
	ca.NotBefore, ca.NotAfter = time.Now().Add(-time.Hour), time.Now().Add(time.Hour)
	client := x509.Certificate{SerialNumber: big.NewInt(2), NotBefore: ca.NotBefore, NotAfter: ca.NotAfter,
		ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth}}
	caDER, err := x509.CreateCertificate(rand.Reader, &ca, &ca, pub, key)
	if err != nil {
		t.Fatal(err)
	}
	certDER, err := x509.CreateCertificate(rand.Reader, &client, &ca, pub, key)
	if err != nil {
		t.Fatal(err)
	}
	keyDER, err := x509.MarshalPKCS8PrivateKey(key)
	if err != nil {
		t.Fatal(err)
	}
	spki, err := x509.MarshalPKIXPublicKey(pub)
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	write := func(name, kind string, der []byte) string {
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, pem.EncodeToMemory(&pem.Block{Type: kind, Bytes: der}), 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	return securetls.Options{CAFile: write("ca.pem", "CERTIFICATE", caDER),
		CertificateFile: write("client.pem", "CERTIFICATE", certDER), KeyFile: write("client.key", "PRIVATE KEY", keyDER),
		ServerName: serverName, LeafSPKIDigest: fmt.Sprintf("sha256:%x", sha256.Sum256(spki))}, certDER
}
