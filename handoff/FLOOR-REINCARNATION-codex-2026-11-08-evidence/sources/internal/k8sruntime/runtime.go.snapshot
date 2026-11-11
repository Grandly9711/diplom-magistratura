package k8sruntime

import (
	"fmt"
	"os"
	"strings"

	"pipeline-tool/internal/domain"
)

const envKey = "KUBERNETES_RUNTIME"

func Resolve(runtime string) string {
	resolved, err := ResolveStrict(runtime)
	if err == nil {
		return resolved
	}
	return domain.KubernetesRuntimeMinikube
}

func ResolveStrict(runtime string) (string, error) {
	runtime = strings.TrimSpace(runtime)
	if runtime == "" {
		runtime = strings.TrimSpace(os.Getenv(envKey))
	}
	if runtime == "" {
		return domain.KubernetesRuntimeMinikube, nil
	}
	if !IsSupported(runtime) {
		return "", fmt.Errorf("unsupported Kubernetes runtime: %s. Supported runtimes: %s", runtime, SupportedDescription())
	}
	return runtime, nil
}

func IsSupported(runtime string) bool {
	switch strings.TrimSpace(runtime) {
	case "", domain.KubernetesRuntimeMinikube, domain.KubernetesRuntimeK3s, domain.KubernetesRuntimeExternal:
		return true
	default:
		return false
	}
}

func SupportedDescription() string {
	return strings.Join([]string{
		domain.KubernetesRuntimeMinikube,
		domain.KubernetesRuntimeK3s,
		domain.KubernetesRuntimeExternal,
	}, ", ")
}
