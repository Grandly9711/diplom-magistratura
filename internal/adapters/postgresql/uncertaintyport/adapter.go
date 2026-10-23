// Package uncertaintyport connects the application uncertainty port to the
// separately tested database/sql writer without changing its pinned source.
package uncertaintyport

import (
	"context"
	"database/sql"

	"pipeline-tool/internal/adapters/postgresql/uncertaintywriter"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/application/uncertainty"
)

// Adapter translates a consumer-owned command into the narrow SQL writer call.
// It adds no retry, error classification or authority; the writer checks the
// authenticated transaction. The composition root retains ownership of the pool.
type Adapter struct {
	writer *uncertaintywriter.Writer
}

var _ uncertainty.Writer = (*Adapter)(nil)

// New binds an existing pool to explicitly pinned store metadata without I/O.
// A configuration error exposes no adapter and creates no database records.
func New(db *sql.DB, expected app.StoreIdentity) (*Adapter, error) {
	w, err := uncertaintywriter.New(db, expected)
	if err != nil {
		return nil, err
	}
	return &Adapter{writer: w}, nil
}

// RecordDispatchUncertainty forwards all keys and CAS tokens exactly once. Nil
// confirms only the metadata commit; errors, including ambiguous completion,
// retain the writer's cause and never trigger an internal retry or recovery read.
func (a *Adapter) RecordDispatchUncertainty(ctx context.Context, in uncertainty.Commit) error {
	if a == nil || a.writer == nil {
		return app.ErrConfiguration
	}
	return a.writer.RecordDispatchUncertainty(ctx, uncertaintywriter.Command{
		Key: in.Key, Gate: in.Gate, AttemptID: in.AttemptID,
		ExpectedOperationVersion: in.ExpectedOperationVersion,
		ExpectedEffectVersion:    in.ExpectedEffectVersion, ExpectedAttemptVersion: in.ExpectedAttemptVersion,
	})
}
