package generator

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

// These tests run the generated shell with inert stand-ins for project tools.
// No real compiler, test runner, scanner, or project build is invoked.
func writeOutcomeTool(t *testing.T, dir, name, script string) {
	t.Helper()
	if err := os.WriteFile(filepath.Join(dir, name), []byte("#!/bin/sh\n"+script+"\n"), 0o755); err != nil {
		t.Fatal(err)
	}
}

func runOutcomeShell(t *testing.T, dir, command string, env ...string) (string, int) {
	t.Helper()
	cmd := exec.Command("/bin/sh", "-e", "-c", command)
	cmd.Dir = dir
	cmd.Env = append(os.Environ(), append([]string{"PATH=" + dir + ":" + os.Getenv("PATH")}, env...)...)
	output, err := cmd.CombinedOutput()
	if err == nil {
		return string(output), 0
	}
	if exit, ok := err.(*exec.ExitError); ok {
		return string(output), exit.ExitCode()
	}
	t.Fatalf("start generated shell: %v", err)
	return "", -1
}

func TestPytestOutcomePreservesExitStatus(t *testing.T) {
	for _, stage := range []struct {
		name    string
		command func(domain.ProjectInfo) string
	}{
		{"test", getTestCommand},
		{"benchmark", getBenchmarkCommand},
	} {
		for _, status := range []int{0, 1, 2, 3, 4, 5, 127} {
			t.Run(fmt.Sprintf("%s/exit%d", stage.name, status), func(t *testing.T) {
				dir := t.TempDir()
				writeOutcomeTool(t, dir, "python", `printf 'pytest stdout\n'
printf 'pytest stderr\n' >&2
exit "$OUTCOME_EXIT"`)
				command := stage.command(domain.ProjectInfo{Path: dir, Language: "python"})
				output, got := runOutcomeShell(t, dir, command, fmt.Sprintf("OUTCOME_EXIT=%d", status))
				if got != status {
					t.Fatalf("exit status = %d, want %d; output: %s", got, status, output)
				}
				if !strings.Contains(output, "pytest stdout\n") || !strings.Contains(output, "pytest stderr\n") {
					t.Fatalf("pytest output lost: %q", output)
				}
				if strings.Contains(output, "Test outcome: no-tests") != (status == 5) {
					t.Fatalf("no-tests diagnostic must appear only for exit 5: %q", output)
				}
			})
		}
	}
}

func TestCBuildOutcomeDoesNotFallBackAfterFailure(t *testing.T) {
	for _, makefile := range []string{"Makefile", "makefile", "GNUmakefile", ""} {
		name := makefile
		if name == "" {
			name = "gcc without makefile"
		}
		t.Run(name, func(t *testing.T) {
			dir := t.TempDir()
			writeOutcomeTool(t, dir, "make", "printf 'make invoked\\n'\nexit 23")
			writeOutcomeTool(t, dir, "gcc", "printf 'gcc invoked\\n'\nexit 17")
			if makefile != "" {
				if err := os.WriteFile(filepath.Join(dir, makefile), []byte("all:\n\t@echo fixture\n"), 0o644); err != nil {
					t.Fatal(err)
				}
			}
			command := getBuildCommand(domain.ProjectInfo{Path: dir, Language: "c"})
			output, got := runOutcomeShell(t, dir, command)
			wantStatus, wantOutput := 17, "gcc invoked\n"
			if makefile != "" {
				wantStatus, wantOutput = 23, "make invoked\n"
			}
			if got != wantStatus || output != wantOutput {
				t.Fatalf("generated build %q: exit=%d output=%q, want exit=%d output=%q", command, got, output, wantStatus, wantOutput)
			}
		})
	}
}

