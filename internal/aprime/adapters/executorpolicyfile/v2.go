package executorpolicyfile

import (
	"context"
	"regexp"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorpolicy"
	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/adapters/platformcrypto"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/application/executor"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// PayloadTypeV2 separates dual-root capsules from the unchanged v1 document.
const PayloadTypeV2 = "application/vnd.aprime.executor-policy.v2+json"

// AnchorV2 is current, purpose-scoped policy-root bootstrap outside both stores.
// The independent head selects exact current bytes, never a key from PostgreSQL.
type AnchorV2 struct {
	PolicyID, ControlDomainID, KeyID, Principal, Purpose, Status string
	TrustEpoch                                                   int64
	PublicKey                                                    []byte
	NotBefore, NotAfter                                          time.Time
}

// HeadPin fixes the independent service/incarnation/enrollment and external
// minimum. Restoring local files never substitutes for a fresh current read.
type HeadPin struct {
	ServiceID, IncarnationID, EnrollmentID, PolicyID string
	MinimumRevision                                  int64
	MinimumDigest                                    string
}

// CurrentHead is authenticated primary metadata, not signature authority. The
// reader is read-only; only a separate operator publishes/revokes a current head.
type CurrentHead struct {
	ServiceID, IncarnationID, EnrollmentID, PolicyID string
	Revision                                         int64
	Digest                                           string
	Active                                           bool
}

// HeadReader returns a confirmed primary READ COMMITTED result with scoped mTLS
// LOGIN/OID enforcement. Cached/local responses cannot implement this contract.
type HeadReader interface {
	Current(context.Context) (CurrentHead, error)
}

var headID = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var headHash = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// ValidHeadPin rejects absent/ambiguous independent authority enrollment before
// dialing. A missing state is not first use or permission to initialize a floor.
func ValidHeadPin(p HeadPin) bool {
	return headID.MatchString(p.ServiceID) && headID.MatchString(p.IncarnationID) && headID.MatchString(p.EnrollmentID) && p.PolicyID != "" && len(p.PolicyID) <= 1024 && p.MinimumRevision > 0 && headHash.MatchString(p.MinimumDigest)
}

// PlatformRootPin binds a capsule to current separately supplied root metadata.
// Its public key is never read from the capsule or head service.
type PlatformRootPin struct {
	KeyID, PublicKeyDigest string
	TrustEpoch             int64
}

// DocumentV2 is one exact command/body plus a separate signed qualification.
// Old Document/KeyedPolicy/Policy JSON schemas are unchanged; no fallback exists.
type DocumentV2 struct {
	Version, PolicyID, ControlDomainID, AuthorityKeyID, Principal string
	TrustEpoch, Revision                                          int64
	IssuedAt, ExpiresAt                                           time.Time
	Active                                                        bool
	Command                                                       executor.Command
	BodyDigest, CADigest, ServerName                              string
	Policy                                                        KeyedPolicy
	Qualification                                                 q.Binding
	QualificationEnvelope                                         []byte
	PlatformRoot                                                  PlatformRootPin
}

// V2Config contains independent trusted composition. ExpectedPlatform is operator
// enrollment, not copied from the checked qualification. Witness/outcome roots are
// current registry pins; release/artifact/policy pins come from authenticated bytes.
type V2Config struct {
	PolicyFile                         string
	Anchor                             AnchorV2
	Head                               HeadPin
	PlatformAnchor                     q.Anchor
	ExpectedPlatform                   q.Spec
	WitnessKeyDigest, OutcomeKeyDigest string
}

// SourceV2 reloads both signatures and fresh head at every use. It is bound to
// one detached retained command and sealed session; it has no enrollment/writer API.
type SourceV2 struct {
	config  V2Config
	command executor.Command
	session *kubesession.Captured
	clock   executor.Clock
	head    HeadReader
}

// NewV2 wires an explicit mode without file/network I/O or implicit local floor.
func NewV2(cfg V2Config, c executor.Command, session *kubesession.Captured, clock executor.Clock, head HeadReader) (*SourceV2, error) {
	a := cfg.Anchor
	if cfg.PolicyFile == "" || a.PolicyID == "" || a.ControlDomainID == "" || a.KeyID == "" || a.Principal == "" || a.Purpose != "executor_policy" || a.Status != "active" || a.TrustEpoch < 1 || len(a.PublicKey) != 32 || a.NotBefore.IsZero() || !a.NotAfter.After(a.NotBefore) || cfg.Head.PolicyID != a.PolicyID || !ValidHeadPin(cfg.Head) || session.Describe().Session.ID == "" || clock == nil || head == nil || c.Context.Expected.CanonicalizationVersion != executor.TemplateBytesV2 {
		return nil, ErrSource
	}
	cfg.Anchor.PublicKey = slices.Clone(cfg.Anchor.PublicKey)
	cfg.PlatformAnchor.PublicKey = slices.Clone(cfg.PlatformAnchor.PublicKey)
	c.Context = intake.CopyContext(c.Context)
	return &SourceV2{cfg, c, session, clock, head}, nil
}

func (s *SourceV2) currentHead(ctx context.Context) (CurrentHead, error) {
	h, err := s.head.Current(ctx)
	p := s.config.Head
	if err != nil || h.ServiceID != p.ServiceID || h.IncarnationID != p.IncarnationID || h.EnrollmentID != p.EnrollmentID || h.PolicyID != p.PolicyID || h.Revision < p.MinimumRevision || h.Revision == p.MinimumRevision && h.Digest != p.MinimumDigest || !headHash.MatchString(h.Digest) || !h.Active || ctx.Err() != nil {
		return CurrentHead{}, ErrSource
	}
	return h, nil
}

// CurrentQualified checks the current exact head twice around signature/body/
// session validation. Changed/unavailable state gives zero, even with valid old
// signatures and a restored local capsule/config. Whole authority restore is an
// independently fenced operational procedure, not automatic initialization here.
func (s *SourceV2) CurrentQualified(ctx context.Context, c executor.Command) (executorpolicy.Policy, q.Verified, error) {
	zero := executorpolicy.Policy{}
	if s == nil || ctx.Err() != nil || !executor.SameCommand(c, s.command) {
		return zero, q.Verified{}, ErrSource
	}
	h, err := s.currentHead(ctx)
	if err != nil {
		return zero, q.Verified{}, ErrSource
	}
	data, err := readRegular(s.config.PolicyFile, 131072)
	if err != nil {
		return zero, q.Verified{}, ErrSource
	}
	a := s.config.Anchor
	verified, err := (dsse.Backend{}).Verify(ctx, data, sig.Expected{PayloadType: PayloadTypeV2, Digest: h.Digest, PublicKey: a.PublicKey})
	if err != nil || len(verified.Payload) > 65536 {
		return zero, q.Verified{}, ErrSource
	}
	var d DocumentV2
	if strictjson.Decode(verified.Payload, &d, 65536) != nil || d.Version != "aprime-executor-policy/v2" || d.PolicyID != a.PolicyID || d.ControlDomainID != a.ControlDomainID || d.AuthorityKeyID != a.KeyID || d.Principal != a.Principal || d.TrustEpoch != a.TrustEpoch || d.Revision != h.Revision || !d.Active {
		return zero, q.Verified{}, ErrSource
	}
	start, err := s.clock.Now(ctx)
	if err != nil || !s.validV2Time(d, start) {
		return zero, q.Verified{}, ErrSource
	}
	d.Command.Context.Intent.Template = slices.Clone(c.Context.Intent.Template)
	captured := s.session.Describe()
	if !executor.SameCommand(d.Command, c) || d.BodyDigest != digest(c.Context.Intent.Template) || d.BodyDigest != c.Context.Expected.SpecDigest || c.Key.Scope.ControlDomainID != a.ControlDomainID || captured.Session != c.Session || d.Policy.Value.Session != c.Session || d.CADigest != captured.CADigest || d.ServerName != captured.ServerName || s.config.ExpectedPlatform.Target.CADigest != captured.CADigest || start.Before(captured.NotBefore) || !start.Before(captured.NotAfter) || d.ExpiresAt.After(captured.NotAfter) {
		return zero, q.Verified{}, ErrSource
	}
	p := d.Policy.Value
	p.Release.PublicKey = slices.Clone(d.Policy.ReleasePublicKey)
	p.Artifact.Authority.PublicKey = slices.Clone(d.Policy.ArtifactPublicKey)
	if len(p.Release.PublicKey) != 32 || len(p.Artifact.Authority.PublicKey) != 32 || digest(p.Release.PublicKey) != p.Release.PublicKeyDigest || digest(p.Artifact.Authority.PublicKey) != p.Artifact.Authority.PublicKeyDigest {
		return zero, q.Verified{}, ErrSource
	}
	root := s.config.PlatformAnchor
	if d.PlatformRoot != (PlatformRootPin{root.KeyID, root.PublicKeyDigest, root.TrustEpoch}) {
		return zero, q.Verified{}, ErrSource
	}
	expected := q.Expected{ControlDomainID: a.ControlDomainID, Binding: d.Qualification, Spec: s.config.ExpectedPlatform, SeparateKeys: q.SeparateKeys{Release: p.Release.PublicKeyDigest, Artifact: p.Artifact.Authority.PublicKeyDigest, ExecutorPolicy: digest(a.PublicKey), Witness: s.config.WitnessKeyDigest, Outcome: s.config.OutcomeKeyDigest}}
	service, err := q.New(platformcrypto.Verifier{}, s.clock)
	if err != nil {
		return zero, q.Verified{}, ErrSource
	}
	proof, err := service.Verify(ctx, d.QualificationEnvelope, expected, root)
	if err != nil || executorpolicy.MatchQualification(c, p, proof) != nil || d.ExpiresAt.After(proof.ValidUntil()) {
		return zero, q.Verified{}, ErrSource
	}
	latest, err := s.currentHead(ctx)
	if err != nil || latest != h {
		return zero, q.Verified{}, ErrSource
	}
	now, err := s.clock.Now(ctx)
	if err != nil || now.Before(start) || !s.validV2Time(d, now) || now.Before(captured.NotBefore) || !now.Before(captured.NotAfter) || !now.Before(proof.ValidUntil()) || ctx.Err() != nil {
		return zero, q.Verified{}, ErrSource
	}
	return p, proof, nil
}

func (s *SourceV2) validV2Time(d DocumentV2, now time.Time) bool {
	a := s.config.Anchor
	return !now.IsZero() && !now.Before(a.NotBefore) && now.Before(a.NotAfter) && !d.IssuedAt.IsZero() && !now.Before(d.IssuedAt) && now.Before(d.ExpiresAt) && d.ExpiresAt.After(d.IssuedAt) && d.ExpiresAt.Sub(d.IssuedAt) <= 120*time.Second && !d.IssuedAt.Before(a.NotBefore) && !d.ExpiresAt.After(a.NotAfter)
}

// CheckCreate is the final transport port: authenticate current dual-root
// authority for the same frozen body/session rather than trusting a profile label.
func (s *SourceV2) CheckCreate(ctx context.Context, w executor.Wire) error {
	if s == nil {
		return ErrSource
	}
	c := s.command
	e := c.Context.Expected
	if w.TemplateProfile != executor.TemplateBytesV2 || w.Namespace != e.Namespace || w.Name != e.DeploymentName || w.Container != e.Container || w.ArtifactDigest != e.ArtifactDigest || w.OwnerRef != c.OwnerRef || w.OwnerAnnotation != c.OwnerAnnotation || w.Session != c.Session || !slices.Equal(w.Body, c.Context.Intent.Template) {
		return ErrSource
	}
	_, _, err := s.CurrentQualified(ctx, c)
	return err
}
