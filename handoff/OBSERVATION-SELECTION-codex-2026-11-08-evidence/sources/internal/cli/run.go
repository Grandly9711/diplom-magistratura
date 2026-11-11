package cli

import (
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"

	"pipeline-tool/internal/analyzer"
	"pipeline-tool/internal/domain"
	"pipeline-tool/internal/dora"
	"pipeline-tool/internal/generator"
	"pipeline-tool/internal/integration"
	"pipeline-tool/internal/k8sruntime"
)

type cliOptions struct {
	platform            string
	output              string
	deploy              bool
	deployStrategy      string
	image               string
	imageInjection      string
	kubernetesRuntime   string
	kubernetesCluster   string
	kubernetesContext   string
	noSecurity          bool
	kubeBench           bool
	kubeBenchBenchmark  string
	kubeBenchConfig     string
	kubescape           bool
	kubescapeFramework  string
	kubescapePolicy     string
	kubescapeThreshold  int
	noTests             bool
	checkTools          bool
	runKubernetesChecks bool
	keepOutput          bool
	reportFile          string
	namespace           string
	workload            string
	container           string
	selector            string
	smokeURL            string
	watch               bool
	watchInterval       string
	watchDuration       string
	metrics             bool
	events              bool
	logs                bool
	observability       bool
	dashboards          bool
	prometheus          bool
	grafana             bool
	jenkinsMetrics      bool
	benchmarks          bool
	dora                bool
	failureTests        bool
	scaleFailureTest    bool
}

type pipelineFlagValues struct {
	platform            *string
	output              *string
	deploy              *bool
	deployStrategy      *string
	image               *string
	imageInjection      *string
	kubernetesRuntime   *string
	kubernetesCluster   *string
	kubernetesContext   *string
	noSecurity          *bool
	kubeBench           *bool
	kubeBenchBenchmark  *string
	kubeBenchConfig     *string
	kubescape           *bool
	kubescapeFramework  *string
	kubescapePolicy     *string
	kubescapeThreshold  *int
	noTests             *bool
	checkTools          *bool
	runKubernetesChecks *bool
	runKubernetes       *bool
	keepOutput          *bool
	reportFile          *string
	namespace           *string
	workload            *string
	container           *string
	selector            *string
	smokeURL            *string
	watch               *bool
	watchInterval       *string
	watchDuration       *string
	metrics             *bool
	events              *bool
	logs                *bool
	observability       *bool
	dashboards          *bool
	prometheus          *bool
	grafana             *bool
	jenkinsMetrics      *bool
	benchmarks          *bool
	dora                *bool
	failureTests        *bool
	scaleFailureTest    *bool
}

func Run(args []string) int {
	if len(args) < 2 {
		printHelp()
		return 0
	}

	command := args[1]
	if command == "help" || command == "--help" || command == "-h" {
		printHelp()
		return 0
	}

	commandArgs := args[2:]
	switch command {
	case "analyze":
		return runAnalyzeCommand(commandArgs)
	case "generate":
		return runGenerateCommand(commandArgs)
	case "test-pipeline":
		return runTestPipelineCommand(commandArgs)
	case "report-dora":
		return runReportDORACommand(commandArgs)
	case "serve-dora":
		return runServeDORACommand(commandArgs)
	default:
		fmt.Printf("Unknown command: %s\n", command)
		printHelp()
		return 1
	}
}

func runAnalyzeCommand(args []string) int {
	flagSet := newCLIFlagSet("analyze")
	verbose := flagSet.Bool("verbose", false, "")

	if err := flagSet.Parse(reorderArgs(args)); err != nil {
		fmt.Printf("Error: %v\n", err)
		return 1
	}

	projectPath, ok := validateCLIProjectArg(flagSet)
	if !ok {
		return 1
	}

	runAnalyze(projectPath, *verbose)
	return 0
}

func runGenerateCommand(args []string) int {
	flagSet := newCLIFlagSet("generate")
	flags := registerPipelineFlags(flagSet)

	if err := flagSet.Parse(reorderArgs(args)); err != nil {
		fmt.Printf("Error: %v\n", err)
		return 1
	}
	options := flags.options()
	if !validatePlatform(options.platform) {
		return 1
	}
	if !validateKubernetesRuntime(options.kubernetesRuntime) {
		return 1
	}
	if !validateImageInjection(options.imageInjection) {
		return 1
	}
	if !validateKubernetesTargetOptions(options, false) {
		return 1
	}
	projectPath, ok := validateCLIProjectArg(flagSet)
	if !ok {
		return 1
	}

	return runGenerate(projectPath, buildGeneratorConfig(options))
}

