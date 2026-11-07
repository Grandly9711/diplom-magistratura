package integration

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"pipeline-tool/internal/analyzer"
	"pipeline-tool/internal/domain"
	"pipeline-tool/internal/generator"
	"pipeline-tool/internal/k8sruntime"
)

const (
	CheckPassed  = "passed"
	CheckFailed  = "failed"
	CheckWarning = "warning"
	CheckUnknown = "unknown"
	CheckNotRun  = "not_run"
)

type minikubeStartConfig struct {
	Profile  string
	Driver   string
	CPUs     string
	Memory   string
	DiskSize string
}

func TestPipeline(projectPath string, options domain.IntegrationOptions) (domain.IntegrationReport, error) {
	options = normalizeIntegrationOptions(options)
	if _, err := k8sruntime.ResolveStrict(options.Kubernetes.Runtime); err != nil {
		return domain.IntegrationReport{}, err
	}
	if err := validateLiveKubernetesTarget(options); err != nil {
		return domain.IntegrationReport{}, err
	}

	outputDir, cleanup, err := prepareOutputDir(options)
	if err != nil {
		return domain.IntegrationReport{}, err
	}
	if cleanup != nil {
		defer cleanup()
	}

	info := analyzer.Detect(projectPath)
	config := domain.Config{
		Platform:  generator.JenkinsPlatform,
		OutputDir: outputDir,
	}
	config.Deployment.Enabled = options.Deployment.Enabled
	config.Deployment.Strategy = options.Deployment.Strategy
	config.Deployment.ImageName = options.Deployment.ImageName
	config.Deployment.ImageInjection = options.Deployment.ImageInjection
	config.Deployment.KubernetesRuntime = options.Kubernetes.Runtime
	config.Deployment.KubernetesCluster = options.Deployment.KubernetesCluster
	config.Deployment.KubernetesContext = options.Deployment.KubernetesContext
	config.Deployment.Namespace = options.Deployment.Namespace
	config.Deployment.Workload = options.Deployment.Workload
	config.Deployment.Container = options.Deployment.Container
	config.Security.Enabled = options.Security.Enabled
	config.Security.KubeBench = options.Security.KubeBench
	config.Security.Kubescape = options.Security.Kubescape
	config.Testing.Enabled = options.Testing.Enabled

	pipeline, err := generator.GeneratePipeline(info, config)
	if err != nil {
		return domain.IntegrationReport{}, err
	}
	content, err := os.ReadFile(pipeline.OutputFile)
	if err != nil {
		return domain.IntegrationReport{}, fmt.Errorf("read generated Jenkinsfile: %w", err)
	}

	report := domain.IntegrationReport{
		ProjectInfo: info,
		Pipeline:    pipeline,
		OutputDir:   outputDir,
		Passed:      true,
	}
	addReportContext(&report, options)

	addPipelineChecks(&report, string(content), info, options)
	if options.CheckTools || options.RunKubernetesChecks {
		addToolChecks(&report, pipeline.RequiredTools, string(content))
	}
	if options.RunKubernetesChecks {
		addKubernetesChecks(&report, options)
	}

	report.Passed = allChecksPassed(report.Checks)
	if options.ReportFile != "" {
		if err := writeReportFile(options.ReportFile, report); err != nil {
			return domain.IntegrationReport{}, err
		}
	}
	return report, nil
}

func normalizeIntegrationOptions(options domain.IntegrationOptions) domain.IntegrationOptions {
	// --failure-tests is itself an explicit opt-in to Kubernetes mutation. It
	// must not silently do nothing when the broader live-check flag is omitted.
	if options.Observability.FailureTests {
		options.RunKubernetesChecks = true
	}
	return options
}

func validateLiveKubernetesTarget(options domain.IntegrationOptions) error {
	if !options.RunKubernetesChecks {
		return nil
	}
	missing := make([]string, 0, 4)
	if strings.TrimSpace(options.Kubernetes.Context) == "" {
		missing = append(missing, "context")
	}
	if strings.TrimSpace(options.Kubernetes.Namespace) == "" {
		missing = append(missing, "namespace")
	}
	if strings.TrimSpace(options.Kubernetes.Workload) == "" {
		missing = append(missing, "workload")
	}
	if strings.TrimSpace(options.Kubernetes.Container) == "" {
		missing = append(missing, "container")
	}
	if len(missing) > 0 {
		return fmt.Errorf("live Kubernetes checks require an exact target; missing %s", strings.Join(missing, ", "))
	}
	return nil
}

