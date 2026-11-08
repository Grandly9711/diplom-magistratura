package integration

import (
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

func TestAddKubernetesChecksScopesEveryLiveKubectlCall(t *testing.T) {
	stub := newLiveScopeKubectlStub(t, "lab")
	report := domain.IntegrationReport{}

	addKubernetesChecks(&report, liveScopeIntegrationOptions())

	calls := readLiveScopeKubectlCalls(t, stub.logPath)
	if len(calls) < 2 {
		t.Fatalf("expected context snapshot and live kubectl calls, got %v", calls)
	}
	first := strings.Fields(calls[0])
	if want := []string{"--context", "lab-admin", "config", "view", "--raw", "--minify", "--flatten"}; !equalStrings(first, want) {
		t.Fatalf("first call must snapshot the selected context without a kubeconfig override, got %v", first)
	}

	var snapshot string
	namespacedGets := map[string]bool{}
	for i, call := range calls {
		args := strings.Fields(call)
		if containsArgument(args, "--cluster") {
			t.Fatalf("call %d forwarded --cluster instead of verifying context binding: %q", i, call)
		}
		if i == 0 {
			continue
		}
		if len(args) < 4 || args[0] != "--kubeconfig" || args[2] != "--context" || args[3] != "lab-admin" {
			t.Fatalf("call %d did not start with the pinned kubeconfig and selected context: %q", i, call)
		}
		if snapshot == "" {
			snapshot = args[1]
		} else if args[1] != snapshot {
			t.Fatalf("call %d used kubeconfig %q instead of shared snapshot %q", i, args[1], snapshot)
		}
		if resource, ok := assertLiveGetIsNamespaced(t, i, args); ok {
			namespacedGets[resource] = true
		}
	}
	if snapshot == "" {
		t.Fatal("no kubeconfig snapshot was used after the initial context read")
	}
	for _, resource := range []string{"deployment/api", "deploy", "pods", "svc", "endpoints", "events"} {
		if !namespacedGets[resource] {
			t.Errorf("expected a namespaced get for %s, calls=%v", resource, calls)
		}
	}
	if _, err := os.Stat(snapshot); !os.IsNotExist(err) {
		t.Fatalf("expected kubeconfig snapshot %q to be removed after live checks, stat error: %v", snapshot, err)
	}
}

func TestAddKubernetesChecksRejectsMismatchedClusterBeforeAPIReads(t *testing.T) {
	stub := newLiveScopeKubectlStub(t, "prod")
	report := domain.IntegrationReport{}

	addKubernetesChecks(&report, liveScopeIntegrationOptions())

	var bindingFailed bool
	for _, check := range report.Checks {
		if check.Name == "Kubernetes cluster binding" && check.Status == CheckFailed {
			bindingFailed = true
			break
		}
	}
	if !bindingFailed {
		t.Fatalf("expected a failed Kubernetes cluster binding check, got %#v", report.Checks)
	}
	bindingCheck := findIntegrationCheck(report.Checks, "Kubernetes cluster binding")
	if !strings.Contains(bindingCheck.Message, `"prod"`) {
		t.Fatalf("expected the failed binding check to report the fake prod cluster, got %#v", bindingCheck)
	}

	calls := readLiveScopeKubectlCalls(t, stub.logPath)
	if len(calls) < 2 {
		t.Fatalf("expected kubeconfig snapshot and binding reads, got %v", calls)
	}
	bindingQuery := strings.Fields(calls[1])
	if len(bindingQuery) < 6 || bindingQuery[0] != "--kubeconfig" || bindingQuery[2] != "--context" || bindingQuery[3] != "lab-admin" || bindingQuery[4] != "config" || bindingQuery[5] != "view" {
		t.Fatalf("expected a pinned config query for the selected context, got %q", calls[1])
	}
	if !strings.Contains(calls[1], "jsonpath={.contexts[0].context.cluster}") {
		t.Fatalf("expected the config query to read the context cluster binding, got %q", calls[1])
	}
	for i, call := range calls {
		args := strings.Fields(call)
		if i == 0 {
			if !containsArgument(args, "config") {
				t.Fatalf("expected first call to read the selected context, got %q", call)
			}
			continue
		}
		if containsArgument(args, "cluster-info") || containsArgument(args, "get") {
			t.Fatalf("cluster binding mismatch reached Kubernetes API on call %d: %q", i, call)
		}
	}
}

func findIntegrationCheck(checks []domain.IntegrationCheck, name string) domain.IntegrationCheck {
	for _, check := range checks {
		if check.Name == name {
			return check
		}
	}
	return domain.IntegrationCheck{}
}

type liveScopeKubectlStub struct {
	logPath string
}

func newLiveScopeKubectlStub(t *testing.T, boundCluster string) liveScopeKubectlStub {
	t.Helper()
	if _, err := exec.LookPath("sh"); err != nil {
		t.Skip("sh is required for the fake kubectl")
	}

	dir := t.TempDir()
	binDir := filepath.Join(dir, "bin")
	if err := os.Mkdir(binDir, 0o755); err != nil {
		t.Fatalf("create fake kubectl directory: %v", err)
	}
	logPath := filepath.Join(dir, "kubectl.log")
	stubPath := filepath.Join(binDir, "kubectl")
	script := `#!/bin/sh
printf '%s\n' "$*" >> "$KUBECTL_LOG"
case "$*" in
  *"config view --raw --minify --flatten"*)
    printf 'apiVersion: v1\n'
    ;;
  *"config view --minify -o jsonpath="*)
    printf '%s' "$KUBECTL_BOUND_CLUSTER"
    ;;
  *"get deployment/api "*)
    printf '%s\n' '{"apiVersion":"apps/v1","kind":"Deployment","metadata":{"name":"api","namespace":"demo","uid":"uid-api-1"},"spec":{"template":{"spec":{"containers":[{"name":"application"}]}}}}'
    ;;
  *"get "*"-o json"*)
    printf '%s\n' '{"items":[]}'
    ;;
esac
`
	if err := os.WriteFile(stubPath, []byte(script), 0o755); err != nil {
		t.Fatalf("write fake kubectl: %v", err)
	}

	t.Setenv("PATH", binDir+string(os.PathListSeparator)+os.Getenv("PATH"))
	t.Setenv("KUBECTL_LOG", logPath)
	t.Setenv("KUBECTL_BOUND_CLUSTER", boundCluster)
	return liveScopeKubectlStub{logPath: logPath}
}

func liveScopeIntegrationOptions() domain.IntegrationOptions {
	options := domain.IntegrationOptions{RunKubernetesChecks: true}
	options.Kubernetes = domain.KubernetesOptions{
		Runtime:   domain.KubernetesRuntimeExternal,
		Context:   "lab-admin",
		Cluster:   "lab",
		Namespace: "demo",
		Workload:  "api",
		Container: "application",
		Events:    true,
	}
	return options
}

func readLiveScopeKubectlCalls(t *testing.T, logPath string) []string {
	t.Helper()
	data, err := os.ReadFile(logPath)
	if err != nil {
		t.Fatalf("read fake kubectl log: %v", err)
	}
	lines := strings.Split(strings.TrimSpace(string(data)), "\n")
	if len(lines) == 1 && lines[0] == "" {
		return nil
	}
	return lines
}

func assertLiveGetIsNamespaced(t *testing.T, callIndex int, args []string) (string, bool) {
	t.Helper()
	for i, arg := range args {
		if arg != "get" || i+1 >= len(args) {
			continue
		}
		resource := args[i+1]
		switch resource {
		case "pods", "svc", "endpoints", "events", "deployment/api", "deploy":
			if !hasFlagValue(args, "-n", "demo") {
				t.Errorf("call %d gets %s without namespace demo: %v", callIndex, resource, args)
			}
			return resource, true
		}
		return "", false
	}
	return "", false
}

func hasFlagValue(args []string, flag, value string) bool {
	for i := 0; i+1 < len(args); i++ {
		if args[i] == flag && args[i+1] == value {
			return true
		}
	}
	return false
}

func containsArgument(args []string, want string) bool {
	for _, arg := range args {
		if arg == want {
			return true
		}
	}
	return false
}

func equalStrings(got, want []string) bool {
	if len(got) != len(want) {
		return false
	}
	for i := range want {
		if got[i] != want[i] {
			return false
		}
	}
	return true
}
