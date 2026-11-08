package generator

import (
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

func TestImageReferenceSyntax(t *testing.T) {
	digest := "sha256:" + strings.Repeat("a", 64)
	cases := []struct {
		input, repository, tag, digest string
		registry                       bool
	}{
		{"myapp", "myapp", "", "", false},
		{"foo.bar", "foo.bar", "", "", false},
		{"myapp:v1", "myapp", "v1", "", false},
		{"team/my_app:v1", "team/my_app", "v1", "", false},
		{"localhost/app", "localhost/app", "", "", true},
		{"localhost:5000/app:V1", "localhost:5000/app", "V1", "", true},
		{"registry.local/team/app", "registry.local/team/app", "", "", true},
		{"REGISTRY/app", "REGISTRY/app", "", "", true},
		{"[2001:db8::1]:5000/app:v1", "[2001:db8::1]:5000/app", "v1", "", true},
		{"[::1]/app@" + digest, "[::1]/app", "", digest, true},
		{"app:v1@" + digest, "app", "v1", digest, false},
	}
	for _, tc := range cases {
		t.Run(tc.input, func(t *testing.T) {
			ref, err := parseImageReference(tc.input)
			if err != nil {
				t.Fatal(err)
			}
			if ref.repository != tc.repository || ref.tag != tc.tag || ref.digest != tc.digest || ref.registry != tc.registry {
				t.Fatalf("unexpected reference: %+v", ref)
			}
			want := tc.input
			if tc.tag == "" && tc.digest == "" {
				want += ":latest"
			}
			if got := imageWithDefaultTag(tc.input); got != want {
				t.Fatalf("got %q, want %q", got, want)
			}
		})
	}
	for _, value := range []string{"", " app", "app ", "APP", "-app", "--help", "app:", "app:v1:latest", "app;printf", "a b", "a\nb", `a\b`, `app'`, `$(printf INJECTED)`, "a//b", "a/", "https://registry/app", "reg:bad/app", "reg:0/app", "reg:65536/app", "[bad::ip]/app", "[127.0.0.1]/app", "app@sha256:abc", "app@sha256:" + strings.Repeat("A", 64), "app@sha512:" + strings.Repeat("a", 128), "app@" + digest + "@" + digest, strings.Repeat("a", 256), "app:" + strings.Repeat("a", 129)} {
		t.Run("invalid "+value, func(t *testing.T) {
			if _, err := parseImageReference(value); err == nil {
				t.Fatalf("accepted invalid image %q", value)
			}
		})
	}
}

func TestRegistryQualificationRequiresRegistryAndRepository(t *testing.T) {
	if _, err := parseImageReference("[::ffff:192.0.2.1]:5000/app"); err == nil {
		t.Fatal("Docker reference syntax excludes dotted IPv4-mapped IPv6")
	}
	for _, value := range []string{"app:v1", "foo.bar", "team/app", "localhost"} {
		if isRegistryQualifiedImage(value) {
			t.Errorf("%q is not registry-qualified", value)
		}
	}
	for _, value := range []string{"localhost/app", "localhost:5000/app", "registry.local/app", "[::1]:5000/app:v1"} {
		if !isRegistryQualifiedImage(value) {
			t.Errorf("%q is registry-qualified", value)
		}
	}
}

func TestImageReferenceLengthIncludesImplicitDockerHubLibrary(t *testing.T) {
	if _, err := parseImageReference(strings.Repeat("a", 247)); err != nil {
		t.Fatal(err)
	}
	if _, err := parseImageReference(strings.Repeat("a", 248)); err == nil {
		t.Fatal("accepted Docker Hub path exceeding 255 bytes after library/ prefix")
	}
}

func TestGeneratedDockerCommandsKeepExplicitTagAndStableWorkloadName(t *testing.T) {
	t.Setenv("KUBERNETES_IMAGE_PUSH", "true")
	config := domain.Config{}
	config.Deployment.Enabled = true
	config.Deployment.Strategy = "docker"
	config.Deployment.ImageName = "registry.local/team/app:v2"
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s
	commands := getDockerKubernetesDeployCommands(config)
	assertShellArgs(t, "docker", commands[0], "build", "-t", "registry.local/team/app:v2", ".")
	assertShellArgs(t, "docker", commands[1], "push", "registry.local/team/app:v2")
	if !strings.Contains(commands[2], "deployment registry-local-team-app --image=registry.local/team/app:v2 ") {
		t.Fatalf("unexpected deployment command: %s", commands[2])
	}
	if strings.Contains(strings.Join(commands, "\n"), ":v2:latest") {
		t.Fatal("duplicated image tag")
	}
}

func TestLegacyWorkloadImageInjectionRejectsDigest(t *testing.T) {
	info := domain.ProjectInfo{Path: t.TempDir(), Deployment: []string{"kubernetes"}}
	config := domain.Config{}
	config.Deployment.Enabled = true
	config.Deployment.ImageInjection = domain.KubernetesImageInjectionWorkloads
	config.Deployment.ImageName = "registry.local/app@sha256:" + strings.Repeat("a", 64)
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s
	if _, err := GeneratePipeline(info, config); err == nil || !strings.Contains(err.Error(), "target-scoped image injection is not implemented") {
		t.Fatalf("expected digest injection to fail closed, got %v", err)
	}

	config.Deployment.ImageInjection = domain.KubernetesImageInjectionNone
	info.Structure = map[string]bool{"dockerized": true}
	if _, err := GeneratePipeline(info, config); err == nil || !strings.Contains(err.Error(), "Docker build") {
		t.Fatalf("expected digest build rejection, got %v", err)
	}
}

func TestK3sBuildRejectsUnqualifiedTaggedImage(t *testing.T) {
	info := domain.ProjectInfo{Path: t.TempDir(), Deployment: []string{"docker"}}
	config := domain.Config{}
	config.Deployment.Enabled = true
	config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeK3s
	for _, value := range []string{"app:v1", "foo.bar"} {
		config.Deployment.ImageName = value
		if _, err := GeneratePipeline(info, config); err == nil || !strings.Contains(err.Error(), "registry-qualified") {
			t.Fatalf("expected registry error for %q, got %v", value, err)
		}
	}
	config.Deployment.ImageName = "localhost/app:v1"
	if _, err := GeneratePipeline(info, config); err != nil {
		t.Fatal(err)
	}
}
