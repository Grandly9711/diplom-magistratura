package application

import (
	"context"
	"errors"
)

// PhysicalClusterID refers to an authenticated platform registration of a
// physical cluster and its complete endpoint/backend/route and TLS roster.
// An endpoint fingerprint, context name or caller assertion cannot enroll it.
type PhysicalClusterID string

// GateKey selects the common parent of every NeGNU SHUE scope in one physical cluster.
// Adapters must resolve each Attempt's immutable membership under this parent;
// neither an absent gate nor an unknown route may create another Open gate.
type GateKey struct {
	Store   StoreIdentity
	Cluster PhysicalClusterID
}

// GateGeneration binds a command to the Open lifecycle in which it was prepared.
// Version is stage CAS; AdmissionEpoch changes at every new Open, including an
// abort back to identical P0. Neither counter is the worker's claim epoch.
type GateGeneration struct {
	Version        int64
	AdmissionEpoch int64
}

// GateStage identifies the persisted lifecycle step of a physical cluster's dispatch
// gate. Readers use it with the gate generation to distinguish normal admission,
// quiescence, recovery and suspension. Changing the stage requires the corresponding
// authorized transition in the store.
type GateStage string

const (
	// GateClosed awaits a separately qualified first enrollment/recovery.
	GateClosed GateStage = "closed"
	// GateOpen permits checking the remaining dispatch gates, without granting I/O.
	GateOpen GateStage = "open"
	// GateQuiescing records the committed cluster-wide closure barrier.
	GateQuiescing GateStage = "quiescing"
	// GateDraining awaits completion and continuity for the entire late-set.
	GateDraining GateStage = "draining"
	// GateDrained retains a certificate bound to the immutable closure barrier.
	GateDrained GateStage = "drained"
	// GateChanging has committed admission-change authority; ordinary abort ends.
	GateChanging GateStage = "changing"
	// GateValidated awaits a separate current-CAS resume with qualified P1.
	GateValidated GateStage = "validated"
	// GateSuspendedUntrusted preserves incident history and forbids normal reopen.
	GateSuspendedUntrusted GateStage = "suspended_untrusted"
)

// GateClosure retains the immutable checkpoint of a single planned change.
// Later stages change current Version, never this barrier or its captured tail.
type GateClosure struct {
	ChangeID         string
	BarrierVersion   int64
	MarkerTail       int64
	ScopeSetVersion  int64
	UseLedgerVersion int64
}

// GateSnapshot is a detached authoritative read, not a dispatch capability or
// proof of history completeness. ProfileRef identifies immutable profile data;
// a matching digest cannot prove that profile's historical continuity.
type GateSnapshot struct {
	Key              GateKey
	Generation       GateGeneration
	Stage            GateStage
	ProfileRef       string
	ScopeSetVersion  int64
	MarkerTail       int64
	UseLedgerVersion int64
	Closure          GateClosure
	IncidentRef      string
}

// DispatchCommit requests one atomic marker/journal/hold/budget transition for
// an existing reserved Attempt. All references resolve to immutable authoritative
// records; no replacement body, aggregate, proof verdict or allow flag is input.
// The adapter rechecks versions, eligibility, current authenticated claim/lease,
// exact command/target/route and every Guard/trust/clock/reservation/hold gate.
type DispatchCommit struct {
	Gate                     GateKey
	Generation               GateGeneration
	Key                      AttemptKey
	AttemptID                string
	ExpectedOperationVersion int64
	ExpectedEffectVersion    int64
	CommandRef               string
	GuardDecisionRef         string
	ReservationRef           string
}

// DispatchMarkerRef identifies an immutable physical request under its original
// parent gate. A marker over-approximates sending and never grants I/O by itself.
type DispatchMarkerRef struct {
	Gate     GateKey
	MarkerID string
}

// DispatchReceipt describes a confirmed marker commit. Reload or exact replay
// can only inspect it; neither creates a fresh permission to send.
type DispatchReceipt struct {
	Marker     DispatchMarkerRef
	Number     int64
	Generation GateGeneration
}

// DispatchUseRequest consumes one exact marker for the current authenticated
// holder. InvocationID binds one invocation, not an idempotent grant cache key.
// The adapter resolves the original immutable command and checks all use-site
// gates in a fresh primary transaction, including exact current generations.
type DispatchUseRequest struct {
	Marker       DispatchMarkerRef
	Generation   GateGeneration
	Key          AttemptKey
	InvocationID string
}

// DispatchUseState records what the durable journal knows about consumption of a dispatch
// marker. An authorized use can survive a lost acknowledgement even if the worker sent no
// request. Readers need separate evidence to determine the external effect.
type DispatchUseState string

const (
	// DispatchUnused requires a complete committed initial use journal.
	DispatchUnused DispatchUseState = "unused"
	// DispatchUseAuthorized records the single consumption, even if I/O never ran.
	DispatchUseAuthorized DispatchUseState = "use_authorized"
	// DispatchRefused permanently prevents consumption and does not release a hold.
	DispatchRefused DispatchUseState = "refused"
)

