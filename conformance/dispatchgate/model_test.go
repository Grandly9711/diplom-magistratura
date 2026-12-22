package dispatchgate

import (
	"context"
	"errors"
	"fmt"
	"math"
	"reflect"
	"slices"
	"sync"
	"testing"

	app "pipeline-tool/internal/aprime/application"
)

// modelDB represents shared records across client restarts, not durable storage.
// Its single mutex abstracts the proposed parent-before-children transaction.
// No method implements SQL, real leases, credentials or a proof verifier.
type modelDB struct {
	mu       sync.Mutex
	clusters map[app.GateKey]*modelCluster
}

// modelCluster holds the dispatch-gate model's records, claims, closure history, trust
// state and controlled faults. The conformance driver uses these facts to compare a
// sequence of gate operations against the expected per-cluster behavior.
type modelCluster struct {
	records Records
	work    []app.DispatchCommit
	claims  []modelClaim
	closes  []app.GateCloseRequest
	closed  []app.GateChangeReceipt
	aborts  []app.GateAbortRequest
	aborted []app.GateChangeReceipt
	bases   []abortAssumption
	trust   int64
	faults  map[FaultOperation]bool
}

// modelClaim records the enrolled attempt key and expiry flag of a model claim. The
// simulated cluster uses both to decide whether the same worker still holds the recorded
// work.
type modelClaim struct {
	key     app.AttemptKey
	expired bool // Test assertion, never a trusted clock implementation.
}

// abortAssumption is installed only by privileged test setup. All fields must
// still match at commit; this metadata comparison does not verify continuity.
type abortAssumption struct {
	request app.GateAbortRequest
	gate    app.GateSnapshot
	trust   int64
}

// modelClient carries a test role separate from all request DTOs. These strings
// falsify accidental role conflation only; they are not DB authentication proof.
type modelClient struct {
	db   *modelDB
	role string
}

var errInjected = errors.New("fixture: unconfirmed commit outcome")

func modelFactory(t *testing.T, seeds []Seed) Fixture {
	t.Helper()
	db := &modelDB{clusters: make(map[app.GateKey]*modelCluster)}
	for _, s := range seeds {
		if _, exists := db.clusters[s.Gate.Key]; exists {
			t.Fatal("duplicate gate seed")
		}
		c := &modelCluster{records: Records{Gate: s.Gate}, work: slices.Clone(s.Work), trust: 1,
			faults: make(map[FaultOperation]bool)}
		for _, w := range s.Work {
			c.claims = append(c.claims, modelClaim{key: w.Key})
		}
		db.clusters[s.Gate.Key] = c
	}
	return db.fixture()
}

