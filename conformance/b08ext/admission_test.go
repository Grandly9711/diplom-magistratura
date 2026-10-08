//go:build b08

package b08ext_test

import (
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"
	"reflect"
	"sort"
	"strconv"
	"strings"
	"testing"
	"time"
)

// Admission probes of the minimal slice in
// handoff/B08-ADMISSION-SCOPE-claude-2026-10-02.md §9: A-01, A-02, A-03, A-06
// (sidecar only), A-09 and A-11 on the exact K13 requests (POST Create, the
// managedFields migration, the conditional SSA Update).
//
// Each probe owns fresh namespaces and cluster-scoped admission objects whose
// selectors match only its namespace (label kubernetes.io/metadata.name), so
// controllers and other probes are outside their scope. Objects are deleted by
// UID precondition before the namespace. The probes need controllers (kind)
// because their oracle compares settled Deployments, not responses.
//
// Admission configuration reaches the API server asynchronously. Every probe
// first repeats a dry-run copy of the request until the policy's effect is
// observed (the matching fresh control of plan §3); a deadline is NOT
// EXERCISED and fails the test. These probes test the API server's admission
// semantics for one version (kind v1.37.0); they implement no Guard, PEP, B09
// classifier or production admission profile.

const admissionAPI = "/apis/admissionregistration.k8s.io/v1/"

// Knobs changed by the meaningful mutants of plan §2, one per mutant. The
// unmutated values are the configuration under test.
const (
	a01Matches  = true   // mutant false: selectors name a namespace that does not exist
	a02Action   = "Deny" // mutant "Warn"
	a03Failure  = "Fail" // mutant "Ignore"
	a06Full     = true   // mutant false: oracle compares only app.image
	a09Precond  = true   // mutant false: Update body without UID/RV
	a11Action   = "Deny" // mutant "Warn"
	activateFor = 60 * time.Second
)

func suffix(t *testing.T) string {
	t.Helper()
	var b [4]byte
	if _, err := rand.Read(b[:]); err != nil {
		t.Fatal(err)
	}
	return hex.EncodeToString(b[:])
}

func createPath(namespace string) string {
	return "/apis/apps/v1/namespaces/" + namespace + "/deployments?fieldManager=" + fieldManager
}

func migrationPath(namespace, name string) string {
	return deploymentPath(namespace, name) + "?fieldManager=" + fieldManager
}

func nsSelector(namespace string) map[string]any {
	return map[string]any{"matchLabels": map[string]any{"kubernetes.io/metadata.name": namespace}}
}

func deploymentRules(operations ...string) []any {
	ops := make([]any, len(operations))
	for i, op := range operations {
		ops[i] = op
	}
	return []any{map[string]any{"apiGroups": []any{"apps"}, "apiVersions": []any{"v1"}, "operations": ops, "resources": []any{"deployments"}}}
}

// validatingPolicy denies (or warns, by its binding) when expression is false.
// failurePolicy Fail covers evaluation errors only; the binding action decides
// what a false validation does (plan §2, ADM-02).
func validatingPolicy(name, namespace, expression, message string, operations ...string) map[string]any {
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "ValidatingAdmissionPolicy",
		"metadata": map[string]any{"name": name},
		"spec": map[string]any{
			"failurePolicy": "Fail",
			"matchConstraints": map[string]any{
				"resourceRules": deploymentRules(operations...), "namespaceSelector": nsSelector(namespace),
			},
			"validations": []any{map[string]any{"expression": expression, "message": message, "reason": "Forbidden"}},
		},
	}
}

func validatingBinding(policy, namespace, action string) map[string]any {
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "ValidatingAdmissionPolicyBinding",
		"metadata": map[string]any{"name": policy + "-binding"},
		"spec": map[string]any{
			"policyName": policy, "validationActions": []any{action},
			"matchResources": map[string]any{"namespaceSelector": nsSelector(namespace)},
		},
	}
}

// unreachableWebhook calls a closed loopback port of the API server host, so
// every call fails at the transport without a webhook server or image.
func unreachableWebhook(config, hook, namespace, failurePolicy string) map[string]any {
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "ValidatingWebhookConfiguration",
		"metadata": map[string]any{"name": config},
		"webhooks": []any{map[string]any{
			"name":         hook,
			"clientConfig": map[string]any{"url": "https://127.0.0.1:1/aprime-b08"},
			"rules": []any{map[string]any{
				"apiGroups": []any{"apps"}, "apiVersions": []any{"v1"}, "operations": []any{"UPDATE"},
				"resources": []any{"deployments"}, "scope": "Namespaced",
			}},
			"namespaceSelector": nsSelector(namespace), "failurePolicy": failurePolicy, "matchPolicy": "Equivalent",
			"sideEffects": "None", "admissionReviewVersions": []any{"v1"}, "timeoutSeconds": 2,
		}},
	}
}

// sidecarMutation replaces the image of the container named sidecar; the test
// op makes the patch fail rather than touch another container.
func sidecarMutation(name, namespace, sidecarImage string) map[string]any {
	expression := fmt.Sprintf(`[JSONPatch{op: "test", path: "/spec/template/spec/containers/1/name", value: "sidecar"}, `+
		`JSONPatch{op: "replace", path: "/spec/template/spec/containers/1/image", value: %q}]`, sidecarImage)
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy",
		"metadata": map[string]any{"name": name},
		"spec": map[string]any{
			"matchConstraints": map[string]any{
				"resourceRules": deploymentRules("CREATE", "UPDATE"), "namespaceSelector": nsSelector(namespace),
			},
			"failurePolicy": "Fail", "reinvocationPolicy": "Never",
			"mutations": []any{map[string]any{"patchType": "JSONPatch", "jsonPatch": map[string]any{"expression": expression}}},
		},
	}
}

func mutatingBinding(policy, namespace string) map[string]any {
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicyBinding",
		"metadata": map[string]any{"name": policy + "-binding"},
		"spec": map[string]any{
			"policyName":     policy,
			"matchResources": map[string]any{"namespaceSelector": nsSelector(namespace)},
		},
	}
}

