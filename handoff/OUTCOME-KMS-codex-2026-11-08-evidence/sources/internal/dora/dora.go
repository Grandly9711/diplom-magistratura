package dora

import (
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"

	"pipeline-tool/internal/domain"
)

const doraReportFilename = "dora-report.json"

const (
	doraLeadTimeSource     = "build_started_at"
	doraFrequencyWindowMin = 1.0
)

func Aggregate(inputDir string) (domain.DORAMetricsReport, error) {
	if strings.TrimSpace(inputDir) == "" {
		return domain.DORAMetricsReport{}, fmt.Errorf("input directory is required")
	}
	info, err := os.Stat(inputDir)
	if err != nil {
		return domain.DORAMetricsReport{}, fmt.Errorf("input directory is not accessible: %w", err)
	}
	if !info.IsDir() {
		return domain.DORAMetricsReport{}, fmt.Errorf("input path must be a directory: %s", inputDir)
	}

	var events []domain.DORAEvent
	err = filepath.WalkDir(inputDir, func(path string, entry os.DirEntry, walkErr error) error {
		if walkErr != nil {
			return walkErr
		}
		if entry.IsDir() || entry.Name() != doraReportFilename {
			return nil
		}
		event, err := readDORAEvent(path)
		if err != nil {
			return err
		}
		events = append(events, event)
		return nil
	})
	if err != nil {
		return domain.DORAMetricsReport{}, err
	}

	report := domain.DORAMetricsReport{
		SourceDir:      inputDir,
		Approximation:  true,
		LeadTimeSource: doraLeadTimeSource,
		Notes:          doraApproximationNotes(),
		EventsTotal:    len(events),
		Events:         events,
	}
	addDORAMetrics(&report)
	return report, nil
}

func readDORAEvent(path string) (domain.DORAEvent, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return domain.DORAEvent{}, fmt.Errorf("read DORA report %s: %w", path, err)
	}
	var event domain.DORAEvent
	if err := json.Unmarshal(data, &event); err != nil {
		return domain.DORAEvent{}, fmt.Errorf("parse DORA report %s: %w", path, err)
	}
	return event, nil
}

func addDORAMetrics(report *domain.DORAMetricsReport) {
	var deployedTimes []time.Time
	var leadTimes []float64
	var recoveryTimes []float64

	for _, event := range report.Events {
		status := strings.ToLower(strings.TrimSpace(event.DeploymentStatus))
		if status == "" || status == "skipped" {
			continue
		}

		report.DeploymentsTotal++
		if status == "success" {
			report.SuccessfulDeployments++
		}
		if status == "failed" || event.Rollback {
			report.FailedDeployments++
		}
		if event.Rollback {
			report.Rollbacks++
		}
		if event.RecoveryTimeSeconds > 0 {
			recoveryTimes = append(recoveryTimes, event.RecoveryTimeSeconds)
		}

		deployedAt, deployedOK := parseDORATime(event.DeployedAt)
		startedAt, startedOK := parseDORATime(event.BuildStartedAt)
		if deployedOK {
			deployedTimes = append(deployedTimes, deployedAt)
		}
		if deployedOK && startedOK && deployedAt.After(startedAt) {
			leadTimes = append(leadTimes, deployedAt.Sub(startedAt).Seconds())
		}
	}

	report.DeploymentFrequencyPerDay, report.FrequencyWindowDays = deploymentFrequency(report.SuccessfulDeployments, deployedTimes)
	report.AverageLeadTimeSeconds = average(leadTimes)
	report.MTTRSeconds = average(recoveryTimes)
	if report.DeploymentsTotal > 0 {
		report.ChangeFailureRate = float64(report.FailedDeployments) / float64(report.DeploymentsTotal)
	}
}

func deploymentFrequency(successful int, deployedTimes []time.Time) (float64, float64) {
	if successful == 0 {
		return 0, 0
	}
	if len(deployedTimes) < 2 {
		return float64(successful), doraFrequencyWindowMin
	}

	minTime := deployedTimes[0]
	maxTime := deployedTimes[0]
	for _, timestamp := range deployedTimes[1:] {
		if timestamp.Before(minTime) {
			minTime = timestamp
		}
		if timestamp.After(maxTime) {
			maxTime = timestamp
		}
	}

	days := maxTime.Sub(minTime).Hours() / 24
	if days < doraFrequencyWindowMin {
		days = doraFrequencyWindowMin
	}
	return float64(successful) / days, days
}

func average(values []float64) float64 {
	if len(values) == 0 {
		return 0
	}
	var total float64
	for _, value := range values {
		total += value
	}
	return total / float64(len(values))
}

