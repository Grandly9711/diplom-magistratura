package executor

import (
	"context"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/kubesession"
	app "pipeline-tool/internal/aprime/application/executor"
)

func TestUnqualifiedBodyProfileStopsBeforeCapabilityComposition(t *testing.T) {
	v1 := []byte(`{"apiVersion":"apps/v1","kind":"Deployment","metadata":{"name":"app","namespace":"ns","annotations":{"example.invalid/owner":"owner"}},"spec":{"replicas":1,"selector":{"matchLabels":{"app":"app"}},"template":{"metadata":{"labels":{"app":"app"}},"spec":{"containers":[{"name":"app","image":"registry.example.test/app@sha256:` + strings.Repeat("a", 64) + `"}]}}}}`)
	v2, err := os.ReadFile("../../adapters/executorcodec/testdata/create-v2.json")
	if err != nil {
		t.Fatal(err)
	}
	for _, version := range []string{"", app.TemplateBytesV2, "unknown", app.TemplateBytesV1} {
		t.Run(version, func(t *testing.T) {
			body, namespace, owner, artifact := v1, "ns", "owner", "sha256:"+strings.Repeat("a", 64)
			if version == app.TemplateBytesV2 {
				body, namespace, owner = v2, "aprime-pod-v2", "candidate-owner"
				artifact = "sha256:aaaf606c8f1c8e7a42f207066aee82de6d68b20e7a2d70b0dba3cd7cb547c323"
			}
			if version == app.TemplateBytesV1 || version == app.TemplateBytesV2 {
				if err := executorcodec.ValidateCreateProfile(version, app.Wire{Namespace: namespace, Name: "app", Container: "app", OwnerRef: owner, OwnerAnnotation: "example.invalid/owner", ArtifactDigest: artifact, Body: body}); err != nil {
					t.Fatal("profile oracle used an invalid body", err)
				}
			}
			config := map[string]any{"Version": "aprime-executor/v1", "PolicyFile": "/not-opened/policy", "CheckpointDirectory": "/not-opened/checkpoint"}
			request := map[string]any{"Template": body, "MarkerVersion": 1, "Expected": map[string]any{"Command": map[string]any{
				"OwnerRef": owner, "OwnerAnnotation": "example.invalid/owner", "Context": map[string]any{"Expected": map[string]any{
					"canonicalizationVersion": version, "namespace": namespace, "deploymentName": "app", "container": "app", "artifactDigest": artifact}}}}}
			dir := t.TempDir()
			cfg, _ := json.Marshal(config)
			req, _ := json.Marshal(request)
			if os.WriteFile(filepath.Join(dir, "config"), cfg, 0600) != nil || os.WriteFile(filepath.Join(dir, "request"), req, 0600) != nil {
				t.Fatal("write fixture")
			}
			var decodedConfig Config
			var decodedRequest Request
			if read(filepath.Join(dir, "config"), &decodedConfig, 65536) != nil || read(filepath.Join(dir, "request"), &decodedRequest, 3<<20) != nil {
				t.Fatal("profile oracle used an invalid decoding fixture")
			}
			result, err := Run(context.Background(), filepath.Join(dir, "config"), filepath.Join(dir, "request"))
			if version == app.TemplateBytesV1 {
				if !errors.Is(err, kubesession.ErrCapture) {
					t.Fatal("valid v1 profile never reached the next composition boundary", err)
				}
				return
			}
			// Without the explicit profile guard Capture returns a session error;
			// that setup failure is not an acceptable profile refusal.
			if !errors.Is(err, ErrConfiguration) || result.UseCommitted {
				t.Fatalf("unqualified profile entered capability composition: %+v %v", result, err)
			}
		})
	}
}

// Rejections must occur before opening any configured credentials/DB/transport.
// This tests the driving boundary, not a second copy of PEP decisions.
func TestAmbiguousBootstrapBeforeCapabilities(t *testing.T) {
	control := filepath.Join(t.TempDir(), "bootstrap")
	if err := os.WriteFile(control, []byte(`{"Version":"aprime-executor/v1"}`), 0600); err != nil {
		t.Fatal(err)
	}
	var valid Config
	if err := read(control, &valid, 65536); err != nil || valid.Version != "aprime-executor/v1" {
		t.Fatal("positive decoding control: ", err)
	}
	for _, data := range []string{
		`{"Version":"aprime-executor/v1","Version":"other"}`,
		`{"Version":"aprime-executor/v1","version":"other"}`,
		`{"Version":"aprime-executor/v1","Anchor":null}`,
		`{"Version":"aprime-executor/v1","Anchor":{"KeyID":"a","KeyID":"b"}}`,
		`{"Version":"aprime-executor/v1","Database":{"TLS":{"ServerName":"a","servername":"b"}}}`,
		`{"Version":"aprime-executor/v1","Unknown":"credential"}`,
		"{\"Version\":\"aprime-executor/v1\",\"PolicyFile\":\"\xff\"}",
		`{"Version":"aprime-executor/v1","PolicyFile":"\ud800"}`,
		`{"Version":"aprime-executor/v1"} {}`,
	} {
		t.Run(data, func(t *testing.T) {
			p := filepath.Join(t.TempDir(), "bootstrap")
			if os.WriteFile(p, []byte(data), 0600) != nil {
				t.Fatal("write")
			}
			var cfg Config
			if read(p, &cfg, 65536) == nil {
				t.Fatal("ambiguous bootstrap decoded before capabilities")
			}
			result, err := Run(context.Background(), p, "/not-opened/request")
			if !errors.Is(err, ErrConfiguration) || result.UseCommitted {
				t.Fatalf("ambiguous config reached capabilities: %+v %v", result, err)
			}
		})
	}
}

func TestStrictRetainedRequestShape(t *testing.T) {
	for _, data := range []string{`{"Expected":null}`, `{"Template":"YQ==","template":"Yg=="}`, `{"Expected":{"Command":{"Context":{"Intent":{"Template":"YQ=="}}}}}`, `{"Template":"YQ==\n"}`, `{"Template":"YR=="}`, `{"MarkerVersion":1.5}`} {
		p := filepath.Join(t.TempDir(), "request")
		os.WriteFile(p, []byte(data), 0600)
		var r Request
		if read(p, &r, 3<<20) == nil {
			t.Fatal("ambiguous retained request accepted: " + data)
		}
	}
}
