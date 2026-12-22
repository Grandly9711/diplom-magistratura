//go:build envtest

package secureworkload

import (
	"bytes"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"maps"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"slices"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	public "pipeline-tool/internal/aprime/bootstrap/podoutcomeverify"

	rbac "k8s.io/api/rbac/v1"
	"k8s.io/client-go/rest"
)

// commandAudit reads the API server's metadata-only audit, including non-resource
// requests by either command identity. Discovery or a broader path fails the test.
func (api *localAPI) commandAudit(t *testing.T, name string) []string {
	t.Helper()
	data, err := os.ReadFile(api.auditFile)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	must(t, err)
	var events []string
	want := "/apis/" + fixtureGroup + "/v1alpha1/namespaces/" + testNamespace + "/secureworkloads/" + name
	// A read concurrent with the audit writer may end within the last event.
	complete := data[:bytes.LastIndexByte(data, '\n')+1]
	writers, _ := localAuditStreams(t, complete)
	for _, line := range bytes.Split(writers, []byte{'\n'}) {
		if len(line) == 0 {
			continue
		}
		var e localAuditEvent
		must(t, json.Unmarshal(line, &e))
		if e.Stage != "ResponseComplete" || (e.Verb == "get" && e.RequestURI != want) ||
			(e.Verb == "update" && e.RequestURI != want+"/status?fieldManager=aprime-status") ||
			(e.Verb != "get" && e.Verb != "update") {
			t.Fatalf("unexpected authenticated request %s %s %s", e.Stage, e.Verb, e.RequestURI)
		}
		events = append(events, fmt.Sprintf("%s %s %d", e.User.Username, e.Verb, e.ResponseStatus.Code))
	}
	return events
}

func writeFixture(t *testing.T, path string, data []byte) string {
	t.Helper()
	must(t, os.WriteFile(path, data, 0600))
	return path
}

func writeFixtureJSON(t *testing.T, path string, value any) string {
	t.Helper()
	raw, err := json.Marshal(value)
	must(t, err)
	return writeFixture(t, path, raw)
}

func enrollCommand(t *testing.T, input string, target Target, digest string) string {
	t.Helper()
	binding := writeFixtureJSON(t, filepath.Join(t.TempDir(), "binding.json"), PodOutcomeBinding{Target: target, EnvelopeDigest: digest})
	var manifest bytes.Buffer
	must(t, public.PrepareRegistration(t.Context(), input, binding, &manifest))
	writeFixture(t, filepath.Join(input, "registration.json"), manifest.Bytes())
	return outcomecrypto.Digest(manifest.Bytes())
}

func (api *localAPI) serverSPKI(t *testing.T) string {
	t.Helper()
	// The local operator reads the TLS server certificate at enrollment, before
	// starting any client, rather than accepting a pin offered on the connection.
	raw, err := os.ReadFile(filepath.Join(api.environment.ControlPlane.GetAPIServer().CertDir, "apiserver.crt"))
	must(t, err)
	server, _ := pem.Decode(raw)
	if server == nil {
		t.Fatal("missing fixture server certificate")
	}
	cert, err := x509.ParseCertificate(server.Bytes)
	must(t, err)
	return outcomecrypto.Digest(cert.RawSubjectPublicKeyInfo)
}

func (api *localAPI) commandProfile(t *testing.T, cfg *rest.Config, registration, cluster string) map[string]any {
	t.Helper()
	dir := t.TempDir()
	origin, err := url.Parse(cfg.Host)
	must(t, err)
	writer, _ := pem.Decode(cfg.CertData)
	if writer == nil {
		t.Fatal("missing fixture writer certificate")
	}
	return map[string]any{"Version": "aprime-secureworkload-status/v1", "APIGroup": fixtureGroup,
		"ClusterIdentity": cluster, "APIAddress": origin.Host, "RegistrationDigest": registration,
		"CADigest": outcomecrypto.Digest(cfg.CAData), "CredentialDigest": outcomecrypto.Digest(writer.Bytes),
		"TLS": securetls.Options{CAFile: writeFixture(t, filepath.Join(dir, "ca.pem"), cfg.CAData),
			CertificateFile: writeFixture(t, filepath.Join(dir, "cert.pem"), cfg.CertData),
			KeyFile:         writeFixture(t, filepath.Join(dir, "key.pem"), cfg.KeyData),
			ServerName:      origin.Hostname(), LeafSPKIDigest: api.serverSPKI(t)}}
}

// commandRun owns a started Retain command and its captured output streams. The envtest
// harness waits for completion so process exit and emitted decisions can be attributed to
// the same invocation.
type commandRun struct {
	cmd            *exec.Cmd
	stdout, stderr bytes.Buffer
}

func startStatusCommand(t *testing.T, binary, profile, directory string) *commandRun {
	t.Helper()
	r := &commandRun{cmd: exec.CommandContext(t.Context(), binary, "run-once", profile, directory)}
	r.cmd.Stdout, r.cmd.Stderr = &r.stdout, &r.stderr
	must(t, r.cmd.Start())
	return r
}

