//go:build linux

package podobservation_test

import (
	"bytes"
	"context"
	"encoding/gob"
	"encoding/json"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"sync/atomic"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	"pipeline-tool/internal/aprime/adapters/truststatecrypto"
	"pipeline-tool/internal/aprime/adapters/truststatefile"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	historical "pipeline-tool/internal/aprime/application/podoutcomeverify"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
	"pipeline-tool/internal/aprime/plan"
)

func openTimelineConsumer(t *testing.T, path string, remote *deliveryLedger, ports current.PodPorts, cfg current.PodConfig) *current.PodService {
	t.Helper()
	local, err := trustcheckpointfile.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	ports.Store, err = fence.New(local, remote, trustcheckpointfile.Codec{}, fence.Pin{ServiceID: remote.floor.ServiceID,
		IncarnationID: remote.floor.IncarnationID, Minimum: cfg.Floor})
	if err != nil {
		t.Fatal(err)
	}
	service, err := current.NewPod(ports, cfg)
	if err != nil {
		t.Fatal(err)
	}
	return service
}

// The restarted process gets its public enrollment and the modeled remote
// authority separately from the cache path. No signing keys cross this boundary.
type timelineRestart struct {
	Cache    string
	Config   current.PodConfig
	Expected historical.Expected
	Envelope []byte
	Remote   fence.Record
	At       time.Time
}

// timelineRestartResult records a restarted verifier's process ID, current-trust outcome,
// refusal and checkpoint advances. The timeline compares these observations after a
// previously accepted revocation or restoration of older local data.
type timelineRestartResult struct {
	PID          int
	CurrentTrust bool
	Refused      bool
	Advances     int
}

const timelineChild = "APRIME_TEST_TRUST_TIMELINE_CHILD"

func runTimelineChild(t *testing.T) {
	t.Helper()
	var input timelineRestart
	if err := gob.NewDecoder(os.Stdin).Decode(&input); err != nil {
		t.Fatal(err)
	}
	remote := &deliveryLedger{floor: input.Remote, now: input.At}
	ports := current.PodPorts{Clock: &consumerTime{now: input.At}, Codec: trustcheckpointfile.Codec{},
		Verify: consumerVerificationPorts(), Head: &consumerHead{value: input.Expected.Pod.Head}}
	consumer := openTimelineConsumer(t, input.Cache, remote, ports, input.Config)
	r, err := consumer.Verify(t.Context(), input.Expected, input.Envelope)
	if err != nil && (!errors.Is(err, current.ErrCurrent) || r != (current.PodResult{})) {
		t.Fatalf("unexpected restart result: %+v, %v", r, err)
	}
	if err := json.NewEncoder(os.Stdout).Encode(timelineRestartResult{os.Getpid(), r.Outcome.CurrentTrust, err != nil, remote.advances}); err != nil {
		t.Fatal(err)
	}
}

func (in timelineRestart) check(t *testing.T, stage string, want bool) {
	t.Helper()
	var request bytes.Buffer
	if err := gob.NewEncoder(&request).Encode(in); err != nil {
		t.Fatal(err)
	}
	cmd := exec.CommandContext(t.Context(), os.Args[0], "-test.run=^TestPodRevocationTimeline$")
	cmd.Env = append(os.Environ(), timelineChild+"=1")
	cmd.Stdin = &request
	output, err := cmd.CombinedOutput()
	if err != nil {
		t.Fatalf("restart %s: %v: %s", stage, err, output)
	}
	var result timelineRestartResult
	if err := json.NewDecoder(bytes.NewReader(output)).Decode(&result); err != nil {
		t.Fatal(err)
	}
	if result.PID <= 0 || result.PID == os.Getpid() || result.CurrentTrust != want || result.Refused == want ||
		(want && result.Advances != 1) || (!want && result.Advances != 0) {
		t.Fatalf("%s: unexpected result from new process: %+v", stage, result)
	}
	t.Logf("stage=%s at=%s pid=%d CurrentTrust=%t refused=%t external_floor_before=%d advances=%d",
		stage, in.At.Format(time.RFC3339Nano), result.PID, result.CurrentTrust, result.Refused, in.Remote.Floor.Sequence, result.Advances)
}

