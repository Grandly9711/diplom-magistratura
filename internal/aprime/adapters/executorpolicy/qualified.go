package executorpolicy

import (
	"context"
	"strconv"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/application/executor"
	q "pipeline-tool/internal/aprime/application/platformqualification"
)

// QualifiedSource must authenticate both capsule and platform roots, bind the
// captured session/body and consult a fresh independent current head per call.
// Its opaque proof is never reconstructed from SQL labels or matching text.
type QualifiedSource interface {
	CurrentQualified(context.Context, executor.Command) (Policy, q.Verified, error)
}

// QualificationRef is an unambiguous versioned commitment for gate metadata.
// Equality is only a relationship check, not a substitute for either signature.
func QualificationRef(b q.Binding) string {
	return q.Version + ":" + digest([]byte(b.QualificationID+"\x00"+strconv.FormatInt(b.Revision, 10)+"\x00"+b.PayloadDigest))
}

// QualifiedValidator is an explicit v2-only PEP mode. New/Validator remain v1-only.
// Every locked consume/recheck resolves current dual-root authority again.
type QualifiedValidator struct{ source QualifiedSource }

// NewQualified wires a mandatory independently current provider without I/O.
func NewQualified(source QualifiedSource) (*QualifiedValidator, error) {
	if source == nil {
		return nil, ErrPolicy
	}
	return &QualifiedValidator{source}, nil
}

// MatchQualification binds an opaque checked enrollment to one frozen command.
// CA bytes/SA incarnations/policy projections are separately checked by the source;
// no caller can replace these with fields selected from the command itself.
func MatchQualification(c executor.Command, p Policy, proof q.Verified) error {
	spec := proof.Spec()
	target := spec.Target
	e := c.Context.Expected
	keys := proof.SeparateKeys()
	if !proof.Valid() || proof.ControlDomainID() != e.ControlDomainID || c.Key.Scope.ControlDomainID != e.ControlDomainID || spec.Profile != executor.TemplateBytesV2 || e.CanonicalizationVersion != executor.TemplateBytesV2 || spec.SchemaDigest != executor.TemplateBytesV2SchemaDigest || p.ProfileRef != executor.TemplateBytesV2 || p.QualificationRef != QualificationRef(proof.Binding()) ||
		keys.Release != p.Release.PublicKeyDigest || keys.Artifact != p.Artifact.Authority.PublicKeyDigest || proof.AuthorityDigest() == p.Release.PublicKeyDigest || proof.AuthorityDigest() == p.Artifact.Authority.PublicKeyDigest ||
		target.ClusterIdentity != e.ClusterIdentity || target.ClusterIdentity != c.Session.ClusterIdentity || target.EndpointDigest != c.Session.EndpointDigest || target.LeafSPKIDigest != c.Session.LeafSPKIDigest || target.Namespace != e.Namespace || target.Deployment != e.DeploymentName || target.Container != e.Container || target.ArtifactDigest != e.ArtifactDigest || target.OwnerAnnotation != c.OwnerAnnotation || target.OwnerRef != c.OwnerRef {
		return ErrPolicy
	}
	w := executor.Wire{Namespace: e.Namespace, Name: e.DeploymentName, Container: e.Container, ArtifactDigest: e.ArtifactDigest, OwnerRef: c.OwnerRef, OwnerAnnotation: c.OwnerAnnotation, Body: c.Context.Intent.Template, Session: c.Session}
	return executorcodec.ValidateCreateV2Image(w, target.Image)
}

// Check verifies the exact opaque qualification and the real release/artifact
// evidence, then samples the primary clock again after all crypto/provider work.
func (v *QualifiedValidator) Check(ctx context.Context, c executor.Command, s executor.Snapshot, clock executor.Clock) error {
	if v == nil || v.source == nil || clock == nil {
		return ErrPolicy
	}
	p, proof, err := v.source.CurrentQualified(ctx, c)
	if err != nil {
		return err
	}
	if MatchQualification(c, p, proof) != nil {
		return ErrPolicy
	}
	if err = checkPolicy(ctx, c, s, clock, p); err != nil {
		return err
	}
	now, err := clock.Now(ctx)
	if err != nil || now.IsZero() || now.Before(proof.CheckedAt()) || !now.Before(proof.ValidUntil()) || ctx.Err() != nil {
		return ErrPolicy
	}
	return nil
}
