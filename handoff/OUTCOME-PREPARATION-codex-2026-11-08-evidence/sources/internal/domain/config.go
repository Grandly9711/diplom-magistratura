package domain

type Config struct {
	Platform   string
	OutputDir  string
	Deployment struct {
		Enabled           bool
		Strategy          string
		ImageName         string
		ImageInjection    string
		KubernetesRuntime string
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
	Observability ObservabilityOptions
}

type KubeBenchOptions struct {
	Enabled   bool   `json:"enabled"`
	Benchmark string `json:"benchmark,omitempty"`
	ConfigDir string `json:"config_dir,omitempty"`
}

type KubescapeOptions struct {
	Enabled    bool     `json:"enabled"`
	Frameworks []string `json:"frameworks,omitempty"`
	PolicyPath string   `json:"policy_path,omitempty"`
	Threshold  int      `json:"threshold,omitempty"`
}

type PipelineResult struct {
	Content        string   `json:"content"`
	Format         string   `json:"format"`
	Filename       string   `json:"filename"`
	OutputFile     string   `json:"output_file"`
	Platform       string   `json:"platform"`
	GeneratedFiles []string `json:"generated_files,omitempty"`
	RequiredTools  []string `json:"required_tools,omitempty"`
}

type ObservabilityOptions struct {
	Enabled      bool `json:"enabled"`
	Dashboards   bool `json:"dashboards"`
	Prometheus   bool `json:"prometheus"`
	Grafana      bool `json:"grafana"`
	Jenkins      bool `json:"jenkins"`
	Benchmarks   bool `json:"benchmarks"`
	DORA         bool `json:"dora"`
	FailureTests bool `json:"failure_tests"`
}
