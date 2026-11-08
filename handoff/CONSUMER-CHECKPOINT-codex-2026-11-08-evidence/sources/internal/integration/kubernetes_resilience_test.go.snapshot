package integration

import (
	"context"
	"encoding/json"
	"errors"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/domain"
)

const (
	testEvidenceTimeout  = 20 * time.Millisecond
	testEvidenceInterval = time.Millisecond
)

// ---------------------------------------------------------------------------
// Target selection
// ---------------------------------------------------------------------------

func TestCollectKubernetesResilienceRequiresExactTarget(t *testing.T) {
	commands := []string{}
	runner := func(context.Context, string, ...string) ([]byte, error) {
		commands = append(commands, "unexpected")
		return nil, nil
	}

	report := collectKubernetesResilience(context.Background(), domain.KubernetesOptions{}, runner)
	if !report.Enabled {
		t.Fatalf("expected resilience report to be enabled")
	}
	if len(commands) != 0 {
		t.Fatalf("expected no kubectl commands without an exact target, got %v", commands)
	}
	if len(report.Tests) != 2 {
		t.Fatalf("expected every enabled scenario to be reported, got %#v", report.Tests)
	}
	for _, test := range report.Tests {
		if test.Status != CheckNotRun {
			t.Fatalf("expected target omission to be machine-readable as not_run, got %#v", report.Tests)
		}
	}
}

func TestCollectKubernetesResilienceRequiresExactContainer(t *testing.T) {
	commands := []string{}
	runner := func(context.Context, string, ...string) ([]byte, error) {
		commands = append(commands, "unexpected")
		return nil, nil
	}

	options := domain.KubernetesOptions{Namespace: "demo", Workload: "api"}
	report := collectKubernetesResilience(context.Background(), options, runner)
	if len(commands) != 0 {
		t.Fatalf("expected no kubectl commands without an exact container, got %v", commands)
	}
	for _, test := range report.Tests {
		if test.Status != CheckNotRun || !strings.Contains(test.Message, "container") {
			t.Fatalf("expected missing container to be explicit, got %#v", report.Tests)
		}
	}
}

func TestSingleDeploymentDistinguishesUnsetAndExplicitZeroReplicas(t *testing.T) {
	zero := healthyCluster()
	zero.replicas = 0
	explicitZero, err := singleDeployment(zero.deploymentListJSON(), "demo")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if !explicitZero.ReplicasSet || explicitZero.Replicas != 0 {
		t.Fatalf("expected an explicit zero replica count, got %#v", explicitZero)
	}

	missing := healthyCluster()
	missing.replicasSet = false
	unset, err := singleDeployment(missing.deploymentListJSON(), "demo")
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if unset.ReplicasSet || unset.Replicas != 0 {
		t.Fatalf("expected an unset replica count, got %#v", unset)
	}
}

func TestSingleDeploymentRejectsAmbiguousSelector(t *testing.T) {
	_, err := singleDeployment(ambiguousDeploymentListJSON(), "demo")
	if !errors.Is(err, errAmbiguousDeployment) {
		t.Fatalf("expected an ambiguous deployment error, got %v", err)
	}
	if !strings.Contains(err.Error(), "api-canary") {
		t.Fatalf("expected both candidate names in the error, got %q", err.Error())
	}
}

func TestCollectKubernetesResilienceReportsAmbiguousSelectorAsNotRun(t *testing.T) {
	var commands []string
	runner := func(_ context.Context, name string, args ...string) ([]byte, error) {
		commands = append(commands, strings.TrimSpace(name+" "+strings.Join(args, " ")))
		if strings.Contains(strings.Join(args, " "), "get deploy") {
			return ambiguousDeploymentListJSON(), nil
		}
		return []byte("ok"), nil
	}

	options := healthyCluster().options()
	options.ScaleFailureTest = true
	report := collectKubernetesResilience(context.Background(), options, runner)

	if len(report.Tests) != 3 {
		t.Fatalf("expected every scenario to be reported as not run, got %#v", report.Tests)
	}
	for _, test := range report.Tests {
		if test.Status != CheckNotRun || !strings.Contains(test.Message, "not run") {
			t.Fatalf("expected a machine-readable not-run result, got %#v", test)
		}
	}
	for _, command := range commands {
		if strings.Contains(command, "rollout") || strings.Contains(command, "delete") || strings.Contains(command, "scale") {
			t.Fatalf("expected no fault on an ambiguous selector, got %v", commands)
		}
	}
}

// ---------------------------------------------------------------------------
// Rollout restart
// ---------------------------------------------------------------------------

