package integration

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"

	"pipeline-tool/internal/domain"
)

type nodeList struct {
	Items []struct {
		Metadata struct {
			Name string `json:"name"`
		} `json:"metadata"`
		Status struct {
			Conditions []struct {
				Type   string `json:"type"`
				Status string `json:"status"`
				Reason string `json:"reason"`
			} `json:"conditions"`
		} `json:"status"`
	} `json:"items"`
}

type podList struct {
	Items []struct {
		Metadata struct {
			Name string `json:"name"`
		} `json:"metadata"`
		Status struct {
			Phase      string `json:"phase"`
			Conditions []struct {
				Type   string `json:"type"`
				Status string `json:"status"`
				Reason string `json:"reason"`
			} `json:"conditions"`
			ContainerStatuses []struct {
				Name         string `json:"name"`
				Ready        bool   `json:"ready"`
				RestartCount int    `json:"restartCount"`
				State        struct {
					Waiting *struct {
						Reason string `json:"reason"`
					} `json:"waiting,omitempty"`
				} `json:"state"`
				LastState struct {
					Terminated *struct {
						Reason string `json:"reason"`
					} `json:"terminated,omitempty"`
				} `json:"lastState"`
			} `json:"containerStatuses"`
		} `json:"status"`
	} `json:"items"`
}

type deploymentList struct {
	Items []struct {
		Metadata struct {
			Name string `json:"name"`
		} `json:"metadata"`
		Spec struct {
			Replicas *int `json:"replicas"`
		} `json:"spec"`
		Status struct {
			AvailableReplicas int `json:"availableReplicas"`
		} `json:"status"`
	} `json:"items"`
}

type serviceList struct {
	Items []struct {
		Metadata struct {
			Name string `json:"name"`
		} `json:"metadata"`
		Spec struct {
			Type      string            `json:"type"`
			ClusterIP string            `json:"clusterIP"`
			Selector  map[string]string `json:"selector"`
		} `json:"spec"`
	} `json:"items"`
}

type endpointsList struct {
	Items []struct {
		Metadata struct {
			Name string `json:"name"`
		} `json:"metadata"`
		Subsets []struct {
			Addresses []struct {
				IP string `json:"ip"`
			} `json:"addresses"`
		} `json:"subsets"`
	} `json:"items"`
}

type kubernetesSnapshotCollector func(context.Context, domain.KubernetesOptions) (domain.KubernetesSnapshot, error)

func collectKubernetesSnapshot(ctx context.Context, options domain.KubernetesOptions) (domain.KubernetesSnapshot, error) {
	namespace := kubernetesNamespace(options)
	selectorArgs := kubernetesSelectorArgs(options)

	nodesRaw, err := runKubectlOutput(ctx, options, "get", "nodes", "-o", "json")
	if err != nil {
		return domain.KubernetesSnapshot{}, err
	}

	podArgs := append([]string{"get", "pods", "-n", namespace}, selectorArgs...)
	podArgs = append(podArgs, "-o", "json")
	podsRaw, err := runKubectlOutput(ctx, options, podArgs...)
	if err != nil {
		return domain.KubernetesSnapshot{}, err
	}

	deployArgs := append([]string{"get", "deploy", "-n", namespace}, selectorArgs...)
	deployArgs = append(deployArgs, "-o", "json")
	deploymentsRaw, err := runKubectlOutput(ctx, options, deployArgs...)
	if err != nil {
		return domain.KubernetesSnapshot{}, err
	}

	servicesRaw, err := runKubectlOutput(ctx, options, "get", "svc", "-n", namespace, "-o", "json")
	if err != nil {
		return domain.KubernetesSnapshot{}, err
	}

	endpointsRaw, err := runKubectlOutput(ctx, options, "get", "endpoints", "-n", namespace, "-o", "json")
	if err != nil {
		return domain.KubernetesSnapshot{}, err
	}

	return buildKubernetesSnapshot(nodesRaw, podsRaw, deploymentsRaw, servicesRaw, endpointsRaw, time.Now()), nil
}

