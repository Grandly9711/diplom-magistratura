//go:build envtest

package secureworkload

import (
	"encoding/json"
	"os"
	"path/filepath"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"testing"

	rbac "k8s.io/api/rbac/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
)

// installQueuePolicies uses the shipped single-name admission policy for each
// enrolled fixture name. The second instance gets its own binding in this API.
func installQueuePolicies(t *testing.T, api *localAPI, names []string) {
	t.Helper()
	const path = "/tmp/lifecycle-policy.yaml"
	applyLifecyclePolicy(t, api, path)
	if len(names) == 2 {
		raw, err := os.ReadFile(path)
		must(t, err)
		const condition = "object.metadata.name == 'release'"
		if strings.Count(string(raw), condition) != 1 {
			t.Fatal("fixture needs the single-name lifecycle policy")
		}
		copy := strings.Replace(string(raw), condition, "object.metadata.name == 'release-b'", 1)
		copy = strings.ReplaceAll(copy, "aprime-lifecycle-owner", "aprime-lifecycle-owner-b")
		applyLifecyclePolicy(t, api, writeFixture(t, filepath.Join(t.TempDir(), "policy.yaml"), []byte(copy)))
	}
}

// queueReaders issues two independent API certificates in a group with rights
// to one CR name. A real GET must be forbidden for the other name.
func queueReaders(t *testing.T, api *localAPI, name string) []map[string]any {
	t.Helper()
	group := "retain-queue-" + name
	meta := metav1.ObjectMeta{Namespace: testNamespace, Name: group}
	rules := []rbac.PolicyRule{{APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads"},
		ResourceNames: []string{name}, Verbs: []string{"get", "list", "watch", "patch"}}}
	must(t, api.admin.Create(t.Context(), &rbac.Role{ObjectMeta: meta, Rules: rules}))
	must(t, api.admin.Create(t.Context(), &rbac.RoleBinding{ObjectMeta: meta,
		Subjects: []rbac.Subject{{Kind: "Group", APIGroup: rbac.GroupName, Name: group}},
		RoleRef:  rbac.RoleRef{Kind: "Role", APIGroup: rbac.GroupName, Name: group}}))
	other := "release-b"
	if name == other {
		other = "release"
	}
	var profiles []map[string]any
	for range 2 {
		user, err := api.environment.AddUser(envtest.User{Name: finalizerUser, Groups: []string{group}}, nil)
		must(t, err)
		reader, err := client.New(user.Config(), client.Options{})
		must(t, err)
		obj := resource(other, testNamespace)
		err = reader.Get(t.Context(), client.ObjectKeyFromObject(obj), obj)
		if !apierrors.IsForbidden(err) {
			t.Fatalf("%s could not establish its read boundary for %s: %v", name, other, err)
		}
		profiles = append(profiles, retainAPI(api.commandProfile(t, user.Config(), "", fixtureCluster)))
	}
	return profiles
}

// TestSharedRetainQueue runs two watches per registered object against a
// single private API. The companion primary admits and seals all plans before
// any process starts. Every observation is sampled before the fixture exits.
func TestSharedRetainQueue(t *testing.T) {
	dir := os.Getenv("APRIME_QUEUE_DIR")
	if dir == "" {
		t.Skip("requires the coordinated local PostgreSQL primary")
	}
	names := []string{"release"}
	switch os.Getenv("APRIME_QUEUE_OBJECTS") {
	case "1":
	case "2":
		names = append(names, "release-b")
	default:
		t.Fatal("expected one or two enrolled fixture objects")
	}
	api := startAPI(t)
	installQueuePolicies(t, api, names)
	path := func(name string) string { return filepath.Join(dir, name) }
	ctx := t.Context()
	profiles := map[string][]map[string]any{}
	for _, name := range names {
		obj := resource(name, testNamespace)
		obj.Object["spec"] = map[string]any{"revision": "one", "clientRequestID": "queue-" + name}
		obj.SetFinalizers([]string{foreignFinalizer})
		must(t, api.spec.Create(ctx, obj))
		obj = readCR(t, api.admin, name)
		// Wait for policy activation independently at each enrolled name.
		eventually(t, func() bool {
			patch := client.RawPatch("application/merge-patch+json", []byte(`{"metadata":{"finalizers":["fixture.example.test/independent","aprime.pipeline-tool.dev/lifecycle"]}}`))
			err := api.spec.Patch(ctx, obj.DeepCopy(), patch, client.DryRunAll)
			return err != nil && strings.Contains(err.Error(), "aprime-lifecycle-owner")
		})
		profiles[name] = queueReaders(t, api, name)
		writeFixtureJSON(t, path(name+".active.json"), obj)
	}
	writeFixtureJSON(t, path("target.json"), map[string]string{
		"endpoint": api.statusConfig.Host, "spki": api.serverSPKI(t), "cluster": fixtureCluster, "go": runtime.Version()})
	writeFixture(t, path("targets.ready"), nil)
	awaitDispatchSignal(t, path("enrolled.ready"))
	var workers []*retainProcess
	for _, name := range names {
		raw, err := os.ReadFile(path(name + ".db.json"))
		must(t, err)
		var profile map[string]any
		must(t, json.Unmarshal(raw, &profile))
		for i, kube := range profiles[name] {
			id := name + "-" + strconv.Itoa(i+1)
			profile["API"] = kube
			writeFixtureJSON(t, path(id+".profile.json"), profile)
			p := startRetainProcess(t, dir, id, id+".profile.json")
			p.APIDigest = kube["CredentialDigest"].(string)
			p.SQLLogin = profile["DatabaseUser"].(string)
			p.DBDigest = profile["Database"].(map[string]any)["CredentialDigest"].(string)
			workers = append(workers, p)
		}
	}
	for _, p := range workers {
		awaitReplicaDecision(t, path(p.Phase+".jsonl"), "pinned")
	}
	// A PATCH returning a new resourceVersion records an accepted API change.
	// Queues may combine successive changes to the same key.
	revisions := map[string][]string{}
	for i := range 8 {
		for _, name := range names {
			obj := resource(name, testNamespace)
			patch := client.RawPatch("application/merge-patch+json", []byte(`{"metadata":{"annotations":{"fixture.example.test/round":"`+strconv.Itoa(i)+`"}}}`))
			must(t, api.spec.Patch(ctx, obj, patch))
			revisions[name] = append(revisions[name], obj.GetResourceVersion())
		}
	}
	writeFixtureJSON(t, path("updates.json"), revisions)
	for _, name := range names {
		obj := readCR(t, api.admin, name)
		writeFixtureJSON(t, path(name+".before-delete.json"), obj)
		uid, rv := obj.GetUID(), obj.GetResourceVersion()
		must(t, api.admin.Delete(ctx, obj, client.Preconditions{UID: &uid, ResourceVersion: &rv}))
	}
	for _, p := range workers {
		awaitReplicaDecision(t, path(p.Phase+".jsonl"), "released")
	}
	for _, p := range workers {
		p.stop(t, false)
	}
	writeFixtureJSON(t, path("workers.json"), workers)
	for _, name := range names {
		obj := readCR(t, api.admin, name)
		if !slices.Equal(obj.GetFinalizers(), []string{foreignFinalizer}) || obj.GetDeletionTimestamp() == nil {
			t.Fatalf("unexpected final state for %s: %v", name, obj.GetFinalizers())
		}
		writeFixtureJSON(t, path(name+".final.json"), obj)
	}
}
