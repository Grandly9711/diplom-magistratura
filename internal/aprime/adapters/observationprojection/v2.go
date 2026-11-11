package observationprojection

import (
	"encoding/json"
	"reflect"
	"slices"
	"strings"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/kubeobserve"
	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
)

// CodecV2 compares the explicit v2 Deployment body with a signed exact GET.
// Only listed API defaults may extend the protected spec/template; injected
// fields refuse matching. It observes no Pod, rollout, causality or ownership.
// Callers authenticate current Witness trust/challenge before invoking it.
type CodecV2 struct{}

// Compare authenticates raw byte hashes/response metadata, validates the strict
// retained v2 template, and compares every protected field after known defaults.
// A valid differing object returns false; ambiguity or inconsistent bytes error.
func (CodecV2) Compare(e match.Expected, m obs.Message, body []byte) (bool, error) {
	q, s := m.Challenge, m.Snapshot
	if digest(e.Template) != e.TemplateDigest || digest(body) != s.ResponseDigest {
		return false, match.ErrEvidence
	}
	desired, err := parse(e.Template)
	if err != nil {
		return false, match.ErrEvidence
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
	w := executor.Wire{Namespace: q.Namespace, Name: q.Name, Container: q.Container, OwnerAnnotation: e.OwnerAnnotation, OwnerRef: e.OwnerRef, ArtifactDigest: hash, Body: e.Template}
	if !ok || executorcodec.ValidateCreateV2(w) != nil {
		return false, match.ErrEvidence
	}
	actual, err := parse(body)
	if err != nil {
		return false, match.ErrEvidence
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
	for _, path := range [][]string{{"apiVersion"}, {"kind"}, {"metadata", "name"}, {"metadata", "namespace"}} {
		if !reflect.DeepEqual(at(desired, path...), at(actual, path...)) {
			return false, nil
		}
	}
	annotations, ok := at(actual, "metadata", "annotations").(map[string]any)
	if !ok || annotations[e.OwnerAnnotation] != e.OwnerRef || at(actual, "metadata", "deletionTimestamp") != nil {
		return false, nil
	}
	return sameV2(at(desired, "spec"), at(actual, "spec"), "spec"), nil
}

// v2Defaults is a closed server-default allowance, not arbitrary field pruning.
// Values are compared with the same lossless JSON number representation as parse.
// Any unlisted Pod/container extension (including empty or null) differs.
var v2Defaults = map[string]any{
	"spec.minReadySeconds":                                     json.Number("0"),
	"spec.progressDeadlineSeconds":                             json.Number("600"),
	"spec.revisionHistoryLimit":                                json.Number("10"),
	"spec.template.metadata.creationTimestamp":                 nil,
	"spec.template.spec.dnsPolicy":                             "ClusterFirst",
	"spec.template.spec.restartPolicy":                         "Always",
	"spec.template.spec.schedulerName":                         "default-scheduler",
	"spec.template.spec.terminationGracePeriodSeconds":         json.Number("30"),
	"spec.template.spec.enableServiceLinks":                    true,
	"spec.template.spec.serviceAccount":                        "app-runtime",
	"spec.template.spec.containers.*.terminationMessagePath":   "/dev/termination-log",
	"spec.template.spec.containers.*.terminationMessagePolicy": "File",
}

func sameV2(desired, actual any, path string) bool {
	return sameProjected(desired, actual, path, v2Defaults)
}

func sameProjected(desired, actual any, path string, defaults map[string]any) bool {
	switch d := desired.(type) {
	case map[string]any:
		a, ok := actual.(map[string]any)
		if !ok {
			return false
		}
		for key, value := range d {
			got, exists := a[key]
			if !exists || !sameProjected(value, got, path+"."+key, defaults) {
				return false
			}
		}
		for key, value := range a {
			if _, exists := d[key]; exists {
				continue
			}
			want, allowed := defaults[path+"."+key]
			if !allowed || !reflect.DeepEqual(value, want) {
				return false
			}
		}
		return true
	case []any:
		a, ok := actual.([]any)
		if !ok || len(a) != len(d) {
			return false
		}
		for i := range d {
			if !sameProjected(d[i], a[i], path+".*", defaults) {
				return false
			}
		}
		return true
	default:
		return reflect.DeepEqual(desired, actual)
	}
}
