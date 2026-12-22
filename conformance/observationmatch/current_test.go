package observationmatch_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/json"
	"errors"
	"math"
	"os"
	"path/filepath"
	"strings"
	"syscall"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

// checkpointClock supplies the controlled time at which the consumer evaluates checkpoint
// freshness and the admitted evidence in current-mode tests.
type checkpointClock struct{ now time.Time }

func (c *checkpointClock) Now() time.Time { return c.now }

// checkpointFixture reuses actual root/Witness/ECDSA unit signatures and a real
// Linux file store. Only clock and explicitly marked reply-loss timing are models;
// the live profile separately uses actual publisher events and process time.
type checkpointFixture struct {
	x       *offlineFixture
	c       current.Config
	p       current.Ports
	clock   *checkpointClock
	dir     string
	initial []byte
}

func newCheckpointFixture(t *testing.T) *checkpointFixture {
	t.Helper()
	x := newOfflineFixture(t)
	clock := &checkpointClock{x.config.AsOf}
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	h := current.Head{Version: current.Version, CheckpointID: "00000000-0000-0000-0000-00000000cc01", EnrollmentID: "00000000-0000-0000-0000-00000000cc02", Sequence: 1, CheckedAt: clock.now, OutcomeEnvelope: bytes.Clone(x.config.OutcomeStateEnvelope), WitnessEnvelope: bytes.Clone(x.config.WitnessStateEnvelope)}
	b, err := json.Marshal(h)
	if err != nil {
		t.Fatal(err)
	}
	for name, data := range map[string][]byte{"head.json": b, "lock": {}} {
		if err := os.WriteFile(filepath.Join(dir, name), data, 0600); err != nil {
			t.Fatal(err)
		}
	}
	store, err := trustcheckpointfile.Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	codec := trustcheckpointfile.Codec{}
	digest, err := codec.HeadDigest(h)
	if err != nil {
		t.Fatal(err)
	}
	trust := x.config
	trust.AsOf = time.Time{}
	return &checkpointFixture{x: x, c: current.Config{Floor: current.Floor{CheckpointID: h.CheckpointID, EnrollmentID: h.EnrollmentID, Sequence: 1, Digest: digest}, Trust: trust}, p: current.Ports{Store: store, Clock: clock, Codec: codec, Verify: offlinePorts()}, clock: clock, dir: dir, initial: bytes.Clone(b)}
}
func (f *checkpointFixture) service(t *testing.T) *current.Service {
	t.Helper()
	s, e := current.New(f.p, f.c)
	if e != nil {
		t.Fatal(e)
	}
	return s
}
func (f *checkpointFixture) head(t *testing.T) current.Head {
	t.Helper()
	b, e := os.ReadFile(filepath.Join(f.dir, "head.json"))
	if e != nil {
		t.Fatal(e)
	}
	var h current.Head
	if json.Unmarshal(b, &h) != nil {
		t.Fatal("checkpoint decode")
	}
	return h
}
func (f *checkpointFixture) write(t *testing.T, h current.Head) {
	t.Helper()
	b, e := json.Marshal(h)
	if e != nil {
		t.Fatal(e)
	}
	if e = os.WriteFile(filepath.Join(f.dir, "head.json"), b, 0600); e != nil {
		t.Fatal(e)
	}
}
func (f *checkpointFixture) bundle(t *testing.T, index int, revision, epoch int64, status string, mutate func(*offline.KeyState), root ed25519.PrivateKey) []byte {
	t.Helper()
	v := f.x.state[index]
	v.Revision, v.Epoch, v.Status = revision, epoch, status
	v.IssuedAt = f.clock.now
	v.NotBefore = v.IssuedAt
	v.NotAfter = v.IssuedAt.Add(30 * time.Second)
	if mutate != nil {
		mutate(&v)
	}
	payload, e := json.Marshal(v)
	if e != nil {
		t.Fatal(e)
	}
	if root == nil {
		root = f.x.root[index]
	}
	envelope, e := dsse.Sign(context.Background(), offline.StatePayloadType, payload, "untrusted hint", root)
	if e != nil {
		t.Fatal(e)
	}
	b, e := json.Marshal(struct{ Envelope []byte }{envelope})
	if e != nil {
		t.Fatal(e)
	}
	return b
}
func currentVerifyRefused(t *testing.T, f *checkpointFixture, name string) {
	t.Helper()
	r, e := f.service(t).Verify(context.Background(), f.x.expected, f.x.envelope)
	if e == nil || r.Outcome.PayloadDigest != "" {
		t.Fatalf("current verification refusal missing: %s", name)
	}
}
func currentAdoptRefused(t *testing.T, f *checkpointFixture, purpose, name string, b []byte) {
	t.Helper()
	r, e := f.service(t).Adopt(context.Background(), purpose, b)
	if e == nil || r.Floor.Sequence != 0 {
		t.Fatalf("checkpoint adoption refusal missing: %s", name)
	}
}

