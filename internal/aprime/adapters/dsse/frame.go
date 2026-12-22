package dsse

import (
	app "pipeline-tool/internal/aprime/application/signature"
)

// Frame is detached bounded DSSE wire data, not authenticated claims. Algorithm
// adapters must verify its exact Payload/Type before interpreting those bytes.
// Hints must never choose a trusted key or authority.
type Frame struct {
	PayloadType string
	Payload     []byte
	Signatures  []Signature
}

// Signature holds the optional key ID and the decoded signature bytes of one DSSE frame
// entry. The key ID is supplied by the envelope producer. The verifier must authenticate
// the bytes against the independently enrolled key for the required algorithm.
type Signature struct {
	KeyID string
	Bytes []byte
}

// DecodeFrame uses the existing Unicode/alias/duplicate/depth/size rules and
// standard or URL-safe base64. It performs no signature or semantic check and
// returns no partial frame on malformed/ambiguous input.
func DecodeFrame(envelope []byte) (Frame, error) {
	if len(envelope) == 0 || len(envelope) > app.MaxEnvelopeBytes || !validUnicode(envelope) {
		return Frame{}, ErrEnvelope
	}
	o, err := readObject(envelope, "payload", "payloadType", "signatures")
	if err != nil {
		return Frame{}, err
	}
	t, err := textField(o, "payloadType")
	if err != nil {
		return Frame{}, err
	}
	encoded, err := textField(o, "payload")
	if err != nil {
		return Frame{}, err
	}
	payload, err := decode64(encoded)
	if err != nil || len(payload) > app.MaxPayloadBytes {
		return Frame{}, ErrEnvelope
	}
	if _, err = PAE(t, payload); err != nil {
		return Frame{}, err
	}
	raw, ok := o["signatures"]
	if !ok {
		return Frame{}, ErrEnvelope
	}
	list, err := signatureArray(raw)
	if err != nil {
		return Frame{}, err
	}
	result := Frame{PayloadType: t, Payload: payload}
	for _, raw := range list {
		v, err := readObject(raw, "sig", "keyid")
		if err != nil {
			return Frame{}, err
		}
		hint := ""
		if _, ok := v["keyid"]; ok {
			hint, err = textField(v, "keyid")
			if err != nil {
				return Frame{}, err
			}
		}
		b, err := textField(v, "sig")
		if err != nil {
			return Frame{}, err
		}
		signature, err := decode64(b)
		if err != nil {
			return Frame{}, err
		}
		result.Signatures = append(result.Signatures, Signature{hint, signature})
	}
	return result, nil
}
