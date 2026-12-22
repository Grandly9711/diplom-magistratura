package podobservation_test

import (
	"context"
	"encoding/json"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	pod "pipeline-tool/internal/aprime/application/podobservation"
)

// consumerMemoryStore/consumerTime/consumerHead are explicit failure models;
// no PostgreSQL, filesystem durability, TLS or actual current head is proven here.
type consumerMemoryStore struct {
	head        current.Head
	writes      int
	loss, stale bool
	after       func()
}

func (s *consumerMemoryStore) Update(ctx context.Context, change func(context.Context, current.Head) (current.Head, error)) (current.Head, error) {
	old := s.head
	next, err := change(ctx, old)
	if err != nil {
		return current.Head{}, err
	}
	s.head = next
	s.writes++
	if s.after != nil {
		s.after()
	}
	if s.loss {
		return current.Head{}, current.ErrCurrent
	}
	if s.stale {
		return old, nil
	}
	return next, nil
}

// consumerTime supplies controlled time to the current Pod consumer and counts reads. Its
// hook lets a test cross a validity boundary within one verification.
type consumerTime struct {
	now   time.Time
	calls int
	hook  func(int)
}

func (c *consumerTime) Now() time.Time {
	c.calls++
	if c.hook != nil {
		c.hook(c.calls)
	}
	return c.now
}

// consumerHead returns the chosen Pod policy head and can refuse a selected read. Its
// call counter shows whether current verification rechecked the head.
type consumerHead struct {
	value         pod.Head
	calls, denyAt int
}

