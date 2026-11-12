package deliverydispatch

import (
	"crypto/sha256"
	"encoding/base32"
	"encoding/base64"
	"fmt"
	"net/netip"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/application/deliveryjob"
	"pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	"pipeline-tool/internal/aprime/plan"
)

// TestI2PScheduleProfile loads the shipped examples through the actual CLI
// parsers, then checks the enrollment and independent transport pins.
func TestI2PScheduleProfile(t *testing.T) {
	profile := filepath.Join("..", "..", "..", "..", "scripts", "docker-delivery", "profiles", "i2p")
	relay, err := readConfig(filepath.Join(profile, "relay.json.example"))
	if err != nil {
		t.Fatal(err)
	}
	follow, err := cycle.ReadFollowConfig(filepath.Join(profile, "follow.json.example"))
	if err != nil {
		t.Fatal(err)
	}
	consumer := follow.Fetch.Consumer
	floor := consumer.FloorAuthority
	scope := deliveryjob.Scope{ServiceID: floor.ServiceID, IncarnationID: floor.IncarnationID,
		CheckpointID: consumer.Floor.CheckpointID, EnrollmentID: consumer.Floor.EnrollmentID,
		Purpose: outcomecurrent.Outcome, SnapshotID: follow.SnapshotID(outcomecurrent.Outcome)}
	if !scope.Valid() || relay.Scope != scope {
		t.Fatal("I2P relay and run-next select different enrollments")
	}
	queue, worker := relay.Floor, floor.Database
	if relay.Source.User == queue.User || relay.Source.User == worker.User || queue.User == worker.User ||
		queue.Address != worker.Address || queue.Port != worker.Port || queue.Name != worker.Name ||
		queue.TLS.ServerName != worker.TLS.ServerName || queue.TLS.LeafSPKIDigest != worker.TLS.LeafSPKIDigest {
		t.Fatal("I2P relay and run-next need separate LOGINs on the enrolled source and floor")
	}
	for mount, tls := range map[string]securetls.Options{
		"/source": relay.Source.TLS, "/queue": queue.TLS, "/floor-client": worker.TLS, "/feed": follow.Fetch.Feed.I2P.TLS,
	} {
		for _, file := range []string{tls.CAFile, tls.CertificateFile, tls.KeyFile} {
			if filepath.Dir(file) != mount {
				t.Fatalf("I2P credential path %q is outside %s", file, mount)
			}
		}
	}
	if consumer.CheckpointDirectory != "/checkpoint" {
		t.Fatal("I2P checkpoint is outside the writable mount")
	}

	feed := follow.Fetch.Feed
	route := feed.I2P
	peer, err := netip.ParseAddrPort(route.SAMAddress)
	if feed.Profile != plan.I2PDestinationTLS || err != nil || peer.Port() == 0 || peer.String() != route.SAMAddress {
		t.Fatal("I2P feed must select an exact numeric SAM endpoint")
	}
	encoding := base64.NewEncoding("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-~").Strict()
	destination, err := encoding.DecodeString(route.Destination)
	if err != nil || encoding.EncodeToString(destination) != route.Destination {
		t.Fatal("I2P feed Destination must be full canonical Base64")
	}
	sum := sha256.Sum256(destination)
	name := strings.ToLower(base32.StdEncoding.WithPadding(base32.NoPadding).EncodeToString(sum[:])) + ".b32.i2p"
	pin := sha256.Sum256([]byte(strings.Join([]string{
		"aprime/i2p-destination-route/v1", "3.1", route.SAMAddress, route.Destination, name, route.TLS.LeafSPKIDigest,
	}, "\n")))
	if name != route.TLS.ServerName || fmt.Sprintf("sha256:%x", pin) != route.RouteDigest {
		t.Fatal("I2P feed Destination, TLS name and route digest disagree")
	}
}
