// Package truststatecrypto implements the bounded canonical state codec and
// explicit operator-file root signer. It has no network, DB or key discovery.
package truststatecrypto

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"

	"pipeline-tool/internal/aprime/adapters/dsse"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

// Codec emits the same canonical KeyState profile as the offline verifier.
// Encoding/hash are not signature or status validation.
type Codec struct{}

// EncodeState serializes bounded exact typed bytes, without accepting arbitrary
// JSON or selecting a different trust domain from an envelope hint.
func (Codec) EncodeState(s offline.KeyState) ([]byte, error) {
	b, err := json.Marshal(s)
	if err != nil || len(b) == 0 || len(b) > 8192 {
		return nil, pub.ErrPublication
	}
	return b, nil
}

// Digest names exact public payload/envelope/root bytes, never a trusted label.
func (Codec) Digest(b []byte) string {
	d := sha256.Sum256(b)
	return "sha256:" + hex.EncodeToString(d[:])
}

// Signer owns a copied Ed25519 domain root for one explicit publisher process.
// This is trusted operator file custody, not a KMS/HSM or compromise boundary.
type Signer struct{ key ed25519.PrivateKey }

// NewSigner requires actual public/private correspondence to the external root
// and root digest; no DB key/ref or envelope keyid can choose this capability.
func NewSigner(key ed25519.PrivateKey, root []byte, rootDigest string) (*Signer, error) {
	if len(key) != ed25519.PrivateKeySize || !bytes.Equal(key, ed25519.NewKeyFromSeed(key[:32])) || len(root) != 32 || !bytes.Equal(key.Public().(ed25519.PublicKey), root) || (Codec{}).Digest(root) != rootDigest {
		return nil, pub.ErrPublication
	}
	return &Signer{bytes.Clone(key)}, nil
}

// SignState signs exactly the committed canonical deny payload. A second local
// deny-only check prevents accidental use for active issuance; authority and
// source/currentness are independently checked by the application and store.
func (s *Signer) SignState(ctx context.Context, payload []byte) ([]byte, error) {
	var state offline.KeyState
	if s == nil || len(payload) == 0 || len(payload) > 8192 || json.Unmarshal(payload, &state) != nil || state.Version != offline.StateVersion || (state.Status != "revoked" && state.Status != "suspected") {
		return nil, pub.ErrPublication
	}
	canonical, err := (Codec{}).EncodeState(state)
	if err != nil || !bytes.Equal(canonical, payload) {
		return nil, pub.ErrPublication
	}
	return dsse.Sign(ctx, offline.StatePayloadType, bytes.Clone(payload), "", s.key)
}
