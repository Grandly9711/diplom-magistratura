// Package releaseadmission joins release signature checks to the existing
// admission/Guard transaction. Expected context and current key policy come from
// independent callers; database labels never replace verification of saved bytes.
package releaseadmission

import (
	"context"
	"errors"
	"regexp"
	"slices"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/application/releaseauth"
)

var (
	// ErrConfiguration refuses absent ports or an incomplete external policy pin.
	ErrConfiguration = errors.New("release admission: invalid configuration")
	// ErrContext refuses a changed admission document or independently expected context.
	ErrContext = errors.New("release admission: frozen context mismatch")
	// ErrPolicy refuses another store/scope or a stale/different registry mirror.
	ErrPolicy = errors.New("release admission: current policy mismatch")
)

// StoreIdentity pins the registered store independently of an empty/readable DB.
// Equality checks identity metadata, not integrity or fencing of restored copies.
type StoreIdentity struct {
	UUID                    string `json:"uuid"`
	SchemaVersion           int    `json:"schemaVersion"`
	CanonicalizationVersion string `json:"canonicalizationVersion"`
}

// Policy is the current external policy for one registered admission scope.
// The database supplies only a mirror without PublicKey. A composition provider
// authenticates/freshens the external snapshot on each service invocation.
type Policy struct {
	Store                     StoreIdentity         `json:"store"`
	ScopeID                   string                `json:"scopeID"`
	ClusterIdentity           string                `json:"clusterIdentity"`
	Namespace                 string                `json:"namespace"`
	PredicateType             string                `json:"predicateType"`
	CanonicalizationVersion   string                `json:"canonicalizationVersion"`
	AllowedConfigRepositories []string              `json:"allowedConfigRepositories"`
	BundleVersion             int64                 `json:"bundleVersion"`
	BundleDigest              string                `json:"bundleDigest"`
	Authority                 releaseauth.Authority `json:"authority"`
}

// Policies is an externally anchored source, not a database key lookup. Current
// must return a detached policy or error; reading a saved valid record is insufficient.
type Policies interface {
	Current(context.Context, string) (Policy, error)
}

// Intent is the complete legacy admission document approved by authenticated
// intake. Template and SpecDigest have already been checked by its upstream codec;
// this service preserves them and does not invent SecureWorkload canonicalization.
type Intent struct {
	ID                string `json:"intent_id"`
	Revision          int64  `json:"revision"`
	Stream            string `json:"stream"`
	RequestKey        string `json:"request_key"`
	Principal         string `json:"principal"`
	Transport         string `json:"transport"`
	Name              string `json:"name"`
	Container         string `json:"container"`
	SpecDigest        string `json:"payload_digest"`
	ArtifactDigest    string `json:"artifact_digest"`
	AuthorizationID   string `json:"authorization"`
	GuardPolicyDigest string `json:"policy"`
	Template          []byte `json:"-"`
}

// Context is independently retained authenticated intake context. Intake and
// Guard callers supply it again; they must not construct it from the DB record
// or signed payload they are about to check. Callers must not mutate inputs concurrently.
type Context struct {
	Expected releaseauth.Expected
	Intent   Intent
}

// Stored contains frozen bytes and their full context from the scoped store.
// The service checks it against independent Context before any new decision.
type Stored struct {
	Context  Context
	Material releaseauth.Material
}

// GuardRequest identifies an existing Attempt/observation and one stable Allow
// decision. It cannot create a Plan, session, observation, dispatch or verdict.
type GuardRequest struct {
	AttemptID, ObservationID, DecisionID, Reason string
	TTLMillis                                    int
}

// Transaction exposes only the capabilities needed by this scenario. Now is DB
// time inside the same explicit READ COMMITTED transaction. Save persists only
// verified bytes/context; Admit consumes the saved document, never a replacement.
// Allow uses existing exact-plan/session/observation gates. Each write atomically
// rechecks the complete Policy pin and expiry; failed/ambiguous commits are not retried.
type Transaction interface {
	releaseauth.Clock
	Policy(context.Context) (Policy, error)
	Read(context.Context, string) (Stored, error)
	ReadGuard(context.Context, string) (Stored, error)
	Save(context.Context, Context, releaseauth.Verified, Policy) error
	Admit(context.Context, string, int64, Policy) (string, error)
	Allow(context.Context, GuardRequest, Policy) (string, error)
}

