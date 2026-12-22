package outcomehybrid

import (
	"encoding/json"

	"pipeline-tool/internal/aprime/adapters/dsse"
)

// SigningInput derives the DSSE message of a single-signature envelope. The
// caller authenticates the classical evidence before releasing bytes to a signer.
func SigningInput(original []byte) ([]byte, error) {
	frame, err := dsse.DecodeFrame(original)
	if err != nil || len(frame.Signatures) != 1 {
		return nil, errTrust
	}
	return dsse.PAE(frame.PayloadType, frame.Payload)
}

// Attach appends a raw co-signature to an existing, structurally valid frame.
// The caller verifies the candidate under the required profile before export.
// Keep all original outer fields and the exact authenticated payload.
func Attach(original, signature []byte) ([]byte, error) {
	if _, err := SigningInput(original); err != nil || len(signature) != SignatureSize {
		return nil, errTrust
	}
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(original, &fields); err != nil {
		return nil, errTrust
	}
	var signatures []json.RawMessage
	if err := json.Unmarshal(fields["signatures"], &signatures); err != nil {
		return nil, errTrust
	}
	entry, err := json.Marshal(struct {
		Signature []byte `json:"sig"`
	}{signature})
	if err != nil {
		return nil, err
	}
	fields["signatures"], err = json.Marshal(append(signatures, entry))
	if err != nil {
		return nil, err
	}
	return json.Marshal(fields)
}
