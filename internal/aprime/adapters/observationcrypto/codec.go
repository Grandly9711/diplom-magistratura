// Package observationcrypto signs and verifies the versioned observation frame.
// It reuses the accepted DSSE backend; signing authority and trusted public-key
// selection are supplied by composition, never taken from envelope keyid.
package observationcrypto

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"io"
	"os"
	"slices"
	"sort"
	"strings"

	"pipeline-tool/internal/aprime/adapters/dsse"
	obs "pipeline-tool/internal/aprime/application/observation"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// Signer owns a Witness-only key for one process lifetime. The private key is
// cloned on construction and never appears in a payload, error or public result.
type Signer struct {
	key ed25519.PrivateKey
	id  string
}

// NewSigner validates and copies the Witness PKCS8 key selected by composition;
// a malformed key never produces a signing capability.
func NewSigner(id string, key ed25519.PrivateKey) (*Signer, error) {
	if id == "" || len(key) != ed25519.PrivateKeySize || !bytes.Equal(key, ed25519.NewKeyFromSeed(key[:32])) {
		return nil, obs.ErrInvalid
	}
	return &Signer{append(ed25519.PrivateKey(nil), key...), id}, nil
}

// Sign binds the witness key ID to the observation and signs its JSON as a DSSE payload.
// Manager names are sorted on a copy. An optional response body is bounded, checked
// against its digest and returned separately so the signed message contains its
// commitment.
func (s *Signer) Sign(ctx context.Context, message obs.Message) (obs.Signed, error) {
	if s == nil || message.KeyID != s.id {
		return obs.Signed{}, obs.ErrInvalid
	}
	message.Snapshot.Managers = append([]string(nil), message.Snapshot.Managers...)
	body := slices.Clone(message.Snapshot.ResponseBody)
	if len(body) > 1048576 || len(body) > 0 && Digest(body) != message.Snapshot.ResponseDigest {
		return obs.Signed{}, obs.ErrInvalid
	}
	message.Snapshot.ResponseBody = nil
	sort.Strings(message.Snapshot.Managers)
	payload, err := json.Marshal(message)
	if err != nil || len(payload) > obs.MaxPayloadBytes {
		return obs.Signed{}, obs.ErrInvalid
	}
	envelope, err := dsse.Sign(ctx, obs.PayloadType, payload, s.id, s.key)
	if err != nil {
		return obs.Signed{}, err
	}
	var wire struct {
		Signatures []struct {
			Signature string `json:"sig"`
		} `json:"signatures"`
	}
	if json.Unmarshal(envelope, &wire) != nil || len(wire.Signatures) != 1 {
		return obs.Signed{}, obs.ErrInvalid
	}
	signature, err := base64.StdEncoding.DecodeString(wire.Signatures[0].Signature)
	if err != nil {
		return obs.Signed{}, obs.ErrInvalid
	}
	return obs.Signed{Message: message, Payload: payload, Envelope: envelope, PayloadDigest: Digest(payload), SignatureDigest: Digest(signature), ResponseBody: body}, nil
}

// Verifier authenticates against the externally pinned Witness key. The exact
// saved payload is pinned separately from envelope decoding, then decoded once.
// Canonical v1 is this versioned struct encoding, not a JCS desired-spec digest.
type Verifier struct{}

// Verify authenticates the exact stored payload with the separately supplied witness key,
// checks the single signature's digest and reconstructs canonical JSON. A key, profile or
// byte mismatch returns ErrInvalid and an empty message.
func (Verifier) Verify(ctx context.Context, saved obs.Signed, trust obs.Trust) (obs.Message, error) {
	if len(saved.Payload) == 0 || len(saved.Payload) > obs.MaxPayloadBytes || len(saved.Envelope) > obs.MaxEnvelopeBytes || trust.Purpose != "observation_witness" || Digest(trust.PublicKey) != trust.KeyDigest || Digest(saved.Payload) != saved.PayloadDigest {
		return obs.Message{}, obs.ErrInvalid
	}
	backend := dsse.Backend{}
	verified, err := backend.Verify(ctx, saved.Envelope, sig.Expected{PublicKey: trust.PublicKey, PayloadType: obs.PayloadType, Digest: Digest(saved.Payload)})
	if err != nil || !bytes.Equal(verified.Payload, saved.Payload) {
		return obs.Message{}, obs.ErrInvalid
	}
	// Observation v1 carries exactly one Witness signature. Inspect its bytes
	// only after the accepted DSSE parser authenticated the envelope and payload.
	var frame struct {
		Signatures []struct {
			Signature string `json:"sig"`
		} `json:"signatures"`
	}
	if json.Unmarshal(saved.Envelope, &frame) != nil || len(frame.Signatures) != 1 {
		return obs.Message{}, obs.ErrInvalid
	}
	signature, e := base64.StdEncoding.Strict().DecodeString(frame.Signatures[0].Signature)
	if e != nil || Digest(signature) != saved.SignatureDigest {
		return obs.Message{}, obs.ErrInvalid
	}
	var message obs.Message
	if json.Unmarshal(verified.Payload, &message) != nil {
		return obs.Message{}, obs.ErrInvalid
	}
	canonical, err := json.Marshal(message)
	if err != nil || !bytes.Equal(canonical, verified.Payload) || message.KeyID != trust.KeyID {
		return obs.Message{}, obs.ErrInvalid
	}
	return message, nil
}

// Digest names exact bytes. It does not choose a desired-state projection.
func Digest(data []byte) string {
	value := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(value[:])
}

// ReadPrivateKey loads one bounded PKCS8 Ed25519 PEM for Witness composition.
// The function refuses other key algorithms and never includes key bytes in errors.
func ReadPrivateKey(path string) (ed25519.PrivateKey, error) {
	data, err := readFile(path, 16384)
	if err != nil {
		return nil, err
	}
	block, rest := pem.Decode(data)
	if block == nil || block.Type != "PRIVATE KEY" || len(block.Headers) != 0 || strings.TrimSpace(string(rest)) != "" {
		return nil, obs.ErrInvalid
	}
	key, err := x509.ParsePKCS8PrivateKey(block.Bytes)
	if err != nil {
		return nil, obs.ErrInvalid
	}
	ed, ok := key.(ed25519.PrivateKey)
	if !ok {
		return nil, obs.ErrInvalid
	}
	return ed, nil
}

// ReadPublicKey loads one bounded, externally configured Ed25519 PUBLIC KEY PEM.
func ReadPublicKey(path string) (ed25519.PublicKey, error) {
	data, err := readFile(path, 16384)
	if err != nil {
		return nil, err
	}
	block, rest := pem.Decode(data)
	if block == nil || block.Type != "PUBLIC KEY" || len(block.Headers) != 0 || strings.TrimSpace(string(rest)) != "" {
		return nil, obs.ErrInvalid
	}
	key, err := x509.ParsePKIXPublicKey(block.Bytes)
	if err != nil {
		return nil, obs.ErrInvalid
	}
	ed, ok := key.(ed25519.PublicKey)
	if !ok {
		return nil, obs.ErrInvalid
	}
	return ed, nil
}
func readFile(path string, limit int) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, errors.New("observation key unavailable")
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() > int64(limit) {
		return nil, obs.ErrInvalid
	}
	data, err := io.ReadAll(io.LimitReader(f, int64(limit)+1))
	if err != nil || len(data) > limit {
		return nil, obs.ErrInvalid
	}
	return data, nil
}