func runTestPipelineCommand(args []string) int {
	flagSet := newCLIFlagSet("test-pipeline")
	flags := registerPipelineFlags(flagSet)

	if err := flagSet.Parse(reorderArgs(args)); err != nil {
		fmt.Printf("Error: %v\n", err)
		return 1
	}
	options := flags.options()
	if !validatePlatform(options.platform) {
		return 1
	}
	if !validateKubernetesRuntime(options.kubernetesRuntime) {
		return 1
	}
	if !validateImageInjection(options.imageInjection) {
		return 1
	}
	if !validateKubernetesTargetOptions(options, true) {
		return 1
	}
	if !validateFailureTestOptions(options) {
		return 1
	}

	projectPath, ok := validateCLIProjectArg(flagSet)
	if !ok {
		return 1
	}

	return runPipelineIntegrationTest(projectPath, buildIntegrationOptions(options))
}

func runReportDORACommand(args []string) int {
	flagSet := newCLIFlagSet("report-dora")
	input := flagSet.String("input", "", "")
	reportFile := flagSet.String("output-report", "", "")
	prometheusOutput := flagSet.String("prometheus-output", "", "")
	doraPrometheusOutput := flagSet.String("dora-prometheus", "", "")

	if err := flagSet.Parse(reorderArgs(args)); err != nil {
		fmt.Printf("Error: %v\n", err)
		return 1
	}

	return runDORAReport(*input, *reportFile, firstNonEmpty(*prometheusOutput, *doraPrometheusOutput))
}

func runServeDORACommand(args []string) int {
	flagSet := newCLIFlagSet("serve-dora")
	input := flagSet.String("input", "", "")
	listen := flagSet.String("listen", ":9091", "")

	if err := flagSet.Parse(reorderArgs(args)); err != nil {
		fmt.Printf("Error: %v\n", err)
		return 1
	}

	return runDORAExporter(*input, *listen)
}

func newCLIFlagSet(command string) *flag.FlagSet {
	flagSet := flag.NewFlagSet(command, flag.ContinueOnError)
	flagSet.SetOutput(io.Discard)
	return flagSet
}

func registerPipelineFlags(flagSet *flag.FlagSet) pipelineFlagValues {
	return pipelineFlagValues{
		platform:            flagSet.String("platform", "jenkins", ""),
		output:              flagSet.String("output", "", ""),
		deploy:              flagSet.Bool("deploy", false, ""),
		deployStrategy:      flagSet.String("deploy-strategy", "", ""),
		image:               flagSet.String("image", "", ""),
		imageInjection:      flagSet.String("image-injection", "", ""),
		kubernetesRuntime:   flagSet.String("kubernetes-runtime", "", ""),
		kubernetesCluster:   flagSet.String("kube-cluster", "", ""),
		kubernetesContext:   flagSet.String("kube-context", "", ""),
		noSecurity:          flagSet.Bool("no-security", false, ""),
		kubeBench:           flagSet.Bool("kube-bench", false, ""),
		kubeBenchBenchmark:  flagSet.String("kube-bench-benchmark", "", ""),
		kubeBenchConfig:     flagSet.String("kube-bench-config", "", ""),
		kubescape:           flagSet.Bool("kubescape", false, ""),
		kubescapeFramework:  flagSet.String("kubescape-framework", "", ""),
		kubescapePolicy:     flagSet.String("kubescape-policy", "", ""),
		kubescapeThreshold:  flagSet.Int("kubescape-threshold", 0, ""),
		noTests:             flagSet.Bool("no-tests", false, ""),
		checkTools:          flagSet.Bool("check-tools", false, ""),
		runKubernetesChecks: flagSet.Bool("run-kubernetes-checks", false, ""),
		runKubernetes:       flagSet.Bool("run-kubernetes", false, ""),
		keepOutput:          flagSet.Bool("keep-output", false, ""),
		reportFile:          flagSet.String("output-report", "", ""),
		namespace:           flagSet.String("namespace", "", ""),
		workload:            flagSet.String("workload", "", ""),
		container:           flagSet.String("container", "", ""),
		selector:            flagSet.String("selector", "", ""),
		smokeURL:            flagSet.String("smoke-url", "", ""),
		watch:               flagSet.Bool("watch", false, ""),
		watchInterval:       flagSet.String("watch-interval", "5s", ""),
		watchDuration:       flagSet.String("watch-duration", "1m", ""),
		metrics:             flagSet.Bool("metrics", false, ""),
		events:              flagSet.Bool("events", false, ""),
		logs:                flagSet.Bool("logs", false, ""),
		observability:       flagSet.Bool("observability", false, ""),
		dashboards:          flagSet.Bool("dashboards", false, ""),
		prometheus:          flagSet.Bool("prometheus", false, ""),
		grafana:             flagSet.Bool("grafana", false, ""),
		jenkinsMetrics:      flagSet.Bool("jenkins-metrics", false, ""),
		benchmarks:          flagSet.Bool("benchmarks", false, ""),
		dora:                flagSet.Bool("dora", false, ""),
		failureTests:        flagSet.Bool("failure-tests", false, ""),
		scaleFailureTest:    flagSet.Bool("scale-failure-test", false, ""),
	}
}

