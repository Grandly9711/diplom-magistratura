//go:build b08

package b08ext_test

import (
	"net/http"
	"reflect"
	"testing"
	"time"
)

// TestCreateAcrossDeletion probes Create/Create with an intermediate deletion.
// It records the UID history seen by this client only; it does not claim that
// no other incarnation existed between observations.
func TestCreateAcrossDeletion(t *testing.T) {
	api := newAPI(t)
	namespace := api.namespace(t, nil)
	collection := "/apis/apps/v1/namespaces/" + namespace + "/deployments?fieldManager=" + fieldManager

	// A is created and migrated, deleted, B takes the name; then A's frozen
	// Create and frozen K13 migration are replayed late. Neither may write to B.
	t.Run("late_create_after_replacement", func(t *testing.T) {
		name := "replaced"
		path := deploymentPath(namespace, name)
		bodyA := template(namespace, name, image("a"))
		frozenA := copyObject(t, bodyA)
		// frozenMigration is the exact K13 request A already sent successfully.
		a, frozenMigration := api.createK13(t, bodyA)
		uidA := str(t, metadata(t, a), "uid")
		api.removeDeployment(t, path, uidA)
		api.createK13(t, template(namespace, name, image("b")))
		// With controllers B is also written by the Deployment controller;
		// the oracle snapshot is taken only after those writes have settled.
		b := api.settled(t, path)
		uidB := str(t, metadata(t, b), "uid")
		if uidA == uidB {
			t.Fatal("replacement reused UID")
		}
		t.Logf("UID history observed by this client: A=%s, then absent, then B=%s", uidA, uidB)

		late := api.call(t, http.MethodPost, collection, "application/json", frozenA)
		if reason, _ := statusReason(late.object); late.code != http.StatusConflict || reason != "AlreadyExists" {
			t.Fatalf("late Create A: HTTP %d reason %q, want 409 AlreadyExists", late.code, reason)
		}
		lateMigration := api.call(t, http.MethodPatch, path+"?fieldManager="+fieldManager, "application/json-patch+json", frozenMigration)
		if lateMigration.code != http.StatusUnprocessableEntity {
			t.Fatalf("late migration A: HTTP %d, want 422 (failed JSON Patch test)", lateMigration.code)
		}
		after := api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object
		if !reflect.DeepEqual(protected(t, b), protected(t, after)) {
			t.Fatal("late Create or migration of A changed replacement B")
		}
		if !reflect.DeepEqual(metadata(t, b)["managedFields"], metadata(t, after)["managedFields"]) {
			t.Fatal("late migration of A changed managedFields of replacement B")
		}
		if appImage(t, after) != image("b") {
			t.Fatal("replacement B lost its image")
		}
	})

	// Pins expected behaviour, not a protection: create-only rejects an occupied
	// name but a late Create on an absent name creates a new incarnation. This
	// is why contract C5 keeps the Placement hold after ReconciledAbsent.
	t.Run("late_create_on_absent_name_creates", func(t *testing.T) {
		name := "absent"
		path := deploymentPath(namespace, name)
		frozenA := template(namespace, name, image("a"))
		first, _ := api.createK13(t, copyObject(t, frozenA))
		uidFirst := str(t, metadata(t, first), "uid")
		api.removeDeployment(t, path, uidFirst)
		late := api.must(t, http.MethodPost, collection, "application/json", frozenA, http.StatusCreated).object
		uidLate := str(t, metadata(t, late), "uid")
		if uidLate == uidFirst {
			t.Fatal("late Create reused UID")
		}
		t.Logf("late Create on absent name created a new incarnation: %s -> absent -> %s (not NO_EFFECT)", uidFirst, uidLate)
	})
}

// removeDeployment is fixture-only Delete scoped by UID; a replacement is never
// deleted, and absence must be observed before the probe continues.
func (api *probeAPI) removeDeployment(t *testing.T, path, uid string) {
	t.Helper()
	r := api.call(t, http.MethodDelete, path, "application/json", deleteOptions(uid))
	if r.code != http.StatusOK && r.code != http.StatusAccepted {
		t.Fatalf("fixture delete: HTTP %d", r.code)
	}
	deadline := time.Now().Add(5 * time.Second)
	for time.Now().Before(deadline) {
		g := api.call(t, http.MethodGet, path, "", nil)
		if g.code == http.StatusNotFound {
			return
		}
		if g.code != http.StatusOK || metadata(t, g.object)["uid"] != uid {
			t.Fatalf("fixture changed during deletion: HTTP %d", g.code)
		}
		time.Sleep(25 * time.Millisecond)
	}
	t.Fatal("fixture deletion did not complete")
}
