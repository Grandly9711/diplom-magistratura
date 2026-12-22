//go:build linux

package truststatedelivery_test

import (
	"context"
	"crypto/tls"
	"fmt"
	"net"
	"net/http"
	"net/http/httptest"
	"net/http/httptrace"
	"sync/atomic"
	"testing"

	"pipeline-tool/conformance/truststatefixture"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
)

// TestFeedKeyExchange records the negotiated group at both ends of a real
// loopback feed GET. The same reader, server certificate and HTTP handler
// are used for the default profile and the operator's hybrid-only profile.
func TestFeedKeyExchange(t *testing.T) {
	pki := truststatefixture.NewIndependentPKI(t, "feed.fixture.test")
	for _, tc := range []struct {
		name    string
		curve   tls.CurveID
		require bool
		accept  bool
	}{
		{"default-hybrid", tls.X25519MLKEM768, false, true},
		{"default-classical", tls.X25519, false, true},
		{"required-hybrid", tls.X25519MLKEM768, true, true},
		{"required-p256-hybrid", tls.SecP256r1MLKEM768, true, true},
		{"required-p384-hybrid", tls.SecP384r1MLKEM1024, true, true},
		{"required-classical", tls.X25519, true, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			options := pki.Client
			options.RequireHybridKeyExchange = tc.require
			var requests, serverGroup, clientGroup atomic.Uint32
			var handshakeFailed atomic.Bool
			server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.Method != http.MethodGet || r.TLS == nil || r.TLS.Version != tls.VersionTLS13 {
					t.Error("expected a TLS 1.3 GET")
					return
				}
				requests.Add(1)
				serverGroup.Store(uint32(r.TLS.CurveID))
				w.Header().Set("Content-Type", "application/json")
				fmt.Fprint(w, "{}")
			}))
			var err error
			server.TLS, err = securetls.Server(pki.Server)
			if err != nil {
				t.Fatal(err)
			}
			server.TLS.CurvePreferences = []tls.CurveID{tc.curve}
			server.StartTLS()
			defer server.Close()

			addr := server.Listener.Addr().(*net.TCPAddr)
			feed := truststatedelivery.PodFeedConfig{Address: addr.IP.String(), Port: uint16(addr.Port), TLS: options}
			client, err := feed.Open("11111111-1111-4111-8111-111111111111")
			if err != nil {
				t.Fatal(err)
			}
			trace := &httptrace.ClientTrace{TLSHandshakeDone: func(s tls.ConnectionState, err error) {
				if err == nil {
					clientGroup.Store(uint32(s.CurveID))
				} else {
					handshakeFailed.Store(true)
				}
			}}
			body, err := client.Fetch(httptrace.WithClientTrace(context.Background(), trace))
			t.Logf("client_group=%v server_group=%v GET=%d body_bytes=%d handshake_failed=%v", tls.CurveID(clientGroup.Load()), tls.CurveID(serverGroup.Load()), requests.Load(), len(body), handshakeFailed.Load())
			if tc.accept {
				if err != nil || string(body) != "{}" || requests.Load() != 1 || clientGroup.Load() != uint32(tc.curve) || serverGroup.Load() != uint32(tc.curve) {
					t.Fatalf("expected a confirmed exchange on %v: %v", tc.curve, err)
				}
			} else if err == nil || len(body) != 0 || requests.Load() != 0 || clientGroup.Load() != 0 || !handshakeFailed.Load() {
				t.Fatal("classical-only peer completed a hybrid-required request")
			}
		})
	}
}
