package observationprojection

import (
	"encoding/json"
	"maps"
	"reflect"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/kubeobserve"
	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	pod "pipeline-tool/internal/aprime/application/podobservation"
)

// PodCodec implements the new present-Pod reference profile. It compares full
// protected fields plus fixed observed API defaults/status and UID/RV linkage.
// It attests no causal creator, future health or hardware/runtime measurement.
type PodCodec struct{}

// Retained accepts only the independently enrolled v2 body and supported
// Kubernetes reference tuple. Candidate responses cannot choose these values.
func (PodCodec) Retained(e pod.Expected, spec q.Spec) error {
	t, w := spec.Target, e.Work
	if spec.Profile != executor.TemplateBytesV2 || spec.SchemaDigest != executorcodec.CreateV2SchemaDigest || spec.Platform.KubernetesVersion != "v1.37.0" || spec.Platform.RuntimeName != "containerd" || spec.Platform.CNIName != "cilium" || spec.Platform.CNIVersion != "1.20.4" || spec.Platform.PSALevel != "restricted" || spec.Platform.PSAVersion != "v1.37" || t.ServiceAccount != "app-runtime" || len(e.NodeName) > 253 || e.NodeName == "" || strings.ContainsAny(e.NodeName, "/\x00\r\n\t ") || digest(w.Template) != w.TemplateDigest || w.OwnerAnnotation != t.OwnerAnnotation || w.OwnerRef != t.OwnerRef {
		return pod.ErrProof
	}
	if executorcodec.ValidateCreateV2Image(executor.Wire{Namespace: t.Namespace, Name: t.Deployment, Container: t.Container, OwnerAnnotation: w.OwnerAnnotation, OwnerRef: w.OwnerRef, ArtifactDigest: t.ArtifactDigest, Body: w.Template}, t.Image) != nil {
		return pod.ErrProof
	}
	return nil
}

// Select follows exactly one active linked ReplicaSet and one linked Pod.
// Foreign members, pagination, excess replicas and ambiguous lists refuse before
// the reader can use a response-selected name for its two exact follow-up GETs.
func (PodCodec) Select(c pod.Challenge, b pod.Bundle) (pod.Names, error) {
	i := c.Identity
	d, err := podObject(b.DeploymentBefore, "apps/v1", "Deployment", i.Namespace, i.Name)
	if err != nil {
		return pod.Names{}, pod.ErrProof
	}
	rs, err := podList(b.ReplicaSets, "apps/v1", "ReplicaSetList", 16)
	if err != nil {
		return pod.Names{}, pod.ErrProof
	}
	var selected map[string]any
	for _, item := range rs {
		r, ok := item.(map[string]any)
		if !ok || !objectScope(r, "apps/v1", "ReplicaSet", i.Namespace) || !ownedBy(r, "Deployment", i.Name, at(d, "metadata", "uid")) {
			return pod.Names{}, pod.ErrProof
		}
		switch at(r, "spec", "replicas") {
		case json.Number("0"):
		case json.Number("1"):
			if selected != nil {
				return pod.Names{}, pod.ErrProof
			}
			selected = r
		default:
			return pod.Names{}, pod.ErrProof
		}
	}
	if selected == nil {
		return pod.Names{}, pod.ErrProof
	}
	items, err := podList(b.Pods, "v1", "PodList", 4)
	if err != nil || len(items) != 1 {
		return pod.Names{}, pod.ErrProof
	}
	p, ok := items[0].(map[string]any)
	rsName, okName := at(selected, "metadata", "name").(string)
	if !ok || !okName || !objectScope(p, "v1", "Pod", i.Namespace) || !ownedBy(p, "ReplicaSet", rsName, at(selected, "metadata", "uid")) {
		return pod.Names{}, pod.ErrProof
	}
	name, ok := at(p, "metadata", "name").(string)
	if !ok {
		return pod.Names{}, pod.ErrProof
	}
	return pod.Names{ReplicaSet: rsName, Pod: name}, nil
}