func addReportContext(report *domain.IntegrationReport, options domain.IntegrationOptions) {
	if options.RunKubernetesChecks || options.Kubernetes.Watch || options.Kubernetes.Metrics || options.Kubernetes.Events || options.Kubernetes.Logs || strings.TrimSpace(options.Kubernetes.SmokeURL) != "" {
		report.Kubernetes = &domain.KubernetesReport{
			Namespace: kubernetesNamespace(options.Kubernetes),
			Runtime:   kubernetesRuntime(options.Kubernetes),
			Cluster:   strings.TrimSpace(options.Kubernetes.Cluster),
			Context:   strings.TrimSpace(options.Kubernetes.Context),
			Workload:  strings.TrimSpace(options.Kubernetes.Workload),
			Container: strings.TrimSpace(options.Kubernetes.Container),
			Selector:  options.Kubernetes.Selector,
		}
	}
	if options.Observability.Enabled || options.Observability.Dashboards || options.Observability.Prometheus || options.Observability.Grafana || options.Observability.Jenkins || options.Observability.DORA {
		report.Observability = &domain.ObservabilityInfo{
			Prometheus: options.Observability.Prometheus,
			Grafana:    options.Observability.Grafana,
			Jenkins:    options.Observability.Jenkins,
			DORA:       options.Observability.DORA,
		}
	}
}

func writeReportFile(path string, report domain.IntegrationReport) error {
	data, err := json.MarshalIndent(report, "", "  ")
	if err != nil {
		return fmt.Errorf("marshal integration report: %w", err)
	}
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return fmt.Errorf("create report directory: %w", err)
	}
	if err := os.WriteFile(path, append(data, '\n'), 0o644); err != nil {
		return fmt.Errorf("write integration report: %w", err)
	}
	return nil
}

func prepareOutputDir(options domain.IntegrationOptions) (string, func(), error) {
	if options.OutputDir != "" {
		if err := os.MkdirAll(options.OutputDir, 0o755); err != nil {
			return "", nil, err
		}
		return options.OutputDir, nil, nil
	}

	dir, err := os.MkdirTemp("", "pipeline-tool-integration-*")
	if err != nil {
		return "", nil, err
	}
	if options.KeepOutput {
		return dir, nil, nil
	}
	return dir, func() { _ = os.RemoveAll(dir) }, nil
}

func addPipelineChecks(report *domain.IntegrationReport, content string, info domain.ProjectInfo, options domain.IntegrationOptions) {
	addCheck(report, "Jenkinsfile generated", content != "", "Jenkinsfile is present and non-empty")
	addCheck(report, "Jenkins declarative pipeline", strings.Contains(content, "pipeline {"), "Pipeline has declarative Jenkins root")
	addCheck(report, "Build stage", strings.Contains(content, "stage('Build')"), "Pipeline includes build stage")
	addCheck(report, "Only Jenkins artifacts", report.Pipeline.Filename == "Jenkinsfile" && report.Pipeline.Platform == generator.JenkinsPlatform, "Pipeline generator produced Jenkins output only")

	if options.Testing.Enabled && (info.Testing || info.Language == "python") {
		addCheck(report, "Test stage", strings.Contains(content, "stage('Test')"), "Pipeline includes test stage when testing is expected")
	}

	if options.Deployment.Enabled {
		addCheck(report, "Deploy stage", strings.Contains(content, "stage('Deploy')"), "Pipeline includes deploy stage")
		if requiresKubernetes(content) {
			addCheck(report, "Kubernetes bootstrap stage", strings.Contains(content, "stage('Ensure Minikube Cluster')") || strings.Contains(content, "stage('Ensure Kubernetes Cluster')"), "Pipeline verifies Kubernetes access before deploy")
			addCheck(report, "Kubectl orchestration command", strings.Contains(content, "kubectl "), "Pipeline uses kubectl to orchestrate Kubernetes resources")
		}
	}
}

func addToolChecks(report *domain.IntegrationReport, requiredTools []string, content string) {
	if len(requiredTools) == 0 {
		requiredTools = requiredToolsFromContent(content)
	}
	for _, tool := range requiredTools {
		_, err := exec.LookPath(tool)
		addCheck(report, "Tool available: "+tool, err == nil, "Required executable is available in PATH")
	}
}

