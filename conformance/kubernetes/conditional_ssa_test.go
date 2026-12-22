//go:build b08

// Package kubernetes_test probes candidate NeGNU SHUE requests against an explicitly
// selected disposable API server. It neither starts a cluster nor uses ambient
// kubeconfig. A skipped probe is not evidence that gate B08 passed.
package kubernetes_test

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

const (
	fieldManager      = "a-prime-executor"
	otherFieldManager = "b08-other-manager"
	appImageField     = `.spec.template.spec.containers[name="app"].image`
)

func image(letter string) string {
	return "example.invalid/b08@sha256:" + strings.Repeat(letter, 64)
}

// probeAPI performs bounded single HTTP calls through an explicit loopback
// proxy. Credentials and cluster enrollment belong to the disposable fixture's
// operator, not to this harness or to a trusted production adapter.
type probeAPI struct {
	endpoint string
	client   *http.Client
}

// TestB08ConditionalSSA checks server-enforced identity/version rejection and
// image-only scope. Live execution requires both opt-ins; failures never trigger
// an apply fallback, a force override, or a retry of the candidate request.
func TestB08ConditionalSSA(t *testing.T) {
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
		u.User != nil || (u.Path != "" && u.Path != "/") || u.RawPath != "" || u.RawQuery != "" || u.Fragment != "" {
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
	code, version := api.call(t, http.MethodGet, "/version", "", nil)
	requireCode(t, code, http.StatusOK)
	t.Logf("API gitVersion=%v; manager=%s; force=false; standard-library HTTP", version["gitVersion"], fieldManager)
	var nonce [6]byte
	if _, err := rand.Read(nonce[:]); err != nil {
		t.Fatal(err)
	}
	namespace := "aprime-b08-" + hex.EncodeToString(nonce[:])
	code, ns := api.call(t, http.MethodPost, "/api/v1/namespaces", "application/json", map[string]any{
		"apiVersion": "v1", "kind": "Namespace", "metadata": map[string]any{"name": namespace},
	})
	requireCode(t, code, http.StatusCreated)
	nsUID, ok := metadata(t, ns)["uid"].(string)
	if !ok || nsUID == "" {
		t.Fatal("created namespace lacks UID; refusing unscoped cleanup")
	}
	t.Logf("disposable fixture namespace=%s UID=%v", namespace, nsUID)
	t.Cleanup(func() {
		// UID-preconditioned deletion never targets a replacement namespace.
		code, _ := api.call(t, http.MethodDelete, "/api/v1/namespaces/"+namespace, "application/json", deleteOptions(nsUID))
		if code != http.StatusOK && code != http.StatusAccepted && code != http.StatusNotFound {
			t.Errorf("fixture namespace cleanup rejected: HTTP %d", code)
		}
	})

	cases := []string{"fresh", "stale_uid", "stale_rv", "missing", "recreated", "recreated_current_rv", "manager_conflict", "same_snapshot_updates", "applied_then_fresh_then_replay", "template_omission", "create_already_exists", "migration_stale_rv", "migration_stale_uid", "migration_replay", "migration_other_manager", "replicas_unscaled", "replicas_scaled", "replicas_scaled_before_migration", "replicas_create_omitted", "replicas_owned_omission", "foreign_sidecar"}
	for index, scenario := range cases {
		t.Run(scenario, func(t *testing.T) {
			api.assertNamespace(t, namespace, nsUID)
			name := fmt.Sprintf("case-%02d", index)
			path := "/apis/apps/v1/namespaces/" + namespace + "/deployments/" + name
			create := fixture(namespace, name)
			if (strings.HasPrefix(scenario, "replicas_") || scenario == "missing") && os.Getenv("APRIME_B08_NO_CONTROLLERS") != "true" {
				t.Skip("replica/defaulting controls require APRIME_B08_NO_CONTROLLERS=true on a bare disposable server")
			}
			if strings.HasPrefix(scenario, "replicas_") {
				objectField(t, create, "spec")["replicas"] = 2
				if scenario == "replicas_create_omitted" {
					delete(objectField(t, create, "spec"), "replicas")
				}
			}
			code, _ := api.create(t, path, create)
			requireCode(t, code, http.StatusCreated)
			code, before := api.call(t, http.MethodGet, path, "", nil)
			requireCode(t, code, http.StatusOK)
			if scenario == "replicas_scaled_before_migration" {
				code, _ = api.call(t, http.MethodPatch, path+"/scale?fieldManager=hpa-controller", "application/merge-patch+json", map[string]any{"spec": map[string]any{"replicas": 3}})
				requireCode(t, code, http.StatusOK)
				code, before = api.call(t, http.MethodGet, path, "", nil)
				requireCode(t, code, http.StatusOK)
				if objectField(t, before, "spec")["replicas"] != json.Number("3") {
					t.Fatal("pre-migration scale fixture did not set replicas=3")
				}
			}
			if scenario == "migration_other_manager" {
				code, _ = api.call(t, http.MethodPatch, path+"?fieldManager="+otherFieldManager, "application/json-patch+json", []map[string]any{
					{"op": "test", "path": "/metadata/uid", "value": metadata(t, before)["uid"]},
					{"op": "test", "path": "/metadata/resourceVersion", "value": metadata(t, before)["resourceVersion"]},
					{"op": "add", "path": "/metadata/annotations/b08.example.test~1foreign", "value": "keep"},
				})
				requireCode(t, code, http.StatusOK)
				code, before = api.call(t, http.MethodGet, path, "", nil)
				requireCode(t, code, http.StatusOK)
				if len(metadata(t, before)["managedFields"].([]any)) < 2 {
					t.Fatal("foreign ownership fixture has no second entry")
				}
			}
			migration, err := ownershipMigration(before)
			if err != nil {
				t.Fatal(err)
			}
			t.Logf("frozen migration: UID=%v RV=%v; replicas removal=%t", metadata(t, before)["uid"], metadata(t, before)["resourceVersion"], migration[len(migration)-1]["op"] == "remove")
			if scenario == "replicas_scaled_before_migration" {
				if migration[len(migration)-1]["op"] == "remove" {
					t.Fatal("scale did not remove executor's replicas ownership")
				}
				// Independent unsafe fixture control for literal v5 wording:
				// unconditional remove targets a field no longer owned after scale.
				base := strings.TrimSuffix(migration[4]["path"].(string), "/operation")
				unconditional := append(migration, map[string]any{"op": "remove", "path": base + "/fieldsV1/f:spec/f:replicas"})
				code, _ = api.migrate(t, path, unconditional)
				requireCode(t, code, http.StatusUnprocessableEntity)
				api.assertUnchanged(t, path, before)
				t.Log("UNSAFE CONTROL: unconditional replicas removal rejected after scale; no write")
			}
			if scenario == "create_already_exists" {
				competing := copyObject(t, create)
				containers(t, competing)[0].(map[string]any)["image"] = image("c")
				code, response := api.create(t, path, competing)
				requireCode(t, code, http.StatusConflict)
				if response["kind"] != "Status" || response["reason"] != "AlreadyExists" {
					t.Fatal("POST on an occupied name did not return AlreadyExists")
				}
				api.assertUnchanged(t, path, before)
				api.assertNamespace(t, namespace, nsUID)
				return
			}
			if scenario == "migration_stale_rv" || scenario == "migration_stale_uid" {
				if scenario == "migration_stale_rv" {
					code, _ = api.call(t, http.MethodPatch, path, "application/json-patch+json", []map[string]any{
						{"op": "test", "path": "/metadata/uid", "value": metadata(t, before)["uid"]},
						{"op": "add", "path": "/metadata/annotations/b08.example.test~1advance", "value": "1"},
					})
					requireCode(t, code, http.StatusOK)
					code, advanced := api.call(t, http.MethodGet, path, "", nil)
					requireCode(t, code, http.StatusOK)
					if metadata(t, advanced)["resourceVersion"] == metadata(t, before)["resourceVersion"] {
						t.Fatal("migration stale-RV fixture did not advance")
					}
					before = advanced
				} else {
					migration[0]["value"] = "00000000-0000-4000-8000-000000000001"
					if migration[0]["value"] == metadata(t, before)["uid"] {
						t.Fatal("migration stale UID unexpectedly matches")
					}
				}
				code, _ = api.migrate(t, path, migration)
				requireCode(t, code, http.StatusUnprocessableEntity)
				api.assertUnchanged(t, path, before)
				api.assertNamespace(t, namespace, nsUID)
				return // A rejected migration never proceeds to Update.
			}
			if scenario == "replicas_owned_omission" {
				// Deliberately unsafe control: retain replicas ownership. Its
				// successful image Update must reveal the unwanted default reset.
				if migration[len(migration)-1]["op"] != "remove" {
					t.Fatal("unsafe control has no replicas ownership to retain")
				}
				migration = migration[:len(migration)-1]
			}
			code, _ = api.migrate(t, path, migration)
			requireCode(t, code, http.StatusOK)
			code, migrated := api.call(t, http.MethodGet, path, "", nil)
			requireCode(t, code, http.StatusOK)
			assertMigrationOnly(t, before, migrated, scenario != "replicas_owned_omission")
			before = migrated
			if scenario == "migration_replay" {
				code, _ = api.migrate(t, path, migration) // Frozen original UID/RV.
				requireCode(t, code, http.StatusUnprocessableEntity)
				api.assertUnchanged(t, path, before)
				api.assertNamespace(t, namespace, nsUID)
				return
			}
			original := before
			patch := update(t, create, before, image("b"))
			manager := fieldManager
			switch scenario {
			case "stale_uid":
				metadata(t, patch)["uid"] = "00000000-0000-4000-8000-000000000001"
				if metadata(t, before)["uid"] == metadata(t, patch)["uid"] {
					t.Fatal("stale UID fixture unexpectedly matches")
				}
			case "stale_rv":
				code, _ = api.call(t, http.MethodPatch, path, "application/json-patch+json", []map[string]any{
					{"op": "test", "path": "/metadata/uid", "value": metadata(t, before)["uid"]},
					{"op": "add", "path": "/metadata/annotations/b08.example.test~1advance", "value": "1"},
				})
				requireCode(t, code, http.StatusOK)
				code, before = api.call(t, http.MethodGet, path, "", nil)
				requireCode(t, code, http.StatusOK)
				if metadata(t, patch)["resourceVersion"] == metadata(t, before)["resourceVersion"] {
					t.Fatal("fixture did not advance resourceVersion")
				}
			case "missing", "recreated", "recreated_current_rv":
				api.removeDeployment(t, path, metadata(t, before)["uid"])
				if scenario != "missing" {
					code, before = api.create(t, path, create)
					requireCode(t, code, http.StatusCreated)
					if metadata(t, before)["uid"] == metadata(t, original)["uid"] {
						t.Fatal("recreated fixture reused UID")
					}
					// Establish the replacement's Apply ownership too, so a
					// self-conflict cannot mask rejection of the old UID.
					replacementMigration, err := ownershipMigration(before)
					if err != nil {
						t.Fatal(err)
					}
					code, _ = api.migrate(t, path, replacementMigration)
					requireCode(t, code, http.StatusOK)
					code, replacement := api.call(t, http.MethodGet, path, "", nil)
					requireCode(t, code, http.StatusOK)
					assertMigrationOnly(t, before, replacement, true)
					before = replacement
					if scenario == "recreated_current_rv" {
						metadata(t, patch)["resourceVersion"] = metadata(t, before)["resourceVersion"]
					}
				}
				if scenario == "missing" {
					// The identical full candidate without UID/RV must be valid for
					// Create. The negative result cannot then be selector validation.
					controlBody := copyObject(t, patch)
					delete(metadata(t, controlBody), "uid")
					delete(metadata(t, controlBody), "resourceVersion")
					code, control := api.apply(t, path, fieldManager, controlBody)
					requireCode(t, code, http.StatusCreated)
					api.removeDeployment(t, path, metadata(t, control)["uid"])
				}
			case "manager_conflict":
				// Claim the existing image without changing it, then attempt a
				// conflicting image mutation with force=false under the other manager.
				code, _ = api.apply(t, path, otherFieldManager, imageClaim(t, before, image("a")))
				requireCode(t, code, http.StatusOK)
				code, before = api.call(t, http.MethodGet, path, "", nil)
				requireCode(t, code, http.StatusOK)
				patch = update(t, create, before, image("b"))
			case "same_snapshot_updates":
				winner := update(t, create, before, image("b"))
				patch = update(t, create, before, image("c"))
				// Both requests are frozen before either send; holding the second
				// models a sender paused after PEP without claiming to implement PEP.
				code, _ = api.apply(t, path, manager, winner)
				requireCode(t, code, http.StatusOK)
				code, before = api.call(t, http.MethodGet, path, "", nil)
				requireCode(t, code, http.StatusOK)
				assertImageOnly(t, original, before, image("b"))
			case "applied_then_fresh_then_replay":
				// A changes r0 to r1. B uses a fresh read of r1 and changes it
				// to r2. Replaying A's frozen body must leave B's state intact;
				// the two earlier successes are legitimate sequential mutations.
				old := patch
				code, _ = api.apply(t, path, manager, old)
				requireCode(t, code, http.StatusOK)
				code, afterA := api.call(t, http.MethodGet, path, "", nil)
				requireCode(t, code, http.StatusOK)
				assertImageOnly(t, before, afterA, image("b"))
				code, _ = api.apply(t, path, manager, update(t, create, afterA, image("c")))
				requireCode(t, code, http.StatusOK)
				code, before = api.call(t, http.MethodGet, path, "", nil)
				requireCode(t, code, http.StatusOK)
				assertImageOnly(t, afterA, before, image("c"))
				t.Logf("sequential Updates RV: A=%v, after A=%v, after B=%v", metadata(t, old)["resourceVersion"], metadata(t, afterA)["resourceVersion"], metadata(t, before)["resourceVersion"])
				patch = old
			case "template_omission":
				// This intentionally invalid control tests omission after full
				// Apply ownership, rather than proposing a production Update.
				patch = imageClaim(t, before, image("b"))
			case "replicas_scaled":
				code, _ = api.call(t, http.MethodPatch, path+"/scale?fieldManager=hpa-controller", "application/merge-patch+json", map[string]any{"spec": map[string]any{"replicas": 3}})
				requireCode(t, code, http.StatusOK)
				code, before = api.call(t, http.MethodGet, path, "", nil)
				requireCode(t, code, http.StatusOK)
				if objectField(t, before, "spec")["replicas"] != json.Number("3") {
					t.Fatal("scale fixture did not set replicas=3")
				}
				patch = update(t, create, before, image("b"))
			case "foreign_sidecar":
				code, _ = api.call(t, http.MethodPatch, path+"?fieldManager="+otherFieldManager, "application/json-patch+json", []map[string]any{
					{"op": "test", "path": "/metadata/uid", "value": metadata(t, before)["uid"]},
					{"op": "test", "path": "/metadata/resourceVersion", "value": metadata(t, before)["resourceVersion"]},
					{"op": "test", "path": "/spec/template/spec/containers/1/name", "value": "sidecar"},
					{"op": "replace", "path": "/spec/template/spec/containers/1/image", "value": image("e")},
				})
				requireCode(t, code, http.StatusOK)
				code, before = api.call(t, http.MethodGet, path, "", nil)
				requireCode(t, code, http.StatusOK)
				if containers(t, before)[1].(map[string]any)["image"] != image("e") {
					t.Fatal("foreign sidecar fixture did not change the image")
				}
				patch = update(t, create, before, image("b"))
			}
			code, response := api.apply(t, path, manager, patch)
			t.Logf("candidate PATCH HTTP %d", code)
			success := scenario == "fresh" || scenario == "migration_other_manager" || strings.HasPrefix(scenario, "replicas_")
			if success {
				requireCode(t, code, http.StatusOK)
			} else if scenario == "template_omission" || scenario == "recreated_current_rv" {
				requireCode(t, code, http.StatusUnprocessableEntity)
				if scenario == "recreated_current_rv" && !hasCause(response, "FieldValueInvalid", "metadata.uid") {
					t.Fatal("replacement rejection did not identify metadata.uid validation")
				}
			} else if scenario == "foreign_sidecar" {
				if err := checkManagerConflict(code, response, `.spec.template.spec.containers[name="sidecar"].image`); err != nil {
					t.Fatal(err)
				}
			} else if scenario == "manager_conflict" || scenario == "stale_rv" || scenario == "recreated" || scenario == "same_snapshot_updates" || scenario == "applied_then_fresh_then_replay" {
				if err := checkConflictCause(code, response, scenario == "manager_conflict"); err != nil {
					t.Fatal(err)
				}
			} else if code != http.StatusConflict && code != http.StatusNotFound && code != http.StatusUnprocessableEntity && code != http.StatusBadRequest {
				t.Fatalf("candidate was not conclusively rejected: HTTP %d", code)
			}
			afterCode, after := api.call(t, http.MethodGet, path, "", nil)
			api.assertNamespace(t, namespace, nsUID)
			if scenario == "missing" {
				requireCode(t, afterCode, http.StatusNotFound)
				return
			}
			requireCode(t, afterCode, http.StatusOK)
			if scenario == "replicas_owned_omission" {
				if objectField(t, after, "spec")["replicas"] != json.Number("1") {
					t.Fatal("unsafe omission control did not expose replicas defaulting to 1")
				}
				expected := copyObject(t, before)
				objectField(t, expected, "spec")["replicas"] = json.Number("1")
				assertImageOnly(t, expected, after, image("b"))
				t.Log("UNSAFE CONTROL: HTTP 200 reset replicas 2 -> 1; this path is forbidden")
			} else if success {
				assertImageOnly(t, before, after, image("b"))
			} else if !reflect.DeepEqual(protected(t, before), protected(t, after)) {
				t.Fatal("rejected PATCH changed protected spec or metadata")
			} else if metadata(t, before)["resourceVersion"] != metadata(t, after)["resourceVersion"] {
				t.Fatal("resourceVersion changed around rejected PATCH; a write or concurrent controller activity prevents a clean no-write observation")
			}
		})
	}
}

// assertNamespace prevents a missing-target case from passing merely because
// its fixture namespace was removed or replaced by another actor.
func (api *probeAPI) assertNamespace(t *testing.T, name, uid string) {
	t.Helper()
	code, object := api.call(t, http.MethodGet, "/api/v1/namespaces/"+name, "", nil)
	requireCode(t, code, http.StatusOK)
	m := metadata(t, object)
	if m["uid"] != uid || m["deletionTimestamp"] != nil {
		t.Fatal("fixture namespace was replaced or is terminating")
	}
}

// call performs one bounded request; status alone is never the rejection oracle.
// Every negative probe also reads the resource to check absence or unchanged scope.
func (api *probeAPI) call(t *testing.T, method, path, contentType string, body any) (int, map[string]any) {
	t.Helper()
	var data []byte
	var err error
	if body != nil {
		data, err = json.Marshal(body)
		if err != nil {
			t.Fatal(err)
		}
	}
	// A cleanup callback runs after t.Context is cancelled. Use an independent
	// bounded context so UID-scoped fixture cleanup can still contact the API.
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, method, api.endpoint+path, bytes.NewReader(data))
	if err != nil {
		t.Fatal(err)
	}
	if contentType != "" {
		req.Header.Set("Content-Type", contentType)
	}
	resp, err := api.client.Do(req)
	if err != nil {
		t.Fatalf("API call failed (%s): %v", method, err)
	}
	defer resp.Body.Close()
	responseData, err := io.ReadAll(io.LimitReader(resp.Body, (4<<20)+1))
	if err != nil {
		t.Fatalf("API response read failed: HTTP %d: %v", resp.StatusCode, err)
	}
	if len(responseData) > 4<<20 {
		t.Fatalf("API response exceeds 4 MiB: HTTP %d", resp.StatusCode)
	}
	failed := resp.StatusCode < 200 || resp.StatusCode >= 300
	if failed {
		// Preserve the wire response even if JSON decoding below fails. A 409
		// alone cannot distinguish preconditions from field-manager ownership.
		t.Logf("API %s %s HTTP %d raw body=%s", method, path, resp.StatusCode, responseData)
	}
	decoder := json.NewDecoder(bytes.NewReader(responseData))
	decoder.UseNumber()
	var object map[string]any
	if err := decoder.Decode(&object); err != nil {
		t.Fatalf("API returned non-JSON: HTTP %d", resp.StatusCode)
	}
	if failed {
		var causes any
		if details, ok := object["details"].(map[string]any); ok {
			causes = details["causes"]
		}
		diagnostic, err := json.Marshal(map[string]any{"reason": object["reason"], "message": object["message"], "details.causes": causes})
		if err != nil {
			t.Fatal(err)
		}
		t.Logf("API rejection diagnostic=%s", diagnostic)
	}
	return resp.StatusCode, object
}

