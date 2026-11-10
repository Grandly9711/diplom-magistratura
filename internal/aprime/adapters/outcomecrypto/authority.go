// Package outcomecrypto authenticates the separately rooted outcome policy.
// It has no KMS/private outcome key or network lookup capability.
package outcomecrypto

import (
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	pod "pipeline-tool/internal/aprime/application/podoutcome"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// Verifier accepts one canonical root-signed v1 policy and exact P-256 PKIX SPKI.
// Envelope keyid never selects a root. Scope/purpose/time/current registry/floors
// are checked by the application after this actual signature verification.
type Verifier struct{}

// VerifyAuthority verifies exact envelope/payload/root pins before interpreting
// policy. The returned Policy comes from those same authenticated bytes; unknown
// fields, duplicate aliases, wrong SPKI/algorithm or malformed encoding refuse.
func (Verifier) VerifyAuthority(ctx context.Context, envelope []byte, anchor freeze.Anchor) (freeze.Authority, error) {
	return verifyAuthority(ctx, envelope, anchor, freeze.AuthorityPayloadType)
}

// PodVerifier authenticates only the explicitly versioned v2 outcome policy.
// It cannot reinterpret a v1 policy or select a root from an envelope key hint.
type PodVerifier struct{}

// VerifyAuthority shares the strict crypto/codec primitive with v1 while fixing
// a distinct authenticated media type. The application enforces all v2 claims.
func (PodVerifier) VerifyAuthority(ctx context.Context, envelope []byte, anchor freeze.Anchor) (freeze.Authority, error) {
	return verifyAuthority(ctx, envelope, anchor, pod.AuthorityPayloadType)
}

func verifyAuthority(ctx context.Context, envelope []byte, anchor freeze.Anchor, payloadType string) (freeze.Authority, error) {
	if len(envelope) == 0 || len(envelope) > 16384 || Digest(envelope) != anchor.BundleDigest || len(anchor.RootPublicKey) != 32 || Digest(anchor.RootPublicKey) != anchor.RootKeyDigest {
		return freeze.Authority{}, freeze.ErrFreeze
	}
	var frame struct {
		Payload string `json:"payload"`
	}
	if json.Unmarshal(envelope, &frame) != nil {
		return freeze.Authority{}, freeze.ErrFreeze
	}
	payload, err := base64.StdEncoding.Strict().DecodeString(frame.Payload)
	if err != nil || base64.StdEncoding.EncodeToString(payload) != frame.Payload || len(payload) > 8192 {
		return freeze.Authority{}, freeze.ErrFreeze
	}
	verified, err := (dsse.Backend{}).Verify(ctx, envelope, sig.Expected{PayloadType: payloadType, Digest: Digest(payload), PublicKey: anchor.RootPublicKey})
	if err != nil {
		return freeze.Authority{}, freeze.ErrFreeze
	}
	var policy freeze.Policy
	if strictjson.Decode(verified.Payload, &policy, 8192) != nil {
		return freeze.Authority{}, freeze.ErrFreeze
	}
	canonical, err := json.Marshal(policy)
	if err != nil || !bytes.Equal(canonical, verified.Payload) || policy.Algorithm != freeze.Algorithm || Digest(policy.PublicKeySPKI) != policy.PublicKeyDigest {
		return freeze.Authority{}, freeze.ErrFreeze
	}
	key, err := x509.ParsePKIXPublicKey(policy.PublicKeySPKI)
	pub, ok := key.(*ecdsa.PublicKey)
	if err != nil || !ok || pub.Curve != elliptic.P256() || !pub.Curve.IsOnCurve(pub.X, pub.Y) || ctx.Err() != nil {
		return freeze.Authority{}, freeze.ErrFreeze
	}
	encoded, err := x509.MarshalPKIXPublicKey(pub)
	if err != nil || !bytes.Equal(encoded, policy.PublicKeySPKI) {
		return freeze.Authority{}, freeze.ErrFreeze
	}
	return freeze.Authority{Policy: policy, BundleDigest: anchor.BundleDigest, RootKeyDigest: anchor.RootKeyDigest}, nil
}

// Digest names exact public bytes, including the whole signed policy envelope.
func Digest(data []byte) string {
	sum := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(sum[:])
}
