package main

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"errors"
	"net/http"
	"net/netip"
	"reflect"
	"time"

	apps "k8s.io/api/apps/v1"
	core "k8s.io/api/core/v1"
	"k8s.io/apimachinery/pkg/api/meta"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/client-go/rest"
	"sigs.k8s.io/controller-runtime/pkg/client"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	app "pipeline-tool/internal/aprime/application/argoverify"
	"pipeline-tool/internal/aprime/bootstrap/secureprofile"
)

var (
	verification = schema.GroupVersionKind{Group: "verify.negnu.io", Version: "v1alpha1", Kind: "DeploymentVerification"}
	pending      = errors.New("NeGNU SHUE: rollout incomplete")
	unavailable  = errors.New("NeGNU SHUE: observation unavailable")
)

// observerProfile binds a logical cluster to a pinned numeric endpoint and a
// dedicated client identity. It never uses the developer's current context.
type observerProfile struct {
	Cluster, TrustFile, WitnessPrivateKey string
	AuditProfile, AuditTrace              string
	Address, CADigest, CredentialDigest   string
	TLS                                   securetls.Options
}

func observe(ctx context.Context, path string) ([]byte, error) {
	var p observerProfile
	var t trust
	if read(path, &p) != nil || read(p.TrustFile, &t) != nil || p.Cluster != t.Target.Cluster || !t.Target.Valid() {
		return nil, rejected
	}
	if p.AuditTrace == "" {
		var id [16]byte
		rand.Read(id[:])
		p.AuditTrace = hex.EncodeToString(id[:])
	}
	subject := t.Target.Cluster + "/" + t.Target.Namespace + "/" + t.Target.Deployment
	addr, err := netip.ParseAddrPort(p.Address)
	if err != nil || addr.Port() == 0 || addr.Addr().IsUnspecified() || addr.Addr().Zone() != "" {
		return nil, rejected
	}
	cfg, err := secureprofile.Client(p.TLS, p.CADigest, p.CredentialDigest, time.Now())
	if err != nil {
		if _, e := appendAudit(ctx, p.AuditProfile, "observer_error", subject, map[string]any{"trace": p.AuditTrace, "reason": "local_tls_profile"}); e != nil {
			return nil, e
		}
		return nil, rejected
	}
	transport := &http.Transport{TLSClientConfig: cfg, TLSHandshakeTimeout: 5 * time.Second, ResponseHeaderTimeout: 10 * time.Second}
	defer transport.CloseIdleConnections()
	httpClient := &http.Client{Transport: transport, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	if p.AuditProfile != "" {
		httpClient.Transport = auditTransport{transport, p.AuditProfile, subject, p.AuditTrace}
	}
	mapper := meta.NewDefaultRESTMapper([]schema.GroupVersion{apps.SchemeGroupVersion, core.SchemeGroupVersion, verification.GroupVersion()})
	for _, kind := range []schema.GroupVersionKind{apps.SchemeGroupVersion.WithKind("Deployment"), apps.SchemeGroupVersion.WithKind("ReplicaSet"), core.SchemeGroupVersion.WithKind("Pod"), verification} {
		mapper.Add(kind, meta.RESTScopeNamespace)
	}
	c, err := client.New(&rest.Config{Host: "https://" + addr.String(), UserAgent: "negnu-shue/v1"}, client.Options{HTTPClient: httpClient, Mapper: mapper})
	if err != nil {
		return nil, unavailable
	}
	return reconcileAudited(ctx, c, t, p.WitnessPrivateKey, p.AuditProfile, p.AuditTrace)
}

// reconcile reads the named request before collection. UpdateStatus carries
// that exact resourceVersion, so concurrent spec changes or replacement
// cannot accept an earlier observation. Only confirmed writes reach stdout.
func reconcile(ctx context.Context, c client.Client, t trust, keyPath string) ([]byte, error) {
	return reconcileAudited(ctx, c, t, keyPath, "", "")
}

// reconcileAudited records the contemplated status before publishing and records the API result afterward.
func reconcileAudited(ctx context.Context, c client.Client, t trust, keyPath, audit, trace string) ([]byte, error) {
	target := t.Target
	subject := target.Cluster + "/" + target.Namespace + "/" + target.Deployment
	cr := &unstructured.Unstructured{}
	cr.SetGroupVersionKind(verification)
	if c.Get(ctx, client.ObjectKey{Namespace: target.Namespace, Name: target.Deployment}, cr) != nil || cr.GetDeletionTimestamp() != nil || cr.GetGeneration() < 1 || cr.GetUID() == "" || cr.GetResourceVersion() == "" {
		if _, err := appendAudit(ctx, audit, "observer_error", subject, map[string]any{"trace": trace, "reason": "request unavailable", "target": target}); err != nil {
			return nil, err
		}
		return nil, unavailable
	}
	uid, generation := string(cr.GetUID()), cr.GetGeneration()
	wire, err := collect(ctx, c, t, keyPath, cr)
	status := map[string]any{"observedGeneration": generation, "requestUID": uid, "release": target.Release, "phase": "Degraded"}
	if err == nil {
		r, check := verify(ctx, t, wire, uid, generation, time.Now())
		if check != nil {
			return nil, rejected
		}
		status["validUntil"] = r.ValidUntil.Unix()
		status["phase"] = "Verified"
		status["envelope"] = string(wire)
	} else if errors.Is(err, pending) || errors.Is(err, unavailable) {
		status["phase"] = "Progressing"
	}
	payload := map[string]any{"trace": trace, "target": target, "status": status}
	if err != nil {
		payload["reason"] = err.Error()
	}
	seq, auditErr := appendAudit(ctx, audit, "observation", subject, payload)
	if auditErr != nil {
		return nil, auditErr
	}
	cr.Object["status"] = status
	expected := cr.DeepCopy().Object["status"]
	if c.Status().Update(ctx, cr) != nil || string(cr.GetUID()) != uid || cr.GetGeneration() != generation || cr.GetDeletionTimestamp() != nil ||
		(audit != "" && !reflect.DeepEqual(expected, cr.Object["status"])) {
		_, auditErr = appendAudit(ctx, audit, "status_failed", subject, map[string]any{"trace": trace, "observation": seq, "requestUID": uid, "generation": generation})
		if auditErr != nil {
			return nil, auditErr
		}
		return nil, unavailable
	}
	if _, auditErr = appendAudit(ctx, audit, "status_confirmed", subject, map[string]any{"trace": trace, "observation": seq, "requestUID": uid, "generation": generation, "phase": status["phase"]}); auditErr != nil {
		return nil, auditErr
	}
	if err != nil {
		return nil, err
	}
	value, _, _ := unstructured.NestedString(cr.Object, "status", "envelope")
	if value != string(wire) {
		return nil, unavailable
	}
	return wire, nil
}

func collect(ctx context.Context, c client.Reader, t trust, path string, cr *unstructured.Unstructured) ([]byte, error) {
	spec, err := json.Marshal(cr.Object["spec"])
	var target app.Target
	if err != nil || strictjson.Decode(spec, &target, 8192) != nil || target != t.Target {
		return nil, rejected
	}
	start := time.Now().UTC()
	a, err := authorize(ctx, t, start)
	if err != nil {
		return nil, rejected
	}
	k, err := key(path, true)
	if err != nil || !bytes.Equal(ed25519.PrivateKey(k).Public().(ed25519.PublicKey), a.witness) {
		return nil, rejected
	}
	report := app.Report{Target: target, RequestUID: string(cr.GetUID()), Generation: cr.GetGeneration(), ObservedAt: start, ValidUntil: start.Add(90 * time.Second)}
	if a.until.Before(report.ValidUntil) {
		report.ValidUntil = a.until
	}
	if err = inspect(ctx, c, &report); err != nil {
		return nil, err
	}
	if report.Check(target, report.RequestUID, report.Generation, time.Now()) != nil {
		return nil, rejected
	}
	wire, err := sign(ctx, reportType, evidence{a.digest, report}, k)
	if err != nil {
		return nil, rejected
	}
	return wire, nil
}

func matches(t app.Target, meta metav1.Object, spec core.PodSpec) bool {
	a := meta.GetAnnotations()
	if a["verify.negnu.io/release"] != t.Release || a["verify.negnu.io/revision"] != t.Revision {
		return false
	}
	for _, c := range spec.Containers {
		if c.Name == t.Container {
			return c.Image == t.Image
		}
	}
	return false
}

func ownedBy(child metav1.Object, kind string, parent metav1.Object) bool {
	owner := metav1.GetControllerOf(child)
	return owner != nil && owner.APIVersion == "apps/v1" && owner.Kind == kind && owner.Name == parent.GetName() && owner.UID == parent.GetUID() && owner.UID != ""
}

// inspect checks the rollout and controller UID chain. Each collection is
// bounded and must be complete. A second Deployment read fences rollout
// changes during the sample. Kubernetes offers no cross-kind atomic snapshot.
func inspect(ctx context.Context, c client.Reader, r *app.Report) error {
	t := r.Target
	key := client.ObjectKey{Namespace: t.Namespace, Name: t.Deployment}
	var d, end apps.Deployment
	if c.Get(ctx, key, &d) != nil {
		return unavailable
	}
	n := int32(t.Replicas)
	if d.DeletionTimestamp != nil || d.Spec.Paused || d.Generation < 1 || d.UID == "" || d.ResourceVersion == "" || d.Spec.Replicas == nil || *d.Spec.Replicas != n || !matches(t, &d.Spec.Template, d.Spec.Template.Spec) {
		return rejected
	}
	s := d.Status
	if s.ObservedGeneration != d.Generation || s.Replicas != n || s.UpdatedReplicas != n || s.ReadyReplicas != n || s.AvailableReplicas != n || s.UnavailableReplicas != 0 {
		return pending
	}
	r.DeploymentUID = string(d.UID)
	r.DeploymentGeneration = d.Generation
	var sets apps.ReplicaSetList
	var pods core.PodList
	if c.List(ctx, &sets, client.InNamespace(t.Namespace), client.Limit(501)) != nil || sets.Continue != "" || len(sets.Items) > 500 {
		return unavailable
	}
	var active *apps.ReplicaSet
	owned := map[string]bool{}
	for i := range sets.Items {
		rs := &sets.Items[i]
		if !ownedBy(rs, "Deployment", &d) {
			continue
		}
		owned[string(rs.UID)] = true
		if rs.Spec.Replicas != nil && *rs.Spec.Replicas == 0 && rs.Status.Replicas == 0 {
			continue
		}
		if active != nil || rs.DeletionTimestamp != nil || rs.UID == "" || rs.Spec.Replicas == nil || *rs.Spec.Replicas != n || rs.Status.ObservedGeneration != rs.Generation || rs.Status.ReadyReplicas != n || rs.Status.Replicas != n {
			return pending
		}
		if !matches(t, &rs.Spec.Template, rs.Spec.Template.Spec) {
			return rejected
		}
		active = rs
	}
	if active == nil {
		return pending
	}
	r.ReplicaSetUID = string(active.UID)
	if c.List(ctx, &pods, client.InNamespace(t.Namespace), client.Limit(501)) != nil || pods.Continue != "" || len(pods.Items) > 500 {
		return unavailable
	}
	for i := range pods.Items {
		pod := &pods.Items[i]
		ref := metav1.GetControllerOf(pod)
		if ref == nil || !owned[string(ref.UID)] {
			continue
		}
		if !ownedBy(pod, "ReplicaSet", active) || pod.DeletionTimestamp != nil || pod.Status.Phase != core.PodRunning {
			return pending
		}
		if !matches(t, pod, pod.Spec) {
			return rejected
		}
		ready := false
		for _, cond := range pod.Status.Conditions {
			if cond.Type == core.PodReady {
				ready = cond.Status == core.ConditionTrue
			}
		}
		if !ready {
			return pending
		}
		found := false
		for _, status := range pod.Status.ContainerStatuses {
			if status.Name != t.Container {
				continue
			}
			if found || !status.Ready || status.State.Running == nil || status.ContainerID == "" {
				return pending
			}
			found = true
			r.Pods = append(r.Pods, app.Pod{UID: string(pod.UID), ContainerID: status.ContainerID, ImageID: status.ImageID})
		}
		if !found {
			return pending
		}
	}
	if int64(len(r.Pods)) != t.Replicas {
		return pending
	}
	if c.Get(ctx, key, &end) != nil || end.UID != d.UID || end.ResourceVersion != d.ResourceVersion {
		return unavailable
	}
	return nil
}
