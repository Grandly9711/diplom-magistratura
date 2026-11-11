// Package outcomeverify verifies an outcome offline at an explicit assessment
// time, using external CI expectations and separately rooted key-state snapshots.
// It owns no store, KMS, network, mutation or publication capability.
package outcomeverify

import (
	"context"
	"errors"
	"time"

	obs "pipeline-tool/internal/aprime/application/observation"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	prep "pipeline-tool/internal/aprime/application/outcomepreparation"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

// ErrVerification returns no verified result for untrusted, stale, foreign or
// unsupported input. Database/status labels and envelope keyid grant no trust.
var ErrVerification = errors.New("offline outcome verification rejected or unavailable")

// Expected is independently retained CI/plan/work and confirmed terminal version
// pins. It must be supplied before inspecting the candidate, never copied from it.
type Expected = prep.Expected

// Material contains exact authenticated envelope bytes, before Statement parsing.
// Only the cryptographic adapter supplies it; hashes do not replace signatures.
type Material struct {
	Payload                                                        []byte
	PayloadType, PayloadDigest, SigningInputDigest, EnvelopeDigest string
}

// Envelopes authenticates exact PAE under the externally verified outcome
// authority, returning the SAME payload. No Statement deserialization precedes it.
type Envelopes interface {
	AuthenticateEnvelope(context.Context, freeze.Authority, []byte) (Material, error)
}

// WitnessAuthorities authenticates a pinned public Witness bundle under its
// external root. The returned key cannot be selected from an outcome or hint.
type WitnessAuthorities interface {
	VerifyTrust(context.Context, []byte, string, []byte) (obs.Trust, error)
}

// Documents decodes the authenticated bounded v1 Statement, refusing ambiguity,
// unknown schema fields and noncanonical profile bytes. It performs no crypto.
type Documents interface {
	DecodeOutcome([]byte) (Document, error)
}

// Subject binds this profile's single immutable OCI SHA-256 subject. It is
// untrusted decoded data until the application compares independent expectations.
type Subject struct {
	Name   string `json:"name"`
	Digest struct {
		SHA256 string `json:"sha256"`
	} `json:"digest"`
}

// Identity links the authenticated claims to independent store/plan/Attempt pins;
// it is not a database read, admission proof by itself or future capability.
type Identity struct {
	StoreID     string `json:"storeID"`
	OperationID string `json:"operationID"`
	EffectID    string `json:"effectID"`
	AttemptID   string `json:"attemptID"`
	PlanID      string `json:"planID"`
	PlanDigest  string `json:"planDigest"`
}

// Target is the v1 absent target claim; no UID or ownership can be inferred.
// Every identity/pin must match external scope and independently retained work.
type Target struct {
	ClusterID       string `json:"clusterID"`
	ClusterIdentity string `json:"clusterIdentity"`
	ResourceID      string `json:"resourceID"`
	Namespace       string `json:"namespace"`
	Deployment      string `json:"deployment"`
	Container       string `json:"container"`
	EndpointDigest  string `json:"endpointDigest"`
	LeafSPKIDigest  string `json:"leafSPKIDigest"`
	Presence        string `json:"presence"`
}

// Desired retains the exact template and owner-marker intent in the signed
// profile. The consumer checks it against independent CI bytes, not against labels.
type Desired struct {
	Profile         string `json:"profile"`
	TemplateDigest  string `json:"templateDigest"`
	Template        []byte `json:"template"`
	OwnerAnnotation string `json:"ownerAnnotation"`
	OwnerRef        string `json:"ownerRef"`
}

// WitnessProof contains nested independently signed observation and exact API
// body. ReceivedAt is the KMS-authenticated DB admission time; ObservedAt and
// Controller IssuedAt are never used as the freshness clock.
type WitnessProof struct {
	PayloadType        string    `json:"payloadType"`
	Payload            []byte    `json:"payload"`
	Envelope           []byte    `json:"envelope"`
	ResponseBody       []byte    `json:"responseBody"`
	ReceivedAt         time.Time `json:"receivedAt"`
	ChallengeExpiresAt time.Time `json:"challengeExpiresAt"`
	MaxAgeMilliseconds int64     `json:"maxAgeMilliseconds"`
}

// Claims is the explicit observed-absence v1 wire predicate. Terminal metadata
// is asserted by the verified outcome signer; offline validation cannot query a
// current DB journal or prove Create causality. Nested Witness proof is verified.
type Claims struct {
	Verdict           string           `json:"verdict"`
	ObservedState     string           `json:"observedState"`
	EffectHistory     string           `json:"effectHistory"`
	Request           intake.Context   `json:"request"`
	Identity          Identity         `json:"identity"`
	Target            Target           `json:"target"`
	Desired           Desired          `json:"desired"`
	Terminal          prep.Completion  `json:"terminal"`
	OperationVersion  int64            `json:"operationVersion"`
	Witness           WitnessProof     `json:"witness"`
	OutcomeAuthority  freeze.Authority `json:"outcomeAuthority"`
	AuthorityEnvelope []byte           `json:"authorityEnvelope"`
	IssuedAt          time.Time        `json:"issuedAt"`
}

// Document is a typed decode of authenticated bytes, never independent expected
// context. Only this versioned Statement/predicate and one subject are supported.
type Document struct {
	Type          string    `json:"_type"`
	Subject       []Subject `json:"subject"`
	PredicateType string    `json:"predicateType"`
	Predicate     Claims    `json:"predicate"`
}

// Result reports the verified currently-absent claim ONLY at AsOf under the
// named signed snapshots. CISuccess is always false for this verdict; this is
// neither current wall-clock trust nor deployment success, ownership or retry.
type Result struct {
	AsOf, EvidenceReceivedAt, ValidUntil             time.Time
	Verdict, ObservedState, EffectHistory            string
	CISuccess                                        bool
	Identity                                         Identity
	PayloadDigest, EnvelopeDigest                    string
	OutcomeEpoch, WitnessEpoch                       int64
	OutcomeSnapshotID, WitnessSnapshotID             string
	OutcomeSnapshotRevision, WitnessSnapshotRevision int64
	OutcomeSnapshotDigest, WitnessSnapshotDigest     string
}
