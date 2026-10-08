//go:build b08

package b08ext_test

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"reflect"
	"strconv"
	"strings"
	"testing"
	"time"
)

const fieldManager = "a-prime-executor"

// response is one decoded API answer. Goroutines return it instead of calling
// t.Fatal, so concurrent sends never stop the test from a non-test goroutine.
type response struct {
	code    int
	object  map[string]any
	warning []string
	raw     []byte
}

// probeAPI sends bounded single requests through the operator's loopback
// proxy. It holds no credentials and never retries a request.
type probeAPI struct {
	endpoint string
	client   *http.Client
}

// newAPI enforces the same opt-ins as conformance/kubernetes: an explicit HTTP
// loopback endpoint and APRIME_B08_DISPOSABLE=true. Without an endpoint the
// probe is skipped and is not evidence.
func newAPI(t *testing.T) *probeAPI {
	t.Helper()
	endpoint := os.Getenv("APRIME_B08_ENDPOINT")
	if endpoint == "" {
		t.Skip("B08 NOT RUN: set APRIME_B08_ENDPOINT for a disposable API server")
	}
	if os.Getenv("APRIME_B08_DISPOSABLE") != "true" {
		t.Fatal("B08 requires APRIME_B08_DISPOSABLE=true")
	}
	u, err := url.Parse(endpoint)
	if err != nil {
		t.Fatal("invalid B08 endpoint")
	}
	ip := net.ParseIP(u.Hostname())
	port, portErr := strconv.Atoi(u.Port())
	if u.Scheme != "http" || ip == nil || !ip.IsLoopback() || portErr != nil || port < 1 || port > 65535 ||
		u.User != nil || (u.Path != "" && u.Path != "/") || u.RawQuery != "" || u.Fragment != "" {
		t.Fatal("B08 requires an explicit HTTP loopback IP:port without credentials or URL parameters")
	}
	api := &probeAPI{
		endpoint: strings.TrimRight(endpoint, "/"),
		client: &http.Client{
			Timeout: 10 * time.Second,
			Transport: &http.Transport{
				Proxy: nil, DisableKeepAlives: true,
				DialContext: (&net.Dialer{Timeout: 2 * time.Second}).DialContext,
			},
			CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
		},
	}
	version := api.must(t, http.MethodGet, "/version", "", nil, http.StatusOK)
	t.Logf("API gitVersion=%v", version.object["gitVersion"])
	return api
}

// send performs one request and is safe for concurrent use.
func (api *probeAPI) send(method, path, contentType string, body any) (response, error) {
	var data []byte
	if body != nil {
		var err error
		if data, err = json.Marshal(body); err != nil {
			return response{}, err
		}
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, method, api.endpoint+path, bytes.NewReader(data))
	if err != nil {
		return response{}, err
	}
	if contentType != "" {
		req.Header.Set("Content-Type", contentType)
	}
	resp, err := api.client.Do(req)
	if err != nil {
		return response{}, fmt.Errorf("%s %s: %w", method, path, err)
	}
	defer resp.Body.Close()
	raw, err := io.ReadAll(io.LimitReader(resp.Body, (4<<20)+1))
	if err != nil || len(raw) > 4<<20 {
		return response{}, fmt.Errorf("%s %s: unreadable or oversized body (HTTP %d)", method, path, resp.StatusCode)
	}
	out := response{code: resp.StatusCode, warning: resp.Header.Values("Warning"), raw: raw}
	decoder := json.NewDecoder(bytes.NewReader(raw))
	decoder.UseNumber()
	if err := decoder.Decode(&out.object); err != nil {
		// The code and raw body stay available to a caller that classifies an
		// untyped answer (for example a proxy's 500 after a stream reset).
		return out, fmt.Errorf("%s %s: non-JSON HTTP %d: %q", method, path, resp.StatusCode, raw[:min(len(raw), 200)])
	}
	return out, nil
}

// call logs every non-2xx body verbatim so a rejection reason stays auditable.
func (api *probeAPI) call(t *testing.T, method, path, contentType string, body any) response {
	t.Helper()
	r, err := api.send(method, path, contentType, body)
	if err != nil {
		t.Fatal(err)
	}
	if r.code < 200 || r.code >= 300 {
		t.Logf("API %s %s HTTP %d raw body=%s", method, path, r.code, r.raw)
	}
	return r
}

func (api *probeAPI) must(t *testing.T, method, path, contentType string, body any, want int) response {
	t.Helper()
	r := api.call(t, method, path, contentType, body)
	if r.code != want {
		t.Fatalf("%s %s: HTTP %d, want %d", method, path, r.code, want)
	}
	return r
}

