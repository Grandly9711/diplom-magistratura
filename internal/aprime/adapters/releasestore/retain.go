package releasestore

import (
	"context"
	"encoding/json"

	"github.com/jackc/pgx/v5"
	"pipeline-tool/internal/aprime/application/workloadretain"
)

// Retainer uses the enrolled SQL identity on bounded connections to the primary.
// The finalizer reads the phase version before GET and submits it with the later
// observation. Only the database decides whether to proceed or retry.
type Retainer struct{ config *pgx.ConnConfig }

const retainDecisionApp = "aprime-secureworkload-retain/v1"

// NewRetainer captures an explicit mTLS connection profile without contacting
// the store. This credential cannot be used through the admission Store.
func NewRetainer(o Options) (*Retainer, error) {
	if o.Purpose != "retain" {
		return nil, ErrStore
	}
	config, err := configuration(o)
	if err != nil {
		return nil, err
	}
	config.RuntimeParams["synchronous_commit"] = "on"
	return &Retainer{config: config}, nil
}

// Retain closes admission, or reads its existing immutable closure, for this
// enrollment only. Consume the complete autocommit response before returning.
func (r *Retainer) Retain(ctx context.Context, binding workloadretain.Registration, seen workloadretain.Deletion) (workloadretain.Receipt, error) {
	var receipt workloadretain.Receipt
	raw, err := json.Marshal(seen)
	if err != nil {
		return receipt, ErrStore
	}
	if callPrimary(ctx, r.config, &receipt, retainDecisionApp, "SELECT pipeline_api.retain_secureworkload($1::uuid,$2::uuid,$3::jsonb)", binding.StoreID, binding.PlanID, string(raw)) != nil ||
		receipt.PlanID != binding.PlanID || receipt.OperationID == "" || receipt.RequestedAt.IsZero() {
		return workloadretain.Receipt{}, ErrStore
	}
	return receipt, nil
}

// ReadLifecycleVersion reads the version for the enrolled target under the v2
// privilege. Its connection is labelled separately in the decision timing logs.
func (r *Retainer) ReadLifecycleVersion(ctx context.Context, b workloadretain.Registration) (int64, error) {
	target, err := json.Marshal(b.Target)
	if err != nil {
		return 0, ErrStore
	}
	var version int64
	if callPrimary(ctx, r.config, &version, "aprime-secureworkload-retain/version",
		"SELECT to_jsonb(pipeline_api.read_secureworkload_lifecycle_version($1::uuid,$2::uuid,$3::text,$4::jsonb))",
		b.StoreID, b.PlanID, b.APIGroup, string(target)) != nil || version < 1 {
		return 0, ErrStore
	}
	return version, nil
}

// FinalizeLifecycle submits the API read with its version under the v2 privilege.
// An uncertain commit returns an error. The controller starts another read cycle.
func (r *Retainer) FinalizeLifecycle(ctx context.Context, b workloadretain.Registration, seen workloadretain.Observation) (workloadretain.Decision, error) {
	var d workloadretain.Decision
	target, err := json.Marshal(b.Target)
	if err != nil {
		return d, ErrStore
	}
	raw, err := json.Marshal(seen)
	if err != nil || callPrimary(ctx, r.config, &d, retainDecisionApp, "SELECT pipeline_api.manage_secureworkload_finalizer($1::uuid,$2::uuid,$3::text,$4::jsonb,$5::jsonb)",
		b.StoreID, b.PlanID, b.APIGroup, string(target), string(raw)) != nil || d.PlanID != b.PlanID || d.OperationID == "" {
		return workloadretain.Decision{}, ErrStore
	}
	return d, nil
}
