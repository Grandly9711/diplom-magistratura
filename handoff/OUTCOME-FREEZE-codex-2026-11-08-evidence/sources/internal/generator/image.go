package generator

import (
	"fmt"
	"net"
	"regexp"
	"strconv"
	"strings"
)

var (
	imagePathPart = regexp.MustCompile(`^[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*$`)
	imageTag      = regexp.MustCompile(`^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$`)
	registryHost  = regexp.MustCompile(`^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)*$`)
	sha256Digest  = regexp.MustCompile(`^sha256:[a-f0-9]{64}$`)
)

type imageReference struct {
	repository string
	tag        string
	digest     string
	registry   bool
}

// Supported Docker reference syntax: name[:tag][@sha256:digest]. This validates
// syntax only; digest content/trust verification belongs to milestone M2.
func parseImageReference(value string) (imageReference, error) {
	var ref imageReference
	name, digest, hasDigest := strings.Cut(value, "@")
	if hasDigest {
		if !sha256Digest.MatchString(digest) {
			return ref, fmt.Errorf("digest must be sha256 followed by 64 lowercase hexadecimal characters")
		}
		ref.digest = digest
	}
	if colon := strings.LastIndex(name, ":"); colon > strings.LastIndex(name, "/") {
		ref.tag = name[colon+1:]
		name = name[:colon]
		if !imageTag.MatchString(ref.tag) {
			return ref, fmt.Errorf("invalid image tag")
		}
	}
	if name == "" || len(name) > 255 {
		return ref, fmt.Errorf("repository name must contain 1 to 255 bytes")
	}
	parts := strings.Split(name, "/")
	first := parts[0]
	if len(parts) > 1 && (strings.ContainsAny(first, ".:") || first == "localhost" || strings.ToLower(first) != first) {
		if !validRegistry(first) {
			return ref, fmt.Errorf("invalid registry host or port")
		}
		ref.registry = true
		parts = parts[1:]
	}
	for _, part := range parts {
		if !imagePathPart.MatchString(part) {
			return ref, fmt.Errorf("invalid repository path component")
		}
	}
	// Docker Hub adds library/ to familiar single-component repository names.
	// Keep our conservative 255-byte host/path bound, but also reject names
	// whose normalized remote path would exceed Docker's own limit.
	if len(parts) == 1 && (!ref.registry || first == "docker.io" || first == "index.docker.io") && len("library/"+parts[0]) > 255 {
		return ref, fmt.Errorf("normalized repository path exceeds 255 bytes")
	}
	ref.repository = name
	return ref, nil
}

func validRegistry(value string) bool {
	host := value
	port := ""
	if strings.HasPrefix(host, "[") {
		end := strings.IndexByte(host, ']')
		if end < 0 || strings.Contains(host[1:end], ".") || !strings.Contains(host[1:end], ":") || net.ParseIP(host[1:end]) == nil {
			return false
		}
		suffix := host[end+1:]
		if suffix == "" {
			return true
		}
		if !strings.HasPrefix(suffix, ":") {
			return false
		}
		port = suffix[1:]
	} else {
		var hasPort bool
		host, port, hasPort = strings.Cut(host, ":")
		if !registryHost.MatchString(host) {
			return false
		}
		if !hasPort {
			return true
		}
	}
	if port == "" || strings.IndexFunc(port, func(r rune) bool { return r < '0' || r > '9' }) >= 0 {
		return false
	}
	n, err := strconv.Atoi(port)
	return err == nil && n > 0 && n <= 65535
}

func isRegistryQualifiedImage(value string) bool {
	ref, err := parseImageReference(value)
	return err == nil && ref.registry
}

// Validation happens at GeneratePipeline's boundary before any output is written.
func imageWithDefaultTag(value string) string {
	if strings.Contains(value, "@") || strings.LastIndex(value, ":") > strings.LastIndex(value, "/") {
		return value
	}
	return value + ":latest"
}
