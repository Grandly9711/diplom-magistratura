package i2proute

import (
	"bufio"
	"context"
	"io"
	"net"
	"strings"
	"sync"
	"time"
)

const maxReply = 4096

// samSocket owns one cancellable setup socket and preserves bytes buffered
// beyond the final SAM status line for the TLS reader.
type samSocket struct {
	net.Conn
	reader *bufio.Reader
	stop   func() bool
}

func (r *Route) openSAM(ctx context.Context) (*samSocket, error) {
	conn, err := r.dial(ctx, "tcp", r.peer)
	if err != nil {
		return nil, ErrOpen
	}
	socket := &samSocket{
		Conn: conn, reader: bufio.NewReaderSize(conn, maxReply),
		stop: context.AfterFunc(ctx, func() { _ = conn.Close() }),
	}
	deadline, _ := ctx.Deadline()
	if conn.SetDeadline(deadline) == nil {
		version, ok := socket.command("HELLO VERSION MIN="+samVersion+" MAX="+samVersion, "HELLO REPLY ", "VERSION")
		if ok && version == samVersion {
			return socket, nil
		}
	}
	socket.stop()
	_ = conn.Close()
	return nil, ErrOpen
}

// Read consumes bytes through the reader that parsed the SAM reply. This preserves stream
// bytes already buffered alongside the handshake when the socket is handed to its caller.
func (s *samSocket) Read(buf []byte) (int, error) { return s.reader.Read(buf) }

func (s *samSocket) release() bool {
	return s.stop() && s.SetDeadline(time.Time{}) == nil
}

// command accepts a bounded success frame with one RESULT and at most the
// permitted extra field. Error text and session private material stay local.
func (s *samSocket) command(request, prefix, extraKey string) (string, bool) {
	line := request + "\n"
	if n, err := io.WriteString(s.Conn, line); err != nil || n != len(line) {
		return "", false
	}
	reply, err := s.reader.ReadSlice('\n')
	if err != nil {
		return "", false
	}
	body := strings.TrimSuffix(strings.TrimSuffix(string(reply), "\n"), "\r")
	for i := range len(body) {
		if body[i] < ' ' || body[i] > '~' {
			return "", false
		}
	}
	fields, ok := strings.CutPrefix(body, prefix)
	if !ok {
		return "", false
	}
	var result, extra string
	for _, field := range strings.Fields(fields) {
		key, value, ok := strings.Cut(field, "=")
		if !ok || key == "" || value == "" {
			return "", false
		}
		switch {
		case key == "RESULT" && result == "":
			result = value
		case key == extraKey && extra == "":
			extra = value
		default:
			return "", false
		}
	}
	return extra, result == "OK"
}

// sessionConn lets crypto/tls own the data socket and the SAM session together.
// Unexpected control traffic or EOF invalidates the data stream.
type sessionConn struct {
	net.Conn
	control *samSocket
	once    sync.Once
	err     error
}

// Close releases the data stream and its associated SAM control connection exactly once.
// Repeated calls return the recorded stream-close result.
func (c *sessionConn) Close() error {
	c.once.Do(func() {
		c.err = c.Conn.Close()
		_ = c.control.Close()
	})
	return c.err
}

func (c *sessionConn) watchControl() {
	_, _ = c.control.reader.ReadByte()
	_ = c.Close()
}
