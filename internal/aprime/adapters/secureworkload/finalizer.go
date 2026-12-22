package secureworkload

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"slices"
	"time"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"pipeline-tool/internal/aprime/application/workloadretain"
	"sigs.k8s.io/controller-runtime/pkg/builder"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/event"
	"sigs.k8s.io/controller-runtime/pkg/handler"
	"sigs.k8s.io/controller-runtime/pkg/manager"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
	"sigs.k8s.io/controller-runtime/pkg/source"
)

// LifecycleFinalizer is the single metadata entry owned by the Retain v2 profile.
const LifecycleFinalizer = "aprime.pipeline-tool.dev/lifecycle"

const (
	lifecycleReconcileTimeout = 45 * time.Second
	lifecycleReadDelay        = 100 * time.Millisecond
)

// LifecycleStore checks the first CR admission, current store and safe release
// conditions before the controller can add or remove its metadata entry.
type LifecycleStore interface {
	// ReadLifecycleVersion supplies the scoped primary's version before the API GET.
	ReadLifecycleVersion(context.Context, workloadretain.Registration) (int64, error)
	FinalizeLifecycle(context.Context, workloadretain.Registration, workloadretain.Observation) (workloadretain.Decision, error)
}

// finalizerController owns the NeGNU SHUE lifecycle finalizer on one registered SecureWorkload
// UID. A watch event selects a name, an uncached API read supplies live metadata, and the
// enrolled store decides the lifecycle action. The writer is used for a conditional
// metadata patch when that action requires it.
type finalizerController struct {
	reader  client.Reader
	writer  client.Writer
	store   LifecycleStore
	binding workloadretain.Registration
	gvk     schema.GroupVersionKind
	record  func(workloadretain.Decision) error
}

// RegisterFinalizer handles one opt-in UID. Every retry reads the primary and API again.
// The SQL decision commits before PATCH, and a later independent GET confirms it.
func RegisterFinalizer(mgr manager.Manager, store LifecycleStore, b workloadretain.Registration, record func(workloadretain.Decision) error) error {
	if mgr == nil || store == nil || record == nil || !validRegistration(b) {
		return ErrProjection
	}
	gvk := schema.GroupVersionKind{Group: b.APIGroup, Version: "v1alpha1", Kind: "SecureWorkload"}
	obj := &unstructured.Unstructured{}
	obj.SetGroupVersionKind(gvk)
	r := &finalizerController{mgr.GetAPIReader(), mgr.GetClient(), store, b, gvk, record}
	// An initial LIST of an already absent UID delivers no object event. Enqueue
	// its registered name once so every process starts with an uncached GET.
	target := obj.DeepCopy()
	target.SetNamespace(b.Target.Namespace)
	target.SetName(b.Target.Name)
	initial := make(chan event.GenericEvent, 1)
	initial <- event.GenericEvent{Object: target}
	close(initial)
	return builder.ControllerManagedBy(mgr).Named("aprime-secureworkload-finalizer").For(obj).
		WatchesRawSource(source.Channel(initial, &handler.EnqueueRequestForObject{})).Complete(r)
}

