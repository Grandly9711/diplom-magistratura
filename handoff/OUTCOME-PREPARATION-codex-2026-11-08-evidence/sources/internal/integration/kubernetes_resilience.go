package integration

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/url"
	"os"
	"strings"
	"time"

	"pipeline-tool/internal/domain"
)

const (
	resilienceDefaultTimeout  = 2 * time.Minute
	resilienceDefaultInterval = 5 * time.Second

	// resilienceCleanupTimeout bounds a restore that runs after a scale-down was
	// already started. Cleanup uses its own context so it still executes when the
	// caller context is cancelled or past its deadline.
	resilienceCleanupTimeout = 30 * time.Second

	restartTestName = "Kubernetes rollout restart"
	deleteTestName  = "Kubernetes pod deletion recovery"
	scaleTestName   = "Kubernetes scale down/up recovery"

	kubectlRestartedAtAnnotation = "kubectl.kubernetes.io/restartedAt"
)

var (
	errAmbiguousDeployment = errors.New("selector matched more than one deployment")
	errTargetReplaced      = errors.New("workload target was replaced during the test")
	errTargetUnidentified  = errors.New("deployment identity (name/uid) is not available")
	errReplicasUnknown     = errors.New("spec.replicas is not set, so the original replica count is unknown")
)

type kubernetesCommandRunner func(context.Context, string, ...string) ([]byte, error)

// resilienceDeployment is the identity plus observed state of a scale target at
// one point in time. ReplicasSet distinguishes an absent spec.replicas field
// from an explicitly configured zero, and GenerationKnown distinguishes an
// absent metadata.generation from generation zero.
type resilienceDeployment struct {
	Name               string
	Namespace          string
	UID                string
	Generation         int64
	GenerationKnown    bool
	ObservedGeneration int64
	Replicas           int
	ReplicasSet        bool
	ReadyReplicas      int
	UpdatedReplicas    int
	AvailableReplicas  int
	MatchLabels        map[string]string
	TemplateLabels     map[string]string
	Containers         []string
	RestartedAtRaw     string
	RestartedAt        time.Time
	RestartedAtKnown   bool
}

// identified reports whether the object carries enough identity to be mutated
// safely later on.
func (d resilienceDeployment) identified() bool {
	return strings.TrimSpace(d.Name) != "" && strings.TrimSpace(d.UID) != ""
}

// sameObject reports whether observed is the very object recorded in d. A
// missing identity on either side is never treated as a match.
func (d resilienceDeployment) sameObject(observed resilienceDeployment) bool {
	if !d.identified() || !observed.identified() {
		return false
	}
	return d.Name == observed.Name && d.Namespace == observed.Namespace && d.UID == observed.UID
}

func (d resilienceDeployment) hasContainer(name string) bool {
	name = strings.TrimSpace(name)
	if name == "" {
		return false
	}
	for _, container := range d.Containers {
		if container == name {
			return true
		}
	}
	return false
}

type deploymentMetadata struct {
	Name       string `json:"name"`
	Namespace  string `json:"namespace"`
	UID        string `json:"uid"`
	Generation *int64 `json:"generation"`
}

type deploymentObject struct {
	Metadata deploymentMetadata `json:"metadata"`
	Spec     struct {
		Replicas *int `json:"replicas"`
		Selector *struct {
			MatchLabels map[string]string `json:"matchLabels"`
		} `json:"selector"`
		Template struct {
			Metadata struct {
				Labels      map[string]string `json:"labels"`
				Annotations map[string]string `json:"annotations"`
			} `json:"metadata"`
			Spec struct {
				Containers []struct {
					Name string `json:"name"`
				} `json:"containers"`
			} `json:"spec"`
		} `json:"template"`
	} `json:"spec"`
	Status struct {
		Replicas           int   `json:"replicas"`
		ReadyReplicas      int   `json:"readyReplicas"`
		UpdatedReplicas    int   `json:"updatedReplicas"`
		AvailableReplicas  int   `json:"availableReplicas"`
		ObservedGeneration int64 `json:"observedGeneration"`
	} `json:"status"`
}

type deploymentObjectList struct {
	Items []deploymentObject `json:"items"`
}

func (o deploymentObject) toResilienceDeployment(fallbackNamespace string) resilienceDeployment {
	namespace := strings.TrimSpace(o.Metadata.Namespace)
	if namespace == "" {
		namespace = fallbackNamespace
	}
	deployment := resilienceDeployment{
		Name:               strings.TrimSpace(o.Metadata.Name),
		Namespace:          namespace,
		UID:                strings.TrimSpace(o.Metadata.UID),
		ObservedGeneration: o.Status.ObservedGeneration,
		ReadyReplicas:      o.Status.ReadyReplicas,
		UpdatedReplicas:    o.Status.UpdatedReplicas,
		AvailableReplicas:  o.Status.AvailableReplicas,
		TemplateLabels:     o.Spec.Template.Metadata.Labels,
	}
	if o.Metadata.Generation != nil {
		deployment.Generation = *o.Metadata.Generation
		deployment.GenerationKnown = true
	}
	if o.Spec.Replicas != nil {
		deployment.Replicas = *o.Spec.Replicas
		deployment.ReplicasSet = true
	}
	if o.Spec.Selector != nil {
		deployment.MatchLabels = o.Spec.Selector.MatchLabels
	}
	for _, container := range o.Spec.Template.Spec.Containers {
		if name := strings.TrimSpace(container.Name); name != "" {
			deployment.Containers = append(deployment.Containers, name)
		}
	}
	deployment.RestartedAtRaw = strings.TrimSpace(o.Spec.Template.Metadata.Annotations[kubectlRestartedAtAnnotation])
	if deployment.RestartedAtRaw != "" {
		if restartedAt, err := time.Parse(time.RFC3339Nano, deployment.RestartedAtRaw); err == nil {
			deployment.RestartedAt = restartedAt
			deployment.RestartedAtKnown = true
		}
	}
	return deployment
}

