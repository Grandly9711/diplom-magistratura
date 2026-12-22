// Package argoverify checks an observation of an Argo-managed Deployment.
// No operation, planning, database or execution capability is required.
package argoverify

import (
	"errors"
	"regexp"
	"strings"
	"time"
)

// Target is provisioned independently by the operator and signed by the
// release authority. A release ID is unique even when reusing the same image.
type Target struct {
	Cluster    string `json:"cluster"`
	Namespace  string `json:"namespace"`
	Deployment string `json:"deployment"`
	Container  string `json:"container"`
	Image      string `json:"image"`
	Replicas   int64  `json:"replicas"`
	Release    string `json:"release"`
	Revision   string `json:"revision"`
}

// Pod identifies a ready, running container as seen through the Kubernetes
// Pod status. The runtime ID must refer to the approved platform digest.
type Pod struct {
	UID, ContainerID, ImageID string
}

// Report is the positive observation signed by the witness. Its scope is
// one resource incarnation and one short observation window.
type Report struct {
	Target                       Target
	RequestUID                   string
	Generation                   int64
	DeploymentUID, ReplicaSetUID string
	DeploymentGeneration         int64
	Pods                         []Pod
	ObservedAt, ValidUntil       time.Time
}

var (
	name     = regexp.MustCompile(`^[a-z0-9]([-a-z0-9]{0,61}[a-z0-9])?$`)
	image    = regexp.MustCompile(`^[a-z0-9][a-z0-9.:-]*/[a-z0-9][a-z0-9._/-]*@sha256:[a-f0-9]{64}$`)
	revision = regexp.MustCompile(`^([a-f0-9]{40}|[a-f0-9]{64})$`)
	mismatch = errors.New("observation does not match the enrolled release")
)

// Valid restricts the initial profile to a single named workload and a
// bounded replica count. Tags and incomplete identities cannot be approved.
func (t Target) Valid() bool {
	return name.MatchString(t.Cluster) && name.MatchString(t.Namespace) && name.MatchString(t.Deployment) &&
		name.MatchString(t.Container) && name.MatchString(t.Release) && len(t.Image) <= 512 &&
		image.MatchString(t.Image) && revision.MatchString(t.Revision) && t.Replicas >= 1 && t.Replicas <= 100
}

// Check binds authenticated evidence to the consumer's explicit target,
// resource UID, generation and current time. Reject stale or partial results.
func (r Report) Check(t Target, uid string, generation int64, at time.Time) error {
	if !t.Valid() || r.Target != t || uid == "" || r.RequestUID != uid || generation < 1 || r.Generation != generation ||
		r.DeploymentUID == "" || r.ReplicaSetUID == "" || r.DeploymentGeneration < 1 ||
		r.ObservedAt.IsZero() || at.Before(r.ObservedAt) || !at.Before(r.ValidUntil) ||
		r.ValidUntil.After(r.ObservedAt.Add(90*time.Second)) || int64(len(r.Pods)) != t.Replicas {
		return mismatch
	}
	seen := map[string]bool{}
	_, digest, _ := strings.Cut(t.Image, "@")
	for _, p := range r.Pods {
		if p.UID == "" || seen[p.UID] || p.ContainerID == "" || p.ImageID != digest && p.ImageID != t.Image && p.ImageID != "docker-pullable://"+t.Image {
			return mismatch
		}
		seen[p.UID] = true
	}
	return nil
}
