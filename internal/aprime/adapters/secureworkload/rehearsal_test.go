//go:build rehearsal

package secureworkload

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"testing"

	rbac "k8s.io/api/rbac/v1"
	ext "k8s.io/apiextensions-apiserver/pkg/apis/apiextensions/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/yaml"
)

// renderRehearsal runs only the local Kustomize subcommand. Each package has
// one object per expected kind, so an extra resource cannot disappear in a map.
func renderRehearsal(t *testing.T, directory string, count int) map[string]json.RawMessage {
	t.Helper()
	kubectl := os.Getenv("APRIME_KUBECTL")
	if !filepath.IsAbs(kubectl) {
		t.Fatal("APRIME_KUBECTL must be the absolute path to kubectl")
	}
	cmd := exec.CommandContext(t.Context(), kubectl, "kustomize", directory)
	cmd.Stderr = os.Stderr
	out, err := cmd.Output()
	if err != nil {
		t.Fatalf("kustomize %s: %v", directory, err)
	}
	decoder := yaml.NewYAMLOrJSONDecoder(bytes.NewReader(out), 4096)
	objects := make(map[string]json.RawMessage)
	for {
		var raw json.RawMessage
		err := decoder.Decode(&raw)
		if errors.Is(err, io.EOF) {
			break
		}
		if err != nil {
			t.Fatal(err)
		}
		var object unstructured.Unstructured
		if err := json.Unmarshal(raw, &object); err != nil {
			t.Fatal(err)
		}
		kind := object.GetKind()
		if _, exists := objects[kind]; exists {
			t.Fatalf("duplicate kind %s in %s", kind, directory)
		}
		objects[kind] = raw
		t.Logf("%s %s %s/%s", object.GetAPIVersion(), kind, object.GetNamespace(), object.GetName())
	}
	if len(objects) != count {
		t.Fatalf("%s rendered %d objects, want %d", directory, len(objects), count)
	}
	return objects
}

func rehearsalObject[T any](t *testing.T, objects map[string]json.RawMessage, kind, version, namespace, name string) T {
	t.Helper()
	var obj unstructured.Unstructured
	if err := json.Unmarshal(objects[kind], &obj); err != nil {
		t.Fatalf("reading %s: %v", kind, err)
	}
	if obj.GetAPIVersion() != version || obj.GetNamespace() != namespace || obj.GetName() != name {
		t.Fatalf("unexpected identity for %s: %s %s/%s", kind, obj.GetAPIVersion(), obj.GetNamespace(), obj.GetName())
	}
	var value T
	if err := json.Unmarshal(objects[kind], &value); err != nil {
		t.Fatal(err)
	}
	return value
}