// DispatchRefusal requests final blocking by a separately authorized drainer.
// The marker must be Unused and its gate closed, generation invalidated, or
// claim superseded by the authoritative claim protocol. Expiry alone is not
// supersession. A drainer uses its own scope; it need not impersonate a worker.
// The store compares/transitions the exact marker under lock and assigns the
// cluster use-ledger version itself. Unrelated scope writes do not stale this
// request; there is no caller-supplied global ledger CAS for a marker refusal.
type DispatchRefusal struct {
	Marker DispatchMarkerRef
}

// NeverAuthorizedProofRef names an immutable store-derived refusal event bound
// to the exact marker, command, scope, generations and complete use journal.
// It is a future classifier input, not a verdict, hold release or continuity
// proof. Its nonempty fields alone do not verify any of those facts.
type NeverAuthorizedProofRef struct {
	Marker           DispatchMarkerRef
	ProofRef         string
	UseLedgerVersion int64
}

// GateCloseRequest fixes one immutable change request. Exact replay returns its
// historical receipt; different payload under the same ID or another active
// change is rejected. Close captures current tail/membership/use under lock.
type GateCloseRequest struct {
	Key          GateKey
	Expected     GateGeneration
	ChangeID     string
	ProfileP0Ref string
	ProfileP1Ref string
}

// GateChangeReceipt is historical commit metadata. It neither attests current
// Open nor carries platform authority to change admission or resume dispatch.
type GateChangeReceipt struct {
	Key        GateKey
	ChangeID   string
	Generation GateGeneration
	Stage      GateStage
	Closure    GateClosure
}

// GateAbortRequest references an independently verified immutable statement of
// unchanged qualified P0 and sufficient continuity through the abort commit.
// The store must resolve and revalidate its exact closure, scope/use/trust and
// readiness bindings under lock. A caller's boolean or matching digest is never
// a substitute. No verifier or production abort service is implemented here.
type GateAbortRequest struct {
	Key             GateKey
	Expected        GateGeneration
	ChangeID        string
	VerificationRef string
}

// GateReader returns current detached primary metadata or a zero result plus
// error. It authenticates scoped reads without enrollment, renewal or effects.
type GateReader interface {
	LoadGate(context.Context, GateKey) (GateSnapshot, error)
}

// DispatchStore is the future Executor/PEP boundary. Each mutation takes the
// common parent lock before child locks and holds it through commit. Known
// rejection writes nothing. Ambiguous commit yields an error and zero receipt;
// it must not be internally retried or followed by I/O.
//
// ConsumeDispatchUse returns nil ONLY for a newly committed Unused →
// UseAuthorized in this invocation. Replay, reload, restart and a lost response
// NEVER return nil for that consumption again. Only its fresh confirmed nil
// may immediately drive one trusted physical call; it is not a reusable token.
// A separate transport must prohibit retry/redirect/fallback and permit reuse.
// This interface implements no adapter, proof verifier or transport.
type DispatchStore interface {
	CommitDispatch(context.Context, DispatchCommit) (DispatchReceipt, error)
	ConsumeDispatchUse(context.Context, DispatchUseRequest) error
}

// DispatchDrainer blocks an Unused marker and commits its refusal/proof/use
// version atomically under the parent lock. UseAuthorized cannot become Refused.
// Exact repeat may return historical refusal proof, never dispatch authority.
// Refusal preserves marker, may_have_been_sent, holds, budgets and verdicts.
type DispatchDrainer interface {
	RefuseUnusedDispatch(context.Context, DispatchRefusal) (NeverAuthorizedProofRef, error)
}

// GateChangeStore separates platform coordinator authority from runtime
// Executor authority. Close and abort serialize with marker/consume/refusal,
// membership, claim/lifecycle and future B3 release under the same parent lock.
// Abort is limited to Quiescing/Draining/Drained before any Changing permit and
// without incident. The store checks the immutable change history as well as
// the current stage: a regressed projection cannot erase a committed Changing.
// It returns Open(P0) with new gate/admission generations,
// invalidates change certificates and retains every late marker and hold.
// Request replay returns historical receipts without granting current rights.
// Signature, readiness and continuity validation are required adapter inputs;
// these declarations expose no implementation or runtime resume path.
type GateChangeStore interface {
	CloseForChange(context.Context, GateCloseRequest) (GateChangeReceipt, error)
	AbortChange(context.Context, GateAbortRequest) (GateChangeReceipt, error)
}

var (
	// ErrGateConflict denotes known gate/CAS/claim/binding rejection without writes.
	ErrGateConflict = errors.New("application: dispatch gate conflict")
	// ErrGateHistory rejects incomplete or inconsistent marker/use history.
	ErrGateHistory = errors.New("application: incomplete dispatch gate history")
	// ErrGateAuthority rejects a caller lacking the separately authenticated scope.
	ErrGateAuthority = errors.New("application: dispatch gate authority required")
)
