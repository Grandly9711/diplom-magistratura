package cli

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestReorderArgsMovesPositionalToEnd(t *testing.T) {
	input := []string{"./project", "--platform", "jenkins", "--deploy", "--output", "./out", "--image", "demo/app"}
	got := reorderArgs(input)

	want := []string{"--platform", "jenkins", "--deploy", "--output", "./out", "--image", "demo/app", "./project"}
	if len(got) != len(want) {
		t.Fatalf("length mismatch: got=%v want=%v", got, want)
	}
	for i := range want {
		if got[i] != want[i] {
			t.Fatalf("arg mismatch at %d: got=%v want=%v", i, got, want)
		}
	}
}

func TestReorderArgsMovesNewStringFlagsWithValues(t *testing.T) {
	input := []string{"./project", "--namespace", "demo", "--kubernetes-runtime", "k3s", "--kube-cluster", "lab", "--kube-context", "lab-admin", "--workload", "api", "--container", "application", "--image-injection", "workloads", "--selector", "app=api", "--smoke-url", "http://127.0.0.1:8080/health", "--watch-interval", "2s", "--watch-duration", "1m", "--output-report", "./out/report.json"}
	got := reorderArgs(input)

	want := []string{"--namespace", "demo", "--kubernetes-runtime", "k3s", "--kube-cluster", "lab", "--kube-context", "lab-admin", "--workload", "api", "--container", "application", "--image-injection", "workloads", "--selector", "app=api", "--smoke-url", "http://127.0.0.1:8080/health", "--watch-interval", "2s", "--watch-duration", "1m", "--output-report", "./out/report.json", "./project"}
	if len(got) != len(want) {
		t.Fatalf("length mismatch: got=%v want=%v", got, want)
	}
	for i := range want {
		if got[i] != want[i] {
			t.Fatalf("arg mismatch at %d: got=%v want=%v", i, got, want)
		}
	}
}

func TestRunGenerateRejectsNonJenkinsPlatform(t *testing.T) {
	projectDir := t.TempDir()
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{"pipeline-tool", "generate", projectDir, "--platform", "gitlab-ci"})
	if code != 1 {
		t.Fatalf("expected exit code 1, got %d", code)
	}
}

func TestRunGenerateWithoutPathReturnsError(t *testing.T) {
	code := Run([]string{"pipeline-tool", "generate"})
	if code != 1 {
		t.Fatalf("expected exit code 1, got %d", code)
	}
}

func TestRunGenerateWithUnknownFlagReturnsError(t *testing.T) {
	projectDir := t.TempDir()
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{"pipeline-tool", "generate", projectDir, "--bad-flag"})
	if code != 1 {
		t.Fatalf("expected exit code 1, got %d", code)
	}
}

func TestRunAnalyzeWithMissingPathReturnsError(t *testing.T) {
	code := Run([]string{"pipeline-tool", "analyze", filepath.Join(t.TempDir(), "missing")})
	if code != 1 {
		t.Fatalf("expected exit code 1, got %d", code)
	}
}

func TestRunAnalyzeReturnsZero(t *testing.T) {
	projectDir := t.TempDir()
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{"pipeline-tool", "analyze", projectDir})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}
}

func TestRunGenerateWritesPipelineFile(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{
		"pipeline-tool",
		"generate",
		projectDir,
		"--output",
		outputDir,
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}

	if _, err := os.Stat(filepath.Join(outputDir, "Jenkinsfile")); err != nil {
		t.Fatalf("expected generated Jenkinsfile: %v", err)
	}
}

func TestRunGenerateWritesObservabilityAssets(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{
		"pipeline-tool",
		"generate",
		projectDir,
		"--output",
		outputDir,
		"--observability",
		"--prometheus",
		"--grafana",
		"--jenkins-metrics",
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}

	for _, relPath := range []string{
		"observability/prometheus/prometheus.yml",
		"observability/prometheus/alert-rules.yml",
		"observability/grafana/dashboards/kubernetes-overview.json",
		"observability/grafana/dashboards/pipeline-observability.json",
		"observability/jenkins/pipeline-metrics.md",
	} {
		if _, err := os.Stat(filepath.Join(outputDir, relPath)); err != nil {
			t.Fatalf("expected observability asset %s: %v", relPath, err)
		}
	}
}

