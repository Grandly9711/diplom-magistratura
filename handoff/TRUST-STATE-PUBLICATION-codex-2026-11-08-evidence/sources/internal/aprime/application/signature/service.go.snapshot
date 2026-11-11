// Package signature checks signed bytes against an externally supplied key and
// exact payload expectation. It grants no dispatch or terminal-outcome authority.
package signature

import (
	"context"
	"errors"
	"fmt"
	"regexp"
	"slices"
	"strings"
)

// MaxPayloadBytes bounds this verification profile, independently of SQL fields.
const MaxPayloadBytes = 1 << 20

// MaxEnvelopeBytes bounds the complete encoded envelope before any parsing.
const MaxEnvelopeBytes = 2 << 20

var (
	// ErrRequest rejects missing pins or unsupported input sizes before the port runs.
	ErrRequest = errors.New("signature: explicit key, payload type and SHA-256 required")
	// ErrResult rejects malformed result metadata without a usable payload.
	ErrResult     = errors.New("signature: inconsistent verified result")
	digestPattern = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)
)

// Expected is trusted caller configuration, never inferred from the envelope or
// a database valid row. Digest pins the entire exact payload, not a parsed subset.
// The caller must establish the key's purpose, current trust and revocation state.
type Expected struct {
	PayloadType string
	Digest      string
	PublicKey   []byte
}

// Verified carries the SAME owned bytes authenticated by the cryptographic port.
// It proves a signature under the pinned key and a matching payload hash. It does
// not interpret a Statement, check a challenge, or establish Kubernetes success.
type Verified struct {
	PayloadType     string
	Digest          string
	PublicKeyDigest string
	Payload         []byte
}

// Verifier is the consumer-owned cryptographic port. Implementations check the
// exact received bytes and return no usable data on failure. They must not choose
// a root key from an unauthenticated keyid or reconstruct the payload before use.
// The adapter guarantees Payload/Digest and PublicKeyDigest/key correspondence;
// Service validates result metadata and does not repeat those cryptographic checks.
type Verifier interface {
	Verify(context.Context, []byte, Expected) (Verified, error)
}

// Service validates explicit pins and isolates buffers around one verification.
// Composition supplies the actual crypto adapter. A nil port fails closed; typed
// nil implementations remain the composition root's configuration responsibility.
type Service struct{ verifier Verifier }

// New creates a service with no I/O, clock or implicit source of trusted keys.
func New(verifier Verifier) (*Service, error) {
	if verifier == nil {
		return nil, ErrRequest
	}
	return &Service{verifier: verifier}, nil
}

// Verify authenticates once under the caller's exact expectation and returns a
// detached result. Context, port errors and inconsistent results return zero data.
// Inputs belong to the caller and must not be mutated concurrently during a call.
func (s *Service) Verify(ctx context.Context, envelope []byte, expected Expected) (Verified, error) {
	if s == nil || s.verifier == nil || len(envelope) == 0 || len(envelope) > MaxEnvelopeBytes ||
		len(expected.PublicKey) != 32 || len(expected.PayloadType) == 0 || len(expected.PayloadType) > 1024 ||
		strings.TrimSpace(expected.PayloadType) != expected.PayloadType || !digestPattern.MatchString(expected.Digest) {
		return Verified{}, ErrRequest
	}
	if err := ctx.Err(); err != nil {
		return Verified{}, err
	}
	expected.PublicKey = slices.Clone(expected.PublicKey)
	verified, err := s.verifier.Verify(ctx, slices.Clone(envelope), expected)
	if err != nil {
		return Verified{}, fmt.Errorf("verify signed payload: %w", err)
	}
	if err := ctx.Err(); err != nil {
		return Verified{}, err
	}
	if verified.PayloadType != expected.PayloadType || verified.Digest != expected.Digest ||
		!digestPattern.MatchString(verified.PublicKeyDigest) || len(verified.Payload) > MaxPayloadBytes {
		return Verified{}, ErrResult
	}
	verified.Payload = slices.Clone(verified.Payload)
	return verified, nil
}
