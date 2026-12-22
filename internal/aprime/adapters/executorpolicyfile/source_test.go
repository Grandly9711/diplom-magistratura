//go:build linux

package executorpolicyfile

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/json"
	"encoding/pem"
	"math/big"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorpolicy"
	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/adapters/securetls"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/application/releaseauth"
)

// clock supplies controlled samples when the file-backed executor policy is checked.
// Counting samples and scheduling expiry let the suite exercise a credential that becomes
// unusable during the read.
type clock struct {
	now    time.Time
	calls  int
	expire bool
}

func (c *clock) Now(context.Context) (time.Time, error) {
	c.calls++
	if c.expire && c.calls%2 == 0 {
		return c.now.Add(2 * time.Minute), nil
	}
	return c.now, nil
}

// fixture owns the policy source, signed test document, key, captured session and
// expected command. Saving a changed document lets the next read test whether current
// file contents still match the enrolled authority.
type fixture struct {
	source    *Source
	doc       Document
	key       ed25519.PrivateKey
	path, dir string
	command   executor.Command
	clock     *clock
	capture   *kubesession.Captured
}

func setup(t *testing.T) *fixture {
	t.Helper()
	now := time.Date(2026, 11, 7, 12, 0, 0, 0, time.UTC)
	path := t.TempDir()
	pub, key, _ := ed25519.GenerateKey(rand.Reader)
	ca := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: "test"}, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), IsCA: true, BasicConstraintsValid: true, KeyUsage: x509.KeyUsageCertSign}
	der, _ := x509.CreateCertificate(rand.Reader, ca, ca, pub, key)
	ca, _ = x509.ParseCertificate(der)
	clientPub, clientKey, _ := ed25519.GenerateKey(rand.Reader)
	client := &x509.Certificate{SerialNumber: big.NewInt(2), NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth}, KeyUsage: x509.KeyUsageDigitalSignature}
	clientDER, _ := x509.CreateCertificate(rand.Reader, client, ca, clientPub, key)
	privateDER, _ := x509.MarshalPKCS8PrivateKey(clientKey)
	write := func(name string, data []byte) string {
		p := filepath.Join(path, name)
		if os.WriteFile(p, data, 0600) != nil {
			t.Fatal("fixture write")
		}
		return p
	}
	opts := securetls.Options{CAFile: write("ca", pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: der})), CertificateFile: write("cert", pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: clientDER})), KeyFile: write("key", pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: privateDER})), ServerName: "api.fixture.test", LeafSPKIDigest: "sha256:" + strings.Repeat("f", 64)}
	c := executor.Command{Key: app.AttemptKey{Scope: app.Scope{ControlDomainID: "domain"}}, CommandRef: "command", Session: executor.Session{ID: "session", Digest: "session-digest", CredentialDigest: digest(clientDER), Capability: "mutate_owned", ClusterIdentity: "cluster", EndpointDigest: digest([]byte("https://127.0.0.1:6443")), LeafSPKIDigest: opts.LeafSPKIDigest, Profile: "direct_mtls"}}
	c.Context.Intent.Template = []byte("exact-body")
	c.Context.Expected.AllowedConfigRepositories = []string{}
	capture, err := kubesession.Capture("https://127.0.0.1:6443", opts, c.Session)
	if err != nil {
		t.Fatal(err)
	}
	root, key, _ := ed25519.GenerateKey(rand.Reader)
	r, _, _ := ed25519.GenerateKey(rand.Reader)
	a, _, _ := ed25519.GenerateKey(rand.Reader)
	doc := Document{Version: "aprime-executor-policy/v1", PolicyID: "policy", ControlDomainID: "domain", AuthorityKeyID: "root", Revision: 1, IssuedAt: now.Add(-time.Second), ExpiresAt: now.Add(time.Minute), Active: true, Command: c, BodyDigest: digest(c.Context.Intent.Template), CADigest: capture.Describe().CADigest, ServerName: opts.ServerName, Policy: KeyedPolicy{Value: executorpolicy.Policy{Session: c.Session, Release: releaseauth.Authority{PublicKeyDigest: digest(r)}, Artifact: executorpolicy.ArtifactGrant{Authority: releaseauth.Authority{PublicKeyDigest: digest(a)}}}, ReleasePublicKey: r, ArtifactPublicKey: a}}
	doc.Policy.Value.Artifact.Envelope = []byte{}
	payload, _ := json.Marshal(doc)
	dir := filepath.Join(path, "checkpoint")
	if os.Mkdir(dir, 0700) != nil {
		t.Fatal("mkdir")
	}
	state, _ := json.Marshal(Head{"policy", 1, digest(payload)})
	os.WriteFile(filepath.Join(dir, "head.json"), state, 0600)
	os.WriteFile(filepath.Join(dir, "lock"), nil, 0600)
	checkpoint, err := OpenCheckpoint(dir)
	if err != nil {
		t.Fatal(err)
	}
	clk := &clock{now: now}
	source, err := New(filepath.Join(path, "capsule"), Anchor{"policy", "domain", "root", root, now.Add(-time.Hour), now.Add(time.Hour)}, capture, clk, checkpoint)
	if err != nil {
		t.Fatal(err)
	}
	f := &fixture{source, doc, key, source.path, dir, c, clk, capture}
	f.save(t, doc)
	return f
}
func (f *fixture) save(t *testing.T, d Document) {
	t.Helper()
	payload, err := json.Marshal(d)
	if err != nil {
		t.Fatal(err)
	}
	frame, err := dsse.Sign(context.Background(), PayloadType, payload, "untrusted-hint", f.key)
	if err != nil {
		t.Fatal(err)
	}
	if os.WriteFile(f.path, frame, 0600) != nil {
		t.Fatal("write")
	}
}

