// Package truststatejob connects one enrolled publisher to its job lifecycle.
package truststatejob

import (
	"context"
	"encoding/json"
	"io"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	job "pipeline-tool/internal/aprime/application/truststatejob"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
)

// clock supplies UTC process time to the trust-state publication job service for checks
// on claimed work.
type clock struct{}

// Now samples the publication worker's UTC clock when the application service checks a
// claim.
func (clock) Now() time.Time { return time.Now().UTC() }

// publisher adapts a claimed source event to the bounded trust-state publication cycle.
// It retains the selected publisher configuration and sends cycle diagnostics to the
// worker's event writer.
type publisher struct {
	config cycle.PublishConfig
	events io.Writer
}

// Publish runs the configured cycle for the supplied event and returns its confirmed
// publication or error to the job service so the claim can be reported.
func (p publisher) Publish(ctx context.Context, event pub.Event) (pub.Publication, error) {
	return cycle.PublishEvent(ctx, p.config, event, p.events)
}

// Run inspects administrative status or executes one selected revision using
// the existing publisher configuration. Inspection opens only the job store.
// The run action emits a result after confirmed completion of its report.
func Run(ctx context.Context, action, path string, revision int64, output, diagnostics io.Writer) error {
	if output == nil || diagnostics == nil || (action != "status" && action != "run") ||
		revision < 0 || action == "run" && revision == 0 || ctx.Err() != nil {
		return job.ErrJob
	}
	config, err := cycle.ReadPublishConfig(path)
	if err != nil {
		return job.ErrJob
	}
	pubConfig := config.Publisher.Publisher
	database := pubConfig.Database
	tls, err := securetls.New(database.TLS)
	if err != nil {
		return job.ErrJob
	}
	store, err := observationstore.Connect(ctx, observationstore.Options{
		Address: database.Address, Port: database.Port, Database: database.Name, User: database.User, TLS: tls,
	})
	if err != nil {
		return job.ErrJob
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = store.Close(cleanup)
	}()
	jobs := observationstore.PodPublicationJobs{Store: store}
	snapshotID := pubConfig.Anchor.SnapshotID
	var result job.Status
	if action == "status" {
		result, err = jobs.Read(ctx, snapshotID, revision)
	} else {
		result, err = job.Run(ctx, jobs, publisher{config, diagnostics}, clock{}, snapshotID, revision)
	}
	if err != nil || ctx.Err() != nil {
		return job.ErrJob
	}
	return json.NewEncoder(output).Encode(result)
}
