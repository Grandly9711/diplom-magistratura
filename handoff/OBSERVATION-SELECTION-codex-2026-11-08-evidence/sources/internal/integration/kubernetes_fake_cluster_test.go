package integration

import (
	"context"
	"encoding/json"
	"fmt"
	"net/url"
	"os"
	"strings"
	"time"

	"pipeline-tool/internal/domain"
)

// fakeCluster models the small part of a cluster the resilience utility reads
// and mutates. It serves kubectl JSON from in-memory state and applies the
// mutations a cooperative cluster would apply, so tests can describe the cluster
// instead of hand-writing JSON per command.
type fakeCluster struct {
	namespace        string
	name             string
	uid              string
	generation       int64
	generationSet    bool
	observedGen      int64
	replicas         int
	replicasSet      bool
	ready            int
	updated          int
	available        int
	matchLabels      map[string]string
	matchExpressions []map[string]any
	containers       []string
	restartedAt      string
	replicaSets      []fakeReplicaSet
	pods             []fakePod
	services         []fakeService
	nextUID          int

	commands []string

	// onCommand intercepts a kubectl invocation before the default behaviour.
	// The third result reports whether the command was handled.
	onCommand func(c *fakeCluster, line string) ([]byte, error, bool)
}

type fakePod struct {
	name      string
	uid       string
	ownerUID  string
	createdAt time.Time
	ready     bool
	phase     string
	deleting  bool
	labels    map[string]string
}

type fakeReplicaSet struct {
	name          string
	uid           string
	deploymentUID string
	controller    bool
}

type fakeService struct {
	name      string
	selector  map[string]string
	endpoints int
	// pinned keeps the endpoint count fixed across mutations, so a test can hold
	// a related service broken while the workload itself recovers.
	pinned bool
}

const fakeOwnerUID = "uid-rs-1"

// healthyCluster is a two replica deployment with two ready pods and one
// service that selects them.
func healthyCluster() *fakeCluster {
	labels := map[string]string{"app": "api"}
	createdAt := time.Now().Add(-time.Hour).UTC()
	return &fakeCluster{
		namespace:     "demo",
		name:          "api",
		uid:           "uid-api-1",
		generation:    4,
		generationSet: true,
		observedGen:   4,
		replicas:      2,
		replicasSet:   true,
		ready:         2,
		updated:       2,
		available:     2,
		matchLabels:   labels,
		containers:    []string{"application"},
		replicaSets: []fakeReplicaSet{
			{name: "api-rs", uid: fakeOwnerUID, deploymentUID: "uid-api-1", controller: true},
		},
		pods: []fakePod{
			{name: "api-1", uid: "uid-pod-1", ownerUID: fakeOwnerUID, createdAt: createdAt, ready: true, phase: "Running", labels: labels},
			{name: "api-2", uid: "uid-pod-2", ownerUID: fakeOwnerUID, createdAt: createdAt, ready: true, phase: "Running", labels: labels},
		},
		services: []fakeService{{name: "api", selector: labels, endpoints: 2}},
	}
}

func (c *fakeCluster) options() domain.KubernetesOptions {
	return domain.KubernetesOptions{
		Namespace: c.namespace,
		Workload:  c.name,
		Container: "application",
		Selector:  "app=api",
	}
}

func (c *fakeCluster) target() resilienceDeployment {
	deployment, err := singleDeployment(c.deploymentListJSON(), c.namespace)
	if err != nil {
		panic(err)
	}
	return deployment
}

func (c *fakeCluster) freshUID(prefix string) string {
	c.nextUID++
	return prefix + "-" + string(rune('a'+c.nextUID-1))
}

func (c *fakeCluster) templateLabels() map[string]string {
	if len(c.matchLabels) > 0 {
		return c.matchLabels
	}
	return map[string]string{"app": "api"}
}

func (c *fakeCluster) deploymentJSON() []byte {
	metadata := map[string]any{"name": c.name, "namespace": c.namespace}
	if c.uid != "" {
		metadata["uid"] = c.uid
	}
	if c.generationSet {
		metadata["generation"] = c.generation
	}

	templateMetadata := map[string]any{"labels": c.templateLabels()}
	if c.restartedAt != "" {
		templateMetadata["annotations"] = map[string]any{kubectlRestartedAtAnnotation: c.restartedAt}
	}
	containers := make([]map[string]any, 0, len(c.containers))
	for _, name := range c.containers {
		containers = append(containers, map[string]any{"name": name})
	}
	spec := map[string]any{
		"template": map[string]any{
			"metadata": templateMetadata,
			"spec":     map[string]any{"containers": containers},
		},
	}
	if c.replicasSet {
		spec["replicas"] = c.replicas
	}
	if len(c.matchLabels) > 0 || len(c.matchExpressions) > 0 {
		selector := map[string]any{}
		if len(c.matchLabels) > 0 {
			selector["matchLabels"] = c.matchLabels
		}
		if len(c.matchExpressions) > 0 {
			selector["matchExpressions"] = c.matchExpressions
		}
		spec["selector"] = selector
	}

	raw, err := json.Marshal(map[string]any{
		"metadata": metadata,
		"spec":     spec,
		"status": map[string]any{
			"replicas":           c.ready,
			"readyReplicas":      c.ready,
			"updatedReplicas":    c.updated,
			"availableReplicas":  c.available,
			"observedGeneration": c.observedGen,
		},
	})
	if err != nil {
		panic(err)
	}
	return raw
}

