package generator

import (
	"strconv"
	"strings"

	"pipeline-tool/internal/domain"
	"pipeline-tool/internal/projectfs"
)

func shouldRunSecurityScan(config domain.Config) bool {
	return shouldRunKubeBench(config) || shouldRunKubescape(config)
}

func getSecurityScanSteps(info domain.ProjectInfo, config domain.Config) []string {
	var steps []string
	if shouldRunKubeBench(config) {
		for _, command := range getKubeBenchCommands(config) {
			steps = append(steps, scannerSteps("kube-bench", command)...)
		}
	}
	if shouldRunKubescape(config) {
		steps = append(steps, scannerSteps("kubescape", localScannerCommand("kubescape", getKubescapeCommands(info, config)[0]))...)
	}
	return steps
}

func shouldRunKubeBench(config domain.Config) bool {
	return config.Security.Enabled && config.Security.KubeBench.Enabled
}

func kubeBenchArguments(config domain.Config) []string {
	benchmark := config.Security.KubeBench.Benchmark
	args := []string{}
	if benchmark != "" {
		args = append(args, flagValue("--benchmark", benchmark)...)
	}
	if configDir := config.Security.KubeBench.ConfigDir; configDir != "" {
		args = append(args, flagValue("--config-dir", configDir)...)
	}
	return append(args, "--json", "--exit-code", "42")
}

func getKubeBenchCommands(config domain.Config) []string {
	command := podScannerCommandForTarget(config, "kube-bench", "aquasec/kube-bench:latest", kubeBenchArguments(config), "42")
	if config.Security.KubeBench.Benchmark == "" && kubernetesRuntime(config) == domain.KubernetesRuntimeK3s {
		command = `echo "kube-bench on k3s: standard CIS results are advisory; pass --kube-bench-benchmark for a k3s profile"` + "\n" + command
	}
	return []string{command}
}

func shouldRunKubescape(config domain.Config) bool {
	return config.Security.Enabled && config.Security.Kubescape.Enabled
}

func getKubescapeCommands(info domain.ProjectInfo, config domain.Config) []string {
	options := config.Security.Kubescape
	frameworks := "nsa"
	if len(options.Frameworks) > 0 {
		frameworks = strings.Join(options.Frameworks, ",")
	}
	args := []string{"scan", "framework", frameworks, kubescapeScanTarget(info), "--format", "json", "--output", "kubescape-report.json"}
	if policy := options.PolicyPath; policy != "" {
		args = append(args, flagValue("--use-from", policy)...)
	}
	if options.Threshold > 0 {
		args = append(args, "--compliance-threshold", strconv.Itoa(options.Threshold))
	}
	return []string{commandWords(append([]string{"kubescape"}, args...)...)}
}

func kubescapeScanTarget(info domain.ProjectInfo) string {
	for _, candidate := range []string{"k8s", "kubernetes"} {
		if projectfs.PathExists(info.Path, candidate) {
			return candidate + "/"
		}
	}
	return "."
}