func (flags pipelineFlagValues) options() cliOptions {
	return cliOptions{
		platform:            *flags.platform,
		output:              *flags.output,
		deploy:              *flags.deploy,
		deployStrategy:      *flags.deployStrategy,
		image:               *flags.image,
		imageInjection:      *flags.imageInjection,
		kubernetesRuntime:   *flags.kubernetesRuntime,
		kubernetesCluster:   *flags.kubernetesCluster,
		kubernetesContext:   *flags.kubernetesContext,
		noSecurity:          *flags.noSecurity,
		kubeBench:           *flags.kubeBench,
		kubeBenchBenchmark:  *flags.kubeBenchBenchmark,
		kubeBenchConfig:     *flags.kubeBenchConfig,
		kubescape:           *flags.kubescape,
		kubescapeFramework:  *flags.kubescapeFramework,
		kubescapePolicy:     *flags.kubescapePolicy,
		kubescapeThreshold:  *flags.kubescapeThreshold,
		noTests:             *flags.noTests,
		checkTools:          *flags.checkTools,
		runKubernetesChecks: *flags.runKubernetesChecks || *flags.runKubernetes,
		keepOutput:          *flags.keepOutput,
		reportFile:          *flags.reportFile,
		namespace:           *flags.namespace,
		workload:            *flags.workload,
		container:           *flags.container,
		selector:            *flags.selector,
		smokeURL:            *flags.smokeURL,
		watch:               *flags.watch,
		watchInterval:       *flags.watchInterval,
		watchDuration:       *flags.watchDuration,
		metrics:             *flags.metrics,
		events:              *flags.events,
		logs:                *flags.logs,
		observability:       *flags.observability,
		dashboards:          *flags.dashboards,
		prometheus:          *flags.prometheus,
		grafana:             *flags.grafana,
		jenkinsMetrics:      *flags.jenkinsMetrics,
		benchmarks:          *flags.benchmarks,
		dora:                *flags.dora,
		failureTests:        *flags.failureTests,
		scaleFailureTest:    *flags.scaleFailureTest,
	}
}

func validateCLIProjectArg(flagSet *flag.FlagSet) (string, bool) {
	projectPath := ""
	if flagSet.NArg() > 0 {
		projectPath = flagSet.Arg(0)
	}
	if projectPath == "" {
		fmt.Println("Error: project path is required")
		return "", false
	}
	if err := validateProjectPath(projectPath); err != nil {
		fmt.Printf("Error: %v\n", err)
		return "", false
	}
	return projectPath, true
}

func validatePlatform(platform string) bool {
	if platform != generator.JenkinsPlatform {
		fmt.Printf("Unsupported CI/CD platform: %s. Only Jenkins is supported.\n", platform)
		return false
	}
	return true
}

func validateKubernetesRuntime(runtime string) bool {
	if _, err := k8sruntime.ResolveStrict(runtime); err == nil {
		return true
	} else {
		fmt.Println(err)
		return false
	}
}

func validateImageInjection(mode string) bool {
	switch strings.TrimSpace(mode) {
	case "", domain.KubernetesImageInjectionNone, domain.KubernetesImageInjectionWorkloads:
		return true
	default:
		fmt.Printf("Unsupported image injection mode: %s. Supported modes: %s, %s.\n", mode, domain.KubernetesImageInjectionNone, domain.KubernetesImageInjectionWorkloads)
		return false
	}
}

