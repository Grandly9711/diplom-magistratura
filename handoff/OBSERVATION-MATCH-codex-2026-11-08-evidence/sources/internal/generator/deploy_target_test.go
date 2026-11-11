package generator

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

// fakeKubectl serves a kubeconfig made of "current-context:" and "cluster:"
// lines. Contexts known to the shared kubeconfig are listed in FAKE_CONTEXTS as
// name=cluster pairs. Every call is logged together with the kubeconfig it saw.
const fakeKubectl = `#!/bin/sh
cfg=${KUBECONFIG:-}
current=$(sed -n 's/^current-context: //p' "$cfg" 2>/dev/null)
printf 'kubectl %s | KUBECONFIG=%s current=%s\n' "$*" "$cfg" "$current" >> "$COMMAND_LOG"
case "$*" in
  "config view --raw --minify --flatten --context="*)
    wanted=${6#--context=}
    for pair in $FAKE_CONTEXTS; do
      if [ "${pair%%=*}" = "$wanted" ]; then
        printf 'current-context: %s\ncluster: %s\n' "${FAKE_MINIFY_CONTEXT:-$wanted}" "${pair#*=}"
        exit 0
      fi
    done
    echo "error: no context exists with the name: $wanted" >&2
    exit 1;;
  "config current-context")
    [ -n "$current" ] || exit 1
    echo "$current";;
  "config view --minify -o jsonpath={.contexts[0].context.cluster}")
    sed -n 's/^cluster: //p' "$cfg";;
  "--request-timeout=10s cluster-info")
    [ -z "${FAKE_API_DOWN:-}" ];;
  apply*)
    if [ -n "${FAKE_SWITCH_SHARED:-}" ]; then
      printf 'current-context: %s\n' "$FAKE_SWITCH_SHARED" > "$SHARED_KUBECONFIG"
    fi;;
esac
`

// fakeTargetTool stands in for helm and skaffold. It logs its argv and the
// tool-specific variables that Helm and Skaffold document as overriding the
// kubeconfig, context or API server.
const fakeTargetTool = `#!/bin/sh
printf '%s %s | overrides=%s%s%s%s%s\n' "${0##*/}" "$*" "${HELM_KUBEAPISERVER:-}" "${HELM_KUBECONTEXT:-}" "${HELM_KUBETOKEN:-}" "${SKAFFOLD_KUBECONFIG:-}" "${SKAFFOLD_KUBE_CONTEXT:-}" >> "$COMMAND_LOG"
`

type deployTargetRun struct {
	exitErr error
	output  string
	log     string
	shared  string
	tmpDir  string
}

