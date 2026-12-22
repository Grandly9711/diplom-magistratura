// Package securetls creates explicit mTLS clients without ambient trust stores
// or credentials. Connections require normal chain/name/time verification and
// the registered leaf SPKI pin. Rotation requires a new explicit configuration.
package securetls

import (
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/hex"
	"encoding/pem"
	"errors"
	"io"
	"os"
	"regexp"
	"strings"
)

// ErrTrust identifies a rejected TLS configuration, credential or peer check. A server
// SPKI mismatch also matches this error category and can be identified more
// specifically by a handshake observer.
var ErrTrust = errors.New("explicit mTLS identity rejected")

// serverPinMismatch identifies the post-verification pin check in a handshake
// trace. Existing callers can still match the enclosing ErrTrust category.
type serverPinMismatch struct{}

// Error identifies a mismatch between the presented server public key and the enrolled
// SPKI digest. The message carries no certificate bytes or private material.
func (serverPinMismatch) Error() string { return ErrTrust.Error() + ": server SPKI mismatch" }

// Unwrap maps the specific server-key mismatch into the general ErrTrust category so
// callers can handle either level of TLS refusal.
func (serverPinMismatch) Unwrap() error { return ErrTrust }

// ServerSPKIMismatch marks the specific refusal for diagnostic observers.
func (serverPinMismatch) ServerSPKIMismatch() {}

var hash = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Options holds the composition root's TLS client inputs. CAFile supplies the trust
// roots, CertificateFile and KeyFile supply the local identity, and ServerName plus
// LeafSPKIDigest identify the expected remote server. [Options.FromPEM] applies the
// optional hybrid key-exchange requirement to the captured credentials. Certificate
// verification uses the explicitly supplied roots.
type Options struct {
	CAFile, CertificateFile, KeyFile, ServerName, LeafSPKIDigest string
	// RequireHybridKeyExchange restricts this connection to TLS 1.3 groups
	// combining ECDHE and ML-KEM. The default uses Go's negotiated groups.
	RequireHybridKeyExchange bool `json:",omitempty"`
}

// ValidPeerPin checks the configured name and SHA-256 pin format without
// opening identity files. The TLS handshake verifies the peer's actual SPKI.
func (o Options) ValidPeerPin() bool {
	return o.ServerName != "" && strings.TrimSpace(o.ServerName) == o.ServerName && hash.MatchString(o.LeafSPKIDigest)
}

// New builds a client identity from bounded explicit files. Normal TLS chain,
// name and time validation precede the additional leaf SPKI equality check.
func New(o Options) (*tls.Config, error) {
	identity, _, err := Capture(o)
	return identity, err
}

// Capture returns the client identity and digest of the exact CA bytes it
// loaded. Callers can match qualification without reopening the CA path.
func Capture(o Options) (*tls.Config, string, error) {
	if !o.ValidPeerPin() {
		return nil, "", ErrTrust
	}
	ca, err := boundedFile(o.CAFile)
	if err != nil {
		return nil, "", ErrTrust
	}
	cert, err := boundedFile(o.CertificateFile)
	if err != nil {
		return nil, "", ErrTrust
	}
	key, err := boundedFile(o.KeyFile)
	if err != nil {
		return nil, "", ErrTrust
	}
	identity, err := o.FromPEM(ca, cert, key)
	if err != nil {
		return nil, "", err
	}
	digest := sha256.Sum256(ca)
	return identity, "sha256:" + hex.EncodeToString(digest[:]), nil
}

// FromPEM binds the captured credential bytes to the operator's server and
// key-exchange policy. A peer offering only classical groups cannot complete
// a hybrid-required handshake or receive the HTTP request.
func (o Options) FromPEM(ca, cert, key []byte) (*tls.Config, error) {
	cfg, err := FromPEM(o.ServerName, o.LeafSPKIDigest, ca, cert, key)
	if err != nil {
		return nil, err
	}
	if o.RequireHybridKeyExchange {
		cfg.CurvePreferences = []tls.CurveID{tls.X25519MLKEM768, tls.SecP256r1MLKEM768, tls.SecP384r1MLKEM1024}
	}
	return cfg, nil
}

// FromPEM builds the same explicit identity from already captured bounded bytes.
// Capability adapters use it to bind metadata and transport to one file read,
// instead of hashing one credential then reopening a potentially rotated path.
// Caller owns the buffers and must not mutate them during this call.
func FromPEM(serverName, leafSPKIDigest string, ca, cert, key []byte) (*tls.Config, error) {
	o := Options{ServerName: serverName, LeafSPKIDigest: leafSPKIDigest}
	if !o.ValidPeerPin() {
		return nil, ErrTrust
	}
	if len(ca) > 65536 || len(cert) > 65536 || len(key) > 65536 {
		return nil, ErrTrust
	}
	roots := x509.NewCertPool()
	count := 0
	for len(strings.TrimSpace(string(ca))) > 0 {
		block, rest := pem.Decode(ca)
		if block == nil || block.Type != "CERTIFICATE" || len(block.Headers) != 0 {
			return nil, ErrTrust
		}
		certificate, err := x509.ParseCertificate(block.Bytes)
		if err != nil || !certificate.IsCA {
			return nil, ErrTrust
		}
		roots.AddCert(certificate)
		count++
		ca = rest
	}
	if count == 0 {
		return nil, ErrTrust
	}
	certificate, err := tls.X509KeyPair(cert, key)
	if err != nil {
		return nil, ErrTrust
	}
	return &tls.Config{MinVersion: tls.VersionTLS13, ServerName: o.ServerName, RootCAs: roots, Certificates: []tls.Certificate{certificate},
		VerifyConnection: func(state tls.ConnectionState) error {
			if len(state.VerifiedChains) == 0 || len(state.PeerCertificates) == 0 {
				return ErrTrust
			}
			actual := sha256.Sum256(state.PeerCertificates[0].RawSubjectPublicKeyInfo)
			if "sha256:"+hex.EncodeToString(actual[:]) != o.LeafSPKIDigest {
				return serverPinMismatch{}
			}
			return nil
		}}, nil
}

func boundedFile(path string) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, ErrTrust
	}
	defer f.Close()
	st, err := f.Stat()
	if err != nil || !st.Mode().IsRegular() || st.Size() > 65536 {
		return nil, ErrTrust
	}
	data, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || len(data) > 65536 {
		return nil, ErrTrust
	}
	return data, nil
}