func parseDORATime(value string) (time.Time, bool) {
	value = strings.TrimSpace(value)
	if value == "" {
		return time.Time{}, false
	}
	for _, layout := range []string{time.RFC3339, "2006-01-02_15-04-05", "2006-01-02T15:04:05Z"} {
		parsed, err := time.Parse(layout, value)
		if err == nil {
			return parsed, true
		}
	}
	return time.Time{}, false
}

func PrometheusText(report domain.DORAMetricsReport) string {
	metrics := []struct {
		name  string
		help  string
		typ   string
		value float64
	}{
		{"pipeline_tool_dora_events_total", "Total DORA events found in archived reports.", "counter", float64(report.EventsTotal)},
		{"pipeline_tool_dora_deployments_total", "Total deployment events found in archived DORA reports.", "counter", float64(report.DeploymentsTotal)},
		{"pipeline_tool_dora_successful_deployments_total", "Total successful deployment events.", "counter", float64(report.SuccessfulDeployments)},
		{"pipeline_tool_dora_failed_deployments_total", "Total failed deployment or rollback events.", "counter", float64(report.FailedDeployments)},
		{"pipeline_tool_dora_rollbacks_total", "Total rollback events.", "counter", float64(report.Rollbacks)},
		{"pipeline_tool_dora_deployment_frequency_per_day", "Successful deployment frequency per day.", "gauge", report.DeploymentFrequencyPerDay},
		{"pipeline_tool_dora_average_lead_time_seconds", "Average lead time from build start to deploy.", "gauge", report.AverageLeadTimeSeconds},
		{"pipeline_tool_dora_change_failure_rate", "Failed deployments divided by total deployments.", "gauge", report.ChangeFailureRate},
		{"pipeline_tool_dora_mttr_seconds", "Mean time to recovery in seconds.", "gauge", report.MTTRSeconds},
	}

	var builder strings.Builder
	writePrometheusInfo(&builder, report)
	for _, metric := range metrics {
		builder.WriteString("# HELP ")
		builder.WriteString(metric.name)
		builder.WriteByte(' ')
		builder.WriteString(metric.help)
		builder.WriteByte('\n')
		builder.WriteString("# TYPE ")
		builder.WriteString(metric.name)
		builder.WriteByte(' ')
		builder.WriteString(metric.typ)
		builder.WriteByte('\n')
		builder.WriteString(metric.name)
		builder.WriteByte(' ')
		builder.WriteString(strconv.FormatFloat(metric.value, 'f', -1, 64))
		builder.WriteByte('\n')
	}
	return builder.String()
}

func writePrometheusInfo(builder *strings.Builder, report domain.DORAMetricsReport) {
	approximation := "false"
	if report.Approximation {
		approximation = "true"
	}

	builder.WriteString("# HELP pipeline_tool_dora_info DORA aggregation metadata. Labels describe approximation semantics.\n")
	builder.WriteString("# TYPE pipeline_tool_dora_info gauge\n")
	builder.WriteString(`pipeline_tool_dora_info{approximation="`)
	builder.WriteString(escapePrometheusLabelValue(approximation))
	builder.WriteString(`",lead_time_source="`)
	builder.WriteString(escapePrometheusLabelValue(report.LeadTimeSource))
	builder.WriteString(`",frequency_window="first_to_last_deploy_timestamp_minimum_one_day"} 1`)
	builder.WriteByte('\n')
}

func escapePrometheusLabelValue(value string) string {
	value = strings.ReplaceAll(value, `\`, `\\`)
	value = strings.ReplaceAll(value, "\n", `\n`)
	return strings.ReplaceAll(value, `"`, `\"`)
}

func doraApproximationNotes() []string {
	return []string{
		"Metrics are calculated from archived Jenkins dora-report.json artifacts and are intended as starter approximations.",
		"average_lead_time_seconds uses build_started_at as the start point because commit timestamps are not recorded yet.",
		"deployment_frequency_per_day uses successful deployment count over the first-to-last deploy timestamp window with a minimum one-day window.",
		"change_failure_rate treats failed deployments and rollback events as failed changes.",
		"mttr_seconds uses recovery_time_seconds when the pipeline event provides it.",
	}
}

func MetricsHandler(inputDir string) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/metrics" {
			http.NotFound(w, r)
			return
		}
		report, err := Aggregate(inputDir)
		if err != nil {
			http.Error(w, err.Error(), http.StatusInternalServerError)
			return
		}
		w.Header().Set("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
		_, _ = w.Write([]byte(PrometheusText(report)))
	})
}

func Serve(inputDir, listenAddr string) error {
	if strings.TrimSpace(listenAddr) == "" {
		listenAddr = ":9091"
	}
	server := &http.Server{
		Addr:              listenAddr,
		Handler:           MetricsHandler(inputDir),
		ReadHeaderTimeout: 5 * time.Second,
	}
	return server.ListenAndServe()
}
