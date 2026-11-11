package integration

import (
	"context"
	"strings"

	"pipeline-tool/internal/domain"
)

func collectKubernetesMetrics(ctx context.Context, options domain.KubernetesOptions) (domain.MetricsReport, error) {
	nodesRaw, err := runKubectlOutput(ctx, options, "top", "nodes", "--no-headers")
	if err != nil {
		return domain.MetricsReport{}, err
	}

	namespace := kubernetesNamespace(options)
	podArgs := []string{"top", "pods", "-n", namespace}
	if selectorArgs := kubernetesSelectorArgs(options); len(selectorArgs) > 0 {
		podArgs = append(podArgs, selectorArgs...)
	}
	podArgs = append(podArgs, "--no-headers")

	podsRaw, err := runKubectlOutput(ctx, options, podArgs...)
	if err != nil {
		return domain.MetricsReport{}, err
	}

	return domain.MetricsReport{
		Nodes: parseNodeMetrics(nodesRaw),
		Pods:  parsePodMetrics(podsRaw, namespace),
	}, nil
}

func parseNodeMetrics(raw []byte) []domain.NodeMetric {
	var metrics []domain.NodeMetric
	for _, line := range strings.Split(string(raw), "\n") {
		fields := strings.Fields(line)
		if len(fields) < 3 {
			continue
		}

		metric := domain.NodeMetric{
			Name:   fields[0],
			CPU:    fields[1],
			Memory: fields[2],
		}
		if len(fields) >= 5 {
			metric.CPUPercent = fields[2]
			metric.Memory = fields[3]
			metric.MemoryPercent = fields[4]
		}
		metrics = append(metrics, metric)
	}
	return metrics
}

func parsePodMetrics(raw []byte, namespace string) []domain.PodMetric {
	var metrics []domain.PodMetric
	for _, line := range strings.Split(string(raw), "\n") {
		fields := strings.Fields(line)
		if len(fields) < 3 {
			continue
		}
		metrics = append(metrics, domain.PodMetric{
			Namespace: namespace,
			Name:      fields[0],
			CPU:       fields[1],
			Memory:    fields[2],
		})
	}
	return metrics
}
