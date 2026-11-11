package integration

import (
	"testing"

	"pipeline-tool/internal/domain"
)

func TestParseNodeMetricsWithPercentages(t *testing.T) {
	raw := []byte("minikube   245m   12%   1240Mi   32%\nworker     100m   5%    512Mi    10%\n")

	metrics := parseNodeMetrics(raw)
	if len(metrics) != 2 {
		t.Fatalf("metric count mismatch: got %d, want 2", len(metrics))
	}
	if metrics[0].Name != "minikube" || metrics[0].CPU != "245m" || metrics[0].CPUPercent != "12%" || metrics[0].Memory != "1240Mi" || metrics[0].MemoryPercent != "32%" {
		t.Fatalf("unexpected first metric: %#v", metrics[0])
	}
}

func TestParseNodeMetricsWithoutPercentages(t *testing.T) {
	raw := []byte("minikube   245m   1240Mi\n")

	metrics := parseNodeMetrics(raw)
	if len(metrics) != 1 {
		t.Fatalf("metric count mismatch: got %d, want 1", len(metrics))
	}
	if metrics[0].Name != "minikube" || metrics[0].CPU != "245m" || metrics[0].Memory != "1240Mi" {
		t.Fatalf("unexpected metric: %#v", metrics[0])
	}
	if metrics[0].CPUPercent != "" || metrics[0].MemoryPercent != "" {
		t.Fatalf("did not expect percentages: %#v", metrics[0])
	}
}

func TestParsePodMetrics(t *testing.T) {
	raw := []byte("api-123      10m   128Mi\nworker-456   25m   256Mi\n")

	metrics := parsePodMetrics(raw, "demo")
	if len(metrics) != 2 {
		t.Fatalf("metric count mismatch: got %d, want 2", len(metrics))
	}
	if metrics[0].Namespace != "demo" || metrics[0].Name != "api-123" || metrics[0].CPU != "10m" || metrics[0].Memory != "128Mi" {
		t.Fatalf("unexpected first metric: %#v", metrics[0])
	}
}

func TestAllChecksPassedAllowsWarnings(t *testing.T) {
	checks := []domainIntegrationCheckForTest{
		{Name: "ok", Status: CheckPassed},
		{Name: "warn", Status: CheckWarning},
	}

	if !allChecksPassed(toIntegrationChecks(checks)) {
		t.Fatalf("expected warnings to pass")
	}
}

type domainIntegrationCheckForTest struct {
	Name   string
	Status string
}

func toIntegrationChecks(checks []domainIntegrationCheckForTest) []domain.IntegrationCheck {
	result := make([]domain.IntegrationCheck, 0, len(checks))
	for _, check := range checks {
		result = append(result, domain.IntegrationCheck{Name: check.Name, Status: check.Status})
	}
	return result
}
