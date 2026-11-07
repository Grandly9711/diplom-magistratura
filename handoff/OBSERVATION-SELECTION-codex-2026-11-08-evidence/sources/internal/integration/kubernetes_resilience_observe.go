package integration

import (
	"context"
	"encoding/json"
	"fmt"
	"sort"
	"strings"
	"time"

	"pipeline-tool/internal/domain"
)

// workloadObservation is a target-scoped read of the deployment under test and
// of the resources that belong to it. Resources that merely share the namespace
// are deliberately excluded, so an unrelated broken workload cannot decide the
// outcome of this experiment.
type workloadObservation struct {
	At         time.Time
	Deployment resilienceDeployment
	Pods       []resiliencePod
	Services   []resilienceService
	PodsKnown  bool
	Limits     []string
}

type resiliencePod struct {
	Name      string
	UID       string
	Phase     string
	Ready     bool
	Deleting  bool
	OwnerUID  string
	CreatedAt time.Time
}

type resilienceService struct {
	Name      string
	Endpoints int
}

func (o *workloadObservation) addLimit(limit string) {
	o.Limits = append(o.Limits, limit)
}

// podByUID returns the observed pod with the given UID.
func (o workloadObservation) podByUID(uid string) (resiliencePod, bool) {
	for _, pod := range o.Pods {
		if pod.UID != "" && pod.UID == uid {
			return pod, true
		}
	}
	return resiliencePod{}, false
}

func (o workloadObservation) podUIDs() map[string]struct{} {
	uids := make(map[string]struct{}, len(o.Pods))
	for _, pod := range o.Pods {
		if pod.UID != "" {
			uids[pod.UID] = struct{}{}
		}
	}
	return uids
}

// readyPods returns the pods that are Ready and not terminating.
func (o workloadObservation) readyPods() []resiliencePod {
	var ready []resiliencePod
	for _, pod := range o.Pods {
		if pod.Ready && !pod.Deleting {
			ready = append(ready, pod)
		}
	}
	return ready
}

func (p resiliencePod) sharesOwner(other resiliencePod) bool {
	return p.OwnerUID != "" && p.OwnerUID == other.OwnerUID
}

type ownerReference struct {
	Kind       string `json:"kind"`
	Name       string `json:"name"`
	UID        string `json:"uid"`
	Controller bool   `json:"controller"`
}

func (r ownerReference) controllerUID(kind string) string {
	if !r.Controller || !strings.EqualFold(strings.TrimSpace(r.Kind), kind) {
		return ""
	}
	return strings.TrimSpace(r.UID)
}

type podObject struct {
	Metadata struct {
		Name              string           `json:"name"`
		UID               string           `json:"uid"`
		CreationTimestamp string           `json:"creationTimestamp"`
		DeletionTimestamp string           `json:"deletionTimestamp"`
		OwnerReferences   []ownerReference `json:"ownerReferences"`
	} `json:"metadata"`
	Status struct {
		Phase      string `json:"phase"`
		Conditions []struct {
			Type   string `json:"type"`
			Status string `json:"status"`
		} `json:"conditions"`
	} `json:"status"`
}

type podObjectList struct {
	Items []podObject `json:"items"`
}

type replicaSetObject struct {
	Metadata struct {
		Name            string           `json:"name"`
		UID             string           `json:"uid"`
		OwnerReferences []ownerReference `json:"ownerReferences"`
	} `json:"metadata"`
}

type replicaSetObjectList struct {
	Items []replicaSetObject `json:"items"`
}

type serviceObject struct {
	Metadata struct {
		Name string `json:"name"`
	} `json:"metadata"`
	Spec struct {
		Type      string            `json:"type"`
		ClusterIP string            `json:"clusterIP"`
		Selector  map[string]string `json:"selector"`
	} `json:"spec"`
}

type serviceObjectList struct {
	Items []serviceObject `json:"items"`
}

// observeWorkload reads the deployment, the pods it owns and the services that
// select it. Anything that cannot be read is recorded as an evidence limit
// instead of being silently treated as healthy.
func observeWorkload(ctx context.Context, options domain.KubernetesOptions, runner kubernetesCommandRunner, name string) (workloadObservation, error) {
	namespace := kubernetesNamespace(options)
	observation := workloadObservation{At: time.Now()}

	deployment, err := getDeploymentState(ctx, options, runner, name)
	if err != nil {
		return workloadObservation{}, err
	}
	observation.Deployment = deployment
	if !deployment.GenerationKnown {
		observation.addLimit("metadata.generation is not reported, so rollout progress cannot be tied to a generation")
	}

	if !deployment.identified() {
		observation.addLimit("deployment uid is unavailable, so owned ReplicaSets and pods cannot be identified")
		return observation, nil
	}

	replicaSetsRaw, err := runner(ctx, "kubectl", "get", "replicasets", "-n", namespace, "-o", "json")
	if err != nil {
		return workloadObservation{}, fmt.Errorf("list workload ReplicaSets: %w", err)
	}
	ownedReplicaSets, err := ownedReplicaSetUIDs(replicaSetsRaw, deployment.UID)
	if err != nil {
		return workloadObservation{}, err
	}
	if len(ownedReplicaSets) == 0 {
		observation.addLimit("no ReplicaSet owned by this deployment was observed")
	}

	podsRaw, err := runner(ctx, "kubectl", "get", "pods", "-n", namespace, "-o", "json")
	if err != nil {
		return workloadObservation{}, fmt.Errorf("list workload pods: %w", err)
	}
	pods, err := parseResiliencePods(podsRaw, ownedReplicaSets)
	if err != nil {
		return workloadObservation{}, err
	}
	observation.Pods = pods
	observation.PodsKnown = true

	servicesRaw, err := runner(ctx, "kubectl", "get", "svc", "-n", namespace, "-o", "json")
	if err != nil {
		observation.addLimit("services could not be listed, so service-level evidence is unavailable")
		return observation, nil
	}
	endpointsRaw, err := runner(ctx, "kubectl", "get", "endpoints", "-n", namespace, "-o", "json")
	if err != nil {
		observation.addLimit("endpoints could not be listed, so service-level evidence is unavailable")
		return observation, nil
	}

	services, err := relatedServices(servicesRaw, endpointsRaw, deployment.TemplateLabels)
	if err != nil {
		observation.addLimit(err.Error())
		return observation, nil
	}
	observation.Services = services
	if len(services) == 0 {
		observation.addLimit("no service selects this workload, so service-level evidence is unavailable")
	}
	return observation, nil
}