func collectKubernetesResilience(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner) domain.ResilienceReport {
	if runner == nil {
		runner = runOutput
	}
	report := domain.ResilienceReport{Enabled: true}
	// Failure tests mutate the target, so they pin the context (unless the
	// caller already did) and re-check the cluster binding themselves.
	pinned, releaseSnapshot, err := pinKubernetesContext(ctx, options, runner)
	if err != nil {
		addResilienceTest(&report, "Kubernetes resilience preflight", "", CheckFailed, err.Error(), 0)
		return report
	}
	defer releaseSnapshot()
	options = pinned
	if err := verifyKubernetesClusterBinding(ctx, options, runner); err != nil {
		addResilienceTest(&report, "Kubernetes resilience preflight", "", CheckFailed, err.Error(), 0)
		return report
	}
	runner = scopedKubernetesRunner(options, runner)
	if strings.TrimSpace(options.Workload) == "" {
		return skippedResilienceReport(report, options, "exact workload is required for opt-in failure tests")
	}
	if strings.TrimSpace(options.Container) == "" {
		return skippedResilienceReport(report, options, "exact container is required for opt-in failure tests")
	}

	interval, timeout, err := resilienceTiming(options)
	if err != nil {
		addResilienceTest(&report, "Kubernetes resilience preflight", "", CheckFailed, err.Error(), 0)
		return report
	}

	target, err := selectResilienceDeploymentInfo(ctx, options, runner)
	switch {
	case err != nil && errors.Is(err, errAmbiguousDeployment):
		return skippedResilienceReport(report, options, err.Error())
	case err != nil:
		addResilienceTest(&report, "Kubernetes resilience preflight", "", CheckFailed, err.Error(), 0)
		return report
	case target.Name == "":
		return skippedResilienceReport(report, options, "no deployment found for selector")
	case !target.identified():
		return skippedResilienceReport(report, options, errTargetUnidentified.Error())
	case !target.hasContainer(options.Container):
		return skippedResilienceReport(report, options, fmt.Sprintf("container %q is not present in deployment/%s", strings.TrimSpace(options.Container), target.Name))
	}

	addResilienceTestResult(&report, runRolloutRestartScenario(ctx, options, runner, target, timeout, interval))
	addResilienceTestResult(&report, runPodDeletionScenario(ctx, options, runner, target, timeout, interval))
	if options.ScaleFailureTest {
		addResilienceTestResult(&report, runScaleFailureTest(ctx, options, runner, target, timeout, interval))
	}
	return report
}

// skippedResilienceReport records every scenario that would have run, so an
// unusable target is never reported as an absence of problems.
func skippedResilienceReport(report domain.ResilienceReport, options domain.KubernetesOptions, reason string) domain.ResilienceReport {
	addResilienceTestResult(&report, notRunTest(restartTestName, "", reason))
	addResilienceTestResult(&report, notRunTest(deleteTestName, "", reason))
	if options.ScaleFailureTest {
		addResilienceTestResult(&report, notRunTest(scaleTestName, "", reason))
	}
	return report
}

func resilienceTiming(options domain.KubernetesOptions) (time.Duration, time.Duration, error) {
	interval := resilienceDefaultInterval
	timeout := resilienceDefaultTimeout

	if strings.TrimSpace(options.WatchInterval) != "" || strings.TrimSpace(options.WatchDuration) != "" {
		parsedInterval, parsedDuration, err := kubernetesWatchTiming(options)
		if err != nil {
			return 0, 0, err
		}
		interval = parsedInterval
		if parsedDuration > 0 {
			timeout = parsedDuration
		}
	}
	return interval, timeout, nil
}

func selectResilienceDeploymentInfo(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner) (resilienceDeployment, error) {
	workload := strings.TrimSpace(options.Workload)
	if workload == "" {
		return resilienceDeployment{}, fmt.Errorf("exact workload is required for resilience test")
	}
	deployment, err := getDeploymentState(ctx, options, runner, workload)
	if err != nil {
		return resilienceDeployment{}, fmt.Errorf("read deployment/%s for resilience test: %w", workload, err)
	}
	if deployment.Name != workload {
		return resilienceDeployment{}, fmt.Errorf("observed deployment name %q does not match exact target %q", deployment.Name, workload)
	}
	return deployment, nil
}