func TestRolloutRestartConfirmsAFreshRollout(t *testing.T) {
	cluster := healthyCluster()
	test := runRestart(t, cluster)

	if test.Status != CheckPassed {
		t.Fatalf("expected a confirmed rollout, got %#v", test)
	}
	if !containsFragment(test.Evidence, "generation moved from 4 to 5") {
		t.Fatalf("expected generation evidence, got %#v", test.Evidence)
	}
	if !containsFragment(test.Evidence, "after the fault") {
		t.Fatalf("expected the observation to be tied to the fault, got %#v", test.Evidence)
	}
}

func TestRolloutRestartIsNotConfirmedByAStaleHealthyWorkload(t *testing.T) {
	cluster := healthyCluster()
	// The workload stays perfectly healthy but never acts on the restart.
	cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) {
		c.restartedAt = time.Now().UTC().Format(time.RFC3339Nano)
	})

	test := runRestart(t, cluster)
	if test.Status != CheckFailed {
		t.Fatalf("expected a healthy but unchanged workload to fail confirmation, got %#v", test)
	}
	if !strings.Contains(test.Message, "not confirmed") || !strings.Contains(test.Message, "generation is still 4") {
		t.Fatalf("expected the unchanged generation to be reported, got %q", test.Message)
	}
	if test.RecoverySeconds != 0 {
		t.Fatalf("expected no recovery time without confirmation, got %v", test.RecoverySeconds)
	}
}

func TestRolloutRestartIsNotConfirmedWhileTheGenerationIsUnobserved(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) {
		c.restartedAt = time.Now().UTC().Format(time.RFC3339Nano)
		c.generation++
		// The controller has not caught up with the new generation yet.
	})

	test := runRestart(t, cluster)
	if test.Status != CheckFailed {
		t.Fatalf("expected an unobserved generation to fail confirmation, got %#v", test)
	}
	if !strings.Contains(test.Message, "observed generation 4 of 5") {
		t.Fatalf("expected the lagging observedGeneration to be reported, got %q", test.Message)
	}
}

func TestRolloutRestartRequiresAChangedActionAnnotation(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) {
		// A concurrent controller update must not be mistaken for this restart.
		c.generation++
		c.observedGen = c.generation
		c.updated = c.replicas
	})

	test := runRestart(t, cluster)
	if test.Status != CheckFailed {
		t.Fatalf("expected a generation-only change to remain unconfirmed, got %#v", test)
	}
	if !strings.Contains(test.Message, "restart annotation") {
		t.Fatalf("expected the missing action link to be reported, got %q", test.Message)
	}
}

func TestRolloutRestartRejectsAnAnnotationThatPredatesTheAction(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) {
		c.restartedAt = time.Now().Add(-time.Minute).UTC().Format(time.RFC3339Nano)
		c.generation++
		c.observedGen = c.generation
		c.updated = c.replicas
	})

	test := runRestart(t, cluster)
	if test.Status != CheckFailed || !strings.Contains(test.Message, "predates this action") {
		t.Fatalf("expected a stale restart annotation to be rejected, got %#v", test)
	}
}

