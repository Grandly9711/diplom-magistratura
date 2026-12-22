package observationcrypto

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/json"

	"pipeline-tool/internal/aprime/adapters/dsse"
	obs "pipeline-tool/internal/aprime/application/observation"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// PodSigner owns a detached Witness key only for the explicit Pod protocol.
// It signs canonical new frames; it never selects expected authority or verdicts.
type PodSigner struct {
	key ed25519.PrivateKey
	id  string
}

// NewPodSigner checks PKCS8 Ed25519 consistency just like the old signer but
// returns a different capability with a fixed, different DSSE payload type.
func NewPodSigner(id string, key ed25519.PrivateKey) (*PodSigner, error) {
	if id == "" || len(key) != ed25519.PrivateKeySize || !bytes.Equal(key, ed25519.NewKeyFromSeed(key[:32])) {
		return nil, pod.ErrProof
	}
	return &PodSigner{bytes.Clone(key), id}, nil
}

// Sign freezes the exact bounded bytes. Raw API responses remain private proof
// content; only a small database receipt is printed by Witness composition.
func (s *PodSigner) Sign(ctx context.Context, m pod.Message) (pod.Signed, error) {
	if s == nil || m.Version != pod.Version || m.KeyID != s.id {
		return pod.Signed{}, pod.ErrProof
	}
	payload, err := json.Marshal(m)
	if err != nil || len(payload) == 0 || len(payload) > pod.MaxPayloadBytes {
		return pod.Signed{}, pod.ErrProof
	}
	envelope, err := dsse.Sign(ctx, pod.PayloadType, payload, s.id, s.key)
	if err != nil || len(envelope) > pod.MaxEnvelopeBytes {
		return pod.Signed{}, pod.ErrProof
	}
	return pod.Signed{Payload: payload, Envelope: envelope, PayloadDigest: Digest(payload)}, nil
}

// PodVerifier authenticates original new-profile DSSE bytes before decoding.
// A legacy observation/envelope, aliased/unknown/duplicate field, noncanonical
// time/base64/null or mismatch to the separately retained key returns zero.
type PodVerifier struct{}

// PodEnvelopeDigest bounds and hashes the exact separately verified envelope.
// It supplies no signature decision and never canonicalizes the signed bytes.
func (PodVerifier) PodEnvelopeDigest(s pod.Signed) (string, error) {
	if len(s.Payload) == 0 || len(s.Payload) > pod.MaxPayloadBytes || len(s.Envelope) == 0 || len(s.Envelope) > pod.MaxEnvelopeBytes || Digest(s.Payload) != s.PayloadDigest {
		return "", pod.ErrProof
	}
	return Digest(s.Envelope), nil
}

// Verify authenticates a bounded Pod observation envelope using the independently
// supplied witness key and purpose. It checks the stored payload digest, exact canonical
// JSON, protocol version and key ID before returning the decoded message.
func (PodVerifier) Verify(ctx context.Context, s pod.Signed, t obs.Trust) (pod.Message, error) {
	if len(s.Payload) == 0 || len(s.Payload) > pod.MaxPayloadBytes || len(s.Envelope) == 0 || len(s.Envelope) > pod.MaxEnvelopeBytes || t.Purpose != "observation_witness" || len(t.PublicKey) != 32 || Digest(t.PublicKey) != t.KeyDigest || Digest(s.Payload) != s.PayloadDigest {
		return pod.Message{}, pod.ErrProof
	}
	verified, err := (dsse.Backend{}).Verify(ctx, s.Envelope, sig.Expected{PayloadType: pod.PayloadType, Digest: s.PayloadDigest, PublicKey: t.PublicKey})
	if err != nil || !bytes.Equal(verified.Payload, s.Payload) {
		return pod.Message{}, pod.ErrProof
	}
	var message pod.Message
	if json.Unmarshal(verified.Payload, &message) != nil {
		return pod.Message{}, pod.ErrProof
	}
	canonical, err := json.Marshal(message)
	if err != nil || !bytes.Equal(canonical, verified.Payload) || message.Version != pod.Version || message.KeyID != t.KeyID {
		return pod.Message{}, pod.ErrProof
	}
	return message, nil
}