// Store owns begin/commit/rollback. Transact calls work once; nil means durable
// commit. Any error returns no usable receipt, including an uncertain COMMIT reply.
// Rollback cleanup must not depend on a cancelled request; no hidden retry is allowed.
type Store interface {
	Transact(context.Context, func(Transaction) error) error
}

// WorkloadOrigin is captured by trusted intake from one API observation and its
// canonical spec. UID and generation identify the CR, independently of the Deployment.
type WorkloadOrigin struct {
	ClusterIdentity string `json:"clusterIdentity"`
	Namespace       string `json:"namespace"`
	Name            string `json:"name"`
	UID             string `json:"uid"`
	Generation      int64  `json:"generation"`
	ClientRequestID string `json:"clientRequestID"`
	SpecDigest      string `json:"specDigest"`
}

var workloadUIDControl = regexp.MustCompile(`\p{Cc}`)

// The API UID is opaque. Reject input that would change on its JSON round trip.
func validWorkloadUID(uid string) bool {
	return len(uid) <= 1024 && reference(uid) && strings.ToValidUTF8(uid, "") == uid && !workloadUIDControl.MatchString(uid)
}

// WorkloadIntake is the transaction capability for the CR intake LOGIN. It
// commits the origin with first admission or checks an identical current replay.
type WorkloadIntake interface {
	AdmitWorkload(context.Context, string, int64, Policy, WorkloadOrigin) (string, error)
}

// Receipt describes a committed local record, not a mutation permit or outcome.
// Its zero value is returned on every failure, even after an ambiguous commit.
type Receipt struct {
	ID, EnvelopeDigest string
	CheckedAt          time.Time
}

// Service coordinates one real verification per admission/Guard use. It holds
// no cached approval, credentials or ambient clock; composition supplies its ports.
type Service struct {
	store    Store
	policies Policies
	verifier releaseauth.Verifier
	scope    string
}

// New wires one explicit scope without I/O. Typed nil ports are composition errors.
func New(store Store, policies Policies, verifier releaseauth.Verifier, scope string) (*Service, error) {
	if store == nil || policies == nil || verifier == nil || !reference(scope) {
		return nil, ErrConfiguration
	}
	return &Service{store, policies, verifier, scope}, nil
}

// Authorize verifies the original frozen release and commits its full intake
// context under a separate Authorizer LOGIN. It never accepts or plans the intent.
func (s *Service) Authorize(ctx context.Context, wanted Context, material releaseauth.Material) (Receipt, error) {
	return s.check(ctx, wanted, material, "authorize", 0, GuardRequest{}, nil)
}

// Admit re-verifies saved bytes against independent context/current policy, then
// atomically accepts exactly the Authorizer's frozen document at expected head.
func (s *Service) Admit(ctx context.Context, wanted Context, expectedHead int64) (Receipt, error) {
	if expectedHead < 0 {
		return Receipt{}, ErrContext
	}
	return s.check(ctx, wanted, releaseauth.Material{}, "admit", expectedHead, GuardRequest{}, nil)
}

// AdmitWorkload re-verifies the frozen release against independent intake
// context. A mismatch, unsupported store, or unconfirmed commit returns no receipt.
func (s *Service) AdmitWorkload(ctx context.Context, wanted Context, expectedHead int64, origin WorkloadOrigin) (Receipt, error) {
	e := wanted.Expected
	if expectedHead < 0 || origin.Generation < 1 || !validWorkloadUID(origin.UID) ||
		origin.ClusterIdentity != e.ClusterIdentity || origin.Namespace != e.Namespace || origin.Name != e.ResourceName ||
		origin.ClientRequestID != e.ClientRequestID || origin.SpecDigest != e.SpecDigest {
		return Receipt{}, ErrContext
	}
	return s.check(ctx, wanted, releaseauth.Material{}, "admit", expectedHead, GuardRequest{}, &origin)
}

