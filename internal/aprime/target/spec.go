package target

import (
	"errors"
	"regexp"
	"strings"
)

// Fields is the adapter's requested scope. ClusterIdentity is an opaque reference
// to an explicitly enrolled identity, not a kubeconfig context name or a verified
// fingerprint. Namespace, APIVersion, Kind, Name and Container select one target.
type Fields struct {
	ClusterIdentity string
	Namespace       string
	APIVersion      string
	Kind            string
	Name            string
	Container       string
}

// TargetSpec identifies the exact Deployment and container requested in one registered
// cluster and namespace. [New] checks the supported API version, kind and names before
// planning. The zero value is unbound. [TargetSpec.Fields] returns a detached description
// for storage or comparison. Live existence, ownership and cluster authentication require
// separate observations.
type TargetSpec struct {
	fields Fields
}

// ErrSpec rejects missing, invalid, or unsupported scope without choosing a target.
var ErrSpec = errors.New("target: exact apps/v1 Deployment/container required")

const labelPattern = `[a-z0-9]([-a-z0-9]*[a-z0-9])?`

var (
	label     = regexp.MustCompile(`^` + labelPattern + `$`)
	subdomain = regexp.MustCompile(`^` + labelPattern + `(\.` + labelPattern + `)*$`)
)

// New validates an exact scope and copies it into an immutable value. It supports
// only namespaced apps/v1 Deployment, with Kubernetes DNS label/subdomain names.
// It performs no discovery and never substitutes ambient cluster or namespace.
func New(fields Fields) (TargetSpec, error) {
	if fields.ClusterIdentity == "" || strings.TrimSpace(fields.ClusterIdentity) != fields.ClusterIdentity ||
		fields.APIVersion != "apps/v1" || fields.Kind != "Deployment" ||
		len(fields.Namespace) > 63 || !label.MatchString(fields.Namespace) ||
		len(fields.Name) > 253 || !subdomain.MatchString(fields.Name) ||
		len(fields.Container) > 63 || !label.MatchString(fields.Container) {
		return TargetSpec{}, ErrSpec
	}
	return TargetSpec{fields: fields}, nil
}

// Valid reports whether New constructed this exact target. The zero value is unbound.
func (s TargetSpec) Valid() bool { return s != (TargetSpec{}) }

// Fields returns request data by value; editing it cannot broaden this TargetSpec.
func (s TargetSpec) Fields() Fields { return s.fields }