func TestRolloutRestartFallbackRequiresFreshIdentifiedOwnedPods(t *testing.T) {
	t.Run("confirmed replacement", func(t *testing.T) {
		cluster := healthyCluster()
		cluster.generationSet = false
		test := runRestart(t, cluster)
		if test.Status != CheckPassed {
			t.Fatalf("expected fresh owned pods to confirm the fallback, got %#v", test)
		}
		if !containsFragment(test.EvidenceLimits, "generation is unavailable") {
			t.Fatalf("expected fallback limitations to be explicit, got %#v", test.EvidenceLimits)
		}
	})

	t.Run("empty pod uid", func(t *testing.T) {
		cluster := healthyCluster()
		cluster.generationSet = false
		cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) {
			c.restartedAt = time.Now().UTC().Format(time.RFC3339Nano)
			createdAt := time.Now().UTC()
			c.pods = []fakePod{
				{name: "api-new-1", ownerUID: fakeOwnerUID, createdAt: createdAt, ready: true, phase: "Running", labels: c.templateLabels()},
				{name: "api-new-2", ownerUID: fakeOwnerUID, createdAt: createdAt, ready: true, phase: "Running", labels: c.templateLabels()},
			}
		})
		test := runRestart(t, cluster)
		if test.Status != CheckFailed || !strings.Contains(test.Message, "new uid") {
			t.Fatalf("expected empty pod identities to be rejected, got %#v", test)
		}
	})

	t.Run("missing creation timestamp", func(t *testing.T) {
		cluster := healthyCluster()
		cluster.generationSet = false
		cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) {
			c.restartedAt = time.Now().UTC().Format(time.RFC3339Nano)
			c.pods = []fakePod{
				{name: "api-new-1", uid: "uid-new-1", ownerUID: fakeOwnerUID, ready: true, phase: "Running", labels: c.templateLabels()},
				{name: "api-new-2", uid: "uid-new-2", ownerUID: fakeOwnerUID, ready: true, phase: "Running", labels: c.templateLabels()},
			}
		})
		test := runRestart(t, cluster)
		if test.Status != CheckFailed || !containsFragment(test.EvidenceLimits, "no creation timestamp") {
			t.Fatalf("expected missing creation times to block fallback confirmation, got %#v", test)
		}
	})

	t.Run("same-label foreign pods", func(t *testing.T) {
		cluster := healthyCluster()
		cluster.generationSet = false
		cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) {
			c.restartedAt = time.Now().UTC().Format(time.RFC3339Nano)
			createdAt := time.Now().UTC()
			c.replicaSets = append(c.replicaSets, fakeReplicaSet{name: "foreign-rs", uid: "uid-rs-foreign", deploymentUID: "uid-other", controller: true})
			c.pods = []fakePod{
				{name: "foreign-1", uid: "uid-foreign-1", ownerUID: "uid-rs-foreign", createdAt: createdAt, ready: true, phase: "Running", labels: c.templateLabels()},
				{name: "foreign-2", uid: "uid-foreign-2", ownerUID: "uid-rs-foreign", createdAt: createdAt, ready: true, phase: "Running", labels: c.templateLabels()},
			}
		})
		test := runRestart(t, cluster)
		if test.Status != CheckFailed || !strings.Contains(test.Message, "new uid") {
			t.Fatalf("expected foreign same-label pods to be excluded, got %#v", test)
		}
	})
}

func TestRolloutRestartReportsAReplacedTargetAsUnknown(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) {
		c.applyRolloutRestart()
		c.uid = "uid-api-2"
	})

	test := runRestart(t, cluster)
	if test.Status != CheckUnknown {
		t.Fatalf("expected a replaced target to be unknown, got %#v", test)
	}
	if !strings.Contains(test.Message, "unknown result") || !strings.Contains(test.Message, "uid-api-2") {
		t.Fatalf("expected the replaced target to be reported as unknown, got %q", test.Message)
	}
}

func TestRolloutRestartIsNotRunWhenTheWorkloadIsAlreadyUnhealthy(t *testing.T) {
	cluster := healthyCluster()
	cluster.ready = 1

	test := runRestart(t, cluster)
	if test.Status != CheckNotRun {
		t.Fatalf("expected a machine-readable not-run result, got %#v", test)
	}
	if !strings.Contains(test.Message, "not healthy before the fault") {
		t.Fatalf("expected the failed precondition to be reported, got %q", test.Message)
	}
	if cluster.issuedAny("rollout restart") {
		t.Fatalf("expected no fault on an unhealthy workload, got %v", cluster.commands)
	}
}

func TestRolloutRestartReportsAStoppedObservationAsUnknown(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	cluster := healthyCluster()
	cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) { cancel() })

	test := runRolloutRestartScenario(ctx, cluster.options(), cluster.runner(), cluster.target(), testEvidenceTimeout, testEvidenceInterval)
	if test.Status != CheckUnknown {
		t.Fatalf("expected a cancelled observation to be unknown, got %#v", test)
	}
	if !strings.Contains(test.Message, "unknown result") || !strings.Contains(test.Message, context.Canceled.Error()) {
		t.Fatalf("expected an unknown result after cancellation, got %q", test.Message)
	}
	if test.RecoverySeconds != 0 {
		t.Fatalf("expected no recovery time for an unknown result, got %v", test.RecoverySeconds)
	}
}

// ---------------------------------------------------------------------------
// Pod deletion
// ---------------------------------------------------------------------------

func TestPodDeletionConfirmsAReplacementUnderTheSameOwner(t *testing.T) {
	cluster := healthyCluster()
	test := runPodDeletion(t, cluster)

	if test.Status != CheckPassed {
		t.Fatalf("expected a confirmed replacement, got %#v", test)
	}
	if !containsFragment(test.Evidence, "created after the deletion of pod/api-1 uid uid-pod-1") {
		t.Fatalf("expected the replacement to name both pods, got %#v", test.Evidence)
	}
	if !containsFragment(test.Evidence, "ReplicaSet uid") {
		t.Fatalf("expected the ownership chain to be recorded, got %#v", test.Evidence)
	}
}