func ownedReplicaSetUIDs(raw []byte, deploymentUID string) (map[string]struct{}, error) {
	var list replicaSetObjectList
	if err := json.Unmarshal(raw, &list); err != nil {
		return nil, fmt.Errorf("parse ReplicaSets JSON: %w", err)
	}

	owned := make(map[string]struct{})
	for _, item := range list.Items {
		uid := strings.TrimSpace(item.Metadata.UID)
		if uid == "" {
			continue
		}
		for _, owner := range item.Metadata.OwnerReferences {
			if owner.controllerUID("Deployment") == deploymentUID {
				owned[uid] = struct{}{}
				break
			}
		}
	}
	return owned, nil
}

func parseResiliencePods(raw []byte, ownedReplicaSets map[string]struct{}) ([]resiliencePod, error) {
	var list podObjectList
	if err := json.Unmarshal(raw, &list); err != nil {
		return nil, fmt.Errorf("parse pods JSON: %w", err)
	}

	pods := make([]resiliencePod, 0, len(list.Items))
	for _, item := range list.Items {
		ownerUID := ""
		for _, owner := range item.Metadata.OwnerReferences {
			candidate := owner.controllerUID("ReplicaSet")
			if _, belongs := ownedReplicaSets[candidate]; belongs && candidate != "" {
				ownerUID = candidate
				break
			}
		}
		if ownerUID == "" {
			continue
		}
		pod := resiliencePod{
			Name:     strings.TrimSpace(item.Metadata.Name),
			UID:      strings.TrimSpace(item.Metadata.UID),
			Phase:    item.Status.Phase,
			Deleting: strings.TrimSpace(item.Metadata.DeletionTimestamp) != "",
			OwnerUID: ownerUID,
		}
		if created := strings.TrimSpace(item.Metadata.CreationTimestamp); created != "" {
			pod.CreatedAt, _ = time.Parse(time.RFC3339Nano, created)
		}
		for _, condition := range item.Status.Conditions {
			if condition.Type == "Ready" && condition.Status == "True" {
				pod.Ready = true
			}
		}
		if pod.Phase != "Running" {
			pod.Ready = false
		}
		pods = append(pods, pod)
	}
	sort.Slice(pods, func(i, j int) bool { return pods[i].Name < pods[j].Name })
	return pods, nil
}

// relatedServices keeps only the services whose selector is satisfied by the
// workload's own pod template labels.
func relatedServices(servicesRaw, endpointsRaw []byte, templateLabels map[string]string) ([]resilienceService, error) {
	var services serviceObjectList
	if err := json.Unmarshal(servicesRaw, &services); err != nil {
		return nil, fmt.Errorf("parse services JSON: %w", err)
	}
	var endpoints endpointsList
	if err := json.Unmarshal(endpointsRaw, &endpoints); err != nil {
		return nil, fmt.Errorf("parse endpoints JSON: %w", err)
	}

	addresses := map[string]int{}
	for _, endpoint := range endpoints.Items {
		for _, subset := range endpoint.Subsets {
			addresses[endpoint.Metadata.Name] += len(subset.Addresses)
		}
	}

	var related []resilienceService
	for _, service := range services.Items {
		if len(service.Spec.Selector) == 0 || service.Spec.Type == "ExternalName" || service.Spec.ClusterIP == "None" {
			continue
		}
		if !selectorMatches(service.Spec.Selector, templateLabels) {
			continue
		}
		related = append(related, resilienceService{
			Name:      service.Metadata.Name,
			Endpoints: addresses[service.Metadata.Name],
		})
	}
	sort.Slice(related, func(i, j int) bool { return related[i].Name < related[j].Name })
	return related, nil
}

// selectorMatches reports whether every selector entry is present in labels.
func selectorMatches(selector, labels map[string]string) bool {
	if len(selector) == 0 {
		return false
	}
	for key, value := range selector {
		if labels[key] != value {
			return false
		}
	}
	return true
}

func labelSelector(labels map[string]string) string {
	if len(labels) == 0 {
		return ""
	}
	keys := make([]string, 0, len(labels))
	for key := range labels {
		keys = append(keys, key)
	}
	sort.Strings(keys)

	parts := make([]string, 0, len(keys))
	for _, key := range keys {
		parts = append(parts, key+"="+labels[key])
	}
	return strings.Join(parts, ",")
}