func (db *modelDB) fixture() Fixture {
	executor := &modelClient{db: db, role: "executor"}
	coordinator := &modelClient{db: db, role: "coordinator"}
	drainer := &modelClient{db: db, role: "drainer"}
	return Fixture{
		Reader: executor, Dispatch: executor, Changes: coordinator, Drainer: drainer,
		Inspect: db.inspect, Reopen: db.fixture,
		ReplaceClaim: func(ctx context.Context, key app.AttemptKey, worker string, epoch int64) error {
			db.mu.Lock()
			defer db.mu.Unlock()
			for _, c := range db.clusters {
				for i, claim := range c.claims {
					if claim.key == key && epoch > key.Epoch && worker != "" {
						c.claims[i] = modelClaim{key: key}
						c.claims[i].key.WorkerID, c.claims[i].key.Epoch = worker, epoch
						return nil
					}
				}
			}
			return app.ErrGateConflict
		},
		ExpireClaim: func(ctx context.Context, key app.AttemptKey) error {
			db.mu.Lock()
			defer db.mu.Unlock()
			for _, c := range db.clusters {
				for i := range c.claims {
					if c.claims[i].key == key {
						c.claims[i].expired = true
						return nil
					}
				}
			}
			return app.ErrGateConflict
		},
		SetUseJournal: func(ctx context.Context, key app.GateKey, events []UseEvent) error {
			db.mu.Lock()
			defer db.mu.Unlock()
			c, err := db.cluster(ctx, key)
			if err == nil {
				c.records.UseJournal = slices.Clone(events)
			}
			return err
		},
		InjectFault: func(op FaultOperation, after bool) error {
			db.mu.Lock()
			defer db.mu.Unlock()
			// Scenarios fault one target cluster and retain a neighbor as control.
			for key, c := range db.clusters {
				if key.Cluster == "physical-A" {
					c.faults[op] = after
					return nil
				}
			}
			return app.ErrGateConflict
		},
		AssumeAbortBasis: func(ctx context.Context, key app.GateKey) (app.GateAbortRequest, error) {
			db.mu.Lock()
			defer db.mu.Unlock()
			c, err := db.cluster(ctx, key)
			if err != nil {
				return app.GateAbortRequest{}, err
			}
			g := c.records.Gate
			r := app.GateAbortRequest{Key: key, Expected: g.Generation, ChangeID: g.Closure.ChangeID,
				VerificationRef: fmt.Sprintf("synthetic-abort-basis-%d", len(c.bases)+1)}
			c.bases = append(c.bases, abortAssumption{request: r, gate: g, trust: c.trust})
			return r, nil
		},
		InvalidateBasis: func(ctx context.Context, key app.GateKey) error {
			db.mu.Lock()
			defer db.mu.Unlock()
			c, err := db.cluster(ctx, key)
			if err == nil {
				c.trust++
			}
			return err
		},
		AssumeStage: func(ctx context.Context, key app.GateKey, stage app.GateStage) error {
			db.mu.Lock()
			defer db.mu.Unlock()
			c, err := db.cluster(ctx, key)
			if err != nil {
				return err
			}
			from := c.records.Gate.Stage
			permitted := (from == app.GateQuiescing && (stage == app.GateDraining || stage == app.GateDrained)) ||
				(from == app.GateDraining && stage == app.GateDrained) || (from == app.GateChanging && stage == app.GateValidated)
			if !permitted || c.records.Gate.IncidentRef != "" {
				return app.ErrGateConflict
			}
			c.records.Gate.Stage = stage
			c.records.Gate.Generation.Version++
			return nil
		},
		SetGateProjection: func(ctx context.Context, projection app.GateSnapshot) error {
			db.mu.Lock()
			defer db.mu.Unlock()
			c, err := db.cluster(ctx, projection.Key)
			if err == nil {
				c.records.Gate = projection
			}
			return err
		},
		EnterChanging: db.enterChanging,
		Suspend: func(ctx context.Context, key app.GateKey, incident string) error {
			db.mu.Lock()
			defer db.mu.Unlock()
			c, err := db.cluster(ctx, key)
			if err == nil {
				c.records.Gate.Stage, c.records.Gate.IncidentRef = app.GateSuspendedUntrusted, incident
				c.records.Gate.Generation.Version++
			}
			return err
		},
	}
}

func (db *modelDB) cluster(ctx context.Context, key app.GateKey) (*modelCluster, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	c, exists := db.clusters[key]
	if !exists {
		return nil, app.ErrGateConflict
	}
	return c, nil
}

func (db *modelDB) inspect(ctx context.Context, key app.GateKey) (Records, error) {
	db.mu.Lock()
	defer db.mu.Unlock()
	c, err := db.cluster(ctx, key)
	if err != nil {
		return Records{}, err
	}
	r := c.records
	r.Markers, r.UseJournal = slices.Clone(r.Markers), slices.Clone(r.UseJournal)
	r.ChangeStarts = slices.Clone(r.ChangeStarts)
	return r, nil
}

func (m *modelClient) LoadGate(ctx context.Context, key app.GateKey) (app.GateSnapshot, error) {
	m.db.mu.Lock()
	defer m.db.mu.Unlock()
	c, err := m.db.cluster(ctx, key)
	if err != nil {
		return app.GateSnapshot{}, err
	}
	if err := c.history(); err != nil {
		return app.GateSnapshot{}, err
	}
	return c.records.Gate, nil
}

