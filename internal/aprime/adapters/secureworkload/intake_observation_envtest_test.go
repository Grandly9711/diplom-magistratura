//go:build envtest

package secureworkload

import (
	"os"
	"path/filepath"
	"testing"

	rbac "k8s.io/api/rbac/v1"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

// TestIntakeObservationsEnvtest captures GETs of one named CR across a spec
// update and recreation. Only public API observations leave the private stand.
func TestIntakeObservationsEnvtest(t *testing.T) {
	api := startAPI(t)
	const name = "release"
	cfg := api.user(t, "aprime-intake-observer", []rbac.PolicyRule{{
		APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads"}, ResourceNames: []string{name}, Verbs: []string{"get"},
	}})
	reader, err := client.New(cfg, client.Options{})
	must(t, err)
	dir := os.Getenv("APRIME_INTAKE_OBSERVATIONS")
	if dir == "" {
		dir = t.TempDir()
	} else {
		must(t, os.Mkdir(dir, 0700))
	}
	obj := resource(name, testNamespace)
	obj.Object["spec"] = map[string]any{"revision": "one", "clientRequestID": "request-one"}
	must(t, api.spec.Create(t.Context(), obj))
	first := readCR(t, reader, name)
	obj.Object["spec"] = map[string]any{"revision": "two", "clientRequestID": "request-two"}
	must(t, api.spec.Update(t.Context(), obj))
	next := readCR(t, reader, name)
	must(t, api.admin.Delete(t.Context(), obj))
	replacement := resource(name, testNamespace)
	replacement.Object["spec"] = first.Object["spec"]
	must(t, api.spec.Create(t.Context(), replacement))
	recreated := readCR(t, reader, name)
	if first.GetUID() == "" || first.GetUID() != next.GetUID() || first.GetUID() == recreated.GetUID() ||
		first.GetGeneration() != 1 || next.GetGeneration() != 2 || recreated.GetGeneration() != 1 {
		t.Fatal("API observations do not distinguish update and recreation")
	}
	writeFixtureJSON(t, filepath.Join(dir, "first.json"), first)
	writeFixtureJSON(t, filepath.Join(dir, "next.json"), next)
	writeFixtureJSON(t, filepath.Join(dir, "recreated.json"), recreated)
	t.Logf("named GETs: first=%s/1 update=%s/2 recreated=%s/1", first.GetUID(), next.GetUID(), recreated.GetUID())
}
