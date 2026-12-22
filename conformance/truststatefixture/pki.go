// Package truststatefixture provides synthetic transport inputs for offline
// trust-state delivery tests.
package truststatefixture

import (
	"bytes"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/pem"
	"math/big"
	"os"
	"path/filepath"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
)

// PKI holds the feed and reader's test-only mTLS provisioning. Its temporary
// directory also contains a distinct reader for substitution checks.
type PKI struct {
	Dir    string
	Server securetls.ServerOptions
	Client securetls.Options
}

// NewPKI issues synthetic X.509 identities for the given feed DNS name.
// A fixture creation failure stops the test before opening sockets.
func NewPKI(t *testing.T, serverName string) *PKI {
	t.Helper()
	return newPKI(t, serverName, func(seed byte) ed25519.PrivateKey {
		return ed25519.NewKeyFromSeed(bytes.Repeat([]byte{seed}, ed25519.SeedSize))
	})
}

// NewIndependentPKI issues temporary server and reader credentials under a
// fresh CA for stands with multiple authorities. Key generation failure stops
// setup before either service starts.
func NewIndependentPKI(t *testing.T, serverName string) *PKI {
	t.Helper()
	return newPKI(t, serverName, func(_ byte) ed25519.PrivateKey {
		_, key, err := ed25519.GenerateKey(rand.Reader)
		if err != nil {
			t.Fatal(err)
		}
		return key
	})
}

func newPKI(t *testing.T, serverName string, keyFor func(byte) ed25519.PrivateKey) *PKI {
	t.Helper()
	dir := t.TempDir()
	p := &PKI{Dir: dir}
	now := time.Now().UTC()
	caKey := keyFor(81)
	ca := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: "test-feed-CA"}, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), IsCA: true, BasicConstraintsValid: true, KeyUsage: x509.KeyUsageCertSign}
	raw, err := x509.CreateCertificate(rand.Reader, ca, ca, caKey.Public(), caKey)
	if err != nil {
		t.Fatal(err)
	}
	ca, err = x509.ParseCertificate(raw)
	if err != nil {
		t.Fatal(err)
	}
	write := func(name string, b []byte) string {
		t.Helper()
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, b, 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	caPath := write("ca.pem", pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: raw}))
	for i, name := range []string{"server", "reader", "intruder"} {
		key := keyFor(byte(82 + i))
		usage := []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth}
		if i == 0 {
			usage = []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}
		}
		c := &x509.Certificate{SerialNumber: big.NewInt(int64(i + 2)), Subject: pkix.Name{CommonName: name}, DNSNames: []string{serverName}, NotBefore: now.Add(-time.Minute), NotAfter: now.Add(time.Hour), KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: usage}
		raw, err = x509.CreateCertificate(rand.Reader, c, ca, key.Public(), caKey)
		if err != nil {
			t.Fatal(err)
		}
		certPath := write(name+".pem", pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: raw}))
		private, err := x509.MarshalPKCS8PrivateKey(key)
		if err != nil {
			t.Fatal(err)
		}
		keyPath := write(name+".key", pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: private}))
		pub, err := x509.MarshalPKIXPublicKey(key.Public())
		if err != nil {
			t.Fatal(err)
		}
		pin := (trustcheckpointfile.Codec{}).Digest(pub)
		if i == 0 {
			p.Server = securetls.ServerOptions{CAFile: caPath, CertificateFile: certPath, KeyFile: keyPath}
			p.Client.ServerName = serverName
			p.Client.LeafSPKIDigest = pin
		}
		if i == 1 {
			p.Client.CAFile = caPath
			p.Client.CertificateFile = certPath
			p.Client.KeyFile = keyPath
			p.Server.ClientSPKIDigest = pin
		}
	}
	return p
}