// singleDeployment refuses to pick a target when the selector matches more than
// one deployment, because the utility mutates whatever it returns.
func singleDeployment(raw []byte, namespace string) (resilienceDeployment, error) {
	var deployments deploymentObjectList
	if err := json.Unmarshal(raw, &deployments); err != nil {
		return resilienceDeployment{}, fmt.Errorf("parse deployments JSON: %w", err)
	}
	if len(deployments.Items) == 0 {
		return resilienceDeployment{}, nil
	}
	if len(deployments.Items) > 1 {
		names := make([]string, 0, len(deployments.Items))
		for _, item := range deployments.Items {
			names = append(names, strings.TrimSpace(item.Metadata.Name))
		}
		return resilienceDeployment{}, fmt.Errorf("%w: %s", errAmbiguousDeployment, strings.Join(names, ", "))
	}
	return deployments.Items[0].toResilienceDeployment(namespace), nil
}

func getDeploymentState(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner, deploymentName string) (resilienceDeployment, error) {
	namespace := kubernetesNamespace(options)
	raw, err := runner(ctx, "kubectl", "get", "deployment/"+deploymentName, "-n", namespace, "-o", "json")
	if err != nil {
		return resilienceDeployment{}, err
	}

	var object deploymentObject
	if err := json.Unmarshal(raw, &object); err != nil {
		return resilienceDeployment{}, fmt.Errorf("parse deployment JSON: %w", err)
	}
	observed := object.toResilienceDeployment(namespace)
	if observed.Name == "" {
		observed.Name = deploymentName
	}
	return observed, nil
}

// ---------------------------------------------------------------------------
// Evidence
// ---------------------------------------------------------------------------

type evidenceOutcome string

const (
	evidenceConfirmed  evidenceOutcome = "confirmed"
	evidenceNotReached evidenceOutcome = "not reached"
	evidenceStopped    evidenceOutcome = "stopped"
	evidenceTargetLost evidenceOutcome = "target lost"
)

// confirmation is the verdict of one observation: what was actually seen, what
// is still missing, and which evidence could not be collected at all.
type confirmation struct {
	OK       bool
	Evidence []string
	Pending  []string
	Limits   []string
	Fatal    error
}

type evidenceResult struct {
	Outcome  evidenceOutcome
	Evidence []string
	Pending  []string
	Limits   []string
	Elapsed  time.Duration
	Err      error
}

// awaitEvidence polls target-scoped observations taken strictly after the fault
// until confirm accepts one. A state recorded before the action can never
// satisfy it, so a stale healthy reading cannot close a scenario.
func awaitEvidence(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner, name string, timeout, interval time.Duration, action time.Time, confirm func(workloadObservation) confirmation) evidenceResult {
	deadline := time.Now().Add(timeout)
	result := evidenceResult{Outcome: evidenceNotReached, Pending: []string{"no observation was taken"}}

	for {
		observation, err := observeWorkload(ctx, options, runner, name)
		switch {
		case err != nil:
			result.Evidence = nil
			result.Pending = []string{"the workload could not be observed: " + err.Error()}
		case observation.At.Before(action):
			result.Evidence = nil
			result.Pending = []string{"the observation predates the fault and cannot confirm recovery"}
		default:
			verdict := confirm(observation)
			result.Evidence = verdict.Evidence
			result.Pending = verdict.Pending
			result.Limits = appendUnique(result.Limits, verdict.Limits...)
			result.Limits = appendUnique(result.Limits, observation.Limits...)

			if verdict.Fatal != nil {
				result.Outcome = evidenceTargetLost
				result.Err = verdict.Fatal
				result.Elapsed = time.Since(action)
				return result
			}
			if verdict.OK {
				result.Outcome = evidenceConfirmed
				result.Elapsed = time.Since(action)
				result.Evidence = append(result.Evidence, fmt.Sprintf("observed %s after the fault at %s", result.Elapsed.Round(time.Millisecond), observation.At.UTC().Format(time.RFC3339)))
				return result
			}
		}

		if ctxErr := ctx.Err(); ctxErr != nil {
			result.Outcome = evidenceStopped
			result.Pending = append(result.Pending, "observation stopped: "+ctxErr.Error())
			result.Elapsed = time.Since(action)
			return result
		}
		if time.Now().After(deadline) {
			result.Outcome = evidenceNotReached
			result.Pending = append(result.Pending, fmt.Sprintf("no confirmation within %s", timeout))
			result.Elapsed = time.Since(action)
			return result
		}

		timer := time.NewTimer(interval)
		select {
		case <-ctx.Done():
			timer.Stop()
			result.Outcome = evidenceStopped
			result.Pending = append(result.Pending, "observation stopped: "+ctx.Err().Error())
			result.Elapsed = time.Since(action)
			return result
		case <-timer.C:
		}
	}
}

