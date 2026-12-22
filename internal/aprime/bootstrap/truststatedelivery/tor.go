package truststatedelivery

import (
	"crypto/sha256"
	"fmt"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/torroute"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	delivery "pipeline-tool/internal/aprime/application/truststatedelivery"
)

// TorFeedConfig provisions a reader for one HTTPS origin through one numeric SOCKS peer.
// RouteDigest binds Endpoint and SOCKSAddress. CADigest hashes the exact CA file,
// CredentialDigest hashes the reader leaf's DER, and TLS contains the expected server
// name and public-key pin. The job worker checks route syntax before claiming work and
// captures credential bytes when opening the feed.
type TorFeedConfig struct {
	// Endpoint fixes the HTTPS origin and SOCKSAddress fixes the numeric proxy peer.
	// Both participate in the route digest checked when the worker loads its
	// configuration.
	Endpoint, SOCKSAddress string
	// RouteDigest binds the selected route. CADigest covers the captured CA file
	// bytes. CredentialDigest covers the local reader's leaf certificate DER and
	// changes when the certificate is reissued, even with the same key.
	RouteDigest, CADigest, CredentialDigest string
	TLS                                     securetls.Options
}

// open checks the enrolled CA digest and the exact DER digest of the local reader leaf
// before constructing the stream client. The client constructor checks the certificate's
// ClientAuth usage and validity window. An unusable reader therefore fails during Open
// before any Fetch can ask the proxy for a connection.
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
