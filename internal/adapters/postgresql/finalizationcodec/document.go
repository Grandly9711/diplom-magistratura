package finalizationcodec

import (
	"encoding/json"
	"errors"
	"fmt"
	"reflect"
	"slices"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// Format identifies the adapter-local document shape, independently of the
// store's schema/canonicalization pins. It is not a signed payload format.
const Format = "aprime.witness-finalization-read/v1"

// ErrDocument rejects an unsupported shape, invalid Plan, journal or projection.
// No partially materialized snapshot is returned. It is not a proof verdict.
var ErrDocument = errors.New("finalizationcodec: invalid read document")

// document deliberately uses an explicit envelope for private domain values.
// Exported metadata DTO field names are part of v1, including their case. Every
// field is required; record alone may be null. This is not the older raw SQL API.
type document struct {
	Format    string                         `json:"format"`
	Key       app.AttemptKey                 `json:"key"`
	Placement app.Placement                  `json:"placement"`
	Operation operationDocument              `json:"operation"`
	Plan      planDocument                   `json:"plan"`
	Effect    effectDocument                 `json:"effect"`
	Gate      app.GateSnapshot               `json:"gate"`
	Journal   []effect.JournalEntry          `json:"journal"`
	Record    *app.WitnessFinalizationRecord `json:"record"`
}

// intentDocument records the original caller, request, target, intended state and release
// authorization references alongside a stored finalization. The codec uses those values
// to reconstruct the domain intent and check it against its operation and plan.
type intentDocument struct {
	Target                   target.Fields
	IntentRef                string
	IntentRevision           int64
	PrincipalRef             string
	ClientRequestID          string
	Transport                plan.TransportProfile
	OwnerRef                 string
	ArtifactAuthorizationRef string
	DesiredStateRef          string
}

// operationDocument carries the operation identity, version, state and cancellation or
// supersession flags together with its intent. These are persisted facts used when
// rebuilding the finalization snapshot.
type operationDocument struct {
	ID              string
	Version         int64
	State           app.OperationState
	CancelRequested bool
	Superseded      bool
	Intent          intentDocument
}

// planDocument binds the stored effect identity and intent to a plan kind and
// precondition. Decoding this part restores the planned work against which the attempt
// history can be checked.
type planDocument struct {
	Identity     effect.Identity
	Intent       intentDocument
	Kind         plan.Kind
	Precondition plan.Precondition
}

// effectDocument records the identity, version and ordered attempt snapshots of the
// external effect. The codec reconstructs the effect from this history so inconsistent
// persisted transitions can be rejected during decoding.
type effectDocument struct {
	Identity effect.Identity
	Version  int64
	Attempts []effect.AttemptSnapshot
}

// Encode serializes detached metadata for fixture producers or a future SQL
// projection writer. It validates through Decode before returning bytes, and
// never persists them. Missing completion is null; empty histories are arrays.
// References are preserved as opaque strings, without UUID remapping. JSONB
// cannot retain NUL/invalid Unicode, so such data fails instead of changing it.
func Encode(snapshot app.WitnessFinalizationSnapshot) ([]byte, error) {
	w, m := snapshot.Work, snapshot.Work.Plan.Metadata()
	d := document{Format: Format, Key: w.Key, Placement: w.Placement,
		Operation: operationDocument{ID: w.Operation.ID, Version: w.Operation.Version,
			State: w.Operation.State, CancelRequested: w.Operation.CancelRequested,
			Superseded: w.Operation.Superseded, Intent: intentToDocument(w.Operation.Intent)},
		Plan: planDocument{Identity: m.Identity, Intent: intentToDocument(app.AcceptedIntent{
			Target: m.Target, IntentRef: m.IntentRef, IntentRevision: m.IntentRevision,
			PrincipalRef: m.PrincipalRef, ClientRequestID: m.ClientRequestID, Transport: m.Transport,
			OwnerRef: m.OwnerRef, ArtifactAuthorizationRef: m.ArtifactAuthorizationRef, DesiredStateRef: m.DesiredStateRef}),
			Kind: w.Plan.Kind(), Precondition: w.Plan.Precondition()},
		Effect: effectDocument{Identity: w.Effect.Identity(), Version: w.Effect.Version(),
			Attempts: append([]effect.AttemptSnapshot{}, w.Effect.Attempts()...)},
		Gate: snapshot.Gate, Journal: append([]effect.JournalEntry{}, snapshot.Journal...)}
	if snapshot.Record != (app.WitnessFinalizationRecord{}) {
		record := snapshot.Record
		d.Record = &record
	}
	// json.Marshal replaces invalid UTF-8 rather than reporting it. Check source
	// strings first; validating its output would already have lost the bytes.
	if err := sourceStrings(reflect.ValueOf(d)); err != nil {
		return nil, fmt.Errorf("%w: %w", ErrDocument, err)
	}
	data, err := json.Marshal(d)
	if err != nil {
		return nil, fmt.Errorf("%w: serialization", ErrDocument)
	}
	if _, err := Decode(data); err != nil {
		return nil, err
	}
	return data, nil
}

// Decode consumes exactly one complete v1 document, retaining all original
// journal Inputs, CAS counters and actor/proof metadata. It reconstructs Plan
// through NewCreate/NewUpdate, rejects fields those constructors would discard,
// and checks the separately stored projection against full Effect replay.
// Duplicate/unknown/missing/case-altered fields, null scalars, numeric coercion
// and Unicode replacement are refused. It neither repairs nor renumbers history.
// Exact-key, accepted-context and completion semantics remain query-service
// checks; decoded metadata alone authenticates no caller, journal or signature.
func Decode(data []byte) (app.WitnessFinalizationSnapshot, error) {
	var d document
	if err := strictDecode(data, &d); err != nil {
		return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: shape: %w", ErrDocument, err)
	}
	if d.Format != Format {
		return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: format", ErrDocument)
	}
	intent, err := d.Plan.Intent.materialize()
	if err != nil {
		return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: plan target: %w", ErrDocument, err)
	}
	m := plan.Metadata{Identity: d.Plan.Identity, Target: intent.Target, IntentRef: intent.IntentRef,
		IntentRevision: intent.IntentRevision, PrincipalRef: intent.PrincipalRef, ClientRequestID: intent.ClientRequestID,
		Transport: intent.Transport, OwnerRef: intent.OwnerRef, ArtifactAuthorizationRef: intent.ArtifactAuthorizationRef,
		DesiredStateRef: intent.DesiredStateRef}
	pc := d.Plan.Precondition
	var p plan.ActionPlan
	switch d.Plan.Kind {
	case plan.Create:
		p, err = plan.NewCreate(m, plan.AbsenceSnapshot{Target: m.Target, ObservationRef: pc.ObservationRef})
	case plan.Update:
		p, err = plan.NewUpdate(m, plan.ResourceSnapshot{Target: m.Target, ObservationRef: pc.ObservationRef,
			UID: pc.UID, ResourceVersion: pc.ResourceVersion, OwnerRef: pc.OwnerRef},
			plan.BindingSnapshot{Target: m.Target, BindingRef: pc.BindingRef, UID: pc.UID, OwnerRef: pc.OwnerRef})
	default:
		return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: plan kind", ErrDocument)
	}
	if err != nil {
		return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: plan: %w", ErrDocument, err)
	}
	// Constructors intentionally derive these fields. Comparing the full result
	// prevents a malformed stored precondition from being silently normalized.
	if p.Precondition() != pc {
		return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: plan precondition", ErrDocument)
	}
	e, err := effect.Replay(d.Effect.Identity, d.Journal, d.Effect.Version)
	if err != nil {
		return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: %w", ErrDocument, err)
	}
	if !slices.Equal(e.Attempts(), d.Effect.Attempts) {
		return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: projection differs from journal", ErrDocument)
	}
	if err := p.MatchesEffect(e); err != nil {
		return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: %w", ErrDocument, err)
	}
	accepted, err := d.Operation.Intent.materialize()
	if err != nil {
		return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: accepted target: %w", ErrDocument, err)
	}
	s := app.WitnessFinalizationSnapshot{Work: app.AttemptSnapshot{Key: d.Key, Placement: d.Placement,
		Operation: app.OperationSnapshot{ID: d.Operation.ID, Version: d.Operation.Version,
			State: d.Operation.State, CancelRequested: d.Operation.CancelRequested,
			Superseded: d.Operation.Superseded, Intent: accepted}, Plan: p, Effect: e},
		Gate: d.Gate, Journal: d.Journal}
	if d.Record != nil {
		if *d.Record == (app.WitnessFinalizationRecord{}) {
			return app.WitnessFinalizationSnapshot{}, fmt.Errorf("%w: empty completion object", ErrDocument)
		}
		s.Record = *d.Record
	}
	return s, nil
}

func intentToDocument(i app.AcceptedIntent) intentDocument {
	return intentDocument{Target: i.Target.Fields(), IntentRef: i.IntentRef, IntentRevision: i.IntentRevision,
		PrincipalRef: i.PrincipalRef, ClientRequestID: i.ClientRequestID, Transport: i.Transport, OwnerRef: i.OwnerRef,
		ArtifactAuthorizationRef: i.ArtifactAuthorizationRef, DesiredStateRef: i.DesiredStateRef}
}

func (i intentDocument) materialize() (app.AcceptedIntent, error) {
	t, err := target.New(i.Target)
	if err != nil {
		return app.AcceptedIntent{}, err
	}
	return app.AcceptedIntent{Target: t, IntentRef: i.IntentRef, IntentRevision: i.IntentRevision,
		PrincipalRef: i.PrincipalRef, ClientRequestID: i.ClientRequestID, Transport: i.Transport, OwnerRef: i.OwnerRef,
		ArtifactAuthorizationRef: i.ArtifactAuthorizationRef, DesiredStateRef: i.DesiredStateRef}, nil
}
