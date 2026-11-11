package truststatecycle

import "context"

// Await polls a read-only probe under the invocation and per-attempt budgets.
// A successful pending read is retryable. Refusals and uncertain reads end
// this invocation. Callers perform their effect separately after selection.
func Await[T any](ctx context.Context, env Environment, policy Policy, probe func(context.Context) (T, bool, error)) (T, error) {
	var zero T
	if probe == nil {
		return zero, ErrCycle
	}
	r, err := begin(ctx, env, policy)
	if err != nil {
		return zero, err
	}
	for attempt := 1; ; attempt++ {
		if r.emit(ctx, "reading", attempt) != nil {
			return zero, ErrCycle
		}
		budget, err := r.budget(ctx)
		if err != nil {
			return zero, err
		}
		readCtx, cancel := context.WithTimeout(ctx, budget)
		value, ready, err := probe(readCtx)
		readErr := readCtx.Err()
		cancel()
		if err != nil || readErr != nil {
			return zero, r.fail(ctx, "read-refused", attempt)
		}
		if ready {
			if r.emit(ctx, "read-confirmed", attempt) != nil {
				return zero, ErrCycle
			}
			return value, nil
		}
		if r.emit(ctx, "pending", attempt) != nil || r.again(ctx, attempt) != nil {
			return zero, ErrCycle
		}
	}
}