func (api *probeAPI) apply(t *testing.T, path, manager string, body any) (int, map[string]any) {
	t.Helper()
	return api.call(t, http.MethodPatch, path+"?fieldManager="+url.QueryEscape(manager)+"&force=false", "application/apply-patch+yaml", body)
}

// create preserves MustBeAbsent at the server: a POST never falls back to Apply.
// It is still fixture code without production authorization or attempt state.
func (api *probeAPI) create(t *testing.T, path string, body any) (int, map[string]any) {
	t.Helper()
	collection := path[:strings.LastIndex(path, "/")]
	return api.call(t, http.MethodPost, collection+"?fieldManager="+fieldManager, "application/json", body)
}

// migrate sends one frozen conditional ownership request, without retries.
// Its HTTP result does not implement Witness verification or release a C5 hold.
func (api *probeAPI) migrate(t *testing.T, path string, patch []map[string]any) (int, map[string]any) {
	t.Helper()
	return api.call(t, http.MethodPatch, path+"?fieldManager="+fieldManager, "application/json-patch+json", patch)
}

func (api *probeAPI) assertUnchanged(t *testing.T, path string, before map[string]any) {
	t.Helper()
	code, after := api.call(t, http.MethodGet, path, "", nil)
	requireCode(t, code, http.StatusOK)
	if !reflect.DeepEqual(protected(t, before), protected(t, after)) ||
		!reflect.DeepEqual(metadata(t, before)["managedFields"], metadata(t, after)["managedFields"]) ||
		metadata(t, before)["resourceVersion"] != metadata(t, after)["resourceVersion"] {
		t.Fatal("rejected request changed spec, protected metadata, managedFields or RV")
	}
}

