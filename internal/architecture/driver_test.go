package architecture_test

import "testing"

// Runtime driver authority belongs to its actual adapter, never every adapter
// merely because the module is now present in go.mod.
func TestRuntimeDriverImports(t *testing.T) {
	cases := []struct {
		source, dependency string
		allowed            bool
	}{
		{"internal/aprime/adapters/secureworkload", "sigs.k8s.io/controller-runtime/pkg/client", true},
		{"internal/aprime/adapters/secureworkload", "k8s.io/client-go/kubernetes", false},
		{"internal/aprime/adapters/kubeobserve", "sigs.k8s.io/controller-runtime/pkg/client", false},
		{"internal/aprime/adapters/observationstore", "github.com/jackc/pgx/v5", true},
		{"internal/aprime/adapters/releasestore", "github.com/jackc/pgx/v5", true},
		{"internal/aprime/adapters/executorstore", "github.com/jackc/pgx/v5", true},
		{"internal/aprime/adapters/floorstore", "github.com/jackc/pgx/v5", true},
		{"internal/aprime/adapters/policyheadstore", "github.com/jackc/pgx/v5", true},
		{"internal/aprime/adapters/policyheadstore/other", "github.com/jackc/pgx/v5", false},
		{"internal/aprime/adapters/policyheadstore", "github.com/other/driver", false},
		{"internal/aprime/adapters/trustcheckpointfile", "github.com/jackc/pgx/v5", false},
		{"internal/aprime/adapters/kubeobserve", "github.com/jackc/pgx/v5", false},
		{"internal/aprime/adapters/observationcrypto", "github.com/jackc/pgx/v5", false},
		{"internal/aprime/adapters/observationstore", "github.com/other/driver", false},
		{"internal/aprime/adapters/releasestore", "github.com/other/driver", false},
		{"internal/aprime/adapters/executorstore", "github.com/other/driver", false},
	}
	for _, c := range cases {
		if got := checkImport(c.source, "adapter", c.dependency, false); (got == nil) != c.allowed {
			t.Errorf("driver boundary: %s -> %s: %v", c.source, c.dependency, got)
		}
	}
}