func addKubernetesChecks(report *domain.IntegrationReport, options domain.IntegrationOptions) {
	runtime := kubernetesRuntime(options.Kubernetes)
	if report.Kubernetes == nil {
		report.Kubernetes = &domain.KubernetesReport{
			Namespace: kubernetesNamespace(options.Kubernetes),
			Runtime:   runtime,
			Cluster:   strings.TrimSpace(options.Kubernetes.Cluster),
			Context:   strings.TrimSpace(options.Kubernetes.Context),
			Workload:  strings.TrimSpace(options.Kubernetes.Workload),
			Container: strings.TrimSpace(options.Kubernetes.Container),
			Selector:  options.Kubernetes.Selector,
		}
	}
	if options.Observability.FailureTests && !options.Kubernetes.Metrics {
		addResilienceMeasurementCheck(report, options, false)
		resilience := domain.ResilienceReport{Enabled: true}
		addResilienceTestResult(&resilience, notRunTest("Kubernetes resilience preflight", "", "metrics collection is disabled"))
		report.Kubernetes.Resilience = &resilience
		addKubernetesResilienceChecks(report, resilience)
		return
	}
	if !ensureKubernetesRuntimeTools(report, runtime) {
		return
	}

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Minute)
	defer cancel()

	if runtime == domain.KubernetesRuntimeMinikube {
		minikubeConfig := minikubeStartConfigFromEnv()
		minikubeConfig.Profile = strings.TrimSpace(options.Kubernetes.Context)
		if err := run(ctx, "minikube", minikubeConfig.statusArgs()...); err != nil {
			addCheck(report, "Minikube cluster", false, "observe-only check requires an already running explicit profile; no cluster was started: "+err.Error())
			return
		}
		addCheck(report, "Minikube cluster", true, "explicit minikube profile is already running; observation did not provision or switch context")
	}

	pinned, releaseSnapshot, err := pinKubernetesContext(ctx, options.Kubernetes, runOutput)
	if err != nil {
		addCheck(report, "Kubernetes cluster binding", false, err.Error())
		return
	}
	defer releaseSnapshot()
	options.Kubernetes = pinned
	if err := verifyKubernetesClusterBinding(ctx, options.Kubernetes, runOutput); err != nil {
		addCheck(report, "Kubernetes cluster binding", false, err.Error())
		return
	}
	if err := run(ctx, "kubectl", scopedKubectlArgs(options.Kubernetes, "cluster-info")...); err != nil {
		addCheck(report, "Kubernetes API", false, "kubectl cannot reach the explicitly selected cluster API: "+err.Error())
		return
	}
	addCheck(report, "Kubernetes API", true, "kubectl can reach the explicitly selected Kubernetes API")

	targetRunner := scopedKubernetesRunner(options.Kubernetes, runOutput)
	target, err := selectResilienceDeploymentInfo(ctx, options.Kubernetes, targetRunner)
	if err != nil {
		addCheck(report, "Kubernetes exact target", false, err.Error())
		return
	}
	if !target.identified() {
		addCheck(report, "Kubernetes exact target", false, "deployment identity is incomplete; name and uid are required")
		return
	}
	if !target.hasContainer(options.Kubernetes.Container) {
		addCheck(report, "Kubernetes exact target", false, fmt.Sprintf("container %q is not present in deployment/%s", strings.TrimSpace(options.Kubernetes.Container), target.Name))
		return
	}
	addCheck(report, "Kubernetes exact target", true, fmt.Sprintf("observed deployment/%s uid=%s container=%s", target.Name, target.UID, strings.TrimSpace(options.Kubernetes.Container)))

	snapshots, err := collectKubernetesSnapshots(ctx, options.Kubernetes, nil)
	if err != nil {
		addCheck(report, "Kubernetes workload snapshot", false, "failed to collect Kubernetes workload state: "+err.Error())
		return
	}
	report.Kubernetes.Snapshots = append(report.Kubernetes.Snapshots, snapshots...)

	snapshot := snapshots[len(snapshots)-1]
	addCheck(report, "Kubernetes nodes ready", snapshot.TotalNodes > 0 && snapshot.ReadyNodes == snapshot.TotalNodes, fmt.Sprintf("Ready nodes: %d/%d", snapshot.ReadyNodes, snapshot.TotalNodes))
	addCheck(report, "Kubernetes pods ready", snapshot.TotalPods > 0 && snapshot.ReadyPods == snapshot.TotalPods, fmt.Sprintf("Ready pods: %d/%d, restarts: %d", snapshot.ReadyPods, snapshot.TotalPods, snapshot.RestartCount))
	addCheck(report, "Kubernetes deployments available", snapshot.TotalDeployments == 0 || snapshot.AvailableDeployments == snapshot.TotalDeployments, fmt.Sprintf("Available deployments: %d/%d", snapshot.AvailableDeployments, snapshot.TotalDeployments))
	addCheck(report, "Kubernetes service endpoints", snapshot.TotalServices == 0 || snapshot.ReadyServices == snapshot.TotalServices, fmt.Sprintf("Services with endpoints: %d/%d", snapshot.ReadyServices, snapshot.TotalServices))
	if options.Kubernetes.Watch {
		addCheck(report, "Kubernetes watch snapshots", len(snapshots) > 1, fmt.Sprintf("Collected snapshots: %d", len(snapshots)))
	}
	metricsCollected := false
	if options.Kubernetes.Metrics {
		metrics, err := collectKubernetesMetrics(ctx, options.Kubernetes)
		if err != nil {
			addWarning(report, "Kubernetes metrics", "metrics unavailable: "+err.Error())
		} else {
			report.Metrics = &metrics
			metricsCollected = resilienceMetricsUsable(metrics)
			message := fmt.Sprintf("Collected metrics: nodes=%d pods=%d", len(metrics.Nodes), len(metrics.Pods))
			if metricsCollected {
				addCheck(report, "Kubernetes metrics", true, message)
			} else {
				addWarning(report, "Kubernetes metrics", "metrics output is incomplete; "+message)
			}
		}
	}
	if options.Kubernetes.Events {
		events, err := collectKubernetesEvents(ctx, options.Kubernetes)
		if err != nil {
			addWarning(report, "Kubernetes events", "events unavailable: "+err.Error())
		} else {
			report.Kubernetes.Events = events
			if len(events) > 0 {
				addWarning(report, "Kubernetes events", eventSummary(events))
			} else {
				addCheck(report, "Kubernetes events", true, eventSummary(events))
			}
		}
	}
	if options.Kubernetes.Logs {
		logs := collectDegradedPodLogs(ctx, options.Kubernetes, snapshot)
		report.Kubernetes.Logs = logs
		if len(logs) == 0 {
			addCheck(report, "Kubernetes degraded pod logs", true, "No degraded pods found for log collection")
		} else {
			addWarning(report, "Kubernetes degraded pod logs", fmt.Sprintf("Collected log entries: %d", len(logs)))
		}
	}
	if strings.TrimSpace(options.Kubernetes.SmokeURL) != "" {
		addHTTPSmokeCheck(report, collectHTTPSmokeCheck(ctx, "HTTP smoke check", options.Kubernetes.SmokeURL, nil))
	}
	if options.Observability.FailureTests {
		measurementReady := addResilienceMeasurementCheck(report, options, metricsCollected)
		resilience := domain.ResilienceReport{Enabled: true}
		if measurementReady {
			resilience = collectKubernetesResilience(ctx, options.Kubernetes, nil)
		} else {
			reason := "metrics collection is disabled"
			if options.Kubernetes.Metrics {
				reason = "requested metrics could not be collected"
			}
			addResilienceTestResult(&resilience, notRunTest("Kubernetes resilience preflight", "", reason))
		}
		report.Kubernetes.Resilience = &resilience
		addKubernetesResilienceChecks(report, resilience)
		if strings.TrimSpace(options.Kubernetes.SmokeURL) != "" {
			addHTTPSmokeCheck(report, collectHTTPSmokeCheck(ctx, "HTTP smoke check after failure tests", options.Kubernetes.SmokeURL, nil))
		}
	}
}

