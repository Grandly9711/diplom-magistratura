package domain

const (
	KubernetesRuntimeMinikube = "minikube"
	KubernetesRuntimeK3s      = "k3s"
	KubernetesRuntimeExternal = "external"

	KubernetesImageInjectionNone      = "none"
	KubernetesImageInjectionWorkloads = "workloads"
)

type KubernetesOptions struct {
	Namespace        string `json:"namespace"`
	Runtime          string `json:"runtime,omitempty"`
	Cluster          string `json:"cluster,omitempty"`
	Context          string `json:"context,omitempty"`
	Workload         string `json:"workload,omitempty"`
	Container        string `json:"container,omitempty"`
	Selector         string `json:"selector,omitempty"`
	SmokeURL         string `json:"smoke_url,omitempty"`
	Watch            bool   `json:"watch"`
	WatchInterval    string `json:"watch_interval"`
	WatchDuration    string `json:"watch_duration"`
	Metrics          bool   `json:"metrics"`
	Events           bool   `json:"events"`
	Logs             bool   `json:"logs"`
	ScaleFailureTest bool   `json:"scale_failure_test"`
	// Kubeconfig is the private snapshot the integration package takes for one
	// live operation; it is never a CLI flag and is not reported.
	Kubeconfig string `json:"-"`
}

type KubernetesReport struct {
	Namespace  string               `json:"namespace"`
	Runtime    string               `json:"runtime,omitempty"`
	Cluster    string               `json:"cluster,omitempty"`
	Context    string               `json:"context,omitempty"`
	Workload   string               `json:"workload,omitempty"`
	Container  string               `json:"container,omitempty"`
	Selector   string               `json:"selector,omitempty"`
	Snapshots  []KubernetesSnapshot `json:"snapshots,omitempty"`
	Events     []KubernetesEvent    `json:"events,omitempty"`
	Logs       []PodLog             `json:"logs,omitempty"`
	Smoke      []HTTPSmokeCheck     `json:"smoke,omitempty"`
	Resilience *ResilienceReport    `json:"resilience,omitempty"`
}

type KubernetesSnapshot struct {
	Timestamp            string   `json:"timestamp"`
	ReadyNodes           int      `json:"ready_nodes"`
	TotalNodes           int      `json:"total_nodes"`
	ReadyPods            int      `json:"ready_pods"`
	TotalPods            int      `json:"total_pods"`
	AvailableDeployments int      `json:"available_deployments"`
	TotalDeployments     int      `json:"total_deployments"`
	ReadyServices        int      `json:"ready_services"`
	TotalServices        int      `json:"total_services"`
	RestartCount         int      `json:"restart_count"`
	Degraded             []string `json:"degraded,omitempty"`
}

type MetricsReport struct {
	Nodes []NodeMetric `json:"nodes,omitempty"`
	Pods  []PodMetric  `json:"pods,omitempty"`
}

type NodeMetric struct {
	Name          string `json:"name"`
	CPU           string `json:"cpu"`
	CPUPercent    string `json:"cpu_percent,omitempty"`
	Memory        string `json:"memory"`
	MemoryPercent string `json:"memory_percent,omitempty"`
}

type PodMetric struct {
	Namespace string `json:"namespace"`
	Name      string `json:"name"`
	CPU       string `json:"cpu"`
	Memory    string `json:"memory"`
}

type KubernetesEvent struct {
	Type          string `json:"type"`
	Reason        string `json:"reason"`
	Message       string `json:"message"`
	Count         int    `json:"count"`
	ObjectKind    string `json:"object_kind"`
	ObjectName    string `json:"object_name"`
	LastTimestamp string `json:"last_timestamp"`
}

type PodLog struct {
	Namespace string `json:"namespace"`
	Pod       string `json:"pod"`
	Content   string `json:"content,omitempty"`
	Error     string `json:"error,omitempty"`
}

type HTTPSmokeCheck struct {
	Name           string  `json:"name"`
	URL            string  `json:"url"`
	Status         string  `json:"status"`
	StatusCode     int     `json:"status_code,omitempty"`
	DurationMillis float64 `json:"duration_ms,omitempty"`
	Error          string  `json:"error,omitempty"`
}

type ResilienceReport struct {
	Enabled bool             `json:"enabled"`
	Tests   []ResilienceTest `json:"tests,omitempty"`
}

type ResilienceTest struct {
	Name            string  `json:"name"`
	Target          string  `json:"target,omitempty"`
	Status          string  `json:"status"`
	Message         string  `json:"message"`
	RecoverySeconds float64 `json:"recovery_seconds,omitempty"`
	// Evidence lists what was actually observed after the fault. EvidenceLimits
	// lists what could not be observed, so a report never implies a confirmation
	// that was not collected.
	Evidence       []string `json:"evidence,omitempty"`
	EvidenceLimits []string `json:"evidence_limits,omitempty"`
}

type ObservabilityInfo struct {
	Prometheus bool     `json:"prometheus"`
	Grafana    bool     `json:"grafana"`
	Jenkins    bool     `json:"jenkins"`
	DORA       bool     `json:"dora"`
	Dashboards []string `json:"dashboards,omitempty"`
}
