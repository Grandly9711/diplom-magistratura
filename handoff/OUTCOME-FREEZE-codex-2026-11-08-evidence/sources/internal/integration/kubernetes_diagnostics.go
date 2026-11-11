package integration

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"

	"pipeline-tool/internal/domain"
)

type eventList struct {
	Items []struct {
		Type           string `json:"type"`
		Reason         string `json:"reason"`
		Message        string `json:"message"`
		Count          int    `json:"count"`
		LastTimestamp  string `json:"lastTimestamp"`
		EventTime      string `json:"eventTime"`
		FirstTimestamp string `json:"firstTimestamp"`
		InvolvedObject struct {
			Kind string `json:"kind"`
			Name string `json:"name"`
		} `json:"involvedObject"`
	} `json:"items"`
}

func collectKubernetesEvents(ctx context.Context, options domain.KubernetesOptions) ([]domain.KubernetesEvent, error) {
	namespace := kubernetesNamespace(options)
	raw, err := runKubectlOutput(ctx, options, "get", "events", "-n", namespace, "--sort-by=.lastTimestamp", "-o", "json")
	if err != nil {
		return nil, err
	}
	return parseKubernetesEvents(raw), nil
}

func parseKubernetesEvents(raw []byte) []domain.KubernetesEvent {
	var events eventList
	if json.Unmarshal(raw, &events) != nil {
		return []domain.KubernetesEvent{{
			Type:    "Warning",
			Reason:  "ParseError",
			Message: "unable to parse kubectl events JSON",
		}}
	}

	var result []domain.KubernetesEvent
	for _, event := range events.Items {
		if event.Type != "Warning" {
			continue
		}
		result = append(result, domain.KubernetesEvent{
			Type:          event.Type,
			Reason:        event.Reason,
			Message:       event.Message,
			Count:         event.Count,
			ObjectKind:    event.InvolvedObject.Kind,
			ObjectName:    event.InvolvedObject.Name,
			LastTimestamp: eventTimestamp(event.LastTimestamp, event.EventTime, event.FirstTimestamp),
		})
	}
	return result
}

func eventTimestamp(values ...string) string {
	for _, value := range values {
		if strings.TrimSpace(value) != "" {
			return value
		}
	}
	return ""
}

func collectDegradedPodLogs(ctx context.Context, options domain.KubernetesOptions, snapshot domain.KubernetesSnapshot) []domain.PodLog {
	namespace := kubernetesNamespace(options)
	pods := degradedPodNames(snapshot)
	logs := make([]domain.PodLog, 0, len(pods))
	for _, pod := range pods {
		output, err := runKubectlOutput(ctx, options, "logs", "-n", namespace, pod, "--all-containers=true", "--tail=100")
		entry := domain.PodLog{
			Namespace: namespace,
			Pod:       pod,
		}
		if err != nil {
			entry.Error = err.Error()
		} else {
			entry.Content = strings.TrimSpace(string(output))
		}
		logs = append(logs, entry)
	}
	return logs
}

func degradedPodNames(snapshot domain.KubernetesSnapshot) []string {
	seen := map[string]bool{}
	var names []string
	for _, item := range snapshot.Degraded {
		name, ok := degradedPodName(item)
		if !ok || seen[name] {
			continue
		}
		seen[name] = true
		names = append(names, name)
	}
	return names
}

func degradedPodName(value string) (string, bool) {
	if !strings.HasPrefix(value, "pod/") {
		return "", false
	}
	rest := strings.TrimPrefix(value, "pod/")
	for _, sep := range []string{" ", " container/", " phase:", " not Ready"} {
		if idx := strings.Index(rest, sep); idx >= 0 {
			rest = rest[:idx]
		}
	}
	rest = strings.TrimSpace(rest)
	if rest == "" {
		return "", false
	}
	return rest, true
}

func eventSummary(events []domain.KubernetesEvent) string {
	if len(events) == 0 {
		return "No warning events found"
	}
	return fmt.Sprintf("Warning events: %d", len(events))
}
