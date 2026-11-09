// Package observationmatch inspects the latest challenge's authenticated facts
// against a separately retained Create intent. Its result neither finalizes an
// Attempt nor creates ownership, retry permission or an external outcome.
package observationmatch

import (
	"context"
	"errors"
	"slices"
	"time"

	obs "pipeline-tool/internal/aprime/application/observation"
)

// Profile names the explicitly owned Deployment fields, not a full-spec hash.
const Profile = "aprime/deployment-owned-fields/v1"

// ProfileV2 names the separately selected default-aware Deployment/template
// inspection. It proves neither the running Pod nor a terminal outcome.
const ProfileV2 = "aprime/deployment-owned-fields/v2"

// ErrEvidence returns no inspection on foreign, stale, missing or ambiguous data.
var ErrEvidence = errors.New("observation matching evidence unavailable or rejected")

// Expected is independently retained authenticated intent/plan context. It never
// comes from the response or a DB signature label. TargetDigest is the separate
// opaque Effect scope binding; TemplateDigest hashes the exact Create bytes.
type Expected struct {
	StoreID, OperationID, EffectID, AttemptID, ResourceID                string
	TargetDigest, TemplateDigest, OwnerAnnotation, OwnerRef, ExpectedUID string
	Template                                                             []byte
}

// Current is one coherent store snapshot of the last issued round. A pending
// or body-less round must not be replaced by an older favorable observation.
type Current struct {
	Round        int64
	RequestID    string
	Stored       obs.Stored
	ResponseBody []byte
}

// Store supplies only the latest round for the requested Attempt under a lock.
// A missing answer/body or unavailable store returns an error, never a fallback.
type Store interface {
	Current(context.Context, string) (Current, error)
}

// Projection evaluates the documented fields and verifies exact template/body
// digests and signed response metadata. Encoding/crypto stay behind adapters.
type Projection interface {
	Compare(Expected, obs.Message, []byte) (bool, error)
}

// Result is a point-in-time factual assessment with explicit unknown history.
// Unbound matching fields do not identify which Attempt created an incarnation.
type Result struct {
	Profile, DesiredState, Incarnation, EffectHistory                        string
	Round                                                                    int64
	RequestID, VerificationID, PayloadDigest, ResponseDigest, TemplateDigest string
	// AsOf is the coherent store snapshot's DB time, not a validity guarantee
	// after this read. Another issued round can immediately supersede it.
	AsOf time.Time
}

// Service wires separate read, verification and projection capabilities. It has
// no state-write, mutation, finalization or signing port.
type Service struct {
	store      Store
	verifier   obs.Verifier
	projection Projection
	scope      obs.Scope
	trust      obs.Trust
	profile    string
}

// New fixes external trust and scope before reading a candidate. Keys are copied;
// malformed authority is subsequently refused by Authenticate, never inferred.
func New(store Store, verifier obs.Verifier, projection Projection, scope obs.Scope, trust obs.Trust) (*Service, error) {
	return newService(store, verifier, projection, scope, trust, Profile)
}

// NewV2 wires only the explicit v2 inspection path. Bootstrap must supply its
// v2 projection; existing selection/finalization/outcome services remain v1.
// The result is read-only, unbound factual metadata, never a signing grant.
func NewV2(store Store, verifier obs.Verifier, projection Projection, scope obs.Scope, trust obs.Trust) (*Service, error) {
	return newService(store, verifier, projection, scope, trust, ProfileV2)
}

func newService(store Store, verifier obs.Verifier, projection Projection, scope obs.Scope, trust obs.Trust, profile string) (*Service, error) {
	if store == nil || verifier == nil || projection == nil {
		return nil, ErrEvidence
	}
	trust.PublicKey = slices.Clone(trust.PublicKey)
	return &Service{store, verifier, projection, scope, trust, profile}, nil
}

// Inspect authenticates the last issued answer, binds the exact retained target
// and reports fields/current absence. Any newer unanswered/invalid round blocks
// progress. A nil error grants no future use after another round is issued.
func (s *Service) Inspect(ctx context.Context, expected Expected) (Result, error) {
	if s == nil || ctx.Err() != nil || expected.AttemptID == "" {
		return Result{}, ErrEvidence
	}
	expected.Template = slices.Clone(expected.Template)
	current, err := s.store.Current(ctx, expected.AttemptID)
	if err != nil || current.Round < 1 || current.RequestID == "" {
		return Result{}, ErrEvidence
	}
	return assess(ctx, expected, current, s.scope, s.trust, s.verifier, s.projection, s.profile)
}

// Assess authenticates a supplied coherent store snapshot against retained work.
// Selection services use the same checks inside their own locked transaction.
// This pure assessment creates no durable selection or future-use permission.
func Assess(ctx context.Context, expected Expected, current Current, scope obs.Scope, trust obs.Trust, verifier obs.Verifier, projection Projection) (Result, error) {
	return assess(ctx, expected, current, scope, trust, verifier, projection, Profile)
}

func assess(ctx context.Context, expected Expected, current Current, scope obs.Scope, trust obs.Trust, verifier obs.Verifier, projection Projection, profile string) (Result, error) {
	if ctx.Err() != nil || current.Round < 1 || current.RequestID == "" || projection == nil {
		return Result{}, ErrEvidence
	}
	stored := current.Stored
	message, err := obs.Authenticate(ctx, stored, scope, trust, verifier)
	q := message.Challenge
	if err != nil || q.RequestID != current.RequestID || q.StoreID != expected.StoreID || q.OperationID != expected.OperationID || q.EffectID != expected.EffectID || q.AttemptID != expected.AttemptID || q.ResourceID != expected.ResourceID || q.TargetDigest != expected.TargetDigest || q.ExpectedUID != expected.ExpectedUID || expected.TemplateDigest == "" || expected.OwnerAnnotation == "" || expected.OwnerRef == "" {
		return Result{}, ErrEvidence
	}
	match, err := projection.Compare(expected, message, slices.Clone(current.ResponseBody))
	if err != nil || ctx.Err() != nil {
		return Result{}, ErrEvidence
	}
	result := Result{Profile: profile, DesiredState: "differs", Incarnation: "unbound", EffectHistory: "unknown", Round: current.Round, RequestID: q.RequestID, VerificationID: stored.Receipt.VerificationID, PayloadDigest: stored.Signed.PayloadDigest, ResponseDigest: message.Snapshot.ResponseDigest, TemplateDigest: expected.TemplateDigest, AsOf: stored.Context.DatabaseNow}
	if message.Snapshot.Presence == "absent" {
		result.DesiredState = "currently_absent"
		result.Incarnation = "absent"
		return result, nil
	}
	if expected.ExpectedUID != "" {
		if message.Snapshot.UID != expected.ExpectedUID {
			result.Incarnation = "foreign"
			return result, nil
		}
		result.Incarnation = "expected_uid"
	}
	if match {
		result.DesiredState = "fields_match"
	}
	return result, nil
}