// admit creates one cluster-scoped admission object and deletes it by UID
// precondition when the test ends. It must be called after the namespaces of
// the probe, so the reverse cleanup order removes it first and a Fail webhook
// cannot outlive its probe.
func (api *probeAPI) admit(t *testing.T, resource string, body map[string]any) map[string]any {
	t.Helper()
	created := api.must(t, http.MethodPost, admissionAPI+resource, "application/json", body, http.StatusCreated).object
	m := metadata(t, created)
	name, uid := str(t, m, "name"), str(t, m, "uid")
	t.Logf("admission %s/%s UID=%s RV=%v", resource, name, uid, m["resourceVersion"])
	raw(t, "admission "+resource, created)
	t.Cleanup(func() {
		r, err := api.send(http.MethodDelete, admissionAPI+resource+"/"+name, "application/json", deleteOptions(uid))
		if err != nil || (r.code != http.StatusOK && r.code != http.StatusAccepted && r.code != http.StatusNotFound) {
			t.Errorf("admission cleanup %s/%s failed: %v HTTP %d", resource, name, err, r.code)
		}
	})
	return created
}

// setWebhookFailurePolicy changes the failure policy of the single webhook of
// config with UID and resourceVersion test operations.
func (api *probeAPI) setWebhookFailurePolicy(t *testing.T, config, policy string) {
	t.Helper()
	path := admissionAPI + "validatingwebhookconfigurations/" + config
	current := metadata(t, api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object)
	api.must(t, http.MethodPatch, path, "application/json-patch+json", []map[string]any{
		{"op": "test", "path": "/metadata/uid", "value": current["uid"]},
		{"op": "test", "path": "/metadata/resourceVersion", "value": current["resourceVersion"]},
		{"op": "replace", "path": "/webhooks/0/failurePolicy", "value": policy},
	}, http.StatusOK)
	t.Logf("webhook %s failurePolicy=%s", config, policy)
}

func dryRun(path string) string {
	if strings.Contains(path, "?") {
		return path + "&dryRun=All"
	}
	return path + "?dryRun=All"
}

// await repeats a dry-run copy of a request built by request until effect
// accepts the answer. It is the matching fresh control of plan §3 (fact 1).
// request is called each time so that preconditions stay fresh.
func (api *probeAPI) await(t *testing.T, what, method, path, contentType string, request func() any, effect func(response) bool) response {
	t.Helper()
	deadline := time.Now().Add(activateFor)
	for {
		r, err := api.send(method, dryRun(path), contentType, request())
		if err == nil && effect(r) {
			t.Logf("%s: observed on dry-run control: %s", what, describe(r))
			return r
		}
		if time.Now().After(deadline) {
			t.Fatalf("NOT EXERCISED: %s not observed within %s; last %s err=%v", what, activateFor, describe(r), err)
		}
		time.Sleep(250 * time.Millisecond)
	}
}

// describe is the audit line of one answer: code, Status reason and causes,
// message and Warning headers.
func describe(r response) string {
	reason, causes := statusReason(r.object)
	return fmt.Sprintf("HTTP %d reason=%q causes=%v message=%q warnings=%q", r.code, reason, causes, message(r.object), r.warning)
}

func message(object map[string]any) string {
	m, _ := object["message"].(string)
	return m
}

func warnedBy(r response, policy string) bool {
	for _, w := range r.warning {
		if strings.Contains(w, "'"+policy+"'") {
			return true
		}
	}
	return false
}

// deniedBy is an explicit policy refusal: a Status with a 4xx code whose
// message names the policy. A webhook transport failure is not one.
func deniedBy(r response, policy string) bool {
	return r.code >= 400 && r.code < 500 && r.object["kind"] == "Status" && strings.Contains(message(r.object), "'"+policy+"'")
}

// webhookCallFailed is the failurePolicy Fail answer to a failed webhook call.
// It is server-generated and, for A′, not a B09 NO_EFFECT proof (plan §3).
func webhookCallFailed(r response, hook string) bool {
	return r.code == http.StatusInternalServerError && strings.Contains(message(r.object), `failed calling webhook "`+hook+`"`)
}

// ownEntry returns the index and value of the executor's main-resource
// managedFields entry. Controller entries may precede it.
func ownEntry(t *testing.T, object map[string]any) (int, map[string]any) {
	t.Helper()
	fields, _ := metadata(t, object)["managedFields"].([]any)
	found, index := map[string]any(nil), -1
	for i, item := range fields {
		entry, _ := item.(map[string]any)
		if entry["manager"] == fieldManager && entry["subresource"] == nil {
			if found != nil {
				t.Fatalf("executor has more than one main-resource managedFields entry: %v", fields)
			}
			found, index = entry, i
		}
	}
	if found == nil {
		t.Fatalf("executor has no managedFields entry: %v", fields)
	}
	return index, found
}

// k13Migration is contract §1 step 2 for the observed object: test UID, RV and
// the whole own entry, switch it to Apply and drop replicas ownership only when
// it is still held (ред. 5.1). It selects the own entry by manager because
// controller entries may precede it on a cluster with controllers.
func k13Migration(t *testing.T, observed map[string]any) []map[string]any {
	t.Helper()
	m := metadata(t, observed)
	index, entry := ownEntry(t, observed)
	if entry["operation"] != "Update" {
		t.Fatalf("own entry is already %v", entry["operation"])
	}
	at := "/metadata/managedFields/" + strconv.Itoa(index)
	patch := []map[string]any{
		{"op": "test", "path": "/metadata/uid", "value": m["uid"]},
		{"op": "test", "path": "/metadata/resourceVersion", "value": m["resourceVersion"]},
		{"op": "test", "path": at, "value": entry},
		{"op": "replace", "path": at + "/operation", "value": "Apply"},
	}
	if spec, ok := objectField(t, entry, "fieldsV1")["f:spec"].(map[string]any); ok {
		if _, owned := spec["f:replicas"]; owned {
			patch = append(patch, map[string]any{"op": "remove", "path": at + "/fieldsV1/f:spec/f:replicas"})
		}
	}
	return patch
}

