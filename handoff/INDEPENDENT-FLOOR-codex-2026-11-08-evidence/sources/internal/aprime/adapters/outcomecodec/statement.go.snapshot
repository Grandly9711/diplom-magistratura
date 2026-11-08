// Package outcomecodec serializes observed-absence preparation and the separate
// authority-bound frozen Statement profile. It never signs or publishes bytes;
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

type subject struct {
	Name   string         `json:"name"`
	Digest artifactDigest `json:"digest"`
}
type artifactDigest struct {
	SHA256 string `json:"sha256"`
}
type identity struct {
	StoreID     string `json:"storeID"`
	OperationID string `json:"operationID"`
	EffectID    string `json:"effectID"`
	AttemptID   string `json:"attemptID"`
	PlanID      string `json:"planID"`
	PlanDigest  string `json:"planDigest"`
}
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
type desired struct {
	Profile         string `json:"profile"`
	TemplateDigest  string `json:"templateDigest"`
	Template        []byte `json:"template"`
	OwnerAnnotation string `json:"ownerAnnotation"`
	OwnerRef        string `json:"ownerRef"`
}
type witness struct {
	PayloadType        string    `json:"payloadType"`
	Payload            []byte    `json:"payload"`
	Envelope           []byte    `json:"envelope"`
	ResponseBody       []byte    `json:"responseBody"`
	ReceivedAt         time.Time `json:"receivedAt"`
	ChallengeExpiresAt time.Time `json:"challengeExpiresAt"`
	MaxAgeMilliseconds int64     `json:"maxAgeMilliseconds"`
}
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
