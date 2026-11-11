package generator

import (
	"encoding/json"
	"errors"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

func TestPodScannerUsesSelectedContextWhenAgentContextDiffers(t *testing.T) {
	config := domain.Config{}
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s
	config.Deployment.KubernetesContext = "test-context"
	config.Deployment.KubernetesCluster = "cluster-demo"
	dir, exit := runScannerShell(t, "kube-bench", "wrong_current_context", podScannerCommandForTarget(config, "kube-bench", "example/scanner:1", []string{"--json"}, "42"), false)
	if exit != 0 {
		t.Fatalf("scanner failed with selected context: exit=%d, calls=%s", exit, readScannerFile(t, dir, "calls"))
	}
	calls := readScannerFile(t, dir, "calls")
	if strings.Contains(calls, "config current-context") || !strings.Contains(calls, "--context=test-context --request-timeout=10s create -f -") {
		t.Fatalf("scanner must create through the selected context, calls=%s", calls)
	}
	minikube := domain.Config{}
	minikube.Deployment.KubernetesRuntime = domain.KubernetesRuntimeMinikube
	t.Setenv("MINIKUBE_PROFILE", "test-context")
	dir, exit = runScannerShell(t, "kube-bench", "wrong_current_context", podScannerCommandForTarget(minikube, "kube-bench", "example/scanner:1", []string{"--json"}, "42"), false)
	if exit != 0 || strings.Contains(readScannerFile(t, dir, "calls"), "config current-context") {
		t.Fatalf("minikube scanner must use its profile despite the agent context: exit=%d, calls=%s", exit, readScannerFile(t, dir, "calls"))
	}
}

func TestGeneratedScannerStagesUseSelectedContext(t *testing.T) {
	config := domain.Config{Platform: JenkinsPlatform}
	config.Deployment.Enabled = true
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s
	config.Deployment.KubernetesContext = "test-context"
	config.Security.Enabled = true
	config.Security.KubeBench.Enabled = true
	content := generateJenkins(domain.ProjectInfo{Path: t.TempDir(), Deployment: []string{"kubernetes"}}, config).Content
	if got := strings.Count(content, "scan_context=test-context"); got != 2 {
		t.Fatalf("expected kube-hunter and kube-bench to use the selected context, got %d occurrences", got)
	}
	if strings.Contains(content, "scan_context=$(kubectl config current-context") {
		t.Fatal("explicit scanner target fell back to the agent's current context")
	}
}

func TestPodScannerRejectsClusterMismatchBeforeCreate(t *testing.T) {
	config := domain.Config{}
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s
	config.Deployment.KubernetesContext = "test-context"
	config.Deployment.KubernetesCluster = "other-cluster"
	dir, exit := runScannerShell(t, "kube-bench", "wrong_current_context", podScannerCommandForTarget(config, "kube-bench", "example/scanner:1", []string{"--json"}, "42"), false)
	if exit != 70 {
		t.Fatalf("expected a cluster-binding refusal (70), got %d: calls=%s", exit, readScannerFile(t, dir, "calls"))
	}
	if calls := readScannerFile(t, dir, "calls"); !strings.Contains(calls, "config view --minify") || strings.Contains(calls, " create -f -") {
		t.Fatalf("scanner created a Pod before checking cluster binding: calls=%s", calls)
	}
	if !strings.Contains(readScannerFile(t, dir, "kube-bench-diagnostics.txt"), "bound to another cluster") {
		t.Fatal("scanner refusal did not identify the mismatched cluster")
	}
}

func TestPodScannerRejectsContextOutsideMinikubeProfile(t *testing.T) {
	t.Setenv("MINIKUBE_PROFILE", "test-context")
	config := domain.Config{}
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeMinikube
	config.Deployment.KubernetesContext = "prod"
	dir, exit := runScannerShell(t, "kube-bench", "wrong_current_context", podScannerCommandForTarget(config, "kube-bench", "example/scanner:1", []string{"--json"}, "42"), false)
	if exit != 70 {
		t.Fatalf("expected context/profile refusal (70), got %d", exit)
	}
	if calls, err := os.ReadFile(filepath.Join(dir, "calls")); err == nil && strings.Contains(string(calls), " create -f -") {
		t.Fatalf("scanner created a Pod despite the context/profile mismatch: calls=%s", calls)
	}
	if !strings.Contains(readScannerFile(t, dir, "kube-bench-diagnostics.txt"), "differs from minikube profile") {
		t.Fatal("scanner refusal did not identify the context/profile mismatch")
	}
}

func TestPodScannerChecksAPIContextBeforeCreate(t *testing.T) {
	config := domain.Config{}
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s
	config.Deployment.KubernetesContext = "test-context"
	dir, exit := runScannerShell(t, "kube-bench", "unreachable_context", podScannerCommandForTarget(config, "kube-bench", "example/scanner:1", []string{"--json"}, "42"), false)
	if exit != 70 || scannerStatus(t, dir, "kube-bench")["status"] != "context_error" {
		t.Fatalf("unreachable context must fail before creation with context_error: exit=%d", exit)
	}
	if calls := readScannerFile(t, dir, "calls"); !strings.Contains(calls, "cluster-info") || strings.Contains(calls, " create -f -") {
		t.Fatalf("scanner failed to check the API before Pod creation: calls=%s", calls)
	}
}

// Execute the emitted POSIX shell against a fake API client. These tests exercise
// process exit status, traps, pipelines, and argv quoting without a cluster.
func TestPodScannerProcessEvidence(t *testing.T) {
	tests := []struct {
		name, scenario, status, scannerExit, logs, cleanup string
		exit                                               int
	}{
		{"completed", "success", "completed", "0", "collected", "deleted", 0},
		{"failed checks", "failed", "failed_checks", "42", "collected", "deleted", 42},
		{"failed checks survive logs and cleanup errors", "failed_all", "failed_checks", "42", "error", "failed", 42},
		{"scanner process failure", "process_error", "failed", "23", "collected", "deleted", 23},
		{"context command error", "context_error", "context_error", "unknown", "not_collected", "not_created", 17},
		{"empty context", "empty_context", "context_error", "unknown", "not_collected", "not_created", 70},
		{"create error", "create_error", "create_unknown", "unknown", "not_collected", "unknown", 18},
		{"malformed create identity", "malformed_identity", "create_unknown", "unknown", "not_collected", "unknown", 70},
		{"get error", "get_error", "observation_error", "unknown", "unverified", "deleted", 19},
		{"replacement pod", "replacement", "target_changed", "unknown", "not_collected", "deleted", 70},
		{"invalid exit", "invalid_exit", "invalid_exit", "oops", "partial", "deleted", 70},
		{"negative exit", "negative_exit", "invalid_exit", "-1", "partial", "deleted", 70},
		{"out of range exit", "large_exit", "invalid_exit", "256", "partial", "deleted", 70},
		{"missing exit times out", "running", "timeout", "unknown", "partial", "deleted", 124},
		{"missing logs", "empty_logs", "report_missing", "0", "collected", "deleted", 65},
		{"failed logs", "logs_error", "logs_error", "0", "error", "deleted", 74},
		{"pod replaced while collecting logs", "logs_replacement", "logs_error", "0", "unverified", "failed", 74},
		{"failed delete", "delete_error", "completed", "0", "collected", "failed", 75},
		{"unconfirmed deletion", "wait_error", "completed", "0", "collected", "delete_requested", 75},
	}
	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			dir, exit := runScannerShell(t, "kube-bench", test.scenario, podScannerCommand("kube-bench", "example/scanner:1", []string{"--json"}, "42"), false)
			if exit != test.exit {
				t.Fatalf("exit = %d, want %d; diagnostics: %s", exit, test.exit, readScannerFile(t, dir, "kube-bench-diagnostics.txt"))
			}
			status := scannerStatus(t, dir, "kube-bench")
			for key, want := range map[string]string{"status": test.status, "scanner_exit_code": test.scannerExit, "logs": test.logs, "cleanup": test.cleanup} {
				if status[key] != want {
					t.Errorf("%s = %q, want %q", key, status[key], want)
				}
			}
			calls := readScannerFile(t, dir, "calls")
			for _, call := range strings.Split(calls, "\n") {
				if strings.HasPrefix(call, "delete pod ") || strings.HasPrefix(call, "delete kube-bench ") || strings.Contains(call, " --request-timeout=10s delete pod ") {
					t.Fatalf("scanner must never pre-delete a fixed name: %s", calls)
				}
			}
			if test.scenario == "running" {
				if got := strings.Count(calls, "state.terminated.exitCode}"); got != 30 {
					t.Errorf("polls = %d, want 30", got)
				}
				if got := strings.Count(readScannerFile(t, dir, "sleeps"), "2\n"); got != 29 {
					t.Errorf("sleeps = %d, want 29", got)
				}
			}
			if status["uid"] != "" {
				assertScannerUIDCleanup(t, dir, calls)
			} else if strings.Contains(calls, "delete") {
				t.Fatalf("cleanup must not guess target after unknown create: %s", calls)
			}
		})
	}
}

