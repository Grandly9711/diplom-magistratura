package finalizationpg

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"reflect"
	"sort"
	"strconv"
	"strings"
	"time"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/target"
)

// object represents one decoded database row as JSON fields. Test comparisons retain
// number representations while inspecting the complete row across a reader operation.
type object = map[string]any

// facts groups every row by fixture table. The suite compares sorted snapshots before and
// after a read to detect a mutation even in rows outside the runtime reader's projection.
type facts map[string][]object

// effectEntry is the test's alias for the product journal entry. Expected table history
// can use the same transition representation as the effect aggregate.
type effectEntry = effect.JournalEntry

func decodeObject(data []byte) object {
	var x object
	d := json.NewDecoder(bytes.NewReader(data))
	d.UseNumber()
	if err := d.Decode(&x); err != nil {
		panic(err)
	}
	return x
}
func jsonText(x any) string {
	b, err := json.Marshal(x)
	if err != nil {
		panic(err)
	}
	return string(b)
}
func obj(x any) object { return x.(map[string]any) }
func text(x any) string {
	if x == nil {
		return ""
	}
	return x.(string)
}
func integer(x any) int64 {
	n, err := strconv.ParseInt(string(x.(json.Number)), 10, 64)
	if err != nil {
		panic(err)
	}
	return n
}
func decode[T any](x any) T {
	var y T
	if err := json.Unmarshal([]byte(jsonText(x)), &y); err != nil {
		panic(err)
	}
	return y
}
func chainID(k app.AttemptKey) string {
	return strings.Join([]string{k.Scope.ControlDomainID, k.Scope.PlacementID, k.Identity.OperationID, k.Identity.EffectID}, "/")
}

func intent(i app.AcceptedIntent) object {
	return object{"Target": i.Target.Fields(), "IntentRef": i.IntentRef, "IntentRevision": i.IntentRevision, "PrincipalRef": i.PrincipalRef,
		"ClientRequestID": i.ClientRequestID, "Transport": i.Transport, "OwnerRef": i.OwnerRef, "ArtifactAuthorizationRef": i.ArtifactAuthorizationRef, "DesiredStateRef": i.DesiredStateRef}
}

var tables = []string{"control_domains", "physical_clusters", "gates", "coordination_scopes", "placements", "operations", "plans", "effects", "attempts", "journal", "completions", "projection_verifications", "projection_signature_checks", "principals", "scope_grants"}

func table(name string) string {
	if name == "principals" || name == "scope_grants" {
		return "read_security." + name
	}
	return "read_core." + name
}

// facts reads every row of every fixture table, including rows no runtime filter
// selects. Sorted raw JSON plus exact columns/lease expiry is the mutation oracle.
func (f *fixture) facts(ctx context.Context) (facts, error) {
	fields := []string{}
	for _, name := range tables {
		fields = append(fields, "'"+name+"',(SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY to_jsonb(t)::text),'[]'::jsonb) FROM "+table(name)+" t)")
	}
	var data []byte
	if err := f.admin.QueryRowContext(ctx, "SELECT jsonb_build_object("+strings.Join(fields, ",")+")").Scan(&data); err != nil {
		return nil, err
	}
	var result facts
	d := json.NewDecoder(bytes.NewReader(data))
	d.UseNumber()
	err := d.Decode(&result)
	return result, err
}

func (f *fixture) insert(name string, row object) error {
	columns := []string{}
	for c := range row {
		columns = append(columns, c)
	}
	sort.Strings(columns)
	values := []any{}
	params := []string{}
	for i, c := range columns {
		x := row[c]
		switch v := x.(type) {
		case map[string]any, []any:
			x = jsonText(v)
		case json.Number:
			x = integer(v)
		}
		values = append(values, x)
		params = append(params, fmt.Sprintf("$%d", i+1))
	}
	_, err := f.admin.Exec("INSERT INTO "+table(name)+"("+strings.Join(columns, ",")+") VALUES("+strings.Join(params, ",")+") ON CONFLICT DO NOTHING", values...)
	return err
}

