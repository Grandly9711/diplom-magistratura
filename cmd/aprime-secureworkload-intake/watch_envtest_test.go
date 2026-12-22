//go:build envtest

package main

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
	"time"

	core "k8s.io/api/core/v1"
	rbac "k8s.io/api/rbac/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/yaml"
	"k8s.io/client-go/rest"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/envtest"

	app "pipeline-tool/internal/aprime/application/releaseadmission"
)

// TestIntakeWatchEnvtest installs the actual CRD and reader RBAC on a disposable
// API server. A recording callback substitutes for admission, never for a signed
// result. No configured cluster or developer kubeconfig may be used.
func TestIntakeWatchEnvtest(t *testing.T) {
	assets := os.Getenv("APRIME_ENVTEST_ASSETS")
	if !filepath.IsAbs(assets) {
		t.Fatal("absolute APRIME_ENVTEST_ASSETS required")
	}
	local := false
	const base = "../../k8s/argocd/intake"
	env := envtest.Environment{UseExistingCluster: &local, CRDDirectoryPaths: []string{base + "/crd"},
		ErrorIfCRDPathMissing: true, ControlPlane: envtest.ControlPlane{
			Etcd: &envtest.Etcd{Path: filepath.Join(assets, "etcd")}, KubectlPath: filepath.Join(assets, "kubectl"),
		}}
	server := env.ControlPlane.GetAPIServer()
	server.Path = filepath.Join(assets, "kube-apiserver")
	server.SecureServing.Address = "127.0.0.1"
	server.Configure().Set("advertise-address", "127.0.0.1").Set("endpoint-reconciler-type", "none").Set("authorization-mode", "RBAC")
	must := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	cfg, err := env.Start()
	t.Cleanup(func() {
		if err := env.Stop(); err != nil {
			t.Error(err)
		}
	})
	must(err)
	admin, err := client.New(cfg, client.Options{})
	must(err)
	r, err := loadRelease("testdata/release.json")
	must(err)
	ctx, cancel := context.WithTimeout(t.Context(), 40*time.Second)
	defer cancel()
	must(admin.Create(ctx, &core.Namespace{ObjectMeta: metav1.ObjectMeta{Name: r.Context.Expected.Namespace}}))
	f, err := os.Open(base + "/access.yaml")
	must(err)
	defer f.Close()
	decoder := yaml.NewYAMLOrJSONDecoder(f, 4096)
	for _, obj := range []client.Object{&rbac.Role{}, &rbac.RoleBinding{}} {
		must(decoder.Decode(obj))
		must(admin.Create(ctx, obj))
	}
	user, err := env.AddUser(envtest.User{Name: "aprime-intake"}, nil)
	must(err)
	transport, err := rest.TransportFor(user.Config())
	must(err)
	data, err := os.ReadFile(base + "/example/workload/release.json")
	must(err)
	var obj unstructured.Unstructured
	must(json.Unmarshal(data, &obj))
	invalid := obj.DeepCopy()
	must(unstructured.SetNestedField(invalid.Object, "FreeBSDJail", "spec", "target", "kind"))
	if err := admin.Create(ctx, invalid); !apierrors.IsInvalid(err) {
		t.Fatalf("unexpected target accepted: %v", err)
	}
	seen := make(chan app.WorkloadOrigin, 4)
	done := make(chan error, 1)
	go func() {
		done <- runController(ctx, server.SecureServing.URL("https", "/").Host, transport, r, func(ctx context.Context, o app.WorkloadOrigin) error {
			select {
			case seen <- o:
				return nil
			case <-ctx.Done():
				return ctx.Err()
			}
		}, os.Stderr)
	}()
	defer func() {
		cancel()
		select {
		case err := <-done:
			if err != nil {
				t.Error(err)
			}
		case <-time.After(12 * time.Second):
			t.Error("manager did not stop")
		}
	}()
	must(admin.Create(ctx, &obj))
	next := func() app.WorkloadOrigin {
		t.Helper()
		select {
		case o := <-seen:
			return o
		case err := <-done:
			done <- nil
			t.Fatalf("watch stopped: %v", err)
		case <-ctx.Done():
			t.Fatal("missing watch event")
		}
		return app.WorkloadOrigin{}
	}
	first := next()
	if first.UID != string(obj.GetUID()) || first.Generation != obj.GetGeneration() || first.SpecDigest != r.Context.Expected.SpecDigest {
		t.Fatalf("wrong origin %+v", first)
	}
	reader, err := client.New(user.Config(), client.Options{})
	must(err)
	obj.Object["status"] = map[string]any{"observedGeneration": obj.GetGeneration()}
	if err := reader.Status().Update(ctx, obj.DeepCopy()); !apierrors.IsForbidden(err) {
		t.Fatalf("unexpected status permission: %v", err)
	}
	must(admin.Status().Update(ctx, &obj))
	if replay := next(); replay != first {
		t.Fatalf("status changed submission identity: %+v", replay)
	}
	t.Logf("API returned UID %s, generation %d; status replay kept the same origin", first.UID, first.Generation)
}