func (r *commandRun) finish(t *testing.T) (StatusReceipt, string) {
	t.Helper()
	err := r.cmd.Wait()
	if err == nil {
		var receipt StatusReceipt
		must(t, json.Unmarshal(r.stdout.Bytes(), &receipt))
		return receipt, ""
	}
	var failure *exec.ExitError
	if !errors.As(err, &failure) || failure.ExitCode() != 1 || r.stdout.Len() != 0 || r.stderr.Len() == 0 {
		t.Fatalf("unexpected command exit=%v stdout_bytes=%d stderr=%s", err, r.stdout.Len(), &r.stderr)
	}
	return StatusReceipt{}, strings.TrimSpace(r.stderr.String())
}

func statusCommandFiles(t *testing.T, dir string) (binary, input string) {
	t.Helper()
	export := exec.CommandContext(t.Context(), "python3", "-I", "-B", "../../../../conformance/podoutcomeverify/check-cluster-reports.py", "--export-public", dir)
	if out, err := export.CombinedOutput(); err != nil {
		t.Fatalf("export: %v: %s", err, out)
	}
	binary = filepath.Join(t.TempDir(), "aprime-secureworkload-status")
	build := exec.CommandContext(t.Context(), "go", "build", "-mod=readonly", "-buildvcs=false", "-race", "-o", binary, ".")
	build.Dir = "../../../../cmd/aprime-secureworkload-status"
	if out, err := build.CombinedOutput(); err != nil {
		t.Fatalf("build status command: %v: %s", err, out)
	}
	return binary, filepath.Join(dir, "A")
}

