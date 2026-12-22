package secureworkload

import (
	"context"
	"encoding/json"
	"errors"
	"slices"
	"testing"
	"time"

	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"pipeline-tool/internal/aprime/application/workloadretain"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

// lifecycleReply supplies a configured lifecycle decision or error and captures the
// observation submitted by the controller. Tests can verify which live object metadata
// justified a proposed action.
type lifecycleReply struct {
	decision workloadretain.Decision
	err      error
	seen     []workloadretain.Observation
	version  int64
	readErr  error
	onRead   func()
}

func (s *lifecycleReply) ReadLifecycleVersion(context.Context, workloadretain.Registration) (int64, error) {
	if s.onRead != nil {
		s.onRead()
	}
	return s.version, s.readErr
}

func (s *lifecycleReply) FinalizeLifecycle(_ context.Context, _ workloadretain.Registration, o workloadretain.Observation) (workloadretain.Decision, error) {
	s.seen = append(s.seen, o)
	return s.decision, s.err
}

// lifecyclePatches intercepts patch calls and records their contents so the test can
// inspect the conditional update and preservation of other components' finalizers.
type lifecyclePatches struct {
	client.Writer
	calls [][]byte
}

func (w *lifecyclePatches) Patch(_ context.Context, o client.Object, p client.Patch, _ ...client.PatchOption) error {
	raw, err := p.Data(o)
	w.calls = append(w.calls, raw)
	return err
}

// TestFinalizerRequiresMatchingCommittedDecision checks both the primary-to-API
// boundary and the wire preconditions, including a replacement under the same name.
func TestFinalizerRequiresMatchingCommittedDecision(t *testing.T) {
	gvk := schema.GroupVersionKind{Group: "test.local", Version: "v1alpha1", Kind: "SecureWorkload"}
	b := workloadretain.Registration{PlanID: "plan", Target: Target{ClusterIdentity: "cluster", Namespace: "ns", Name: "release", UID: "one", Generation: 1}}
	key := reconcile.Request{NamespacedName: client.ObjectKey{Namespace: "ns", Name: "release"}}
	obj := &unstructured.Unstructured{Object: map[string]any{"spec": map[string]any{"revision": "one"}}}
	obj.SetGroupVersionKind(gvk)
	obj.SetNamespace("ns")
	obj.SetName("release")
	obj.SetUID("one")
	obj.SetGeneration(1)
	obj.SetResourceVersion("17")
	obj.SetFinalizers([]string{"foreign.example/one"})
	rd := &retainReader{obj: obj}
	wr := &lifecyclePatches{}
	s := &lifecycleReply{version: 1, decision: workloadretain.Decision{PlanID: "plan", OperationID: "operation", Action: "add", Phase: "pinning"}}
	c := finalizerController{rd, wr, s, b, gvk, func(workloadretain.Decision) error { return nil }}
	run := func(count int, bad bool) {
		t.Helper()
		_, err := c.Reconcile(t.Context(), key)
		if (err != nil) != bad || len(wr.calls) != count {
			t.Fatalf("patches=%d error=%v", len(wr.calls), err)
		}
	}
	check := func(index int, rv string, want []string) {
		t.Helper()
		var ops []struct {
			Op, Path string
			Value    json.RawMessage
		}
		if err := json.Unmarshal(wr.calls[index], &ops); err != nil || len(ops) != 3 {
			t.Fatalf("bad patch: %s", wr.calls[index])
		}
		var uid, version string
		var keys []string
		if ops[0].Op != "test" || ops[0].Path != "/metadata/uid" || json.Unmarshal(ops[0].Value, &uid) != nil || uid != "one" ||
			ops[1].Op != "test" || ops[1].Path != "/metadata/resourceVersion" || json.Unmarshal(ops[1].Value, &version) != nil || version != rv ||
			ops[2].Op != "add" || ops[2].Path != "/metadata/finalizers" || json.Unmarshal(ops[2].Value, &keys) != nil || !slices.Equal(keys, want) {
			t.Fatalf("unexpected patch: %s", wr.calls[index])
		}
	}
	s.err = errors.New("commit unavailable")
	run(0, true)
	s.err = nil
	run(1, false)
	check(0, "17", []string{"foreign.example/one", LifecycleFinalizer})
	obj.SetFinalizers([]string{"foreign.example/one", LifecycleFinalizer})
	del := metav1.NewTime(time.Unix(100, 0))
	obj.SetDeletionTimestamp(&del)
	obj.SetResourceVersion("19")
	s.decision.Action, s.decision.Phase = "remove", "pinned"
	run(1, true)
	s.decision.Phase = "releasing"
	obj.SetUID("replacement")
	run(1, true)
	obj.SetUID("one")
	obj.Object["spec"].(map[string]any)["deletionPolicy"] = "Decommission"
	run(1, true)
	delete(obj.Object["spec"].(map[string]any), "deletionPolicy")
	run(2, false)
	check(1, "19", []string{"foreign.example/one"})
	rd.obj = nil
	s.decision.Action, s.decision.Phase = "released", "released"
	run(2, false)
	if s.seen[len(s.seen)-1] != (workloadretain.Observation{LifecycleVersion: 1}) {
		t.Fatal("404 supplied a UID or deletion proof")
	}
}

// TestFinalizerRepeatsBothReadsAfterPhaseChange verifies that the controller
// does not retry a previous observation or patch after the primary asks for a fresh GET.
func TestFinalizerRepeatsBothReadsAfterPhaseChange(t *testing.T) {
	gvk := schema.GroupVersionKind{Group: "test.local", Version: "v1alpha1", Kind: "SecureWorkload"}
	b := workloadretain.Registration{PlanID: "plan", Target: Target{Namespace: "ns", Name: "release", UID: "one", Generation: 1}}
	key := reconcile.Request{NamespacedName: client.ObjectKey{Namespace: b.Target.Namespace, Name: b.Target.Name}}
	reader, writer := &retainReader{}, &lifecyclePatches{}
	store := &lifecycleReply{version: 1, readErr: ErrProjection, decision: workloadretain.Decision{
		PlanID: "plan", OperationID: "operation", Action: "retry", Phase: "pinned", ObservationVersion: 1, PhaseVersion: 2,
	}}
	var recorded []string
	controller := finalizerController{reader, writer, store, b, gvk, func(d workloadretain.Decision) error {
		recorded = append(recorded, d.Action)
		return nil
	}}
	if _, err := controller.Reconcile(t.Context(), key); err == nil || reader.reads != 0 || len(store.seen) != 0 {
		t.Fatal("GET or decision without a phase version")
	}
	store.readErr = nil
	phaseReads := 0
	store.onRead = func() {
		if reader.reads != phaseReads {
			t.Fatal("GET happened before the phase version read")
		}
		phaseReads++
	}
	result, err := controller.Reconcile(t.Context(), key)
	if err != nil || result.RequeueAfter != lifecycleReadDelay || phaseReads != 1 || reader.reads != 1 ||
		len(store.seen) != 1 || len(writer.calls) != 0 {
		t.Fatalf("stale observation produced a patch or no retry: %+v %v", result, err)
	}
	store.version = 2
	store.decision = workloadretain.Decision{Action: "pinned", Phase: "pinned", PlanID: "plan", OperationID: "operation"}
	reader.obj = &unstructured.Unstructured{}
	reader.obj.SetGroupVersionKind(gvk)
	reader.obj.SetNamespace(b.Target.Namespace)
	reader.obj.SetName(b.Target.Name)
	reader.obj.SetUID("one")
	reader.obj.SetGeneration(1)
	reader.obj.SetResourceVersion("43")
	reader.obj.SetFinalizers([]string{LifecycleFinalizer})
	if _, err := controller.Reconcile(t.Context(), key); err != nil {
		t.Fatal(err)
	}
	if phaseReads != 2 || reader.reads != 2 || len(store.seen) != 2 || len(writer.calls) != 0 ||
		!slices.Equal(recorded, []string{"retry", "pinned"}) ||
		store.seen[0] != (workloadretain.Observation{LifecycleVersion: 1}) ||
		store.seen[1].LifecycleVersion != 2 || !store.seen[1].Held || store.seen[1].ResourceVersion != "43" {
		t.Fatalf("expected fresh version and GET after retry: %+v, recorded %v", store.seen, recorded)
	}
	store.decision = workloadretain.Decision{Action: "retry", Phase: "pinned", PlanID: "plan", OperationID: "operation",
		ObservationVersion: 1, PhaseVersion: 3}
	if result, err := controller.Reconcile(t.Context(), key); !errors.Is(err, ErrProjection) ||
		result.RequeueAfter != 0 || len(recorded) != 2 || len(writer.calls) != 0 {
		t.Fatalf("retry for a different observation escaped the controller: %+v %v", result, err)
	}
}
