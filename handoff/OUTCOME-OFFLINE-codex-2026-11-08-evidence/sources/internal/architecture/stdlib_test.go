package architecture_test

import "testing"

// TestCoreStdlibAllowlist detects ARC-01: infrastructure can hide behind a
// standard-library import. It checks both core layers and requires explicit
// approval even for an otherwise pure package absent from today's allowlist.
func TestCoreStdlibAllowlist(t *testing.T) {
	for _, layer := range []string{"domain", "application"} {
		t.Run(layer, func(t *testing.T) {
			for _, dependency := range []string{"io/ioutil", "path/filepath", "log", "plugin", "crypto/rand", "crypto/x509", "crypto/sha256"} {
				t.Run(dependency, func(t *testing.T) {
					if err := checkImport("internal/aprime/effect", layer, dependency, false); err == nil {
						t.Fatalf("unapproved core import accepted: %s", dependency)
					}
				})
			}
			for _, dependency := range []string{"context", "errors", "fmt", "math", "regexp", "slices", "strings", "time"} {
				if err := checkImport("internal/aprime/effect", layer, dependency, false); err != nil {
					t.Errorf("approved core import rejected: %s: %v", dependency, err)
				}
			}
			if err := checkImport("internal/aprime/effect", layer, "os", true); err != nil {
				t.Errorf("test-only fixture filesystem access rejected: %v", err)
			}
		})
	}
}
