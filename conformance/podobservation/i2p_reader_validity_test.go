//go:build linux

package podobservation_test

import (
	"crypto/x509"
	"errors"
	"net"
	"net/http/httptrace"
	"path/filepath"
	"sync/atomic"
	"testing"
	"testing/synctest"
	"time"

	"pipeline-tool/conformance/truststatefixture"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	delivery "pipeline-tool/internal/aprime/application/truststatedelivery"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	profile "pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
)

// localI2PFeed enrolls the actual test reader and server key in the example
// route. Its SAM address is used only by the test's transport.
func localI2PFeed(t *testing.T, feed profile.PodFeedConfig, peer string) (profile.PodFeedConfig, *x509.Certificate) {
	t.Helper()
	route := &feed.I2P
	route.SAMAddress = peer
	route.TLS = truststatefixture.NewPKI(t, route.TLS.ServerName).Client
	identity, ca, err := securetls.Capture(route.TLS)
	if err != nil {
		t.Fatal(err)
	}
	leaf, err := x509.ParseCertificate(identity.Certificates[0].Certificate[0])
	if err != nil {
		t.Fatal(err)
	}
	route.CADigest = ca
	route.CredentialDigest = outcomecrypto.Digest(leaf.Raw)
	route.RouteDigest = generatedRouteDigest(*route)
	return feed, leaf
}

// TestI2PReaderValidityBeforeSAM moves the client clock across the enrolled
// reader's validity window. A client opened while valid must recheck at Fetch.
func TestI2PReaderValidityBeforeSAM(t *testing.T) {
	config, err := cycle.ReadFollowConfig(filepath.Join("..", "..", "scripts", "docker-delivery", "profiles", "i2p", "follow.json.example"))
	if err != nil {
		t.Fatal(err)
	}
	listener, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	var accepted atomic.Int32
	done := make(chan struct{})
	go func() {
		defer close(done)
		for {
			conn, err := listener.Accept()
			if err != nil {
				return
			}
			accepted.Add(1)
			conn.Close()
		}
	}()
	defer func() {
		listener.Close()
		<-done
		got := accepted.Load()
		t.Logf("SAM TCP accepted=%d", got)
		if got != 0 {
			t.Errorf("SAM listener accepted %d connections", got)
		}
	}()
	peer := listener.Addr().String()
	feed, leaf := localI2PFeed(t, config.Fetch.Feed, peer)
	stream := config.SnapshotID(current.Outcome)
	synctest.Test(t, func(t *testing.T) {
		time.Sleep(time.Until(leaf.NotBefore.Add(-time.Second)))
		_, err := feed.Open(stream)
		t.Logf("future check=%s reader=[%s,%s) credential=%s Open=%v", time.Now().UTC(), leaf.NotBefore, leaf.NotAfter, feed.I2P.CredentialDigest, err)
		if !errors.Is(err, delivery.ErrDelivery) {
			t.Errorf("Open before NotBefore: %v", err)
		}
		time.Sleep(time.Until(leaf.NotBefore))
		client, err := feed.Open(stream)
		if err != nil {
			t.Fatal("Open at NotBefore", err)
		}
		t.Logf("Open accepted at NotBefore=%s", time.Now().UTC())
		var sam, direct, dns atomic.Int32
		ctx := httptrace.WithClientTrace(t.Context(), &httptrace.ClientTrace{
			DNSStart: func(httptrace.DNSStartInfo) { dns.Add(1) },
			ConnectStart: func(_, addr string) {
				if addr == peer {
					sam.Add(1)
				} else {
					direct.Add(1)
				}
			},
		})
		time.Sleep(time.Until(leaf.NotAfter))
		_, err = feed.Open(stream)
		t.Logf("Open at NotAfter=%s: %v", time.Now().UTC(), err)
		if !errors.Is(err, delivery.ErrDelivery) {
			t.Errorf("Open at NotAfter: %v", err)
		}
		data, err := client.Fetch(ctx)
		synctest.Wait()
		t.Logf("expired check=%s previously opened client: result=%v bytes=%d SAM=%d direct=%d DNS=%d", time.Now().UTC(), err, len(data), sam.Load(), direct.Load(), dns.Load())
		if !errors.Is(err, delivery.ErrDelivery) || len(data) != 0 || sam.Load() != 0 || direct.Load() != 0 || dns.Load() != 0 {
			t.Error("expired reader was not refused before transport")
		}
	})
}
