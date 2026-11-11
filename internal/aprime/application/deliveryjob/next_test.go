package deliveryjob

import (
	"context"
	"strings"
	"testing"
	"time"

	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	"pipeline-tool/internal/aprime/application/truststatecycle"
)

func TestRunNextStopsAfterOneUnconfirmedOrMismatchedClaim(t *testing.T) {
	for _, scenario := range []string{"lost-commit", "changed-pin"} {
		t.Run(scenario, func(t *testing.T) {
			scope := Scope{
				ServiceID: "10000000-0000-0000-0000-000000000001", IncarnationID: "10000000-0000-0000-0000-000000000002",
				CheckpointID: "10000000-0000-0000-0000-000000000003", EnrollmentID: "10000000-0000-0000-0000-000000000004",
				Purpose: current.Outcome, SnapshotID: "10000000-0000-0000-0000-000000000005",
			}
			issued := time.Date(2026, 11, 11, 10, 0, 0, 0, time.UTC)
			pin := current.DeliveryPin{
				Purpose: scope.Purpose, SnapshotID: scope.SnapshotID, EnvelopeDigest: "sha256:" + strings.Repeat("a", 64),
				Status: "revoked", Revision: 4, Epoch: 2, IssuedAt: issued, NotAfter: issued.Add(30 * time.Second),
			}
			f := &nextFixture{
				now: issued.Add(time.Second), scenario: scenario,
				queued: Status{Scope: scope, Pin: pin, State: "queued", EnqueuedAt: issued},
			}
			env := truststatecycle.Environment{Clock: f, Waiter: f, Events: f}
			policy := truststatecycle.Policy{MaxAttempts: 4, DelayMilliseconds: 10, MaxElapsedMilliseconds: 1000, AttemptMilliseconds: 500}
			result, err := RunNext(context.Background(), f, f, env, policy, scope)
			if err != ErrJob || result != (Status{}) || f.reads != 2 || f.claims != 1 || f.revision != pin.Revision ||
				f.transfers != 0 || f.reports != 0 {
				t.Fatalf("unexpected effects after claim refusal: result=%+v error=%v fixture=%+v", result, err, f)
			}
		})
	}
}

// nextFixture presents an empty queue followed by one live immutable pin. A
// failed claim simulates uncertainty or inconsistent read/claim projections.
type nextFixture struct {
	now                               time.Time
	scenario                          string
	queued                            Status
	revision                          int64
	reads, claims, transfers, reports int
}

func (f *nextFixture) Now() time.Time { return f.now }

func (f *nextFixture) Wait(_ context.Context, duration time.Duration) error {
	f.now = f.now.Add(duration)
	return nil
}

func (*nextFixture) Record(context.Context, truststatecycle.Event) error { return nil }

func (f *nextFixture) ReadLatest(context.Context) (Status, bool, error) {
	f.reads++
	if f.reads == 1 {
		return Status{}, false, nil
	}
	return f.queued, true, nil
}

func (f *nextFixture) Claim(_ context.Context, revision int64) (Claim, error) {
	f.claims++
	f.revision = revision
	if f.scenario == "lost-commit" {
		return Claim{}, ErrJob
	}
	claimed := f.queued
	claimed.State, claimed.Worker, claimed.WorkerOID = "claimed", "consumer", 1
	claimed.ClaimedAt, claimed.PreviousSequence = f.now, 1
	claimed.Pin.EnvelopeDigest = "sha256:" + strings.Repeat("b", 64)
	return Claim{Job: claimed, Token: "10000000-0000-0000-0000-000000000006"}, nil
}

func (f *nextFixture) Deliver(context.Context, current.DeliveryPin) (current.Receipt, error) {
	f.transfers++
	return current.Receipt{}, ErrJob
}

func (f *nextFixture) Report(context.Context, int64, string, Result) (Status, error) {
	f.reports++
	return Status{}, ErrJob
}
