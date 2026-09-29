package generator

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"

	"pipeline-tool/internal/domain"
)

type grafanaDashboard struct {
	Title         string         `json:"title"`
	SchemaVersion int            `json:"schemaVersion"`
	Version       int            `json:"version"`
	Refresh       string         `json:"refresh"`
	Tags          []string       `json:"tags"`
	Panels        []grafanaPanel `json:"panels"`
}

type grafanaPanel struct {
	Type    string          `json:"type"`
	Title   string          `json:"title"`
	GridPos grafanaGridPos  `json:"gridPos"`
	Targets []grafanaTarget `json:"targets"`
}

type grafanaGridPos struct {
	X int `json:"x"`
	Y int `json:"y"`
	W int `json:"w"`
	H int `json:"h"`
}

type grafanaTarget struct {
	Expr string `json:"expr"`
}

func generateObservabilityAssets(outputDir string, config domain.Config) ([]string, error) {
	if !shouldGenerateObservability(config.Observability) {
		return nil, nil
	}

	var generated []string
	write := func(relPath, content string) error {
		path := filepath.Join(outputDir, relPath)
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			return fmt.Errorf("create observability asset directory: %w", err)
		}
		if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
			return fmt.Errorf("write observability asset %s: %w", relPath, err)
		}
		generated = append(generated, path)
		return nil
	}

	if config.Observability.Prometheus || config.Observability.Enabled {
		if err := write("observability/prometheus/prometheus.yml", prometheusConfig()); err != nil {
			return nil, err
		}
		if err := write("observability/prometheus/alert-rules.yml", prometheusAlertRules()); err != nil {
			return nil, err
		}
		if config.Observability.DORA || config.Observability.Enabled {
			if err := write("observability/prometheus/dora-exporter-scrape.yml", doraExporterScrapeConfig()); err != nil {
				return nil, err
			}
		}
	}

	if config.Observability.Grafana || config.Observability.Dashboards || config.Observability.Enabled {
		dashboard, err := kubernetesOverviewDashboard()
		if err != nil {
			return nil, err
		}
		if err := write("observability/grafana/dashboards/kubernetes-overview.json", dashboard); err != nil {
			return nil, err
		}
		dashboard, err = pipelineObservabilityDashboard()
		if err != nil {
			return nil, err
		}
		if err := write("observability/grafana/dashboards/pipeline-observability.json", dashboard); err != nil {
			return nil, err
		}
	}

	if config.Observability.Jenkins || config.Observability.Enabled {
		if err := write("observability/jenkins/pipeline-metrics.md", jenkinsMetricsNotes()); err != nil {
			return nil, err
		}
	}
	if config.Observability.DORA || config.Observability.Enabled {
		if err := write("observability/jenkins/dora-metrics.md", doraMetricsNotes()); err != nil {
			return nil, err
		}
	}

	return generated, nil
}

func shouldGenerateObservability(options domain.ObservabilityOptions) bool {
	return options.Enabled ||
		options.Dashboards ||
		options.Prometheus ||
		options.Grafana ||
		options.Jenkins ||
		options.Benchmarks ||
		options.DORA ||
		options.FailureTests
}

func prometheusConfig() string {
	return `global:
  scrape_interval: 15s
  evaluation_interval: 15s

rule_files:
  - alert-rules.yml

scrape_configs:
  - job_name: kubernetes-nodes
    kubernetes_sd_configs:
      - role: node
  - job_name: kubernetes-pods
    kubernetes_sd_configs:
      - role: pod
  - job_name: jenkins
    metrics_path: /prometheus
    static_configs:
      - targets:
          - jenkins.jenkins.svc.cluster.local:8080
`
}

func prometheusAlertRules() string {
	return `groups:
  - name: pipeline-tool-kubernetes
    rules:
      - alert: KubernetesPodNotReady
        expr: kube_pod_status_ready{condition="true"} == 0
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: Kubernetes pod is not ready
      - alert: KubernetesDeploymentUnavailable
        expr: kube_deployment_status_replicas_available < kube_deployment_spec_replicas
        for: 5m
        labels:
          severity: critical
        annotations:
          summary: Kubernetes deployment has unavailable replicas
      - alert: JenkinsPipelineFailures
        expr: increase(jenkins_runs_failure_total[15m]) > 0
        for: 1m
        labels:
          severity: warning
        annotations:
          summary: Jenkins pipeline failures detected
`
}

func doraExporterScrapeConfig() string {
	return `# Add this job to prometheus.yml when running:
#   pipeline-tool serve-dora --input <reports-dir> --listen :9091
scrape_configs:
  - job_name: pipeline-tool-dora-exporter
    metrics_path: /metrics
    static_configs:
      - targets:
          - pipeline-tool-dora-exporter:9091
`
}