func TestPodScannerManifestPreservesArguments(t *testing.T) {
	args := []string{"--json", "--config-dir", "a path/'quote'\\literal\nline\t$(touch injected);`touch injected2`", "--benchmark", "cis"}
	dir, exit := runScannerShell(t, "kube-bench", "success", podScannerCommand("kube-bench", "example/scanner:1", args, "42"), false)
	if exit != 0 {
		t.Fatalf("exit = %d", exit)
	}
	var manifest struct {
		APIVersion string                              `json:"apiVersion"`
		Kind       string                              `json:"kind"`
		Metadata   struct{ Name, GenerateName string } `json:"metadata"`
		Spec       struct {
			RestartPolicy         string `json:"restartPolicy"`
			ActiveDeadlineSeconds int    `json:"activeDeadlineSeconds"`
			Containers            []struct {
				Name, Image string
				Args        []string
			} `json:"containers"`
		} `json:"spec"`
	}
	if err := json.Unmarshal([]byte(readScannerFile(t, dir, "manifest.json")), &manifest); err != nil {
		t.Fatal(err)
	}
	if manifest.Kind != "Pod" || manifest.APIVersion != "v1" || manifest.Metadata.GenerateName != "pipeline-kube-bench-" || manifest.Metadata.Name != "" {
		t.Fatalf("pod must use server-generated identity: %+v", manifest)
	}
	if manifest.Spec.RestartPolicy != "Never" || manifest.Spec.ActiveDeadlineSeconds != 300 {
		t.Fatalf("scanner pod must run once with bounded lifetime: %+v", manifest.Spec)
	}
	if len(manifest.Spec.Containers) != 1 || manifest.Spec.Containers[0].Name != "scanner" || manifest.Spec.Containers[0].Image != "example/scanner:1" || !reflect.DeepEqual(manifest.Spec.Containers[0].Args, args) {
		t.Fatalf("manifest changed scanner argv: %+v", manifest.Spec.Containers)
	}
	for _, name := range []string{"injected", "injected2"} {
		if _, err := os.Stat(filepath.Join(dir, name)); !errors.Is(err, os.ErrNotExist) {
			t.Fatalf("shell executed manifest data %q: %v", name, err)
		}
	}
}

