package executorcodec

import (
	"bytes"
	"encoding/json"
	"regexp"
	"strings"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/application/executor"
)

// CreateV2SchemaDigest binds the reviewed v2 schema bytes, not a document chosen
// by a request or database. Qualification and runtime policy must agree on it.
const CreateV2SchemaDigest = executor.TemplateBytesV2SchemaDigest

var v2Name = regexp.MustCompile(`^[a-z0-9]([-a-z0-9]*[a-z0-9])?$`)

// ValidateCreateV2 checks the explicit running-Pod body without changing bytes.
// Callers still need independent release/artifact/platform authority. A parsed
// body is never a send capability and may not be passed to the v1 path.
func ValidateCreateV2(w executor.Wire) error {
	return validateCreateV2(w, "")
}

// ValidateCreateV2Image additionally requires the exact independently enrolled
// image reference, including repository. Equal content digest at another name is
// not an enrollment update. It preserves the same frozen body bytes.
func ValidateCreateV2Image(w executor.Wire, enrolledImage string) error {
	if enrolledImage == "" {
		return ErrBody
	}
	return validateCreateV2(w, enrolledImage)
}

func validateCreateV2(w executor.Wire, enrolledImage string) error {
	if len(w.Body) == 0 || len(w.Body) > 1048576 || !hash.MatchString(w.ArtifactDigest) || w.OwnerRef == "" || w.OwnerAnnotation == "" || !dsse.ValidJSONEncoding(w.Body) {
		return ErrBody
	}
	for _, name := range []string{w.Namespace, w.Name, w.Container} {
		if len(name) > 63 || !v2Name.MatchString(name) {
			return ErrBody
		}
	}
	root, err := requiredObject(w.Body, "apiVersion", "kind", "metadata", "spec")
	if err != nil || text(root["apiVersion"]) != "apps/v1" || text(root["kind"]) != "Deployment" {
		return ErrBody
	}
	meta, err := requiredObject(root["metadata"], "name", "namespace", "annotations")
	if err != nil || text(meta["name"]) != w.Name || text(meta["namespace"]) != w.Namespace {
		return ErrBody
	}
	annotations, err := requiredObject(meta["annotations"], w.OwnerAnnotation)
	if err != nil || text(annotations[w.OwnerAnnotation]) != w.OwnerRef {
		return ErrBody
	}
	spec, err := requiredObject(root["spec"], "replicas", "strategy", "selector", "template")
	if err != nil || !integer(spec["replicas"], 1) {
		return ErrBody
	}
	strategy, err := requiredObject(spec["strategy"], "type")
	if err != nil || text(strategy["type"]) != "Recreate" {
		return ErrBody
	}
	selector, err := requiredObject(spec["selector"], "matchLabels")
	if err != nil || !v2Labels(selector["matchLabels"], w.Name) {
		return ErrBody
	}
	template, err := requiredObject(spec["template"], "metadata", "spec")
	if err != nil {
		return ErrBody
	}
	metadata, err := requiredObject(template["metadata"], "labels")
	if err != nil || !v2Labels(metadata["labels"], w.Name) {
		return ErrBody
	}
	pod, err := requiredObject(template["spec"], "serviceAccountName", "automountServiceAccountToken", "securityContext", "containers")
	if err != nil || text(pod["serviceAccountName"]) != "app-runtime" || !boolean(pod["automountServiceAccountToken"], false) {
		return ErrBody
	}
	security, err := requiredObject(pod["securityContext"], "runAsNonRoot", "runAsUser", "runAsGroup", "seccompProfile")
	if err != nil || !nonroot(security) {
		return ErrBody
	}
	seccomp, err := requiredObject(security["seccompProfile"], "type")
	if err != nil || text(seccomp["type"]) != "RuntimeDefault" {
		return ErrBody
	}
	var containers []json.RawMessage
	if json.Unmarshal(pod["containers"], &containers) != nil || len(containers) != 1 {
		return ErrBody
	}
	container, err := requiredObject(containers[0], "name", "image", "imagePullPolicy", "securityContext", "resources")
	if err != nil || text(container["name"]) != w.Container || text(container["imagePullPolicy"]) != "IfNotPresent" {
		return ErrBody
	}
	ref := text(container["image"])
	if !image.MatchString(ref) || strings.Contains(ref, "://") || !strings.HasSuffix(ref, "@"+w.ArtifactDigest) || enrolledImage != "" && ref != enrolledImage {
		return ErrBody
	}
	security, err = requiredObject(container["securityContext"], "runAsNonRoot", "runAsUser", "runAsGroup", "allowPrivilegeEscalation", "readOnlyRootFilesystem", "capabilities")
	if err != nil || !nonroot(security) || !boolean(security["allowPrivilegeEscalation"], false) || !boolean(security["readOnlyRootFilesystem"], true) {
		return ErrBody
	}
	capabilities, err := requiredObject(security["capabilities"], "drop")
	var drop []string
	if err != nil || json.Unmarshal(capabilities["drop"], &drop) != nil || len(drop) != 1 || drop[0] != "ALL" {
		return ErrBody
	}
	resources, err := requiredObject(container["resources"], "requests", "limits")
	if err != nil || !v2Resources(resources["requests"], "10m", "16Mi", "16Mi") || !v2Resources(resources["limits"], "100m", "64Mi", "64Mi") {
		return ErrBody
	}
	return nil
}

// requiredObject preserves the existing strict token parser and additionally
// requires every v2 field. Defaults and explicit null are not a weaker profile.
func requiredObject(data []byte, fields ...string) (map[string]json.RawMessage, error) {
	value, err := object(data, fields...)
	if err != nil || len(value) != len(fields) {
		return nil, ErrBody
	}
	return value, nil
}
func integer(data []byte, want int32) bool {
	var value int32
	return json.Unmarshal(data, &value) == nil && value == want
}
func boolean(data []byte, want bool) bool {
	if want {
		return bytes.Equal(bytes.TrimSpace(data), []byte("true"))
	}
	return bytes.Equal(bytes.TrimSpace(data), []byte("false"))
}
func nonroot(value map[string]json.RawMessage) bool {
	return boolean(value["runAsNonRoot"], true) && integer(value["runAsUser"], 10001) && integer(value["runAsGroup"], 10001)
}
func v2Labels(data []byte, name string) bool {
	labels, err := requiredObject(data, "app")
	return err == nil && text(labels["app"]) == name
}
func v2Resources(data []byte, cpu, memory, storage string) bool {
	resources, err := requiredObject(data, "cpu", "memory", "ephemeral-storage")
	return err == nil && text(resources["cpu"]) == cpu && text(resources["memory"]) == memory && text(resources["ephemeral-storage"]) == storage
}