func TestPodDeletionIsNotConfirmedWhileTheOriginalPodRemains(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = interceptPrefix("delete --raw", func(*fakeCluster) {})

	test := runPodDeletion(t, cluster)
	if test.Status != CheckFailed {
		t.Fatalf("expected a surviving pod to fail confirmation, got %#v", test)
	}
	if !strings.Contains(test.Message, "original pod/api-1 uid uid-pod-1 is present") {
		t.Fatalf("expected the surviving pod to be reported, got %q", test.Message)
	}
}

func TestPodDeletionIsNotConfirmedWhenTheReplacementHasAnotherOwner(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = interceptPrefix("delete --raw", func(c *fakeCluster) {
		c.pods = []fakePod{
			{name: "api-2", uid: "uid-pod-2", ownerUID: fakeOwnerUID, createdAt: time.Now().Add(-time.Hour), ready: true, phase: "Running", labels: c.templateLabels()},
			{name: "api-foreign", uid: "uid-pod-9", ownerUID: "uid-rs-other", createdAt: time.Now(), ready: true, phase: "Running", labels: c.templateLabels()},
		}
	})

	test := runPodDeletion(t, cluster)
	if test.Status != CheckFailed {
		t.Fatalf("expected an unowned replacement to fail confirmation, got %#v", test)
	}
	if !strings.Contains(test.Message, "no ready owned pod") {
		t.Fatalf("expected the missing ownership to be reported, got %q", test.Message)
	}
}

func TestPodDeletionIsNotRunWithoutOwnerReferences(t *testing.T) {
	cluster := healthyCluster()
	for i := range cluster.pods {
		cluster.pods[i].ownerUID = ""
	}

	test := runPodDeletion(t, cluster)
	if test.Status != CheckNotRun {
		t.Fatalf("expected a machine-readable not-run result, got %#v", test)
	}
	if !strings.Contains(test.Message, "ready pods owned by this workload 0 of 2") {
		t.Fatalf("expected the missing ownership chain to be reported, got %q", test.Message)
	}
	if cluster.issuedAny("delete --raw") {
		t.Fatalf("expected no deletion of an unowned pod, got %v", cluster.commands)
	}
}

func TestPodDeletionUsesAUIDPreconditionAgainstNameReuse(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = func(c *fakeCluster, line string) ([]byte, error, bool) {
		if !strings.HasPrefix(line, "delete --raw") {
			return nil, nil, false
		}
		for i := range c.pods {
			if c.pods[i].name == "api-1" {
				c.pods[i].uid = "uid-reused-name"
			}
		}
		// Let the default fake API apply the DeleteOptions precondition.
		return nil, nil, false
	}

	test := runPodDeletion(t, cluster)
	if test.Status != CheckUnknown || !strings.Contains(test.Message, "uid precondition failed") {
		t.Fatalf("expected name reuse to make deletion unknown without deleting the new object, got %#v", test)
	}
	if !cluster.issuedAny("delete --raw /api/v1/namespaces/demo/pods/api-1") {
		t.Fatalf("expected a raw UID-conditioned delete, got %v", cluster.commands)
	}
	if cluster.pods[0].uid != "uid-reused-name" {
		t.Fatalf("expected the reused pod to survive, got %#v", cluster.pods)
	}
}

// ---------------------------------------------------------------------------
// Scope of the health judgement
// ---------------------------------------------------------------------------

func TestRecoveryIgnoresUnrelatedUnhealthyResources(t *testing.T) {
	cluster := healthyCluster()
	foreign := map[string]string{"app": "other"}
	cluster.pods = append(cluster.pods, fakePod{
		name: "other-1", uid: "uid-pod-other", ownerUID: "uid-rs-other", ready: false, phase: "CrashLoopBackOff", labels: foreign,
	})
	cluster.services = append(cluster.services, fakeService{name: "other", selector: foreign, endpoints: 0})

	test := runRestart(t, cluster)
	if test.Status != CheckPassed {
		t.Fatalf("expected an unrelated broken workload to be ignored, got %#v", test)
	}
	for _, evidence := range append(test.Evidence, test.EvidenceLimits...) {
		if strings.Contains(evidence, "other") {
			t.Fatalf("expected no unrelated resource in the evidence, got %#v", test)
		}
	}
}

