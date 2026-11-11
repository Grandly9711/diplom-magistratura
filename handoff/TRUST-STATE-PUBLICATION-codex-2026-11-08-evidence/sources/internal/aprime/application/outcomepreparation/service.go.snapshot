// Package outcomepreparation rebuilds an unsigned observed-absence statement
// from a qualified terminal proof and independently retained CI context. It has
// no signer, state writer, retry permission or externally trusted outcome API.
package outcomepreparation

import (
	"context"
	"errors"
	"math"
	"regexp"
	"slices"
	"strings"
	"time"

	absence "pipeline-tool/internal/aprime/application/absencefinalization"
	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
	selection "pipeline-tool/internal/aprime/application/observationselection"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

const (
	// PayloadType is the in-toto media type; this profile emits no DSSE envelope.
	PayloadType = "application/vnd.in-toto+json"
	// PredicateType identifies this local preparation profile, not the future
	// signed VerifiedOutcomeAttestation predicate or an interoperability claim.
	PredicateType = "https://example.invalid/aprime/outcome-preparation/observed-absence/v1"
	// MaxStatementBytes bounds retained template, exact observation and response.
	MaxStatementBytes = 3 << 20
)

// ErrPreparation returns no statement for missing, foreign, expired or
// unauthenticated proof. Database terminal/valid labels cannot waive checks.
var ErrPreparation = errors.New("observed absence outcome preparation rejected or unavailable")
var identifier = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var digest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)
var revision = regexp.MustCompile(`^([0-9a-f]{40}|[0-9a-f]{64})$`)

// Expected is retained by authenticated CI/intake, separately from the proof
// being examined. Versions pin the confirmed terminal receipt. The bootstrap
// restores Context.Intent.Template from Work.Template, never from database data.
type Expected struct {
	FinalizationID, PlanID, PlanDigest string
	AttemptVersion, OperationVersion   int64
	Context                            intake.Context
	Work                               match.Expected
}

// Completion is qualified historical metadata; its labels are not cryptography.
// The reader must resolve the same selection, journal and legacy proof atomically.
type Completion struct {
	CommandID, SelectionID, VerificationID, State string
	Version, SelectionVersion                     int64
	FinalizedAt                                   time.Time
	Binding                                       selection.Binding
	Conditions                                    selection.Conditions
}

// Snapshot is a coherent, scoped primary-store projection for one terminal
// Attempt. Current carries the selected exact bytes and current trust/time;
// neither an earlier favorable round nor a forged valid label may substitute.
type Snapshot struct {
	Completion                                  Completion
	Selected                                    selection.Recorded
	Current                                     match.Current
	Context                                     intake.Context
	PlanID, PlanDigest, TemplateDigest          string
	AttemptState, OperationState, OperationCode string
	AttemptVersion, OperationVersion            int64
}

// Reader resolves one qualified terminal proof under a single RC transaction.
// Failure/missing supplies no fallback, statement, state change or permission.
type Reader interface {
	ReadAbsenceOutcome(context.Context, string) (Snapshot, error)
}

// Document contains rechecked public proof data for the deterministic codec.
// It is internal pipeline data, not a capability to sign or publish a result.
type Document struct {
	Expected Expected
	Proof    Snapshot
}

// Material owns exact unsigned Statement bytes and their digest. A caller must
// persist and independently qualify a future signed payload before KMS retries;
// this material alone is neither a signed attestation nor CI success.
type Material struct {
	PayloadType, PredicateType, Digest string
	Statement                          []byte
}

// Codec validates the exact Create template/artifact and deterministically
// serializes the bounded preparation profile; no wall clock enters the bytes.
type Codec interface {
	Encode(Document) (Material, error)
}

// Service joins read-only terminal proof resolution with actual Witness crypto
// and retained request matching. It owns no state writer or signing capability.
type Service struct {
	reader     Reader
	verifier   obs.Verifier
	projection match.Projection
	codec      Codec
	scope      obs.Scope
	trust      obs.Trust
}

// New captures the externally pinned Witness authority and mandatory ports.
// Keys are detached; actual evidence and current trust are checked on every call.
func New(reader Reader, verifier obs.Verifier, projection match.Projection, codec Codec, scope obs.Scope, trust obs.Trust) (*Service, error) {
	if reader == nil || verifier == nil || projection == nil || codec == nil {
		return nil, ErrPreparation
	}
	trust.PublicKey = slices.Clone(trust.PublicKey)
	return &Service{reader, verifier, projection, codec, scope, trust}, nil
}

// Prepare derives only a current observed-absence preparation. It re-verifies
// exact signed bytes/body against retained work and compares the complete CI
// context; a terminal DB row is insufficient. Repeated reads at different times
// produce the same payload while fresh, but create no persistent signing grant.
func (s *Service) Prepare(ctx context.Context, e Expected) (Material, error) {
	if s == nil || ctx.Err() != nil || !retained(e) {
		return Material{}, ErrPreparation
	}
	e.Context = intake.CopyContext(e.Context)
	e.Work.Template = slices.Clone(e.Work.Template)
	p, err := s.reader.ReadAbsenceOutcome(ctx, e.FinalizationID)
	if err != nil {
		return Material{}, err
	}
	if err = s.assess(ctx, e, p); err != nil {
		return Material{}, err
	}
	material, err := s.codec.Encode(Document{e, p})
	if err != nil || ctx.Err() != nil || material.PayloadType != PayloadType || material.PredicateType != PredicateType || !digest.MatchString(material.Digest) || len(material.Statement) == 0 || len(material.Statement) > MaxStatementBytes {
		return Material{}, ErrPreparation
	}
	material.Statement = slices.Clone(material.Statement)
	return material, nil
}

