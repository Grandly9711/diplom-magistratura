package outcomecrypto

import (
	"context"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	shared "pipeline-tool/internal/aprime/application/outcomeverify"
	pod "pipeline-tool/internal/aprime/application/podoutcome"
)

// AuthenticateEnvelope fixes the explicit v2 policy boundary before reusing
// exact-PAE P256 authentication. It returns the SAME original payload bytes,
// before any Statement decode, without selecting a key by keyid or DB label.
func (PodVerifier) AuthenticateEnvelope(ctx context.Context, a freeze.Authority, envelope []byte) (shared.Material, error) {
	if a.Policy.Version != pod.AuthorityVersion || a.Policy.PredicateType != pod.PredicateType {
		return shared.Material{}, shared.ErrVerification
	}
	return (Verifier{}).AuthenticateEnvelope(ctx, a, envelope)
}
