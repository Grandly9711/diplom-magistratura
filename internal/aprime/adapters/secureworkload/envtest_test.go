//go:build envtest

package secureworkload

import (
	"context"
	"errors"
	"io"
	"slices"
	"sync/atomic"
	"testing"
	"time"

	apps "k8s.io/api/apps/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"sigs.k8s.io/controller-runtime/pkg/cache"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/manager"
	metrics "sigs.k8s.io/controller-runtime/pkg/metrics/server"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

func TestSecureWorkloadStatusEnvtest(t *testing.T) {
	api := startAPI(t)
	t.Run("namespaced_roles", api.testRoles)
	t.Run("issued_pod_outcome", api.testIssuedPodOutcome)
	t.Run("replay_conflict_and_recreation", api.testPublication)
	t.Run("lost_status_reply", api.testLostReply)
	t.Run("manager_list_watch", api.testManager)
}

func (api *localAPI) testRoles(t *testing.T) {
	ctx := t.Context()
	u := resource("ownership", testNamespace)
	u.Object["status"] = map[string]any{"observedGeneration": int64(19)}
	must(t, api.spec.Create(ctx, u))
	u = readCR(t, api.admin, u.GetName())
	if _, ok := u.Object["status"]; ok || u.GetGeneration() != 1 {
		t.Fatal("main-resource creation persisted caller-supplied status")
	}
	u.Object["status"] = map[string]any{"observedGeneration": int64(1)}
	requireForbidden(t, "spec user PUT /status", api.spec.Status().Update(ctx, u.DeepCopy()))
	requireForbidden(t, "status user PUT main resource", api.status.Update(ctx, u.DeepCopy()))
	foreign := resource("other", "aprime-other")
	must(t, api.admin.Create(ctx, foreign))
	requireForbidden(t, "status user PUT /status in another namespace", api.status.Status().Update(ctx, foreign))
	deployment := &apps.Deployment{ObjectMeta: metav1.ObjectMeta{Namespace: testNamespace, Name: "not-created"}}
	requireForbidden(t, "status user POST Deployment dryRun", api.status.Create(ctx, deployment, client.DryRunAll))
	requireForbidden(t, "spec user POST Deployment dryRun", api.spec.Create(ctx, deployment, client.DryRunAll))
	// Each writer attempts to change the other subresource within an otherwise permitted request.
	must(t, api.spec.Update(ctx, u))
	u = readCR(t, api.admin, u.GetName())
	if _, ok := u.Object["status"]; ok {
		t.Fatal("main resource update changed status")
	}
	u.Object["status"] = map[string]any{"observedGeneration": int64(1)}
	u.Object["spec"] = map[string]any{"revision": "discarded"}
	must(t, api.status.Status().Update(ctx, u))
	u = readCR(t, api.admin, u.GetName())
	if u.Object["spec"].(map[string]any)["revision"] != "one" || u.GetGeneration() != 1 || u.Object["status"] == nil {
		t.Fatalf("unexpected spec/status after subresource update: %v", u.Object)
	}
	t.Log("apiserver preserved revision=one, generation=1 after PUT /status; spec writer's status was discarded")
}

func (api *localAPI) testPublication(t *testing.T) {
	ctx := t.Context()
	u := resource("replay", testNamespace)
	must(t, api.spec.Create(ctx, u))
	req := reconcile.Request{NamespacedName: client.ObjectKeyFromObject(u)}
	first := issued(targetOf(u))
	current := first
	var duringRead func()
	store := projectionSource(func(context.Context, Target) (Projection, bool, error) {
		if duringRead != nil {
			duringRead()
			duringRead = nil
		}
		return current, true, nil
	})
	p, err := NewPublisher(api.status, api.status.Status(), store, fixtureCluster, testNamespace, fixtureGroup, time.Minute)
	must(t, err)
	snapshot(t, "before_publication", u)
	_, err = p.Reconcile(ctx, req)
	must(t, err)
	saved := readCR(t, api.admin, u.GetName())
	if saved.GetGeneration() != 1 || saved.Object["status"].(map[string]any)["operationID"] != first.OperationID {
		t.Fatal("issued projection missing or generation changed on status update")
	}
	snapshot(t, "verified_current", saved)
	_, err = p.Reconcile(ctx, req)
	must(t, err)
	if after := readCR(t, api.admin, u.GetName()); after.GetResourceVersion() != saved.GetResourceVersion() || !slices.Equal(api.wire.responses(u.GetName()), []int{200}) {
		t.Fatal("replay wrote the same projection again")
	}
	t.Logf("replay generation=1 rv_before=%s rv_after=%s status_PUT=%v", saved.GetResourceVersion(), readCR(t, api.admin, u.GetName()).GetResourceVersion(), api.wire.responses(u.GetName()))
	current = Projection{Target: first.Target, Phase: "AttentionRequired", Reason: "OperatorRequired", TransitionTime: first.TransitionTime}
	duringRead = func() {
		latest := readCR(t, api.spec, u.GetName())
		latest.Object["spec"] = map[string]any{"revision": "two"}
		must(t, api.spec.Update(ctx, latest))
	}
	_, err = p.Reconcile(ctx, req)
	if !apierrors.IsConflict(err) || !slices.Equal(api.wire.responses(u.GetName()), []int{200, 409}) {
		t.Fatalf("stale write: expected API conflict, error=%v responses=%v", err, api.wire.responses(u.GetName()))
	}
	newGeneration := readCR(t, api.admin, u.GetName())
	if newGeneration.GetGeneration() != 2 || newGeneration.Object["status"].(map[string]any)["observedGeneration"] != int64(1) {
		t.Fatal("stale status write crossed a spec generation change")
	}
	snapshot(t, "stale_generation", newGeneration)
	_, err = p.Reconcile(ctx, req)
	if !errors.Is(err, ErrProjection) || len(api.wire.responses(u.GetName())) != 2 {
		t.Fatalf("old store projection reached /status: %v", err)
	}
	current.Target = targetOf(newGeneration)
	_, err = p.Reconcile(ctx, req)
	must(t, err)
	attempt := readCR(t, api.admin, u.GetName())
	snapshot(t, "current_attention", attempt)
	must(t, api.admin.Delete(ctx, attempt))
	replacement := resource(u.GetName(), testNamespace)
	must(t, api.spec.Create(ctx, replacement))
	current = first
	_, err = p.Reconcile(ctx, req)
	if !errors.Is(err, ErrProjection) || replacement.GetUID() == u.GetUID() || replacement.GetGeneration() != 1 ||
		readCR(t, api.admin, u.GetName()).Object["status"] != nil || !slices.Equal(api.wire.responses(u.GetName()), []int{200, 409, 200}) {
		t.Fatalf("recreated resource accepted its predecessor's projection: %v", err)
	}
	snapshot(t, "new_uid", replacement)
	t.Logf("old_uid=%s new_uid=%s status_PUT=%v", u.GetUID(), replacement.GetUID(), api.wire.responses(u.GetName()))
}

// lostReply discards a successful API response after the server committed the update.
type lostReply struct{ client.SubResourceWriter }

func (w lostReply) Update(ctx context.Context, obj client.Object, opts ...client.SubResourceUpdateOption) error {
	if err := w.SubResourceWriter.Update(ctx, obj, opts...); err != nil {
		return err
	}
	return io.ErrUnexpectedEOF
}

func (api *localAPI) testLostReply(t *testing.T) {
	u := resource("lost-reply", testNamespace)
	must(t, api.spec.Create(t.Context(), u))
	record := issued(targetOf(u))
	available := false
	var storeErr error
	store := projectionSource(func(context.Context, Target) (Projection, bool, error) { return record, available, storeErr })
	p, err := NewPublisher(api.status, lostReply{api.status.Status()}, store, fixtureCluster, testNamespace, fixtureGroup, time.Minute)
	must(t, err)
	req := reconcile.Request{NamespacedName: client.ObjectKeyFromObject(u)}
	_, err = p.Reconcile(t.Context(), req)
	must(t, err)
	storeErr = errors.New("fixture store unavailable")
	_, err = p.Reconcile(t.Context(), req)
	if !errors.Is(err, storeErr) || len(api.wire.responses(u.GetName())) != 0 {
		t.Fatalf("absent record or unavailable store produced a write: %v", err)
	}
	available, storeErr = true, nil
	_, err = p.Reconcile(t.Context(), req)
	if !errors.Is(err, io.ErrUnexpectedEOF) {
		t.Fatalf("lost reply: %v", err)
	}
	savedRV := readCR(t, api.admin, u.GetName()).GetResourceVersion()
	restarted, err := NewPublisher(api.status, api.status.Status(), store, fixtureCluster, testNamespace, fixtureGroup, time.Minute)
	must(t, err)
	_, err = restarted.Reconcile(t.Context(), req)
	must(t, err)
	if got := readCR(t, api.admin, u.GetName()); got.GetResourceVersion() != savedRV || !slices.Equal(api.wire.responses(u.GetName()), []int{200}) {
		t.Fatal("restart repeated a committed status write")
	}
	t.Logf("client_error=unexpected_EOF persisted_rv=%s status_PUT=%v", savedRV, api.wire.responses(u.GetName()))
}

func (api *localAPI) testManager(t *testing.T) {
	u := resource("watched", testNamespace)
	must(t, api.spec.Create(t.Context(), u))
	record := issued(targetOf(u))
	var reads atomic.Int32
	var available atomic.Bool
	watched := make(chan Target, 1)
	store := projectionSource(func(_ context.Context, target Target) (Projection, bool, error) {
		if target.Name == "after-list" {
			select {
			case watched <- target:
			default:
			}
		}
		if target != record.Target {
			return Projection{}, false, nil
		}
		reads.Add(1)
		return record, available.Load(), nil
	})
	mgr, err := manager.New(api.statusConfig, manager.Options{Cache: cache.Options{DefaultNamespaces: map[string]cache.Config{testNamespace: {}}},
		Metrics: metrics.Options{BindAddress: "0"}, HealthProbeBindAddress: "0", PprofBindAddress: "0"})
	must(t, err)
	must(t, Register(mgr, store, fixtureCluster, testNamespace, fixtureGroup, 300*time.Millisecond))
	ctx, cancel := context.WithCancel(t.Context())
	done := make(chan error, 1)
	go func() { done <- mgr.Start(ctx) }()
	t.Cleanup(func() {
		cancel()
		select {
		case err := <-done:
			if err != nil {
				t.Error(err)
			}
		case <-time.After(15 * time.Second):
			t.Error("manager did not stop")
		}
	})
	eventually(t, func() bool { return reads.Load() >= 2 })
	if writes := api.wire.responses(u.GetName()); len(writes) != 0 {
		t.Fatalf("missing store projection caused a status write: %v", writes)
	}
	// The operation completes without a Kubernetes write or a new generation.
	available.Store(true)
	eventually(t, func() bool { return len(api.wire.responses(u.GetName())) == 1 })
	// A timer can requeue only a known key. This object is created after the
	// initial list, so observing its UID exercises the watch independently.
	newObject := resource("after-list", testNamespace)
	must(t, api.spec.Create(t.Context(), newObject))
	select {
	case seen := <-watched:
		if seen != targetOf(newObject) {
			t.Fatalf("watch delivered a different resource: %+v", seen)
		}
	case <-time.After(15 * time.Second):
		t.Fatal("watch did not deliver the new resource")
	}
	latest := readCR(t, api.spec, u.GetName())
	latest.SetLabels(map[string]string{"fixture": "refresh"})
	must(t, api.spec.Update(t.Context(), latest))
	before := reads.Load()
	eventually(t, func() bool { return reads.Load() > before })
	observed := readCR(t, api.admin, u.GetName())
	if observed.GetGeneration() != 1 || observed.GetResourceVersion() != latest.GetResourceVersion() || !slices.Equal(api.wire.responses(u.GetName()), []int{200}) {
		t.Fatal("controller watch rewrote status for an unchanged generation")
	}
	t.Logf("manager_reads=%d watch_new_uid=%s generation=%d after_metadata_rv=%s status_PUT=%v", reads.Load(), newObject.GetUID(), observed.GetGeneration(), observed.GetResourceVersion(), api.wire.responses(u.GetName()))
}
