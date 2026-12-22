//go:build linux

package podobservation_test

import (
	"bytes"
	"context"
	"crypto/sha256"
	"crypto/tls"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"github.com/jackc/pgx/v5/pgproto3"

	"pipeline-tool/conformance/truststatefixture"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	worker "pipeline-tool/internal/aprime/bootstrap/deliveryjob"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	profile "pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
	"pipeline-tool/internal/aprime/plan"
)

func torFeedRouteDigest(endpoint, peer string) string {
	return outcomecrypto.Digest([]byte("aprime/tor-exit-route/v1\n" + endpoint + "\n" + peer))
}

// torWorkerConfig enrolls the chosen SOCKS peer and returns the matching feed identity.
func torWorkerConfig(t *testing.T, peer string) (cycle.FollowConfig, securetls.ServerOptions) {
	t.Helper()
	template := filepath.Join("..", "..", "scripts", "docker-delivery", "profiles", "tor", "follow.json.example")
	config, err := cycle.ReadFollowConfig(template)
	if err != nil {
		t.Fatal(err)
	}
	feed := &config.Fetch.Feed.Tor
	feedPKI := truststatefixture.NewPKI(t, feed.TLS.ServerName)
	feed.TLS = feedPKI.Client
	identity, caDigest, err := securetls.Capture(feed.TLS)
	if err != nil {
		t.Fatal(err)
	}
	feed.CADigest = caDigest
	feed.CredentialDigest = fmt.Sprintf("sha256:%x", sha256.Sum256(identity.Certificates[0].Certificate[0]))
	feed.SOCKSAddress = peer
	feed.RouteDigest = torFeedRouteDigest(feed.Endpoint, feed.SOCKSAddress)
	return config, feedPKI.Server
}

// TestTorWorkerBeforeClaim invokes the worker over its usual configuration and
// pgx connection. The owned store commits one claim then disconnects so the
// positive control stops at the boundary under test.
func TestTorWorkerBeforeClaim(t *testing.T) {
	config, _ := torWorkerConfig(t, "127.0.0.1:9153")
	control := config.Fetch.Feed
	empty := control
	empty.Tor.SOCKSAddress = ""
	staleDigest := empty
	empty.Tor.RouteDigest = torFeedRouteDigest(empty.Tor.Endpoint, empty.Tor.SOCKSAddress)
	wrongDigest := control
	wrongDigest.Tor.RouteDigest = empty.Tor.RouteDigest
	t.Logf("endpoint=%s registered_peer=%s registered_digest=%s empty_peer_digest=%s",
		control.Tor.Endpoint, control.Tor.SOCKSAddress, control.Tor.RouteDigest, empty.Tor.RouteDigest)
	testWorkerRoutes(t, config, []workerRouteCase{
		{"empty_socks", empty, false},
		{"empty_socks_stale_digest", staleDigest, false},
		{"registered_socks_wrong_digest", wrongDigest, false},
		{"registered_socks", control, true},
	})
}

// TestDirectAndI2PWorkerBeforeClaim observes the same queue row through run-next
// for the numeric direct endpoint and the pinned SAM route.
func TestDirectAndI2PWorkerBeforeClaim(t *testing.T) {
	template := filepath.Join("..", "..", "scripts", "docker-delivery", "profiles", "i2p", "follow.json.example")
	config, err := cycle.ReadFollowConfig(template)
	if err != nil {
		t.Fatal(err)
	}
	sam, _ := localI2PFeed(t, config.Fetch.Feed, "127.0.0.1:7656")
	direct := profile.PodFeedConfig{Profile: plan.DirectMTLS, Address: "127.0.0.1", Port: 443, TLS: sam.I2P.TLS}
	implicit := direct
	implicit.Profile = ""
	emptyIP, emptyPort, emptyImplicit := direct, direct, implicit
	emptyIP.Address, emptyPort.Port, emptyImplicit.Address = "", 0, ""
	emptySAM, wrongPin, malformedSPKI := sam, sam, sam
	emptySAM.I2P.SAMAddress = ""
	wrongPin.I2P.RouteDigest = fmt.Sprintf("sha256:%x", sha256.Sum256([]byte("other route")))
	malformedSPKI.I2P.TLS.LeafSPKIDigest = ""
	malformedSPKI.I2P.RouteDigest = generatedRouteDigest(malformedSPKI.I2P)
	testWorkerRoutes(t, config, []workerRouteCase{
		{"direct_empty_address", emptyIP, false}, {"direct_zero_port", emptyPort, false}, {"direct_control", direct, true},
		{"implicit_empty_address", emptyImplicit, false}, {"implicit_control", implicit, true},
		{"i2p_empty_sam", emptySAM, false}, {"i2p_wrong_route_digest", wrongPin, false},
		{"i2p_malformed_spki", malformedSPKI, false}, {"i2p_control", sam, true},
	})
}

