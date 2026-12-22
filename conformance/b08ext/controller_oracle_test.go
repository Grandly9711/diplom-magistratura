//go:build b08

package b08ext_test

import (
	"fmt"
	"reflect"
	"testing"
)

// The tests in this file are offline: they run the controller-tolerant oracles
// writtenDiff and controllerScope on two snapshots recorded on kind and need no
// endpoint. They say nothing about a live server, and a managedFields manager
// name is a label the server records, not an authenticated author.

// recordedA01Create is the A-01 Create answer and recordedA01Settled the same
// object after the Deployment controller added only the revision annotation and
// its status entry. Both are verbatim RAW lines of kind run 10 on 08.10.2026
// (kind/baseline.txt in B08-ambiguity-evidence-reviewer-2026-10-08, handoff/ARCHIVE.md), the
// pair on which review WD-01 showed writtenDiff rejecting nil against {}.
const recordedA01Create = `{"kind":"Deployment","apiVersion":"apps/v1","metadata":{"name":"a01","namespace":"aprime-b08x-f9b2af8155d2","uid":"03c5fbae-d576-432e-9616-bbd0a8a09282","resourceVersion":"505","generation":1,"creationTimestamp":"2026-10-08T20:57:27Z","labels":{"b08":"a01"},"managedFields":[{"manager":"a-prime-executor","operation":"Update","apiVersion":"apps/v1","time":"2026-10-08T20:57:27Z","fieldsType":"FieldsV1","fieldsV1":{"f:metadata":{"f:labels":{".":{},"f:b08":{}}},"f:spec":{"f:progressDeadlineSeconds":{},"f:replicas":{},"f:revisionHistoryLimit":{},"f:selector":{},"f:strategy":{"f:rollingUpdate":{".":{},"f:maxSurge":{},"f:maxUnavailable":{}},"f:type":{}},"f:template":{"f:metadata":{"f:labels":{".":{},"f:b08":{}}},"f:spec":{"f:containers":{"k:{\"name\":\"app\"}":{".":{},"f:env":{".":{},"k:{\"name\":\"SCOPE_SENTINEL\"}":{".":{},"f:name":{},"f:value":{}}},"f:image":{},"f:imagePullPolicy":{},"f:name":{},"f:resources":{},"f:terminationMessagePath":{},"f:terminationMessagePolicy":{}},"k:{\"name\":\"sidecar\"}":{".":{},"f:image":{},"f:imagePullPolicy":{},"f:name":{},"f:resources":{},"f:terminationMessagePath":{},"f:terminationMessagePolicy":{}}},"f:dnsPolicy":{},"f:restartPolicy":{},"f:schedulerName":{},"f:securityContext":{},"f:terminationGracePeriodSeconds":{}}}}}}]},"spec":{"replicas":1,"selector":{"matchLabels":{"b08":"a01"}},"template":{"metadata":{"labels":{"b08":"a01"}},"spec":{"containers":[{"name":"app","image":"example.invalid/b08@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","env":[{"name":"SCOPE_SENTINEL","value":"keep"}],"resources":{},"terminationMessagePath":"/dev/termination-log","terminationMessagePolicy":"File","imagePullPolicy":"IfNotPresent"},{"name":"sidecar","image":"example.invalid/b08@sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd","resources":{},"terminationMessagePath":"/dev/termination-log","terminationMessagePolicy":"File","imagePullPolicy":"IfNotPresent"}],"restartPolicy":"Always","terminationGracePeriodSeconds":30,"dnsPolicy":"ClusterFirst","securityContext":{},"schedulerName":"default-scheduler"}},"strategy":{"type":"RollingUpdate","rollingUpdate":{"maxUnavailable":"25%","maxSurge":"25%"}},"revisionHistoryLimit":10,"progressDeadlineSeconds":600},"status":{}}`