func TestRunGenerateWithBenchmarksAddsBenchmarkStage(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{
		"pipeline-tool",
		"generate",
		projectDir,
		"--output",
		outputDir,
		"--benchmarks",
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}

	data, err := os.ReadFile(filepath.Join(outputDir, "Jenkinsfile"))
	if err != nil {
		t.Fatalf("expected generated Jenkinsfile: %v", err)
	}
	content := string(data)
	if !strings.Contains(content, "stage('Benchmark')") {
		t.Fatalf("expected benchmark stage, content:\n%s", content)
	}
	if !strings.Contains(content, "go test -bench=. ./...") {
		t.Fatalf("expected Go benchmark command, content:\n%s", content)
	}
}

func TestRunGenerateWithKubeBenchAddsSecurityScanStage(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{
		"pipeline-tool",
		"generate",
		projectDir,
		"--output",
		outputDir,
		"--kube-bench",
		"--kube-bench-benchmark",
		"cis-1.9",
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}

	data, err := os.ReadFile(filepath.Join(outputDir, "Jenkinsfile"))
	if err != nil {
		t.Fatalf("expected generated Jenkinsfile: %v", err)
	}
	content := string(data)
	if !strings.Contains(content, "stage('Security Scan')") {
		t.Fatalf("expected security scan stage, content:\n%s", content)
	}
	if !strings.Contains(content, "pipeline-kube-bench-") {
		t.Fatalf("expected kube-bench command, content:\n%s", content)
	}
	if !strings.Contains(content, `"--benchmark","cis-1.9"`) {
		t.Fatalf("expected benchmark flag threaded through reorderArgs, content:\n%s", content)
	}
}

func TestRunGenerateWithKubescapeAddsSecurityScanStage(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{
		"pipeline-tool",
		"generate",
		projectDir,
		"--output",
		outputDir,
		"--kubescape",
		"--kubescape-framework",
		"nsa,cis",
		"--kubescape-threshold",
		"80",
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}

	data, err := os.ReadFile(filepath.Join(outputDir, "Jenkinsfile"))
	if err != nil {
		t.Fatalf("expected generated Jenkinsfile: %v", err)
	}
	content := string(data)
	if !strings.Contains(content, "kubescape scan framework nsa,cis") {
		t.Fatalf("expected kubescape command with frameworks, content:\n%s", content)
	}
	if !strings.Contains(content, "--compliance-threshold 80") {
		t.Fatalf("expected threshold threaded through reorderArgs, content:\n%s", content)
	}
}

func TestRunGenerateWithDORAAddsDORAReportStage(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{
		"pipeline-tool",
		"generate",
		projectDir,
		"--output",
		outputDir,
		"--dora",
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}

	data, err := os.ReadFile(filepath.Join(outputDir, "Jenkinsfile"))
	if err != nil {
		t.Fatalf("expected generated Jenkinsfile: %v", err)
	}
	content := string(data)
	if !strings.Contains(content, "stage('Publish DORA Report')") {
		t.Fatalf("expected DORA report stage, content:\n%s", content)
	}
	if !strings.Contains(content, "dora-report.json") {
		t.Fatalf("expected DORA report artifact, content:\n%s", content)
	}
}

