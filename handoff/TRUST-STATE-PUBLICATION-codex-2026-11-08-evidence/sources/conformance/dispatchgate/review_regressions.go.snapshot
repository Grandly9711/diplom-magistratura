package dispatchgate

import (
	"context"
	"testing"

	app "pipeline-tool/internal/aprime/application"
)

// runReviewRegressions makes GR-01/02's availability/history contracts explicit.
// It calls runtime ports independently of the privileged fixture projections.
func runReviewRegressions(t *testing.T, factory Factory) {
	t.Run("GR01-unrelated-scope-does-not-block-refusal", func(t *testing.T) {
		f, s := open(t, factory)
		m := commit(t, f, s.Work[0])
		must(t, f.ReplaceClaim(context.Background(), s.Work[0].Key, "replacement", s.Work[0].Key.Epoch+1))
		request := app.DispatchRefusal{Marker: m.Marker}
		commit(t, f, s.Work[1]) // An unrelated scope changes the cluster ledger.
		before := records(t, f, s.Gate.Key)
		proof, err := f.Drainer.RefuseUnusedDispatch(context.Background(), request)
		if err != nil || proof.Marker != m.Marker || proof.UseLedgerVersion != before.Gate.UseLedgerVersion+1 {
			t.Fatalf("unrelated scope blocked refusal: %+v %v", proof, err)
		}
		got := records(t, f, s.Gate.Key)
		if got.Markers[1] != before.Markers[1] {
			t.Fatal("refusal changed unrelated marker")
		}
	})
	t.Run("GR02-stage-hook-never-regresses-changing", func(t *testing.T) {
		f, s := open(t, factory)
		closeGate(t, f, s.Gate)
		must(t, f.AssumeStage(context.Background(), s.Gate.Key, app.GateDrained))
		must(t, f.EnterChanging(context.Background(), s.Gate.Key, load(t, f, s.Gate.Key).Generation))
		before := records(t, f, s.Gate.Key)
		if f.AssumeStage(context.Background(), s.Gate.Key, app.GateDrained) == nil {
			t.Fatal("Changing stage regressed through setup hook")
		}
		unchanged(t, f, before, "stage regression rejection wrote")
	})
	t.Run("GR02-changing-history-survives-projection-regression", func(t *testing.T) {
		f, s := open(t, factory)
		closeGate(t, f, s.Gate)
		must(t, f.AssumeStage(context.Background(), s.Gate.Key, app.GateDrained))
		must(t, f.EnterChanging(context.Background(), s.Gate.Key, load(t, f, s.Gate.Key).Generation))
		before := records(t, f, s.Gate.Key)
		if len(before.ChangeStarts) != 1 || before.ChangeStarts[0].ChangeID != before.Gate.Closure.ChangeID {
			t.Fatal("Changing lost immutable history")
		}
		projection := before.Gate
		projection.Stage = app.GateDrained
		projection.Generation.Version++ // Even a fresh CAS cannot erase history.
		must(t, f.SetGateProjection(context.Background(), projection))
		request, err := f.AssumeAbortBasis(context.Background(), s.Gate.Key)
		must(t, err)
		rejectAbort(t, f, request, "abort ignored committed Changing history")
		got := records(t, f, s.Gate.Key)
		if len(got.ChangeStarts) != 1 || got.ChangeStarts[0] != before.ChangeStarts[0] {
			t.Fatal("projection fault erased immutable Changing history")
		}
	})
}
