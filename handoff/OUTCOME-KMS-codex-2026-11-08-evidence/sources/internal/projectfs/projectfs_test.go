package projectfs

import (
	"os"
	"path/filepath"
	"testing"
)

func writeFile(t *testing.T, dir, name, content string) {
	t.Helper()
	path := filepath.Join(dir, name)
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatalf("mkdir for %s: %v", name, err)
	}
	if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
		t.Fatalf("write %s: %v", name, err)
	}
}

func TestPathExists(t *testing.T) {
	dir := t.TempDir()
	writeFile(t, dir, "Dockerfile", "FROM scratch\n")

	if !PathExists(dir, "Dockerfile") {
		t.Error("expected Dockerfile to exist")
	}
	if PathExists(dir, "missing.txt") {
		t.Error("did not expect missing.txt to exist")
	}
}

func TestHasNamedTarget(t *testing.T) {
	dir := t.TempDir()
	makefile := filepath.Join(dir, "Makefile")
	writeFile(t, dir, "Makefile", "# comment\nbuild:\n\tgo build ./...\ntest:\n\tgo test ./...\n")

	if !HasNamedTarget(makefile, "build") {
		t.Error("expected build target to be found")
	}
	if !HasNamedTarget(makefile, "test") {
		t.Error("expected test target to be found")
	}
	if HasNamedTarget(makefile, "deploy") {
		t.Error("did not expect deploy target")
	}
	if HasNamedTarget(filepath.Join(dir, "missing"), "build") {
		t.Error("missing file should not report a target")
	}
}

func TestHasMakeTarget(t *testing.T) {
	dir := t.TempDir()
	writeFile(t, dir, "Makefile", "build:\n\tgo build ./...\n")

	if !HasMakeTarget(dir, "build") {
		t.Error("expected make build target")
	}
	if HasMakeTarget(dir, "release") {
		t.Error("did not expect make release target")
	}

	lower := t.TempDir()
	writeFile(t, lower, "makefile", "test:\n\tgo test ./...\n")
	if !HasMakeTarget(lower, "test") {
		t.Error("expected lowercase makefile target")
	}
}

func TestHasTaskfileTask(t *testing.T) {
	dir := t.TempDir()
	writeFile(t, dir, "Taskfile.yml", "version: '3'\ntasks:\n  build:\n    cmds:\n      - go build ./...\n")

	if !HasTaskfileTask(dir, "build") {
		t.Error("expected Taskfile build task")
	}
	if HasTaskfileTask(dir, "publish") {
		t.Error("did not expect publish task")
	}
}

func TestHasJustTarget(t *testing.T) {
	dir := t.TempDir()
	writeFile(t, dir, "justfile", "build:\n    go build ./...\n")

	if !HasJustTarget(dir, "build") {
		t.Error("expected justfile build target")
	}
	if HasJustTarget(dir, "deploy") {
		t.Error("did not expect deploy target")
	}
}

func TestHasKustomize(t *testing.T) {
	root := t.TempDir()
	writeFile(t, root, "kustomization.yaml", "resources: []\n")
	if !HasKustomize(root) {
		t.Error("expected kustomization in root")
	}

	nested := t.TempDir()
	writeFile(t, nested, "k8s/kustomization.yml", "resources: []\n")
	if !HasKustomize(nested) {
		t.Error("expected kustomization under k8s/")
	}

	none := t.TempDir()
	if HasKustomize(none) {
		t.Error("did not expect kustomize in empty dir")
	}
}

func TestGetPackageScripts(t *testing.T) {
	dir := t.TempDir()
	writeFile(t, dir, "package.json", `{"scripts":{"build":"go build","test":"go test","blank":"  "}}`)

	scripts := GetPackageScripts(dir)
	if scripts["build"] != "go build" {
		t.Errorf("expected build script, got %q", scripts["build"])
	}
	if _, ok := scripts["blank"]; ok {
		t.Error("blank command should be skipped")
	}
	if GetPackageScripts(t.TempDir()) != nil {
		t.Error("expected nil for missing package.json")
	}
}

func TestHasPackageScript(t *testing.T) {
	dir := t.TempDir()
	writeFile(t, dir, "package.json", `{"scripts":{"test":"go test"}}`)

	if !HasPackageScript(dir, "test") {
		t.Error("expected test script to be present")
	}
	if HasPackageScript(dir, "deploy") {
		t.Error("did not expect deploy script")
	}
}

func TestDetectAutomationTool(t *testing.T) {
	npmDir := t.TempDir()
	writeFile(t, npmDir, "package.json", `{"scripts":{"build":"webpack"}}`)
	if got := DetectAutomationTool(npmDir, "build"); got != "npm" {
		t.Errorf("expected npm, got %q", got)
	}

	makeDir := t.TempDir()
	writeFile(t, makeDir, "Makefile", "build:\n\tgo build ./...\n")
	if got := DetectAutomationTool(makeDir, "build"); got != "make" {
		t.Errorf("expected make, got %q", got)
	}

	if got := DetectAutomationTool(t.TempDir(), "build"); got != "" {
		t.Errorf("expected empty, got %q", got)
	}
}

func TestHasHelmChart(t *testing.T) {
	root := t.TempDir()
	writeFile(t, root, "Chart.yaml", "name: app\n")
	if !HasHelmChart(root) {
		t.Error("expected chart in root")
	}

	nested := t.TempDir()
	writeFile(t, nested, "charts/app/Chart.yaml", "name: app\n")
	if !HasHelmChart(nested) {
		t.Error("expected chart under charts/app")
	}

	if HasHelmChart(t.TempDir()) {
		t.Error("did not expect chart in empty dir")
	}
}
