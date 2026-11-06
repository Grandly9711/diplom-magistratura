//go:build b08

package kubernetes_test

import (
	"encoding/json"
	"reflect"
	"testing"
)

// TestOwnershipMigrationBody verifies target binding and narrow authority before
// any network call: ordering/foreign entries cannot select the wrong owner, unsafe
// snapshots cannot produce a patch, and omission never targets an absent field.
func TestOwnershipMigrationBody(t *testing.T) {
	cases := []struct {
		name   string
		mutate func(map[string]any, map[string]any)
		valid  bool
		index  string
		remove bool
	}{
		{name: "owned_replicas", valid: true, index: "0", remove: true},
		{name: "unowned_replicas", valid: true, index: "0", mutate: func(o, e map[string]any) {
			delete(e["fieldsV1"].(map[string]any)["f:spec"].(map[string]any), "f:replicas")
		}},
		{name: "foreign_first", valid: true, index: "1", remove: true, mutate: func(o, e map[string]any) {
			o["metadata"].(map[string]any)["managedFields"] = []any{map[string]any{"manager": otherFieldManager, "operation": "Apply"}, e}
		}},
		{name: "status_first", valid: true, index: "1", remove: true, mutate: func(o, e map[string]any) {
			o["metadata"].(map[string]any)["managedFields"] = []any{map[string]any{"manager": fieldManager, "operation": "Update", "subresource": "status"}, e}
		}},
		{name: "missing_uid", mutate: func(o, e map[string]any) { delete(o["metadata"].(map[string]any), "uid") }},
		{name: "empty_rv", mutate: func(o, e map[string]any) { o["metadata"].(map[string]any)["resourceVersion"] = "" }},
		{name: "numeric_rv", mutate: func(o, e map[string]any) { o["metadata"].(map[string]any)["resourceVersion"] = 10 }},
		{name: "missing_metadata", mutate: func(o, e map[string]any) { delete(o, "metadata") }},
		{name: "wrong_kind", mutate: func(o, e map[string]any) { o["kind"] = "Pod" }},
		{name: "missing_entries", mutate: func(o, e map[string]any) { delete(o["metadata"].(map[string]any), "managedFields") }},
		{name: "nonlist_entries", mutate: func(o, e map[string]any) { o["metadata"].(map[string]any)["managedFields"] = "wrong" }},
		{name: "nonobject_entry", mutate: func(o, e map[string]any) { o["metadata"].(map[string]any)["managedFields"] = []any{"wrong"} }},
		{name: "foreign_only", mutate: func(o, e map[string]any) { e["manager"] = otherFieldManager }},
		{name: "status_only", mutate: func(o, e map[string]any) { e["subresource"] = "status" }},
		{name: "duplicate_executor", mutate: func(o, e map[string]any) { o["metadata"].(map[string]any)["managedFields"] = []any{e, e} }},
		{name: "already_apply", mutate: func(o, e map[string]any) { e["operation"] = "Apply" }},
		{name: "wrong_entry_version", mutate: func(o, e map[string]any) { e["apiVersion"] = "apps/v2" }},
		{name: "wrong_fields_type", mutate: func(o, e map[string]any) { e["fieldsType"] = "unknown" }},
		{name: "missing_fields", mutate: func(o, e map[string]any) { delete(e, "fieldsV1") }},
		{name: "missing_spec", mutate: func(o, e map[string]any) { delete(e["fieldsV1"].(map[string]any), "f:spec") }},
		{name: "malformed_replicas", mutate: func(o, e map[string]any) {
			e["fieldsV1"].(map[string]any)["f:spec"].(map[string]any)["f:replicas"] = "wrong"
		}},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			entry := map[string]any{"manager": fieldManager, "operation": "Update", "apiVersion": "apps/v1", "fieldsType": "FieldsV1", "fieldsV1": map[string]any{"f:spec": map[string]any{"f:replicas": map[string]any{}, "f:template": map[string]any{}}}}
			object := map[string]any{"apiVersion": "apps/v1", "kind": "Deployment", "metadata": map[string]any{"uid": "fixture-uid", "resourceVersion": "10", "managedFields": []any{entry}}}
			if tc.mutate != nil {
				tc.mutate(object, entry)
			}
			before, err := json.Marshal(object)
			if err != nil {
				t.Fatal(err)
			}
			patch, err := ownershipMigration(object)
			if !tc.valid {
				if err == nil || patch != nil {
					t.Fatal("unsafe snapshot produced a migration request")
				}
				return
			}
			if err != nil {
				t.Fatal(err)
			}
			base := "/metadata/managedFields/" + tc.index
			want := []map[string]any{
				{"op": "test", "path": "/metadata/uid", "value": "fixture-uid"},
				{"op": "test", "path": "/metadata/resourceVersion", "value": "10"},
				{"op": "test", "path": base, "value": entry},
				{"op": "test", "path": base + "/operation", "value": "Update"},
				{"op": "replace", "path": base + "/operation", "value": "Apply"},
			}
			if tc.remove {
				want = append(want, map[string]any{"op": "remove", "path": base + "/fieldsV1/f:spec/f:replicas"})
			}
			if !reflect.DeepEqual(patch, want) {
				t.Fatalf("migration escaped the exact permitted patch: got %v, want %v", patch, want)
			}
			after, _ := json.Marshal(object)
			if string(before) != string(after) {
				t.Fatal("migration changed the observation")
			}
			entry["operation"] = "mutated-after-freeze"
			if patch[2]["value"].(map[string]any)["operation"] != "Update" {
				t.Fatal("frozen migration aliases the observation")
			}
		})
	}
}
