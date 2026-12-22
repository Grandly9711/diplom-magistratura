//go:build envtest

package secureworkload

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
	"testing"
	"time"

	rbac "k8s.io/api/rbac/v1"
)

const lifecycleUser = "retain-lifecycle"
const lifecycleAgent = "aprime-secureworkload-retain/v1"

// The fixture provisions an independently authenticated API reader. The
// external primary has already enrolled this LOGIN against the sealed plan.
func prepareLifecycleProfile(t *testing.T, api *localAPI, dir string) {
	t.Helper()
	cfg := api.user(t, lifecycleUser, []rbac.PolicyRule{
		{APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads"}, ResourceNames: []string{"release"}, Verbs: []string{"get", "list", "watch"}},
	})
	p := api.commandProfile(t, cfg, "", fixtureCluster)
	raw, err := os.ReadFile(filepath.Join(dir, "retain-db.json"))
	must(t, err)
	var profile map[string]any
	must(t, json.Unmarshal(raw, &profile))
	profile["API"] = map[string]any{"Address": p["APIAddress"], "CADigest": p["CADigest"], "CredentialDigest": p["CredentialDigest"], "TLS": p["TLS"]}
	writeFixtureJSON(t, filepath.Join(dir, "retain-profile.json"), profile)
}

// startLifecycle runs the shipped command as a separate process. Its stdout
// contains only store receipts. Stopping it closes the watch before restart.
func startLifecycle(t *testing.T, dir, phase string) (func(), time.Time) {
	t.Helper()
	path := filepath.Join(dir, phase+"-retain.jsonl")
	log, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	must(t, err)
	cmd := exec.CommandContext(t.Context(), os.Getenv("APRIME_RETAIN_EXECUTABLE"), "watch", filepath.Join(dir, "retain-profile.json"))
	cmd.Env = []string{}
	cmd.Stdout, cmd.Stderr = log, os.Stderr
	started := time.Now().UTC()
	err = cmd.Start()
	_ = log.Close()
	must(t, err)
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	stop := sync.OnceFunc(func() {
		_ = cmd.Process.Signal(os.Interrupt)
		select {
		case err := <-done:
			if err != nil {
				t.Error(err)
			}
		case <-time.After(12 * time.Second):
			_ = cmd.Process.Kill()
			<-done
			t.Error("lifecycle command did not stop")
		}
		writeFixtureJSON(t, filepath.Join(dir, phase+"-retain-process.json"), map[string]any{
			"pid": cmd.Process.Pid, "started_at": started, "stopped_at": time.Now().UTC(),
		})
	})
	t.Cleanup(stop)
	return stop, started
}
