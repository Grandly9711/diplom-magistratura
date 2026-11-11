package generator

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"pipeline-tool/internal/domain"
	"pipeline-tool/internal/k8sruntime"
	"pipeline-tool/internal/projectfs"
)

const JenkinsPlatform = "jenkins"

var supportedDeploymentStrategies = []string{
	"skaffold",
	"helm",
	"kustomize",
	"kubernetes",
	"docker-compose",
	"docker",
}

func GeneratePipeline(info domain.ProjectInfo, config domain.Config) (domain.PipelineResult, error) {
	if config.Platform == "" {
		config.Platform = JenkinsPlatform
	}
	if config.Platform != JenkinsPlatform {
		return domain.PipelineResult{}, fmt.Errorf("unsupported CI/CD platform: %s. Only Jenkins is supported", config.Platform)
	}
	if config.Deployment.Strategy != "" && !isSupportedDeploymentStrategy(config.Deployment.Strategy) {
		return domain.PipelineResult{}, fmt.Errorf("unsupported deployment strategy: %s. Supported strategies: %s", config.Deployment.Strategy, strings.Join(supportedDeploymentStrategies, ", "))
	}
	if _, err := k8sruntime.ResolveStrict(config.Deployment.KubernetesRuntime); err != nil {
		return domain.PipelineResult{}, err
	}
	if !isSupportedImageInjection(config.Deployment.ImageInjection) {
		return domain.PipelineResult{}, fmt.Errorf("unsupported image injection mode: %s. Supported modes: %s, %s", config.Deployment.ImageInjection, domain.KubernetesImageInjectionNone, domain.KubernetesImageInjectionWorkloads)
	}
	if err := validateKubernetesImageInjection(config); err != nil {
		return domain.PipelineResult{}, err
	}
	if err := validateCommandInputs(info, config); err != nil {
		return domain.PipelineResult{}, err
	}
	if config.Deployment.Enabled && config.Deployment.Strategy != "" {
		if err := validateExplicitDeploymentStrategy(info.Path, config.Deployment.Strategy); err != nil {
			return domain.PipelineResult{}, err
		}
	}
	if err := validateKubernetesImageDelivery(info, config); err != nil {
		return domain.PipelineResult{}, err
	}

	pipeline := generateJenkins(info, config)

	outputDir := config.OutputDir
	if outputDir == "" {
		outputDir = info.Path
	}
	outputPath := filepath.Join(outputDir, pipeline.Filename)

	if err := os.MkdirAll(filepath.Dir(outputPath), 0o755); err != nil {
		return domain.PipelineResult{}, fmt.Errorf("create output directory: %w", err)
	}
	if err := os.WriteFile(outputPath, []byte(pipeline.Content), 0o644); err != nil {
		return domain.PipelineResult{}, fmt.Errorf("write pipeline file: %w", err)
	}

	pipeline.OutputFile = outputPath
	pipeline.Platform = JenkinsPlatform

	files, err := generateObservabilityAssets(outputDir, config)
	if err != nil {
		return domain.PipelineResult{}, err
	}
	pipeline.GeneratedFiles = append(pipeline.GeneratedFiles, files...)

	return pipeline, nil
}

func isSupportedDeploymentStrategy(strategy string) bool {
	for _, supported := range supportedDeploymentStrategies {
		if strategy == supported {
			return true
		}
	}
	return false
}

func validateExplicitDeploymentStrategy(projectPath, strategy string) error {
	switch strategy {
	case "skaffold":
		if projectfs.PathExists(projectPath, "skaffold.yaml") || projectfs.PathExists(projectPath, "skaffold.yml") {
			return nil
		}
		return fmt.Errorf("deployment strategy skaffold requires skaffold.yaml or skaffold.yml")
	case "helm":
		if projectfs.HasHelmChart(projectPath) {
			return nil
		}
		return fmt.Errorf("deployment strategy helm requires Chart.yaml, helm/Chart.yaml, chart/Chart.yaml, or charts/*/Chart.yaml")
	case "kustomize":
		if projectfs.HasKustomize(projectPath) {
			return nil
		}
		return fmt.Errorf("deployment strategy kustomize requires kustomization.yaml in project root, k8s/, or kubernetes/")
	case "kubernetes":
		if projectfs.PathExists(projectPath, "k8s") || projectfs.PathExists(projectPath, "kubernetes") {
			return nil
		}
		return fmt.Errorf("deployment strategy kubernetes requires k8s/ or kubernetes/")
	case "docker-compose":
		if projectfs.PathExists(projectPath, "docker-compose.yml") || projectfs.PathExists(projectPath, "docker-compose.yaml") {
			return nil
		}
		return fmt.Errorf("deployment strategy docker-compose requires docker-compose.yml or docker-compose.yaml")
	case "docker":
		if projectfs.PathExists(projectPath, "Dockerfile") {
			return nil
		}
		return fmt.Errorf("deployment strategy docker requires Dockerfile")
	default:
		return nil
	}
}

