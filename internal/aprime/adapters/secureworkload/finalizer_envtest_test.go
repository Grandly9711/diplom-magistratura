//go:build envtest

package secureworkload

import (
	"bytes"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	"time"

	apps "k8s.io/api/apps/v1"
	auth "k8s.io/api/authorization/v1"
	rbac "k8s.io/api/rbac/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/yaml"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

const finalizerUser = "aprime-lifecycle"
const foreignFinalizer = "fixture.example.test/independent"

// applyLifecyclePolicy installs the shipped policy only in this private API.
func applyLifecyclePolicy(t *testing.T, api *localAPI, path string) {
	t.Helper()
	f, err := os.Open(path)
	must(t, err)
	defer f.Close()
	decoder := yaml.NewYAMLOrJSONDecoder(f, 4096)
	for {
		var u unstructured.Unstructured
		err := decoder.Decode(&u.Object)
		if errors.Is(err, io.EOF) {
			return
		}
		must(t, err)
		must(t, api.admin.Create(t.Context(), &u))
	}
}

func changeLifecyclePatch(t *testing.T, api *localAPI, allowed bool) {
	t.Helper()
	var role rbac.Role
	must(t, api.admin.Get(t.Context(), client.ObjectKey{Namespace: testNamespace, Name: finalizerUser}, &role))
	role.Rules[0].Verbs = []string{"get", "list", "watch"}
	if allowed {
		role.Rules[0].Verbs = append(role.Rules[0].Verbs, "patch")
	}
	must(t, api.admin.Update(t.Context(), &role))
	eventually(t, func() bool {
		s := &auth.SubjectAccessReview{Spec: auth.SubjectAccessReviewSpec{User: finalizerUser, ResourceAttributes: &auth.ResourceAttributes{
			Namespace: testNamespace, Group: fixtureGroup, Resource: "secureworkloads", Verb: "patch", Name: "release"}}}
		must(t, api.admin.Create(t.Context(), s))
		return s.Status.Allowed == allowed
	})
}

// TestManagedFinalizerEnvtest coordinates the real command and API with the
// external PostgreSQL primary. Barriers surround observable I/O, and permit
// process loss without adding fault hooks to the production command.
func TestManagedFinalizerEnvtest(t *testing.T) {
	dir, mode := os.Getenv("APRIME_FINALIZER_DIR"), os.Getenv("APRIME_FINALIZER_CASE")
	if dir == "" {
		t.Skip("requires coordinated local primary")
	}
	api := startAPI(t)
	applyLifecyclePolicy(t, api, "/tmp/lifecycle-policy.yaml")
	ctx := t.Context()
	path := func(n string) string { return filepath.Join(dir, n) }
	signal := func(n string) { writeFixture(t, path(n), nil) }
	wait := func(n string) { awaitDispatchSignal(t, path(n)) }
	key := client.ObjectKey{Namespace: testNamespace, Name: "release"}
	rule := func(resource string, verbs ...string) []rbac.PolicyRule {
		return []rbac.PolicyRule{{
			APIGroups: []string{fixtureGroup}, Resources: []string{resource}, ResourceNames: []string{key.Name}, Verbs: verbs}}
	}
	cfg := api.user(t, finalizerUser, rule("secureworkloads", "get", "list", "watch", "patch"))
	specCfg := api.user(t, "lifecycle-spec", rule("secureworkloads", "get", "patch"))
	delCfg := api.user(t, "lifecycle-delete", rule("secureworkloads", "delete"))
	reader, err := client.New(cfg, client.Options{})
	must(t, err)
	specWriter, err := client.New(specCfg, client.Options{})
	must(t, err)
	deleter, err := client.New(delCfg, client.Options{})
	must(t, err)
	dataCfg := api.user(t, "lifecycle-data-plane", []rbac.PolicyRule{{APIGroups: []string{"apps"}, Resources: []string{"deployments"}, ResourceNames: []string{"application"}, Verbs: []string{"get"}}})
	dataReader, err := client.New(dataCfg, client.Options{})
	must(t, err)
	assertAbsent := func() {
		err := dataReader.Get(ctx, client.ObjectKey{Namespace: testNamespace, Name: "application"}, &apps.Deployment{})
		if !apierrors.IsNotFound(err) {
			t.Fatalf("Deployment GET: %v", err)
		}
	}
	assertAbsent()
	active := resource(key.Name, key.Namespace)
	active.Object["spec"] = map[string]any{"revision": "one", "clientRequestID": "lifecycle-one"}
	witness := mode == "witness-present" || mode == "witness-absent"
	if mode == "marked" || witness {
		body, err := os.ReadFile("/fixtures/dispatch-create.json")
		must(t, err)
		active.Object["spec"] = map[string]any{"revision": strings.Repeat("a", 40), "clientRequestID": "lifecycle-one", "deploymentTemplate": string(body)}
	}
	if mode == "restart" || mode == "pair" || mode == "failover" || mode == "retired" || witness || strings.HasPrefix(mode, "replicas-") {
		active.SetFinalizers([]string{foreignFinalizer})
	}
	must(t, api.spec.Create(ctx, active))
	active = readCR(t, api.admin, key.Name)
	writeFixtureJSON(t, path("active.json"), active)
	kube := api.commandProfile(t, cfg, "", fixtureCluster)
	dataIdentity := api.commandProfile(t, dataCfg, "", fixtureCluster)
	target := map[string]any{"cluster": fixtureCluster, "endpoint": cfg.Host, "spki": api.serverSPKI(t), "data_credential": dataIdentity["CredentialDigest"]}
	if witness {
		enrollOutcomeReaders(t, api, dir, target, mode)
	}
	writeFixtureJSON(t, path("target.json"), target)

	denied := func(w client.Client, patch string) bool {
		err := w.Patch(ctx, active.DeepCopy(), client.RawPatch("application/merge-patch+json", []byte(patch)), client.DryRunAll)
		return err != nil && strings.Contains(err.Error(), "aprime-lifecycle-owner")
	}
	eventually(t, func() bool {
		return denied(specWriter, `{"metadata":{"finalizers":["aprime.pipeline-tool.dev/lifecycle"]}}`)
	})
	if !denied(reader, `{"spec":{"revision":"two"}}`) {
		t.Fatal("field owner policy did not refuse a spec change")
	}
	signal("active.ready")
	wait("enrolled")
	raw, err := os.ReadFile(path("retain-db.json"))
	must(t, err)
	var profile map[string]any
	must(t, json.Unmarshal(raw, &profile))
	if mode != "baseline" {
		profile["Version"] = "aprime-secureworkload-retain/v2"
	}
	profile["API"] = retainAPI(kube)
	writeFixtureJSON(t, path("profile.json"), profile)
	var processes []*retainProcess
	var current *retainProcess
	start := func(name string) {
		current = startRetainProcess(t, dir, name, "profile.json")
		processes = append(processes, current)
	}
	stop := func(crash bool) {
		if current != nil {
			current.stop(t, crash)
		}
	}
	deleteCR := func() {
		obj := readCR(t, api.admin, key.Name)
		uid, rv := obj.GetUID(), obj.GetResourceVersion()
		must(t, deleter.Delete(ctx, obj, client.Preconditions{UID: &uid, ResourceVersion: &rv}))
	}
	awaitPatch := func(code int) {
		eventually(t, func() bool {
			raw, err := os.ReadFile(api.auditFile)
			must(t, err)
			for line := range bytes.Lines(raw) {
				var e struct {
					localAuditEvent
					UserAgent string
				}
				if json.Unmarshal(line, &e) == nil && e.User.Username == finalizerUser && e.UserAgent == "aprime-secureworkload-retain/v2" && e.Verb == "patch" && e.ResponseStatus.Code == code {
					return true
				}
			}
			return false
		})
	}
	snapshot := func(n string, held bool) {
		obj := readCR(t, api.admin, key.Name)
		if slices.Contains(obj.GetFinalizers(), LifecycleFinalizer) != held {
			t.Fatalf("unexpected finalizers in %s: %v", n, obj.GetFinalizers())
		}
		writeFixtureJSON(t, path(n+".json"), obj)
	}
	switch mode {
	case "pair", "failover":
		processes = observeRetainPair(t, api, dir, mode, profile, deleteCR, snapshot)
	case "retired":
		start("owner-change")
		wait("delete")
		deleteCR()
		awaitReplicaDecision(t, path("owner-change.jsonl"), "hold")
		snapshot("held", true)
		signal("held.ready")
		awaitReplicaDecision(t, path("owner-change.jsonl"), "released")
		snapshot("final", false)
		signal("released-ready")
	case "replicas-pin", "replicas-release":
		processes = runRetainReplicas(t, api, dir, mode, profile, deleteCR, snapshot, awaitPatch)
	case "baseline":
		start("previous")
		awaitWatchedGET(t, api, finalizerUser, "aprime-secureworkload-retain/v1", string(active.GetUID()), active.GetResourceVersion(), false, time.Time{})
		deleteCR()
		eventually(t, func() bool {
			for _, e := range watchedEvents(t, api.auditFile, finalizerUser) {
				if e.Verb == "get" && e.ResponseStatus.Code == 404 {
					return true
				}
			}
			return false
		})
		signal("absent.ready")
	case "missing", "recreated":
		deleteCR()
		if mode == "recreated" {
			next := resource(key.Name, key.Namespace)
			next.Object["spec"] = active.Object["spec"]
			must(t, api.spec.Create(ctx, next))
			writeFixtureJSON(t, path("replacement.json"), readCR(t, api.admin, key.Name))
		}
		start("first-read")
		signal("absent.ready")
	case "restart":
		start("before-pin")
		eventually(t, func() bool {
			return slices.Contains(readCR(t, api.admin, key.Name).GetFinalizers(), LifecycleFinalizer)
		})
		snapshot("added", true)
		signal("added.ready")
		wait("stop-pin")
		stop(true)
		signal("pin-stopped")
		wait("resume-pin")
		start("after-pin")
		wait("delete")
		changeLifecyclePatch(t, api, false)
		deleteCR()
		awaitPatch(403)
		snapshot("patch-denied", true)
		signal("held.ready")
		wait("stop-release")
		stop(true)
		signal("release-stopped")
		changeLifecyclePatch(t, api, true)
		wait("resume-release")
		start("after-closure")
		eventually(t, func() bool {
			return !slices.Contains(readCR(t, api.admin, key.Name).GetFinalizers(), LifecycleFinalizer)
		})
		snapshot("removed", false)
		signal("removed.ready")
		wait("stop-confirm")
		stop(true)
		signal("confirm-stopped")
		wait("resume-confirm")
		start("confirm")
	case "marked", "bound", "witness-present", "witness-absent":
		start(mode)
		wait("delete")
		deleteCR()
		snapshot("held", true)
		signal("held.ready")
	case "sole":
		start("sole")
		wait("delete")
		snapshot("added", true)
		deleteCR()
		eventually(t, func() bool {
			obj := resource(key.Name, key.Namespace)
			return apierrors.IsNotFound(api.admin.Get(ctx, key, obj))
		})
		signal("absent.ready")
	default:
		t.Fatalf("unknown fixture mode %q", mode)
	}
	wait("finish")
	stop(false)
	if mode == "restart" {
		snapshot("final", false)
	}
	if mode == "marked" || mode == "bound" || witness {
		snapshot("final", true)
	}
	if mode == "witness-present" {
		var observed apps.Deployment
		must(t, dataReader.Get(ctx, client.ObjectKey{Namespace: testNamespace, Name: "application"}, &observed))
		writeFixtureJSON(t, path("deployment-final.json"), &observed)
	} else {
		assertAbsent()
	}
	writeFixtureJSON(t, path("processes.json"), processes)
	raw, err = os.ReadFile(api.auditFile)
	must(t, err)
	writeFixture(t, path("audit.jsonl"), raw)
}
