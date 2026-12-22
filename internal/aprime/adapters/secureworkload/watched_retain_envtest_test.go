//go:build envtest

package secureworkload

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	rbac "k8s.io/api/rbac/v1"
	metav1 "k8s.io/apimachinery/pkg/apis/meta/v1"
	"k8s.io/apimachinery/pkg/fields"
	"k8s.io/client-go/rest"
	"sigs.k8s.io/controller-runtime/pkg/cache"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/manager"
	metrics "sigs.k8s.io/controller-runtime/pkg/metrics/server"
)

const retainWatchUser = "retain-watch-status"

// watchedEvents returns complete audit records for this test identity. A log
// write may still be in progress while the manager is serving a request.
func watchedEvents(t *testing.T, path, user string) []watchedEvent {
	t.Helper()
	raw, err := os.ReadFile(path)
	must(t, err)
	var events []watchedEvent
	for line := range bytes.Lines(raw) {
		if line[len(line)-1] != '\n' {
			continue
		}
		var e watchedEvent
		must(t, json.Unmarshal(line, &e))
		if e.User.Username == user {
			events = append(events, e)
		}
	}
	return events
}

// watchedEvent adds audit time, user agent and response object to the API event used in
// the watch experiment. These fields tie a completed request to an observed object
// version and caller.
type watchedEvent struct {
	localAuditEvent
	StageTimestamp time.Time
	UserAgent      string
	ResponseObject struct{ Metadata metav1.ObjectMeta }
}

func awaitWatchedGET(t *testing.T, api *localAPI, user, agent, uid, version string, deleting bool, after time.Time) {
	t.Helper()
	eventually(t, func() bool {
		for _, e := range watchedEvents(t, api.auditFile, user) {
			meta := e.ResponseObject.Metadata
			if e.Stage == "ResponseComplete" && e.Verb == "get" && e.ResponseStatus.Code == 200 && e.UserAgent == agent && !e.StageTimestamp.Before(after) &&
				string(meta.UID) == uid && meta.ResourceVersion == version && (meta.DeletionTimestamp != nil) == deleting {
				return true
			}
		}
		return false
	})
}

// TestRetainWatchProcess runs the registered publisher in its own process.
// Its private enrollment contains only the watcher's API credentials. The
// projection comes from the admitted operation. The long refresh isolates
// changes delivered through the Kubernetes watch.
func TestRetainWatchProcess(t *testing.T) {
	dir, phase := os.Getenv("APRIME_WATCHED_RETAIN_DIR"), os.Getenv("APRIME_WATCHED_PHASE")
	if dir == "" || (phase != "initial" && phase != "restarted") {
		t.Skip("requires the private controller fixture")
	}
	var cfg rest.Config
	raw, err := os.ReadFile(filepath.Join(dir, "watch-login.json"))
	must(t, err)
	var login watchLogin
	must(t, json.Unmarshal(raw, &login))
	cfg.Host = login.Host
	cfg.CAData, cfg.CertData, cfg.KeyData = login.CA, login.Certificate, login.Key
	cfg.UserAgent = "aprime-retain-observation/" + phase
	var projection Projection
	raw, err = os.ReadFile(filepath.Join(dir, "projection.json"))
	must(t, err)
	must(t, json.Unmarshal(raw, &projection))
	var calls atomic.Int32
	source := projectionSource(func(_ context.Context, target Target) (Projection, bool, error) {
		calls.Add(1)
		if target != projection.Target {
			return Projection{}, false, nil
		}
		return projection, true, nil
	})
	mgr, err := manager.New(&cfg, manager.Options{
		Cache: cache.Options{DefaultNamespaces: map[string]cache.Config{testNamespace: {
			FieldSelector: fields.OneTermEqualSelector("metadata.name", projection.Target.Name),
		}}},
		Metrics: metrics.Options{BindAddress: "0"}, HealthProbeBindAddress: "0", PprofBindAddress: "0",
	})
	must(t, err)
	must(t, Register(mgr, source, projection.Target.ClusterIdentity, testNamespace, fixtureGroup, time.Hour))
	ctx, cancel := context.WithCancel(t.Context())
	done := make(chan error, 1)
	go func() { done <- mgr.Start(ctx) }()
	defer cancel()
	awaitDispatchSignal(t, filepath.Join(dir, phase+".stop"))
	cancel()
	select {
	case err := <-done:
		must(t, err)
	case <-time.After(12 * time.Second):
		t.Fatal("registered status manager did not stop")
	}
	writeFixtureJSON(t, filepath.Join(dir, phase+"-process.json"), map[string]any{
		"pid": os.Getpid(), "user_agent": cfg.UserAgent, "source_reads": calls.Load(),
	})
}

// watchLogin describes a fixture watch client's API host, CA and TLS credential inputs.
// The envtest runner provisions the enrolled identity before starting the command.
type watchLogin struct {
	Host                 string
	CA, Certificate, Key []byte
}

func startWatchProcess(t *testing.T, dir, phase string) func() {
	t.Helper()
	binary, err := os.Executable()
	must(t, err)
	cmd := exec.CommandContext(t.Context(), binary, "-test.run=^TestRetainWatchProcess$", "-test.timeout=160s")
	cmd.Env = []string{"APRIME_WATCHED_RETAIN_DIR=" + dir, "APRIME_WATCHED_PHASE=" + phase}
	cmd.Stdout, cmd.Stderr = os.Stderr, os.Stderr
	must(t, cmd.Start())
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()
	stop := sync.OnceFunc(func() {
		writeFixture(t, filepath.Join(dir, phase+".stop"), nil)
		select {
		case err := <-done:
			if err != nil {
				t.Error(err)
			}
		case <-time.After(15 * time.Second):
			_ = cmd.Process.Kill()
			<-done
			t.Error("watch process did not stop")
		}
	})
	t.Cleanup(stop)
	return stop
}

