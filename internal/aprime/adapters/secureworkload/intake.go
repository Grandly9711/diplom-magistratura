package secureworkload

import (
	"context"
	"crypto/sha256"
	"errors"
	"fmt"
	"reflect"
	"regexp"
	"time"
	"unicode/utf8"

	"k8s.io/apimachinery/pkg/apis/meta/v1/unstructured"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/apimachinery/pkg/util/validation"
	"sigs.k8s.io/controller-runtime/pkg/builder"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/manager"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"

	"pipeline-tool/internal/aprime/application/executor"
	app "pipeline-tool/internal/aprime/application/releaseadmission"
)

var (
	// ErrIntake rejects missing enrollment or a different API object before submission.
	ErrIntake      = errors.New("SecureWorkload differs from enrolled release")
	sourceRevision = regexp.MustCompile(`^([0-9a-f]{40}|[0-9a-f]{64})$`)
)

// IntakeKind fixes the API served by this GitOps profile. The manager and
// manifest generator use the same mapping without requiring API discovery.
func IntakeKind() schema.GroupVersionKind {
	return schema.GroupVersionKind{Group: "aprime.example.test", Version: "v1alpha1", Kind: "SecureWorkload"}
}

// DesiredWorkload projects an independently provisioned release into Git.
// The command validates the Deployment codec separately. The template stays a
// string so its exact bytes survive a JSON round trip. This grants no admission.
func DesiredWorkload(c app.Context) (*unstructured.Unstructured, error) {
	e := c.Expected
	if !app.ConsistentContext(c) || !digest.MatchString(e.ClusterIdentity) || !digest.MatchString(e.ArtifactDigest) ||
		!sourceRevision.MatchString(e.SourceRevision) || e.AuthorizationLocator == "" || len(e.AuthorizationLocator) > 4096 ||
		len(e.ClientRequestID) > 1024 || len(validation.IsDNS1123Label(e.Namespace)) != 0 ||
		len(validation.IsDNS1123Subdomain(e.ResourceName)) != 0 || !utf8.Valid(c.Intent.Template) ||
		fmt.Sprintf("sha256:%x", sha256.Sum256(c.Intent.Template)) != e.SpecDigest {
		return nil, ErrIntake
	}
	switch e.CanonicalizationVersion {
	case executor.TemplateBytesV1:
		if e.TransportProfile != "direct_mtls" {
			return nil, ErrIntake
		}
	case executor.TemplateBytesV2:
		switch e.TransportProfile {
		case "direct_mtls", "tor_exit_tls", "i2p_destination_tls":
		default:
			return nil, ErrIntake
		}
	default:
		return nil, ErrIntake
	}
	spec := map[string]any{
		"revision": e.SourceRevision, "clientRequestID": e.ClientRequestID,
		"artifactDigest": e.ArtifactDigest, "authorizationLocator": e.AuthorizationLocator,
		"transportProfile": e.TransportProfile, "deletionPolicy": "Retain",
		"target": map[string]any{
			"kind": "KubernetesDeployment", "clusterIdentity": e.ClusterIdentity,
			"deploymentName": e.DeploymentName, "container": e.Container,
		},
		"templateProfile":    e.CanonicalizationVersion,
		"deploymentTemplate": string(c.Intent.Template),
	}
	obj := &unstructured.Unstructured{Object: map[string]any{"spec": spec}}
	obj.SetGroupVersionKind(IntakeKind())
	obj.SetNamespace(e.Namespace)
	obj.SetName(e.ResourceName)
	return obj, nil
}

// SubmitWorkload forwards a fresh API identity to the enrolled admission
// service. Only its store can decide first acceptance versus a current replay.
type SubmitWorkload func(context.Context, app.WorkloadOrigin) error

// intakeController holds one public projection and the submit capability.
// It never obtains a Kubernetes writer or credentials for dispatch.
type intakeController struct {
	reader   client.Reader
	desired  *unstructured.Unstructured
	expected app.WorkloadOrigin
	submit   SubmitWorkload
}

func newIntake(reader client.Reader, c app.Context, submit SubmitWorkload) (*intakeController, error) {
	desired, err := DesiredWorkload(c)
	if err != nil || reader == nil || submit == nil {
		return nil, ErrIntake
	}
	e := c.Expected
	return &intakeController{reader: reader, desired: desired, submit: submit, expected: app.WorkloadOrigin{
		ClusterIdentity: e.ClusterIdentity, Namespace: e.Namespace, Name: e.ResourceName,
		ClientRequestID: e.ClientRequestID, SpecDigest: e.SpecDigest,
	}}, nil
}

// RegisterIntake attaches a read-only watch to a manager scoped to the
// enrolled name. Enrollment errors stop startup before the manager runs.
func RegisterIntake(mgr manager.Manager, c app.Context, submit SubmitWorkload) error {
	if mgr == nil {
		return ErrIntake
	}
	r, err := newIntake(mgr.GetAPIReader(), c, submit)
	if err != nil {
		return err
	}
	obj := &unstructured.Unstructured{}
	obj.SetGroupVersionKind(IntakeKind())
	return builder.ControllerManagedBy(mgr).Named("aprime-secureworkload-intake").For(obj).Complete(r)
}

// Reconcile treats the event as a hint. Each retry rereads the named CR and
// compares all desired fields, ignoring status and tracking annotations.
// A different UID or generation is always presented to the store as observed.
func (r *intakeController) Reconcile(ctx context.Context, req reconcile.Request) (reconcile.Result, error) {
	var done reconcile.Result
	if req.NamespacedName != client.ObjectKeyFromObject(r.desired) {
		return done, nil
	}
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	var obj unstructured.Unstructured
	obj.SetGroupVersionKind(IntakeKind())
	if err := r.reader.Get(ctx, req.NamespacedName, &obj); err != nil {
		return done, client.IgnoreNotFound(err)
	}
	if obj.GetDeletionTimestamp() != nil {
		return done, nil
	}
	origin := r.expected
	live, err := targetFromAPI(&obj, IntakeKind(), origin.ClusterIdentity, origin.Namespace, origin.Name)
	if err != nil || !reflect.DeepEqual(obj.Object["spec"], r.desired.Object["spec"]) {
		return done, ErrIntake
	}
	origin.UID, origin.Generation = live.UID, live.Generation
	if err := ctx.Err(); err != nil {
		return done, err
	}
	return done, r.submit(ctx, origin)
}
