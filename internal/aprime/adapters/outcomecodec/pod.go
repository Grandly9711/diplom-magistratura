package outcomecodec

import (
	"encoding/json"
	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/application/executor"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	final "pipeline-tool/internal/aprime/application/podfinalization"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	outcome "pipeline-tool/internal/aprime/application/podoutcome"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
	"pipeline-tool/internal/aprime/plan"
	"slices"
	"strings"
	"time"
)

// podWitness embeds the Pod witness payload and its DSSE envelope, together with the
// receipt time, challenge expiry and maximum observation age. Consumers can reassess the
// evidence at the time required by their verification mode.
type podWitness struct {
	PayloadType        string    `json:"payloadType"`
	Payload            []byte    `json:"payload"`
	Envelope           []byte    `json:"envelope"`
	ReceivedAt         time.Time `json:"receivedAt"`
	ChallengeExpiresAt time.Time `json:"challengeExpiresAt"`
	MaxAgeMilliseconds int64     `json:"maxAgeMilliseconds"`
}

// podPredicate records the present-Pod verdict, observed state and ownership alongside
// the target, template, terminal decision and witness proof. It also carries platform
// qualification and outcome authority evidence so a verifier can bind those separate
// claims to the same work.
type podPredicate struct {
	Verdict               string           `json:"verdict"`
	ObservedState         string           `json:"observedState"`
	EffectHistory         string           `json:"effectHistory"`
	Ownership             string           `json:"ownership"`
	Request               intake.Context   `json:"request"`
	Identity              identity         `json:"identity"`
	Target                target           `json:"target"`
	Desired               desired          `json:"desired"`
	Terminal              final.Completion `json:"terminal"`
	OperationVersion      int64            `json:"operationVersion"`
	Witness               podWitness       `json:"witness"`
	QualificationEnvelope []byte           `json:"qualificationEnvelope"`
	OutcomeAuthority      freeze.Authority `json:"outcomeAuthority"`
	AuthorityEnvelope     []byte           `json:"authorityEnvelope"`
	IssuedAt              time.Time        `json:"issuedAt"`
}

// EncodePodOutcome serializes only the new present-Pod v2 profile from actual
// application verification. Informational issuedAt is fixed by the proposal or
// persisted row; current checking time never changes the exact payload/PAE.
func (Codec) EncodePodOutcome(d outcome.Document) (freeze.Candidate, error) {
	e, p := d.Expected, d.Proof
	w, c := e.Pod.Work, e.Context.Expected
	q := p.Current.Context.Challenge.Identity
	if !validPodOutcomeTransport(e.Context, p.Completion.Context) ||
		hash(w.Template) != w.TemplateDigest || executorcodec.ValidateCreateV2(executor.Wire{Namespace: q.Namespace, Name: q.Name, Container: q.Container, ArtifactDigest: c.ArtifactDigest, OwnerRef: w.OwnerRef, OwnerAnnotation: w.OwnerAnnotation, Body: w.Template, TemplateProfile: executor.TemplateBytesV2}) != nil || d.Authority.BundleDigest != hash(d.AuthorityEnvelope) || len(d.QualificationEnvelope) == 0 || len(d.QualificationEnvelope) > 131072 {
		return freeze.Candidate{}, outcome.ErrOutcome
	}
	f := p.Completion
	f.FinalizedAt = f.FinalizedAt.UTC()
	f.Binding.ValidUntil = f.Binding.ValidUntil.UTC()
	statement := struct {
		Type          string       `json:"_type"`
		Subject       []subject    `json:"subject"`
		PredicateType string       `json:"predicateType"`
		Predicate     podPredicate `json:"predicate"`
	}{"https://in-toto.io/Statement/v1", []subject{{"oci-artifact", artifactDigest{strings.TrimPrefix(c.ArtifactDigest, "sha256:")}}}, outcome.PredicateType, podPredicate{
		Verdict: "succeeded", ObservedState: "fields_match", EffectHistory: "unknown", Ownership: "unbound", Request: e.Context,
		Identity: identity{w.StoreID, w.OperationID, w.EffectID, w.AttemptID, e.PlanID, e.PlanDigest}, Target: target{q.ClusterID, c.ClusterIdentity, w.ResourceID, q.Namespace, q.Name, q.Container, q.EndpointDigest, q.LeafSPKIDigest, "present"},
		Desired: desired{executor.TemplateBytesV2, w.TemplateDigest, w.Template, w.OwnerAnnotation, w.OwnerRef}, Terminal: f, OperationVersion: p.OperationVersion,
		Witness:               podWitness{pod.PayloadType, p.Current.Signed.Payload, p.Current.Signed.Envelope, p.Current.Receipt.ReceivedAt.UTC(), q.ExpiresAt.UTC(), p.Current.Context.MaxAgeMilliseconds},
		QualificationEnvelope: slices.Clone(d.QualificationEnvelope), OutcomeAuthority: d.Authority, AuthorityEnvelope: slices.Clone(d.AuthorityEnvelope), IssuedAt: d.IssuedAt.UTC(),
	}}
	bytes, err := json.Marshal(statement)
	if err != nil || len(bytes) > outcome.MaxPayloadBytes {
		return freeze.Candidate{}, outcome.ErrOutcome
	}
	pae, err := dsse.PAE(outcome.PayloadType, bytes)
	if err != nil {
		return freeze.Candidate{}, outcome.ErrOutcome
	}
	return freeze.Candidate{Payload: bytes, AuthorityEnvelope: slices.Clone(d.AuthorityEnvelope), PayloadDigest: hash(bytes), SigningInputDigest: hash(pae), Authority: d.Authority, IssuedAt: d.IssuedAt.UTC()}, nil
}

// The v2 Statement carries the same selected profile in both request views.
// Endpoint identity is bound by the qualified target and signed observation.
func validPodOutcomeTransport(request, terminal intake.Context) bool {
	profile := request.Expected.TransportProfile
	return plan.TransportProfile(profile).Valid() &&
		request.Expected.CanonicalizationVersion == executor.TemplateBytesV2 && terminal.Expected.CanonicalizationVersion == executor.TemplateBytesV2 &&
		request.Intent.Transport == profile && terminal.Expected.TransportProfile == profile && terminal.Intent.Transport == profile
}