func validateKubernetesImageDelivery(info domain.ProjectInfo, config domain.Config) error {
	if !config.Deployment.Enabled {
		return nil
	}
	if kubernetesRuntime(config) == domain.KubernetesRuntimeMinikube {
		return nil
	}
	if !willBuildDockerImage(info, config) {
		return nil
	}

	imageName := strings.TrimSpace(config.Deployment.ImageName)
	if imageName == "" || !isRegistryQualifiedImage(imageName) {
		return fmt.Errorf("kubernetes runtime %s requires --image with a registry-qualified image when Docker build is generated, for example registry.local/myapp or localhost:5000/myapp", kubernetesRuntime(config))
	}
	return nil
}

func validateKubernetesImageInjection(config domain.Config) error {
	if kubernetesImageInjection(config) != domain.KubernetesImageInjectionWorkloads {
		return nil
	}
	return fmt.Errorf("image injection mode %s is disabled: workload ownership cannot be proven and target-scoped image injection is not implemented", domain.KubernetesImageInjectionWorkloads)
}

func willBuildDockerImage(info domain.ProjectInfo, config domain.Config) bool {
	if !config.Deployment.Enabled {
		return false
	}
	strategy := resolveDeploymentStrategy(info, config)
	switch strategy {
	case "docker":
		return true
	case "skaffold", "helm", "kustomize", "kubernetes":
		return projectHasDockerfile(info)
	default:
		return false
	}
}

func isSupportedImageInjection(mode string) bool {
	switch strings.TrimSpace(mode) {
	case "", domain.KubernetesImageInjectionNone, domain.KubernetesImageInjectionWorkloads:
		return true
	default:
		return false
	}
}

func projectHasDockerfile(info domain.ProjectInfo) bool {
	return info.Structure["dockerized"] || projectfs.PathExists(info.Path, "Dockerfile")
}

func generateJenkins(info domain.ProjectInfo, config domain.Config) domain.PipelineResult {
	return domain.PipelineResult{
		Content:       buildJenkinsfile(info, config),
		Format:        "groovy",
		Filename:      "Jenkinsfile",
		RequiredTools: requiredToolsForPipeline(info, config),
	}
}

func buildJenkinsfile(info domain.ProjectInfo, config domain.Config) string {
	var lines []string
	lines = append(lines, "pipeline {")
	lines = append(lines, "  agent any")
	lines = append(lines, "  options {")
	lines = append(lines, "    timestamps()")
	lines = append(lines, "  }")
	lines = append(lines, "  stages {")
	lines = appendJenkinsStage(lines, "Build", "", getJenkinsScript("build", info, config))

	if shouldIncludeTestStage(info, config) {
		lines = appendJenkinsStage(lines, "Test", "", getJenkinsScript("test", info, config))
	}

	if config.Deployment.Enabled {
		strategy := resolveDeploymentStrategy(info, config)
		if shouldEnsureKubernetesRuntime(strategy) {
			lines = appendJenkinsStage(lines, getKubernetesBootstrapStageName(config), "", getKubernetesBootstrapCommands(config))
		}

		deployCommands := getDeployCommands(info, config, JenkinsPlatform)
		if shouldEnsureKubernetesRuntime(strategy) {
			deployCommands = []string{kubernetesDeployTargetScript(config, deployCommands)}
		}
		lines = appendJenkinsStage(lines, "Deploy", "branch 'main'", deployCommands)
		if shouldRunKubeHunter(config, strategy) {
			lines = appendJenkinsStageSteps(lines, "Runtime Security Scan", "branch 'main'", scannerSteps("kube-hunter", getKubeHunterCommands(config)[0]))
		}
	}

	if shouldRunSecurityScan(config) {
		lines = appendJenkinsStageSteps(lines, "Security Scan", "", getSecurityScanSteps(info, config))
	}

	if config.Observability.Benchmarks {
		lines = appendJenkinsStageSteps(lines, "Benchmark", "", getBenchmarkSteps(info))
	}

	lines = appendJenkinsStageSteps(lines, "Publish Pipeline Report", "", getPipelineReportSteps(info, config))

	if config.Observability.DORA {
		lines = appendJenkinsStageSteps(lines, "Publish DORA Report", "", getDORAReportSteps(info, config))
	}

	lines = append(lines, "  }")
	lines = append(lines, "  post {")
	lines = append(lines, "    always {")
	lines = append(lines, fmt.Sprintf("      archiveArtifacts artifacts: '%s', allowEmptyArchive: true", getArchiveArtifacts(config)))
	lines = append(lines, "    }")
	lines = append(lines, "  }")
	lines = append(lines, "}")
	return strings.Join(lines, "\n") + "\n"
}

