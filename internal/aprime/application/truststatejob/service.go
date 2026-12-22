// Package truststatejob runs one enrolled v2 publication job after a confirmed
// claim. Each report describes administrative work under the claimed event.
package truststatejob

import (
	"context"
	"errors"
	"regexp"
	"time"

	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

// ErrJob indicates that this invocation has no confirmed completed result.
var ErrJob = errors.New("trust state job incomplete or unavailable")

var id = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var digest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Status is the administrative history for one event. A completed status
// correlates the worker report with an accepted envelope digest.
type Status struct {
	Event                         pub.Event
	State, Worker, EnvelopeDigest string
	WorkerOID                     int64
	EnqueuedAt                    time.Time
	ClaimedAt, ReportedAt         time.Time `json:",omitzero"`
}

// Valid checks that a scoped store projection represents a possible job state.
func (s Status) Valid() bool {
	if !s.Event.Valid() || s.EnqueuedAt.IsZero() || s.EnqueuedAt.Before(s.Event.IssuedAt) {
		return false
	}
	if s.ClaimedAt.IsZero() {
		return (s.State == "queued" || s.State == "superseded" || s.State == "expired") &&
			s.Worker == "" && s.WorkerOID == 0 && s.ReportedAt.IsZero() && s.EnvelopeDigest == ""
	}
	if s.Worker == "" || s.WorkerOID < 1 || s.ClaimedAt.Before(s.EnqueuedAt) || !s.ClaimedAt.Before(s.Event.NotAfter) {
		return false
	}
	if s.ReportedAt.IsZero() {
		return (s.State == "claimed" || s.State == "attention_required") && s.EnvelopeDigest == ""
	}
	return !s.ReportedAt.Before(s.ClaimedAt) &&
		(s.State == "attention_required" && s.EnvelopeDigest == "" ||
			s.State == "completed" && digest.MatchString(s.EnvelopeDigest) && s.ReportedAt.Before(s.Event.NotAfter))
}

// Claim carries the token disclosed to the worker only after the claim commits.
// The token and the actual database worker identity authorize one report.
type Claim struct {
	Job   Status
	Token string
}

// Store confirms each claim and report with its own COMMIT. Ambiguity returns
// an error, leaving the durable state for separate inspection.
type Store interface {
	Claim(context.Context, string, int64) (Claim, error)
	Report(context.Context, string, int64, string, string) (Status, error)
}

// Publisher runs the existing bounded protocol for the exact event. It returns
// the actual root-verified result after installation or an error.
type Publisher interface {
	Publish(context.Context, pub.Event) (pub.Publication, error)
}

// Clock supplies the publication worker's time for checking a claimed event against its
// applicable window. Injecting the clock lets tests exercise the boundary while the
// source store retains its own job metadata.
type Clock interface{ Now() time.Time }

// Run starts one exact job after confirmed claim and records at most one report.
// Publisher failure records attention when the reporting connection is available.
// Ambiguous claim or report completion requires inspection of that same job.
func Run(ctx context.Context, store Store, publisher Publisher, clock Clock, snapshotID string, revision int64) (Status, error) {
	if store == nil || publisher == nil || clock == nil || !id.MatchString(snapshotID) || revision < 1 || ctx.Err() != nil {
		return Status{}, ErrJob
	}
	claim, err := store.Claim(ctx, snapshotID, revision)
	job := claim.Job
	if err != nil || ctx.Err() != nil || !id.MatchString(claim.Token) || !job.Valid() ||
		job.State != "claimed" || job.Event.SnapshotID != snapshotID || job.Event.Revision != revision {
		return Status{}, ErrJob
	}

	start := clock.Now()
	checkedAt := start
	completedDigest := ""
	if !start.Before(job.Event.IssuedAt) && start.Before(job.Event.NotAfter) {
		result, publishErr := publisher.Publish(ctx, job.Event)
		checkedAt = clock.Now()
		if publishErr == nil && !checkedAt.Before(start) && checkedAt.Before(job.Event.NotAfter) &&
			job.Event.Matches(result) && result.Anchor.SnapshotID == snapshotID &&
			len(result.Envelope) > 0 && digest.MatchString(result.Anchor.EnvelopeDigest) {
			completedDigest = result.Anchor.EnvelopeDigest
		}
	}
	if ctx.Err() != nil {
		return Status{}, ErrJob
	}
	saved, err := store.Report(ctx, snapshotID, revision, claim.Token, completedDigest)
	now := clock.Now()
	if err != nil || ctx.Err() != nil || completedDigest == "" || !saved.Valid() || saved.State != "completed" ||
		!saved.Event.Equal(job.Event) || saved.Worker != job.Worker || saved.WorkerOID != job.WorkerOID ||
		!saved.ClaimedAt.Equal(job.ClaimedAt) || !saved.EnqueuedAt.Equal(job.EnqueuedAt) ||
		saved.EnvelopeDigest != completedDigest || now.Before(checkedAt) || !now.Before(job.Event.NotAfter) {
		return Status{}, ErrJob
	}
	return saved, nil
}