func (c *fakeCluster) deploymentListJSON() []byte {
	var deployment any
	if err := json.Unmarshal(c.deploymentJSON(), &deployment); err != nil {
		panic(err)
	}
	raw, err := json.Marshal(map[string]any{"items": []any{deployment}})
	if err != nil {
		panic(err)
	}
	return raw
}

func (c *fakeCluster) replicaSetsJSON() []byte {
	items := make([]any, 0, len(c.replicaSets))
	for _, replicaSet := range c.replicaSets {
		metadata := map[string]any{"name": replicaSet.name}
		if replicaSet.uid != "" {
			metadata["uid"] = replicaSet.uid
		}
		if replicaSet.deploymentUID != "" {
			metadata["ownerReferences"] = []any{map[string]any{
				"kind":       "Deployment",
				"name":       c.name,
				"uid":        replicaSet.deploymentUID,
				"controller": replicaSet.controller,
			}}
		}
		items = append(items, map[string]any{"metadata": metadata})
	}
	raw, err := json.Marshal(map[string]any{"items": items})
	if err != nil {
		panic(err)
	}
	return raw
}

func (c *fakeCluster) podsJSON(selector string) []byte {
	wanted := parseTestSelector(selector)
	items := []any{}
	for _, pod := range c.pods {
		if !labelsContain(pod.labels, wanted) {
			continue
		}
		metadata := map[string]any{"name": pod.name}
		if pod.uid != "" {
			metadata["uid"] = pod.uid
		}
		if pod.ownerUID != "" {
			metadata["ownerReferences"] = []any{map[string]any{
				"kind":       "ReplicaSet",
				"name":       "api-rs",
				"uid":        pod.ownerUID,
				"controller": true,
			}}
		}
		if !pod.createdAt.IsZero() {
			metadata["creationTimestamp"] = pod.createdAt.UTC().Format(time.RFC3339Nano)
		}
		if pod.deleting {
			metadata["deletionTimestamp"] = "2026-09-07T10:00:00Z"
		}
		readyStatus := "False"
		if pod.ready {
			readyStatus = "True"
		}
		phase := pod.phase
		if phase == "" {
			phase = "Running"
		}
		items = append(items, map[string]any{
			"metadata": metadata,
			"status": map[string]any{
				"phase":      phase,
				"conditions": []any{map[string]any{"type": "Ready", "status": readyStatus}},
			},
		})
	}
	raw, err := json.Marshal(map[string]any{"items": items})
	if err != nil {
		panic(err)
	}
	return raw
}

func (c *fakeCluster) servicesJSON() []byte {
	items := []any{}
	for _, service := range c.services {
		items = append(items, map[string]any{
			"metadata": map[string]any{"name": service.name},
			"spec": map[string]any{
				"type":      "ClusterIP",
				"clusterIP": "10.0.0.1",
				"selector":  service.selector,
			},
		})
	}
	raw, err := json.Marshal(map[string]any{"items": items})
	if err != nil {
		panic(err)
	}
	return raw
}

func (c *fakeCluster) endpointsJSON() []byte {
	items := []any{}
	for _, service := range c.services {
		addresses := []any{}
		for i := 0; i < service.endpoints; i++ {
			addresses = append(addresses, map[string]any{"ip": "10.1.0.1"})
		}
		items = append(items, map[string]any{
			"metadata": map[string]any{"name": service.name},
			"subsets":  []any{map[string]any{"addresses": addresses}},
		})
	}
	raw, err := json.Marshal(map[string]any{"items": items})
	if err != nil {
		panic(err)
	}
	return raw
}

