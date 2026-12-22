//go:build envtest

package secureworkload

import (
	"bytes"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"reflect"
	"slices"
	"strconv"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"
	public "pipeline-tool/internal/aprime/bootstrap/podoutcomeverify"
)

// TestPublicationReplayEvidenceEnvtest records two sequential native commands,
// independent administrator reads and complete API audit windows for the same CR.
func TestPublicationReplayEvidenceEnvtest(t *testing.T) {
	testPublicationReplay(t, os.Getenv("APRIME_STATUS_REPLAY_DIR"), nil)
}

// TestStorePublicationEnvtest publishes the retained signed control through a
// v2 registration. The API assigns a new fixture UID. Its audit records which
// requests reached the API on replay, on changed input and after CR recreation.
func TestStorePublicationEnvtest(t *testing.T) {
	testPublicationReplay(t, os.Getenv("APRIME_STORE_PUBLICATION_DIR"), newDispatchTargetProbe)
}

// A probe belongs to one private API. Both profiles observe the target around
// deletion. The existing-object profile also observes it after the CR disappears.
type retainTargetProbe struct {
	read             func(string)
	readAfterRemoval func(string)
	verify           func()
}

func testPublicationReplay(t *testing.T, root string, prepareTarget func(*testing.T, *localAPI, string) retainTargetProbe) {
	t.Helper()
	if root == "" {
		root = t.TempDir()
	} else {
		must(t, os.Mkdir(root, 0700))
	}
	capture, profiles := filepath.Join(root, "capture"), filepath.Join(root, "public")
	must(t, os.Mkdir(capture, 0700))
	must(t, os.Mkdir(profiles, 0700))
	binary, input := statusCommandFiles(t, profiles)
	// Provision the actual historical reader stdout, including its outer fields.
	// The fixture operator separately enrolls the UID obtained from this API.
	readerOutput, err := os.ReadFile(filepath.Join(input, "store-read.json"))
	must(t, err)
	writeFixture(t, filepath.Join(input, "receipt.json"), readerOutput)
	api := startAPI(t)
	a := readProfile(t, input)
	u := resource(a.expected.Context.Expected.ResourceName, testNamespace)
	var probe retainTargetProbe
	if prepareTarget != nil {
		probe = prepareTarget(t, api, capture)
		u.SetFinalizers([]string{retainFixtureFinalizer})
		u.Object["spec"].(map[string]any)["clientRequestID"] = "request-one"
	}
	must(t, api.spec.Create(t.Context(), u))
	target := targetOf(readCR(t, api.admin, u.GetName()))
	target.ClusterIdentity = a.expected.Context.Expected.ClusterIdentity
	var pin string
	if prepareTarget != nil {
		pin = enrollArchivedAttempt(t, input, target)
	} else {
		pin = enrollCommand(t, input, target, a.digest)
	}
	var verified bytes.Buffer
	must(t, public.RunRegistered(t.Context(), input, pin, &verified))
	reference := writeFixture(t, filepath.Join(root, "verified.json"), verified.Bytes())
	writeFixture(t, filepath.Join(root, "registration.sha256"), []byte(pin+"\n"))

	const writer = "aprime-publish-one"
	identity := api.user(t, writer, singleResourceRules(target.Name))
	profile := writeFixtureJSON(t, filepath.Join(t.TempDir(), "writer.json"), api.commandProfile(t, identity, pin, target.ClusterIdentity))
	writeFixtureJSON(t, filepath.Join(capture, "before.json"), readCR(t, api.admin, target.Name))
	// This private API has not received any requests by a publisher yet. Start
	// at byte zero so even an unexpected early request reaches the verifier.
	var previous []byte
	for _, phase := range []string{"first", "replay"} {
		command := startStatusCommand(t, binary, profile, input)
		err := command.cmd.Wait()
		writeFixture(t, filepath.Join(capture, phase+".exit"), []byte(strconv.Itoa(command.cmd.ProcessState.ExitCode())+"\n"))
		writeFixture(t, filepath.Join(capture, phase+".stdout.json"), command.stdout.Bytes())
		writeFixture(t, filepath.Join(capture, phase+".stderr.txt"), command.stderr.Bytes())
		writeFixtureJSON(t, filepath.Join(capture, "after-"+phase+".json"), readCR(t, api.admin, target.Name))
		minimum := 2
		if phase == "replay" {
			minimum = 1
		}
		raw := readReplayAudit(t, api.auditFile, previous, minimum)
		writeFixture(t, filepath.Join(capture, phase+".audit.jsonl"), raw[len(previous):])
		if err != nil {
			t.Fatalf("%s: %v: %s", phase, err, &command.stderr)
		}
		previous = raw
	}
	check := exec.CommandContext(t.Context(), "python3", "-I", "-B", "../../../../conformance/gitopshealth/check-status-replay.py",
		capture, "--verified", reference, "--api-group", fixtureGroup, "--writer", writer)
	out, err := check.CombinedOutput()
	if err != nil {
		t.Fatalf("correlate status replay: %v: %s", err, out)
	}
	t.Logf("status replay: %s", out)
	if prepareTarget != nil {
		checkStoreRefusals(t, api, binary, profile, input, capture, target, previous, probe)
	}
}