func validateFailureTestOptions(options cliOptions) bool {
	if options.scaleFailureTest && !options.failureTests {
		fmt.Println("Error: --scale-failure-test requires --failure-tests")
		return false
	}
	return true
}

func validateKubernetesTargetOptions(options cliOptions, integration bool) bool {
	needsLiveTarget := integration && (options.runKubernetesChecks || options.failureTests)
	if !needsLiveTarget {
		return true
	}

	missing := make([]string, 0, 4)
	if strings.TrimSpace(options.kubernetesContext) == "" {
		missing = append(missing, "--kube-context")
	}
	if strings.TrimSpace(options.namespace) == "" {
		missing = append(missing, "--namespace")
	}
	if strings.TrimSpace(options.workload) == "" {
		missing = append(missing, "--workload")
	}
	if strings.TrimSpace(options.container) == "" {
		missing = append(missing, "--container")
	}
	if len(missing) > 0 {
		fmt.Printf("Error: live Kubernetes checks require an exact target: %s\n", strings.Join(missing, ", "))
		return false
	}
	return true
}

func validateProjectPath(projectPath string) error {
	info, err := os.Stat(projectPath)
	if err != nil {
		return fmt.Errorf("project path is not accessible: %s", projectPath)
	}
	if !info.IsDir() {
		return fmt.Errorf("project path must be a directory: %s", projectPath)
	}
	return nil
}

func buildGeneratorConfig(options cliOptions) domain.Config {
	config := domain.Config{
		Platform:  options.platform,
		OutputDir: options.output,
	}
	config.Deployment.Enabled = options.deploy
	config.Deployment.Strategy = options.deployStrategy
	config.Deployment.ImageName = options.image
	config.Deployment.ImageInjection = options.imageInjection
	config.Deployment.KubernetesRuntime = options.kubernetesRuntime
	config.Deployment.KubernetesCluster = options.kubernetesCluster
	config.Deployment.KubernetesContext = options.kubernetesContext
	config.Deployment.Namespace = options.namespace
	config.Deployment.Workload = options.workload
	config.Deployment.Container = options.container
	config.Security.Enabled = !options.noSecurity
	config.Security.KubeBench.Enabled = options.kubeBench
	config.Security.KubeBench.Benchmark = options.kubeBenchBenchmark
	config.Security.KubeBench.ConfigDir = options.kubeBenchConfig
	config.Security.Kubescape.Enabled = options.kubescape
	config.Security.Kubescape.Frameworks = parseCommaList(options.kubescapeFramework)
	config.Security.Kubescape.PolicyPath = options.kubescapePolicy
	config.Security.Kubescape.Threshold = options.kubescapeThreshold
	config.Testing.Enabled = !options.noTests
	config.Observability = buildObservabilityOptions(options)
	return config
}

func buildIntegrationOptions(options cliOptions) domain.IntegrationOptions {
	integrationOptions := domain.IntegrationOptions{
		OutputDir:           options.output,
		ReportFile:          options.reportFile,
		KeepOutput:          options.keepOutput,
		CheckTools:          options.checkTools,
		RunKubernetesChecks: options.runKubernetesChecks,
	}
	integrationOptions.Kubernetes.Namespace = options.namespace
	integrationOptions.Kubernetes.Runtime = options.kubernetesRuntime
	integrationOptions.Kubernetes.Cluster = options.kubernetesCluster
	integrationOptions.Kubernetes.Context = options.kubernetesContext
	integrationOptions.Kubernetes.Workload = options.workload
	integrationOptions.Kubernetes.Container = options.container
	integrationOptions.Kubernetes.Selector = options.selector
	integrationOptions.Kubernetes.SmokeURL = options.smokeURL
	integrationOptions.Kubernetes.Watch = options.watch
	integrationOptions.Kubernetes.WatchInterval = options.watchInterval
	integrationOptions.Kubernetes.WatchDuration = options.watchDuration
	integrationOptions.Kubernetes.Metrics = options.metrics
	integrationOptions.Kubernetes.Events = options.events
	integrationOptions.Kubernetes.Logs = options.logs
	integrationOptions.Kubernetes.ScaleFailureTest = options.scaleFailureTest
	integrationOptions.Observability = buildObservabilityOptions(options)
	integrationOptions.Deployment.Enabled = options.deploy
	integrationOptions.Deployment.Strategy = options.deployStrategy
	integrationOptions.Deployment.ImageName = options.image
	integrationOptions.Deployment.ImageInjection = options.imageInjection
	integrationOptions.Deployment.KubernetesCluster = options.kubernetesCluster
	integrationOptions.Deployment.KubernetesContext = options.kubernetesContext
	integrationOptions.Deployment.Namespace = options.namespace
	integrationOptions.Deployment.Workload = options.workload
	integrationOptions.Deployment.Container = options.container
	integrationOptions.Security.Enabled = !options.noSecurity
	integrationOptions.Security.KubeBench.Enabled = options.kubeBench
	integrationOptions.Security.KubeBench.Benchmark = options.kubeBenchBenchmark
	integrationOptions.Security.KubeBench.ConfigDir = options.kubeBenchConfig
	integrationOptions.Security.Kubescape.Enabled = options.kubescape
	integrationOptions.Security.Kubescape.Frameworks = parseCommaList(options.kubescapeFramework)
	integrationOptions.Security.Kubescape.PolicyPath = options.kubescapePolicy
	integrationOptions.Security.Kubescape.Threshold = options.kubescapeThreshold
	integrationOptions.Testing.Enabled = !options.noTests
	return integrationOptions
}

