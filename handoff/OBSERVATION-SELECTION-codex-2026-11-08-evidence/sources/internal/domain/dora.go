package domain

type DORAEvent struct {
	Commit              string  `json:"commit"`
	Branch              string  `json:"branch"`
	BuildURL            string  `json:"build_url"`
	BuildNumber         string  `json:"build_number"`
	BuildStartedAt      string  `json:"build_started_at"`
	DeployedAt          string  `json:"deployed_at"`
	DeploymentStatus    string  `json:"deployment_status"`
	DeploymentStrategy  string  `json:"deployment_strategy"`
	Rollback            bool    `json:"rollback"`
	RecoveryTimeSeconds float64 `json:"recovery_time_seconds"`
}

type DORAMetricsReport struct {
	SourceDir                 string      `json:"source_dir"`
	Approximation             bool        `json:"approximation"`
	LeadTimeSource            string      `json:"lead_time_source"`
	FrequencyWindowDays       float64     `json:"frequency_window_days,omitempty"`
	Notes                     []string    `json:"notes,omitempty"`
	EventsTotal               int         `json:"events_total"`
	DeploymentsTotal          int         `json:"deployments_total"`
	SuccessfulDeployments     int         `json:"successful_deployments"`
	FailedDeployments         int         `json:"failed_deployments"`
	Rollbacks                 int         `json:"rollbacks"`
	DeploymentFrequencyPerDay float64     `json:"deployment_frequency_per_day"`
	AverageLeadTimeSeconds    float64     `json:"average_lead_time_seconds,omitempty"`
	ChangeFailureRate         float64     `json:"change_failure_rate"`
	MTTRSeconds               float64     `json:"mttr_seconds,omitempty"`
	Events                    []DORAEvent `json:"events,omitempty"`
}
