//go:build envtest

package secureworkload

import (
	"bytes"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"slices"
	"testing"
	"time"

	public "pipeline-tool/internal/aprime/bootstrap/podoutcomeverify"

	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

// Only the fixture administrator holds this CR for observation. Removing the
// fixture finalizer permits the private API to complete the test's deletion.
const retainFixtureFinalizer = "aprime.example.test/hold-for-observation"

func markFixtureForDeletion(t *testing.T, api *localAPI, live *unstructured.Unstructured, capture string) *unstructured.Unstructured {
	t.Helper()
	uid, version := live.GetUID(), live.GetResourceVersion()
	if live.GetDeletionTimestamp() != nil || !slices.Contains(live.GetFinalizers(), retainFixtureFinalizer) {
		t.Fatal("expected a live fixture with its finalizer")
	}
	must(t, api.admin.Delete(t.Context(), live.DeepCopy(), client.Preconditions{UID: &uid, ResourceVersion: &version}))
	pending := readCR(t, api.admin, live.GetName())
	if pending.GetUID() != uid || pending.GetResourceVersion() == version || pending.GetDeletionTimestamp() == nil ||
		!slices.Contains(pending.GetFinalizers(), retainFixtureFinalizer) ||
		!reflect.DeepEqual(live.Object["spec"], pending.Object["spec"]) || !reflect.DeepEqual(live.Object["status"], pending.Object["status"]) {
		t.Fatal("expected the same CR and stored outcome while deletion is pending")
	}
	// This separate client submits the status read before deletion with its
	// original resourceVersion. Record the API reply and check for side effects.
	err := api.status.Status().Update(t.Context(), live.DeepCopy(), client.FieldOwner("aprime-status"))
	var status *apierrors.StatusError
	if !apierrors.IsConflict(err) || !errors.As(err, &status) {
		t.Fatalf("stale status update: %v", err)
	}
	writeFixtureJSON(t, filepath.Join(capture, "stale-put.json"), status.ErrStatus)
	after := readCR(t, api.admin, live.GetName())
	if !reflect.DeepEqual(pending.Object, after.Object) {
		t.Fatal("rejected stale status write changed the terminating resource")
	}
	return pending
}

func releaseFixtureFinalizer(t *testing.T, api *localAPI, pending *unstructured.Unstructured) {
	t.Helper()
	obj := readCR(t, api.admin, pending.GetName())
	if obj.GetUID() != pending.GetUID() || obj.GetDeletionTimestamp() == nil {
		t.Fatal("fixture incarnation is no longer pending deletion")
	}
	finalizers := slices.DeleteFunc(obj.GetFinalizers(), func(s string) bool { return s == retainFixtureFinalizer })
	obj.SetFinalizers(finalizers)
	must(t, api.admin.Update(t.Context(), obj))
}

func readMissingResource(t *testing.T, api *localAPI, name string) metav1.Status {
	t.Helper()
	obj := resource(name, testNamespace)
	err := api.admin.Get(t.Context(), client.ObjectKeyFromObject(obj), obj)
	var status *apierrors.StatusError
	if !apierrors.IsNotFound(err) || !errors.As(err, &status) || status.ErrStatus.Details == nil || status.ErrStatus.Details.Name != name {
		t.Fatalf("administrator expected the named resource to be absent: %v", err)
	}
	return status.ErrStatus
}

// The operator-selected v1 control uses the same verified envelope and writer.
// Its separate directory preserves the store registration and its external pin.
func commandForTerminatingGeneration(t *testing.T, binary, profile, input, capture string, target Target) func() *commandRun {
	t.Helper()
	dir := t.TempDir()
	for _, name := range []string{"config.json", "expected.json", "receipt.json"} {
		data, err := os.ReadFile(filepath.Join(input, name))
		must(t, err)
		writeFixture(t, filepath.Join(dir, name), data)
	}
	pin := enrollCommand(t, dir, target, readProfile(t, input).digest)
	var verified bytes.Buffer
	must(t, public.RunRegistered(t.Context(), dir, pin, &verified))
	writeFixture(t, filepath.Join(capture, "matching-generation.verified.json"), verified.Bytes())
	data, err := os.ReadFile(profile)
	must(t, err)
	var writer map[string]any
	must(t, json.Unmarshal(data, &writer))
	writer["RegistrationDigest"] = pin
	path := writeFixtureJSON(t, filepath.Join(dir, "writer.json"), writer)
	return func() *commandRun { return startStatusCommand(t, binary, path, dir) }
}

// The optional PostgreSQL stand acknowledges each observation after querying
// the live store. Publish the complete snapshot before its readiness marker.
func retainBarrier(t *testing.T, capture, phase string, obj *unstructured.Unstructured) {
	t.Helper()
	writeFixtureJSON(t, filepath.Join(capture, phase+".json"), obj)
	dir := os.Getenv("APRIME_RETAIN_BARRIER")
	if dir == "" {
		return
	}
	writeFixture(t, filepath.Join(dir, phase+".ready"), nil)
	timeout := time.NewTimer(90 * time.Second)
	defer timeout.Stop()
	tick := time.NewTicker(50 * time.Millisecond)
	defer tick.Stop()
	for {
		for _, name := range []string{"abort", phase + ".ack"} {
			_, err := os.Stat(filepath.Join(dir, name))
			if err == nil {
				if name == "abort" {
					t.Fatalf("PostgreSQL stand stopped during %s", phase)
				}
				return
			}
			if !errors.Is(err, os.ErrNotExist) {
				t.Fatal(err)
			}
		}
		select {
		case <-t.Context().Done():
			t.Fatal(t.Context().Err())
		case <-timeout.C:
			t.Fatalf("no PostgreSQL acknowledgement for %s", phase)
		case <-tick.C:
		}
	}
}