func appendJenkinsStage(lines []string, name, when string, commands []string) []string {
	return appendJenkinsStageSteps(lines, name, when, shellStepLines(commands))
}

func appendJenkinsStageSteps(lines []string, name, when string, steps []string) []string {
	lines = append(lines, fmt.Sprintf("    stage('%s') {", escapeGroovySingleQuoted(name)))
	if when != "" {
		lines = append(lines, "      when { "+when+" }")
	}
	lines = append(lines, "      steps {")
	lines = append(lines, steps...)
	lines = append(lines, "      }")
	lines = append(lines, "    }")
	return lines
}

func appendShellCommands(lines []string, commands []string) []string {
	return append(lines, shellStepLines(commands)...)
}

func shellStepLines(commands []string) []string {
	var lines []string
	for _, cmd := range commands {
		lines = append(lines, fmt.Sprintf("        sh '%s'", escapeGroovySingleQuoted(cmd)))
	}
	return lines
}

func getJenkinsScript(stage string, info domain.ProjectInfo, config domain.Config) []string {
	switch stage {
	case "build":
		if command := getBuildCommand(info); command != "" {
			switch info.Language {
			case "javascript", "typescript":
				return []string{"npm ci", command}
			case "go":
				return []string{"go mod download", command}
			case "csharp":
				return []string{"dotnet restore", command}
			case "php":
				steps := []string{"composer install --no-interaction --prefer-dist --no-progress"}
				if projectfs.PathExists(info.Path, "package.json") {
					steps = append(steps, "npm install")
				}
				return append(steps, command)
			default:
				return []string{command}
			}
		}
		if info.Language == "python" {
			return []string{"pip install -r requirements.txt"}
		}
	case "test":
		if command := getTestCommand(info); command != "" {
			return []string{command}
		}
	case "deploy":
		return getDeployCommands(info, config, JenkinsPlatform)
	}
	return []string{`echo "No command detected for this stage"`}
}

func getPipelineReportSteps(info domain.ProjectInfo, config domain.Config) []string {
	imageName := deploymentImageName(config)
	return []string{
		"        script {",
		"          def report = [",
		fmt.Sprintf("            platform: '%s',", escapeGroovySingleQuoted(JenkinsPlatform)),
		fmt.Sprintf("            language: '%s',", escapeGroovySingleQuoted(info.Language)),
		fmt.Sprintf("            framework: '%s',", escapeGroovySingleQuoted(info.Framework)),
		fmt.Sprintf("            project_type: '%s',", escapeGroovySingleQuoted(info.Type)),
		fmt.Sprintf("            deployment_enabled: %t,", config.Deployment.Enabled),
		fmt.Sprintf("            deployment_strategy: '%s',", escapeGroovySingleQuoted(resolveDeploymentStrategy(info, config))),
		fmt.Sprintf("            image: '%s',", escapeGroovySingleQuoted(imageName)),
		"            build_url: env.BUILD_URL ?: '',",
		"            git_commit: env.GIT_COMMIT ?: '',",
		"            git_branch: env.BRANCH_NAME ?: '',",
		"            result: currentBuild.currentResult ?: 'UNKNOWN'",
		"          ]",
		"          writeFile file: 'pipeline-report.json', text: groovy.json.JsonOutput.toJson(report) + '\\n'",
		"        }",
		"        sh 'cat pipeline-report.json'",
	}
}

