// Package secureprofile reads operator-provisioned files and binds a client
// identity to the exact bytes used for its TLS connection.
package secureprofile

import (
	"crypto/tls"
	"crypto/x509"
	"errors"
	"io"
	"os"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
)

var errProfile = errors.New("enrolled profile or identity rejected")

// Read captures a bounded regular file. On Unix a substituted FIFO cannot
// block the type check. One open descriptor supplies the metadata and bytes.
func Read(path string, limit int64) ([]byte, error) {
	f, err := os.OpenFile(path, profileReadFlags, 0)
	if err != nil {
		return nil, errProfile
	}
	defer f.Close()
	st, err := f.Stat()
	if err != nil || !st.Mode().IsRegular() || st.Size() > limit || limit <= 0 {
		return nil, errProfile
	}
	data, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(data)) > limit {
		return nil, errProfile
	}
	return data, nil
}

// Client captures the enrolled CA and leaf before connecting. The returned
// identity also verifies the named server and its independently pinned SPKI.
func Client(o securetls.Options, caDigest, credentialDigest string, at time.Time) (*tls.Config, error) {
	const limit = 65536
	ca, err := Read(o.CAFile, limit)
	if err != nil || outcomecrypto.Digest(ca) != caDigest {
		return nil, errProfile
	}
	cert, err := Read(o.CertificateFile, limit)
	if err != nil {
		return nil, err
	}
	key, err := Read(o.KeyFile, limit)
	if err != nil {
		return nil, err
	}
	cfg, err := o.FromPEM(ca, cert, key)
	if err != nil {
		return nil, errProfile
	}
	der := cfg.Certificates[0].Certificate[0]
	leaf, err := x509.ParseCertificate(der)
	if err != nil || leaf.IsCA || !slices.Contains(leaf.ExtKeyUsage, x509.ExtKeyUsageClientAuth) ||
		at.Before(leaf.NotBefore) || !at.Before(leaf.NotAfter) || outcomecrypto.Digest(der) != credentialDigest {
		return nil, errProfile
	}
	return cfg, nil
}
