package uncertaintyflowpg

import (
	"database/sql"
	"encoding/json"
	"strings"
	"testing"
)

// inventory observes all 16 fixture tables as operator. Runtime read filtering
// cannot hide a changed lease, neighboring record or unauthorized grant here.
func inventory(t *testing.T, db *sql.DB) map[string]json.RawMessage {
	t.Helper()
	var fields []string
	for _, name := range []string{"control_domains", "physical_clusters", "gates", "coordination_scopes", "placements", "operations", "plans", "effects", "attempts", "journal", "completions", "projection_verifications", "projection_signature_checks", "principals", "scope_grants", "write_scope_grants"} {
		schema := "read_core."
		if name == "principals" || name == "scope_grants" || name == "write_scope_grants" {
			schema = "read_security."
		}
		table := schema + name
		fields = append(fields, "'"+table+"',(SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text),'[]'::jsonb) FROM "+table+" t)")
	}
	var data []byte
	must(t, db.QueryRow("SELECT jsonb_build_object("+strings.Join(fields, ",")+")").Scan(&data))
	var result map[string]json.RawMessage
	must(t, json.Unmarshal(data, &result))
	return result
}
