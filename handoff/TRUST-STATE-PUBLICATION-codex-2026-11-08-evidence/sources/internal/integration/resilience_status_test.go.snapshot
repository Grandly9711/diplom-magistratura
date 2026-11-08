package integration

import (
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

func TestResilienceUnknownAndNotRunMakeIntegrationReportFail(t *testing.T) {
	for _, status := range []string{CheckUnknown, CheckNotRun} {
		t.Run(status, func(t *testing.T) {
			if allChecksPassed([]domain.IntegrationCheck{{Name: "direct", Status: status}}) {
				t.Fatalf("direct %s checks must not pass aggregation", status)
			}
			report := domain.IntegrationReport{Passed: true}
			addKubernetesResilienceChecks(&report, domain.ResilienceReport{Tests: []domain.ResilienceTest{{
				Name: "scenario", Status: status, Message: "evidence unavailable",
			}}})
			if len(report.Checks) != 1 || report.Checks[0].Status != CheckFailed {
				t.Fatalf("%s must map to a failed integration check: %#v", status, report.Checks)
			}
			if !strings.Contains(report.Checks[0].Message, "outcome="+status) {
				t.Fatalf("machine outcome must remain visible in message: %#v", report.Checks[0])
			}
			if allChecksPassed(report.Checks) {
				t.Fatalf("%s must not leave an integration report successful", status)
			}
		})
	}
}

func TestFailureTestsWithoutMetricsAreIncomplete(t *testing.T) {
	report := domain.IntegrationReport{}
	options := domain.IntegrationOptions{}
	options.Observability.FailureTests = true
	if addResilienceMeasurementCheck(&report, options, false) {
		t.Fatal("measurement must not be ready without metrics")
	}
	if len(report.Checks) != 1 || report.Checks[0].Status != CheckFailed {
		t.Fatalf("expected failed measurement preflight, got %#v", report.Checks)
	}
	if allChecksPassed(report.Checks) {
		t.Fatal("failure tests without metrics must not be a successful experiment")
	}

	report.Checks = nil
	options.Kubernetes.Metrics = true
	if addResilienceMeasurementCheck(&report, options, false) {
		t.Fatal("requested but unavailable metrics must block fault injection")
	}
	if len(report.Checks) != 1 || report.Checks[0].Status != CheckFailed || !strings.Contains(report.Checks[0].Message, "could not be collected") {
		t.Fatalf("expected an explicit unavailable-metrics failure, got %#v", report.Checks)
	}

	report.Checks = nil
	if !addResilienceMeasurementCheck(&report, options, true) {
		t.Fatal("measurement must be ready with collected metrics")
	}
	if len(report.Checks) != 1 || report.Checks[0].Status != CheckPassed || !allChecksPassed(report.Checks) {
		t.Fatalf("expected enabled metrics preflight to pass, got %#v", report.Checks)
	}
}

func TestFailureTestsWithoutMetricsStopBeforeLiveKubernetesWork(t *testing.T) {
	report := domain.IntegrationReport{Passed: true}
	options := domain.IntegrationOptions{}
	options.Observability.FailureTests = true
	options.Kubernetes.Namespace = "demo"

	addKubernetesChecks(&report, options)
	if report.Kubernetes == nil || report.Kubernetes.Resilience == nil {
		t.Fatalf("expected an explicit resilience preflight result, got %#v", report.Kubernetes)
	}
	if len(report.Kubernetes.Resilience.Tests) != 1 || report.Kubernetes.Resilience.Tests[0].Status != CheckNotRun {
		t.Fatalf("expected fault scenarios to remain not_run, got %#v", report.Kubernetes.Resilience.Tests)
	}
	if len(report.Checks) != 2 || allChecksPassed(report.Checks) {
		t.Fatalf("expected only failed measurement/not-run checks before any live work, got %#v", report.Checks)
	}
}

func TestFailureTestsImplyKubernetesChecks(t *testing.T) {
	options := domain.IntegrationOptions{}
	options.Observability.FailureTests = true
	got := normalizeIntegrationOptions(options)
	if !got.RunKubernetesChecks {
		t.Fatal("explicit failure tests must not silently skip Kubernetes checks")
	}
}

func TestResilienceMetricsRequireNodeAndTargetPodSamples(t *testing.T) {
	complete := domain.MetricsReport{
		Nodes: []domain.NodeMetric{{Name: "worker"}},
		Pods:  []domain.PodMetric{{Name: "api-1"}},
	}
	if !resilienceMetricsUsable(complete) {
		t.Fatal("expected node and pod samples to satisfy the measurement preflight")
	}
	for name, metrics := range map[string]domain.MetricsReport{
		"empty":         {},
		"missing nodes": {Pods: complete.Pods},
		"missing pods":  {Nodes: complete.Nodes},
	} {
		t.Run(name, func(t *testing.T) {
			if resilienceMetricsUsable(metrics) {
				t.Fatalf("incomplete metrics must not permit fault injection: %#v", metrics)
			}
		})
	}
}
