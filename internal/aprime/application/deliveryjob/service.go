// Package deliveryjob runs one scoped v2 delivery after a confirmed claim.
// Its administrative history lives at the consumer's independent floor.
package deliveryjob

import (
	"context"
	"errors"
	"regexp"
	"time"

	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// ErrJob indicates no confirmed completed delivery result for this invocation.
var ErrJob = errors.New("trust state delivery job incomplete or unavailable")

var id = regexp.MustCompile("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
var digest = regexp.MustCompile("^sha256:[0-9a-f]{64}$")

// Scope binds the job to an external floor incarnation, checkpoint enrollment
// and one original consumer trust stream.
type Scope struct {
	ServiceID, IncarnationID, CheckpointID, EnrollmentID string
	Purpose, SnapshotID                                  string
}

// Valid checks the explicit selector before a worker can claim jobs.
func (s Scope) Valid() bool {
	return id.MatchString(s.ServiceID) && id.MatchString(s.IncarnationID) &&
		id.MatchString(s.CheckpointID) && id.MatchString(s.EnrollmentID) && id.MatchString(s.SnapshotID) &&
		(s.Purpose == current.Outcome || s.Purpose == current.Witness)
}

// Result identifies one confirmed floor advance. A zero result records an
// attention report. A result itself carries no consumer trust decision.
type Result struct {
	Sequence int64
	Digest   string
}

// Status is the bounded administrative projection for an enrolled job.
type Status struct {
	Scope                       Scope
	Pin                         current.DeliveryPin
	State, Worker               string
	WorkerOID, PreviousSequence int64
	EnqueuedAt                  time.Time
	ClaimedAt, ReportedAt       time.Time `json:",omitzero"`
	Result                      Result    `json:",omitzero"`
}

// Valid rejects inconsistent metadata before use or output.
func (s Status) Valid() bool {
	if !s.Scope.Valid() || !s.Pin.Valid() || s.Pin.Purpose != s.Scope.Purpose ||
		s.Pin.SnapshotID != s.Scope.SnapshotID || !s.Pin.LiveAt(s.EnqueuedAt) {
		return false
	}
	if s.ClaimedAt.IsZero() {
		return (s.State == "queued" || s.State == "superseded" || s.State == "expired") &&
			s.Worker == "" && s.WorkerOID == 0 && s.PreviousSequence == 0 && s.ReportedAt.IsZero() && s.Result == (Result{})
	}
	if s.Worker == "" || s.WorkerOID < 1 || s.PreviousSequence < 1 ||
		s.ClaimedAt.Before(s.EnqueuedAt) || !s.Pin.LiveAt(s.ClaimedAt) {
		return false
	}
	if s.ReportedAt.IsZero() {
		return (s.State == "claimed" || s.State == "attention_required") && s.Result == (Result{})
	}
	return !s.ReportedAt.Before(s.ClaimedAt) &&
		(s.State == "attention_required" && s.Result == (Result{}) ||
			s.State == "completed" && s.Result.Sequence > s.PreviousSequence && digest.MatchString(s.Result.Digest) && s.Pin.LiveAt(s.ReportedAt))
}

// Claim discloses a token after confirmed claim COMMIT. Only the original
// worker can report with it. Inspection omits the token.
type Claim struct {
	Job   Status
	Token string
}

// Store is an incarnation- and stream-scoped administrative connection. An
// uncertain claim or report returns an error and is inspected separately.
type Store interface {
	Claim(context.Context, int64) (Claim, error)
	Report(context.Context, int64, string, Result) (Status, error)
}

// Follower performs bounded transfer, then a single v2 adoption for the pin.
// It returns only a confirmed remote and local persistence receipt.
type Follower interface {
	Deliver(context.Context, current.DeliveryPin) (current.Receipt, error)
}

// Clock supplies the worker wall time for the pinned event window.
type Clock interface{ Now() time.Time }

// Run begins transfer after confirmed claim and sends at most one report.
// Failure leaves the claim intact. The caller uses status for reconciliation.
func Run(ctx context.Context, store Store, follower Follower, clock Clock, scope Scope, revision int64) (Status, error) {
	return run(ctx, store, follower, clock, scope, revision, nil)
}

func run(ctx context.Context, store Store, follower Follower, clock Clock, scope Scope, revision int64, expected *current.DeliveryPin) (Status, error) {
	if store == nil || follower == nil || clock == nil || !scope.Valid() || revision < 1 || ctx.Err() != nil {
		return Status{}, ErrJob
	}
	claim, err := store.Claim(ctx, revision)
	job := claim.Job
	if err != nil || ctx.Err() != nil || !id.MatchString(claim.Token) || !job.Valid() ||
		job.State != "claimed" || job.Scope != scope || job.Pin.Revision != revision ||
		expected != nil && !job.Pin.Equal(*expected) {
		return Status{}, ErrJob
	}

	start := clock.Now()
	checkedAt := start
	result := Result{}
	if job.Pin.LiveAt(start) {
		receipt, err := follower.Deliver(ctx, job.Pin)
		checkedAt = clock.Now()
		if err == nil && !checkedAt.Before(start) && job.Pin.LiveAt(checkedAt) &&
			job.accepts(receipt, checkedAt) {
			result = Result{Sequence: receipt.Floor.Sequence, Digest: receipt.Floor.Digest}
		}
	}
	if ctx.Err() != nil {
		return Status{}, ErrJob
	}
	saved, err := store.Report(ctx, revision, claim.Token, result)
	now := clock.Now()
	if err != nil || ctx.Err() != nil || result == (Result{}) || !saved.Valid() || saved.State != "completed" ||
		saved.Scope != scope || !saved.Pin.Equal(job.Pin) || saved.Worker != job.Worker || saved.WorkerOID != job.WorkerOID ||
		saved.PreviousSequence != job.PreviousSequence || !saved.ClaimedAt.Equal(job.ClaimedAt) ||
		!saved.EnqueuedAt.Equal(job.EnqueuedAt) || saved.Result != result || now.Before(checkedAt) || !job.Pin.LiveAt(now) {
		return Status{}, ErrJob
	}
	return saved, nil
}

func (s Status) accepts(r current.Receipt, now time.Time) bool {
	cursor := r.Outcome
	if s.Scope.Purpose == current.Witness {
		cursor = r.Witness
	}
	return s.Pin.MatchesCursor(cursor) && s.Pin.LiveAt(r.CheckedAt) && !r.CheckedAt.After(now) &&
		r.Floor.CheckpointID == s.Scope.CheckpointID && r.Floor.EnrollmentID == s.Scope.EnrollmentID &&
		r.Floor.Sequence > s.PreviousSequence && digest.MatchString(r.Floor.Digest)
}
