package releaseadmission

import (
	"context"
	"errors"
	"strings"
	"testing"
)

// planStub simulates one database response. Calls count attempted writes even
// when a reply was lost after commit.
type planStub struct {
	result PlanResult
	err    error
	calls  int
}

func (s *planStub) PrepareWorkload(context.Context, PlanRequest) (PlanResult, error) {
	s.calls++
	return s.result, s.err
}

// TestPlanBinding rejects an ambiguous acknowledgement and any crossed
// receipt. Only explicit pending can trigger a later poll.
func TestPlanBinding(t *testing.T) {
	id := "00000000-0000-4000-8000-000000000001"
	req := PlanRequest{StoreID: id, ScopeID: id, IntentID: id, Revision: 1, AuthorizationID: id, PlanID: id, ReleaseEnvelopeDigest: "sha256:" + strings.Repeat("a", 64)}
	good := PlanResult{Request: req, OperationID: id, UID: "cr", Generation: 1}
	for _, fault := range []string{"ok", "pending", "unknown", "crossed", "mixed", "empty", "uid", "generation", "operation", "digest", "revision", "uuid", "cancel"} {
		t.Run(fault, func(t *testing.T) {
			ctx, cancel := context.WithCancel(t.Context())
			defer cancel()
			input := req
			s := &planStub{result: good}
			calls := 1
			switch fault {
			case "pending":
				s.result = PlanResult{Pending: true}
			case "unknown":
				s.err = errors.New("commit unknown")
			case "crossed":
				s.result.Request.Revision++
			case "mixed":
				s.result.Pending = true
			case "empty":
				s.result = PlanResult{}
			case "uid":
				s.result.UID = " "
			case "generation":
				s.result.Generation = 0
			case "operation":
				s.result.OperationID = "invalid"
			case "digest":
				input.ReleaseEnvelopeDigest = ""
				calls = 0
			case "revision":
				input.Revision = 0
				calls = 0
			case "uuid":
				input.PlanID = ""
				calls = 0
			case "cancel":
				cancel()
				calls = 0
			}
			got, err := PreparePlan(ctx, s, input)
			if s.calls != calls {
				t.Fatalf("called store %d times, want %d", s.calls, calls)
			}
			if fault == "ok" || fault == "pending" {
				if got != s.result || err != nil {
					t.Fatal("lost valid response")
				}
			} else if err == nil || got != (PlanResult{}) {
				t.Fatal("accepted invalid or uncertain response")
			}
		})
	}
}
