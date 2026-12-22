//go:build envtest

package secureworkload

import (
	"bytes"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/application/outcomesign"
	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"
	public "pipeline-tool/internal/aprime/bootstrap/podoutcomeverify"
	"sigs.k8s.io/controller-runtime/pkg/client"
	"sigs.k8s.io/controller-runtime/pkg/reconcile"
)

// archivedProfile separates operator provisioning from the signer's exported result.
type archivedProfile struct {
	verifier *verify.Service
	expected verify.Expected
	receipt  outcomesign.Result
	asOf     time.Time
	digest   string
}

func readProfile(t *testing.T, dir string) archivedProfile {
	t.Helper()
	cfg, err := public.ReadConfig(filepath.Join(dir, "config.json"))
	must(t, err)
	ports, policy, err := public.Wiring(cfg)
	must(t, err)
	service, err := verify.New(ports, policy)
	must(t, err)
	expected, err := public.ReadExpected(filepath.Join(dir, "expected.json"))
	must(t, err)
	receipt, err := public.ReadSigningReceipt(filepath.Join(dir, "receipt.json"))
	must(t, err)
	retained, err := public.ReadEnvelope(filepath.Join(dir, "envelope.json"))
	must(t, err)
	return archivedProfile{service, expected, receipt, policy.Trust.AsOf, outcomecrypto.Digest(retained)}
}

// corruptSignature changes one signature byte while preserving the exact PAE
// and JSON layout. The export's outer digest matches the modified bytes.
func corruptSignature(t *testing.T, r outcomesign.Result) outcomesign.Result {
	t.Helper()
	var wire struct{ Signatures []struct{ Sig string } }
	must(t, json.Unmarshal(r.Envelope, &wire))
	if len(wire.Signatures) != 1 {
		t.Fatal("expected one archived signature")
	}
	encoded := wire.Signatures[0].Sig
	sig, err := base64.StdEncoding.DecodeString(encoded)
	must(t, err)
	if len(sig) == 0 || bytes.Count(r.Envelope, []byte(encoded)) != 1 {
		t.Fatal("missing or ambiguous signature")
	}
	sig[len(sig)-1] ^= 1
	r.Envelope = bytes.Replace(r.Envelope, []byte(encoded), []byte(base64.StdEncoding.EncodeToString(sig)), 1)
	r.EnvelopeDigest = outcomecrypto.Digest(r.Envelope)
	return r
}

