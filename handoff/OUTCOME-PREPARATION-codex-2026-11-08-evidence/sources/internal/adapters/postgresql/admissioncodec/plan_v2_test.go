package admissioncodec

import (
	"encoding/hex"
	"encoding/json"
	"os"
	"testing"
)

// TestPlanV2Vectors checks the shared external byte contract consumed by the
// live SQL session suite. It covers the stable-plan domain and UTF-8/null framing;
// the caller still supplies authoritative fields and verifies session authority.
func TestPlanV2Vectors(t *testing.T) {
	data, err := os.ReadFile("testdata/plan-v2.json")
	if err != nil {
		t.Fatal(err)
	}
	var vectors []struct {
		Name, Domain, Hex, Digest string
		Fields                    []*string
	}
	if err := json.Unmarshal(data, &vectors); err != nil {
		t.Fatal(err)
	}
	for _, vector := range vectors {
		t.Run(vector.Name, func(t *testing.T) {
			encoded, err := Encode(vector.Domain, vector.Fields...)
			if err != nil || hex.EncodeToString(encoded) != vector.Hex {
				t.Fatalf("framing mismatch: %x, %v", encoded, err)
			}
			digest, err := Digest(vector.Domain, vector.Fields...)
			if err != nil || digest != vector.Digest {
				t.Fatalf("digest mismatch: %s, %v", digest, err)
			}
		})
	}
}
