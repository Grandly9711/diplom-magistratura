// Package deliverydispatch relays current, confirmed publication metadata to
// an opted-in independent delivery queue. The consumer verifies the envelope.
package deliverydispatch

import (
	"context"
	"errors"
	"time"

	"pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	"pipeline-tool/internal/aprime/application/truststatecycle"
)

// ErrDispatch indicates that this invocation has no confirmed enqueue result.
var ErrDispatch = errors.New("trust state delivery dispatch incomplete or unavailable")

// Source reads the current scoped pin from a completed publication job. A
// pending read has no pin. Errors include denied access and uncertain reads.
type Source interface {
	Confirmed(context.Context) (current.DeliveryPin, bool, error)
}

// Queue writes only to the scoped delivery queue and confirms exact replay.
// An uncertain COMMIT returns an error and ends the invocation.
type Queue interface {
	Enqueue(context.Context, current.DeliveryPin) (EnqueueResult, error)
}

// EnqueueResult identifies the immutable delivery row created for an enrolled consumer.
// Scope selects the queue, Pin identifies the publication, and EnqueuedAt dates its
// admission. A worker must subsequently claim that row and the recipient must verify and
// adopt the publication.
type EnqueueResult struct {
	Scope      deliveryjob.Scope
	Pin        current.DeliveryPin
	EnqueuedAt time.Time
}

// Relay connects a publisher's completion record to a consumer's delivery queue.
// It waits for [Source] to supply an exact signed revision and checks its stream,
// purpose and remaining lifetime against the enrollment. [Queue] receives that
// pin once in this invocation. The receipt describes scheduling. A worker still
// has to fetch the envelope and obtain a persistence receipt from the consumer.
// A later invocation can reconcile an uncertain enqueue by presenting the same pin.
func Relay(ctx context.Context, env truststatecycle.Environment, policy truststatecycle.Policy, scope deliveryjob.Scope, source Source, queue Queue) (EnqueueResult, error) {
	if source == nil || queue == nil || !scope.Valid() || !policy.Valid() || ctx.Err() != nil {
		return EnqueueResult{}, ErrDispatch
	}
	ctx, cancel := context.WithTimeout(ctx, time.Duration(policy.MaxElapsedMilliseconds)*time.Millisecond)
	defer cancel()
	pin, err := truststatecycle.Await(ctx, env, policy, source.Confirmed)
	if err != nil {
		return EnqueueResult{}, ErrDispatch
	}
	now := env.Clock.Now()
	if !pin.Valid() || pin.Purpose != scope.Purpose || pin.SnapshotID != scope.SnapshotID ||
		!pin.LiveAt(now) || ctx.Err() != nil {
		return EnqueueResult{}, ErrDispatch
	}

	ctx, stop := context.WithTimeout(ctx, min(time.Duration(policy.AttemptMilliseconds)*time.Millisecond, pin.NotAfter.Sub(now)))
	defer stop()
	saved, err := queue.Enqueue(ctx, pin)
	finished := env.Clock.Now()
	if err != nil || ctx.Err() != nil || saved.Scope != scope || !pin.Equal(saved.Pin) ||
		!pin.LiveAt(saved.EnqueuedAt) || saved.EnqueuedAt.After(finished) || finished.Before(now) || !pin.LiveAt(finished) {
		return EnqueueResult{}, ErrDispatch
	}
	return saved, nil
}
