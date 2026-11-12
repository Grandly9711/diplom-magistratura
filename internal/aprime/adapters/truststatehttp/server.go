package truststatehttp

import (
	"context"
	"crypto/tls"
	"net"
	"net/http"
	"strconv"
	"time"

	delivery "pipeline-tool/internal/aprime/application/truststatedelivery"
)

// Reader captures one complete public publisher-file version without changing
// revision/TTL or claiming signature/latest-state assurance. It has no private
// signing/store capability and must fail closed on unavailable/malformed files.
type Reader interface {
	Read(context.Context) ([]byte, error)
}

// ServerOptions fixes one concrete bind address, registered DNS Host and stream.
// TLS requires explicit client CA/time/EKU plus enrolled leaf SPKI authentication.
// A static TLS config supplies the same trusted Time function for handshake and
// per-request chain expiry checks; nil Time selects the adapter's system clock.
type ServerOptions struct {
	Address string
	Port    uint16
	// AuthorityPort selects the exact HTTPS Host port behind a stream tunnel.
	// Zero uses the existing listener Port.
	AuthorityPort        uint16
	ServerName, StreamID string
	TLS                  *tls.Config
}

// Server owns one TLS listener and read-only handler. Open binds only after all
// options validate; caller closes it even if readiness output fails before Serve.
type Server struct {
	http     *http.Server
	listener net.Listener
}

// OpenServer binds one exact stream without opening producer/floor/signing ports.
// It serves no directory listing, dynamic path, conditional/active-state API or
// authority metadata. Merely listening is not evidence of a fresh publication.
func OpenServer(o ServerOptions, reader Reader) (*Server, error) {
	t := o.TLS
	if reader == nil || !address(o.Address) || o.Port == 0 || !uuid.MatchString(o.StreamID) || len(o.ServerName) > 253 || !dns.MatchString(o.ServerName) || t == nil || t.MinVersion < tls.VersionTLS13 || t.ClientAuth != tls.RequireAndVerifyClientCert || t.ClientCAs == nil || t.VerifyConnection == nil || len(t.Certificates) == 0 || t.GetConfigForClient != nil {
		return nil, delivery.ErrDelivery
	}
	clock := t.Time
	if clock == nil {
		clock = time.Now
	}
	config := t.Clone()
	config.Time = clock
	config.NextProtos = []string{"http/1.1"}
	config.SessionTicketsDisabled = true
	authorityPort := o.AuthorityPort
	if authorityPort == 0 {
		authorityPort = o.Port
	}
	expected := net.JoinHostPort(o.ServerName, strconv.Itoa(int(authorityPort)))
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		w.Header().Set("X-Content-Type-Options", "nosniff")
		if r.Method != http.MethodGet {
			w.Header().Set("Allow", "GET")
			http.Error(w, "method rejected", http.StatusMethodNotAllowed)
			return
		}
		if r.Host != expected || r.URL.IsAbs() || r.URL.ForceQuery || r.URL.EscapedPath() != route(o.StreamID) || r.URL.RawQuery != "" {
			http.NotFound(w, r)
			return
		}
		if !authenticatedChainCurrent(r.TLS, clock()) {
			w.Header().Set("Connection", "close")
			http.Error(w, "reader authorization expired", http.StatusForbidden)
			return
		}
		b, err := reader.Read(r.Context())
		// A read may block across leaf or CA expiry. Never release its snapshot
		// merely because the channel was authenticated before Read started.
		if !authenticatedChainCurrent(r.TLS, clock()) {
			w.Header().Set("Connection", "close")
			http.Error(w, "reader authorization expired", http.StatusForbidden)
			return
		}
		if err != nil || r.Context().Err() != nil || len(b) == 0 || len(b) > 65536 {
			http.Error(w, "publication unavailable", http.StatusServiceUnavailable)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		w.Header().Set("Content-Length", strconv.Itoa(len(b)))
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write(b)
	})
	listener, err := net.Listen("tcp", net.JoinHostPort(o.Address, strconv.Itoa(int(o.Port))))
	if err != nil {
		return nil, delivery.ErrDelivery
	}
	h := &http.Server{Handler: handler, TLSConfig: config, ReadHeaderTimeout: 3 * time.Second, ReadTimeout: 5 * time.Second, WriteTimeout: 5 * time.Second, IdleTimeout: time.Second, MaxHeaderBytes: 8192, TLSNextProto: map[string]func(*http.Server, *tls.Conn, http.Handler){}}
	return &Server{http: h, listener: tls.NewListener(listener, config)}, nil
}

// authenticatedChainCurrent rechecks only chains authenticated by TLS, not
// caller-supplied certificates or a rebuilt chain from ambient roots. At least
// one complete verified chain must be current using TLS's inclusive time bounds.
// This is expiry authorization, not new trust/SPKI enrollment or revocation data.
func authenticatedChainCurrent(state *tls.ConnectionState, now time.Time) bool {
	if state == nil || !state.HandshakeComplete || len(state.PeerCertificates) == 0 {
		return false
	}
	for _, chain := range state.VerifiedChains {
		valid := len(chain) > 0
		for _, certificate := range chain {
			if certificate == nil || now.Before(certificate.NotBefore) || now.After(certificate.NotAfter) {
				valid = false
				break
			}
		}
		if valid {
			return true
		}
	}
	return false
}

// Serve handles requests until cancellation, then bounds graceful shutdown and
// closes remaining sockets. Any unexpected listener/server failure is an error.
func (s *Server) Serve(ctx context.Context) error {
	if s == nil || ctx.Err() != nil {
		return delivery.ErrDelivery
	}
	done := make(chan struct{})
	defer close(done)
	go func() {
		select {
		case <-ctx.Done():
			c, cancel := context.WithTimeout(context.Background(), 3*time.Second)
			defer cancel()
			if s.http.Shutdown(c) != nil {
				_ = s.http.Close()
			}
		case <-done:
		}
	}()
	err := s.http.Serve(s.listener)
	if ctx.Err() != nil && err == http.ErrServerClosed {
		return nil
	}
	return delivery.ErrDelivery
}

// Close releases the listener/connections, including before Serve is started.
func (s *Server) Close() error {
	if s == nil {
		return nil
	}
	_ = s.listener.Close()
	return s.http.Close()
}
