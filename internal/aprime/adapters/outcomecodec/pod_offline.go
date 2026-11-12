package outcomecodec

import (
	"bytes"
	"encoding/json"
	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/application/executor"
	outcome "pipeline-tool/internal/aprime/application/podoutcome"
	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"
)

// DecodePodOutcome parses only already authenticated payload bytes. The closed
// v2 shape and native body are checked without reserializing before ECDSA or
// treating any signed request/target field as independent expected context.
func (Codec) DecodePodOutcome(payload []byte) (verify.Document, error) {
	var d verify.Document
	if strictjson.Decode(payload, &d, outcome.MaxPayloadBytes) != nil {
		return verify.Document{}, verify.ErrVerification
	}
	canonical, err := json.Marshal(d)
	if err != nil || !bytes.Equal(canonical, payload) {
		return verify.Document{}, verify.ErrVerification
	}
	p := d.Predicate
	if !validPodOutcomeTransport(p.Request, p.Terminal.Context) ||
		d.Type != "https://in-toto.io/Statement/v1" || d.PredicateType != outcome.PredicateType || p.Desired.Profile != executor.TemplateBytesV2 || hash(p.Desired.Template) != p.Desired.TemplateDigest || executorcodec.ValidateCreateV2(executor.Wire{Namespace: p.Target.Namespace, Name: p.Target.Deployment, Container: p.Target.Container, ArtifactDigest: p.Request.Expected.ArtifactDigest, OwnerAnnotation: p.Desired.OwnerAnnotation, OwnerRef: p.Desired.OwnerRef, Body: p.Desired.Template, TemplateProfile: executor.TemplateBytesV2}) != nil {
		return verify.Document{}, verify.ErrVerification
	}
	return d, nil
}
