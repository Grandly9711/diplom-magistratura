package releaseadmission

import (
	"context"
	"regexp"
)

// PlanRequest is the planner's independently provisioned enrollment for one
// release. Its stable plan ID must survive process restarts and lost replies.
type PlanRequest struct {
	StoreID, ScopeID                  string
	IntentID, AuthorizationID, PlanID string
	ReleaseEnvelopeDigest             string
	Revision                          int64
}

// PlanResult identifies the prepared operation and the CR observed at admission.
// Pending is an exclusive, read-only result. Neither state authorizes dispatch.
type PlanResult struct {
	Pending          bool
	Request          PlanRequest
	OperationID, UID string
	Generation       int64
}

// WorkloadPlanner is a single primary-store call under a scoped planner LOGIN.
// On an uncertain transaction it must return an error without resending.
type WorkloadPlanner interface {
	PrepareWorkload(context.Context, PlanRequest) (PlanResult, error)
}

var planUUID = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var planDigest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// PreparePlan checks the local enrollment before calling the gateway once.
// Reject incomplete or unrelated receipts even when the call succeeded.
func PreparePlan(ctx context.Context, store WorkloadPlanner, req PlanRequest) (PlanResult, error) {
	if ctx.Err() != nil || store == nil || req.Revision < 1 || !planDigest.MatchString(req.ReleaseEnvelopeDigest) {
		return PlanResult{}, ErrContext
	}
	for _, id := range []string{req.StoreID, req.ScopeID, req.IntentID, req.AuthorizationID, req.PlanID} {
		if !planUUID.MatchString(id) {
			return PlanResult{}, ErrContext
		}
	}
	result, err := store.PrepareWorkload(ctx, req)
	if err != nil {
		return PlanResult{}, err
	}
	if result == (PlanResult{Pending: true}) {
		return result, nil
	}
	if result.Pending || result.Request != req || !planUUID.MatchString(result.OperationID) || !validWorkloadUID(result.UID) || result.Generation < 1 {
		return PlanResult{}, ErrContext
	}
	return result, nil
}
