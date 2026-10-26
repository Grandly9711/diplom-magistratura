package admissioncodec

import (
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"testing"
)

// TestGoldenVectors shares immutable external vectors with the live SQL suite.
// Byte lengths, null/empty distinctions and domains must agree across runtimes.
func TestGoldenVectors(t *testing.T) {
	data, err := os.ReadFile("testdata/vectors.json")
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
			data, err := Encode(vector.Domain, vector.Fields...)
			if err != nil || hex.EncodeToString(data) != vector.Hex {
				t.Fatalf("framing mismatch: %x, %v", data, err)
			}
			digest, err := Digest(vector.Domain, vector.Fields...)
			if err != nil || digest != vector.Digest {
				t.Fatalf("digest mismatch: %s, %v", digest, err)
			}
		})
	}
}

func TestInvalidUTF8(t *testing.T) {
	bad := string([]byte{0xff})
	nul := "embedded\x00nul"
	for _, input := range []struct {
		domain string
		fields []*string
	}{{"", nil}, {bad, nil}, {nul, nil}, {"aprime/plan/v1", []*string{&bad}}, {"aprime/plan/v1", []*string{&nul}}} {
		data, err := Encode(input.domain, input.fields...)
		if !errors.Is(err, ErrEncoding) || data != nil {
			t.Fatalf("invalid input produced usable bytes: %x, %v", data, err)
		}
		digest, err := Digest(input.domain, input.fields...)
		if !errors.Is(err, ErrEncoding) || digest != "" {
			t.Fatalf("invalid input produced usable digest: %s, %v", digest, err)
		}
	}
}
