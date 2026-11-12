package kubemutate

import (
	"context"
	"encoding/binary"
	"io"
	"net"
	"strconv"
	"time"

	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/application/executor"
)

// NewTorExitTLS binds the v2 Create transport to the sealed SOCKS/HTTPS route.
// Its mandatory authority checks the exact enrolled workload and frozen bytes
// before dialing and again before the write. Construction opens no connection.
func NewTorExitTLS(captured *kubesession.Captured, authority CreateAuthority) (*Creator, error) {
	if authority == nil {
		return nil, ErrSend
	}
	session := captured.Describe().Session
	origin, proxy, identity, err := captured.TorExitClient(session)
	if err != nil {
		return nil, ErrSend
	}
	identity.NextProtos = []string{"http/1.1"}
	return &Creator{origin: origin, identity: identity, session: session, profile: executor.TemplateBytesV2,
		authority: authority, proxy: proxy, dialProxy: (&net.Dialer{}).DialContext}, nil
}

func (c *Creator) openTorExit(ctx context.Context, address string) (net.Conn, error) {
	if c.dialProxy == nil || !c.proxy.IsValid() {
		return nil, ErrSend
	}
	host, portText, err := net.SplitHostPort(address)
	if err != nil || len(host) == 0 || len(host) > 253 {
		return nil, ErrSend
	}
	port, err := strconv.ParseUint(portText, 10, 16)
	if err != nil || port == 0 {
		return nil, ErrSend
	}
	ctx, cancel := context.WithTimeout(ctx, 5*time.Second)
	defer cancel()
	conn, err := c.dialProxy(ctx, "tcp", c.proxy.String())
	if err != nil {
		return nil, ErrSend
	}
	stop := context.AfterFunc(ctx, func() { _ = conn.Close() })
	defer stop()
	deadline, _ := ctx.Deadline()
	if conn.SetDeadline(deadline) != nil || socksConnect(conn, host, uint16(port)) != nil ||
		ctx.Err() != nil || conn.SetDeadline(time.Time{}) != nil {
		_ = conn.Close()
		return nil, ErrSend
	}
	return conn, nil
}

// socksConnect sends one SOCKS5 CONNECT with ATYP=domain, so the Lab never
// resolves the target. This dedicated listener uses no SOCKS authentication.
func socksConnect(conn io.ReadWriter, host string, port uint16) error {
	if !writeSOCKS(conn, []byte{5, 1, 0}) {
		return ErrSend
	}
	var method [2]byte
	if _, err := io.ReadFull(conn, method[:]); err != nil || method != [2]byte{5, 0} {
		return ErrSend
	}
	request := append([]byte{5, 1, 0, 3, byte(len(host))}, host...)
	request = binary.BigEndian.AppendUint16(request, port)
	if !writeSOCKS(conn, request) {
		return ErrSend
	}
	var reply [4]byte
	if _, err := io.ReadFull(conn, reply[:]); err != nil || reply[0] != 5 || reply[1] != 0 || reply[2] != 0 {
		return ErrSend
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
			return ErrSend
		}
		size = int(n[0])
	default:
		return ErrSend
	}
	// BND.ADDR/BND.PORT is reply metadata. TLS continues on this same stream.
	if _, err := io.CopyN(io.Discard, conn, int64(size+2)); err != nil {
		return ErrSend
	}
	return nil
}

func writeSOCKS(w io.Writer, b []byte) bool {
	n, err := w.Write(b)
	return err == nil && n == len(b)
}