// publishTimelineDeny saves the active replica bytes before the v2 publisher
// installs the revocation. Its returned pin identifies that confirmed revision.
func publishTimelineDeny(t *testing.T, v *consumerFixture, issued, published time.Time) (*truststatefile.File, []byte, current.DeliveryPin) {
	t.Helper()
	ctx := t.Context()
	trust := v.c.Trust
	anchor := trust.OutcomeState
	base, err := v.p.States.VerifyState(ctx, trust.OutcomeStateEnvelope, anchor)
	if err != nil {
		t.Fatal(err)
	}
	file, err := truststatefile.Open(provisionDeliveryHead(t, pub.Publication{State: base, Anchor: anchor, Envelope: trust.OutcomeStateEnvelope}))
	if err != nil {
		t.Fatal(err)
	}
	active, err := file.Read(ctx)
	if err != nil {
		t.Fatal(err)
	}
	source := pub.Source{Kind: "pod_outcome_authority", ID: trust.Authority.AuthorityID,
		Actor: "security_operator", ActorOID: 3, Revision: 2, RecordedAt: issued}
	event := pub.Event{SnapshotID: base.SnapshotID, Revision: base.Revision + 1, Epoch: base.Epoch + 1,
		Status: "revoked", IssuedAt: issued, NotAfter: issued.Add(30 * time.Second), Source: source}
	primary := &deliveryPublicationLedger{snapshot: pub.Snapshot{Baseline: base, RootKeyDigest: anchor.RootKeyDigest,
		AuthorityID: trust.Authority.AuthorityID, Source: source, Status: event.Status, Revision: event.Revision,
		Epoch: event.Epoch, IssuedAt: issued, NotAfter: event.NotAfter, DatabaseNow: published}}
	signer, err := truststatecrypto.NewSigner(v.outcomeRoot, anchor.RootPublicKey, anchor.RootKeyDigest)
	if err != nil {
		t.Fatal(err)
	}
	issuer, err := pub.NewPod(pub.Ports{Store: primary, Codec: truststatecrypto.Codec{}, Signer: signer, Sink: file,
		States: v.p.States, Authority: v.p.Authority, Witness: v.p.WitnessAuthority},
		pub.Config{Anchor: anchor, BaselineEnvelope: trust.OutcomeStateEnvelope, Delegation: trust.AuthorityEnvelope, AuthorityID: source.ID})
	if err != nil {
		t.Fatal(err)
	}
	revision, err := issuer.PublishEvent(ctx, event)
	if err != nil || !event.Matches(revision) {
		t.Fatalf("publication not confirmed: %v", err)
	}
	return file, active, current.DeliveryPin{Purpose: current.Outcome, SnapshotID: event.SnapshotID, Epoch: event.Epoch,
		Revision: event.Revision, Status: event.Status, IssuedAt: issued, NotAfter: event.NotAfter,
		EnvelopeDigest: revision.Anchor.EnvelopeDigest}
}

// laggedReplica serves the previously signed bytes until the test publishes the
// already confirmed file on the same HTTPS endpoint.
func laggedReplica(file *truststatefile.File, active []byte) (func(context.Context) ([]byte, error), func()) {
	var visible atomic.Bool
	return func(ctx context.Context) ([]byte, error) {
		if visible.Load() {
			return file.Read(ctx)
		}
		return bytes.Clone(active), nil
	}, func() { visible.Store(true) }
}

func verifyReplicaResponse(t *testing.T, v *consumerFixture, body, active []byte, pin current.DeliveryPin, want string) pub.Publication {
	t.Helper()
	anchor := v.c.Trust.OutcomeState
	if want == "revoked" {
		anchor.EnvelopeDigest = pin.EnvelopeDigest
	}
	var received pub.Publication
	if err := json.Unmarshal(body, &received); err != nil {
		t.Fatal(err)
	}
	state, err := v.p.States.VerifyState(t.Context(), received.Envelope, anchor)
	if err != nil || state.Status != want || state.SnapshotID != pin.SnapshotID ||
		(want == "active" && !bytes.Equal(body, active)) || (want == "revoked" && state.Revision != pin.Revision) {
		t.Fatalf("HTTPS response did not carry signed %s state: %v", want, err)
	}
	t.Logf("signed_status=%s revision=%d envelope_digest=%s response_bytes=%d", state.Status, state.Revision, anchor.EnvelopeDigest, len(body))
	return received
}