func TestCurrentUsesClockAndPersistsBeforeResult(t *testing.T) {
	f := newCheckpointFixture(t)
	f.clock.now = f.clock.now.Add(time.Millisecond)
	r, e := f.service(t).Verify(context.Background(), f.x.expected, f.x.envelope)
	if e != nil || r.Outcome.CISuccess || r.Outcome.Verdict != "reconciled_absent" || !r.Outcome.AsOf.Equal(f.clock.now) || r.Checkpoint.Floor.Sequence != 2 || f.head(t).Sequence != 2 {
		t.Fatal("current absence lost clock/persistence/non-success contract", r, e)
	}
}

func TestCurrentStickyDenyAcrossReopenAndExpiry(t *testing.T) {
	for i, purpose := range []string{current.Outcome, current.Witness} {
		t.Run(purpose, func(t *testing.T) {
			f := newCheckpointFixture(t)
			b := f.bundle(t, i, 4, f.x.state[i].Epoch+1, "revoked", nil, nil)
			r, e := f.service(t).Adopt(context.Background(), purpose, b)
			if e != nil || r.Floor.Sequence != 2 {
				t.Fatal(e)
			}
			raw := bytes.Clone(f.head(t).OutcomeEnvelope)
			if i == 1 {
				raw = bytes.Clone(f.head(t).WitnessEnvelope)
			}
			currentVerifyRefused(t, f, "known-deny")
			f.clock.now = f.clock.now.Add(31 * time.Second)
			r, e = f.service(t).Adopt(context.Background(), purpose, b)
			if e != nil || r.Floor.Sequence != 3 {
				t.Fatal("known expired deny replay failed or renewed", e)
			}
			h := f.head(t)
			got := h.OutcomeEnvelope
			if i == 1 {
				got = h.WitnessEnvelope
			}
			if !bytes.Equal(raw, got) {
				t.Fatal("deny replay renewed signed bytes")
			}
			currentVerifyRefused(t, f, "expired-deny")
		})
	}
}