// The archived SQL predates CR intake. Preserve all its work identifiers and
// use only the UID and generation issued by this stand for the display control.
func enrollArchivedAttempt(t *testing.T, input string, target Target) string {
	t.Helper()
	path := filepath.Join(input, "attempt.json")
	data, err := os.ReadFile(path)
	must(t, err)
	var record verify.AdmittedAttempt
	must(t, json.Unmarshal(data, &record))
	enrolled := &record.Operation.Target
	enrolled.UID, enrolled.Generation = target.UID, target.Generation
	if *enrolled != target {
		t.Fatal("archived attempt and API display target disagree")
	}
	writeFixtureJSON(t, path, record)
	var manifest bytes.Buffer
	must(t, public.PrepareStoreRegistration(t.Context(), input, &manifest))
	writeFixture(t, filepath.Join(input, "registration.json"), manifest.Bytes())
	return outcomecrypto.Digest(manifest.Bytes())
}

func checkStoreRefusals(t *testing.T, api *localAPI, binary, profile, input, capture string, target Target, previous []byte, probe retainTargetProbe) {
	t.Helper()
	current := func() any { return readCR(t, api.admin, target.Name) }
	native := func() *commandRun { return startStatusCommand(t, binary, profile, input) }
	refusal := func(phase, reason string, expectedAudit []string, observe func() any, start func() *commandRun) {
		t.Helper()
		before := observe()
		writeFixtureJSON(t, filepath.Join(capture, "before-"+phase+".json"), before)
		command := start()
		_, diagnostic := command.finish(t)
		if !strings.Contains(diagnostic, reason) {
			t.Fatalf("%s: unexpected refusal %q", phase, diagnostic)
		}
		writeFixture(t, filepath.Join(capture, phase+".exit"), []byte(strconv.Itoa(command.cmd.ProcessState.ExitCode())+"\n"))
		writeFixture(t, filepath.Join(capture, phase+".stdout.json"), command.stdout.Bytes())
		writeFixture(t, filepath.Join(capture, phase+".stderr.txt"), command.stderr.Bytes())
		after := observe()
		writeFixtureJSON(t, filepath.Join(capture, "after-"+phase+".json"), after)
		raw := readReplayAudit(t, api.auditFile, previous, len(expectedAudit))
		window := raw[len(previous):]
		writeFixture(t, filepath.Join(capture, phase+".audit.jsonl"), window)
		events := api.commandAudit(t, target.Name)
		offset := bytes.Count(previous, []byte{'\n'})
		if len(events) < offset || !slices.Equal(events[offset:], expectedAudit) ||
			!reflect.DeepEqual(before, after) {
			t.Fatalf("%s: audit=%v or the administrator's independent reads differ", phase, events)
		}
		t.Logf("%s: exit=%d stdout_bytes=%d writer_events=%v", phase,
			command.cmd.ProcessState.ExitCode(), command.stdout.Len(), events[offset:])
		previous = raw
	}
	path := filepath.Join(input, "attempt.json")
	original, err := os.ReadFile(path)
	must(t, err)
	var changed verify.AdmittedAttempt
	must(t, json.Unmarshal(original, &changed))
	changed.Operation.OperationID = "00000000-0000-0000-0000-000000000001"
	writeFixtureJSON(t, path, changed)
	refusal("changed-attempt", verify.ErrPublication.Error(), nil, current, native)
	writeFixture(t, path, original)

	originalCR := readCR(t, api.admin, target.Name)
	probe.read("active")
	retainBarrier(t, capture, "active", originalCR)
	terminating := markFixtureForDeletion(t, api, originalCR, capture)
	wantRead := []string{"aprime-publish-one get 200"}
	refusal("terminating", ErrProjection.Error(), wantRead, current, native)
	// Also match the generation the API actually returned during deletion.
	// This diagnostic enrollment isolates the deletion check from a stale target.
	matched := target
	matched.Generation = terminating.GetGeneration()
	matchedCommand := commandForTerminatingGeneration(t, binary, profile, input, capture, matched)
	refusal("matching-generation", ErrProjection.Error(), wantRead, current, matchedCommand)
	probe.read("deleting")
	retainBarrier(t, capture, "deleting", terminating)
	held := readCR(t, api.admin, target.Name)
	writeFixtureJSON(t, filepath.Join(capture, "before-teardown.json"), held)
	if !reflect.DeepEqual(held.Object, terminating.Object) {
		t.Fatal("fixture finalizer or resource changed before explicit test teardown")
	}
	probe.read("before-teardown")
	releaseFixtureFinalizer(t, api, terminating)
	absent := func() any { return readMissingResource(t, api, target.Name) }
	refusal("absent", "SecureWorkload GET returned HTTP 404", []string{"aprime-publish-one get 404"}, absent, native)
	if probe.readAfterRemoval != nil {
		probe.readAfterRemoval("absent")
	}
	newObject := resource(target.Name, target.Namespace)
	newObject.Object["spec"] = originalCR.Object["spec"]
	must(t, api.spec.Create(t.Context(), newObject))
	if string(newObject.GetUID()) == target.UID || newObject.GetGeneration() != target.Generation || newObject.Object["status"] != nil {
		t.Fatal("expected a new incarnation without a published status")
	}
	refusal("replacement", ErrProjection.Error(), wantRead, current, native)
	if probe.readAfterRemoval != nil {
		probe.readAfterRemoval("replacement")
	}
	probe.verify()
}

// Wait for complete records from the API's blocking audit. Keep every event
// from either publisher identity, including requests outside the expected path.
func readReplayAudit(t *testing.T, path string, previous []byte, minimum int) []byte {
	t.Helper()
	deadline := time.Now().Add(3 * time.Second)
	for {
		raw, err := os.ReadFile(path)
		must(t, err)
		if len(raw) > 0 && raw[len(raw)-1] != '\n' {
			if time.Now().After(deadline) {
				t.Fatalf("incomplete Kubernetes audit record: %q", raw[bytes.LastIndexByte(raw, '\n')+1:])
			}
			time.Sleep(20 * time.Millisecond)
			continue
		}
		raw, _ = localAuditStreams(t, raw)
		if !bytes.HasPrefix(raw, previous) {
			t.Fatal("audit rotated between status commands")
		}
		if (bytes.Count(raw[len(previous):], []byte{'\n'}) >= minimum && bytes.HasSuffix(raw, []byte{'\n'})) || time.Now().After(deadline) {
			return raw
		}
		time.Sleep(20 * time.Millisecond)
	}
}
