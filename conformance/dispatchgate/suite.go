package dispatchgate

import (
	"context"
	"fmt"
	"math"
	"reflect"
	"sync"
	"testing"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/effect"
)

// Run exercises direct port calls against an isolated factory. Its scenarios
// specify atomic transitions and both sequential orderings; concurrent calls
// additionally require a linearizable result. They do not expose SQL row-lock
// timing or establish durable storage. Each oracle independently inspects records
// and checks zero receipts/no writes on known rejection. B3 is never enabled.
func Run(t *testing.T, factory Factory) {
	t.Helper()
	if factory == nil {
		t.Fatal("dispatchgate: factory required")
	}
	runUseAndAbortRaces(t, factory)
	runReviewRegressions(t, factory)
	t.Run("DG01-marker-before-close", func(t *testing.T) {
		f, s := open(t, factory)
		m := commit(t, f, s.Work[0])
		g := load(t, f, s.Gate.Key)
		r, err := f.Changes.CloseForChange(context.Background(), closeRequest(g))
		if err != nil || r.Closure.MarkerTail != m.Number || r.Closure.UseLedgerVersion != 1 ||
			r.Closure.ScopeSetVersion != g.ScopeSetVersion || r.Closure.BarrierVersion != g.Generation.Version+1 {
			t.Fatalf("close omitted committed marker/checkpoint: %+v %v", r, err)
		}
		rejectMarker(t, f, s.Work[1], "marker admitted after close")
	})
	t.Run("DG02-close-before-marker", func(t *testing.T) {
		f, s := open(t, factory)
		closeGate(t, f, s.Gate)
		for _, work := range s.Work {
			rejectMarker(t, f, work, "marker admitted after close")
		}
		if got := records(t, f, s.Gate.Key); got.Gate.Closure.MarkerTail != 0 || len(got.Markers) != 0 {
			t.Fatal("closed empty checkpoint invented marker")
		}
	})
	t.Run("DG01-close-marker-concurrent", func(t *testing.T) {
		f, s := open(t, factory)
		var m app.DispatchReceipt
		var markerErr, closeErr error
		var c app.GateChangeReceipt
		parallel(func() { m, markerErr = f.Dispatch.CommitDispatch(context.Background(), s.Work[0]) },
			func() { c, closeErr = f.Changes.CloseForChange(context.Background(), closeRequest(s.Gate)) })
		if closeErr != nil {
			t.Fatal(closeErr)
		}
		got := records(t, f, s.Gate.Key)
		if markerErr == nil {
			if c.Closure.MarkerTail != m.Number || len(got.Markers) != 1 {
				t.Fatal("concurrent close missed committed marker")
			}
		} else if m != (app.DispatchReceipt{}) || len(got.Markers) != 0 || c.Closure.MarkerTail != 0 {
			t.Fatal("concurrent marker rejection left partial state")
		}
	})
	t.Run("DG05-independent-cluster", func(t *testing.T) {
		f, s := open(t, factory)
		neighbor := testSeed("physical-B")
		before := records(t, f, neighbor.Gate.Key)
		closeGate(t, f, s.Gate)
		unchanged(t, f, before, "cluster A close affected B")
		commit(t, f, neighbor.Work[0])
	})
	t.Run("DG06-missing-gate-never-enrolls", func(t *testing.T) {
		f, s := open(t, factory)
		for _, mutate := range []func(*app.GateKey){
			func(k *app.GateKey) { k.Store.UUID = "other-store" },
			func(k *app.GateKey) { k.Store.SchemaVersion++ },
			func(k *app.GateKey) { k.Store.CanonicalizationVersion++ },
			func(k *app.GateKey) { k.Cluster = "unknown-endpoint-is-not-an-enrollment" },
		} {
			bad := s.Work[0]
			mutate(&bad.Gate)
			g, err := f.Reader.LoadGate(context.Background(), bad.Gate)
			if err == nil || g != (app.GateSnapshot{}) {
				t.Fatal("unknown gate load returned a snapshot")
			}
			m, err := f.Dispatch.CommitDispatch(context.Background(), bad)
			if err == nil || m != (app.DispatchReceipt{}) {
				t.Fatal("unknown gate was enrolled by dispatch")
			}
		}
		if len(records(t, f, s.Gate.Key).Markers) != 0 {
			t.Fatal("foreign gate request changed enrolled gate")
		}
	})
	t.Run("DG07-claim-revalidation", func(t *testing.T) {
		for _, replace := range []bool{false, true} {
			for _, point := range []string{"marker", "consume"} {
				t.Run(fmt.Sprintf("replaced=%t/%s", replace, point), func(t *testing.T) {
					f, s := open(t, factory)
					var m app.DispatchReceipt
					if point == "consume" {
						m = commit(t, f, s.Work[0])
					}
					if replace {
						must(t, f.ReplaceClaim(context.Background(), s.Work[0].Key, "replacement", s.Work[0].Key.Epoch+1))
					} else {
						must(t, f.ExpireClaim(context.Background(), s.Work[0].Key))
					}
					if point == "consume" {
						rejectUse(t, f, use(s.Work[0], m), "stale/expired claim consumed marker")
					} else {
						rejectMarker(t, f, s.Work[0], "stale/expired claim committed marker")
					}
				})
			}
		}
	})
	t.Run("DG08-exact-commit-bindings", func(t *testing.T) {
		mutations := []struct {
			name string
			edit func(*app.DispatchCommit)
		}{
			{"gate-version", func(c *app.DispatchCommit) { c.Generation.Version++ }},
			{"admission-epoch", func(c *app.DispatchCommit) { c.Generation.AdmissionEpoch++ }},
			{"operation-version", func(c *app.DispatchCommit) { c.ExpectedOperationVersion++ }},
			{"effect-version", func(c *app.DispatchCommit) { c.ExpectedEffectVersion++ }},
			{"worker", func(c *app.DispatchCommit) { c.Key.WorkerID = "other-worker" }},
			{"claim-epoch", func(c *app.DispatchCommit) { c.Key.Epoch++ }},
			{"domain", func(c *app.DispatchCommit) { c.Key.Scope.ControlDomainID = "foreign" }},
			{"placement", func(c *app.DispatchCommit) { c.Key.Scope.PlacementID = "foreign" }},
			{"coordination", func(c *app.DispatchCommit) { c.Key.Scope.CoordinationID = "foreign" }},
			{"operation", func(c *app.DispatchCommit) { c.Key.Identity.OperationID = "foreign" }},
			{"effect", func(c *app.DispatchCommit) { c.Key.Identity.EffectID = "foreign" }},
			{"plan", func(c *app.DispatchCommit) { c.Key.Identity.PlanID = "foreign" }},
			{"attempt", func(c *app.DispatchCommit) { c.AttemptID = "foreign" }},
			{"command", func(c *app.DispatchCommit) { c.CommandRef = "substitute-body" }},
			{"guard", func(c *app.DispatchCommit) { c.GuardDecisionRef = "foreign" }},
			{"reservation", func(c *app.DispatchCommit) { c.ReservationRef = "foreign" }},
			{"store-key", func(c *app.DispatchCommit) { c.Key.Store.SchemaVersion++ }},
		}
		for _, mutation := range mutations {
			t.Run(mutation.name, func(t *testing.T) {
				f, s := open(t, factory)
				bad := s.Work[0]
				mutation.edit(&bad)
				rejectMarker(t, f, bad, "changed immutable bindings admitted")
				commit(t, f, s.Work[0]) // Positive control: rejection did not poison work.
			})
		}
	})
	t.Run("DG09-closed-restart", func(t *testing.T) {
		f, s := open(t, factory)
		closeGate(t, f, s.Gate)
		before := records(t, f, s.Gate.Key)
		f = f.Reopen()
		unchanged(t, f, before, "restart reset gate/history")
		rejectMarker(t, f, s.Work[0], "restart opened closed gate")
	})
	t.Run("DG25-consume-once", func(t *testing.T) {
		f, s := open(t, factory)
		m := commit(t, f, s.Work[0])
		in := use(s.Work[0], m)
		must(t, f.Dispatch.ConsumeDispatchUse(context.Background(), in))
		for _, restart := range []bool{false, true} {
			if restart {
				f = f.Reopen()
			}
			rejectUse(t, f, in, "consume replay reissued permission")
			in.InvocationID = "another-invocation"
			rejectUse(t, f, in, "consume replay reissued permission")
		}
		got := records(t, f, s.Gate.Key)
		if len(got.UseJournal) != 2 || got.Markers[0].Use != app.DispatchUseAuthorized {
			t.Fatal("single consume did not retain exactly one use event")
		}
	})
	t.Run("DG25-concurrent-consume", func(t *testing.T) {
		f, s := open(t, factory)
		m := commit(t, f, s.Work[0])
		in := use(s.Work[0], m)
		var a, b error
		parallel(func() { a = f.Dispatch.ConsumeDispatchUse(context.Background(), in) },
			func() { b = f.Reopen().Dispatch.ConsumeDispatchUse(context.Background(), in) })
		if (a == nil) == (b == nil) || len(records(t, f, s.Gate.Key).UseJournal) != 2 {
			t.Fatal("concurrent consume did not issue exactly one permission")
		}
	})
	t.Run("DG26-close-before-consume-refuse", func(t *testing.T) {
		f, s := open(t, factory)
		m := commit(t, f, s.Work[0])
		closeGate(t, f, load(t, f, s.Gate.Key))
		rejectUse(t, f, use(s.Work[0], m), "closed gate admitted unused marker consumption")
		before := records(t, f, s.Gate.Key)
		proof := refuse(t, f, m.Marker)
		got := records(t, f, s.Gate.Key)
		if proof.Marker != m.Marker || proof.ProofRef == "" || got.Markers[0].Use != app.DispatchRefused ||
			got.Markers[0].Command != before.Markers[0].Command || got.Markers[0].Receipt != m ||
			got.Markers[0].Hold != before.Markers[0].Hold || got.Markers[0].ReservationWrites != 1 {
			t.Fatal("refusal erased marker/hold or lost typed proof")
		}
		rejectUse(t, f, use(s.Work[0], m), "refused marker consumed")
		if replay := refuse(t, f, m.Marker); replay != proof {
			t.Fatal("refusal replay changed proof")
		}
		unchanged(t, f, got, "refusal replay wrote another event")
	})
	t.Run("DG26-consume-before-close-never-refused", func(t *testing.T) {
		f, s := open(t, factory)
		m := commit(t, f, s.Work[0])
		must(t, f.Dispatch.ConsumeDispatchUse(context.Background(), use(s.Work[0], m)))
		closeGate(t, f, load(t, f, s.Gate.Key))
		rejectRefusal(t, f, m.Marker, "consumed marker became Refused")
	})
	t.Run("DG26-incomplete-use-history", func(t *testing.T) {
		for _, consumed := range []bool{false, true} {
			t.Run(fmt.Sprint("consumed=", consumed), func(t *testing.T) {
				f, s := open(t, factory)
				m := commit(t, f, s.Work[0])
				if consumed {
					must(t, f.Dispatch.ConsumeDispatchUse(context.Background(), use(s.Work[0], m)))
				}
				closeGate(t, f, load(t, f, s.Gate.Key))
				original := records(t, f, s.Gate.Key)
				must(t, f.SetUseJournal(context.Background(), s.Gate.Key, original.UseJournal[:len(original.UseJournal)-1]))
				rejectRefusal(t, f, m.Marker, "incomplete journal manufactured refusal")
				rejectUse(t, f, use(s.Work[0], m), "incomplete journal granted consume")
				g, err := f.Reader.LoadGate(context.Background(), s.Gate.Key)
				if err == nil || g != (app.GateSnapshot{}) {
					t.Fatal("corrupt history load returned snapshot")
				}
				must(t, f.SetUseJournal(context.Background(), s.Gate.Key, original.UseJournal))
				unchanged(t, f, original, "history restoration changed marker")
				load(t, f, s.Gate.Key)
				if !consumed {
					refuse(t, f, m.Marker)
				}
			})
		}
	})
	t.Run("DG27-abort-preserves-late-set", func(t *testing.T) {
		for _, stage := range []app.GateStage{app.GateQuiescing, app.GateDraining, app.GateDrained} {
			t.Run(string(stage), func(t *testing.T) {
				f, s := open(t, factory)
				m := commit(t, f, s.Work[0])
				unused := commit(t, f, s.Work[1])
				must(t, f.Dispatch.ConsumeDispatchUse(context.Background(), use(s.Work[0], m)))
				closeGate(t, f, load(t, f, s.Gate.Key))
				if stage != app.GateQuiescing {
					must(t, f.AssumeStage(context.Background(), s.Gate.Key, stage))
				}
				request, err := f.AssumeAbortBasis(context.Background(), s.Gate.Key)
				must(t, err)
				before := records(t, f, s.Gate.Key)
				r, err := f.Changes.AbortChange(context.Background(), request)
				must(t, err)
				after := records(t, f, s.Gate.Key)
				if r.Stage != app.GateOpen || after.Gate.ProfileRef != s.Gate.ProfileRef ||
					after.Gate.Generation.Version != before.Gate.Generation.Version+1 ||
					after.Gate.Generation.AdmissionEpoch != before.Gate.Generation.AdmissionEpoch+1 ||
					!reflect.DeepEqual(before.Markers, after.Markers) || !reflect.DeepEqual(before.UseJournal, after.UseJournal) ||
					after.Gate.Closure != before.Gate.Closure {
					t.Fatal("abort lost late-set/hold or failed to advance generations")
				}
				rejectUse(t, f, use(s.Work[1], unused), "abort revived old unused command")
				rejectMarker(t, f, s.Work[0], "abort refreshed old command generation")
				refuse(t, f, unused.Marker)
				replay, err := f.Reopen().Changes.AbortChange(context.Background(), request)
				if err != nil || replay != r {
					t.Fatal("exact abort replay lost historical receipt")
				}
			})
		}
	})
	t.Run("DG27-abort-binding-rejection", func(t *testing.T) {
		for _, variant := range []string{"no-proof", "wrong-change", "stale-version", "stale-epoch", "trust", "use-ledger", "incident", "changing", "validated"} {
			t.Run(variant, func(t *testing.T) {
				f, s := open(t, factory)
				m := commit(t, f, s.Work[0])
				closeGate(t, f, load(t, f, s.Gate.Key))
				request, err := f.AssumeAbortBasis(context.Background(), s.Gate.Key)
				must(t, err)
				switch variant {
				case "no-proof":
					request.VerificationRef = "caller-says-profile-unchanged"
				case "wrong-change":
					request.ChangeID = "other-change"
				case "stale-version":
					request.Expected.Version--
				case "stale-epoch":
					request.Expected.AdmissionEpoch--
				case "trust":
					must(t, f.InvalidateBasis(context.Background(), s.Gate.Key))
				case "use-ledger":
					refuse(t, f, m.Marker)
				case "incident":
					must(t, f.Suspend(context.Background(), s.Gate.Key, "observed-profile-drift"))
				case "changing":
					must(t, f.AssumeStage(context.Background(), s.Gate.Key, app.GateDrained))
					must(t, f.EnterChanging(context.Background(), s.Gate.Key, load(t, f, s.Gate.Key).Generation))
					request, err = f.AssumeAbortBasis(context.Background(), s.Gate.Key)
					must(t, err)
				case "validated":
					must(t, f.AssumeStage(context.Background(), s.Gate.Key, app.GateDrained))
					must(t, f.EnterChanging(context.Background(), s.Gate.Key, load(t, f, s.Gate.Key).Generation))
					must(t, f.AssumeStage(context.Background(), s.Gate.Key, app.GateValidated))
					request, err = f.AssumeAbortBasis(context.Background(), s.Gate.Key)
					must(t, err)
				}
				rejectAbort(t, f, request, "abort accepted invalid stage/basis")
			})
		}
	})
	t.Run("DG27-abort-versus-changing", func(t *testing.T) {
		for _, abortFirst := range []bool{false, true} {
			t.Run(fmt.Sprint("abort-first=", abortFirst), func(t *testing.T) {
				f, s := open(t, factory)
				closeGate(t, f, s.Gate)
				must(t, f.AssumeStage(context.Background(), s.Gate.Key, app.GateDrained))
				request, err := f.AssumeAbortBasis(context.Background(), s.Gate.Key)
				must(t, err)
				if abortFirst {
					_, err := f.Changes.AbortChange(context.Background(), request)
					must(t, err)
					before := records(t, f, s.Gate.Key)
					if f.EnterChanging(context.Background(), s.Gate.Key, request.Expected) == nil {
						t.Fatal("Changing admitted after abort")
					}
					unchanged(t, f, before, "Changing after abort wrote")
				} else {
					must(t, f.EnterChanging(context.Background(), s.Gate.Key, request.Expected))
					rejectAbort(t, f, request, "abort admitted after Changing")
				}
			})
		}
	})
	t.Run("DG28-superseded-claim-refusal", func(t *testing.T) {
		f, s := open(t, factory)
		m := commit(t, f, s.Work[0])
		must(t, f.ReplaceClaim(context.Background(), s.Work[0].Key, "replacement", s.Work[0].Key.Epoch+1))
		refuse(t, f, m.Marker)
		rejectUse(t, f, use(s.Work[0], m), "superseded worker consumed refused marker")
		if load(t, f, s.Gate.Key).Stage != app.GateOpen {
			t.Fatal("failover refusal needed unrelated gate close")
		}
	})
	t.Run("DG28-live-or-expired-current-claim-not-refused", func(t *testing.T) {
		for _, expired := range []bool{false, true} {
			t.Run(fmt.Sprint("expired=", expired), func(t *testing.T) {
				f, s := open(t, factory)
				m := commit(t, f, s.Work[0])
				if expired {
					must(t, f.ExpireClaim(context.Background(), s.Work[0].Key))
				}
				rejectRefusal(t, f, m.Marker, "current claim was treated as superseded")
			})
		}
	})
	t.Run("DG28-consume-before-failover", func(t *testing.T) {
		f, s := open(t, factory)
		m := commit(t, f, s.Work[0])
		must(t, f.Dispatch.ConsumeDispatchUse(context.Background(), use(s.Work[0], m)))
		must(t, f.ReplaceClaim(context.Background(), s.Work[0].Key, "replacement", s.Work[0].Key.Epoch+1))
		rejectRefusal(t, f, m.Marker, "failover converted consumed marker into refusal")
	})
	t.Run("DG16-close-replay", func(t *testing.T) {
		f, s := open(t, factory)
		request := closeRequest(s.Gate)
		r, err := f.Changes.CloseForChange(context.Background(), request)
		must(t, err)
		before := records(t, f, s.Gate.Key)
		replay, err := f.Reopen().Changes.CloseForChange(context.Background(), request)
		if err != nil || replay != r {
			t.Fatal("exact close replay changed historical receipt")
		}
		for _, id := range []string{request.ChangeID, "another-change"} {
			bad := request
			bad.ChangeID, bad.ProfileP1Ref = id, "other-P1"
			if r, err := f.Changes.CloseForChange(context.Background(), bad); err == nil || r != (app.GateChangeReceipt{}) {
				t.Fatal("close replay accepted mismatched/competing payload")
			}
		}
		unchanged(t, f, before, "close replay changed records")
	})
	t.Run("DG09-10-25-ambiguous-commit", func(t *testing.T) {
		for _, op := range []FaultOperation{FaultMarker, FaultConsume, FaultClose, FaultAbort} {
			for _, after := range []bool{false, true} {
				t.Run(fmt.Sprintf("%s/committed=%t", op, after), func(t *testing.T) {
					f, s := open(t, factory)
					var m app.DispatchReceipt
					if op == FaultConsume {
						m = commit(t, f, s.Work[0])
					}
					var abort app.GateAbortRequest
					if op == FaultAbort {
						closeGate(t, f, s.Gate)
						var err error
						abort, err = f.AssumeAbortBasis(context.Background(), s.Gate.Key)
						must(t, err)
					}
					before := records(t, f, s.Gate.Key)
					neighbor := records(t, f, testSeed("physical-B").Gate.Key)
					must(t, f.InjectFault(op, after))
					var err error
					switch op {
					case FaultMarker:
						var r app.DispatchReceipt
						r, err = f.Dispatch.CommitDispatch(context.Background(), s.Work[0])
						if r != (app.DispatchReceipt{}) {
							t.Fatal("ambiguous marker returned a receipt")
						}
					case FaultConsume:
						err = f.Dispatch.ConsumeDispatchUse(context.Background(), use(s.Work[0], m))
					case FaultClose:
						var r app.GateChangeReceipt
						r, err = f.Changes.CloseForChange(context.Background(), closeRequest(s.Gate))
						if r != (app.GateChangeReceipt{}) {
							t.Fatal("ambiguous close returned a receipt")
						}
					case FaultAbort:
						var r app.GateChangeReceipt
						r, err = f.Changes.AbortChange(context.Background(), abort)
						if r != (app.GateChangeReceipt{}) {
							t.Fatal("ambiguous abort returned a receipt")
						}
					}
					if err == nil {
						t.Fatal("ambiguous commit reported success")
					}
					f = f.Reopen()
					got := records(t, f, s.Gate.Key)
					if !after {
						unchanged(t, f, before, "precommit fault changed state")
					} else {
						switch op {
						case FaultMarker:
							if len(got.Markers) != 1 || len(got.UseJournal) != 1 || !got.Markers[0].Hold || got.Markers[0].ReservationWrites != 1 {
								t.Fatal("marker fault left partial commit")
							}
							rejectMarker(t, f, s.Work[0], "ambiguous marker was duplicated")
						case FaultConsume:
							if got.Markers[0].Use != app.DispatchUseAuthorized || len(got.UseJournal) != 2 {
								t.Fatal("lost consume response erased consumption")
							}
							rejectUse(t, f, use(s.Work[0], m), "lost consume response reissued permission")
						case FaultClose:
							if got.Gate.Stage != app.GateQuiescing || got.Gate.Closure.ChangeID != "change-1" {
								t.Fatal("lost close response reset closure")
							}
						case FaultAbort:
							if got.Gate.Stage != app.GateOpen || got.Gate.Generation.AdmissionEpoch != before.Gate.Generation.AdmissionEpoch+1 {
								t.Fatal("lost abort response reset generations")
							}
						}
					}
					unchanged(t, f, neighbor, "fault affected neighboring cluster")
				})
			}
		}
	})
	t.Run("version-exhaustion", func(t *testing.T) {
		for _, field := range []string{"gate", "tail", "ledger", "admission"} {
			t.Run(field, func(t *testing.T) {
				s := testSeed("physical-A")
				switch field {
				case "gate":
					s.Gate.Generation.Version = math.MaxInt64
				case "tail":
					s.Gate.MarkerTail = math.MaxInt64
				case "ledger":
					s.Gate.UseLedgerVersion = math.MaxInt64
				case "admission":
					s.Gate.Generation.AdmissionEpoch = math.MaxInt64
				}
				for i := range s.Work {
					s.Work[i].Generation = s.Gate.Generation
				}
				f := factory(t, []Seed{s})
				before := records(t, f, s.Gate.Key)
				if field == "admission" {
					closeGate(t, f, s.Gate)
					request, err := f.AssumeAbortBasis(context.Background(), s.Gate.Key)
					must(t, err)
					rejectAbort(t, f, request, "admission epoch wrapped")
				} else if field == "gate" {
					r, err := f.Changes.CloseForChange(context.Background(), closeRequest(s.Gate))
					if err == nil || r != (app.GateChangeReceipt{}) {
						t.Fatal("gate version wrapped")
					}
					unchanged(t, f, before, "version failure wrote")
				} else {
					// Deliberately inconsistent high counters also fail history;
					// these cases do not isolate overflow from corruption gates.
					rejectMarker(t, f, s.Work[0], "counter wrapped")
				}
			})
		}
	})
}