func TestRunPipelineIntegrationTestReturnsZero(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")
	writeCliFile(t, projectDir, "main_test.go", "package main\n\nimport \"testing\"\n\nfunc TestSmoke(t *testing.T) {}\n")

	code := Run([]string{
		"pipeline-tool",
		"test-pipeline",
		projectDir,
		"--output",
		outputDir,
		"--keep-output",
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}

	if _, err := os.Stat(filepath.Join(outputDir, "Jenkinsfile")); err != nil {
		t.Fatalf("expected integration test to generate Jenkinsfile: %v", err)
	}
}

func TestRunPipelineIntegrationAcceptsObservabilityFlags(t *testing.T) {
	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	reportFile := filepath.Join(projectDir, "reports", "integration-report.json")
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{
		"pipeline-tool",
		"test-pipeline",
		projectDir,
		"--output",
		outputDir,
		"--output-report",
		reportFile,
		"--namespace",
		"demo",
		"--kube-cluster",
		"lab",
		"--kube-context",
		"lab-admin",
		"--workload",
		"api",
		"--container",
		"application",
		"--kubernetes-runtime",
		"k3s",
		"--selector",
		"app=api",
		"--smoke-url",
		"http://127.0.0.1:8080/health",
		"--watch",
		"--watch-interval",
		"2s",
		"--watch-duration",
		"5s",
		"--metrics",
		"--events",
		"--logs",
		"--observability",
		"--dashboards",
		"--prometheus",
		"--grafana",
		"--jenkins-metrics",
		"--benchmarks",
		"--dora",
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}
	if _, err := os.Stat(reportFile); err != nil {
		t.Fatalf("expected integration report: %v", err)
	}
	data, err := os.ReadFile(reportFile)
	if err != nil {
		t.Fatalf("expected integration report data: %v", err)
	}
	if !strings.Contains(string(data), `"runtime": "k3s"`) {
		t.Fatalf("expected integration report to include k3s runtime, content:\n%s", string(data))
	}
	for _, fragment := range []string{`"cluster": "lab"`, `"context": "lab-admin"`, `"workload": "api"`, `"container": "application"`} {
		if !strings.Contains(string(data), fragment) {
			t.Fatalf("expected integration report to include %s, content:\n%s", fragment, string(data))
		}
	}
}

func TestPipelineFlagsAcceptFailureTestOptions(t *testing.T) {
	flagSet := newCLIFlagSet("test-pipeline")
	flags := registerPipelineFlags(flagSet)
	if err := flagSet.Parse([]string{"--failure-tests", "--scale-failure-test"}); err != nil {
		t.Fatalf("parse failed: %v", err)
	}
	options := flags.options()
	if !options.failureTests || !options.scaleFailureTest {
		t.Fatalf("expected both failure-test options, got %#v", options)
	}
}

func TestScaleFailureTestRequiresFailureTests(t *testing.T) {
	if validateFailureTestOptions(cliOptions{scaleFailureTest: true}) {
		t.Fatal("scale failure test must not be accepted without the failure-test opt-in")
	}
	if !validateFailureTestOptions(cliOptions{failureTests: true, scaleFailureTest: true}) {
		t.Fatal("expected the explicitly enabled scale failure test to be accepted")
	}
}

func TestLiveKubernetesChecksRequireExactTarget(t *testing.T) {
	base := cliOptions{runKubernetesChecks: true, namespace: "demo"}
	if validateKubernetesTargetOptions(base, true) {
		t.Fatal("expected an incomplete live target to be rejected")
	}
	base.kubernetesContext = "lab-admin"
	base.workload = "api"
	base.container = "application"
	if !validateKubernetesTargetOptions(base, true) {
		t.Fatal("expected an exact live target to be accepted")
	}
}

func TestPipelineFlagsAcceptRunKubernetesAlias(t *testing.T) {
	flagSet := newCLIFlagSet("test-pipeline")
	flags := registerPipelineFlags(flagSet)

	if err := flagSet.Parse([]string{"--run-kubernetes"}); err != nil {
		t.Fatalf("parse failed: %v", err)
	}

	options := flags.options()
	if !options.runKubernetesChecks {
		t.Fatalf("expected --run-kubernetes alias to enable runKubernetesChecks")
	}
}

func TestPipelineFlagsAcceptKubernetesRuntime(t *testing.T) {
	flagSet := newCLIFlagSet("test-pipeline")
	flags := registerPipelineFlags(flagSet)

	if err := flagSet.Parse([]string{"--kubernetes-runtime", "k3s", "--image-injection", "workloads"}); err != nil {
		t.Fatalf("parse failed: %v", err)
	}

	options := flags.options()
	if options.kubernetesRuntime != "k3s" {
		t.Fatalf("expected k3s runtime, got %q", options.kubernetesRuntime)
	}
	if options.imageInjection != "workloads" {
		t.Fatalf("expected workloads image injection, got %q", options.imageInjection)
	}
}

func TestPipelineFlagsDefaultToRuntimeResolver(t *testing.T) {
	flagSet := newCLIFlagSet("test-pipeline")
	flags := registerPipelineFlags(flagSet)

	if err := flagSet.Parse(nil); err != nil {
		t.Fatalf("parse failed: %v", err)
	}

	options := flags.options()
	if options.kubernetesRuntime != "" {
		t.Fatalf("expected empty runtime so resolver can use env/default, got %q", options.kubernetesRuntime)
	}
}

func TestRunGenerateUsesKubernetesRuntimeEnvironment(t *testing.T) {
	t.Setenv("KUBERNETES_RUNTIME", "k3s")

	projectDir := t.TempDir()
	outputDir := filepath.Join(projectDir, "out")
	writeCliFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")

	code := Run([]string{
		"pipeline-tool",
		"generate",
		projectDir,
		"--output",
		outputDir,
		"--deploy",
		"--image",
		"registry.local/demo/app",
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}

	data, err := os.ReadFile(filepath.Join(outputDir, "Jenkinsfile"))
	if err != nil {
		t.Fatalf("expected generated Jenkinsfile: %v", err)
	}
	content := string(data)
	if !strings.Contains(content, "stage('Ensure Kubernetes Cluster')") {
		t.Fatalf("expected k3s runtime to generate generic Kubernetes stage, content:\n%s", content)
	}
	if strings.Contains(content, "minikube start") {
		t.Fatalf("did not expect env-selected k3s runtime to generate minikube start, content:\n%s", content)
	}
}

func TestRunGenerateRejectsUnsupportedKubernetesRuntime(t *testing.T) {
	projectDir := t.TempDir()
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{"pipeline-tool", "generate", projectDir, "--kubernetes-runtime", "ks3"})
	if code != 1 {
		t.Fatalf("expected exit code 1, got %d", code)
	}
}

func TestRunGenerateRejectsUnsupportedKubernetesRuntimeEnvironment(t *testing.T) {
	t.Setenv("KUBERNETES_RUNTIME", "ks3")

	projectDir := t.TempDir()
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{"pipeline-tool", "generate", projectDir})
	if code != 1 {
		t.Fatalf("expected exit code 1, got %d", code)
	}
}