// workerRouteCase supplies a feed configuration and the expected claim outcome for one
// worker invocation. A valid route is the positive control when comparing a rejected
// route against the same queued work.
type workerRouteCase struct {
	name      string
	feed      profile.PodFeedConfig
	wantClaim bool
}

// TestJobStatusEnrollment checks the read-only entry point's shared profile
// envelope even when no transport is needed for the selected job revision.
func TestJobStatusEnrollment(t *testing.T) {
	template := filepath.Join("..", "..", "scripts", "docker-delivery", "profiles", "tor", "follow.json.example")
	config, err := cycle.ReadFollowConfig(template)
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(t.TempDir(), "status.json")
	wrong := config
	wrong.Fetch.Consumer.Verification.Version = "v1"
	writeGeneratedJSON(t, path, wrong)
	if _, err := cycle.ReadFollowStatusConfig(path); err == nil {
		t.Fatal("accepted an unrecognized consumer version for status")
	}
	writeGeneratedJSON(t, path, struct {
		cycle.FollowConfig
		UnregisteredScope string
	}{config, "other"})
	if _, err := cycle.ReadFollowStatusConfig(path); err == nil {
		t.Fatal("accepted an unknown scope field for status")
	}
}

func testWorkerRoutes(t *testing.T, config cycle.FollowConfig, cases []workerRouteCase) {
	t.Helper()
	v, initial, _, _, _, receiver := currentConsumer(t, podFixtureInput{profile: config.Fetch.Feed.Profile})
	c := &config.Fetch.Consumer
	c.Floor = receiver.Floor
	c.CheckpointDirectory = provisionDeliveryHead(t, initial.head)
	c.Verification.Trust.Outcome.State.SnapshotID = v.c.Trust.OutcomeState.SnapshotID
	checkpoint := filepath.Join(c.CheckpointDirectory, "head.json")
	before, err := os.ReadFile(checkpoint)
	if err != nil {
		t.Fatal(err)
	}
	var previous current.Head
	if err := json.Unmarshal(before, &previous); err != nil || previous.Sequence != c.Floor.Sequence {
		t.Fatal("invalid receiver checkpoint")
	}

	db := &c.FloorAuthority.Database
	dbPKI := truststatefixture.NewPKI(t, db.TLS.ServerName)
	db.TLS = dbPKI.Client
	serverTLS, err := securetls.Server(dbPKI.Server)
	if err != nil {
		t.Fatal(err)
	}
	scope := job.Scope{ServiceID: c.FloorAuthority.ServiceID, IncarnationID: c.FloorAuthority.IncarnationID,
		CheckpointID: c.Floor.CheckpointID, EnrollmentID: c.Floor.EnrollmentID, Purpose: current.Outcome,
		SnapshotID: config.SnapshotID(current.Outcome)}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			listener, err := net.Listen("tcp4", "127.0.0.1:0")
			if err != nil {
				t.Fatal(err)
			}
			defer listener.Close()
			db.Port = uint16(listener.Addr().(*net.TCPAddr).Port)
			cfg := config
			cfg.Fetch.Feed = tc.feed
			if tc.wantClaim {
				if _, err := tc.feed.Open(scope.SnapshotID); err != nil {
					t.Fatal("invalid control feed", err)
				}
			}
			path := filepath.Join(t.TempDir(), "follow.json")
			writeGeneratedJSON(t, path, cfg)
			_, configErr := cycle.ReadFollowConfig(path)
			now := time.Now().UTC()
			queued := job.Status{Scope: scope, State: "queued", EnqueuedAt: now,
				Pin: current.DeliveryPin{Purpose: scope.Purpose, SnapshotID: scope.SnapshotID, Revision: 7, Epoch: 2,
					Status: "revoked", EnvelopeDigest: fmt.Sprintf("sha256:%x", sha256.Sum256([]byte("test job"))),
					IssuedAt: now, NotAfter: now.Add(30 * time.Second)}}
			if !queued.Valid() {
				t.Fatal("invalid queued fixture")
			}
			store := workerTestStore{row: queued}
			done := make(chan error, 1)
			// The status reader and the worker use the same URL, scope and queue row.
			go func() {
				for range 2 {
					if err := store.serve(listener, serverTLS); err != nil {
						done <- err
						return
					}
				}
				done <- nil
			}()
			ctx, cancel := context.WithTimeout(t.Context(), 5*time.Second)
			defer cancel()
			var statusOutput, out bytes.Buffer
			statusErr := worker.Run(ctx, "status", path, current.Outcome, queued.Pin.Revision, &statusOutput, io.Discard)
			runErr := worker.Run(ctx, "run-next", path, current.Outcome, 0, &out, io.Discard)
			listener.Close()
			if err := <-done; err != nil {
				t.Fatal(err)
			}
			var observed job.Status
			if statusErr != nil || json.Unmarshal(statusOutput.Bytes(), &observed) != nil || observed != queued || store.explicitReads != 1 {
				t.Fatalf("status for revision %d: error=%v reads=%d state=%q", queued.Pin.Revision, statusErr, store.reads, observed.State)
			}
			after, err := os.ReadFile(checkpoint)
			if err != nil {
				t.Fatal(err)
			}
			var saved current.Head
			if err := json.Unmarshal(after, &saved); err != nil {
				t.Fatal(err)
			}
			t.Logf("store=memory/pgwire revision=%d snapshot=%s before=%s after=%s route_refused=%t status_reads=%d worker_reads=%d claims=%d receiver_before=%d receiver_after=%d checkpoint_before=%x checkpoint_after=%x",
				queued.Pin.Revision, scope.SnapshotID, queued.State, store.row.State, configErr != nil, store.explicitReads, store.reads-store.explicitReads, store.claims,
				previous.Sequence, saved.Sequence, sha256.Sum256(before), sha256.Sum256(after))
			if !errors.Is(runErr, job.ErrJob) || out.Len() != 0 || !bytes.Equal(before, after) || store.row.Scope != queued.Scope || !store.row.Pin.Equal(queued.Pin) {
				t.Fatalf("unexpected worker or receiver result: err=%v output=%q", runErr, out.String())
			}
			if !tc.wantClaim {
				if configErr == nil || store.reads != 1 || store.claims != 0 || store.row != queued {
					t.Fatal("invalid route consumed a queued job")
				}
			} else if configErr != nil || store.reads != 2 || store.claims != 1 || store.row.State != "claimed" {
				t.Fatal("registered route did not reach the control claim")
			}
		})
	}
}