// removeDeployment is fixture-only Delete, scoped by the created object's UID.
// A replacement UID is never deleted; failure to observe absence fails the probe.
func (api *probeAPI) removeDeployment(t *testing.T, path string, uid any) {
	t.Helper()
	code, _ := api.call(t, http.MethodDelete, path, "application/json", deleteOptions(uid))
	if code != http.StatusOK && code != http.StatusAccepted {
		t.Fatalf("fixture delete: HTTP %d", code)
	}
	deadline := time.Now().Add(5 * time.Second)
	for time.Now().Before(deadline) {
		code, object := api.call(t, http.MethodGet, path, "", nil)
		if code == http.StatusNotFound {
			return
		}
		requireCode(t, code, http.StatusOK)
		if metadata(t, object)["uid"] != uid {
			t.Fatal("fixture was replaced during deletion")
		}
		time.Sleep(25 * time.Millisecond)
	}
	t.Fatal("fixture deletion did not complete")
}

func deleteOptions(uid any) map[string]any {
	return map[string]any{"apiVersion": "v1", "kind": "DeleteOptions", "preconditions": map[string]any{"uid": uid}, "propagationPolicy": "Background"}
}

// fixture creates only zero-replica Deployment test data: no Pods/images run.
// The sidecar/env/labels detect scope expansion. It is not a SecureWorkload or a
// permitted production template; namespace bootstrap and Delete are fixture powers.
func fixture(namespace, name string) map[string]any {
	return map[string]any{
		"apiVersion": "apps/v1", "kind": "Deployment",
		"metadata": map[string]any{"namespace": namespace, "name": name, "labels": map[string]any{"b08": name}, "annotations": map[string]any{"b08.example.test/purpose": "conditional-ssa"}},
		"spec": map[string]any{
			"replicas": 0, "selector": map[string]any{"matchLabels": map[string]any{"b08": name}},
			"template": map[string]any{
				"metadata": map[string]any{"labels": map[string]any{"b08": name}},
				"spec": map[string]any{"containers": []any{
					map[string]any{"name": "app", "image": image("a"), "env": []any{map[string]any{"name": "SCOPE_SENTINEL", "value": "keep"}}},
					map[string]any{"name": "sidecar", "image": image("d")},
				}},
			},
		},
	}
}

