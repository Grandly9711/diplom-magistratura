//go:build b08

package b08ext_test

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"reflect"
	"strings"
	"testing"
	"time"
)

// The probes in this file need running controllers (kube-controller-manager,
// scheduler, kubelet), for example scripts/b08-kind-stand.sh. On the bare
// stand they would only time out, so they require APRIME_B08_CONTROLLERS=true
// in addition to the usual opt-ins and are skipped otherwise; a skip is not
// evidence.

const controllerTimeout = 120 * time.Second

func controllersAPI(t *testing.T) *probeAPI {
	t.Helper()
	if os.Getenv("APRIME_B08_CONTROLLERS") != "true" {
		t.Skip("B08 CONTROLLERS NOT RUN: set APRIME_B08_CONTROLLERS=true for a disposable cluster with controllers")
	}
	return newAPI(t)
}

// eventually polls check until it reports done or the deadline passes; the
// last observation is part of the failure so a timeout stays diagnosable.
func eventually(t *testing.T, what string, check func() (bool, string)) {
	t.Helper()
	deadline := time.Now().Add(controllerTimeout)
	last := ""
	for {
		done, observed := check()
		if done {
			t.Logf("%s: %s", what, observed)
			return
		}
		last = observed
		if time.Now().After(deadline) {
			t.Fatalf("%s: not reached after %s; last observation: %s", what, controllerTimeout, last)
		}
		time.Sleep(500 * time.Millisecond)
	}
}

// ownedBy lists objects at listPath whose controller ownerReference has uid.
func (api *probeAPI) ownedBy(t *testing.T, listPath, uid string) []map[string]any {
	t.Helper()
	list := api.must(t, http.MethodGet, listPath, "", nil, http.StatusOK).object
	items, _ := list["items"].([]any)
	var out []map[string]any
	for _, item := range items {
		object, _ := item.(map[string]any)
		refs, _ := metadata(t, object)["ownerReferences"].([]any)
		for _, ref := range refs {
			if r, _ := ref.(map[string]any); r["uid"] == uid && r["controller"] == true {
				out = append(out, object)
			}
		}
	}
	return out
}

// settled returns the Deployment at path once the Deployment controller has
// stopped writing to it: observedGeneration caught up, the revision annotation
// is set and two reads one second apart see the same resourceVersion. Without
// APRIME_B08_CONTROLLERS=true nothing else writes, so it is a plain GET.
func (api *probeAPI) settled(t *testing.T, path string) map[string]any {
	t.Helper()
	get := func() map[string]any { return api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object }
	if os.Getenv("APRIME_B08_CONTROLLERS") != "true" {
		return get()
	}
	var out map[string]any
	eventually(t, "Deployment controller settled", func() (bool, string) {
		first := get()
		m := metadata(t, first)
		status, _ := first["status"].(map[string]any)
		annotations, _ := m["annotations"].(map[string]any)
		if fmt.Sprint(status["observedGeneration"]) != fmt.Sprint(m["generation"]) || annotations["deployment.kubernetes.io/revision"] == nil {
			return false, fmt.Sprintf("generation=%v observedGeneration=%v", m["generation"], status["observedGeneration"])
		}
		time.Sleep(time.Second)
		out = get()
		rv := metadata(t, out)["resourceVersion"]
		return rv == m["resourceVersion"], fmt.Sprintf("resourceVersion %v -> %v", m["resourceVersion"], rv)
	})
	return out
}

// controllerScope is scope without the revision annotation, which the
// Deployment controller (not an Update) raises after every template change.
// Only that one key is dropped, and from both sides of a comparison. When it
// was the only annotation, the remainder counts as no annotations, the same as
// on an object the controller has not reached yet (review WD-01). Without
// APRIME_B08_CONTROLLERS=true nothing writes that annotation, so it is scope.
func controllerScope(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	p := scope(t, copyObject(t, object))
	if os.Getenv("APRIME_B08_CONTROLLERS") != "true" {
		return p
	}
	if annotations, ok := p["annotations"].(map[string]any); ok {
		delete(annotations, "deployment.kubernetes.io/revision")
		if len(annotations) == 0 {
			p["annotations"] = nil
		}
	}
	return p
}

