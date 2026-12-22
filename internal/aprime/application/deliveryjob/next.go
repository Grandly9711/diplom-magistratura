package deliveryjob

import (
	"context"

	"pipeline-tool/internal/aprime/application/truststatecycle"
)

// LatestStore reads the latest committed scoped job for automatic selection.
// An empty queue returns ready=false. Errors end the worker's invocation.
type LatestStore interface {
	Store
	ReadLatest(context.Context) (Status, bool, error)
}

// RunNext is the queue-driven worker entry point. It polls [LatestStore] for a
// live queued revision in the caller's [Scope]. Once selected, both revision
// and pin are retained across the claim so a newer publication cannot silently
// replace the requested one. Only a confirmed matching claim reaches [Follower].
// After a delivery or reporting error, the caller can inspect [Status] to learn
// how far the worker got.
func RunNext(ctx context.Context, store LatestStore, follower Follower, env truststatecycle.Environment, policy truststatecycle.Policy, scope Scope) (Status, error) {
	if store == nil || follower == nil || !scope.Valid() {
		return Status{}, ErrJob
	}
	selected, err := truststatecycle.Await(ctx, env, policy, func(ctx context.Context) (Status, bool, error) {
		status, found, err := store.ReadLatest(ctx)
		if err != nil || found && (!status.Valid() || status.Scope != scope) {
			return Status{}, false, ErrJob
		}
		return status, found && status.State == "queued" && status.Pin.LiveAt(env.Clock.Now()), nil
	})
	if err != nil || !selected.Pin.LiveAt(env.Clock.Now()) {
		return Status{}, ErrJob
	}
	return run(ctx, store, follower, env.Clock, scope, selected.Pin.Revision, &selected.Pin)
}
