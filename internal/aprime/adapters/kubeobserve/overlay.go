package kubeobserve

import (
	"context"
	"crypto/tls"
	"net"
	"net/http"
	"sync/atomic"
	"time"
)

// tlsDialer establishes an authenticated connection for an observation request using the
// enrolled overlay route. Returning an error prevents the HTTP transport from treating a
// failed handshake as a usable stream.
type tlsDialer interface {
	DialTLSContext(context.Context, string, string) (net.Conn, error)
}

// overlayClient combines the selected TLS dialer with the observation request timeout.
// The resulting HTTP client sends Kubernetes reads over that route with the original
// HTTPS authority.
type overlayClient struct {
	dialer  tlsDialer
	timeout time.Duration
}

// forContact permits one TLS dial for a charged GET. The actual request
// context limits I/O even when HTTP detaches its dial context.
func (c *overlayClient) forContact(ctx context.Context) *http.Client {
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
			bounded, cancel := context.WithTimeout(ctx, c.timeout)
			defer cancel()
			stop := context.AfterFunc(call, cancel)
			defer stop()
			return c.dialer.DialTLSContext(bounded, network, address)
		},
	}
	return &http.Client{Transport: t, Timeout: c.timeout, CheckRedirect: func(*http.Request, []*http.Request) error { return ErrRead }}
}