func TestLocalScannerProcessEvidence(t *testing.T) {
	tests := []struct {
		name, scenario, status, scannerExit string
		exit                                int
		stale                               bool
	}{
		{"completed", "success", "completed", "0", 0, false},
		{"nonzero is ambiguous", "denied", "failed_or_denied", "2", 2, false},
		{"exact nonzero preserved", "failed", "failed_or_denied", "42", 42, false},
		{"zero without report", "empty_report", "report_missing", "0", 65, false},
		{"stale report cannot pass", "empty_report", "report_missing", "0", 65, true},
		{"new report replaces stale", "success", "completed", "0", 0, true},
		{"timeout or scanner exit 124", "timeout", "timeout_or_exit_124", "124", 124, false},
		{"killed or scanner exit 137", "timeout_killed", "killed_or_exit_137", "137", 137, false},
		{"launcher or scanner exit", "timeout_error", "launcher_or_scanner_exit", "125", 125, false},
	}
	for _, test := range tests {
		t.Run(test.name, func(t *testing.T) {
			dir, exit := runScannerShell(t, "kubescape", test.scenario, localScannerCommand("kubescape", "fake-scanner"), test.stale)
			if exit != test.exit {
				t.Fatalf("exit = %d, want %d", exit, test.exit)
			}
			status := scannerStatus(t, dir, "kubescape")
			if status["status"] != test.status || status["scanner_exit_code"] != test.scannerExit || status["cleanup"] != "not_applicable" {
				t.Fatalf("unexpected process evidence: %v", status)
			}
			for _, suffix := range []string{"report.json", "process.status", "diagnostics.txt"} {
				if strings.Contains(readScannerFile(t, dir, "kubescape-"+suffix), "STALE") {
					t.Errorf("stale %s survived", suffix)
				}
			}
			if test.scenario == "success" && readScannerFile(t, dir, "kubescape-report.json") != "{\"fresh\":true}\n" {
				t.Error("expected fresh report")
			}
		})
	}
}