// Compare authenticates all raw shapes and observed UID/RV links. Properly
// signed unsafe/status-different objects report differs, never success/absence.
func (codec PodCodec) Compare(e pod.Expected, spec q.Spec, c pod.Challenge, b pod.Bundle) (pod.Result, error) {
	if codec.Retained(e, spec) != nil {
		return pod.Result{}, pod.ErrProof
	}
	for _, body := range [][]byte{b.Namespace, b.ServiceAccount, b.DeploymentBefore, b.ReplicaSets, b.Pods, b.ReplicaSet, b.Pod, b.DeploymentAfter} {
		if len(body) == 0 || len(body) > pod.MaxResponseBytes {
			return pod.Result{}, pod.ErrProof
		}
	}
	names, err := codec.Select(c, b)
	if err != nil {
		return pod.Result{}, pod.ErrProof
	}
	i, t := c.Identity, spec.Target
	ns, err := podObject(b.Namespace, "v1", "Namespace", "", i.Namespace)
	if err != nil {
		return pod.Result{}, pod.ErrProof
	}
	sa, err := podObject(b.ServiceAccount, "v1", "ServiceAccount", i.Namespace, t.ServiceAccount)
	if err != nil {
		return pod.Result{}, pod.ErrProof
	}
	before, err := podObject(b.DeploymentBefore, "apps/v1", "Deployment", i.Namespace, i.Name)
	if err != nil {
		return pod.Result{}, pod.ErrProof
	}
	after, err := podObject(b.DeploymentAfter, "apps/v1", "Deployment", i.Namespace, i.Name)
	if err != nil {
		return pod.Result{}, pod.ErrProof
	}
	rs, err := podObject(b.ReplicaSet, "apps/v1", "ReplicaSet", i.Namespace, names.ReplicaSet)
	if err != nil {
		return pod.Result{}, pod.ErrProof
	}
	p, err := podObject(b.Pod, "v1", "Pod", i.Namespace, names.Pod)
	if err != nil {
		return pod.Result{}, pod.ErrProof
	}
	if !sameIncarnation(before, after) || !reflect.DeepEqual(at(before, "metadata", "generation"), at(after, "metadata", "generation")) || !reflect.DeepEqual(at(before, "spec"), at(after, "spec")) {
		return pod.Result{}, pod.ErrProof
	}
	listedRS, _ := podList(b.ReplicaSets, "apps/v1", "ReplicaSetList", 16)
	listedPod, _ := podList(b.Pods, "v1", "PodList", 4)
	found := false
	for _, r := range listedRS {
		if sameIncarnation(r, rs) && reflect.DeepEqual(r, rs) {
			found = true
		}
	}
	if !found || !sameIncarnation(listedPod[0], p) || !reflect.DeepEqual(listedPod[0], p) || !ownedBy(rs, "Deployment", i.Name, at(before, "metadata", "uid")) || !ownedBy(p, "ReplicaSet", names.ReplicaSet, at(rs, "metadata", "uid")) {
		return pod.Result{}, pod.ErrProof
	}
	rootUID := at(before, "metadata", "uid").(string)
	r := pod.Result{DesiredState: "differs", DeploymentUID: rootUID, ReplicaSetUID: at(rs, "metadata", "uid").(string), PodUID: at(p, "metadata", "uid").(string)}
	if at(ns, "metadata", "uid") != t.NamespaceUID || at(sa, "metadata", "uid") != t.ServiceAccountUID || at(sa, "automountServiceAccountToken") != false || nonempty(at(sa, "secrets")) || nonempty(at(sa, "imagePullSecrets")) || at(ns, "metadata", "labels", "pod-security.kubernetes.io/enforce") != spec.Platform.PSALevel || at(ns, "metadata", "labels", "pod-security.kubernetes.io/enforce-version") != spec.Platform.PSAVersion {
		return r, nil
	}
	for _, raw := range [][]byte{b.DeploymentBefore, b.DeploymentAfter} {
		snapshot, err := kubeobserve.ParseResponse(200, raw, i, c.Identity.IssuedAt)
		if err != nil {
			return pod.Result{}, pod.ErrProof
		}
		matched, err := (CodecV2{}).Compare(e.Work, obs.Message{Challenge: i, Snapshot: snapshot}, raw)
		if err != nil {
			return pod.Result{}, pod.ErrProof
		}
		if !matched {
			return r, nil
		}
	}
	if e.Work.ExpectedUID != "" && e.Work.ExpectedUID != rootUID {
		return r, nil
	}
	desired, err := parse(e.Work.Template)
	if err != nil {
		return pod.Result{}, pod.ErrProof
	}
	// Only the controller hash label is added to the exact retained template.
	hashLabel, ok := at(rs, "spec", "selector", "matchLabels", "pod-template-hash").(string)
	if !ok || len(hashLabel) < 1 || len(hashLabel) > 63 || strings.ContainsAny(hashLabel, "/\x00\r\n\t ") {
		return pod.Result{}, pod.ErrProof
	}
	labels := map[string]any{"app": i.Name, "pod-template-hash": hashLabel}
	if !reflect.DeepEqual(at(rs, "metadata", "labels"), labels) || !reflect.DeepEqual(at(rs, "spec", "selector"), map[string]any{"matchLabels": labels}) || !reflect.DeepEqual(at(p, "metadata", "labels"), labels) {
		return r, nil
	}
	template := copyValue(at(desired, "spec", "template")).(map[string]any)
	template["metadata"].(map[string]any)["labels"] = labels
	wantedRS := map[string]any{"replicas": json.Number("1"), "selector": map[string]any{"matchLabels": labels}, "template": template}
	rsDefaults := maps.Clone(v2Defaults)
	delete(rsDefaults, "spec.progressDeadlineSeconds")
	delete(rsDefaults, "spec.revisionHistoryLimit")
	rsDefaults["spec.minReadySeconds"] = json.Number("0")
	if !sameProjected(wantedRS, at(rs, "spec"), "spec", rsDefaults) {
		return r, nil
	}
	podDefaults := maps.Clone(v2Defaults)
	podDefaults["spec.template.spec.nodeName"] = e.NodeName
	podDefaults["spec.template.spec.priority"] = json.Number("0")
	podDefaults["spec.template.spec.preemptionPolicy"] = "PreemptLowerPriority"
	tolerations := at(p, "spec", "tolerations")
	if !defaultTolerations(tolerations) {
		return r, nil
	}
	podDefaults["spec.template.spec.tolerations"] = tolerations
	if !sameProjected(at(template, "spec"), at(p, "spec"), "spec.template.spec", podDefaults) {
		return r, nil
	}
	if !deploymentReady(before) || !deploymentReady(after) || at(p, "status", "phase") != "Running" || at(p, "metadata", "deletionTimestamp") != nil || !conditionTrue(at(p, "status", "conditions"), "Ready") || !conditionTrue(at(p, "status", "conditions"), "ContainersReady") {
		return r, nil
	}
	statuses, ok := at(p, "status", "containerStatuses").([]any)
	if !ok || len(statuses) != 1 {
		return r, nil
	}
	status, ok := statuses[0].(map[string]any)
	if !ok || status["name"] != i.Container || status["ready"] != true || status["started"] != true || status["restartCount"] != json.Number("0") || status["imageID"] != t.Image || at(status, "state", "running", "startedAt") == nil || at(status, "user", "linux", "uid") != json.Number("10001") || at(status, "user", "linux", "gid") != json.Number("10001") || !reflect.DeepEqual(at(status, "user", "linux", "supplementalGroups"), []any{json.Number("10001")}) {
		return r, nil
	}
	if state, ok := status["state"].(map[string]any); !ok || len(state) != 1 {
		return r, nil
	}
	started, ok := at(status, "state", "running", "startedAt").(string)
	if !ok {
		return r, nil
	}
	if at, err := time.Parse(time.RFC3339Nano, started); err != nil || at.IsZero() {
		return r, nil
	}
	r.ImageID = t.Image
	r.DesiredState = "fields_match"
	return r, nil
}

