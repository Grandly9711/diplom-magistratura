package plan_test

import (
	"errors"
	"testing"

	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// metadata supplies explicit record assertions, without a store or verifier.
func metadata(t *testing.T) plan.Metadata {
	t.Helper()
	scope, err := target.New(target.Fields{ClusterIdentity: "enrolled-cluster-A", Namespace: "tenant-a",
		APIVersion: "apps/v1", Kind: "Deployment", Name: "frontend", Container: "app"})
	if err != nil {
		t.Fatal(err)
	}
	return plan.Metadata{Identity: effect.Identity{OperationID: "operation-1", EffectID: "effect-1", PlanID: "plan-1"},
		Target: scope, IntentRef: "intent-record-1", IntentRevision: 7, PrincipalRef: "principal-A",
		ClientRequestID: "request-A", Transport: plan.TorOnionMTLS, OwnerRef: "owner-A",
		ArtifactAuthorizationRef: "artifact-authorization-A", DesiredStateRef: "immutable-full-template-A"}
}

func snapshots(m plan.Metadata) (plan.AbsenceSnapshot, plan.ResourceSnapshot, plan.BindingSnapshot) {
	return plan.AbsenceSnapshot{Target: m.Target, ObservationRef: "absence-read-A"},
		plan.ResourceSnapshot{Target: m.Target, ObservationRef: "present-read-A", UID: "uid-A", ResourceVersion: "opaque-rv-A", OwnerRef: m.OwnerRef},
		plan.BindingSnapshot{Target: m.Target, BindingRef: "prior-binding-A", UID: "uid-A", OwnerRef: m.OwnerRef}
}

// changedTarget constructs another legal scope, avoiding malformed-input errors
// that could conceal a missing exact target check.
func changedTarget(t *testing.T, original target.TargetSpec, field string) target.TargetSpec {
	t.Helper()
	f := original.Fields()
	switch field {
	case "cluster":
		f.ClusterIdentity = "enrolled-cluster-B"
	case "namespace":
		f.Namespace = "tenant-b"
	case "deployment":
		f.Name = "backend"
	case "container":
		f.Container = "sidecar"
	default:
		t.Fatal("unknown fixture field")
	}
	changed, err := target.New(f)
	if err != nil {
		t.Fatal(err)
	}
	return changed
}

// TestPlanPreservesRequestAndResourceConditions observes both distinct actions
// and every bound request field; caller-selected transport has no implicit default.
func TestPlanPreservesRequestAndResourceConditions(t *testing.T) {
	for _, profile := range []plan.TransportProfile{plan.DirectMTLS, plan.TorExitTLS, plan.TorOnionMTLS, plan.I2PDestinationTLS} {
		t.Run(string(profile), func(t *testing.T) {
			m := metadata(t)
			m.Transport = profile
			absent, observed, binding := snapshots(m)
			created, err := plan.NewCreate(m, absent)
			if err != nil {
				t.Fatal(err)
			}
			updated, err := plan.NewUpdate(m, observed, binding)
			if err != nil {
				t.Fatal(err)
			}
			if created.Kind() != plan.Create || created.Precondition() != (plan.Precondition{
				Presence: plan.MustBeAbsent, ObservationRef: absent.ObservationRef, OwnerRef: m.OwnerRef,
			}) {
				t.Fatalf("Create changed action or absence condition: %+v", created.Precondition())
			}
			if updated.Kind() != plan.Update || updated.Precondition() != (plan.Precondition{
				Presence: plan.MustBeOwned, ObservationRef: observed.ObservationRef, BindingRef: binding.BindingRef,
				UID: observed.UID, ResourceVersion: observed.ResourceVersion, OwnerRef: m.OwnerRef,
			}) {
				t.Fatalf("Update changed action or exact UID/RV/binding condition: %+v", updated.Precondition())
			}
			for _, p := range []plan.ActionPlan{created, updated} {
				if p.Metadata() != m {
					t.Fatalf("plan lost accepted request context: %+v", p.Metadata())
				}
			}
		})
	}
}

// TestIncompleteMetadataNeverProducesAPlan rejects forgery-friendly omitted
// request fields for both constructors; errors must return the invalid zero plan.
func TestIncompleteMetadataNeverProducesAPlan(t *testing.T) {
	for _, test := range []struct {
		name   string
		change func(*plan.Metadata)
	}{
		{"operation", func(m *plan.Metadata) { m.Identity.OperationID = "" }},
		{"effect", func(m *plan.Metadata) { m.Identity.EffectID = "" }},
		{"plan", func(m *plan.Metadata) { m.Identity.PlanID = "" }},
		{"zero-target", func(m *plan.Metadata) { m.Target = target.TargetSpec{} }},
		{"intent", func(m *plan.Metadata) { m.IntentRef = "" }},
		{"negative-revision", func(m *plan.Metadata) { m.IntentRevision = -1 }},
		{"principal", func(m *plan.Metadata) { m.PrincipalRef = "" }},
		{"request-id", func(m *plan.Metadata) { m.ClientRequestID = "" }},
		{"transport-missing", func(m *plan.Metadata) { m.Transport = "" }},
		{"transport-unsupported", func(m *plan.Metadata) { m.Transport = "unsupported_transport" }},
		{"owner", func(m *plan.Metadata) { m.OwnerRef = "" }},
		{"artifact-authorization", func(m *plan.Metadata) { m.ArtifactAuthorizationRef = "" }},
		{"desired-state", func(m *plan.Metadata) { m.DesiredStateRef = "" }},
		{"untrimmed-principal", func(m *plan.Metadata) { m.PrincipalRef = " principal-A" }},
	} {
		t.Run(test.name, func(t *testing.T) {
			m := metadata(t)
			test.change(&m)
			absent, observed, binding := snapshots(m)
			created, createErr := plan.NewCreate(m, absent)
			updated, updateErr := plan.NewUpdate(m, observed, binding)
			if !errors.Is(createErr, plan.ErrMetadata) || !errors.Is(updateErr, plan.ErrMetadata) ||
				created != (plan.ActionPlan{}) || updated != (plan.ActionPlan{}) {
				t.Fatalf("invalid request metadata accepted: %+v, Create=%v Update=%v", m, createErr, updateErr)
			}
		})
	}
	// The intent revision counter can start at zero; it is not a CR generation.
	m := metadata(t)
	m.IntentRevision = 0
	absent, _, _ := snapshots(m)
	if _, err := plan.NewCreate(m, absent); err != nil {
		t.Fatalf("initial intent revision rejected: %v", err)
	}
}

// TestCreateRequiresTheExactAbsenceRead prevents a foreign read from substituting
// for requested absence, independently of namespace/context defaults.
func TestCreateRequiresTheExactAbsenceRead(t *testing.T) {
	m := metadata(t)
	absent, _, _ := snapshots(m)
	for _, field := range []string{"cluster", "namespace", "deployment", "container"} {
		t.Run(field, func(t *testing.T) {
			foreign := absent
			foreign.Target = changedTarget(t, m.Target, field)
			if p, err := plan.NewCreate(m, foreign); !errors.Is(err, plan.ErrTarget) || p != (plan.ActionPlan{}) {
				t.Fatalf("foreign absence read accepted: %s, %v", field, err)
			}
		})
	}
	for _, ref := range []string{"", " ", " absence-read-A"} {
		absent.ObservationRef = ref
		if p, err := plan.NewCreate(m, absent); !errors.Is(err, plan.ErrPrecondition) || p != (plan.ActionPlan{}) {
			t.Fatalf("missing absence read accepted: %q, %v", ref, err)
		}
	}
}

// TestUpdateRequiresTheWholePriorBinding falsifies trusting an owner marker or
// a name without a separately bound resource. Legal foreign targets avoid making
// an unrelated format error look like successful protection.
func TestUpdateRequiresTheWholePriorBinding(t *testing.T) {
	m := metadata(t)
	_, observed, binding := snapshots(m)
	for _, source := range []string{"read", "binding"} {
		for _, field := range []string{"cluster", "namespace", "deployment", "container"} {
			t.Run(source+"-"+field, func(t *testing.T) {
				o, b := observed, binding
				if source == "read" {
					o.Target = changedTarget(t, m.Target, field)
				} else {
					b.Target = changedTarget(t, m.Target, field)
				}
				if p, err := plan.NewUpdate(m, o, b); !errors.Is(err, plan.ErrTarget) || p != (plan.ActionPlan{}) {
					t.Fatalf("foreign update basis accepted: %s %s, %v", source, field, err)
				}
			})
		}
	}
	for _, test := range []struct {
		name   string
		change func(*plan.ResourceSnapshot, *plan.BindingSnapshot)
	}{
		{"no-read", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { o.ObservationRef = "" }},
		{"no-binding", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { b.BindingRef = "" }},
		{"no-uid", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { o.UID, b.UID = "", "" }},
		{"no-rv", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { o.ResourceVersion = "" }},
		{"recreated", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { o.UID = "uid-B" }},
		{"wrong-bound-uid", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { b.UID = "uid-B" }},
		{"foreign-marker", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { o.OwnerRef = "owner-B" }},
		{"wrong-binding-owner", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { b.OwnerRef = "owner-B" }},
		{"both-foreign-owners", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { o.OwnerRef, b.OwnerRef = "owner-B", "owner-B" }},
		{"blank-rv", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { o.ResourceVersion = " " }},
		{"untrimmed-binding", func(o *plan.ResourceSnapshot, b *plan.BindingSnapshot) { b.BindingRef = " prior-binding-A" }},
	} {
		t.Run(test.name, func(t *testing.T) {
			o, b := observed, binding
			test.change(&o, &b)
			if p, err := plan.NewUpdate(m, o, b); !errors.Is(err, plan.ErrPrecondition) || p != (plan.ActionPlan{}) {
				t.Fatalf("unsafe update precondition accepted: %s, %v", test.name, err)
			}
		})
	}
}

// TestPlanViewsCannotRewriteTheAcceptedRequest checks immutability across input
// edits, detached getters, and another independently constructed plan.
func TestPlanViewsCannotRewriteTheAcceptedRequest(t *testing.T) {
	m := metadata(t)
	_, observed, binding := snapshots(m)
	p, err := plan.NewUpdate(m, observed, binding)
	if err != nil {
		t.Fatal(err)
	}
	wantMetadata, wantCondition := p.Metadata(), p.Precondition()
	m.PrincipalRef, m.ClientRequestID, m.Transport = "principal-B", "request-B", plan.DirectMTLS
	observed.UID, observed.ResourceVersion, binding.BindingRef = "uid-B", "rv-B", "binding-B"
	view := p.Metadata()
	view.Identity.PlanID, view.DesiredStateRef = "plan-B", "template-B"
	condition := p.Precondition()
	condition.UID, condition.ResourceVersion, condition.Presence = "uid-B", "rv-B", plan.MustBeAbsent
	if p.Metadata() != wantMetadata || p.Precondition() != wantCondition || p.Kind() != plan.Update {
		t.Fatal("input or view edit changed the accepted plan")
	}
	m = metadata(t)
	m.Identity.EffectID, m.Identity.PlanID, m.DesiredStateRef = "effect-B", "plan-B", "template-B"
	absent, _, _ := snapshots(m)
	if _, err := plan.NewCreate(m, absent); err != nil || p.Metadata() != wantMetadata || p.Precondition() != wantCondition {
		t.Fatalf("another plan rewrote the earlier proposal: %v", err)
	}
}

// TestPlanMatchesOnlyTheExactEffect prevents relinking a frozen plan to another
// Operation/Effect/Plan. It checks metadata relationship, not dispatch authority.
func TestPlanMatchesOnlyTheExactEffect(t *testing.T) {
	m := metadata(t)
	absent, _, _ := snapshots(m)
	p, err := plan.NewCreate(m, absent)
	if err != nil {
		t.Fatal(err)
	}
	for _, field := range []string{"same", "operation", "effect", "plan"} {
		t.Run(field, func(t *testing.T) {
			id := m.Identity
			switch field {
			case "operation":
				id.OperationID = "operation-B"
			case "effect":
				id.EffectID = "effect-B"
			case "plan":
				id.PlanID = "plan-B"
			}
			e, err := effect.New(id)
			if err != nil {
				t.Fatal(err)
			}
			err = p.MatchesEffect(e)
			if field == "same" && err != nil || field != "same" && !errors.Is(err, plan.ErrEffect) {
				t.Fatalf("wrong Effect relationship accepted or matching one refused: %s, %v", field, err)
			}
		})
	}
	var zero plan.ActionPlan
	e, err := effect.New(m.Identity)
	if err != nil {
		t.Fatal(err)
	}
	if err := zero.MatchesEffect(e); !errors.Is(err, plan.ErrMetadata) {
		t.Fatalf("zero plan matched a usable Effect: %v", err)
	}
	if err := p.MatchesEffect(effect.Effect{}); !errors.Is(err, plan.ErrEffect) {
		t.Fatalf("plan matched a zero Effect: %v", err)
	}
}