func collectKubernetesSnapshots(ctx context.Context, options domain.KubernetesOptions, collector kubernetesSnapshotCollector) ([]domain.KubernetesSnapshot, error) {
	if collector == nil {
		collector = collectKubernetesSnapshot
	}

	first, err := collector(ctx, options)
	if err != nil {
		return nil, err
	}
	snapshots := []domain.KubernetesSnapshot{first}

	if !options.Watch {
		return snapshots, nil
	}

	interval, duration, err := kubernetesWatchTiming(options)
	if err != nil {
		return nil, err
	}
	if duration <= 0 {
		return snapshots, nil
	}

	deadline := time.Now().Add(duration)
	timer := time.NewTimer(interval)
	defer timer.Stop()

	for {
		select {
		case <-ctx.Done():
			return snapshots, ctx.Err()
		case <-timer.C:
			if time.Now().After(deadline) {
				return snapshots, nil
			}
			snapshot, err := collector(ctx, options)
			if err != nil {
				return snapshots, err
			}
			snapshots = append(snapshots, snapshot)
			timer.Reset(interval)
		}
	}
}

func kubernetesWatchTiming(options domain.KubernetesOptions) (time.Duration, time.Duration, error) {
	interval := 5 * time.Second
	if strings.TrimSpace(options.WatchInterval) != "" {
		parsed, err := time.ParseDuration(strings.TrimSpace(options.WatchInterval))
		if err != nil {
			return 0, 0, fmt.Errorf("invalid watch interval %q: %w", options.WatchInterval, err)
		}
		interval = parsed
	}
	if interval <= 0 {
		return 0, 0, fmt.Errorf("watch interval must be positive")
	}

	duration := time.Duration(0)
	if strings.TrimSpace(options.WatchDuration) != "" {
		parsed, err := time.ParseDuration(strings.TrimSpace(options.WatchDuration))
		if err != nil {
			return 0, 0, fmt.Errorf("invalid watch duration %q: %w", options.WatchDuration, err)
		}
		duration = parsed
	}
	if duration < 0 {
		return 0, 0, fmt.Errorf("watch duration must not be negative")
	}

	return interval, duration, nil
}

func buildKubernetesSnapshot(nodesRaw, podsRaw, deploymentsRaw, servicesRaw, endpointsRaw []byte, now time.Time) domain.KubernetesSnapshot {
	snapshot := domain.KubernetesSnapshot{
		Timestamp: now.Format(time.RFC3339),
	}

	nodeReady, nodeTotal, degraded := evaluateNodes(nodesRaw)
	snapshot.ReadyNodes = nodeReady
	snapshot.TotalNodes = nodeTotal
	snapshot.Degraded = append(snapshot.Degraded, degraded...)

	podReady, podTotal, restartCount, degraded := evaluatePods(podsRaw)
	snapshot.ReadyPods = podReady
	snapshot.TotalPods = podTotal
	snapshot.RestartCount = restartCount
	snapshot.Degraded = append(snapshot.Degraded, degraded...)

	deployReady, deployTotal, degraded := evaluateDeployments(deploymentsRaw)
	snapshot.AvailableDeployments = deployReady
	snapshot.TotalDeployments = deployTotal
	snapshot.Degraded = append(snapshot.Degraded, degraded...)

	serviceReady, serviceTotal, degraded := evaluateServices(servicesRaw, endpointsRaw)
	snapshot.ReadyServices = serviceReady
	snapshot.TotalServices = serviceTotal
	snapshot.Degraded = append(snapshot.Degraded, degraded...)

	return snapshot
}

func evaluateNodes(raw []byte) (int, int, []string) {
	var nodes nodeList
	if json.Unmarshal(raw, &nodes) != nil {
		return 0, 0, []string{"nodes: unable to parse kubectl JSON"}
	}

	ready := 0
	var degraded []string
	for _, node := range nodes.Items {
		if hasReadyCondition(node.Status.Conditions) {
			ready++
			continue
		}
		degraded = append(degraded, fmt.Sprintf("node/%s not Ready", node.Metadata.Name))
	}
	return ready, len(nodes.Items), degraded
}

