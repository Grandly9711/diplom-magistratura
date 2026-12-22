//go:build envtest

package secureworkload

import (
	"bufio"
	"encoding/json"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"sigs.k8s.io/controller-runtime/pkg/envtest"
)

// retainProcess records the lifetime and public identities of one actual watch command.
type retainProcess struct {
	Phase     string    `json:"phase"`
	PID       int       `json:"pid"`
	Started   time.Time `json:"started_at"`
	Stopped   time.Time `json:"stopped_at"`
	Killed    bool      `json:"killed"`
	APIDigest string    `json:"api_credential,omitempty"`
	SQLLogin  string    `json:"sql_login,omitempty"`
	DBDigest  string    `json:"db_credential,omitempty"`
	cmd       *exec.Cmd
}

func startRetainProcess(t *testing.T, dir, phase, file string) *retainProcess {
	t.Helper()
	f, err := os.OpenFile(filepath.Join(dir, phase+".jsonl"), os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	must(t, err)
	defer f.Close()
	return launchRetainProcess(t, dir, phase, file, f)
}

func launchRetainProcess(t *testing.T, dir, phase, file string, stdout io.Writer) *retainProcess {
	t.Helper()
	cmd := exec.CommandContext(t.Context(), os.Getenv("APRIME_RETAIN_EXECUTABLE"), "watch", filepath.Join(dir, file))
	cmd.Env = []string{}
	cmd.Stdout, cmd.Stderr = stdout, os.Stderr
	started := time.Now().UTC()
	must(t, cmd.Start())
	p := &retainProcess{Phase: phase, PID: cmd.Process.Pid, Started: started, cmd: cmd}
	t.Cleanup(func() {
		if p.cmd != nil {
			_ = p.cmd.Process.Kill()
			_ = p.cmd.Wait()
		}
	})
	return p
}

func (p *retainProcess) stop(t *testing.T, crash bool) {
	t.Helper()
	sig := os.Interrupt
	if crash {
		sig = os.Kill
	}
	must(t, p.cmd.Process.Signal(sig))
	err := p.cmd.Wait()
	if crash {
		if p.cmd.ProcessState.ExitCode() != -1 {
			t.Fatalf("expected killed process: %v", err)
		}
	} else {
		must(t, err)
	}
	p.Killed, p.Stopped, p.cmd = crash, time.Now().UTC(), nil
}

func retainAPI(profile map[string]any) map[string]any {
	return map[string]any{"Address": profile["APIAddress"], "CADigest": profile["CADigest"],
		"CredentialDigest": profile["CredentialDigest"], "TLS": profile["TLS"]}
}

// Only complete stdout records count. A second read after retry has its own
// receipt and its own request in the Kubernetes audit.
func awaitReplicaDecision(t *testing.T, path, action string) {
	t.Helper()
	eventually(t, func() bool {
		f, err := os.Open(path)
		must(t, err)
		defer f.Close()
		s := bufio.NewScanner(f)
		for s.Scan() {
			var d struct{ Action string }
			if json.Unmarshal(s.Bytes(), &d) == nil && d.Action == action {
				return true
			}
		}
		must(t, s.Err())
		return false
	})
}

// runRetainReplicas uses two certificates for one authorized Kubernetes username.
// Their credential IDs in the API audit distinguish concurrent processes. Separate
// database logins allow the fixture to delay precisely one in-flight decision.
func runRetainReplicas(t *testing.T, api *localAPI, dir, mode string, fastProfile map[string]any,
	deleteCR func(), snapshot func(string, bool), awaitPatch func(int)) []*retainProcess {
	t.Helper()
	path := func(name string) string { return filepath.Join(dir, name) }
	wait := func(name string) { awaitDispatchSignal(t, path(name)) }
	signal := func(name string) { writeFixture(t, path(name), nil) }
	raw, err := os.ReadFile(path("retain-slow-db.json"))
	must(t, err)
	var slowProfile map[string]any
	must(t, json.Unmarshal(raw, &slowProfile))
	principal, err := api.environment.AddUser(envtest.User{Name: finalizerUser}, nil)
	must(t, err)
	slowProfile["Version"] = fastProfile["Version"]
	slowProfile["API"] = retainAPI(api.commandProfile(t, principal.Config(), "", fixtureCluster))
	writeFixtureJSON(t, path("slow-profile.json"), slowProfile)

	start := func(name, file string, profile map[string]any) *retainProcess {
		p := startRetainProcess(t, dir, name, file)
		p.APIDigest = profile["API"].(map[string]any)["CredentialDigest"].(string)
		p.DBDigest = profile["Database"].(map[string]any)["CredentialDigest"].(string)
		p.SQLLogin = profile["DatabaseUser"].(string)
		return p
	}
	wait("start-slow")
	slow := start("slow", "slow-profile.json", slowProfile)
	wait("start-fast")
	fast := start("fast", "profile.json", fastProfile)
	release := strings.HasPrefix(mode, "replicas-release")
	if release {
		wait("delete")
		changeLifecyclePatch(t, api, false)
		deleteCR()
		awaitPatch(403)
		snapshot("held-before", true)
		signal("denied.ready")
	}
	wait("unlocked")
	awaitReplicaDecision(t, path("slow.jsonl"), "retry")
	if !release {
		awaitReplicaDecision(t, path("slow.jsonl"), "pinned")
	}
	snapshot("after-stale", true)
	signal("stale.ready")
	wait("continue")
	if release {
		changeLifecyclePatch(t, api, true)
	} else {
		deleteCR()
	}
	awaitReplicaDecision(t, path("slow.jsonl"), "released")
	awaitReplicaDecision(t, path("fast.jsonl"), "released")
	snapshot("final", false)
	signal("replicas.ready")
	wait("finish")
	slow.stop(t, false)
	fast.stop(t, false)
	return []*retainProcess{slow, fast}
}