func podObject(body []byte, version, kind, namespace, name string) (map[string]any, error) {
	if len(body) == 0 || len(body) > pod.MaxResponseBytes {
		return nil, pod.ErrProof
	}
	v, err := parse(body)
	if err != nil {
		return nil, pod.ErrProof
	}
	m, ok := v.(map[string]any)
	if !ok || !objectScope(m, version, kind, namespace) || at(m, "metadata", "name") != name {
		return nil, pod.ErrProof
	}
	return m, nil
}
func objectScope(m map[string]any, version, kind, namespace string) bool {
	uid, u := at(m, "metadata", "uid").(string)
	rv, r := at(m, "metadata", "resourceVersion").(string)
	name, n := at(m, "metadata", "name").(string)
	return m["apiVersion"] == version && m["kind"] == kind && (namespace == "" || at(m, "metadata", "namespace") == namespace) && u && r && n && uid != "" && rv != "" && name != "" && len(uid) <= 1024 && len(rv) <= 1024 && at(m, "metadata", "deletionTimestamp") == nil
}
func podList(body []byte, version, kind string, limit int) ([]any, error) {
	if len(body) == 0 || len(body) > pod.MaxResponseBytes {
		return nil, pod.ErrProof
	}
	v, err := parse(body)
	if err != nil {
		return nil, pod.ErrProof
	}
	if at(v, "apiVersion") != version || at(v, "kind") != kind || nonempty(at(v, "metadata", "continue")) {
		return nil, pod.ErrProof
	}
	rv, ok := at(v, "metadata", "resourceVersion").(string)
	if !ok || rv == "" || len(rv) > 1024 {
		return nil, pod.ErrProof
	}
	items, ok := at(v, "items").([]any)
	if !ok || len(items) > limit {
		return nil, pod.ErrProof
	}
	// Kubernetes' typed List serializer can omit both TypeMeta fields on its
	// items. Inherit only that pair from the already fixed/checked list type;
	// explicit foreign, incomplete or null type metadata is never normalized.
	itemKind := "Pod"
	if kind == "ReplicaSetList" {
		itemKind = "ReplicaSet"
	}
	result := make([]any, len(items))
	for index, item := range items {
		object, ok := item.(map[string]any)
		if !ok {
			return nil, pod.ErrProof
		}
		api, hasAPI := object["apiVersion"]
		typ, hasKind := object["kind"]
		if hasAPI != hasKind || hasAPI && (api != version || typ != itemKind) {
			return nil, pod.ErrProof
		}
		if !hasAPI {
			object = maps.Clone(object)
			object["apiVersion"], object["kind"] = version, itemKind
		}
		result[index] = object
	}
	return result, nil
}
func ownedBy(v any, kind, name string, uid any) bool {
	refs, ok := at(v, "metadata", "ownerReferences").([]any)
	if !ok || len(refs) != 1 {
		return false
	}
	r, ok := refs[0].(map[string]any)
	return ok && r["apiVersion"] == "apps/v1" && r["kind"] == kind && r["name"] == name && r["uid"] == uid && r["controller"] == true
}
func sameIncarnation(a, b any) bool {
	return at(a, "metadata", "uid") == at(b, "metadata", "uid") && at(a, "metadata", "resourceVersion") == at(b, "metadata", "resourceVersion") && at(a, "metadata", "name") == at(b, "metadata", "name") && at(a, "metadata", "namespace") == at(b, "metadata", "namespace")
}
func nonempty(v any) bool {
	switch value := v.(type) {
	case nil:
		return false
	case string:
		return value != ""
	case []any:
		return len(value) != 0
	default:
		return true
	}
}
func copyValue(v any) any {
	switch v := v.(type) {
	case map[string]any:
		m := make(map[string]any, len(v))
		for k, e := range v {
			m[k] = copyValue(e)
		}
		return m
	case []any:
		a := make([]any, len(v))
		for i, e := range v {
			a[i] = copyValue(e)
		}
		return a
	default:
		return v
	}
}
func defaultTolerations(v any) bool {
	items, ok := v.([]any)
	if !ok || len(items) != 2 {
		return false
	}
	seen := map[string]bool{}
	for _, item := range items {
		m, ok := item.(map[string]any)
		if !ok || len(m) != 4 || m["effect"] != "NoExecute" || m["operator"] != "Exists" || m["tolerationSeconds"] != json.Number("300") {
			return false
		}
		key, ok := m["key"].(string)
		if !ok || (key != "node.kubernetes.io/not-ready" && key != "node.kubernetes.io/unreachable") || seen[key] {
			return false
		}
		seen[key] = true
	}
	return true
}
func deploymentReady(v any) bool {
	return reflect.DeepEqual(at(v, "status", "observedGeneration"), at(v, "metadata", "generation")) && at(v, "status", "replicas") == json.Number("1") && at(v, "status", "readyReplicas") == json.Number("1") && at(v, "status", "availableReplicas") == json.Number("1") && at(v, "status", "updatedReplicas") == json.Number("1") && (at(v, "status", "unavailableReplicas") == nil || at(v, "status", "unavailableReplicas") == json.Number("0"))
}
func conditionTrue(v any, wanted string) bool {
	items, ok := v.([]any)
	if !ok {
		return false
	}
	found := false
	for _, item := range items {
		m, ok := item.(map[string]any)
		if !ok {
			return false
		}
		if m["type"] == wanted {
			if found || m["status"] != "True" {
				return false
			}
			found = true
		}
	}
	return found
}
