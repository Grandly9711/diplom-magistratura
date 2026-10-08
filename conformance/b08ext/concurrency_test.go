//go:build b08

package b08ext_test

import (
	"fmt"
	"net/http"
	"os"
	"reflect"
	"strconv"
	"sync"
	"testing"
)

// rounds bounds the number of barrier-released races; each round is one
// interleaving sample, not a proof over all interleavings.
func rounds(t *testing.T) int {
	t.Helper()
	value := os.Getenv("APRIME_B08_RACE_ROUNDS")
	if value == "" {
		return 20
	}
	n, err := strconv.Atoi(value)
	if err != nil || n < 1 || n > 1000 {
		t.Fatal("APRIME_B08_RACE_ROUNDS must be 1..1000")
	}
	return n
}

// request is one frozen send; its body is serialized only by send.
type request struct {
	method, path, contentType string
	body                      any
}

// race freezes every request before any send, then releases all of them at
// once. Errors are returned per request; no goroutine touches testing.T.
func race(api *probeAPI, method string, paths []string, contentType string, bodies []any) ([]response, []error) {
	requests := make([]request, len(bodies))
	for i := range bodies {
		requests[i] = request{method, paths[i], contentType, bodies[i]}
	}
	return raceRequests(api, requests)
}

// raceRequests is race for requests that differ in method or content type.
func raceRequests(api *probeAPI, requests []request) ([]response, []error) {
	out := make([]response, len(requests))
	errs := make([]error, len(requests))
	start := make(chan struct{})
	var wg sync.WaitGroup
	for i, r := range requests {
		wg.Add(1)
		go func(i int, r request) {
			defer wg.Done()
			<-start
			out[i], errs[i] = api.send(r.method, r.path, r.contentType, r.body)
		}(i, r)
	}
	close(start)
	wg.Wait()
	return out, errs
}

func winner(t *testing.T, results []response, errs []error, success int) int {
	t.Helper()
	won := -1
	for i, err := range errs {
		if err != nil {
			t.Fatalf("request %d: %v (an unanswered request is not a loss)", i, err)
		}
		if results[i].code == success {
			if won >= 0 {
				t.Fatalf("two requests succeeded: %d and %d", won, i)
			}
			won = i
		}
	}
	if won < 0 {
		codes := make([]int, len(results))
		for i, r := range results {
			codes[i] = r.code
		}
		t.Fatalf("no request succeeded: HTTP %v", codes)
	}
	return won
}

// TestConcurrentCreate releases two POST Creates of one name with different
// images. Exactly one may create; the other must get AlreadyExists, and the
// object must be the winner's.
func TestConcurrentCreate(t *testing.T) {
	api := newAPI(t)
	namespace := api.namespace(t, nil)
	collection := "/apis/apps/v1/namespaces/" + namespace + "/deployments?fieldManager=" + fieldManager
	wins := [2]int{}
	for round := range rounds(t) {
		name := fmt.Sprintf("create-%03d", round)
		bodies := []any{template(namespace, name, image("a")), template(namespace, name, image("b"))}
		results, errs := race(api, http.MethodPost, []string{collection, collection}, "application/json", bodies)
		won := winner(t, results, errs, http.StatusCreated)
		wins[won]++
		loser := results[1-won]
		if reason, _ := statusReason(loser.object); loser.code != http.StatusConflict || reason != "AlreadyExists" {
			t.Fatalf("round %d: loser HTTP %d reason %q, want 409 AlreadyExists; body=%s", round, loser.code, reason, loser.raw)
		}
		after := api.must(t, http.MethodGet, deploymentPath(namespace, name), "", nil, http.StatusOK).object
		if diff := writtenDiff(t, results[won].object, after); diff != "" {
			t.Fatalf("round %d: object differs from the winning Create: %s", round, diff)
		}
		if appImage(t, after) != appImage(t, results[won].object) {
			t.Fatalf("round %d: object image is not the winner's", round)
		}
	}
	t.Logf("%d concurrent Create rounds: one 201 and one 409 AlreadyExists each; winners by request index %v", rounds(t), wins)
}

// TestConcurrentK13Update freezes two mutating full-template Updates on one
// UID/RV pair after K13 Create+migration and releases them by one barrier.
// Exactly one may write; the loser gets a plain RV Conflict and leaves the
// winner's spec and resourceVersion intact (with controllers only the
// Deployment controller may write after it, see writtenDiff).
func TestConcurrentK13Update(t *testing.T) {
	api := newAPI(t)
	namespace := api.namespace(t, nil)
	wins := [2]int{}
	for round := range rounds(t) {
		name := fmt.Sprintf("update-%03d", round)
		tmpl := template(namespace, name, image("a"))
		observed, _ := api.createK13(t, copyObject(t, tmpl))
		bodies := []any{updateBody(t, tmpl, observed, image("b")), updateBody(t, tmpl, observed, image("c"))}
		path := applyPath(namespace, name)
		results, errs := race(api, http.MethodPatch, []string{path, path}, "application/apply-patch+yaml", bodies)
		won := winner(t, results, errs, http.StatusOK)
		wins[won]++
		loser := results[1-won]
		reason, causes := statusReason(loser.object)
		if loser.code != http.StatusConflict || reason != "Conflict" || len(causes) != 0 {
			t.Fatalf("round %d: loser HTTP %d reason %q causes %v, want plain 409 RV Conflict; body=%s", round, loser.code, reason, causes, loser.raw)
		}
		after := api.must(t, http.MethodGet, deploymentPath(namespace, name), "", nil, http.StatusOK).object
		want := image("b")
		if won == 1 {
			want = image("c")
		}
		// Scope is judged against the pre-race observation, not the winner's
		// response: a serializer that also changed the sidecar must fail here.
		// The revision annotation is the Deployment controller's, not the Update's.
		if !reflect.DeepEqual(controllerScope(t, expectedAfterUpdate(t, observed, want)), controllerScope(t, after)) {
			t.Fatalf("round %d: Update changed more than app.image", round)
		}
		if diff := writtenDiff(t, results[won].object, after); diff != "" {
			t.Fatalf("round %d: state after the race differs from the winner's write: %s", round, diff)
		}
		if metadata(t, after)["resourceVersion"] == metadata(t, observed)["resourceVersion"] {
			t.Fatalf("round %d: winning Update did not advance RV", round)
		}
	}
	t.Logf("%d concurrent K13 Update rounds: one 200 and one plain 409 each; winners by request index %v", rounds(t), wins)
}
