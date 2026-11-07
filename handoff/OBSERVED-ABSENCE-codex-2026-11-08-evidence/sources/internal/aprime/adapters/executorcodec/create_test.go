package executorcodec_test

import (
	"bytes"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/application/executor"
)

// These signed-body profile vectors reject scope/Pod expansion before any I/O;
// signature correspondence is tested in conformance/executor, not by this codec.
func wire() executor.Wire {
	digest := "sha256:" + strings.Repeat("a", 64)
	return executor.Wire{Namespace: "ns", Name: "app", Container: "app", ArtifactDigest: digest, OwnerRef: "owner", OwnerAnnotation: "example.invalid/owner", Body: []byte(`{"apiVersion":"apps/v1","kind":"Deployment","metadata":{"name":"app","namespace":"ns","annotations":{"example.invalid/owner":"owner"}},"spec":{"replicas":1,"selector":{"matchLabels":{"app":"sample"}},"template":{"metadata":{"labels":{"app":"sample"}},"spec":{"containers":[{"name":"app","image":"registry.example.test/app@` + digest + `"}]}}}}`)}
}
func TestExactCreateProfile(t *testing.T) {
	w := wire()
	before := bytes.Clone(w.Body)
	if err := executorcodec.ValidateCreate(w); err != nil {
		t.Fatal(err)
	}
	if !bytes.Equal(before, w.Body) {
		t.Fatal("codec reserialized body")
	}
}
func TestCreateRefusesScopeAndPodExpansion(t *testing.T) {
	for name, change := range map[string]func(string) string{
		"duplicate": func(s string) string { return strings.Replace(s, `"name":"app"`, `"name":"foreign","name":"app"`, 1) },
		"alias":     func(s string) string { return strings.Replace(s, `"namespace":`, `"Namespace":`, 1) },
		"owner":     func(s string) string { return strings.Replace(s, `"owner"`, `"foreign"`, 1) },
		"uid": func(s string) string {
			return strings.Replace(s, `"namespace":`, `"uid":"prior-incarnation","namespace":`, 1)
		},
		"host-network": func(s string) string {
			return strings.Replace(s, `"containers":`, `"hostNetwork":true,"containers":`, 1)
		},
		"volumes": func(s string) string {
			return strings.Replace(s, `"containers":`, `"volumes":[{"name":"secret"}],"containers":`, 1)
		},
		"tag":           func(s string) string { return strings.Replace(s, "@sha256:"+strings.Repeat("a", 64), ":latest", 1) },
		"foreign-image": func(s string) string { return strings.Replace(s, strings.Repeat("a", 64), strings.Repeat("b", 64), 1) },
		"null":          func(s string) string { return strings.Replace(s, `"replicas":1`, `"replicas":null`, 1) },
		"replicas-type": func(s string) string { return strings.Replace(s, `"replicas":1`, `"replicas":"1"`, 1) },
		"labels": func(s string) string {
			return strings.Replace(s, `"matchLabels":{"app":"sample"}`, `"matchLabels":{"app":"foreign"}`, 1)
		},
		"utf8":     func(s string) string { return strings.Replace(s, `"owner"`, "\"bad\xff\"", 1) },
		"trailing": func(s string) string { return s + `{}` },
	} {
		t.Run(name, func(t *testing.T) {
			w := wire()
			before := bytes.Clone(w.Body)
			w.Body = []byte(change(string(w.Body)))
			if bytes.Equal(before, w.Body) {
				t.Fatal("unchanged negative fixture")
			}
			if err := executorcodec.ValidateCreate(w); err == nil {
				t.Fatalf("unsafe Create body accepted: %s", name)
			}
		})
	}
}