// TestStatusRehearsalManifests checks the operator and Git inputs separately
// and passes the actual merged settings to the offline Argo CD CLI.
func TestStatusRehearsalManifests(t *testing.T) {
	root := filepath.Join("..", "..", "..", "..")
	rehearsal := filepath.Join(root, "k8s", "argocd", "status-rehearsal")
	const namespace, name, writer = "test-ns", "release", "aprime-publish-one"
	t.Run("GitDesiredState", func(t *testing.T) {
		objs := renderRehearsal(t, filepath.Join(rehearsal, "workload"), 1)
		cr := rehearsalObject[map[string]any](t, objs, "SecureWorkload", fixtureGroup+"/v1alpha1", namespace, name)
		if len(cr) != 4 || !reflect.DeepEqual(cr["metadata"], map[string]any{"namespace": namespace, "name": name}) ||
			!reflect.DeepEqual(cr["spec"], map[string]any{"revision": "one"}) {
			t.Fatalf("unexpected fields in the Git-owned resource: %v", cr)
		}
	})
	t.Run("PublisherAccess", func(t *testing.T) {
		objs := renderRehearsal(t, filepath.Join(rehearsal, "platform"), 4)
		rehearsalObject[map[string]any](t, objs, "Namespace", "v1", "", namespace)
		crd := rehearsalObject[ext.CustomResourceDefinition](t, objs, "CustomResourceDefinition", ext.SchemeGroupVersion.String(), "", "secureworkloads."+fixtureGroup)
		spec := crd.Spec
		if spec.Group != fixtureGroup || spec.Names.Kind != "SecureWorkload" || spec.Names.Plural != "secureworkloads" ||
			spec.Scope != ext.NamespaceScoped || len(spec.Versions) != 1 {
			t.Fatalf("unexpected CRD scope or resource: %+v", spec)
		}
		v := spec.Versions[0]
		if v.Name != "v1alpha1" || !v.Served || !v.Storage || v.Subresources == nil || v.Subresources.Status == nil {
			t.Fatal("the served storage version must expose /status")
		}
		role := rehearsalObject[rbac.Role](t, objs, "Role", rbac.SchemeGroupVersion.String(), namespace, writer)
		remaining := map[string]string{"secureworkloads": "get", "secureworkloads/status": "update"}
		for _, rule := range role.Rules {
			if len(rule.Resources) != 1 {
				t.Fatalf("unexpected resources in rule: %+v", rule)
			}
			resource := rule.Resources[0]
			verb, ok := remaining[resource]
			if !ok || !reflect.DeepEqual(rule, rbac.PolicyRule{APIGroups: []string{fixtureGroup}, Resources: []string{resource},
				ResourceNames: []string{name}, Verbs: []string{verb}}) {
				t.Fatalf("unexpected publisher permissions: %+v", rule)
			}
			delete(remaining, resource)
		}
		if len(remaining) != 0 {
			t.Fatalf("missing publisher rules: %v", remaining)
		}
		b := rehearsalObject[rbac.RoleBinding](t, objs, "RoleBinding", rbac.SchemeGroupVersion.String(), namespace, writer)
		if b.RoleRef != (rbac.RoleRef{APIGroup: rbac.GroupName, Kind: "Role", Name: writer}) ||
			!reflect.DeepEqual(b.Subjects, []rbac.Subject{{APIGroup: rbac.GroupName, Kind: "User", Name: writer}}) {
			t.Fatalf("unexpected publisher binding: %+v -> %+v", b.Subjects, b.RoleRef)
		}
	})
	t.Run("PublisherAudit", func(t *testing.T) {
		data, err := os.ReadFile(filepath.Join(rehearsal, "publisher-audit.yaml"))
		if err != nil {
			t.Fatal(err)
		}
		var policy map[string]any
		if err := yaml.Unmarshal(data, &policy); err != nil {
			t.Fatal(err)
		}
		want := map[string]any{
			"apiVersion": "audit.k8s.io/v1", "kind": "Policy",
			"omitStages": []any{"RequestReceived", "ResponseStarted"},
			"rules":      []any{map[string]any{"level": "Metadata", "users": []any{writer}}},
		}
		if !reflect.DeepEqual(policy, want) {
			t.Fatalf("unexpected audit policy for %s: %v", writer, policy)
		}
	})
	t.Run("ArgoSettings", func(t *testing.T) {
		base := filepath.Join(root, "conformance", "gitopshealth", "testdata", "argocd-settings")
		objs := renderRehearsal(t, base, 1)
		settings := rehearsalObject[map[string]any](t, objs, "ConfigMap", "v1", "argocd", "argocd-cm")
		prior, err := os.ReadFile(filepath.Join(base, "configmap.yaml"))
		if err != nil {
			t.Fatal(err)
		}
		var want map[string]any
		if err := yaml.Unmarshal(prior, &want); err != nil {
			t.Fatal(err)
		}
		lua, err := os.ReadFile(filepath.Join(root, "k8s", "argocd", "secureworkload-health.lua"))
		if err != nil {
			t.Fatal(err)
		}
		data, ok := want["data"].(map[string]any)
		if !ok || len(data) == 0 {
			t.Fatal("the control ConfigMap must contain an existing setting")
		}
		data["resource.customizations.health."+fixtureGroup+"_SecureWorkload"] = string(lua)
		if !reflect.DeepEqual(settings, want) {
			t.Fatal("the merged argocd-cm must preserve existing fields and add the exact Lua source")
		}
		t.Run("HealthCLI", func(t *testing.T) {
			binary := os.Getenv("APRIME_ARGOCD")
			if binary == "" {
				t.Skip("set APRIME_ARGOCD to evaluate the rendered ConfigMap with Argo CD CLI")
			}
			cm := filepath.Join(t.TempDir(), "argocd-cm.json")
			if err := os.WriteFile(cm, objs["ConfigMap"], 0600); err != nil {
				t.Fatal(err)
			}
			check := exec.CommandContext(t.Context(), "python3", "-I", "-B", "conformance/gitopshealth/check.py",
				"--argocd", binary, "--argocd-cm", cm)
			check.Dir = root
			out, err := check.CombinedOutput()
			t.Logf("Argo CD CLI observations:\n%s", out)
			if err != nil {
				t.Fatal(err)
			}
		})
	})
}
