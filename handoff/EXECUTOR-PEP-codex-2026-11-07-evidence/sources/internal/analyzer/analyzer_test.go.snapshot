package analyzer

import (
	"os"
	"path/filepath"
	"testing"

	"pipeline-tool/internal/domain"
)

func TestDetectGoProject(t *testing.T) {
	projectDir := t.TempDir()

	writeProjectFile(t, projectDir, "go.mod", `module example.com/app

go 1.22

require github.com/gin-gonic/gin v1.9.0
`)
	writeProjectFile(t, projectDir, "Dockerfile", "FROM alpine:3.20\n")
	writeProjectFile(t, projectDir, "main_test.go", `package main

import "testing"

func TestSmoke(t *testing.T) {}
`)

	info := Detect(projectDir)

	if info.Language != "go" {
		t.Fatalf("language mismatch: got %q, want %q", info.Language, "go")
	}
	if info.Framework != "gin" {
		t.Fatalf("framework mismatch: got %q, want %q", info.Framework, "gin")
	}
	if !info.Testing {
		t.Fatalf("expected Testing=true")
	}
	if !info.Structure["dockerized"] {
		t.Fatalf("expected dockerized structure=true")
	}
	if !contains(info.BuildTools, "docker") {
		t.Fatalf("expected build tool docker in %v", info.BuildTools)
	}
	if !contains(info.Deployment, "docker") {
		t.Fatalf("expected deployment docker in %v", info.Deployment)
	}
}

func TestDetectGoModBlockDependencies(t *testing.T) {
	projectDir := t.TempDir()

	writeProjectFile(t, projectDir, "go.mod", `module example.com/app

go 1.22

require (
	github.com/gin-gonic/gin v1.9.0
	github.com/stretchr/testify v1.8.4
)
`)

	info := Detect(projectDir)

	if !contains(info.Dependencies, "github.com/gin-gonic/gin") {
		t.Fatalf("expected gin dependency in %v", info.Dependencies)
	}
	if !contains(info.Dependencies, "github.com/stretchr/testify") {
		t.Fatalf("expected testify dependency in %v", info.Dependencies)
	}
}

func TestDetectTestingFromAutomationTarget(t *testing.T) {
	projectDir := t.TempDir()

	writeProjectFile(t, projectDir, "Makefile", `test:
	go test ./...
`)

	if !detectTesting(projectDir, "go") {
		t.Fatalf("expected detectTesting to return true when Makefile has test target")
	}
}

func TestAnalyzeStructureMonorepoFromWorkspaces(t *testing.T) {
	projectDir := t.TempDir()

	writeProjectFile(t, projectDir, "package.json", `{
  "name": "mono",
  "workspaces": ["packages/*"]
}`)

	structure := analyzeStructure(projectDir)
	if !structure["monorepo"] {
		t.Fatalf("expected monorepo=true for package.json workspaces")
	}
}

func TestAnalyzeStructureDetectsServiceDirectories(t *testing.T) {
	projectDir := t.TempDir()

	mkdirProjectDir(t, projectDir, "spring-petclinic-customers-service")
	mkdirProjectDir(t, projectDir, "spring-petclinic-vets-service")
	mkdirProjectDir(t, projectDir, "spring-petclinic-api-gateway")

	structure := analyzeStructure(projectDir)
	if !structure["microservices"] {
		t.Fatalf("expected microservices=true for multiple service directories")
	}
}

func TestDetectPackageJSONIgnoresInvalidDependencySections(t *testing.T) {
	projectDir := t.TempDir()

	writeProjectFile(t, projectDir, "package.json", `{
  "name": "bad-deps",
  "dependencies": [],
  "devDependencies": "typescript"
}`)

	info := Detect(projectDir)

	if info.Language != "unknown" {
		t.Fatalf("language mismatch: got %q, want %q", info.Language, "unknown")
	}
}

func TestDetectTypeScriptExpressProject(t *testing.T) {
	projectDir := t.TempDir()

	writeProjectFile(t, projectDir, "package.json", `{
  "name": "api",
  "dependencies": {
    "express": "^4.18.0"
  },
  "devDependencies": {
    "typescript": "^5.0.0"
  }
}`)

	info := Detect(projectDir)

	if info.Language != "typescript" {
		t.Fatalf("language mismatch: got %q, want %q", info.Language, "typescript")
	}
	if info.Framework != "express" {
		t.Fatalf("framework mismatch: got %q, want %q", info.Framework, "express")
	}
	if info.Type != "backend" {
		t.Fatalf("project type mismatch: got %q, want %q", info.Type, "backend")
	}
}

func TestDetectJavaFrameworkFromPom(t *testing.T) {
	projectDir := t.TempDir()

	writeProjectFile(t, projectDir, "pom.xml", `<project>
  <parent>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-parent</artifactId>
  </parent>
</project>`)

	if got := detectJavaFramework(projectDir); got != "spring-boot" {
		t.Fatalf("framework mismatch: got %q, want %q", got, "spring-boot")
	}
}

func TestGetRecommendationsIncludesTesting(t *testing.T) {
	info := domain.ProjectInfo{
		Testing: false,
	}

	recs := GetRecommendations(info)

	found := false
	for _, rec := range recs {
		if rec.Type == "testing" && rec.Priority == "high" {
			found = true
			break
		}
	}

	if !found {
		t.Fatalf("expected high-priority testing recommendation, got %v", recs)
	}
}

func writeProjectFile(t *testing.T, rootDir, relPath, content string) {
	t.Helper()

	absPath := filepath.Join(rootDir, relPath)
	if err := os.MkdirAll(filepath.Dir(absPath), 0o755); err != nil {
		t.Fatalf("mkdir failed for %s: %v", relPath, err)
	}
	if err := os.WriteFile(absPath, []byte(content), 0o644); err != nil {
		t.Fatalf("write failed for %s: %v", relPath, err)
	}
}

func mkdirProjectDir(t *testing.T, rootDir, relPath string) {
	t.Helper()

	if err := os.MkdirAll(filepath.Join(rootDir, relPath), 0o755); err != nil {
		t.Fatalf("mkdir failed for %s: %v", relPath, err)
	}
}

func contains(values []string, target string) bool {
	for _, value := range values {
		if value == target {
			return true
		}
	}
	return false
}
