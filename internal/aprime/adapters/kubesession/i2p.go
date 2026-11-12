package kubesession

import (
	"context"
	"net"

	"pipeline-tool/internal/aprime/adapters/i2proute"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/plan"
)

// CaptureI2PDestination seals the SAM peer and exact public Destination to a
// MutateOwned reference and the same TLS bytes that policy checks. It refuses
// substitution before any network access.
func CaptureI2PDestination(endpoint, samAddress, destination string, options securetls.Options, caDigest string, reference executor.Session) (*Captured, error) {
	if reference.Profile != string(plan.I2PDestinationTLS) || reference.Capability != "mutate_owned" ||
		reference.ID == "" || reference.Digest == "" || reference.ClusterIdentity == "" ||
		reference.LeafSPKIDigest != options.LeafSPKIDigest || endpoint != "https://"+options.ServerName {
		return nil, ErrCapture
	}
	route, err := i2proute.Capture(i2proute.Config{SAMAddress: samAddress, Destination: destination, TLS: options,
		RouteDigest: reference.EndpointDigest, CADigest: caDigest, CredentialDigest: reference.CredentialDigest})
	if err != nil {
		return nil, ErrCapture
	}
	d := route.Describe()
	return &Captured{description: Description{reference, d.CADigest, d.ServerName, d.NotBefore, d.NotAfter},
		endpoint: endpoint, i2p: route}, nil
}

// I2PDestinationClient gives the Create adapter the sealed TLS dialer for
// the same retained session. The dialer owns the SAM sockets and verifies TLS.
func (c *Captured) I2PDestinationClient(expected executor.Session) (string, func(context.Context, string, string) (net.Conn, error), error) {
	if c == nil || c.i2p == nil || expected != c.description.Session {
		return "", nil, ErrCapture
	}
	return c.endpoint, c.i2p.DialTLSContext, nil
}