func (m *modelClient) CommitDispatch(ctx context.Context, in app.DispatchCommit) (app.DispatchReceipt, error) {
	m.db.mu.Lock()
	defer m.db.mu.Unlock()
	if m.role != "executor" {
		return app.DispatchReceipt{}, app.ErrGateAuthority
	}
	c, err := m.db.cluster(ctx, in.Gate)
	if err != nil {
		return app.DispatchReceipt{}, err
	}
	if err := c.history(); err != nil {
		return app.DispatchReceipt{}, err
	}
	if c.records.Gate.Stage != app.GateOpen || c.records.Gate.Generation != in.Generation ||
		!slices.Contains(c.work, in) || !c.live(in.Key) {
		return app.DispatchReceipt{}, app.ErrGateConflict
	}
	for _, marker := range c.records.Markers {
		if marker.Command.AttemptID == in.AttemptID {
			return app.DispatchReceipt{}, app.ErrGateConflict
		}
	}
	if c.records.Gate.MarkerTail == math.MaxInt64 || c.records.Gate.UseLedgerVersion == math.MaxInt64 {
		return app.DispatchReceipt{}, app.ErrGateConflict
	}
	after, fault := c.takeFault(FaultMarker)
	if fault && !after {
		return app.DispatchReceipt{}, errInjected
	}
	n := c.records.Gate.MarkerTail + 1
	r := app.DispatchReceipt{Marker: app.DispatchMarkerRef{Gate: in.Gate, MarkerID: in.AttemptID + "/marker"},
		Number: n, Generation: in.Generation}
	c.records.Markers = append(c.records.Markers, MarkerView{Command: in, Receipt: r,
		Use: app.DispatchUnused, Hold: true, ReservationWrites: 1})
	c.records.Gate.MarkerTail = n
	c.appendUse(r.Marker, app.DispatchUnused, "", "")
	if fault {
		return app.DispatchReceipt{}, errInjected
	}
	return r, nil
}

func (m *modelClient) ConsumeDispatchUse(ctx context.Context, in app.DispatchUseRequest) error {
	m.db.mu.Lock()
	defer m.db.mu.Unlock()
	if m.role != "executor" {
		return app.ErrGateAuthority
	}
	c, err := m.db.cluster(ctx, in.Marker.Gate)
	if err != nil {
		return err
	}
	if err := c.history(); err != nil {
		return err
	}
	marker := c.marker(in.Marker)
	if marker == nil || marker.Use != app.DispatchUnused || in.InvocationID == "" ||
		marker.Command.Key != in.Key || !c.live(in.Key) ||
		in.Generation != marker.Receipt.Generation || in.Generation != c.records.Gate.Generation ||
		c.records.Gate.Stage != app.GateOpen || c.records.Gate.UseLedgerVersion == math.MaxInt64 {
		return app.ErrGateConflict
	}
	after, fault := c.takeFault(FaultConsume)
	if fault && !after {
		return errInjected
	}
	marker.Use, marker.InvocationID = app.DispatchUseAuthorized, in.InvocationID
	c.appendUse(in.Marker, app.DispatchUseAuthorized, in.InvocationID, "")
	if fault {
		return errInjected
	}
	return nil
}

func (m *modelClient) RefuseUnusedDispatch(ctx context.Context, in app.DispatchRefusal) (app.NeverAuthorizedProofRef, error) {
	m.db.mu.Lock()
	defer m.db.mu.Unlock()
	if m.role != "drainer" {
		return app.NeverAuthorizedProofRef{}, app.ErrGateAuthority
	}
	c, err := m.db.cluster(ctx, in.Marker.Gate)
	if err != nil {
		return app.NeverAuthorizedProofRef{}, err
	}
	if err := c.history(); err != nil {
		return app.NeverAuthorizedProofRef{}, err
	}
	marker := c.marker(in.Marker)
	if marker != nil && marker.Use == app.DispatchRefused {
		return marker.Proof, nil
	}
	if marker == nil || marker.Use != app.DispatchUnused ||
		c.records.Gate.UseLedgerVersion == math.MaxInt64 {
		return app.NeverAuthorizedProofRef{}, app.ErrGateConflict
	}
	invalidated := c.records.Gate.Stage != app.GateOpen || c.records.Gate.Generation != marker.Receipt.Generation ||
		c.superseded(marker.Command.Key)
	if !invalidated {
		return app.NeverAuthorizedProofRef{}, app.ErrGateConflict
	}
	proof := app.NeverAuthorizedProofRef{Marker: in.Marker, ProofRef: in.Marker.MarkerID + "/never-authorized",
		UseLedgerVersion: c.records.Gate.UseLedgerVersion + 1}
	marker.Use, marker.Proof = app.DispatchRefused, proof
	c.appendUse(in.Marker, app.DispatchRefused, "", proof.ProofRef)
	return proof, nil
}