// workloadSettled judges the target workload and the resources that belong to
// it. Pods and services of other workloads are not part of this verdict.
func workloadSettled(observation workloadObservation, desired int) confirmation {
	verdict := confirmation{OK: true}
	deployment := observation.Deployment

	if !deployment.ReplicasSet {
		verdict.OK = false
		verdict.Pending = append(verdict.Pending, "spec.replicas is not reported")
		return verdict
	}
	if deployment.GenerationKnown && deployment.ObservedGeneration < deployment.Generation {
		verdict.OK = false
		verdict.Pending = append(verdict.Pending, fmt.Sprintf("the controller observed generation %d of %d", deployment.ObservedGeneration, deployment.Generation))
	}
	if deployment.ReadyReplicas < desired {
		verdict.OK = false
		verdict.Pending = append(verdict.Pending, fmt.Sprintf("ready replicas %d of %d", deployment.ReadyReplicas, desired))
	}
	if deployment.AvailableReplicas < desired {
		verdict.OK = false
		verdict.Pending = append(verdict.Pending, fmt.Sprintf("available replicas %d of %d", deployment.AvailableReplicas, desired))
	}

	if observation.PodsKnown {
		ready := len(observation.readyPods())
		if ready < desired {
			verdict.OK = false
			verdict.Pending = append(verdict.Pending, fmt.Sprintf("ready pods owned by this workload %d of %d", ready, desired))
		} else {
			verdict.Evidence = append(verdict.Evidence, fmt.Sprintf("%d of %d pods owned by this workload are ready", ready, desired))
		}
	}
	for _, service := range observation.Services {
		if service.Endpoints == 0 {
			verdict.OK = false
			verdict.Pending = append(verdict.Pending, fmt.Sprintf("service/%s selecting this workload has no ready endpoints", service.Name))
			continue
		}
		verdict.Evidence = append(verdict.Evidence, fmt.Sprintf("service/%s selecting this workload has %d ready endpoints", service.Name, service.Endpoints))
	}

	if verdict.OK {
		verdict.Evidence = append(verdict.Evidence, fmt.Sprintf("deployment uid %s reports %d ready and %d available replicas", deployment.UID, deployment.ReadyReplicas, deployment.AvailableReplicas))
	}
	return verdict
}

// resiliencePreconditions re-reads the workload before every fault. A scenario
// is not run when the target changed or the workload is not healthy, so a
// failed scenario cannot cascade into the next fault.
func resiliencePreconditions(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner, baseline resilienceDeployment) (workloadObservation, string) {
	observation, err := observeWorkload(ctx, options, runner, baseline.Name)
	if err != nil {
		return workloadObservation{}, "the workload could not be observed before the fault: " + err.Error()
	}
	if !baseline.sameObject(observation.Deployment) {
		return observation, fmt.Sprintf("the target changed before the fault: observed uid %q instead of uid %q", observation.Deployment.UID, baseline.UID)
	}
	if !observation.Deployment.ReplicasSet || observation.Deployment.Replicas <= 0 {
		return observation, "the workload has no positive desired replica count"
	}
	if settled := workloadSettled(observation, observation.Deployment.Replicas); !settled.OK {
		return observation, "the workload was not healthy before the fault: " + strings.Join(settled.Pending, ", ")
	}
	return observation, ""
}

// ---------------------------------------------------------------------------
// Scenarios
// ---------------------------------------------------------------------------

func runRolloutRestartScenario(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner, target resilienceDeployment, timeout, interval time.Duration) domain.ResilienceTest {
	label := "deployment/" + target.Name
	before, reason := resiliencePreconditions(ctx, options, runner, target)
	if reason != "" {
		return notRunTest(restartTestName, label, reason)
	}

	baseline := before.Deployment
	knownPods := before.podUIDs()
	action := time.Now()
	if _, err := runner(ctx, "kubectl", "rollout", "restart", label, "-n", baseline.Namespace); err != nil {
		return newResilienceTest(restartTestName, label, CheckUnknown, "unknown result: rollout restart returned an error: "+err.Error(), 0)
	}

	result := awaitEvidence(ctx, options, runner, baseline.Name, timeout, interval, action, confirmRolloutRestart(baseline, knownPods, action))
	return evidenceTest(restartTestName, label, result, "the deployment completed a new rollout and became ready")
}