func testSeed(cluster string) Seed {
	key := app.GateKey{Store: app.StoreIdentity{UUID: "pinned-store", SchemaVersion: 1, CanonicalizationVersion: 1},
		Cluster: app.PhysicalClusterID(cluster)}
	g := app.GateSnapshot{Key: key, Generation: app.GateGeneration{Version: 11, AdmissionEpoch: 3},
		Stage: app.GateOpen, ProfileRef: "qualified-P0", ScopeSetVersion: 2}
	s := Seed{Gate: g}
	for i := 1; i <= 2; i++ {
		id := fmt.Sprintf("%s-scope-%d", cluster, i)
		s.Work = append(s.Work, app.DispatchCommit{Gate: key, Generation: g.Generation,
			Key: app.AttemptKey{Store: key.Store, Scope: app.Scope{ControlDomainID: id, PlacementID: id, CoordinationID: id},
				WorkerID: "worker-1", Epoch: 7, Identity: effect.Identity{OperationID: id + "/op", EffectID: id + "/effect", PlanID: id + "/plan"}},
			AttemptID: id + "/attempt", ExpectedOperationVersion: 5, ExpectedEffectVersion: 8,
			CommandRef: id + "/command", GuardDecisionRef: id + "/guard", ReservationRef: id + "/reservation"})
	}
	return s
}

