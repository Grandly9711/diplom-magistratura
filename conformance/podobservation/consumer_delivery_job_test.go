package podobservation_test

import (
	"context"
	"encoding/json"
	"testing"
	"time"

	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

func TestPodDeliveryPinBeforeCheckpointWrite(t *testing.T) {
	for _, name := range []string{"exact", "wrong-digest", "wrong-revision", "shifted-window", "known-replay"} {
		t.Run(name, func(t *testing.T) {
			v, store, clock, head, p, c := currentConsumer(t)
			service, err := current.NewPod(p, c)
			if err != nil {
				t.Fatal(err)
			}
			deny := v.c
			var pin current.DeliveryPin
			signState(t, &deny, true, func(d *offline.KeyState) {
				d.Status = "revoked"
				d.Epoch++
				d.Revision++
				d.IssuedAt, d.NotBefore = clock.now, clock.now
				d.NotAfter = clock.now.Add(30 * time.Second)
				pin = current.DeliveryPin{Purpose: d.Purpose, SnapshotID: d.SnapshotID, Status: d.Status,
					Epoch: d.Epoch, Revision: d.Revision, IssuedAt: d.IssuedAt, NotAfter: d.NotAfter}
			}, v.outcomeRoot)
			pin.EnvelopeDigest = p.Codec.Digest(deny.Trust.OutcomeStateEnvelope)
			bundle, err := json.Marshal(struct{ Envelope []byte }{deny.Trust.OutcomeStateEnvelope})
			if err != nil {
				t.Fatal(err)
			}
			want := 0
			switch name {
			case "wrong-digest":
				pin.EnvelopeDigest = p.Codec.Digest([]byte("different enrolled bytes"))
			case "wrong-revision":
				pin.Revision++
			case "shifted-window":
				pin.IssuedAt = pin.IssuedAt.Add(-time.Second)
				pin.NotAfter = pin.NotAfter.Add(-time.Second)
			case "known-replay":
				if _, err := service.Adopt(context.Background(), current.Outcome, bundle); err != nil {
					t.Fatal(err)
				}
				want = 1
			}
			receipt, err := service.AdoptDelivery(context.Background(), pin, bundle)
			if name == "exact" {
				if err != nil || !pin.MatchesCursor(receipt.Outcome) || store.writes != 1 || head.calls != 0 {
					t.Fatalf("exact authenticated deny failed: %+v, %v", receipt, err)
				}
			} else if err == nil || receipt != (current.Receipt{}) || store.writes != want || head.calls != 0 {
				t.Fatalf("delivery pin mismatch reached checkpoint write: %v, writes %d, error %v", name, store.writes, err)
			}
		})
	}
}