// confirmRolloutRestart ties the observation to this restart through the spec
// template annotation written by kubectl. Generation confirms controller
// progress; when generation is unavailable, every desired replica must instead
// be represented by a newly-created, ownership-verified Pod.
func confirmRolloutRestart(baseline resilienceDeployment, knownPods map[string]struct{}, action time.Time) func(workloadObservation) confirmation {
	return func(observation workloadObservation) confirmation {
		deployment := observation.Deployment
		if !baseline.sameObject(deployment) {
			return confirmation{Fatal: fmt.Errorf("%w: observed uid %q instead of uid %q", errTargetReplaced, deployment.UID, baseline.UID)}
		}

		verdict := confirmation{}
		if !deployment.ReplicasSet || deployment.Replicas != baseline.Replicas {
			verdict.Pending = append(verdict.Pending, fmt.Sprintf("spec.replicas changed from %d to %d during the restart", baseline.Replicas, deployment.Replicas))
			return verdict
		}
		if deployment.RestartedAtRaw == "" || !deployment.RestartedAtKnown {
			verdict.Limits = append(verdict.Limits, "the kubectl restart annotation is unavailable or invalid")
			verdict.Pending = append(verdict.Pending, "no valid restart annotation links the workload state to this action")
			return verdict
		}
		if deployment.RestartedAtRaw == baseline.RestartedAtRaw {
			verdict.Pending = append(verdict.Pending, "the kubectl restart annotation did not change")
			return verdict
		}
		if deployment.RestartedAt.Before(action.Truncate(time.Second)) {
			verdict.Pending = append(verdict.Pending, fmt.Sprintf("the restart annotation time %s predates this action", deployment.RestartedAt.UTC().Format(time.RFC3339Nano)))
			return verdict
		}
		verdict.Evidence = append(verdict.Evidence, fmt.Sprintf("restart annotation changed to %s for this action", deployment.RestartedAt.UTC().Format(time.RFC3339Nano)))

		switch {
		case baseline.GenerationKnown && deployment.GenerationKnown:
			if deployment.Generation <= baseline.Generation {
				verdict.Pending = append(verdict.Pending, fmt.Sprintf("the spec generation is still %d, so the restart is not visible yet", deployment.Generation))
				return verdict
			}
			if deployment.ObservedGeneration < deployment.Generation {
				verdict.Pending = append(verdict.Pending, fmt.Sprintf("the controller observed generation %d of %d", deployment.ObservedGeneration, deployment.Generation))
				return verdict
			}
			if deployment.UpdatedReplicas < baseline.Replicas {
				verdict.Pending = append(verdict.Pending, fmt.Sprintf("updated replicas %d of %d", deployment.UpdatedReplicas, baseline.Replicas))
				return verdict
			}
			verdict.Evidence = append(verdict.Evidence, fmt.Sprintf("generation moved from %d to %d and the controller reports %d updated replicas", baseline.Generation, deployment.Generation, deployment.UpdatedReplicas))
		case observation.PodsKnown:
			verdict.Limits = append(verdict.Limits, "metadata.generation is unavailable, so the restart is confirmed by pod replacement alone")
			replaced := 0
			missingCreationTime := 0
			for _, pod := range observation.readyPods() {
				if pod.UID == "" {
					continue
				}
				if _, existed := knownPods[pod.UID]; existed {
					continue
				}
				if pod.CreatedAt.IsZero() {
					missingCreationTime++
					continue
				}
				if pod.CreatedAt.Before(action.Truncate(time.Second)) {
					continue
				}
				replaced++
			}
			if missingCreationTime > 0 {
				verdict.Limits = append(verdict.Limits, fmt.Sprintf("%d candidate pods have no creation timestamp", missingCreationTime))
			}
			if replaced < baseline.Replicas {
				verdict.Pending = append(verdict.Pending, fmt.Sprintf("owned pods with a new uid and post-action creation time %d of %d", replaced, baseline.Replicas))
				return verdict
			}
			verdict.Evidence = append(verdict.Evidence, fmt.Sprintf("all %d ready pods were created after the restart", replaced))
		default:
			verdict.Limits = append(verdict.Limits, "neither generation nor pod evidence is available, so a restart cannot be confirmed")
			verdict.Pending = append(verdict.Pending, "no evidence links this observation to the restart")
			return verdict
		}

		settled := workloadSettled(observation, baseline.Replicas)
		verdict.Evidence = append(verdict.Evidence, settled.Evidence...)
		verdict.Pending = append(verdict.Pending, settled.Pending...)
		verdict.Limits = append(verdict.Limits, settled.Limits...)
		verdict.OK = settled.OK
		return verdict
	}
}

func runPodDeletionScenario(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner, target resilienceDeployment, timeout, interval time.Duration) domain.ResilienceTest {
	before, reason := resiliencePreconditions(ctx, options, runner, target)
	if reason != "" {
		return notRunTest(deleteTestName, "", reason)
	}
	if !before.PodsKnown {
		return notRunTest(deleteTestName, "", "pod-level evidence is unavailable, so a replacement could not be confirmed")
	}

	candidates := before.readyPods()
	if len(candidates) == 0 {
		return notRunTest(deleteTestName, "", "the workload has no ready pod to delete")
	}
	// Pods are sorted by name, so the choice is deterministic and reported.
	victim := candidates[0]
	if victim.UID == "" {
		return notRunTest(deleteTestName, "", "the selected pod has no uid, so its replacement could not be confirmed")
	}
	if victim.OwnerUID == "" {
		return notRunTest(deleteTestName, "pod/"+victim.Name, "the selected pod has no owner reference, so nothing would replace it")
	}

	label := "pod/" + victim.Name
	deleteOptionsPath, cleanup, err := createUIDDeleteOptionsFile(victim.UID)
	if err != nil {
		return newResilienceTest(deleteTestName, label, CheckFailed, "prepare uid-conditioned pod deletion: "+err.Error(), 0)
	}
	defer cleanup()

	action := time.Now()
	deleteURI := "/api/v1/namespaces/" + url.PathEscape(before.Deployment.Namespace) + "/pods/" + url.PathEscape(victim.Name)
	if _, err := runner(ctx, "kubectl", "delete", "--raw", deleteURI, "-f", deleteOptionsPath); err != nil {
		return newResilienceTest(deleteTestName, label, CheckUnknown, "unknown result: uid-conditioned pod deletion returned an error: "+err.Error(), 0)
	}

	result := awaitEvidence(ctx, options, runner, before.Deployment.Name, timeout, interval, action, confirmPodReplacement(before.Deployment, victim, before.podUIDs(), action))
	return evidenceTest(deleteTestName, label, result, "the deleted pod was replaced under the same owner and the workload became ready")
}

