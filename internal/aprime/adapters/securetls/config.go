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

var ErrTrust = errors.New("explicit mTLS identity rejected")
var hash = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Options belongs to the composition root, never to a challenge or envelope.
// All files are explicit; the system root pool and environment are not consulted.
type Options struct{ CAFile, CertificateFile, KeyFile, ServerName, LeafSPKIDigest string }

// New builds a client identity from bounded explicit files. Normal TLS chain,
// name and time validation precede the additional leaf SPKI equality check.
func New(o Options) (*tls.Config, error) {
	if o.ServerName == "" || strings.TrimSpace(o.ServerName) != o.ServerName || !hash.MatchString(o.LeafSPKIDigest) {
		return nil, ErrTrust
	}
	ca, err := boundedFile(o.CAFile)
	if err != nil || len(ca) > 65536 {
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
	cert, err := boundedFile(o.CertificateFile)
	if err != nil {
		return nil, ErrTrust
	}
	key, err := boundedFile(o.KeyFile)
	if err != nil {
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
				return ErrTrust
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