func evaluatePods(raw []byte) (int, int, int, []string) {
	var pods podList
	if json.Unmarshal(raw, &pods) != nil {
		return 0, 0, 0, []string{"pods: unable to parse kubectl JSON"}
	}

	ready := 0
	restarts := 0
	var degraded []string
	for _, pod := range pods.Items {
		podHealthy := pod.Status.Phase == "Succeeded" || (pod.Status.Phase == "Running" && hasReadyCondition(pod.Status.Conditions))
		for _, container := range pod.Status.ContainerStatuses {
			restarts += container.RestartCount
			if container.State.Waiting != nil && container.State.Waiting.Reason != "" {
				degraded = append(degraded, fmt.Sprintf("pod/%s container/%s waiting: %s", pod.Metadata.Name, container.Name, container.State.Waiting.Reason))
				podHealthy = false
			}
			if container.LastState.Terminated != nil && container.LastState.Terminated.Reason == "OOMKilled" {
				degraded = append(degraded, fmt.Sprintf("pod/%s container/%s last terminated: OOMKilled", pod.Metadata.Name, container.Name))
				podHealthy = false
			}
		}
		if podHealthy {
			ready++
			continue
		}
		if pod.Status.Phase != "Running" && pod.Status.Phase != "Succeeded" {
			degraded = append(degraded, fmt.Sprintf("pod/%s phase: %s", pod.Metadata.Name, pod.Status.Phase))
		} else if !hasReadyCondition(pod.Status.Conditions) {
			degraded = append(degraded, fmt.Sprintf("pod/%s not Ready", pod.Metadata.Name))
		}
	}
	return ready, len(pods.Items), restarts, degraded
}

func evaluateDeployments(raw []byte) (int, int, []string) {
	var deployments deploymentList
	if json.Unmarshal(raw, &deployments) != nil {
		return 0, 0, []string{"deployments: unable to parse kubectl JSON"}
	}

	available := 0
	var degraded []string
	for _, deployment := range deployments.Items {
		desired := 1
		if deployment.Spec.Replicas != nil {
			desired = *deployment.Spec.Replicas
		}
		if deployment.Status.AvailableReplicas >= desired {
			available++
			continue
		}
		degraded = append(degraded, fmt.Sprintf("deployment/%s available %d/%d", deployment.Metadata.Name, deployment.Status.AvailableReplicas, desired))
	}
	return available, len(deployments.Items), degraded
}

func evaluateServices(servicesRaw, endpointsRaw []byte) (int, int, []string) {
	var services serviceList
	if json.Unmarshal(servicesRaw, &services) != nil {
		return 0, 0, []string{"services: unable to parse kubectl JSON"}
	}

	endpointsByService := map[string]int{}
	var endpoints endpointsList
	if json.Unmarshal(endpointsRaw, &endpoints) != nil {
		return 0, len(services.Items), []string{"endpoints: unable to parse kubectl JSON"}
	}
	for _, endpoint := range endpoints.Items {
		for _, subset := range endpoint.Subsets {
			endpointsByService[endpoint.Metadata.Name] += len(subset.Addresses)
		}
	}

	ready := 0
	total := 0
	var degraded []string
	for _, service := range services.Items {
		if len(service.Spec.Selector) == 0 || service.Spec.Type == "ExternalName" || service.Spec.ClusterIP == "None" {
			continue
		}
		total++
		if endpointsByService[service.Metadata.Name] > 0 {
			ready++
			continue
		}
		degraded = append(degraded, fmt.Sprintf("service/%s has no ready endpoints", service.Metadata.Name))
	}
	return ready, total, degraded
}

func hasReadyCondition(conditions []struct {
	Type   string `json:"type"`
	Status string `json:"status"`
	Reason string `json:"reason"`
}) bool {
	for _, condition := range conditions {
		if condition.Type == "Ready" && condition.Status == "True" {
			return true
		}
	}
	return false
}

func kubernetesNamespace(options domain.KubernetesOptions) string {
	if strings.TrimSpace(options.Namespace) != "" {
		return strings.TrimSpace(options.Namespace)
	}
	return "default"
}

func kubernetesSelectorArgs(options domain.KubernetesOptions) []string {
	if strings.TrimSpace(options.Selector) == "" {
		return nil
	}
	return []string{"-l", strings.TrimSpace(options.Selector)}
}

// scopedKubectlArgs addresses kubectl to the selected context and, once
// pinKubernetesContext has run, to its private kubeconfig snapshot. The
// optional --kube-cluster is never forwarded as kubectl --cluster, because that
// would send the context's credentials to another cluster; it is checked by
// verifyKubernetesClusterBinding instead.
func scopedKubectlArgs(options domain.KubernetesOptions, args ...string) []string {
	scoped := make([]string, 0, len(args)+4)
	if options.Kubeconfig != "" {
		scoped = append(scoped, "--kubeconfig", options.Kubeconfig)
	}
	if contextName := strings.TrimSpace(options.Context); contextName != "" {
		scoped = append(scoped, "--context", contextName)
	}
	return append(scoped, args...)
}

