package integration

import (
	"context"
	"fmt"
	"net/http"
	"strings"
	"time"

	"pipeline-tool/internal/domain"
)

type httpDoer interface {
	Do(*http.Request) (*http.Response, error)
}

func collectHTTPSmokeCheck(ctx context.Context, name, rawURL string, client httpDoer) domain.HTTPSmokeCheck {
	check := domain.HTTPSmokeCheck{
		Name: name,
		URL:  strings.TrimSpace(rawURL),
	}
	if check.URL == "" {
		check.Status = CheckWarning
		check.Error = "smoke URL is empty"
		return check
	}
	if client == nil {
		client = &http.Client{Timeout: 15 * time.Second}
	}

	started := time.Now()
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, check.URL, nil)
	if err != nil {
		check.Status = CheckFailed
		check.Error = err.Error()
		return check
	}
	response, err := client.Do(request)
	check.DurationMillis = float64(time.Since(started).Microseconds()) / 1000
	if err != nil {
		check.Status = CheckFailed
		check.Error = err.Error()
		return check
	}
	defer response.Body.Close()

	check.StatusCode = response.StatusCode
	if response.StatusCode >= 200 && response.StatusCode < 400 {
		check.Status = CheckPassed
		return check
	}
	check.Status = CheckFailed
	check.Error = fmt.Sprintf("unexpected HTTP status: %d", response.StatusCode)
	return check
}

func addHTTPSmokeCheck(report *domain.IntegrationReport, check domain.HTTPSmokeCheck) {
	if report.Kubernetes == nil {
		report.Kubernetes = &domain.KubernetesReport{}
	}
	report.Kubernetes.Smoke = append(report.Kubernetes.Smoke, check)

	message := check.URL
	if check.StatusCode > 0 {
		message = fmt.Sprintf("%s returned HTTP %d", check.URL, check.StatusCode)
	}
	if check.Error != "" {
		message = fmt.Sprintf("%s: %s", message, check.Error)
	}
	switch check.Status {
	case CheckPassed:
		addCheck(report, check.Name, true, message)
	case CheckWarning:
		addWarning(report, check.Name, message)
	default:
		addCheck(report, check.Name, false, message)
	}
}
