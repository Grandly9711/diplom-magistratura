package podoutcomeverify

import (
	"context"
	"io"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/outcomehybrid"
	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"
)

// WriteDelegationInput emits the binding an offline root can authorize after an
// operator identifies the exact authority file and the intended signer key.
func WriteDelegationInput(authority, signer string, dst io.Writer) error {
	if dst == nil {
		return verify.ErrVerification
	}
	document, err := file(authority, 16384)
	if err != nil {
		return err
	}
	key, err := file(signer, 4096)
	if err != nil {
		return err
	}
	message, err := outcomehybrid.DelegationInput(outcomecrypto.Digest(document), key)
	if err != nil {
		return err
	}
	_, err = dst.Write(message)
	return err
}

// WriteSigningInput releases the exact pre-authentication encoding for external
// signing only after the original report passes the full historical v2 check.
func WriteSigningInput(ctx context.Context, config, expected, envelope string, dst io.Writer) error {
	if dst == nil {
		return verify.ErrVerification
	}
	c, err := ReadConfig(config)
	if err != nil || c.Version != Version {
		return verify.ErrVerification
	}
	raw, err := ReadEnvelope(envelope)
	if err != nil {
		return err
	}
	if _, err := verifyAt(ctx, c, expected, raw); err != nil {
		return err
	}
	message, err := outcomehybrid.SigningInput(raw)
	if err != nil {
		return err
	}
	_, err = dst.Write(message)
	return err
}

// WriteCosigned exports a separate envelope. The original database receipt and
// its digest still identify the original envelope. Only public inputs enter here.
func WriteCosigned(ctx context.Context, config, expected, envelope, signature string, dst io.Writer) error {
	if dst == nil {
		return verify.ErrVerification
	}
	c, err := ReadConfig(config)
	if err != nil || c.Version != outcomehybrid.Profile {
		return verify.ErrVerification
	}
	raw, err := ReadEnvelope(envelope)
	if err != nil {
		return err
	}
	sig, err := file(signature, outcomehybrid.SignatureSize)
	if err != nil {
		return err
	}
	candidate, err := outcomehybrid.Attach(raw, sig)
	if err != nil {
		return err
	}
	if _, err := verifyAt(ctx, c, expected, candidate); err != nil {
		return err
	}
	_, err = dst.Write(candidate)
	return err
}
