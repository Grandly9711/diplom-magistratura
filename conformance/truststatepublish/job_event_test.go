package truststatepublish_test

import (
	"testing"
	"time"

	pod "pipeline-tool/internal/aprime/application/podoutcome"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

func eventOf(v pub.Snapshot) pub.Event {
	return pub.Event{
		SnapshotID: v.Baseline.SnapshotID, Revision: v.Revision, Epoch: v.Epoch, Status: v.Status,
		Source: v.Source, IssuedAt: v.IssuedAt, NotAfter: v.NotAfter,
	}
}

func TestPublisherAcceptsExactClaimedEvent(t *testing.T) {
	f := podFixture(t, pod.AuthorityVersion, pod.AuthorityPayloadType, nil)
	s, err := pub.NewPod(f.p, f.c)
	if err != nil {
		t.Fatal(err)
	}
	event := eventOf(f.l.v)
	// Database and job projections may encode the same instant in different zones.
	event.IssuedAt = event.IssuedAt.In(time.FixedZone("fixture", 3600))
	p, err := s.PublishEvent(ctx, event)
	if err != nil || !event.Matches(p) || f.sign.calls != 1 || f.l.accepts != 1 || f.sink.calls != 1 {
		t.Fatalf("exact event did not reach verified installation: %v", err)
	}
}

func TestPinnedEventStopsWorkAtEachBoundary(t *testing.T) {
	for _, phase := range []string{"freeze", "accept", "install"} {
		t.Run(phase, func(t *testing.T) {
			f := podFixture(t, pod.AuthorityVersion, pod.AuthorityPayloadType, nil)
			s, err := pub.NewPod(f.p, f.c)
			if err != nil {
				t.Fatal(err)
			}
			event := eventOf(f.l.v)
			// Change valid provenance without changing the signed KeyState bytes.
			// Existing verification of the payload alone cannot detect this change.
			change := func(v *pub.Snapshot) { v.Source.Revision++ }
			wantSign, wantAccept := 0, 0
			switch phase {
			case "freeze":
				change(&f.l.v)
			case "accept":
				f.l.beforeAccept = change
				wantSign = 1
			case "install":
				f.l.beforeDelivery = change
				wantSign, wantAccept = 1, 1
			}
			p, err := s.PublishEvent(ctx, event)
			if err == nil || len(p.Envelope) != 0 || f.sign.calls != wantSign || f.l.accepts != wantAccept || f.sink.calls != 0 {
				t.Fatalf("foreign provenance crossed %s: sign %d, accept %d, install %d, error %v", phase, f.sign.calls, f.l.accepts, f.sink.calls, err)
			}
		})
	}
}
