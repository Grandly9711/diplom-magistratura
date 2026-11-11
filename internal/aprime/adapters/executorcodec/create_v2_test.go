package executorcodec_test

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"os"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/application/executor"
)

func TestCreateV2SchemaIdentityAndExplicitVersion(t *testing.T) {
	schema, err := os.ReadFile("testdata/create-v2.schema.json")
	if err != nil {
		t.Fatal(err)
	}
	h := sha256.Sum256(schema)
	if "sha256:"+hex.EncodeToString(h[:]) != executorcodec.CreateV2SchemaDigest {
		t.Fatal("v2 schema changed without an explicit contract identity")
	}
	v1, v2 := wire(), v2Wire(t)
	if executorcodec.ValidateCreateProfile(executor.TemplateBytesV1, v1) != nil || executorcodec.ValidateCreateProfile(executor.TemplateBytesV2, v2) != nil {
		t.Fatal("explicit version positive refused")
	}
	if executorcodec.ValidateCreateProfile(executor.TemplateBytesV1, v2) == nil || executorcodec.ValidateCreateProfile(executor.TemplateBytesV2, v1) == nil {
		t.Fatal("body silently reinterpreted under another version")
	}
	for _, version := range []string{"", "v2", "aprime/deployment-template-bytes/v3", executor.TemplateBytesV2 + " "} {
		if executorcodec.ValidateCreateProfile(version, v1) == nil || executorcodec.ValidateCreateProfile(version, v2) == nil {
			t.Fatal("unknown version selected a fallback")
		}
	}
}

// v2Wire is the exact separately reviewed proposed body, now a new product
// fixture. Its retained target/artifact are independent of each hostile copy.
func v2Wire(t *testing.T) executor.Wire {
	t.Helper()
	body, err := os.ReadFile("testdata/create-v2.json")
	if err != nil {
		t.Fatal(err)
	}
	var value struct {
		Spec struct {
			Template struct {
				Spec struct{ Containers []struct{ Image string } }
			}
		}
	}
	if json.Unmarshal(body, &value) != nil || len(value.Spec.Template.Spec.Containers) != 1 {
		t.Fatal("invalid positive fixture")
	}
	parts := strings.Split(value.Spec.Template.Spec.Containers[0].Image, "@")
	if len(parts) != 2 {
		t.Fatal("unpinned fixture")
	}
	return executor.Wire{Namespace: "aprime-pod-v2", Name: "app", Container: "app", ArtifactDigest: parts[1], OwnerAnnotation: "example.invalid/owner", OwnerRef: "candidate-owner", Body: body}
}

func TestCreateV2AcceptsExactRunningProfileWithoutChangingBytes(t *testing.T) {
	w := v2Wire(t)
	before := bytes.Clone(w.Body)
	if err := executorcodec.ValidateCreateV2(w); err != nil {
		t.Fatal("approved v2 running body refused:", err)
	}
	if !bytes.Equal(before, w.Body) {
		t.Fatal("v2 codec rewrote frozen bytes")
	}
	if executorcodec.ValidateCreate(w) == nil {
		t.Fatal("v2 body entered unchanged v1 profile")
	}
	if executorcodec.ValidateCreateV2(wire()) == nil {
		t.Fatal("legacy v1 body entered v2 profile")
	}
}

