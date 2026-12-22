// Package truststatehttp transports one public stream through explicit pinned
// TLS. HTTP availability is not root trust or latest-state authority. Bootstrap
// supplies separate reader/server transport identities; no root/store key lives here.
package truststatehttp

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"io"
	"net"
	"net/http"
	"net/url"
	"regexp"
	"slices"
	"strconv"
	"time"

	"pipeline-tool/internal/aprime/adapters/i2proute"
	"pipeline-tool/internal/aprime/adapters/torroute"
	delivery "pipeline-tool/internal/aprime/application/truststatedelivery"
)

var uuid = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var dns = regexp.MustCompile(`^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`)

// ValidEndpoint checks a direct transport's numeric IP and port at configuration
// load and again when opening the client or server. It performs no DNS lookup.
func ValidEndpoint(ip string, port uint16) bool {
	p := net.ParseIP(ip)
	return port != 0 && p != nil && !p.IsUnspecified() && !p.IsMulticast()
}

func route(id string) string { return "/v1/trust-state/" + id }

// ClientOptions pins IP/port and enrolled stream. TLS must already enforce normal
// CA/name/time validation plus leaf SPKI and a reader mTLS identity. No URL/DSN,
// resolver, redirect, proxy, caller header or fallback authority is accepted.
type ClientOptions struct {
	Address  string
	Port     uint16
	StreamID string
	TLS      *tls.Config
}

// Client owns a single fixed endpoint. Every Fetch uses a fresh connection and
// complete bounded response; source errors never expose partially read bytes.
type Client struct {
	url       string
	transport *http.Transport
	client    *http.Client
}

// NewClient validates external wiring before any socket. Transport identity is
// immutable for this instance; rotation requires constructing a new client.
func NewClient(o ClientOptions) (*Client, error) {
	t := o.TLS
	if !ValidEndpoint(o.Address, o.Port) || !uuid.MatchString(o.StreamID) || !validClientTLS(t) {
		return nil, delivery.ErrDelivery
	}
	host := net.JoinHostPort(t.ServerName, strconv.Itoa(int(o.Port)))
	target := net.JoinHostPort(o.Address, strconv.Itoa(int(o.Port)))
	tr := newTransport()
	tr.TLSClientConfig = clientTLS(t)
	tr.DialContext = func(ctx context.Context, network, requested string) (net.Conn, error) {
		if network != "tcp" || requested != host {
			return nil, delivery.ErrDelivery
		}
		d := net.Dialer{Timeout: 5 * time.Second, KeepAlive: -1}
		return d.DialContext(ctx, "tcp", target)
	}
	return newClient(host, o.StreamID, tr), nil
}

// NewTorExitClient uses an enrolled SOCKS route and the feed's dedicated mTLS
// identity for one stream. It checks the reader certificate against the TLS
// clock at construction and again before each connection to the SOCKS peer.
func NewTorExitClient(target torroute.Route, streamID string, identity *tls.Config) (*Client, error) {
	host := target.Authority()
	name, _, err := net.SplitHostPort(host)
	if err != nil || !uuid.MatchString(streamID) || !validClientTLS(identity) || identity.ServerName != name ||
		len(identity.Certificates) != 1 || len(identity.Certificates[0].Certificate) == 0 {
		return nil, delivery.ErrDelivery
	}
	leaf, err := x509.ParseCertificate(identity.Certificates[0].Certificate[0])
	if err != nil || leaf.IsCA || !leaf.NotAfter.After(leaf.NotBefore) || !slices.Contains(leaf.ExtKeyUsage, x509.ExtKeyUsageClientAuth) {
		return nil, delivery.ErrDelivery
	}
	clock := identity.Time
	if clock == nil {
		clock = time.Now
	}
	readerCurrent := func() bool {
		now := clock()
		return !now.Before(leaf.NotBefore) && !now.After(leaf.NotAfter)
	}
	if !readerCurrent() {
		return nil, delivery.ErrDelivery
	}
	tr := newTransport()
	tr.TLSClientConfig = clientTLS(identity)
	dial := (&net.Dialer{}).DialContext
	tr.DialContext = func(ctx context.Context, network, requested string) (net.Conn, error) {
		if network != "tcp" || !readerCurrent() {
			return nil, delivery.ErrDelivery
		}
		return target.Dial(ctx, requested, dial)
	}
	return newClient(host, streamID, tr), nil
}