// namespace creates a fresh fixture namespace with optional labels and deletes
// it with a UID precondition. Without controllers it may remain Terminating;
// destroying the disposable control plane ends its lifecycle.
func (api *probeAPI) namespace(t *testing.T, labels map[string]any) string {
	t.Helper()
	var nonce [6]byte
	if _, err := rand.Read(nonce[:]); err != nil {
		t.Fatal(err)
	}
	name := "aprime-b08x-" + hex.EncodeToString(nonce[:])
	meta := map[string]any{"name": name}
	if labels != nil {
		meta["labels"] = labels
	}
	ns := api.must(t, http.MethodPost, "/api/v1/namespaces", "application/json",
		map[string]any{"apiVersion": "v1", "kind": "Namespace", "metadata": meta}, http.StatusCreated)
	uid := str(t, metadata(t, ns.object), "uid")
	t.Logf("fixture namespace=%s UID=%s", name, uid)
	t.Cleanup(func() {
		r, err := api.send(http.MethodDelete, "/api/v1/namespaces/"+name, "application/json", deleteOptions(uid))
		if err != nil || (r.code != http.StatusOK && r.code != http.StatusAccepted && r.code != http.StatusNotFound) {
			t.Errorf("fixture namespace cleanup failed: %v HTTP %d", err, r.code)
		}
	})
	return name
}

func deleteOptions(uid string) map[string]any {
	return map[string]any{"apiVersion": "v1", "kind": "DeleteOptions", "preconditions": map[string]any{"uid": uid}, "propagationPolicy": "Background"}
}

func deploymentPath(namespace, name string) string {
	return "/apis/apps/v1/namespaces/" + namespace + "/deployments/" + name
}

func image(letter string) string {
	return "example.invalid/b08@sha256:" + strings.Repeat(letter, 64)
}

// template is the intended full Deployment of contract §1 (K1): one target
// container "app", a pinned sidecar and an env sentinel to detect scope loss.
func template(namespace, name, appImage string) map[string]any {
	return map[string]any{
		"apiVersion": "apps/v1", "kind": "Deployment",
		"metadata": map[string]any{"namespace": namespace, "name": name, "labels": map[string]any{"b08": name}},
		"spec": map[string]any{
			"replicas": 1, "selector": map[string]any{"matchLabels": map[string]any{"b08": name}},
			"template": map[string]any{
				"metadata": map[string]any{"labels": map[string]any{"b08": name}},
				"spec": map[string]any{"containers": []any{
					map[string]any{"name": "app", "image": appImage, "env": []any{map[string]any{"name": "SCOPE_SENTINEL", "value": "keep"}}},
					map[string]any{"name": "sidecar", "image": image("d")},
				}},
			},
		},
	}
}

// createK13 performs contract §1 steps 1–2: POST Create, then the conditional
// managedFields migration Update→Apply without f:spec/f:replicas. It returns the
// migrated object and the exact migration bytes, frozen before the first send,
// so a test can replay that same physical request later.
func (api *probeAPI) createK13(t *testing.T, body map[string]any) (map[string]any, json.RawMessage) {
	t.Helper()
	m := metadata(t, body)
	namespace, name := str(t, m, "namespace"), str(t, m, "name")
	created := api.must(t, http.MethodPost, "/apis/apps/v1/namespaces/"+namespace+"/deployments?fieldManager="+fieldManager,
		"application/json", body, http.StatusCreated).object
	cm := metadata(t, created)
	fields, ok := cm["managedFields"].([]any)
	if !ok || len(fields) != 1 {
		t.Fatalf("created object must have exactly one managedFields entry, got %v", cm["managedFields"])
	}
	entry, _ := fields[0].(map[string]any)
	if entry["manager"] != fieldManager || entry["operation"] != "Update" || entry["apiVersion"] != "apps/v1" || entry["fieldsType"] != "FieldsV1" || entry["subresource"] != nil {
		t.Fatalf("unexpected managedFields entry after POST: %v", entry)
	}
	patch := []map[string]any{
		{"op": "test", "path": "/metadata/uid", "value": cm["uid"]},
		{"op": "test", "path": "/metadata/resourceVersion", "value": cm["resourceVersion"]},
		{"op": "test", "path": "/metadata/managedFields/0", "value": entry},
		{"op": "replace", "path": "/metadata/managedFields/0/operation", "value": "Apply"},
	}
	// Contract ред. 5.1 (V5-01): remove replicas ownership only if it is still ours.
	if spec, ok := objectField(t, entry, "fieldsV1")["f:spec"].(map[string]any); ok {
		if _, owned := spec["f:replicas"]; owned {
			patch = append(patch, map[string]any{"op": "remove", "path": "/metadata/managedFields/0/fieldsV1/f:spec/f:replicas"})
		}
	}
	frozen, err := json.Marshal(patch)
	if err != nil {
		t.Fatal(err)
	}
	migrated := api.must(t, http.MethodPatch, deploymentPath(namespace, name)+"?fieldManager="+fieldManager, "application/json-patch+json", json.RawMessage(frozen), http.StatusOK).object
	if !reflect.DeepEqual(created["spec"], migrated["spec"]) {
		t.Fatal("K13 migration changed spec")
	}
	// Positive control of the real mutation: own entry is now Apply and no
	// longer owns replicas.
	after, ok := metadata(t, migrated)["managedFields"].([]any)
	if !ok || len(after) != 1 {
		t.Fatalf("migrated object must keep exactly one managedFields entry, got %v", metadata(t, migrated)["managedFields"])
	}
	own, _ := after[0].(map[string]any)
	if own["manager"] != fieldManager || own["operation"] != "Apply" {
		t.Fatalf("migration did not produce own Apply entry: %v", own)
	}
	if spec, ok := objectField(t, own, "fieldsV1")["f:spec"].(map[string]any); ok {
		if _, owned := spec["f:replicas"]; owned {
			t.Fatal("migration left replicas ownership with the executor")
		}
	}
	return migrated, json.RawMessage(frozen)
}