const recordedA01Settled = `{"apiVersion":"apps/v1","kind":"Deployment","metadata":{"annotations":{"deployment.kubernetes.io/revision":"1"},"creationTimestamp":"2026-10-08T20:57:27Z","generation":1,"labels":{"b08":"a01"},"managedFields":[{"apiVersion":"apps/v1","fieldsType":"FieldsV1","fieldsV1":{"f:metadata":{"f:labels":{".":{},"f:b08":{}}},"f:spec":{"f:progressDeadlineSeconds":{},"f:replicas":{},"f:revisionHistoryLimit":{},"f:selector":{},"f:strategy":{"f:rollingUpdate":{".":{},"f:maxSurge":{},"f:maxUnavailable":{}},"f:type":{}},"f:template":{"f:metadata":{"f:labels":{".":{},"f:b08":{}}},"f:spec":{"f:containers":{"k:{\"name\":\"app\"}":{".":{},"f:env":{".":{},"k:{\"name\":\"SCOPE_SENTINEL\"}":{".":{},"f:name":{},"f:value":{}}},"f:image":{},"f:imagePullPolicy":{},"f:name":{},"f:resources":{},"f:terminationMessagePath":{},"f:terminationMessagePolicy":{}},"k:{\"name\":\"sidecar\"}":{".":{},"f:image":{},"f:imagePullPolicy":{},"f:name":{},"f:resources":{},"f:terminationMessagePath":{},"f:terminationMessagePolicy":{}}},"f:dnsPolicy":{},"f:restartPolicy":{},"f:schedulerName":{},"f:securityContext":{},"f:terminationGracePeriodSeconds":{}}}}},"manager":"a-prime-executor","operation":"Update","time":"2026-10-08T20:57:27Z"},{"apiVersion":"apps/v1","fieldsType":"FieldsV1","fieldsV1":{"f:metadata":{"f:annotations":{".":{},"f:deployment.kubernetes.io/revision":{}}},"f:status":{"f:conditions":{".":{},"k:{\"type\":\"Available\"}":{".":{},"f:lastTransitionTime":{},"f:lastUpdateTime":{},"f:message":{},"f:reason":{},"f:status":{},"f:type":{}},"k:{\"type\":\"Progressing\"}":{".":{},"f:lastTransitionTime":{},"f:lastUpdateTime":{},"f:message":{},"f:reason":{},"f:status":{},"f:type":{}}},"f:observedGeneration":{},"f:replicas":{},"f:terminatingReplicas":{},"f:unavailableReplicas":{},"f:updatedReplicas":{}}},"manager":"kube-controller-manager","operation":"Update","subresource":"status","time":"2026-10-08T20:57:27Z"}],"name":"a01","namespace":"aprime-b08x-f9b2af8155d2","resourceVersion":"516","uid":"03c5fbae-d576-432e-9616-bbd0a8a09282"},"spec":{"progressDeadlineSeconds":600,"replicas":1,"revisionHistoryLimit":10,"selector":{"matchLabels":{"b08":"a01"}},"strategy":{"rollingUpdate":{"maxSurge":"25%","maxUnavailable":"25%"},"type":"RollingUpdate"},"template":{"metadata":{"labels":{"b08":"a01"}},"spec":{"containers":[{"env":[{"name":"SCOPE_SENTINEL","value":"keep"}],"image":"example.invalid/b08@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","imagePullPolicy":"IfNotPresent","name":"app","resources":{},"terminationMessagePath":"/dev/termination-log","terminationMessagePolicy":"File"},{"image":"example.invalid/b08@sha256:dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd","imagePullPolicy":"IfNotPresent","name":"sidecar","resources":{},"terminationMessagePath":"/dev/termination-log","terminationMessagePolicy":"File"}],"dnsPolicy":"ClusterFirst","restartPolicy":"Always","schedulerName":"default-scheduler","securityContext":{},"terminationGracePeriodSeconds":30}}},"status":{"conditions":[{"lastTransitionTime":"2026-10-08T20:57:27Z","lastUpdateTime":"2026-10-08T20:57:27Z","message":"Deployment does not have minimum availability.","reason":"MinimumReplicasUnavailable","status":"False","type":"Available"},{"lastTransitionTime":"2026-10-08T20:57:27Z","lastUpdateTime":"2026-10-08T20:57:27Z","message":"ReplicaSet \"a01-68bdb6d955\" is progressing.","reason":"ReplicaSetUpdated","status":"True","type":"Progressing"}],"observedGeneration":1,"replicas":1,"terminatingReplicas":0,"unavailableReplicas":1,"updatedReplicas":1}}`

func recordedObject(t *testing.T, raw string) map[string]any {
	t.Helper()
	r, err := decodeResponse(200, []byte(raw))
	if err != nil {
		t.Fatalf("recorded fixture: %v", err)
	}
	return r.object
}

func annotations(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	m := metadata(t, object)
	if m["annotations"] == nil {
		m["annotations"] = map[string]any{}
	}
	return m["annotations"].(map[string]any)
}

