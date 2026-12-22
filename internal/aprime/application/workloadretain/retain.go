// Package workloadretain binds a deletion observation to independently
// registered work. The first admission supplies the UID and generation.
package workloadretain

import (
	"regexp"
	"time"

	"pipeline-tool/internal/aprime/application/podoutcomeverify"
)

var uuid = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)

// Registration binds the first admitted Kubernetes object to the store and plan that
// manage its deletion. The operator supplies StoreID, PlanID, API group and the target's
// cluster, namespace, name, UID and admitted generation. The controller uses this binding
// even if another object later appears under the same name.
type Registration struct {
	StoreID, PlanID, APIGroup string
	// Target is the Kubernetes identity recorded at first admission. The controller
	// compares a fresh observation with it before associating deletion with the
	// enrolled plan.
	Target podoutcomeverify.PublicationTarget
}

// Deletion captures the terminating incarnation read by the Retain watcher.
// FirstGeneration comes from the registration. Generation, ResourceVersion and
// DeletionTimestamp come from the live API read. A later generation may legitimately
// reflect deletion while the UID still identifies the originally admitted object.
type Deletion struct {
	APIGroup, ClusterIdentity, Namespace, Name, UID string
	// FirstGeneration identifies the admitted revision. Generation is from the later
	// API object and may advance when that same UID enters deletion.
	FirstGeneration, Generation int64
	ResourceVersion             string
	DeletionTimestamp           time.Time
}

// Receipt attributes the first recorded plan closure to its actor, time and reason.
// PlanID and OperationID identify the work for a subsequent read. FirstResourceVersion
// links a Retain-initiated closure to the Kubernetes observation that triggered it and is
// empty when another actor had already closed the plan.
type Receipt struct {
	Action, PlanID, OperationID, Reason, RequestedBy, FirstResourceVersion string
	// RequestedAt is the stored time of the first closure request. Replaying a read
	// of the receipt must preserve its original attribution.
	RequestedAt time.Time
}

// Observation describes one fresh named API read presented to the lifecycle store. Held
// says whether the NeGNU SHUE finalizer is present. SpecDigest and TemplateDigest describe the
// observed generation, and DeletingAt records the deletion timestamp when available. A
// confirmed NotFound produces an empty UID. A failed API read cannot supply a deletion
// observation.
type Observation struct {
	// LifecycleVersion is the primary's phase version read before the API GET.
	// The primary compares it under lock before acting on this observation.
	LifecycleVersion                         int64
	UID, ResourceVersion, SpecDigest, Policy string
	TemplateDigest                           string `json:",omitempty"`
	Generation                               int64
	// Held records whether the live object's metadata contains the NeGNU SHUE lifecycle
	// finalizer. Other finalizers belong to their respective controllers.
	Held bool
	// DeletingAt is the API deletion timestamp when present. The lifecycle store
	// considers this alongside the observed UID, generation and current finalizer
	// membership.
	DeletingAt *time.Time
}

// Decision is the primary store's committed response for the registered plan and
// operation. Phase identifies the lifecycle step. A retry asks for another version
// read and API GET. Only add and remove may produce a patch, conditional on the
// observed UID and resource version.
type Decision struct {
	Action, Phase, PlanID, OperationID string
	// ObservationVersion and PhaseVersion accompany a retry. They identify the
	// version read before GET and the newer primary version that refused it.
	ObservationVersion int64 `json:",omitempty"`
	PhaseVersion       int64 `json:",omitempty"`
}

// ValidIDs rejects malformed physical store and plan identifiers before the
// watcher opens an API connection. SQL independently binds both identifiers.
func (r Registration) ValidIDs() bool {
	return uuid.MatchString(r.StoreID) && uuid.MatchString(r.PlanID)
}
