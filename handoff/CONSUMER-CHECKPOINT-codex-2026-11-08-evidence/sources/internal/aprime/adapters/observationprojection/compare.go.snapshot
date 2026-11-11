// Package observationprojection compares the documented owned Create fields.
// It authenticates retained body/digest/metadata correspondence; actual signature
// and freshness are checked by the application before calling this codec.
package observationprojection

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"maps"
	"reflect"
	"slices"
	"strings"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/kubeobserve"
	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
)

// Codec implements the nonterminal owned-fields predicate. API-added fields
// are outside this version; the result is not full-spec or rollout verification.
type Codec struct{}

// Compare checks exact retained template SHA-256, signed response SHA-256 and
// all v1 snapshot metadata before looking at fields. No UID is adopted here.
func (Codec) Compare(e match.Expected, m obs.Message, body []byte) (bool, error) {
	q, s := m.Challenge, m.Snapshot
	if digest(e.Template) != e.TemplateDigest || digest(body) != s.ResponseDigest {
		return false, match.ErrEvidence
	}
	w := executor.Wire{Namespace: q.Namespace, Name: q.Name, Container: q.Container, OwnerRef: e.OwnerRef, OwnerAnnotation: e.OwnerAnnotation, Body: e.Template}
	// The desired image is still the full independently retained immutable ref;
	// the existing exact Create codec validates its digest and supported fields.
	desired, err := parse(e.Template)
	if err != nil {
		return false, err
	}
	containers, ok := at(desired, "spec", "template", "spec", "containers").([]any)
	if !ok || len(containers) != 1 {
		return false, match.ErrEvidence
	}
	container, ok := containers[0].(map[string]any)
	if !ok {
		return false, match.ErrEvidence
	}
	image, ok := container["image"].(string)
	if !ok {
		return false, match.ErrEvidence
	}
	_, hash, ok := strings.Cut(image, "@")
	if !ok {
		return false, match.ErrEvidence
	}
	w.ArtifactDigest = hash
	if executorcodec.ValidateCreate(w) != nil {
		return false, match.ErrEvidence
	}
	actual, err := parse(body)
	if err != nil {
		return false, err
	}
	status := 200
	if s.Presence == "absent" {
		status = 404
	}
	decoded, err := kubeobserve.ParseResponse(status, body, q, s.ObservedAt)
	if err != nil || decoded.Presence != s.Presence || decoded.UID != s.UID || decoded.ResourceVersion != s.ResourceVersion || decoded.Generation != s.Generation || !decoded.CreatedAt.Equal(s.CreatedAt) || !slices.Equal(decoded.Managers, s.Managers) {
		return false, match.ErrEvidence
	}
	if s.Presence == "absent" {
		return false, nil
	}
	for _, path := range [][]string{{"apiVersion"}, {"kind"}, {"metadata", "name"}, {"metadata", "namespace"}, {"spec", "selector", "matchLabels"}, {"spec", "template", "metadata", "labels"}, {"spec", "template", "spec", "containers"}} {
		d, a := at(desired, path...), at(actual, path...)
		if len(path) == 4 && path[3] == "containers" {
			list, ok := a.([]any)
			if !ok || len(list) != 1 {
				return false, nil
			}
			got, ok := list[0].(map[string]any)
			if !ok || got["name"] != container["name"] || got["image"] != container["image"] {
				return false, nil
			}
			continue
		}
		if !reflect.DeepEqual(d, a) {
			return false, nil
		}
	}
	annotations, ok := at(actual, "metadata", "annotations").(map[string]any)
	if !ok || annotations[e.OwnerAnnotation] != e.OwnerRef {
		return false, nil
	}
	replicas := at(desired, "spec", "replicas")
	if replicas == nil {
		replicas = json.Number("1")
	}
	if !reflect.DeepEqual(replicas, at(actual, "spec", "replicas")) {
		return false, nil
	}
	return true, nil
}

func at(root any, path ...string) any {
	for _, key := range path {
		m, ok := root.(map[string]any)
		if !ok {
			return nil
		}
		root = m[key]
	}
	return root
}

// parse rejects ambiguity throughout the response, including fields outside
// the predicate. Unknown API-added keys are retained without Go case folding.
func parse(data []byte) (any, error) {
	if len(data) == 0 || len(data) > 1048576 || !dsse.ValidJSONEncoding(data) {
		return nil, match.ErrEvidence
	}
	d := json.NewDecoder(bytes.NewReader(data))
	d.UseNumber()
	v, err := node(d, 0)
	if err != nil {
		return nil, err
	}
	if _, err = d.Token(); err != io.EOF {
		return nil, match.ErrEvidence
	}
	return v, nil
}
func node(d *json.Decoder, depth int) (any, error) {
	if depth > 64 {
		return nil, match.ErrEvidence
	}
	t, err := d.Token()
	if err != nil {
		return nil, match.ErrEvidence
	}
	if delimiter, ok := t.(json.Delim); ok {
		switch delimiter {
		case '{':
			m := map[string]any{}
			for d.More() {
				t, err := d.Token()
				key, ok := t.(string)
				if err != nil || !ok || len(m) >= 256 {
					return nil, match.ErrEvidence
				}
				for existing := range maps.Keys(m) {
					if strings.EqualFold(existing, key) {
						return nil, match.ErrEvidence
					}
				}
				v, err := node(d, depth+1)
				if err != nil {
					return nil, err
				}
				m[key] = v
			}
			end, err := d.Token()
			if err != nil || end != json.Delim('}') {
				return nil, match.ErrEvidence
			}
			return m, nil
		case '[':
			values := []any{}
			for d.More() {
				if len(values) >= 256 {
					return nil, match.ErrEvidence
				}
				v, err := node(d, depth+1)
				if err != nil {
					return nil, err
				}
				values = append(values, v)
			}
			end, err := d.Token()
			if err != nil || end != json.Delim(']') {
				return nil, match.ErrEvidence
			}
			return values, nil
		}
		return nil, match.ErrEvidence
	}
	return t, nil
}
func digest(data []byte) string {
	sum := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(sum[:])
}
