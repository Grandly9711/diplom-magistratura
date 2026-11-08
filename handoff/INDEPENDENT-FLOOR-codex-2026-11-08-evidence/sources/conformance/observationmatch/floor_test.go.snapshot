package observationmatch_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// memoryFloor models independent CAS/reply faults. Local fsync/crypto are real;
// SQL primary, role and mTLS properties are qualified by the separate PG profile.
type memoryFloor struct {
	r                                fence.Record
	reads, advances                  int
	failRead, loseCommit, staleReply bool
	afterCommit                      func()
	failReadAfter                    bool
	beforeRead                       func()
}

func cloneFloor(r fence.Record) fence.Record {
	r.Head.OutcomeEnvelope = bytes.Clone(r.Head.OutcomeEnvelope)
	r.Head.WitnessEnvelope = bytes.Clone(r.Head.WitnessEnvelope)
	return r
}
func (m *memoryFloor) Read(context.Context) (fence.Record, error) {
	m.reads++
	if m.beforeRead != nil {
		m.beforeRead()
	}
	if m.failRead || m.failReadAfter && m.advances > 0 {
		return fence.Record{}, errors.New("modeled authority unavailable")
	}
	return cloneFloor(m.r), nil
}
func (m *memoryFloor) Advance(_ context.Context, old current.Floor, next current.Head) (fence.Record, error) {
	m.advances++
	if m.r.Floor != old || next.Sequence != old.Sequence+1 {
		return fence.Record{}, errors.New("modeled CAS conflict")
	}
	previous := cloneFloor(m.r)
	d, e := (trustcheckpointfile.Codec{}).HeadDigest(next)
	if e != nil {
		return fence.Record{}, e
	}
	m.r.Head = next
	m.r.Floor = current.Floor{CheckpointID: next.CheckpointID, EnrollmentID: next.EnrollmentID, Sequence: next.Sequence, Digest: d}
	if m.afterCommit != nil {
		m.afterCommit()
	}
	if m.loseCommit {
		return fence.Record{}, errors.New("modeled lost remote COMMIT")
	}
	if m.staleReply {
		return previous, nil
	}
	return cloneFloor(m.r), nil
}
func floorFixture(t *testing.T) (*checkpointFixture, *memoryFloor, *fence.Store) {
	t.Helper()
	f := newCheckpointFixture(t)
	m := &memoryFloor{r: fence.Record{ServiceID: "00000000-0000-0000-0000-00000000fa01", IncarnationID: "00000000-0000-0000-0000-00000000fa02", Floor: f.c.Floor, Head: f.head(t)}}
	local, ok := f.p.Store.(fence.Local)
	if !ok {
		t.Fatal("file local interface")
	}
	s, e := fence.New(local, m, trustcheckpointfile.Codec{}, fence.Pin{ServiceID: m.r.ServiceID, IncarnationID: m.r.IncarnationID, Minimum: f.c.Floor})
	if e != nil {
		t.Fatal(e)
	}
	f.p.Store = s
	return f, m, s
}

func TestFloorFencedActualCryptoAndPersistence(t *testing.T) {
	f, m, _ := floorFixture(t)
	r, e := f.service(t).Verify(context.Background(), f.x.expected, f.x.envelope)
	if e != nil || r.Outcome.CISuccess || r.Checkpoint.Floor != m.r.Floor || f.head(t).Sequence != m.r.Floor.Sequence || m.advances != 1 || m.reads != 2 {
		t.Fatal("independent confirmed floor/result mismatch", r, e)
	}
}
func TestFloorRollbackBothCacheAndOldConfig(t *testing.T) {
	f, m, s := floorFixture(t)
	b := f.bundle(t, 1, 4, 1, "revoked", nil, nil)
	if _, e := f.service(t).Adopt(context.Background(), current.Witness, b); e != nil {
		t.Fatal(e)
	}
	if e := os.WriteFile(filepath.Join(f.dir, "head.json"), f.initial, 0600); e != nil {
		t.Fatal(e)
	}
	before := m.advances
	currentVerifyRefused(t, f, "independent-floor-rollback")
	if m.advances != before {
		t.Fatal("rolled-back cache reached remote CAS")
	}
	r, e := s.Recover(context.Background(), f.service(t))
	if e != nil || r.Floor != m.r.Floor || r.Witness.Status != "revoked" {
		t.Fatal("read-only forward recovery failed", r, e)
	}
	currentVerifyRefused(t, f, "retained-deny-after-recovery")
}
func TestFloorRequiresExactAuthority(t *testing.T) {
	for _, fault := range []string{"offline", "ahead", "fork", "service", "incarnation", "digest", "body"} {
		t.Run(fault, func(t *testing.T) {
			f, m, _ := floorFixture(t)
			switch fault {
			case "offline":
				m.failRead = true
			case "ahead":
				h := f.head(t)
				h.Sequence++
				f.write(t, h)
			case "fork":
				h := f.head(t)
				h.CheckedAt = h.CheckedAt.Add(-1)
				f.write(t, h)
			case "service":
				m.r.ServiceID = "00000000-0000-0000-0000-00000000ffff"
			case "incarnation":
				m.r.IncarnationID = "00000000-0000-0000-0000-00000000ffff"
			case "digest":
				m.r.Floor.Digest = "sha256:" + string(bytes.Repeat([]byte{'f'}, 64))
			case "body":
				m.r.Head.Sequence++
			}
			currentVerifyRefused(t, f, "floor-"+fault)
			if m.advances != 0 {
				t.Fatalf("invalid authority/cache reached CAS: %s", fault)
			}
		})
	}
}