func requiresKubernetes(content string) bool {
	for _, tool := range []string{"minikube", "kubectl", "helm", "skaffold"} {
		if commandReferenced(content, tool) {
			return true
		}
	}
	return false
}

func requiredToolsFromContent(content string) []string {
	required := []string{}
	for _, tool := range []string{"minikube", "kubectl", "docker", "helm", "skaffold", "kompose", "timeout"} {
		if commandReferenced(content, tool) {
			required = append(required, tool)
		}
	}
	return required
}

func commandReferenced(content, command string) bool {
	pattern := `(^|[^A-Za-z0-9_./-])` + regexp.QuoteMeta(command) + `($|[^A-Za-z0-9_-])`
	return regexp.MustCompile(pattern).FindStringIndex(content) != nil
}

func ensureKubernetesRuntimeTools(report *domain.IntegrationReport, runtime string) bool {
	for _, tool := range kubernetesRuntimeTools(runtime) {
		name := "Tool available: " + tool
		if hasPassed(report.Checks, name) {
			continue
		}
		if hasFailed(report.Checks, name) {
			addCheck(report, "Kubernetes live check", false, runtime+" runtime requires "+strings.Join(kubernetesRuntimeTools(runtime), " and "))
			return false
		}
		_, err := exec.LookPath(tool)
		addCheck(report, name, err == nil, "Required executable is available in PATH")
		if err != nil {
			addCheck(report, "Kubernetes live check", false, runtime+" runtime requires "+strings.Join(kubernetesRuntimeTools(runtime), " and "))
			return false
		}
	}
	return true
}

