package kubeobserve

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"net"
	"time"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/torroute"
	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	pod "pipeline-tool/internal/aprime/application/podobservation"
)

// NewTorPodReader captures one distinct Observe credential and the enrolled
// Kubernetes route for the same eight charged Pod GETs. It refuses a changed
// route, trust anchor or certificate before opening any connection.
func NewTorPodReader(endpoint, proxyAddress string, options securetls.Options, scope obs.Scope, session pod.ObserveSession, caDigest string, selector pod.Selector, clock executor.Clock) (*PodReader, error) {
	if selector == nil || clock == nil || !session.Valid() || options.LeafSPKIDigest != scope.LeafSPKIDigest || !validTarget(scope) {
		return nil, ErrRead
	}
	route, err := torroute.Parse(endpoint, proxyAddress, options.ServerName, scope.EndpointDigest)
	if err != nil {
		return nil, ErrRead
	}
	identity, loadedCA, err := securetls.Capture(options)
	if err != nil || loadedCA != caDigest || digest(identity.Certificates[0].Certificate[0]) != session.CredentialDigest {
		return nil, ErrRead
	}
	identity.NextProtos = []string{"http/1.1"}
	chain, err := podClientCertificates(identity)
	if err != nil || chain[0].IsCA {
		return nil, ErrRead
	}
	for _, usage := range chain[0].ExtKeyUsage {
		if usage == x509.ExtKeyUsageClientAuth {
			dialer := &torClient{route: route, tls: identity, dial: (&net.Dialer{}).DialContext}
			return &PodReader{base: &Reader{origin: endpoint, scope: scope}, selector: selector, clock: clock,
				clientCurrent: func(at time.Time) bool { return certificatesCurrent(chain, at) },
				overlay:       &overlayClient{dialer: dialer, timeout: 10 * time.Second}}, nil
		}
	}
	return nil, ErrRead
}

// torClient opens the enrolled Kubernetes observation route through the configured SOCKS
// peer and applies the captured TLS settings to the resulting stream. The caller supplies
// the numeric dial function used by the route.
type torClient struct {
	route torroute.Route
	tls   *tls.Config
	dial  func(context.Context, string, string) (net.Conn, error)
}

// DialTLSContext bounds the SOCKS negotiation and TLS handshake with a five-second child
// context. It clones the TLS settings for each stream, closes a failed handshake and
// returns ErrRead if the route or authentication cannot complete.
func (c *torClient) DialTLSContext(ctx context.Context, _ string, address string) (net.Conn, error) {
	bounded, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	raw, err := c.route.Dial(bounded, address, c.dial)
	if err != nil {
		return nil, ErrRead
	}
	conn := tls.Client(raw, c.tls.Clone())
	if conn.HandshakeContext(bounded) != nil || bounded.Err() != nil {
		_ = conn.Close()
		return nil, ErrRead
	}
	return conn, nil
}