func buildObservabilityOptions(options cliOptions) domain.ObservabilityOptions {
	return domain.ObservabilityOptions{
		Enabled:      options.observability,
		Dashboards:   options.dashboards,
		Prometheus:   options.prometheus,
		Grafana:      options.grafana,
		Jenkins:      options.jenkinsMetrics,
		Benchmarks:   options.benchmarks,
		DORA:         options.dora,
		FailureTests: options.failureTests,
	}
}

func runAnalyze(projectPath string, verbose bool) {
	fmt.Println("Analyzing project...")
	info := analyzer.Detect(projectPath)
	printProjectSummary(info)

	if verbose {
		fmt.Println("\nDetails:")
		data, _ := json.MarshalIndent(info, "", "  ")
		fmt.Println(string(data))
	}
}

func runGenerate(projectPath string, config domain.Config) int {
	fmt.Println("Jenkins CI/CD pipeline generator")
	fmt.Println(strings.Repeat("=", 50))
	fmt.Println("Analyzing project...")

	info := analyzer.Detect(projectPath)
	printProjectSummary(info)

	fmt.Println("Generating pipeline...")
	pipeline, err := generator.GeneratePipeline(info, config)
	if err != nil {
		fmt.Printf("Generation failed: %v\n", err)
		return 1
	}
	fmt.Println("Pipeline generated:")
	fmt.Printf("   Platform: %s\n", pipeline.Platform)
	fmt.Printf("   File: %s\n", pipeline.OutputFile)
	if len(pipeline.GeneratedFiles) > 0 {
		fmt.Println("   Extra files:")
		for _, file := range pipeline.GeneratedFiles {
			fmt.Printf("      %s\n", file)
		}
	}

	recs := analyzer.GetRecommendations(info)
	if len(recs) > 0 {
		fmt.Println("\nRecommendations:")
		for i, rec := range recs {
			fmt.Printf("   %d. %s (%s)\n", i+1, rec.Message, rec.Priority)
		}
	}

	fmt.Printf("\nCompleted: %s\n", time.Now().Format(time.RFC3339))
	return 0
}

func runPipelineIntegrationTest(projectPath string, options domain.IntegrationOptions) int {
	fmt.Println("Running Jenkins pipeline integration checks...")
	report, err := integration.TestPipeline(projectPath, options)
	if err != nil {
		fmt.Printf("Integration test failed: %v\n", err)
		return 1
	}

	if options.OutputDir == "" && !options.KeepOutput {
		fmt.Println("Generated file: temporary output was cleaned up (use --keep-output or --output to keep Jenkinsfile)")
	} else {
		fmt.Printf("Generated file: %s\n", report.Pipeline.OutputFile)
	}
	for _, check := range report.Checks {
		marker := "OK"
		if check.Status == integration.CheckWarning {
			marker = "WARN"
		} else if check.Status != integration.CheckPassed {
			marker = "FAIL"
		}
		fmt.Printf("   [%s] %s - %s\n", marker, check.Name, check.Message)
	}
	printKubernetesSnapshots(report.Kubernetes)
	printKubernetesMetrics(report.Metrics)
	printKubernetesDiagnostics(report.Kubernetes)
	printKubernetesSmokeChecks(report.Kubernetes)

	if !report.Passed {
		fmt.Println("Pipeline integration checks failed.")
		return 1
	}

	fmt.Println("Pipeline integration checks passed.")
	return 0
}

