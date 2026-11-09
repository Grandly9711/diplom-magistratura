// Package podfinalization derives a qualified Create-only succeeded verdict
// from the exact selected signed Pod proof. It creates no ownership binding,
// external CI attestation, KMS grant, refund, retry or Kubernetes capability.
package podfinalization

import (
	"context"
	"errors"
	"math"
	"regexp"
	"slices"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/application/executor"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	selection "pipeline-tool/internal/aprime/application/podselection"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

// State names the only transition this qualified consumer can derive. It means
// verified intended state at observation, without asserting causal authorship.
const State = "succeeded"

// ErrFinalization returns no confirmed completion for stale/foreign/ambiguous
// evidence, authority, retained request or CAS. SQL state alone is not trust.
var ErrFinalization = errors.New("qualified Pod finalization rejected or unavailable")
var identifier = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var digest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)
var revision = regexp.MustCompile(`^([0-9a-f]{40}|[0-9a-f]{64})$`)

// Expected retains authenticated CI/intake/plan and exact Pod work independently
// from candidate storage. CommandID is a stable recovery reference, never verdict.
type Expected struct {
	CommandID, SelectionID, PlanID, PlanDigest string
	Pod                                        pod.Expected
	Context                                    intake.Context
	Conditions                                 selection.Conditions
}

// Snapshot joins the current selection/head and fresh locked proof/conditions
// to immutable admitted CI/plan/body data. The application verifies actual bytes.
type Snapshot struct {
	Selected                           selection.Recorded
	Live                               selection.Snapshot
	Context                            intake.Context
	PlanID, PlanDigest, TemplateDigest string
}

// Authorization is minted only after actual assessment; zero values are invalid.
// Copies retain the same pins and cannot bypass command/Attempt uniqueness/CAS.
type Authorization struct {
	expected Expected
	binding  selection.Binding
	valid    bool
}

// Details exposes reviewable proof metadata without a constructible permission.
func (a Authorization) Details() selection.Binding { return a.binding }

// Receipt confirms historical DB completion only. Externally trusted CI success
// still requires a separately verified outcome envelope; no ownership is granted.
type Receipt struct {
	CommandID, SelectionID, VerificationID, State, OperationState string
	Version, OperationVersion                                     int64
	FinalizedAt                                                   time.Time
}

// Completion is stable-ID historical proof metadata, not a current-use token.
// It is recoverable after expiry/revocation without reauthorizing the evidence.
type Completion struct {
	Receipt
	Binding                            selection.Binding
	Conditions                         selection.Conditions
	SelectionVersion                   int64
	PlanID, PlanDigest, TemplateDigest string
	Context                            intake.Context
}

// Ledger reloads under admitted parent/Attempt/current request/trust/fence locks,
// calls verify, then atomically stores qualified proof, terminal state and journal.
// Any failed/uncertain COMMIT returns zero and never retries an Effect.
type Ledger interface {
	LoadPodFinalization(context.Context, string, string) (Snapshot, error)
	CommitPodFinalization(context.Context, Expected, selection.Binding, func(context.Context, Snapshot) error) (Receipt, error)
}

// Service combines actual Pod assessment, exact intake matching and the sole
// qualified writer. It owns no signer, active-binding or Kubernetes port.
type Service struct {
	ledger   Ledger
	assessor selection.Assessor
	digester selection.Digester
}

// New requires explicit trusted capabilities without I/O or reading DB labels
// as crypto. The assessor's primary clock uses a separate connection.
func New(ledger Ledger, assessor selection.Assessor, digester selection.Digester) (*Service, error) {
	if ledger == nil || assessor == nil || digester == nil {
		return nil, ErrFinalization
	}
	return &Service{ledger, assessor, digester}, nil
}

// Authorize re-verifies the latest selected exact proof and retained CI/work.
// Released snapshots authorize no write without the same locked reassessment.
func (s *Service) Authorize(ctx context.Context, e Expected) (Authorization, error) {
	if s == nil || !ValidExpected(e) {
		return Authorization{}, ErrFinalization
	}
	e.Pod.Work.Template = slices.Clone(e.Pod.Work.Template)
	e.Context = intake.CopyContext(e.Context)
	snapshot, err := s.ledger.LoadPodFinalization(ctx, e.Pod.Work.AttemptID, e.SelectionID)
	if err != nil {
		return Authorization{}, ErrFinalization
	}
	b, err := s.assess(ctx, e, snapshot)
	if err != nil {
		return Authorization{}, ErrFinalization
	}
	return Authorization{e, b, true}, nil
}

