package observationcrypto

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/base64"
	"encoding/json"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	obs "pipeline-tool/internal/aprime/application/observation"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// TrustPayloadType separates an operator-signed Witness trust anchor from an
// observation. Root and Witness keys are supplied through different files.
const TrustPayloadType = "application/vnd.aprime.witness-trust.v1+json"

// TrustDocument is the bounded offline one-Witness trust profile. Composition
// pins the whole envelope digest externally and verifies its operator signature;
// database rows never select a root or extend validity/authority.
type TrustDocument struct {
	Version   string    `json:"version"`
	KeyID     string    `json:"keyId"`
	Purpose   string    `json:"purpose"`
	PublicKey string    `json:"publicKey"`
	Epoch     int64     `json:"epoch"`
	NotBefore time.Time `json:"notBefore"`
	NotAfter  time.Time `json:"notAfter"`
}

// ReadTrust loads an externally digest-pinned, root-signed DSSE bundle. One
// canonical document is accepted; unknown fields, duplicate aliases, malformed
// keys and observation envelopes fail before a runtime capability is created.
func ReadTrust(ctx context.Context, path, envelopeDigest string, root ed25519.PublicKey) (obs.Trust, error) {
	data, err := readFile(path, 16384)
	if err != nil {
		return obs.Trust{}, obs.ErrContext
	}
	return (Verifier{}).VerifyTrust(ctx, data, envelopeDigest, root)
}

// VerifyTrust applies the same actual root/byte/canonical profile checks to an
// already captured public bundle, without file or network I/O. Offline consumers
// supply its digest/root externally; key state and time are checked at use time.
func (Verifier) VerifyTrust(ctx context.Context, data []byte, envelopeDigest string, root []byte) (obs.Trust, error) {
	if len(data) == 0 || len(data) > 16384 || Digest(data) != envelopeDigest || len(root) != ed25519.PublicKeySize {
		return obs.Trust{}, obs.ErrContext
	}
	var wire struct {
		Payload string `json:"payload"`
	}
	if json.Unmarshal(data, &wire) != nil {
		return obs.Trust{}, obs.ErrContext
	}
	payload, err := base64.StdEncoding.Strict().DecodeString(wire.Payload)
	if err != nil {
		return obs.Trust{}, obs.ErrContext
	}
	verified, err := (dsse.Backend{}).Verify(ctx, data, sig.Expected{PublicKey: root, PayloadType: TrustPayloadType, Digest: Digest(payload)})
	if err != nil {
		return obs.Trust{}, obs.ErrContext
	}
	var doc TrustDocument
	if json.Unmarshal(verified.Payload, &doc) != nil {
		return obs.Trust{}, obs.ErrContext
	}
	canonical, err := json.Marshal(doc)
	if err != nil || !bytes.Equal(canonical, verified.Payload) || doc.Version != "aprime-witness-trust/v1" || doc.Purpose != "observation_witness" || doc.Epoch < 1 || doc.NotBefore.IsZero() || !doc.NotAfter.After(doc.NotBefore) {
		return obs.Trust{}, obs.ErrContext
	}
	key, err := base64.StdEncoding.Strict().DecodeString(doc.PublicKey)
	if err != nil || len(key) != ed25519.PublicKeySize || base64.StdEncoding.EncodeToString(key) != doc.PublicKey {
		return obs.Trust{}, obs.ErrContext
	}
	return obs.Trust{KeyID: doc.KeyID, Purpose: doc.Purpose, BundleDigest: envelopeDigest, KeyDigest: Digest(key), PublicKey: key, Epoch: doc.Epoch, NotBefore: doc.NotBefore.UTC(), NotAfter: doc.NotAfter.UTC()}, nil
}
