// Package platformqualification composes a public-only operator verification
// command. It inspects one exact signed assertion against separately retained
// bootstrap pins; it has no DB, Kubernetes, signing or dispatch capability.
package platformqualification

import (
	"context"
	"encoding/json"
	"io"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/adapters/platformcrypto"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	q "pipeline-tool/internal/aprime/application/platformqualification"
)

// Config is trusted independently provisioned current enrollment/root data.
// It is never constructed from the envelope, DB labels or Kubernetes annotations.
type Config struct {
	Version   string
	Anchor    q.Anchor
	PublicKey []byte
	Expected  q.Expected
}

// Result is the command's public account of a successful platform qualification. Binding
// identifies the qualified evidence, Profile and SchemaDigest identify the admitted
// platform contract, and CheckedAt and ValidUntil place the decision in time.
type Result struct {
	Binding               q.Binding
	Profile, SchemaDigest string
	CheckedAt, ValidUntil time.Time
}

// clock supplies UTC wall time to the platform qualification service. It also exposes
// cancellation so callers can abandon a qualification check whose invocation has ended.
type clock struct{}

// Now returns a UTC sample and the context's current error. A caller must check the error
// before treating that sample as the time of a completed verification.
func (clock) Now(ctx context.Context) (time.Time, error) { return time.Now().UTC(), ctx.Err() }

// Run checks bounded strict inputs with a local operator clock, then writes one
// result only on success. Future Executor use must supply its primary clock and
// independently current/fenced pins rather than trusting this serialized output.
func Run(ctx context.Context, configPath, envelopePath string, out io.Writer) error {
	var c Config
	b, err := read(configPath, 65536)
	if err != nil || strictjson.Decode(b, &c, 65536) != nil || c.Version != "aprime-platform-verifier/v1" {
		return q.ErrConfiguration
	}
	c.Anchor.PublicKey = slices.Clone(c.PublicKey)
	envelope, err := read(envelopePath, q.MaxEnvelopeBytes)
	if err != nil {
		return q.ErrConfiguration
	}
	service, err := q.New(platformcrypto.Verifier{}, clock{})
	if err != nil {
		return err
	}
	verified, err := service.Verify(ctx, envelope, c.Expected, c.Anchor)
	if err != nil {
		return err
	}
	if out == nil {
		return q.ErrConfiguration
	}
	return json.NewEncoder(out).Encode(Result{verified.Binding(), verified.Spec().Profile, verified.Spec().SchemaDigest, verified.CheckedAt(), verified.ValidUntil()})
}