func (h *consumerHead) CurrentPodHead(context.Context) (pod.Head, error) {
	h.calls++
	if h.denyAt == h.calls {
		return pod.Head{}, current.ErrCurrent
	}
	return h.value, nil
}
func currentConsumer(t *testing.T, inputs ...podFixtureInput) (*consumerFixture, *consumerMemoryStore, *consumerTime, *consumerHead, current.PodPorts, current.PodConfig) {
	t.Helper()
	v := consumerSetup(t, inputs...)
	c := consumerTime{now: v.c.Trust.AsOf}
	h := current.Head{Version: current.Version, CheckpointID: "cd000000-1111-1111-1111-111111111111", EnrollmentID: "ce000000-1111-1111-1111-111111111111", Sequence: 1, CheckedAt: c.now, OutcomeEnvelope: v.c.Trust.OutcomeStateEnvelope, WitnessEnvelope: v.c.Trust.WitnessStateEnvelope}
	codec := trustcheckpointfile.Codec{}
	hash, err := codec.HeadDigest(h)
	if err != nil {
		t.Fatal(err)
	}
	store := &consumerMemoryStore{head: h}
	head := &consumerHead{value: v.e.Pod.Head}
	cfg := current.PodConfig{Floor: current.Floor{CheckpointID: h.CheckpointID, EnrollmentID: h.EnrollmentID, Sequence: h.Sequence, Digest: hash}, Trust: v.c}
	cfg.Trust.Trust.AsOf = time.Time{}
	ports := current.PodPorts{Store: store, Clock: &c, Codec: codec, Verify: v.p, Head: head}
	return v, store, &c, head, ports, cfg
}
func TestPodConsumerCurrentConfirmedSuccess(t *testing.T) {
	v, store, _, head, p, c := currentConsumer(t)
	s, err := current.NewPod(p, c)
	if err != nil {
		t.Fatal(err)
	}
	r, err := s.Verify(context.Background(), v.e, v.envelope)
	if err != nil || !r.Outcome.CISuccess || !r.Outcome.CurrentTrust || r.Outcome.Ownership != "unbound" || r.Checkpoint.Floor.Sequence != 2 || store.writes != 1 || head.calls != 3 {
		t.Fatal("current v2 exact confirmed consumer failed:", r, err, head.calls)
	}
}
func TestPodConsumerCurrentHeadRechecks(t *testing.T) {
	for _, stage := range []int{1, 2, 3} {
		t.Run([]string{"", "before-crypto", "after-crypto", "after-persistence"}[stage], func(t *testing.T) {
			v, store, _, head, p, c := currentConsumer(t)
			head.denyAt = stage
			s, _ := current.NewPod(p, c)
			r, err := s.Verify(context.Background(), v.e, v.envelope)
			want := 0
			if stage == 3 {
				want = 1
			}
			if err == nil || r != (current.PodResult{}) || store.writes != want {
				t.Fatal("stale v2 current head produced success:", stage, r, store.writes)
			}
		})
	}
}
func TestPodConsumerCurrentPersistenceAndTimeRefusals(t *testing.T) {
	for _, fault := range []string{"lost-commit", "stale-reply", "expires-in-commit", "expires-after-receipt", "backward-clock", "restored-below-floor", "restored-two-steps-below-floor", "AsOf-config", "missing-head"} {
		t.Run(fault, func(t *testing.T) {
			v, store, clock, _, p, c := currentConsumer(t)
			switch fault {
			case "lost-commit":
				store.loss = true
			case "stale-reply":
				store.stale = true
			case "expires-in-commit":
				store.after = func() { clock.now = clock.now.Add(31 * time.Second) }
			case "expires-after-receipt":
				clock.hook = func(n int) {
					if n == 4 {
						clock.now = clock.now.Add(31 * time.Second)
					}
				}
			case "backward-clock":
				clock.now = clock.now.Add(-time.Second)
			case "restored-below-floor":
				c.Floor.Sequence++
			case "restored-two-steps-below-floor":
				future := store.head
				future.Sequence += 2
				hash, err := (trustcheckpointfile.Codec{}).HeadDigest(future)
				if err != nil {
					t.Fatal(err)
				}
				c.Floor.Sequence = future.Sequence
				c.Floor.Digest = hash
			case "AsOf-config":
				c.Trust.Trust.AsOf = clock.now
			case "missing-head":
				p.Head = nil
			}
			s, err := current.NewPod(p, c)
			if err == nil {
				var r current.PodResult
				r, err = s.Verify(context.Background(), v.e, v.envelope)
				if err == nil || r != (current.PodResult{}) {
					t.Fatal("unconfirmed/stale v2 current result released:", fault, r)
				}
			}
		})
	}
}
func TestPodConsumerCurrentKnownDenySurvivesExpiryAndOldConfig(t *testing.T) {
	v, store, clock, head, p, c := currentConsumer(t)
	s, _ := current.NewPod(p, c)
	original := store.head
	deny := v.c
	signState(t, &deny, true, func(d *offline.KeyState) {
		d.Status = "revoked"
		d.Epoch++
		d.Revision++
		d.IssuedAt = clock.now
		d.NotBefore = clock.now
		d.NotAfter = clock.now.Add(30 * time.Second)
	}, v.outcomeRoot)
	publication, _ := json.Marshal(struct{ Envelope []byte }{deny.Trust.OutcomeStateEnvelope})
	receipt, err := s.Adopt(context.Background(), current.Outcome, publication)
	if err != nil || receipt.Outcome.Status != "revoked" {
		t.Fatal("v2 deny not persisted", err)
	}
	clock.now = clock.now.Add(31 * time.Second)
	restarted, err := current.NewPod(p, c)
	if err != nil {
		t.Fatal(err)
	}
	calls := head.calls
	r, err := restarted.Verify(context.Background(), v.e, v.envelope)
	if err == nil || r != (current.PodResult{}) || head.calls != calls {
		t.Fatal("known expired v2 deny used old active config:", r, err)
	}
	replay, err := restarted.Adopt(context.Background(), current.Outcome, publication)
	if err != nil || replay.Outcome.EnvelopeDigest != outcomecrypto.Digest(deny.Trust.OutcomeStateEnvelope) || replay.Outcome.Status != "revoked" {
		t.Fatal("expired equal deny replay renewed or lost status", replay, err)
	}
	store.head = original
	c.Floor = replay.Floor
	fresh, _ := current.NewPod(p, c)
	if r, err = fresh.Verify(context.Background(), v.e, v.envelope); err == nil || r != (current.PodResult{}) {
		t.Fatal("restored v2 cache bypassed retained floor", r)
	}
}