// Finalize repeats actual proof/currentness checks inside the terminal locks and
// accepts only its exact authorized binding. Success produces no external Sign.
func (s *Service) Finalize(ctx context.Context, a Authorization) (Receipt, error) {
	if s == nil || !a.valid || ctx.Err() != nil {
		return Receipt{}, ErrFinalization
	}
	return s.ledger.CommitPodFinalization(ctx, a.expected, a.binding, func(ctx context.Context, locked Snapshot) error {
		b, err := s.assess(ctx, a.expected, locked)
		if err != nil || b != a.binding {
			return ErrFinalization
		}
		return nil
	})
}

// ValidExpected checks the independently retained Create-only input shape. It
// verifies neither a candidate, a signature nor current authority by itself.
func ValidExpected(e Expected) bool {
	c, w := e.Context.Expected, e.Pod.Work
	if !identifier.MatchString(e.CommandID) || !identifier.MatchString(e.SelectionID) || !identifier.MatchString(e.PlanID) || !digest.MatchString(e.PlanDigest) || !intake.ConsistentContext(e.Context) || c.CanonicalizationVersion != executor.TemplateBytesV2 || c.ExpectedDeploymentUID != "" || w.ExpectedUID != "" || c.SpecDigest != w.TemplateDigest || !slices.Equal(e.Context.Intent.Template, w.Template) || !digest.MatchString(c.ArtifactDigest) || !digest.MatchString(c.ClusterIdentity) || !revision.MatchString(c.SourceRevision) || c.TrustEpoch < 1 || len(c.AllowedConfigRepositories) < 1 || len(c.AllowedConfigRepositories) > 32 {
		return false
	}
	for _, v := range append([]string{c.ControlDomainID, c.ClientRequestID, c.PredicateType, c.AuthorizationLocator, e.Context.Intent.Principal, e.Context.Intent.GuardPolicyDigest}, c.AllowedConfigRepositories...) {
		if v == "" || len(v) > 4096 || strings.TrimSpace(v) != v || strings.ContainsAny(v, "\x00\r\n\t") {
			return false
		}
	}
	return true
}

func (s *Service) assess(ctx context.Context, e Expected, snapshot Snapshot) (selection.Binding, error) {
	r, c := snapshot.Selected, e.Conditions
	if !ValidExpected(e) || c.AttemptVersion == math.MaxInt64 || c.OperationVersion == math.MaxInt64 || r.Version < 1 || r.Version != c.SelectionVersion || r.Conditions.SelectionVersion != r.Version-1 || r.Binding.SelectionID != e.SelectionID || r.Binding.Kind != selection.Kind || r.Conditions.AttemptState != c.AttemptState || r.Conditions.AttemptVersion != c.AttemptVersion || r.Conditions.OperationVersion != c.OperationVersion || r.Conditions.FenceEpoch != c.FenceEpoch || !intake.SameContext(e.Context, snapshot.Context) || snapshot.PlanID != e.PlanID || snapshot.PlanDigest != e.PlanDigest || snapshot.TemplateDigest != e.Pod.Work.TemplateDigest {
		return selection.Binding{}, ErrFinalization
	}
	i := snapshot.Live.Current.Context.Challenge.Identity
	if e.Context.Expected.Namespace != i.Namespace || e.Context.Expected.DeploymentName != i.Name || e.Context.Expected.Container != i.Container {
		return selection.Binding{}, ErrFinalization
	}
	b, err := selection.Assess(ctx, selection.Expected{SelectionID: e.SelectionID, Pod: e.Pod, Conditions: c, ControlDomainID: e.Context.Expected.ControlDomainID, ClusterIdentity: e.Context.Expected.ClusterIdentity}, snapshot.Live, s.assessor, s.digester)
	if err != nil || b != r.Binding || !strings.HasSuffix(b.ImageID, "@"+e.Context.Expected.ArtifactDigest) || r.RecordedAt.IsZero() || r.RecordedAt.Before(snapshot.Live.Current.Receipt.ReceivedAt) || snapshot.Live.Current.Context.DatabaseNow.Before(r.RecordedAt) || !snapshot.Live.Current.Context.DatabaseNow.Before(b.ValidUntil) {
		return selection.Binding{}, ErrFinalization
	}
	return b, nil
}
