package target_test

import (
	"errors"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/target"
)

func fields() target.Fields {
	return target.Fields{ClusterIdentity: "enrolled-cluster-A", Namespace: "tenant-a",
		APIVersion: "apps/v1", Kind: "Deployment", Name: "frontend.prod", Container: "app"}
}

// TestExactScopeRejectsMissingAndBroadFields falsifies defaults and normalization
// that would choose another cluster/resource before any application authorization.
func TestExactScopeRejectsMissingAndBroadFields(t *testing.T) {
	for _, test := range []struct {
		name   string
		change func(*target.Fields)
	}{
		{"missing-cluster", func(f *target.Fields) { f.ClusterIdentity = "" }},
		{"trimmed-cluster", func(f *target.Fields) { f.ClusterIdentity = " enrolled-cluster-A" }},
		{"missing-version", func(f *target.Fields) { f.APIVersion = "" }},
		{"wrong-version", func(f *target.Fields) { f.APIVersion = "apps/v2" }},
		{"missing-kind", func(f *target.Fields) { f.Kind = "" }},
		{"wrong-kind", func(f *target.Fields) { f.Kind = "StatefulSet" }},
		{"missing-namespace", func(f *target.Fields) { f.Namespace = "" }},
		{"wildcard-namespace", func(f *target.Fields) { f.Namespace = "*" }},
		{"uppercase-namespace", func(f *target.Fields) { f.Namespace = "Tenant-a" }},
		{"dot-namespace", func(f *target.Fields) { f.Namespace = "tenant.a" }},
		{"missing-name", func(f *target.Fields) { f.Name = "" }},
		{"wildcard-name", func(f *target.Fields) { f.Name = "frontend*" }},
		{"path-name", func(f *target.Fields) { f.Name = "frontend/other" }},
		{"empty-label-name", func(f *target.Fields) { f.Name = "frontend..prod" }},
		{"trimmed-name", func(f *target.Fields) { f.Name = "frontend " }},
		{"missing-container", func(f *target.Fields) { f.Container = "" }},
		{"wildcard-container", func(f *target.Fields) { f.Container = "*" }},
		{"dot-container", func(f *target.Fields) { f.Container = "app.sidecar" }},
		{"trimmed-container", func(f *target.Fields) { f.Container = " app" }},
	} {
		t.Run(test.name, func(t *testing.T) {
			f := fields()
			test.change(&f)
			got, err := target.New(f)
			if !errors.Is(err, target.ErrSpec) || got != (target.TargetSpec{}) {
				t.Fatalf("unsafe exact target accepted: %+v, %v", f, err)
			}
		})
	}
}

// TestNamesKeepKubernetesLimits covers legal boundaries and rejects longer names
// before an adapter can use them to build a request.
func TestNamesKeepKubernetesLimits(t *testing.T) {
	for _, test := range []struct {
		name  string
		limit int
		set   func(*target.Fields, string)
	}{
		{"namespace", 63, func(f *target.Fields, v string) { f.Namespace = v }},
		{"deployment", 253, func(f *target.Fields, v string) { f.Name = v }},
		{"container", 63, func(f *target.Fields, v string) { f.Container = v }},
	} {
		t.Run(test.name, func(t *testing.T) {
			f := fields()
			test.set(&f, strings.Repeat("a", test.limit))
			if got, err := target.New(f); err != nil || got.Fields() != f {
				t.Fatalf("valid name boundary rejected or changed: %v", err)
			}
			test.set(&f, strings.Repeat("a", test.limit+1))
			if _, err := target.New(f); !errors.Is(err, target.ErrSpec) {
				t.Fatalf("oversized %s accepted: %v", test.name, err)
			}
		})
	}
}

// TestTargetCopiesPreserveEveryScopeField observes the exact immutable value;
// diagnostic context is not an input and cannot substitute for cluster identity.
func TestTargetCopiesPreserveEveryScopeField(t *testing.T) {
	original := fields()
	spec, err := target.New(original)
	if err != nil || spec.Fields() != original {
		t.Fatalf("target scope changed: %+v, %v", spec.Fields(), err)
	}
	input := original
	input.Namespace = "tenant-b"
	view := spec.Fields()
	view.ClusterIdentity, view.Name, view.Container = "another-cluster", "another", "sidecar"
	if spec.Fields() != original {
		t.Fatal("editing detached target fields changed the requested scope")
	}
	for _, change := range []func(*target.Fields){
		func(f *target.Fields) { f.ClusterIdentity = "enrolled-cluster-B" },
		func(f *target.Fields) { f.Namespace = "tenant-b" },
		func(f *target.Fields) { f.Name = "backend" },
		func(f *target.Fields) { f.Container = "sidecar" },
	} {
		f := original
		change(&f)
		other, err := target.New(f)
		if err != nil || other == spec {
			t.Fatalf("another exact scope collapsed into the same target: %+v, %v", f, err)
		}
	}
	var zero target.TargetSpec
	if _, err := target.New(zero.Fields()); !errors.Is(err, target.ErrSpec) {
		t.Fatalf("zero target accepted: %v", err)
	}
}
