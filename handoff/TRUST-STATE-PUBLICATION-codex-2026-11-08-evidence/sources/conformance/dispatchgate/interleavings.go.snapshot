package dispatchgate

import (
	"context"
	"fmt"
	"testing"

	app "pipeline-tool/internal/aprime/application"
)

// runUseAndAbortRaces adds concrete concurrent and adversarial traces. It is a
// finite litmus suite, not an exhaustive state-space or TLA+ model checker.
func runUseAndAbortRaces(t *testing.T, factory Factory) {
	t.Run("DG08-exact-use-bindings", func(t *testing.T) {
		for _, field := range []string{"generation", "admission", "worker", "claim", "operation", "effect", "plan", "scope", "marker", "invocation"} {
			t.Run(field, func(t *testing.T) {
				f, s := open(t, factory)
				m := commit(t, f, s.Work[0])
				bad := use(s.Work[0], m)
				switch field {
				case "generation":
					bad.Generation.Version++
				case "admission":
					bad.Generation.AdmissionEpoch++
				case "worker":
					bad.Key.WorkerID = "foreign"
				case "claim":
					bad.Key.Epoch++
				case "operation":
					bad.Key.Identity.OperationID = "foreign"
				case "effect":
					bad.Key.Identity.EffectID = "foreign"
				case "plan":
					bad.Key.Identity.PlanID = "foreign"
				case "scope":
					bad.Key.Scope = s.Work[1].Key.Scope
				case "marker":
					bad.Marker.MarkerID = "missing-marker"
				case "invocation":
					bad.InvocationID = ""
				}
				rejectUse(t, f, bad, "consume accepted foreign/stale binding")
				must(t, f.Dispatch.ConsumeDispatchUse(context.Background(), use(s.Work[0], m)))
			})
		}
	})
	t.Run("DG26-consume-close-concurrent", func(t *testing.T) {
		f, s := open(t, factory)
		m := commit(t, f, s.Work[0])
		g := load(t, f, s.Gate.Key)
		var consumeErr, closeErr error
		parallel(func() { consumeErr = f.Dispatch.ConsumeDispatchUse(context.Background(), use(s.Work[0], m)) },
			func() { _, closeErr = f.Changes.CloseForChange(context.Background(), closeRequest(g)) })
		must(t, closeErr)
		if consumeErr == nil {
			rejectRefusal(t, f, m.Marker, "close revoked already consumed permission")
		} else {
			refuse(t, f, m.Marker)
		}
	})
	t.Run("DG28-consume-failover-concurrent", func(t *testing.T) {
		for _, worker := range []string{"replacement", "worker-1"} {
			t.Run(worker, func(t *testing.T) {
				f, s := open(t, factory)
				m := commit(t, f, s.Work[0])
				var consumeErr, replaceErr error
				parallel(func() { consumeErr = f.Dispatch.ConsumeDispatchUse(context.Background(), use(s.Work[0], m)) },
					func() {
						replaceErr = f.ReplaceClaim(context.Background(), s.Work[0].Key, worker, s.Work[0].Key.Epoch+1)
					})
				must(t, replaceErr)
				if consumeErr == nil {
					rejectRefusal(t, f, m.Marker, "failover revoked already consumed permission")
				} else {
					refuse(t, f, m.Marker)
				}
			})
		}
	})
	t.Run("DG27-abort-changing-concurrent", func(t *testing.T) {
		f, s := open(t, factory)
		closeGate(t, f, s.Gate)
		must(t, f.AssumeStage(context.Background(), s.Gate.Key, app.GateDrained))
		in, err := f.AssumeAbortBasis(context.Background(), s.Gate.Key)
		must(t, err)
		var abortErr, changeErr error
		parallel(func() { _, abortErr = f.Changes.AbortChange(context.Background(), in) },
			func() { changeErr = f.EnterChanging(context.Background(), s.Gate.Key, in.Expected) })
		if (abortErr == nil) == (changeErr == nil) {
			t.Fatal("abort/Changing arbitration admitted both or neither")
		}
		g := load(t, f, s.Gate.Key)
		if (abortErr == nil && g.Stage != app.GateOpen) || (changeErr == nil && g.Stage != app.GateChanging) {
			t.Fatal("abort/Changing outcome inconsistent with gate")
		}
	})
	t.Run("DG26-substituted-journal", func(t *testing.T) {
		f, s := open(t, factory)
		m := commit(t, f, s.Work[0])
		must(t, f.Dispatch.ConsumeDispatchUse(context.Background(), use(s.Work[0], m)))
		original := records(t, f, s.Gate.Key)
		bad := append([]UseEvent(nil), original.UseJournal...)
		bad[1].InvocationID = "substituted-same-length-history"
		must(t, f.SetUseJournal(context.Background(), s.Gate.Key, bad))
		g, err := f.Reader.LoadGate(context.Background(), s.Gate.Key)
		if err == nil || g != (app.GateSnapshot{}) {
			t.Fatal("same-length substituted history escaped validation")
		}
		rejectUse(t, f, use(s.Work[0], m), "substituted history granted permission")
		must(t, f.SetUseJournal(context.Background(), s.Gate.Key, original.UseJournal))
		unchanged(t, f, original, "restored history altered projection")
		load(t, f, s.Gate.Key)
	})
	t.Run("DG16-old-receipt-does-not-open-next-change", func(t *testing.T) {
		f, s := open(t, factory)
		oldClose := closeGate(t, f, s.Gate)
		in, err := f.AssumeAbortBasis(context.Background(), s.Gate.Key)
		must(t, err)
		oldAbort, err := f.Changes.AbortChange(context.Background(), in)
		must(t, err)
		next := closeRequest(load(t, f, s.Gate.Key))
		next.ChangeID = "change-2"
		_, err = f.Changes.CloseForChange(context.Background(), next)
		must(t, err)
		before := records(t, f, s.Gate.Key)
		replay, err := f.Changes.AbortChange(context.Background(), in)
		if err != nil || replay != oldAbort {
			t.Fatal("historical abort replay failed")
		}
		replay, err = f.Changes.CloseForChange(context.Background(), closeRequest(s.Gate))
		if err != nil || replay != oldClose {
			t.Fatal("historical close replay failed")
		}
		unchanged(t, f, before, "historical receipt reopened next change")
	})
	t.Run("detached-reads", func(t *testing.T) {
		f, s := open(t, factory)
		commit(t, f, s.Work[0])
		original := records(t, f, s.Gate.Key)
		view := records(t, f, s.Gate.Key)
		// The oracle must own its baseline even if Inspect itself aliases data.
		original.Markers = append([]MarkerView(nil), original.Markers...)
		original.UseJournal = append([]UseEvent(nil), original.UseJournal...)
		g := load(t, f, s.Gate.Key)
		view.Markers[0].Command.CommandRef = "mutated-read"
		view.UseJournal[0].State = app.DispatchUseAuthorized
		g.Stage = app.GateClosed
		unchanged(t, f, original, "detached read edited authoritative records")
	})
	t.Run("canceled-call-no-write", func(t *testing.T) {
		for _, op := range []FaultOperation{FaultMarker, FaultConsume, FaultClose, FaultAbort} {
			t.Run(fmt.Sprint(op), func(t *testing.T) {
				f, s := open(t, factory)
				m := commit(t, f, s.Work[0])
				ctx, cancel := context.WithCancel(context.Background())
				cancel()
				before := records(t, f, s.Gate.Key)
				var err error
				switch op {
				case FaultMarker:
					_, err = f.Dispatch.CommitDispatch(ctx, s.Work[1])
				case FaultConsume:
					err = f.Dispatch.ConsumeDispatchUse(ctx, use(s.Work[0], m))
				case FaultClose:
					_, err = f.Changes.CloseForChange(ctx, closeRequest(s.Gate))
				case FaultAbort:
					_, err = f.Changes.AbortChange(ctx, app.GateAbortRequest{Key: s.Gate.Key})
				}
				if err == nil {
					t.Fatal("canceled call reported confirmed success")
				}
				unchanged(t, f, before, "canceled call wrote")
			})
		}
	})
}