func TestFloorForkAboveStaticMinimum(t *testing.T) {
	f, m, _ := floorFixture(t)
	f.clock.now = f.clock.now.Add(time.Millisecond)
	if _, e := f.service(t).Verify(context.Background(), f.x.expected, f.x.envelope); e != nil {
		t.Fatal(e)
	}
	h := f.head(t)
	h.CheckedAt = h.CheckedAt.Add(-time.Nanosecond)
	f.write(t, h)
	before := m.advances
	currentVerifyRefused(t, f, "floor-fork-above-static-minimum")
	if m.advances != before {
		t.Fatal("same-sequence fork reached authority CAS")
	}
}

func TestFloorPostPersistenceAuthorityAdvanced(t *testing.T) {
	f, m, _ := floorFixture(t)
	m.beforeRead = func() {
		if m.advances == 0 {
			return
		}
		m.beforeRead = nil
		m.r.Head.Sequence++
		m.r.Floor.Sequence = m.r.Head.Sequence
		d, e := (trustcheckpointfile.Codec{}).HeadDigest(m.r.Head)
		if e != nil {
			t.Fatal(e)
		}
		m.r.Floor.Digest = d
	}
	currentVerifyRefused(t, f, "floor-advanced-before-reconfirmation")
	if f.head(t).Sequence != 2 || m.r.Floor.Sequence != 3 {
		t.Fatal("modeled concurrent advance did not leave authority ahead")
	}
}
func TestFloorUncertainRemoteCommitNeedsRecovery(t *testing.T) {
	for _, fault := range []string{"lost", "stale-reply", "local-failure", "reconfirm"} {
		t.Run(fault, func(t *testing.T) {
			f, m, s := floorFixture(t)
			switch fault {
			case "lost":
				m.loseCommit = true
			case "stale-reply":
				m.staleReply = true
			case "local-failure":
				m.afterCommit = func() {
					if e := os.Chmod(f.dir, 0500); e != nil {
						t.Fatal(e)
					}
				}
			case "reconfirm":
				m.failReadAfter = true
			}
			b := f.bundle(t, 1, 4, 1, "revoked", nil, nil)
			currentAdoptRefused(t, f, current.Witness, "floor-"+fault, b)
			if m.r.Floor.Sequence != 2 {
				t.Fatal("authority did not commit before uncertainty")
			}
			if fault == "local-failure" {
				if e := os.Chmod(f.dir, 0700); e != nil {
					t.Fatal(e)
				}
			}
			if fault != "reconfirm" && f.head(t).Sequence != 1 {
				t.Fatal("local wrote after unconfirmed authority")
			}
			m.loseCommit = false
			m.staleReply = false
			m.afterCommit = nil
			m.failReadAfter = false
			r, e := s.Recover(context.Background(), f.service(t))
			if e != nil || r.Floor != m.r.Floor || r.Witness.Status != "revoked" {
				t.Fatal("uncertain commit recovery failed", e)
			}
			currentVerifyRefused(t, f, "floor-deny-recovered")
		})
	}
}
func TestFloorRecoveryAuthenticatesStoredSignature(t *testing.T) {
	f, m, s := floorFixture(t)
	b := f.bundle(t, 1, 4, 1, "revoked", nil, ed25519.NewKeyFromSeed(bytes.Repeat([]byte{98}, 32)))
	raw, e := (trustcheckpointfile.Codec{}).PublicationEnvelope(b)
	if e != nil {
		t.Fatal(e)
	}
	m.r.Head.Sequence++
	m.r.Head.WitnessEnvelope = raw
	d, e := (trustcheckpointfile.Codec{}).HeadDigest(m.r.Head)
	if e != nil {
		t.Fatal(e)
	}
	m.r.Floor.Sequence = m.r.Head.Sequence
	m.r.Floor.Digest = d
	if r, e := s.Recover(context.Background(), f.service(t)); e == nil || r.Floor.Sequence != 0 {
		t.Fatal("authority labels replaced actual recovery root crypto")
	}
	if f.head(t).Sequence != 1 {
		t.Fatal("bad recovery altered local head")
	}
}
func TestFloorRecoveryRefusesBackwardAndFork(t *testing.T) {
	for _, fault := range []string{"ahead", "fork", "enrollment"} {
		t.Run(fault, func(t *testing.T) {
			f, _, s := floorFixture(t)
			h := f.head(t)
			switch fault {
			case "ahead":
				h.Sequence++
			case "fork":
				h.CheckedAt = h.CheckedAt.Add(-1)
			case "enrollment":
				h.EnrollmentID = "00000000-0000-0000-0000-00000000ffff"
			}
			f.write(t, h)
			if r, e := s.Recover(context.Background(), f.service(t)); e == nil || r.Floor.Sequence != 0 {
				t.Fatalf("invalid local state recovered: %s", fault)
			}
		})
	}
}