// timelineTorFeed schedules explicit reads for the current-trust assessment.
// Worker selection and retries are exercised separately through RunNext.
func timelineTorFeed(t *testing.T, v *consumerFixture, file *truststatefile.File, active []byte, pin current.DeliveryPin) (
	read func(stage string, at time.Time, wantStatus string) []byte, release func()) {
	t.Helper()
	reader, release := laggedReplica(file, active)
	scope := job.Scope{SnapshotID: pin.SnapshotID, Purpose: current.Outcome}
	policy := cycle.Policy{MaxAttempts: 1, DelayMilliseconds: 1, MaxElapsedMilliseconds: 3000, AttemptMilliseconds: 2000}
	ctx, fetch, checkWire := torDeliveryTransport(t, t.Context(), scope, policy, reader, torFeed)
	var reads int32
	return func(stage string, at time.Time, wantStatus string) []byte {
		t.Helper()
		body, err := fetch(ctx)
		if err != nil {
			t.Fatalf("%s: HTTPS feed unavailable: %v", stage, err)
		}
		reads++
		checkWire(reads)
		t.Logf("https_stage=%s at=%s", stage, at.Format(time.RFC3339Nano))
		verifyReplicaResponse(t, v, body, active, pin, wantStatus)
		return body
	}, release
}