// update copies the intended full Create template, changes only app.image, and
// adds observed UID/RV as server preconditions. The read supplies no other fields;
// a different target fails before a request. This is a fixture serializer, not an
// authorization verifier or a trusted production adapter.
func update(t *testing.T, template, object map[string]any, desired any) map[string]any {
	t.Helper()
	result := copyObject(t, template)
	m, source := metadata(t, result), metadata(t, object)
	for _, field := range []string{"name", "namespace", "uid", "resourceVersion"} {
		if value, ok := source[field].(string); !ok || value == "" {
			t.Fatalf("fixture missing metadata.%s", field)
		}
	}
	if m["name"] != source["name"] || m["namespace"] != source["namespace"] {
		t.Fatal("observed target differs from intended template")
	}
	m["uid"], m["resourceVersion"] = source["uid"], source["resourceVersion"]
	matched := 0
	for _, item := range containers(t, result) {
		container := item.(map[string]any)
		if container["name"] == "app" {
			container["image"] = desired
			matched++
		}
	}
	if matched != 1 {
		t.Fatal("intended template must contain exactly one app container")
	}
	delete(objectField(t, result, "spec"), "replicas")
	return result
}

// imageClaim prepares a minimal fixture-only Apply to share the unchanged app
// image with another manager, or to test deliberate omission. It is never the
// full-template Update candidate used by the selected D1 profile.
func imageClaim(t *testing.T, object map[string]any, desired any) map[string]any {
	t.Helper()
	m := metadata(t, object)
	for _, field := range []string{"name", "namespace", "uid", "resourceVersion"} {
		if value, ok := m[field].(string); !ok || value == "" {
			t.Fatalf("fixture missing metadata.%s", field)
		}
	}
	return map[string]any{
		"apiVersion": "apps/v1", "kind": "Deployment",
		"metadata": map[string]any{"name": m["name"], "namespace": m["namespace"], "uid": m["uid"], "resourceVersion": m["resourceVersion"]},
		"spec":     map[string]any{"template": map[string]any{"spec": map[string]any{"containers": []any{map[string]any{"name": "app", "image": desired}}}}},
	}
}

