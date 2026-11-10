package outcomecrypto

import (
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"

	"pipeline-tool/internal/aprime/adapters/dsse"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	signing "pipeline-tool/internal/aprime/application/outcomesign"
	pod "pipeline-tool/internal/aprime/application/podoutcome"
)

// BuildEnvelope accepts only a v2-authority candidate already derived by the
// typed Pod checks. It wraps the provider DER over exact stored PAE, never JSON
// regenerated for signing, and returns nothing unless actual ECDSA verifies.
func (v PodVerifier) BuildEnvelope(ctx context.Context, c freeze.Candidate, signature []byte) ([]byte, error) {
	if c.Authority.Policy.Version != pod.AuthorityVersion || c.Authority.Policy.PredicateType != pod.PredicateType {
		return nil, signing.ErrSigning
	}
	return (Verifier{}).BuildEnvelope(ctx, c, signature)
}

// VerifyEnvelope adds an explicit v2 policy boundary to the shared exact P-256
// primitive. It verifies raw bytes; semantic CI/currentness checks stay with
// PodService and cannot be replaced by a database accepted label or keyid hint.
func (PodVerifier) VerifyEnvelope(ctx context.Context, c freeze.Candidate, envelope []byte) error {
	if c.Authority.Policy.Version != pod.AuthorityVersion || c.Authority.Policy.PredicateType != pod.PredicateType {
		return signing.ErrSigning
	}
	return (Verifier{}).VerifyEnvelope(ctx, c, envelope)
}

// BuildEnvelope wraps the KMS's ASN.1 DER signature around the exact frozen
// Statement. It verifies the resulting ECDSA/DSSE envelope before returning any
// bytes; there is no local private outcome key or reserialization of payload.
func (v Verifier) BuildEnvelope(ctx context.Context, c freeze.Candidate, signature []byte) ([]byte, error) {
	if len(signature) < 8 || len(signature) > 80 || ctx.Err() != nil {
		return nil, signing.ErrSigning
	}
	frame, err := json.Marshal(struct {
		Payload     string `json:"payload"`
		PayloadType string `json:"payloadType"`
		Signatures  []struct {
			KeyID string `json:"keyid"`
			Sig   string `json:"sig"`
		} `json:"signatures"`
	}{base64.StdEncoding.EncodeToString(c.Payload), freeze.PayloadType, []struct {
		KeyID string `json:"keyid"`
		Sig   string `json:"sig"`
	}{{c.Authority.Policy.KeyID, base64.StdEncoding.EncodeToString(signature)}}})
	if err != nil || v.VerifyEnvelope(ctx, c, frame) != nil {
		return nil, signing.ErrSigning
	}
	return frame, nil
}

// VerifyEnvelope authenticates exact DSSE PAE with the externally verified
// policy's P-256 SPKI, ignoring keyid for trust. It compares the SAME verified
// payload to retained frozen bytes/digests. Unknown DSSE metadata is allowed;
// aliases, duplicates, wrong type/bytes/key/DER or cancellation return failure.
func (Verifier) VerifyEnvelope(ctx context.Context, c freeze.Candidate, envelope []byte) error {
	if ctx.Err() != nil || c.Authority.Policy.Purpose != freeze.Purpose || c.Authority.Policy.Algorithm != freeze.Algorithm || Digest(c.Authority.Policy.PublicKeySPKI) != c.Authority.Policy.PublicKeyDigest {
		return signing.ErrSigning
	}
	key, err := x509.ParsePKIXPublicKey(c.Authority.Policy.PublicKeySPKI)
	pub, ok := key.(*ecdsa.PublicKey)
	if err != nil || !ok || pub.Curve != elliptic.P256() {
		return signing.ErrSigning
	}
	frame, err := dsse.DecodeFrame(envelope)
	if err != nil {
		return signing.ErrSigning
	}
	pae, err := dsse.PAE(frame.PayloadType, frame.Payload)
	if err != nil {
		return signing.ErrSigning
	}
	hash := sha256.Sum256(pae)
	valid := false
	for _, signature := range frame.Signatures {
		if ecdsa.VerifyASN1(pub, hash[:], signature.Bytes) {
			valid = true
			break
		}
	}
	if !valid || ctx.Err() != nil || frame.PayloadType != freeze.PayloadType || !bytes.Equal(frame.Payload, c.Payload) || Digest(frame.Payload) != c.PayloadDigest || Digest(pae) != c.SigningInputDigest {
		return signing.ErrSigning
	}
	return nil
}
