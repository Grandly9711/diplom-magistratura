//go:build b08

package kubernetes_test

import (
	"encoding/json"
	"net/http"
	"testing"
)

// TestConflictCauseOracle prevents a field-ownership rejection from being
// counted as stale-RV enforcement, and checks the converse positive control.
// These Status fixtures are offline harness tests; they cannot pass live B08.
func TestConflictCauseOracle(t *testing.T) {
	cases := []struct {
		name        string
		body        string
		wantManager bool
		wantError   bool
	}{
		{"rv_conflict", `{"kind":"Status","reason":"Conflict","message":"object has been modified","details":{"name":"fixture"}}`, false, false},
		{"manager_conflict", `{"kind":"Status","reason":"Conflict","details":{"causes":[{"reason":"FieldManagerConflict","field":".spec.template.spec.containers[name=\"app\"].image","message":"conflict with \"b08-other-manager\""}]}}`, true, false},
		{"self_only_manager_conflict", `{"kind":"Status","reason":"Conflict","details":{"causes":[{"reason":"FieldManagerConflict","field":".spec.template.spec.containers[name=\"app\"].image","message":"conflict with \"a-prime-executor\" using apps/v1"}]}}`, true, true},
		{"self_and_other", `{"kind":"Status","reason":"Conflict","details":{"causes":[{"reason":"FieldManagerConflict","field":".spec.template.spec.containers[name=\"app\"].image","message":"conflict with \"b08-other-manager\""},{"reason":"FieldManagerConflict","field":".spec.template.spec.containers[name=\"app\"].image","message":"conflict with \"a-prime-executor\" using apps/v1"}]}}`, true, true},
		{"other_on_unrelated_field", `{"kind":"Status","reason":"Conflict","details":{"causes":[{"reason":"FieldManagerConflict","field":".spec.replicas","message":"conflict with \"b08-other-manager\""}]}}`, true, true},
		{"manager_masks_rv", `{"kind":"Status","reason":"Conflict","details":{"causes":[{"reason":"FieldValueInvalid"},{"reason":"FieldManagerConflict"}]}}`, false, true},
		{"rv_is_not_manager", `{"kind":"Status","reason":"Conflict"}`, true, true},
		{"wrong_status_reason", `{"kind":"Status","reason":"Forbidden"}`, false, true},
		{"non_status_body", `{"reason":"Conflict"}`, false, true},
		{"malformed_causes", `{"kind":"Status","reason":"Conflict","details":{"causes":"FieldManagerConflict"}}`, false, true},
		{"malformed_cause", `{"kind":"Status","reason":"Conflict","details":{"causes":["FieldManagerConflict"]}}`, false, true},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			var status map[string]any
			if err := json.Unmarshal([]byte(tc.body), &status); err != nil {
				t.Fatal(err)
			}
			err := checkConflictCause(http.StatusConflict, status, tc.wantManager)
			if (err != nil) != tc.wantError {
				t.Fatalf("conflict oracle error=%v, wantError=%t", err, tc.wantError)
			}
		})
	}
}
