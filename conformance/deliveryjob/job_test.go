package deliveryjob_test

import (
	"context"
	"errors"
	"slices"
	"strings"
	"testing"
	"time"

	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

const claimToken = "00000000-0000-0000-0000-000000000006"

var unavailable = errors.New("fixture lost COMMIT reply")

// rig records only port calls. The live floor fixture checks real transactions.
type rig struct {
	now                 time.Time
	claim               job.Claim
	receipt             current.Receipt
	claimErr, followErr error
	reportErr           error
	reported            job.Result
	calls               []string
	afterDelivery       func()
	changeReport        func(*job.Status)
}

func fixture() *rig {
	scope := job.Scope{
		ServiceID: "00000000-0000-0000-0000-000000000001", IncarnationID: "00000000-0000-0000-0000-000000000002",
		CheckpointID: "00000000-0000-0000-0000-000000000003", EnrollmentID: "00000000-0000-0000-0000-000000000004",
		Purpose: current.Witness, SnapshotID: "00000000-0000-0000-0000-000000000005",
	}
	at := time.Date(2026, 11, 11, 12, 0, 0, 0, time.UTC)
	pin := current.DeliveryPin{
		Purpose: scope.Purpose, SnapshotID: scope.SnapshotID, Revision: 7, Epoch: 3,
		Status: "suspected", EnvelopeDigest: "sha256:" + strings.Repeat("a", 64),
		IssuedAt: at, NotAfter: at.Add(30 * time.Second),
	}
	return &rig{
		now: at.Add(2 * time.Second),
		claim: job.Claim{Token: claimToken, Job: job.Status{
			Scope: scope, Pin: pin, State: "claimed", Worker: "consumer", WorkerOID: 22,
			PreviousSequence: 5, EnqueuedAt: at, ClaimedAt: at.Add(time.Second),
		}},
		receipt: current.Receipt{
			Floor: current.Floor{CheckpointID: scope.CheckpointID, EnrollmentID: scope.EnrollmentID,
				Sequence: 6, Digest: "sha256:" + strings.Repeat("b", 64)},
			Witness: current.Cursor{SnapshotID: pin.SnapshotID, EnvelopeDigest: pin.EnvelopeDigest,
				Status: pin.Status, Epoch: pin.Epoch, Revision: pin.Revision},
			CheckedAt: at.Add(2 * time.Second),
		},
	}
}

func (r *rig) Now() time.Time { return r.now }

func (r *rig) Claim(_ context.Context, revision int64) (job.Claim, error) {
	r.calls = append(r.calls, "claim")
	if revision != 7 {
		return job.Claim{}, unavailable
	}
	return r.claim, r.claimErr
}

func (r *rig) Deliver(_ context.Context, pin current.DeliveryPin) (current.Receipt, error) {
	r.calls = append(r.calls, "deliver")
	if !pin.Equal(r.claim.Job.Pin) {
		return current.Receipt{}, unavailable
	}
	if r.afterDelivery != nil {
		r.afterDelivery()
	}
	return r.receipt, r.followErr
}

func (r *rig) Report(_ context.Context, revision int64, token string, result job.Result) (job.Status, error) {
	r.calls = append(r.calls, "report")
	if revision != 7 || token != claimToken {
		return job.Status{}, unavailable
	}
	r.reported = result
	saved := r.claim.Job
	saved.ReportedAt, saved.Result = r.now, result
	saved.State = "completed"
	if result == (job.Result{}) {
		saved.State = "attention_required"
	}
	if r.changeReport != nil {
		r.changeReport(&saved)
	}
	return saved, r.reportErr
}

func TestDeliveryJobExactConfirmedResult(t *testing.T) {
	r := fixture()
	saved, err := job.Run(context.Background(), r, r, r, r.claim.Job.Scope, 7)
	if err != nil || saved.State != "completed" || !saved.Pin.Equal(r.claim.Job.Pin) ||
		saved.Result != (job.Result{Sequence: 6, Digest: r.receipt.Floor.Digest}) ||
		!slices.Equal(r.calls, []string{"claim", "deliver", "report"}) {
		t.Fatalf("confirmed scoped delivery missing: %+v, %v, %v", saved, err, r.calls)
	}
}

func TestDeliveryJobUnconfirmedOrForeignClaim(t *testing.T) {
	for _, tc := range []struct {
		name   string
		change func(*rig)
	}{
		{"lost-commit", func(r *rig) { r.claimErr = unavailable }},
		{"foreign-incarnation", func(r *rig) { r.claim.Job.Scope.IncarnationID = r.claim.Job.Scope.ServiceID }},
		{"wrong-revision", func(r *rig) { r.claim.Job.Pin.Revision++ }},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r := fixture()
			scope := r.claim.Job.Scope
			tc.change(r)
			result, err := job.Run(context.Background(), r, r, r, scope, 7)
			if !errors.Is(err, job.ErrJob) || result != (job.Status{}) || !slices.Equal(r.calls, []string{"claim"}) {
				t.Fatalf("unconfirmed claim started delivery: %+v, %v, %v", result, err, r.calls)
			}
		})
	}
}

func TestDeliveryJobFailureAndUncertainReport(t *testing.T) {
	for _, tc := range []struct {
		name   string
		change func(*rig)
		result bool
	}{
		{"adoption-commit-loss", func(r *rig) { r.followErr = unavailable }, false},
		{"wrong-stream-cursor", func(r *rig) { r.receipt.Witness.Revision++ }, false},
		{"old-floor-sequence", func(r *rig) { r.receipt.Floor.Sequence-- }, false},
		{"receipt-before-delivery", func(r *rig) { r.receipt.CheckedAt = r.now.Add(-time.Nanosecond) }, false},
		{"receipt-after-delivery", func(r *rig) { r.receipt.CheckedAt = r.now.Add(time.Nanosecond) }, false},
		{"late-delivery", func(r *rig) { r.afterDelivery = func() { r.now = r.claim.Job.Pin.NotAfter } }, false},
		{"report-commit-loss", func(r *rig) { r.reportErr = unavailable }, true},
		{"foreign-report", func(r *rig) { r.changeReport = func(s *job.Status) { s.Scope.EnrollmentID = s.Scope.CheckpointID } }, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r := fixture()
			tc.change(r)
			result, err := job.Run(context.Background(), r, r, r, r.claim.Job.Scope, 7)
			if !errors.Is(err, job.ErrJob) || result != (job.Status{}) ||
				!slices.Equal(r.calls, []string{"claim", "deliver", "report"}) ||
				(r.reported != (job.Result{})) != tc.result {
				t.Fatalf("failed delivery released a result or retried: %+v, %v, %v", result, err, r.calls)
			}
		})
	}
}