// checkMigration is the K13 success criterion (contract §1 п.2) on the answer
// to a migration: the own entry differs from its value before only by
// operation Apply and by the released f:spec/f:replicas when it was held;
// entries of other managers, the UID, spec and protected metadata are
// unchanged. A successful switch to Apply alone does not complete the
// migration (review AL-02).
func checkMigration(t *testing.T, before, after map[string]any) {
	t.Helper()
	_, was := ownEntry(t, before)
	_, now := ownEntry(t, after)
	if spec, ok := objectField(t, now, "fieldsV1")["f:spec"].(map[string]any); ok {
		if _, owned := spec["f:replicas"]; owned {
			t.Fatal("K13 migration left replicas ownership with the executor")
		}
	}
	want := copyObject(t, was)
	want["operation"] = "Apply"
	if spec, ok := objectField(t, want, "fieldsV1")["f:spec"].(map[string]any); ok {
		delete(spec, "f:replicas")
	}
	if !reflect.DeepEqual(want, now) {
		t.Fatalf("K13 migration changed the own entry beyond operation and replicas:\nwant %v\ngot  %v", want, now)
	}
	if !reflect.DeepEqual(otherEntries(t, before), otherEntries(t, after)) {
		t.Fatal("K13 migration changed managedFields entries of other managers")
	}
	if !reflect.DeepEqual(scope(t, before), scope(t, after)) {
		t.Fatal("K13 migration changed UID, spec or protected metadata")
	}
}

func otherEntries(t *testing.T, object map[string]any) []any {
	t.Helper()
	fields, _ := metadata(t, object)["managedFields"].([]any)
	var out []any
	for _, item := range fields {
		if entry, _ := item.(map[string]any); entry["manager"] == fieldManager && entry["subresource"] == nil {
			continue
		}
		out = append(out, item)
	}
	return out
}

// statusCauses returns details.causes of a Status with reason, field and
// message; statusReason keeps only the reasons.
func statusCauses(object map[string]any) []map[string]any {
	details, _ := object["details"].(map[string]any)
	list, _ := details["causes"].([]any)
	var out []map[string]any
	for _, item := range list {
		if cause, ok := item.(map[string]any); ok {
			out = append(out, cause)
		}
	}
	return out
}

// preconditionRefusal is the lab oracle predicate of G-ADM 3 (plan §1) on
// v1.37.0: the refusal must be a Status of the class the variant's
// precondition produces and must name the request where the server does so
// (the stale UID). BadRequest, an unrelated validation error, a policy
// denial, RBAC and 5xx never qualify (review AL-01). It is not a B09
// classifier: no answer here gives A′ a right to resend.
func preconditionRefusal(variant string, r response, sentUID string) error {
	if r.object["kind"] != "Status" {
		return fmt.Errorf("answer is not a Status: %s", describe(r))
	}
	reason, causes, text := r.object["reason"], statusCauses(r.object), message(r.object)
	switch variant {
	case "stale_uid":
		if r.code == http.StatusUnprocessableEntity && reason == "Invalid" && len(causes) == 1 &&
			causes[0]["reason"] == "FieldValueInvalid" && causes[0]["field"] == "metadata.uid" && strings.Contains(text, sentUID) {
			return nil
		}
	case "stale_rv", "recreated":
		if r.code == http.StatusConflict && reason == "Conflict" && len(causes) == 0 && strings.Contains(text, "the object has been modified") {
			return nil
		}
	case "missing":
		if r.code == http.StatusConflict && reason == "Conflict" && len(causes) == 0 &&
			strings.Contains(text, "uid mismatch") && strings.Contains(text, sentUID) {
			return nil
		}
	default:
		return fmt.Errorf("no precondition predicate for %s", variant)
	}
	return fmt.Errorf("not the %s precondition refusal: %s causes=%v", variant, describe(r), causes)
}

// exchange is one real (not dry-run) request; it logs the sent body and the
// raw answer for the evidence package (plan §7).
func (api *probeAPI) exchange(t *testing.T, label, method, path, contentType string, body any) response {
	t.Helper()
	raw(t, label+" request "+method+" "+path, body)
	r := api.call(t, method, path, contentType, body)
	t.Logf("RAW %s answer HTTP %d %s", label, r.code, r.raw)
	return r
}

// raw logs one JSON value (request body or snapshot with managedFields). No
// credentials pass through these probes.
func raw(t *testing.T, label string, value any) {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatal(err)
	}
	t.Logf("RAW %s %s", label, data)
}

// withRevision sets the revision annotation the settled object must carry: the
// observed value plus step. Plan §6 checks the Deployment controller's
// sequence instead of masking the annotation, so an admission write to
// annotations stays visible.
func withRevision(t *testing.T, expected, observed map[string]any, step int) map[string]any {
	t.Helper()
	annotations, _ := metadata(t, observed)["annotations"].(map[string]any)
	rev, err := strconv.Atoi(fmt.Sprint(annotations["deployment.kubernetes.io/revision"]))
	if err != nil {
		t.Fatalf("observed object lacks a numeric revision annotation: %v", annotations)
	}
	out := copyObject(t, expected)
	om := metadata(t, out)
	oa, _ := om["annotations"].(map[string]any)
	if oa == nil {
		oa = map[string]any{}
		om["annotations"] = oa
	}
	oa["deployment.kubernetes.io/revision"] = strconv.Itoa(rev + step)
	return out
}

func withSidecar(t *testing.T, object map[string]any, sidecarImage string) map[string]any {
	t.Helper()
	out := copyObject(t, object)
	for _, item := range containers(t, out) {
		if c := item.(map[string]any); c["name"] == "sidecar" {
			c["image"] = sidecarImage
		}
	}
	return out
}

func sidecarImage(t *testing.T, object map[string]any) any {
	t.Helper()
	for _, item := range containers(t, object) {
		if c := item.(map[string]any); c["name"] == "sidecar" {
			return c["image"]
		}
	}
	return nil
}

// shape is what a Create stores apart from identity: spec and protected
// metadata, comparable across namespaces.
func shape(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	p := scope(t, object)
	delete(p, "uid")
	return p
}

// owners lists "manager/operation" of the managedFields entries that own the
// sidecar image. It shows field management, not the identity of a writer.
func owners(t *testing.T, object map[string]any) []string {
	t.Helper()
	fields, _ := metadata(t, object)["managedFields"].([]any)
	var out []string
	for _, item := range fields {
		entry, _ := item.(map[string]any)
		node, _ := entry["fieldsV1"].(map[string]any)
		for _, key := range []string{"f:spec", "f:template", "f:spec", "f:containers", `k:{"name":"sidecar"}`, "f:image"} {
			node, _ = node[key].(map[string]any)
		}
		if node != nil {
			out = append(out, fmt.Sprintf("%v/%v", entry["manager"], entry["operation"]))
		}
	}
	return out
}