func (f *fixture) seed(d object) error {
	k, g, o, p, e := obj(d["key"]), obj(d["gate"]), obj(d["operation"]), obj(d["plan"]), obj(d["effect"])
	s, store, id := obj(k["Scope"]), obj(k["Store"]), obj(k["Identity"])
	domain, place, scope := s["ControlDomainID"], s["PlacementID"], s["CoordinationID"]
	chain := object{"domain_id": domain, "placement_id": place, "operation_id": id["OperationID"], "effect_id": id["EffectID"]}
	with := func(extra object) object {
		r := object{}
		for k, v := range chain {
			r[k] = v
		}
		for k, v := range extra {
			r[k] = v
		}
		return r
	}
	rows := []struct {
		name string
		row  object
	}{
		{"control_domains", object{"domain_id": domain, "store_uuid": store["UUID"], "schema_version": store["SchemaVersion"], "canonicalization_version": store["CanonicalizationVersion"]}},
		{"physical_clusters", object{"domain_id": domain, "cluster_id": obj(g["Key"])["Cluster"], "cluster_identity": obj(d["placement"])["ClusterIdentity"], "state": "active"}},
		{"gates", object{"domain_id": domain, "cluster_id": obj(g["Key"])["Cluster"], "version": obj(g["Generation"])["Version"], "admission_epoch": obj(g["Generation"])["AdmissionEpoch"],
			"stage": g["Stage"], "profile_ref": g["ProfileRef"], "scope_set_version": g["ScopeSetVersion"], "marker_tail": g["MarkerTail"], "use_ledger_version": g["UseLedgerVersion"], "closure": g["Closure"], "incident_ref": g["IncidentRef"]}},
		{"coordination_scopes", object{"domain_id": domain, "scope_id": scope, "holder_worker_id": k["WorkerID"], "epoch": k["Epoch"], "lease_expires_at": "2099-01-01T00:00:00Z"}},
		{"placements", object{"domain_id": domain, "placement_id": place, "scope_id": scope, "cluster_id": obj(g["Key"])["Cluster"], "namespace": obj(d["placement"])["Namespace"], "deployment": obj(d["placement"])["Deployment"]}},
		{"operations", object{"domain_id": domain, "placement_id": place, "operation_id": o["ID"], "version": o["Version"], "state": o["State"], "cancel_requested": o["CancelRequested"], "superseded": o["Superseded"], "accepted_intent": o["Intent"]}},
		{"plans", object{"domain_id": domain, "placement_id": place, "operation_id": id["OperationID"], "plan_id": id["PlanID"], "payload": object{"Intent": p["Intent"], "Kind": p["Kind"], "Precondition": p["Precondition"]}}},
		{"effects", with(object{"plan_id": id["PlanID"], "version": e["Version"]})},
	}
	for _, a := range e["Attempts"].([]any) {
		a := obj(a)
		rows = append(rows, struct {
			name string
			row  object
		}{"attempts", with(object{"attempt_id": a["ID"], "version": a["Version"], "state": a["State"], "number": a["Number"], "dispatch": a["Dispatch"], "guard_basis": a["Guard"], "reservation_ref": a["ReservationRef"], "command_basis": a["Command"], "receipt_basis": a["Receipt"], "outcome_basis": a["Outcome"]})})
	}
	for n, j := range d["journal"].([]any) {
		j := obj(j)
		rows = append(rows, struct {
			name string
			row  object
		}{"journal", with(object{"attempt_id": j["AttemptID"], "seq": n + 1, "entry_effect_version": j["EffectVersion"], "attempt_version": j["AttemptVersion"], "kind": j["Kind"], "input_value": j["Input"], "payload": object{}})})
	}
	if d["record"] != nil {
		r := obj(d["record"])
		c := obj(r["Command"])
		binding := with(object{"attempt_id": c["AttemptID"]})
		add := func(extra object) object {
			v := object{}
			for k, x := range binding {
				v[k] = x
			}
			for k, x := range extra {
				v[k] = x
			}
			return v
		}
		rows = append(rows,
			struct {
				name string
				row  object
			}{"projection_verifications", add(object{"verification_id": c["VerificationRef"], "kind": obj(r["Outcome"])["Kind"], "content_digest": r["ContentDigest"]})},
			struct {
				name string
				row  object
			}{"projection_signature_checks", add(object{"check_id": r["SignatureCheckRef"], "verification_id": r["CheckedVerificationRef"], "checked_content_digest": r["CheckedContentDigest"]})},
			struct {
				name string
				row  object
			}{"completions", add(object{"version": r["EffectVersion"], "actor_worker_id": r["WorkerID"], "actor_epoch": r["Epoch"], "payload": object{}, "completion_id": c["ID"],
				"expected_operation_version": c["ExpectedOperationVersion"], "expected_effect_version": c["ExpectedEffectVersion"], "expected_attempt_version": c["ExpectedAttemptVersion"], "expected_attempt_state": c["ExpectedAttemptState"], "verification_id": c["VerificationRef"], "check_id": r["SignatureCheckRef"], "attempt_version": r["AttemptVersion"], "state": r["State"], "committed_at": r["CommittedAt"]})})
	}
	for _, r := range rows {
		if err := f.insert(r.name, r.row); err != nil {
			return fmt.Errorf("seed %s: %w", r.name, err)
		}
	}
	return nil
}