// pinKubernetesContext copies the selected context, with its cluster and
// credentials only, from the agent's kubeconfig into a private 0600 file and
// returns options that address every later kubectl call to that file. Without
// it each call would resolve the context name in the shared kubeconfig again,
// so another process could rebind the name between the cluster check and a
// fault.
//
// Live checks and failure tests call it once per operation, before the
// cluster check, with an unscoped runner; the caller runs cleanup when the
// operation ends. Without a context there is nothing to pin and options are
// returned unchanged. A failed copy is an error and the caller must stop
// before any API request. The snapshot freezes kubeconfig names; it does not
// prove the identity of the cluster behind the server URL.
func pinKubernetesContext(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner) (domain.KubernetesOptions, func(), error) {
	noop := func() {}
	if strings.TrimSpace(options.Context) == "" || options.Kubeconfig != "" {
		return options, noop, nil
	}
	raw, err := runner(ctx, "kubectl", scopedKubectlArgs(options, "config", "view", "--raw", "--minify", "--flatten")...)
	if err != nil {
		return options, noop, fmt.Errorf("snapshot the selected context: %w", err)
	}
	file, err := os.CreateTemp("", "pipeline-kubeconfig-*")
	if err != nil {
		return options, noop, fmt.Errorf("create kubeconfig snapshot: %w", err)
	}
	cleanup := func() { _ = os.Remove(file.Name()) }
	if _, err := file.Write(raw); err != nil {
		file.Close()
		cleanup()
		return options, noop, fmt.Errorf("write kubeconfig snapshot: %w", err)
	}
	if err := file.Close(); err != nil {
		cleanup()
		return options, noop, fmt.Errorf("write kubeconfig snapshot: %w", err)
	}
	options.Kubeconfig = file.Name()
	return options, cleanup, nil
}

// verifyKubernetesClusterBinding checks that the selected kubeconfig context
// names the cluster given by --kube-cluster. Live checks and failure tests
// call it before their first request to the API server, with an unscoped
// runner, after pinKubernetesContext so that later calls use the same binding;
// it reads only the local kubeconfig.
//
// Without --kube-cluster it does nothing. An unreadable kubeconfig or another
// cluster name is an error, and the caller must stop before any read or fault.
// The binding is by kubeconfig name, not by proven cluster identity.
func verifyKubernetesClusterBinding(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner) error {
	want := strings.TrimSpace(options.Cluster)
	if want == "" {
		return nil
	}
	out, err := runner(ctx, "kubectl", scopedKubectlArgs(options, "config", "view", "--minify", "-o", "jsonpath={.contexts[0].context.cluster}")...)
	if err != nil {
		return fmt.Errorf("read the cluster of the selected context: %w", err)
	}
	if got := strings.TrimSpace(string(out)); got != want {
		return fmt.Errorf("selected context is bound to cluster %q, not to --kube-cluster %q", got, want)
	}
	return nil
}

func runKubectlOutput(ctx context.Context, options domain.KubernetesOptions, args ...string) ([]byte, error) {
	return runOutput(ctx, "kubectl", scopedKubectlArgs(options, args...)...)
}

func scopedKubernetesRunner(options domain.KubernetesOptions, runner kubernetesCommandRunner) kubernetesCommandRunner {
	return func(ctx context.Context, name string, args ...string) ([]byte, error) {
		if name == "kubectl" {
			args = scopedKubectlArgs(options, args...)
		}
		return runner(ctx, name, args...)
	}
}

func runOutput(ctx context.Context, name string, args ...string) ([]byte, error) {
	cmd := exec.CommandContext(ctx, name, args...)
	cmd.Dir = filepath.Clean(".")
	var stdout, stderr bytes.Buffer
	cmd.Stdout = &stdout
	cmd.Stderr = &stderr
	if err := cmd.Run(); err != nil {
		message := strings.TrimSpace(stderr.String())
		if message == "" {
			message = strings.TrimSpace(stdout.String())
		}
		return nil, fmt.Errorf("%s %s failed: %w: %s", name, strings.Join(args, " "), err, message)
	}
	return stdout.Bytes(), nil
}
