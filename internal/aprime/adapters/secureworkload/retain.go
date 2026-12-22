package secureworkload

import (
	"context"
	"strings"

	"pipeline-tool/internal/aprime/application/workloadretain"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/apimachinery/pkg/util/validation"
	"sigs.k8s.io/controller-runtime/pkg/builder"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/manager"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

// RetainStore is the lifecycle reader's sole store capability. The first SQL
// closure and its local observation receipt must commit together.
type RetainStore interface {
	Retain(context.Context, workloadretain.Registration, workloadretain.Deletion) (workloadretain.Receipt, error)
}

// lifecycle observes deletion for one registered SecureWorkload and asks the Retain store
// to record the corresponding plan closure. It has a read-only Kubernetes capability and
// emits the store receipt to its configured recorder.
type lifecycle struct {
	reader  client.Reader
	store   RetainStore
	binding workloadretain.Registration
	gvk     schema.GroupVersionKind
	record  func(workloadretain.Receipt) error
}

// RegisterRetain watches one registered CR. A notification triggers a fresh
// named GET. Only the held, deleting UID can cause a store call. A failed read
// or uncertain commit is retried through a new read by the controller queue.
func RegisterRetain(mgr manager.Manager, store RetainStore, b workloadretain.Registration, record func(workloadretain.Receipt) error) error {
	if mgr == nil || store == nil || record == nil || !validRegistration(b) {
		return ErrProjection
	}
	gvk := schema.GroupVersionKind{Group: b.APIGroup, Version: "v1alpha1", Kind: "SecureWorkload"}
	obj := &unstructured.Unstructured{}
	obj.SetGroupVersionKind(gvk)
	r := &lifecycle{reader: mgr.GetAPIReader(), store: store, binding: b, gvk: gvk, record: record}
	return builder.ControllerManagedBy(mgr).Named("aprime-secureworkload-retain").For(obj).Complete(r)
}

func validRegistration(b workloadretain.Registration) bool {
	t := b.Target
	return b.ValidIDs() && digest.MatchString(t.ClusterIdentity) && len(validation.IsDNS1123Subdomain(b.APIGroup)) == 0 &&
		len(validation.IsDNS1123Label(t.Namespace)) == 0 && len(validation.IsDNS1123Subdomain(t.Name)) == 0 &&
		t.Generation > 0 && t.UID != "" && strings.TrimSpace(t.UID) == t.UID
}

// Reconcile handles an event for the registered name by reading the live API object. It
// submits deletion metadata only for the enrolled UID at or beyond its first generation.
// Absence and unrelated objects require no action. Read, persistence and receipt-output
// failures propagate to the controller.
func (r *lifecycle) Reconcile(ctx context.Context, req reconcile.Request) (reconcile.Result, error) {
	t := r.binding.Target
	var done reconcile.Result
	if req.Namespace != t.Namespace || req.Name != t.Name {
		return done, nil
	}
	var obj unstructured.Unstructured
	obj.SetGroupVersionKind(r.gvk)
	if err := r.reader.Get(ctx, req.NamespacedName, &obj); err != nil {
		return done, client.IgnoreNotFound(err)
	}
	deletion := obj.GetDeletionTimestamp()
	if deletion == nil || deletion.IsZero() {
		return done, nil
	}
	live, err := targetFromAPI(&obj, r.gvk, t.ClusterIdentity, t.Namespace, t.Name)
	if err != nil {
		return done, err
	}
	if live.UID != t.UID || live.Generation < t.Generation {
		return done, nil
	}
	seen := workloadretain.Deletion{APIGroup: r.binding.APIGroup, ClusterIdentity: live.ClusterIdentity,
		Namespace: live.Namespace, Name: live.Name, UID: live.UID, FirstGeneration: t.Generation,
		Generation: live.Generation, ResourceVersion: obj.GetResourceVersion(), DeletionTimestamp: deletion.Time.UTC()}
	receipt, err := r.store.Retain(ctx, r.binding, seen)
	if err != nil {
		return done, err
	}
	return done, r.record(receipt)
}