func getDORAReportSteps(info domain.ProjectInfo, config domain.Config) []string {
	deploymentStatus := "skipped"
	if config.Deployment.Enabled {
		deploymentStatus = "success"
	}
	return []string{
		"        script {",
		"          def report = [",
		"            commit: env.GIT_COMMIT ?: '',",
		"            branch: env.BRANCH_NAME ?: '',",
		"            build_url: env.BUILD_URL ?: '',",
		"            build_number: env.BUILD_NUMBER ?: '',",
		"            build_started_at: env.BUILD_ID ?: '',",
		"            deployed_at: new Date().format(\"yyyy-MM-dd'T'HH:mm:ss'Z'\", java.util.TimeZone.getTimeZone('UTC')),",
		fmt.Sprintf("            deployment_status: '%s',", escapeGroovySingleQuoted(deploymentStatus)),
		fmt.Sprintf("            deployment_strategy: '%s',", escapeGroovySingleQuoted(resolveDeploymentStrategy(info, config))),
		"            rollback: false,",
		"            recovery_time_seconds: 0",
		"          ]",
		"          writeFile file: 'dora-report.json', text: groovy.json.JsonOutput.toJson(report) + '\\n'",
		"        }",
		"        sh 'cat dora-report.json'",
	}
}

func getArchiveArtifacts(config domain.Config) string {
	artifacts := []string{
		"pipeline-report.json",
		"integration-report.json",
		"benchmark-results.json",
		"benchmark-results.txt",
	}
	if config.Observability.DORA {
		artifacts = append(artifacts, "dora-report.json")
	}
	if shouldRunKubeBench(config) {
		artifacts = append(artifacts, "kube-bench-report.json", "kube-bench-result.json", "kube-bench-process.status", "kube-bench-diagnostics.txt")
	}
	if shouldRunKubescape(config) {
		artifacts = append(artifacts, "kubescape-report.json", "kubescape-result.json", "kubescape-process.status", "kubescape-diagnostics.txt")
	}
	if config.Deployment.Enabled && config.Security.Enabled {
		artifacts = append(artifacts, "kube-hunter-report.json", "kube-hunter-result.json", "kube-hunter-process.status", "kube-hunter-diagnostics.txt")
	}
	artifacts = append(artifacts, "observability/**/*")
	return strings.Join(artifacts, ",")
}

func getAutomationCommand(projectPath, target string) string {
	switch projectfs.DetectAutomationTool(projectPath, target) {
	case "npm":
		return "npm run " + target
	case "make":
		return "make " + target
	case "task":
		return "task " + target
	case "just":
		return "just " + target
	default:
		return ""
	}
}

func getBuildCommand(info domain.ProjectInfo) string {
	if command := getAutomationCommand(info.Path, "build"); command != "" {
		return command
	}

	switch info.Language {
	case "javascript", "typescript":
		if info.Framework == "react" || info.Framework == "vue" || info.Framework == "typescript" {
			return "npm run build"
		}
	case "java":
		return "mvn package"
	case "go":
		return "go build ./..."
	case "csharp":
		return "dotnet build"
	case "c":
		if projectfs.PathExists(info.Path, "Makefile") || projectfs.PathExists(info.Path, "makefile") || projectfs.PathExists(info.Path, "GNUmakefile") {
			return "make"
		}
		return "gcc -o app *.c"
	}

	return ""
}

func getTestCommand(info domain.ProjectInfo) string {
	if command := getAutomationCommand(info.Path, "test"); command != "" {
		return command
	}

	switch info.Language {
	case "javascript", "typescript":
		return "npm test"
	case "python":
		return pytestCommand("python -m pytest")
	case "java":
		return "mvn test"
	case "go":
		return "go test ./..."
	case "csharp":
		return "dotnet test"
	}

	return ""
}

func getBenchmarkCommand(info domain.ProjectInfo) string {
	if command := getAutomationCommand(info.Path, "benchmark"); command != "" {
		return command
	}

	switch info.Language {
	case "go":
		return "go test -bench=. ./..."
	case "javascript", "typescript":
		if projectfs.HasPackageScript(info.Path, "benchmark") {
			return "npm run benchmark"
		}
	case "python":
		return pytestCommand("python -m pytest --benchmark-only")
	case "java":
		return "mvn test -DskipTests -Dbenchmark"
	case "csharp":
		return "dotnet run -c Release -- --benchmark"
	}

	return ""
}

