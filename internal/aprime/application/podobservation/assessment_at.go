package podobservation

import (
	"context"
	obs "pipeline-tool/internal/aprime/application/observation"
	q "pipeline-tool/internal/aprime/application/platformqualification"
)

// AssessAt applies the same byte/projection/window checks to authenticated
// outcome-contained evidence at an explicit assessment time. Qualification must
// have actually verified at exactly that time. Expected.Head is an independent
// retained pin, NOT a live head read. No store/reader/signer capability exists;
// live consumers must additionally resolve current authority at each use.
func AssessAt(ctx context.Context, e Expected, stored Stored, scope obs.Scope, trust obs.Trust, verifier Verifier, projection Projection, qualification q.Verified) (Assessment, error) {
	if verifier == nil || projection == nil || !qualification.Valid() || !qualification.CheckedAt().Equal(stored.Context.DatabaseNow) {
		return Assessment{}, ErrProof
	}
	a := Authority{Head: e.Head, Qualification: qualification, Reference: qualification.Binding().QualificationID}
	stored.Context.QualificationRef = a.Reference
	s := Service{authority: assessmentAuthority{a}, verifier: verifier, projection: projection, scope: scope, trust: trust}
	return s.Assess(ctx, e, stored)
}

// assessmentAuthority presents the policy head and verified platform qualification
// selected for a point-in-time assessment. Its value is fixed for that invocation so
// rechecking the witness uses the same assessment inputs.
type assessmentAuthority struct{ value Authority }

// Current returns the authority captured for this assessment. Verification of the
// supplied qualification and selection of the expected head precede construction of this
// value.
func (a assessmentAuthority) Current(context.Context) (Authority, error) { return a.value, nil }
