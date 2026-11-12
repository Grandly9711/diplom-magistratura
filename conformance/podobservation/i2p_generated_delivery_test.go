//go:build linux

package podobservation_test

import (
	"context"
	"encoding/json"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	i2pfixture "pipeline-tool/conformance/i2pacceptance/fixture"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
)

type generatedFeed struct {
	read  func(context.Context) ([]byte, error)
	calls atomic.Int32
}

func (f *generatedFeed) Read(ctx context.Context) ([]byte, error) {
	f.calls.Add(1)
	return f.read(ctx)
}

// generatedI2PTransport generates and loads a pair pinned to this test's SAM
// peer and signed stream. The socket stays reserved while Python builds the
// config, so no pin is rewritten after generation. Both peers bind loopback.
func generatedI2PTransport(t *testing.T, fixture string, scope job.Scope, floor current.Floor, policy cycle.Policy,
	read func(context.Context) ([]byte, error), refuse bool) (func(context.Context) ([]byte, error), func(int32)) {
	t.Helper()
	sam, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = sam.Close() })

	follow, err := bootstrap.ReadFollowConfig(filepath.Join(fixture, "generated", "follow.json"))
	if err != nil {
		t.Fatal(err)
	}
	peer := sam.Addr().String()
	follow.Policy, follow.Fetch.Feed.I2P.SAMAddress = policy, peer
	consumer := &follow.Fetch.Consumer
	consumer.Floor = floor
	consumer.FloorAuthority.ServiceID, consumer.FloorAuthority.IncarnationID = scope.ServiceID, scope.IncarnationID
	consumer.Verification.Trust.Outcome.State.SnapshotID = scope.SnapshotID
	seed, err := json.Marshal(follow)
	if err != nil {
		t.Fatal(err)
	}
	dir := t.TempDir()
	seedPath, generated := filepath.Join(dir, "follow-seed.json"), filepath.Join(dir, "generated")
	if err := os.WriteFile(seedPath, seed, 0600); err != nil {
		t.Fatal(err)
	}
	feedDestination := filepath.Join(fixture, "feed.b64")
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	command := exec.CommandContext(ctx, "python3", "-I", "-B", "../../conformance/i2pacceptance/check-feed-tunnel.py",
		"--feed", filepath.Join(fixture, "generated", "feed.json"), "--follow", seedPath,
		"--feed-destination", feedDestination, "--workload-destination", filepath.Join(fixture, "workload.b64"),
		"--feed-tls-dir", filepath.Join(fixture, "server-public"), "--reader-tls-dir", filepath.Join(fixture, "reader-public"),
		"--output-dir", generated)
	if output, err := command.CombinedOutput(); err != nil {
		t.Fatalf("generate loopback feed pair: %v\n%s", err, output)
	}
	server, follower, err := i2pfixture.Load(fixture, generated)
	if err != nil {
		t.Fatal(err)
	}
	exported, err := os.ReadFile(feedDestination)
	if err != nil {
		t.Fatal(err)
	}
	loaded := follower.Fetch.Consumer
	if follower.Policy != policy || follower.Fetch.Feed.I2P.SAMAddress != peer ||
		follower.Fetch.Feed.I2P.Destination != strings.TrimSpace(string(exported)) ||
		follower.SnapshotID(scope.Purpose) != scope.SnapshotID || loaded.Floor != floor ||
		loaded.FloorAuthority.ServiceID != scope.ServiceID || loaded.FloorAuthority.IncarnationID != scope.IncarnationID {
		t.Fatal("generated pair lost the enrolled job scope, floor or SAM peer")
	}
	client, err := follower.Fetch.Feed.Open(follower.SnapshotID(scope.Purpose))
	if err != nil {
		t.Fatal(err)
	}
	tls, err := securetls.Server(server.TLS)
	if err != nil {
		t.Fatal(err)
	}
	// The production listener requires a nonzero port. Reserve a free loopback
	// port briefly, preserving the generated HTTPS authority on port 443.
	reserved, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	port := uint16(reserved.Addr().(*net.TCPAddr).Port)
	_ = reserved.Close()
	feed := &generatedFeed{read: read}
	http, err := truststatehttp.OpenServer(truststatehttp.ServerOptions{
		Address: server.Address, Port: port, AuthorityPort: server.AuthorityPort,
		ServerName: server.ServerName, StreamID: server.StreamID, TLS: tls,
	}, feed)
	if err != nil {
		t.Fatal(err)
	}
	serveCtx, stop := context.WithCancel(context.Background())
	serverDone := make(chan error, 1)
	go func() { serverDone <- http.Serve(serveCtx) }()
	t.Cleanup(func() {
		stop()
		defer http.Close()
		select {
		case err := <-serverDone:
			if err != nil {
				t.Error(err)
			}
		case <-time.After(4 * time.Second):
			t.Error("local feed failed to stop")
		}
	})
	if err := sam.SetDeadline(time.Now().Add(4 * time.Second)); err != nil {
		t.Fatal(err)
	}
	samDone := make(chan error, 1)
	go func() { samDone <- i2pfixture.ServeSAM(sam, strings.TrimSpace(string(exported)), port, refuse) }()
	return client.Fetch, func(want int32) {
		t.Helper()
		select {
		case err := <-samDone:
			if err != nil {
				t.Fatalf("local SAM did not observe the expected session and Destination: %v", err)
			}
		case <-time.After(5 * time.Second):
			t.Fatal("local SAM did not finish")
		}
		if got := feed.calls.Load(); got != want {
			t.Fatalf("local mTLS feed read count = %d, want %d", got, want)
		}
	}
}