func TestScannerStepsPublishEvidenceBeforeFailure(t *testing.T) {
	steps := strings.Join(scannerSteps("kube-bench", "scanner-command"), "\n")
	for _, fragment := range []string{
		"catchError(buildResult: 'FAILURE', stageResult: 'FAILURE', catchInterruptions: false)",
		"returnStatus: true", "fileExists('kube-bench-process.status')", "readFile('kube-bench-process.status')",
		"command_exit_code: exitCode", "coverage: 'unknown'", "policy: policyOutcome",
		"details['status'] == 'failed_checks'", "reported failed checks",
		"writeFile file: 'kube-bench-result.json'", "groovy.json.JsonOutput.toJson(report)",
		"if (exitCode != 0) { error(", "unstable('kube-bench process completed; security coverage and policy are not verified')",
	} {
		if !strings.Contains(steps, fragment) {
			t.Errorf("scanner steps missing %q:\n%s", fragment, steps)
		}
	}
	if strings.Index(steps, "writeFile file:") > strings.Index(steps, "error(") {
		t.Error("failure must not skip writing process summary")
	}
	if strings.Index(steps, "error(") > strings.Index(steps, "unstable(") {
		t.Error("a process failure must not be downgraded to unknown-coverage unstable")
	}
}

func TestScannerSignalExitConventions(t *testing.T) {
	for _, command := range []string{
		podScannerCommand("kube-bench", "example/scanner:1", nil, "42"),
		localScannerCommand("kubescape", "fake-scanner"),
	} {
		for _, fragment := range []string{"exit 130' INT", "exit 129' HUP", "exit 143' TERM"} {
			if !strings.Contains(command, fragment) {
				t.Errorf("scanner command missing signal convention %q", fragment)
			}
		}
	}
}

func assertScannerUIDCleanup(t *testing.T, dir, calls string) {
	t.Helper()
	var options struct {
		APIVersion    string `json:"apiVersion"`
		Kind          string `json:"kind"`
		Preconditions struct {
			UID string `json:"uid"`
		} `json:"preconditions"`
	}
	if err := json.Unmarshal([]byte(readScannerFile(t, dir, "delete.json")), &options); err != nil {
		t.Fatal(err)
	}
	if options.APIVersion != "v1" || options.Kind != "DeleteOptions" || options.Preconditions.UID != "11111111-aaaa-4444-bbbb-222222222222" {
		t.Fatalf("cleanup missing original UID precondition: %+v", options)
	}
	if strings.Count(calls, "delete --raw /api/v1/namespaces/scan-space/pods/pipeline-kube-bench-abc -f -") != 1 {
		t.Fatalf("cleanup must delete exactly created namespace/name: %s", calls)
	}
	if strings.Index(calls, "create -f -") > strings.Index(calls, "delete --raw") {
		t.Fatal("cleanup occurred before create")
	}
}

func scannerStatus(t *testing.T, dir, scanner string) map[string]string {
	t.Helper()
	result := make(map[string]string)
	for _, line := range strings.Split(readScannerFile(t, dir, scanner+"-process.status"), "\n") {
		key, value, ok := strings.Cut(line, "=")
		if ok {
			result[key] = value
		}
	}
	return result
}

func readScannerFile(t *testing.T, dir, name string) string {
	t.Helper()
	data, err := os.ReadFile(filepath.Join(dir, name))
	if err != nil {
		t.Fatalf("read %s: %v", name, err)
	}
	return string(data)
}