// inventory logs every admission object of the cluster with a digest of its
// configuration and returns the digest of the sorted UID, generation and
// configuration digest of each. resourceVersion is logged but not digested: the
// server writes a VAP's type-checking status after creation, which changes it
// without a configuration change. Equal digests are a detector of some
// changes, never proof that nothing changed in between (plan §4, ADM-04).
func (api *probeAPI) inventory(t *testing.T, label string) string {
	t.Helper()
	var lines, keys []string
	for _, resource := range []string{
		"validatingwebhookconfigurations", "mutatingwebhookconfigurations",
		"validatingadmissionpolicies", "validatingadmissionpolicybindings",
		"mutatingadmissionpolicies", "mutatingadmissionpolicybindings",
	} {
		r := api.call(t, http.MethodGet, admissionAPI+resource, "", nil)
		if r.code != http.StatusOK {
			line := fmt.Sprintf("%s: HTTP %d", resource, r.code)
			lines, keys = append(lines, line), append(keys, line)
			continue
		}
		items, _ := r.object["items"].([]any)
		for _, item := range items {
			object, _ := item.(map[string]any)
			m := metadata(t, object)
			config := object["spec"]
			if config == nil {
				config = object["webhooks"]
			}
			data, err := json.Marshal(config)
			if err != nil {
				t.Fatal(err)
			}
			sum := sha256.Sum256(data)
			key := fmt.Sprintf("%s/%v uid=%v gen=%v config=%x", resource, m["name"], m["uid"], m["generation"], sum)
			keys = append(keys, key)
			lines = append(lines, fmt.Sprintf("%s rv=%v", key, m["resourceVersion"]))
		}
	}
	sort.Strings(lines)
	sort.Strings(keys)
	sum := sha256.Sum256([]byte(strings.Join(keys, "\n")))
	digest := hex.EncodeToString(sum[:])
	t.Logf("admission inventory %s digest=%s\n  %s", label, digest, strings.Join(lines, "\n  "))
	return digest
}

func (api *probeAPI) sameInventory(t *testing.T, before string) {
	t.Helper()
	if after := api.inventory(t, "after"); after != before {
		t.Fatalf("INCONCLUSIVE: admission inventory changed during the round (%s -> %s)", before, after)
	}
}

// TestAdmissionA01Invocation proves that a matching policy is evaluated on all
// three K13 requests: a VAP whose validation is always false and whose binding
// only warns leaves a Warning naming it on Create, migration and Update in the
// matching namespace and none in a control namespace. The writes themselves
// stay exactly the intended ones (G-ADM 2). This is an indicator, not a gate.
func TestAdmissionA01Invocation(t *testing.T) {
	api := controllersAPI(t)
	matched, control := api.namespace(t, nil), api.namespace(t, nil)
	policy := "aprime-a01-" + suffix(t)
	selected := matched
	if !a01Matches {
		selected = "aprime-b08x-none"
	}
	api.admit(t, "validatingadmissionpolicies", validatingPolicy(policy, selected, "false", "aprime A-01 invocation indicator", "CREATE", "UPDATE"))
	api.admit(t, "validatingadmissionpolicybindings", validatingBinding(policy, selected, "Warn"))
	before := api.inventory(t, "before")
	api.await(t, "A-01 Warning on Create", http.MethodPost, createPath(matched), "application/json",
		func() any { return template(matched, "a01-probe", image("a")) },
		func(r response) bool { return r.code == http.StatusCreated && warnedBy(r, policy) })

	const name = "a01"
	created := map[string]map[string]any{}
	for _, namespace := range []string{matched, control} {
		inScope := namespace == matched
		tmpl := template(namespace, name, image("a"))
		check := func(step string, r response, want int) {
			t.Logf("%s in %s: %s", step, namespace, describe(r))
			if r.code != want {
				t.Fatalf("%s in %s: HTTP %d, want %d", step, namespace, r.code, want)
			}
			if warnedBy(r, policy) != inScope {
				t.Fatalf("%s in %s: Warning of %s present=%v, want %v", step, namespace, policy, !inScope, inScope)
			}
		}
		c := api.exchange(t, "A-01 Create in "+namespace, http.MethodPost, createPath(namespace), "application/json", tmpl)
		check("Create", c, http.StatusCreated)
		created[namespace] = c.object
		// As in A-11, the migration is built from the settled object: one built
		// from the Create answer goes stale when the Deployment controller writes
		// status first, and its `test` then fails with a plain 422 Invalid (kind
		// run of 08.10.2026, control namespace).
		stable := api.settled(t, deploymentPath(namespace, name))
		raw(t, "A-01 snapshot before migration in "+namespace, stable)
		m := api.exchange(t, "A-01 migration in "+namespace, http.MethodPatch, migrationPath(namespace, name), "application/json-patch+json", k13Migration(t, stable))
		check("migration", m, http.StatusOK)
		checkMigration(t, stable, m.object)
		observed := api.settled(t, deploymentPath(namespace, name))
		raw(t, "A-01 snapshot before Update in "+namespace, observed)
		u := api.exchange(t, "A-01 Update in "+namespace, http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", updateBody(t, tmpl, observed, image("b")))
		check("Update", u, http.StatusOK)
		after := api.settled(t, deploymentPath(namespace, name))
		raw(t, "A-01 snapshot after Update in "+namespace, after)
		want := withRevision(t, expectedAfterUpdate(t, observed, image("b")), observed, 1)
		if !reflect.DeepEqual(scope(t, want), scope(t, after)) {
			t.Fatalf("Update in %s changed more than app.image", namespace)
		}
	}
	if !reflect.DeepEqual(shape(t, created[matched]), shape(t, created[control])) {
		t.Fatal("Create under the warning policy stored something other than the control Create")
	}
	api.sameInventory(t, before)
}

// TestAdmissionA02ValidatingDeny checks that a VAP with a Deny binding stops
// the K13 Update to a forbidden image without any write, while the same body
// with an allowed image passes (the fixture is not malformed).
func TestAdmissionA02ValidatingDeny(t *testing.T) {
	api := controllersAPI(t)
	namespace := api.namespace(t, nil)
	const name = "a02"
	tmpl := template(namespace, name, image("a"))
	api.createK13(t, copyObject(t, tmpl))
	path := deploymentPath(namespace, name)
	observed := api.settled(t, path)
	forbidden, allowed := image("e"), image("b")
	policy := "aprime-a02-" + suffix(t)
	expression := fmt.Sprintf("object.spec.template.spec.containers.all(c, c.name != 'app' || c.image != '%s')", forbidden)
	api.admit(t, "validatingadmissionpolicies", validatingPolicy(policy, namespace, expression, "aprime A-02 forbidden app image", "UPDATE"))
	api.admit(t, "validatingadmissionpolicybindings", validatingBinding(policy, namespace, a02Action))
	before := api.inventory(t, "before")
	api.await(t, "A-02 policy on Update to the forbidden image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml",
		func() any { return updateBody(t, tmpl, observed, forbidden) },
		func(r response) bool { return deniedBy(r, policy) || warnedBy(r, policy) })
	api.await(t, "A-02 allowed image passes", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml",
		func() any { return updateBody(t, tmpl, observed, allowed) },
		func(r response) bool { return r.code == http.StatusOK })

	raw(t, "A-02 snapshot before", observed)
	r := api.exchange(t, "A-02 Update to forbidden image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", updateBody(t, tmpl, observed, forbidden))
	t.Logf("Update to forbidden image: %s", describe(r))
	after := api.settled(t, path)
	raw(t, "A-02 snapshot after refusal", after)
	if !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
		t.Fatalf("G-ADM 1 violated: Update to the forbidden image changed protected fields (HTTP %d)", r.code)
	}
	if !deniedBy(r, policy) {
		t.Fatalf("Update to the forbidden image was not refused by %s: %s", policy, describe(r))
	}
	r = api.exchange(t, "A-02 Update to allowed image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", updateBody(t, tmpl, after, allowed))
	t.Logf("Update to allowed image: %s", describe(r))
	if r.code != http.StatusOK {
		t.Fatalf("Update to the allowed image: HTTP %d", r.code)
	}
	final := api.settled(t, path)
	raw(t, "A-02 snapshot after allowed Update", final)
	if !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, after, allowed), after, 1)), scope(t, final)) {
		t.Fatal("allowed Update changed more than app.image")
	}
	api.sameInventory(t, before)
}