func TestCurrentDenyAdoptionRefusals(t *testing.T) {
	for _, fault := range []string{"revision", "epoch", "fork", "weaken", "active", "scope", "key", "bundle", "purpose", "root", "stale", "future"} {
		t.Run(fault, func(t *testing.T) {
			f := newCheckpointFixture(t)
			old := f.bundle(t, 1, 5, 2, "revoked", nil, nil)
			if _, e := f.service(t).Adopt(context.Background(), current.Witness, old); e != nil {
				t.Fatal(e)
			}
			before := f.head(t)
			revision, epoch, status := int64(6), int64(2), "revoked"
			var mutate func(*offline.KeyState)
			var root ed25519.PrivateKey
			switch fault {
			case "revision":
				revision = 4
			case "epoch":
				epoch = 1
			case "fork":
				revision = 5
				mutate = func(v *offline.KeyState) {
					v.IssuedAt = v.IssuedAt.Add(-time.Nanosecond)
					v.NotBefore = v.IssuedAt
					v.NotAfter = v.IssuedAt.Add(30 * time.Second)
				}
			case "weaken":
				status = "suspected"
			case "active":
				status = "active"
			case "scope":
				mutate = func(v *offline.KeyState) { v.Scope.Namespace = "foreign" }
			case "key":
				mutate = func(v *offline.KeyState) { v.KeyID = "00000000-0000-0000-0000-00000000ffff" }
			case "bundle":
				mutate = func(v *offline.KeyState) { v.BundleDigest = "sha256:" + strings.Repeat("f", 64) }
			case "purpose":
				mutate = func(v *offline.KeyState) { v.Purpose = current.Outcome }
			case "root":
				root = ed25519.NewKeyFromSeed(bytes.Repeat([]byte{98}, 32))
			case "stale":
				mutate = func(v *offline.KeyState) {
					v.IssuedAt = v.IssuedAt.Add(-30 * time.Second)
					v.NotBefore = v.IssuedAt
					v.NotAfter = f.clock.now
				}
			case "future":
				mutate = func(v *offline.KeyState) {
					v.IssuedAt = v.IssuedAt.Add(time.Second)
					v.NotBefore = v.IssuedAt
					v.NotAfter = v.IssuedAt.Add(30 * time.Second)
				}
			}
			b := f.bundle(t, 1, revision, epoch, status, mutate, root)
			currentAdoptRefused(t, f, current.Witness, fault, b)
			after := f.head(t)
			if after.Sequence != before.Sequence || !bytes.Equal(after.WitnessEnvelope, before.WitnessEnvelope) {
				t.Fatal("rejected candidate changed checkpoint")
			}
		})
	}
}

func TestCurrentDenyFreshnessExclusiveBoundary(t *testing.T) {
	f := newCheckpointFixture(t)
	f.c.Trust.MaxSnapshotAgeMilliseconds = 1000
	b := f.bundle(t, 1, 4, 1, "suspected", nil, nil)
	f.clock.now = f.clock.now.Add(time.Second)
	currentAdoptRefused(t, f, current.Witness, "exclusive-age-boundary", b)
}
func TestCurrentAdoptsDenyWithExpiredCompanion(t *testing.T) {
	f := newCheckpointFixture(t)
	f.clock.now = f.clock.now.Add(31 * time.Second)
	b := f.bundle(t, 1, 4, 1, "suspected", nil, nil)
	if _, e := f.service(t).Adopt(context.Background(), current.Witness, b); e != nil {
		t.Fatal("expired companion blocked independent deny", e)
	}
	currentVerifyRefused(t, f, "independent-deny")
}

func TestCurrentExternalRestoreFloor(t *testing.T) {
	for _, fault := range []string{"rollback", "fork", "enrollment"} {
		t.Run(fault, func(t *testing.T) {
			f := newCheckpointFixture(t)
			b := f.bundle(t, 1, 4, 1, "revoked", nil, nil)
			r, e := f.service(t).Adopt(context.Background(), current.Witness, b)
			if e != nil {
				t.Fatal(e)
			}
			f.c.Floor = r.Floor
			h := f.head(t)
			switch fault {
			case "rollback":
				if e := os.WriteFile(filepath.Join(f.dir, "head.json"), f.initial, 0600); e != nil {
					t.Fatal(e)
				}
			case "fork":
				h.WitnessEnvelope = bytes.Clone(f.x.config.WitnessStateEnvelope)
				f.write(t, h)
			case "enrollment":
				h.Sequence++
				h.EnrollmentID = "00000000-0000-0000-0000-00000000ffff"
				f.write(t, h)
			}
			currentAdoptRefused(t, f, current.Witness, "restore-"+fault, b)
		})
	}
}

// checkpointReplyLoss wraps the checkpoint store to exercise an error visible to the
// caller around an update. The harness can inspect the persisted checkpoint separately
// from the reported outcome.
type checkpointReplyLoss struct {
	current.Store
	after func()
	fail  bool
}