func TestRecoveryPreflightIgnoresHealthyForeignPodsWithTheSameLabels(t *testing.T) {
	cluster := healthyCluster()
	for i := range cluster.pods {
		cluster.pods[i].ready = false
	}
	cluster.replicaSets = append(cluster.replicaSets, fakeReplicaSet{name: "foreign-rs", uid: "uid-rs-foreign", deploymentUID: "uid-other", controller: true})
	createdAt := time.Now().Add(-time.Minute)
	cluster.pods = append(cluster.pods,
		fakePod{name: "foreign-1", uid: "uid-foreign-1", ownerUID: "uid-rs-foreign", createdAt: createdAt, ready: true, phase: "Running", labels: cluster.templateLabels()},
		fakePod{name: "foreign-2", uid: "uid-foreign-2", ownerUID: "uid-rs-foreign", createdAt: createdAt, ready: true, phase: "Running", labels: cluster.templateLabels()},
	)

	test := runRestart(t, cluster)
	if test.Status != CheckNotRun || !strings.Contains(test.Message, "ready pods owned by this workload 0 of 2") {
		t.Fatalf("expected foreign same-label pods not to satisfy preflight, got %#v", test)
	}
	if cluster.issuedAny("rollout restart") {
		t.Fatalf("expected no mutation when the owned pods are unhealthy, got %v", cluster.commands)
	}
}

func TestRecoveryFailsWhenARelatedServiceHasNoEndpoints(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) {
		c.applyRolloutRestart()
		c.services[0].endpoints = 0
		c.services[0].pinned = true
	})

	test := runRestart(t, cluster)
	if test.Status != CheckFailed {
		t.Fatalf("expected a broken related service to fail the recovery, got %#v", test)
	}
	if !strings.Contains(test.Message, "service/api selecting this workload has no ready endpoints") {
		t.Fatalf("expected the related service to be reported, got %q", test.Message)
	}
}

func TestOwnerChainSupportsDeploymentSelectorsWithoutMatchLabels(t *testing.T) {
	cluster := healthyCluster()
	cluster.matchLabels = nil
	cluster.matchExpressions = []map[string]any{{"key": "app", "operator": "In", "values": []string{"api"}}}

	restart := runRestart(t, cluster)
	if restart.Status != CheckPassed {
		t.Fatalf("expected the ownership chain to confirm the rollout, got %#v", restart)
	}
	deletion := runPodDeletion(t, cluster)
	if deletion.Status != CheckPassed {
		t.Fatalf("expected pod evidence without matchLabels, got %#v", deletion)
	}
}

// ---------------------------------------------------------------------------
// Scenario sequencing
// ---------------------------------------------------------------------------

func TestCollectKubernetesResilienceRunsEveryScenario(t *testing.T) {
	cluster := healthyCluster()
	options := cluster.options()
	options.ScaleFailureTest = true
	options.WatchInterval = "1ms"
	options.WatchDuration = "50ms"

	report := collectKubernetesResilience(context.Background(), options, cluster.runner())
	if len(report.Tests) != 3 {
		t.Fatalf("expected three scenarios, got %#v", report.Tests)
	}
	for _, test := range report.Tests {
		if test.Status != CheckPassed {
			t.Fatalf("expected every scenario to be confirmed, got %#v", test)
		}
		if len(test.Evidence) == 0 {
			t.Fatalf("expected recorded evidence for %q", test.Name)
		}
	}
	if !cluster.issuedReplicaPatch(2) {
		t.Fatalf("expected the original replica count to be restored, got %v", cluster.commands)
	}
}

func TestCollectKubernetesResilienceDoesNotInjectTheNextFaultAfterCancellation(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	cluster := healthyCluster()
	cluster.onCommand = interceptPrefix("rollout restart", func(c *fakeCluster) { cancel() })
	options := cluster.options()
	options.WatchInterval = "1ms"
	options.WatchDuration = "20ms"

	report := collectKubernetesResilience(ctx, options, cluster.runner())
	if len(report.Tests) != 2 {
		t.Fatalf("expected two scenarios, got %#v", report.Tests)
	}
	if report.Tests[1].Status != CheckNotRun || !strings.Contains(report.Tests[1].Message, "not run") {
		t.Fatalf("expected pod deletion to be skipped after cancellation, got %#v", report.Tests[1])
	}
	if cluster.issuedAny("delete --raw") {
		t.Fatalf("expected no pod deletion after cancellation, got %v", cluster.commands)
	}
}

