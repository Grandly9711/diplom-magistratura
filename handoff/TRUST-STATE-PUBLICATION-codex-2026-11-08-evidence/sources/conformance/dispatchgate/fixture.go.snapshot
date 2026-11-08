package dispatchgate

import (
	"context"
	"testing"

	app "pipeline-tool/internal/aprime/application"
)

// Seed explicitly enrolls a qualified test cluster and pre-existing reserved
// work. It is privileged setup, never automatic runtime bootstrap. Work carries
// synthetic immutable command/Guard/reservation references; the model assumes
// their independent checks, it does not implement those checks or signatures.
type Seed struct {
	Gate app.GateSnapshot
	Work []app.DispatchCommit
}

// UseEvent is the independently inspected append-only permission journal.
// Its version is cluster-wide and contiguous; marker data stays immutable.
type UseEvent struct {
	Version      int64
	Marker       app.DispatchMarkerRef
	State        app.DispatchUseState
	InvocationID string
	ProofRef     string
}

// MarkerView inspects persisted permission metadata, not an external outcome.
// Hold and ReservationWrites are model accounting assertions; they do not prove
// real budget or placement-hold implementation. Refusal/abort must preserve them.
type MarkerView struct {
	Command           app.DispatchCommit
	Receipt           app.DispatchReceipt
	Use               app.DispatchUseState
	InvocationID      string
	Proof             app.NeverAuthorizedProofRef
	Hold              bool
	ReservationWrites int
}

// Records exposes detached persisted gate/marker/use history for test oracles.
// Projection alone must not hide corruption of the inspected UseJournal.
type Records struct {
	Gate       app.GateSnapshot
	Markers    []MarkerView
	UseJournal []UseEvent
	// ChangeStarts retains committed Changing events even if a gate projection
	// is corrupted. Receipts here are historical metadata, never platform permits.
	ChangeStarts []app.GateChangeReceipt
}

// FaultOperation names the next port mutation whose response the fixture faults.
type FaultOperation string

const (
	// FaultMarker selects CommitDispatch.
	FaultMarker FaultOperation = "marker"
	// FaultConsume selects ConsumeDispatchUse.
	FaultConsume FaultOperation = "consume"
	// FaultClose selects CloseForChange.
	FaultClose FaultOperation = "close"
	// FaultAbort selects AbortChange.
	FaultAbort FaultOperation = "abort"
)

// Fixture separates scoped runtime ports from privileged setup and inspection.
// Reopen creates fresh clients over the same records without resetting seeds.
// ReplaceClaim installs a live strictly newer claim; ExpireClaim only expires it.
// SetUseJournal corrupts/restores actual entries without changing committed
// counters or projections. InjectFault returns the same error before or after
// commit, once; after-commit faults return zero receipts and retain the write.
//
// AssumeAbortBasis installs a SYNTHETIC immutable verification record bound to
// the current exact closure/generation/use/membership/trust/readiness; it is an
// explicit fixture assumption, not a fake cryptographic verifier. InvalidateBasis
// changes its authoritative trust/readiness binding. AssumeStage permits only
// forward fixture setup: Quiescing -> Draining/Drained, Draining -> Drained or
// Changing -> Validated. It stands in for separately accepted proof gates.
// EnterChanging models CAS arbitration with Abort and appends ChangeStarts.
// SetGateProjection deliberately corrupts only the projection, retaining that
// history; it is a privileged fault, never a runtime stage-regression API.
// Suspend records an incident even with old reader state.
// A real adapter must implement hooks on its real persisted records and must
// additionally test its proofs, roles, faults and transaction lock schedule.
type Fixture struct {
	Reader            app.GateReader
	Dispatch          app.DispatchStore
	Drainer           app.DispatchDrainer
	Changes           app.GateChangeStore
	Inspect           func(context.Context, app.GateKey) (Records, error)
	Reopen            func() Fixture
	ReplaceClaim      func(context.Context, app.AttemptKey, string, int64) error
	ExpireClaim       func(context.Context, app.AttemptKey) error
	SetUseJournal     func(context.Context, app.GateKey, []UseEvent) error
	InjectFault       func(FaultOperation, bool) error
	AssumeAbortBasis  func(context.Context, app.GateKey) (app.GateAbortRequest, error)
	InvalidateBasis   func(context.Context, app.GateKey) error
	AssumeStage       func(context.Context, app.GateKey, app.GateStage) error
	SetGateProjection func(context.Context, app.GateSnapshot) error
	EnterChanging     func(context.Context, app.GateKey, app.GateGeneration) error
	Suspend           func(context.Context, app.GateKey, string) error
}

// Factory supplies new isolated state per subtest. It fails through t on setup
// errors; missing hooks fail tests rather than silently substituting the model.
type Factory func(*testing.T, []Seed) Fixture
