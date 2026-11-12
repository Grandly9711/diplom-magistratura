// Package podoutcome_test checks the explicit v2 closed schema over public bytes.
// It does not verify a signed outcome or implement a general JSON Schema engine.
package podoutcome_test

import (
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"reflect"
	"regexp"
	"strconv"
	"testing"
	"time"
)

func readJSON(t *testing.T, path string) any {
	t.Helper()
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	d := json.NewDecoder(bytes.NewReader(b))
	d.UseNumber()
	var v any
	if err = d.Decode(&v); err != nil {
		t.Fatal(err)
	}
	return v
}

// shape interprets only the keywords present in this profile's checked schema.
// Unsupported keywords fail this test rather than being silently ignored. This
// is a local contract check, not validation of arbitrary draft-2020-12 schemas.
func shape(schema, root map[string]any, value any) error {
	for key := range schema {
		switch key {
		case "$schema", "$id", "$defs", "title", "description", "$ref", "type", "const", "enum", "properties", "required", "additionalProperties", "items", "minItems", "maxItems", "minLength", "maxLength", "pattern", "format", "minimum", "maximum":
		default:
			return fmt.Errorf("unsupported profile keyword %s", key)
		}
	}
	if r, ok := schema["$ref"].(string); ok {
		const prefix = "#/$defs/"
		if len(r) <= len(prefix) || r[:len(prefix)] != prefix {
			return fmt.Errorf("unsupported reference")
		}
		return shape(root["$defs"].(map[string]any)[r[len(prefix):]].(map[string]any), root, value)
	}
	if c, ok := schema["const"]; ok && !reflect.DeepEqual(c, value) {
		return fmt.Errorf("constant mismatch")
	}
	if list, ok := schema["enum"].([]any); ok {
		found := false
		for _, v := range list {
			found = found || reflect.DeepEqual(v, value)
		}
		if !found {
			return fmt.Errorf("enum mismatch")
		}
	}
	limit := func(key string, n int64) bool {
		v, ok := schema[key].(json.Number)
		if !ok {
			return true
		}
		bound, err := strconv.ParseInt(string(v), 10, 64)
		if err != nil {
			return false
		}
		if key == "minimum" || key == "minLength" || key == "minItems" {
			return n >= bound
		}
		return n <= bound
	}
	switch schema["type"] {
	case "object":
		v, ok := value.(map[string]any)
		if !ok {
			return fmt.Errorf("expected object")
		}
		props := schema["properties"].(map[string]any)
		for _, key := range schema["required"].([]any) {
			if _, ok := v[key.(string)]; !ok {
				return fmt.Errorf("missing %s", key)
			}
		}
		for k, x := range v {
			s, ok := props[k].(map[string]any)
			if !ok {
				return fmt.Errorf("unexpected %s", k)
			}
			if err := shape(s, root, x); err != nil {
				return fmt.Errorf("%s: %w", k, err)
			}
		}
	case "array":
		v, ok := value.([]any)
		if !ok || !limit("minItems", int64(len(v))) || !limit("maxItems", int64(len(v))) {
			return fmt.Errorf("array bounds")
		}
		for _, x := range v {
			if err := shape(schema["items"].(map[string]any), root, x); err != nil {
				return err
			}
		}
	case "integer":
		v, ok := value.(json.Number)
		if !ok {
			return fmt.Errorf("expected integer")
		}
		n, err := strconv.ParseInt(string(v), 10, 64)
		if err != nil || !limit("minimum", n) || !limit("maximum", n) {
			return fmt.Errorf("integer bounds")
		}
	case "string":
		v, ok := value.(string)
		if !ok || !limit("minLength", int64(len([]rune(v)))) || !limit("maxLength", int64(len([]rune(v)))) {
			return fmt.Errorf("string bounds")
		}
		if p, ok := schema["pattern"].(string); ok {
			r, err := regexp.Compile(p)
			if err != nil || !r.MatchString(v) {
				return fmt.Errorf("pattern mismatch")
			}
		}
		if f, ok := schema["format"].(string); ok {
			if f != "date-time" {
				return fmt.Errorf("unsupported format")
			}
			if _, err := time.Parse(time.RFC3339Nano, v); err != nil {
				return err
			}
		}
	case nil:
	default:
		return fmt.Errorf("unsupported profile type")
	}
	return nil
}

// TestPodOutcomeSchemaGoldenAndRefusals checks only the declared structural
// profile, not root/Witness crypto or current authority. Runtime tests do that.
func TestPodOutcomeSchemaGoldenAndRefusals(t *testing.T) {
	schema := readJSON(t, "statement.schema.json").(map[string]any)
	golden := readJSON(t, "testdata/frozen-outcome-v2.json")
	if err := shape(schema, schema, golden); err != nil {
		t.Fatal("v2 golden schema", err)
	}
	t.Run("I2P profile", func(t *testing.T) {
		v := readJSON(t, "testdata/frozen-outcome-v2.json").(map[string]any)
		p := v["predicate"].(map[string]any)
		for _, c := range []map[string]any{p["request"].(map[string]any), p["terminal"].(map[string]any)["Context"].(map[string]any)} {
			c["Expected"].(map[string]any)["transportProfile"] = "i2p_destination_tls"
			c["Intent"].(map[string]any)["transport"] = "i2p_destination_tls"
		}
		if err := shape(schema, schema, v); err != nil {
			t.Fatal("I2P v2 statement shape refused", err)
		}
	})
	for _, fault := range []string{"extra", "ownership", "causality", "verdict", "v1-profile", "missing-qualification", "missing-Witness", "wrong-kind", "unknown-transport"} {
		t.Run(fault, func(t *testing.T) {
			v := readJSON(t, "testdata/frozen-outcome-v2.json").(map[string]any)
			p := v["predicate"].(map[string]any)
			switch fault {
			case "extra":
				v["unsignedTrust"] = true
			case "ownership":
				p["ownership"] = "owned"
			case "causality":
				p["effectHistory"] = "caused_by_attempt"
			case "verdict":
				p["verdict"] = "reconciled_absent"
			case "v1-profile":
				p["desired"].(map[string]any)["profile"] = "aprime/deployment-template-bytes/v1"
			case "missing-qualification":
				delete(p, "qualificationEnvelope")
			case "missing-Witness":
				delete(p["witness"].(map[string]any), "envelope")
			case "unknown-transport":
				p["request"].(map[string]any)["Expected"].(map[string]any)["transportProfile"] = "unregistered_overlay"
			case "wrong-kind":
				p["terminal"].(map[string]any)["Binding"].(map[string]any)["Kind"] = "observed_absence/v1"
			}
			if shape(schema, schema, v) == nil {
				t.Fatal("foreign v2 statement shape accepted", fault)
			}
		})
	}
}