func runDORAReport(inputDir, outputReport, prometheusOutput string) int {
	report, err := dora.Aggregate(inputDir)
	if err != nil {
		fmt.Printf("DORA report failed: %v\n", err)
		return 1
	}

	if outputReport != "" {
		data, err := json.MarshalIndent(report, "", "  ")
		if err != nil {
			fmt.Printf("DORA report failed: %v\n", err)
			return 1
		}
		if err := writeReportOutput(outputReport, data); err != nil {
			fmt.Printf("DORA report failed: %v\n", err)
			return 1
		}
	}
	if prometheusOutput != "" {
		if err := writeReportOutput(prometheusOutput, []byte(dora.PrometheusText(report))); err != nil {
			fmt.Printf("DORA report failed: %v\n", err)
			return 1
		}
	}

	fmt.Println("DORA metrics:")
	fmt.Printf("   Source: %s\n", report.SourceDir)
	fmt.Printf("   Approximation: %t\n", report.Approximation)
	if report.LeadTimeSource != "" {
		fmt.Printf("   Lead time source: %s\n", report.LeadTimeSource)
	}
	fmt.Printf("   Events: %d\n", report.EventsTotal)
	fmt.Printf("   Deployments: %d\n", report.DeploymentsTotal)
	fmt.Printf("   Successful deployments: %d\n", report.SuccessfulDeployments)
	fmt.Printf("   Failed deployments: %d\n", report.FailedDeployments)
	fmt.Printf("   Deployment frequency: %.2f/day\n", report.DeploymentFrequencyPerDay)
	if report.FrequencyWindowDays > 0 {
		fmt.Printf("   Frequency window: %.2f days\n", report.FrequencyWindowDays)
	}
	fmt.Printf("   Change failure rate: %.2f\n", report.ChangeFailureRate)
	if report.AverageLeadTimeSeconds > 0 {
		fmt.Printf("   Average lead time: %.2fs\n", report.AverageLeadTimeSeconds)
	}
	if report.MTTRSeconds > 0 {
		fmt.Printf("   MTTR: %.2fs\n", report.MTTRSeconds)
	}
	return 0
}

func runDORAExporter(inputDir, listenAddr string) int {
	if strings.TrimSpace(inputDir) == "" {
		fmt.Println("DORA exporter failed: input directory is required")
		return 1
	}
	fmt.Printf("Serving DORA metrics on %s/metrics\n", listenAddr)
	if err := dora.Serve(inputDir, listenAddr); err != nil {
		fmt.Printf("DORA exporter failed: %v\n", err)
		return 1
	}
	return 0
}

func writeReportOutput(path string, data []byte) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	return os.WriteFile(path, append(data, '\n'), 0o644)
}

func printKubernetesSnapshots(report *domain.KubernetesReport) {
	if report == nil || len(report.Snapshots) == 0 {
		return
	}

	fmt.Println("\nKubernetes snapshots:")
	for _, snapshot := range report.Snapshots {
		status := "ready"
		if len(snapshot.Degraded) > 0 {
			status = "degraded: " + strings.Join(snapshot.Degraded, "; ")
		}
		fmt.Printf(
			"   [%s] nodes %d/%d | pods %d/%d | deployments %d/%d | endpoints %d/%d | restarts %d | %s\n",
			snapshot.Timestamp,
			snapshot.ReadyNodes,
			snapshot.TotalNodes,
			snapshot.ReadyPods,
			snapshot.TotalPods,
			snapshot.AvailableDeployments,
			snapshot.TotalDeployments,
			snapshot.ReadyServices,
			snapshot.TotalServices,
			snapshot.RestartCount,
			status,
		)
	}
}

func printKubernetesMetrics(report *domain.MetricsReport) {
	if report == nil {
		return
	}

	fmt.Println("\nKubernetes metrics:")
	for _, node := range report.Nodes {
		fmt.Printf("   node/%s cpu %s", node.Name, node.CPU)
		if node.CPUPercent != "" {
			fmt.Printf(" (%s)", node.CPUPercent)
		}
		fmt.Printf(" memory %s", node.Memory)
		if node.MemoryPercent != "" {
			fmt.Printf(" (%s)", node.MemoryPercent)
		}
		fmt.Println()
	}
	for _, pod := range report.Pods {
		fmt.Printf("   pod/%s/%s cpu %s memory %s\n", pod.Namespace, pod.Name, pod.CPU, pod.Memory)
	}
}