func (f *fixture) replaceJournal(ctx context.Context, k app.AttemptKey, entries []effectEntry) error {
	if err := f.assertFacts(ctx); err != nil {
		return err
	}
	tx, err := f.admin.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	args := []any{k.Scope.ControlDomainID, k.Scope.PlacementID, k.Identity.OperationID, k.Identity.EffectID}
	if _, err := tx.ExecContext(ctx, "DELETE FROM read_core.journal WHERE domain_id=$1 AND placement_id=$2 AND operation_id=$3 AND effect_id=$4", args...); err != nil {
		return err
	}
	for n, j := range entries {
		values := append(append([]any{}, args...), j.AttemptID, n+1, j.EffectVersion, j.AttemptVersion, j.Kind, jsonText(j.Input))
		if _, err := tx.ExecContext(ctx, "INSERT INTO read_core.journal(domain_id,placement_id,operation_id,effect_id,attempt_id,seq,entry_effect_version,attempt_version,kind,input_value,payload) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb,'{}')", values...); err != nil {
			return err
		}
	}
	if err := tx.Commit(); err != nil {
		return err
	}
	f.baseline, err = f.facts(ctx)
	return err
}

func matches(row object, keys object) bool {
	for k, v := range keys {
		if !reflect.DeepEqual(row[k], v) {
			return false
		}
	}
	return true
}
func find(rows []object, keys object) object {
	var found object
	for _, r := range rows {
		if matches(r, keys) {
			if found != nil {
				panic("nonunique raw lookup")
			}
			found = r
		}
	}
	if found == nil {
		panic("missing raw lookup")
	}
	return found
}
func pick(row object, keys ...string) object {
	r := object{}
	for _, k := range keys {
		r[k] = row[k]
	}
	return r
}

