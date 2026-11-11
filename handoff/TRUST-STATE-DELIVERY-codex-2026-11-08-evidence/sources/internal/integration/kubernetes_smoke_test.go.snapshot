package integration

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

func TestCollectHTTPSmokeCheckPassesOnSuccessfulStatus(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusNoContent)
	}))
	defer server.Close()

	check := collectHTTPSmokeCheck(context.Background(), "HTTP smoke check", server.URL, server.Client())

	if check.Status != CheckPassed {
		t.Fatalf("expected passed smoke check, got %#v", check)
	}
	if check.StatusCode != http.StatusNoContent {
		t.Fatalf("status code mismatch: got %d", check.StatusCode)
	}
	if check.DurationMillis <= 0 {
		t.Fatalf("expected duration to be captured, got %.2f", check.DurationMillis)
	}
}

func TestCollectHTTPSmokeCheckFailsOnServerError(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusServiceUnavailable)
	}))
	defer server.Close()

	check := collectHTTPSmokeCheck(context.Background(), "HTTP smoke check", server.URL, server.Client())

	if check.Status != CheckFailed {
		t.Fatalf("expected failed smoke check, got %#v", check)
	}
	if !strings.Contains(check.Error, "503") {
		t.Fatalf("expected status error, got %q", check.Error)
	}
}

func TestAddHTTPSmokeCheckAddsIntegrationCheck(t *testing.T) {
	report := domain.IntegrationReport{}
	check := domain.HTTPSmokeCheck{
		Name:       "HTTP smoke check",
		URL:        "http://127.0.0.1/health",
		Status:     CheckPassed,
		StatusCode: http.StatusOK,
	}

	addHTTPSmokeCheck(&report, check)

	if report.Kubernetes == nil || len(report.Kubernetes.Smoke) != 1 {
		t.Fatalf("expected smoke result in Kubernetes report: %#v", report.Kubernetes)
	}
	if !hasPassed(report.Checks, "HTTP smoke check") {
		t.Fatalf("expected passed integration check, got %#v", report.Checks)
	}
}