func (s checkpointReplyLoss) Update(ctx context.Context, change func(context.Context, current.Head) (current.Head, error)) (current.Head, error) {
	h, e := s.Store.Update(ctx, change)
	if e != nil {
		return current.Head{}, e
	}
	if s.after != nil {
		s.after()
	}
	if s.fail {
		return current.Head{}, errors.New("modeled loss after actual durable write")
	}
	return h, nil
}
func TestCurrentUncertainPersistence(t *testing.T) {
	for _, action := range []string{"adopt", "verify"} {
		t.Run(action, func(t *testing.T) {
			f := newCheckpointFixture(t)
			original := f.p.Store
			f.p.Store = checkpointReplyLoss{Store: original, fail: true}
			b := f.bundle(t, 1, 4, 1, "revoked", nil, nil)
			if action == "adopt" {
				currentAdoptRefused(t, f, current.Witness, "uncertain-persistence", b)
			} else {
				currentVerifyRefused(t, f, "uncertain-persistence")
			}
			if f.head(t).Sequence != 2 {
				t.Fatal("reply loss fixture did not persist")
			}
			f.p.Store = original
			if action == "adopt" {
				currentVerifyRefused(t, f, "durable-deny-after-reply-loss")
				if _, e := f.service(t).Adopt(context.Background(), current.Witness, b); e != nil {
					t.Fatal(e)
				}
			} else {
				if _, e := f.service(t).Verify(context.Background(), f.x.expected, f.x.envelope); e != nil {
					t.Fatal(e)
				}
			}
		})
	}
}
func TestCurrentTimeRecheckedAfterPersistence(t *testing.T) {
	for _, action := range []string{"verify", "adopt"} {
		for _, fault := range []string{"expired", "rollback"} {
			t.Run(action+"-"+fault, func(t *testing.T) {
				f := newCheckpointFixture(t)
				f.c.Trust.MaxSnapshotAgeMilliseconds = 1000
				original := f.p.Store
				f.p.Store = checkpointReplyLoss{Store: original, after: func() {
					if fault == "expired" {
						f.clock.now = f.clock.now.Add(time.Second)
					} else {
						f.clock.now = f.clock.now.Add(-time.Nanosecond)
					}
				}}
				if action == "verify" {
					currentVerifyRefused(t, f, "post-persistence-"+fault)
				} else {
					currentAdoptRefused(t, f, current.Witness, "post-persistence-"+fault, f.bundle(t, 1, 4, 1, "revoked", nil, nil))
				}
				if f.head(t).Sequence != 2 {
					t.Fatal("timing model did not cross actual persistence")
				}
			})
		}
	}
}

func TestCurrentCachedSignatureIsVerified(t *testing.T) {
	f := newCheckpointFixture(t)
	b := f.bundle(t, 1, 4, 1, "revoked", nil, ed25519.NewKeyFromSeed(bytes.Repeat([]byte{98}, 32)))
	raw, e := (trustcheckpointfile.Codec{}).PublicationEnvelope(b)
	if e != nil {
		t.Fatal(e)
	}
	h := f.head(t)
	h.Sequence++
	h.WitnessEnvelope = raw
	f.write(t, h)
	currentAdoptRefused(t, f, current.Witness, "cached-signature", f.bundle(t, 1, 5, 1, "revoked", nil, nil))
}
func TestCurrentRejectsCallerAsOf(t *testing.T) {
	f := newCheckpointFixture(t)
	f.c.Trust.AsOf = f.clock.now
	if _, e := current.New(f.p, f.c); e == nil {
		t.Fatal("current consumer accepted caller AsOf")
	}
}
func TestCurrentCounterExhaustionDoesNotWrite(t *testing.T) {
	f := newCheckpointFixture(t)
	h := f.head(t)
	h.Sequence = math.MaxInt64 - 1
	f.write(t, h)
	currentVerifyRefused(t, f, "sequence-exhausted")
	if f.head(t).Sequence != math.MaxInt64-1 {
		t.Fatal("counter exhaustion wrote unloadable head")
	}
}

