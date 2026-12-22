//go:build envtest

package secureworkload

import (
	"bytes"
	"encoding/json"
	"encoding/pem"
	"errors"
	"os"
	"path/filepath"
	"slices"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"

	apps "k8s.io/api/apps/v1"
	rbac "k8s.io/api/rbac/v1"
	apierrors "k8s.io/apimachinery/pkg/api/errors"
	"k8s.io/client-go/rest"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
)

// localAuditEvent is the subset of a Kubernetes audit entry used by the target fixture.
// It links API verb, object identity, authenticated caller and response status to a
// recorded request.
type localAuditEvent struct {
	AuditID, Verb, RequestURI, Stage string
	User                             struct{ Username string }
	ObjectRef                        struct{ APIGroup, Namespace, Resource string }
	ResponseStatus                   struct{ Code int }
}

// Keep the original complete log lines for each rule. A publisher acting on a
// Deployment would appear in both streams. An unexpected identity/path fails.
func localAuditStreams(t *testing.T, complete []byte) ([]byte, []byte) {
	t.Helper()
	var writers, deployments bytes.Buffer
	for line := range bytes.Lines(complete) {
		var event localAuditEvent
		must(t, json.Unmarshal(line, &event))
		writer := event.User.Username == "aprime-publish-one" || event.User.Username == "aprime-publish-read"
		target := event.ObjectRef.APIGroup == "apps" && event.ObjectRef.Namespace == testNamespace && event.ObjectRef.Resource == "deployments"
		if !writer && !target {
			t.Fatalf("unexpected Kubernetes audit event: %s", line)
		}
		if writer {
			writers.Write(line)
		}
		if target {
			deployments.Write(line)
		}
	}
	return writers.Bytes(), deployments.Bytes()
}

// Check all authenticated identities and verbs for Deployments in the test
// namespace. The refused other-name GET is a control for scope and audit capture.
func checkDeploymentAudit(t *testing.T, api *localAPI, capture string) {
	t.Helper()
	raw, err := os.ReadFile(api.auditFile)
	must(t, err)
	_, targets := localAuditStreams(t, raw)
	writeFixture(t, filepath.Join(capture, "deployments.audit.jsonl"), targets)
	ids := map[string]bool{}
	var codes []int
	for line := range bytes.Lines(targets) {
		var event localAuditEvent
		must(t, json.Unmarshal(line, &event))
		name := "application"
		if len(codes) == 0 {
			name = "other"
		}
		if event.User.Username != "retain-target-reader" || event.Verb != "get" || event.Stage != "ResponseComplete" ||
			event.RequestURI != "/apis/apps/v1/namespaces/"+testNamespace+"/deployments/"+name ||
			event.AuditID == "" || ids[event.AuditID] {
			t.Fatalf("unexpected Deployment request: %s", line)
		}
		ids[event.AuditID] = true
		codes = append(codes, event.ResponseStatus.Code)
	}
	if !slices.Equal(codes, []int{403, 404, 404, 404}) {
		t.Fatalf("Deployment audit HTTP codes: %v", codes)
	}
}

const retainDeploymentName, retainReaderName = "application", "retain-target-reader"

// Deployment reads use a name-scoped certificate. A second name must give 403
// even if the target is missing. Both retention experiments use the same grant.
func retainDeploymentReader(t *testing.T, api *localAPI) (client.Client, *rest.Config) {
	t.Helper()
	cfg := api.user(t, retainReaderName, []rbac.PolicyRule{{APIGroups: []string{"apps"}, Resources: []string{"deployments"},
		ResourceNames: []string{retainDeploymentName}, Verbs: []string{"get"}}})
	reader, err := client.New(cfg, client.Options{})
	must(t, err)
	requireForbidden(t, "reader GET other Deployment", reader.Get(t.Context(), client.ObjectKey{Namespace: testNamespace, Name: "other"}, &apps.Deployment{}))
	return reader, cfg
}

// newDispatchTargetProbe enrolls the missing Deployment for the SQL experiment.
// Only the public pin of the separate dispatch identity leaves the API stand.
func newDispatchTargetProbe(t *testing.T, api *localAPI, capture string) retainTargetProbe {
	t.Helper()
	const name = retainDeploymentName
	reader, cfg := retainDeploymentReader(t, api)
	identity, err := api.environment.AddUser(envtest.User{Name: "retain-dispatch-fixture"}, nil)
	must(t, err)
	leaf, _ := pem.Decode(identity.Config().CertData)
	if leaf == nil {
		t.Fatal("missing fixture dispatch certificate")
	}
	writeFixtureJSON(t, filepath.Join(capture, "dispatch-target.json"), map[string]string{
		"namespace": testNamespace, "name": name, "endpoint_digest": outcomecrypto.Digest([]byte(cfg.Host)),
		"server_spki": api.serverSPKI(t), "credential_digest": outcomecrypto.Digest(leaf.Bytes),
	})
	read := func(phase string) {
		t.Helper()
		at := time.Now().UTC()
		err := reader.Get(t.Context(), client.ObjectKey{Namespace: testNamespace, Name: name}, &apps.Deployment{})
		var status *apierrors.StatusError
		if !apierrors.IsNotFound(err) || !errors.As(err, &status) || status.ErrStatus.Details == nil ||
			status.ErrStatus.Details.Name != name || status.ErrStatus.Details.Group != "apps" || status.ErrStatus.Details.Kind != "deployments" {
			t.Fatalf("%s: unexpected Deployment GET: %v", phase, err)
		}
		writeFixtureJSON(t, filepath.Join(capture, "deployment-"+phase+".json"), map[string]any{
			"principal": retainReaderName, "verb": "GET", "namespace": testNamespace, "name": name,
			"started_at": at, "completed_at": time.Now().UTC(), "status": status.ErrStatus,
		})
	}
	return retainTargetProbe{read: read, verify: func() { checkDeploymentAudit(t, api, capture) }}
}
