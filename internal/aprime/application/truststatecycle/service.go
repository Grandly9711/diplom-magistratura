// Package truststatecycle bounds one deny-publication/delivery convergence run.
// Publisher replay re-enters the existing immutable protocol. A follower retries
// only acquisition; after adoption starts, any error is terminal and recovery
// remains a separately authenticated operator action. No result is CI authority.
package truststatecycle

import (
	"context"
	"errors"
	"regexp"
	"slices"
	"time"

	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

// ErrCycle returns no completed administrative result for invalid policy,
// exhausted budget, cancellation, failed diagnostics or uncertain adoption.
var ErrCycle = errors.New("trust state cycle incomplete or unavailable")

var hash = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// Policy is explicit per-invocation scheduling, never a renewed signed lifetime.
// At most16 attempts/30 seconds and15 seconds per attempt are accepted. A caller
// must provision a new invocation explicitly; no daemon, reset or background job
// survives completion/failure. Attempt deadlines are enforced by concrete ports.
type Policy struct {
	MaxAttempts                                                    int
	DelayMilliseconds, MaxElapsedMilliseconds, AttemptMilliseconds int64
}

// Valid rejects unbounded/overflowing or inconsistent scheduling before I/O.
func (p Policy) Valid() bool {
	return p.MaxAttempts >= 1 && p.MaxAttempts <= 16 && p.DelayMilliseconds >= 1 && p.DelayMilliseconds <= 5000 && p.MaxElapsedMilliseconds >= 1 && p.MaxElapsedMilliseconds <= 30000 && p.AttemptMilliseconds >= 1 && p.AttemptMilliseconds <= 15000 && p.AttemptMilliseconds <= p.MaxElapsedMilliseconds
}

// Clock supplies trusted process wall time. Backward/zero samples and exclusive
// budget expiry refuse before more I/O and again before releasing a result.
type Clock interface{ Now() time.Time }

// Waiter waits cooperatively for a bounded interval or cancellation. It cannot
// authorize an attempt; the application rechecks time/context after it returns.
type Waiter interface {
	Wait(context.Context, time.Duration) error
}

// Event is advisory progress with no private bytes, credentials or CI fields.
// Attempt failures remain visible when a later safe retry completes the run.
type Event struct {
	Stage   string
	Attempt int
	At      time.Time
}

// Events records ordered progress in a separately provided diagnostic stream.
// Failure stops further attempts and returns no result, including after a write
// may have committed. Diagnostic persistence/authenticity is not a trust anchor.
type Events interface {
	Record(context.Context, Event) error
}

// Environment supplies the clock, cancellable waiter and diagnostic recorder for one
// publication or follow cycle. These ports determine when scheduling may continue and how
// attempts are recorded. Publisher, source and adopter are separate capabilities.
type Environment struct {
	Clock  Clock
	Waiter Waiter
	Events Events
}

// Publisher reopens one explicit v2 publisher per attempt and re-enters its exact
// freeze/sign/accept/install protocol. Each call must confirm its own commits;
// replay never renews payload, source times, key or enrollment. No effect retry.
type Publisher interface {
	Publish(context.Context, time.Duration) (pub.Publication, error)
}

// Source acquires one complete bounded untrusted body without adoption/store
// writes. Its errors alone may be retried; the concrete HTTP client still makes
// exactly one fixed-route request per call, with no hidden redirect/retry.
type Source interface {
	Fetch(context.Context, time.Duration) ([]byte, error)
}

// Adopter opens actual v2 fenced adoption only after a complete transfer. Any
// error may include committed remote/local deny and MUST end this invocation.
// It supplies no automatic recovery, active refresh or offline fallback.
type Adopter interface {
	Adopt(context.Context, string, []byte, time.Duration) (current.Receipt, error)
}

// PublicationResult is a confirmed one-event administrative convergence result.
// The publisher's exact signed window remains unchanged; it is not readiness.
type PublicationResult struct {
	Attempts, RejectedAttempts int
	CompletedAt                time.Time
	Publication                pub.Publication
}

// AdoptionResult confirms one actual durable adoption after bounded acquisition.
// Failed adoption never returns this type, even if a deny already persisted.
type AdoptionResult struct {
	TransferAttempts, RejectedTransfers int
	CompletedAt                         time.Time
	Receipt                             current.Receipt
}

// run tracks a single bounded publication or delivery cycle. Policy supplies the attempt
// and duration limits. The environment supplies time, waiting and diagnostic output. The
// previous sample and overall deadline constrain every subsequent attempt.
type run struct {
	e              Environment
	p              Policy
	last, deadline time.Time
}

func begin(ctx context.Context, e Environment, p Policy) (*run, error) {
	if !p.Valid() || e.Clock == nil || e.Waiter == nil || e.Events == nil || ctx.Err() != nil {
		return nil, ErrCycle
	}
	now := e.Clock.Now().UTC()
	if now.IsZero() {
		return nil, ErrCycle
	}
	r := &run{e: e, p: p, last: now, deadline: now.Add(time.Duration(p.MaxElapsedMilliseconds) * time.Millisecond)}
	if r.emit(ctx, "started", 0) != nil {
		return nil, ErrCycle
	}
	return r, nil
}

func (r *run) now(ctx context.Context) (time.Time, error) {
	now := r.e.Clock.Now().UTC()
	if now.IsZero() || now.Before(r.last) || !now.Before(r.deadline) || ctx.Err() != nil {
		return time.Time{}, ErrCycle
	}
	r.last = now
	return now, nil
}

func (r *run) emit(ctx context.Context, stage string, attempt int) error {
	now, err := r.now(ctx)
	if err != nil || r.e.Events.Record(ctx, Event{Stage: stage, Attempt: attempt, At: now}) != nil {
		return ErrCycle
	}
	_, err = r.now(ctx)
	return err
}

func (r *run) fail(ctx context.Context, stage string, attempt int) error {
	// Best-effort terminal diagnostics also run on cancellation/expiry. They do
	// not re-open authority or permit another attempt, even if the recorder fails.
	_ = r.e.Events.Record(ctx, Event{Stage: stage, Attempt: attempt, At: r.last})
	return ErrCycle
}

func (r *run) budget(ctx context.Context) (time.Duration, error) {
	now, err := r.now(ctx)
	if err != nil {
		return 0, err
	}
	return min(time.Duration(r.p.AttemptMilliseconds)*time.Millisecond, r.deadline.Sub(now)), nil
}

func (r *run) again(ctx context.Context, attempt int) error {
	if attempt >= r.p.MaxAttempts {
		return r.fail(ctx, "attempts-exhausted", attempt)
	}
	now, err := r.now(ctx)
	delay := time.Duration(r.p.DelayMilliseconds) * time.Millisecond
	if err != nil || !now.Add(delay).Before(r.deadline) {
		return r.fail(ctx, "budget-exhausted", attempt)
	}
	if r.emit(ctx, "waiting", attempt) != nil || r.e.Waiter.Wait(ctx, delay) != nil {
		return r.fail(ctx, "wait-failed", attempt)
	}
	if _, err := r.now(ctx); err != nil {
		return r.fail(ctx, "clock-context-or-budget-refused", attempt)
	}
	return nil
}

// PublishUntil retries the immutable publisher until the first confirmed deny,
// finite attempt/budget exhaustion or failure. Actual publisher crypto/current
// source checks run anew on every attempt. Completion cannot extend signed TTL.
func PublishUntil(ctx context.Context, e Environment, p Policy, publisher Publisher) (PublicationResult, error) {
	if publisher == nil {
		return PublicationResult{}, ErrCycle
	}
	r, err := begin(ctx, e, p)
	if err != nil {
		return PublicationResult{}, err
	}
	for attempt := 1; attempt <= p.MaxAttempts; attempt++ {
		if r.emit(ctx, "publication-started", attempt) != nil {
			return PublicationResult{}, r.fail(ctx, "diagnostics-or-budget-failed", attempt)
		}
		budget, err := r.budget(ctx)
		if err != nil {
			return PublicationResult{}, r.fail(ctx, "clock-context-or-budget-refused", attempt)
		}
		started := r.last
		result, callErr := publisher.Publish(ctx, budget)
		now, err := r.now(ctx)
		if err != nil {
			return PublicationResult{}, r.fail(ctx, "clock-context-or-budget-refused", attempt)
		}
		if !now.Before(started.Add(budget)) {
			callErr = ErrCycle
		}
		if callErr != nil {
			if r.emit(ctx, "publication-rejected", attempt) != nil || r.again(ctx, attempt) != nil {
				return PublicationResult{}, ErrCycle
			}
			continue
		}
		v := result.State
		if (v.Status != "revoked" && v.Status != "suspected") || v.IssuedAt.After(now) || now.Before(v.NotBefore) || !now.Before(v.NotAfter) || !v.NotBefore.Equal(v.IssuedAt) || !v.NotAfter.Equal(v.IssuedAt.Add(30*time.Second)) || len(result.Envelope) == 0 {
			return PublicationResult{}, r.fail(ctx, "publication-result-refused", attempt)
		}
		if r.emit(ctx, "publication-confirmed", attempt) != nil || !r.last.Before(v.NotAfter) {
			return PublicationResult{}, r.fail(ctx, "confirmation-expired-or-unobserved", attempt)
		}
		result.Envelope = slices.Clone(result.Envelope)
		result.Anchor.RootPublicKey = slices.Clone(result.Anchor.RootPublicKey)
		return PublicationResult{attempt, attempt - 1, r.last, result}, nil
	}
	return PublicationResult{}, ErrCycle
}

// Follow retries only complete-body acquisition. Once Adopt is entered, a
// rejection, cancellation or ambiguous completion returns immediately with no
// next fetch/adoption, regardless of remaining attempts/time. Known deny replay
// may be confirmed after expiry by the actual adopter; this wrapper renews none.
func Follow(ctx context.Context, e Environment, p Policy, source Source, adopter Adopter, purpose string) (AdoptionResult, error) {
	if source == nil || adopter == nil || (purpose != current.Outcome && purpose != current.Witness) {
		return AdoptionResult{}, ErrCycle
	}
	r, err := begin(ctx, e, p)
	if err != nil {
		return AdoptionResult{}, err
	}
	for attempt := 1; attempt <= p.MaxAttempts; attempt++ {
		if r.emit(ctx, "fetch-started", attempt) != nil {
			return AdoptionResult{}, r.fail(ctx, "diagnostics-or-budget-failed", attempt)
		}
		budget, err := r.budget(ctx)
		if err != nil {
			return AdoptionResult{}, r.fail(ctx, "clock-context-or-budget-refused", attempt)
		}
		started := r.last
		body, callErr := source.Fetch(ctx, budget)
		now, err := r.now(ctx)
		if err != nil {
			return AdoptionResult{}, r.fail(ctx, "clock-context-or-budget-refused", attempt)
		}
		if !now.Before(started.Add(budget)) {
			callErr = ErrCycle
		}
		if callErr != nil || len(body) == 0 || len(body) > 65536 {
			if r.emit(ctx, "fetch-rejected", attempt) != nil || r.again(ctx, attempt) != nil {
				return AdoptionResult{}, ErrCycle
			}
			continue
		}
		if r.emit(ctx, "adoption-started", attempt) != nil {
			return AdoptionResult{}, r.fail(ctx, "diagnostics-or-budget-failed", attempt)
		}
		budget, err = r.budget(ctx)
		if err != nil {
			return AdoptionResult{}, r.fail(ctx, "clock-context-or-budget-refused", attempt)
		}
		started = r.last
		receipt, callErr := adopter.Adopt(ctx, purpose, slices.Clone(body), budget)
		if callErr != nil {
			return AdoptionResult{}, r.fail(ctx, "adoption-rejected-or-uncertain", attempt)
		}
		now, err = r.now(ctx)
		cursor := receipt.Outcome
		if purpose == current.Witness {
			cursor = receipt.Witness
		}
		if err != nil || !now.Before(started.Add(budget)) || !receipt.CheckedDuring(started, now) ||
			receipt.Floor.Sequence < 1 || !hash.MatchString(receipt.Floor.Digest) ||
			(cursor.Status != "revoked" && (purpose != current.Witness || cursor.Status != "suspected")) {
			return AdoptionResult{}, r.fail(ctx, "adoption-result-refused", attempt)
		}
		if r.emit(ctx, "adoption-confirmed", attempt) != nil {
			return AdoptionResult{}, r.fail(ctx, "confirmation-expired-or-unobserved", attempt)
		}
		return AdoptionResult{attempt, attempt - 1, r.last, receipt}, nil
	}
	return AdoptionResult{}, ErrCycle
}