func validClientTLS(t *tls.Config) bool {
	return t != nil && !t.InsecureSkipVerify && t.RootCAs != nil && t.VerifyConnection != nil &&
		t.MinVersion >= tls.VersionTLS13 && len(t.Certificates) != 0 && len(t.ServerName) <= 253 && dns.MatchString(t.ServerName)
}

func clientTLS(t *tls.Config) *tls.Config {
	identity := t.Clone()
	identity.NextProtos = []string{"http/1.1"}
	identity.ClientSessionCache = nil
	return identity
}

// NewI2PClient binds the configured public stream to a captured SAM/TLS route.
// The reader chain must be current at Open and before the first SAM socket
// of each Fetch, including when a previously opened client is reused.
func NewI2PClient(target *i2proute.Route, streamID string) (*Client, error) {
	name := target.Describe().ServerName
	if !dns.MatchString(name) || !uuid.MatchString(streamID) || !target.ClientCurrent(time.Now()) {
		return nil, delivery.ErrDelivery
	}
	tr := newTransport()
	tr.DialTLSContext = func(ctx context.Context, network, address string) (net.Conn, error) {
		if !target.ClientCurrent(time.Now()) {
			return nil, delivery.ErrDelivery
		}
		return target.DialTLSContext(ctx, network, address)
	}
	tr.DialContext = func(context.Context, string, string) (net.Conn, error) {
		return nil, delivery.ErrDelivery
	}
	return newClient(net.JoinHostPort(name, "443"), streamID, tr), nil
}

func newTransport() *http.Transport {
	return &http.Transport{
		DisableCompression: true, DisableKeepAlives: true, MaxResponseHeaderBytes: 8192,
		TLSHandshakeTimeout: 5 * time.Second, ResponseHeaderTimeout: 5 * time.Second,
		TLSNextProto: map[string]func(string, *tls.Conn) http.RoundTripper{},
	}
}

func newClient(host, streamID string, tr *http.Transport) *Client {
	c := &Client{url: (&url.URL{Scheme: "https", Host: host, Path: route(streamID)}).String(), transport: tr}
	c.client = &http.Client{Transport: tr, Timeout: 10 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	return c
}

// Fetch makes exactly one GET of the registered route. Status/metadata do not
// authenticate state; 204/304/redirects, encoded/truncated/oversized bodies and
// timeouts fail with no bytes. Ambient proxy/cookies/credentials are unused.
func (c *Client) Fetch(ctx context.Context) ([]byte, error) {
	if c == nil || ctx.Err() != nil {
		return nil, delivery.ErrDelivery
	}
	defer c.transport.CloseIdleConnections()
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, c.url, nil)
	if err != nil {
		return nil, delivery.ErrDelivery
	}
	req.Header.Set("Accept", "application/json")
	req.Header.Set("Accept-Encoding", "identity")
	req.Header.Set("Cache-Control", "no-cache, no-store")
	res, err := c.client.Do(req)
	if err != nil {
		return nil, delivery.ErrDelivery
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK || res.Header.Get("Content-Type") != "application/json" || (res.Header.Get("Content-Encoding") != "" && res.Header.Get("Content-Encoding") != "identity") || res.ContentLength == 0 || res.ContentLength > 65536 {
		return nil, delivery.ErrDelivery
	}
	b, err := io.ReadAll(io.LimitReader(res.Body, 65537))
	if err != nil || ctx.Err() != nil || len(b) == 0 || len(b) > 65536 {
		return nil, delivery.ErrDelivery
	}
	return b, nil
}