func kubernetesRuntimeTools(runtime string) []string {
	switch runtime {
	case domain.KubernetesRuntimeMinikube:
		return []string{"minikube", "kubectl"}
	default:
		return []string{"kubectl"}
	}
}

func kubernetesRuntime(options domain.KubernetesOptions) string {
	return k8sruntime.Resolve(options.Runtime)
}

func minikubeStartConfigFromEnv() minikubeStartConfig {
	return minikubeStartConfig{
		Profile:  envDefault("MINIKUBE_PROFILE", "minikube"),
		Driver:   envDefault("MINIKUBE_DRIVER", "docker"),
		CPUs:     envDefault("MINIKUBE_CPUS", "2"),
		Memory:   envDefault("MINIKUBE_MEMORY", "4096"),
		DiskSize: envDefault("MINIKUBE_DISK_SIZE", "10g"),
	}
}

func envDefault(key, fallback string) string {
	value := strings.TrimSpace(os.Getenv(key))
	if value == "" {
		return fallback
	}
	return value
}

func (config minikubeStartConfig) statusArgs() []string {
	return []string{"-p", config.Profile, "status"}
}

func (config minikubeStartConfig) startArgs() []string {
	return []string{
		"start",
		"-p", config.Profile,
		"--keep-context",
		"--driver=" + config.Driver,
		"--cpus=" + config.CPUs,
		"--memory=" + config.Memory,
		"--disk-size=" + config.DiskSize,
	}
}

func addCheck(report *domain.IntegrationReport, name string, passed bool, message string) {
	status := CheckPassed
	if !passed {
		status = CheckFailed
	}
	report.Checks = append(report.Checks, domain.IntegrationCheck{
		Name:    name,
		Status:  status,
		Message: message,
	})
}

func addWarning(report *domain.IntegrationReport, name string, message string) {
	report.Checks = append(report.Checks, domain.IntegrationCheck{
		Name:    name,
		Status:  CheckWarning,
		Message: message,
	})
}

func addKubernetesResilienceChecks(report *domain.IntegrationReport, resilience domain.ResilienceReport) {
	for _, test := range resilience.Tests {
		message := test.Message
		if test.RecoverySeconds > 0 {
			message = fmt.Sprintf("%s; recovery %.2fs", message, test.RecoverySeconds)
		}
		switch test.Status {
		case CheckPassed:
			addCheck(report, test.Name, true, message)
		case CheckWarning:
			addWarning(report, test.Name, message)
		case CheckUnknown:
			addCheck(report, test.Name, false, "outcome=unknown; "+message)
		case CheckNotRun:
			addCheck(report, test.Name, false, "outcome=not_run; "+message)
		default:
			addCheck(report, test.Name, false, message)
		}
	}
}

func addResilienceMeasurementCheck(report *domain.IntegrationReport, options domain.IntegrationOptions, metricsCollected bool) bool {
	if options.Kubernetes.Metrics && metricsCollected {
		addCheck(report, "Kubernetes resilience measurement", true, "usable node and target pod metrics were collected for failure tests")
		return true
	}
	reason := "metrics collection is disabled"
	if options.Kubernetes.Metrics {
		reason = "requested metrics could not be collected"
	}
	addCheck(report, "Kubernetes resilience measurement", false, "failure tests require usable metrics; "+reason+"; recovery scenarios were not run")
	return false
}

func resilienceMetricsUsable(metrics domain.MetricsReport) bool {
	return len(metrics.Nodes) > 0 && len(metrics.Pods) > 0
}

func allChecksPassed(checks []domain.IntegrationCheck) bool {
	for _, check := range checks {
		if check.Status != CheckPassed && check.Status != CheckWarning {
			return false
		}
	}
	return true
}

func hasPassed(checks []domain.IntegrationCheck, name string) bool {
	for _, check := range checks {
		if check.Name == name && check.Status == CheckPassed {
			return true
		}
	}
	return false
}

func hasFailed(checks []domain.IntegrationCheck, name string) bool {
	for _, check := range checks {
		if check.Name == name && check.Status == CheckFailed {
			return true
		}
	}
	return false
}

func run(ctx context.Context, name string, args ...string) error {
	cmd := exec.CommandContext(ctx, name, args...)
	cmd.Dir = filepath.Clean(".")
	output, err := cmd.CombinedOutput()
	if err != nil {
		return fmt.Errorf("%s %s failed: %w: %s", name, strings.Join(args, " "), err, strings.TrimSpace(string(output)))
	}
	return nil
}