func runDeployTargetScript(t *testing.T, script string, env map[string]string) deployTargetRun {
	t.Helper()
	if _, err := exec.LookPath("sh"); err != nil {
		t.Skip("sh is not available")
	}
	dir := t.TempDir()
	binDir := filepath.Join(dir, "bin")
	tmpDir := filepath.Join(dir, "tmp")
	for _, path := range []string{binDir, tmpDir} {
		if err := os.Mkdir(path, 0o755); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(filepath.Join(binDir, "kubectl"), []byte(fakeKubectl), 0o755); err != nil {
		t.Fatal(err)
	}
	for _, tool := range []string{"helm", "skaffold"} {
		if err := os.WriteFile(filepath.Join(binDir, tool), []byte(fakeTargetTool), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	shared := filepath.Join(dir, "shared-kubeconfig")
	if err := os.WriteFile(shared, []byte("current-context: prod\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	logPath := filepath.Join(dir, "commands.log")

	cmd := exec.Command("sh", "-c", script)
	cmd.Env = []string{
		"PATH=" + binDir + ":" + os.Getenv("PATH"),
		"TMPDIR=" + tmpDir,
		"KUBECONFIG=" + shared,
		"SHARED_KUBECONFIG=" + shared,
		"COMMAND_LOG=" + logPath,
		"FAKE_CONTEXTS=prod=cluster-prod demo=cluster-demo",
	}
	for key, value := range env {
		cmd.Env = append(cmd.Env, key+"="+value)
	}
	output, err := cmd.CombinedOutput()
	logBytes, _ := os.ReadFile(logPath)
	sharedBytes, _ := os.ReadFile(shared)
	t.Logf("script output:\n%s", output)
	return deployTargetRun{exitErr: err, output: string(output), log: string(logBytes), shared: string(sharedBytes), tmpDir: tmpDir}
}

func (r deployTargetRun) applies() []string {
	var applies []string
	for _, line := range strings.Split(r.log, "\n") {
		if strings.HasPrefix(line, "kubectl apply") {
			applies = append(applies, line)
		}
	}
	return applies
}

func deployTargetConfig(runtime, context, cluster string) domain.Config {
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.KubernetesRuntime = runtime
	config.Deployment.KubernetesContext = context
	config.Deployment.KubernetesCluster = cluster
	return config
}

func TestDeployTargetScriptAppliesOnlyThroughThePinnedExplicitContext(t *testing.T) {
	script := kubernetesDeployTargetScript(deployTargetConfig(domain.KubernetesRuntimeK3s, "demo", "cluster-demo"), []string{"kubectl apply -f k8s/"})
	run := runDeployTargetScript(t, script, nil)

	if run.exitErr != nil {
		t.Fatalf("expected the deploy to run, got %v; log:\n%s", run.exitErr, run.log)
	}
	applies := run.applies()
	if len(applies) != 1 || !strings.Contains(applies[0], "current=demo") || !strings.Contains(applies[0], "KUBECONFIG="+run.tmpDir+"/pipeline-deploy-kubeconfig.") {
		t.Fatalf("expected one apply through a private kubeconfig bound to demo, got %v", applies)
	}
	if run.shared != "current-context: prod\n" {
		t.Fatalf("the shared kubeconfig must not change, got %q", run.shared)
	}
	if leftovers, _ := filepath.Glob(filepath.Join(run.tmpDir, "pipeline-deploy-kubeconfig.*")); len(leftovers) != 0 {
		t.Fatalf("the private kubeconfig must be removed, found %v", leftovers)
	}
}

func TestDeployTargetScriptRefusesBeforeEffect(t *testing.T) {
	cases := []struct {
		name   string
		config domain.Config
		env    map[string]string
		reason string
	}{
		{"unknown context", deployTargetConfig(domain.KubernetesRuntimeK3s, "ghost", ""), nil, "no context exists with the name: ghost"},
		{"minified kubeconfig bound elsewhere", deployTargetConfig(domain.KubernetesRuntimeK3s, "demo", ""), map[string]string{"FAKE_MINIFY_CONTEXT": "prod"}, "Deploy kubeconfig is not bound to demo"},
		{"context bound to another cluster", deployTargetConfig(domain.KubernetesRuntimeK3s, "demo", "cluster-prod"), nil, "is not bound to cluster cluster-prod"},
		{"unreachable API server", deployTargetConfig(domain.KubernetesRuntimeK3s, "demo", ""), map[string]string{"FAKE_API_DOWN": "1"}, ""},
		{"explicit context differs from minikube profile", deployTargetConfig(domain.KubernetesRuntimeMinikube, "prod", ""), map[string]string{"MINIKUBE_PROFILE": "demo"}, "differs from minikube profile demo"},
		{"minikube profile without a context", deployTargetConfig(domain.KubernetesRuntimeMinikube, "", ""), map[string]string{"MINIKUBE_PROFILE": "ghost"}, "no context exists with the name: ghost"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			script := kubernetesDeployTargetScript(tc.config, []string{"kubectl apply -f k8s/"})
			run := runDeployTargetScript(t, script, tc.env)
			if run.exitErr == nil {
				t.Fatalf("expected a refusal; log:\n%s", run.log)
			}
			if applies := run.applies(); len(applies) != 0 {
				t.Fatalf("expected no effect before the target is verified, got %v", applies)
			}
			if !strings.Contains(run.output, tc.reason) {
				t.Fatalf("expected refusal reason %q, got output:\n%s", tc.reason, run.output)
			}
			if tc.reason == "" && !strings.Contains(run.log, "kubectl --request-timeout=10s cluster-info") {
				t.Fatalf("expected the refusal at the API reachability check, log:\n%s", run.log)
			}
			if leftovers, _ := filepath.Glob(filepath.Join(run.tmpDir, "pipeline-deploy-kubeconfig.*")); len(leftovers) != 0 {
				t.Fatalf("the private kubeconfig must be removed on refusal, found %v", leftovers)
			}
		})
	}
}

func TestDeployTargetScriptKeepsMinikubeProfileWhenSharedContextDiffers(t *testing.T) {
	script := kubernetesDeployTargetScript(deployTargetConfig(domain.KubernetesRuntimeMinikube, "", ""), []string{"kubectl apply -f k8s/"})
	run := runDeployTargetScript(t, script, map[string]string{"MINIKUBE_PROFILE": "demo"})

	if run.exitErr != nil {
		t.Fatalf("a different shared current context must not block the profile deploy, got %v; log:\n%s", run.exitErr, run.log)
	}
	if applies := run.applies(); len(applies) != 1 || !strings.Contains(applies[0], "current=demo") {
		t.Fatalf("expected the apply to target the minikube profile, got %v", applies)
	}
}

func TestLegacyDeployTargetScriptPinsTheContextAgainstLaterDrift(t *testing.T) {
	script := kubernetesDeployTargetScript(deployTargetConfig(domain.KubernetesRuntimeK3s, "", ""), []string{"kubectl apply -f k8s/", "kubectl apply -f k8s/extra/"})
	// Another job switches the shared current context after the first apply.
	run := runDeployTargetScript(t, script, map[string]string{"FAKE_SWITCH_SHARED": "demo"})

	if run.exitErr != nil {
		t.Fatalf("expected the legacy deploy to run, got %v; log:\n%s", run.exitErr, run.log)
	}
	applies := run.applies()
	if len(applies) != 2 {
		t.Fatalf("expected two applies, got %v", applies)
	}
	for _, apply := range applies {
		if !strings.Contains(apply, "current=prod") {
			t.Fatalf("expected every apply to stay on the context pinned at stage start, got %v", applies)
		}
	}
	if !strings.Contains(script, "Legacy demo deploy") {
		t.Fatalf("expected the legacy path to be labelled as demo, script:\n%s", script)
	}
}

func TestGenerateJenkinsBindsKubernetesDeployToExplicitTarget(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "k8s/deployment.yaml", "apiVersion: apps/v1\nkind: Deployment\n")
	info := domain.ProjectInfo{Path: projectDir, Language: "unknown", Deployment: []string{"kubernetes"}}
	config := deployTargetConfig(domain.KubernetesRuntimeK3s, "demo", "cluster-demo")

	content := generateJenkins(info, config).Content

	for _, fragment := range []string{
		"kubectl --context=demo cluster-info",
		"target_context=demo",
		"target_cluster=cluster-demo",
		`export KUBECONFIG="$target_kubeconfig"`,
	} {
		if !strings.Contains(content, fragment) {
			t.Fatalf("expected Jenkinsfile to include %q, content:\n%s", fragment, content)
		}
	}
	deploy := content[strings.Index(content, "stage('Deploy')"):]
	bind := strings.Index(deploy, `export KUBECONFIG=`)
	apply := strings.Index(deploy, "kubectl apply -f k8s/")
	if bind < 0 || apply < 0 || bind > apply || strings.Count(deploy[:apply], "sh '") != 1 {
		t.Fatalf("expected the apply to run in the same shell step after the target binding, content:\n%s", deploy)
	}
	if !strings.Contains(content, "Legacy demo deploy: context pinning does not authorize namespace, workload, or container") {
		t.Fatalf("a broad manifest deploy must be labelled legacy even with an explicit context, content:\n%s", content)
	}
}

func TestGeneratePipelineRejectsMultilineKubernetesTarget(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "k8s/deployment.yaml", "apiVersion: apps/v1\nkind: Deployment\n")
	info := domain.ProjectInfo{Path: projectDir, Language: "unknown", Deployment: []string{"kubernetes"}}
	config := deployTargetConfig(domain.KubernetesRuntimeK3s, "demo\nkubectl delete ns prod", "")
	config.OutputDir = t.TempDir()

	if _, err := GeneratePipeline(info, config); err == nil {
		t.Fatal("expected a multi-line context to be rejected")
	}
}

func TestDeployTargetScriptNeutralizesHelmAndSkaffoldTargetOverrides(t *testing.T) {
	projectDir := t.TempDir()
	writeGeneratorFile(t, projectDir, "Chart.yaml", "apiVersion: v2\nname: app\nversion: 0.1.0\n")
	writeGeneratorFile(t, projectDir, "skaffold.yaml", "apiVersion: skaffold/v4beta6\nkind: Config\n")
	overrides := map[string]string{
		"HELM_KUBEAPISERVER":    "https://prod.example",
		"HELM_KUBECONTEXT":      "prod",
		"HELM_KUBETOKEN":        "prod-token",
		"SKAFFOLD_KUBECONFIG":   "/tmp/prod-kubeconfig",
		"SKAFFOLD_KUBE_CONTEXT": "prod",
	}
	for _, strategy := range []string{"helm", "skaffold"} {
		t.Run(strategy, func(t *testing.T) {
			config := deployTargetConfig(domain.KubernetesRuntimeK3s, "demo", "cluster-demo")
			config.Deployment.Strategy = strategy
			info := domain.ProjectInfo{Path: projectDir, Language: "unknown"}
			run := runDeployTargetScript(t, kubernetesDeployTargetScript(config, getDeployCommands(info, config, JenkinsPlatform)), overrides)
			if run.exitErr != nil {
				t.Fatalf("expected the deploy to run, got %v; log:\n%s", run.exitErr, run.log)
			}
			var effect string
			for _, line := range strings.Split(run.log, "\n") {
				if strings.HasPrefix(line, strategy+" ") {
					effect = line
				}
			}
			if effect == "" {
				t.Fatalf("expected a %s effect, log:\n%s", strategy, run.log)
			}
			if !strings.HasSuffix(effect, "| overrides=") {
				t.Fatalf("tool-specific target overrides reached the effect: %q", effect)
			}
			wantFlags := "--kube-context demo --kubeconfig " + run.tmpDir + "/pipeline-deploy-kubeconfig."
			if !strings.Contains(effect, wantFlags) {
				t.Fatalf("expected the effect to name the verified context and snapshot explicitly, got %q", effect)
			}
		})
	}
}