func TestCaptureCommandOutputPreservesFailureAndOutput(t *testing.T) {
	for _, tc := range []struct {
		name    string
		command string
		status  int
	}{
		{"success", "outcome-tool", 0},
		{"tool failure", "outcome-tool", 19},
		{"failed first command", "outcome-tool\nprintf 'must not run\\n'", 19},
		{"failed subshell", "(outcome-tool)\nprintf 'must not run\\n'", 19},
	} {
		t.Run(tc.name, func(t *testing.T) {
			dir := t.TempDir()
			writeOutcomeTool(t, dir, "outcome-tool", `printf 'tool stdout\n'
printf 'tool stderr\n' >&2
exit "$OUTCOME_EXIT"`)
			path := "captured output.txt"
			output, got := runOutcomeShell(t, dir, captureCommandOutput(tc.command, path), fmt.Sprintf("OUTCOME_EXIT=%d", tc.status))
			if got != tc.status {
				t.Fatalf("exit=%d, want %d; output: %q", got, tc.status, output)
			}
			want := "tool stdout\ntool stderr\n"
			if output != want {
				t.Fatalf("console output=%q, want %q", output, want)
			}
			data, err := os.ReadFile(filepath.Join(dir, path))
			if err != nil || string(data) != want {
				t.Fatalf("captured output=%q, error=%v, want %q", data, err, want)
			}
		})
	}
}

func TestCaptureCommandOutputHandlesLogFailure(t *testing.T) {
	for _, toolStatus := range []int{0, 19} {
		t.Run(fmt.Sprintf("tool_exit%d", toolStatus), func(t *testing.T) {
			dir := t.TempDir()
			writeOutcomeTool(t, dir, "outcome-tool", "printf 'saved tool output\\n'\nexit \"$OUTCOME_EXIT\"")
			writeOutcomeTool(t, dir, "cat", "printf 'cannot print log\\n' >&2\nexit 31")
			output, got := runOutcomeShell(t, dir, captureCommandOutput("outcome-tool", "report.txt"), fmt.Sprintf("OUTCOME_EXIT=%d", toolStatus))
			wantStatus := toolStatus
			if toolStatus == 0 {
				wantStatus = 31
			}
			if got != wantStatus || output != "cannot print log\n" {
				t.Fatalf("exit=%d output=%q, want exit=%d and log error", got, output, wantStatus)
			}
			data, err := os.ReadFile(filepath.Join(dir, "report.txt"))
			if err != nil || string(data) != "saved tool output\n" {
				t.Fatalf("tool output not preserved after log failure: %q, %v", data, err)
			}
		})
	}
}

func TestBenchmarkOutcomeWritesReportBeforeFailingStage(t *testing.T) {
	steps := strings.Join(getBenchmarkSteps(domain.ProjectInfo{Path: t.TempDir(), Language: "go"}), "\n")
	for _, want := range []string{"returnStatus: true", "status: exitCode == 0 ? 'completed' : 'failed'", "exit_code: exitCode"} {
		if !strings.Contains(steps, want) {
			t.Errorf("benchmark stage missing %q:\n%s", want, steps)
		}
	}
	write := strings.Index(steps, "writeFile file: 'benchmark-results.json'")
	fail := strings.Index(steps, "if (exitCode != 0) { error(")
	if write < 0 || fail < 0 || write >= fail {
		t.Fatalf("benchmark must write its result before failing the stage:\n%s", steps)
	}
}

func TestSkippedBenchmarkClearsPreviousTextArtifact(t *testing.T) {
	steps := strings.Join(getBenchmarkSteps(domain.ProjectInfo{Path: t.TempDir(), Language: "unknown"}), "\n")
	clear := strings.Index(steps, "writeFile file: 'benchmark-results.txt', text: ''")
	report := strings.Index(steps, "writeFile file: 'benchmark-results.json'")
	if clear < 0 || report < 0 || clear >= report {
		t.Fatalf("skipped benchmark must clear stale text before writing its report:\n%s", steps)
	}
}

func TestBenchmarkFallbackOutcomePreservesToolFailure(t *testing.T) {
	for _, tc := range []struct{ language, tool string }{
		{"go", "go"},
		{"java", "mvn"},
		{"csharp", "dotnet"},
	} {
		t.Run(tc.language, func(t *testing.T) {
			dir := t.TempDir()
			writeOutcomeTool(t, dir, tc.tool, "printf 'benchmark tool failed\\n' >&2\nexit 29")
			command := getBenchmarkCommand(domain.ProjectInfo{Path: dir, Language: tc.language})
			output, got := runOutcomeShell(t, dir, command)
			if got != 29 || output != "benchmark tool failed\n" {
				t.Fatalf("benchmark %q: exit=%d output=%q; want tool exit 29", command, got, output)
			}
		})
	}
}
