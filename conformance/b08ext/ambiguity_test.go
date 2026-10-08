//go:build b08

package b08ext_test

import (
	"encoding/json"
	"fmt"
	"net/http"
	"reflect"
	"strconv"
	"strings"
	"testing"
	"time"
)

// The probes in this file cover the remaining wire-level items of gate B08 in
// Codex's draft ADR (rev. 5: a late refusal or timeout of B itself, and a new
// incarnation between Creates): an Update B whose answer is a server timeout,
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

func isPlainConflict(r response) bool {
	reason, causes := statusReason(r.object)
	return r.code == http.StatusConflict && reason == "Conflict" && len(causes) == 0
}

// etcdRequestTimeout is the exact message of the typed 500 that B received on
// kind v1.37.0 on 08.10.2026 (review ET-01).
const etcdRequestTimeout = "etcdserver: request timed out"

// isEtcdTimeout accepts only that answer's shape: HTTP 500 and a v1 Status
// with status Failure, body code 500, no reason or the empty string as reason,
// and exactly etcdRequestTimeout as message. statusReason is not used because
// it also returns "" for a reason of another type (review ET-02). The shape
// does not prove which process produced the answer. Like a 504 it leaves B's
// outcome unknown; the probe then observes the state.
func isEtcdTimeout(r response) bool {
	o := r.object
	if r.code != http.StatusInternalServerError || o == nil || o["kind"] != "Status" || o["apiVersion"] != "v1" ||
		o["status"] != "Failure" || o["message"] != etcdRequestTimeout {
		return false
	}
	if code, ok := o["code"].(json.Number); !ok || code.String() != "500" {
		return false
	}
	reason, present := o["reason"]
	return !present || reason == ""
}

// TestTimedOutUpdateThenLateA sends the contract Update B with a server-side
// timeout and, after B's outcome had time to land, the late Update A frozen on
// the same UID/RV. B may answer 200, 504 Timeout, the typed 500 of
// isEtcdTimeout or an untyped proxy 500; any other answer fails the probe.
// Whatever B answered, the spec must change exactly once (generation +1) and
// end as B's or A's full intended state. A 504 followed by a rejected A shows
// directly that a timeout is not NO_EFFECT.
func TestTimedOutUpdateThenLateA(t *testing.T) {
	api := newAPI(t)
	namespace := api.namespace(t, nil)
	classes := map[string]int{}
	appliedAfterAmbiguity, etcdTimeouts := 0, 0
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
		bEtcd := err == nil && isEtcdTimeout(b)
		if bUntyped {
			t.Logf("round %d: B (timeout=%s) untyped answer: %v", round, timeout, err)
		} else if bEtcd {
			t.Logf("round %d: B (timeout=%s) typed 500 etcd timeout: %s", round, timeout, b.raw)
		} else if b.code != http.StatusOK && !bTimedOut {
			t.Fatalf("round %d: B (timeout=%s) HTTP %d reason %q, want 200, 504 Timeout, typed 500 etcd timeout or untyped proxy 500; body=%s", round, timeout, b.code, bReason, b.raw)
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
		if bTimedOut || bUntyped || bEtcd {
			label := "B 504"
			if bUntyped {
				label = "B untyped 500"
			} else if bEtcd {
				label = "B typed 500 etcd timeout"
				etcdTimeouts++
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
		t.Logf("NOTE: no B with a 504, typed 500 etcd timeout or untyped answer was observed to apply; the 'timeout is not NO_EFFECT' case was not sampled")
	}
	if etcdTimeouts == 0 {
		t.Logf("NOTE: no typed 500 etcd timeout was sampled; that branch is covered offline by TestEtcdTimeoutPredicate only")
	}
}

// TestEtcdTimeoutPredicate is offline: it feeds the recorded answer and its
// near misses through send's decoding into isEtcdTimeout (review ET-01/ET-02).
// It needs no endpoint and says nothing about a live server.
func TestEtcdTimeoutPredicate(t *testing.T) {
	const recorded = `{"kind":"Status","apiVersion":"v1","metadata":{},"status":"Failure","message":"etcdserver: request timed out","code":500}`
	body := func(replace ...string) string {
		s := recorded
		for i := 0; i+1 < len(replace); i += 2 {
			if !strings.Contains(s, replace[i]) {
				t.Fatalf("case pattern %q not in the recorded body", replace[i])
			}
			s = strings.Replace(s, replace[i], replace[i+1], 1)
		}
		return s
	}
	cases := []struct {
		name string
		code int
		raw  string
		ok   bool
	}{
		{"recorded kind answer", 500, recorded, true},
		{"empty-string reason", 500, body(`"code":500`, `"reason":"","code":500`), true},
		{"reason InternalError", 500, body(`"code":500`, `"reason":"InternalError","code":500`), false},
		{"reason 0", 500, body(`"code":500`, `"reason":0,"code":500`), false},
		{"reason null", 500, body(`"code":500`, `"reason":null,"code":500`), false},
		{"leader-failure message", 500, body(`timed out"`, `timed out, possibly due to previous leader failure"`), false},
		{"wrapped message", 500, body(`"etcdserver`, `"Internal error occurred: etcdserver`), false},
		{"message missing", 500, body(`"message":"etcdserver: request timed out",`, ``), false},
		{"message not a string", 500, body(`"etcdserver: request timed out"`, `["etcdserver: request timed out"]`), false},
		{"HTTP 504", 504, recorded, false},
		{"body code 504", 500, body(`"code":500`, `"code":504`), false},
		{"body code string", 500, body(`"code":500`, `"code":"500"`), false},
		{"body code 500.0", 500, body(`"code":500`, `"code":500.0`), false},
		{"body code missing", 500, body(`,"code":500`, ``), false},
		{"not a Status", 500, body(`"kind":"Status"`, `"kind":"Deployment"`), false},
		{"other apiVersion", 500, body(`"apiVersion":"v1"`, `"apiVersion":"v2"`), false},
		{"status Success", 500, body(`"status":"Failure"`, `"status":"Success"`), false},
		{"untyped proxy 500", 500, "stream error: stream ID 1; INTERNAL_ERROR; received from peer\n", false},
	}
	for _, c := range cases {
		r, err := decodeResponse(c.code, []byte(c.raw))
		if got := err == nil && isEtcdTimeout(r); got != c.ok {
			t.Errorf("%s: accepted=%v (decode error %v), want %v", c.name, got, err, c.ok)
		}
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
		if diff := writtenDiff(t, results[won].object, after); diff != "" {
			t.Fatalf("round %d: object differs from the winning Create: %s", round, diff)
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
