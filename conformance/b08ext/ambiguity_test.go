//go:build b08

package b08ext_test

import (
	"fmt"
	"net/http"
	"reflect"
	"strconv"
	"testing"
	"time"
)

// The probes in this file cover the remaining wire-level items of the B08
// gate list (draft ADR rev. 3): an Update B whose answer is a server timeout,
// followed by a late A frozen on the same UID/RV; a Delete racing a Create of
// the same name; and more than two senders on one snapshot. They observe the
// API server only. Classifying a timeout as UNKNOWN, holds and same-Effect
// retry rules belong to the future Guard/PEP and store and are not exercised.

// raceWidth is the number of concurrent senders in the wide races.
const raceWidth = 4

// timeouts are the server-side request timeouts cycled through the rounds;
// tiny values make "timed out before" and "timed out after the write" both
// reachable without any fault injection in the server.
var timeouts = []string{"1ms", "2ms", "5ms", "10ms", "20ms"}

func generation(t *testing.T, object map[string]any) int64 {
	t.Helper()
	n, err := strconv.ParseInt(fmt.Sprint(metadata(t, object)["generation"]), 10, 64)
	if err != nil {
		t.Fatalf("object lacks numeric metadata.generation: %v", err)
	}
	return n
}

// controllerScope is scope without the revision annotation, which the
// Deployment controller (not an Update) raises after every template change.
// Only that one key is dropped, and from both sides of a comparison.
func controllerScope(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	p := scope(t, copyObject(t, object))
	if annotations, ok := p["annotations"].(map[string]any); ok {
		delete(annotations, "deployment.kubernetes.io/revision")
	}
	return p
}

func isPlainConflict(r response) bool {
	reason, causes := statusReason(r.object)
	return r.code == http.StatusConflict && reason == "Conflict" && len(causes) == 0
}