// TestWatchedRetainEnvtest serves one held CR to two successive manager
// instances. The external driver samples the real primary after each instance
// has read the deleting revision, before the separate operator control.
func TestWatchedRetainEnvtest(t *testing.T) {
	dir := os.Getenv("APRIME_WATCHED_RETAIN_DIR")
	if dir == "" {
		t.Skip("requires the coordinated PostgreSQL stand")
	}
	api := startAPI(t)
	live := resource("release", testNamespace)
	live.Object["spec"] = map[string]any{"revision": "one", "clientRequestID": "retain-watch-one"}
	live.SetFinalizers([]string{retainFixtureFinalizer})
	must(t, api.spec.Create(t.Context(), live))
	active := readCR(t, api.admin, live.GetName())
	writeFixtureJSON(t, filepath.Join(dir, "active.json"), active)
	writeFixtureJSON(t, filepath.Join(dir, "target.json"), map[string]string{
		"cluster": fixtureCluster, "endpoint": api.statusConfig.Host, "spki": api.serverSPKI(t),
	})
	writeFixture(t, filepath.Join(dir, "active.ready"), nil)
	awaitDispatchSignal(t, filepath.Join(dir, "admitted"))
	rows, err := os.ReadFile(filepath.Join(dir, "projection.json"))
	must(t, err)
	var projection Projection
	must(t, json.Unmarshal(rows, &projection))
	if projection.Target != targetOf(active) || projection.Phase != "Accepted" || projection.OperationID == "" {
		t.Fatal("the fixture projection must belong to the admitted CR")
	}

	cfg := api.user(t, retainWatchUser, []rbac.PolicyRule{
		{APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads"}, ResourceNames: []string{"release"}, Verbs: []string{"get", "list", "watch"}},
		{APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads/status"}, ResourceNames: []string{"release"}, Verbs: []string{"update"}},
	})
	deleteConfig := api.user(t, "retain-delete-fixture", []rbac.PolicyRule{
		{APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads"}, ResourceNames: []string{"release"}, Verbs: []string{"delete"}},
	})
	deleter, err := client.New(deleteConfig, client.Options{})
	must(t, err)
	const initial, restarted = "aprime-retain-observation/initial", "aprime-retain-observation/restarted"
	writeFixtureJSON(t, filepath.Join(dir, "watch-login.json"), watchLogin{cfg.Host, cfg.CAData, cfg.CertData, cfg.KeyData})
	stop := startWatchProcess(t, dir, "initial")
	eventually(t, func() bool {
		status, _ := readCR(t, api.admin, "release").Object["status"].(map[string]any)
		return status["operationID"] == projection.OperationID
	})
	saved := readCR(t, api.admin, "release")
	uid, rv := saved.GetUID(), saved.GetResourceVersion()
	awaitWatchedGET(t, api, retainWatchUser, initial, string(uid), rv, false, time.Time{})
	withRetain := os.Getenv("APRIME_RETAIN_EXECUTABLE") != ""
	var stopRetain func()
	if withRetain {
		prepareLifecycleProfile(t, api, dir)
		var started time.Time
		stopRetain, started = startLifecycle(t, dir, "initial")
		awaitWatchedGET(t, api, lifecycleUser, lifecycleAgent, string(uid), rv, false, started)
	}
	writeFixtureJSON(t, filepath.Join(dir, "accepted.json"), saved)
	writeFixture(t, filepath.Join(dir, "accepted.ready"), nil)
	awaitDispatchSignal(t, filepath.Join(dir, "delete"))
	must(t, deleter.Delete(t.Context(), saved.DeepCopy(), client.Preconditions{UID: &uid, ResourceVersion: &rv}))
	pending := readCR(t, api.admin, "release")
	if pending.GetUID() != uid || pending.GetDeletionTimestamp() == nil || pending.GetResourceVersion() == rv {
		t.Fatal("expected the registered CR to remain present with deletionTimestamp")
	}
	heldRV := pending.GetResourceVersion()
	writeFixtureJSON(t, filepath.Join(dir, "deleting.json"), pending)
	awaitWatchedGET(t, api, retainWatchUser, initial, string(uid), heldRV, true, time.Time{})
	writeFixture(t, filepath.Join(dir, "initial.ready"), nil)
	awaitDispatchSignal(t, filepath.Join(dir, "restart"))
	stop()
	if withRetain {
		stopRetain()
		var started time.Time
		stopRetain, started = startLifecycle(t, dir, "restarted")
		awaitWatchedGET(t, api, lifecycleUser, lifecycleAgent, string(uid), heldRV, true, started)
	}
	stopAgain := startWatchProcess(t, dir, "restarted")
	awaitWatchedGET(t, api, retainWatchUser, restarted, string(uid), heldRV, true, time.Time{})
	writeFixture(t, filepath.Join(dir, "restarted.ready"), nil)
	awaitDispatchSignal(t, filepath.Join(dir, "finish"))
	stopAgain()
	if withRetain {
		stopRetain()
	}
	eventually(t, func() bool {
		complete := map[string]bool{}
		for _, e := range watchedEvents(t, api.auditFile, retainWatchUser) {
			if e.Stage == "ResponseComplete" && e.Verb == "watch" && e.ResponseStatus.Code == 200 {
				complete[e.UserAgent] = true
			}
		}
		return complete[initial] && complete[restarted]
	})
	capture, err := os.ReadFile(api.auditFile)
	must(t, err)
	writeFixture(t, filepath.Join(dir, "controller.audit.jsonl"), capture)
	writeFixtureJSON(t, filepath.Join(dir, "final.json"), readCR(t, api.admin, "release"))
}