func singleResourceRules(name string) []rbac.PolicyRule {
	return []rbac.PolicyRule{
		{APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads"}, ResourceNames: []string{name}, Verbs: []string{"get"}},
		{APIGroups: []string{fixtureGroup}, Resources: []string{"secureworkloads/status"}, ResourceNames: []string{name}, Verbs: []string{"update"}},
	}
}

// TestRegisteredStatusCommandEnvtest starts the shipped executable with a
// name-restricted role. The independent API audit and administrator read are
// the witnesses for publication, replay, refusal and competing processes.
func TestRegisteredStatusCommandEnvtest(t *testing.T) {
	api := startAPI(t)
	dir := t.TempDir()
	binary, input := statusCommandFiles(t, dir)
	a := readProfile(t, input)
	u := resource(a.expected.Context.Expected.ResourceName, testNamespace)
	must(t, api.spec.Create(t.Context(), u))
	target := targetOf(u)
	target.ClusterIdentity = a.expected.Context.Expected.ClusterIdentity
	pin := enrollCommand(t, input, target, a.digest)
	rules := singleResourceRules(target.Name)
	writerConfig := api.user(t, "aprime-publish-one", rules)
	writer := api.commandProfile(t, writerConfig, pin, target.ClusterIdentity)
	reader := api.commandProfile(t, api.user(t, "aprime-publish-read", rules[:1]), pin, target.ClusterIdentity)
	profilePath := filepath.Join(dir, "writer.json")
	writeFixtureJSON(t, profilePath, writer)
	foreign := outcomecrypto.Digest([]byte("other enrollment"))
	for _, field := range []string{"RegistrationDigest", "ClusterIdentity", "CADigest", "CredentialDigest", "server SPKI"} {
		t.Run(field, func(t *testing.T) {
			bad := maps.Clone(writer)
			if field == "server SPKI" {
				options := writer["TLS"].(securetls.Options)
				options.LeafSPKIDigest = foreign
				bad["TLS"] = options
			} else {
				bad[field] = foreign
			}
			_, diag := startStatusCommand(t, binary, writeFixtureJSON(t, filepath.Join(dir, "invalid.json"), bad), input).finish(t)
			reason := "status API profile rejected"
			if field == "server SPKI" {
				reason = "server SPKI mismatch"
			} else if field == "RegistrationDigest" {
				reason = "publication rejected"
			}
			if !strings.Contains(diag, reason) || len(api.commandAudit(t, target.Name)) != 0 || readCR(t, api.admin, target.Name).Object["status"] != nil {
				t.Fatalf("invalid %s yielded %q, audit=%v", field, diag, api.commandAudit(t, target.Name))
			}
			t.Logf("profile=%s exit=1 stdout_bytes=0 authenticated_requests=0", field)
		})
	}
	t.Run("scope_and_replay", func(t *testing.T) {
		readPath := writeFixtureJSON(t, filepath.Join(dir, "reader.json"), reader)
		_, diag := startStatusCommand(t, binary, readPath, input).finish(t)
		if !strings.Contains(diag, "PUT returned HTTP 403") || readCR(t, api.admin, target.Name).Object["status"] != nil {
			t.Fatalf("read-only profile: %s", diag)
		}
		readAudit := []string{"aprime-publish-read get 200", "aprime-publish-read update 403"}
		eventually(t, func() bool { return len(api.commandAudit(t, target.Name)) >= len(readAudit) })
		if !slices.Equal(api.commandAudit(t, target.Name), readAudit) {
			t.Fatalf("read-only audit=%v", api.commandAudit(t, target.Name))
		}
		t.Logf("read_only exit=1 stdout_bytes=0 audit=%v", readAudit)
		first := startStatusCommand(t, binary, profilePath, input)
		second := startStatusCommand(t, binary, profilePath, input)
		var outcomes []string
		var committed StatusReceipt
		for _, proc := range []*commandRun{first, second} {
			result, diag := proc.finish(t)
			if diag != "" {
				if !strings.Contains(diag, "PUT returned HTTP 409") {
					t.Fatalf("concurrent command: %s", diag)
				}
				outcomes = append(outcomes, "conflict")
				continue
			}
			if result.AttestationDigest != a.digest || !result.AsOf.Equal(a.asOf) || result.Target != target {
				t.Fatalf("wrong signed result: %+v", result)
			}
			outcomes = append(outcomes, result.Action)
			if result.Action == "updated" {
				committed = result
			}
		}
		slices.Sort(outcomes)
		if !slices.Equal(outcomes, []string{"conflict", "updated"}) && !slices.Equal(outcomes, []string{"unchanged", "updated"}) {
			t.Fatalf("concurrent actions: %v", outcomes)
		}
		saved := readCR(t, api.admin, target.Name)
		status := saved.Object["status"].(map[string]any)
		if saved.GetResourceVersion() != committed.ResourceVersion || status["observedGeneration"] != target.Generation ||
			status["attestation"].(map[string]any)["digest"] != a.digest || status["attemptID"] != a.expected.Pod.Work.AttemptID ||
			!reflect.DeepEqual(saved.Object["spec"], u.Object["spec"]) {
			t.Fatalf("committed object differs: rv=%s status=%v", saved.GetResourceVersion(), status)
		}
		replay, diag := startStatusCommand(t, binary, profilePath, input).finish(t)
		if diag != "" || replay.Action != "unchanged" || replay.ResourceVersion != committed.ResourceVersion {
			t.Fatalf("fresh process: %+v %s", replay, diag)
		}
		latest := readCR(t, api.spec, target.Name)
		latest.Object["spec"] = map[string]any{"revision": "two"}
		must(t, api.spec.Update(t.Context(), latest))
		_, diag = startStatusCommand(t, binary, profilePath, input).finish(t)
		stale := readCR(t, api.admin, target.Name)
		if !strings.Contains(diag, ErrProjection.Error()) || stale.GetGeneration() != 2 || stale.Object["status"].(map[string]any)["observedGeneration"] != int64(1) {
			t.Fatalf("changed generation: %s", diag)
		}
		must(t, api.admin.Delete(t.Context(), stale))
		must(t, api.spec.Create(t.Context(), resource(target.Name, target.Namespace)))
		_, diag = startStatusCommand(t, binary, profilePath, input).finish(t)
		recreated := readCR(t, api.admin, target.Name)
		if !strings.Contains(diag, ErrProjection.Error()) || recreated.GetUID() == saved.GetUID() || recreated.Object["status"] != nil {
			t.Fatalf("replacement: %s", diag)
		}
		want := []string{"aprime-publish-one update 200"}
		for range 5 { // two competing reads, replay, new generation, new UID
			want = append(want, "aprime-publish-one get 200")
		}
		if outcomes[0] == "conflict" {
			want = append(want, "aprime-publish-one update 409")
		}
		eventually(t, func() bool { return len(api.commandAudit(t, target.Name)) >= len(readAudit)+len(want) })
		got := api.commandAudit(t, target.Name)[len(readAudit):]
		t.Logf("processes=%v saved_rv=%s replay=%s generation=%d observed=1 original_uid=%s replacement_uid=%s writer_audit=%v",
			outcomes, committed.ResourceVersion, replay.Action, stale.GetGeneration(), saved.GetUID(), recreated.GetUID(), got)
		slices.Sort(got)
		slices.Sort(want)
		if !slices.Equal(got, want) {
			t.Fatalf("unexpected API calls: %v, want %v", got, want)
		}
	})
	t.Run("lost_committed_reply", func(t *testing.T) {
		api.testLostCommandReply(t, binary, input, writer, writerConfig, target.Name, a.digest)
	})
	if path := os.Getenv("APRIME_STATUS_AUDIT"); path != "" {
		raw, err := os.ReadFile(api.auditFile)
		must(t, err)
		out, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		must(t, err)
		_, writeErr := out.Write(raw)
		closeErr := out.Close()
		must(t, writeErr)
		must(t, closeErr)
	}
}