func printKubernetesDiagnostics(report *domain.KubernetesReport) {
	if report == nil {
		return
	}
	if len(report.Events) > 0 {
		fmt.Println("\nKubernetes warning events:")
		for _, event := range report.Events {
			target := event.ObjectKind
			if event.ObjectName != "" {
				target += "/" + event.ObjectName
			}
			fmt.Printf("   [%s] %s %s - %s\n", event.LastTimestamp, target, event.Reason, event.Message)
		}
	}
	if len(report.Logs) > 0 {
		fmt.Println("\nKubernetes degraded pod logs:")
		for _, log := range report.Logs {
			if log.Error != "" {
				fmt.Printf("   pod/%s/%s - log collection failed: %s\n", log.Namespace, log.Pod, log.Error)
				continue
			}
			lineCount := 0
			if strings.TrimSpace(log.Content) != "" {
				lineCount = len(strings.Split(log.Content, "\n"))
			}
			fmt.Printf("   pod/%s/%s - captured %d log lines\n", log.Namespace, log.Pod, lineCount)
		}
	}
	if report.Resilience != nil && len(report.Resilience.Tests) > 0 {
		fmt.Println("\nKubernetes resilience tests:")
		for _, test := range report.Resilience.Tests {
			target := test.Target
			if target == "" {
				target = "preflight"
			}
			fmt.Printf("   [%s] %s %s - %s", test.Status, test.Name, target, test.Message)
			if test.RecoverySeconds > 0 {
				fmt.Printf(" (%.2fs)", test.RecoverySeconds)
			}
			fmt.Println()
		}
	}
}

func printKubernetesSmokeChecks(report *domain.KubernetesReport) {
	if report == nil || len(report.Smoke) == 0 {
		return
	}
	fmt.Println("\nHTTP smoke checks:")
	for _, check := range report.Smoke {
		message := check.Status
		if check.StatusCode > 0 {
			message = fmt.Sprintf("%s %d", message, check.StatusCode)
		}
		if check.Error != "" {
			message += " - " + check.Error
		}
		fmt.Printf("   [%s] %s %s (%.2fms)\n", check.Status, check.Name, check.URL, check.DurationMillis)
		if check.Error != "" || check.StatusCode > 0 {
			fmt.Printf("      %s\n", message)
		}
	}
}

func printProjectSummary(info domain.ProjectInfo) {
	fmt.Println("Analysis completed:")
	fmt.Printf("   Language: %s\n", info.Language)

	frameworkName := info.Framework
	if frameworkName == "" || frameworkName == "unknown" {
		frameworkName = "not detected"
	}

	fmt.Printf("   Framework: %s\n", frameworkName)
	fmt.Printf("   Project type: %s\n", info.Type)
	fmt.Printf("   Structure: %v\n", info.Structure)
}

func reorderArgs(args []string) []string {
	var reordered []string
	var positional []string

	for i := 0; i < len(args); i++ {
		if strings.HasPrefix(args[i], "-") {
			reordered = append(reordered, args[i])
			if i+1 < len(args) && !strings.HasPrefix(args[i+1], "-") {
				if flagTakesValue(args[i]) {
					i++
					reordered = append(reordered, args[i])
				}
			}
			continue
		}

		positional = append(positional, args[i])
	}

	reordered = append(reordered, positional...)
	return reordered
}

func flagTakesValue(flagName string) bool {
	switch flagName {
	case "--platform", "--output", "--input", "--listen", "--deploy-strategy", "--image", "--image-injection", "--kubernetes-runtime", "--kube-cluster", "--kube-context", "--kube-bench-benchmark", "--kube-bench-config", "--kubescape-framework", "--kubescape-policy", "--kubescape-threshold", "--output-report", "--prometheus-output", "--dora-prometheus", "--namespace", "--workload", "--container", "--selector", "--smoke-url", "--watch-interval", "--watch-duration":
		return true
	default:
		return false
	}
}

func parseCommaList(value string) []string {
	var result []string
	for _, part := range strings.Split(value, ",") {
		part = strings.TrimSpace(part)
		if part != "" {
			result = append(result, part)
		}
	}
	return result
}