func open(t *testing.T, factory Factory) (Fixture, Seed) {
	t.Helper()
	s := testSeed("physical-A")
	f := factory(t, []Seed{s, testSeed("physical-B")})
	if f.Reader == nil || f.Dispatch == nil || f.Drainer == nil || f.Changes == nil ||
		f.Inspect == nil || f.Reopen == nil || f.ReplaceClaim == nil || f.ExpireClaim == nil ||
		f.SetUseJournal == nil || f.InjectFault == nil || f.AssumeAbortBasis == nil || f.InvalidateBasis == nil ||
		f.AssumeStage == nil || f.EnterChanging == nil || f.SetGateProjection == nil || f.Suspend == nil {
		t.Fatal("dispatchgate: all fixture ports/hooks required")
	}
	return f, s
}

func records(t *testing.T, f Fixture, key app.GateKey) Records {
	t.Helper()
	r, err := f.Inspect(context.Background(), key)
	must(t, err)
	return r
}

func load(t *testing.T, f Fixture, key app.GateKey) app.GateSnapshot {
	t.Helper()
	g, err := f.Reader.LoadGate(context.Background(), key)
	must(t, err)
	return g
}

func commit(t *testing.T, f Fixture, in app.DispatchCommit) app.DispatchReceipt {
	t.Helper()
	r, err := f.Dispatch.CommitDispatch(context.Background(), in)
	must(t, err)
	got := records(t, f, in.Gate)
	if r.Marker.Gate != in.Gate || r.Marker.MarkerID == "" || r.Generation != in.Generation ||
		r.Number <= 0 || got.Gate.MarkerTail != r.Number || len(got.Markers) == 0 ||
		got.Markers[len(got.Markers)-1].Command != in || got.Markers[len(got.Markers)-1].Receipt != r {
		t.Fatal("marker commit lost exact immutable request")
	}
	return r
}

