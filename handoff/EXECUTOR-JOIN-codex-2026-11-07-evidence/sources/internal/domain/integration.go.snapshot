package domain

type IntegrationOptions struct {
	OutputDir           string
	ReportFile          string
	KeepOutput          bool
	CheckTools          bool
	RunKubernetesChecks bool
	Kubernetes          KubernetesOptions
	Observability       ObservabilityOptions
	Deployment          struct {
		Enabled           bool
		Strategy          string
		ImageName         string
		ImageInjection    string
		KubernetesCluster string
		KubernetesContext string
		Namespace         string
		Workload          string
		Container         string
	}
	Security struct {
		Enabled   bool
		KubeBench KubeBenchOptions
		Kubescape KubescapeOptions
	}
	Testing struct {
		Enabled bool
	}
}

type IntegrationReport struct {
	ProjectInfo   ProjectInfo        `json:"project_info"`
	Pipeline      PipelineResult     `json:"pipeline"`
	OutputDir     string             `json:"output_dir"`
	Checks        []IntegrationCheck `json:"checks"`
	Kubernetes    *KubernetesReport  `json:"kubernetes,omitempty"`
	Metrics       *MetricsReport     `json:"metrics,omitempty"`
	Observability *ObservabilityInfo `json:"observability,omitempty"`
	Passed        bool               `json:"passed"`
}

type IntegrationCheck struct {
	Name    string `json:"name"`
	Status  string `json:"status"`
	Message string `json:"message"`
}
