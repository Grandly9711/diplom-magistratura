//go:build envtest

package secureworkload

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/application/executor"

	rbac "k8s.io/api/rbac/v1"
	"k8s.io/client-go/rest"
)

// TestRetainExistingDeploymentEnvtest follows a pre-existing zero-replica
// Deployment while the native publisher sees the original CR, its deletion
// and a replacement. The fixture releases the finalizer on its private API.
func TestRetainExistingDeploymentEnvtest(t *testing.T) {
	testPublicationReplay(t, os.Getenv("APRIME_EXISTING_DEPLOYMENT_DIR"), existingDeploymentProbe)
}

func existingDeploymentProbe(t *testing.T, api *localAPI, capture string) retainTargetProbe {
	t.Helper()
	const lab = "../../../../conformance/gitopshealth"
	const collection = "/apis/apps/v1/namespaces/" + testNamespace + "/deployments"
	template, err := os.ReadFile(filepath.Join(lab, "testdata/retain-existing-deployment.json"))
	must(t, err)
	must(t, executorcodec.ValidateCreate(executor.Wire{
		Namespace: testNamespace, Name: retainDeploymentName, Container: "app",
		OwnerAnnotation: "example.invalid/owner", OwnerRef: "retain-fixture", Body: template,
		ArtifactDigest: "sha256:aaaf606c8f1c8e7a42f207066aee82de6d68b20e7a2d70b0dba3cd7cb547c323",
	}))
	setup := api.user(t, "retain-fixture-setup", []rbac.PolicyRule{{
		APIGroups: []string{"apps"}, Resources: []string{"deployments"}, Verbs: []string{"create"},
	}})
	writer, err := rest.HTTPClientFor(setup)
	must(t, err)
	captureDeploymentResponse(t, capture, "setup", writer, http.MethodPost, setup.Host, collection, template, http.StatusCreated)
	writer.CloseIdleConnections()
	writeFixtureJSON(t, filepath.Join(capture, "setup-cr-absent.json"), readMissingResource(t, api, "release"))

	_, cfg := retainDeploymentReader(t, api)
	reader, err := rest.HTTPClientFor(cfg)
	must(t, err)
	t.Cleanup(reader.CloseIdleConnections)
	read := func(phase string) {
		t.Helper()
		captureDeploymentResponse(t, capture, phase, reader, http.MethodGet,
			cfg.Host, collection+"/"+retainDeploymentName, nil, http.StatusOK)
	}
	verify := func() {
		t.Helper()
		complete, err := os.ReadFile(api.auditFile)
		must(t, err)
		_, deployments := localAuditStreams(t, complete)
		writeFixture(t, filepath.Join(capture, "deployments.audit.jsonl"), deployments)
		cmd := exec.CommandContext(t.Context(), "python3", "-I", "-B", filepath.Join(lab, "check-retained-deployment.py"), capture)
		summary, err := cmd.CombinedOutput()
		if err != nil {
			t.Fatalf("retained Deployment: %v: %s", err, summary)
		}
		writeFixture(t, filepath.Join(capture, "retained-deployment.json"), summary)
		t.Logf("retained Deployment: %s", summary)
	}
	return retainTargetProbe{read: read, readAfterRemoval: read, verify: verify}
}

// Keep the full public object and the API's Audit-ID from the response, so a
// later verifier can bind each client read to one independently logged request.
func captureDeploymentResponse(t *testing.T, capture, phase string, c *http.Client, method, host, path string, body []byte, code int) {
	t.Helper()
	address, err := url.JoinPath(host, path)
	must(t, err)
	req, err := http.NewRequestWithContext(t.Context(), method, address, bytes.NewReader(body))
	must(t, err)
	req.Header.Set("Accept", "application/json")
	if method == http.MethodPost {
		req.Header.Set("Content-Type", "application/json")
	}
	start := time.Now().UTC()
	resp, err := c.Do(req)
	must(t, err)
	defer resp.Body.Close()
	data, err := io.ReadAll(resp.Body)
	must(t, err)
	end := time.Now().UTC()
	if resp.StatusCode != code || resp.Header.Get("Audit-ID") == "" {
		t.Fatalf("%s %s: expected HTTP %d and Audit-ID, got %d: %s", method, req.URL.Path, code, resp.StatusCode, data)
	}
	writeFixtureJSON(t, filepath.Join(capture, "deployment-"+phase+".json"), map[string]any{
		"audit_id": resp.Header.Get("Audit-ID"), "http_code": resp.StatusCode, "started_at": start,
		"completed_at": end, "object": json.RawMessage(data),
	})
}