// TestPodRevocationTimeline checks current and historical decisions while an
// available HTTPS replica lags the v2 publisher. Only the signed revision
// returned by the Tor client is handed to the fenced receiver for adoption.
func TestPodRevocationTimeline(t *testing.T) {
	if os.Getenv(timelineChild) == "1" {
		runTimelineChild(t)
		return
	}
	for _, scenario := range []struct {
		name         string
		receiveAfter time.Duration
	}{{"delayed", 23 * time.Second}, {"within_window", 8 * time.Second}} {
		t.Run(scenario.name, func(t *testing.T) {
			ctx := t.Context()
			v, initial, clock, _, ports, config := currentConsumer(t, podFixtureInput{profile: plan.TorExitTLS})
			const snapshotAge = 20 * time.Second
			config.Trust.Trust.MaxSnapshotAgeMilliseconds = snapshotAge.Milliseconds()
			start := clock.now
			deadline := start.Add(snapshotAge)
			cache := provisionDeliveryHead(t, initial.head)
			cachePath := filepath.Join(cache, "head.json")
			remote := &deliveryLedger{floor: fence.Record{ServiceID: "9b000000-1111-1111-1111-111111111111",
				IncarnationID: "9c000000-1111-1111-1111-111111111111", Floor: config.Floor, Head: initial.head}}
			consumer := openTimelineConsumer(t, cache, remote, ports, config)
			var firstRefusal time.Time
			check := func(stage string, at time.Time, want bool) current.PodResult {
				t.Helper()
				clock.now = at
				before := remote.floor.Floor
				r, err := consumer.Verify(ctx, v.e, v.envelope)
				if want {
					if err != nil || !r.Outcome.CISuccess || !r.Outcome.CurrentTrust || !r.Outcome.AsOf.Equal(at) ||
						!r.Outcome.ValidUntil.Equal(deadline) || r.Checkpoint.Floor != remote.floor.Floor {
						t.Fatalf("%s: current verification at %s: %+v, %v", stage, at, r, err)
					}
				} else if !errors.Is(err, current.ErrCurrent) || r != (current.PodResult{}) || remote.floor.Floor != before {
					t.Fatalf("%s: refusal released a result or advanced the floor: %+v, %v", stage, r, err)
				}
				if err != nil && firstRefusal.IsZero() {
					firstRefusal = clock.Now()
				}
				t.Logf("stage=%s at=%s CurrentTrust=%t refused=%t floor=%d", stage, at.Format(time.RFC3339Nano), r.Outcome.CurrentTrust, err != nil, remote.floor.Floor.Sequence)
				return r
			}
			first := check("initial", start, true)
			issued := start.Add(4 * time.Second)
			clock.now = start.Add(5 * time.Second)
			feed, active, pin := publishTimelineDeny(t, v, issued, clock.now)
			published := clock.Now()
			read, release := timelineTorFeed(t, v, feed, active, pin)
			checkActive := func(stage string, at time.Time, want bool) {
				t.Helper()
				clock.now = at
				read(stage, at, "active")
				check(stage, at, want)
			}
			checkActive("published_undelivered", published, true)
			received := start.Add(scenario.receiveAfter)
			if !received.Before(deadline) {
				checkActive("last_valid", deadline.Add(-time.Nanosecond), true)
				checkActive("freshness_boundary", deadline, false)
				checkActive("after_boundary", deadline.Add(time.Nanosecond), false)
				// Other proofs still pass at this exact time with the fixture's
				// original 30-second snapshot limit.
				longer := v.c
				longer.Trust.AsOf = deadline
				control, err := historical.New(v.p, longer)
				if err != nil {
					t.Fatal(err)
				}
				if r, err := control.Verify(ctx, v.e, v.envelope); err != nil || !r.CISuccess || !r.ValidUntil.After(deadline) {
					t.Fatalf("longer-window control at %s: %+v, %v", deadline, r, err)
				}
			} else {
				checkActive("before_timely_receipt", received, true)
				control := timelineRestart{Cache: provisionDeliveryHead(t, remote.floor.Head), Config: config, Expected: v.e,
					Envelope: v.envelope, Remote: remote.floor, At: received}
				control.check(t, "restart_active_control", true)
			}
			oldFile, err := os.ReadFile(cachePath)
			if err != nil {
				t.Fatal(err)
			}
			oldFloor := remote.floor.Floor
			clock.now = received
			release()
			body := read("received_revocation", clock.now, "revoked")
			readAt := clock.Now()
			receipt, err := consumer.AdoptDelivery(ctx, pin, body)
			if err != nil || !pin.MatchesCursor(receipt.Outcome) || receipt.Floor != remote.floor.Floor || receipt.Floor.Sequence != oldFloor.Sequence+1 {
				t.Fatalf("consumer did not persist this exact published revocation: %+v, %v", receipt, err)
			}
			adopted := clock.Now()
			newFile, err := os.ReadFile(cachePath)
			if err != nil || bytes.Equal(oldFile, newFile) {
				t.Fatalf("local checkpoint did not record the adopted revision: %v", err)
			}
			check("adopted", adopted, false)
			restart := timelineRestart{Cache: cache, Config: config, Expected: v.e, Envelope: v.envelope, Remote: remote.floor, At: adopted}
			restart.check(t, "reopened", false)
			if err := os.WriteFile(cachePath, oldFile, 0600); err != nil {
				t.Fatal(err)
			}
			restart.check(t, "restored_active_file", false)
			wantRefusal := deadline
			if readAt.Before(deadline) {
				wantRefusal = adopted
			}
			if !firstRefusal.Equal(wantRefusal) {
				t.Fatalf("first refusal at %s, want %s", firstRefusal, wantRefusal)
			}

			// Reuse the identical envelope. Only the historical assessment takes
			// the previously fixed AsOf and original public snapshots.
			archiveConfig := v.c
			archiveConfig.Trust.MaxSnapshotAgeMilliseconds = snapshotAge.Milliseconds()
			archive, err := historical.New(v.p, archiveConfig)
			if err != nil {
				t.Fatal(err)
			}
			past, err := archive.Verify(ctx, v.e, v.envelope)
			live := first.Outcome
			if err != nil || !past.CISuccess || past.CurrentTrust || past.EnvelopeDigest != live.EnvelopeDigest ||
				past.ImageID == "" || past.ImageID != live.ImageID || !past.EvidenceReceivedAt.Equal(live.EvidenceReceivedAt) ||
				!past.AsOf.Equal(start) || !past.ValidUntil.Equal(deadline) {
				t.Fatalf("historical result for the same outcome: %+v, %v", past, err)
			}
			t.Logf("same_report=%s state=%s evidence_received=%s image=%s historical_as_of=%s historical_CurrentTrust=%t initial_CurrentTrust=%t",
				past.EnvelopeDigest, past.ObservedState, past.EvidenceReceivedAt.Format(time.RFC3339Nano), past.ImageID,
				past.AsOf.Format(time.RFC3339Nano), past.CurrentTrust, live.CurrentTrust)
			t.Logf("issued=%s published=%s first_refusal=%s received=%s adopted=%s publish_to_refusal=%s publish_to_receipt=%s old_floor=%d revoked_floor=%d",
				issued.Format(time.RFC3339Nano), published.Format(time.RFC3339Nano), firstRefusal.Format(time.RFC3339Nano),
				readAt.Format(time.RFC3339Nano), adopted.Format(time.RFC3339Nano), firstRefusal.Sub(published), readAt.Sub(published),
				oldFloor.Sequence, receipt.Floor.Sequence)
		})
	}
}