func getBenchmarkSteps(info domain.ProjectInfo) []string {
	command := getBenchmarkCommand(info)
	if command == "" {
		return []string{
			"        writeFile file: 'benchmark-results.txt', text: ''",
			"        script {",
			"          def report = [",
			"            status: 'skipped',",
			"            reason: 'no benchmark command detected'",
			"          ]",
			"          writeFile file: 'benchmark-results.json', text: groovy.json.JsonOutput.toJson(report) + '\\n'",
			"        }",
		}
	}
	return []string{
		"        script {",
		fmt.Sprintf("          def exitCode = sh(script: '%s', returnStatus: true)", escapeGroovySingleQuoted(captureCommandOutput(command, "benchmark-results.txt"))),
		"          def report = [",
		"            status: exitCode == 0 ? 'completed' : 'failed',",
		"            exit_code: exitCode,",
		"            output: 'benchmark-results.txt'",
		"          ]",
		"          writeFile file: 'benchmark-results.json', text: groovy.json.JsonOutput.toJson(report) + '\\n'",
		"          if (exitCode != 0) { error(\"Benchmark failed (exit ${exitCode}); see benchmark-results.json\") }",
		"        }",
	}
}

func resolveDeploymentStrategy(info domain.ProjectInfo, config domain.Config) string {
	if config.Deployment.Strategy != "" {
		return config.Deployment.Strategy
	}
	for _, deployment := range info.Deployment {
		if deployment == "skaffold" {
			return "skaffold"
		}
	}
	for _, deployment := range info.Deployment {
		if deployment == "helm" {
			return "helm"
		}
	}
	for _, deployment := range info.Deployment {
		if deployment == "kustomize" {
			return "kustomize"
		}
	}
	for _, deployment := range info.Deployment {
		if deployment == "kubernetes" {
			return "kubernetes"
		}
	}
	for _, deployment := range info.Deployment {
		if deployment == "docker-compose" {
			return "docker-compose"
		}
	}
	for _, deployment := range info.Deployment {
		if deployment == "docker" {
			return "docker"
		}
	}
	return ""
}

func getDeployCommands(info domain.ProjectInfo, config domain.Config, _ string) []string {
	strategy := resolveDeploymentStrategy(info, config)

	var commands []string
	switch strategy {
	case "skaffold":
		commands = append(getKubernetesDockerBuildCommands(info, config), "skaffold run"+deployTargetToolFlags)
	case "helm":
		commands = append(getKubernetesDockerBuildCommands(info, config), getHelmDeployCommand(info.Path)+deployTargetToolFlags)
	case "kustomize":
		commands = append(getKubernetesDockerBuildCommands(info, config), getKustomizeDeployCommand(info.Path))
	case "docker-compose":
		commands = getDockerComposeKubernetesDeployCommands(info.Path)
	case "docker":
		commands = getDockerKubernetesDeployCommands(config)
	case "kubernetes":
		commands = append(getKubernetesDockerBuildCommands(info, config), getKubernetesDeployCommands(info.Path)...)
	default:
		return []string{
			`echo "No deployment strategy detected automatically."`,
			`echo "Looked for skaffold.yaml, Chart.yaml, kustomization.yaml, k8s/, kubernetes/, docker-compose.yml, or Dockerfile."`,
			`echo "Add deployment files or pass --deploy-strategy skaffold|helm|kustomize|kubernetes|docker-compose|docker."`,
		}
	}

	return commands
}

func shouldEnsureKubernetesRuntime(strategy string) bool {
	switch strategy {
	case "skaffold", "helm", "kustomize", "kubernetes", "docker", "docker-compose":
		return true
	default:
		return false
	}
}

