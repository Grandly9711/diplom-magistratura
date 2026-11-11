package generator

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

func TestGetTestCommandPrefersAutomationScript(t *testing.T) {
	projectDir := t.TempDir()

	writeGeneratorFile(t, projectDir, "package.json", `{
  "name": "web-app",
  "scripts": {
    "test": "vitest run"
  }
}`)

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "javascript",
	}

	got := getTestCommand(info)
	if got != "npm run test" {
		t.Fatalf("unexpected test command: got %q, want %q", got, "npm run test")
	}
}

func TestGenerateJenkinsIncludesTestStage(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
		Testing:  true,
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Testing.Enabled = true

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "stage('Test')") {
		t.Fatalf("expected Jenkinsfile to include test stage, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "go test ./...") {
		t.Fatalf("expected Jenkinsfile to include go test command, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsDisablesTestStage(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
		Testing:  true,
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Testing.Enabled = false

	result := generateJenkins(info, config)

	if strings.Contains(result.Content, "stage('Test')") {
		t.Fatalf("did not expect test stage when testing disabled, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsAddsPythonTestStageByDefault(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "requirements.txt", "requests==2.31.0\n")

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "python",
		Testing:  false,
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Testing.Enabled = true

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "stage('Test')") {
		t.Fatalf("expected test stage for python project, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "python -m pytest") {
		t.Fatalf("expected python pytest command, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsPublishesPipelineReportArtifacts(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	info := domain.ProjectInfo{
		Path:      projectDir,
		Language:  "go",
		Framework: "gin",
		Type:      "backend",
	}
	config := domain.Config{Platform: JenkinsPlatform}

	result := generateJenkins(info, config)

	for _, fragment := range []string{
		"stage('Publish Pipeline Report')",
		"pipeline-report.json",
		"archiveArtifacts artifacts: 'pipeline-report.json,integration-report.json,benchmark-results.json,benchmark-results.txt,observability/**/*', allowEmptyArchive: true",
		"groovy.json.JsonOutput.toJson(report)",
		"writeFile file: 'pipeline-report.json'",
		"build_url: env.BUILD_URL ?: ''",
		"git_commit: env.GIT_COMMIT ?: ''",
		"git_branch: env.BRANCH_NAME ?: ''",
	} {
		if !strings.Contains(result.Content, fragment) {
			t.Fatalf("expected Jenkinsfile to include %q, content:\n%s", fragment, result.Content)
		}
	}
	if strings.Contains(result.Content, `printf '{"platform"`) {
		t.Fatalf("expected pipeline report to avoid shell printf JSON, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsAddsBenchmarkStageForGoProject(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Observability.Benchmarks = true

	result := generateJenkins(info, config)

	for _, fragment := range []string{
		"stage('Benchmark')",
		"go test -bench=. ./...",
		"benchmark-results.txt",
		"benchmark-results.json",
		"writeFile file: 'benchmark-results.json'",
		"groovy.json.JsonOutput.toJson(report)",
	} {
		if !strings.Contains(result.Content, fragment) {
			t.Fatalf("expected Jenkinsfile to include %q, content:\n%s", fragment, result.Content)
		}
	}
	if strings.Contains(result.Content, `printf '{"status"`) {
		t.Fatalf("expected benchmark report to avoid shell printf JSON, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsAddsDORAReportStage(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "go",
		Deployment: []string{"docker"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Observability.DORA = true

	result := generateJenkins(info, config)

	for _, fragment := range []string{
		"stage('Publish DORA Report')",
		"dora-report.json",
		"writeFile file: 'dora-report.json'",
		"commit: env.GIT_COMMIT ?: ''",
		"branch: env.BRANCH_NAME ?: ''",
		"deployment_status: 'success'",
		"deployment_strategy: 'docker'",
		"archiveArtifacts artifacts: 'pipeline-report.json,integration-report.json,benchmark-results.json,benchmark-results.txt,dora-report.json,observability/**/*', allowEmptyArchive: true",
	} {
		if !strings.Contains(result.Content, fragment) {
			t.Fatalf("expected Jenkinsfile to include %q, content:\n%s", fragment, result.Content)
		}
	}
	if strings.Contains(result.Content, `printf '{"commit"`) {
		t.Fatalf("expected DORA report to avoid shell printf JSON, content:\n%s", result.Content)
	}
}

func TestGetBenchmarkCommandPrefersAutomationScript(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "package.json", `{
  "name": "api",
  "scripts": {
    "benchmark": "node bench.js"
  }
}`)

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "javascript",
	}

	got := getBenchmarkCommand(info)
	if got != "npm run benchmark" {
		t.Fatalf("benchmark command mismatch: got %q, want %q", got, "npm run benchmark")
	}
}

func TestGeneratePipelineWritesOutputFile(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "generated")

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
	}
	config := domain.Config{
		Platform:  JenkinsPlatform,
		OutputDir: outputDir,
	}
	config.Testing.Enabled = true

	result, err := GeneratePipeline(info, config)
	if err != nil {
		t.Fatalf("GeneratePipeline failed: %v", err)
	}

	expectedPath := filepath.Join(outputDir, "Jenkinsfile")
	if result.OutputFile != expectedPath {
		t.Fatalf("output path mismatch: got %q, want %q", result.OutputFile, expectedPath)
	}

	data, err := os.ReadFile(result.OutputFile)
	if err != nil {
		t.Fatalf("expected pipeline file to be written: %v", err)
	}
	if len(data) == 0 {
		t.Fatalf("pipeline file is empty")
	}
	if !strings.Contains(string(data), "pipeline {") {
		t.Fatalf("unexpected Jenkinsfile content:\n%s", string(data))
	}
}

func TestGeneratePipelineRejectsUnsupportedPlatform(t *testing.T) {
	projectDir := t.TempDir()

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
	}
	config := domain.Config{Platform: "gitlab-ci"}

	if _, err := GeneratePipeline(info, config); err == nil {
		t.Fatalf("expected unsupported platform error")
	}
}

func TestGeneratePipelineRejectsUnsupportedDeploymentStrategy(t *testing.T) {
	projectDir := t.TempDir()

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.Strategy = "nomad"

	if _, err := GeneratePipeline(info, config); err == nil {
		t.Fatalf("expected unsupported deployment strategy error")
	}
}

func TestGeneratePipelineRejectsUnsupportedKubernetesRuntime(t *testing.T) {
	projectDir := t.TempDir()

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.KubernetesRuntime = "ks3"

	if _, err := GeneratePipeline(info, config); err == nil {
		t.Fatalf("expected unsupported Kubernetes runtime error")
	}
}

func TestGeneratePipelineRejectsUnsupportedImageInjection(t *testing.T) {
	projectDir := t.TempDir()

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.ImageInjection = "magic"

	if _, err := GeneratePipeline(info, config); err == nil {
		t.Fatalf("expected unsupported image injection error")
	}
}

func TestGeneratePipelineRejectsLegacyWorkloadImageInjection(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "k8s/deployment.yaml", "apiVersion: apps/v1\nkind: Deployment\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "go",
		Deployment: []string{"kubernetes"},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.ImageInjection = domain.KubernetesImageInjectionWorkloads

	_, err := GeneratePipeline(info, config)
	if err == nil {
		t.Fatal("expected legacy workload image injection to be rejected")
	}
	for _, fragment := range []string{"ownership cannot be proven", "target-scoped image injection is not implemented"} {
		if !strings.Contains(err.Error(), fragment) {
			t.Fatalf("expected error to contain %q, got %v", fragment, err)
		}
	}
}

func TestGeneratePipelineRejectsLegacyWorkloadImageInjectionWithQualifiedImage(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "k8s/deployment.yaml", "apiVersion: apps/v1\nkind: Deployment\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "go",
		Deployment: []string{"kubernetes"},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.ImageName = "registry.local/myapp"
	config.Deployment.ImageInjection = domain.KubernetesImageInjectionWorkloads
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s

	if _, err := GeneratePipeline(info, config); err == nil || !strings.Contains(err.Error(), "ownership cannot be proven") {
		t.Fatalf("expected legacy workload image injection to fail closed, got %v", err)
	}
}

func TestGeneratePipelineRejectsK3sDockerDeployWithoutRegistryImage(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "unknown",
		Deployment: []string{"docker"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s

	if _, err := GeneratePipeline(info, config); err == nil {
		t.Fatalf("expected k3s Docker deploy to require registry-qualified image")
	}
}

func TestGeneratePipelineAcceptsK3sDockerDeployWithRegistryImage(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "unknown",
		Deployment: []string{"docker"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s
	config.Deployment.ImageName = "registry.local/demo/app"

	if _, err := GeneratePipeline(info, config); err != nil {
		t.Fatalf("expected k3s Docker deploy with registry image to pass, got %v", err)
	}
}

func TestGeneratePipelineKeepsMinikubeDefaultDockerImage(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "unknown",
		Deployment: []string{"docker"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true

	if _, err := GeneratePipeline(info, config); err != nil {
		t.Fatalf("expected minikube Docker deploy with default image to pass, got %v", err)
	}
}

func TestGeneratePipelineWritesObservabilityAssets(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "generated")

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
	}
	config := domain.Config{
		Platform:  JenkinsPlatform,
		OutputDir: outputDir,
	}
	config.Observability.Enabled = true
	config.Observability.Prometheus = true
	config.Observability.Grafana = true
	config.Observability.Jenkins = true

	result, err := GeneratePipeline(info, config)
	if err != nil {
		t.Fatalf("GeneratePipeline failed: %v", err)
	}

	expected := []string{
		filepath.Join(outputDir, "observability/prometheus/prometheus.yml"),
		filepath.Join(outputDir, "observability/prometheus/alert-rules.yml"),
		filepath.Join(outputDir, "observability/prometheus/dora-exporter-scrape.yml"),
		filepath.Join(outputDir, "observability/grafana/dashboards/kubernetes-overview.json"),
		filepath.Join(outputDir, "observability/grafana/dashboards/pipeline-observability.json"),
		filepath.Join(outputDir, "observability/jenkins/pipeline-metrics.md"),
		filepath.Join(outputDir, "observability/jenkins/dora-metrics.md"),
	}
	for _, path := range expected {
		if _, err := os.Stat(path); err != nil {
			t.Fatalf("expected observability asset %s: %v", path, err)
		}
		if !containsString(result.GeneratedFiles, path) {
			t.Fatalf("expected generated files to include %s, got %v", path, result.GeneratedFiles)
		}
	}

	for _, path := range expected[3:5] {
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatalf("read dashboard failed: %v", err)
		}
		var dashboard map[string]interface{}
		if err := json.Unmarshal(data, &dashboard); err != nil {
			t.Fatalf("dashboard is not valid JSON: %s: %v", path, err)
		}
		if dashboard["title"] == "" {
			t.Fatalf("dashboard title is empty: %s", path)
		}
	}

	pipelineDashboard, err := os.ReadFile(filepath.Join(outputDir, "observability/grafana/dashboards/pipeline-observability.json"))
	if err != nil {
		t.Fatalf("read pipeline dashboard failed: %v", err)
	}
	for _, fragment := range []string{
		"pipeline_tool_dora_deployment_frequency_per_day",
		"pipeline_tool_dora_average_lead_time_seconds",
		"pipeline_tool_dora_change_failure_rate",
		"pipeline_tool_dora_mttr_seconds",
	} {
		if !strings.Contains(string(pipelineDashboard), fragment) {
			t.Fatalf("expected pipeline dashboard to include %q, content:\n%s", fragment, string(pipelineDashboard))
		}
	}

	doraScrapeConfig, err := os.ReadFile(filepath.Join(outputDir, "observability/prometheus/dora-exporter-scrape.yml"))
	if err != nil {
		t.Fatalf("read DORA exporter scrape config failed: %v", err)
	}
	for _, fragment := range []string{
		"job_name: pipeline-tool-dora-exporter",
		"metrics_path: /metrics",
		"pipeline-tool-dora-exporter:9091",
	} {
		if !strings.Contains(string(doraScrapeConfig), fragment) {
			t.Fatalf("expected DORA scrape config to include %q, content:\n%s", fragment, string(doraScrapeConfig))
		}
	}
}

func TestGenerateJenkinsBootstrapsMinikubeForKubernetesDeploy(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")
	writeGeneratorFile(t, projectDir, "k8s/deployment.yaml", "apiVersion: apps/v1\nkind: Deployment\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "go",
		Structure:  map[string]bool{"dockerized": true},
		Deployment: []string{"kubernetes"},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Security.Enabled = true

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "stage('Ensure Minikube Cluster')") {
		t.Fatalf("expected Jenkinsfile to include minikube bootstrap stage, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "minikube start") {
		t.Fatalf("expected Jenkinsfile to start minikube when missing, content:\n%s", result.Content)
	}
	for _, fragment := range []string{
		`minikube -p "${MINIKUBE_PROFILE:-minikube}" status`,
		`minikube start -p "${MINIKUBE_PROFILE:-minikube}"`,
		`--keep-context`,
		`kubectl --context="${MINIKUBE_PROFILE:-minikube}" cluster-info`,
		`target_context="${MINIKUBE_PROFILE:-minikube}"`,
	} {
		if !strings.Contains(result.Content, fragment) {
			t.Fatalf("expected Jenkinsfile to include %q, content:\n%s", fragment, result.Content)
		}
	}
	if strings.Contains(result.Content, "update-context") {
		t.Fatalf("Jenkinsfile must not switch the shared kubeconfig context, content:\n%s", result.Content)
	}
	// With --keep-context the shared current context stays as it was, so the
	// minikube path must not require it to name the profile.
	if strings.Contains(result.Content, `[ "$(kubectl config current-context)" = "${MINIKUBE_PROFILE:-minikube}" ]`) {
		t.Fatalf("minikube bootstrap must not depend on the shared current context, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, `eval "$(minikube -p "${MINIKUBE_PROFILE:-minikube}" docker-env)" && docker build`) {
		t.Fatalf("expected Jenkinsfile to build image inside minikube docker daemon, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "kubectl apply -f k8s/") {
		t.Fatalf("expected Jenkinsfile to apply Kubernetes manifests, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "pipeline-kube-hunter-") {
		t.Fatalf("expected Jenkinsfile to include kube-hunter scan, content:\n%s", result.Content)
	}
	for _, tool := range []string{"minikube", "kubectl", "docker"} {
		if !containsString(result.RequiredTools, tool) {
			t.Fatalf("expected required tools to include %s, got %v", tool, result.RequiredTools)
		}
	}
}

func TestGenerateJenkinsDeploysDockerProjectToMinikube(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "unknown",
		Deployment: []string{"docker"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.ImageName = "demo/app"

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "minikube start") {
		t.Fatalf("expected Jenkinsfile to start minikube for Docker deployment, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "docker build -t demo/app:latest") {
		t.Fatalf("expected Jenkinsfile to build configured image, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "kubectl create deployment demo-app --image=demo/app:latest") {
		t.Fatalf("expected Jenkinsfile to create Kubernetes deployment from Docker image, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsDeploysDockerProjectToK3sRuntime(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "unknown",
		Deployment: []string{"docker"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.ImageName = "registry.local/demo/app"
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s

	result := generateJenkins(info, config)

	for _, fragment := range []string{
		"stage('Ensure Kubernetes Cluster')",
		"kubectl config current-context",
		"kubectl cluster-info",
		"docker build -t registry.local/demo/app:latest .",
		`docker push registry.local/demo/app:latest`,
		"kubectl create deployment registry-local-demo-app --image=registry.local/demo/app:latest",
	} {
		if !strings.Contains(result.Content, fragment) {
			t.Fatalf("expected Jenkinsfile to include %q, content:\n%s", fragment, result.Content)
		}
	}
	for _, fragment := range []string{"minikube start", "minikube docker-env"} {
		if strings.Contains(result.Content, fragment) {
			t.Fatalf("did not expect k3s Jenkinsfile to include %q, content:\n%s", fragment, result.Content)
		}
	}
	for _, tool := range []string{"kubectl", "docker"} {
		if !containsString(result.RequiredTools, tool) {
			t.Fatalf("expected required tools to include %s, got %v", tool, result.RequiredTools)
		}
	}
	if containsString(result.RequiredTools, "minikube") {
		t.Fatalf("did not expect k3s required tools to include minikube, got %v", result.RequiredTools)
	}
}

func TestGenerateJenkinsDeploysHelmChart(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")
	writeGeneratorFile(t, projectDir, "helm/Chart.yaml", "apiVersion: v2\nname: demo\nversion: 0.1.0\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "go",
		Deployment: []string{"helm"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "stage('Ensure Minikube Cluster')") {
		t.Fatalf("expected Jenkinsfile to include minikube bootstrap stage, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "helm upgrade --install app ./helm") {
		t.Fatalf("expected Jenkinsfile to deploy Helm chart, content:\n%s", result.Content)
	}
	for _, tool := range []string{"minikube", "kubectl", "docker", "helm"} {
		if !containsString(result.RequiredTools, tool) {
			t.Fatalf("expected required tools to include %s, got %v", tool, result.RequiredTools)
		}
	}
}

func TestGenerateJenkinsK3sHelmChartWithoutDockerfileDoesNotRequireDocker(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "helm/Chart.yaml", "apiVersion: v2\nname: demo\nversion: 0.1.0\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "go",
		Deployment: []string{"helm"},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s

	result := generateJenkins(info, config)

	for _, tool := range []string{"kubectl", "helm"} {
		if !containsString(result.RequiredTools, tool) {
			t.Fatalf("expected required tools to include %s, got %v", tool, result.RequiredTools)
		}
	}
	if containsString(result.RequiredTools, "docker") {
		t.Fatalf("did not expect k3s Helm chart without Dockerfile to require docker, got %v", result.RequiredTools)
	}
	if strings.Contains(result.Content, "docker build") {
		t.Fatalf("did not expect k3s Helm chart without Dockerfile to build image, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsNeverEmitsNamespaceWideImageRewrite(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")
	writeGeneratorFile(t, projectDir, "k8s/deployment.yaml", "apiVersion: apps/v1\nkind: Deployment\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "go",
		Deployment: []string{"kubernetes"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.ImageName = "registry.local/demo/app"
	config.Deployment.ImageInjection = domain.KubernetesImageInjectionWorkloads
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "kubectl apply -f k8s/") {
		t.Fatalf("expected Jenkinsfile to retain the manifest deployment command, content:\n%s", result.Content)
	}
	for _, forbidden := range []string{"kubectl set image", "*=", "--all"} {
		if strings.Contains(result.Content, forbidden) {
			t.Fatalf("did not expect Jenkinsfile to contain unsafe image rewrite fragment %q, content:\n%s", forbidden, result.Content)
		}
	}
}

func TestGenerateJenkinsDeploysKustomizeOverlay(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")
	writeGeneratorFile(t, projectDir, "k8s/kustomization.yaml", "resources:\n  - deployment.yaml\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "go",
		Deployment: []string{"kustomize"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "kubectl apply -k k8s") {
		t.Fatalf("expected Jenkinsfile to deploy Kustomize overlay, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsDeploysDockerComposeThroughKompose(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "docker-compose.yml", "services:\n  app:\n    image: demo/app\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "unknown",
		Deployment: []string{"docker-compose"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "kompose convert -f docker-compose.yml -o k8s/generated") {
		t.Fatalf("expected Jenkinsfile to convert docker-compose with kompose, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "kubectl apply -f k8s/generated") {
		t.Fatalf("expected Jenkinsfile to apply generated manifests, content:\n%s", result.Content)
	}
	if !containsString(result.RequiredTools, "kompose") {
		t.Fatalf("expected required tools to include kompose, got %v", result.RequiredTools)
	}
}

func TestGenerateJenkinsDeploysSkaffoldProject(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")
	writeGeneratorFile(t, projectDir, "skaffold.yaml", "apiVersion: skaffold/v4beta11\nkind: Config\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "go",
		Deployment: []string{"skaffold"},
		Structure:  map[string]bool{"dockerized": true},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "skaffold run") {
		t.Fatalf("expected Jenkinsfile to run skaffold, content:\n%s", result.Content)
	}
	if !containsString(result.RequiredTools, "skaffold") {
		t.Fatalf("expected required tools to include skaffold, got %v", result.RequiredTools)
	}
}

func TestGenerateJenkinsWithoutDeploymentHasNoRequiredDeploymentTools(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
	}
	config := domain.Config{Platform: JenkinsPlatform}

	result := generateJenkins(info, config)

	if len(result.RequiredTools) != 0 {
		t.Fatalf("expected no required deployment tools, got %v", result.RequiredTools)
	}
}

func TestGeneratePipelineRejectsExplicitStrategyWithoutRequiredFiles(t *testing.T) {
	projectDir := t.TempDir()

	info := domain.ProjectInfo{
		Path:     projectDir,
		Language: "go",
	}
	config := domain.Config{
		Platform: JenkinsPlatform,
	}
	config.Deployment.Enabled = true
	config.Deployment.Strategy = "helm"

	if _, err := GeneratePipeline(info, config); err == nil {
		t.Fatalf("expected missing Helm chart error")
	}
}

func TestGenerateJenkinsAddsDeployTemplateWhenNoStrategyDetected(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "requirements.txt", "requests==2.31.0\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "python",
		Deployment: []string{},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Testing.Enabled = false

	result := generateJenkins(info, config)

	if !strings.Contains(result.Content, "stage('Deploy')") {
		t.Fatalf("expected deploy stage template, content:\n%s", result.Content)
	}
	if !strings.Contains(result.Content, "No deployment strategy detected automatically") {
		t.Fatalf("expected deploy template message, content:\n%s", result.Content)
	}
}

func TestGenerateJenkinsSkipsKubeHunterWhenSecurityDisabled(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")
	writeGeneratorFile(t, projectDir, "k8s/deployment.yaml", "apiVersion: apps/v1\nkind: Deployment\n")

	info := domain.ProjectInfo{
		Path:       projectDir,
		Language:   "go",
		Deployment: []string{"kubernetes"},
	}
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Security.Enabled = false

	result := generateJenkins(info, config)

	if strings.Contains(result.Content, "pipeline-kube-hunter-") {
		t.Fatalf("did not expect kube-hunter scan when security is disabled, content:\n%s", result.Content)
	}
}

func writeGeneratorFile(t *testing.T, rootDir, relPath, content string) {
	t.Helper()

	absPath := filepath.Join(rootDir, relPath)
	if err := os.MkdirAll(filepath.Dir(absPath), 0o755); err != nil {
		t.Fatalf("mkdir failed for %s: %v", relPath, err)
	}
	if err := os.WriteFile(absPath, []byte(content), 0o644); err != nil {
		t.Fatalf("write failed for %s: %v", relPath, err)
	}
}

func containsString(values []string, target string) bool {
	for _, value := range values {
		if value == target {
			return true
		}
	}
	return false
}
