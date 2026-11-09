package executor_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/json"
	"net/http"
	"os"
	"testing"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/kubemutate"
	"pipeline-tool/internal/aprime/adapters/releasecrypto"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/application/releaseauth"
)

// signProfileBody uses the fixture's real release key and verifies it independently
// before invoking the PEP. A bad signature may not substitute for a profile gate.
func signProfileBody(t *testing.T, e *executor.Expected, l *ledger, p *source, key ed25519.PrivateKey, version string, body []byte) {
	t.Helper()
	e.Command.Context.Expected.CanonicalizationVersion = version
	e.Command.Context.Expected.SpecDigest = digest(body)
	e.Command.Context.Intent.Template = bytes.Clone(body)
	e.Command.Context.Intent.SpecDigest = digest(body)
	var statement map[string]json.RawMessage
	if json.Unmarshal(l.s.Release.Payload, &statement) != nil {
		t.Fatal("fixture release invalid")
	}
	var claims releaseauth.Claims
	if json.Unmarshal(statement["predicate"], &claims) != nil {
		t.Fatal("fixture predicate invalid")
	}
	claims.CanonicalizationVersion = version
	claims.SpecDigest = digest(body)
	statement["predicate"], _ = json.Marshal(claims)
	payload, _ := json.Marshal(statement)
	envelope, err := dsse.Sign(context.Background(), releaseauth.PayloadType, payload, "untrusted-hint", key)
	if err != nil {
		t.Fatal(err)
	}
	l.s.Release = releaseauth.Material{Payload: payload, Envelope: envelope, PayloadDigest: digest(payload)}
	l.s.Command = e.Command
	verifier, err := releaseauth.New(releasecrypto.Verifier{}, l)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = verifier.Verify(context.Background(), l.s.Release, e.Command.Context.Expected, p.policy.Release); err != nil {
		t.Fatal("actual signature must pass before profile refusal", err)
	}
}

func runtimeV2Body(t *testing.T) []byte {
	t.Helper()
	data, err := os.ReadFile("../../internal/aprime/adapters/executorcodec/testdata/create-v2.json")
	if err != nil {
		t.Fatal(err)
	}
	var value map[string]any
	if json.Unmarshal(data, &value) != nil {
		t.Fatal("invalid running profile fixture")
	}
	meta := value["metadata"].(map[string]any)
	meta["namespace"] = "ns"
	meta["annotations"] = map[string]any{"example.invalid/owner": "owner"}
	container := value["spec"].(map[string]any)["template"].(map[string]any)["spec"].(map[string]any)["containers"].([]any)[0].(map[string]any)
	container["image"] = "registry.example.test/app@sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
	body, _ := json.Marshal(value)
	return body
}

func TestSignedV2NeedsIndependentQualificationBeforeConsume(t *testing.T) {
	for _, version := range []string{executor.TemplateBytesV2, executor.TemplateBytesV1, "aprime/deployment-template-bytes/v3"} {
		t.Run(version, func(t *testing.T) {
			f := owned(t, func(http.ResponseWriter, *http.Request) { t.Error("unqualified profile reached HTTP") })
			e, l, p, key, _ := command(t, f)
			body := runtimeV2Body(t)
			wire := executor.Wire{Namespace: "ns", Name: "app", Container: "app", ArtifactDigest: e.Command.Context.Expected.ArtifactDigest, OwnerRef: "owner", OwnerAnnotation: "example.invalid/owner", Body: body}
			if executorcodec.ValidateCreateV2(wire) != nil {
				t.Fatal("valid native v2 positive control refused")
			}
			signProfileBody(t, &e, l, p, key, version, body)
			p.policy.QualificationRef = "operator-says-v2-qualified"
			l.s.QualificationRef = p.policy.QualificationRef
			result, err := service(t, f, l, p).Execute(context.Background(), e)
			if err == nil || result.UseCommitted || l.consumed != 0 || f.handshakes.Load() != 0 || f.hits.Load() != 0 {
				t.Fatalf("unqualified profile consumed or sent: %+v %v", result, err)
			}
		})
	}
}

// acceptingChecks is deliberately weaker than a real authority provider. It
// tests defense at the transport, not a qualified dispatch or policy success.
type acceptingChecks struct{}

func (acceptingChecks) Check(context.Context, executor.Command, executor.Snapshot, executor.Clock) error {
	return nil
}

func TestTransportRejectsUnsupportedVersionBeforeTLS(t *testing.T) {
	for _, version := range []string{"", executor.TemplateBytesV2, "unknown"} {
		t.Run(version, func(t *testing.T) {
			f := owned(t, func(http.ResponseWriter, *http.Request) { t.Error("unsupported version reached HTTP") })
			e, l, _, _, _ := command(t, f)
			e.Command.Context.Expected.CanonicalizationVersion = version
			l.s.Command = e.Command
			creator, err := kubemutate.New(f.server.URL, f.options, f.session)
			if err != nil {
				t.Fatal(err)
			}
			s, err := executor.New(l, acceptingChecks{}, creator)
			if err != nil {
				t.Fatal(err)
			}
			result, err := s.Execute(context.Background(), e)
			if err == nil || !result.UseCommitted || l.consumed != 1 || f.handshakes.Load() != 0 || f.hits.Load() != 0 {
				t.Fatalf("transport inferred a profile or retried: %+v %v", result, err)
			}
		})
	}
}
