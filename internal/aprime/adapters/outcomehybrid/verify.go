// Package outcomehybrid verifies the two signatures of an explicitly enrolled
// Pod outcome. The enrollment is public operator input, outside the candidate.
package outcomehybrid

import (
	"bytes"
	"context"
	"crypto/sha256"
	"crypto/x509/pkix"
	"encoding/asn1"
	"encoding/hex"
	"errors"
	"strings"

	"github.com/cloudflare/circl/sign/mldsa/mldsa44"
	"pipeline-tool/internal/aprime/adapters/dsse"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

// Profile requires both the existing Pod v2 verifier and an ML-DSA-44 signer.
const Profile = "aprime-pod-outcome-consumer/p256-mldsa44/v1"

const delegationType = "application/vnd.aprime.pod-outcome.mldsa44-delegation.v1"

// SignatureSize is the FIPS 204 ML-DSA-44 wire size used by this profile.
const SignatureSize = mldsa44.SignatureSize

var errTrust = errors.New("ML-DSA-44 outcome enrollment or signature rejected")

// Enrollment is the operator's public authorization for an additional ML-DSA-44 outcome
// signer. RootSPKI and SignerSPKI are separate DER-encoded public keys. Delegation is the
// root's raw signature over [DelegationInput], which binds the signer to the digest of
// the classical authority document. [New] requires that digest independently of the
// candidate outcome.
type Enrollment struct {
	RootSPKI, SignerSPKI, Delegation []byte
}

func publicKey(der []byte) (*mldsa44.PublicKey, error) {
	var spki struct {
		Algorithm pkix.AlgorithmIdentifier
		PublicKey asn1.BitString
	}
	rest, err := asn1.Unmarshal(der, &spki)
	oid := asn1.ObjectIdentifier{2, 16, 840, 1, 101, 3, 4, 3, 17}
	if err != nil || len(rest) != 0 || !spki.Algorithm.Algorithm.Equal(oid) || len(spki.Algorithm.Parameters.FullBytes) != 0 || spki.PublicKey.BitLength != 8*mldsa44.PublicKeySize {
		return nil, errTrust
	}
	canonical, err := asn1.Marshal(spki)
	if err != nil || !bytes.Equal(canonical, der) {
		return nil, errTrust
	}
	var key mldsa44.PublicKey
	if key.UnmarshalBinary(spki.PublicKey.Bytes) != nil {
		return nil, errTrust
	}
	return &key, nil
}

// DelegationInput returns the exact bytes that an offline ML-DSA root signs
// to authorize one signer for a specific classical authority document. That
// document already fixes the outcome purpose, scope, validity and revision.
func DelegationInput(authorityDigest string, signerSPKI []byte) ([]byte, error) {
	raw, ok := strings.CutPrefix(authorityDigest, "sha256:")
	hash, err := hex.DecodeString(raw)
	if !ok || err != nil || len(hash) != sha256.Size || hex.EncodeToString(hash) != raw {
		return nil, errTrust
	}
	if _, err := publicKey(signerSPKI); err != nil {
		return nil, err
	}
	signer := sha256.Sum256(signerSPKI)
	body := authorityDigest + "\nsha256:" + hex.EncodeToString(signer[:]) + "\n"
	return dsse.PAE(delegationType, []byte(body))
}

// Verifier authenticates a Pod outcome under both the enrolled classical authority and
// its delegated ML-DSA-44 signer. Construct it with [New] after supplying the external
// enrollment. [Verifier.AuthenticateEnvelope] returns the classical material only after
// the additional signature verifies over the same DSSE payload type and bytes.
type Verifier struct {
	classical       offline.Envelopes
	signer          *mldsa44.PublicKey
	authorityDigest string
}

// New verifies the root delegation before the caller can open a candidate.
// The resulting verifier owns a decoded public key and the exact scope digest.
func New(e Enrollment, authorityDigest string, classical offline.Envelopes) (*Verifier, error) {
	if classical == nil || len(e.Delegation) != SignatureSize || bytes.Equal(e.RootSPKI, e.SignerSPKI) {
		return nil, errTrust
	}
	root, err := publicKey(e.RootSPKI)
	if err != nil {
		return nil, err
	}
	message, err := DelegationInput(authorityDigest, e.SignerSPKI)
	if err != nil || !mldsa44.Verify(root, message, nil, e.Delegation) {
		return nil, errTrust
	}
	signer, err := publicKey(e.SignerSPKI)
	if err != nil {
		return nil, err
	}
	return &Verifier{classical: classical, signer: signer, authorityDigest: authorityDigest}, nil
}

// AuthenticateEnvelope first authenticates the unchanged original Statement
// under the classical policy. It then requires two signatures in the frame and
// a valid ML-DSA-44 signature over those same DSSE PAE bytes, with empty ML-DSA
// context. A missing, corrupt or foreign co-signature returns no material.
func (v *Verifier) AuthenticateEnvelope(ctx context.Context, a freeze.Authority, envelope []byte) (offline.Material, error) {
	if v == nil || v.signer == nil || a.BundleDigest != v.authorityDigest || ctx.Err() != nil {
		return offline.Material{}, errTrust
	}
	material, err := v.classical.AuthenticateEnvelope(ctx, a, envelope)
	if err != nil {
		return offline.Material{}, err
	}
	frame, err := dsse.DecodeFrame(envelope)
	if err != nil || len(frame.Signatures) != 2 {
		return offline.Material{}, errTrust
	}
	message, err := dsse.PAE(material.PayloadType, material.Payload)
	if err != nil {
		return offline.Material{}, errTrust
	}
	for _, sig := range frame.Signatures {
		if len(sig.Bytes) == SignatureSize && mldsa44.Verify(v.signer, message, nil, sig.Bytes) && ctx.Err() == nil {
			return material, nil
		}
	}
	return offline.Material{}, errTrust
}
