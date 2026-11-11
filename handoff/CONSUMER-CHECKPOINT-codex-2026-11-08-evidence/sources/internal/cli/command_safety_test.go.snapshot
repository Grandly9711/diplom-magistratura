package cli

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestGenerateCLIRejectsInvalidImageBeforeWriting(t *testing.T) {
	for _, image := range []string{"app; printf INJECTED", "app:v1:latest", "app ", "--help"} {
		t.Run(image, func(t *testing.T) {
			project := t.TempDir()
			writeCliFile(t, project, "Dockerfile", "FROM scratch\n")
			output := filepath.Join(project, "output")
			code := Run([]string{"pipeline-tool", "generate", project, "--deploy", "--kubernetes-runtime", "minikube", "--image", image, "--output", output})
			if code != 1 {
				t.Fatalf("expected failure, got %d", code)
			}
			if _, err := os.Stat(output); !os.IsNotExist(err) {
				t.Fatalf("unexpected output: %v", err)
			}
		})
	}
}

func TestGenerateCLIPreservesExplicitImageTag(t *testing.T) {
	project := t.TempDir()
	writeCliFile(t, project, "Dockerfile", "FROM scratch\n")
	code := Run([]string{"pipeline-tool", "generate", project, "--deploy", "--kubernetes-runtime", "k3s", "--image", "localhost:5000/app:v2", "--no-security"})
	if code != 0 {
		t.Fatalf("expected success, got %d", code)
	}
	data, err := os.ReadFile(filepath.Join(project, "Jenkinsfile"))
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(data), "docker build -t localhost:5000/app:v2 .") || strings.Contains(string(data), ":v2:latest") {
		t.Fatalf("explicit tag not preserved: %s", data)
	}
}
