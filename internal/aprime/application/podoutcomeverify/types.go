// Package podoutcomeverify verifies the explicit present-Pod v2 outcome at an
// independently supplied time. It owns public crypto/projection ports only:
// no database, KMS, Kubernetes, clock discovery or publication capability.
package podoutcomeverify

import (
	"errors"
	"time"

	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	shared "pipeline-tool/internal/aprime/application/outcomeverify"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	outcome "pipeline-tool/internal/aprime/application/podoutcome"
	selection "pipeline-tool/internal/aprime/application/podselection"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

// ErrVerification returns no result for malformed, foreign, stale or untrusted
// claims. A saved accepted row/hash or envelope keyid cannot waive these checks.
var ErrVerification = errors.New("v2 Pod outcome verification rejected or unavailable")

// Expected is independently retained CI/plan/terminal and physical work pins.
// The consumer must receive it before inspecting the candidate envelope.
type Expected = outcome.Expected

// Documents decodes only authenticated exact v2 Statement bytes, refusing
// unknown/ambiguous/noncanonical data. Decoded fields never select expectations.
type Documents interface {
	DecodePodOutcome([]byte) (Document, error)
}

// WitnessProof retains the original separately signed byte pair and the
// outcome-authenticated DB receipt window. issuedAt cannot renew this proof.
type WitnessProof struct {
	PayloadType        string    `json:"payloadType"`
	Payload            []byte    `json:"payload"`
	Envelope           []byte    `json:"envelope"`
	ReceivedAt         time.Time `json:"receivedAt"`
	ChallengeExpiresAt time.Time `json:"challengeExpiresAt"`
	MaxAgeMilliseconds int64     `json:"maxAgeMilliseconds"`
}

// Completion explicitly spells the existing flattened terminal wire fields.
// It is an outcome-signer assertion, not a fresh DB receipt or state transition.
// Keeping it flat lets the strict decoder reject aliases/unknown fields without
// permissive embedded-struct unmarshalling.
type Completion struct {
	CommandID, SelectionID, VerificationID, State, OperationState string
	Version, OperationVersion                                     int64
	FinalizedAt                                                   time.Time
	Binding                                                       selection.Binding
	Conditions                                                    selection.Conditions
	SelectionVersion                                              int64
	PlanID, PlanDigest, TemplateDigest                            string
	Context                                                       intake.Context
}

// Claims is the unchanged signed present-Pod/v2 predicate. Terminal metadata is
// asserted by the authenticated outcome signer, while inner signatures, exact
// retained CI/body/target and bounded Pod facts are independently reverified.
type Claims struct {
	Verdict               string           `json:"verdict"`
	ObservedState         string           `json:"observedState"`
	EffectHistory         string           `json:"effectHistory"`
	Ownership             string           `json:"ownership"`
	Request               intake.Context   `json:"request"`
	Identity              shared.Identity  `json:"identity"`
	Target                shared.Target    `json:"target"`
	Desired               shared.Desired   `json:"desired"`
	Terminal              Completion       `json:"terminal"`
	OperationVersion      int64            `json:"operationVersion"`
	Witness               WitnessProof     `json:"witness"`
	QualificationEnvelope []byte           `json:"qualificationEnvelope"`
	OutcomeAuthority      freeze.Authority `json:"outcomeAuthority"`
	AuthorityEnvelope     []byte           `json:"authorityEnvelope"`
	IssuedAt              time.Time        `json:"issuedAt"`
}

// Document is a closed v2 decode after actual outer ECDSA, never candidate-
// selected context or an implicit extension of the observed-absence v1 parser.
type Document struct {
	Type          string           `json:"_type"`
	Subject       []shared.Subject `json:"subject"`
	PredicateType string           `json:"predicateType"`
	Predicate     Claims           `json:"predicate"`
}

// Ports supply actual independent outer/root/state/Witness/qualification crypto
// and the existing protected Pod projection. No private key or network is wired.
type Ports struct {
	Authority        freeze.AuthorityVerifier
	WitnessAuthority shared.WitnessAuthorities
	States           shared.States
	Envelope         shared.Envelopes
	Document         Documents
	Witness          pod.Verifier
	Digester         selection.Digester
	Projection       pod.Projection
	Qualification    q.Verifier
}

// Config fixes independent roots/scope/status floors, explicit assessment time
// and physical platform enrollment. Trust uses the existing signed key-state
// protocol; the outcome policy/predicate remain explicitly v2. No current head
// lookup is performed by this offline service; Head is independently pinned.
type Config struct {
	Trust                 shared.Config
	QualificationAnchor   q.Anchor
	QualificationExpected q.Expected
}

// Result describes the verified Pod outcome at AsOf for the identified image, target and
// signed trust snapshots. EvidenceReceivedAt dates the recorded evidence, and ValidUntil
// bounds the assessment. CISuccess is the CI verdict. Historical verification leaves
// CurrentTrust false. Only the current consumer evaluates the additional checkpoint and
// live policy-head conditions needed to assert current trust.
type Result struct {
	AsOf, EvidenceReceivedAt, ValidUntil             time.Time
	Verdict, ObservedState, EffectHistory, Ownership string
	CISuccess, CurrentTrust                          bool
	Identity                                         shared.Identity
	PayloadDigest, EnvelopeDigest                    string
	OutcomeEpoch, WitnessEpoch                       int64
	OutcomeSnapshotID, WitnessSnapshotID             string
	OutcomeSnapshotRevision, WitnessSnapshotRevision int64
	OutcomeSnapshotDigest, WitnessSnapshotDigest     string
	Head                                             pod.Head
	Qualification                                    q.Binding
	DeploymentUID, ReplicaSetUID, PodUID, ImageID    string
}
