package dora

import (
	"math"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestAggregateCalculatesDORAMetrics(t *testing.T) {
	inputDir := t.TempDir()
	writeDORAReport(t, inputDir, "run-1/dora-report.json", `{
  "commit": "a1",
  "branch": "main",
  "build_started_at": "2026-05-31T10:00:00Z",
  "deployed_at": "2026-05-31T10:05:00Z",
  "deployment_status": "success",
  "deployment_strategy": "docker",
  "rollback": false,
  "recovery_time_seconds": 0
}`)
	writeDORAReport(t, inputDir, "run-2/dora-report.json", `{
  "commit": "b2",
  "branch": "main",
  "build_started_at": "2026-06-01T10:00:00Z",
  "deployed_at": "2026-06-01T10:10:00Z",
  "deployment_status": "failed",
  "deployment_strategy": "docker",
  "rollback": true,
  "recovery_time_seconds": 120
}`)

	report, err := Aggregate(inputDir)
	if err != nil {
		t.Fatalf("Aggregate failed: %v", err)
	}
	if report.EventsTotal != 2 {
		t.Fatalf("events mismatch: got %d, want 2", report.EventsTotal)
	}
	if report.DeploymentsTotal != 2 {
		t.Fatalf("deployments mismatch: got %d, want 2", report.DeploymentsTotal)
	}
	if report.SuccessfulDeployments != 1 || report.FailedDeployments != 1 {
		t.Fatalf("deployment status mismatch: success=%d failed=%d", report.SuccessfulDeployments, report.FailedDeployments)
	}
	if report.Rollbacks != 1 {
		t.Fatalf("rollbacks mismatch: got %d, want 1", report.Rollbacks)
	}
	if report.AverageLeadTimeSeconds != 450 {
		t.Fatalf("average lead time mismatch: got %.2f, want 450", report.AverageLeadTimeSeconds)
	}
	if report.ChangeFailureRate != 0.5 {
		t.Fatalf("change failure rate mismatch: got %.2f, want 0.5", report.ChangeFailureRate)
	}
	if report.MTTRSeconds != 120 {
		t.Fatalf("MTTR mismatch: got %.2f, want 120", report.MTTRSeconds)
	}
	if !report.Approximation {
		t.Fatalf("expected DORA report to be marked as approximation")
	}
	if report.LeadTimeSource != "build_started_at" {
		t.Fatalf("lead time source mismatch: got %q", report.LeadTimeSource)
	}
	expectedFrequencyWindowDays := 1 + (5.0 / 60.0 / 24.0)
	if math.Abs(report.FrequencyWindowDays-expectedFrequencyWindowDays) > 0.001 {
		t.Fatalf("frequency window mismatch: got %.4f, want %.4f", report.FrequencyWindowDays, expectedFrequencyWindowDays)
	}
	if len(report.Notes) == 0 {
		t.Fatalf("expected approximation notes")
	}
}

func TestAggregateRejectsInvalidInput(t *testing.T) {
	if _, err := Aggregate(""); err == nil {
		t.Fatalf("expected empty input error")
	}
}

func TestPrometheusTextIncludesDORAMetrics(t *testing.T) {
	report, err := Aggregate(mustAggregateFixture(t))
	if err != nil {
		t.Fatalf("Aggregate failed: %v", err)
	}
	text := PrometheusText(report)

	for _, fragment := range []string{
		`pipeline_tool_dora_info{approximation="true",lead_time_source="build_started_at",frequency_window="first_to_last_deploy_timestamp_minimum_one_day"} 1`,
		"# HELP pipeline_tool_dora_events_total",
		"# TYPE pipeline_tool_dora_change_failure_rate gauge",
		"pipeline_tool_dora_events_total 2",
		"pipeline_tool_dora_successful_deployments_total 1",
		"pipeline_tool_dora_change_failure_rate 0.5",
		"pipeline_tool_dora_mttr_seconds 120",
	} {
		if !strings.Contains(text, fragment) {
			t.Fatalf("expected Prometheus text to include %q, content:\n%s", fragment, text)
		}
	}
}

func TestMetricsHandlerServesPrometheusMetrics(t *testing.T) {
	inputDir := mustAggregateFixture(t)
	request := httptest.NewRequest(http.MethodGet, "/metrics", nil)
	recorder := httptest.NewRecorder()

	MetricsHandler(inputDir).ServeHTTP(recorder, request)

	if recorder.Code != http.StatusOK {
		t.Fatalf("status mismatch: got %d, body=%s", recorder.Code, recorder.Body.String())
	}
	if contentType := recorder.Header().Get("Content-Type"); !strings.Contains(contentType, "text/plain") {
		t.Fatalf("content-type mismatch: got %q", contentType)
	}
	if !strings.Contains(recorder.Body.String(), "pipeline_tool_dora_change_failure_rate 0.5") {
		t.Fatalf("expected DORA metric, body:\n%s", recorder.Body.String())
	}
}

func TestMetricsHandlerReturnsNotFoundForOtherPaths(t *testing.T) {
	request := httptest.NewRequest(http.MethodGet, "/health", nil)
	recorder := httptest.NewRecorder()

	MetricsHandler(t.TempDir()).ServeHTTP(recorder, request)

	if recorder.Code != http.StatusNotFound {
		t.Fatalf("status mismatch: got %d", recorder.Code)
	}
}

func mustAggregateFixture(t *testing.T) string {
	t.Helper()

	inputDir := t.TempDir()
	writeDORAReport(t, inputDir, "run-1/dora-report.json", `{
  "commit": "a1",
  "branch": "main",
  "build_started_at": "2026-05-31T10:00:00Z",
  "deployed_at": "2026-05-31T10:05:00Z",
  "deployment_status": "success",
  "deployment_strategy": "docker",
  "rollback": false,
  "recovery_time_seconds": 0
}`)
	writeDORAReport(t, inputDir, "run-2/dora-report.json", `{
  "commit": "b2",
  "branch": "main",
  "build_started_at": "2026-06-01T10:00:00Z",
  "deployed_at": "2026-06-01T10:10:00Z",
  "deployment_status": "failed",
  "deployment_strategy": "docker",
  "rollback": true,
  "recovery_time_seconds": 120
}`)
	return inputDir
}

func writeDORAReport(t *testing.T, rootDir, relPath, content string) {
	t.Helper()

	path := filepath.Join(rootDir, relPath)
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatalf("mkdir failed: %v", err)
	}
	if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
		t.Fatalf("write failed: %v", err)
	}
}