func retained(e Expected) bool {
	c := e.Context.Expected
	if !identifier.MatchString(e.FinalizationID) || !identifier.MatchString(e.PlanID) || !digest.MatchString(e.PlanDigest) || e.AttemptVersion < 1 || e.OperationVersion < 1 || !intake.ConsistentContext(e.Context) || c.CanonicalizationVersion != executor.TemplateBytesV1 || c.ExpectedDeploymentUID != "" || e.Work.ExpectedUID != "" || c.SpecDigest != e.Work.TemplateDigest || !slices.Equal(e.Context.Intent.Template, e.Work.Template) || !digest.MatchString(c.ArtifactDigest) || !digest.MatchString(c.ClusterIdentity) || !revision.MatchString(c.SourceRevision) || c.TrustEpoch < 1 || len(c.AllowedConfigRepositories) < 1 || len(c.AllowedConfigRepositories) > 32 {
		return false
	}
	for _, v := range append([]string{c.ControlDomainID, c.ClientRequestID, c.PredicateType, c.AuthorizationLocator, e.Context.Intent.Principal, e.Context.Intent.GuardPolicyDigest}, c.AllowedConfigRepositories...) {
		if v == "" || len(v) > 4096 || strings.TrimSpace(v) != v || strings.ContainsAny(v, "\x00\r\n\t") {
			return false
		}
	}
	return true
}

// ValidExpected validates independently retained CI/work/terminal pins for the
// observed-absence profile. Offline consumers share the same input rules; true
// verifies no candidate, signature, current state or future-use capability.
func ValidExpected(e Expected) bool { return retained(e) }

func (s *Service) assess(ctx context.Context, e Expected, p Snapshot) error {
	f, r, b, c := p.Completion, p.Selected, p.Completion.Binding, p.Completion.Conditions
	if !intake.SameContext(e.Context, p.Context) || p.PlanID != e.PlanID || p.PlanDigest != e.PlanDigest || p.TemplateDigest != e.Work.TemplateDigest || e.Context.Expected.Namespace != s.scope.Namespace || e.Context.Expected.DeploymentName != s.scope.Deployment || e.Context.Expected.Container != s.scope.Container {
		return ErrPreparation
	}
	if p.AttemptState != absence.State || p.OperationState != "failed" || p.OperationCode != "ReconciledAbsent" || p.AttemptVersion != e.AttemptVersion || p.OperationVersion != e.OperationVersion || f.State != absence.State || f.Version != p.AttemptVersion || f.CommandID != e.FinalizationID || c.AttemptState != "verifying" || c.AttemptVersion < 0 || c.AttemptVersion == math.MaxInt64 || c.AttemptVersion+1 != f.Version || c.OperationVersion < 0 || c.OperationVersion >= p.OperationVersion || c.FenceEpoch < 1 || c.SelectionVersion != f.SelectionVersion {
		return ErrPreparation
	}
	if f.SelectionID != b.SelectionID || f.VerificationID != b.VerificationID || r.Binding != b || r.Version < 1 || r.Version != f.SelectionVersion || r.Conditions.SelectionVersion != r.Version-1 || r.Conditions.AttemptState != c.AttemptState || r.Conditions.AttemptVersion != c.AttemptVersion || r.Conditions.OperationVersion != c.OperationVersion || r.RecordedAt.IsZero() || f.FinalizedAt.Before(r.RecordedAt) {
		return ErrPreparation
	}
	result, err := match.Assess(ctx, e.Work, p.Current, s.scope, s.trust, s.verifier, s.projection)
	if err != nil || result.DesiredState != "currently_absent" || result.Incarnation != "absent" || result.EffectHistory != "unknown" {
		return ErrPreparation
	}
	stored := p.Current.Stored
	until := stored.Context.Challenge.ExpiresAt
	for _, bound := range []time.Time{s.trust.NotAfter, stored.Receipt.ReceivedAt.Add(time.Duration(stored.Context.MaxAgeMilliseconds) * time.Millisecond)} {
		if bound.Before(until) {
			until = bound
		}
	}
	want := selection.Binding{SelectionID: f.SelectionID, Kind: selection.Kind, Profile: match.Profile, StoreID: e.Work.StoreID, OperationID: e.Work.OperationID, EffectID: e.Work.EffectID, AttemptID: e.Work.AttemptID, ResourceID: e.Work.ResourceID, TargetDigest: e.Work.TargetDigest, TemplateDigest: e.Work.TemplateDigest, Round: result.Round, RequestID: result.RequestID, VerificationID: result.VerificationID, PayloadDigest: result.PayloadDigest, SignatureDigest: stored.Signed.SignatureDigest, ResponseDigest: result.ResponseDigest, KeyID: s.trust.KeyID, KeyDigest: s.trust.KeyDigest, BundleDigest: s.trust.BundleDigest, TrustEpoch: s.trust.Epoch, ValidUntil: until}
	if b != want || f.FinalizedAt.IsZero() || f.FinalizedAt.Before(stored.Receipt.ReceivedAt) || !f.FinalizedAt.Before(until) || stored.Context.DatabaseNow.Before(f.FinalizedAt) || !stored.Context.DatabaseNow.Before(until) {
		return ErrPreparation
	}
	return nil
}
