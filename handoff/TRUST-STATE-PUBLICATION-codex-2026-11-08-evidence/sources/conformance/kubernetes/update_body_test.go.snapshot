//go:build b08

package kubernetes_test

import (
	"bytes"
	"encoding/json"
	"testing"
)

// TestFullTemplateUpdateBody guards against SSA omission and against copying
// server-added fields into the intended payload. These offline checks exercise
// the harness serializer; only live B08 can prove server behavior.
func TestFullTemplateUpdateBody(t *testing.T) {
	template := fixture("b08-test", "full-template")
	observed := fixture("b08-test", "full-template")
	metadata(t, observed)["uid"] = "fixture-uid"
	metadata(t, observed)["resourceVersion"] = "10"
	metadata(t, observed)["managedFields"] = []any{map[string]any{"manager": "foreign"}}
	objectField(t, metadata(t, observed), "labels")["foreign"] = "unapproved"
	objectField(t, observed, "spec")["minReadySeconds"] = 7
	observed["status"] = map[string]any{"readyReplicas": 0}

	beforeTemplate, err := json.Marshal(template)
	if err != nil {
		t.Fatal(err)
	}
	patch := update(t, template, observed, image("b"))
	want := fixture("b08-test", "full-template")
	metadata(t, want)["uid"] = "fixture-uid"
	metadata(t, want)["resourceVersion"] = "10"
	containers(t, want)[0].(map[string]any)["image"] = image("b")
	delete(objectField(t, want, "spec"), "replicas")
	gotJSON, err := json.Marshal(patch)
	if err != nil {
		t.Fatal(err)
	}
	wantJSON, err := json.Marshal(want)
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(gotJSON, wantJSON) {
		t.Fatalf("Update must preserve the full intended template and copy only UID/RV from the read: got %s, want %s", gotJSON, wantJSON)
	}
	afterTemplate, err := json.Marshal(template)
	if err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(beforeTemplate, afterTemplate) {
		t.Fatal("Update mutated the original Create template")
	}
}
