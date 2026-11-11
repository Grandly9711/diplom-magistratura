// Package truststatecycle composes two separate bounded v2 administrative
// workers. Publish uses only its purpose's root/store capability; Follow uses
// only feed/public inputs and scoped floor adoption. No caller receives both.
package truststatecycle

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
	fenced "pipeline-tool/internal/aprime/bootstrap/podoutcomecurrent"
	delivery "pipeline-tool/internal/aprime/bootstrap/truststatedelivery"
	publisher "pipeline-tool/internal/aprime/bootstrap/truststatepublish"
)

// PublishConfig explicitly enables a finite retry invocation for one immutable
// v2 publisher enrollment. Nested Publisher retains the existing strict profile;
// signed payloads, roles, source windows and root custody are unchanged.
type PublishConfig struct {
	Version   string
	Policy    cycle.Policy
	Publisher publisher.PodConfig
}

// FollowConfig permits retries only before actual adoption begins. It contains
// no publisher root/store fields; unknown fields/profile changes are refused.
type FollowConfig struct {
	Version string
	Policy  cycle.Policy
	Fetch   delivery.PodFetchConfig
}

type clock struct{}

func (clock) Now() time.Time { return time.Now().UTC() }

type waiter struct{}

func (waiter) Wait(ctx context.Context, duration time.Duration) error {
	if duration <= 0 || ctx.Err() != nil {
		return cycle.ErrCycle
	}
	t := time.NewTimer(duration)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return cycle.ErrCycle
	case <-t.C:
		return nil
	}
}

type events struct{ writer io.Writer }

func (e events) Record(_ context.Context, v cycle.Event) error {
	return json.NewEncoder(e.writer).Encode(v)
}

// Environment connects bounded administrative polling to wall time and its
// separate diagnostic stream. A missing writer makes the environment invalid.
func Environment(diagnostics io.Writer) cycle.Environment {
	if diagnostics == nil {
		return cycle.Environment{}
	}
	return cycle.Environment{Clock: clock{}, Waiter: waiter{}, Events: events{diagnostics}}
}

type publishAttempt struct {
	config publisher.PodConfig
	event  *pub.Event
}

func (p publishAttempt) Publish(ctx context.Context, budget time.Duration) (pub.Publication, error) {
	ctx, cancel := context.WithTimeout(ctx, budget)
	defer cancel()
	var output bytes.Buffer
	var err error
	if p.event == nil {
		err = publisher.RunPodConfig(ctx, p.config, &output)
	} else {
		err = publisher.RunPodEvent(ctx, p.config, *p.event, &output)
	}
	if err != nil {
		return pub.Publication{}, cycle.ErrCycle
	}
	var result pub.Publication
	if strictjson.Decode(output.Bytes(), &result, 65536) != nil || ctx.Err() != nil {
		return pub.Publication{}, cycle.ErrCycle
	}
	return result, nil
}

type fetchAttempt struct{ source *truststatehttp.Client }

func (f fetchAttempt) Fetch(ctx context.Context, budget time.Duration) ([]byte, error) {
	ctx, cancel := context.WithTimeout(ctx, budget)
	defer cancel()
	return f.source.Fetch(ctx)
}

type adoptAttempt struct {
	config fenced.Config
	pin    *current.DeliveryPin
}

func (a adoptAttempt) Adopt(ctx context.Context, purpose string, blob []byte, budget time.Duration) (current.Receipt, error) {
	ctx, cancel := context.WithTimeout(ctx, budget)
	defer cancel()
	// No floor connection is opened during acquisition retries. Once this is
	// entered, even connect/config/crypto failures end the supervisor; no recovery
	// credential or second CAS is obtained implicitly.
	s, _, close, err := fenced.OpenConfig(ctx, a.config, "adopt")
	if err != nil {
		return current.Receipt{}, cycle.ErrCycle
	}
	defer close()
	if a.pin != nil {
		return s.AdoptDelivery(ctx, *a.pin, blob)
	}
	return s.Adopt(ctx, purpose, blob)
}

func read(path string) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, cycle.ErrCycle
	}
	defer f.Close()
	s, err := f.Stat()
	if err != nil || !s.Mode().IsRegular() || s.Size() > 262144 {
		return nil, cycle.ErrCycle
	}
	b, err := io.ReadAll(io.LimitReader(f, 262145))
	if err != nil || len(b) == 0 || len(b) > 262144 {
		return nil, cycle.ErrCycle
	}
	return b, nil
}

// Publish waits for the first current v2 deny with bounded explicit replay.
// JSON progress goes only to diagnostics; stdout receives one confirmed final
// administrative result. Failure/cancellation prints no partial result, including
// uncertain storage or output. Separate invocations never run in the background.
func Publish(ctx context.Context, path string, output, diagnostics io.Writer) error {
	if output == nil || diagnostics == nil {
		return cycle.ErrCycle
	}
	c, err := ReadPublishConfig(path)
	if err != nil {
		return err
	}
	r, err := cycle.PublishUntil(ctx, Environment(diagnostics), c.Policy, publishAttempt{config: c.Publisher})
	if err != nil {
		return err
	}
	return json.NewEncoder(output).Encode(r)
}

