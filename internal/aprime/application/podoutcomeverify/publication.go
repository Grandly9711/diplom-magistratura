package podoutcomeverify

import (
	"context"
	"errors"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/application/outcomesign"
	"pipeline-tool/internal/aprime/application/releaseadmission"
)

// ErrPublication rejects a receipt or an enrollment that disagrees with the
// independently expected work. A rejected candidate supplies no display record.
var ErrPublication = errors.New("Pod outcome publication rejected")

// PublicationTarget identifies the enrolled CR incarnation. Its UID and
// generation are supplied by intake separately from the signed Pod statement.
type PublicationTarget struct {
	ClusterIdentity, Namespace, Name, UID string
	// Generation selects the admitted revision of this UID. A newer spec or a
	// replacement under the same name needs its own enrollment before status can
	// refer to the outcome.
	Generation int64
}

// PublicationBinding associates the enrolled generation with the exact issued
// envelope. The publisher has no authority to derive this association from a CR.
type PublicationBinding struct {
	Target PublicationTarget
	// EnvelopeDigest is the expected hash of the signer's issued outcome envelope.
	// It is pinned alongside the target independently of the resource's displayed
	// status.
	EnvelopeDigest string
}

// AdmittedOperation identifies a planned first CR admission as exported by
// OperationStore 036. ReleaseEnvelopeDigest identifies the authorization to deploy.
type AdmittedOperation struct {
	Target                        PublicationTarget
	IntentID, PlanID, OperationID string
	Revision                      int64
	ClientRequestID, SpecDigest   string
	// ReleaseEnvelopeDigest and Principal identify the original deploy authorization
	// and accepted initiator. The issued outcome has its own, separate envelope
	// digest.
	ReleaseEnvelopeDigest, Principal string
}

// AdmittedAttempt is the scoped 037 export. The registrar compares it with
// independently retained work, the release bytes and the signer's separate read.
type AdmittedAttempt struct {
	Operation                       AdmittedOperation
	StoreID, AuthorizationID        string
	PlanDigest, EffectID, AttemptID string
	ResourceID                      string
}

// Bind matches two separate store exports to retained CI/plan/work pins.
// Publication.Verify must authenticate the actual outcome before enrollment.
func (a AdmittedAttempt) Bind(e Expected, r outcomesign.Result, releaseDigest string) (PublicationBinding, error) {
	o, ci, work := a.Operation, e.Context, e.Pod.Work
	if !digest.MatchString(releaseDigest) || o.ReleaseEnvelopeDigest != releaseDigest ||
		o.IntentID != ci.Intent.ID || o.Revision != ci.Intent.Revision || o.Principal != ci.Intent.Principal ||
		o.ClientRequestID != ci.Expected.ClientRequestID || o.SpecDigest != ci.Expected.SpecDigest ||
		a.AuthorizationID != ci.Intent.AuthorizationID || o.PlanID != e.PlanID || a.PlanDigest != e.PlanDigest ||
		o.OperationID != work.OperationID || a.StoreID != work.StoreID || a.ResourceID != work.ResourceID ||
		a.EffectID != work.EffectID || a.AttemptID != work.AttemptID || r.AttemptID != a.AttemptID {
		return PublicationBinding{}, ErrPublication
	}
	return PublicationBinding{Target: o.Target, EnvelopeDigest: r.EnvelopeDigest}, nil
}

// Publication captures one immutable set of public inputs at startup. Every
// assessment authenticates the DSSE again at its configured historical time.
type Publication struct {
	binding  PublicationBinding
	expected Expected
	verifier *Service
	receipt  outcomesign.Result
}

// NewPublication captures inputs supplied by trusted provisioning. It compares
// the enrollment with the expected work before exposing a target for lookup.
func NewPublication(binding PublicationBinding, expected Expected, verifier *Service, receipt outcomesign.Result) (*Publication, error) {
	target, scope := binding.Target, expected.Context.Expected
	if verifier == nil || target.Generation < 1 || target.UID == "" || target.Name == "" || target.Namespace == "" ||
		!digest.MatchString(target.ClusterIdentity) || target.ClusterIdentity != scope.ClusterIdentity ||
		target.Name != scope.ResourceName || target.Namespace != scope.Namespace ||
		!digest.MatchString(binding.EnvelopeDigest) || len(receipt.Envelope) == 0 || len(receipt.Envelope) > 2<<20 {
		return nil, ErrPublication
	}
	expected.Context = releaseadmission.CopyContext(expected.Context)
	expected.Pod.Work.Template = slices.Clone(expected.Pod.Work.Template)
	receipt.Envelope = slices.Clone(receipt.Envelope)
	return &Publication{binding, expected, verifier, receipt}, nil
}

// Target returns the independently enrolled CR for an exact lookup. A missing
// publication has no target.
func (p *Publication) Target() PublicationTarget {
	if p == nil {
		return PublicationTarget{}
	}
	return p.binding.Target
}

// PublishedOutcome reports the signed outcome at AsOf alongside two external
// facts: the enrolled CR and the store receipt time. Ownership stays in Outcome.
type PublishedOutcome struct {
	Target   PublicationTarget
	StoredAt time.Time
	Outcome  Result
}

// Verify authenticates the captured bytes and compares the signed identity
// and digests with the receipt and enrollment. Failure returns a zero result.
func (p *Publication) Verify(ctx context.Context) (PublishedOutcome, error) {
	if err := ctx.Err(); err != nil {
		return PublishedOutcome{}, err
	}
	if p == nil || p.verifier == nil {
		return PublishedOutcome{}, ErrPublication
	}
	r := p.receipt
	outcome, err := p.verifier.Verify(ctx, p.expected, r.Envelope)
	if err != nil {
		return PublishedOutcome{}, err
	}
	if !outcome.CISuccess || outcome.CurrentTrust || r.AttemptID != outcome.Identity.AttemptID ||
		r.PayloadDigest != outcome.PayloadDigest || r.EnvelopeDigest != outcome.EnvelopeDigest ||
		p.binding.EnvelopeDigest != outcome.EnvelopeDigest || r.StoredAt.Before(outcome.EvidenceReceivedAt) || r.StoredAt.After(outcome.AsOf) {
		return PublishedOutcome{}, ErrPublication
	}
	if err := ctx.Err(); err != nil {
		return PublishedOutcome{}, err
	}
	return PublishedOutcome{p.binding.Target, r.StoredAt.UTC(), outcome}, nil
}
