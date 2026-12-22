package secureworkload

import (
	"context"
	"errors"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/application/workloadretain"

	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

// retainReader returns a controlled SecureWorkload and counts GETs. Tests can establish
// that a reconcile event caused an independent read of the registered name.
type retainReader struct {
	client.Reader
	obj   *unstructured.Unstructured
	reads int
}

func (r *retainReader) Get(_ context.Context, key client.ObjectKey, obj client.Object, _ ...client.GetOption) error {
	r.reads++
	if r.obj == nil {
		return apierrors.NewNotFound(schema.GroupResource{Group: "example.test", Resource: "secureworkloads"}, key.Name)
	}
	r.obj.DeepCopyInto(obj.(*unstructured.Unstructured))
	return nil
}

// retainCalls records Retain store invocations with the enrolled binding and deletion
// observation and can simulate a store failure. Assertions cover both the decision and
// the absence of an unexpected write.
type retainCalls struct {
	binding workloadretain.Registration
	reads   []workloadretain.Deletion
	fail    bool
}

func (s *retainCalls) Retain(_ context.Context, b workloadretain.Registration, d workloadretain.Deletion) (workloadretain.Receipt, error) {
	s.binding = b
	s.reads = append(s.reads, d)
	if s.fail {
		return workloadretain.Receipt{}, errors.New("store unavailable")
	}
	return workloadretain.Receipt{PlanID: b.PlanID}, nil
}

// TestRetainReadsRegisteredIncarnation exercises the named API boundary:
// unrelated notifications, a missing or replaced CR, and arbitrary status
// cannot select work. A store failure returns to the queue for a fresh read.
func TestRetainReadsRegisteredIncarnation(t *testing.T) {
	gvk := schema.GroupVersionKind{Group: "example.test", Version: "v1alpha1", Kind: "SecureWorkload"}
	b := workloadretain.Registration{PlanID: "enrolled-plan", APIGroup: gvk.Group, Target: Target{ClusterIdentity: "cluster", Namespace: "enrolled", Name: "release", UID: "one", Generation: 3}}
	key := reconcile.Request{NamespacedName: client.ObjectKey{Namespace: "enrolled", Name: "release"}}
	held := metav1.NewTime(time.Date(2026, 1, 2, 3, 4, 5, 0, time.UTC))
	obj := &unstructured.Unstructured{Object: map[string]any{"status": map[string]any{"operationID": "untrusted"}}}
	obj.SetGroupVersionKind(gvk)
	obj.SetNamespace(key.Namespace)
	obj.SetName(key.Name)
	obj.SetUID("one")
	obj.SetGeneration(3)
	obj.SetResourceVersion("42")
	reader, store := &retainReader{}, &retainCalls{}
	var receipts []workloadretain.Receipt
	w := lifecycle{reader: reader, store: store, binding: b, gvk: gvk, record: func(r workloadretain.Receipt) error { receipts = append(receipts, r); return nil }}
	run := func(req reconcile.Request, calls int, fail bool) {
		t.Helper()
		_, err := w.Reconcile(t.Context(), req)
		if (err != nil) != fail || len(store.reads) != calls {
			t.Fatalf("store calls=%d, error=%v", len(store.reads), err)
		}
	}
	run(reconcile.Request{NamespacedName: client.ObjectKey{Namespace: key.Namespace, Name: "other"}}, 0, false)
	if reader.reads != 0 {
		t.Fatal("read a different name")
	}
	run(key, 0, false)
	reader.obj = obj
	run(key, 0, false)
	obj.SetDeletionTimestamp(&held)
	obj.SetUID("recreated")
	run(key, 0, false)
	obj.SetUID("one")
	obj.SetGeneration(2)
	run(key, 0, false)
	obj.SetGeneration(4)
	store.fail = true
	run(key, 1, true)
	if len(receipts) != 0 {
		t.Fatal("receipt on failed store call")
	}
	store.fail = false
	obj.SetResourceVersion("43")
	run(key, 2, false)
	want := workloadretain.Deletion{APIGroup: gvk.Group, ClusterIdentity: "cluster", Namespace: key.Namespace, Name: key.Name, UID: "one",
		FirstGeneration: 3, Generation: 4, ResourceVersion: "43", DeletionTimestamp: held.Time}
	if store.binding != b || store.reads[0].ResourceVersion != "42" || store.reads[1] != want || len(receipts) != 1 || receipts[0].PlanID != b.PlanID {
		t.Fatalf("unexpected observations or receipts: %+v %+v", store.reads, receipts)
	}
}
