//go:build envtest

package secureworkload

import (
	"path/filepath"
	"strings"
	"testing"

	rbac "k8s.io/api/rbac/v1"
	"sigs.k8s.io/controller-runtime/pkg/envtest"
)

// enrollOutcomeReaders gives Witness GET on the exact target and creates a
// separate executor identity. Only the positive control grants it Create.
func enrollOutcomeReaders(t *testing.T, api *localAPI, dir string, target map[string]any, mode string) {
	t.Helper()
	get := rbac.PolicyRule{APIGroups: []string{"apps"}, Resources: []string{"deployments"},
		ResourceNames: []string{"application"}, Verbs: []string{"get"}}
	write := get
	if mode == "witness-present" {
		write = rbac.PolicyRule{APIGroups: []string{"apps"}, Resources: []string{"deployments"}, Verbs: []string{"create"}}
	}
	for _, entry := range []struct {
		name string
		rule rbac.PolicyRule
	}{{"witness", get}, {"executor", write}} {
		cfg := api.user(t, "retain-outcome-"+entry.name, []rbac.PolicyRule{entry.rule})
		kube := api.commandProfile(t, cfg, "", fixtureCluster)
		writeFixtureJSON(t, filepath.Join(dir, entry.name+"-tls.json"), kube["TLS"])
		target[entry.name+"_credential"] = kube["CredentialDigest"]
	}
	target["endpoint"] = strings.TrimRight(target["endpoint"].(string), "/")
}

// observeRetainPair runs ordinary watch commands on one registration. Distinct
// API certificates identify the replicas in audit even when their PIDs overlap
// in time. Both use the same enrolled database login, as in a scaled service.
func observeRetainPair(t *testing.T, api *localAPI, dir, mode string, firstProfile map[string]any,
	deleteCR func(), snapshot func(string, bool)) []*retainProcess {
	t.Helper()
	path := func(name string) string { return filepath.Join(dir, name) }
	signal := func(name string) { writeFixture(t, path(name), nil) }
	wait := func(name string) { awaitDispatchSignal(t, path(name)) }
	sampleHTTP := startApplicationControl(t, dir, firstProfile)
	user, err := api.environment.AddUser(envtest.User{Name: finalizerUser}, nil)
	must(t, err)
	secondProfile := make(map[string]any, len(firstProfile))
	for k, v := range firstProfile {
		secondProfile[k] = v
	}
	secondProfile["API"] = retainAPI(api.commandProfile(t, user.Config(), "", fixtureCluster))
	writeFixtureJSON(t, path("second-profile.json"), secondProfile)
	identify := func(p *retainProcess, profile map[string]any) {
		p.APIDigest = profile["API"].(map[string]any)["CredentialDigest"].(string)
		p.DBDigest = profile["Database"].(map[string]any)["CredentialDigest"].(string)
		p.SQLLogin = profile["DatabaseUser"].(string)
	}
	first := startRetainProcess(t, dir, "first", "profile.json")
	identify(first, firstProfile)
	awaitReplicaDecision(t, path("first.jsonl"), "pinned")
	second := startRetainProcess(t, dir, "second", "second-profile.json")
	identify(second, secondProfile)
	awaitReplicaDecision(t, path("second.jsonl"), "pinned")
	snapshot("both-pinned", true)
	signal("both-ready")
	wait("delete")
	sampleHTTP("before")
	if mode == "failover" {
		first.stop(t, false)
	}
	deleteCR()
	sampleHTTP("during")
	awaitReplicaDecision(t, path("second.jsonl"), "released")
	if mode == "pair" {
		awaitReplicaDecision(t, path("first.jsonl"), "released")
		first.stop(t, false)
	}
	snapshot("after-close", false)
	signal("closed-ready")
	wait("restart")
	restarted, finishRestart := startTimedRetainRestart(t, dir)
	identify(restarted, firstProfile)
	awaitReplicaDecision(t, path("restarted.jsonl"), "released")
	snapshot("final", false)
	signal("restored-ready")
	wait("finish")
	sampleHTTP("after")
	finishRestart()
	second.stop(t, false)
	return []*retainProcess{first, second, restarted}
}
