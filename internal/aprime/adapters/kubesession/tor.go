package kubesession

import (
	"crypto/tls"
	"net/netip"
	"net/url"
	"regexp"
	"strconv"
	"strings"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/plan"
)

var dnsLabel = regexp.MustCompile("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")

// CaptureTorExit seals one explicit HTTPS DNS origin, numeric SOCKS peer and
// mTLS credential under an independently enrolled MutateOwned session. It
// reads only local files and refuses mismatched route, name, pin or credentials.
// EndpointDigest hashes "aprime/tor-exit-route/v1\n" + endpoint + "\n" +
// proxyAddress using the existing sha256:<hex> representation.
func CaptureTorExit(endpoint, proxyAddress string, options securetls.Options, reference executor.Session) (*Captured, error) {
	proxy, err := netip.ParseAddrPort(proxyAddress)
	if err != nil || proxy.Port() == 0 || proxy.Addr().Zone() != "" || proxy.Addr().Is4In6() ||
		proxy.Addr().IsUnspecified() || proxy.Addr().IsMulticast() || proxy.String() != proxyAddress ||
		reference.Profile != string(plan.TorExitTLS) || !torExitOrigin(endpoint, options.ServerName) {
		return nil, ErrCapture
	}
	// The route pin includes the SOCKS peer. Pinning the HTTPS origin alone
	// would let a replacement proxy change the enrolled egress path.
	if digest([]byte("aprime/tor-exit-route/v1\n"+endpoint+"\n"+proxyAddress)) != reference.EndpointDigest {
		return nil, ErrCapture
	}
	captured, err := capture(endpoint, options, reference)
	if err != nil {
		return nil, err
	}
	captured.proxy = proxy
	return captured, nil
}

func torExitOrigin(endpoint, serverName string) bool {
	u, err := url.Parse(endpoint)
	if err != nil || u.Scheme != "https" || endpoint != "https://"+u.Host || u.Hostname() != serverName {
		return false
	}
	labels := strings.Split(serverName, ".")
	if len(labels) < 2 || len(serverName) > 253 {
		return false
	}
	for _, label := range labels {
		if !dnsLabel.MatchString(label) {
			return false
		}
	}
	last := labels[len(labels)-1]
	if last[0] < 'a' || last[0] > 'z' || last == "onion" || last == "i2p" || last == "local" || last == "localhost" {
		return false
	}
	if u.Host == serverName {
		return true
	}
	port, err := strconv.ParseUint(u.Port(), 10, 16)
	return err == nil && port != 0 && u.Host == serverName+":"+strconv.FormatUint(port, 10)
}

// TorExitClient supplies a detached TLS identity and the sealed route to the
// Tor transport only for the exact enrolled session. Dispatch still requires
// a separate opaque command from the PEP.
func (c *Captured) TorExitClient(expected executor.Session) (string, netip.AddrPort, *tls.Config, error) {
	if c == nil || expected.Profile != string(plan.TorExitTLS) || !c.proxy.IsValid() {
		return "", netip.AddrPort{}, nil, ErrCapture
	}
	endpoint, identity, err := c.client(expected)
	if err != nil {
		return "", netip.AddrPort{}, nil, err
	}
	return endpoint, c.proxy, identity, nil
}
