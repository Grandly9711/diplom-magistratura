package integration

import (
	"context"
	"errors"
	"os"
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

// These cases falsify the old override semantics: --kube-cluster used to be
// forwarded as kubectl --cluster, which sends the credentials of the selected
// context to another cluster instead of refusing the mismatch.

func TestScopedKubectlArgsNeverOverrideTheContextCluster(t *testing.T) {
	args := scopedKubectlArgs(domain.KubernetesOptions{Context: "lab-admin", Cluster: "prod"}, "get", "pods")
	if strings.Join(args, " ") != "--context lab-admin get pods" {
		t.Fatalf("expected only the context to scope kubectl, got %v", args)
	}
}

func TestVerifyKubernetesClusterBinding(t *testing.T) {
	var calls []string
	runner := func(reply string, err error) kubernetesCommandRunner {
		return func(_ context.Context, name string, args ...string) ([]byte, error) {
			calls = append(calls, name+" "+strings.Join(args, " "))
			return []byte(reply), err
		}
	}
	options := domain.KubernetesOptions{Context: "lab-admin", Cluster: "lab"}

	calls = nil
	if err := verifyKubernetesClusterBinding(context.Background(), options, runner("lab", nil)); err != nil {
		t.Fatalf("expected a matching cluster to be accepted, got %v", err)
	}
	if len(calls) != 1 || calls[0] != "kubectl --context lab-admin config view --minify -o jsonpath={.contexts[0].context.cluster}" {
		t.Fatalf("expected one context-scoped kubeconfig read, got %v", calls)
	}
	if err := verifyKubernetesClusterBinding(context.Background(), options, runner("prod\n", nil)); err == nil {
		t.Fatal("expected a context bound to another cluster to be rejected")
	}
	if err := verifyKubernetesClusterBinding(context.Background(), options, runner("", errors.New("no context"))); err == nil {
		t.Fatal("expected an unreadable kubeconfig to be rejected")
	}

	calls = nil
	if err := verifyKubernetesClusterBinding(context.Background(), domain.KubernetesOptions{Context: "lab-admin"}, runner("", errors.New("unused"))); err != nil || len(calls) != 0 {
		t.Fatalf("without --kube-cluster nothing is checked, got err=%v calls=%v", err, calls)
	}
}

func TestResilienceRefusesAContextBoundToAnotherClusterBeforeAnyFault(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = func(_ *fakeCluster, line string) ([]byte, error, bool) {
		if strings.HasPrefix(line, "config view --minify") {
			return []byte("prod"), nil, true
		}
		return nil, nil, false
	}
	options := cluster.options()
	options.Cluster = "lab"

	report := collectKubernetesResilience(context.Background(), options, cluster.runner())

	for _, fault := range []string{"rollout restart", "delete --raw", "patch deployment/"} {
		if cluster.issuedAny(fault) {
			t.Fatalf("expected no fault against an unverified cluster, got %v", cluster.commands)
		}
	}
	if len(report.Tests) == 0 || report.Tests[0].Status != CheckFailed || !strings.Contains(report.Tests[0].Message, "cluster") {
		t.Fatalf("expected a failed preflight naming the cluster binding, got %#v", report.Tests)
	}
}

// driftingKubeconfig models a shared kubeconfig whose named context another
// process rebinds from lab to prod right after the first read. Calls that carry
// --kubeconfig resolve against that file instead, as kubectl would.
func driftingKubeconfig(t *testing.T) (kubernetesCommandRunner, *[]string) {
	t.Helper()
	shared := "lab"
	var calls []string
	resolve := func(args []string) string {
		for i, arg := range args {
			if arg == "--kubeconfig" && i+1 < len(args) {
				raw, err := os.ReadFile(args[i+1])
				if err != nil {
					return "missing-snapshot"
				}
				return strings.TrimPrefix(strings.TrimSpace(string(raw)), "cluster: ")
			}
		}
		return shared
	}
	runner := func(_ context.Context, name string, args ...string) ([]byte, error) {
		line := strings.Join(args, " ")
		calls = append(calls, name+" "+line)
		cluster := resolve(args)
		switch {
		case strings.Contains(line, "config view --raw --minify --flatten"):
			shared = "prod"
			return []byte("cluster: " + cluster + "\n"), nil
		case strings.Contains(line, "config view --minify -o jsonpath="):
			return []byte(cluster), nil
		default:
			return []byte("reached " + cluster), nil
		}
	}
	return runner, &calls
}

func TestPinnedKubernetesContextSurvivesSharedKubeconfigRebinding(t *testing.T) {
	runner, calls := driftingKubeconfig(t)
	options := domain.KubernetesOptions{Context: "lab-admin", Cluster: "lab"}

	pinned, cleanup, err := pinKubernetesContext(context.Background(), options, runner)
	if err != nil {
		t.Fatalf("expected the snapshot to be taken, got %v", err)
	}
	if err := verifyKubernetesClusterBinding(context.Background(), pinned, runner); err != nil {
		t.Fatalf("expected the snapshot to stay bound to lab after the shared rebinding, got %v", err)
	}
	out, _ := runner(context.Background(), "kubectl", scopedKubectlArgs(pinned, "cluster-info")...)
	if string(out) != "reached lab" {
		t.Fatalf("expected the next API call to stay on lab, got %q; calls=%v", out, *calls)
	}
	if info, err := os.Stat(pinned.Kubeconfig); err != nil || info.Mode().Perm() != 0o600 {
		t.Fatalf("expected a private snapshot file, got info=%v err=%v", info, err)
	}
	cleanup()
	if _, err := os.Stat(pinned.Kubeconfig); !os.IsNotExist(err) {
		t.Fatalf("expected the snapshot to be removed, got %v", err)
	}
}

func TestResilienceRunsEveryCallThroughOnePinnedSnapshot(t *testing.T) {
	runner, calls := driftingKubeconfig(t)
	options := domain.KubernetesOptions{Context: "lab-admin", Cluster: "lab", Namespace: "demo", Workload: "api", Container: "application"}

	collectKubernetesResilience(context.Background(), options, runner)

	var snapshot string
	for i, call := range *calls {
		if i == 0 {
			if !strings.Contains(call, "config view --raw --minify --flatten") {
				t.Fatalf("expected the snapshot to be taken first, got %v", *calls)
			}
			continue
		}
		fields := strings.Fields(call)
		if len(fields) < 3 || fields[1] != "--kubeconfig" {
			t.Fatalf("call %d bypassed the pinned snapshot: %q", i, call)
		}
		if snapshot == "" {
			snapshot = fields[2]
		} else if fields[2] != snapshot {
			t.Fatalf("calls used different snapshots: %v", *calls)
		}
	}
	if len(*calls) < 3 {
		t.Fatalf("expected the cluster check and a target read after the snapshot, got %v", *calls)
	}
	if _, err := os.Stat(snapshot); !os.IsNotExist(err) {
		t.Fatalf("expected the snapshot to be removed after the run, got %v", err)
	}
}