// TestTimedOutUpdateThenLateA sends the contract Update B with a server-side
// timeout and, after B's outcome had time to land, the late Update A frozen on
// the same UID/RV. Whatever B answered, the spec must change exactly once
// (generation +1) and end as B's or A's full intended state. A 504 followed by
// a rejected A shows directly that a timeout is not NO_EFFECT.
func TestTimedOutUpdateThenLateA(t *testing.T) {
	api := newAPI(t)
	namespace := api.namespace(t, nil)
	classes := map[string]int{}
	appliedAfterAmbiguity := 0
	for round := range rounds(t) {
		name := fmt.Sprintf("timeout-%03d", round)
		path := deploymentPath(namespace, name)
		tmpl := template(namespace, name, image("a"))
		api.createK13(t, copyObject(t, tmpl))
		observed := api.settled(t, path)
		frozenB := updateBody(t, tmpl, observed, image("b"))
		frozenA := updateBody(t, tmpl, observed, image("c"))
		timeout := timeouts[round%len(timeouts)]

		b, err := api.send(http.MethodPatch, applyPath(namespace, name)+"&timeout="+timeout, "application/apply-patch+yaml", frozenB)
		// kubectl proxy turns an API server stream reset at the deadline into
		// an untyped 500; it is as ambiguous as the typed 504.
		bUntyped := err != nil && b.code == http.StatusInternalServerError
		if err != nil && !bUntyped {
			t.Fatalf("round %d: B unanswered: %v (an unanswered request is not evidence)", round, err)
		}
		bReason, _ := statusReason(b.object)
		bTimedOut := b.code == http.StatusGatewayTimeout && bReason == "Timeout"
		if bUntyped {
			t.Logf("round %d: B (timeout=%s) untyped answer: %v", round, timeout, err)
		} else if b.code != http.StatusOK && !bTimedOut {
			t.Fatalf("round %d: B (timeout=%s) HTTP %d reason %q, want 200, 504 Timeout or untyped proxy 500; body=%s", round, timeout, b.code, bReason, b.raw)
		}
		// The server keeps executing a timed-out write; give it time to land
		// before A, so that "B applied after 504" is observable.
		time.Sleep(time.Second)

		a := api.call(t, http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", frozenA)
		if a.code != http.StatusOK && !isPlainConflict(a) {
			t.Fatalf("round %d: late A HTTP %d, want 200 or plain 409 RV Conflict; body=%s", round, a.code, a.raw)
		}
		if b.code == http.StatusOK && a.code == http.StatusOK {
			t.Fatalf("round %d: B and late A both succeeded on one UID/RV", round)
		}
		final := api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object
		want := image("b")
		if a.code == http.StatusOK {
			want = image("c")
		}
		if !reflect.DeepEqual(controllerScope(t, expectedAfterUpdate(t, observed, want)), controllerScope(t, final)) {
			t.Fatalf("round %d: final state is not exactly one Update to %s: B (timeout=%s) HTTP %d, A HTTP %d, final image %v, generation %d -> %d",
				round, want, timeout, b.code, a.code, appImage(t, final), generation(t, observed), generation(t, final))
		}
		if got, base := generation(t, final), generation(t, observed); got != base+1 {
			t.Fatalf("round %d: generation %d -> %d, want exactly one spec change", round, base, got)
		}
		class := fmt.Sprintf("B %d, A %d", b.code, a.code)
		if bTimedOut || bUntyped {
			label := "B 504"
			if bUntyped {
				label = "B untyped 500"
			}
			if a.code == http.StatusOK {
				class = label + " not applied, A 200"
			} else {
				class = label + " but applied, A 409"
				appliedAfterAmbiguity++
			}
		}
		classes[class]++
	}
	t.Logf("%d rounds, timeouts %v: outcome classes %v", rounds(t), timeouts, classes)
	if appliedAfterAmbiguity == 0 {
		t.Logf("NOTE: no B with a 504 or untyped answer was observed to apply; the 'timeout is not NO_EFFECT' case was not sampled")
	}
}

// TestConcurrentCreateDelete releases a UID-preconditioned Delete of the
// current incarnation and a Create of the same name together. The Delete
// always wins over the old UID; the Create either makes a new incarnation
// (after the Delete) or gets AlreadyExists (before it). It never overwrites
// the old object, and the Delete never removes the new one.
func TestConcurrentCreateDelete(t *testing.T) {
	api := newAPI(t)
	namespace := api.namespace(t, nil)
	collection := "/apis/apps/v1/namespaces/" + namespace + "/deployments?fieldManager=" + fieldManager
	outcomes := map[string]int{}
	for round := range rounds(t) {
		name := fmt.Sprintf("cd-%03d", round)
		path := deploymentPath(namespace, name)
		old := api.must(t, http.MethodPost, collection, "application/json", template(namespace, name, image("a")), http.StatusCreated).object
		oldUID := str(t, metadata(t, old), "uid")
		results, errs := raceRequests(api, []request{
			{http.MethodDelete, path, "application/json", deleteOptions(oldUID)},
			{http.MethodPost, collection, "application/json", template(namespace, name, image("b"))},
		})
		for i, err := range errs {
			if err != nil {
				t.Fatalf("round %d: request %d: %v", round, i, err)
			}
		}
		del, create := results[0], results[1]
		if del.code != http.StatusOK && del.code != http.StatusAccepted {
			t.Fatalf("round %d: Delete of old UID HTTP %d; body=%s", round, del.code, del.raw)
		}
		final := api.call(t, http.MethodGet, path, "", nil)
		switch reason, _ := statusReason(create.object); {
		case create.code == http.StatusCreated:
			newUID := str(t, metadata(t, create.object), "uid")
			if newUID == oldUID {
				t.Fatalf("round %d: Create reused the deleted UID", round)
			}
			if final.code != http.StatusOK || metadata(t, final.object)["uid"] != newUID || appImage(t, final.object) != image("b") {
				t.Fatalf("round %d: after Delete+Create the new incarnation is not intact: HTTP %d", round, final.code)
			}
			outcomes["Delete then Create"]++
		case create.code == http.StatusConflict && reason == "AlreadyExists":
			if final.code != http.StatusNotFound {
				t.Fatalf("round %d: Create lost to the old object, yet the name is not absent after Delete: HTTP %d", round, final.code)
			}
			outcomes["Create AlreadyExists then Delete"]++
		default:
			t.Fatalf("round %d: Create HTTP %d reason %q, want 201 or 409 AlreadyExists; body=%s", round, create.code, reason, create.raw)
		}
	}
	t.Logf("%d Create/Delete rounds: %v", rounds(t), outcomes)
}

func wideImages() []string {
	return []string{image("b"), image("c"), image("e"), image("f")}[:raceWidth]
}

// TestWideConcurrentCreate is TestConcurrentCreate with raceWidth senders:
// one 201, every other answer 409 AlreadyExists, the object is the winner's.
func TestWideConcurrentCreate(t *testing.T) {
	api := newAPI(t)
	namespace := api.namespace(t, nil)
	collection := "/apis/apps/v1/namespaces/" + namespace + "/deployments?fieldManager=" + fieldManager
	wins := make([]int, raceWidth)
	for round := range rounds(t) {
		name := fmt.Sprintf("wide-create-%03d", round)
		var paths []string
		var bodies []any
		for _, img := range wideImages() {
			paths = append(paths, collection)
			bodies = append(bodies, template(namespace, name, img))
		}
		results, errs := race(api, http.MethodPost, paths, "application/json", bodies)
		won := winner(t, results, errs, http.StatusCreated)
		wins[won]++
		for i, r := range results {
			if reason, _ := statusReason(r.object); i != won && (r.code != http.StatusConflict || reason != "AlreadyExists") {
				t.Fatalf("round %d: loser %d HTTP %d reason %q, want 409 AlreadyExists", round, i, r.code, reason)
			}
		}
		after := api.must(t, http.MethodGet, deploymentPath(namespace, name), "", nil, http.StatusOK).object
		if !reflect.DeepEqual(protected(t, results[won].object), protected(t, after)) {
			t.Fatalf("round %d: object differs from the winning Create", round)
		}
	}
	t.Logf("%d concurrent Create rounds of %d: winners by request index %v", rounds(t), raceWidth, wins)
}

// TestWideConcurrentK13Update is TestConcurrentK13Update with raceWidth
// mutating Updates frozen on one UID/RV: one 200, every other a plain RV
// Conflict, and the spec changed exactly once to the winner's image.
func TestWideConcurrentK13Update(t *testing.T) {
	api := newAPI(t)
	namespace := api.namespace(t, nil)
	wins := make([]int, raceWidth)
	for round := range rounds(t) {
		name := fmt.Sprintf("wide-update-%03d", round)
		path := deploymentPath(namespace, name)
		tmpl := template(namespace, name, image("a"))
		api.createK13(t, copyObject(t, tmpl))
		observed := api.settled(t, path)
		var paths []string
		var bodies []any
		for _, img := range wideImages() {
			paths = append(paths, applyPath(namespace, name))
			bodies = append(bodies, updateBody(t, tmpl, observed, img))
		}
		results, errs := race(api, http.MethodPatch, paths, "application/apply-patch+yaml", bodies)
		won := winner(t, results, errs, http.StatusOK)
		wins[won]++
		for i, r := range results {
			if i != won && !isPlainConflict(r) {
				t.Fatalf("round %d: loser %d HTTP %d, want plain 409 RV Conflict; body=%s", round, i, r.code, r.raw)
			}
		}
		after := api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object
		if !reflect.DeepEqual(controllerScope(t, expectedAfterUpdate(t, observed, wideImages()[won])), controllerScope(t, after)) {
			t.Fatalf("round %d: Update changed more than app.image to the winner's", round)
		}
		if got, base := generation(t, after), generation(t, observed); got != base+1 {
			t.Fatalf("round %d: generation %d -> %d, want exactly one spec change", round, base, got)
		}
	}
	t.Logf("%d concurrent K13 Update rounds of %d: winners by request index %v", rounds(t), raceWidth, wins)
}