// TestWrittenDiffOracle checks both branches of writtenDiff: without
// controllers every protected field and resourceVersion must match; with them
// only the controller's resourceVersion, status and revision annotation may
// differ, and any managedFields entry of another manager is a difference even
// when the scope is unchanged.
func TestWrittenDiffOracle(t *testing.T) {
	// pair keeps the object returned by the write and the later observed object
	// together. The comparison can distinguish allowed controller changes from a
	// change to protected fields.
	type pair struct{ written, after map[string]any }
	recorded := func(t *testing.T) pair {
		return pair{recordedObject(t, recordedA01Create), recordedObject(t, recordedA01Settled)}
	}
	same := func(t *testing.T) pair {
		return pair{recordedObject(t, recordedA01Settled), recordedObject(t, recordedA01Settled)}
	}
	edit := func(change func(t *testing.T, after map[string]any)) func(*testing.T) pair {
		return func(t *testing.T) pair {
			p := same(t)
			change(t, p.after)
			return p
		}
	}
	entry := func(manager string) func(*testing.T, map[string]any) {
		return func(t *testing.T, o map[string]any) {
			m := metadata(t, o)
			m["managedFields"] = append(m["managedFields"].([]any), map[string]any{
				"manager": manager, "operation": "Update", "apiVersion": "apps/v1", "subresource": "status",
				"fieldsType": "FieldsV1", "fieldsV1": map[string]any{"f:status": map[string]any{}},
			})
			m["resourceVersion"] = "999999"
		}
	}
	cases := []struct {
		name        string
		controllers bool
		build       func(*testing.T) pair
		wantDiff    bool
	}{
		{"kind recorded Create then controller revision and status (WD-01)", true, recorded, false},
		{"kind revision only on the written side", true, func(t *testing.T) pair {
			p := recorded(t)
			return pair{p.after, p.written}
		}, false},
		{"bare recorded Create then controller writes", false, recorded, true},
		{"bare identical", false, same, false},
		{"bare resourceVersion only", false, edit(func(t *testing.T, o map[string]any) { metadata(t, o)["resourceVersion"] = "999999" }), true},
		{"kind identical", true, same, false},
		{"kind controller status and resourceVersion", true, edit(func(t *testing.T, o map[string]any) {
			metadata(t, o)["resourceVersion"] = "999999"
			o["status"] = map[string]any{"observedGeneration": "1"}
		}), false},
		{"kind revision value", true, edit(func(t *testing.T, o map[string]any) {
			annotations(t, o)["deployment.kubernetes.io/revision"] = "2"
			metadata(t, o)["resourceVersion"] = "999999"
		}), false},
		{"kind kube-controller-manager entry", true, edit(entry("kube-controller-manager")), false},
		{"kind foreign status entry with unchanged scope", true, edit(entry("b08-foreign-writer")), true},
		{"kind own entry changed", true, edit(func(t *testing.T, o map[string]any) {
			_, own := ownEntry(t, o)
			own["operation"] = "Apply"
		}), true},
		{"kind spec changed", true, edit(func(t *testing.T, o map[string]any) { objectField(t, o, "spec")["replicas"] = "9" }), true},
		{"kind label changed", true, edit(func(t *testing.T, o map[string]any) { metadata(t, o)["labels"].(map[string]any)["b08"] = "foreign" }), true},
		{"kind UID changed", true, edit(func(t *testing.T, o map[string]any) { metadata(t, o)["uid"] = "foreign-uid" }), true},
		{"kind other annotation added", true, edit(func(t *testing.T, o map[string]any) { annotations(t, o)["b08-foreign"] = "x" }), true},
		{"kind other annotation kept while revision is added", true, func(t *testing.T) pair {
			p := recorded(t)
			annotations(t, p.written)["b08-other"] = "x"
			annotations(t, p.after)["b08-other"] = "x"
			return p
		}, false},
		{"kind other annotation lost while revision stays", true, func(t *testing.T) pair {
			p := same(t)
			annotations(t, p.written)["b08-other"] = "x"
			return p
		}, true},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			t.Setenv("APRIME_B08_CONTROLLERS", fmt.Sprint(c.controllers))
			p := c.build(t)
			if diff := writtenDiff(t, p.written, p.after); (diff != "") != c.wantDiff {
				t.Errorf("diff present=%v, want %v; %s", diff != "", c.wantDiff, diff)
			}
		})
	}
}

// TestControllerScopeRevision checks that controllerScope drops the revision
// annotation only on a stand with controllers. Without them nothing writes it,
// so an added revision annotation must stay visible to the scope oracles.
func TestControllerScopeRevision(t *testing.T) {
	for _, controllers := range []bool{true, false} {
		t.Run(fmt.Sprint("controllers=", controllers), func(t *testing.T) {
			t.Setenv("APRIME_B08_CONTROLLERS", fmt.Sprint(controllers))
			created, settled := recordedObject(t, recordedA01Create), recordedObject(t, recordedA01Settled)
			if equal := reflect.DeepEqual(controllerScope(t, created), controllerScope(t, settled)); equal != controllers {
				t.Errorf("scope of recorded Create and settled snapshot equal=%v, want %v", equal, controllers)
			}
		})
	}
}
