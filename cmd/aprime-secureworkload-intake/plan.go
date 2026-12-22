package main

import (
	"context"
	"encoding/json"
	"io"
	"time"

	"pipeline-tool/internal/aprime/adapters/releasestore"
	app "pipeline-tool/internal/aprime/application/releaseadmission"
)

// planProfile is provisioned outside Git for a separate process. The planner
// has no Kubernetes client, intake credential or caller-supplied inventory.
type planProfile struct {
	Version                    string
	Database                   peer
	DatabaseName, DatabaseUser string
	Request                    app.PlanRequest
}

// plan waits for a committed CR admission for up to five minutes. Reject
// profile and database errors without printing credentials or a partial result.
func plan(ctx context.Context, path string, out io.Writer) error {
	var p planProfile
	if read(path, 32<<10, &p) != nil || p.Version != "aprime-secureworkload-planner/v1" {
		return errProfile
	}
	db, identity, err := p.Database.open(time.Now())
	if err != nil {
		return err
	}
	planner, err := releasestore.NewWorkloadPlanner(releasestore.Options{
		Address: db.Addr().String(), Port: db.Port(), Database: p.DatabaseName,
		User: p.DatabaseUser, TLS: identity, Purpose: "workload-planner",
	})
	if err != nil {
		return err
	}
	ctx, cancel := context.WithTimeout(ctx, 5*time.Minute)
	defer cancel()
	return awaitPlan(ctx, planner, p.Request, out)
}

// Only a read with no admission can be polled. Reconcile an uncertain write
// by starting a new process with the same independently retained registration.
func awaitPlan(ctx context.Context, planner app.WorkloadPlanner, req app.PlanRequest, out io.Writer) error {
	for {
		result, err := app.PreparePlan(ctx, planner, req)
		if err != nil {
			return err
		}
		if !result.Pending {
			return json.NewEncoder(out).Encode(result)
		}
		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(2 * time.Second):
		}
	}
}
