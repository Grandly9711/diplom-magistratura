package projectfs

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
)

func PathExists(projectPath, name string) bool {
	_, err := os.Stat(filepath.Join(projectPath, name))
	return err == nil
}

func HasNamedTarget(path, target string) bool {
	data, err := os.ReadFile(path)
	if err != nil {
		return false
	}
	prefixes := []string{
		target + ":",
		"  " + target + ":",
		target + " ",
	}
	for _, line := range strings.Split(string(data), "\n") {
		trimmed := strings.TrimSpace(line)
		if trimmed == "" || strings.HasPrefix(trimmed, "#") {
			continue
		}
		for _, prefix := range prefixes {
			if strings.HasPrefix(line, prefix) || strings.HasPrefix(trimmed, prefix) {
				return true
			}
		}
	}
	return false
}

func HasMakeTarget(projectPath, target string) bool {
	for _, candidate := range []string{"Makefile", "makefile"} {
		if HasNamedTarget(filepath.Join(projectPath, candidate), target) {
			return true
		}
	}
	return false
}

func HasTaskfileTask(projectPath, target string) bool {
	for _, candidate := range []string{"Taskfile.yml", "Taskfile.yaml"} {
		if HasNamedTarget(filepath.Join(projectPath, candidate), target) {
			return true
		}
	}
	return false
}

func HasJustTarget(projectPath, target string) bool {
	for _, candidate := range []string{"justfile", ".justfile"} {
		if HasNamedTarget(filepath.Join(projectPath, candidate), target) {
			return true
		}
	}
	return false
}

func HasKustomize(projectPath string) bool {
	for _, candidate := range []string{
		"kustomization.yaml",
		"kustomization.yml",
		"k8s/kustomization.yaml",
		"k8s/kustomization.yml",
		"kubernetes/kustomization.yaml",
		"kubernetes/kustomization.yml",
	} {
		if PathExists(projectPath, candidate) {
			return true
		}
	}
	return false
}

func GetPackageScripts(projectPath string) map[string]string {
	raw, err := os.ReadFile(filepath.Join(projectPath, "package.json"))
	if err != nil {
		return nil
	}
	var pkg map[string]interface{}
	if json.Unmarshal(raw, &pkg) != nil {
		return nil
	}
	rawScripts, ok := pkg["scripts"]
	if !ok || rawScripts == nil {
		return nil
	}
	scriptMap, ok := rawScripts.(map[string]interface{})
	if !ok {
		return nil
	}
	result := map[string]string{}
	for name, value := range scriptMap {
		if command, ok := value.(string); ok && strings.TrimSpace(command) != "" {
			result[name] = command
		}
	}
	return result
}

func HasPackageScript(projectPath, script string) bool {
	scripts := GetPackageScripts(projectPath)
	if scripts == nil {
		return false
	}
	_, ok := scripts[script]
	return ok
}

func DetectAutomationTool(projectPath, target string) string {
	if HasPackageScript(projectPath, target) {
		return "npm"
	}
	if HasMakeTarget(projectPath, target) {
		return "make"
	}
	if HasTaskfileTask(projectPath, target) {
		return "task"
	}
	if HasJustTarget(projectPath, target) {
		return "just"
	}
	return ""
}

func HasHelmChart(projectPath string) bool {
	_, ok := HelmChartDir(projectPath)
	return ok
}

// HelmChartDir returns a deterministic project-relative argument. ReadDir treats
// the project path literally, including brackets or other glob characters.
func HelmChartDir(projectPath string) (string, bool) {
	for _, candidate := range []string{".", "./helm", "./chart"} {
		if PathExists(projectPath, filepath.Join(candidate, "Chart.yaml")) {
			return candidate, true
		}
	}
	entries, err := os.ReadDir(filepath.Join(projectPath, "charts"))
	if err != nil {
		return "", false
	}
	for _, entry := range entries {
		candidate := "./charts/" + entry.Name()
		if PathExists(projectPath, filepath.Join(candidate, "Chart.yaml")) {
			return candidate, true
		}
	}
	return "", false
}