// ReadPublishConfig loads one explicit bounded publisher enrollment. The job
// entrypoint uses the same config and validates it before claiming a revision.
func ReadPublishConfig(path string) (PublishConfig, error) {
	b, err := read(path)
	var c PublishConfig
	if err != nil || strictjson.Decode(b, &c, 262144) != nil || c.Version != "aprime-pod-trust-state-publish-until/v2" ||
		c.Publisher.Version != "aprime-pod-trust-state-publish/v2" || !c.Policy.Valid() {
		return PublishConfig{}, cycle.ErrCycle
	}
	return c, nil
}

// PublishEvent runs the bounded publisher for the exact claimed event. The
// event deadline caps the whole invocation, including its retry waits.
func PublishEvent(ctx context.Context, c PublishConfig, event pub.Event, diagnostics io.Writer) (pub.Publication, error) {
	if diagnostics == nil || !event.Valid() || event.SnapshotID != c.Publisher.Publisher.Anchor.SnapshotID {
		return pub.Publication{}, cycle.ErrCycle
	}
	ctx, cancel := context.WithDeadline(ctx, event.NotAfter)
	defer cancel()
	r, err := cycle.PublishUntil(ctx, Environment(diagnostics),
		c.Policy, publishAttempt{config: c.Publisher, event: &event})
	return r.Publication, err
}

// Follow performs bounded transfer retries then at most one actual adoption.
// New connections retain pinned mTLS/route/no-redirect rules. A failed adoption
// grants no receipt and never invokes automatic recovery/retry. Administrative
// completion is not current outcome trust, workload readiness or CI success.
func Follow(ctx context.Context, path, purpose string, output, diagnostics io.Writer) error {
	if output == nil || diagnostics == nil || (purpose != current.Outcome && purpose != current.Witness) {
		return cycle.ErrCycle
	}
	config, err := ReadFollowConfig(path)
	if err != nil {
		return err
	}
	result, err := follow(ctx, config, purpose, nil, diagnostics)
	if err != nil {
		return err
	}
	return json.NewEncoder(output).Encode(result)
}

// ReadFollowConfig loads the closed v2 follower profile shared by the direct
// CLI and the scoped delivery-job worker.
func ReadFollowConfig(path string) (FollowConfig, error) {
	b, err := read(path)
	var config FollowConfig
	if err != nil || strictjson.Decode(b, &config, 262144) != nil || !config.valid() {
		return FollowConfig{}, cycle.ErrCycle
	}
	return config, nil
}

func (c FollowConfig) valid() bool {
	return c.Version == "aprime-pod-trust-state-follow/v2" &&
		c.Fetch.Version == "aprime-pod-trust-state-fetch/v2" &&
		c.Fetch.Consumer.Version == "aprime-pod-outcome-current/v2" &&
		c.Fetch.Consumer.Verification.Version == "aprime-pod-outcome-consumer/v2" &&
		c.Fetch.Consumer.Verification.Trust.AsOf.IsZero() && c.Policy.Valid()
}

// SnapshotID selects the configured enrollment for an explicit purpose.
// Feed bytes cannot select another route or authority.
func (c FollowConfig) SnapshotID(purpose string) string {
	switch purpose {
	case current.Outcome:
		return c.Fetch.Consumer.Verification.Trust.Outcome.State.SnapshotID
	case current.Witness:
		return c.Fetch.Consumer.Verification.Trust.Witness.State.SnapshotID
	default:
		return ""
	}
}

// FollowDelivery bounds the same follower by the claimed signed event window.
// After complete transfer, the v2 adopter checks this pin before its floor CAS.
func FollowDelivery(ctx context.Context, config FollowConfig, pin current.DeliveryPin, diagnostics io.Writer) (current.Receipt, error) {
	if diagnostics == nil || !config.valid() || !pin.Valid() || pin.SnapshotID != config.SnapshotID(pin.Purpose) {
		return current.Receipt{}, cycle.ErrCycle
	}
	ctx, cancel := context.WithDeadline(ctx, pin.NotAfter)
	defer cancel()
	result, err := follow(ctx, config, pin.Purpose, &pin, diagnostics)
	return result.Receipt, err
}

func follow(ctx context.Context, c FollowConfig, purpose string, pin *current.DeliveryPin, diagnostics io.Writer) (cycle.AdoptionResult, error) {
	tls, err := securetls.New(c.Fetch.Feed.TLS)
	if err != nil {
		return cycle.AdoptionResult{}, cycle.ErrCycle
	}
	source, err := truststatehttp.NewClient(truststatehttp.ClientOptions{
		Address: c.Fetch.Feed.Address, Port: c.Fetch.Feed.Port, StreamID: c.SnapshotID(purpose), TLS: tls,
	})
	if err != nil {
		return cycle.AdoptionResult{}, cycle.ErrCycle
	}
	return cycle.Follow(ctx, Environment(diagnostics),
		c.Policy, fetchAttempt{source}, adoptAttempt{config: c.Fetch.Consumer, pin: pin}, purpose)
}
