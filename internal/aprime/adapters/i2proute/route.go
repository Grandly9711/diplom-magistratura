// Package i2proute opens TLS to one independently pinned native I2P
// Destination through a numeric SAM peer. Operation authority belongs to the
// caller. This adapter only establishes and owns the authenticated stream.
package i2proute

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/base32"
	"encoding/base64"
	"encoding/binary"
	"errors"
	"fmt"
	"net"
	"net/netip"
	"slices"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/adapters/securetls"
)

const (
	samVersion          = "3.1"
	destinationBaseSize = 387
	maxDestinationSize  = 2048
	setupTimeout        = 30 * time.Second
)

var destinationEncoding = base64.NewEncoding("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-~").Strict()

// ErrCapture reports missing or substituted pins before any dial.
var ErrCapture = errors.New("pinned I2P route rejected")

// ErrOpen reports a refused SAM or TLS stream without returning router replies
// or credential details. Callers receive no connection on failure.
var ErrOpen = errors.New("authenticated I2P stream unavailable")

// Config contains operator-controlled SAM and mTLS settings plus independent
// pins. Destination is the canonical padded I2P Base64 of the full public
// Destination. CredentialDigest hashes the DER leaf of the client certificate.
type Config struct {
	SAMAddress, Destination                 string
	RouteDigest, CADigest, CredentialDigest string
	TLS                                     securetls.Options
}

// Description exposes public metadata from the actual loaded TLS identity for
// policy preflight. A zero route supplies no metadata.
type Description struct {
	CADigest, ServerName string
	NotBefore, NotAfter  time.Time
}

// Route is the captured I2P Destination and its explicit client identity.
// Construct it once per enrolled capability. Each call opens a fresh SAM
// session and one TLS stream. A zero Route refuses before network I/O.
type Route struct {
	peer, destination, target string
	identity                  *tls.Config
	description               Description
	clientChain               []*x509.Certificate
	dial                      func(context.Context, string, string) (net.Conn, error)
}

// ValidRoute checks the numeric SAM peer, Destination, derived TLS name and
// route pin before a worker claims a job. It requires no files or sockets.
func (c Config) ValidRoute() bool {
	peer, err := netip.ParseAddrPort(c.SAMAddress)
	if err != nil || peer.Port() == 0 || peer.Addr().IsUnspecified() || peer.Addr().IsMulticast() ||
		peer.Addr().Is4In6() || peer.Addr().Zone() != "" || peer.String() != c.SAMAddress {
		return false
	}
	name, ok := destinationName(c.Destination)
	if !ok || name != c.TLS.ServerName || !c.TLS.ValidPeerPin() {
		return false
	}
	route := strings.Join([]string{"aprime/i2p-destination-route/v1", samVersion, c.SAMAddress,
		c.Destination, name, c.TLS.LeafSPKIDigest}, "\n")
	return digest([]byte(route)) == c.RouteDigest
}

// Capture checks the route against the bytes loaded from local trust files.
// A missing or substituted route or identity fails before network I/O.
func Capture(c Config) (*Route, error) {
	if !c.ValidRoute() {
		return nil, ErrCapture
	}
	identity, ca, err := securetls.Capture(c.TLS)
	if err != nil || ca != c.CADigest {
		return nil, ErrCapture
	}
	clientDER := identity.Certificates[0].Certificate[0]
	if digest(clientDER) != c.CredentialDigest {
		return nil, ErrCapture
	}
	var chain []*x509.Certificate
	for _, der := range identity.Certificates[0].Certificate {
		cert, err := x509.ParseCertificate(der)
		if err != nil {
			return nil, ErrCapture
		}
		chain = append(chain, cert)
	}
	client := chain[0]
	if client.IsCA || !client.NotAfter.After(client.NotBefore) || !slices.Contains(client.ExtKeyUsage, x509.ExtKeyUsageClientAuth) {
		return nil, ErrCapture
	}
	identity.NextProtos = []string{"http/1.1"}
	name := c.TLS.ServerName
	return &Route{peer: c.SAMAddress, destination: c.Destination, target: net.JoinHostPort(name, "443"),
		identity: identity, description: Description{ca, name, client.NotBefore.UTC(), client.NotAfter.UTC()},
		clientChain: chain, dial: (&net.Dialer{}).DialContext}, nil
}

