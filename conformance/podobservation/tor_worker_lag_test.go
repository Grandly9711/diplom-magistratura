//go:build linux

package podobservation_test

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	"pipeline-tool/internal/aprime/plan"
)

// TestTorWorkerDuringReplicaLag runs the application worker against one queued
// revocation, a modeled independent floor and the real file and HTTPS client.
// The two schedules differ only in whether RunNext claims before release.
func TestTorWorkerDuringReplicaLag(t *testing.T) {
	for _, tc := range []struct {
		name       string
		claimEarly bool
	}{{"first_read_before_update", true}, {"first_read_after_update", false}} {
		t.Run(tc.name, func(t *testing.T) {
			ctx := t.Context()
			v, initial, clock, _, ports, cfg := currentConsumer(t, podFixtureInput{profile: plan.TorExitTLS})
			cfg.Trust.Trust.MaxSnapshotAgeMilliseconds = 20000
			start := clock.now
			published, released := start.Add(5*time.Second), start.Add(23*time.Second)
			file, active, pin := publishTimelineDeny(t, v, start.Add(4*time.Second), published)
			scope := job.Scope{ServiceID: "9b000000-1111-1111-1111-111111111111",
				IncarnationID: "9c000000-1111-1111-1111-111111111111", CheckpointID: cfg.Floor.CheckpointID,
				EnrollmentID: cfg.Floor.EnrollmentID, Purpose: current.Outcome, SnapshotID: pin.SnapshotID}
			ledger := &deliveryLedger{now: start, status: job.Status{Scope: scope}, floor: fence.Record{
				ServiceID: scope.ServiceID, IncarnationID: scope.IncarnationID, Floor: cfg.Floor, Head: initial.head}}
			cache := provisionDeliveryHead(t, initial.head)
			consumer := openTimelineConsumer(t, cache, ledger, ports, cfg)
			if r, err := consumer.Verify(ctx, v.e, v.envelope); err != nil || !r.Outcome.CurrentTrust {
				t.Fatal("initial current verification", err)
			}
			checkpoint := func() []byte {
				t.Helper()
				b, err := os.ReadFile(filepath.Join(cache, "head.json"))
				if err != nil {
					t.Fatal(err)
				}
				return b
			}
			before, oldFloor, advances := checkpoint(), ledger.floor.Floor, ledger.advances
			ledger.now, clock.now = published, published
			if _, err := ledger.Enqueue(ctx, pin); err != nil || !ledger.status.Valid() || ledger.status.State != "queued" {
				t.Fatal("enqueue signed revocation", err, ledger.status)
			}
			t.Logf("published=%s snapshot=%s queued_revision=%d pin=%s initial_floor=%d", published.Format(time.RFC3339), scope.SnapshotID, pin.Revision, pin.EnvelopeDigest, oldFloor.Sequence)
			reader, release := laggedReplica(file, active)
			policy := cycle.Policy{MaxAttempts: 1, DelayMilliseconds: 1, MaxElapsedMilliseconds: 3000, AttemptMilliseconds: 2000}
			env := cycle.Environment{Clock: ledger, Waiter: ledger, Events: ledger}
			wireCtx, fetch, checkWire := torDeliveryTransport(t, ctx, scope, policy, reader, torFeed)
			var workerBody []byte
			follower := &deliveryFollower{env: env, policy: policy, consumer: consumer, read: func(ctx context.Context) ([]byte, error) {
				body, err := fetch(ctx)
				workerBody = body
				return body, err
			}}
			var attention job.Status
			run := func(wantState string) job.Status {
				t.Helper()
				result, err := job.RunNext(wireCtx, ledger, follower, env, policy, scope)
				row := ledger.status
				t.Logf("at=%s row=%s attempts_to_adopt=%d floor=%d worker_error=%v", clock.now.Sub(start), row.State, follower.adoptions, ledger.floor.Floor.Sequence, err)
				if row.State != wantState || !row.Valid() || row.Scope != scope || !row.Pin.Equal(pin) || follower.adoptions != 1 {
					t.Fatalf("unexpected job status or adoption count: %+v", row)
				}
				checkWire(1)
				if wantState == "attention_required" {
					if !errors.Is(err, job.ErrJob) || result != (job.Status{}) || ledger.advances != advances ||
						ledger.floor.Floor != oldFloor || !bytes.Equal(before, checkpoint()) {
						t.Fatalf("failed adoption changed the receiver or returned a result: %+v, %v", result, err)
					}
				} else if err != nil || result != row || ledger.advances != advances+1 || result.Result.Sequence != oldFloor.Sequence+1 ||
					result.Result.Sequence != ledger.floor.Floor.Sequence || result.Result.Digest != ledger.floor.Floor.Digest {
					t.Fatalf("missing confirmed floor advance: %+v, %v", result, err)
				}
				return row
			}
			if tc.claimEarly {
				attention = run("attention_required")
				verifyReplicaResponse(t, v, workerBody, active, pin, "active")
			}
			ledger.now, clock.now = released, released
			release()
			if tc.claimEarly {
				if run("attention_required") != attention {
					t.Fatal("second invocation changed the job that requires attention")
				}
				body, err := fetch(wireCtx)
				if err != nil {
					t.Fatal("independent GET after release", err)
				}
				t.Logf("independent_get_at=%s worker_gets=1", released.Sub(start))
				verifyReplicaResponse(t, v, body, active, pin, "revoked")
				checkWire(2)
				return
			}
			run("completed")
			pub := verifyReplicaResponse(t, v, workerBody, active, pin, "revoked")
			var head current.Head
			if err := json.Unmarshal(checkpoint(), &head); err != nil {
				t.Fatal(err)
			}
			digest, err := (trustcheckpointfile.Codec{}).HeadDigest(head)
			if err != nil || digest != ledger.floor.Floor.Digest || !bytes.Equal(head.OutcomeEnvelope, pub.Envelope) {
				t.Fatalf("receiver checkpoint differs from the confirmed revocation: %v", err)
			}
		})
	}
}