func TestRunGenerateRejectsUnsupportedImageInjection(t *testing.T) {
	projectDir := t.TempDir()
	writeCliFile(t, projectDir, "go.mod", "module example.com/app\n\ngo 1.23\n")

	code := Run([]string{"pipeline-tool", "generate", projectDir, "--image-injection", "magic"})
	if code != 1 {
		t.Fatalf("expected exit code 1, got %d", code)
	}
}

func TestRunDORAReportWritesSummary(t *testing.T) {
	inputDir := t.TempDir()
	outputReport := filepath.Join(inputDir, "reports", "dora-summary.json")
	prometheusOutput := filepath.Join(inputDir, "reports", "dora.prom")
	writeCliFile(t, inputDir, "build-1/dora-report.json", `{
  "commit": "a1",
  "branch": "main",
  "build_started_at": "2026-06-01T10:00:00Z",
  "deployed_at": "2026-06-01T10:03:00Z",
  "deployment_status": "success",
  "deployment_strategy": "docker",
  "rollback": false,
  "recovery_time_seconds": 0
}`)

	code := Run([]string{
		"pipeline-tool",
		"report-dora",
		"--input",
		inputDir,
		"--output-report",
		outputReport,
		"--prometheus-output",
		prometheusOutput,
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}

	data, err := os.ReadFile(outputReport)
	if err != nil {
		t.Fatalf("expected DORA summary report: %v", err)
	}
	if !strings.Contains(string(data), `"successful_deployments": 1`) {
		t.Fatalf("expected successful deployment metric, content:\n%s", string(data))
	}
	for _, fragment := range []string{
		`"approximation": true`,
		`"lead_time_source": "build_started_at"`,
		`"frequency_window_days": 1`,
		`"notes": [`,
	} {
		if !strings.Contains(string(data), fragment) {
			t.Fatalf("expected DORA summary to include %q, content:\n%s", fragment, string(data))
		}
	}

	prometheusData, err := os.ReadFile(prometheusOutput)
	if err != nil {
		t.Fatalf("expected DORA Prometheus metrics: %v", err)
	}
	if !strings.Contains(string(prometheusData), "pipeline_tool_dora_successful_deployments_total 1") {
		t.Fatalf("expected successful deployment Prometheus metric, content:\n%s", string(prometheusData))
	}
	if !strings.Contains(string(prometheusData), `pipeline_tool_dora_info{approximation="true",lead_time_source="build_started_at"`) {
		t.Fatalf("expected DORA Prometheus metadata, content:\n%s", string(prometheusData))
	}
}

func TestRunDORAReportAcceptsDORAPrometheusAlias(t *testing.T) {
	inputDir := t.TempDir()
	prometheusOutput := filepath.Join(inputDir, "reports", "dora.prom")
	writeCliFile(t, inputDir, "build-1/dora-report.json", `{
  "commit": "a1",
  "branch": "main",
  "build_started_at": "2026-06-01T10:00:00Z",
  "deployed_at": "2026-06-01T10:03:00Z",
  "deployment_status": "success",
  "deployment_strategy": "docker",
  "rollback": false,
  "recovery_time_seconds": 0
}`)

	code := Run([]string{
		"pipeline-tool",
		"report-dora",
		"--input",
		inputDir,
		"--dora-prometheus",
		prometheusOutput,
	})
	if code != 0 {
		t.Fatalf("expected exit code 0, got %d", code)
	}

	prometheusData, err := os.ReadFile(prometheusOutput)
	if err != nil {
		t.Fatalf("expected DORA Prometheus metrics: %v", err)
	}
	if !strings.Contains(string(prometheusData), "pipeline_tool_dora_successful_deployments_total 1") {
		t.Fatalf("expected successful deployment Prometheus metric, content:\n%s", string(prometheusData))
	}
}

func TestRunDORAReportRequiresInput(t *testing.T) {
	code := Run([]string{"pipeline-tool", "report-dora"})
	if code != 1 {
		t.Fatalf("expected exit code 1, got %d", code)
	}
}

func writeCliFile(t *testing.T, rootDir, relPath, content string) {
	t.Helper()

	absPath := filepath.Join(rootDir, relPath)
	if err := os.MkdirAll(filepath.Dir(absPath), 0o755); err != nil {
		t.Fatalf("mkdir failed for %s: %v", relPath, err)
	}
	if err := os.WriteFile(absPath, []byte(content), 0o644); err != nil {
		t.Fatalf("write failed for %s: %v", relPath, err)
	}
}

// An omitted --namespace must not be mistaken for an explicit choice of the
// default namespace: live checks mutate or observe the exact target, so the
// operator has to name its namespace.
func TestLiveKubernetesChecksRequireExplicitNamespaceFlag(t *testing.T) {
	parse := func(args ...string) cliOptions {
		t.Helper()
		flagSet := newCLIFlagSet("test-pipeline")
		flags := registerPipelineFlags(flagSet)
		if err := flagSet.Parse(args); err != nil {
			t.Fatalf("parse failed: %v", err)
		}
		return flags.options()
	}
	target := []string{"--run-kubernetes-checks", "--kube-context", "lab-admin", "--workload", "api", "--container", "application"}

	if validateKubernetesTargetOptions(parse(target...), true) {
		t.Fatal("expected live checks without --namespace to be rejected")
	}
	if !validateKubernetesTargetOptions(parse(append(target, "--namespace", "default")...), true) {
		t.Fatal("expected an explicitly named default namespace to be accepted")
	}
	if !validateKubernetesTargetOptions(parse("--namespace", ""), false) {
		t.Fatal("generation without live checks must not require a namespace")
	}
}