// writtenDiff compares a GET right after a write with the object that write
// returned and returns "" when it is still that object. Without
// APRIME_B08_CONTROLLERS=true nothing else writes, so the protected fields,
// resourceVersion included, must be equal. With controllers the Deployment
// controller may already have written status and the revision annotation,
// which moves resourceVersion: then controllerScope and our own managedFields
// entry must be equal and every other entry must be kube-controller-manager's.
// That manager name is a label the server records, not an authenticated
// author. Otherwise it returns both sides of the comparison for the failure
// message. TestWrittenDiffOracle checks both branches offline.
func writtenDiff(t *testing.T, written, after map[string]any) string {
	t.Helper()
	show := func(v any) string {
		b, err := json.Marshal(v)
		if err != nil {
			t.Fatalf("marshal diff side: %v", err)
		}
		return string(b)
	}
	if os.Getenv("APRIME_B08_CONTROLLERS") != "true" {
		w, a := protected(t, written), protected(t, after)
		if reflect.DeepEqual(w, a) {
			return ""
		}
		return fmt.Sprintf("written %s, after %s", show(w), show(a))
	}
	w, a := controllerScope(t, written), controllerScope(t, after)
	_, was := ownEntry(t, written)
	_, own := ownEntry(t, after)
	var foreign []any
	for _, item := range otherEntries(t, after) {
		if entry, _ := item.(map[string]any); entry["manager"] != "kube-controller-manager" {
			foreign = append(foreign, item)
		}
	}
	if reflect.DeepEqual(w, a) && reflect.DeepEqual(was, own) && len(foreign) == 0 {
		return ""
	}
	return fmt.Sprintf("written %s own entry %s, after %s own entry %s, resourceVersion %v -> %v, foreign entries %s",
		show(w), show(was), show(a), show(own), metadata(t, written)["resourceVersion"], metadata(t, after)["resourceVersion"], show(foreign))
}

// restrictedTemplate is the B08 template with the securityContext fields the
// "restricted" Pod Security profile requires; nothing else differs.
func restrictedTemplate(namespace, name, appImage string) map[string]any {
	body := template(namespace, name, appImage)
	podSpec := body["spec"].(map[string]any)["template"].(map[string]any)["spec"].(map[string]any)
	podSpec["securityContext"] = map[string]any{"runAsNonRoot": true, "seccompProfile": map[string]any{"type": "RuntimeDefault"}}
	for _, item := range podSpec["containers"].([]any) {
		item.(map[string]any)["securityContext"] = map[string]any{
			"allowPrivilegeEscalation": false,
			"capabilities":             map[string]any{"drop": []any{"ALL"}},
		}
	}
	return body
}

func replicaFailure(rs map[string]any) string {
	status, _ := rs["status"].(map[string]any)
	conditions, _ := status["conditions"].([]any)
	for _, item := range conditions {
		if c, _ := item.(map[string]any); c["type"] == "ReplicaFailure" && c["status"] == "True" {
			return fmt.Sprintf("%v: %v", c["reason"], c["message"])
		}
	}
	return ""
}