// expectedAfterUpdate is the independent scope oracle for an image-only
// Update: the pre-Update observation with only app.image replaced. It never
// takes sidecar, env, replicas or labels from an Update body or a response.
func expectedAfterUpdate(t *testing.T, observed map[string]any, appImage any) map[string]any {
	t.Helper()
	expected := copyObject(t, observed)
	matched := 0
	for _, item := range containers(t, expected) {
		if c := item.(map[string]any); c["name"] == "app" {
			c["image"] = appImage
			matched++
		}
	}
	if matched != 1 {
		t.Fatal("observation must contain exactly one app container")
	}
	return expected
}

// scope is protected without resourceVersion: spec and identity metadata whose
// change by an image-only Update would be a scope violation.
func scope(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	p := protected(t, object)
	delete(p, "resourceVersion")
	return p
}

// updateBody is contract §1 step 3: the full template without replicas, the new
// app image and the observed UID/RV as server preconditions.
func updateBody(t *testing.T, tmpl map[string]any, observed map[string]any, appImage string) map[string]any {
	t.Helper()
	body := copyObject(t, tmpl)
	spec := objectField(t, body, "spec")
	delete(spec, "replicas")
	om, bm := metadata(t, observed), metadata(t, body)
	bm["uid"], bm["resourceVersion"] = str(t, om, "uid"), str(t, om, "resourceVersion")
	for _, item := range containers(t, body) {
		if c := item.(map[string]any); c["name"] == "app" {
			c["image"] = appImage
		}
	}
	return body
}

func applyPath(namespace, name string) string {
	return deploymentPath(namespace, name) + "?fieldManager=" + fieldManager + "&force=false"
}

func copyObject(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	data, err := json.Marshal(object)
	if err != nil {
		t.Fatal(err)
	}
	var out map[string]any
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.UseNumber()
	if err := decoder.Decode(&out); err != nil {
		t.Fatal(err)
	}
	return out
}

func objectField(t *testing.T, object map[string]any, field string) map[string]any {
	t.Helper()
	value, ok := object[field].(map[string]any)
	if !ok {
		t.Fatalf("object lacks field %s", field)
	}
	return value
}

func metadata(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	return objectField(t, object, "metadata")
}

func str(t *testing.T, object map[string]any, field string) string {
	t.Helper()
	value, ok := object[field].(string)
	if !ok || value == "" {
		t.Fatalf("object lacks string field %s", field)
	}
	return value
}

func containers(t *testing.T, object map[string]any) []any {
	t.Helper()
	spec := objectField(t, objectField(t, objectField(t, object, "spec"), "template"), "spec")
	items, ok := spec["containers"].([]any)
	if !ok {
		t.Fatal("object lacks containers")
	}
	return items
}

func appImage(t *testing.T, object map[string]any) any {
	t.Helper()
	for _, item := range containers(t, object) {
		if c := item.(map[string]any); c["name"] == "app" {
			return c["image"]
		}
	}
	t.Fatal("object lacks app container")
	return nil
}

// protected is the spec plus identity metadata; status and bookkeeping excluded.
func protected(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	m := metadata(t, object)
	return map[string]any{"spec": object["spec"], "uid": m["uid"], "resourceVersion": m["resourceVersion"], "labels": m["labels"], "annotations": m["annotations"], "ownerReferences": m["ownerReferences"]}
}

// statusReason returns the top-level Status reason and every cause reason.
func statusReason(object map[string]any) (string, []string) {
	reason, _ := object["reason"].(string)
	var causes []string
	if details, ok := object["details"].(map[string]any); ok {
		if list, ok := details["causes"].([]any); ok {
			for _, item := range list {
				if cause, ok := item.(map[string]any); ok {
					if r, ok := cause["reason"].(string); ok {
						causes = append(causes, r)
					}
				}
			}
		}
	}
	return reason, causes
}
