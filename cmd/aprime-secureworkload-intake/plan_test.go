package main

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"testing/synctest"
	"time"

	app "pipeline-tool/internal/aprime/application/releaseadmission"
)

// scriptedPlanner models one pending read followed by a committed response
// or a lost acknowledgement. It fails if a poll changes the enrollment.
type scriptedPlanner struct {
	request app.PlanRequest
	calls   int
	lost    bool
}

func (p *scriptedPlanner) PrepareWorkload(_ context.Context, r app.PlanRequest) (app.PlanResult, error) {
	p.calls++
	if r != p.request || p.calls > 2 {
		return app.PlanResult{}, errors.New("unexpected submission")
	}
	if p.calls == 1 {
		return app.PlanResult{Pending: true}, nil
	}
	if p.lost {
		return app.PlanResult{}, errors.New("commit unknown")
	}
	return app.PlanResult{Request: r, OperationID: "00000000-0000-4000-8000-000000000004", UID: "release", Generation: 1}, nil
}

// TestPlanPolling uses a virtual clock to verify that pending reads can wait
// but an uncertain write and cancellation never produce a receipt or resend.
func TestPlanPolling(t *testing.T) {
	for _, scenario := range []string{"prepared", "lost", "cancel"} {
		t.Run(scenario, func(t *testing.T) {
			synctest.Test(t, func(t *testing.T) {
				id := "00000000-0000-4000-8000-000000000001"
				req := app.PlanRequest{StoreID: id, ScopeID: id, IntentID: id, AuthorizationID: id, PlanID: id, Revision: 1, ReleaseEnvelopeDigest: "sha256:" + strings.Repeat("b", 64)}
				p := &scriptedPlanner{request: req, lost: scenario == "lost"}
				var out bytes.Buffer
				timeout := time.Minute
				if scenario == "cancel" {
					timeout = time.Second
				}
				ctx, cancel := context.WithTimeout(t.Context(), timeout)
				defer cancel()
				err := awaitPlan(ctx, p, req, &out)
				if scenario == "prepared" {
					var got app.PlanResult
					if err != nil || p.calls != 2 || json.Unmarshal(out.Bytes(), &got) != nil || got.Request != req || got.OperationID == "" {
						t.Fatal("missing preparation after pending read")
					}
				} else if err == nil || out.Len() != 0 || (scenario == "lost" && p.calls != 2) || (scenario == "cancel" && p.calls != 1) {
					t.Fatal("unexpected receipt or retry")
				}
			})
		})
	}
}

// TestPlanRejectsIntakeProfile prevents accidental reuse of a watch process's
// connection file. No API or database connection is necessary for this check.
func TestPlanRejectsIntakeProfile(t *testing.T) {
	var out, diag bytes.Buffer
	if run(t.Context(), []string{"plan", "profile.example.json"}, &out, &diag) != 1 || out.Len() != 0 || diag.String() != "SecureWorkload plan unavailable\n" {
		t.Fatal("unexpected plan response")
	}
}
