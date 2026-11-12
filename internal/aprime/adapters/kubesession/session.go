// Package kubesession captures one explicit MutateOwned mTLS capability.
// It seals actual loaded credentials for policy and transport without enrolling
// a cluster, consulting kubeconfig/environment or performing network discovery.
package kubesession

import (
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/hex"
	"errors"
	"io"
	"net"
	"net/url"
	"os"
	"slices"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/adapters/i2proute"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/torroute"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/plan"
)

// ErrCapture yields no usable handle on absent, substituted or unsupported material.
var ErrCapture = errors.New("captured MutateOwned session rejected")

// Description is public metadata of the same sealed client used by transport.
// It is not enrollment, an authorization decision or proof of server RBAC.
type Description struct {
	Session              executor.Session
	CADigest, ServerName string
	NotBefore, NotAfter  time.Time
}

// Captured has no public material constructor. Capture validates an operator's
// retained session reference against actual files once; transport receives its
// cloned identity and cannot reopen different paths after policy checking.
type Captured struct {
	description Description
	endpoint    string
	route       torroute.Route
	i2p         *i2proute.Route
	identity    *tls.Config
}

// Capture reads bounded explicit files without network I/O. Reference identity
// and session digest are independently issued coordinator/bootstrap assertions;
// actual credential/endpoint/pin must agree. Signed policy validates that binding
// again, and the server still authenticates CA/name/time/SPKI at every send.
func Capture(endpoint string, options securetls.Options, reference executor.Session) (*Captured, error) {
	u, err := url.Parse(endpoint)
	if err != nil || u.Scheme != "https" || net.ParseIP(u.Hostname()) == nil || u.User != nil || (u.Path != "" && u.Path != "/") || u.RawQuery != "" || u.ForceQuery || u.Fragment != "" || u.Opaque != "" || reference.Profile != string(plan.DirectMTLS) {
		return nil, ErrCapture
	}
	u.Path, u.RawPath, u.Host = "", "", strings.ToLower(u.Host)
	if digest([]byte(u.String())) != reference.EndpointDigest {
		return nil, ErrCapture
	}
	return capture(u.String(), options, reference)
}

func capture(endpoint string, options securetls.Options, reference executor.Session) (*Captured, error) {
	if reference.Capability != "mutate_owned" || reference.ID == "" || reference.Digest == "" || reference.ClusterIdentity == "" || reference.LeafSPKIDigest != options.LeafSPKIDigest {
		return nil, ErrCapture
	}
	ca, err := read(options.CAFile)
	if err != nil {
		return nil, err
	}
	cert, err := read(options.CertificateFile)
	if err != nil {
		return nil, err
	}
	key, err := read(options.KeyFile)
	if err != nil {
		return nil, err
	}
	identity, err := securetls.FromPEM(options.ServerName, options.LeafSPKIDigest, ca, cert, key)
	if err != nil || len(identity.Certificates) != 1 || len(identity.Certificates[0].Certificate) == 0 || digest(identity.Certificates[0].Certificate[0]) != reference.CredentialDigest {
		return nil, ErrCapture
	}
	leaf, err := x509.ParseCertificate(identity.Certificates[0].Certificate[0])
	if err != nil || leaf.IsCA || !leaf.NotAfter.After(leaf.NotBefore) {
		return nil, ErrCapture
	}
	client := false
	for _, usage := range leaf.ExtKeyUsage {
		client = client || usage == x509.ExtKeyUsageClientAuth
	}
	if !client {
		return nil, ErrCapture
	}
	return &Captured{description: Description{reference, digest(ca), options.ServerName, leaf.NotBefore.UTC(), leaf.NotAfter.UTC()}, endpoint: endpoint, identity: identity}, nil
}

// Describe returns detached non-secret metadata; a zero handle gives zero data.
func (c *Captured) Describe() Description {
	if c == nil {
		return Description{}
	}
	return c.description
}

// Client is a trusted transport capability bridge, never an authorization token.
// It grants the sealed TLS client only for the exact retained session. PEP must
// still supply an opaque single-use command before any network write.
func (c *Captured) Client(expected executor.Session) (string, *tls.Config, error) {
	if expected.Profile != string(plan.DirectMTLS) {
		return "", nil, ErrCapture
	}
	return c.client(expected)
}

func (c *Captured) client(expected executor.Session) (string, *tls.Config, error) {
	if c == nil || c.identity == nil || expected != c.description.Session {
		return "", nil, ErrCapture
	}
	identity := c.identity.Clone()
	identity.RootCAs = c.identity.RootCAs.Clone()
	identity.Certificates = make([]tls.Certificate, len(c.identity.Certificates))
	for i, cert := range c.identity.Certificates {
		out := cert
		out.Certificate = make([][]byte, len(cert.Certificate))
		for j, data := range cert.Certificate {
			out.Certificate[j] = slices.Clone(data)
		}
		key, err := x509.MarshalPKCS8PrivateKey(cert.PrivateKey)
		if err != nil {
			return "", nil, ErrCapture
		}
		out.PrivateKey, err = x509.ParsePKCS8PrivateKey(key)
		if err != nil {
			return "", nil, ErrCapture
		}
		out.Leaf = nil
		out.OCSPStaple = slices.Clone(cert.OCSPStaple)
		out.SupportedSignatureAlgorithms = slices.Clone(cert.SupportedSignatureAlgorithms)
		identity.Certificates[i] = out
	}
	return c.endpoint, identity, nil
}

func read(path string) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, ErrCapture
	}
	defer f.Close()
	s, err := f.Stat()
	if err != nil || !s.Mode().IsRegular() || s.Size() > 65536 {
		return nil, ErrCapture
	}
	data, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || len(data) > 65536 {
		return nil, ErrCapture
	}
	return data, nil
}
func digest(data []byte) string {
	v := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(v[:])
}