func metadata(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	return objectField(t, object, "metadata")
}

func containers(t *testing.T, object map[string]any) []any {
	t.Helper()
	spec := objectField(t, objectField(t, objectField(t, object, "spec"), "template"), "spec")
	items, ok := spec["containers"].([]any)
	if !ok {
		t.Fatal("API response lacks containers list")
	}
	return items
}

func objectField(t *testing.T, object map[string]any, field string) map[string]any {
	t.Helper()
	value, ok := object[field].(map[string]any)
	if !ok {
		t.Fatalf("API response lacks object field %s", field)
	}
	return value
}

// protected excludes controller-written status and bookkeeping, while comparing
// the entire spec and ownership-relevant metadata. The fixture now has full
// Apply ownership after POST and migration; sidecar/env loss fails scope.
// The template_omission control additionally requires rejection without a write.
func protected(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	m := metadata(t, object)
	return map[string]any{"spec": object["spec"], "uid": m["uid"], "name": m["name"], "namespace": m["namespace"], "labels": m["labels"], "annotations": m["annotations"], "ownerReferences": m["ownerReferences"], "finalizers": m["finalizers"]}
}

func assertImageOnly(t *testing.T, before, after map[string]any, desired any) {
	t.Helper()
	expected := copyObject(t, before)
	for _, item := range containers(t, expected) {
		container := item.(map[string]any)
		if container["name"] == "app" {
			container["image"] = desired
		}
	}
	if !reflect.DeepEqual(protected(t, expected), protected(t, after)) {
		t.Fatal("PATCH did not change only the exact app image; protected fields changed or were removed")
	}
	if metadata(t, before)["resourceVersion"] == metadata(t, after)["resourceVersion"] {
		t.Fatal("image-changing PATCH did not advance resourceVersion")
	}
}

