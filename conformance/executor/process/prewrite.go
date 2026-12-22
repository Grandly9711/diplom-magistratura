package main

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"time"

	"pipeline-tool/internal/aprime/application/executor"
)

// Only the conformance process marks the context passed into the real transport.
// Its request callback reaches the ledger after openTLS and before the HTTP write.
type transportContext struct{}

// observedTransport marks a send context so the harness can tell a transport-time
// authorization read from earlier executor checks. The underlying transport still owns
// the send.
type observedTransport struct{ executor.Transport }

// Send attaches the fixture's private context marker, then passes the original authorized
// command to the wrapped transport. The prewrite ledger recognizes the marker for this
// invocation.
func (t observedTransport) Send(ctx context.Context, command executor.AuthorizedCommand) (executor.Response, error) {
	return t.Transport.Send(context.WithValue(ctx, transportContext{}, true), command)
}

// prewriteLedger pauses at the transport's read boundary. Consume, the initial
// recheck, and the final decision all use the original PostgreSQL adapter.
type prewriteLedger struct {
	executor.Ledger
	dir string
}

// readObservation records the attempted invocation and marker, the use state returned by
// the ledger and any read error at the instrumented prewrite point. The harness can
// compare the invocation requested with the one actually read.
type readObservation struct {
	At             time.Time
	Attempt        string
	Marker         string
	Invocation     string
	ReadInvocation string
	UseState       string
	Error          string
}

func (l *prewriteLedger) record(name string, row readObservation) error {
	row.At = time.Now().UTC()
	raw, err := json.Marshal(row)
	if err != nil {
		return err
	}
	path := filepath.Join(l.dir, name)
	if err := os.WriteFile(path+".tmp", raw, 0600); err != nil {
		return err
	}
	return os.Rename(path+".tmp", path)
}

// Recheck delegates ordinary reads immediately. During a marked send it records TLS
// readiness, waits for the harness continuation and records what the real ledger returns
// before the transport proceeds.
func (l *prewriteLedger) Recheck(ctx context.Context, e executor.Expected) (executor.Snapshot, error) {
	if ctx.Value(transportContext{}) != true {
		return l.Ledger.Recheck(ctx, e)
	}
	row := readObservation{Attempt: e.Command.AttemptID, Marker: e.Marker.MarkerID, Invocation: e.InvocationID}
	if err := l.record("tls-ready.json", row); err != nil {
		return executor.Snapshot{}, err
	}
	tick := time.NewTicker(10 * time.Millisecond)
	defer tick.Stop()
	for {
		if _, err := os.Stat(filepath.Join(l.dir, "continue")); err == nil {
			break
		} else if !errors.Is(err, os.ErrNotExist) {
			return executor.Snapshot{}, err
		}
		select {
		case <-ctx.Done():
			return executor.Snapshot{}, ctx.Err()
		case <-tick.C:
		}
	}
	snapshot, err := l.Ledger.Recheck(ctx, e)
	row.UseState = string(snapshot.UseState)
	row.ReadInvocation = snapshot.InvocationID
	if err != nil {
		row.Error = err.Error()
	}
	if writeErr := l.record("prewrite-read.json", row); writeErr != nil {
		return executor.Snapshot{}, writeErr
	}
	return snapshot, err
}
