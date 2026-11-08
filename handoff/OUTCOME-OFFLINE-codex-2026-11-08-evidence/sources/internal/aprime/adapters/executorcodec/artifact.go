package executorcodec

import (
	"encoding/json"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
)

// ArtifactExpected comes from the current external artifact policy. This narrow
// signed permission profile is not an OCI provenance/transparency verifier.
type ArtifactExpected struct {
	PredicateType, ArtifactDigest, ControlDomainID, Issuer, KeyID, PolicyVersion string
	TrustEpoch                                                                   int64
}

// ArtifactExpiry interprets only the exact payload already authenticated by DSSE.
// One subject binds the digest; closed claims bind issuer/policy/domain/epoch and
// deploy purpose. Failure returns no validity window or authorization.
func ArtifactExpiry(data []byte, e ArtifactExpected) (time.Time, error) {
	if len(data) == 0 || len(data) > 65536 || !dsse.ValidJSONEncoding(data) {
		return time.Time{}, ErrBody
	}
	root, err := object(data, "_type", "subject", "predicateType", "predicate")
	if err != nil || text(root["_type"]) != "https://in-toto.io/Statement/v1" || text(root["predicateType"]) != e.PredicateType {
		return time.Time{}, ErrBody
	}
	var subjects []json.RawMessage
	if json.Unmarshal(root["subject"], &subjects) != nil || len(subjects) != 1 {
		return time.Time{}, ErrBody
	}
	subject, err := object(subjects[0], "name", "digest")
	if err != nil {
		return time.Time{}, ErrBody
	}
	if name, ok := subject["name"]; ok && text(name) == "" {
		return time.Time{}, ErrBody
	}
	digests, err := object(subject["digest"], "sha256")
	if err != nil || len(digests) != 1 || "sha256:"+text(digests["sha256"]) != e.ArtifactDigest || !hash.MatchString(e.ArtifactDigest) {
		return time.Time{}, ErrBody
	}
	claim, err := object(root["predicate"], "controlDomainID", "issuer", "authorityKeyID", "policyVersion", "trustEpoch", "notAfter", "action")
	if err != nil || len(claim) != 7 || text(claim["controlDomainID"]) != e.ControlDomainID || text(claim["issuer"]) != e.Issuer || text(claim["authorityKeyID"]) != e.KeyID || text(claim["policyVersion"]) != e.PolicyVersion || text(claim["action"]) != "deploy" {
		return time.Time{}, ErrBody
	}
	var epoch int64
	var expiry time.Time
	if json.Unmarshal(claim["trustEpoch"], &epoch) != nil || epoch != e.TrustEpoch || json.Unmarshal(claim["notAfter"], &expiry) != nil || expiry.IsZero() {
		return time.Time{}, ErrBody
	}
	return expiry, nil
}