func runScannerShell(t *testing.T, scanner, scenario, command string, stale bool) (string, int) {
	t.Helper()
	dir := t.TempDir()
	bin := filepath.Join(dir, "bin")
	if err := os.Mkdir(bin, 0o755); err != nil {
		t.Fatal(err)
	}
	for name, script := range map[string]string{
		"kubectl": scannerFakeKubectl,
		"sleep":   "#!/bin/sh\nprintf '%s\\n' \"$*\" >> \"$SCAN_DIR/sleeps\"\n",
		"timeout": `#!/bin/sh
case "$SCAN_CASE" in
  timeout) exit 124;;
  timeout_killed) exit 137;;
  timeout_error) exit 125;;
esac
shift 3
exec "$@"
`,
		"fake-scanner": `#!/bin/sh
echo scanner-diagnostic
case "$SCAN_CASE" in
  success) printf '{"fresh":true}\n' > kubescape-report.json;;
  denied) printf '{"policy":"denied"}\n' > kubescape-report.json; exit 2;;
  failed) exit 42;;
  empty_report) :;;
  *) exit 99;;
esac
`,
	} {
		if err := os.WriteFile(filepath.Join(bin, name), []byte(script), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	if stale {
		for _, suffix := range []string{"report.json", "process.status", "diagnostics.txt"} {
			if err := os.WriteFile(filepath.Join(dir, scanner+"-"+suffix), []byte("STALE\n"), 0o600); err != nil {
				t.Fatal(err)
			}
		}
	}
	cmd := exec.Command("/bin/sh", "-c", command)
	cmd.Dir = dir
	cmd.Env = append(os.Environ(), "PATH="+bin+string(os.PathListSeparator)+os.Getenv("PATH"), "SCAN_DIR="+dir, "SCAN_CASE="+scenario)
	output, err := cmd.CombinedOutput()
	if err == nil {
		return dir, 0
	}
	var exitErr *exec.ExitError
	if !errors.As(err, &exitErr) {
		t.Fatalf("run generated shell: %v; %s", err, output)
	}
	return dir, exitErr.ExitCode()
}

const scannerFakeKubectl = `#!/bin/sh
set -eu
printf '%s\n' "$*" >> "$SCAN_DIR/calls"
if [ "$1" = config ]; then
  case "$SCAN_CASE" in context_error) exit 17;; empty_context) exit 0;; esac
  if [ "$SCAN_CASE" = wrong_current_context ]; then printf 'prod\n'; exit 0; fi
  printf 'test-context\n'
  exit 0
fi
[ "$1" = --context=test-context ] || exit 98
shift
[ "$1" = --request-timeout=10s ] || exit 98
shift
case "$1" in
  config)
    printf 'cluster-demo'
    ;;
  cluster-info)
    [ "$SCAN_CASE" != unreachable_context ] || exit 17
    ;;
  create)
    cat > "$SCAN_DIR/manifest.json"
    [ "$SCAN_CASE" != create_error ] || exit 18
	case "$SCAN_CASE" in malformed_identity) printf 'malformed'; exit 0;; esac
    printf 'pipeline-kube-bench-abc|scan-space|11111111-aaaa-4444-bbbb-222222222222'
    ;;
  get)
    last_arg=
    for argument do last_arg=$argument; done
    if [ "$last_arg" = 'jsonpath={.metadata.uid}' ]; then
	  case "$SCAN_CASE" in
	    get_error) :;;
	    logs_replacement)
	      count=0
	      [ ! -f "$SCAN_DIR/uid_get_count" ] || count=$(cat "$SCAN_DIR/uid_get_count")
	      count=$((count + 1))
	      printf '%s' "$count" > "$SCAN_DIR/uid_get_count"
	      if [ "$count" -gt 1 ]; then printf '99999999-aaaa-4444-bbbb-222222222222'; else printf '11111111-aaaa-4444-bbbb-222222222222'; fi
	      exit 0
	      ;;
	    *) printf '11111111-aaaa-4444-bbbb-222222222222'; exit 0;;
	  esac
    fi
    case "$SCAN_CASE" in
      get_error) exit 19;;
      replacement) printf '99999999-aaaa-4444-bbbb-222222222222|0'; exit 0;;
      running) scanner_exit=;;
      invalid_exit) scanner_exit=oops;;
      negative_exit) scanner_exit=-1;;
      large_exit) scanner_exit=256;;
	  failed|failed_all) scanner_exit=42;;
	  process_error) scanner_exit=23;;
      *) scanner_exit=0;;
    esac
    printf '11111111-aaaa-4444-bbbb-222222222222|%s' "$scanner_exit"
    ;;
  logs)
    case "$SCAN_CASE" in
      logs_error|failed_all) echo logs-unavailable >&2; exit 20;;
      empty_logs) exit 0;;
    esac
    printf '{"scanner":"process-report"}\n'
    ;;
  delete)
    [ "$2" = --raw ] || exit 98
    cat > "$SCAN_DIR/delete.json"
	case "$SCAN_CASE" in delete_error|failed_all|logs_replacement) exit 21;; esac
    ;;
  wait)
    [ "$SCAN_CASE" != wait_error ] || exit 22
    ;;
  *) exit 99;;
esac
`