func TestCollectKubernetesResilienceRepeatsPreflightBeforeEachFault(t *testing.T) {
	cluster := healthyCluster()
	// The degradation is keyed to events rather than to a read count, so the
	// number of target-resolution reads before the first fault does not move it
	// into the restart observation.
	restarted, restartObserved := false, false
	cluster.onCommand = func(c *fakeCluster, line string) ([]byte, error, bool) {
		switch {
		case strings.HasPrefix(line, "rollout restart"):
			restarted = true
		case restarted && strings.HasPrefix(line, "get endpoints"):
			// A full post-restart observation ends with the endpoints read.
			restartObserved = true
		case restartObserved && strings.HasPrefix(line, "get deployment/"):
			// The restart was confirmed, but the target degraded before the
			// next scenario began.
			c.ready = 1
		}
		return nil, nil, false
	}
	options := cluster.options()
	options.WatchInterval = "1ms"
	options.WatchDuration = "50ms"

	report := collectKubernetesResilience(context.Background(), options, cluster.runner())
	if len(report.Tests) != 2 || report.Tests[0].Status != CheckPassed || report.Tests[1].Status != CheckNotRun {
		t.Fatalf("expected a confirmed restart followed by a refused deletion, got %#v", report.Tests)
	}
	if !strings.Contains(report.Tests[1].Message, "not healthy before the fault") {
		t.Fatalf("expected the repeated preflight failure, got %#v", report.Tests[1])
	}
	if cluster.issuedAny("delete --raw") {
		t.Fatalf("expected no second fault after target degradation, got %v", cluster.commands)
	}
}

// ---------------------------------------------------------------------------
// Scale down and restore
// ---------------------------------------------------------------------------

func TestScaleFailureRestoresTheOriginalReplicaCount(t *testing.T) {
	cluster := healthyClusterWithReplicas(3)
	test := runScale(t, cluster)

	if test.Status != CheckPassed {
		t.Fatalf("expected a confirmed scale recovery, got %#v", test)
	}
	if !cluster.issuedReplicaPatch(3) {
		t.Fatalf("expected the original replica count to be restored, got %v", cluster.commands)
	}
	if cluster.issuedReplicaPatch(1) {
		t.Fatalf("expected no fallback to a single replica, got %v", cluster.commands)
	}
}

func TestReplicaPatchTestsUIDAtomicallyBeforeChangingReplicas(t *testing.T) {
	cluster := healthyCluster()
	if err := patchDeploymentReplicas(context.Background(), cluster.runner(), cluster.target(), 0); err != nil {
		t.Fatalf("unexpected patch error: %v", err)
	}
	if !cluster.issuedReplicaPatch(0) || cluster.replicas != 0 {
		t.Fatalf("expected the UID-conditioned patch to scale the target, commands=%v replicas=%d", cluster.commands, cluster.replicas)
	}
	command := cluster.commands[len(cluster.commands)-1]
	testIndex := strings.Index(command, `{"op":"test","path":"/metadata/uid","value":"uid-api-1"}`)
	replaceIndex := strings.Index(command, `{"op":"replace","path":"/spec/replicas","value":0}`)
	if testIndex < 0 || replaceIndex < 0 || testIndex >= replaceIndex {
		t.Fatalf("expected UID test before replica replacement in one JSON Patch, got %q", command)
	}
}

func TestRestoreUsesAnIndependentBoundedCleanupContext(t *testing.T) {
	parent, cancel := context.WithCancel(context.Background())
	cancel()
	target := healthyCluster().target()
	called := false
	runner := func(ctx context.Context, _ string, _ ...string) ([]byte, error) {
		called = true
		if err := ctx.Err(); err != nil {
			t.Fatalf("cleanup inherited caller cancellation: %v", err)
		}
		deadline, ok := ctx.Deadline()
		if !ok {
			t.Fatal("cleanup context has no deadline")
		}
		remaining := time.Until(deadline)
		if remaining <= 0 || remaining > resilienceCleanupTimeout+time.Second {
			t.Fatalf("unexpected cleanup deadline: %s", remaining)
		}
		return []byte("ok"), nil
	}

	if err := restoreDeploymentReplicas(parent, domain.KubernetesOptions{}, runner, target); err != nil {
		t.Fatalf("unexpected restore error: %v", err)
	}
	if !called {
		t.Fatal("expected cleanup to execute")
	}
}