func requiredToolsForPipeline(info domain.ProjectInfo, config domain.Config) []string {
	tools := newToolSet()
	if shouldRunKubeBench(config) {
		tools.add("kubectl")
	}
	if shouldRunKubescape(config) {
		tools.add("kubescape", "timeout")
	}
	if !config.Deployment.Enabled {
		return tools.values()
	}

	strategy := resolveDeploymentStrategy(info, config)
	if shouldEnsureKubernetesRuntime(strategy) {
		tools.add("kubectl")
		if kubernetesRuntime(config) == domain.KubernetesRuntimeMinikube {
			tools.add("minikube", "docker")
		} else if willBuildDockerImage(info, config) {
			tools.add("docker")
		}
	}

	switch strategy {
	case "skaffold":
		tools.add("skaffold")
	case "helm":
		tools.add("helm")
	case "docker-compose":
		tools.add("kompose")
	}

	return tools.values()
}

func getKubernetesBootstrapStageName(config domain.Config) string {
	if kubernetesRuntime(config) == domain.KubernetesRuntimeMinikube {
		return "Ensure Minikube Cluster"
	}
	return "Ensure Kubernetes Cluster"
}

func getKubernetesBootstrapCommands(config domain.Config) []string {
	switch kubernetesRuntime(config) {
	case domain.KubernetesRuntimeMinikube:
		return []string{
			`command -v minikube >/dev/null 2>&1 || { echo "minikube is required on the Jenkins agent"; exit 1; }`,
			`command -v kubectl >/dev/null 2>&1 || { echo "kubectl is required on the Jenkins agent"; exit 1; }`,
			`command -v docker >/dev/null 2>&1 || { echo "docker is required on the Jenkins agent"; exit 1; }`,
			`minikube -p "${MINIKUBE_PROFILE:-minikube}" status >/dev/null 2>&1 || minikube start -p "${MINIKUBE_PROFILE:-minikube}" --keep-context --driver="${MINIKUBE_DRIVER:-docker}" --cpus="${MINIKUBE_CPUS:-2}" --memory="${MINIKUBE_MEMORY:-4096}" --disk-size="${MINIKUBE_DISK_SIZE:-10g}"`,
			`kubectl --context="${MINIKUBE_PROFILE:-minikube}" cluster-info`,
		}
	default:
		if context := strings.TrimSpace(config.Deployment.KubernetesContext); context != "" {
			return []string{
				`command -v kubectl >/dev/null 2>&1 || { echo "kubectl is required on the Jenkins agent"; exit 1; }`,
				commandWords("kubectl", "--context="+context, "cluster-info"),
			}
		}
		return []string{
			`command -v kubectl >/dev/null 2>&1 || { echo "kubectl is required on the Jenkins agent"; exit 1; }`,
			`kubectl config current-context`,
			`kubectl cluster-info`,
		}
	}
}

// deployTargetToolFlags names the verified context and private kubeconfig to
// Helm and Skaffold explicitly, so a context in skaffold.yaml or in the tool's
// own settings cannot select another target. The variables exist only inside
// kubernetesDeployTargetScript, which wraps every strategy that uses them.
const deployTargetToolFlags = ` --kube-context "$target_context" --kubeconfig "$KUBECONFIG"`

// deployTargetOverrideVariables are the environment variables Helm and
// Skaffold document as overriding the kubeconfig, context, API server or
// credentials. The Deploy step clears them before any effect; otherwise an
// agent-wide HELM_KUBEAPISERVER or SKAFFOLD_KUBECONFIG would redirect the
// effect after the target was verified.
var deployTargetOverrideVariables = []string{
	"HELM_KUBECONTEXT", "HELM_KUBEAPISERVER", "HELM_KUBETOKEN", "HELM_KUBEASUSER",
	"HELM_KUBEASGROUPS", "HELM_KUBECAFILE", "HELM_KUBEINSECURE_SKIP_TLS_VERIFY",
	"HELM_KUBETLS_SERVER_NAME", "SKAFFOLD_KUBECONFIG", "SKAFFOLD_KUBE_CONTEXT",
}