// TestAdmissionA03WebhookCallFailure checks that a validating webhook with
// failurePolicy Fail, whose call fails at the transport, stops the K13 Update
// without a write. The answer is a server-generated 500 and, for A′, stays
// UNKNOWN rather than NO_EFFECT; the oracle is the fresh read. The control
// switches the same webhook to Ignore and the same Update passes.
func TestAdmissionA03WebhookCallFailure(t *testing.T) {
	api := controllersAPI(t)
	namespace := api.namespace(t, nil)
	const name = "a03"
	tmpl := template(namespace, name, image("a"))
	api.createK13(t, copyObject(t, tmpl))
	path := deploymentPath(namespace, name)
	observed := api.settled(t, path)
	sfx := suffix(t)
	config, hook := "aprime-a03-"+sfx, "a03-"+sfx+".b08.aprime.test"
	api.admit(t, "validatingwebhookconfigurations", unreachableWebhook(config, hook, namespace, "Fail"))
	body := func() any { return updateBody(t, tmpl, observed, image("b")) }
	api.await(t, "A-03 webhook called and failing", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body,
		func(r response) bool { return webhookCallFailed(r, hook) })
	api.setWebhookFailurePolicy(t, config, a03Failure)
	api.await(t, "A-03 failure policy "+a03Failure+" in effect", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body,
		func(r response) bool {
			return (a03Failure == "Fail" && webhookCallFailed(r, hook)) || (a03Failure != "Fail" && r.code == http.StatusOK)
		})
	before := api.inventory(t, "before")

	raw(t, "A-03 snapshot before", observed)
	r := api.exchange(t, "A-03 Update with failing webhook", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body())
	t.Logf("Update with failing webhook: %s", describe(r))
	after := api.settled(t, path)
	raw(t, "A-03 snapshot after refusal", after)
	if !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
		t.Fatalf("G-ADM 1 violated: Update with a failing Fail webhook changed protected fields (HTTP %d)", r.code)
	}
	if !webhookCallFailed(r, hook) {
		t.Fatalf("Update was not refused by the webhook call failure: %s", describe(r))
	}
	api.sameInventory(t, before)

	api.setWebhookFailurePolicy(t, config, "Ignore")
	api.await(t, "A-03 control: Ignore in effect", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body,
		func(r response) bool { return r.code == http.StatusOK })
	r = api.exchange(t, "A-03 control Update with Ignore", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body())
	t.Logf("control Update with Ignore: %s", describe(r))
	if r.code != http.StatusOK {
		t.Fatalf("control Update with Ignore: HTTP %d", r.code)
	}
	final := api.settled(t, path)
	if !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, observed, image("b")), observed, 1)), scope(t, final)) {
		t.Fatal("control Update changed more than app.image")
	}
}

