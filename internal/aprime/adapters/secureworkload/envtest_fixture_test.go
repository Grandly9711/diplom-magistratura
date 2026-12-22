//go:build envtest

package secureworkload

import (
	"context"
	"encoding/json"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	core "k8s.io/api/core/v1"
	rbac "k8s.io/api/rbac/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/client-go/rest"
	"k8s.io/client-go/transport"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
)

const testNamespace = "test-ns"

var crKind = schema.GroupVersionKind{Group: fixtureGroup, Version: "v1alpha1", Kind: "SecureWorkload"}

// localAPI owns the local API-server environment, enrolled clients for spec and status
// operations and its audit file. Each test can exercise a scoped caller and compare its
// observations against the API log.
type localAPI struct {
	admin, spec, status client.Client
	statusConfig        *rest.Config
	wire                statusWire
	environment         *envtest.Environment
	auditFile           string
}

// statusWire records PUT responses from the API server for one scoped identity.
// The fixture retains only the public resource path and HTTP code.
type statusWire struct {
	mu    sync.Mutex
	codes map[string][]int
}

// roundTripFunc adapts a test function to the HTTP transport interface so a case can
// observe or control a request at the moment the client submits it.
type roundTripFunc func(*http.Request) (*http.Response, error)

func (f roundTripFunc) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func (w *statusWire) wrap(rt http.RoundTripper) http.RoundTripper {
	return roundTripFunc(func(req *http.Request) (*http.Response, error) {
		res, err := rt.RoundTrip(req)
		if res != nil && req.Method == http.MethodPut && strings.HasSuffix(req.URL.Path, "/status") {
			w.mu.Lock()
			w.codes[req.URL.Path] = append(w.codes[req.URL.Path], res.StatusCode)
			w.mu.Unlock()
		}
		return res, err
	})
}

func (w *statusWire) responses(name string) []int {
	w.mu.Lock()
	defer w.mu.Unlock()
	path := "/apis/" + fixtureGroup + "/v1alpha1/namespaces/" + testNamespace + "/secureworkloads/" + name + "/status"
	return append([]int(nil), w.codes[path]...)
}

func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func requireForbidden(t *testing.T, operation string, err error) {
	t.Helper()
	if !apierrors.IsForbidden(err) {
		t.Fatalf("%s: expected Forbidden, got %v", operation, err)
	}
	t.Logf("%s HTTP=403", operation)
}