// TestReplicaSetPodSecurity closes the gap TestPodSecurityRestricted leaves on
// the bare stand: a Deployment whose template violates the namespace's
// "restricted" profile is accepted, but the ReplicaSet controller's Pod Create
// is rejected, so no Pod exists and the failure is visible only as a
// ReplicaSet condition. The restricted control template does get a Pod.
func TestReplicaSetPodSecurity(t *testing.T) {
	api := controllersAPI(t)
	namespace := api.namespace(t, map[string]any{
		"pod-security.kubernetes.io/enforce":         "restricted",
		"pod-security.kubernetes.io/enforce-version": "latest",
	})
	deployments := "/apis/apps/v1/namespaces/" + namespace + "/deployments?fieldManager=" + fieldManager
	replicaSets := "/apis/apps/v1/namespaces/" + namespace + "/replicasets"
	pods := "/api/v1/namespaces/" + namespace + "/pods"

	bad := api.must(t, http.MethodPost, deployments, "application/json", template(namespace, "unrestricted", image("a")), http.StatusCreated)
	t.Logf("unrestricted Deployment accepted, warnings: %v", bad.warning)
	var badRS map[string]any
	eventually(t, "ReplicaSet of unrestricted Deployment reports FailedCreate by PodSecurity", func() (bool, string) {
		owned := api.ownedBy(t, replicaSets, str(t, metadata(t, bad.object), "uid"))
		if len(owned) != 1 {
			return false, fmt.Sprintf("%d owned ReplicaSets", len(owned))
		}
		badRS = owned[0]
		failure := replicaFailure(badRS)
		return strings.HasPrefix(failure, "FailedCreate: ") && strings.Contains(failure, "violates PodSecurity"), "condition " + failure
	})
	if got := api.ownedBy(t, pods, str(t, metadata(t, badRS), "uid")); len(got) != 0 {
		t.Fatalf("PodSecurity rejected the ReplicaSet's Create, yet %d Pods exist", len(got))
	}

	good := api.must(t, http.MethodPost, deployments, "application/json", restrictedTemplate(namespace, "restricted", image("a")), http.StatusCreated)
	if len(good.warning) != 0 {
		t.Fatalf("restricted control template produced warnings: %v", good.warning)
	}
	eventually(t, "restricted Deployment gets a Pod from its ReplicaSet", func() (bool, string) {
		owned := api.ownedBy(t, replicaSets, str(t, metadata(t, good.object), "uid"))
		if len(owned) != 1 {
			return false, fmt.Sprintf("%d owned ReplicaSets", len(owned))
		}
		if failure := replicaFailure(owned[0]); failure != "" {
			t.Fatalf("restricted control ReplicaSet failed: %s", failure)
		}
		got := api.ownedBy(t, pods, str(t, metadata(t, owned[0]), "uid"))
		return len(got) == 1, fmt.Sprintf("%d Pods", len(got))
	})
}

// scaleOwner returns the manager of a foreign scale-subresource entry that owns
// f:spec/f:replicas, or "" if there is none. Our own entry never qualifies.
func scaleOwner(t *testing.T, object map[string]any) string {
	t.Helper()
	fields, _ := metadata(t, object)["managedFields"].([]any)
	for _, item := range fields {
		entry, _ := item.(map[string]any)
		if entry["manager"] == fieldManager || entry["subresource"] != "scale" {
			continue
		}
		v1, _ := entry["fieldsV1"].(map[string]any)
		if spec, ok := v1["f:spec"].(map[string]any); ok {
			if _, owned := spec["f:replicas"]; owned {
				manager, _ := entry["manager"].(string)
				return manager
			}
		}
	}
	return ""
}

func ownsReplicas(t *testing.T, object map[string]any) bool {
	t.Helper()
	fields, _ := metadata(t, object)["managedFields"].([]any)
	for _, item := range fields {
		entry, _ := item.(map[string]any)
		if entry["manager"] != fieldManager {
			continue
		}
		v1, _ := entry["fieldsV1"].(map[string]any)
		if spec, ok := v1["f:spec"].(map[string]any); ok {
			if _, owned := spec["f:replicas"]; owned {
				return true
			}
		}
	}
	return false
}

func replicas(t *testing.T, object map[string]any) string {
	t.Helper()
	return fmt.Sprint(objectField(t, object, "spec")["replicas"])
}

