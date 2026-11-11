package floorstore

import (
	"context"

	"pipeline-tool/internal/aprime/application/deliverydispatch"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// DeliveryQueue owns a scoped enqueue-only connection. It has no consumer
// claim, checkpoint mutation or recovery port.
type DeliveryQueue struct{ *deliveryConnection }

// ConnectDeliveryQueue opens explicit mTLS for the enrolled queue LOGIN.
// The enqueue gateway validates the actual LOGIN and its scope.
func ConnectDeliveryQueue(ctx context.Context, options Options, scope job.Scope) (*DeliveryQueue, error) {
	conn, err := connectDelivery(ctx, options, scope)
	if err != nil {
		return nil, deliverydispatch.ErrDispatch
	}
	return &DeliveryQueue{conn}, nil
}

// Enqueue inserts the exact live pin or confirms its immutable replay. Lost
// COMMIT returns no result and this adapter makes no second attempt.
func (q *DeliveryQueue) Enqueue(ctx context.Context, pin current.DeliveryPin) (deliverydispatch.EnqueueResult, error) {
	if q == nil || q.deliveryConnection == nil || !pin.Valid() ||
		pin.Purpose != q.scope.Purpose || pin.SnapshotID != q.scope.SnapshotID {
		return deliverydispatch.EnqueueResult{}, deliverydispatch.ErrDispatch
	}
	var result deliverydispatch.EnqueueResult
	const statement = "SELECT floor_api.enqueue_delivery_job($1::uuid,$2::uuid,$3::uuid,$4::uuid,$5::text,$6::uuid,$7::bigint,$8::bigint,$9::text,$10::text,$11::timestamptz,$12::timestamptz)"
	if q.queryDelivery(ctx, statement, &result, pin.Revision, pin.Epoch, pin.Status, pin.EnvelopeDigest, pin.IssuedAt, pin.NotAfter) != nil {
		return deliverydispatch.EnqueueResult{}, deliverydispatch.ErrDispatch
	}
	return result, nil
}

// Close releases this relay invocation's enqueue-only connection.
func (q *DeliveryQueue) Close(ctx context.Context) error {
	if q == nil {
		return nil
	}
	return q.deliveryConnection.close(ctx)
}
