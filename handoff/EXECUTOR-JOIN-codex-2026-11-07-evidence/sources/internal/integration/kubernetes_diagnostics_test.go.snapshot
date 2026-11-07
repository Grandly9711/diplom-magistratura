package integration

import (
	"testing"

	"pipeline-tool/internal/domain"
)

func TestParseKubernetesEventsKeepsWarningsOnly(t *testing.T) {
	raw := []byte(`{
  "items": [
    {
      "type": "Normal",
      "reason": "Pulled",
      "message": "Container image pulled",
      "count": 1,
      "lastTimestamp": "2026-06-01T10:00:00Z",
      "involvedObject": {"kind": "Pod", "name": "api-123"}
    },
    {
      "type": "Warning",
      "reason": "BackOff",
      "message": "Back-off restarting failed container",
      "count": 3,
      "lastTimestamp": "2026-06-01T10:01:00Z",
      "involvedObject": {"kind": "Pod", "name": "api-123"}
    }
  ]
}`)

	events := parseKubernetesEvents(raw)
	if len(events) != 1 {
		t.Fatalf("event count mismatch: got %d, want 1", len(events))
	}
	if events[0].Reason != "BackOff" || events[0].ObjectKind != "Pod" || events[0].ObjectName != "api-123" || events[0].Count != 3 {
		t.Fatalf("unexpected event: %#v", events[0])
	}
}

func TestDegradedPodNamesDeduplicatesPods(t *testing.T) {
	snapshot := domain.KubernetesSnapshot{
		Degraded: []string{
			"pod/api-123 container/api waiting: CrashLoopBackOff",
			"pod/api-123 not Ready",
			"pod/worker-456 phase: Pending",
			"deployment/api available 0/1",
		},
	}

	names := degradedPodNames(snapshot)
	if len(names) != 2 {
		t.Fatalf("pod count mismatch: got %d, want 2 (%v)", len(names), names)
	}
	if names[0] != "api-123" || names[1] != "worker-456" {
		t.Fatalf("unexpected pod names: %v", names)
	}
}

func TestEventSummary(t *testing.T) {
	if got := eventSummary(nil); got != "No warning events found" {
		t.Fatalf("summary mismatch: got %q", got)
	}
	if got := eventSummary([]domain.KubernetesEvent{{Reason: "BackOff"}}); got != "Warning events: 1" {
		t.Fatalf("summary mismatch: got %q", got)
	}
}
