package outcomecurrent

import (
	"context"
	"time"

	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

// DeliveryPin selects one owner-enrolled, root-signed v2 deny. A job uses it
// to restrict adoption before any floor CAS. It supplies no trust root.
type DeliveryPin struct {
	Purpose, SnapshotID, EnvelopeDigest, Status string
	Revision, Epoch                             int64
	IssuedAt, NotAfter                          time.Time
}

// Valid checks the fixed deny profile before an enrolled worker starts.
func (p DeliveryPin) Valid() bool {
	return (p.Purpose == Outcome || p.Purpose == Witness) &&
		(p.Status == "revoked" || p.Purpose == Witness && p.Status == "suspected") &&
		uuid.MatchString(p.SnapshotID) && hash.MatchString(p.EnvelopeDigest) &&
		p.Revision > 0 && p.Epoch > 0 && !p.IssuedAt.IsZero() &&
		p.NotAfter.Equal(p.IssuedAt.Add(30*time.Second))
}

// LiveAt applies the original exclusive signed event window.
func (p DeliveryPin) LiveAt(now time.Time) bool {
	return !now.Before(p.IssuedAt) && now.Before(p.NotAfter)
}

// Equal compares the selected envelope and event across wire time encodings.
func (p DeliveryPin) Equal(other DeliveryPin) bool {
	p.IssuedAt, other.IssuedAt = p.IssuedAt.UTC(), other.IssuedAt.UTC()
	p.NotAfter, other.NotAfter = p.NotAfter.UTC(), other.NotAfter.UTC()
	return p == other
}

// MatchesCursor correlates the selected purpose's authenticated receipt metadata.
func (p DeliveryPin) MatchesCursor(c Cursor) bool {
	return c.SnapshotID == p.SnapshotID && c.EnvelopeDigest == p.EnvelopeDigest &&
		c.Status == p.Status && c.Revision == p.Revision && c.Epoch == p.Epoch
}

func (p DeliveryPin) matches(v offline.KeyState, digest string) bool {
	return v.Purpose == p.Purpose && p.MatchesCursor(Cursor{v.SnapshotID, digest, v.Status, v.Epoch, v.Revision}) &&
		v.IssuedAt.Equal(p.IssuedAt) && v.NotAfter.Equal(p.NotAfter)
}

// AdoptDelivery runs the v2 adoption protocol for one claimed forward revision.
// The verified envelope and signed window must match the owner pin. Equal
// revision replay is refused on this path, including after an uncertain CAS.
func (s *PodService) AdoptDelivery(ctx context.Context, pin DeliveryPin, bundle []byte) (Receipt, error) {
	if s == nil || !pin.Valid() {
		return Receipt{}, ErrCurrent
	}
	return s.state.adopt(ctx, pin.Purpose, bundle, &pin)
}
