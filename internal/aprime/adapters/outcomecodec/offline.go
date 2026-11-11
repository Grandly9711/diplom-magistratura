package outcomecodec

import (
	"bytes"
	"encoding/json"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/application/executor"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

// DecodeOutcome reads the explicit v1 profile only AFTER its caller authenticates
// the exact DSSE payload. Schema/ambiguity/canonicality and raw template/artifact
// correspondence are checked without I/O. No field becomes trusted CI input;
// the application compares independent context and verifies nested Witness proof.
func (Codec) DecodeOutcome(payload []byte) (offline.Document, error) {
	var d offline.Document
	if strictjson.Decode(payload, &d, freeze.MaxPayloadBytes) != nil {
		return offline.Document{}, offline.ErrVerification
	}
	canonical, err := json.Marshal(d)
	if err != nil || !bytes.Equal(canonical, payload) {
		return offline.Document{}, offline.ErrVerification
	}
	p := d.Predicate
	if hash(p.Desired.Template) != p.Desired.TemplateDigest || executorcodec.ValidateCreate(executor.Wire{Namespace: p.Target.Namespace, Name: p.Target.Deployment, Container: p.Target.Container, ArtifactDigest: p.Request.Expected.ArtifactDigest, OwnerAnnotation: p.Desired.OwnerAnnotation, OwnerRef: p.Desired.OwnerRef, Body: p.Desired.Template}) != nil {
		return offline.Document{}, offline.ErrVerification
	}
	return d, nil
}
