package truststatedelivery

import (
	"crypto/sha256"
	"fmt"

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

// open binds the validated route to the pinned CA and reader certificate.
// Delivery jobs load these files after claiming the revision.
func (c TorFeedConfig) open(route torroute.Route, streamID string) (*truststatehttp.Client, error) {
	identity, caDigest, err := securetls.Capture(c.TLS)
	if err != nil || caDigest != c.CADigest {
		return nil, delivery.ErrDelivery
	}
	der := identity.Certificates[0].Certificate[0]
	if fmt.Sprintf("sha256:%x", sha256.Sum256(der)) != c.CredentialDigest {
		return nil, delivery.ErrDelivery
	}
	return truststatehttp.NewTorExitClient(route, streamID, identity)
}
