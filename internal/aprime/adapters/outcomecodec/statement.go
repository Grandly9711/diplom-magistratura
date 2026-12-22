// Package outcomecodec serializes separate absence-v1 and present-Pod-v2
// preparation/frozen Statement profiles. It never signs or publishes bytes;
// storage confirmation and later KMS qualification belong to their consumers.
package outcomecodec

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	outcome "pipeline-tool/internal/aprime/application/outcomepreparation"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

// Codec validates retained template/artifact correspondence and serializes a
// rechecked Document. It has no clock, credential, filesystem or signing port.
type Codec struct{}

// subject names the OCI artifact described by one in-toto statement and associates it
// with its content digest. This identifies the release artifact throughout later outcome
// verification.
type subject struct {
	Name   string         `json:"name"`
	Digest artifactDigest `json:"digest"`
}

// artifactDigest holds the hexadecimal SHA-256 value under the algorithm name required by
// the statement's subject profile. The encoder removes the algorithm prefix carried by
// the original artifact reference.
type artifactDigest struct {
	SHA256 string `json:"sha256"`
}

// identity connects signed evidence to one store, operation, effect and attempt. The plan
// ID and digest bind that particular version of the work so an outcome cannot be
// interpreted solely by a Kubernetes object name.
type identity struct {
	StoreID     string `json:"storeID"`
	OperationID string `json:"operationID"`
	EffectID    string `json:"effectID"`
	AttemptID   string `json:"attemptID"`
	PlanID      string `json:"planID"`
	PlanDigest  string `json:"planDigest"`
}

// target describes where and for which workload the observation was made. Cluster,
// namespace, deployment and container identify the target. Endpoint and leaf-key digests
// bind the observer's enrolled API route, and Presence records the observed state.
type target struct {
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

// desired retains the versioned template profile, its exact bytes and digest, and the
// owner annotation and value expected on the workload. The encoder checks the retained
// template against the release artifact before including it in a statement.
type desired struct {
	Profile         string `json:"profile"`
	TemplateDigest  string `json:"templateDigest"`
	Template        []byte `json:"template"`
	OwnerAnnotation string `json:"ownerAnnotation"`
	OwnerRef        string `json:"ownerRef"`
}

// witness embeds the signed observation and the captured API response body in the absence
// predicate. Receipt time, challenge expiry and maximum age give the verifier the timing
// inputs used to assess that observation.
type witness struct {
	PayloadType        string    `json:"payloadType"`
	Payload            []byte    `json:"payload"`
	Envelope           []byte    `json:"envelope"`
	ResponseBody       []byte    `json:"responseBody"`
	ReceivedAt         time.Time `json:"receivedAt"`
	ChallengeExpiresAt time.Time `json:"challengeExpiresAt"`
	MaxAgeMilliseconds int64     `json:"maxAgeMilliseconds"`
}

// predicate is the absence statement's account of the observed state and terminal
// decision. It joins the release request, target, desired template and witness evidence
// to the operation version. The unknown effect history preserves the limit of a later
// observation of absence.
type predicate struct {
	Verdict          string             `json:"verdict"`
	ObservedState    string             `json:"observedState"`
	EffectHistory    string             `json:"effectHistory"`
	Request          intake.Context     `json:"request"`
	Identity         identity           `json:"identity"`
	Target           target             `json:"target"`
	Desired          desired            `json:"desired"`
	Terminal         outcome.Completion `json:"terminal"`
	OperationVersion int64              `json:"operationVersion"`
	Witness          witness            `json:"witness"`
}

// statement is the JSON layout of the prepared in-toto absence statement. Its type and
// predicate type select the verification profile, its subject identifies the OCI artifact
// and its predicate carries the evidence retained for subsequent freezing.
type statement struct {
	Type          string    `json:"_type"`
	Subject       []subject `json:"subject"`
	PredicateType string    `json:"predicateType"`
	Predicate     predicate `json:"predicate"`
}

// Encode checks the image digest against the independently retained artifact
// before constructing one Statement/v1. Only frozen terminal/receipt times enter
// the payload; verification time does not. Errors return no partial bytes.
func (Codec) Encode(d outcome.Document) (outcome.Material, error) {
	e, p := d.Expected, d.Proof
	w, c := e.Work, e.Context.Expected
	q, stored := p.Current.Stored.Context.Challenge, p.Current.Stored
	if hash(w.Template) != w.TemplateDigest || executorcodec.ValidateCreate(executor.Wire{Namespace: q.Namespace, Name: q.Name, Container: q.Container, ArtifactDigest: c.ArtifactDigest, OwnerRef: w.OwnerRef, OwnerAnnotation: w.OwnerAnnotation, Body: w.Template}) != nil {
		return outcome.Material{}, outcome.ErrPreparation
	}
	f := p.Completion
	f.FinalizedAt = f.FinalizedAt.UTC()
	f.Binding.ValidUntil = f.Binding.ValidUntil.UTC()
	v := statement{Type: "https://in-toto.io/Statement/v1", Subject: []subject{{"oci-artifact", artifactDigest{strings.TrimPrefix(c.ArtifactDigest, "sha256:")}}}, PredicateType: outcome.PredicateType, Predicate: predicate{
		Verdict: "reconciled_absent", ObservedState: "currently_absent", EffectHistory: "unknown", Request: e.Context,
		Identity: identity{w.StoreID, w.OperationID, w.EffectID, w.AttemptID, e.PlanID, e.PlanDigest},
		Target:   target{q.ClusterID, c.ClusterIdentity, w.ResourceID, q.Namespace, q.Name, q.Container, q.EndpointDigest, q.LeafSPKIDigest, "absent"},
		Desired:  desired{executor.TemplateBytesV1, w.TemplateDigest, w.Template, w.OwnerAnnotation, w.OwnerRef}, Terminal: f, OperationVersion: p.OperationVersion,
		Witness: witness{obs.PayloadType, stored.Signed.Payload, stored.Signed.Envelope, p.Current.ResponseBody, stored.Receipt.ReceivedAt.UTC(), q.ExpiresAt.UTC(), stored.Context.MaxAgeMilliseconds},
	}}
	payload, err := json.Marshal(v)
	if err != nil || len(payload) > outcome.MaxStatementBytes {
		return outcome.Material{}, outcome.ErrPreparation
	}
	return outcome.Material{PayloadType: outcome.PayloadType, PredicateType: outcome.PredicateType, Digest: hash(payload), Statement: payload}, nil
}
func hash(data []byte) string {
	sum := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(sum[:])
}
