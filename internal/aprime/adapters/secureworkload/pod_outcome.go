package secureworkload

import (
	"context"
	"errors"
	"time"

	"pipeline-tool/internal/aprime/application/outcomesign"
	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"
)

// PodOutcomeBinding registers the issued envelope digest for one CR generation.
// Intake retains it outside the candidate receipt and the CR's writable fields.
type PodOutcomeBinding = verify.PublicationBinding

// PodOutcomeSource holds one independently enrolled CR generation, the public
// verifier and an exported signing receipt. The enrolling caller retains the
// UID/generation-to-work association separately from the signed Pod statement.
type PodOutcomeSource struct {
	publication *verify.Publication
}

// NewPodOutcomeSource captures an immutable export for repeated reconciliation.
// A different generation or receipt needs its own enrollment. Receipt fields
// alone never authorize a status update.
func NewPodOutcomeSource(binding PodOutcomeBinding, expected verify.Expected, verifier *verify.Service, receipt outcomesign.Result) (*PodOutcomeSource, error) {
	publication, err := verify.NewPublication(binding, expected, verifier, receipt)
	if err != nil {
		return nil, ErrProjection
	}
	return FromPublication(publication)
}

// FromPublication adapts a provisioned publication, including one opened
// from a pinned registration after process restart, for the status publisher.
func FromPublication(publication *verify.Publication) (*PodOutcomeSource, error) {
	if publication.Target().UID == "" {
		return nil, ErrProjection
	}
	return &PodOutcomeSource{publication}, nil
}

// Current authenticates the saved bytes at the verifier's fixed assessment
// time on every matching read. An unknown CR has no record. A failed check
// returns no projection and gives the publisher no authority to write.
func (s *PodOutcomeSource) Current(ctx context.Context, target Target) (Projection, bool, error) {
	if err := ctx.Err(); err != nil {
		return Projection{}, false, err
	}
	if s == nil || s.publication == nil {
		return Projection{}, false, ErrProjection
	}
	if target != s.publication.Target() {
		return Projection{}, false, nil
	}
	record, err := s.publication.Verify(ctx)
	if errors.Is(err, verify.ErrPublication) {
		return Projection{}, false, ErrProjection
	}
	if err != nil {
		return Projection{}, false, err
	}
	outcome := record.Outcome
	pub := &podPublication{target: target, operation: outcome.Identity.OperationID, effect: outcome.Identity.EffectID,
		attempt: outcome.Identity.AttemptID, digest: outcome.EnvelopeDigest, stored: record.StoredAt, asOf: outcome.AsOf.UTC()}
	return pub.projection(), true, nil
}

// podPublication binds the verified facts to one CR. The signed Deployment UID
// describes an observation and cannot establish ownership for boundTarget.
type podPublication struct {
	target                             Target
	operation, effect, attempt, digest string
	stored, asOf                       time.Time
}

func (v *podPublication) projection() Projection {
	return Projection{Target: v.target, Phase: "Verified", Reason: "OutcomeVerifiedAsOf",
		Message:        "Signed Pod outcome verified as of " + v.asOf.Format(time.RFC3339Nano) + " (historical assessment).",
		TransitionTime: v.stored, OperationID: v.operation, EffectID: v.effect, AttemptID: v.attempt,
		AttestationDigest: v.digest, verified: v}
}
