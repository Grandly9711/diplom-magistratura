//go:build envtest

package main

import (
	"bytes"
	"context"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	apps "k8s.io/api/apps/v1"
	core "k8s.io/api/core/v1"
	rbac "k8s.io/api/rbac/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/util/yaml"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/envtest"

	"pipeline-tool/internal/aprime/adapters/releasecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
)

// TestObservationEnvtest runs the actual CLI against an isolated API and
// etcd with real mTLS and RBAC. The fixture supplies rollout and runtime
// status because envtest has no kubelet or Deployment controller.
func TestObservationEnvtest(t *testing.T) {
	must := func(err error) {
		t.Helper()
		if err != nil {
			t.Fatal(err)
		}
	}
	const base = "../../k8s/argocd/negnu/"
	assets := os.Getenv("APRIME_ENVTEST_ASSETS")
	if !filepath.IsAbs(assets) {
		t.Fatal("absolute envtest assets required")
	}
	local := false
	env := envtest.Environment{UseExistingCluster: &local, CRDDirectoryPaths: []string{base + "platform/crd.yaml"}, ErrorIfCRDPathMissing: true, ControlPlane: envtest.ControlPlane{Etcd: &envtest.Etcd{Path: filepath.Join(assets, "etcd")}, KubectlPath: filepath.Join(assets, "kubectl")}}
	server := env.ControlPlane.GetAPIServer()
	server.Path = filepath.Join(assets, "kube-apiserver")
	server.SecureServing.Address = "127.0.0.1"
	server.Configure().Set("advertise-address", "127.0.0.1").Set("endpoint-reconciler-type", "none").Set("authorization-mode", "RBAC")
	cfg, err := env.Start()
	t.Cleanup(func() {
		if err := env.Stop(); err != nil {
			t.Error(err)
		}
	})
	must(err)
	admin, err := client.New(cfg, client.Options{})
	must(err)
	ctx, cancel := context.WithTimeout(t.Context(), 45*time.Second)
	defer cancel()
	f, err := os.Open(base + "platform/access.yaml")
	must(err)
	defer f.Close()
	dec := yaml.NewYAMLOrJSONDecoder(f, 4096)
	for _, o := range []client.Object{&core.Namespace{}, &rbac.Role{}, &rbac.RoleBinding{}} {
		must(dec.Decode(o))
		must(admin.Create(ctx, o))
	}
	user, err := env.AddUser(envtest.User{Name: "negnu-observer"}, nil)
	must(err)
	identity := user.Config()
	reader, err := client.New(identity, client.Options{})
	must(err)
	dir := t.TempDir()
	tr, signer := enrolled(t)
	u, err := url.Parse(identity.Host)
	must(err)
	roots := x509.NewCertPool()
	if !roots.AppendCertsFromPEM(identity.CAData) {
		t.Fatal("missing test CA")
	}
	conn, err := tls.Dial("tcp", u.Host, &tls.Config{RootCAs: roots, ServerName: u.Hostname()})
	must(err)
	pin := releasecrypto.Digest(conn.ConnectionState().PeerCertificates[0].RawSubjectPublicKeyInfo)
	conn.Close()
	cert, _ := pem.Decode(identity.CertData)
	p := observerProfile{Cluster: tr.Target.Cluster, TrustFile: config(t, dir+"/trust", tr), WitnessPrivateKey: signer, Address: u.Host,
		CADigest: releasecrypto.Digest(identity.CAData), CredentialDigest: releasecrypto.Digest(cert.Bytes),
		TLS: securetls.Options{ServerName: u.Hostname(), LeafSPKIDigest: pin, CAFile: write(t, dir+"/ca", identity.CAData), CertificateFile: write(t, dir+"/crt", identity.CertData), KeyFile: write(t, dir+"/key", identity.KeyData)}}
	profile := config(t, dir+"/observer", p)
	load := func(name string, obj client.Object) {
		data, err := os.ReadFile(base + "application/" + name + ".json")
		must(err)
		must(json.Unmarshal(data, obj))
		must(admin.Create(ctx, obj))
	}
	var d apps.Deployment
	cr := &unstructured.Unstructured{}
	load("deployment", &d)
	load("request", cr)
	if err := reader.Update(ctx, &d); !apierrors.IsForbidden(err) {
		t.Fatalf("unexpected deployment write: %v", err)
	}
	if err := reader.Update(ctx, cr); !apierrors.IsForbidden(err) {
		t.Fatalf("unexpected spec write: %v", err)
	}
	if err := reader.Get(ctx, client.ObjectKey{Namespace: d.Namespace, Name: "other"}, &apps.Deployment{}); !apierrors.IsForbidden(err) {
		t.Fatalf("unexpected deployment access: %v", err)
	}
	check := func(want string) {
		t.Helper()
		var out, diag bytes.Buffer
		code := run(ctx, []string{"once", profile}, &out, &diag)
		must(admin.Get(ctx, client.ObjectKeyFromObject(cr), cr))
		phase, _, _ := unstructured.NestedString(cr.Object, "status", "phase")
		wire, _, _ := unstructured.NestedString(cr.Object, "status", "envelope")
		if phase != want {
			t.Fatalf("got phase %q want %q (%s)", phase, want, diag.String())
		}
		if want == "Verified" {
			if code != 0 || strings.TrimSpace(out.String()) != wire {
				t.Fatal("uncommitted evidence")
			}
			_, err := verify(ctx, tr, []byte(wire), string(cr.GetUID()), cr.GetGeneration(), time.Now())
			must(err)
		} else if code == 0 || out.Len() != 0 || wire != "" {
			t.Fatal("unconfirmed success")
		}
		if outDir := os.Getenv("NEGNU_SNAPSHOTS"); outDir != "" {
			config(t, filepath.Join(outDir, want+".json"), cr.Object)
		}
	}
	check("Progressing")
	d.Status = apps.DeploymentStatus{ObservedGeneration: d.Generation, Replicas: 1, UpdatedReplicas: 1, AvailableReplicas: 1, ReadyReplicas: 1}
	must(admin.Status().Update(ctx, &d))
	rs := &apps.ReplicaSet{ObjectMeta: metav1.ObjectMeta{Name: "app-rs", Namespace: d.Namespace, OwnerReferences: []metav1.OwnerReference{*metav1.NewControllerRef(&d, apps.SchemeGroupVersion.WithKind("Deployment"))}}, Spec: apps.ReplicaSetSpec{Replicas: d.Spec.Replicas, Selector: d.Spec.Selector, Template: d.Spec.Template}}
	must(admin.Create(ctx, rs))
	rs.Status = apps.ReplicaSetStatus{ObservedGeneration: rs.Generation, Replicas: 1, ReadyReplicas: 1, AvailableReplicas: 1}
	must(admin.Status().Update(ctx, rs))
	pod := &core.Pod{ObjectMeta: *rs.Spec.Template.ObjectMeta.DeepCopy(), Spec: rs.Spec.Template.Spec}
	pod.Namespace = d.Namespace
	pod.Name = "app-pod"
	pod.OwnerReferences = []metav1.OwnerReference{*metav1.NewControllerRef(rs, apps.SchemeGroupVersion.WithKind("ReplicaSet"))}
	must(admin.Create(ctx, pod))
	check("Progressing")
	pod.Status = core.PodStatus{Phase: core.PodRunning, Conditions: []core.PodCondition{{Type: core.PodReady, Status: core.ConditionTrue}}, ContainerStatuses: []core.ContainerStatus{{Name: tr.Target.Container, Ready: true, Image: tr.Target.Image, ImageID: tr.Target.Image, ContainerID: "containerd://sample", State: core.ContainerState{Running: &core.ContainerStateRunning{StartedAt: metav1.Now()}}}}}
	must(admin.Status().Update(ctx, pod))
	check("Verified")
	pod.Status.ContainerStatuses[0].ImageID = "sha256:" + strings.Repeat("b", 64)
	must(admin.Status().Update(ctx, pod))
	check("Degraded")
	pod.Status.ContainerStatuses[0].ImageID = tr.Target.Image
	must(admin.Status().Update(ctx, pod))
	check("Verified")
	must(unstructured.SetNestedField(cr.Object, "foreign", "spec", "release"))
	must(admin.Update(ctx, cr))
	check("Degraded")
}
