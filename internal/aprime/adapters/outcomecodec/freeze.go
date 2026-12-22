package outcomecodec

import (
	"bytes"
	"encoding/json"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	preparation "pipeline-tool/internal/aprime/application/outcomepreparation"
)

// attestationPredicate extends the prepared absence predicate with the outcome signing
// authority, its authorization envelope and a fixed issue time. These fields become part
// of the exact payload frozen for later signing.
type attestationPredicate struct {
	predicate
	OutcomeAuthority  freeze.Authority `json:"outcomeAuthority"`
	AuthorityEnvelope []byte           `json:"authorityEnvelope"`
	IssuedAt          time.Time        `json:"issuedAt"`
}

// EncodeFrozen changes the preparation predicate only after newly verified
// proof and rooted authority reach this codec. It serializes the fixed proposal
// (or existing payload's) informational issuedAt and exact public authority, and
// computes SHA-256(DSSE PAE(payloadType,payload)) separately from payload digest.
// No signature, persistence acknowledgement or KMS permission is produced here.
func (Codec) EncodeFrozen(material preparation.Material, authority freeze.Authority, envelope []byte, issuedAt time.Time) (freeze.Candidate, error) {
	if material.PayloadType != preparation.PayloadType || material.PredicateType != preparation.PredicateType || material.Digest != hash(material.Statement) || len(material.Statement) == 0 || len(material.Statement) > freeze.MaxPayloadBytes || authority.BundleDigest != hash(envelope) {
		return freeze.Candidate{}, freeze.ErrFreeze
	}
	var prior statement
	if strictjson.Decode(material.Statement, &prior, freeze.MaxPayloadBytes) != nil || prior.Type != "https://in-toto.io/Statement/v1" || prior.PredicateType != preparation.PredicateType || prior.Predicate.Verdict != "reconciled_absent" || prior.Predicate.ObservedState != "currently_absent" || prior.Predicate.EffectHistory != "unknown" {
		return freeze.Candidate{}, freeze.ErrFreeze
	}
	canonical, err := json.Marshal(prior)
	if err != nil || !bytes.Equal(canonical, material.Statement) {
		return freeze.Candidate{}, freeze.ErrFreeze
	}
	payload, err := json.Marshal(struct {
		Type          string               `json:"_type"`
		Subject       []subject            `json:"subject"`
		PredicateType string               `json:"predicateType"`
		Predicate     attestationPredicate `json:"predicate"`
	}{prior.Type, prior.Subject, freeze.PredicateType, attestationPredicate{prior.Predicate, authority, envelope, issuedAt.UTC()}})
	if err != nil || len(payload) > freeze.MaxPayloadBytes {
		return freeze.Candidate{}, freeze.ErrFreeze
	}
	pae, err := dsse.PAE(freeze.PayloadType, payload)
	if err != nil {
		return freeze.Candidate{}, freeze.ErrFreeze
	}
	return freeze.Candidate{Payload: payload, AuthorityEnvelope: bytes.Clone(envelope), PayloadDigest: hash(payload), SigningInputDigest: hash(pae), Authority: authority, IssuedAt: issuedAt.UTC()}, nil
}
