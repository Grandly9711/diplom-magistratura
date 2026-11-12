package deliverydispatch

import (
	"crypto/sha256"
	"encoding/base32"
	"encoding/base64"
	"fmt"
	"net/netip"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/application/deliveryjob"
	"pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	delivery "pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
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

// TestI2PPublicationProfile checks the same mounted directory and source stream
// used by the publisher, feed and independent consumer. No endpoint is opened.
func TestI2PPublicationProfile(t *testing.T) {
	profile := filepath.Join("..", "..", "..", "..", "scripts", "docker-delivery", "profiles", "i2p")
	publisher, err := cycle.ReadPublishConfig(filepath.Join(profile, "publish-until.json.example"))
	if err != nil {
		t.Fatal(err)
	}
	follow, err := cycle.ReadFollowConfig(filepath.Join(profile, "follow.json.example"))
	if err != nil {
		t.Fatal(err)
	}
	relay, err := readConfig(filepath.Join(profile, "relay.json.example"))
	if err != nil {
		t.Fatal(err)
	}
	var feed delivery.ServeConfig
	raw, err := os.ReadFile(filepath.Join(profile, "feed.json.example"))
	if err != nil || strictjson.Decode(raw, &feed, 65536) != nil {
		t.Fatal("could not decode I2P feed server example", err)
	}
	publication := publisher.Publisher.Publisher
	if publication.OutputDirectory != "/state" || feed.Directory != publication.OutputDirectory ||
		feed.StreamID != publication.Anchor.SnapshotID || feed.StreamID != relay.Scope.SnapshotID ||
		feed.StreamID != follow.SnapshotID(outcomecurrent.Outcome) || publication.Anchor.Purpose != outcomecurrent.Outcome {
		t.Fatal("I2P publisher, feed and delivery must use the enrolled stream and shared directory")
	}
	if feed.Address != "127.0.0.1" || feed.Port != 8444 || feed.AuthorityPort != 443 ||
		feed.ServerName != follow.Fetch.Feed.I2P.TLS.ServerName {
		t.Fatal("I2P feed must use the pinned authority on a loopback tunnel backend")
	}
	for _, file := range []string{feed.TLS.CAFile, feed.TLS.CertificateFile, feed.TLS.KeyFile} {
		if filepath.Dir(file) != "/feed" {
			t.Fatalf("feed credential %q is outside its own mount", file)
		}
	}
	for _, file := range []string{publication.RootPrivateKey, publication.RootPublicKey,
		publication.BaselineFile, publication.DelegationFile, publication.Database.TLS.KeyFile} {
		if filepath.Dir(file) != "/publisher" {
			t.Fatalf("publisher input %q is outside its own mount", file)
		}
	}
	if publication.Database.User == relay.Source.User || publication.Database.Name != relay.Source.Name ||
		publication.Database.TLS.ServerName != relay.Source.TLS.ServerName ||
		publication.Database.TLS.LeafSPKIDigest != relay.Source.TLS.LeafSPKIDigest {
		t.Fatal("publisher and relay require separate LOGINs on the same source")
	}
}