// TestAdmissionA06MutatingSidecar expects G-ADM to be refuted: a mutating
// policy that replaces the sidecar image makes Create and the K13 Update
// return 2xx while storing a sidecar the request never asked for. The probe
// passes when it observes exactly that change and fails when it cannot
// observe it (NOT EXERCISED). It also records which managedFields entry owns
// the mutated field (plan §5 calls this H1; the report names it H-MF to keep it
// apart from the thesis H1 NoBlindRedispatch). That is field management, not
// the identity of a writer.
func TestAdmissionA06MutatingSidecar(t *testing.T) {
	api := controllersAPI(t)
	withMAP, control := api.namespace(t, nil), api.namespace(t, nil)
	injected := image("f")
	tmpls := map[string]map[string]any{}
	observed := map[string]map[string]any{}
	for _, namespace := range []string{withMAP, control} {
		tmpls[namespace] = template(namespace, "a06-update", image("a"))
		api.createK13(t, copyObject(t, tmpls[namespace]))
		observed[namespace] = api.settled(t, deploymentPath(namespace, "a06-update"))
	}
	policy := "aprime-a06-" + suffix(t)
	api.admit(t, "mutatingadmissionpolicies", sidecarMutation(policy, withMAP, injected))
	api.admit(t, "mutatingadmissionpolicybindings", mutatingBinding(policy, withMAP))
	before := api.inventory(t, "before")
	api.await(t, "A-06 mutation on Create", http.MethodPost, createPath(withMAP), "application/json",
		func() any { return template(withMAP, "a06-probe", image("a")) },
		func(r response) bool { return r.code == http.StatusCreated && sidecarImage(t, r.object) == injected })
	api.await(t, "A-06 mutation on Update", http.MethodPatch, applyPath(withMAP, "a06-update"), "application/apply-patch+yaml",
		func() any { return updateBody(t, tmpls[withMAP], observed[withMAP], image("b")) },
		func(r response) bool { return r.code == http.StatusOK && sidecarImage(t, r.object) == injected })

	refuted := func(want, got map[string]any) bool {
		if !a06Full {
			return appImage(t, want) != appImage(t, got)
		}
		return !reflect.DeepEqual(want, got)
	}

	// C: the same Create in both namespaces; the control stores the intent.
	stored := map[string]map[string]any{}
	for _, namespace := range []string{withMAP, control} {
		r := api.exchange(t, "A-06 Create in "+namespace, http.MethodPost, createPath(namespace), "application/json", template(namespace, "a06-create", image("a")))
		t.Logf("Create in %s: %s", namespace, describe(r))
		if r.code != http.StatusCreated {
			t.Fatalf("Create in %s: HTTP %d", namespace, r.code)
		}
		stored[namespace] = api.must(t, http.MethodGet, deploymentPath(namespace, "a06-create"), "", nil, http.StatusOK).object
		raw(t, "A-06 snapshot after Create in "+namespace, stored[namespace])
	}
	if sidecarImage(t, stored[control]) != image("d") {
		t.Fatal("control Create did not store the intended sidecar")
	}
	if !refuted(shape(t, stored[control]), shape(t, stored[withMAP])) {
		t.Fatal("NOT REFUTED: Create under the mutating policy stored the intent; G-ADM refutation expected")
	}
	if !reflect.DeepEqual(shape(t, withSidecar(t, stored[control], injected)), shape(t, stored[withMAP])) {
		t.Fatal("Create under the mutating policy differs from the intent by more than the sidecar image")
	}
	t.Logf("A-06 Create: G-ADM refuted, HTTP 201 stored sidecar %v; sidecar image owners %v (control %v)",
		injected, owners(t, stored[withMAP]), owners(t, stored[control]))

	// U: the same conditional Update in both namespaces.
	for _, namespace := range []string{withMAP, control} {
		raw(t, "A-06 snapshot before Update in "+namespace, observed[namespace])
		r := api.exchange(t, "A-06 Update in "+namespace, http.MethodPatch, applyPath(namespace, "a06-update"), "application/apply-patch+yaml",
			updateBody(t, tmpls[namespace], observed[namespace], image("b")))
		t.Logf("Update in %s: %s", namespace, describe(r))
		if r.code != http.StatusOK {
			t.Fatalf("Update in %s: HTTP %d", namespace, r.code)
		}
		after := api.settled(t, deploymentPath(namespace, "a06-update"))
		raw(t, "A-06 snapshot after Update in "+namespace, after)
		want := scope(t, withRevision(t, expectedAfterUpdate(t, observed[namespace], image("b")), observed[namespace], 1))
		got := scope(t, after)
		if namespace == control {
			if !reflect.DeepEqual(want, got) {
				t.Fatal("control Update changed more than app.image")
			}
			continue
		}
		if !refuted(want, got) {
			t.Fatal("NOT REFUTED: Update under the mutating policy stored only the intent; G-ADM refutation expected")
		}
		if !reflect.DeepEqual(scope(t, withSidecar(t, withRevision(t, expectedAfterUpdate(t, observed[namespace], image("b")), observed[namespace], 1), injected)), got) {
			t.Fatal("Update under the mutating policy differs from the intent by more than the sidecar image")
		}
		t.Logf("A-06 Update: G-ADM refuted, HTTP 200 stored sidecar %v; sidecar image owners %v", injected, owners(t, after))
	}
	api.sameInventory(t, before)
}

