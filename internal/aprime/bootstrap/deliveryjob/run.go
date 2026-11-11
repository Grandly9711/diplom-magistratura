// Package deliveryjob composes the consumer's bounded v2 delivery worker with
// its independent, incarnation-scoped administrative history.
package deliveryjob

import (
	"context"
	"encoding/json"
	"io"
	"time"

	"pipeline-tool/internal/aprime/adapters/floorstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
)

type clock struct{}

func (clock) Now() time.Time { return time.Now().UTC() }

type follower struct {
	config cycle.FollowConfig
	events io.Writer
}

func (f follower) Deliver(ctx context.Context, pin current.DeliveryPin) (current.Receipt, error) {
	return cycle.FollowDelivery(ctx, f.config, pin, f.events)
}

// Run inspects one scope or delivers its explicit or latest queued revision.
// Only confirmed claims open the pinned feed and consumer's public roots.
// Output confirms administrative status or a completed delivery report.
func Run(ctx context.Context, action, path, purpose string, revision int64, out, diagnostics io.Writer) error {
	if out == nil || diagnostics == nil || (action != "status" && action != "run" && action != "run-next") ||
		revision < 0 || action == "run" && revision == 0 || action == "run-next" && revision != 0 || ctx.Err() != nil {
		return job.ErrJob
	}
	config, err := cycle.ReadFollowConfig(path)
	if err != nil {
		return job.ErrJob
	}
	consumer := config.Fetch.Consumer
	authority := consumer.FloorAuthority
	scope := job.Scope{
		ServiceID: authority.ServiceID, IncarnationID: authority.IncarnationID,
		CheckpointID: consumer.Floor.CheckpointID, EnrollmentID: consumer.Floor.EnrollmentID,
		Purpose: purpose, SnapshotID: config.SnapshotID(purpose),
	}
	if !scope.Valid() {
		return job.ErrJob
	}
	db := authority.Database
	tls, err := securetls.New(db.TLS)
	if err != nil {
		return job.ErrJob
	}
	store, err := floorstore.ConnectDeliveryJobs(ctx, floorstore.Options{
		Address: db.Address, Port: db.Port, Database: db.Name, User: db.User, TLS: tls,
	}, scope)
	if err != nil {
		return job.ErrJob
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = store.Close(cleanup)
	}()
	var status job.Status
	switch action {
	case "status":
		status, err = store.Read(ctx, revision)
	case "run":
		status, err = job.Run(ctx, store, follower{config, diagnostics}, clock{}, scope, revision)
	case "run-next":
		status, err = job.RunNext(ctx, store, follower{config, diagnostics}, cycle.Environment(diagnostics), config.Policy, scope)
	}
	if err != nil || ctx.Err() != nil {
		return job.ErrJob
	}
	return json.NewEncoder(out).Encode(status)
}
