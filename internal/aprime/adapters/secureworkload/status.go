// Package secureworkload publishes the current store projection to the status
// subresource of an enrolled SecureWorkload. Its reconciler has no submission,
// signing or Deployment capability. The status is for display by Argo CD.
package secureworkload

import (
	"context"
	"errors"
	"reflect"
	"regexp"
	"time"

	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/apimachinery/pkg/util/validation"
	"sigs.k8s.io/controller-runtime/pkg/builder"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/manager"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

var digest = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)

// ErrProjection refuses incomplete or differently bound store data before any status write.
var ErrProjection = errors.New("SecureWorkload status projection rejected")

// Target binds a retained operation to the exact CR incarnation and generation.
// The cluster identity comes from enrollment of the API reader and writer.
type Target = verify.PublicationTarget

// Projection carries one display record for the enrolled generation. Only a
// verified Pod outcome can supply Verified. Editing its fields voids the proof.
type Projection struct {
	Target                            Target
	Phase, Reason, Message            string
	TransitionTime                    time.Time
	OperationID, EffectID, AttemptID  string
	AttestationDigest, AttestationRef string
	BoundTargetUID                    string
	verified                          *podPublication
}

// Source reads a current projection by its independently retained binding. An
// absent record or read error gives the publisher no authority to change status.
type Source interface {
	Current(context.Context, Target) (Projection, bool, error)
}

// Publisher reconciles object notifications against fresh API and store reads.
// It rebuilds status on every invocation and skips an identical publication.
type Publisher struct {
	reader             client.Reader
	status             client.SubResourceWriter
	source             Source
	cluster, namespace string
	gvk                schema.GroupVersionKind
	refresh            time.Duration
}

// NewPublisher binds an uncached reader and its /status writer to one enrolled
// cluster, namespace and API group. The refresh interval bounds the time until
// a new store read is scheduled when no Kubernetes event accompanies an outcome.
func NewPublisher(reader client.Reader, status client.SubResourceWriter, source Source, cluster, namespace, group string, refresh time.Duration) (*Publisher, error) {
	if reader == nil || status == nil || source == nil || refresh <= 0 || !digest.MatchString(cluster) ||
		len(validation.IsDNS1123Label(namespace)) != 0 || len(validation.IsDNS1123Subdomain(group)) != 0 {
		return nil, ErrProjection
	}
	return &Publisher{reader: reader, status: status, source: source, cluster: cluster, namespace: namespace, refresh: refresh,
		gvk: schema.GroupVersionKind{Group: group, Version: "v1alpha1", Kind: "SecureWorkload"}}, nil
}

// Register watches the enrolled CR type with a controller-runtime manager.
// The composition root scopes the manager cache and RBAC to the namespace.
// The decision and optimistic write use the API reader and credentials of that manager.
func Register(mgr manager.Manager, source Source, cluster, namespace, group string, refresh time.Duration) error {
	if mgr == nil {
		return ErrProjection
	}
	p, err := NewPublisher(mgr.GetAPIReader(), mgr.GetClient().Status(), source, cluster, namespace, group, refresh)
	if err != nil {
		return err
	}
	object := &unstructured.Unstructured{}
	object.SetGroupVersionKind(p.gvk)
	return builder.ControllerManagedBy(mgr).Named("aprime-secureworkload-status").For(object).Complete(p)
}

// Reconcile publishes one current projection through the controller-runtime
// work queue. On a conflict or an uncertain response the next invocation reads
// the resource again. It never resends an earlier resourceVersion.
func (p *Publisher) Reconcile(ctx context.Context, req reconcile.Request) (reconcile.Result, error) {
	if req.Namespace != p.namespace || req.Name == "" {
		return reconcile.Result{}, nil
	}
	var obj unstructured.Unstructured
	obj.SetGroupVersionKind(p.gvk)
	if err := p.reader.Get(ctx, req.NamespacedName, &obj); err != nil {
		return reconcile.Result{}, client.IgnoreNotFound(err)
	}
	if obj.GetDeletionTimestamp() != nil {
		return reconcile.Result{}, nil
	}
	target, err := targetFromAPI(&obj, p.gvk, p.cluster, req.Namespace, req.Name)
	if err != nil {
		return reconcile.Result{}, err
	}
	projection, found, err := p.source.Current(ctx, target)
	if err != nil {
		return reconcile.Result{}, err
	}
	nextRead := reconcile.Result{RequeueAfter: p.refresh}
	if !found {
		return nextRead, nil
	}
	update, err := projection.statusUpdate(&obj, target)
	if err != nil {
		return reconcile.Result{}, err
	}
	if update != nil {
		if err := p.status.Update(ctx, update, client.FieldOwner("aprime-status")); err != nil {
			return reconcile.Result{}, client.IgnoreNotFound(err)
		}
	}
	return nextRead, nil
}

func targetFromAPI(obj *unstructured.Unstructured, gvk schema.GroupVersionKind, cluster, namespace, name string) (Target, error) {
	target := Target{ClusterIdentity: cluster, Namespace: namespace, Name: name, UID: string(obj.GetUID()), Generation: obj.GetGeneration()}
	if obj.GroupVersionKind() != gvk || obj.GetNamespace() != namespace || obj.GetName() != name ||
		target.UID == "" || target.Generation < 1 || obj.GetResourceVersion() == "" {
		return Target{}, ErrProjection
	}
	return target, nil
}

func (p Projection) statusUpdate(obj *unstructured.Unstructured, target Target) (*unstructured.Unstructured, error) {
	desired, err := p.statusFor(target)
	if err != nil || reflect.DeepEqual(obj.Object["status"], desired) {
		return nil, err
	}
	// Send only the identity, the version just read and the new status. The API
	// server checks resourceVersion atomically even if spec changed mid-read.
	update := &unstructured.Unstructured{Object: map[string]any{"status": desired}}
	update.SetGroupVersionKind(obj.GroupVersionKind())
	update.SetNamespace(target.Namespace)
	update.SetName(target.Name)
	update.SetUID(obj.GetUID())
	update.SetResourceVersion(obj.GetResourceVersion())
	return update, nil
}

func (p Projection) statusFor(target Target) (map[string]any, error) {
	if p.Target != target || p.TransitionTime.IsZero() || p.Reason == "" {
		return nil, ErrProjection
	}
	if p.verified != nil && p != p.verified.projection() {
		return nil, ErrProjection
	}
	condition := map[string]any{"type": p.Phase, "status": "True", "reason": p.Reason, "message": p.Message,
		"observedGeneration": target.Generation, "lastTransitionTime": p.TransitionTime.UTC().Format(time.RFC3339Nano)}
	status := map[string]any{"observedGeneration": target.Generation, "conditions": []any{condition}}
	switch p.Phase {
	case "Verified":
		if p.verified == nil {
			return nil, ErrProjection
		}
	case "Accepted", "Progressing", "AttentionRequired", "Rejected":
	default:
		return nil, ErrProjection
	}
	if p.AttestationDigest != "" || p.AttestationRef != "" {
		if !digest.MatchString(p.AttestationDigest) {
			return nil, ErrProjection
		}
		attestation := map[string]any{"digest": p.AttestationDigest}
		if p.AttestationRef != "" {
			attestation["ref"] = p.AttestationRef
		}
		status["attestation"] = attestation
	}
	for key, value := range map[string]string{"operationID": p.OperationID, "effectID": p.EffectID, "attemptID": p.AttemptID} {
		if value != "" {
			status[key] = value
		}
	}
	if p.BoundTargetUID != "" {
		status["boundTarget"] = map[string]any{"uid": p.BoundTargetUID}
	}
	return status, nil
}
