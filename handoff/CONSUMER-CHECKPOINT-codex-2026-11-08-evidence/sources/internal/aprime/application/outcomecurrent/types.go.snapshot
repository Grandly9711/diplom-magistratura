// Package outcomecurrent keeps accepted deny snapshots in a durable consumer
// checkpoint and verifies an outcome at a trusted process-clock sample. It owns
// no DB, private key, KMS, Kubernetes or network distribution capability.
package outcomecurrent

import (
	"context"
	"errors"
	"time"

	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

const (
	// Version identifies the owner-provisioned pair checkpoint wire profile.
	Version = "aprime-consumer-checkpoint/v1"
	// Outcome selects the externally enrolled outcome root, never an envelope hint.
	Outcome = "outcome_attestation"
	// Witness selects the independent externally enrolled observation root.
	Witness = "observation_witness"
)

// ErrCurrent returns neither a verified result nor confirmed checkpoint receipt
// for stale, foreign, conflicting, rolled-back or uncertain state.
var ErrCurrent = errors.New("current outcome or consumer checkpoint rejected or unavailable")

// Head is owner-provisioned persistent public data. Envelopes are authenticated
// at every use; the filesystem's sequence/time are trusted only under the stated
// owner/restore-floor assumptions. No status flag is cached as crypto authority.
type Head struct {
	Version, CheckpointID, EnrollmentID string
	Sequence                            int64
	CheckedAt                           time.Time
	OutcomeEnvelope, WitnessEnvelope    []byte
}

// Floor is retained by the operator outside the checkpoint's rollback domain.
// A head below Sequence, or with a different digest at that sequence, refuses.
// Restoring both this floor and the directory cannot be detected locally.
type Floor struct {
	CheckpointID, EnrollmentID string
	Sequence                   int64
	Digest                     string
}

// Clock supplies trusted wall time at use, not a candidate/controller timestamp.
// The application samples again after durable I/O before releasing any result.
type Clock interface{ Now() time.Time }

// Store serializes processes through a callback and confirmed durable update.
// It never creates missing state. Failure returns zero even after uncertain rename
// or sync; the caller must not roll back a deny that may already be persistent.
type Store interface {
	Update(context.Context, func(context.Context, Head) (Head, error)) (Head, error)
}

// Codec hashes the canonical typed head and extracts only opaque envelope bytes
// from a bounded publisher transport bundle. Its unsigned Anchor/State/Source
// fields never select trust or override authenticated payload fields.
type Codec interface {
	Digest([]byte) string
	HeadDigest(Head) (string, error)
	PublicationEnvelope([]byte) ([]byte, error)
}

// Cursor is receipt metadata derived from actually verified state. It is not a
// fresh signature or a clearance; known deny remains deny after its window ends.
type Cursor struct {
	SnapshotID, EnvelopeDigest, Status string
	Epoch, Revision                    int64
}

// Receipt confirms a persisted assessment and supplies an external restore floor.
// CheckedAt does not change signed snapshot times or renew a trust/evidence TTL.
type Receipt struct {
	Floor            Floor
	CheckedAt        time.Time
	Outcome, Witness Cursor
}

// Result pairs the existing non-success outcome with the exact consumer floor
// used. It is point-in-time knowledge, never current global trust or CI success.
type Result struct {
	Outcome    offline.Result
	Checkpoint Receipt
}

// Ports are public-only consumer capabilities. Actual state/outcome/Witness
// crypto is injected through the existing offline verification ports.
type Ports struct {
	Store  Store
	Clock  Clock
	Codec  Codec
	Verify offline.Ports
}

// Config fixes independent roots, original active baselines and external floor.
// Trust.AsOf MUST be zero: Verify supplies process clock, never configuration.
type Config struct {
	Floor Floor
	Trust offline.Config
}
