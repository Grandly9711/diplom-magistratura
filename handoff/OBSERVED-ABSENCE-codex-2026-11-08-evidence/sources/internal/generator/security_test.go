package generator

import (
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

func enabledKubeBenchConfig() domain.Config {
	config := domain.Config{Platform: JenkinsPlatform}
	config.Security.Enabled = true
	config.Security.KubeBench.Enabled = true
	return config
}

func TestGenerateJenkinsKubeBenchDisabledByDefault(t *testing.T) {
	info := domain.ProjectInfo{Path: t.TempDir(), Language: "go"}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Security.Enabled = true

	result := generateJenkins(info, config)

	if strings.Contains(result.Content, "stage('Security Scan')") {
		t.Fatalf("did not expect Security Scan stage by default, content:\n%s", result.Content)
	}
	if strings.Contains(result.Content, "kube-bench") {
		t.Fatalf("did not expect kube-bench by default, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsKubeBenchAddsSecurityScanStage(t *testing.T) {
	info := domain.ProjectInfo{Path: t.TempDir(), Language: "go"}
	config := enabledKubeBenchConfig()

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "stage('Security Scan')") {
		t.Fatalf("expected Security Scan stage, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, `"generateName":"pipeline-kube-bench-"`) || !strings.Contains(result.Content, `"image":"aquasec/kube-bench:latest"`) {
		t.Fatalf("expected kube-bench run command, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "kube-bench-report.json") {
		t.Fatalf("expected kube-bench report artifact, content:\n%s", result.Content)
	}
	if !containsString(result.RequiredTools, "kubectl") {
		t.Fatalf("expected kubectl in required tools, got %v", result.RequiredTools)
	}
}

func TestGenerateJenkinsKubeBenchThreadsBenchmarkAndConfig(t *testing.T) {
	info := domain.ProjectInfo{Path: t.TempDir(), Language: "go"}
	config := enabledKubeBenchConfig()
	config.Security.KubeBench.Benchmark = "k3s-cis-1.7"
	config.Security.KubeBench.ConfigDir = "/policies/kube-bench"

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, `"--benchmark","k3s-cis-1.7"`) {
		t.Fatalf("expected benchmark threaded into command, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, `"--config-dir","/policies/kube-bench"`) {
		t.Fatalf("expected config-dir threaded into command, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsKubeBenchK3sAddsAdvisory(t *testing.T) {
	info := domain.ProjectInfo{Path: t.TempDir(), Language: "go"}

	k3s := enabledKubeBenchConfig()
	k3s.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s
	if !strings.Contains(generateJenkins(info, k3s).Content, "kube-bench on k3s: standard CIS results are advisory") {
		t.Fatalf("expected k3s advisory when no benchmark is set")
	}

	k3sWithBenchmark := enabledKubeBenchConfig()
	k3sWithBenchmark.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s
	k3sWithBenchmark.Security.KubeBench.Benchmark = "k3s-cis-1.24"
	if strings.Contains(generateJenkins(info, k3sWithBenchmark).Content, "advisory") {
		t.Fatalf("did not expect advisory when an explicit benchmark is set")
	}

	minikube := enabledKubeBenchConfig()
	if strings.Contains(generateJenkins(info, minikube).Content, "advisory") {
		t.Fatalf("did not expect k3s advisory on minikube runtime")
	}
}

func TestGenerateJenkinsKubeBenchRequiresSecurityEnabled(t *testing.T) {
	info := domain.ProjectInfo{Path: t.TempDir(), Language: "go"}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Security.Enabled = false
	config.Security.KubeBench.Enabled = true

	result := generateJenkins(info, config)

	if strings.Contains(result.Content, "kube-bench") {
		t.Fatalf("did not expect kube-bench when security disabled, content:\n%s", result.Content)
	}
}

func enabledKubescapeConfig() domain.Config {
	config := domain.Config{Platform: JenkinsPlatform}
	config.Security.Enabled = true
	config.Security.Kubescape.Enabled = true
	return config
}

func TestGenerateJenkinsKubescapeAddsSecurityScanStage(t *testing.T) {
	info := domain.ProjectInfo{Path: t.TempDir(), Language: "go"}
	config := enabledKubescapeConfig()
	config.Security.Kubescape.Frameworks = []string{"nsa", "cis"}

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "stage('Security Scan')") {
		t.Fatalf("expected Security Scan stage, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "kubescape scan framework nsa,cis . --format json --output kubescape-report.json") {
		t.Fatalf("expected kubescape scan command, content:\n%s", result.Content)
	}
	if !containsString(result.RequiredTools, "kubescape") {
		t.Fatalf("expected kubescape in required tools, got %v", result.RequiredTools)
	}
}

func TestGenerateJenkinsKubescapeDefaultsToNSAAndManifestTarget(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "k8s/deployment.yaml", "apiVersion: apps/v1\nkind: Deployment\n")
	info := domain.ProjectInfo{Path: projectDir, Language: "go"}
	config := enabledKubescapeConfig()

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "kubescape scan framework nsa k8s/ --format json") {
		t.Fatalf("expected default nsa framework and k8s/ target, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsKubescapeThreadsPolicyAndThreshold(t *testing.T) {
	info := domain.ProjectInfo{Path: t.TempDir(), Language: "go"}
	config := enabledKubescapeConfig()
	config.Security.Kubescape.PolicyPath = "/policies/custom.json"
	config.Security.Kubescape.Threshold = 80

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "--use-from /policies/custom.json") {
		t.Fatalf("expected custom policy threaded, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "--compliance-threshold 80") {
		t.Fatalf("expected threshold threaded, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsKubescapeRequiresSecurityEnabled(t *testing.T) {
	info := domain.ProjectInfo{Path: t.TempDir(), Language: "go"}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Security.Enabled = false
	config.Security.Kubescape.Enabled = true

	result := generateJenkins(info, config)

	if strings.Contains(result.Content, "kubescape") {
		t.Fatalf("did not expect kubescape when security disabled, content:\n%s", result.Content)
	}
}
