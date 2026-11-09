package observationmatch_test

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"os"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/application/executor"
	match "pipeline-tool/internal/aprime/application/observationmatch"
	outcome "pipeline-tool/internal/aprime/application/outcomepreparation"
)

// v2Fixture supplies real Ed25519 signatures over an explicit defaulted API
// response. Its in-memory store proves no PostgreSQL or live Kubernetes property.
func v2Fixture(t *testing.T) (*fixture, map[string]any) {
	t.Helper()
	f := setup(t)
	body, err := os.ReadFile("../../internal/aprime/adapters/executorcodec/testdata/create-v2.json")
	if err != nil {
		t.Fatal(err)
	}
	var desired map[string]any
	if json.Unmarshal(body, &desired) != nil {
		t.Fatal("v2 fixture")
	}
	meta := desired["metadata"].(map[string]any)
	meta["name"], meta["namespace"] = "test-app", "test-ns"
	meta["annotations"] = map[string]any{"example.invalid/owner": "owned"}
	spec := desired["spec"].(map[string]any)
	spec["selector"].(map[string]any)["matchLabels"] = map[string]any{"app": "test-app"}
	tmpl := spec["template"].(map[string]any)
	tmpl["metadata"].(map[string]any)["labels"] = map[string]any{"app": "test-app"}
	f.expected.Template, _ = json.Marshal(desired)
	f.expected.TemplateDigest = observationcrypto.Digest(f.expected.Template)
	meta["uid"], meta["resourceVersion"], meta["generation"] = "uid-current", "opaque-rv", 1
	meta["creationTimestamp"] = "2026-11-08T00:00:00Z"
	meta["managedFields"] = []any{map[string]any{"manager": "a-prime-executor"}}
	spec["minReadySeconds"], spec["revisionHistoryLimit"], spec["progressDeadlineSeconds"] = 0, 10, 600
	tmpl["metadata"].(map[string]any)["creationTimestamp"] = nil
	pod := tmpl["spec"].(map[string]any)
	pod["restartPolicy"], pod["dnsPolicy"], pod["schedulerName"] = "Always", "ClusterFirst", "default-scheduler"
	pod["terminationGracePeriodSeconds"], pod["enableServiceLinks"], pod["serviceAccount"] = 30, true, "app-runtime"
	c := pod["containers"].([]any)[0].(map[string]any)
	c["terminationMessagePath"], c["terminationMessagePolicy"] = "/dev/termination-log", "File"
	response, _ := json.Marshal(desired)
	f.response(t, response, 200)
	f.service, err = match.NewV2(f.store, observationcrypto.Verifier{}, observationprojection.CodecV2{}, f.scope, f.trust)
	if err != nil {
		t.Fatal(err)
	}
	result, err := inspect(f)
	if err != nil || result.Profile != match.ProfileV2 || result.DesiredState != "fields_match" || result.Incarnation != "unbound" || result.EffectHistory != "unknown" {
		t.Fatalf("defaulted v2 positive: %+v %v", result, err)
	}
	return f, desired
}

func TestV2WitnessDefaultedDeploymentIsNonterminal(t *testing.T) {
	f, _ := v2Fixture(t)
	v1, err := match.New(f.store, observationcrypto.Verifier{}, observationprojection.Codec{}, f.scope, f.trust)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = v1.Inspect(context.Background(), f.expected); err == nil {
		t.Fatal("v1 inspection silently accepted v2")
	}
	f.response(t, []byte(`{"apiVersion":"v1","kind":"Status","reason":"NotFound","code":404,"details":{"group":"apps","kind":"deployments","name":"test-app"}}`), 404)
	r, err := inspect(f)
	if err != nil || r.Profile != match.ProfileV2 || r.DesiredState != "currently_absent" || r.Incarnation != "absent" || r.EffectHistory != "unknown" {
		t.Fatal(r, err)
	}
}

func TestV2InspectorRefusesRetainedV1Body(t *testing.T) {
	f := setup(t)
	if _, err := inspect(f); err != nil {
		t.Fatal("v1 positive", err)
	}
	var err error
	f.service, err = match.NewV2(f.store, observationcrypto.Verifier{}, observationprojection.CodecV2{}, f.scope, f.trust)
	if err != nil {
		t.Fatal(err)
	}
	if r, err := inspect(f); err == nil || r != (match.Result{}) {
		t.Fatalf("v2 inspector accepted unsupported retained v1 profile: %+v %v", r, err)
	}
}