func firstNonEmpty(values ...string) string {
	for _, value := range values {
		if value != "" {
			return value
		}
	}
	return ""
}

func printHelp() {
	fmt.Println("Jenkins CI/CD pipeline tool")
	fmt.Println(strings.Repeat("=", 60))
	fmt.Println()
	fmt.Println("Commands:")
	fmt.Println("  analyze <path>        - analyze a project")
	fmt.Println("  generate <path>       - generate Jenkinsfile")
	fmt.Println("  test-pipeline <path>  - integration-test generated Jenkins pipeline")
	fmt.Println("  report-dora --input   - aggregate archived dora-report.json files")
	fmt.Println("  serve-dora --input    - expose DORA metrics on /metrics")
	fmt.Println("  help                  - show help")
	fmt.Println()
	fmt.Println("Deployment strategies:")
	fmt.Println("  skaffold, helm, kustomize, kubernetes, docker-compose, docker")
	fmt.Println()
	fmt.Println("Kubernetes and observability flags:")
	fmt.Println("  --kubernetes-runtime <name> Kubernetes runtime: minikube, k3s, external")
	fmt.Println("  --kube-context <name>    Exact kubeconfig context for Kubernetes access")
	fmt.Println("  --kube-cluster <name>    Optional: refuse unless --kube-context is bound to this kubeconfig cluster")
	fmt.Println("  --image-injection <mode> Kubernetes image injection: none, workloads")
	fmt.Println("  --namespace <name>       Kubernetes namespace; required for live checks (no implicit default)")
	fmt.Println("  --workload <name>        Exact apps/v1 Deployment name for live checks")
	fmt.Println("  --container <name>       Exact container within the target Deployment")
	fmt.Println("  --selector <selector>    Read-only filter for subordinate diagnostics")
	fmt.Println("  --smoke-url <url>        Run real HTTP smoke checks against a service URL")
	fmt.Println("  --watch                  Track Kubernetes state in real time")
	fmt.Println("  --metrics                Collect kubectl top metrics when available")
	fmt.Println("  --observability          Enable observability report context")
	fmt.Println("  --dashboards             Generate/use dashboard assets in later stages")
	fmt.Println("  --prometheus --grafana   Enable Prometheus/Grafana observability context")
	fmt.Println("  --jenkins-metrics        Enable Jenkins metrics context")
	fmt.Println("  --benchmarks --dora      Enable benchmark and DORA report context")
	fmt.Println("  --failure-tests          Run opt-in Kubernetes resilience checks; requires --metrics and --selector")
	fmt.Println("  --scale-failure-test     Include scale down/up; requires --failure-tests")
	fmt.Println("  --kube-bench             Run opt-in kube-bench CIS Benchmark scan stage")
	fmt.Println("  --kube-bench-benchmark <name> kube-bench CIS benchmark target, e.g. cis-1.9 or k3s-cis-1.7")
	fmt.Println("  --kube-bench-config <dir> kube-bench custom controls directory for extended policies")
	fmt.Println("  --kubescape              Run opt-in kubescape framework scan stage")
	fmt.Println("  --kubescape-framework <list> kubescape frameworks, e.g. nsa,mitre,cis")
	fmt.Println("  --kubescape-policy <file> kubescape custom framework/controls file (--use-from)")
	fmt.Println("  --kubescape-threshold <n> Fail build when kubescape compliance score is below n")
	fmt.Println("  --run-kubernetes         Alias for --run-kubernetes-checks")
	fmt.Println("  --prometheus-output      Write DORA metrics in Prometheus text format")
	fmt.Println("  --dora-prometheus        Alias for --prometheus-output")
	fmt.Println()
	fmt.Println("Examples:")
	fmt.Println("  pipeline-tool analyze ./my-project")
	fmt.Println("  pipeline-tool generate ./my-project --platform jenkins --deploy")
	fmt.Println("  pipeline-tool generate ./my-project --deploy --image myapp")
	fmt.Println("  pipeline-tool test-pipeline ./my-project --deploy --check-tools")
	fmt.Println("  pipeline-tool report-dora --input ./pipeline-reports --output-report ./dora-summary.json --prometheus-output ./dora.prom")
	fmt.Println("  pipeline-tool serve-dora --input ./pipeline-reports --listen :9091")
}