func TestCreateV2RefusesEveryPrivilegeAndScopeExpansion(t *testing.T) {
	mutations := map[string]func(map[string]any){
		"token":                   func(p map[string]any) { p["automountServiceAccountToken"] = true },
		"missing-token":           func(p map[string]any) { delete(p, "automountServiceAccountToken") },
		"service-account":         func(p map[string]any) { p["serviceAccountName"] = "foreign" },
		"missing-service-account": func(p map[string]any) { delete(p, "serviceAccountName") },
		"host-net":                func(p map[string]any) { p["hostNetwork"] = true },
		"host-pid":                func(p map[string]any) { p["hostPID"] = true },
		"host-ipc":                func(p map[string]any) { p["hostIPC"] = true },
		"hostpath": func(p map[string]any) {
			p["volumes"] = []any{map[string]any{"name": "host", "hostPath": map[string]any{"path": "/"}}}
		},
		"secret-volume": func(p map[string]any) {
			p["volumes"] = []any{map[string]any{"name": "key", "secret": map[string]any{"secretName": "forbidden"}}}
		},
		"empty-dir": func(p map[string]any) {
			p["volumes"] = []any{map[string]any{"name": "write", "emptyDir": map[string]any{}}}
		},
		"init":          func(p map[string]any) { p["initContainers"] = p["containers"] },
		"ephemeral":     func(p map[string]any) { p["ephemeralContainers"] = p["containers"] },
		"pull-secret":   func(p map[string]any) { p["imagePullSecrets"] = []any{map[string]any{"name": "key"}} },
		"runtime-class": func(p map[string]any) { p["runtimeClassName"] = "other" },
	}
	for _, field := range []string{"runAsNonRoot", "runAsUser", "runAsGroup", "seccompProfile"} {
		field := field
		mutations["missing-pod-"+field] = func(p map[string]any) { delete(p["securityContext"].(map[string]any), field) }
	}
	mutations["root-uid"] = func(p map[string]any) { p["securityContext"].(map[string]any)["runAsUser"] = float64(0) }
	mutations["root-gid"] = func(p map[string]any) { p["securityContext"].(map[string]any)["runAsGroup"] = float64(0) }
	mutations["nonroot-false"] = func(p map[string]any) { p["securityContext"].(map[string]any)["runAsNonRoot"] = false }
	mutations["seccomp-unconfined"] = func(p map[string]any) {
		p["securityContext"].(map[string]any)["seccompProfile"] = map[string]any{"type": "Unconfined"}
	}
	for name, change := range mutations {
		t.Run(name, func(t *testing.T) {
			w := v2Wire(t)
			var body map[string]any
			_ = json.Unmarshal(w.Body, &body)
			p := body["spec"].(map[string]any)["template"].(map[string]any)["spec"].(map[string]any)
			change(p)
			w.Body, _ = json.Marshal(body)
			if executorcodec.ValidateCreateV2(w) == nil {
				t.Fatal("unsafe v2 Pod accepted:", name)
			}
		})
	}
	containerChanges := map[string]func(map[string]any){
		"privileged":    func(c map[string]any) { c["securityContext"].(map[string]any)["privileged"] = true },
		"escalation":    func(c map[string]any) { c["securityContext"].(map[string]any)["allowPrivilegeEscalation"] = true },
		"writable-root": func(c map[string]any) { c["securityContext"].(map[string]any)["readOnlyRootFilesystem"] = false },
		"add-capability": func(c map[string]any) {
			c["securityContext"].(map[string]any)["capabilities"].(map[string]any)["add"] = []any{"NET_ADMIN"}
		},
		"drop-none": func(c map[string]any) {
			c["securityContext"].(map[string]any)["capabilities"].(map[string]any)["drop"] = []any{}
		},
		"image-tag":     func(c map[string]any) { c["image"] = "example.invalid/app:latest" },
		"foreign-image": func(c map[string]any) { c["image"] = "example.invalid/app@sha256:" + strings.Repeat("2", 64) },
		"command":       func(c map[string]any) { c["command"] = []any{"sh"} },
		"args":          func(c map[string]any) { c["args"] = []any{"anything"} },
		"env": func(c map[string]any) {
			c["env"] = []any{map[string]any{"name": "SECRET", "valueFrom": map[string]any{"secretKeyRef": map[string]any{"name": "key", "key": "secret"}}}}
		},
		"mount":           func(c map[string]any) { c["volumeMounts"] = []any{map[string]any{"name": "key", "mountPath": "/key"}} },
		"resource-memory": func(c map[string]any) { c["resources"].(map[string]any)["limits"].(map[string]any)["memory"] = "1Gi" },
		"resource-cpu":    func(c map[string]any) { c["resources"].(map[string]any)["limits"].(map[string]any)["cpu"] = "2" },
		"resource-storage": func(c map[string]any) {
			c["resources"].(map[string]any)["limits"].(map[string]any)["ephemeral-storage"] = "1Gi"
		},
	}
	for name, change := range containerChanges {
		t.Run(name, func(t *testing.T) {
			w := v2Wire(t)
			var body map[string]any
			_ = json.Unmarshal(w.Body, &body)
			c := body["spec"].(map[string]any)["template"].(map[string]any)["spec"].(map[string]any)["containers"].([]any)[0].(map[string]any)
			change(c)
			w.Body, _ = json.Marshal(body)
			if executorcodec.ValidateCreateV2(w) == nil {
				t.Fatal("unsafe v2 container accepted:", name)
			}
		})
	}
}

func TestCreateV2RefusesBoundsAndAmbiguousJSON(t *testing.T) {
	for name, change := range map[string]func(string) string{
		"replicas-zero":    func(s string) string { return strings.Replace(s, `"replicas":1`, `"replicas":0`, 1) },
		"replicas-two":     func(s string) string { return strings.Replace(s, `"replicas":1`, `"replicas":2`, 1) },
		"replicas-missing": func(s string) string { return strings.Replace(s, `"replicas":1,`, "", 1) },
		"replicas-float":   func(s string) string { return strings.Replace(s, `"replicas":1`, `"replicas":1.0`, 1) },
		"duplicate": func(s string) string {
			return strings.Replace(s, `"automountServiceAccountToken":false`, `"automountServiceAccountToken":true,"automountServiceAccountToken":false`, 1)
		},
		"null": func(s string) string {
			return strings.Replace(s, `"automountServiceAccountToken":false`, `"automountServiceAccountToken":null`, 1)
		},
		"alias": func(s string) string { return strings.Replace(s, `"runAsNonRoot"`, `"RunAsNonRoot"`, 1) },
		"foreign-target": func(s string) string {
			return strings.Replace(s, `"namespace":"aprime-pod-v2"`, `"namespace":"foreign"`, 1)
		},
		"strategy": func(s string) string { return strings.Replace(s, `"Recreate"`, `"RollingUpdate"`, 1) },
		"trailing": func(s string) string { return s + `{}` },
		"BOM":      func(s string) string { return "\ufeff" + s },
	} {
		t.Run(name, func(t *testing.T) {
			w := v2Wire(t)
			before := bytes.Clone(w.Body)
			w.Body = []byte(change(string(w.Body)))
			if bytes.Equal(before, w.Body) {
				t.Fatal("unchanged negative fixture")
			}
			if executorcodec.ValidateCreateV2(w) == nil {
				t.Fatal("ambiguous v2 body accepted:", name)
			}
		})
	}
}