func TestScaleFailureSkipsDeploymentAlreadyAtZeroReplicas(t *testing.T) {
	cluster := healthyCluster()
	cluster.replicas = 0
	cluster.ready = 0
	cluster.updated = 0
	cluster.available = 0
	cluster.pods = nil

	test := runScale(t, cluster)
	if test.Status != CheckNotRun {
		t.Fatalf("expected a machine-readable not-run result, got %#v", test)
	}
	if !strings.Contains(test.Message, "already scaled to zero") {
		t.Fatalf("expected the preserved replica count to be explained, got %q", test.Message)
	}
	if cluster.issuedAny("scale") {
		t.Fatalf("expected no scale mutation, got %v", cluster.commands)
	}
}

func TestScaleFailureSkipsDeploymentWithoutSpecReplicas(t *testing.T) {
	cluster := healthyCluster()
	cluster.replicasSet = false

	test := runScale(t, cluster)
	if test.Status != CheckNotRun {
		t.Fatalf("expected a machine-readable not-run result, got %#v", test)
	}
	if !strings.Contains(test.Message, "spec.replicas is not set") {
		t.Fatalf("expected the unknown replica count to be reported, got %q", test.Message)
	}
	if cluster.issuedAny("scale") {
		t.Fatalf("expected no scale mutation, got %v", cluster.commands)
	}
}

func TestScaleFailureSkipsTargetWithoutUID(t *testing.T) {
	cluster := healthyCluster()
	cluster.uid = ""

	test := runScale(t, cluster)
	if test.Status != CheckNotRun {
		t.Fatalf("expected a machine-readable not-run result, got %#v", test)
	}
	if !strings.Contains(test.Message, "identity") {
		t.Fatalf("expected the missing identity to be reported, got %q", test.Message)
	}
	if cluster.issuedAny("scale") {
		t.Fatalf("expected no scale mutation, got %v", cluster.commands)
	}
}

func TestScaleFailureRestoresReplicasAfterContextCancellation(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	cluster := healthyCluster()
	cluster.onCommand = func(c *fakeCluster, line string) ([]byte, error, bool) {
		if linePatchesReplicas(line, 0) {
			cancel()
			return []byte("ok"), nil, true
		}
		return nil, nil, false
	}

	test := runScaleFailureTest(ctx, cluster.options(), cluster.runner(), cluster.target(), testEvidenceTimeout, testEvidenceInterval)
	if test.Status != CheckUnknown {
		t.Fatalf("expected an unknown scale result after cancellation, got %#v", test)
	}
	if !strings.Contains(test.Message, context.Canceled.Error()) {
		t.Fatalf("expected the cancellation to be kept in the message, got %q", test.Message)
	}
	if !strings.Contains(test.Message, "restore patch to 2 replicas was accepted") {
		t.Fatalf("expected the restore outcome to be reported, got %q", test.Message)
	}
	if !cluster.issuedReplicaPatch(2) {
		t.Fatalf("expected the restore to run after cancellation, got %v", cluster.commands)
	}
}

func TestScaleFailureReportsUnknownScaleDownResult(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = func(c *fakeCluster, line string) ([]byte, error, bool) {
		if linePatchesReplicas(line, 0) {
			return nil, errors.New("connection reset by peer"), true
		}
		return nil, nil, false
	}

	test := runScale(t, cluster)
	if test.Status != CheckUnknown {
		t.Fatalf("expected an unknown scale test, got %#v", test)
	}
	if !strings.Contains(test.Message, "unknown") || !strings.Contains(test.Message, "connection reset by peer") {
		t.Fatalf("expected an unknown scale-down result with the original error, got %q", test.Message)
	}
	if !cluster.issuedReplicaPatch(2) {
		t.Fatalf("expected cleanup after an unknown scale-down result, got %v", cluster.commands)
	}
}

func TestScaleFailureKeepsOriginalErrorWhenRestoreFails(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = func(c *fakeCluster, line string) ([]byte, error, bool) {
		switch {
		case linePatchesReplicas(line, 0):
			// The scale-down is accepted but never applied.
			return []byte("ok"), nil, true
		case linePatchesReplicas(line, 2):
			return nil, errors.New("forbidden"), true
		}
		return nil, nil, false
	}

	test := runScale(t, cluster)
	if test.Status != CheckUnknown {
		t.Fatalf("expected an unknown scale test, got %#v", test)
	}
	for _, want := range []string{"did not scale down", "restore to 2 replicas failed", "forbidden", "may be left scaled down"} {
		if !strings.Contains(test.Message, want) {
			t.Fatalf("expected %q in the message, got %q", want, test.Message)
		}
	}
}

