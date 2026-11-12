package deliverydispatch

import (
	"crypto/sha256"
	"encoding/base32"
	"encoding/base64"
	"encoding/hex"
	"fmt"
	"net"
	"net/netip"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/torroute"
	"pipeline-tool/internal/aprime/application/deliveryjob"
	"pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	delivery "pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
	"pipeline-tool/internal/aprime/plan"
)

// TestI2PScheduleProfile loads the shipped examples through the actual CLI
// parsers, then checks the enrollment and independent transport pins.
func TestI2PScheduleProfile(t *testing.T) {
	follow := checkScheduleEnrollment(t, "i2p", func(feed delivery.PodFeedConfig) securetls.Options {
		return feed.I2P.TLS
	})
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

// TestTorScheduleProfile checks the deployed config readers and exact SOCKS
// route, without reading credentials or connecting to any peer.
func TestTorScheduleProfile(t *testing.T) {
	follow := checkScheduleEnrollment(t, "tor", func(feed delivery.PodFeedConfig) securetls.Options {
		return feed.Tor.TLS
	})
	feed := follow.Fetch.Feed
	tor := feed.Tor
	route, err := torroute.Parse(tor.Endpoint, tor.SOCKSAddress, tor.TLS.ServerName, tor.RouteDigest)
	if feed.Profile != plan.TorExitTLS || tor.SOCKSAddress != "10.152.152.10:9153" ||
		err != nil || route.Authority() != "feed.tor-lab.example:443" {
		t.Fatal("Tor feed must select the enrolled Lab SOCKS peer and exact HTTPS origin")
	}
	for _, pin := range []string{tor.CADigest, tor.CredentialDigest, tor.TLS.LeafSPKIDigest} {
		encoded, ok := strings.CutPrefix(pin, "sha256:")
		raw, err := hex.DecodeString(encoded)
		if !ok || err != nil || len(raw) != sha256.Size || encoded != strings.ToLower(encoded) {
			t.Fatal("Tor example needs a canonical digest for each credential pin")
		}
	}
}

// checkScheduleEnrollment checks the shared relay/worker enrollment and the
// credential paths inside the isolated Compose mounts.
func checkScheduleEnrollment(t *testing.T, name string, feedTLS func(delivery.PodFeedConfig) securetls.Options) cycle.FollowConfig {
	t.Helper()
	profile := filepath.Join("..", "..", "..", "..", "scripts", "docker-delivery", "profiles", name)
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
		t.Fatal("relay and run-next select different enrollments")
	}
	queue, worker := relay.Floor, floor.Database
	if relay.Source.User == queue.User || relay.Source.User == worker.User || queue.User == worker.User ||
		queue.Address != worker.Address || queue.Port != worker.Port || queue.Name != worker.Name ||
		queue.TLS.ServerName != worker.TLS.ServerName || queue.TLS.LeafSPKIDigest != worker.TLS.LeafSPKIDigest {
		t.Fatal("relay and run-next need separate LOGINs on the enrolled source and floor")
	}
	for mount, tls := range map[string]securetls.Options{
		"/source": relay.Source.TLS, "/queue": queue.TLS, "/floor-client": worker.TLS, "/feed": feedTLS(follow.Fetch.Feed),
	} {
		for _, file := range []string{tls.CAFile, tls.CertificateFile, tls.KeyFile} {
			if filepath.Dir(file) != mount {
				t.Fatalf("credential path %q is outside %s", file, mount)
			}
		}
	}
	if consumer.CheckpointDirectory != "/checkpoint" {
		t.Fatal("checkpoint is outside the writable mount")
	}
	return follow
}

// TestI2PPublicationProfile checks the same mounted directory and source stream
// used by the publisher, feed and independent consumer. No endpoint is opened.
func TestI2PPublicationProfile(t *testing.T) {
	feed, follow := checkPublicationEnrollment(t, "i2p")
	if feed.Address != "127.0.0.1" || feed.Port != 8444 || feed.AuthorityPort != 443 ||
		feed.ServerName != follow.Fetch.Feed.I2P.TLS.ServerName {
		t.Fatal("I2P feed must use the pinned authority on a loopback tunnel backend")
	}
}

// TestTorPublicationProfile binds the shipped feed's HTTPS authority and
// reader pin to the Tor source profile without opening a listener.
func TestTorPublicationProfile(t *testing.T) {
	feed, follow := checkPublicationEnrollment(t, "tor")
	tor := follow.Fetch.Feed.Tor
	route, err := torroute.Parse(tor.Endpoint, tor.SOCKSAddress, tor.TLS.ServerName, tor.RouteDigest)
	if follow.Fetch.Feed.Profile != plan.TorExitTLS || err != nil ||
		route.Authority() != net.JoinHostPort(feed.ServerName, strconv.Itoa(int(feed.AuthorityPort))) ||
		feed.Address != "192.0.2.44" || feed.Port != 8444 {
		t.Fatal("Tor feed must use the pinned HTTPS authority and the example ingress address")
	}
	pin, ok := strings.CutPrefix(feed.TLS.ClientSPKIDigest, "sha256:")
	raw, err := hex.DecodeString(pin)
	if !ok || err != nil || len(raw) != sha256.Size || pin != strings.ToLower(pin) ||
		feed.TLS.ClientSPKIDigest == tor.TLS.LeafSPKIDigest {
		t.Fatal("Tor feed must select a separate reader SPKI pin")
	}
}

func checkPublicationEnrollment(t *testing.T, overlay string) (delivery.ServeConfig, cycle.FollowConfig) {
	t.Helper()
	profile := filepath.Join("..", "..", "..", "..", "scripts", "docker-delivery", "profiles", overlay)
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
	feed, err := delivery.ReadServeConfig(filepath.Join(profile, "feed.json.example"))
	if err != nil {
		t.Fatal("could not decode feed server example", err)
	}
	publication := publisher.Publisher.Publisher
	if publication.OutputDirectory != "/state" || feed.Directory != publication.OutputDirectory ||
		feed.StreamID != publication.Anchor.SnapshotID || feed.StreamID != relay.Scope.SnapshotID ||
		feed.StreamID != follow.SnapshotID(outcomecurrent.Outcome) || publication.Anchor.Purpose != outcomecurrent.Outcome {
		t.Fatal("publisher, feed and delivery must use the enrolled stream and shared directory")
	}
	for _, file := range []string{feed.TLS.CAFile, feed.TLS.CertificateFile, feed.TLS.KeyFile} {
		if filepath.Dir(file) != "/feed" {
			t.Fatalf("feed credential %q is outside its own mount", file)
		}
	}
	for _, file := range []string{publication.RootPrivateKey, publication.RootPublicKey,
		publication.BaselineFile, publication.DelegationFile, publication.Database.TLS.CAFile,
		publication.Database.TLS.CertificateFile, publication.Database.TLS.KeyFile} {
		if filepath.Dir(file) != "/publisher" {
			t.Fatalf("publisher input %q is outside its own mount", file)
		}
	}
	if publication.Database.User == relay.Source.User || publication.Database.Name != relay.Source.Name ||
		publication.Database.TLS.ServerName != relay.Source.TLS.ServerName ||
		publication.Database.TLS.LeafSPKIDigest != relay.Source.TLS.LeafSPKIDigest {
		t.Fatal("publisher and relay require separate LOGINs on the same source")
	}
	return feed, follow
}