func kubernetesOverviewDashboard() (string, error) {
	return marshalGrafanaDashboard(grafanaDashboard{
		Title:         "Pipeline Tool Kubernetes Overview",
		SchemaVersion: 39,
		Version:       1,
		Refresh:       "10s",
		Tags:          []string{"pipeline-tool", "kubernetes"},
		Panels: []grafanaPanel{
			grafanaStatPanel("Ready Pods", grafanaGridPos{X: 0, Y: 0, W: 6, H: 4}, `sum(kube_pod_status_ready{condition="true"})`),
			grafanaStatPanel("Unavailable Deployments", grafanaGridPos{X: 6, Y: 0, W: 6, H: 4}, "sum(kube_deployment_spec_replicas - kube_deployment_status_replicas_available)"),
			grafanaTimeseriesPanel("Pod Restarts", grafanaGridPos{X: 0, Y: 4, W: 12, H: 8}, "sum(rate(kube_pod_container_status_restarts_total[5m])) by (pod)"),
		},
	})
}

func pipelineObservabilityDashboard() (string, error) {
	return marshalGrafanaDashboard(grafanaDashboard{
		Title:         "Pipeline Tool CI/CD Observability",
		SchemaVersion: 39,
		Version:       1,
		Refresh:       "30s",
		Tags:          []string{"pipeline-tool", "jenkins", "dora"},
		Panels: []grafanaPanel{
			grafanaStatPanel("Pipeline Failures", grafanaGridPos{X: 0, Y: 0, W: 6, H: 4}, "increase(jenkins_runs_failure_total[1h])"),
			grafanaTimeseriesPanel("Pipeline Duration", grafanaGridPos{X: 6, Y: 0, W: 12, H: 8}, "jenkins_runs_duration_milliseconds_summary_sum"),
			grafanaStatPanel("Deployment Frequency", grafanaGridPos{X: 0, Y: 8, W: 6, H: 4}, "pipeline_tool_dora_deployment_frequency_per_day"),
			grafanaStatPanel("Lead Time for Changes", grafanaGridPos{X: 6, Y: 8, W: 6, H: 4}, "pipeline_tool_dora_average_lead_time_seconds"),
			grafanaStatPanel("Change Failure Rate", grafanaGridPos{X: 12, Y: 8, W: 6, H: 4}, "pipeline_tool_dora_change_failure_rate"),
			grafanaStatPanel("MTTR", grafanaGridPos{X: 0, Y: 12, W: 6, H: 4}, "pipeline_tool_dora_mttr_seconds"),
		},
	})
}

func grafanaStatPanel(title string, gridPos grafanaGridPos, expr string) grafanaPanel {
	return grafanaPanel{
		Type:    "stat",
		Title:   title,
		GridPos: gridPos,
		Targets: []grafanaTarget{{Expr: expr}},
	}
}

func grafanaTimeseriesPanel(title string, gridPos grafanaGridPos, expr string) grafanaPanel {
	return grafanaPanel{
		Type:    "timeseries",
		Title:   title,
		GridPos: gridPos,
		Targets: []grafanaTarget{{Expr: expr}},
	}
}

func marshalGrafanaDashboard(dashboard grafanaDashboard) (string, error) {
	data, err := json.MarshalIndent(dashboard, "", "  ")
	if err != nil {
		return "", fmt.Errorf("marshal grafana dashboard %q: %w", dashboard.Title, err)
	}
	return string(data) + "\n", nil
}

func jenkinsMetricsNotes() string {
	return `# Jenkins Metrics Integration

Recommended Jenkins plugins:

- Prometheus metrics plugin
- Pipeline: Stage View
- JUnit
- Warnings NG

Generated pipeline reports should be archived by Jenkins:

- integration-report.json
- pipeline-report.json
- benchmark-results.json
- dora-report.json

Prometheus scrape target:

- jenkins.jenkins.svc.cluster.local:8080/prometheus
`
}

func doraMetricsNotes() string {
	return `# DORA Metrics Report

Generated Jenkins pipelines can archive ` + "`dora-report.json`" + ` when DORA reporting is enabled.

The first implementation records one pipeline event per run:

- commit
- branch
- build URL and build number
- build/deploy timestamps
- deployment status
- deployment strategy
- rollback flag
- recovery time placeholder

Historical aggregation can later calculate deployment frequency, lead time for changes, change failure rate, and MTTR from archived reports.

Current DORA aggregation is intentionally marked as an approximation:

- lead time starts at ` + "`build_started_at`" + ` because commit timestamps are not recorded yet;
- deployment frequency uses successful deployments over a first-to-last deploy timestamp window with a minimum one-day window;
- failed deployments and rollback events are treated as failed changes.
`
}
