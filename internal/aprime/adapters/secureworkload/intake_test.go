package secureworkload

import (
	"context"
	"crypto/sha256"
	"errors"
	"fmt"
	"strings"
	"testing"

	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"

	"pipeline-tool/internal/aprime/application/executor"
	app "pipeline-tool/internal/aprime/application/releaseadmission"
	"pipeline-tool/internal/aprime/application/releaseauth"
)

// intakeContext exercises projection and identity matching. Its opaque test body
// never enters the production command's independent Deployment codec.
func intakeContext() app.Context {
	body := []byte("{\"fixture\":true}\n")
	e := releaseauth.Expected{
		CanonicalizationVersion: executor.TemplateBytesV2, Namespace: "test-ns", ResourceName: "release",
		DeploymentName: "web", Container: "app", ClientRequestID: "request-a", TransportProfile: "direct_mtls",
		SourceRevision: strings.Repeat("b", 40), ClusterIdentity: "sha256:" + strings.Repeat("a", 64),
		ArtifactDigest: "sha256:" + strings.Repeat("c", 64), AuthorizationLocator: "auth-a",
		SpecDigest: fmt.Sprintf("sha256:%x", sha256.Sum256(body)),
	}
	return app.Context{Expected: e, Intent: app.Intent{ID: "intent", Stream: "stream", Revision: 1, Principal: "ci", AuthorizationID: "auth", GuardPolicyDigest: "guard",
		Name: e.DeploymentName, Container: e.Container, RequestKey: e.ClientRequestID, Transport: e.TransportProfile, ArtifactDigest: e.ArtifactDigest, SpecDigest: e.SpecDigest, Template: body}}
}

// TestIntakeReadsCurrentObject distinguishes API identity from Git metadata and
// exercises a new read after a failed submission. Store replay stays authoritative.
func TestIntakeReadsCurrentObject(t *testing.T) {
	c := intakeContext()
	obj, err := DesiredWorkload(c)
	if err != nil {
		t.Fatal(err)
	}
	obj.SetUID("first")
	obj.SetGeneration(2)
	obj.SetResourceVersion("10")
	req := reconcile.Request{NamespacedName: client.ObjectKeyFromObject(obj)}
	reader := &retainReader{obj: obj}
	var seen []app.WorkloadOrigin
	failed := errors.New("unconfirmed")
	controller, err := newIntake(reader, c, func(_ context.Context, o app.WorkloadOrigin) error {
		seen = append(seen, o)
		if len(seen) == 1 {
			return failed
		}
		return nil
	})
	if err != nil {
		t.Fatal(err)
	}
	if _, err = controller.Reconcile(t.Context(), req); !errors.Is(err, failed) {
		t.Fatalf("lost error %v", err)
	}
	obj.SetUID("replacement")
	obj.SetResourceVersion("20")
	obj.SetGeneration(1)
	obj.Object["status"] = map[string]any{"observedGeneration": int64(1)}
	obj.SetAnnotations(map[string]string{"argocd.argoproj.io/tracking-id": "other"})
	if _, err = controller.Reconcile(t.Context(), req); err != nil {
		t.Fatal(err)
	}
	if len(seen) != 2 || reader.reads != 2 || seen[0].UID != "first" || seen[0].Generation != 2 ||
		seen[1].UID != "replacement" || seen[1].Generation != 1 || seen[1].ClientRequestID != c.Expected.ClientRequestID ||
		seen[1].SpecDigest != c.Expected.SpecDigest || seen[1].ClusterIdentity != c.Expected.ClusterIdentity {
		t.Fatalf("wrong origins %+v", seen)
	}
	ts := metav1.Now()
	obj.SetDeletionTimestamp(&ts)
	if _, err = controller.Reconcile(t.Context(), req); err != nil {
		t.Fatal(err)
	}
	reader.obj = nil
	if _, err = controller.Reconcile(t.Context(), req); err != nil {
		t.Fatal(err)
	}
	req.Name = "elsewhere"
	if _, err = controller.Reconcile(t.Context(), req); err != nil || reader.reads != 4 || len(seen) != 2 {
		t.Fatal("absence, deletion or other name reached intake")
	}
}

// TestIntakeRejectsDifferentSpec ensures unsupported runtimes, extra verification
// claims and even template whitespace cannot silently select a Kubernetes release.
func TestIntakeRejectsDifferentSpec(t *testing.T) {
	c := intakeContext()
	obj, err := DesiredWorkload(c)
	if err != nil {
		t.Fatal(err)
	}
	obj.SetUID("u")
	obj.SetResourceVersion("7")
	obj.SetGeneration(1)
	reader := &retainReader{}
	controller, err := newIntake(reader, c, func(context.Context, app.WorkloadOrigin) error { t.Fatal("unexpected admission"); return nil })
	if err != nil {
		t.Fatal(err)
	}
	req := reconcile.Request{NamespacedName: client.ObjectKeyFromObject(obj)}
	cases := map[string]string{
		"target.kind": "Podman", "target.clusterIdentity": "elsewhere", "target.deploymentName": "other",
		"target.container": "other", "target.extra": "jail", "revision": "another", "clientRequestID": "x",
		"deploymentTemplate": strings.TrimSpace(string(c.Intent.Template)), "authorizationLocator": "elsewhere",
		"artifactDigest": "other", "transportProfile": "other", "deletionPolicy": "Delete", "p2p": "ok",
	}
	for field, value := range cases {
		reader.obj = obj.DeepCopy()
		path := append([]string{"spec"}, strings.Split(field, ".")...)
		if err := unstructured.SetNestedField(reader.obj.Object, value, path...); err != nil {
			t.Fatal(err)
		}
		if _, err = controller.Reconcile(t.Context(), req); !errors.Is(err, ErrIntake) {
			t.Errorf("%s: %v", field, err)
		}
	}
	c.Intent.Template[0] = 'X'
	if _, err := DesiredWorkload(c); err == nil {
		t.Fatal("template digest not checked")
	}
}