// applyRolloutRestart mimics a controller that rolls every pod and reports the
// new generation as observed.
func (c *fakeCluster) applyRolloutRestart() {
	now := time.Now().UTC()
	c.restartedAt = now.Format(time.RFC3339Nano)
	c.generation++
	c.observedGen = c.generation
	labels := c.templateLabels()
	pods := c.foreignPods()
	replicaSetUID := c.freshUID("uid-rs-new")
	c.replicaSets = append(c.replicaSets, fakeReplicaSet{
		name:          "api-rs-new",
		uid:           replicaSetUID,
		deploymentUID: c.uid,
		controller:    true,
	})
	for i := 0; i < c.replicas; i++ {
		pods = append(pods, fakePod{
			name:      "api-r" + string(rune('1'+i)),
			uid:       c.freshUID("uid-pod-new"),
			ownerUID:  replicaSetUID,
			createdAt: now,
			ready:     true,
			phase:     "Running",
			labels:    labels,
		})
	}
	c.pods = pods
	c.ready = c.replicas
	c.updated = c.replicas
	c.available = c.replicas
	c.setServiceEndpoints(c.replicas)
}

func (c *fakeCluster) applyPodDelete(name string) {
	remaining := make([]fakePod, 0, len(c.pods))
	var deleted *fakePod
	for i := range c.pods {
		if c.pods[i].name == name {
			deleted = &c.pods[i]
			continue
		}
		remaining = append(remaining, c.pods[i])
	}
	if deleted == nil {
		return
	}
	remaining = append(remaining, fakePod{
		name:      deleted.name + "-new",
		uid:       c.freshUID("uid-pod-replacement"),
		ownerUID:  deleted.ownerUID,
		createdAt: time.Now().UTC(),
		ready:     true,
		phase:     "Running",
		labels:    deleted.labels,
	})
	c.pods = remaining
}

func (c *fakeCluster) applyScale(replicas int) {
	c.replicas = replicas
	c.replicasSet = true
	c.generation++
	c.observedGen = c.generation
	c.ready = replicas
	c.updated = replicas
	c.available = replicas

	labels := c.templateLabels()
	pods := c.foreignPods()
	ownerUID := c.activeReplicaSetUID()
	for i := 0; i < replicas; i++ {
		pods = append(pods, fakePod{
			name:      "api-s" + string(rune('1'+i)),
			uid:       c.freshUID("uid-pod-scaled"),
			ownerUID:  ownerUID,
			createdAt: time.Now().UTC(),
			ready:     true,
			phase:     "Running",
			labels:    labels,
		})
	}
	c.pods = pods
	c.setServiceEndpoints(replicas)
}

// foreignPods returns the pods that do not belong to this workload. They
// survive every mutation so tests can prove they never decide the outcome.
func (c *fakeCluster) foreignPods() []fakePod {
	var others []fakePod
	for _, pod := range c.pods {
		if !c.ownsReplicaSet(pod.ownerUID) {
			others = append(others, pod)
		}
	}
	return others
}

func (c *fakeCluster) ownsReplicaSet(uid string) bool {
	if uid == "" {
		return false
	}
	for _, replicaSet := range c.replicaSets {
		if replicaSet.uid == uid && replicaSet.deploymentUID == c.uid && replicaSet.controller {
			return true
		}
	}
	return false
}

func (c *fakeCluster) activeReplicaSetUID() string {
	for i := len(c.replicaSets) - 1; i >= 0; i-- {
		if c.ownsReplicaSet(c.replicaSets[i].uid) {
			return c.replicaSets[i].uid
		}
	}
	return ""
}

func (c *fakeCluster) setServiceEndpoints(count int) {
	for i := range c.services {
		if c.services[i].pinned {
			continue
		}
		if labelsContain(c.templateLabels(), c.services[i].selector) {
			c.services[i].endpoints = count
		}
	}
}

func (c *fakeCluster) runner() kubernetesCommandRunner {
	return func(ctx context.Context, name string, args ...string) ([]byte, error) {
		// exec.CommandContext refuses to start once the context is done.
		if err := ctx.Err(); err != nil {
			return nil, err
		}
		line := strings.Join(args, " ")
		c.commands = append(c.commands, strings.TrimSpace(name+" "+line))

		if c.onCommand != nil {
			if out, err, handled := c.onCommand(c, line); handled {
				return out, err
			}
		}

		switch {
		case strings.HasPrefix(line, "get deployment/"):
			return c.deploymentJSON(), nil
		case strings.HasPrefix(line, "get deploy"):
			return c.deploymentListJSON(), nil
		case strings.HasPrefix(line, "get replicasets"):
			return c.replicaSetsJSON(), nil
		case strings.HasPrefix(line, "get pods"):
			return c.podsJSON(flagValue(args, "-l")), nil
		case strings.HasPrefix(line, "get svc"):
			return c.servicesJSON(), nil
		case strings.HasPrefix(line, "get endpoints"):
			return c.endpointsJSON(), nil
		case strings.HasPrefix(line, "rollout restart"):
			c.applyRolloutRestart()
		case strings.HasPrefix(line, "delete --raw"):
			return c.applyUIDDelete(args)
		case strings.HasPrefix(line, "patch deployment/"):
			return c.applyReplicaPatch(args)
		}
		return []byte("ok"), nil
	}
}

