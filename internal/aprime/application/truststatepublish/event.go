package truststatepublish

import (
	"context"
	"time"
)

// Event identifies one captured v2 outbox revision and its fixed time window.
// A publication job uses it to restrict the publisher's existing source checks.
type Event struct {
	SnapshotID         string
	Revision, Epoch    int64
	Status             string
	Source             Source
	IssuedAt, NotAfter time.Time
}

// Valid checks the shape of a v2 deny event before a worker uses it as a pin.
// The publisher still authenticates the root and original enrollment at use.
func (e Event) Valid() bool {
	return id.MatchString(e.SnapshotID) && e.Revision > 0 && e.Epoch > 0 &&
		(e.Source.Kind == "witness_key" && (e.Status == "revoked" || e.Status == "suspected") ||
			e.Source.Kind == "pod_outcome_authority" && e.Status == "revoked") &&
		id.MatchString(e.Source.ID) && e.Source.Revision > 0 && e.Source.Actor != "" && e.Source.ActorOID > 0 &&
		!e.Source.RecordedAt.IsZero() && !e.Source.RecordedAt.After(e.IssuedAt) &&
		!e.IssuedAt.IsZero() && e.NotAfter.Equal(e.IssuedAt.Add(30*time.Second))
}

// Equal compares event identity and times across store and file encodings.
func (e Event) Equal(other Event) bool {
	e.IssuedAt, other.IssuedAt = e.IssuedAt.UTC(), other.IssuedAt.UTC()
	e.NotAfter, other.NotAfter = e.NotAfter.UTC(), other.NotAfter.UTC()
	e.Source.RecordedAt, other.Source.RecordedAt = e.Source.RecordedAt.UTC(), other.Source.RecordedAt.UTC()
	return e == other
}

// Matches correlates an authenticated publication result with its claimed event.
func (e Event) Matches(p Publication) bool {
	return e.Equal(Event{
		SnapshotID: p.State.SnapshotID, Revision: p.State.Revision, Epoch: p.State.Epoch,
		Status: p.State.Status, Source: p.Source, IssuedAt: p.State.IssuedAt, NotAfter: p.State.NotAfter,
	})
}

// PublishEvent restricts one invocation of a v2 publisher to the claimed event.
// Freeze, accept and installation all reject a different event under their source
// locks. The receiver retains its original enrollment for other invocations.
func (s *Service) PublishEvent(ctx context.Context, event Event) (Publication, error) {
	if s == nil || !s.pod || !event.Valid() || event.SnapshotID != s.c.Anchor.SnapshotID {
		return Publication{}, ErrPublication
	}
	bound := *s
	bound.event = &event
	return bound.Publish(ctx)
}
