//go:build b08

package kubernetes_test

import (
	"bytes"
	"encoding/json"
	"fmt"
	"reflect"
	"sort"
	"testing"
)

// ownershipMigration freezes a K13 fixture patch from an observed POST result.
// It selects exactly one executor main-resource Update entry, tests the entire
// entry as well as UID/RV/operation, and relinquishes replicas when owned. Missing
// or ambiguous source data fails before I/O. This serializer grants no authority;
// production needs an independent binding, Guard, Attempt and Witness evidence.
func ownershipMigration(object map[string]any) ([]map[string]any, error) {
	if object["apiVersion"] != "apps/v1" || object["kind"] != "Deployment" {
		return nil, fmt.Errorf("migration requires an apps/v1 Deployment")
	}
	m, ok := object["metadata"].(map[string]any)
	if !ok {
		return nil, fmt.Errorf("missing migration metadata")
	}
	for _, field := range []string{"uid", "resourceVersion"} {
		if value, ok := m[field].(string); !ok || value == "" {
			return nil, fmt.Errorf("missing migration %s", field)
		}
	}
	entries, ok := m["managedFields"].([]any)
	if !ok {
		return nil, fmt.Errorf("missing managedFields list")
	}
	index := -1
	var own map[string]any
	for i, item := range entries {
		entry, ok := item.(map[string]any)
		if !ok {
			return nil, fmt.Errorf("malformed managedFields entry")
		}
		if entry["manager"] != fieldManager {
			continue
		}
		if entry["subresource"] != nil && entry["subresource"] != "" {
			continue
		}
		if index != -1 {
			return nil, fmt.Errorf("ambiguous executor ownership")
		}
		index, own = i, entry
	}
	if index == -1 || own["operation"] != "Update" || own["apiVersion"] != "apps/v1" || own["fieldsType"] != "FieldsV1" {
		return nil, fmt.Errorf("no supported executor Update ownership")
	}
	fields, ok := own["fieldsV1"].(map[string]any)
	if !ok {
		return nil, fmt.Errorf("malformed fieldsV1")
	}
	spec, ok := fields["f:spec"].(map[string]any)
	if !ok {
		return nil, fmt.Errorf("missing spec ownership")
	}
	_, ownsReplicas := spec["f:replicas"]
	if ownsReplicas {
		if _, ok := spec["f:replicas"].(map[string]any); !ok {
			return nil, fmt.Errorf("malformed replicas ownership")
		}
	}
	// Freeze the test value; no later fixture mutation can alter the request.
	data, err := json.Marshal(own)
	if err != nil {
		return nil, err
	}
	var frozen map[string]any
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.UseNumber()
	if err := decoder.Decode(&frozen); err != nil {
		return nil, err
	}
	base := fmt.Sprintf("/metadata/managedFields/%d", index)
	patch := []map[string]any{
		{"op": "test", "path": "/metadata/uid", "value": m["uid"]},
		{"op": "test", "path": "/metadata/resourceVersion", "value": m["resourceVersion"]},
		{"op": "test", "path": base, "value": frozen},
		{"op": "test", "path": base + "/operation", "value": "Update"},
		{"op": "replace", "path": base + "/operation", "value": "Apply"},
	}
	if ownsReplicas {
		patch = append(patch, map[string]any{"op": "remove", "path": base + "/fieldsV1/f:spec/f:replicas"})
	}
	return patch, nil
}

// assertMigrationOnly checks the exact ownership projection, including foreign
// entries, and the unchanged resource scope. Entry order/time are bookkeeping;
// all other managedFields content must match the intended operation/removal.
func assertMigrationOnly(t *testing.T, before, after map[string]any, relinquishReplicas bool) {
	t.Helper()
	if !reflect.DeepEqual(protected(t, before), protected(t, after)) {
		t.Fatal("ownership migration changed spec or protected metadata")
	}
	if metadata(t, before)["resourceVersion"] == metadata(t, after)["resourceVersion"] {
		t.Fatal("ownership migration did not advance RV")
	}
	expected := copyObject(t, before)
	entries := metadata(t, expected)["managedFields"].([]any)
	for _, item := range entries {
		entry := item.(map[string]any)
		if entry["manager"] == fieldManager && (entry["subresource"] == nil || entry["subresource"] == "") {
			entry["operation"] = "Apply"
			if relinquishReplicas {
				delete(objectField(t, objectField(t, entry, "fieldsV1"), "f:spec"), "f:replicas")
			}
		}
	}
	if !reflect.DeepEqual(ownershipProjection(t, expected), ownershipProjection(t, after)) {
		t.Fatalf("migration ownership mismatch: want %v, got %v", ownershipProjection(t, expected), ownershipProjection(t, after))
	}
}

func ownershipProjection(t *testing.T, object map[string]any) []string {
	t.Helper()
	entries, ok := metadata(t, copyObject(t, object))["managedFields"].([]any)
	if !ok {
		t.Fatal("missing managedFields projection")
	}
	result := make([]string, 0, len(entries))
	for _, item := range entries {
		entry, ok := item.(map[string]any)
		if !ok {
			t.Fatal("malformed managedFields projection")
		}
		delete(entry, "time")
		data, err := json.Marshal(entry)
		if err != nil {
			t.Fatal(err)
		}
		result = append(result, string(data))
	}
	sort.Strings(result)
	return result
}
