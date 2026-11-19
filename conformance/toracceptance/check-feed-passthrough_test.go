package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/conformance/truststatefixture"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	delivery "pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
)

// TestTorFeedPublicPins uses the shipped JSON shapes and independent public
// PKI. Private keys are absent from the exported certificate directories.
func TestTorFeedPublicPins(t *testing.T) {
	profile := filepath.Join("..", "..", "scripts", "docker-delivery", "profiles", "tor")
	feed, err := delivery.ReadServeConfig(filepath.Join(profile, "feed.json.example"))
	if err != nil {
		t.Fatal(err)
	}
	follow, err := cycle.ReadFollowConfig(filepath.Join(profile, "follow.json.example"))
	if err != nil {
		t.Fatal(err)
	}
	pki := truststatefixture.NewPKI(t, feed.ServerName)
	feed.TLS.ClientSPKIDigest = pki.Server.ClientSPKIDigest
	tor := &follow.Fetch.Feed.Tor
	tor.TLS.LeafSPKIDigest = pki.Client.LeafSPKIDigest

	publicFeed, publicReader := t.TempDir(), t.TempDir()
	copyPublic := func(source, destination string) []byte {
		t.Helper()
		data, err := os.ReadFile(source)
		if err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(destination, data, 0600); err != nil {
			t.Fatal(err)
		}
		return data
	}
	copyPublic(pki.Server.CertificateFile, filepath.Join(publicFeed, "server.pem"))
	copyPublic(pki.Server.CAFile, filepath.Join(publicFeed, "ca.pem"))
	ca := copyPublic(pki.Client.CAFile, filepath.Join(publicReader, "ca.pem"))
	pem := copyPublic(pki.Client.CertificateFile, filepath.Join(publicReader, "reader.pem"))
	chain, err := certificates(pem)
	if err != nil {
		t.Fatal(err)
	}
	tor.CADigest, tor.CredentialDigest = outcomecrypto.Digest(ca), outcomecrypto.Digest(chain[0].Raw)

	for _, tc := range []struct {
		name, want string
		change     func(*delivery.ServeConfig, *cycle.FollowConfig, *string)
	}{
		{name: "exact"},
		{name: "same origin", want: "distinct", change: func(_ *delivery.ServeConfig, f *cycle.FollowConfig, workload *string) {
			*workload = f.Fetch.Feed.Tor.Endpoint
		}},
		{name: "public backend", want: "loopback", change: func(f *delivery.ServeConfig, _ *cycle.FollowConfig, _ *string) {
			f.Address = "192.0.2.44"
		}},
		{name: "backend port as authority", want: "on 443", change: func(_ *delivery.ServeConfig, f *cycle.FollowConfig, _ *string) {
			tor := &f.Fetch.Feed.Tor
			tor.Endpoint += ":8444"
			tor.RouteDigest = routeDigest(tor.Endpoint, tor.SOCKSAddress)
		}},
		{name: "wrong stream", want: "enrolled", change: func(f *delivery.ServeConfig, _ *cycle.FollowConfig, _ *string) {
			f.StreamID = "b6000000-1111-1111-1111-111111111111"
		}},
		{name: "wrong server pin", want: "TLS pins", change: func(_ *delivery.ServeConfig, f *cycle.FollowConfig, _ *string) {
			f.Fetch.Feed.Tor.TLS.LeafSPKIDigest = outcomecrypto.Digest([]byte("foreign server"))
		}},
		{name: "wrong reader pin", want: "TLS pins", change: func(f *delivery.ServeConfig, _ *cycle.FollowConfig, _ *string) {
			f.TLS.ClientSPKIDigest = outcomecrypto.Digest([]byte("foreign reader"))
		}},
		{name: "wrong DER pin", want: "TLS pins", change: func(_ *delivery.ServeConfig, f *cycle.FollowConfig, _ *string) {
			f.Fetch.Feed.Tor.CredentialDigest = outcomecrypto.Digest([]byte("foreign DER"))
		}},
		{name: "wrong CA pin", want: "TLS pins", change: func(_ *delivery.ServeConfig, f *cycle.FollowConfig, _ *string) {
			f.Fetch.Feed.Tor.CADigest = outcomecrypto.Digest([]byte("foreign CA bytes"))
		}},
		{name: "wrong route pin", want: "load run-next config", change: func(_ *delivery.ServeConfig, f *cycle.FollowConfig, _ *string) {
			f.Fetch.Feed.Tor.RouteDigest = outcomecrypto.Digest([]byte("foreign route"))
		}},
		{name: "same pins but wrong DNS SAN", want: "verify feed TLS", change: func(f *delivery.ServeConfig, c *cycle.FollowConfig, _ *string) {
			f.ServerName = "foreign.fixture.test"
			tor := &c.Fetch.Feed.Tor
			tor.Endpoint, tor.TLS.ServerName = "https://"+f.ServerName, f.ServerName
			tor.RouteDigest = routeDigest(tor.Endpoint, tor.SOCKSAddress)
		}},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f, c := feed, follow
			workload := "https://api.tor-lab.example"
			if tc.change != nil {
				tc.change(&f, &c, &workload)
			}
			dir := t.TempDir()
			feedPath, followPath := filepath.Join(dir, "feed.json"), filepath.Join(dir, "follow.json")
			for path, value := range map[string]any{feedPath: f, followPath: c} {
				data, err := json.Marshal(value)
				if err != nil {
					t.Fatal(err)
				}
				if err := os.WriteFile(path, data, 0600); err != nil {
					t.Fatal(err)
				}
			}
			err := check(feedPath, followPath, workload, publicFeed, publicReader)
			if tc.want == "" {
				if err != nil {
					t.Fatal(err)
				}
			} else if err == nil || !strings.Contains(err.Error(), tc.want) {
				t.Fatalf("expected %q rejection, got %v", tc.want, err)
			}
		})
	}
}