func TestCurrentFileProvisioning(t *testing.T) {
	for _, fault := range []string{"missing", "broad", "symlink", "hardlink"} {
		t.Run(fault, func(t *testing.T) {
			f := newCheckpointFixture(t)
			path := filepath.Join(f.dir, "head.json")
			switch fault {
			case "missing":
				if e := os.Remove(path); e != nil {
					t.Fatal(e)
				}
			case "broad":
				if e := os.Chmod(path, 0644); e != nil {
					t.Fatal(e)
				}
			case "symlink":
				if e := os.Rename(path, path+".original"); e != nil {
					t.Fatal(e)
				}
				if e := os.Symlink(path+".original", path); e != nil {
					t.Fatal(e)
				}
			case "hardlink":
				if e := os.Link(path, path+".link"); e != nil {
					t.Fatal(e)
				}
			}
			if _, e := trustcheckpointfile.Open(f.dir); e == nil {
				t.Fatal("unsafe checkpoint provisioning accepted:", fault)
			}
		})
	}
}
func TestCurrentFileLockCancellation(t *testing.T) {
	f := newCheckpointFixture(t)
	lock, e := os.OpenFile(filepath.Join(f.dir, "lock"), os.O_RDWR, 0)
	if e != nil {
		t.Fatal(e)
	}
	defer lock.Close()
	if e = syscall.Flock(int(lock.Fd()), syscall.LOCK_EX); e != nil {
		t.Fatal(e)
	}
	defer syscall.Flock(int(lock.Fd()), syscall.LOCK_UN)
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Millisecond)
	defer cancel()
	if _, e = f.service(t).Verify(ctx, f.x.expected, f.x.envelope); e == nil {
		t.Fatal("checkpoint bypassed held flock")
	}
	if f.head(t).Sequence != 1 {
		t.Fatal("cancelled lock wait changed checkpoint")
	}
}

func TestCurrentTransportHintsDoNotChooseTrust(t *testing.T) {
	f := newCheckpointFixture(t)
	b := f.bundle(t, 1, 4, 1, "revoked", nil, nil)
	var v map[string]any
	if json.Unmarshal(b, &v) != nil {
		t.Fatal("fixture")
	}
	v["State"] = map[string]any{"status": "active"}
	v["Anchor"] = map[string]any{"MinimumRevision": 999, "RootKeyDigest": "sha256:" + strings.Repeat("f", 64)}
	v["Source"] = map[string]any{"Actor": "spoofed"}
	b, _ = json.Marshal(v)
	r, e := f.service(t).Adopt(context.Background(), current.Witness, b)
	if e != nil || r.Witness.Status != "revoked" || r.Witness.Revision != 4 {
		t.Fatal("unsigned transport changed trust decision", r, e)
	}
}

// staleCheckpointReply models a buggy stale return AFTER the real file commit.
// It cannot undo that commit and is not an injected filesystem failure.
type staleCheckpointReply struct {
	current.Store
	old current.Head
}

func (s staleCheckpointReply) Update(ctx context.Context, change func(context.Context, current.Head) (current.Head, error)) (current.Head, error) {
	_, err := s.Store.Update(ctx, change)
	if err != nil {
		return current.Head{}, err
	}
	return s.old, nil
}
func TestCurrentRejectsStalePersistenceReply(t *testing.T) {
	for _, action := range []string{"adopt", "verify"} {
		t.Run(action, func(t *testing.T) {
			f := newCheckpointFixture(t)
			f.p.Store = staleCheckpointReply{f.p.Store, f.head(t)}
			if action == "adopt" {
				r, e := f.service(t).Adopt(context.Background(), current.Witness, f.bundle(t, 1, 4, 1, "revoked", nil, nil))
				if e == nil || r.Floor.Sequence != 0 {
					t.Fatal("current returned stale persistence reply: adopt")
				}
			} else {
				r, e := f.service(t).Verify(context.Background(), f.x.expected, f.x.envelope)
				if e == nil || r.Outcome.PayloadDigest != "" {
					t.Fatal("current returned stale persistence reply: verify")
				}
			}
			if f.head(t).Sequence != 2 {
				t.Fatal("stale reply model did not cross real persistence")
			}
		})
	}
}