// Reconcile reads the primary's phase version before looking up the registered name.
// The store decides on the observation only while that version is current. A patch
// tests the observed UID and resource version and preserves foreign finalizers.
func (r *finalizerController) Reconcile(ctx context.Context, req reconcile.Request) (reconcile.Result, error) {
	var done reconcile.Result
	t := r.binding.Target
	if req.Namespace != t.Namespace || req.Name != t.Name {
		return done, nil
	}
	ctx, cancel := context.WithTimeout(ctx, lifecycleReconcileTimeout)
	defer cancel()
	version, err := r.store.ReadLifecycleVersion(ctx, r.binding)
	if err != nil {
		return done, err
	}
	if version < 1 {
		return done, ErrProjection
	}
	var obj unstructured.Unstructured
	obj.SetGroupVersionKind(r.gvk)
	seen := workloadretain.Observation{LifecycleVersion: version}
	err = r.reader.Get(ctx, req.NamespacedName, &obj)
	switch {
	case err == nil:
		live, err := targetFromAPI(&obj, r.gvk, t.ClusterIdentity, t.Namespace, t.Name)
		if err != nil {
			return done, err
		}
		seen.UID, seen.Generation, seen.ResourceVersion = live.UID, live.Generation, obj.GetResourceVersion()
		seen.Held = slices.Contains(obj.GetFinalizers(), LifecycleFinalizer)
		if ts := obj.GetDeletionTimestamp(); ts != nil {
			at := ts.UTC()
			seen.DeletingAt = &at
		}
		raw, err := json.Marshal(obj.Object["spec"])
		if err != nil {
			return done, err
		}
		seen.SpecDigest = fmt.Sprintf("sha256:%x", sha256.Sum256(raw))
		if template, found, err := unstructured.NestedString(obj.Object, "spec", "deploymentTemplate"); err == nil && found {
			seen.TemplateDigest = fmt.Sprintf("sha256:%x", sha256.Sum256([]byte(template)))
		}
		policy, found, err := unstructured.NestedString(obj.Object, "spec", "deletionPolicy")
		switch {
		case err != nil:
			seen.Policy = "invalid"
		case found:
			seen.Policy = policy
		default:
			seen.Policy = "Retain"
		}
	case client.IgnoreNotFound(err) != nil:
		return done, err
	}
	d, err := r.store.FinalizeLifecycle(ctx, r.binding, seen)
	if err != nil {
		return done, err
	}
	if d.PlanID != r.binding.PlanID || d.OperationID == "" {
		return done, ErrProjection
	}
	switch d.Action {
	case "add", "remove":
		add := d.Action == "add"
		if seen.UID != t.UID || seen.ResourceVersion == "" || seen.Policy != "Retain" ||
			seen.Held == add || (seen.DeletingAt == nil) != add || (add && d.Phase != "pinning") || (!add && d.Phase != "releasing") {
			return done, ErrProjection
		}
		if err := r.patch(ctx, &obj, add); err != nil {
			return done, err
		}
	case "hold":
		done.RequeueAfter = 5 * time.Second
	case "retry":
		if d.ObservationVersion != version || d.PhaseVersion <= version {
			return done, ErrProjection
		}
		done.RequeueAfter = lifecycleReadDelay
	case "confirm", "pinned", "released":
	default:
		return done, ErrProjection
	}
	if d.Action == "add" || d.Action == "remove" || d.Action == "confirm" {
		done.RequeueAfter = lifecycleReadDelay
	}
	return done, r.record(d)
}

// UID and resourceVersion tests are executed by the API server in this same
// JSON Patch. Replacing the list preserves every foreign finalizer in order.
func (r *finalizerController) patch(ctx context.Context, obj *unstructured.Unstructured, add bool) error {
	// operation is a JSON Patch instruction. The patch first tests the observed UID
	// and resource version and then writes the finalizer list derived from that same
	// object.
	type operation struct {
		Op    string `json:"op"`
		Path  string `json:"path"`
		Value any    `json:"value"`
	}
	fs := slices.Clone(obj.GetFinalizers())
	if add {
		fs = append(fs, LifecycleFinalizer)
	} else {
		fs = slices.DeleteFunc(fs, func(s string) bool { return s == LifecycleFinalizer })
	}
	data, err := json.Marshal([]operation{
		{"test", "/metadata/uid", string(obj.GetUID())}, {"test", "/metadata/resourceVersion", obj.GetResourceVersion()},
		{"add", "/metadata/finalizers", fs},
	})
	if err != nil {
		return err
	}
	return r.writer.Patch(ctx, obj, client.RawPatch("application/json-patch+json", data), client.FieldOwner("aprime-lifecycle"))
}