func (c *fakeCluster) applyUIDDelete(args []string) ([]byte, error) {
	if len(args) < 3 || args[0] != "delete" || args[1] != "--raw" {
		return nil, fmt.Errorf("unexpected raw delete arguments: %v", args)
	}
	parts := strings.Split(strings.TrimRight(args[2], "/"), "/")
	if len(parts) == 0 {
		return nil, fmt.Errorf("pod name is missing from raw delete URI")
	}
	podName, err := url.PathUnescape(parts[len(parts)-1])
	if err != nil {
		return nil, fmt.Errorf("decode pod name: %w", err)
	}
	filePath := flagValue(args, "-f")
	raw, err := os.ReadFile(filePath)
	if err != nil {
		return nil, fmt.Errorf("read delete options: %w", err)
	}
	var options podDeleteOptions
	if err := json.Unmarshal(raw, &options); err != nil {
		return nil, fmt.Errorf("decode delete options: %w", err)
	}
	for _, pod := range c.pods {
		if pod.name != podName {
			continue
		}
		if pod.uid != options.Preconditions.UID {
			return nil, fmt.Errorf("uid precondition failed: pod has %q, request has %q", pod.uid, options.Preconditions.UID)
		}
		c.applyPodDelete(podName)
		return []byte("ok"), nil
	}
	return nil, fmt.Errorf("pod/%s was not found", podName)
}

func (c *fakeCluster) applyReplicaPatch(args []string) ([]byte, error) {
	rawPatch := flagValue(args, "-p")
	var patch []deploymentJSONPatchOperation
	if err := json.Unmarshal([]byte(rawPatch), &patch); err != nil {
		return nil, fmt.Errorf("decode replica patch: %w", err)
	}
	if len(patch) != 2 || patch[0].Op != "test" || patch[0].Path != "/metadata/uid" || patch[0].Value != c.uid {
		return nil, fmt.Errorf("deployment uid precondition failed")
	}
	if patch[1].Op != "replace" || patch[1].Path != "/spec/replicas" {
		return nil, fmt.Errorf("unexpected replica patch: %#v", patch)
	}
	value, ok := patch[1].Value.(float64)
	if !ok || value < 0 || value != float64(int(value)) {
		return nil, fmt.Errorf("invalid replica value: %#v", patch[1].Value)
	}
	c.applyScale(int(value))
	return []byte("ok"), nil
}

func (c *fakeCluster) issued(command string) bool {
	for _, seen := range c.commands {
		if seen == command {
			return true
		}
	}
	return false
}

func (c *fakeCluster) issuedAny(fragment string) bool {
	for _, seen := range c.commands {
		if strings.Contains(seen, fragment) {
			return true
		}
	}
	return false
}

func (c *fakeCluster) issuedReplicaPatch(replicas int) bool {
	for _, seen := range c.commands {
		if linePatchesReplicas(strings.TrimPrefix(seen, "kubectl "), replicas) {
			return true
		}
	}
	return false
}

func linePatchesReplicas(line string, replicas int) bool {
	needle := fmt.Sprintf(`"path":"/spec/replicas","value":%d`, replicas)
	return strings.HasPrefix(line, "patch deployment/") && strings.Contains(line, needle)
}

func flagValue(args []string, flag string) string {
	for i, arg := range args {
		if arg == flag && i+1 < len(args) {
			return args[i+1]
		}
	}
	return ""
}

func replicasFromLine(line string) int {
	for _, field := range strings.Fields(line) {
		if !strings.HasPrefix(field, "--replicas=") {
			continue
		}
		value := strings.TrimPrefix(field, "--replicas=")
		count := 0
		for _, char := range value {
			if char < '0' || char > '9' {
				return 0
			}
			count = count*10 + int(char-'0')
		}
		return count
	}
	return 0
}

func parseTestSelector(selector string) map[string]string {
	wanted := map[string]string{}
	for _, part := range strings.Split(selector, ",") {
		key, value, found := strings.Cut(strings.TrimSpace(part), "=")
		if !found {
			continue
		}
		wanted[key] = value
	}
	return wanted
}

func labelsContain(labels, wanted map[string]string) bool {
	for key, value := range wanted {
		if labels[key] != value {
			return false
		}
	}
	return true
}
