package plan

import (
	"errors"
	"strings"

	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/target"
)

// TransportProfile records the initiator's selected route. The application binds
// it to authorization; neither these constructors nor Advisor choose a fallback.
type TransportProfile string

const (
	// DirectMTLS retains the user's direct route; no connection is opened here.
	DirectMTLS TransportProfile = "direct_mtls"
	// TorExitTLS retains the user's Tor exit route, without fallback selection.
	TorExitTLS TransportProfile = "tor_exit_tls"
	// TorOnionMTLS retains the user's onion route, without fallback selection.
	TorOnionMTLS TransportProfile = "tor_onion_mtls"
	// I2PDestinationTLS retains the selected native I2P route for authorization.
	I2PDestinationTLS TransportProfile = "i2p_destination_tls"
)

// Valid reports whether the route is a recognized NeGNU SHUE transport profile.
// Dispatch eligibility is checked separately by the enrolled capability.
func (p TransportProfile) Valid() bool {
	switch p {
	case DirectMTLS, TorExitTLS, TorOnionMTLS, I2PDestinationTLS:
		return true
	default:
		return false
	}
}

// Metadata fixes the Effect/Plan relationship and accepted request context.
// IntentRef, ArtifactAuthorizationRef and DesiredStateRef must reference immutable
// records: exact intent bytes, artifact authorization and the intended template
// with pinned images. Nonempty references are assertions, not verified contents.
// IntentRevision is an opaque nonnegative revision counter, not CR generation.
type Metadata struct {
	// Identity links this proposal to the aggregate, not to a durable store row.
	Identity effect.Identity
	// Target is the exact requested scope, independently of session/context labels.
	Target target.TargetSpec
	// IntentRef and IntentRevision identify accepted immutable intent content.
	IntentRef      string
	IntentRevision int64
	// PrincipalRef identifies the accepted initiator; it is not authentication.
	PrincipalRef string
	// ClientRequestID correlates the accepted request; uniqueness is a store rule.
	ClientRequestID string
	// Transport is chosen by the initiator and must match its authorization.
	Transport TransportProfile
	// OwnerRef is the requested logical owner, not a verified ownership marker.
	OwnerRef string
	// ArtifactAuthorizationRef requires independent verification at current trust.
	ArtifactAuthorizationRef string
	// DesiredStateRef must resolve to the original complete immutable template.
	DesiredStateRef string
}

// AbsenceSnapshot names a pre-plan read of the exact missing target. The caller
// must verify freshness and provenance. It never proves a prior attempt had no
// effect and cannot authorize redispatch or complete an indeterminate attempt.
type AbsenceSnapshot struct {
	Target         target.TargetSpec
	ObservationRef string
}

// ResourceSnapshot is the exact pre-plan read of a present object. UID and
// ResourceVersion remain opaque server values; the caller validates provenance,
// freshness, owner/template and the supported API/admission profile separately.
type ResourceSnapshot struct {
	Target          target.TargetSpec
	ObservationRef  string
	UID             string
	ResourceVersion string
	OwnerRef        string
}

// BindingSnapshot supplies metadata from a prior active ResourceBinding. This
// value is not a BoundTarget or signature verdict: the caller must independently
// verify evidence and current trust before supplying it and again before mutation.
type BindingSnapshot struct {
	Target     target.TargetSpec
	BindingRef string
	UID        string
	OwnerRef   string
}

// Kind separates Kubernetes POST Create from conditional owned SSA Update.
// Constructors fix it; unknown and zero kinds never match an Effect.
type Kind string

const (
	// Create proposes POST Create; AlreadyExists requires a new plan/Effect.
	Create Kind = "create"
	// Update proposes conditional SSA after the caller verifies binding and K13.
	Update Kind = "ssa_update"
)

// Presence expresses the resource condition the future adapter must enforce.
// Current absence permits planning a new Create; it is not a NO_EFFECT verdict.
type Presence string

const (
	// MustBeAbsent forbids overwriting an existing resource through a Create plan.
	MustBeAbsent Presence = "must_be_absent"
	// MustBeOwned requires the retained UID/RV and independently verified binding.
	MustBeOwned Presence = "must_be_owned"
)

// Precondition retains the observed condition for the exact target in Metadata.
// Update requires UID/RV in the server request, not just a client preflight.
// ObservationRef and BindingRef name records to reverify; they are not evidence.
type Precondition struct {
	// Presence selects the absence check for a Create or the existing owned object
	// required for an Update.
	Presence Presence
	// ObservationRef identifies the exact read on which planning relied. The caller
	// checks its scope and freshness before using the plan.
	ObservationRef string
	// BindingRef identifies the separately established ownership record required by
	// an Update. It is absent from a Create precondition.
	BindingRef string
	// UID identifies the observed Kubernetes object incarnation so a new object with
	// the same name cannot satisfy the original update assumption.
	UID string
	// ResourceVersion is the opaque API value retained with the UID for the
	// conditional update. The server must evaluate the precondition at write time.
	ResourceVersion string
	OwnerRef        string
}

