// Package dsse implements bounded DSSE v1 PAE and Ed25519 verification. Envelope
// metadata, including keyid, never supplies a trusted key. Callers pin exact bytes.
package dsse

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"strconv"
	"strings"
	"unicode/utf8"

	app "pipeline-tool/internal/aprime/application/signature"
)

var (
	// ErrEnvelope rejects an ambiguous, malformed, unsupported or oversized envelope.
	ErrEnvelope = errors.New("dsse: invalid envelope")
	// ErrSignature means no signature verified under the EXTERNAL pinned public key.
	ErrSignature = errors.New("dsse: signature verification failed")
	// ErrBinding rejects a payload type/digest different from the trusted expectation.
	ErrBinding = errors.New("dsse: signed payload does not match expectation")
)

// Backend is a stateless implementation of the application's verification port.
// It supports multiple signatures with a 1-of-1 externally pinned Ed25519 key;
// it is not a threshold trust-bundle or key-purpose/revocation implementation.
type Backend struct{}

var _ app.Verifier = Backend{}

// ValidJSONEncoding checks JSON syntax, UTF-8/UTF-16 validity and the existing
// depth-64 bound for signed-payload codecs. Callers bound byte size separately
// and reject duplicate/ambiguous fields according to their own schema. This is
// an encoding check, not signature verification or semantic authorization.
func ValidJSONEncoding(data []byte) bool { return validUnicode(data) }

// PAE frames UTF-8 payloadType and unmodified payload according to DSSE v1.0.2.
// Byte lengths, including UTF-8 multibyte characters, are authenticated. It returns
// fresh bytes or ErrEnvelope for profile limits/invalid Unicode in the type.
func PAE(payloadType string, payload []byte) ([]byte, error) {
	if payloadType == "" || len(payloadType) > 1024 || !utf8.ValidString(payloadType) || len(payload) > app.MaxPayloadBytes {
		return nil, ErrEnvelope
	}
	header := "DSSEv1 " + strconv.Itoa(len(payloadType)) + " " + payloadType + " " + strconv.Itoa(len(payload)) + " "
	return append([]byte(header), payload...), nil
}

// Sign signs exact caller-supplied bytes with an Ed25519 Witness/fixture key.
// It neither serializes a Statement nor authorizes an outcome. The caller freezes
// bytes and controls key access/lifecycle; this is not a KMS adapter. No key bytes
// appear in returned envelopes or errors. Invalid private-key shapes fail closed.
func Sign(ctx context.Context, payloadType string, payload []byte, keyID string, key ed25519.PrivateKey) ([]byte, error) {
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	if len(key) != ed25519.PrivateKeySize || !utf8.ValidString(keyID) || len(keyID) > 1024 {
		return nil, ErrEnvelope
	}
	if !bytes.Equal(key, ed25519.NewKeyFromSeed(key[:ed25519.SeedSize])) {
		return nil, ErrEnvelope
	}
	message, err := PAE(payloadType, payload)
	if err != nil {
		return nil, err
	}
	sig := ed25519.Sign(key, message)
	if err := ctx.Err(); err != nil {
		return nil, err
	}
	return json.Marshal(struct {
		Payload     string          `json:"payload"`
		PayloadType string          `json:"payloadType"`
		Signatures  []wireSignature `json:"signatures"`
	}{base64.StdEncoding.EncodeToString(payload), payloadType, []wireSignature{{keyID, base64.StdEncoding.EncodeToString(sig)}}})
}

// wireSignature is one DSSE JSON signature entry. KeyID carries the signer's key hint and
// Signature carries the base64 bytes. Verification still depends on the public key and
// expected payload supplied by the caller.
type wireSignature struct {
	KeyID     string `json:"keyid,omitempty"`
	Signature string `json:"sig"`
}

// Verify parses the envelope once, checks real Ed25519 over exact PAE bytes and
// returns that same decoded payload. Standard and URL-safe Base64 are accepted;
// unknown fields are ignored per DSSE. Duplicate fields/case-fold aliases, null required fields,
// Unicode replacement and unbounded signature arrays are refused. keyid is ignored
// for authority: changing it cannot substitute another public key or purpose.
func (Backend) Verify(ctx context.Context, envelope []byte, expected app.Expected) (app.Verified, error) {
	if len(envelope) == 0 || len(envelope) > app.MaxEnvelopeBytes || len(expected.PublicKey) != ed25519.PublicKeySize {
		return app.Verified{}, ErrEnvelope
	}
	if err := ctx.Err(); err != nil {
		return app.Verified{}, err
	}
	if !validUnicode(envelope) {
		return app.Verified{}, ErrEnvelope
	}
	object, err := readObject(envelope, "payload", "payloadType", "signatures")
	if err != nil {
		return app.Verified{}, err
	}
	payloadType, err := textField(object, "payloadType")
	if err != nil {
		return app.Verified{}, err
	}
	encoded, err := textField(object, "payload")
	if err != nil {
		return app.Verified{}, err
	}
	payload, err := decode64(encoded)
	if err != nil || len(payload) > app.MaxPayloadBytes {
		return app.Verified{}, ErrEnvelope
	}
	message, err := PAE(payloadType, payload)
	if err != nil {
		return app.Verified{}, err
	}
	field, ok := object["signatures"]
	if !ok {
		return app.Verified{}, ErrEnvelope
	}
	signatures, err := signatureArray(field)
	if err != nil {
		return app.Verified{}, err
	}
	decoded := make([][]byte, 0, len(signatures))
	for _, raw := range signatures {
		entry, err := readObject(raw, "sig", "keyid")
		if err != nil {
			return app.Verified{}, err
		}
		if _, ok := entry["keyid"]; ok {
			if _, err := textField(entry, "keyid"); err != nil {
				return app.Verified{}, err
			}
		}
		encoded, err := textField(entry, "sig")
		if err != nil {
			return app.Verified{}, err
		}
		signature, err := decode64(encoded)
		if err != nil {
			return app.Verified{}, ErrEnvelope
		}
		decoded = append(decoded, signature)
	}
	verified := false
	for _, signature := range decoded {
		if err := ctx.Err(); err != nil {
			return app.Verified{}, err
		}
		if ed25519.Verify(ed25519.PublicKey(expected.PublicKey), message, signature) {
			verified = true
			break
		}
	}
	if !verified {
		return app.Verified{}, ErrSignature
	}
	digest := sum(payload)
	if payloadType != expected.PayloadType || digest != expected.Digest {
		return app.Verified{}, ErrBinding
	}
	return app.Verified{PayloadType: payloadType, Digest: digest, PublicKeyDigest: sum(expected.PublicKey), Payload: payload}, nil
}

