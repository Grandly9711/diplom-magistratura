package integration

import (
	"context"
	"testing"
	"time"

	"pipeline-tool/internal/domain"
)

func TestBuildKubernetesSnapshotHealthy(t *testing.T) {
	snapshot := buildKubernetesSnapshot(
		[]byte(healthyNodesJSON),
		[]byte(healthyPodsJSON),
		[]byte(healthyDeploymentsJSON),
		[]byte(healthyServicesJSON),
		[]byte(healthyEndpointsJSON),
		time.Date(2026, 6, 1, 10, 0, 0, 0, time.UTC),
	)

	if snapshot.ReadyNodes != 1 || snapshot.TotalNodes != 1 {
		t.Fatalf("nodes mismatch: got %d/%d", snapshot.ReadyNodes, snapshot.TotalNodes)
	}
	if snapshot.ReadyPods != 1 || snapshot.TotalPods != 1 {
		t.Fatalf("pods mismatch: got %d/%d", snapshot.ReadyPods, snapshot.TotalPods)
	}
	if snapshot.AvailableDeployments != 1 || snapshot.TotalDeployments != 1 {
		t.Fatalf("deployments mismatch: got %d/%d", snapshot.AvailableDeployments, snapshot.TotalDeployments)
	}
	if snapshot.ReadyServices != 1 || snapshot.TotalServices != 1 {
		t.Fatalf("services mismatch: got %d/%d", snapshot.ReadyServices, snapshot.TotalServices)
	}
	if len(snapshot.Degraded) != 0 {
		t.Fatalf("expected no degraded objects, got %v", snapshot.Degraded)
	}
}

func TestBuildKubernetesSnapshotDetectsDegradedObjects(t *testing.T) {
	snapshot := buildKubernetesSnapshot(
		[]byte(degradedNodesJSON),
		[]byte(degradedPodsJSON),
		[]byte(degradedDeploymentsJSON),
		[]byte(degradedServicesJSON),
		[]byte(degradedEndpointsJSON),
		time.Date(2026, 6, 1, 10, 0, 0, 0, time.UTC),
	)

	if snapshot.ReadyNodes != 0 || snapshot.TotalNodes != 1 {
		t.Fatalf("nodes mismatch: got %d/%d", snapshot.ReadyNodes, snapshot.TotalNodes)
	}
	if snapshot.ReadyPods != 0 || snapshot.TotalPods != 1 {
		t.Fatalf("pods mismatch: got %d/%d", snapshot.ReadyPods, snapshot.TotalPods)
	}
	if snapshot.RestartCount != 3 {
		t.Fatalf("restart count mismatch: got %d, want 3", snapshot.RestartCount)
	}
	if snapshot.AvailableDeployments != 0 || snapshot.TotalDeployments != 1 {
		t.Fatalf("deployments mismatch: got %d/%d", snapshot.AvailableDeployments, snapshot.TotalDeployments)
	}
	if snapshot.ReadyServices != 0 || snapshot.TotalServices != 1 {
		t.Fatalf("services mismatch: got %d/%d", snapshot.ReadyServices, snapshot.TotalServices)
	}
	if len(snapshot.Degraded) < 4 {
		t.Fatalf("expected multiple degraded objects, got %v", snapshot.Degraded)
	}
}

func TestKubernetesWatchTimingParsesDurations(t *testing.T) {
	options := domain.KubernetesOptions{
		WatchInterval: "2s",
		WatchDuration: "10s",
	}

	interval, duration, err := kubernetesWatchTiming(options)
	if err != nil {
		t.Fatalf("kubernetesWatchTiming failed: %v", err)
	}
	if interval != 2*time.Second {
		t.Fatalf("interval mismatch: got %s", interval)
	}
	if duration != 10*time.Second {
		t.Fatalf("duration mismatch: got %s", duration)
	}
}

func TestKubernetesWatchTimingRejectsInvalidInterval(t *testing.T) {
	options := domain.KubernetesOptions{
		WatchInterval: "0s",
		WatchDuration: "10s",
	}

	if _, _, err := kubernetesWatchTiming(options); err == nil {
		t.Fatalf("expected invalid interval error")
	}
}