type podDeleteOptions struct {
	APIVersion    string `json:"apiVersion"`
	Kind          string `json:"kind"`
	Preconditions struct {
		UID string `json:"uid"`
	} `json:"preconditions"`
}

// createUIDDeleteOptionsFile prepares the body consumed by `kubectl delete
// --raw`. Kubernetes evaluates the UID precondition atomically with deletion,
// so a Pod recreated under the same name cannot be deleted by this scenario.
func createUIDDeleteOptionsFile(uid string) (string, func(), error) {
	options := podDeleteOptions{APIVersion: "v1", Kind: "DeleteOptions"}
	options.Preconditions.UID = uid
	raw, err := json.Marshal(options)
	if err != nil {
		return "", nil, err
	}

	file, err := os.CreateTemp("", "pipeline-tool-delete-options-*.json")
	if err != nil {
		return "", nil, err
	}
	path := file.Name()
	cleanup := func() { _ = os.Remove(path) }
	if _, err := file.Write(raw); err != nil {
		_ = file.Close()
		cleanup()
		return "", nil, err
	}
	if err := file.Close(); err != nil {
		cleanup()
		return "", nil, err
	}
	return path, cleanup, nil
}

// confirmPodReplacement requires the original pod to be gone and a ready pod
// that did not exist before the fault, carries a different uid and shares an
// owner with the deleted pod to have taken its place. A sibling that merely
// survived the deletion is not a replacement.
func confirmPodReplacement(baseline resilienceDeployment, deleted resiliencePod, knownPods map[string]struct{}, action time.Time) func(workloadObservation) confirmation {
	return func(observation workloadObservation) confirmation {
		deployment := observation.Deployment
		if !baseline.sameObject(deployment) {
			return confirmation{Fatal: fmt.Errorf("%w: observed uid %q instead of uid %q", errTargetReplaced, deployment.UID, baseline.UID)}
		}

		verdict := confirmation{}
		if !observation.PodsKnown {
			verdict.Limits = append(verdict.Limits, "pod-level evidence is unavailable, so a replacement cannot be confirmed")
			verdict.Pending = append(verdict.Pending, "no pod observation is available")
			return verdict
		}
		if original, present := observation.podByUID(deleted.UID); present {
			state := "present"
			if original.Deleting {
				state = "still terminating"
			}
			verdict.Pending = append(verdict.Pending, fmt.Sprintf("the original pod/%s uid %s is %s", original.Name, original.UID, state))
			return verdict
		}

		replacement, found := resiliencePod{}, false
		missingCreationTime := 0
		for _, pod := range observation.Pods {
			if pod.UID == "" || pod.UID == deleted.UID || !pod.Ready || pod.Deleting {
				continue
			}
			if _, existed := knownPods[pod.UID]; existed {
				continue
			}
			if !pod.sharesOwner(deleted) {
				continue
			}
			if pod.CreatedAt.IsZero() {
				missingCreationTime++
				continue
			}
			if pod.CreatedAt.Before(action.Truncate(time.Second)) {
				continue
			}
			replacement, found = pod, true
			break
		}
		if !found {
			if missingCreationTime > 0 {
				verdict.Limits = append(verdict.Limits, fmt.Sprintf("%d replacement candidates have no creation timestamp", missingCreationTime))
			}
			verdict.Pending = append(verdict.Pending, "no ready owned pod with a different uid and a post-action creation time was observed")
			return verdict
		}

		verdict.Evidence = append(verdict.Evidence, fmt.Sprintf("pod/%s uid %s was created after the deletion of pod/%s uid %s under ReplicaSet uid %s owned by the deployment", replacement.Name, replacement.UID, deleted.Name, deleted.UID, replacement.OwnerUID))

		settled := workloadSettled(observation, deployment.Replicas)
		verdict.Evidence = append(verdict.Evidence, settled.Evidence...)
		verdict.Pending = append(verdict.Pending, settled.Pending...)
		verdict.Limits = append(verdict.Limits, settled.Limits...)
		verdict.OK = settled.OK
		return verdict
	}
}

