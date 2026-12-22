//go:build envtest

package secureworkload

import (
	"encoding/pem"
	"errors"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"

	rbac "k8s.io/api/rbac/v1"
	"k8s.io/client-go/rest"
	"sigs.k8s.io/controller-runtime/pkg/client"
)

// TestInFlightDispatchEnvtest owns one private API and two successive CRs.
// The PostgreSQL driver releases each barrier after recording a real executor
// observation. Only the named target reader and executor use the Deployment API.
func TestInFlightDispatchEnvtest(t *testing.T) {
	dir := os.Getenv("APRIME_INFLIGHT_DIR")
	if dir == "" {
		t.Skip("requires the coordinated PostgreSQL stand")
	}
	api := startAPI(t)
	_, readerConfig := retainDeploymentReader(t, api)
	reader, err := rest.HTTPClientFor(readerConfig)
	must(t, err)
	defer reader.CloseIdleConnections()
	observer := api.user(t, "inflight-cr-reader", []rbac.PolicyRule{{
		APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads"}, ResourceNames: []string{"release"}, Verbs: []string{"get"},
	}})
	crReader, err := client.New(observer, client.Options{})
	must(t, err)
	writer := api.user(t, "inflight-executor", []rbac.PolicyRule{{
		APIGroups: []string{"apps"}, Resources: []string{"deployments"}, Verbs: []string{"create"},
	}})
	address, err := url.Parse(writer.Host)
	must(t, err)
	leaf, _ := pem.Decode(writer.CertData)
	if leaf == nil || address.Scheme != "https" || address.Hostname() != "127.0.0.1" || (address.Path != "" && address.Path != "/") {
		t.Fatal("expected a local endpoint and an issued executor certificate")
	}
	// These three files live in the container's tmpfs, outside the public capture.
	private := filepath.Join(dir, "identity")
	must(t, os.Mkdir(private, 0700))
	for name, data := range map[string][]byte{"ca.pem": writer.CAData, "executor.pem": writer.CertData, "executor.key": writer.KeyData} {
		writeFixture(t, filepath.Join(private, name), data)
	}
	// The v1 executor enrolls the HTTPS origin without a trailing slash.
	endpoint := "https://" + address.Host
	writeFixtureJSON(t, filepath.Join(dir, "target.json"), map[string]string{
		"name": retainDeploymentName, "namespace": testNamespace, "endpoint": endpoint,
		"endpoint_digest": outcomecrypto.Digest([]byte(endpoint)), "server_spki": api.serverSPKI(t),
		"credential_digest": outcomecrypto.Digest(leaf.Bytes),
	})
	template, err := os.ReadFile("/fixtures/dispatch-create.json")
	must(t, err)
	const target = "/apis/apps/v1/namespaces/" + testNamespace + "/deployments/" + retainDeploymentName
	for _, mode := range []string{"cancel", "deliver"} {
		capture := filepath.Join(dir, mode)
		must(t, os.Mkdir(capture, 0700))
		live := resource("release", testNamespace)
		live.Object["spec"] = map[string]any{"revision": strings.Repeat("a", 40), "clientRequestID": "inflight-" + mode, "deploymentTemplate": string(template)}
		live.SetFinalizers([]string{retainFixtureFinalizer})
		must(t, api.spec.Create(t.Context(), live))
		active := readCR(t, crReader, live.GetName())
		writeFixtureJSON(t, filepath.Join(capture, "active.json"), active)
		captureDeploymentResponse(t, capture, "active", reader, http.MethodGet, writer.Host, target, nil, http.StatusNotFound)
		writeFixture(t, filepath.Join(capture, "ready"), nil)
		if mode == "cancel" {
			awaitDispatchSignal(t, filepath.Join(capture, "delete"))
			uid, version := active.GetUID(), active.GetResourceVersion()
			must(t, api.admin.Delete(t.Context(), active, client.Preconditions{UID: &uid, ResourceVersion: &version}))
			terminating := readCR(t, crReader, "release")
			if terminating.GetUID() != uid || terminating.GetDeletionTimestamp() == nil {
				t.Fatal("missing deletion of original CR")
			}
			writeFixtureJSON(t, filepath.Join(capture, "deleting.json"), terminating)
			writeFixture(t, filepath.Join(capture, "deleted"), nil)
			awaitDispatchSignal(t, filepath.Join(capture, "done"))
			captureDeploymentResponse(t, capture, "final", reader, http.MethodGet, writer.Host, target, nil, http.StatusNotFound)
			releaseFixtureFinalizer(t, api, terminating)
			writeFixtureJSON(t, filepath.Join(capture, "cr-absent.json"), readMissingResource(t, api, "release"))
		} else {
			awaitDispatchSignal(t, filepath.Join(capture, "done"))
			captureDeploymentResponse(t, capture, "final", reader, http.MethodGet, writer.Host, target, nil, http.StatusOK)
		}
	}
	raw, err := os.ReadFile(api.auditFile)
	must(t, err)
	_, requests := localAuditStreams(t, raw)
	writeFixture(t, filepath.Join(dir, "deployments.audit.jsonl"), requests)
}

func awaitDispatchSignal(t *testing.T, path string) {
	t.Helper()
	deadline := time.Now().Add(90 * time.Second)
	for time.Now().Before(deadline) {
		if _, err := os.Stat(path); err == nil {
			return
		} else if !errors.Is(err, os.ErrNotExist) {
			t.Fatal(err)
		}
		time.Sleep(15 * time.Millisecond)
	}
	t.Fatalf("timeout waiting for %s", filepath.Base(path))
}