func TestCollectKubernetesSnapshotsWithoutWatchCollectsOnce(t *testing.T) {
	calls := 0
	collector := func(context.Context, domain.KubernetesOptions) (domain.KubernetesSnapshot, error) {
		calls++
		return domain.KubernetesSnapshot{Timestamp: time.Now().Format(time.RFC3339)}, nil
	}

	snapshots, err := collectKubernetesSnapshots(context.Background(), domain.KubernetesOptions{}, collector)
	if err != nil {
		t.Fatalf("collectKubernetesSnapshots failed: %v", err)
	}
	if len(snapshots) != 1 {
		t.Fatalf("snapshot count mismatch: got %d, want 1", len(snapshots))
	}
	if calls != 1 {
		t.Fatalf("collector calls mismatch: got %d, want 1", calls)
	}
}

func TestCollectKubernetesSnapshotsWithWatchCollectsMultiple(t *testing.T) {
	calls := 0
	collector := func(context.Context, domain.KubernetesOptions) (domain.KubernetesSnapshot, error) {
		calls++
		return domain.KubernetesSnapshot{Timestamp: time.Now().Format(time.RFC3339)}, nil
	}
	options := domain.KubernetesOptions{
		Watch:         true,
		WatchInterval: "1ms",
		WatchDuration: "4ms",
	}

	snapshots, err := collectKubernetesSnapshots(context.Background(), options, collector)
	if err != nil {
		t.Fatalf("collectKubernetesSnapshots failed: %v", err)
	}
	if len(snapshots) < 2 {
		t.Fatalf("expected multiple snapshots, got %d", len(snapshots))
	}
	if calls != len(snapshots) {
		t.Fatalf("collector calls mismatch: got %d, snapshots=%d", calls, len(snapshots))
	}
}

const healthyNodesJSON = `{
  "items": [
    {
      "metadata": {"name": "minikube"},
      "status": {"conditions": [{"type": "Ready", "status": "True"}]}
    }
  ]
}`

const degradedNodesJSON = `{
  "items": [
    {
      "metadata": {"name": "minikube"},
      "status": {"conditions": [{"type": "Ready", "status": "False", "reason": "KubeletNotReady"}]}
    }
  ]
}`

const healthyPodsJSON = `{
  "items": [
    {
      "metadata": {"name": "api-123"},
      "status": {
        "phase": "Running",
        "conditions": [{"type": "Ready", "status": "True"}],
        "containerStatuses": [{"name": "api", "ready": true, "restartCount": 0, "state": {}}]
      }
    }
  ]
}`

const degradedPodsJSON = `{
  "items": [
    {
      "metadata": {"name": "api-123"},
      "status": {
        "phase": "Running",
        "conditions": [{"type": "Ready", "status": "False"}],
        "containerStatuses": [
          {
            "name": "api",
            "ready": false,
            "restartCount": 3,
            "state": {"waiting": {"reason": "CrashLoopBackOff"}}
          }
        ]
      }
    }
  ]
}`

const healthyDeploymentsJSON = `{
  "items": [
    {
      "metadata": {"name": "api", "namespace": "demo", "uid": "uid-api-1"},
      "spec": {"replicas": 2},
      "status": {"availableReplicas": 2}
    }
  ]
}`

const degradedDeploymentsJSON = `{
  "items": [
    {
      "metadata": {"name": "api"},
      "spec": {"replicas": 2},
      "status": {"availableReplicas": 1}
    }
  ]
}`

const healthyServicesJSON = `{
  "items": [
    {
      "metadata": {"name": "api"},
      "spec": {"type": "ClusterIP", "clusterIP": "10.0.0.10", "selector": {"app": "api"}}
    }
  ]
}`

const degradedServicesJSON = healthyServicesJSON

const healthyEndpointsJSON = `{
  "items": [
    {
      "metadata": {"name": "api"},
      "subsets": [{"addresses": [{"ip": "10.244.0.10"}]}]
    }
  ]
}`

const degradedEndpointsJSON = `{"items": [{"metadata": {"name": "api"}, "subsets": []}]}`
