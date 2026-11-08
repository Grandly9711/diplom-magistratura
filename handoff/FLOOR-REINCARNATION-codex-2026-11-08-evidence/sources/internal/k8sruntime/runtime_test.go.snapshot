package k8sruntime

import (
	"testing"

	"pipeline-tool/internal/domain"
)

func TestResolveDefaultsToMinikube(t *testing.T) {
	t.Setenv(envKey, "")

	got := Resolve("")
	if got != domain.KubernetesRuntimeMinikube {
		t.Fatalf("runtime mismatch: got %q, want %q", got, domain.KubernetesRuntimeMinikube)
	}
}

func TestResolveUsesExplicitRuntime(t *testing.T) {
	t.Setenv(envKey, domain.KubernetesRuntimeExternal)

	got := Resolve(domain.KubernetesRuntimeK3s)
	if got != domain.KubernetesRuntimeK3s {
		t.Fatalf("runtime mismatch: got %q, want %q", got, domain.KubernetesRuntimeK3s)
	}
}

func TestResolveUsesEnvironmentRuntime(t *testing.T) {
	t.Setenv(envKey, domain.KubernetesRuntimeExternal)

	got := Resolve("")
	if got != domain.KubernetesRuntimeExternal {
		t.Fatalf("runtime mismatch: got %q, want %q", got, domain.KubernetesRuntimeExternal)
	}
}

func TestResolveFallsBackForUnsupportedRuntime(t *testing.T) {
	t.Setenv(envKey, "ks3")

	got := Resolve("")
	if got != domain.KubernetesRuntimeMinikube {
		t.Fatalf("runtime mismatch: got %q, want %q", got, domain.KubernetesRuntimeMinikube)
	}
}

func TestResolveStrictRejectsUnsupportedEnvironmentRuntime(t *testing.T) {
	t.Setenv(envKey, "ks3")

	if _, err := ResolveStrict(""); err == nil {
		t.Fatalf("expected unsupported environment runtime error")
	}
}

func TestResolveStrictRejectsUnsupportedExplicitRuntime(t *testing.T) {
	t.Setenv(envKey, domain.KubernetesRuntimeK3s)

	if _, err := ResolveStrict("ks3"); err == nil {
		t.Fatalf("expected unsupported explicit runtime error")
	}
}

func TestIsSupported(t *testing.T) {
	for _, runtime := range []string{"", domain.KubernetesRuntimeMinikube, domain.KubernetesRuntimeK3s, domain.KubernetesRuntimeExternal} {
		if !IsSupported(runtime) {
			t.Fatalf("expected runtime %q to be supported", runtime)
		}
	}
	if IsSupported("ks3") {
		t.Fatalf("did not expect invalid runtime to be supported")
	}
}