// workerTestStore exposes only the two worker queries over loopback mTLS. Its
// row is test-owned memory. Dropping the claim COMMIT reply prevents transfer.
type workerTestStore struct {
	row           job.Status
	reads, claims int
	explicitReads int
}

func (s *workerTestStore) serve(listener net.Listener, config *tls.Config) error {
	raw, err := listener.Accept()
	if errors.Is(err, net.ErrClosed) {
		return nil
	}
	if err != nil {
		return err
	}
	defer raw.Close()
	if err = raw.SetDeadline(time.Now().Add(5 * time.Second)); err != nil {
		return err
	}
	initial := pgproto3.NewBackend(raw, raw)
	msg, err := initial.ReceiveStartupMessage()
	if err != nil {
		return err
	}
	if _, ok := msg.(*pgproto3.SSLRequest); !ok {
		return fmt.Errorf("expected SSLRequest, got %T", msg)
	}
	if _, err = raw.Write([]byte{'S'}); err != nil {
		return err
	}
	conn := tls.Server(raw, config)
	b := pgproto3.NewBackend(conn, conn)
	msg, err = b.ReceiveStartupMessage()
	if err != nil {
		return err
	}
	if _, ok := msg.(*pgproto3.StartupMessage); !ok {
		return fmt.Errorf("expected StartupMessage, got %T", msg)
	}
	b.Send(&pgproto3.AuthenticationOk{})
	b.Send(&pgproto3.ReadyForQuery{TxStatus: 'I'})
	if err = b.Flush(); err != nil {
		return err
	}
	var query string
	var revision string
	var pending *job.Status
	state := byte('I')
	for {
		msg, err := b.Receive()
		if err != nil {
			return err
		}
		switch m := msg.(type) {
		case *pgproto3.Query:
			switch strings.ToLower(m.String) {
			case "begin isolation level read committed":
				state = 'T'
			case "commit":
				if pending != nil {
					s.row = *pending
					return nil
				}
				state = 'I'
			case "rollback":
				pending = nil
				state = 'I'
			default:
				return fmt.Errorf("unexpected transaction %q", m.String)
			}
			b.Send(&pgproto3.CommandComplete{CommandTag: []byte(strings.ToUpper(strings.Fields(m.String)[0]))})
			b.Send(&pgproto3.ReadyForQuery{TxStatus: state})
		case *pgproto3.Parse:
			query = m.Query
			b.Send(&pgproto3.ParseComplete{})
		case *pgproto3.Bind:
			if len(m.Parameters) != 7 {
				return fmt.Errorf("unexpected worker parameters")
			}
			scope := s.row.Scope
			for i, want := range []string{scope.ServiceID, scope.IncarnationID, scope.CheckpointID,
				scope.EnrollmentID, scope.Purpose, scope.SnapshotID} {
				if string(m.Parameters[i]) != want {
					return fmt.Errorf("unexpected job selector at parameter %d", i+1)
				}
			}
			last := m.Parameters[6]
			revision = string(last)
			if len(last) == 8 && (len(m.ParameterFormatCodes) == 1 && m.ParameterFormatCodes[0] == 1 ||
				len(m.ParameterFormatCodes) == 7 && m.ParameterFormatCodes[6] == 1) {
				revision = strconv.FormatUint(binary.BigEndian.Uint64(last), 10)
			}
			b.Send(&pgproto3.BindComplete{})
		case *pgproto3.Describe:
			b.Send(&pgproto3.RowDescription{Fields: []pgproto3.FieldDescription{{Name: []byte("result"), DataTypeOID: 25, DataTypeSize: -1, TypeModifier: -1}}})
		case *pgproto3.Execute:
			var value any
			switch {
			case strings.Contains(query, "floor_api.read_delivery_job(") && (revision == "0" || revision == strconv.FormatInt(s.row.Pin.Revision, 10)):
				s.reads++
				if revision != "0" {
					s.explicitReads++
				}
				value = s.row
			case strings.Contains(query, "floor_api.claim_delivery_job(") && revision == strconv.FormatInt(s.row.Pin.Revision, 10):
				s.claims++
				claimed := s.row
				claimed.State = "claimed"
				claimed.Worker = "fixture"
				claimed.WorkerOID = 1
				claimed.PreviousSequence = 1
				claimed.ClaimedAt = time.Now().UTC()
				pending = &claimed
				value = job.Claim{Job: claimed, Token: deliveryToken}
			default:
				return fmt.Errorf("unexpected worker query %s revision %s", query, revision)
			}
			data, err := json.Marshal(value)
			if err != nil {
				return err
			}
			b.Send(&pgproto3.DataRow{Values: [][]byte{data}})
			b.Send(&pgproto3.CommandComplete{CommandTag: []byte("SELECT 1")})
		case *pgproto3.Sync:
			b.Send(&pgproto3.ReadyForQuery{TxStatus: state})
		case *pgproto3.Terminate:
			return nil
		default:
			return fmt.Errorf("unexpected pgwire message %T", msg)
		}
		if err = b.Flush(); err != nil {
			return err
		}
	}
}