func TestScaleFailureRefusesToRestoreAReplacedTarget(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = func(c *fakeCluster, line string) ([]byte, error, bool) {
		if linePatchesReplicas(line, 0) {
			c.uid = "uid-api-2"
			return []byte("ok"), nil, true
		}
		return nil, nil, false
	}

	test := runScale(t, cluster)
	if test.Status != CheckUnknown {
		t.Fatalf("expected an unknown scale test, got %#v", test)
	}
	if !strings.Contains(test.Message, "replaced") || !strings.Contains(test.Message, "uid-api-2") {
		t.Fatalf("expected the replaced target to be reported, got %q", test.Message)
	}
	if !strings.Contains(test.Message, "may be left scaled down") {
		t.Fatalf("expected the unresolved workload state to be reported, got %q", test.Message)
	}
	if !cluster.issuedReplicaPatch(2) {
		t.Fatalf("expected an atomic uid-conditioned restore attempt, got %v", cluster.commands)
	}
}

func TestScaleFailureIsNotConfirmedWhenTheWorkloadStaysDown(t *testing.T) {
	cluster := healthyCluster()
	cluster.onCommand = func(c *fakeCluster, line string) ([]byte, error, bool) {
		if linePatchesReplicas(line, 2) {
			// The restore is accepted but the workload never comes back.
			return []byte("ok"), nil, true
		}
		return nil, nil, false
	}

	test := runScale(t, cluster)
	if test.Status != CheckFailed {
		t.Fatalf("expected an unconfirmed restore to fail, got %#v", test)
	}
	if !strings.Contains(test.Message, "not confirmed") {
		t.Fatalf("expected the missing confirmation to be reported, got %q", test.Message)
	}
	if !strings.Contains(test.Message, "the restore to 2 replicas was issued") {
		t.Fatalf("expected the issued restore to be reported, got %q", test.Message)
	}
	if test.RecoverySeconds != 0 {
		t.Fatalf("expected no recovery time without confirmation, got %v", test.RecoverySeconds)
	}
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

func runRestart(t *testing.T, cluster *fakeCluster) domain.ResilienceTest {
	t.Helper()
	return runRolloutRestartScenario(context.Background(), cluster.options(), cluster.runner(), cluster.target(), testEvidenceTimeout, testEvidenceInterval)
}

func runPodDeletion(t *testing.T, cluster *fakeCluster) domain.ResilienceTest {
	t.Helper()
	return runPodDeletionScenario(context.Background(), cluster.options(), cluster.runner(), cluster.target(), testEvidenceTimeout, testEvidenceInterval)
}

func runScale(t *testing.T, cluster *fakeCluster) domain.ResilienceTest {
	t.Helper()
	return runScaleFailureTest(context.Background(), cluster.options(), cluster.runner(), cluster.target(), testEvidenceTimeout, testEvidenceInterval)
}

// interceptPrefix replaces the default handling of one command with apply.
func interceptPrefix(prefix string, apply func(*fakeCluster)) func(*fakeCluster, string) ([]byte, error, bool) {
	return func(cluster *fakeCluster, line string) ([]byte, error, bool) {
		if !strings.HasPrefix(line, prefix) {
			return nil, nil, false
		}
		apply(cluster)
		return []byte("ok"), nil, true
	}
}

func healthyClusterWithReplicas(count int) *fakeCluster {
	cluster := healthyCluster()
	cluster.replicas = count
	cluster.ready = count
	cluster.updated = count
	cluster.available = count
	cluster.pods = nil
	labels := cluster.templateLabels()
	for i := 0; i < count; i++ {
		cluster.pods = append(cluster.pods, fakePod{
			name:     "api-" + string(rune('1'+i)),
			uid:      "uid-pod-" + string(rune('1'+i)),
			ownerUID: fakeOwnerUID,
			ready:    true,
			phase:    "Running",
			labels:   labels,
		})
	}
	cluster.services[0].endpoints = count
	return cluster
}

func healthyClusterWithoutSelector() *fakeCluster {
	cluster := healthyCluster()
	cluster.matchLabels = nil
	return cluster
}

func ambiguousDeploymentListJSON() []byte {
	first := healthyCluster()
	second := healthyCluster()
	second.name = "api-canary"
	second.uid = "uid-api-2"

	var one, two any
	if err := json.Unmarshal(first.deploymentJSON(), &one); err != nil {
		panic(err)
	}
	if err := json.Unmarshal(second.deploymentJSON(), &two); err != nil {
		panic(err)
	}
	raw, err := json.Marshal(map[string]any{"items": []any{one, two}})
	if err != nil {
		panic(err)
	}
	return raw
}

func containsFragment(values []string, fragment string) bool {
	for _, value := range values {
		if strings.Contains(value, fragment) {
			return true
		}
	}
	return false
}