// rawState never calls the runtime SQL function or replays the raw journal.
// Its typed anchors only supply private domain representation after raw-column
// equality checks; all mutable metadata and original Inputs come from the DB.
func (f *fixture) rawState(raw facts, e object) (s app.WitnessFinalizationSnapshot, expiry time.Time, err error) {
	defer func() {
		if x := recover(); x != nil {
			s = app.WitnessFinalizationSnapshot{}
			expiry = time.Time{}
			err = fmt.Errorf("raw inventory malformed: %v", x)
		}
	}()
	chain := pick(e, "domain_id", "placement_id", "operation_id", "effect_id")
	pl := find(raw["placements"], pick(e, "domain_id", "placement_id"))
	cs := find(raw["coordination_scopes"], object{"domain_id": pl["domain_id"], "scope_id": pl["scope_id"]})
	d := find(raw["control_domains"], pick(e, "domain_id"))
	pc := find(raw["physical_clusters"], object{"domain_id": pl["domain_id"], "cluster_id": pl["cluster_id"]})
	g := find(raw["gates"], pick(pc, "domain_id", "cluster_id"))
	op := find(raw["operations"], pick(e, "domain_id", "placement_id", "operation_id"))
	pn := find(raw["plans"], pick(e, "domain_id", "placement_id", "operation_id", "plan_id"))
	k := app.AttemptKey{Store: app.StoreIdentity{UUID: text(d["store_uuid"]), SchemaVersion: int(integer(d["schema_version"])), CanonicalizationVersion: int(integer(d["canonicalization_version"]))}, Scope: app.Scope{ControlDomainID: text(e["domain_id"]), PlacementID: text(pl["placement_id"]), CoordinationID: text(pl["scope_id"])}, WorkerID: text(cs["holder_worker_id"]), Epoch: integer(cs["epoch"]), Identity: effect.Identity{OperationID: text(e["operation_id"]), EffectID: text(e["effect_id"]), PlanID: text(e["plan_id"])}}
	anchor, ok := f.anchors[chainID(k)]
	if !ok {
		return s, expiry, errors.New("unexpected raw Effect")
	}
	var attempts []effect.AttemptSnapshot
	for _, a := range raw["attempts"] {
		if matches(a, chain) {
			attempts = append(attempts, decode[effect.AttemptSnapshot](object{"ID": a["attempt_id"], "Number": a["number"], "Version": a["version"], "State": a["state"], "Dispatch": a["dispatch"], "Guard": a["guard_basis"], "ReservationRef": a["reservation_ref"], "Command": a["command_basis"], "Receipt": a["receipt_basis"], "Outcome": a["outcome_basis"]}))
		}
	}
	sort.Slice(attempts, func(i, j int) bool { return attempts[i].Number < attempts[j].Number })
	if k.Identity != anchor.Work.Effect.Identity() || integer(e["version"]) != anchor.Work.Effect.Version() || !reflect.DeepEqual(attempts, anchor.Work.Effect.Attempts()) {
		return s, expiry, errors.New("raw projection differs from typed fixture anchor")
	}
	m := anchor.Work.Plan.Metadata()
	expectedPlan := decodeObject([]byte(jsonText(object{"Intent": intent(app.AcceptedIntent{Target: m.Target, IntentRef: m.IntentRef, IntentRevision: m.IntentRevision, PrincipalRef: m.PrincipalRef, ClientRequestID: m.ClientRequestID, Transport: m.Transport, OwnerRef: m.OwnerRef, ArtifactAuthorizationRef: m.ArtifactAuthorizationRef, DesiredStateRef: m.DesiredStateRef}), "Kind": anchor.Work.Plan.Kind(), "Precondition": anchor.Work.Plan.Precondition()})))
	if !reflect.DeepEqual(pn["payload"], expectedPlan) {
		return s, expiry, errors.New("raw Plan differs from immutable typed fixture anchor")
	}
	i := obj(op["accepted_intent"])
	targetSpec, err := target.New(decode[target.Fields](i["Target"]))
	if err != nil {
		return s, expiry, err
	}
	accepted := decode[app.AcceptedIntent](i)
	accepted.Target = targetSpec
	s.Work = app.AttemptSnapshot{Key: k, Placement: app.Placement{ClusterIdentity: text(pc["cluster_identity"]), Namespace: text(pl["namespace"]), Deployment: text(pl["deployment"])}, Operation: app.OperationSnapshot{ID: text(op["operation_id"]), Version: integer(op["version"]), State: app.OperationState(text(op["state"])), CancelRequested: op["cancel_requested"].(bool), Superseded: op["superseded"].(bool), Intent: accepted}, Plan: anchor.Work.Plan, Effect: anchor.Work.Effect}
	s.Gate = app.GateSnapshot{Key: app.GateKey{Store: k.Store, Cluster: app.PhysicalClusterID(text(g["cluster_id"]))}, Generation: app.GateGeneration{Version: integer(g["version"]), AdmissionEpoch: integer(g["admission_epoch"])}, Stage: app.GateStage(text(g["stage"])), ProfileRef: text(g["profile_ref"]), ScopeSetVersion: integer(g["scope_set_version"]), MarkerTail: integer(g["marker_tail"]), UseLedgerVersion: integer(g["use_ledger_version"]), Closure: decode[app.GateClosure](g["closure"]), IncidentRef: text(g["incident_ref"])}
	var journal []object
	for _, j := range raw["journal"] {
		if matches(j, chain) {
			journal = append(journal, j)
		}
	}
	sort.Slice(journal, func(i, j int) bool { return integer(journal[i]["seq"]) < integer(journal[j]["seq"]) })
	for _, j := range journal {
		s.Journal = append(s.Journal, decode[effectEntry](object{"Kind": j["kind"], "AttemptID": j["attempt_id"], "EffectVersion": j["entry_effect_version"], "AttemptVersion": j["attempt_version"], "Input": j["input_value"]}))
	}
	for _, c := range raw["completions"] {
		if !matches(c, chain) {
			continue
		}
		if s.Record.Command.ID != "" {
			return s, expiry, errors.New("unexpected second Witness completion")
		}
		binding := pick(c, "domain_id", "placement_id", "operation_id", "effect_id", "attempt_id")
		vk := pick(c, "domain_id", "placement_id", "operation_id", "effect_id", "attempt_id", "verification_id")
		v := find(raw["projection_verifications"], vk)
		ck := pick(c, "domain_id", "placement_id", "operation_id", "effect_id", "attempt_id", "check_id")
		sc := find(raw["projection_signature_checks"], ck)
		r := object{"Command": object{"ID": c["completion_id"], "Gate": s.Gate.Key, "Scope": k.Scope, "Identity": k.Identity, "AttemptID": c["attempt_id"], "ExpectedOperationVersion": c["expected_operation_version"], "ExpectedEffectVersion": c["expected_effect_version"], "ExpectedAttemptVersion": c["expected_attempt_version"], "ExpectedAttemptState": c["expected_attempt_state"], "VerificationRef": c["verification_id"]}, "Outcome": object{"Kind": v["kind"], "Reference": v["verification_id"], "Binding": effect.Binding{Identity: k.Identity, AttemptID: text(binding["attempt_id"])}}, "SignatureCheckRef": sc["check_id"], "CheckedVerificationRef": sc["verification_id"], "ContentDigest": v["content_digest"], "CheckedContentDigest": sc["checked_content_digest"], "State": c["state"], "EffectVersion": c["version"], "AttemptVersion": c["attempt_version"], "WorkerID": c["actor_worker_id"], "Epoch": c["actor_epoch"], "CommittedAt": c["committed_at"]}
		s.Record = decode[app.WitnessFinalizationRecord](r)
		s.Record.CommittedAt = s.Record.CommittedAt.UTC()
	}
	expiry, err = time.Parse(time.RFC3339Nano, text(cs["lease_expires_at"]))
	return s, expiry.UTC(), err
}
