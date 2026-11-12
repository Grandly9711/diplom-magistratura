package fixture

import (
	"bufio"
	"fmt"
	"io"
	"net"
	"strconv"
	"strings"
	"time"
)

// ServeSAM checks the SAM session and Destination then forwards the opaque
// TLS stream to the real feed server. All sockets are local test fixtures.
func ServeSAM(listener *net.TCPListener, destination string, backendPort uint16, refuse bool) error {
	open := func() (*net.TCPConn, *bufio.Reader, error) {
		conn, err := listener.AcceptTCP()
		if err != nil {
			return nil, nil, err
		}
		_ = conn.SetDeadline(time.Now().Add(4 * time.Second))
		reader := bufio.NewReader(conn)
		line, err := reader.ReadString('\n')
		if err != nil || line != "HELLO VERSION MIN=3.1 MAX=3.1\n" {
			_ = conn.Close()
			return nil, nil, fmt.Errorf("wrong SAM HELLO: %q %v", line, err)
		}
		if _, err = io.WriteString(conn, "HELLO REPLY RESULT=OK VERSION=3.1\n"); err != nil {
			_ = conn.Close()
			return nil, nil, err
		}
		return conn, reader, nil
	}
	control, reader, err := open()
	if err != nil {
		return err
	}
	defer control.Close()
	line, err := reader.ReadString('\n')
	session, start := strings.CutPrefix(line, "SESSION CREATE STYLE=STREAM ID=")
	session, end := strings.CutSuffix(session, " DESTINATION=TRANSIENT\n")
	if err != nil || !start || !end || session == "" {
		return fmt.Errorf("wrong SAM session: %q %v", line, err)
	}
	if _, err = io.WriteString(control, "SESSION STATUS RESULT=OK\n"); err != nil {
		return err
	}
	stream, reader, err := open()
	if err != nil {
		return err
	}
	defer stream.Close()
	line, err = reader.ReadString('\n')
	if err != nil || line != "STREAM CONNECT ID="+session+" DESTINATION="+destination+" SILENT=false\n" {
		return fmt.Errorf("wrong SAM stream or Destination: %q %v", line, err)
	}
	if refuse {
		_, err = io.WriteString(stream, "STREAM STATUS RESULT=CANT_REACH_PEER\n")
		return err
	}
	backend := net.JoinHostPort("127.0.0.1", strconv.Itoa(int(backendPort)))
	peer, err := net.DialTimeout("tcp4", backend, time.Second)
	if err != nil {
		return err
	}
	defer peer.Close()
	_ = peer.SetDeadline(time.Now().Add(4 * time.Second))
	if _, err = io.WriteString(stream, "STREAM STATUS RESULT=OK\n"); err != nil {
		return err
	}
	sent := make(chan struct{})
	go func() {
		_, _ = io.Copy(peer, reader)
		_ = peer.(*net.TCPConn).CloseWrite()
		close(sent)
	}()
	_, _ = io.Copy(stream, peer)
	// Send EOF to the client and keep the SAM control socket open until the
	// client closes its stream. Closing control here can cut off buffered TLS.
	_ = stream.CloseWrite()
	<-sent
	return nil
}