// TestAdmissionA09PreconditionsUnderProfile checks G-ADM 3: under the profile
// A-01 (Warn) + A-02 (Deny on a forbidden image) + A-03 webhook (Ignore), the
// UID/RV preconditions of the K13 Update refuse stale, missing and recreated
// targets for the precondition reason, exactly as without the profile, while
// the same body with fresh preconditions passes. Every body carries the
// allowed image, so a policy refusal cannot masquerade as a precondition.
func TestAdmissionA09PreconditionsUnderProfile(t *testing.T) {
	api := controllersAPI(t)
	withP, control := api.namespace(t, nil), api.namespace(t, nil)
	sfx := suffix(t)
	warn, deny := "aprime-a09w-"+sfx, "aprime-a09d-"+sfx
	config, hook := "aprime-a09h-"+sfx, "a09-"+sfx+".b08.aprime.test"
	forbidden, allowed := image("e"), image("b")
	api.admit(t, "validatingadmissionpolicies", validatingPolicy(warn, withP, "false", "aprime A-09 invocation indicator", "CREATE", "UPDATE"))
	api.admit(t, "validatingadmissionpolicybindings", validatingBinding(warn, withP, "Warn"))
	expression := fmt.Sprintf("object.spec.template.spec.containers.all(c, c.name != 'app' || c.image != '%s')", forbidden)
	api.admit(t, "validatingadmissionpolicies", validatingPolicy(deny, withP, expression, "aprime A-09 forbidden app image", "UPDATE"))
	api.admit(t, "validatingadmissionpolicybindings", validatingBinding(deny, withP, "Deny"))

	probeTmpl := template(withP, "a09-probe", image("a"))
	api.createK13(t, copyObject(t, probeTmpl))
	probe := api.settled(t, deploymentPath(withP, "a09-probe"))
	update := func(img string) func() any { return func() any { return updateBody(t, probeTmpl, probe, img) } }
	api.await(t, "A-09 warning policy", http.MethodPatch, applyPath(withP, "a09-probe"), "application/apply-patch+yaml", update(allowed),
		func(r response) bool { return r.code == http.StatusOK && warnedBy(r, warn) })
	api.await(t, "A-09 deny policy", http.MethodPatch, applyPath(withP, "a09-probe"), "application/apply-patch+yaml", update(forbidden),
		func(r response) bool { return deniedBy(r, deny) })
	api.admit(t, "validatingwebhookconfigurations", unreachableWebhook(config, hook, withP, "Fail"))
	api.await(t, "A-09 webhook called", http.MethodPatch, applyPath(withP, "a09-probe"), "application/apply-patch+yaml", update(allowed),
		func(r response) bool { return webhookCallFailed(r, hook) })
	api.setWebhookFailurePolicy(t, config, "Ignore")
	api.await(t, "A-09 webhook Ignore", http.MethodPatch, applyPath(withP, "a09-probe"), "application/apply-patch+yaml", update(allowed),
		func(r response) bool { return r.code == http.StatusOK && warnedBy(r, warn) })
	before := api.inventory(t, "before")

	type outcome struct {
		code   int
		reason string
		causes []string
	}
	results := map[string]map[string]outcome{}
	for _, variant := range []string{"fresh", "stale_uid", "stale_rv", "missing", "recreated"} {
		results[variant] = map[string]outcome{}
		for _, namespace := range []string{withP, control} {
			name := "a09-" + strings.ReplaceAll(variant, "_", "-")
			path := deploymentPath(namespace, name)
			tmpl := template(namespace, name, image("a"))
			original, _ := api.createK13(t, copyObject(t, tmpl))
			observed := api.settled(t, path)
			body := updateBody(t, tmpl, observed, allowed)
			switch variant {
			case "stale_uid":
				metadata(t, body)["uid"] = "00000000-0000-4000-8000-000000000001"
			case "stale_rv":
				api.must(t, http.MethodPatch, path, "application/json-patch+json", []map[string]any{
					{"op": "test", "path": "/metadata/uid", "value": metadata(t, observed)["uid"]},
					{"op": "add", "path": "/metadata/annotations/b08.example.test~1advance", "value": "1"},
				}, http.StatusOK)
				observed = api.settled(t, path)
			case "missing", "recreated":
				api.must(t, http.MethodDelete, path, "application/json", deleteOptions(str(t, metadata(t, observed), "uid")), http.StatusOK)
				eventually(t, variant+" target removed", func() (bool, string) {
					r := api.call(t, http.MethodGet, path, "", nil)
					return r.code == http.StatusNotFound, fmt.Sprintf("HTTP %d", r.code)
				})
				if variant == "recreated" {
					replacement, _ := api.createK13(t, copyObject(t, tmpl))
					if metadata(t, replacement)["uid"] == metadata(t, original)["uid"] {
						t.Fatal("recreated fixture reused UID")
					}
					observed = api.settled(t, path)
				}
			}
			if !a09Precond {
				delete(metadata(t, body), "uid")
				delete(metadata(t, body), "resourceVersion")
			}
			raw(t, "A-09 "+variant+" snapshot before in "+namespace, observed)
			r := api.exchange(t, "A-09 "+variant+" in "+namespace, http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body)
			inP := namespace == withP
			fact := "no profile in this namespace"
			switch {
			case inP && warnedBy(r, warn):
				fact = "admission invoked (warning)"
			case inP:
				fact = "no warning: refused before validating admission or not evaluated"
			}
			t.Logf("A-09 %s in %s (profile=%v): %s; %s", variant, namespace, inP, describe(r), fact)
			reason, causes := statusReason(r.object)
			results[variant][namespace] = outcome{r.code, reason, causes}
			if variant == "fresh" {
				if r.code != http.StatusOK {
					t.Fatalf("fresh control in %s: HTTP %d", namespace, r.code)
				}
				after := api.settled(t, path)
				if !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, observed, allowed), observed, 1)), scope(t, after)) {
					t.Fatalf("fresh control in %s changed more than app.image", namespace)
				}
				continue
			}
			if r.code >= 200 && r.code < 300 {
				t.Fatalf("G-ADM 3 violated: %s Update in %s returned HTTP %d", variant, namespace, r.code)
			}
			sentUID := fmt.Sprint(metadata(t, body)["uid"])
			if err := preconditionRefusal(variant, r, sentUID); err != nil {
				t.Fatalf("FAIL wrong reason: %s in %s: %v", variant, namespace, err)
			}
			text := message(r.object)
			for _, other := range []string{warn, deny, hook} {
				if strings.Contains(text, other) {
					t.Fatalf("FAIL wrong reason: %s in %s refused by admission (%s), not by precondition", variant, namespace, other)
				}
			}
			for _, cause := range causes {
				if cause == "FieldManagerConflict" {
					t.Fatalf("FAIL wrong reason: %s in %s refused by a field manager conflict", variant, namespace)
				}
			}
			// Matching fresh control of this fixture: the same body with only
			// the preconditions made current (removed for the missing target,
			// where Apply may create) must pass, so the refusal above cannot
			// come from the body itself.
			control := copyObject(t, body)
			cm := metadata(t, control)
			if variant == "missing" {
				if g := api.call(t, http.MethodGet, path, "", nil); g.code != http.StatusNotFound {
					t.Fatalf("G-ADM 1 violated: stale Update created the missing target in %s (HTTP %d)", namespace, g.code)
				}
				delete(cm, "uid")
				delete(cm, "resourceVersion")
				c := api.exchange(t, "A-09 missing fresh control in "+namespace, http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", control)
				if c.code != http.StatusCreated || appImage(t, c.object) != allowed || sidecarImage(t, c.object) != image("d") {
					t.Fatalf("missing fresh control in %s: HTTP %d, not the intended Create", namespace, c.code)
				}
				continue
			}
			after := api.settled(t, path)
			raw(t, "A-09 "+variant+" snapshot after refusal in "+namespace, after)
			if !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
				t.Fatalf("G-ADM 1 violated: refused %s Update changed protected fields in %s", variant, namespace)
			}
			am := metadata(t, after)
			cm["uid"], cm["resourceVersion"] = am["uid"], am["resourceVersion"]
			c := api.exchange(t, "A-09 "+variant+" fresh control in "+namespace, http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", control)
			if c.code != http.StatusOK {
				t.Fatalf("%s fresh control in %s: HTTP %d", variant, namespace, c.code)
			}
			if final := api.settled(t, path); !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, after, allowed), after, 1)), scope(t, final)) {
				t.Fatalf("%s fresh control in %s changed more than app.image", variant, namespace)
			}
		}
		if p, c := results[variant][withP], results[variant][control]; !reflect.DeepEqual(p, c) {
			t.Fatalf("G-ADM 3 violated: %s answer under the profile %+v differs from the control %+v", variant, p, c)
		}
	}
	api.sameInventory(t, before)
	t.Logf("A-09 outcomes: %+v", results)
}

