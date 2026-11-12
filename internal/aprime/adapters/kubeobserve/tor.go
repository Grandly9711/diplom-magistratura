package kubeobserve

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"net"
	"net/http"
	"sync/atomic"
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
	if !session.Valid() || options.LeafSPKIDigest != scope.LeafSPKIDigest || !validTarget(scope) {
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
	reader, err := newPodReader(&Reader{origin: endpoint, scope: scope}, identity, selector, clock)
	if err != nil || len(reader.client) == 0 || reader.client[0].IsCA {
		return nil, ErrRead
	}
	for _, usage := range reader.client[0].ExtKeyUsage {
		if usage == x509.ExtKeyUsageClientAuth {
			reader.tor = &torClient{route: route, tls: identity, dial: (&net.Dialer{}).DialContext}
			return reader, nil
		}
	}
	return nil, ErrRead
}

type torClient struct {
	route torroute.Route
	tls   *tls.Config
	dial  func(context.Context, string, string) (net.Conn, error)
}

// forContact allows exactly one fresh TLS dial for one charged GET. The
// transport cannot resolve the target locally, retry through a second stream
// or follow a redirect. Use the actual request context even if HTTP detaches
// the dial context.
func (c *torClient) forContact(ctx context.Context) *http.Client {
	var dialed atomic.Bool
	t := &http.Transport{
		DisableKeepAlives: true, DisableCompression: true, MaxConnsPerHost: 1,
		ResponseHeaderTimeout: 5 * time.Second,
		TLSNextProto:          map[string]func(string, *tls.Conn) http.RoundTripper{},
		DialContext:           func(context.Context, string, string) (net.Conn, error) { return nil, ErrRead },
		DialTLSContext: func(call context.Context, network, address string) (net.Conn, error) {
			if !dialed.CompareAndSwap(false, true) || network != "tcp" || ctx.Err() != nil {
				return nil, ErrRead
			}
			bounded, cancel := context.WithTimeout(ctx, 5*time.Second)
			defer cancel()
			stop := context.AfterFunc(call, cancel)
			defer stop()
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
		},
	}
	return &http.Client{Transport: t, Timeout: 10 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return ErrRead }}
}