func TestSignedCurrentAndDurableRollback(t *testing.T) {
	f := setup(t)
	ctx := context.Background()
	p, err := f.source.Current(ctx, f.command)
	if err != nil || len(p.Release.PublicKey) != 32 {
		t.Fatal(err)
	}
	d := f.doc
	d.Revision = 2
	f.save(t, d)
	if _, err = f.source.Current(ctx, f.command); err != nil {
		t.Fatal(err)
	}
	checkpoint, err := OpenCheckpoint(f.dir)
	if err != nil {
		t.Fatal(err)
	}
	f.source.checkpoint = checkpoint
	f.save(t, f.doc)
	if _, err = f.source.Current(ctx, f.command); err == nil {
		t.Fatal("rollback accepted after restart")
	}
	d.Active = false
	d.Revision = 3
	f.save(t, d)
	if _, err = f.source.Current(ctx, f.command); err == nil {
		t.Fatal("revocation accepted")
	}
	d.Active = true
	d.Revision = 2
	f.save(t, d)
	if _, err = f.source.Current(ctx, f.command); err == nil {
		t.Fatal("revocation rollback accepted")
	}
}

func TestForeignStaleMalformedAndForkFailClosed(t *testing.T) {
	for _, fault := range []string{"signature", "key-hint", "purpose", "domain", "command", "body", "session", "CA", "server-name", "expired", "future", "long-lease", "fork", "missing", "duplicate", "alias", "null", "unknown", "utf8", "root-reuse"} {
		t.Run(fault, func(t *testing.T) {
			f := setup(t)
			if _, err := f.source.Current(context.Background(), f.command); err != nil {
				t.Fatal("positive control: ", err)
			}
			d := f.doc
			d.Revision = 2
			command := f.command
			switch fault {
			case "purpose":
				d.Version = "observation-witness/v1"
			case "domain":
				d.ControlDomainID = "foreign"
			case "command":
				command.CommandRef = "foreign"
			case "body":
				command.Context.Intent.Template = []byte("foreign")
			case "session":
				command.Session.ID = "foreign"
			case "CA":
				d.CADigest = "foreign"
			case "server-name":
				d.ServerName = "foreign"
			case "expired":
				d.ExpiresAt = f.clock.now
			case "future":
				d.IssuedAt = f.clock.now.Add(time.Second)
			case "long-lease":
				d.ExpiresAt = d.IssuedAt.Add(121 * time.Second)
			case "fork":
				d.Revision = 1
				d.BodyDigest = "foreign"
			case "root-reuse":
				d.Policy.ReleasePublicKey = f.source.anchor.PublicKey
				d.Policy.Value.Release.PublicKeyDigest = digest(d.Policy.ReleasePublicKey)
			}
			f.save(t, d)
			if fault == "signature" {
				b, _ := os.ReadFile(f.path)
				var frame struct {
					Payload     []byte `json:"payload"`
					PayloadType string `json:"payloadType"`
					Signatures  []struct {
						Sig []byte `json:"sig"`
					} `json:"signatures"`
				}
				json.Unmarshal(b, &frame)
				frame.Signatures[0].Sig[0] ^= 1
				b, _ = json.Marshal(frame)
				os.WriteFile(f.path, b, 0600)
			}
			if fault == "key-hint" {
				_, wrong, _ := ed25519.GenerateKey(rand.Reader)
				b, _ := json.Marshal(d)
				b, _ = dsse.Sign(context.Background(), PayloadType, b, "root", wrong)
				os.WriteFile(f.path, b, 0600)
			}
			if fault == "missing" {
				os.Remove(f.path)
			}
			for _, name := range []string{"duplicate", "alias", "null", "unknown", "utf8"} {
				if fault != name {
					continue
				}
				b, _ := json.Marshal(d)
				switch name {
				case "duplicate":
					b = append([]byte(`{"Revision":99,`), b[1:]...)
				case "alias":
					b = append([]byte(`{"revision":99,`), b[1:]...)
				case "null":
					b = append([]byte(`{"Policy":null,`), b[1:]...)
				case "unknown":
					b = append([]byte(`{"Unknown":true,`), b[1:]...)
				case "utf8":
					b = append([]byte{255}, b...)
				}
				b, _ = dsse.Sign(context.Background(), PayloadType, b, "hint", f.key)
				os.WriteFile(f.path, b, 0600)
			}
			if _, err := f.source.Current(context.Background(), command); err == nil {
				t.Fatal("foreign/stale/malformed capsule accepted: " + fault)
			}
		})
	}
}