// Allow re-verifies saved release bytes before recording one Allow on an existing
// exact Attempt. Deny/NoOp remain on their existing typed SQL paths, even if expired.
func (s *Service) Allow(ctx context.Context, wanted Context, guard GuardRequest) (Receipt, error) {
	if !reference(guard.AttemptID) || !reference(guard.ObservationID) || !reference(guard.DecisionID) || !reference(guard.Reason) || guard.TTLMillis < 1 || guard.TTLMillis > 600000 {
		return Receipt{}, ErrContext
	}
	return s.check(ctx, wanted, releaseauth.Material{}, "guard", 0, guard, nil)
}

func (s *Service) check(ctx context.Context, wanted Context, material releaseauth.Material, stage string, head int64, guard GuardRequest, origin *WorkloadOrigin) (Receipt, error) {
	if s == nil || s.store == nil || s.policies == nil || s.verifier == nil {
		return Receipt{}, ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return Receipt{}, err
	}
	wanted = cloneContext(wanted)
	if !wanted.valid() {
		return Receipt{}, ErrContext
	}
	material.Payload = slices.Clone(material.Payload)
	material.Envelope = slices.Clone(material.Envelope)
	var receipt Receipt
	err := s.store.Transact(ctx, func(tx Transaction) error {
		if tx == nil {
			return ErrConfiguration
		}
		mirror, err := tx.Policy(ctx)
		if err != nil {
			return err
		}
		policy, err := s.policies.Current(ctx, s.scope)
		if err != nil {
			return err
		}
		if !samePolicy(policy, mirror) || policy.ScopeID != s.scope || !policy.matches(wanted.Expected) {
			return ErrPolicy
		}
		if stage != "authorize" {
			var saved Stored
			if stage == "guard" {
				saved, err = tx.ReadGuard(ctx, guard.AttemptID)
			} else {
				saved, err = tx.Read(ctx, wanted.Intent.AuthorizationID)
			}
			if err != nil {
				return err
			}
			if !equalContext(saved.Context, wanted) {
				return ErrContext
			}
			material = saved.Material
		}
		verifier, err := releaseauth.New(s.verifier, tx)
		if err != nil {
			return err
		}
		verified, err := verifier.Verify(ctx, material, wanted.Expected, policy.Authority)
		if err != nil {
			return err
		}
		if verified.Claims().Principal != wanted.Intent.Principal {
			return ErrContext
		}
		if err = ctx.Err(); err != nil {
			return err
		}
		id := wanted.Intent.AuthorizationID
		switch stage {
		case "authorize":
			err = tx.Save(ctx, wanted, verified, policy)
		case "admit":
			if origin == nil {
				id, err = tx.Admit(ctx, wanted.Intent.AuthorizationID, head, policy)
			} else if intake, ok := tx.(WorkloadIntake); ok {
				id, err = intake.AdmitWorkload(ctx, wanted.Intent.AuthorizationID, head, policy, *origin)
			} else {
				return ErrConfiguration
			}
		case "guard":
			id, err = tx.Allow(ctx, guard, policy)
		default:
			return ErrConfiguration
		}
		if err != nil {
			return err
		}
		receipt = Receipt{id, verified.EnvelopeDigest(), verified.CheckedAt()}
		return nil
	})
	if err != nil {
		return Receipt{}, err
	}
	return receipt, nil
}

func (c Context) valid() bool {
	i, e := c.Intent, c.Expected
	// Retained-object adoption needs its own binding protocol; an expected UID
	// must never silently become a legacy Create in this integration profile.
	return e.ExpectedDeploymentUID == "" && reference(i.ID) && i.Revision > 0 && reference(i.Stream) && reference(i.AuthorizationID) && reference(i.GuardPolicyDigest) && len(i.Template) > 0 && len(i.Template) <= 1048576 && reference(i.Principal) && i.RequestKey == e.ClientRequestID && i.Transport == e.TransportProfile && i.Name == e.DeploymentName && i.Container == e.Container && i.SpecDigest == e.SpecDigest && i.ArtifactDigest == e.ArtifactDigest
}

