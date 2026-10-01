//go:build b08

package b08ext_test

import (
	"net/http"
	"strings"
	"testing"
)

func pod(namespace, name string, restricted bool) map[string]any {
	container := map[string]any{"name": "app", "image": image("a")}
	spec := map[string]any{"containers": []any{container}}
	if restricted {
		spec["securityContext"] = map[string]any{"runAsNonRoot": true, "seccompProfile": map[string]any{"type": "RuntimeDefault"}}
		container["securityContext"] = map[string]any{
			"allowPrivilegeEscalation": false,
			"capabilities":             map[string]any{"drop": []any{"ALL"}},
		}
	}
	return map[string]any{"apiVersion": "v1", "kind": "Pod", "metadata": map[string]any{"namespace": namespace, "name": name}, "spec": spec}
}

// TestPodSecurityRestricted checks Pod Security admission on real Pod objects
// in a namespace enforcing "restricted". No kubelet or scheduler is needed:
// admission decides at create time and an admitted Pod simply stays Pending.
// It also shows that Deployment acceptance does not prove PSA compliance.
func TestPodSecurityRestricted(t *testing.T) {
	api := newAPI(t)
	namespace := api.namespace(t, map[string]any{
		"pod-security.kubernetes.io/enforce":         "restricted",
		"pod-security.kubernetes.io/enforce-version": "latest",
	})
	pods := "/api/v1/namespaces/" + namespace + "/pods"

	denied := api.call(t, http.MethodPost, pods, "application/json", pod(namespace, "baseline-only", false))
	if reason, _ := statusReason(denied.object); denied.code != http.StatusForbidden || reason != "Forbidden" {
		t.Fatalf("non-restricted Pod: HTTP %d reason %q, want 403 Forbidden (is PodSecurity admission enabled?)", denied.code, reason)
	}
	if message, _ := denied.object["message"].(string); !strings.Contains(message, "violates PodSecurity") {
		t.Fatalf("403 is not a PodSecurity rejection: %q", message)
	}
	api.must(t, http.MethodGet, pods+"/baseline-only", "", nil, http.StatusNotFound)

	admitted := api.must(t, http.MethodPost, pods, "application/json", pod(namespace, "restricted", true), http.StatusCreated)
	t.Logf("restricted Pod admitted: UID=%v", metadata(t, admitted.object)["uid"])

	// The B08 Deployment template has no securityContext. The Deployment is
	// accepted with a warning; its Pods would be rejected later by the
	// ReplicaSet controller's Create, which this bare stand does not run.
	deployment := api.must(t, http.MethodPost, "/apis/apps/v1/namespaces/"+namespace+"/deployments?fieldManager="+fieldManager,
		"application/json", template(namespace, "unrestricted-template", image("a")), http.StatusCreated)
	warned := false
	for _, w := range deployment.warning {
		warned = warned || strings.Contains(w, "would violate PodSecurity")
	}
	if !warned {
		t.Fatalf("Deployment with a non-restricted template was accepted without a PodSecurity warning: %v", deployment.warning)
	}
	t.Logf("Deployment accepted with warning only: %v", deployment.warning)
}
