package truststatepublish

import (
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	pod "pipeline-tool/internal/aprime/application/podoutcome"
)

// NewPod selects the explicit v2 outcome delegation and v2 source-event gateway.
// The generic signed KeyState stays v1; its original bundle/key/root enrollment
// must match the v2 delegation. Witness trust remains its independent profile.
// No bytes or database hint can switch an existing service between profiles.
func NewPod(p Ports, c Config) (*Service, error) {
	s, err := New(p, c)
	if err != nil {
		return nil, err
	}
	s.pod = true
	return s, nil
}

func (s *Service) outcomeSource() string {
	if s.pod {
		return "pod_outcome_authority"
	}
	return "outcome_authority"
}

func (s *Service) validAuthority(a freeze.Authority, anchor freeze.Anchor, b offline.KeyState) bool {
	if !s.pod {
		return a.ValidAt(anchor, b.Scope, b.ControlDomainID, b.IssuedAt)
	}
	// Only the authority's signed target projection is checked here. This does
	// not issue or verify a platform qualification or grant workload execution.
	t := b.Scope
	spec := q.Spec{Target: q.Target{Namespace: t.Namespace, Deployment: t.Deployment, Container: t.Container, EndpointDigest: t.EndpointDigest, LeafSPKIDigest: t.LeafSPKIDigest}}
	return pod.ValidAuthority(a, anchor, spec, b.ControlDomainID, b.IssuedAt) && a.Policy.Scope == b.Scope
}