// ActionPlan is the immutable proposal that connects one operation and effect to an exact
// workload change. [NewCreate] records an absence precondition. [NewUpdate] records the
// observed UID, resource version and prior ownership binding. Callers can compare the
// plan with an effect using [ActionPlan.MatchesEffect]. Dispatch requires a separately
// authorized command.
type ActionPlan struct {
	metadata     Metadata
	kind         Kind
	precondition Precondition
}

var (
	// ErrMetadata rejects incomplete request context or unsupported transport.
	ErrMetadata = errors.New("plan: invalid metadata")
	// ErrTarget rejects a read/binding for a different exact target.
	ErrTarget = errors.New("plan: target mismatch")
	// ErrPrecondition rejects incomplete reads/bindings or UID/owner mismatch.
	ErrPrecondition = errors.New("plan: invalid resource precondition")
	// ErrEffect rejects an Effect with a different Operation/Effect/Plan identity.
	ErrEffect = errors.New("plan: effect mismatch")
)

// NewCreate proposes POST Create after an exact absence read. A matching read
// reference is required; freshness and permission remain application/Guard work.
// AlreadyExists must cause reread/replan, never conversion of this plan to SSA.
func NewCreate(metadata Metadata, absent AbsenceSnapshot) (ActionPlan, error) {
	if !metadata.valid() {
		return ActionPlan{}, ErrMetadata
	}
	if absent.Target != metadata.Target {
		return ActionPlan{}, ErrTarget
	}
	if !reference(absent.ObservationRef) {
		return ActionPlan{}, ErrPrecondition
	}
	return ActionPlan{metadata: metadata, kind: Create, precondition: Precondition{
		Presence: MustBeAbsent, ObservationRef: absent.ObservationRef, OwnerRef: metadata.OwnerRef,
	}}, nil
}

// NewUpdate proposes owned Update only when requested/read/binding targets,
// UID and owner agree. Both a read and a prior binding are required. It preserves
// the read's opaque resourceVersion for server enforcement. The caller must
// verify the binding signature, active status, K13 and full immutable template;
// a constructed value does not attest ownership. Errors return no usable plan.
func NewUpdate(metadata Metadata, observed ResourceSnapshot, binding BindingSnapshot) (ActionPlan, error) {
	if !metadata.valid() {
		return ActionPlan{}, ErrMetadata
	}
	if observed.Target != metadata.Target || binding.Target != metadata.Target {
		return ActionPlan{}, ErrTarget
	}
	if !reference(observed.ObservationRef) || !reference(binding.BindingRef) ||
		!reference(observed.UID) || !reference(observed.ResourceVersion) ||
		observed.UID != binding.UID || observed.OwnerRef != metadata.OwnerRef || binding.OwnerRef != metadata.OwnerRef {
		return ActionPlan{}, ErrPrecondition
	}
	return ActionPlan{metadata: metadata, kind: Update, precondition: Precondition{
		Presence: MustBeOwned, ObservationRef: observed.ObservationRef, BindingRef: binding.BindingRef,
		UID: observed.UID, ResourceVersion: observed.ResourceVersion, OwnerRef: metadata.OwnerRef,
	}}, nil
}

// Metadata returns a detached copy; changes require a new plan and Effect.
func (p ActionPlan) Metadata() Metadata { return p.metadata }

// Kind returns the chosen action; the future adapter must not change it on error.
func (p ActionPlan) Kind() Kind { return p.kind }

// Precondition returns immutable resource conditions by value.
func (p ActionPlan) Precondition() Precondition { return p.precondition }

// MatchesEffect checks only the exact identity relationship, never lifecycle,
// authorization, or plan content in the store. Nil does not permit dispatch.
// The future store must prevent reuse of a PlanID for different immutable content.
func (p ActionPlan) MatchesEffect(e effect.Effect) error {
	if p.kind != Create && p.kind != Update {
		return ErrMetadata
	}
	if p.metadata.Identity != e.Identity() {
		return ErrEffect
	}
	return nil
}

func (m Metadata) valid() bool {
	return m.Identity.Valid() && m.Target.Valid() && m.Transport.Valid() &&
		m.IntentRevision >= 0 && reference(m.IntentRef) && reference(m.PrincipalRef) &&
		reference(m.ClientRequestID) && reference(m.OwnerRef) &&
		reference(m.ArtifactAuthorizationRef) && reference(m.DesiredStateRef)
}

func reference(value string) bool {
	return value != "" && strings.TrimSpace(value) == value
}
