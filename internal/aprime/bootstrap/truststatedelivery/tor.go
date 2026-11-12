package truststatedelivery

import (
	"crypto/sha256"
	"crypto/x509"
	"fmt"
	"slices"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/torroute"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	delivery "pipeline-tool/internal/aprime/application/truststatedelivery"
)

// TorFeedConfig provisions the reader of one v2 feed through an exact HTTPS
// origin and numeric SOCKS peer. CADigest hashes the CA file, and
// CredentialDigest hashes the reader leaf DER. No workload credential or
// direct endpoint is selected from this configuration.
type TorFeedConfig struct {
	Endpoint, SOCKSAddress                  string
	RouteDigest, CADigest, CredentialDigest string
	TLS                                     securetls.Options
}

// open captures the reader's route and TLS files before the first request.
// Delivery jobs call it after claim. Pin or credential errors stop before SOCKS.
func (c TorFeedConfig) open(streamID string) (*truststatehttp.Client, error) {
	route, err := torroute.Parse(c.Endpoint, c.SOCKSAddress, c.TLS.ServerName, c.RouteDigest)
	if err != nil {
		return nil, delivery.ErrDelivery
	}
	identity, caDigest, err := securetls.Capture(c.TLS)
	if err != nil || caDigest != c.CADigest {
		return nil, delivery.ErrDelivery
	}
	der := identity.Certificates[0].Certificate[0]
	if fmt.Sprintf("sha256:%x", sha256.Sum256(der)) != c.CredentialDigest {
		return nil, delivery.ErrDelivery
	}
	leaf, err := x509.ParseCertificate(der)
	if err != nil || leaf.IsCA || !leaf.NotAfter.After(leaf.NotBefore) ||
		!slices.Contains(leaf.ExtKeyUsage, x509.ExtKeyUsageClientAuth) {
		return nil, delivery.ErrDelivery
	}
	return truststatehttp.NewTorExitClient(route, streamID, identity)
}
