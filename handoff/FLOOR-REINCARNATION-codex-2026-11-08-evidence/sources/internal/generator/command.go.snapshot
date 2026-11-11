package generator

import (
	"fmt"
	"strings"
	"unicode/utf8"

	"pipeline-tool/internal/domain"
)

// shellArg encodes one POSIX shell argument, never a command or shell fragment.
// Keep simple arguments readable; quote everything with shell significance.
func shellArg(value string) string {
	if value != "" && strings.IndexFunc(value, func(r rune) bool {
		return !(r >= 'a' && r <= 'z' || r >= 'A' && r <= 'Z' || r >= '0' && r <= '9' || strings.ContainsRune("_@%+=:,./-", r))
	}) == -1 {
		return value
	}
	return "'" + strings.ReplaceAll(value, "'", "'\"'\"'") + "'"
}

// commandWords is used only for argv; operators belong in trusted templates.
func commandWords(args ...string) string {
	words := make([]string, len(args))
	for i, arg := range args {
		words[i] = shellArg(arg)
	}
	return strings.Join(words, " ")
}

// flagValue prevents an option-like value from becoming another flag. Normal
// values retain the existing readable form for generated pipeline compatibility.
func flagValue(flag, value string) []string {
	if strings.HasPrefix(value, "-") {
		return []string{flag + "=" + value}
	}
	return []string{flag, value}
}

// The shell command is itself data in a non-interpolated Groovy string. Escape
// backslashes as well as quotes so a literal backslash cannot escape our quote.
func escapeGroovySingleQuoted(value string) string {
	var result strings.Builder
	for _, r := range value {
		switch r {
		case '\\':
			result.WriteString(`\\`)
		case '\'':
			result.WriteString(`\'`)
		case '\n':
			result.WriteString(`\n`)
		case '\r':
			result.WriteString(`\r`)
		case '\t':
			result.WriteString(`\t`)
		case '\b':
			result.WriteString(`\b`)
		case '\f':
			result.WriteString(`\f`)
		default:
			if r < 0x20 || r == 0x7f || r == '\u2028' || r == '\u2029' {
				fmt.Fprintf(&result, `\u%04x`, r)
			} else {
				result.WriteRune(r)
			}
		}
	}
	return result.String()
}

func validateCommandInputs(info domain.ProjectInfo, config domain.Config) error {
	ref, err := parseImageReference(deploymentImageName(config))
	if err != nil {
		return fmt.Errorf("invalid image reference: %w", err)
	}
	if ref.digest != "" && willBuildDockerImage(info, config) {
		return fmt.Errorf("Docker build requires an image name or tag, not a digest reference")
	}
	values := []struct{ name, value string }{
		{"kube-bench benchmark", config.Security.KubeBench.Benchmark},
		{"kube-bench config directory", config.Security.KubeBench.ConfigDir},
		{"kubescape policy path", config.Security.Kubescape.PolicyPath},
		{"project language", info.Language}, {"project framework", info.Framework}, {"project type", info.Type},
	}
	for _, framework := range config.Security.Kubescape.Frameworks {
		if framework == "" || strings.HasPrefix(framework, "-") || strings.Contains(framework, ",") {
			return fmt.Errorf("kubescape framework must be a nonempty name without a leading hyphen or comma")
		}
		values = append(values, struct{ name, value string }{"kubescape framework", framework})
	}
	for _, item := range values {
		if strings.ContainsRune(item.value, 0) || !utf8.ValidString(item.value) {
			return fmt.Errorf("%s must be valid UTF-8 without NUL", item.name)
		}
	}
	for _, item := range []struct{ name, value string }{
		{"Kubernetes context", config.Deployment.KubernetesContext},
		{"Kubernetes cluster", config.Deployment.KubernetesCluster},
	} {
		if strings.ContainsAny(item.value, "\x00\r\n") || !utf8.ValidString(item.value) {
			return fmt.Errorf("%s must be valid UTF-8 on one line without NUL", item.name)
		}
	}
	if config.Deployment.Enabled && resolveDeploymentStrategy(info, config) == "helm" {
		if !utf8.ValidString(getHelmDeployCommand(info.Path)) {
			return fmt.Errorf("Helm chart path must be valid UTF-8")
		}
	}
	return nil
}
