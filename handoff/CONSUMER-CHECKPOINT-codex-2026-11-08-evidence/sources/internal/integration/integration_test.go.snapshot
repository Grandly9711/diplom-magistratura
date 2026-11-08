package integration

import (
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

func TestPipelineGeneratesAndValidatesJenkinsfile(t *testing.T) {
	projectDir := t.TempDir()
	writeIntegrationFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")
	writeIntegrationFile(t, projectDir, "main_test.go", "package main\n\nimport \"testing\"\n\nfunc TestSmoke(t *testing.T) {}\n")

	options := domain.IntegrationOptions{}
	options.Testing.Enabled = true

	report, err := TestPipeline(projectDir, options)
	if err != nil {
		t.Fatalf("TestPipeline failed: %v", err)
	}
	if !report.Passed {
		t.Fatalf("expected report to pass, checks=%v", report.Checks)
	}
	if report.Pipeline.Platform != "jenkins" {
		t.Fatalf("expected Jenkins platform, got %q", report.Pipeline.Platform)
	}
	if !hasPassed(report.Checks, "Test stage") {
		t.Fatalf("expected Test stage check to pass, checks=%v", report.Checks)
	}
}

func TestPipelineValidatesKubernetesBootstrapForDeploy(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	writeIntegrationFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")
	writeIntegrationFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")
	writeIntegrationFile(t, projectDir, "k8s/deployment.yaml", "apiVersion: apps/v1\nkind: Deployment\n")

	options := domain.IntegrationOptions{OutputDir: outputDir, KeepOutput: true}
	options.Deployment.Enabled = true
	options.Security.Enabled = false
	options.Testing.Enabled = false

	report, err := TestPipeline(projectDir, options)
	if err != nil {
		t.Fatalf("TestPipeline failed: %v", err)
	}
	if !report.Passed {
		t.Fatalf("expected report to pass, checks=%v", report.Checks)
	}
	if !hasPassed(report.Checks, "Kubernetes bootstrap stage") {
		t.Fatalf("expected Kubernetes bootstrap stage check to pass, checks=%v", report.Checks)
	}

	data, err := os.ReadFile(filepath.Join(outputDir, "Jenkinsfile"))
	if err != nil {
		t.Fatalf("expected Jenkinsfile in output dir: %v", err)
	}
	if !strings.Contains(string(data), "minikube start") {
		t.Fatalf("expected generated Jenkinsfile to include minikube start, content:\n%s", string(data))
	}
}

func TestPipelineWritesReportWithKubernetesObservabilityContext(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	reportFile := filepath.Join(projectDir, "reports", "integration-report.json")
	writeIntegrationFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	options := domain.IntegrationOptions{OutputDir: outputDir, ReportFile: reportFile, KeepOutput: true}
	options.Kubernetes.Namespace = "demo"
	options.Kubernetes.Runtime = "k3s"
	options.Kubernetes.Selector = "app=api"
	options.Kubernetes.Watch = true
	options.Kubernetes.Metrics = true
	options.Observability.Enabled = true
	options.Observability.Prometheus = true
	options.Observability.Grafana = true
	options.Observability.DORA = true

	report, err := TestPipeline(projectDir, options)
	if err != nil {
		t.Fatalf("TestPipeline failed: %v", err)
	}
	if report.Kubernetes == nil {
		t.Fatalf("expected Kubernetes report context")
	}
	if report.Kubernetes.Namespace != "demo" {
		t.Fatalf("namespace mismatch: got %q, want %q", report.Kubernetes.Namespace, "demo")
	}
	if report.Kubernetes.Runtime != "k3s" {
		t.Fatalf("runtime mismatch: got %q, want %q", report.Kubernetes.Runtime, "k3s")
	}
	if report.Observability == nil || !report.Observability.Prometheus || !report.Observability.Grafana {
		t.Fatalf("expected Prometheus and Grafana observability context: %#v", report.Observability)
	}
	if !report.Observability.DORA {
		t.Fatalf("expected DORA observability context: %#v", report.Observability)
	}

	data, err := os.ReadFile(reportFile)
	if err != nil {
		t.Fatalf("expected report file: %v", err)
	}
	content := string(data)
	if !strings.Contains(content, `"namespace": "demo"`) {
		t.Fatalf("expected report namespace, content:\n%s", content)
	}
	if !strings.Contains(content, `"runtime": "k3s"`) {
		t.Fatalf("expected report runtime, content:\n%s", content)
	}
	if !strings.Contains(content, `"grafana": true`) {
		t.Fatalf("expected report grafana flag, content:\n%s", content)
	}
	if !strings.Contains(content, `"dora": true`) {
		t.Fatalf("expected report DORA flag, content:\n%s", content)
	}
}

func TestMinikubeStartConfigUsesDefaults(t *testing.T) {
	config := minikubeStartConfigFromEnv()

	if config.Profile != "minikube" || config.Driver != "docker" || config.CPUs != "2" || config.Memory != "4096" || config.DiskSize != "10g" {
		t.Fatalf("unexpected default minikube config: %#v", config)
	}
	if got, want := config.statusArgs(), []string{"-p", "minikube", "status"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("status args mismatch: got %v, want %v", got, want)
	}
	if got, want := config.startArgs(), []string{"start", "-p", "minikube", "--keep-context", "--driver=docker", "--cpus=2", "--memory=4096", "--disk-size=10g"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("start args mismatch: got %v, want %v", got, want)
	}
}

func TestMinikubeStartConfigUsesEnvironment(t *testing.T) {
	t.Setenv("MINIKUBE_PROFILE", "demo")
	t.Setenv("MINIKUBE_DRIVER", "podman")
	t.Setenv("MINIKUBE_CPUS", "4")
	t.Setenv("MINIKUBE_MEMORY", "8192")
	t.Setenv("MINIKUBE_DISK_SIZE", "20g")

	config := minikubeStartConfigFromEnv()

	if got, want := config.statusArgs(), []string{"-p", "demo", "status"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("status args mismatch: got %v, want %v", got, want)
	}
	if got, want := config.startArgs(), []string{"start", "-p", "demo", "--keep-context", "--driver=podman", "--cpus=4", "--memory=8192", "--disk-size=20g"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("start args mismatch: got %v, want %v", got, want)
	}
}

func TestKubernetesRuntimeDefaultsToMinikube(t *testing.T) {
	t.Setenv("KUBERNETES_RUNTIME", "")

	got := kubernetesRuntime(domain.KubernetesOptions{})
	if got != domain.KubernetesRuntimeMinikube {
		t.Fatalf("runtime mismatch: got %q, want %q", got, domain.KubernetesRuntimeMinikube)
	}
}

func TestKubernetesRuntimeAcceptsK3s(t *testing.T) {
	got := kubernetesRuntime(domain.KubernetesOptions{Runtime: "k3s"})
	if got != domain.KubernetesRuntimeK3s {
		t.Fatalf("runtime mismatch: got %q, want %q", got, domain.KubernetesRuntimeK3s)
	}
	if tools := kubernetesRuntimeTools(got); !reflect.DeepEqual(tools, []string{"kubectl"}) {
		t.Fatalf("k3s tools mismatch: got %v", tools)
	}
}

func TestKubernetesRuntimeUsesEnvironment(t *testing.T) {
	t.Setenv("KUBERNETES_RUNTIME", "external")

	got := kubernetesRuntime(domain.KubernetesOptions{})
	if got != domain.KubernetesRuntimeExternal {
		t.Fatalf("runtime mismatch: got %q, want %q", got, domain.KubernetesRuntimeExternal)
	}
}

func TestPipelineRejectsUnsupportedKubernetesRuntimeEnvironment(t *testing.T) {
	t.Setenv("KUBERNETES_RUNTIME", "ks3")

	projectDir := t.TempDir()
	writeIntegrationFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	if _, err := TestPipeline(projectDir, domain.IntegrationOptions{}); err == nil {
		t.Fatalf("expected unsupported environment runtime error")
	}
}

func TestRequiredToolsFromContentDetectsCommandReferences(t *testing.T) {
	content := `
command -v minikube >/dev/null 2>&1
kubectl apply -f k8s/
eval "$(minikube docker-env)"
docker build -t demo/app:latest .
helm upgrade --install app ./helm
skaffold run
kompose convert -f docker-compose.yml -o k8s/generated
timeout 300s kubescape scan framework nsa .
`

	got := requiredToolsFromContent(content)
	want := []string{"minikube", "kubectl", "docker", "helm", "skaffold", "kompose", "timeout"}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("required tools mismatch: got %v, want %v", got, want)
	}
	if !requiresKubernetes(content) {
		t.Fatalf("expected content to require Kubernetes tooling")
	}
}