func closeRequest(g app.GateSnapshot) app.GateCloseRequest {
	return app.GateCloseRequest{Key: g.Key, Expected: g.Generation, ChangeID: "change-1", ProfileP0Ref: g.ProfileRef, ProfileP1Ref: "pending-P1"}
}

func closeGate(t *testing.T, f Fixture, g app.GateSnapshot) app.GateChangeReceipt {
	t.Helper()
	r, err := f.Changes.CloseForChange(context.Background(), closeRequest(g))
	must(t, err)
	if r.Stage != app.GateQuiescing || r.Key != g.Key || r.Generation.Version != g.Generation.Version+1 {
		t.Fatal("close returned wrong scope/stage/generation")
	}
	return r
}

func use(work app.DispatchCommit, m app.DispatchReceipt) app.DispatchUseRequest {
	return app.DispatchUseRequest{Marker: m.Marker, Generation: m.Generation, Key: work.Key, InvocationID: "invocation-1"}
}

func unchanged(t *testing.T, f Fixture, before Records, diagnostic string) {
	t.Helper()
	if got := records(t, f, before.Gate.Key); !reflect.DeepEqual(before, got) {
		t.Fatal(diagnostic)
	}
}

func rejectMarker(t *testing.T, f Fixture, in app.DispatchCommit, diagnostic string) {
	t.Helper()
	before := records(t, f, in.Gate)
	r, err := f.Dispatch.CommitDispatch(context.Background(), in)
	if err == nil || r != (app.DispatchReceipt{}) {
		t.Fatal(diagnostic)
	}
	unchanged(t, f, before, "rejected marker wrote partial state")
}

