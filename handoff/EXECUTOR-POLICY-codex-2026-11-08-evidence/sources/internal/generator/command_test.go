package generator

import (
	"bytes"
	"encoding/base64"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/internal/domain"
)

// A real shell parses the generated command, while a harmless function stands
// in for the external tool. NUL-separated output detects argument splitting,
// glob expansion and accidental execution of the fixed test payloads.
func assertShellArgs(t *testing.T, tool, command string, want ...string) {
	t.Helper()
	script := tool + `() { printf '%s\000' "$@"; }; ` + command
	cmd := exec.Command("/bin/sh", "-c", script)
	cmd.Dir = t.TempDir()
	got, err := cmd.CombinedOutput()
	if err != nil {
		t.Fatalf("shell command failed: %v: %s", err, got)
	}
	expected := []byte(strings.Join(want, "\x00") + "\x00")
	if !bytes.Equal(got, expected) {
		t.Fatalf("argv mismatch:\ngot  %q\nwant %q", got, expected)
	}
}

func TestShellArgumentsPreserveData(t *testing.T) {
	values := []string{"", "simple/name:tag", "a b", " a ", "a\tb", "a\nb", "a\rb", `a\b`, `a\'b`, "'", `$(printf INJECTED)`, "`printf INJECTED`", "; printf INJECTED; #", "*.go", "~", "${HOME}", "--help", "a=b", "русский путь"}
	assertShellArgs(t, "record", commandWords(append([]string{"record"}, values...)...), values...)
}

func TestScannerCommandsPreserveArguments(t *testing.T) {
	for _, value := range []string{" path with spaces ", "a\tb\nc", `path\'quote`, `$(printf INJECTED)`, "`printf INJECTED`", "; printf INJECTED; #", "*.json", "--help"} {
		t.Run(value, func(t *testing.T) {
			config := domain.Config{}
			config.Deployment.KubernetesRuntime = domain.KubernetesRuntimeMinikube
			config.Security.KubeBench.Benchmark = value
			config.Security.KubeBench.ConfigDir = value
			want := []string{}
			if value == "--help" {
				want = append(want, "--benchmark=--help", "--config-dir=--help", "--json")
			} else {
				want = append(want, "--benchmark", value, "--config-dir", value, "--json")
			}
			want = append(want, "--exit-code", "42")
			assertShellArgs(t, "record", commandWords(append([]string{"record"}, kubeBenchArguments(config)...)...), want...)
			config.Security.Kubescape.PolicyPath = value
			want = []string{"scan", "framework", "nsa", ".", "--format", "json", "--output", "kubescape-report.json"}
			if value == "--help" {
				want = append(want, "--use-from=--help")
			} else {
				want = append(want, "--use-from", value)
			}
			assertShellArgs(t, "kubescape", getKubescapeCommands(domain.ProjectInfo{Path: t.TempDir()}, config)[0], want...)
		})
	}
	config := domain.Config{}
	framework := `custom $(printf INJECTED) \name`
	config.Security.Kubescape.Frameworks = []string{framework, "cis"}
	assertShellArgs(t, "kubescape", getKubescapeCommands(domain.ProjectInfo{Path: t.TempDir()}, config)[0], "scan", "framework", framework+",cis", ".", "--format", "json", "--output", "kubescape-report.json")
}

func TestHelmCommandUsesLiteralChartPath(t *testing.T) {
	for _, name := range []string{"-chart", "a b", "a\tb\nc", `path\'quote`, `$(printf INJECTED)`, "`printf INJECTED`", "; printf INJECTED; #", "*?[chart]"} {
		t.Run(name, func(t *testing.T) {
			project := filepath.Join(t.TempDir(), "project[1]*?")
			chart := filepath.Join(project, "charts", name)
			if err := os.MkdirAll(chart, 0o755); err != nil {
				t.Fatal(err)
			}
			if err := os.WriteFile(filepath.Join(chart, "Chart.yaml"), []byte("name: demo\n"), 0o644); err != nil {
				t.Fatal(err)
			}
			config := domain.Config{}
			config.Deployment.Enabled = true
			config.Deployment.Strategy = "helm"
			if _, err := GeneratePipeline(domain.ProjectInfo{Path: project}, config); err != nil {
				t.Fatal(err)
			}
			assertShellArgs(t, "helm", getHelmDeployCommand(project), "upgrade", "--install", "app", "./charts/"+name)
		})
	}
}