func (m *modelClient) CloseForChange(ctx context.Context, in app.GateCloseRequest) (app.GateChangeReceipt, error) {
	m.db.mu.Lock()
	defer m.db.mu.Unlock()
	if m.role != "coordinator" {
		return app.GateChangeReceipt{}, app.ErrGateAuthority
	}
	c, err := m.db.cluster(ctx, in.Key)
	if err != nil {
		return app.GateChangeReceipt{}, err
	}
	if err := c.history(); err != nil {
		return app.GateChangeReceipt{}, err
	}
	for i, old := range c.closes {
		if old.ChangeID == in.ChangeID {
			if old == in {
				return c.closed[i], nil
			}
			return app.GateChangeReceipt{}, app.ErrGateConflict
		}
	}
	g := &c.records.Gate
	if in.ChangeID == "" || in.ProfileP1Ref == "" || g.ProfileRef != in.ProfileP0Ref ||
		g.Generation != in.Expected || g.Stage != app.GateOpen || g.IncidentRef != "" ||
		g.Generation.Version == math.MaxInt64 {
		return app.GateChangeReceipt{}, app.ErrGateConflict
	}
	after, fault := c.takeFault(FaultClose)
	if fault && !after {
		return app.GateChangeReceipt{}, errInjected
	}
	g.Generation.Version++
	g.Stage = app.GateQuiescing
	g.Closure = app.GateClosure{ChangeID: in.ChangeID, BarrierVersion: g.Generation.Version,
		MarkerTail: g.MarkerTail, ScopeSetVersion: g.ScopeSetVersion, UseLedgerVersion: g.UseLedgerVersion}
	r := app.GateChangeReceipt{Key: in.Key, ChangeID: in.ChangeID, Generation: g.Generation, Stage: g.Stage, Closure: g.Closure}
	c.closes, c.closed = append(c.closes, in), append(c.closed, r)
	if fault {
		return app.GateChangeReceipt{}, errInjected
	}
	return r, nil
}

func (m *modelClient) AbortChange(ctx context.Context, in app.GateAbortRequest) (app.GateChangeReceipt, error) {
	m.db.mu.Lock()
	defer m.db.mu.Unlock()
	if m.role != "coordinator" {
		return app.GateChangeReceipt{}, app.ErrGateAuthority
	}
	c, err := m.db.cluster(ctx, in.Key)
	if err != nil {
		return app.GateChangeReceipt{}, err
	}
	if err := c.history(); err != nil {
		return app.GateChangeReceipt{}, err
	}
	for i, old := range c.aborts {
		if old.ChangeID == in.ChangeID {
			if old == in {
				return c.aborted[i], nil
			}
			return app.GateChangeReceipt{}, app.ErrGateConflict
		}
	}
	g := &c.records.Gate
	stage := g.Stage == app.GateQuiescing || g.Stage == app.GateDraining || g.Stage == app.GateDrained
	if !stage || c.changeStarted(in.ChangeID) || g.IncidentRef != "" || in.ChangeID == "" || g.Closure.ChangeID != in.ChangeID ||
		g.Generation != in.Expected || !slices.Contains(c.bases, abortAssumption{request: in, gate: *g, trust: c.trust}) ||
		g.Generation.Version == math.MaxInt64 || g.Generation.AdmissionEpoch == math.MaxInt64 {
		return app.GateChangeReceipt{}, app.ErrGateConflict
	}
	after, fault := c.takeFault(FaultAbort)
	if fault && !after {
		return app.GateChangeReceipt{}, errInjected
	}
	g.Generation.Version++
	g.Generation.AdmissionEpoch++
	g.Stage = app.GateOpen
	r := app.GateChangeReceipt{Key: in.Key, ChangeID: in.ChangeID, Generation: g.Generation, Stage: g.Stage, Closure: g.Closure}
	c.aborts, c.aborted = append(c.aborts, in), append(c.aborted, r)
	if fault {
		return app.GateChangeReceipt{}, errInjected
	}
	return r, nil
}

func (db *modelDB) enterChanging(ctx context.Context, key app.GateKey, expected app.GateGeneration) error {
	db.mu.Lock()
	defer db.mu.Unlock()
	c, err := db.cluster(ctx, key)
	if err != nil {
		return err
	}
	if c.records.Gate.Stage != app.GateDrained || c.records.Gate.Generation != expected {
		return app.ErrGateConflict
	}
	c.records.Gate.Stage = app.GateChanging
	c.records.Gate.Generation.Version++
	g := c.records.Gate
	c.records.ChangeStarts = append(c.records.ChangeStarts, app.GateChangeReceipt{Key: key,
		ChangeID: g.Closure.ChangeID, Generation: g.Generation, Stage: g.Stage, Closure: g.Closure})
	return nil
}

