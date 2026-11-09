package architecture_test

import "testing"

// The new crypto bridge is exact; it must not create generic infrastructure or
// application access to another adapter, its subpackages or runtime DB driver.
func TestPlatformCryptoBridgeStaysNarrow(t *testing.T) {
	for _, c := range []struct {
		source, layer, dependency string
		allowed                   bool
	}{
		{"internal/aprime/adapters/platformcrypto", "adapter", "pipeline-tool/internal/aprime/adapters/dsse", true},
		{"internal/aprime/adapters/platformcrypto", "adapter", "pipeline-tool/internal/aprime/adapters/strictjson", true},
		{"internal/aprime/adapters/platformcrypto", "adapter", "pipeline-tool/internal/aprime/adapters/executorpolicyfile", false},
		{"internal/aprime/adapters/platformcrypto", "adapter", "pipeline-tool/internal/aprime/adapters/executorstore", false},
		{"internal/aprime/adapters/platformcrypto", "adapter", "pipeline-tool/internal/aprime/adapters/kubesession", false},
		{"internal/aprime/adapters/platformcrypto", "adapter", "pipeline-tool/internal/aprime/adapters/dsse/other", false},
		{"internal/aprime/adapters/platformcrypto/other", "adapter", "pipeline-tool/internal/aprime/adapters/dsse", false},
		{"internal/aprime/application/platformqualification", "application", "pipeline-tool/internal/aprime/adapters/platformcrypto", false},
		{"internal/aprime/adapters/platformcrypto", "adapter", "github.com/jackc/pgx/v5", false},
		{"internal/aprime/adapters/policyheadstore", "adapter", "pipeline-tool/internal/aprime/adapters/executorpolicyfile", true},
		{"internal/aprime/adapters/policyheadstore", "adapter", "pipeline-tool/internal/aprime/adapters/executorstore", false},
		{"internal/aprime/adapters/executorpolicyfile", "adapter", "pipeline-tool/internal/aprime/adapters/platformcrypto", true},
		{"internal/aprime/adapters/executorpolicyfile", "adapter", "pipeline-tool/internal/aprime/adapters/policyheadstore", false},
	} {
		if err := checkImport(c.source, c.layer, c.dependency, false); (err == nil) != c.allowed {
			t.Errorf("%s -> %s allowed=%v: %v", c.source, c.dependency, c.allowed, err)
		}
	}
}