func TestGroovyLiteralEscaping(t *testing.T) {
	cases := []struct{ input, want string }{
		{`plain ${value}`, `plain ${value}`},
		{`\'`, `\\\'`},
		{`trailing\`, `trailing\\`},
		{`literal\n`, `literal\\n`},
		{"line\n\r\t\b\f", `line\n\r\t\b\f`},
		{"\x00\x01\x7f\u2028\u2029", `\u0000\u0001\u007f\u2028\u2029`},
		{"кириллица", "кириллица"},
	}
	for _, tc := range cases {
		if got := escapeGroovySingleQuoted(tc.input); got != tc.want {
			t.Errorf("escape %q: got %q, want %q", tc.input, got, tc.want)
		}
	}
}

func TestGroovyRuntimePreservesShellCommand(t *testing.T) {
	groovy, err := exec.LookPath("groovy")
	if err != nil {
		t.Skip("Groovy runtime unavailable; literal syntax is covered by regression vectors")
	}
	command := commandWords("record", `\'; printf INJECTED; #`, "line\nbreak", `literal\n`, `\u0027`, "${HOME}", "кириллица")
	source := `def sh(String s) { print java.util.Base64.getEncoder().encodeToString(s.getBytes('UTF-8')) }` + "\n" + shellStepLines([]string{command})[0]
	cmd := exec.Command(groovy, "-e", source)
	output, err := cmd.CombinedOutput()
	if err != nil {
		t.Fatalf("Groovy failed: %v: %s", err, output)
	}
	want := base64.StdEncoding.EncodeToString([]byte(command))
	if string(output) != want {
		t.Fatalf("Groovy changed shell command: %s", output)
	}
}

func TestInvalidCommandInputsDoNotWriteOutput(t *testing.T) {
	cases := []struct {
		name   string
		change func(*domain.Config)
	}{
		{"image", func(c *domain.Config) { c.Deployment.ImageName = "demo; printf INJECTED" }},
		{"benchmark NUL", func(c *domain.Config) { c.Security.KubeBench.Benchmark = "bad\x00value" }},
		{"config NUL", func(c *domain.Config) { c.Security.KubeBench.ConfigDir = "bad\x00path" }},
		{"policy NUL", func(c *domain.Config) { c.Security.Kubescape.PolicyPath = "bad\x00path" }},
		{"framework flag", func(c *domain.Config) { c.Security.Kubescape.Frameworks = []string{"--help"} }},
		{"framework empty", func(c *domain.Config) { c.Security.Kubescape.Frameworks = []string{""} }},
		{"framework comma", func(c *domain.Config) { c.Security.Kubescape.Frameworks = []string{"nsa,--help"} }},
		{"framework NUL", func(c *domain.Config) { c.Security.Kubescape.Frameworks = []string{"bad\x00name"} }},
		{"invalid UTF-8", func(c *domain.Config) { c.Security.Kubescape.PolicyPath = "\xff" }},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			project := t.TempDir()
			output := filepath.Join(project, "new-output")
			config := domain.Config{OutputDir: output}
			config.Observability.Enabled = true
			tc.change(&config)
			if _, err := GeneratePipeline(domain.ProjectInfo{Path: project}, config); err == nil {
				t.Fatal("expected validation error")
			}
			if _, err := os.Stat(output); !os.IsNotExist(err) {
				t.Fatalf("output was created or cannot be checked: %v", err)
			}
			if err := os.MkdirAll(output, 0o755); err != nil {
				t.Fatal(err)
			}
			file := filepath.Join(output, "Jenkinsfile")
			if err := os.WriteFile(file, []byte("original"), 0o644); err != nil {
				t.Fatal(err)
			}
			if _, err := GeneratePipeline(domain.ProjectInfo{Path: project}, config); err == nil {
				t.Fatal("expected validation error")
			}
			data, err := os.ReadFile(file)
			if err != nil || string(data) != "original" {
				t.Fatalf("existing output changed: %q, %v", data, err)
			}
		})
	}
}