// kubernetesDeployTargetScript wraps the legacy Kubernetes deploy commands in
// one shell step that selects a single kubeconfig context, verifies it and only
// then runs the commands against a private kubeconfig containing nothing but
// that context.
//
// Caller: buildJenkinsfile, for every strategy that reaches a cluster. The
// generated step runs on the Jenkins agent with the agent's kubeconfig
// credentials; it never writes the shared kubeconfig or its current context.
// The target is the --kube-context value, or the minikube profile for the
// minikube runtime. Without either, the step is a legacy demo: it pins the
// agent's current context once and says so, which only prevents drift inside
// the stage and does not authorize the target.
//
// Failure: an empty or unknown context, a context bound to a different
// --kube-cluster name, a --kube-context that differs from the minikube profile
// or an unreachable API server stops the step before the first deploy command.
// The binding is by kubeconfig name, not by proven cluster identity, and does
// not restrict namespace, workload or container; the commands keep the broad
// legacy scope of the manifests they apply. Helm and Skaffold receive the
// context and kubeconfig explicitly and lose their documented target
// overrides; their real behavior is tested only against stand-ins.
func kubernetesDeployTargetScript(config domain.Config, commands []string) string {
	context := strings.TrimSpace(config.Deployment.KubernetesContext)
	cluster := strings.TrimSpace(config.Deployment.KubernetesCluster)
	minikube := kubernetesRuntime(config) == domain.KubernetesRuntimeMinikube

	lines := []string{"set -eu"}
	switch {
	case context != "":
		lines = append(lines, "target_context="+shellArg(context))
		if minikube {
			lines = append(lines, `[ "$target_context" = "${MINIKUBE_PROFILE:-minikube}" ] || { echo "Deploy target context $target_context differs from minikube profile ${MINIKUBE_PROFILE:-minikube}; refusing to deploy" >&2; exit 1; }`)
		}
	case minikube:
		lines = append(lines, `target_context="${MINIKUBE_PROFILE:-minikube}"`)
	default:
		lines = append(lines,
			`target_context=$(kubectl config current-context)`,
			`echo "Legacy demo deploy: no --kube-context was generated; using current context $target_context for this stage only"`,
		)
	}
	lines = append(lines,
		`[ -n "$target_context" ] || { echo "Deploy target context is empty; refusing to deploy" >&2; exit 1; }`,
		`target_kubeconfig=$(umask 077 && mktemp "${TMPDIR:-/tmp}/pipeline-deploy-kubeconfig.XXXXXX")`,
		`trap 'rm -f -- "$target_kubeconfig"' 0`,
		`kubectl config view --raw --minify --flatten --context="$target_context" > "$target_kubeconfig"`,
		`export KUBECONFIG="$target_kubeconfig"`,
		"unset "+strings.Join(deployTargetOverrideVariables, " "),
		`[ "$(kubectl config current-context)" = "$target_context" ] || { echo "Deploy kubeconfig is not bound to $target_context; refusing to deploy" >&2; exit 1; }`,
	)
	if cluster != "" {
		lines = append(lines,
			"target_cluster="+shellArg(cluster),
			`[ "$(kubectl config view --minify -o 'jsonpath={.contexts[0].context.cluster}')" = "$target_cluster" ] || { echo "Deploy context $target_context is not bound to cluster $target_cluster; refusing to deploy" >&2; exit 1; }`,
		)
	}
	lines = append(lines, `kubectl --request-timeout=10s cluster-info >/dev/null`)
	lines = append(lines, `echo "Legacy demo deploy: context pinning does not authorize namespace, workload, or container"`)
	lines = append(lines, commands...)
	return strings.Join(lines, "\n")
}

func kubernetesRuntime(config domain.Config) string {
	return k8sruntime.Resolve(config.Deployment.KubernetesRuntime)
}

func kubernetesImageInjection(config domain.Config) string {
	mode := strings.TrimSpace(config.Deployment.ImageInjection)
	if mode == "" {
		return domain.KubernetesImageInjectionNone
	}
	return mode
}

type toolSet struct {
	seen map[string]bool
	list []string
}

func newToolSet() *toolSet {
	return &toolSet{seen: map[string]bool{}}
}

func (tools *toolSet) add(names ...string) {
	for _, name := range names {
		if tools.seen[name] {
			continue
		}
		tools.seen[name] = true
		tools.list = append(tools.list, name)
	}
}

func (tools *toolSet) values() []string {
	return append([]string(nil), tools.list...)
}

func getKubernetesDockerBuildCommands(info domain.ProjectInfo, config domain.Config) []string {
	if !projectHasDockerfile(info) {
		return nil
	}
	imageName := deploymentImageName(config)
	return dockerBuildCommandsForRuntime(config, imageName)
}

