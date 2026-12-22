package secureworkload

import (
	"errors"
	"strings"
	"testing"
	"time"
)

const fixtureGroup = "aprime.example.test"

var fixtureCluster = "sha256:" + strings.Repeat("c", 64)

// issued supplies a synthetic projection only for transport and replay tests.
func issued(target Target) Projection {
	at := time.Unix(1700000000, 0).UTC()
	return (&podPublication{target: target, operation: "operation-1", effect: "effect-1", attempt: "attempt-1",
		digest: "sha256:" + strings.Repeat("a", 64), stored: at, asOf: at}).projection()
}

func TestVerifiedStatusRequiresReceipt(t *testing.T) {
	target := Target{ClusterIdentity: fixtureCluster, Namespace: "test-ns", Name: "release", UID: "uid-1", Generation: 1}
	p := Projection{Target: target, Phase: "Verified", Reason: "OutcomeIssued", TransitionTime: time.Unix(1700000000, 0).UTC(),
		OperationID: "operation-1", EffectID: "effect-1", AttemptID: "attempt-1", AttestationDigest: "sha256:" + strings.Repeat("a", 64)}
	if _, err := p.statusFor(target); !errors.Is(err, ErrProjection) {
		t.Fatalf("unsigned projection reached Verified: err=%v", err)
	}
}

func TestBoundStatusProjection(t *testing.T) {
	target := Target{ClusterIdentity: fixtureCluster, Namespace: "sample", Name: "workload", UID: "uid-1", Generation: 2}
	for _, tc := range []struct {
		name   string
		change func(*Projection)
	}{
		{"cluster", func(p *Projection) { p.Target.ClusterIdentity = "other" }},
		{"namespace", func(p *Projection) { p.Target.Namespace = "other" }},
		{"name", func(p *Projection) { p.Target.Name = "other" }},
		{"uid", func(p *Projection) { p.Target.UID = "other" }},
		{"generation", func(p *Projection) { p.Target.Generation-- }},
		{"no_operation", func(p *Projection) { p.OperationID = "" }},
		{"no_effect", func(p *Projection) { p.EffectID = "" }},
		{"no_attempt", func(p *Projection) { p.AttemptID = "" }},
		{"no_envelope", func(p *Projection) { p.AttestationDigest = "" }},
		{"bad_digest", func(p *Projection) { p.AttestationDigest = "sha256:broken" }},
		{"unknown_phase", func(p *Projection) { p.Phase = "Synced" }},
		{"other_valid_digest", func(p *Projection) { p.AttestationDigest = fixtureCluster }},
		{"other_operation", func(p *Projection) { p.OperationID = "another-operation" }},
		{"reference", func(p *Projection) { p.AttestationRef = "other-location" }},
		{"ownership", func(p *Projection) { p.BoundTargetUID = "observed-deployment" }},
		{"different_reason", func(p *Projection) { p.Reason = "CurrentTrust" }},
		{"different_time", func(p *Projection) { p.TransitionTime = p.TransitionTime.Add(time.Second) }},
		{"different_phase", func(p *Projection) { p.Phase = "Accepted" }},
	} {
		t.Run(tc.name, func(t *testing.T) {
			p := issued(target)
			tc.change(&p)
			if status, err := p.statusFor(p.Target); !errors.Is(err, ErrProjection) || status != nil {
				t.Fatalf("got status=%v error=%v", status, err)
			}
		})
	}
	for _, phase := range []string{"Accepted", "Progressing", "Verified", "Rejected", "AttentionRequired"} {
		p := Projection{Target: target, Phase: phase, Reason: "ProgressRecorded", TransitionTime: time.Unix(1700000000, 0).UTC()}
		if phase == "Verified" {
			p = issued(target)
		}
		s, err := p.statusFor(target)
		if err != nil || s["observedGeneration"] != int64(2) || s["conditions"].([]any)[0].(map[string]any)["type"] != phase {
			t.Fatalf("%s: status=%v error=%v", phase, s, err)
		}
	}
}