func (api *localAPI) testIssuedPodOutcome(t *testing.T) {
	dir := t.TempDir()
	command := exec.CommandContext(t.Context(), "python3", "-I", "-B",
		"../../../../conformance/podoutcomeverify/check-cluster-reports.py", "--export-public", dir)
	if out, err := command.CombinedOutput(); err != nil {
		t.Fatalf("export archived public receipts: %v: %s", err, out)
	}
	a, b := readProfile(t, filepath.Join(dir, "A")), readProfile(t, filepath.Join(dir, "B"))
	u := resource(a.expected.Context.Expected.ResourceName, testNamespace)
	must(t, api.spec.Create(t.Context(), u))
	enrolled := targetOf(u)
	enrolled.ClusterIdentity = a.expected.Context.Expected.ClusterIdentity
	req := reconcile.Request{NamespacedName: client.ObjectKeyFromObject(u)}
	binding := PodOutcomeBinding{Target: enrolled, EnvelopeDigest: a.digest}
	publisher := func(registration PodOutcomeBinding, receipt outcomesign.Result) *Publisher {
		t.Helper()
		src, err := NewPodOutcomeSource(registration, a.expected, a.verifier, receipt)
		must(t, err)
		p, err := NewPublisher(api.status, api.status.Status(), src, enrolled.ClusterIdentity, enrolled.Namespace, fixtureGroup, time.Minute)
		must(t, err)
		return p
	}

	other := enrolled
	other.ClusterIdentity = b.expected.Context.Expected.ClusterIdentity
	bBinding := PodOutcomeBinding{Target: other, EnvelopeDigest: b.digest}
	if _, err := NewPodOutcomeSource(bBinding, a.expected, a.verifier, a.receipt); !errors.Is(err, ErrProjection) {
		t.Fatalf("different enrolled cluster accepted: %v", err)
	}
	// B is a separately valid report at B's assessment time, under B's roots.
	control, err := NewPodOutcomeSource(bBinding, b.expected, b.verifier, b.receipt)
	must(t, err)
	pb, ok, err := control.Current(t.Context(), other)
	if err != nil || !ok || pb.AttestationDigest != b.receipt.EnvelopeDigest || pb.AttemptID != b.expected.Pod.Work.AttemptID {
		t.Fatalf("independent B control: found=%v err=%v", ok, err)
	}
	t.Logf("profile=B own verification asOf=%s attempt=%s digest=%s", b.asOf.Format(time.RFC3339Nano), pb.AttemptID, pb.AttestationDigest)

	for _, tc := range []struct {
		name   string
		mutate func(outcomesign.Result) outcomesign.Result
		want   error
	}{
		{"foreign_B_under_A", func(outcomesign.Result) outcomesign.Result { return b.receipt }, verify.ErrVerification},
		{"altered_signature", func(r outcomesign.Result) outcomesign.Result { return corruptSignature(t, r) }, verify.ErrVerification},
		{"other_attempt_receipt", func(r outcomesign.Result) outcomesign.Result { r.AttemptID = b.receipt.AttemptID; return r }, ErrProjection},
		{"other_payload_receipt", func(r outcomesign.Result) outcomesign.Result { r.PayloadDigest = b.receipt.PayloadDigest; return r }, ErrProjection},
		{"other_envelope_receipt", func(r outcomesign.Result) outcomesign.Result { r.EnvelopeDigest = b.receipt.EnvelopeDigest; return r }, ErrProjection},
		{"receipt_after_assessment", func(r outcomesign.Result) outcomesign.Result { r.StoredAt = a.asOf.Add(time.Microsecond); return r }, ErrProjection},
		{"receipt_without_time", func(r outcomesign.Result) outcomesign.Result { r.StoredAt = time.Time{}; return r }, ErrProjection},
	} {
		t.Run(tc.name, func(t *testing.T) {
			_, err := publisher(binding, tc.mutate(a.receipt)).Reconcile(t.Context(), req)
			if !errors.Is(err, tc.want) || len(api.wire.responses(u.GetName())) != 0 || readCR(t, api.admin, u.GetName()).Object["status"] != nil {
				t.Fatalf("outcome refusal: error=%v status_PUT=%v", err, api.wire.responses(u.GetName()))
			}
			t.Logf("client_error=%v status_PUT=0", err)
		})
	}
	t.Run("different_enrolled_digest", func(t *testing.T) {
		mismatched := PodOutcomeBinding{Target: enrolled, EnvelopeDigest: b.digest}
		_, err := publisher(mismatched, a.receipt).Reconcile(t.Context(), req)
		if !errors.Is(err, ErrProjection) || len(api.wire.responses(u.GetName())) != 0 || readCR(t, api.admin, u.GetName()).Object["status"] != nil {
			t.Fatalf("different enrolled envelope: error=%v status_PUT=%v", err, api.wire.responses(u.GetName()))
		}
		t.Logf("client_error=%v status_PUT=0", err)
	})
	snapshot(t, "signed_before", readCR(t, api.admin, u.GetName()))
	profileDir := filepath.Join(dir, "A")
	bindingPath := filepath.Join(dir, "binding.json")
	rawBinding, err := json.Marshal(binding)
	must(t, err)
	must(t, os.WriteFile(bindingPath, rawBinding, 0600))
	var manifest bytes.Buffer
	must(t, public.PrepareRegistration(t.Context(), profileDir, bindingPath, &manifest))
	pin := outcomecrypto.Digest(manifest.Bytes())
	must(t, os.WriteFile(filepath.Join(profileDir, "registration.json"), manifest.Bytes(), 0600))
	restart := func(writer client.SubResourceWriter) *Publisher {
		t.Helper()
		registered, err := public.OpenRegistration(profileDir, pin)
		must(t, err)
		src, err := FromPublication(registered)
		must(t, err)
		p, err := NewPublisher(api.status, writer, src, enrolled.ClusterIdentity, enrolled.Namespace, fixtureGroup, time.Minute)
		must(t, err)
		return p
	}
	t.Run("changed_registered_receipt", func(t *testing.T) {
		path := filepath.Join(profileDir, "receipt.json")
		raw, err := os.ReadFile(path)
		must(t, err)
		oldTime := a.receipt.StoredAt.Format(time.RFC3339Nano)
		newTime := a.receipt.StoredAt.Add(time.Microsecond)
		if newTime.After(a.asOf) || bytes.Count(raw, []byte(oldTime)) != 1 {
			t.Fatal("receipt time fixture outside the control interval")
		}
		changed := bytes.Replace(raw, []byte(oldTime), []byte(newTime.Format(time.RFC3339Nano)), 1)
		must(t, os.WriteFile(path, changed, 0600))
		t.Cleanup(func() { must(t, os.WriteFile(path, raw, 0600)) })
		src, err := public.OpenRegistration(profileDir, pin)
		if src != nil || !errors.Is(err, verify.ErrPublication) || len(api.wire.responses(u.GetName())) != 0 ||
			readCR(t, api.admin, u.GetName()).Object["status"] != nil {
			t.Fatalf("receipt change: source=%v error=%v status_PUT=%v", src != nil, err, api.wire.responses(u.GetName()))
		}
		t.Logf("storedAt=%s changedTo=%s client_error=%v status_PUT=0", oldTime, newTime.Format(time.RFC3339Nano), err)
	})
	_, err = restart(lostReply{api.status.Status()}).Reconcile(t.Context(), req)
	if !errors.Is(err, io.ErrUnexpectedEOF) {
		t.Fatalf("expected lost reply after persisted signed status, got %v", err)
	}
	saved := readCR(t, api.admin, u.GetName())
	status := saved.Object["status"].(map[string]any)
	condition := status["conditions"].([]any)[0].(map[string]any)
	w := a.expected.Pod.Work
	if status["operationID"] != w.OperationID || status["effectID"] != w.EffectID || status["attemptID"] != w.AttemptID ||
		status["attestation"].(map[string]any)["digest"] != a.receipt.EnvelopeDigest || status["boundTarget"] != nil ||
		condition["type"] != "Verified" || condition["reason"] != "OutcomeVerifiedAsOf" || status["observedGeneration"] != enrolled.Generation ||
		condition["lastTransitionTime"] != a.receipt.StoredAt.UTC().Format(time.RFC3339Nano) ||
		!strings.Contains(condition["message"].(string), a.asOf.UTC().Format(time.RFC3339Nano)) {
		t.Fatalf("unexpected historical status: %v", status)
	}
	snapshot(t, "signed_verified", saved)
	_, err = restart(api.status.Status()).Reconcile(t.Context(), req)
	must(t, err)
	if got := readCR(t, api.admin, u.GetName()); got.GetResourceVersion() != saved.GetResourceVersion() ||
		!slices.Equal(api.wire.responses(u.GetName()), []int{200}) {
		t.Fatal("repeat published a second status")
	}
	t.Logf("profile=A own asOf=%s storedAt=%s operation=%s effect=%s attempt=%s digest=%s boundTarget=absent status_PUT=[200] first_reply=unexpected_EOF recovered_rv=%s",
		a.asOf.Format(time.RFC3339Nano), a.receipt.StoredAt.Format(time.RFC3339Nano), w.OperationID, w.EffectID, w.AttemptID, a.receipt.EnvelopeDigest, saved.GetResourceVersion())
	latest := readCR(t, api.spec, u.GetName())
	latest.Object["spec"] = map[string]any{"revision": "two"}
	must(t, api.spec.Update(t.Context(), latest))
	_, err = restart(api.status.Status()).Reconcile(t.Context(), req)
	must(t, err)
	stale := readCR(t, api.admin, u.GetName())
	if stale.GetGeneration() != 2 || stale.Object["status"].(map[string]any)["observedGeneration"] != int64(1) {
		t.Fatal("signed result escaped its original generation")
	}
	snapshot(t, "signed_stale", stale)
	must(t, api.admin.Delete(t.Context(), stale))
	replacement := resource(u.GetName(), testNamespace)
	must(t, api.spec.Create(t.Context(), replacement))
	_, err = restart(api.status.Status()).Reconcile(t.Context(), req)
	must(t, err)
	replacement = readCR(t, api.admin, u.GetName())
	if replacement.GetUID() == u.GetUID() || replacement.GetGeneration() != 1 || replacement.Object["status"] != nil ||
		!slices.Equal(api.wire.responses(u.GetName()), []int{200}) {
		t.Fatal("signed result escaped its original UID")
	}
	snapshot(t, "signed_recreated", replacement)
	t.Logf("old_uid=%s new_uid=%s total_status_PUT=%v", u.GetUID(), replacement.GetUID(), api.wire.responses(u.GetName()))
}
