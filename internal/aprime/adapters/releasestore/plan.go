package releasestore

import (
	"context"

	"github.com/jackc/pgx/v5"
	app "pipeline-tool/internal/aprime/application/releaseadmission"
)

// WorkloadPlanner exposes only the CR-bound preparation gateway. A dedicated
// LOGIN and the database grants enforce its scope across process restarts.
type WorkloadPlanner struct{ config *pgx.ConnConfig }

// NewWorkloadPlanner captures the operator's mTLS profile without connecting.
// Reject credentials configured for intake or any other purpose.
func NewWorkloadPlanner(o Options) (*WorkloadPlanner, error) {
	if o.Purpose != "workload-planner" {
		return nil, ErrStore
	}
	cfg, err := configuration(o)
	if err != nil {
		return nil, err
	}
	cfg.RuntimeParams["synchronous_commit"] = "on"
	return &WorkloadPlanner{config: cfg}, nil
}

// PrepareWorkload submits exactly one pinned release and plan ID to migration
// 041. A connection or commit failure returns no receipt or pending signal.
func (p *WorkloadPlanner) PrepareWorkload(ctx context.Context, req app.PlanRequest) (app.PlanResult, error) {
	var result app.PlanResult
	err := callPrimary(ctx, p.config, &result, "aprime-secureworkload-planner/v1",
		"SELECT pipeline_api.prepare_secureworkload_plan($1::uuid,$2::uuid,$3::uuid,$4::bigint,$5::uuid,$6::text,$7::uuid)",
		req.StoreID, req.ScopeID, req.IntentID, req.Revision, req.AuthorizationID, req.ReleaseEnvelopeDigest, req.PlanID)
	if err != nil {
		return app.PlanResult{}, err
	}
	return result, nil
}
