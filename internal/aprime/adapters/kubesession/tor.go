package kubesession

import (
	"crypto/tls"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/torroute"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/plan"
)

// CaptureTorExit seals one explicit HTTPS DNS origin, numeric SOCKS peer and
// mTLS credential under an independently enrolled MutateOwned session. It
// reads only local files and refuses mismatched route, name, pin or credentials.
func CaptureTorExit(endpoint, proxyAddress string, options securetls.Options, reference executor.Session) (*Captured, error) {
	if reference.Profile != string(plan.TorExitTLS) {
		return nil, ErrCapture
	}
	route, err := torroute.Parse(endpoint, proxyAddress, options.ServerName, reference.EndpointDigest)
	if err != nil {
		return nil, ErrCapture
	}
	captured, err := capture(endpoint, options, reference)
	if err != nil {
		return nil, err
	}
	captured.route = route
	return captured, nil
}

// TorExitClient supplies a detached TLS identity and the sealed route to the
// Tor transport only for the exact enrolled session. Dispatch still requires
// a separate opaque command from the PEP.
func (c *Captured) TorExitClient(expected executor.Session) (string, torroute.Route, *tls.Config, error) {
	if c == nil || c.identity == nil || c.description.Session.Profile != string(plan.TorExitTLS) {
		return "", torroute.Route{}, nil, ErrCapture
	}
	endpoint, identity, err := c.client(expected)
	if err != nil {
		return "", torroute.Route{}, nil, err
	}
	return endpoint, c.route, identity, nil
}