// startAPI owns an etcd and API server on loopback. It issues separate client
// certificates and installs the namespaced RBAC rules before handing out clients.
func startAPI(t *testing.T) *localAPI {
	t.Helper()
	assets := os.Getenv("APRIME_ENVTEST_ASSETS")
	if !filepath.IsAbs(assets) {
		t.Fatal("APRIME_ENVTEST_ASSETS must name the absolute directory containing the local envtest binaries")
	}
	local := false
	env := envtest.Environment{UseExistingCluster: &local, CRDDirectoryPaths: []string{"testdata"}, ErrorIfCRDPathMissing: true,
		ControlPlane: envtest.ControlPlane{Etcd: &envtest.Etcd{Path: filepath.Join(assets, "etcd")},
			KubectlPath: filepath.Join(assets, "kubectl")}}
	server := env.ControlPlane.GetAPIServer()
	server.Path = filepath.Join(assets, "kube-apiserver")
	server.SecureServing.Address = "127.0.0.1"
	// Clients use this loopback listener directly. An isolated container has
	// no routable address to publish in the kubernetes Service endpoints.
	server.Configure().Set("advertise-address", server.SecureServing.Address).Set("endpoint-reconciler-type", "none")
	for _, path := range []string{server.Path, env.ControlPlane.Etcd.Path, env.ControlPlane.KubectlPath} {
		file, err := os.Stat(path)
		if err != nil || !file.Mode().IsRegular() || file.Mode().Perm()&0111 == 0 {
			t.Fatalf("missing executable envtest asset %s", path)
		}
	}
	server.Configure().Set("authorization-mode", "RBAC")
	auditDir := t.TempDir()
	auditFile := filepath.Join(auditDir, "requests.jsonl")
	auditPolicy := filepath.Join(auditDir, "audit.yaml")
	must(t, os.WriteFile(auditPolicy, []byte(`apiVersion: audit.k8s.io/v1
kind: Policy
omitStages: [RequestReceived, ResponseStarted]
rules:
- level: RequestResponse
  users: [aprime-lifecycle, lifecycle-spec, lifecycle-delete]
  resources:
  - group: aprime.example.test
    resources: ["secureworkloads", "secureworkloads/*"]
- level: RequestResponse
  users: [retain-watch-status, retain-delete-fixture, retain-lifecycle]
  verbs: [get, update, delete]
  resources:
  - group: aprime.example.test
    resources: ["secureworkloads", "secureworkloads/status"]
- level: Metadata
  users: [retain-watch-status, retain-lifecycle]
  resources:
  - group: aprime.example.test
    resources: ["secureworkloads", "secureworkloads/*"]
- level: RequestResponse
  users: [inflight-executor, retain-outcome-executor, retain-outcome-witness]
  namespaces: [test-ns]
  resources:
  - group: apps
    resources: [deployments]
- level: Metadata
  users: [aprime-publish-one, aprime-publish-read]
- level: Metadata
  namespaces: [test-ns]
  resources:
  - group: apps
    resources: ["deployments", "deployments/*"]
`), 0600))
	server.Configure().Set("audit-policy-file", auditPolicy).Set("audit-log-path", auditFile).Set("audit-log-mode", "blocking")
	config, err := env.Start()
	t.Cleanup(func() {
		if err := env.Stop(); err != nil {
			t.Error(err)
		}
	})
	must(t, err)
	api := &localAPI{wire: statusWire{codes: map[string][]int{}}, environment: &env, auditFile: auditFile}
	api.admin, err = client.New(config, client.Options{})
	must(t, err)
	for _, name := range []string{testNamespace, "aprime-other"} {
		must(t, api.admin.Create(t.Context(), &core.Namespace{ObjectMeta: metav1.ObjectMeta{Name: name}}))
	}
	spec := api.user(t, "gitops-spec", []rbac.PolicyRule{{APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads"},
		Verbs: []string{"get", "create", "update", "patch"}}})
	api.spec, err = client.New(spec, client.Options{})
	must(t, err)
	api.statusConfig = api.user(t, "aprime-status", []rbac.PolicyRule{
		{APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads"}, Verbs: []string{"get", "list", "watch"}},
		{APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads/status"}, Verbs: []string{"update"}},
	})
	api.statusConfig.Wrap(transport.WrapperFunc(api.wire.wrap))
	api.status, err = client.New(api.statusConfig, client.Options{})
	must(t, err)
	return api
}

func (api *localAPI) user(t *testing.T, name string, rules []rbac.PolicyRule) *rest.Config {
	t.Helper()
	meta := metav1.ObjectMeta{Namespace: testNamespace, Name: name}
	must(t, api.admin.Create(t.Context(), &rbac.Role{ObjectMeta: meta, Rules: rules}))
	must(t, api.admin.Create(t.Context(), &rbac.RoleBinding{ObjectMeta: meta,
		Subjects: []rbac.Subject{{APIGroup: rbac.GroupName, Kind: "User", Name: name}},
		RoleRef:  rbac.RoleRef{APIGroup: rbac.GroupName, Kind: "Role", Name: name}}))
	principal, err := api.environment.AddUser(envtest.User{Name: name}, nil)
	must(t, err)
	return principal.Config()
}

func resource(name, namespace string) *unstructured.Unstructured {
	u := &unstructured.Unstructured{Object: map[string]any{"spec": map[string]any{"revision": "one"}}}
	u.SetGroupVersionKind(crKind)
	u.SetName(name)
	u.SetNamespace(namespace)
	return u
}

func readCR(t *testing.T, c client.Reader, name string) *unstructured.Unstructured {
	t.Helper()
	u := resource(name, testNamespace)
	must(t, c.Get(t.Context(), client.ObjectKeyFromObject(u), u))
	return u
}

func targetOf(u *unstructured.Unstructured) Target {
	return Target{ClusterIdentity: fixtureCluster, Namespace: u.GetNamespace(), Name: u.GetName(), UID: string(u.GetUID()), Generation: u.GetGeneration()}
}

// projectionSource supplies a fixture projection through the same current-source
// interface the status reconciler uses. Its callback controls the evidence returned for a
// test read.
type projectionSource func(context.Context, Target) (Projection, bool, error)

func (s projectionSource) Current(ctx context.Context, target Target) (Projection, bool, error) {
	return s(ctx, target)
}

// snapshot preserves only the synthetic CR supplied to the local Argo CD CLI.
func snapshot(t *testing.T, name string, u *unstructured.Unstructured) {
	t.Helper()
	t.Logf("snapshot=%s uid=%s generation=%d rv=%s", name, u.GetUID(), u.GetGeneration(), u.GetResourceVersion())
	if dir := os.Getenv("APRIME_GITOPS_SNAPSHOTS"); dir != "" {
		data, err := json.Marshal(u)
		must(t, err)
		file, err := os.OpenFile(filepath.Join(dir, name+".json"), os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		must(t, err)
		_, err = file.Write(data)
		closeErr := file.Close()
		must(t, err)
		must(t, closeErr)
	}
}

func eventually(t *testing.T, condition func() bool) {
	t.Helper()
	deadline := time.After(15 * time.Second)
	for !condition() {
		select {
		case <-deadline:
			t.Fatal("timed out waiting for the status controller")
		case <-time.After(30 * time.Millisecond):
		}
	}
}