// applyFresh sends one Apply built from a fresh GET. A plain RV Conflict
// without causes means a controller (status writer) moved RV between GET and
// Apply; that precondition failure wrote nothing, so the probe re-reads and
// rebuilds, up to a bound, and reports how often it happened. Any other
// answer is returned with the observation it was built from.
func (api *probeAPI) applyFresh(t *testing.T, namespace, name string, build func(observed map[string]any) map[string]any) (response, map[string]any) {
	t.Helper()
	for attempt := 1; attempt <= 10; attempt++ {
		observed := api.must(t, http.MethodGet, deploymentPath(namespace, name), "", nil, http.StatusOK).object
		r := api.call(t, http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", build(observed))
		if reason, causes := statusReason(r.object); r.code == http.StatusConflict && reason == "Conflict" && len(causes) == 0 {
			t.Logf("Apply attempt %d: RV precondition Conflict from a concurrent writer, re-reading", attempt)
			continue
		}
		return r, observed
	}
	t.Fatal("RV moved under every one of 10 Apply attempts")
	return response{}, nil
}

// TestHPAKeepsReplicasAcrossK13Update replaces the simulated scale of the bare
// stand with the real HPA controller. Without metrics-server the HPA still
// raises replicas to minReplicas through the scale subresource.
//
// Observed on v1.37 and pinned here: after K13 nobody owns spec.replicas, and
// a scale-subresource write changes the value without creating an owner
// (ScaleHandler only moves existing ownership). Hence the contract §1 Update,
// which omits replicas, keeps the HPA's value; but an Update that wrongly
// includes replicas is NOT rejected with FieldManagerConflict: it returns 200
// and overwrites the HPA's value until the next HPA sync. Omitting replicas is
// therefore the only protection after K13, not a server-side conflict.
func TestHPAKeepsReplicasAcrossK13Update(t *testing.T) {
	api := controllersAPI(t)
	namespace := api.namespace(t, nil)
	name := "hpa"
	tmpl := template(namespace, name, image("a"))
	api.createK13(t, tmpl)

	api.must(t, http.MethodPost, "/apis/autoscaling/v2/namespaces/"+namespace+"/horizontalpodautoscalers", "application/json", map[string]any{
		"apiVersion": "autoscaling/v2", "kind": "HorizontalPodAutoscaler",
		"metadata": map[string]any{"namespace": namespace, "name": name},
		"spec": map[string]any{
			"scaleTargetRef": map[string]any{"apiVersion": "apps/v1", "kind": "Deployment", "name": name},
			"minReplicas":    2, "maxReplicas": 3,
			"metrics": []any{map[string]any{"type": "Resource", "resource": map[string]any{
				"name": "cpu", "target": map[string]any{"type": "Utilization", "averageUtilization": 50}}}},
		},
	}, http.StatusCreated)
	eventually(t, "HPA raises replicas to minReplicas via scale", func() (bool, string) {
		got := api.must(t, http.MethodGet, deploymentPath(namespace, name), "", nil, http.StatusOK).object
		return replicas(t, got) == "2", "replicas=" + replicas(t, got)
	})
	scaled := api.must(t, http.MethodGet, deploymentPath(namespace, name), "", nil, http.StatusOK).object
	if owner := scaleOwner(t, scaled); owner != "" || ownsReplicas(t, scaled) {
		t.Fatalf("after HPA scale: scale owner=%q executor owns replicas=%v; want replicas unowned (v1.37 observation)", owner, ownsReplicas(t, scaled))
	}

	updated, observed := api.applyFresh(t, namespace, name, func(observed map[string]any) map[string]any {
		return updateBody(t, tmpl, observed, image("b"))
	})
	if updated.code != http.StatusOK {
		t.Fatalf("contract Update: HTTP %d, want 200", updated.code)
	}
	got := api.must(t, http.MethodGet, deploymentPath(namespace, name), "", nil, http.StatusOK).object
	if want := expectedAfterUpdate(t, observed, image("b")); !reflect.DeepEqual(scope(t, want), scope(t, got)) {
		gotJSON, _ := json.Marshal(scope(t, got))
		wantJSON, _ := json.Marshal(scope(t, want))
		t.Fatalf("Update changed more than app.image:\n got %s\nwant %s", gotJSON, wantJSON)
	}
	if replicas(t, got) != "2" || ownsReplicas(t, got) {
		t.Fatalf("after contract Update: replicas=%s executor owns replicas=%v, want 2 and false", replicas(t, got), ownsReplicas(t, got))
	}

	// Hazard pin: a forbidden Update with replicas is accepted after K13.
	withReplicas, _ := api.applyFresh(t, namespace, name, func(observed map[string]any) map[string]any {
		body := updateBody(t, tmpl, observed, image("b"))
		objectField(t, body, "spec")["replicas"] = 1
		return body
	})
	if withReplicas.code != http.StatusOK || replicas(t, withReplicas.object) != "1" {
		reason, causes := statusReason(withReplicas.object)
		t.Fatalf("Update with replicas after K13: HTTP %d reason %q causes %v; the pinned v1.37 behaviour is 200 with replicas=1 — re-check contract §3 replicas row", withReplicas.code, reason, causes)
	}
	t.Logf("Update with replicas=1 after K13 accepted without conflict (hazard)")
	eventually(t, "HPA restores minReplicas after the overwrite", func() (bool, string) {
		got := api.must(t, http.MethodGet, deploymentPath(namespace, name), "", nil, http.StatusOK).object
		return replicas(t, got) == "2", "replicas=" + replicas(t, got)
	})
}

// TestGarbageCollectionOwnerReference shows why contract §3 makes an
// ownerReference on the CR Foreign: when the owner (a ConfigMap stands in for
// the SecureWorkload CR) is deleted, the garbage collector deletes the
// Deployment and, by cascade, its ReplicaSet. A Deployment without that
// reference in the same namespace survives with the same UID.
func TestGarbageCollectionOwnerReference(t *testing.T) {
	api := controllersAPI(t)
	namespace := api.namespace(t, nil)
	deployments := "/apis/apps/v1/namespaces/" + namespace + "/deployments?fieldManager=" + fieldManager
	replicaSets := "/apis/apps/v1/namespaces/" + namespace + "/replicasets"

	owner := api.must(t, http.MethodPost, "/api/v1/namespaces/"+namespace+"/configmaps", "application/json", map[string]any{
		"apiVersion": "v1", "kind": "ConfigMap", "metadata": map[string]any{"namespace": namespace, "name": "owner"},
	}, http.StatusCreated).object
	ownerUID := str(t, metadata(t, owner), "uid")

	owned := template(namespace, "owned", image("a"))
	metadata(t, owned)["ownerReferences"] = []any{map[string]any{"apiVersion": "v1", "kind": "ConfigMap", "name": "owner", "uid": ownerUID}}
	ownedUID := str(t, metadata(t, api.must(t, http.MethodPost, deployments, "application/json", owned, http.StatusCreated).object), "uid")
	freeUID := str(t, metadata(t, api.must(t, http.MethodPost, deployments, "application/json", template(namespace, "free", image("a")), http.StatusCreated).object), "uid")
	eventually(t, "owned Deployment has its ReplicaSet", func() (bool, string) {
		n := len(api.ownedBy(t, replicaSets, ownedUID))
		return n == 1, fmt.Sprintf("%d ReplicaSets", n)
	})

	api.must(t, http.MethodDelete, "/api/v1/namespaces/"+namespace+"/configmaps/owner", "application/json", deleteOptions(ownerUID), http.StatusOK)
	eventually(t, "GC deletes the owned Deployment and its ReplicaSet", func() (bool, string) {
		r := api.call(t, http.MethodGet, deploymentPath(namespace, "owned"), "", nil)
		n := len(api.ownedBy(t, replicaSets, ownedUID))
		return r.code == http.StatusNotFound && n == 0, fmt.Sprintf("Deployment HTTP %d, %d ReplicaSets", r.code, n)
	})
	free := api.must(t, http.MethodGet, deploymentPath(namespace, "free"), "", nil, http.StatusOK).object
	if got := str(t, metadata(t, free), "uid"); got != freeUID {
		t.Fatalf("Deployment without ownerReference changed UID: %s, want %s", got, freeUID)
	}
}
