// Package executorcodec validates the narrow Create wire profile without
// reserializing signed/retained bytes. Every unsupported Kubernetes field refuses.
package executorcodec

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"maps"
	"regexp"
	"strings"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/application/executor"
)

// ErrBody refuses ambiguous, foreign, unpinned or unsupported Deployment bytes.
var ErrBody = errors.New("executor: unsupported exact Create body")
var hash = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)
var image = regexp.MustCompile(`^[A-Za-z0-9][A-Za-z0-9._:/-]*@sha256:[0-9a-f]{64}$`)

// ValidateCreate checks the exact full Deployment before transport. Only exact
// metadata/owner, selector/template labels, replicas and one pinned container are
// supported. Validation changes no bytes and establishes no artifact provenance.
func ValidateCreate(w executor.Wire) error {
	if len(w.Body) == 0 || len(w.Body) > 1048576 || !hash.MatchString(w.ArtifactDigest) || w.OwnerRef == "" || w.OwnerAnnotation == "" || !dsse.ValidJSONEncoding(w.Body) {
		return ErrBody
	}
	root, err := object(w.Body, "apiVersion", "kind", "metadata", "spec")
	if err != nil || text(root["apiVersion"]) != "apps/v1" || text(root["kind"]) != "Deployment" {
		return ErrBody
	}
	meta, err := object(root["metadata"], "name", "namespace", "annotations")
	if err != nil || text(meta["name"]) != w.Name || text(meta["namespace"]) != w.Namespace {
		return ErrBody
	}
	annotations, err := object(meta["annotations"], w.OwnerAnnotation)
	if err != nil || len(annotations) != 1 || text(annotations[w.OwnerAnnotation]) != w.OwnerRef {
		return ErrBody
	}
	spec, err := object(root["spec"], "replicas", "selector", "template")
	if err != nil {
		return ErrBody
	}
	if raw, ok := spec["replicas"]; ok {
		var n int32
		if json.Unmarshal(raw, &n) != nil || n < 0 {
			return ErrBody
		}
	}
	selector, err := object(spec["selector"], "matchLabels")
	if err != nil {
		return ErrBody
	}
	labels, err := stringsObject(selector["matchLabels"])
	if err != nil {
		return ErrBody
	}
	template, err := object(spec["template"], "metadata", "spec")
	if err != nil {
		return ErrBody
	}
	metadata, err := object(template["metadata"], "labels")
	if err != nil {
		return ErrBody
	}
	podLabels, err := stringsObject(metadata["labels"])
	if err != nil || !maps.Equal(labels, podLabels) {
		return ErrBody
	}
	pod, err := object(template["spec"], "containers")
	if err != nil {
		return ErrBody
	}
	var containers []json.RawMessage
	if json.Unmarshal(pod["containers"], &containers) != nil || len(containers) != 1 {
		return ErrBody
	}
	container, err := object(containers[0], "name", "image")
	if err != nil || len(container) != 2 || text(container["name"]) != w.Container {
		return ErrBody
	}
	ref := text(container["image"])
	if !image.MatchString(ref) || strings.Contains(ref, "://") || !strings.HasSuffix(ref, "@"+w.ArtifactDigest) {
		return ErrBody
	}
	return nil
}

func object(data []byte, allowed ...string) (map[string]json.RawMessage, error) {
	d := json.NewDecoder(bytes.NewReader(data))
	token, err := d.Token()
	if err != nil || token != json.Delim('{') {
		return nil, ErrBody
	}
	fields := map[string]json.RawMessage{}
	for d.More() {
		token, err = d.Token()
		key, ok := token.(string)
		if err != nil || !ok || len(fields) >= 64 {
			return nil, ErrBody
		}
		if _, ok = fields[key]; ok {
			return nil, ErrBody
		}
		found := false
		for _, name := range allowed {
			if key == name {
				found = true
				break
			}
		}
		if !found {
			return nil, ErrBody
		}
		var value json.RawMessage
		if d.Decode(&value) != nil || bytes.Equal(value, []byte("null")) {
			return nil, ErrBody
		}
		fields[key] = value
	}
	if token, err = d.Token(); err != nil || token != json.Delim('}') {
		return nil, ErrBody
	}
	if _, err = d.Token(); err != io.EOF {
		return nil, ErrBody
	}
	return fields, nil
}
func text(data []byte) string {
	var s string
	if len(data) == 0 || data[0] != '"' || json.Unmarshal(data, &s) != nil {
		return ""
	}
	return s
}
func stringsObject(data []byte) (map[string]string, error) {
	d := json.NewDecoder(bytes.NewReader(data))
	token, err := d.Token()
	if err != nil || token != json.Delim('{') {
		return nil, ErrBody
	}
	m := map[string]string{}
	for d.More() {
		token, err = d.Token()
		key, ok := token.(string)
		if err != nil || !ok || key == "" || len(m) >= 64 {
			return nil, ErrBody
		}
		if _, ok = m[key]; ok {
			return nil, ErrBody
		}
		var raw json.RawMessage
		if d.Decode(&raw) != nil {
			return nil, ErrBody
		}
		value := text(raw)
		if value == "" {
			return nil, ErrBody
		}
		m[key] = value
	}
	if token, err = d.Token(); err != nil || token != json.Delim('}') || len(m) == 0 {
		return nil, ErrBody
	}
	if _, err = d.Token(); err != io.EOF {
		return nil, ErrBody
	}
	return m, nil
}
