// Package torroute seals and opens the shared Tor exit route. Callers separately
// enforce their own session, TLS trust, HTTP method and request authority.
package torroute

import (
	"context"
	"crypto/sha256"
	"encoding/binary"
	"errors"
	"fmt"
	"io"
	"net"
	"net/netip"
	"net/url"
	"regexp"
	"strconv"
	"strings"
	"time"
)

var errRoute = errors.New("pinned Tor exit route refused")
var dnsLabel = regexp.MustCompile("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")

// Route binds a canonical HTTPS DNS origin and one numeric SOCKS peer. A zero
// value cannot dial. It contains neither TLS credentials nor API permissions.
type Route struct {
	target, host string
	port         uint16
	proxy        netip.AddrPort
}

// Parse verifies an externally enrolled route digest before any I/O. The digest
// hashes "aprime/tor-exit-route/v1\n" + endpoint + "\n" + proxyAddress.
func Parse(endpoint, proxyAddress, serverName, endpointDigest string) (Route, error) {
	proxy, err := netip.ParseAddrPort(proxyAddress)
	if err != nil || proxy.Port() == 0 || proxy.Addr().Zone() != "" || proxy.Addr().Is4In6() ||
		proxy.Addr().IsUnspecified() || proxy.Addr().IsMulticast() || proxy.String() != proxyAddress ||
		!torExitOrigin(endpoint, serverName) ||
		fmt.Sprintf("sha256:%x", sha256.Sum256([]byte("aprime/tor-exit-route/v1\n"+endpoint+"\n"+proxyAddress))) != endpointDigest {
		return Route{}, errRoute
	}
	u, _ := url.Parse(endpoint)
	port := uint64(443)
	if u.Port() != "" {
		port, _ = strconv.ParseUint(u.Port(), 10, 16)
	}
	return Route{target: net.JoinHostPort(serverName, strconv.FormatUint(port, 10)), host: serverName, port: uint16(port), proxy: proxy}, nil
}

// Authority returns the enrolled HTTPS host and port without opening a stream.
// An uninitialized route has no authority.
func (r Route) Authority() string { return r.target }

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

// Dial opens one bounded SOCKS5 stream to the enrolled HTTPS authority. The
// caller supplies the TCP dialer for the numeric SOCKS peer and owns TLS.
func (r Route) Dial(ctx context.Context, address string, dial func(context.Context, string, string) (net.Conn, error)) (net.Conn, error) {
	if dial == nil || !r.proxy.IsValid() || address != r.target {
		return nil, errRoute
	}
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	conn, err := dial(ctx, "tcp", r.proxy.String())
	if err != nil {
		return nil, errRoute
	}
	stop := context.AfterFunc(ctx, func() { _ = conn.Close() })
	defer stop()
	deadline, _ := ctx.Deadline()
	if conn.SetDeadline(deadline) != nil || socksConnect(conn, r.host, r.port) != nil ||
		ctx.Err() != nil || conn.SetDeadline(time.Time{}) != nil {
		_ = conn.Close()
		return nil, errRoute
	}
	return conn, nil
}

// socksConnect sends one SOCKS5 CONNECT with ATYP=domain, so the Lab never
// resolves the target. This dedicated listener uses no SOCKS authentication.
func socksConnect(conn io.ReadWriter, host string, port uint16) error {
	if !writeSOCKS(conn, []byte{5, 1, 0}) {
		return errRoute
	}
	var method [2]byte
	if _, err := io.ReadFull(conn, method[:]); err != nil || method != [2]byte{5, 0} {
		return errRoute
	}
	request := append([]byte{5, 1, 0, 3, byte(len(host))}, host...)
	request = binary.BigEndian.AppendUint16(request, port)
	if !writeSOCKS(conn, request) {
		return errRoute
	}
	var reply [4]byte
	if _, err := io.ReadFull(conn, reply[:]); err != nil || reply[0] != 5 || reply[1] != 0 || reply[2] != 0 {
		return errRoute
	}
	var size int
	switch reply[3] {
	case 1:
		size = 4
	case 4:
		size = 16
	case 3:
		var n [1]byte
		if _, err := io.ReadFull(conn, n[:]); err != nil || n[0] == 0 {
			return errRoute
		}
		size = int(n[0])
	default:
		return errRoute
	}
	// BND.ADDR/BND.PORT is reply metadata. TLS continues on this same stream.
	if _, err := io.CopyN(io.Discard, conn, int64(size+2)); err != nil {
		return errRoute
	}
	return nil
}

func writeSOCKS(w io.Writer, b []byte) bool {
	n, err := w.Write(b)
	return err == nil && n == len(b)
}
