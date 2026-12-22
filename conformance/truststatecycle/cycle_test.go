package truststatecycle_test

import (
	"bytes"
	"context"
	"errors"
	"reflect"
	"strings"
	"testing"
	"time"

	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

var ctx = context.Background()
var refused = errors.New("modeled rejected/uncertain call")

// fixture models scheduling/commit uncertainty only, not crypto, SQL or HTTP.
// The live suite separately invokes actual v2 publisher/adopter and real faults.
// A modeled committed write persists even when this worker returns no receipt.
type fixture struct {
	now                                       time.Time
	policy                                    cycle.Policy
	events                                    []cycle.Event
	budgets                                   []time.Duration
	waits, publishes, fetches, adopts, writes int
	eventHook                                 func(cycle.Event) error
	waitHook                                  func(time.Duration) error
	publishHook                               func(int) (pub.Publication, error)
	fetchHook                                 func(int) ([]byte, error)
	adoptHook                                 func(int, []byte) (current.Receipt, error)
}

func newFixture() *fixture {
	return &fixture{now: time.Date(2026, 11, 10, 12, 0, 0, 0, time.UTC), policy: cycle.Policy{MaxAttempts: 4, DelayMilliseconds: 100, MaxElapsedMilliseconds: 1000, AttemptMilliseconds: 250}}
}
func (f *fixture) Now() time.Time { return f.now }
func (f *fixture) Wait(c context.Context, d time.Duration) error {
	f.waits++
	if f.waitHook != nil {
		return f.waitHook(d)
	}
	if c.Err() != nil {
		return c.Err()
	}
	f.now = f.now.Add(d)
	return nil
}
func (f *fixture) Record(_ context.Context, e cycle.Event) error {
	f.events = append(f.events, e)
	if f.eventHook != nil {
		return f.eventHook(e)
	}
	return nil
}
func (f *fixture) environment() cycle.Environment {
	return cycle.Environment{Clock: f, Waiter: f, Events: f}
}
func (f *fixture) publication() pub.Publication {
	issued := f.now.Add(-time.Second)
	return pub.Publication{State: offline.KeyState{Status: "revoked", IssuedAt: issued, NotBefore: issued, NotAfter: issued.Add(30 * time.Second)}, Envelope: []byte("modeled authenticated exact envelope")}
}
func (f *fixture) receipt() current.Receipt {
	return current.Receipt{Floor: current.Floor{Sequence: 2, Digest: "sha256:" + strings.Repeat("a", 64)}, CheckedAt: f.now, Outcome: current.Cursor{Status: "revoked"}, Witness: current.Cursor{Status: "suspected"}}
}
func (f *fixture) Publish(_ context.Context, d time.Duration) (pub.Publication, error) {
	f.publishes++
	f.budgets = append(f.budgets, d)
	if f.publishHook != nil {
		return f.publishHook(f.publishes)
	}
	return f.publication(), nil
}
func (f *fixture) Fetch(_ context.Context, d time.Duration) ([]byte, error) {
	f.fetches++
	f.budgets = append(f.budgets, d)
	if f.fetchHook != nil {
		return f.fetchHook(f.fetches)
	}
	return []byte("complete public bytes"), nil
}
func (f *fixture) Adopt(_ context.Context, _ string, b []byte, d time.Duration) (current.Receipt, error) {
	f.adopts++
	f.budgets = append(f.budgets, d)
	if f.adoptHook != nil {
		return f.adoptHook(f.adopts, b)
	}
	f.writes++
	return f.receipt(), nil
}
func stages(f *fixture) []string {
	v := []string{}
	for _, e := range f.events {
		v = append(v, e.Stage)
	}
	return v
}

func TestAwaitReadDeadline(t *testing.T) {
	for _, tc := range []struct {
		name   string
		offset time.Duration
		ready  bool
		wantOK bool
	}{
		{"just-before-deadline", -time.Nanosecond, true, true},
		{"at-deadline", 0, true, false},
		{"after-deadline", time.Nanosecond, true, false},
		{"pending-at-deadline", 0, false, false},
	} {
		t.Run(tc.name, func(t *testing.T) {
			f := newFixture()
			limit := time.Duration(f.policy.AttemptMilliseconds) * time.Millisecond
			reads := 0
			value, err := cycle.Await(ctx, f.environment(), f.policy, func(context.Context) (int, bool, error) {
				reads++
				f.now = f.now.Add(limit + tc.offset)
				return 7, tc.ready, nil
			})
			if reads != 1 || f.waits != 0 {
				t.Fatalf("read past deadline was retried: reads=%d waits=%d", reads, f.waits)
			}
			if tc.wantOK {
				if value != 7 || err != nil {
					t.Fatalf("timely read refused: value=%d err=%v", value, err)
				}
			} else if value != 0 || !errors.Is(err, cycle.ErrCycle) {
				t.Fatalf("late read accepted: value=%d err=%v", value, err)
			}
		})
	}
}

func TestCyclePublisherReentersExactProtocol(t *testing.T) {
	f := newFixture()
	original := f.publication()
	f.publishHook = func(n int) (pub.Publication, error) {
		if n < 3 {
			return pub.Publication{}, refused
		}
		return original, nil
	}
	r, e := cycle.PublishUntil(ctx, f.environment(), f.policy, f)
	if e != nil || r.Attempts != 3 || r.RejectedAttempts != 2 || f.publishes != 3 || f.waits != 2 || !r.Publication.State.NotAfter.Equal(original.State.NotAfter) || !bytes.Equal(r.Publication.Envelope, original.Envelope) {
		t.Fatal("publisher retry lost fixed bytes/window or failure count", e)
	}
	if !reflect.DeepEqual(stages(f), []string{"started", "publication-started", "publication-rejected", "waiting", "publication-started", "publication-rejected", "waiting", "publication-started", "publication-confirmed"}) {
		t.Fatal("publisher retry hid rejected attempts", stages(f))
	}
	if f.fetches+f.adopts != 0 {
		t.Fatal("publisher acquired follower capability")
	}
}
func TestCycleTransferRetriesBeforeSingleAdoption(t *testing.T) {
	f := newFixture()
	f.fetchHook = func(n int) ([]byte, error) {
		if n < 3 {
			return []byte("partial bytes must be discarded"), refused
		}
		return []byte("complete public bytes"), nil
	}
	f.adoptHook = func(_ int, b []byte) (current.Receipt, error) {
		if string(b) != "complete public bytes" {
			t.Fatal("partial transfer reached adoption")
		}
		f.writes++
		return f.receipt(), nil
	}
	r, e := cycle.Follow(ctx, f.environment(), f.policy, f, f, current.Witness)
	if e != nil || r.TransferAttempts != 3 || r.RejectedTransfers != 2 || f.fetches != 3 || f.adopts != 1 || f.writes != 1 || f.waits != 2 {
		t.Fatal("transfer retry changed adoption cardinality", e)
	}
	if !reflect.DeepEqual(stages(f), []string{"started", "fetch-started", "fetch-rejected", "waiting", "fetch-started", "fetch-rejected", "waiting", "fetch-started", "adoption-started", "adoption-confirmed"}) {
		t.Fatal("transfer retry hid acquisition failure", stages(f))
	}
}
func TestCycleNeverRetriesAdoption(t *testing.T) {
	for _, name := range []string{"commit-uncertain", "invalid-root", "cancelled-after-commit", "late-adopt", "stale-receipt", "future-receipt", "active-receipt", "outcome-suspected", "bad-floor", "missing-clock", "diagnostics-after-commit"} {
		t.Run(name, func(t *testing.T) {
			f := newFixture()
			c, cancel := context.WithCancel(ctx)
			defer cancel()
			f.adoptHook = func(n int, _ []byte) (current.Receipt, error) {
				f.writes++
				r := f.receipt()
				if n > 1 {
					return r, nil
				}
				switch name {
				case "commit-uncertain", "invalid-root":
					return r, refused
				case "cancelled-after-commit":
					cancel()
				case "late-adopt":
					f.now = f.now.Add(250 * time.Millisecond)
				case "stale-receipt":
					r.CheckedAt = f.now.Add(-time.Nanosecond)
				case "future-receipt":
					r.CheckedAt = f.now.Add(time.Second)
				case "active-receipt":
					r.Outcome.Status = "active"
				case "outcome-suspected":
					r.Outcome.Status = "suspected"
				case "bad-floor":
					r.Floor.Digest = "unconfirmed"
				case "missing-clock":
					r.CheckedAt = time.Time{}
				}
				return r, nil
			}
			if name == "diagnostics-after-commit" {
				f.eventHook = func(e cycle.Event) error {
					if e.Stage == "adoption-confirmed" {
						return refused
					}
					return nil
				}
			}
			r, e := cycle.Follow(c, f.environment(), f.policy, f, f, current.Outcome)
			if e == nil || !reflect.DeepEqual(r, cycle.AdoptionResult{}) || f.adopts != 1 || f.fetches != 1 || f.waits != 0 || f.writes != 1 {
				t.Fatal("adoption retried or partial receipt escaped", name, e, f.adopts, f.fetches, f.writes)
			}
		})
	}
}
func TestCycleNoAdoptionBeforeFullAcquisition(t *testing.T) {
	for _, name := range []string{"partial-error", "empty", "oversized", "late-fetch", "budget-expired", "backward-clock", "cancelled", "diagnostics-before-adopt"} {
		t.Run(name, func(t *testing.T) {
			f := newFixture()
			f.policy.MaxAttempts = 1
			c, cancel := context.WithCancel(ctx)
			defer cancel()
			f.fetchHook = func(_ int) ([]byte, error) {
				switch name {
				case "partial-error":
					return []byte("partial"), refused
				case "empty":
					return nil, nil
				case "oversized":
					return bytes.Repeat([]byte("x"), 65537), nil
				case "late-fetch":
					f.now = f.now.Add(250 * time.Millisecond)
				case "budget-expired":
					f.now = f.now.Add(time.Second)
				case "backward-clock":
					f.now = f.now.Add(-time.Nanosecond)
				case "cancelled":
					cancel()
				}
				return []byte("complete"), nil
			}
			if name == "diagnostics-before-adopt" {
				f.eventHook = func(e cycle.Event) error {
					if e.Stage == "adoption-started" {
						return refused
					}
					return nil
				}
			}
			r, e := cycle.Follow(c, f.environment(), f.policy, f, f, current.Witness)
			if e == nil || !reflect.DeepEqual(r, cycle.AdoptionResult{}) || f.adopts != 0 || f.fetches != 1 {
				t.Fatal("unusable/late transfer reached adoption", name, e, f.adopts)
			}
		})
	}
}
func TestCycleBoundedExhaustion(t *testing.T) {
	for _, publisher := range []bool{false, true} {
		f := newFixture()
		f.fetchHook = func(int) ([]byte, error) { return nil, refused }
		f.publishHook = func(int) (pub.Publication, error) { return pub.Publication{}, refused }
		var e error
		if publisher {
			_, e = cycle.PublishUntil(ctx, f.environment(), f.policy, f)
		} else {
			_, e = cycle.Follow(ctx, f.environment(), f.policy, f, f, current.Witness)
		}
		if e == nil || f.waits != 3 || f.fetches+f.publishes != 4 || f.adopts != 0 || stages(f)[len(f.events)-1] != "attempts-exhausted" {
			t.Fatal("cycle exceeded explicit attempt limit", publisher, e, f.waits, f.fetches, f.publishes)
		}
	}
}
func TestCycleWaitAndClockFailuresStop(t *testing.T) {
	for _, name := range []string{"wait-error", "clock-backward", "wait-over-budget", "cancelled-wait", "insufficient-delay-budget"} {
		t.Run(name, func(t *testing.T) {
			f := newFixture()
			c, cancel := context.WithCancel(ctx)
			defer cancel()
			f.fetchHook = func(int) ([]byte, error) { return nil, refused }
			f.waitHook = func(time.Duration) error {
				switch name {
				case "wait-error":
					return refused
				case "clock-backward":
					f.now = f.now.Add(-time.Nanosecond)
				case "wait-over-budget":
					f.now = f.now.Add(time.Second)
				case "cancelled-wait":
					cancel()
				}
				return nil
			}
			if name == "insufficient-delay-budget" {
				f.policy.DelayMilliseconds = 1000
			}
			r, e := cycle.Follow(c, f.environment(), f.policy, f, f, current.Witness)
			if e == nil || !reflect.DeepEqual(r, cycle.AdoptionResult{}) || f.fetches != 1 || f.adopts != 0 {
				t.Fatal("wait failure allowed more acquisition", name, e, f.fetches)
			}
		})
	}
}
func TestCyclePublisherConfirmationExpiry(t *testing.T) {
	f := newFixture()
	f.policy.MaxElapsedMilliseconds = 5000
	original := f.publication()
	original.State.IssuedAt = f.now.Add(-29 * time.Second)
	original.State.NotBefore = original.State.IssuedAt
	original.State.NotAfter = f.now.Add(time.Second)
	f.publishHook = func(int) (pub.Publication, error) { return original, nil }
	f.eventHook = func(e cycle.Event) error {
		if e.Stage == "publication-confirmed" {
			f.now = original.State.NotAfter
		}
		return nil
	}
	r, e := cycle.PublishUntil(ctx, f.environment(), f.policy, f)
	if e == nil || !reflect.DeepEqual(r, cycle.PublicationResult{}) {
		t.Fatal("expired signed publication escaped after diagnostics")
	}
}
func TestCycleLateDiagnosticsCompletion(t *testing.T) {
	f := newFixture()
	f.eventHook = func(e cycle.Event) error {
		if e.Stage == "adoption-confirmed" {
			f.now = f.now.Add(time.Second)
		}
		return nil
	}
	r, e := cycle.Follow(ctx, f.environment(), f.policy, f, f, current.Witness)
	if e == nil || !reflect.DeepEqual(r, cycle.AdoptionResult{}) || f.adopts != 1 || f.writes != 1 {
		t.Fatal("late cycle completion released an administrative receipt")
	}
}
func TestCyclePublisherResultRefusals(t *testing.T) {
	for _, name := range []string{"active", "future", "expired", "renewed", "no-envelope", "late-call"} {
		t.Run(name, func(t *testing.T) {
			f := newFixture()
			f.policy.MaxAttempts = 1
			f.publishHook = func(int) (pub.Publication, error) {
				r := f.publication()
				switch name {
				case "active":
					r.State.Status = "active"
				case "future":
					r.State.NotBefore = f.now.Add(time.Second)
				case "expired":
					r.State.NotAfter = f.now
				case "renewed":
					r.State.NotAfter = r.State.NotAfter.Add(time.Second)
				case "no-envelope":
					r.Envelope = nil
				case "late-call":
					f.now = f.now.Add(250 * time.Millisecond)
				}
				return r, nil
			}
			r, e := cycle.PublishUntil(ctx, f.environment(), f.policy, f)
			if e == nil || !reflect.DeepEqual(r, cycle.PublicationResult{}) {
				t.Fatal("invalid/late publisher result escaped", name)
			}
		})
	}
}
func TestCyclePolicyBeforeCapabilities(t *testing.T) {
	for _, name := range []string{"attempts-zero", "attempts-too-many", "delay-zero", "delay-too-long", "window-zero", "window-too-long", "attempt-zero", "attempt-too-long", "attempt-exceeds-window", "missing-clock", "missing-waiter", "missing-events", "cancelled", "wrong-purpose"} {
		t.Run(name, func(t *testing.T) {
			f := newFixture()
			c, cancel := context.WithCancel(ctx)
			defer cancel()
			env := f.environment()
			purpose := current.Witness
			switch name {
			case "attempts-zero":
				f.policy.MaxAttempts = 0
			case "attempts-too-many":
				f.policy.MaxAttempts = 17
			case "delay-zero":
				f.policy.DelayMilliseconds = 0
			case "delay-too-long":
				f.policy.DelayMilliseconds = 5001
			case "window-zero":
				f.policy.MaxElapsedMilliseconds = 0
			case "window-too-long":
				f.policy.MaxElapsedMilliseconds = 30001
			case "attempt-zero":
				f.policy.AttemptMilliseconds = 0
			case "attempt-too-long":
				f.policy.AttemptMilliseconds = 15001
			case "attempt-exceeds-window":
				f.policy.AttemptMilliseconds = 1001
			case "missing-clock":
				env.Clock = nil
			case "missing-waiter":
				env.Waiter = nil
			case "missing-events":
				env.Events = nil
			case "cancelled":
				cancel()
			case "wrong-purpose":
				purpose = "release_authority"
			}
			r, e := cycle.Follow(c, env, f.policy, f, f, purpose)
			if e == nil || !reflect.DeepEqual(r, cycle.AdoptionResult{}) || f.fetches+f.adopts+f.publishes != 0 {
				t.Fatal("invalid cycle policy reached capability", name)
			}
		})
	}
}
func TestCycleRemainingBudgetClampsEveryAttempt(t *testing.T) {
	f := newFixture()
	f.policy.MaxElapsedMilliseconds = 350
	f.policy.AttemptMilliseconds = 250
	f.fetchHook = func(int) ([]byte, error) { f.now = f.now.Add(100 * time.Millisecond); return nil, refused }
	_, e := cycle.Follow(ctx, f.environment(), f.policy, f, f, current.Witness)
	if e == nil || !reflect.DeepEqual(f.budgets, []time.Duration{250 * time.Millisecond, 150 * time.Millisecond}) || f.adopts != 0 {
		t.Fatal("cycle passed unclamped time authority to attempt", e, f.budgets)
	}
}
func TestCycleZeroClockBeforeIO(t *testing.T) {
	f := newFixture()
	f.now = time.Time{}
	_, e := cycle.PublishUntil(ctx, f.environment(), f.policy, f)
	if e == nil || f.publishes != 0 {
		t.Fatal("zero cycle clock reached publisher")
	}
}
