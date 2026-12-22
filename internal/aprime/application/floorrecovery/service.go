// Package floorrecovery prepares an owner-assisted complete incarnation cutover
// from externally retained exact public heads. It has no I/O or credential/root
// issuance. The independent retained floors, roster and transport pins are trusted.
package floorrecovery

import (
	"context"
	"errors"
	"math"
	"regexp"
	"slices"
	"strings"

	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// Version fixes the complete public cutover plan's typed wire profile.
const Version = "aprime-floor-recovery/v1"

// ErrRecovery grants no administrative receipt on ambiguity or uncertainty.
var ErrRecovery = errors.New("floor authority recovery rejected or unconfirmed")
var uuid = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var login = regexp.MustCompile(`^[a-z][a-z0-9_]{0,62}$`)
var sha = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Target is an independently retained EXACT head and fresh runtime LOGIN names.
// Verify authenticates historical state with the original pinned roots/clock.
// These inputs must survive the authority backup independently; candidates cannot
// select the enrollment, latest floor, roots or new runtime capabilities.
type Target struct {
	Floor            current.Floor
	Writer, Recovery string
	Verify           fence.Validator
}

// Anchor is operator provisioning for a quiescent fixed enrollment set and a
// fresh, nonreused incarnation. It is not read from the restored backup/candidate.
type Anchor struct {
	ServiceID, PreviousIncarnationID, NextIncarnationID string
	Targets                                             []Target
}

// Entry seeds one new scope with exact public bytes and fresh LOGIN/OID grants.
// Body contains no cached verification flag; actual consumers recheck signatures.
type Entry struct {
	Floor            current.Floor
	Body             []byte
	Writer, Recovery string
}

// Plan binds a complete deterministic enrollment set to one incarnation cutover.
// It is public data; only separately authenticated SQL restore authority may apply
// it. Merely decoding a plan gives neither root trust nor administrative authority.
type Plan struct {
	Version, ServiceID, PreviousIncarnationID, NextIncarnationID string
	Entries                                                      []Entry
}

// Receipt confirms one exact committed cutover. It grants no freshness, outcome
// clearance, CI success or permission to reset/reuse an incarnation.
type Receipt struct {
	ServiceID, PreviousIncarnationID, IncarnationID, PlanDigest string
	EnrollmentCount                                             int64
}

// Codec serializes checkpoint heads and recovery plans and provides the digest used to
// identify their exact bytes. The separately configured verification and installation
// ports check the roots and authorize the cutover.
type Codec interface {
	fence.Codec
	EncodePlan(Plan) ([]byte, error)
}

// Installer uses a separately scoped restore credential. Install never retries
// an uncertain write; Confirm only reads an exact recorded CURRENT cutover.
type Installer interface {
	Install(context.Context, []byte) (Receipt, error)
	Confirm(context.Context, []byte) (Receipt, error)
}

// Prepare authenticates every candidate against the independently retained exact
// floor and root verifier, requires a complete unique set, and fixes plan bytes.
// It reads no storage; expired known deny is historical data, never active trust.
func Prepare(ctx context.Context, a Anchor, candidates []fence.Record, c Codec) (Plan, error) {
	if ctx.Err() != nil || c == nil || !uuid.MatchString(a.ServiceID) || !uuid.MatchString(a.PreviousIncarnationID) || !uuid.MatchString(a.NextIncarnationID) || a.NextIncarnationID == a.PreviousIncarnationID || len(a.Targets) < 1 || len(a.Targets) > 16 || len(candidates) != len(a.Targets) {
		return Plan{}, ErrRecovery
	}
	p := Plan{Version: Version, ServiceID: a.ServiceID, PreviousIncarnationID: a.PreviousIncarnationID, NextIncarnationID: a.NextIncarnationID}
	seen := map[current.Floor]bool{}
	identities := map[string]bool{}
	writers, readers := map[string]bool{}, map[string]bool{}
	for _, t := range a.Targets {
		f := t.Floor
		key := f.CheckpointID + "/" + f.EnrollmentID
		if t.Verify == nil || !uuid.MatchString(f.CheckpointID) || !uuid.MatchString(f.EnrollmentID) || f.Sequence < 1 || f.Sequence >= math.MaxInt64 || !sha.MatchString(f.Digest) || !login.MatchString(t.Writer) || !login.MatchString(t.Recovery) || t.Writer == t.Recovery || identities[key] {
			return Plan{}, ErrRecovery
		}
		identities[key] = true
		writers[t.Writer] = true
		readers[t.Recovery] = true
		var found *fence.Record
		for i := range candidates {
			r := &candidates[i]
			if r.Floor.CheckpointID == f.CheckpointID && r.Floor.EnrollmentID == f.EnrollmentID {
				if found != nil {
					return Plan{}, ErrRecovery
				}
				found = r
			}
		}
		if found == nil || found.ServiceID != a.ServiceID || found.IncarnationID != a.PreviousIncarnationID || found.Floor != f || seen[found.Floor] {
			return Plan{}, ErrRecovery
		}
		seen[found.Floor] = true
		r, err := t.Verify.InspectCheckpoint(ctx, found.Head)
		if err != nil || r.Floor != f {
			return Plan{}, ErrRecovery
		}
		d, err := c.HeadDigest(found.Head)
		if err != nil || d != f.Digest {
			return Plan{}, ErrRecovery
		}
		b, err := c.EncodeHead(found.Head)
		if err != nil {
			return Plan{}, ErrRecovery
		}
		p.Entries = append(p.Entries, Entry{Floor: f, Body: slices.Clone(b), Writer: t.Writer, Recovery: t.Recovery})
	}
	for w := range writers {
		if readers[w] {
			return Plan{}, ErrRecovery
		}
	}
	slices.SortFunc(p.Entries, func(a, b Entry) int {
		if n := strings.Compare(a.Floor.CheckpointID, b.Floor.CheckpointID); n != 0 {
			return n
		}
		return strings.Compare(a.Floor.EnrollmentID, b.Floor.EnrollmentID)
	})
	if ctx.Err() != nil {
		return Plan{}, ErrRecovery
	}
	return p, nil
}

// Apply always prepares from actual roots/exact external floors before touching
// the installer, including on explicit confirmation after lost COMMIT. Any stale
// or foreign receipt returns zero; a failure never rolls back committed denial.
func Apply(ctx context.Context, a Anchor, candidates []fence.Record, c Codec, i Installer, confirm bool) (Receipt, error) {
	if i == nil {
		return Receipt{}, ErrRecovery
	}
	p, err := Prepare(ctx, a, candidates, c)
	if err != nil {
		return Receipt{}, ErrRecovery
	}
	b, err := c.EncodePlan(p)
	if err != nil {
		return Receipt{}, ErrRecovery
	}
	desired := Receipt{ServiceID: p.ServiceID, PreviousIncarnationID: p.PreviousIncarnationID, IncarnationID: p.NextIncarnationID, PlanDigest: c.Digest(b), EnrollmentCount: int64(len(p.Entries))}
	var got Receipt
	if confirm {
		got, err = i.Confirm(ctx, b)
	} else {
		got, err = i.Install(ctx, b)
	}
	if err != nil || ctx.Err() != nil || got != desired {
		return Receipt{}, ErrRecovery
	}
	return got, nil
}