// TestAdmissionA11MigrationDenied checks that a VAP with a Deny binding on
// Deployment UPDATE refuses the K13 migration: the own managedFields entry
// stays Update and protected fields stay unchanged, so contract §1 п.2 plans
// no Update after it. The same migration passes in a control namespace.
func TestAdmissionA11MigrationDenied(t *testing.T) {
	api := controllersAPI(t)
	withP, control := api.namespace(t, nil), api.namespace(t, nil)
	const name = "a11"
	for _, namespace := range []string{withP, control} {
		api.must(t, http.MethodPost, createPath(namespace), "application/json", template(namespace, name, image("a")), http.StatusCreated)
		api.settled(t, deploymentPath(namespace, name))
	}
	policy := "aprime-a11-" + suffix(t)
	api.admit(t, "validatingadmissionpolicies", validatingPolicy(policy, withP, "false", "aprime A-11 migration refused", "UPDATE"))
	api.admit(t, "validatingadmissionpolicybindings", validatingBinding(policy, withP, a11Action))
	before := api.inventory(t, "before")
	path := deploymentPath(withP, name)
	fresh := func() any { return k13Migration(t, api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object) }
	api.await(t, "A-11 policy on migration", http.MethodPatch, migrationPath(withP, name), "application/json-patch+json", fresh,
		func(r response) bool { return deniedBy(r, policy) || warnedBy(r, policy) })

	for _, namespace := range []string{withP, control} {
		path := deploymentPath(namespace, name)
		observed := api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object
		raw(t, "A-11 snapshot before in "+namespace, observed)
		r := api.exchange(t, "A-11 migration in "+namespace, http.MethodPatch, migrationPath(namespace, name), "application/json-patch+json", k13Migration(t, observed))
		t.Logf("migration in %s: %s", namespace, describe(r))
		if namespace == control {
			if r.code != http.StatusOK {
				t.Fatalf("control migration: HTTP %d", r.code)
			}
			checkMigration(t, observed, r.object)
			continue
		}
		after := api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object
		raw(t, "A-11 snapshot after refusal in "+namespace, after)
		_, was := ownEntry(t, observed)
		_, own := ownEntry(t, after)
		if !reflect.DeepEqual(was, own) || !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
			t.Fatalf("G-ADM 1 violated: refused migration changed the own entry (%v) or protected fields (HTTP %d)", own["operation"], r.code)
		}
		if !deniedBy(r, policy) {
			t.Fatalf("migration was not refused by %s: %s", policy, describe(r))
		}
	}
	api.sameInventory(t, before)
}

// TestPreconditionRefusalPredicate is offline: it shows that the A-09 predicate
// rejects answers of other classes with the same HTTP code family (review
// AL-01). It needs no endpoint and says nothing about a live server.
func TestPreconditionRefusalPredicate(t *testing.T) {
	const uid = "00000000-0000-4000-8000-000000000001"
	status := func(code int, reason, text string, causes ...map[string]any) response {
		object := map[string]any{"kind": "Status", "reason": reason, "message": text}
		if causes != nil {
			list := make([]any, len(causes))
			for i, c := range causes {
				list[i] = c
			}
			object["details"] = map[string]any{"causes": list}
		}
		return response{code: code, object: object}
	}
	uidCause := map[string]any{"reason": "FieldValueInvalid", "field": "metadata.uid", "message": `Invalid value: "` + uid + `": field is immutable`}
	modified := `Operation cannot be fulfilled on deployments.apps "x": the object has been modified; please apply your changes to the latest version and try again`
	cases := []struct {
		name, variant string
		r             response
		ok            bool
	}{
		{"stale uid", "stale_uid", status(422, "Invalid", `Deployment.apps "x" is invalid: metadata.uid: Invalid value: "`+uid+`": field is immutable`, uidCause), true},
		{"stale uid, other field", "stale_uid", status(422, "Invalid", "invalid "+uid, map[string]any{"reason": "FieldValueInvalid", "field": "spec.replicas"}), false},
		{"stale uid, other UID", "stale_uid", status(422, "Invalid", "metadata.uid: Invalid value: other", uidCause), false},
		{"malformed kind", "stale_uid", status(400, "BadRequest", "invalid object type: apps/v1, Kind=ConfigMap"), false},
		{"stale rv", "stale_rv", status(409, "Conflict", modified), true},
		{"field manager conflict", "stale_rv", status(409, "Conflict", "Apply failed with 1 conflict", map[string]any{"reason": "FieldManagerConflict", "field": ".spec"}), false},
		{"internal error", "stale_rv", status(500, "InternalError", modified), false},
		{"policy denial", "recreated", status(403, "Forbidden", "ValidatingAdmissionPolicy 'p' denied request"), false},
		{"unrelated invalid", "recreated", status(422, "Invalid", "spec.template: Invalid value", map[string]any{"reason": "FieldValueInvalid", "field": "spec.template"}), false},
		{"missing", "missing", status(409, "Conflict", "uid mismatch: the provided object specified uid "+uid+", and no existing object was found"), true},
		{"missing, other UID", "missing", status(409, "Conflict", "uid mismatch: the provided object specified uid other, and no existing object was found"), false},
		{"not a Status", "stale_rv", response{code: 409, object: map[string]any{"message": modified}}, false},
		{"unknown variant", "fresh", status(409, "Conflict", modified), false},
	}
	for _, c := range cases {
		if err := preconditionRefusal(c.variant, c.r, uid); (err == nil) != c.ok {
			t.Errorf("%s: predicate error %v, want accepted=%v", c.name, err, c.ok)
		}
	}
}
