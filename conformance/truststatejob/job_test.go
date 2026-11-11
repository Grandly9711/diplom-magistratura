package truststatejob_test

import (
	"context"
	"errors"
	"slices"
	"strings"
	"testing"
	"time"

	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	job "pipeline-tool/internal/aprime/application/truststatejob"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

const (
	stream = "00000000-0000-0000-0000-000000000001"
	source = "00000000-0000-0000-0000-000000000002"
	token  = "00000000-0000-0000-0000-000000000003"
)

var lostReply = errors.New("fixture lost response after COMMIT")

// rig observes port calls in order. Live PostgreSQL separately tests whether a
// committed claim or report remains visible after the backend reply is lost.
type rig struct {
	now          time.Time
	claim        job.Claim
	claimErr     error
	publication  pub.Publication
	publishErr   error
	reportErr    error
	reportDigest string
	reportChange func(*job.Status)
	afterPublish func()
	calls        []string
}

func newRig() *rig {
	issued := time.Date(2026, 11, 11, 12, 0, 0, 0, time.UTC)
	event := pub.Event{
		SnapshotID: stream, Revision: 7, Epoch: 2, Status: "suspected",
		IssuedAt: issued, NotAfter: issued.Add(30 * time.Second),
		Source: pub.Source{Kind: "witness_key", ID: source, Revision: 5, Actor: "security", ActorOID: 21, RecordedAt: issued},
	}
	return &rig{
		now: issued.Add(2 * time.Second),
		claim: job.Claim{Token: token, Job: job.Status{
			Event: event, State: "claimed", Worker: "publisher", WorkerOID: 22,
			EnqueuedAt: issued, ClaimedAt: issued.Add(time.Second),
		}},
		publication: pub.Publication{
			State: offline.KeyState{
				SnapshotID: stream, Revision: 7, Epoch: 2, Status: "suspected",
				IssuedAt: issued, NotAfter: event.NotAfter,
			},
			Anchor: offline.StateAnchor{SnapshotID: stream, EnvelopeDigest: "sha256:" + strings.Repeat("a", 64)},
			Source: event.Source, Envelope: []byte("authenticated by publisher port"),
		},
	}
}

func (r *rig) Now() time.Time { return r.now }

func (r *rig) Claim(_ context.Context, sid string, revision int64) (job.Claim, error) {
	r.calls = append(r.calls, "claim")
	if sid != stream || revision != 7 {
		return job.Claim{}, errors.New("wrong claim selector")
	}
	return r.claim, r.claimErr
}

func (r *rig) Publish(_ context.Context, event pub.Event) (pub.Publication, error) {
	r.calls = append(r.calls, "publish")
	if !event.Equal(r.claim.Job.Event) {
		return pub.Publication{}, errors.New("wrong publication event")
	}
	if r.afterPublish != nil {
		r.afterPublish()
	}
	return r.publication, r.publishErr
}

func (r *rig) Report(_ context.Context, sid string, revision int64, claimToken, digest string) (job.Status, error) {
	r.calls = append(r.calls, "report")
	if sid != stream || revision != 7 || claimToken != token {
		return job.Status{}, errors.New("wrong report claim")
	}
	r.reportDigest = digest
	status := r.claim.Job
	status.EnvelopeDigest, status.ReportedAt = digest, r.now
	status.State = "attention_required"
	if digest != "" {
		status.State = "completed"
	}
	if r.reportChange != nil {
		r.reportChange(&status)
	}
	return status, r.reportErr
}

func TestConfirmedJobPublishesAndReportsExactClaim(t *testing.T) {
	r := newRig()
	status, err := job.Run(context.Background(), r, r, r, stream, 7)
	if err != nil || status.State != "completed" || !status.Event.Equal(r.claim.Job.Event) ||
		status.EnvelopeDigest != r.publication.Anchor.EnvelopeDigest || !slices.Equal(r.calls, []string{"claim", "publish", "report"}) {
		t.Fatalf("confirmed claim did not produce its report: %+v, %v, calls %v", status, err, r.calls)
	}
}

func TestClaimRefusalHasNoPublication(t *testing.T) {
	for _, tc := range []struct {
		name   string
		change func(*rig)
	}{
		{"lost-commit", func(r *rig) { r.claimErr = lostReply }},
		{"different-revision", func(r *rig) { r.claim.Job.Event.Revision++ }},
		{"different-stream", func(r *rig) { r.claim.Job.Event.SnapshotID = source }},
		{"absent-token", func(r *rig) { r.claim.Token = "" }},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r := newRig()
			tc.change(r)
			status, err := job.Run(context.Background(), r, r, r, stream, 7)
			if !errors.Is(err, job.ErrJob) || status != (job.Status{}) || !slices.Equal(r.calls, []string{"claim"}) {
				t.Fatalf("unconfirmed or foreign claim reached work: %+v, %v, calls %v", status, err, r.calls)
			}
		})
	}
}

func TestJobFailureReportsAttentionOrStopsAfterUncertainReport(t *testing.T) {
	for _, tc := range []struct {
		name       string
		change     func(*rig)
		publish    bool
		completion bool
	}{
		{"publisher-failure", func(r *rig) { r.publishErr = lostReply }, true, false},
		{"different-provenance", func(r *rig) { r.publication.Source.Revision++ }, true, false},
		{"expired-before-work", func(r *rig) { r.now = r.claim.Job.Event.NotAfter }, false, false},
		{"expired-after-work", func(r *rig) { r.afterPublish = func() { r.now = r.claim.Job.Event.NotAfter } }, true, false},
		{"lost-report-commit", func(r *rig) { r.reportErr = lostReply }, true, true},
		{"foreign-report", func(r *rig) { r.reportChange = func(s *job.Status) { s.WorkerOID++ } }, true, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			r := newRig()
			tc.change(r)
			status, err := job.Run(context.Background(), r, r, r, stream, 7)
			want := []string{"claim", "report"}
			if tc.publish {
				want = []string{"claim", "publish", "report"}
			}
			expectedDigest := ""
			if tc.completion {
				expectedDigest = r.publication.Anchor.EnvelopeDigest
			}
			if !errors.Is(err, job.ErrJob) || status != (job.Status{}) ||
				!slices.Equal(r.calls, want) || r.reportDigest != expectedDigest {
				t.Fatalf("failed job leaked completion or repeated work: %+v, %v, calls %v, digest %q", status, err, r.calls, r.reportDigest)
			}
		})
	}
}

func TestCancelledJobKeepsClaimWithoutReport(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	r := newRig()
	r.afterPublish = cancel
	status, err := job.Run(ctx, r, r, r, stream, 7)
	if !errors.Is(err, job.ErrJob) || status != (job.Status{}) || !slices.Equal(r.calls, []string{"claim", "publish"}) {
		t.Fatalf("cancelled job issued a report: %+v, %v, calls %v", status, err, r.calls)
	}
}