// changeStarted reads retained change history independently of the projection.
// No setup regression or stale CAS can turn a previous Changing into an abort.
func (c *modelCluster) changeStarted(changeID string) bool {
	for _, event := range c.records.ChangeStarts {
		if event.ChangeID == changeID {
			return true
		}
	}
	return false
}

func (c *modelCluster) live(key app.AttemptKey) bool {
	return slices.Contains(c.claims, modelClaim{key: key})
}

// superseded uses the current exact claim's monotonically newer epoch. An
// expired lease or missing claim alone cannot establish permanent invalidation.
func (c *modelCluster) superseded(key app.AttemptKey) bool {
	for _, claim := range c.claims {
		old := claim.key
		old.WorkerID, old.Epoch = key.WorkerID, key.Epoch
		if old == key && claim.key.Epoch > key.Epoch {
			return true
		}
	}
	return false
}

func (c *modelCluster) marker(ref app.DispatchMarkerRef) *MarkerView {
	for i := range c.records.Markers {
		if c.records.Markers[i].Receipt.Marker == ref {
			return &c.records.Markers[i]
		}
	}
	return nil
}

func (c *modelCluster) takeFault(op FaultOperation) (bool, bool) {
	after, fault := c.faults[op]
	delete(c.faults, op)
	return after, fault
}

func (c *modelCluster) appendUse(marker app.DispatchMarkerRef, state app.DispatchUseState, invocation, proof string) {
	c.records.Gate.UseLedgerVersion++
	c.records.UseJournal = append(c.records.UseJournal, UseEvent{Version: c.records.Gate.UseLedgerVersion,
		Marker: marker, State: state, InvocationID: invocation, ProofRef: proof})
}

// history reconstructs permissions from exact events and compares projections.
// A truncated or substituted journal is not evidence of an Unused marker.
func (c *modelCluster) history() error {
	if int64(len(c.records.UseJournal)) != c.records.Gate.UseLedgerVersion ||
		int64(len(c.records.Markers)) != c.records.Gate.MarkerTail {
		return app.ErrGateHistory
	}
	seen := make(map[app.DispatchMarkerRef]UseEvent)
	for i, event := range c.records.UseJournal {
		if event.Version != int64(i+1) || c.marker(event.Marker) == nil {
			return app.ErrGateHistory
		}
		previous, exists := seen[event.Marker]
		if !exists {
			if event.State != app.DispatchUnused || event.InvocationID != "" || event.ProofRef != "" {
				return app.ErrGateHistory
			}
		} else if previous.State != app.DispatchUnused ||
			!((event.State == app.DispatchUseAuthorized && event.InvocationID != "" && event.ProofRef == "") ||
				(event.State == app.DispatchRefused && event.InvocationID == "" && event.ProofRef != "")) {
			return app.ErrGateHistory
		}
		seen[event.Marker] = event
	}
	for i, marker := range c.records.Markers {
		event, exists := seen[marker.Receipt.Marker]
		if !exists || marker.Receipt.Number != int64(i+1) || event.State != marker.Use ||
			event.InvocationID != marker.InvocationID || event.ProofRef != marker.Proof.ProofRef ||
			(marker.Use == app.DispatchRefused && (marker.Proof.Marker != event.Marker || marker.Proof.UseLedgerVersion != event.Version)) {
			return app.ErrGateHistory
		}
	}
	return nil
}

func TestReferenceModel(t *testing.T) { Run(t, modelFactory) }

// TestModelRoles checks only synthetic client separation. Real PostgreSQL grants
// and principal/scope authorization remain outside this in-memory test.
func TestModelRoles(t *testing.T) {
	s := testSeed("physical-A")
	f := modelFactory(t, []Seed{s})
	executor := f.Dispatch.(*modelClient)
	before := records(t, f, s.Gate.Key)
	if r, err := executor.CloseForChange(context.Background(), closeRequest(s.Gate)); !errors.Is(err, app.ErrGateAuthority) || r != (app.GateChangeReceipt{}) {
		t.Fatal("executor crossed coordinator role")
	}
	drainer := f.Drainer.(*modelClient)
	if r, err := drainer.CommitDispatch(context.Background(), s.Work[0]); !errors.Is(err, app.ErrGateAuthority) || r != (app.DispatchReceipt{}) {
		t.Fatal("drainer crossed executor role")
	}
	if !reflect.DeepEqual(before, records(t, f, s.Gate.Key)) {
		t.Fatal("role refusal mutated records")
	}
}