func TestRecheckTimeAndCheckpointFailureReturnNoPolicy(t *testing.T) {
	f := setup(t)
	f.clock.expire = true
	if _, err := f.source.Current(context.Background(), f.command); err == nil {
		t.Fatal("expired during verification accepted")
	}
	f = setup(t)
	os.Remove(filepath.Join(f.dir, "head.json"))
	if _, err := f.source.Current(context.Background(), f.command); err == nil {
		t.Fatal("missing floor silently initialized")
	}
}

func TestCheckpointConcurrentReadersNeverLowerFloor(t *testing.T) {
	f := setup(t)
	var wg sync.WaitGroup
	for i := 2; i <= 12; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			cp, err := OpenCheckpoint(f.dir)
			if err != nil {
				t.Error(err)
				return
			}
			sum := sha256.Sum256([]byte{byte(i)})
			_ = cp.Accept(context.Background(), Head{"policy", int64(i), "sha256:" + strings.ToLower(strings.TrimPrefix(digest(sum[:]), "sha256:"))})
		}(i)
	}
	wg.Wait()
	cp, _ := OpenCheckpoint(f.dir)
	if err := cp.Accept(context.Background(), Head{"policy", 1, digest([]byte("old"))}); err == nil {
		t.Fatal("concurrent rollback accepted")
	}
	var h Head
	b, _ := os.ReadFile(filepath.Join(f.dir, "head.json"))
	json.Unmarshal(b, &h)
	if h.Revision != 12 {
		t.Fatal(h)
	}
}

func TestCaptureDoesNotReopenReplacedFiles(t *testing.T) {
	f := setup(t)
	for _, name := range []string{"ca", "cert", "key"} {
		if os.WriteFile(filepath.Join(filepath.Dir(f.path), name), []byte("replaced"), 0600) != nil {
			t.Fatal("replace")
		}
	}
	desc := f.capture.Describe()
	endpoint, client, err := f.capture.Client(desc.Session)
	if err != nil || endpoint == "" {
		t.Fatal(err)
	}
	// Overwriting unrelated paths after construction cannot change the held TLS
	// identity; no filename is retained in Captured and no second load occurs.
	if digest(client.Certificates[0].Certificate[0]) != desc.Session.CredentialDigest {
		t.Fatal("capture/transport identity differs")
	}
	client.Certificates[0].Certificate[0][0] ^= 1
	_, again, err := f.capture.Client(desc.Session)
	if err != nil || digest(again.Certificates[0].Certificate[0]) != desc.Session.CredentialDigest {
		t.Fatal("returned TLS config mutated sealed identity")
	}
	foreign := desc.Session
	foreign.CredentialDigest = "foreign"
	if _, _, err = f.capture.Client(foreign); err == nil {
		t.Fatal("foreign credential acquired captured client")
	}
}