func runScaleFailureTest(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner, target resilienceDeployment, timeout, interval time.Duration) domain.ResilienceTest {
	if target.Name == "" {
		return notRunTest(scaleTestName, "", "no deployment found for selector")
	}

	label := "deployment/" + target.Name
	if reason := scaleTestPreflight(target); reason != "" {
		return notRunTest(scaleTestName, label, reason)
	}
	before, reason := resiliencePreconditions(ctx, options, runner, target)
	if reason != "" {
		return notRunTest(scaleTestName, label, reason)
	}

	baseline := before.Deployment
	if reason := scaleTestPreflight(baseline); reason != "" {
		return notRunTest(scaleTestName, label, reason)
	}

	if scaleErr := patchDeploymentReplicas(ctx, runner, baseline, 0); scaleErr != nil {
		// The command failed, but it may still have reached the API server, so the
		// workload state is unknown and cleanup has to run anyway.
		restoreErr := restoreDeploymentReplicas(ctx, options, runner, baseline)
		return scaleFailureResult(label, baseline, CheckUnknown, fmt.Errorf("scale down returned an error and its result is unknown: %w", scaleErr), restoreErr)
	}

	if waitErr := waitForKubernetesScaleDown(ctx, options, runner, baseline, timeout, interval); waitErr != nil {
		restoreErr := restoreDeploymentReplicas(ctx, options, runner, baseline)
		status := CheckFailed
		if errors.Is(waitErr, context.Canceled) || errors.Is(waitErr, context.DeadlineExceeded) || errors.Is(waitErr, errTargetReplaced) || restoreErr != nil {
			status = CheckUnknown
		}
		return scaleFailureResult(label, baseline, status, waitErr, restoreErr)
	}

	action := time.Now()
	if restoreErr := restoreDeploymentReplicas(ctx, options, runner, baseline); restoreErr != nil {
		return scaleFailureResult(label, baseline, CheckUnknown, nil, restoreErr)
	}

	result := awaitEvidence(ctx, options, runner, baseline.Name, timeout, interval, action, confirmScaleRestore(baseline))
	test := evidenceTest(scaleTestName, label, result, fmt.Sprintf("the deployment was scaled to zero and restored to %d ready replicas", baseline.Replicas))
	if test.Status != CheckPassed {
		test.Message += fmt.Sprintf("; the restore to %d replicas was issued, verify %s in namespace %s", baseline.Replicas, label, baseline.Namespace)
	}
	return test
}

// confirmScaleRestore requires the recorded replica count to be back on the very
// object that was scaled down, and that object to be ready again.
func confirmScaleRestore(baseline resilienceDeployment) func(workloadObservation) confirmation {
	return func(observation workloadObservation) confirmation {
		deployment := observation.Deployment
		if !baseline.sameObject(deployment) {
			return confirmation{Fatal: fmt.Errorf("%w: observed uid %q instead of uid %q", errTargetReplaced, deployment.UID, baseline.UID)}
		}

		verdict := confirmation{}
		if !deployment.ReplicasSet || deployment.Replicas != baseline.Replicas {
			verdict.Pending = append(verdict.Pending, fmt.Sprintf("spec.replicas is %d, expected %d", deployment.Replicas, baseline.Replicas))
			return verdict
		}
		verdict.Evidence = append(verdict.Evidence, fmt.Sprintf("spec.replicas is back at %d on uid %s", deployment.Replicas, deployment.UID))

		settled := workloadSettled(observation, baseline.Replicas)
		verdict.Evidence = append(verdict.Evidence, settled.Evidence...)
		verdict.Pending = append(verdict.Pending, settled.Pending...)
		verdict.Limits = append(verdict.Limits, settled.Limits...)
		verdict.OK = settled.OK
		return verdict
	}
}

// scaleTestPreflight refuses to start a scale-down that could not be undone
// afterwards. It returns an empty string when the scenario is safe to run.
func scaleTestPreflight(target resilienceDeployment) string {
	switch {
	case !target.identified():
		return errTargetUnidentified.Error() + ", so a scale-down that cannot be verified on restore is refused"
	case !target.ReplicasSet:
		return errReplicasUnknown.Error()
	case target.Replicas < 0:
		return fmt.Sprintf("unexpected replica count %d", target.Replicas)
	case target.Replicas == 0:
		return "the deployment is already scaled to zero, so its original replica count is left untouched"
	default:
		return ""
	}
}

type deploymentJSONPatchOperation struct {
	Op    string `json:"op"`
	Path  string `json:"path"`
	Value any    `json:"value"`
}

// patchDeploymentReplicas changes replicas with a server-side UID test in the
// same JSON Patch. The API server therefore cannot apply the replica change to
// a replacement object that reused the deployment name.
func patchDeploymentReplicas(ctx context.Context, runner kubernetesCommandRunner, target resilienceDeployment, replicas int) error {
	if !target.identified() {
		return errTargetUnidentified
	}
	if !target.ReplicasSet {
		return errReplicasUnknown
	}
	patch := []deploymentJSONPatchOperation{
		{Op: "test", Path: "/metadata/uid", Value: target.UID},
		{Op: "replace", Path: "/spec/replicas", Value: replicas},
	}
	raw, err := json.Marshal(patch)
	if err != nil {
		return fmt.Errorf("encode deployment replica patch: %w", err)
	}
	if _, err := runner(ctx, "kubectl", "patch", "deployment/"+target.Name, "-n", target.Namespace, "--type=json", "-p", string(raw)); err != nil {
		return fmt.Errorf("patch deployment/%s replicas to %d with uid precondition: %w", target.Name, replicas, err)
	}
	return nil
}