func getDockerKubernetesDeployCommands(config domain.Config) []string {
	imageName := deploymentImageName(config)
	repository := strings.SplitN(imageName, "@", 2)[0]
	if colon := strings.LastIndex(repository, ":"); colon > strings.LastIndex(repository, "/") {
		repository = repository[:colon]
	}
	appName := kubernetesName(repository)
	commands := dockerBuildCommandsForRuntime(config, imageName)
	commands = append(commands,
		commandWords("kubectl", "create", "deployment", appName, "--image="+imageWithDefaultTag(imageName), "--dry-run=client", "-o", "yaml")+" | kubectl apply -f -",
		commandWords("kubectl", "rollout", "status", "deployment/"+appName, "--timeout=240s"),
	)
	return commands
}

func dockerBuildCommandsForRuntime(config domain.Config, imageName string) []string {
	image := imageWithDefaultTag(imageName)
	build := commandWords("docker", "build", "-t", image, ".")
	switch kubernetesRuntime(config) {
	case domain.KubernetesRuntimeMinikube:
		return []string{`eval "$(minikube -p "${MINIKUBE_PROFILE:-minikube}" docker-env)" && ` + build}
	default:
		return []string{
			build,
			`if [ "${KUBERNETES_IMAGE_PUSH:-true}" = "true" ]; then ` + commandWords("docker", "push", image) + `; fi`,
		}
	}
}

func getDockerComposeKubernetesDeployCommands(projectPath string) []string {
	composeFile := "docker-compose.yml"
	if projectfs.PathExists(projectPath, "docker-compose.yaml") {
		composeFile = "docker-compose.yaml"
	}
	return []string{
		`command -v kompose >/dev/null 2>&1 || { echo "kompose is required to convert docker-compose to Kubernetes manifests"; exit 1; }`,
		"mkdir -p k8s/generated",
		fmt.Sprintf("kompose convert -f %s -o k8s/generated", composeFile),
		"kubectl apply -f k8s/generated",
	}
}

func getKubernetesDeployCommands(projectPath string) []string {
	for _, candidate := range []string{"k8s", "kubernetes"} {
		if projectfs.PathExists(projectPath, candidate) {
			return []string{"kubectl apply -f " + candidate + "/"}
		}
	}
	return []string{"kubectl apply -f k8s/"}
}

func shouldRunKubeHunter(config domain.Config, strategy string) bool {
	if !config.Security.Enabled {
		return false
	}

	switch strategy {
	case "skaffold", "helm", "kustomize", "kubernetes", "docker", "docker-compose":
		return true
	default:
		return false
	}
}

func shouldIncludeTestStage(info domain.ProjectInfo, config domain.Config) bool {
	if !config.Testing.Enabled {
		return false
	}
	if info.Testing {
		return true
	}
	return info.Language == "python"
}

func getKubeHunterCommands(config domain.Config) []string {
	return []string{
		podScannerCommandForTarget(config, "kube-hunter", "aquasec/kube-hunter", []string{"--pod", "--report", "json"}, ""),
	}
}

func getHelmDeployCommand(projectPath string) string {
	chart, ok := projectfs.HelmChartDir(projectPath)
	if !ok {
		chart = "."
	}
	return commandWords("helm", "upgrade", "--install", "app", chart)
}

func getKustomizeDeployCommand(projectPath string) string {
	for _, candidate := range []string{"k8s", "kubernetes", "."} {
		for _, file := range []string{"kustomization.yaml", "kustomization.yml"} {
			path := file
			if candidate != "." {
				path = filepath.Join(candidate, file)
			}
			if projectfs.PathExists(projectPath, path) {
				if candidate == "." {
					return "kubectl apply -k ."
				}
				return "kubectl apply -k " + candidate
			}
		}
	}
	return "kubectl apply -k k8s"
}

func deploymentImageName(config domain.Config) string {
	if config.Deployment.ImageName != "" {
		return config.Deployment.ImageName
	}
	return "myapp"
}

func kubernetesName(value string) string {
	value = strings.ToLower(value)
	var b strings.Builder
	previousDash := false
	for _, r := range value {
		valid := (r >= 'a' && r <= 'z') || (r >= '0' && r <= '9')
		if valid {
			b.WriteRune(r)
			previousDash = false
			continue
		}
		if !previousDash {
			b.WriteByte('-')
			previousDash = true
		}
	}
	result := strings.Trim(b.String(), "-")
	if result == "" {
		return "app"
	}
	return result
}