func (p Policy) matches(e releaseauth.Expected) bool {
	return reference(p.Store.UUID) && p.Store.SchemaVersion > 0 && reference(p.Store.CanonicalizationVersion) && p.BundleVersion > 0 && reference(p.BundleDigest) && p.Authority.ControlDomainID == e.ControlDomainID && p.Authority.TrustEpoch == e.TrustEpoch && p.ClusterIdentity == e.ClusterIdentity && p.Namespace == e.Namespace && p.PredicateType == e.PredicateType && p.CanonicalizationVersion == e.CanonicalizationVersion && slices.Equal(p.AllowedConfigRepositories, e.AllowedConfigRepositories)
}

func samePolicy(a, b Policy) bool {
	x, y := a.Authority, b.Authority
	return a.Store == b.Store && a.ScopeID == b.ScopeID && a.ClusterIdentity == b.ClusterIdentity && a.Namespace == b.Namespace && a.PredicateType == b.PredicateType && a.CanonicalizationVersion == b.CanonicalizationVersion && slices.Equal(a.AllowedConfigRepositories, b.AllowedConfigRepositories) && a.BundleVersion == b.BundleVersion && a.BundleDigest == b.BundleDigest && x.ControlDomainID == y.ControlDomainID && x.KeyID == y.KeyID && x.Principal == y.Principal && x.Purpose == y.Purpose && x.Status == y.Status && x.TrustEpoch == y.TrustEpoch && x.PublicKeyDigest == y.PublicKeyDigest && x.NotBefore.Equal(y.NotBefore) && x.NotAfter.Equal(y.NotAfter)
}

func equalContext(a, b Context) bool {
	i, j := a.Intent, b.Intent
	x, y := a.Expected, b.Expected
	return i.Revision == j.Revision && slices.Equal(i.Template, j.Template) &&
		[...]string{i.ID, i.Stream, i.RequestKey, i.Principal, i.Transport, i.Name, i.Container, i.SpecDigest, i.ArtifactDigest, i.AuthorizationID, i.GuardPolicyDigest} ==
			[...]string{j.ID, j.Stream, j.RequestKey, j.Principal, j.Transport, j.Name, j.Container, j.SpecDigest, j.ArtifactDigest, j.AuthorizationID, j.GuardPolicyDigest} &&
		x.TrustEpoch == y.TrustEpoch && slices.Equal(x.AllowedConfigRepositories, y.AllowedConfigRepositories) &&
		[...]string{x.ControlDomainID, x.CanonicalizationVersion, x.PredicateType, x.ArtifactDigest, x.SpecDigest, x.ClusterIdentity, x.Namespace, x.ResourceName, x.DeploymentName, x.Container, x.ClientRequestID, x.SourceRevision, x.AuthorizationLocator, x.TransportProfile, x.ExpectedDeploymentUID} ==
			[...]string{y.ControlDomainID, y.CanonicalizationVersion, y.PredicateType, y.ArtifactDigest, y.SpecDigest, y.ClusterIdentity, y.Namespace, y.ResourceName, y.DeploymentName, y.Container, y.ClientRequestID, y.SourceRevision, y.AuthorizationLocator, y.TransportProfile, y.ExpectedDeploymentUID}
}

// SameContext compares the complete independently retained intake context. PEP
// consumers use it before checking saved bytes; equality itself grants no trust,
// signature status, current permission or Kubernetes authority.
func SameContext(a, b Context) bool { return equalContext(a, b) }

// CopyContext detaches mutable template/repository buffers for use-site callers.
// It preserves every field without validating or approving the context.
func CopyContext(c Context) Context { return cloneContext(c) }

// ConsistentContext checks the bounded intake shape and its Expected bindings.
// PEP rejects contradictory retained inputs before loading a marker. A true
// result verifies no signature, trust policy, canonicalization or permission.
func ConsistentContext(c Context) bool { return c.valid() }

func cloneContext(c Context) Context {
	c.Intent.Template = slices.Clone(c.Intent.Template)
	c.Expected.AllowedConfigRepositories = slices.Clone(c.Expected.AllowedConfigRepositories)
	return c
}
func reference(s string) bool {
	return s != "" && strings.TrimSpace(s) == s && !strings.ContainsAny(s, "\x00\r\n\t")
}