// Describe returns the exact CA digest, TLS name and client certificate window
// captured with this route. It exposes no private credential material.
func (r *Route) Describe() Description {
	if r == nil {
		return Description{}
	}
	return r.description
}

// ClientCurrent checks the captured client chain at the caller's trusted time.
// Witness samples its primary clock before and after each contact.
func (r *Route) ClientCurrent(at time.Time) bool {
	if r == nil || at.IsZero() || len(r.clientChain) == 0 {
		return false
	}
	for _, cert := range r.clientChain {
		if at.Before(cert.NotBefore) || !at.Before(cert.NotAfter) {
			return false
		}
	}
	return true
}

func destinationName(encoded string) (string, bool) {
	if len(encoded) < destinationEncoding.EncodedLen(destinationBaseSize) || len(encoded) > destinationEncoding.EncodedLen(maxDestinationSize) {
		return "", false
	}
	raw, err := destinationEncoding.DecodeString(encoded)
	if err != nil || len(raw) < destinationBaseSize || len(raw) > maxDestinationSize || destinationEncoding.EncodeToString(raw) != encoded {
		return "", false
	}
	// Public encryption and signing key fields take 384 bytes. The following
	// certificate header carries a type byte and an unsigned payload length.
	if int(binary.BigEndian.Uint16(raw[385:387])) != len(raw)-destinationBaseSize {
		return "", false
	}
	hash := sha256.Sum256(raw)
	label := base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(hash[:])
	return strings.ToLower(label) + ".b32.i2p", true
}

func digest(raw []byte) string {
	return fmt.Sprintf("sha256:%x", sha256.Sum256(raw))
}

// DialTLSContext accepts only TCP to the captured .b32.i2p HTTPS authority.
// It dials SAM twice, keeps the STREAM session's control socket alive, then
// verifies TLS over that stream. The returned TLS connection owns
// both sockets. Setup is bounded by ctx and the caller must close on success.
func (r *Route) DialTLSContext(ctx context.Context, network, address string) (net.Conn, error) {
	if r == nil || r.identity == nil || network != "tcp" || address != r.target || ctx.Err() != nil {
		return nil, ErrOpen
	}
	setup, cancel := context.WithTimeout(ctx, setupTimeout)
	defer cancel()
	control, err := r.openSAM(setup)
	if err != nil {
		return nil, ErrOpen
	}
	opened := false
	defer func() {
		control.stop()
		if !opened {
			_ = control.Close()
		}
	}()

	id := rand.Text()
	if _, ok := control.command("SESSION CREATE STYLE=STREAM ID="+id+" DESTINATION=TRANSIENT", "SESSION STATUS ", "DESTINATION"); !ok {
		return nil, ErrOpen
	}
	stream, err := r.openSAM(setup)
	if err != nil {
		return nil, ErrOpen
	}
	session := &sessionConn{Conn: stream, control: control}
	defer func() {
		stream.stop()
		if !opened {
			_ = session.Close()
		}
	}()
	if _, ok := stream.command("STREAM CONNECT ID="+id+" DESTINATION="+r.destination+" SILENT=false", "STREAM STATUS ", ""); !ok {
		return nil, ErrOpen
	}
	go session.watchControl()
	client := tls.Client(session, r.identity.Clone())
	if client.HandshakeContext(setup) != nil || !control.release() || !stream.release() || setup.Err() != nil {
		return nil, ErrOpen
	}
	opened = true
	return client, nil
}