func TestRequiredToolsFromContentAvoidsSubstringMatches(t *testing.T) {
	content := `
echo minikube-service
echo kubectlient
echo dockerized
echo helmfile
echo skaffolded
echo komposed
echo timeouting
`

	got := requiredToolsFromContent(content)
	if len(got) != 0 {
		t.Fatalf("expected no required tools from substring-only content, got %v", got)
	}
	if requiresKubernetes(content) {
		t.Fatalf("did not expect substring-only content to require Kubernetes tooling")
	}
}

func TestAddToolChecksPrefersPipelineMetadata(t *testing.T) {
	report := domain.IntegrationReport{}
	content := "kubectl apply -f k8s/"

	addToolChecks(&report, []string{"definitely-missing-tool-for-test"}, content)

	if len(report.Checks) != 1 {
		t.Fatalf("expected exactly one tool check, got %v", report.Checks)
	}
	if report.Checks[0].Name != "Tool available: definitely-missing-tool-for-test" {
		t.Fatalf("expected metadata tool check, got %v", report.Checks)
	}
}

func TestAddToolChecksFallsBackToContentDetection(t *testing.T) {
	report := domain.IntegrationReport{}
	content := "kubectl apply -f k8s/"

	addToolChecks(&report, nil, content)

	if len(report.Checks) != 1 {
		t.Fatalf("expected one fallback tool check, got %v", report.Checks)
	}
	if report.Checks[0].Name != "Tool available: kubectl" {
		t.Fatalf("expected kubectl fallback tool check, got %v", report.Checks)
	}
}

func writeIntegrationFile(t *testing.T, rootDir, relPath, content string) {
	t.Helper()

	absPath := filepath.Join(rootDir, relPath)
	if err := os.MkdirAll(filepath.Dir(absPath), 0o755); err != nil {
		t.Fatalf("mkdir failed for %s: %v", relPath, err)
	}
	if err := os.WriteFile(absPath, []byte(content), 0o644); err != nil {
		t.Fatalf("write failed for %s: %v", relPath, err)
	}
}