func sum(data []byte) string { d := sha256.Sum256(data); return "sha256:" + hex.EncodeToString(d[:]) }

func decode64(text string) ([]byte, error) {
	if strings.ContainsAny(text, "\r\n\t ") {
		return nil, ErrEnvelope
	}
	for _, encoding := range []*base64.Encoding{base64.StdEncoding.Strict(), base64.URLEncoding.Strict(), base64.RawStdEncoding.Strict(), base64.RawURLEncoding.Strict()} {
		if decoded, err := encoding.DecodeString(text); err == nil {
			return decoded, nil
		}
	}
	return nil, ErrEnvelope
}

func readObject(data []byte, known ...string) (map[string]json.RawMessage, error) {
	decoder := json.NewDecoder(bytes.NewReader(data))
	token, err := decoder.Token()
	if err != nil || token != json.Delim('{') {
		return nil, ErrEnvelope
	}
	fields := map[string]json.RawMessage{}
	for decoder.More() {
		token, err := decoder.Token()
		if err != nil {
			return nil, ErrEnvelope
		}
		key, ok := token.(string)
		if !ok {
			return nil, ErrEnvelope
		}
		for _, name := range known {
			if key != name && strings.EqualFold(key, name) {
				return nil, ErrEnvelope
			}
		}
		if _, duplicate := fields[key]; duplicate {
			return nil, ErrEnvelope
		}
		if len(fields) >= 128 {
			return nil, ErrEnvelope
		}
		var raw json.RawMessage
		if decoder.Decode(&raw) != nil {
			return nil, ErrEnvelope
		}
		fields[key] = raw
	}
	if token, err = decoder.Token(); err != nil || token != json.Delim('}') {
		return nil, ErrEnvelope
	}
	if _, err = decoder.Token(); err != io.EOF {
		return nil, ErrEnvelope
	}
	return fields, nil
}

// signatureArray bounds the count before allocating the entire attacker array.
func signatureArray(data []byte) ([]json.RawMessage, error) {
	decoder := json.NewDecoder(bytes.NewReader(data))
	token, err := decoder.Token()
	if err != nil || token != json.Delim('[') {
		return nil, ErrEnvelope
	}
	var signatures []json.RawMessage
	for decoder.More() {
		if len(signatures) >= 64 {
			return nil, ErrEnvelope
		}
		var entry json.RawMessage
		if decoder.Decode(&entry) != nil {
			return nil, ErrEnvelope
		}
		signatures = append(signatures, entry)
	}
	if token, err = decoder.Token(); err != nil || token != json.Delim(']') {
		return nil, ErrEnvelope
	}
	if _, err = decoder.Token(); err != io.EOF || len(signatures) == 0 {
		return nil, ErrEnvelope
	}
	return signatures, nil
}

func textField(fields map[string]json.RawMessage, name string) (string, error) {
	raw, ok := fields[name]
	if !ok || len(raw) == 0 || raw[0] != '"' {
		return "", ErrEnvelope
	}
	var text string
	if json.Unmarshal(raw, &text) != nil {
		return "", ErrEnvelope
	}
	return text, nil
}

// validUnicode prevents encoding/json's replacement of malformed UTF-8 or lone
// UTF-16 surrogates. Escaped backslashes remain literal, valid surrogate pairs
// remain accepted. json.Valid supplies the surrounding JSON syntax checks.
func validUnicode(data []byte) bool {
	if !utf8.Valid(data) || !json.Valid(data) {
		return false
	}
	inString := false
	depth := 0
	for i := 0; i < len(data); i++ {
		if data[i] == '"' {
			inString = !inString
			continue
		}
		if !inString {
			switch data[i] {
			case '{', '[':
				depth++
				if depth > 64 {
					return false
				}
			case '}', ']':
				depth--
			}
		}
		if !inString || data[i] != '\\' {
			continue
		}
		i++
		if data[i] != 'u' {
			continue
		}
		value, err := strconv.ParseUint(string(data[i+1:i+5]), 16, 16)
		if err != nil {
			return false
		}
		i += 4
		if value >= 0xdc00 && value <= 0xdfff {
			return false
		}
		if value < 0xd800 || value > 0xdbff {
			continue
		}
		if i+6 >= len(data) || data[i+1] != '\\' || data[i+2] != 'u' {
			return false
		}
		low, err := strconv.ParseUint(string(data[i+3:i+7]), 16, 16)
		if err != nil || low < 0xdc00 || low > 0xdfff {
			return false
		}
		i += 6
	}
	return !inString
}