func rejectUse(t *testing.T, f Fixture, in app.DispatchUseRequest, diagnostic string) {
	t.Helper()
	before := records(t, f, in.Marker.Gate)
	if err := f.Dispatch.ConsumeDispatchUse(context.Background(), in); err == nil {
		t.Fatal(diagnostic)
	}
	unchanged(t, f, before, "rejected consume wrote partial state")
}

func refuse(t *testing.T, f Fixture, marker app.DispatchMarkerRef) app.NeverAuthorizedProofRef {
	t.Helper()
	p, err := f.Drainer.RefuseUnusedDispatch(context.Background(), app.DispatchRefusal{
		Marker: marker})
	if err != nil || p.Marker != marker || p.ProofRef == "" {
		t.Fatalf("unused marker could not be permanently refused: %+v %v", p, err)
	}
	return p
}

func rejectRefusal(t *testing.T, f Fixture, marker app.DispatchMarkerRef, diagnostic string) {
	t.Helper()
	before := records(t, f, marker.Gate)
	p, err := f.Drainer.RefuseUnusedDispatch(context.Background(), app.DispatchRefusal{
		Marker: marker})
	if err == nil || p != (app.NeverAuthorizedProofRef{}) {
		t.Fatal(diagnostic)
	}
	unchanged(t, f, before, "rejected refusal wrote partial state")
}

func rejectAbort(t *testing.T, f Fixture, in app.GateAbortRequest, diagnostic string) {
	t.Helper()
	before := records(t, f, in.Key)
	r, err := f.Changes.AbortChange(context.Background(), in)
	if err == nil || r != (app.GateChangeReceipt{}) {
		t.Fatal(diagnostic)
	}
	unchanged(t, f, before, "rejected abort wrote partial state")
}

func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func parallel(a, b func()) {
	var wg sync.WaitGroup
	wg.Add(2)
	start := make(chan struct{})
	for _, call := range []func(){a, b} {
		go func() { defer wg.Done(); <-start; call() }()
	}
	close(start)
	wg.Wait()
}