func TestV2WitnessProtectedFieldsAndDefaults(t *testing.T) {
	for _, fault := range []string{"token", "serviceaccount", "host-network", "volume", "empty-volume", "pod-uid", "seccomp", "privileged", "escalation", "capability", "writable", "container-uid", "resource", "env", "command", "sidecar", "image-repository", "image-pull", "replicas", "strategy", "unknown-spec", "bad-default", "null-default", "terminating"} {
		t.Run(fault, func(t *testing.T) {
			f, actual := v2Fixture(t)
			spec := actual["spec"].(map[string]any)
			pod := spec["template"].(map[string]any)["spec"].(map[string]any)
			c := pod["containers"].([]any)[0].(map[string]any)
			sc := c["securityContext"].(map[string]any)
			switch fault {
			case "token":
				pod["automountServiceAccountToken"] = true
			case "serviceaccount":
				pod["serviceAccountName"] = "foreign"
			case "host-network":
				pod["hostNetwork"] = true
			case "volume":
				pod["volumes"] = []any{map[string]any{"name": "bad", "hostPath": map[string]any{"path": "/"}}}
			case "empty-volume":
				pod["volumes"] = []any{}
			case "pod-uid":
				pod["securityContext"].(map[string]any)["runAsUser"] = 0
			case "seccomp":
				pod["securityContext"].(map[string]any)["seccompProfile"] = map[string]any{"type": "Unconfined"}
			case "privileged":
				sc["privileged"] = true
			case "escalation":
				sc["allowPrivilegeEscalation"] = true
			case "capability":
				sc["capabilities"].(map[string]any)["add"] = []any{"NET_ADMIN"}
			case "writable":
				sc["readOnlyRootFilesystem"] = false
			case "container-uid":
				sc["runAsUser"] = 0
			case "resource":
				c["resources"].(map[string]any)["limits"].(map[string]any)["memory"] = "1Gi"
			case "env":
				c["env"] = []any{map[string]any{"name": "BAD", "value": "bad"}}
			case "command":
				c["command"] = []any{"/bin/sh"}
			case "sidecar":
				pod["containers"] = append(pod["containers"].([]any), map[string]any{"name": "foreign"})
			case "image-repository":
				c["image"] = "foreign.invalid/app@sha256:aaaf606c8f1c8e7a42f207066aee82de6d68b20e7a2d70b0dba3cd7cb547c323"
			case "image-pull":
				c["imagePullPolicy"] = "Always"
			case "replicas":
				spec["replicas"] = 2
			case "strategy":
				spec["strategy"].(map[string]any)["type"] = "RollingUpdate"
			case "unknown-spec":
				pod["futurePrivilege"] = nil
			case "bad-default":
				pod["dnsPolicy"] = "Default"
			case "null-default":
				pod["restartPolicy"] = nil
			case "terminating":
				actual["metadata"].(map[string]any)["deletionTimestamp"] = "2026-11-08T00:00:30Z"
			}
			body, _ := json.Marshal(actual)
			f.response(t, body, 200) // Re-sign each actual response with the right key.
			r, err := inspect(f)
			if err != nil || r.DesiredState != "differs" || r.EffectHistory != "unknown" {
				t.Fatalf("unsafe v2 observed fields accepted: %+v %v", r, err)
			}
		})
	}
}

func TestV2WitnessRequiresActualCurrentSignature(t *testing.T) {
	for _, fault := range []string{"signature", "body", "revoked", "epoch", "expired", "pending", "foreign-attempt"} {
		t.Run(fault, func(t *testing.T) {
			f, _ := v2Fixture(t)
			s := &f.store.current.Stored
			switch fault {
			case "signature":
				var envelope map[string]any
				if json.Unmarshal(s.Signed.Envelope, &envelope) != nil {
					t.Fatal("envelope fixture")
				}
				signature := envelope["signatures"].([]any)[0].(map[string]any)
				data, err := base64.StdEncoding.DecodeString(signature["sig"].(string))
				if err != nil {
					t.Fatal(err)
				}
				data[0] ^= 1
				signature["sig"] = base64.StdEncoding.EncodeToString(data)
				s.Signed.Envelope, _ = json.Marshal(envelope)
				s.Signed.SignatureDigest = observationcrypto.Digest(data)
			case "body":
				f.store.current.ResponseBody = append(f.store.current.ResponseBody, ' ')
			case "revoked":
				s.Context.KeyStatus = "revoked"
			case "epoch":
				s.Context.CurrentTrustEpoch++
			case "expired":
				s.Context.DatabaseNow = s.Context.Challenge.ExpiresAt.Add(time.Second)
			case "pending":
				s.Context.RequestState = "issued"
			case "foreign-attempt":
				f.expected.AttemptID = "ffffffff-1111-1111-1111-111111111111"
			}
			if r, err := inspect(f); err == nil || r != (match.Result{}) {
				t.Fatalf("unverified v2 observation released: %+v %v", r, err)
			}
		})
	}
}

func TestV2InspectionCannotEnterV1Outcome(t *testing.T) {
	_, _, service, expected := outcomeFixture(t)
	if _, err := service.Prepare(context.Background(), expected); err != nil {
		t.Fatal("v1 outcome positive", err)
	}
	v2, _ := v2Fixture(t)
	expected.Context.Expected.CanonicalizationVersion = executor.TemplateBytesV2
	expected.Work.Template, expected.Work.TemplateDigest = v2.expected.Template, v2.expected.TemplateDigest
	expected.Context.Expected.SpecDigest = expected.Work.TemplateDigest
	expected.Context.Intent.SpecDigest, expected.Context.Intent.Template = expected.Work.TemplateDigest, expected.Work.Template
	control := expected
	control.Context.Expected.CanonicalizationVersion = executor.TemplateBytesV1
	if !outcome.ValidExpected(control) {
		t.Fatal("profile refusal fixture is inconsistent for another reason")
	}
	if outcome.ValidExpected(expected) {
		t.Fatal("v2 work acquired the old v1 outcome profile")
	}
	material, err := service.Prepare(context.Background(), expected)
	if err == nil || len(material.Statement) != 0 || material.Digest != "" {
		t.Fatal("v2 inspection became a v1 signed outcome candidate", err)
	}
}
