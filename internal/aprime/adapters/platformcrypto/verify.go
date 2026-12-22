// Package platformcrypto verifies exact platform-qualification DSSE bytes under
// an external Ed25519 root, then applies the closed v1 DTO codec. It selects no
// authority from envelope hints and performs no file, database or Kubernetes I/O.
package platformcrypto

import (
	"context"
	"crypto/sha256"
	"encoding/hex"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// Verifier authenticates the platform qualification envelope with the independently
// pinned Ed25519 root. It checks the DSSE payload type and digest, then decodes the
// closed document schema. The qualification service evaluates that authenticated
// document's target and validity.
type Verifier struct{}

// Verify authenticates the exact independently pinned payload before parsing its
// semantics. Hash, encoding, key or profile mismatch yields an entirely zero result.
func (Verifier) Verify(ctx context.Context, envelope []byte, b q.Binding, a q.Anchor) (q.Decoded, error) {
	if len(envelope) == 0 || len(envelope) > q.MaxEnvelopeBytes {
		return q.Decoded{}, q.ErrSignature
	}
	verified, err := (dsse.Backend{}).Verify(ctx, envelope, sig.Expected{PayloadType: q.PayloadType, Digest: b.PayloadDigest, PublicKey: a.PublicKey})
	if err != nil || len(verified.Payload) > 65536 || verified.PublicKeyDigest != a.PublicKeyDigest {
		return q.Decoded{}, q.ErrSignature
	}
	var document q.Document
	if strictjson.Decode(verified.Payload, &document, 65536) != nil {
		return q.Decoded{}, q.ErrSignature
	}
	h := sha256.Sum256(envelope)
	return q.Decoded{Document: document, PayloadDigest: verified.Digest, EnvelopeDigest: "sha256:" + hex.EncodeToString(h[:]), PublicKeyDigest: verified.PublicKeyDigest}, nil
}
