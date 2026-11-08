package securetls

import (
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/hex"
	"encoding/pem"
	"strings"
)

// ServerOptions is explicit transport-only provisioning for one enrolled reader.
// Client CA and leaf SPKI are independent of publisher signing roots and body
// metadata. Rotation requires a new process/config; no ambient trust is used.
type ServerOptions struct{ CAFile, CertificateFile, KeyFile, ClientSPKIDigest string }

// Server builds a TLS 1.3 server requiring actual client chain/time/clientAuth
// validation plus an exact enrolled leaf SPKI. Its private key cannot sign a
// trust-state root payload or access producer/floor stores through this API.
func Server(o ServerOptions) (*tls.Config, error) {
	if !hash.MatchString(o.ClientSPKIDigest) {
		return nil, ErrTrust
	}
	ca, err := boundedFile(o.CAFile)
	if err != nil {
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
	roots := x509.NewCertPool()
	count := 0
	for len(strings.TrimSpace(string(ca))) > 0 {
		block, rest := pem.Decode(ca)
		if block == nil || block.Type != "CERTIFICATE" || len(block.Headers) != 0 {
			return nil, ErrTrust
		}
		c, err := x509.ParseCertificate(block.Bytes)
		if err != nil || !c.IsCA {
			return nil, ErrTrust
		}
		roots.AddCert(c)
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
	return &tls.Config{MinVersion: tls.VersionTLS13, ClientAuth: tls.RequireAndVerifyClientCert, ClientCAs: roots, Certificates: []tls.Certificate{certificate}, SessionTicketsDisabled: true,
		VerifyConnection: func(s tls.ConnectionState) error {
			if len(s.VerifiedChains) == 0 || len(s.PeerCertificates) == 0 {
				return ErrTrust
			}
			actual := sha256.Sum256(s.PeerCertificates[0].RawSubjectPublicKeyInfo)
			if "sha256:"+hex.EncodeToString(actual[:]) != o.ClientSPKIDigest {
				return ErrTrust
			}
			return nil
		}}, nil
}