// restoreDeploymentReplicas returns the deployment to its recorded replica
// count. It runs on its own bounded context so cleanup still executes after the
// caller context was cancelled. The JSON Patch applies the identity test and
// replica update atomically.
func restoreDeploymentReplicas(ctx context.Context, _ domain.KubernetesOptions, runner kubernetesCommandRunner, target resilienceDeployment) error {
	if !target.identified() {
		return errTargetUnidentified
	}
	if !target.ReplicasSet {
		return errReplicasUnknown
	}

	cleanupCtx, cancel := context.WithTimeout(context.WithoutCancel(ctx), resilienceCleanupTimeout)
	defer cancel()
	if err := patchDeploymentReplicas(cleanupCtx, runner, target, target.Replicas); err != nil {
		return fmt.Errorf("restore deployment/%s to %d replicas: %w", target.Name, target.Replicas, err)
	}
	return nil
}

// scaleFailureResult reports the original failure, the restore outcome and the
// resulting workload state together, so none of them is dropped.
func scaleFailureResult(label string, target resilienceDeployment, status string, cause, restoreErr error) domain.ResilienceTest {
	var parts []string
	if cause != nil {
		parts = append(parts, cause.Error())
	}
	if restoreErr != nil {
		parts = append(parts, fmt.Sprintf("restore to %d replicas failed: %v", target.Replicas, restoreErr))
		parts = append(parts, fmt.Sprintf("workload may be left scaled down, verify %s in namespace %s", label, target.Namespace))
	} else {
		parts = append(parts, fmt.Sprintf("restore patch to %d replicas was accepted; readiness was not confirmed", target.Replicas))
	}
	if len(parts) == 0 {
		parts = append(parts, "scale test failed without a reported reason")
	}
	return newResilienceTest(scaleTestName, label, status, strings.Join(parts, "; "), 0)
}

func waitForKubernetesScaleDown(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner, target resilienceDeployment, timeout, interval time.Duration) error {
	deadline := time.Now().Add(timeout)
	for {
		observed, err := getDeploymentState(ctx, options, runner, target.Name)
		if err != nil {
			return fmt.Errorf("collect scale-down deployment state: %w", err)
		}
		if !target.sameObject(observed) {
			return fmt.Errorf("%w: observed %s/%s uid %q instead of uid %q", errTargetReplaced, observed.Namespace, observed.Name, observed.UID, target.UID)
		}
		if observed.ReplicasSet && observed.Replicas == 0 && observed.AvailableReplicas == 0 {
			return nil
		}
		if time.Now().After(deadline) {
			return fmt.Errorf("workload did not scale down within %s", timeout)
		}

		timer := time.NewTimer(interval)
		select {
		case <-ctx.Done():
			timer.Stop()
			return ctx.Err()
		case <-timer.C:
		}
	}
}

// ---------------------------------------------------------------------------
// Reporting
// ---------------------------------------------------------------------------

// evidenceTest turns an evidence result into a report entry. Only a confirmed
// observation is a success, and only a confirmed observation carries a recovery
// time, because an unconfirmed duration measures nothing.
func evidenceTest(name, label string, result evidenceResult, successMessage string) domain.ResilienceTest {
	test := newResilienceTest(name, label, CheckFailed, "", 0)
	test.Evidence = result.Evidence
	test.EvidenceLimits = result.Limits

	switch result.Outcome {
	case evidenceConfirmed:
		test.Status = CheckPassed
		test.Message = successMessage
		test.RecoverySeconds = result.Elapsed.Seconds()
	case evidenceTargetLost:
		test.Status = CheckUnknown
		test.Message = "unknown result: " + result.Err.Error()
	case evidenceStopped:
		test.Status = CheckUnknown
		test.Message = "unknown result: the fault was injected but the observation did not finish: " + strings.Join(result.Pending, "; ")
	default:
		test.Message = "recovery was not confirmed: " + strings.Join(result.Pending, "; ")
	}
	return test
}

// notRunTest reports a scenario that was deliberately not executed. It is never
// a success, because nothing was verified.
func notRunTest(name, label, reason string) domain.ResilienceTest {
	return newResilienceTest(name, label, CheckNotRun, "scenario not run: "+reason, 0)
}

func newResilienceTest(name, target, status, message string, recoverySeconds float64) domain.ResilienceTest {
	return domain.ResilienceTest{
		Name:            name,
		Target:          target,
		Status:          status,
		Message:         message,
		RecoverySeconds: recoverySeconds,
	}
}

func addResilienceTestResult(report *domain.ResilienceReport, test domain.ResilienceTest) {
	report.Tests = append(report.Tests, test)
}

func addResilienceTest(report *domain.ResilienceReport, name, target, status, message string, recoverySeconds float64) {
	addResilienceTestResult(report, newResilienceTest(name, target, status, message, recoverySeconds))
}

func appendUnique(existing []string, values ...string) []string {
	for _, value := range values {
		found := false
		for _, current := range existing {
			if current == value {
				found = true
				break
			}
		}
		if !found {
			existing = append(existing, value)
		}
	}
	return existing
}
