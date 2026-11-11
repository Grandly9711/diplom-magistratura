package outcomecrypto

import (
	"bytes"
	"context"
	"encoding/json"
	"slices"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// AuthenticateEnvelope retains decoded opaque payload bytes, then uses the
// existing ECDSA verifier to authenticate and compare exactly those bytes. No
// Statement decoding or payload reserialization occurs here. Returned bytes are
// the same buffer explicitly compared to the authenticated frame, never fetched
// from a second semantic parse or selected by an envelope's keyid hint.
func (v Verifier) AuthenticateEnvelope(ctx context.Context, a freeze.Authority, envelope []byte) (offline.Material, error) {
	frame, err := dsse.DecodeFrame(envelope)
	if err != nil {
		return offline.Material{}, offline.ErrVerification
	}
	pae, err := dsse.PAE(frame.PayloadType, frame.Payload)
	if err != nil {
		return offline.Material{}, offline.ErrVerification
	}
	c := freeze.Candidate{Payload: frame.Payload, PayloadDigest: Digest(frame.Payload), SigningInputDigest: Digest(pae), Authority: a}
	if v.VerifyEnvelope(ctx, c, envelope) != nil || ctx.Err() != nil {
		return offline.Material{}, offline.ErrVerification
	}
	return offline.Material{Payload: slices.Clone(frame.Payload), PayloadType: frame.PayloadType, PayloadDigest: c.PayloadDigest, SigningInputDigest: c.SigningInputDigest, EnvelopeDigest: Digest(envelope)}, nil
}

// VerifyState authenticates an externally pinned root-signed status snapshot
// before decoding its canonical one-key v1 document. It verifies the root digest
// and actual signature, not a DB valid label. Time/status/purpose/floors and exact
// authority/Witness correspondence remain application checks; failure is zero.
func (Verifier) VerifyState(ctx context.Context, envelope []byte, anchor offline.StateAnchor) (offline.KeyState, error) {
	if len(envelope) == 0 || len(envelope) > 16384 || Digest(envelope) != anchor.EnvelopeDigest || len(anchor.RootPublicKey) != 32 || Digest(anchor.RootPublicKey) != anchor.RootKeyDigest {
		return offline.KeyState{}, offline.ErrVerification
	}
	frame, err := dsse.DecodeFrame(envelope)
	if err != nil || len(frame.Payload) == 0 || len(frame.Payload) > 8192 {
		return offline.KeyState{}, offline.ErrVerification
	}
	verified, err := (dsse.Backend{}).Verify(ctx, envelope, sig.Expected{PublicKey: anchor.RootPublicKey, PayloadType: offline.StatePayloadType, Digest: Digest(frame.Payload)})
	if err != nil {
		return offline.KeyState{}, offline.ErrVerification
	}
	var state offline.KeyState
	if strictjson.Decode(verified.Payload, &state, 8192) != nil {
		return offline.KeyState{}, offline.ErrVerification
	}
	canonical, err := json.Marshal(state)
	if err != nil || !bytes.Equal(canonical, verified.Payload) || ctx.Err() != nil {
		return offline.KeyState{}, offline.ErrVerification
	}
	return state, nil
}