// copyObject freezes fixture payloads so a later plan cannot mutate an earlier
// request. JSON errors fail the harness before any candidate network call.
func copyObject(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	data, err := json.Marshal(object)
	if err != nil {
		t.Fatal(err)
	}
	var result map[string]any
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.UseNumber()
	if err := decoder.Decode(&result); err != nil {
		t.Fatal(err)
	}
	return result
}

func requireCode(t *testing.T, actual, expected int) {
	t.Helper()
	if actual != expected {
		t.Fatalf("unexpected HTTP status: got %d, want %d", actual, expected)
	}
}

// checkConflictCause rejects a 409 with the wrong ownership cause or malformed
// Status data. The live probe uses it before the unchanged-object oracle; offline
// fixtures check classification only, not server enforcement or B09 NO_EFFECT.
func checkConflictCause(code int, status map[string]any, wantManagerConflict bool) error {
	wantField := ""
	if wantManagerConflict {
		wantField = appImageField
	}
	return checkManagerConflict(code, status, wantField)
}

// checkManagerConflict requires the other manager on the selected field, rejects
// every self-conflict, and uses an empty field to require a version-only conflict.
func checkManagerConflict(code int, status map[string]any, wantField string) error {
	wantManagerConflict := wantField != ""
	if code != http.StatusConflict {
		return fmt.Errorf("unexpected HTTP status: got %d, want %d", code, http.StatusConflict)
	}
	if status["kind"] != "Status" || status["reason"] != "Conflict" {
		return fmt.Errorf("HTTP 409 lacks a Kubernetes Status with reason Conflict")
	}
	managerConflict := false
	otherImageConflict := false
	if status["details"] != nil {
		details, ok := status["details"].(map[string]any)
		if !ok {
			return fmt.Errorf("Status.details is not an object")
		}
		if details["causes"] != nil {
			causes, ok := details["causes"].([]any)
			if !ok {
				return fmt.Errorf("Status.details.causes is not a list")
			}
			for _, item := range causes {
				cause, ok := item.(map[string]any)
				if !ok {
					return fmt.Errorf("Status.details.causes contains a non-object")
				}
				if cause["reason"] != nil {
					reason, ok := cause["reason"].(string)
					if !ok {
						return fmt.Errorf("Status cause reason is not a string")
					}
					if reason == "FieldManagerConflict" {
						managerConflict = true
						message, ok := cause["message"].(string)
						if !ok {
							return fmt.Errorf("FieldManagerConflict lacks a message naming the owner")
						}
						if strings.Contains(message, strconv.Quote(fieldManager)) {
							return fmt.Errorf("FieldManagerConflict names executor itself: %s", message)
						}
						otherImageConflict = otherImageConflict || (cause["field"] == wantField && strings.Contains(message, "conflict with "+strconv.Quote(otherFieldManager)))
					}
				}
			}
		}
	}
	if managerConflict != wantManagerConflict {
		return fmt.Errorf("wrong 409 cause: FieldManagerConflict=%t, want %t", managerConflict, wantManagerConflict)
	}
	if wantManagerConflict && !otherImageConflict {
		return fmt.Errorf("FieldManagerConflict does not name %s on %s", otherFieldManager, wantField)
	}
	return nil
}

func hasCause(status map[string]any, reason, field string) bool {
	details, _ := status["details"].(map[string]any)
	causes, _ := details["causes"].([]any)
	for _, item := range causes {
		cause, _ := item.(map[string]any)
		if cause["reason"] == reason && cause["field"] == field {
			return true
		}
	}
	return false
}
