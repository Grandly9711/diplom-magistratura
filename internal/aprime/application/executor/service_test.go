package executor

import (
	"context"
	"errors"
	"sync"
	"testing"
	"time"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/effect"
)

// These fakes test orchestration/linear use only, not cryptography, SQL or HTTP.
type ledger struct {
	snapshot    Snapshot
	now         time.Time
	uses, reads int
	commitErr   error
	after       func()
}

func (l *ledger) Now(context.Context) (time.Time, error) { return l.now, nil }
func (l *ledger) Consume(ctx context.Context, e Expected, check func(context.Context, Snapshot, Clock) error) error {
	if l.snapshot.UseState != app.DispatchUnused {
		return ErrConsumed
	}
	if err := check(ctx, l.snapshot, l); err != nil {
		return err
	}
	if l.commitErr != nil {
		return l.commitErr
	}
	l.uses++
	l.snapshot.UseState = app.DispatchUseAuthorized
	l.snapshot.InvocationID = e.InvocationID
	if l.after != nil {
		l.after()
	}
	return nil
}
func (l *ledger) Recheck(context.Context, Expected) (Snapshot, error) {
	l.reads++
	return l.snapshot, nil
}

// checks counts executor prerequisite checks and can fail them on demand. The suite
// compares those calls with ledger consumption and transport activity.
type checks struct {
	calls int
	err   error
}

func (c *checks) Check(context.Context, Command, Snapshot, Clock) error { c.calls++; return c.err }

// transport records sends, simulated writes and the last authorized command. Hooks before
// and after a send let the test change conditions and inspect how the service handles an
// ambiguous result.
type transport struct {
	calls, writes int
	last          AuthorizedCommand
	before, after func()
	err           error
}

func (t *transport) Send(ctx context.Context, c AuthorizedCommand) (Response, error) {
	t.calls++
	t.last = c
	_, check, err := c.Claim()
	if err != nil {
		return Response{}, err
	}
	if t.before != nil {
		t.before()
	}
	if err = check(ctx); err != nil {
		return Response{}, err
	}
	t.writes++
	if t.after != nil {
		t.after()
	}
	return Response{201, "response-digest"}, t.err
}
func fixture() (*Service, *ledger, *checks, *transport, Expected) {
	now := time.Date(2026, 11, 7, 12, 0, 0, 0, time.UTC)
	c := Command{Key: app.AttemptKey{Store: app.StoreIdentity{UUID: "store", SchemaVersion: 1, CanonicalizationVersion: 1}, Scope: app.Scope{ControlDomainID: "domain", PlacementID: "placement", CoordinationID: "coordination"}, WorkerID: "worker", Epoch: 1, Identity: effect.Identity{OperationID: "operation", EffectID: "effect", PlanID: "plan"}}, AttemptID: "attempt", CommandRef: "command", GuardRef: "guard", ReservationRef: "reservation", Generation: app.GateGeneration{Version: 1, AdmissionEpoch: 1}, RosterVersion: 1, ClusterGeneration: 1, PlanDigest: "plan-digest", ActionDigest: "action-digest", PreconditionDigest: "precondition-digest", Kind: "create", OwnerRef: "owner", OwnerAnnotation: "example.invalid/owner", Session: Session{ID: "session", Digest: "session-digest", CredentialDigest: "credential", Capability: "mutate_owned", ClusterIdentity: "cluster", EndpointDigest: "endpoint", LeafSPKIDigest: "pin", Profile: "direct_mtls"}}
	c.Context.Expected.ControlDomainID = "domain"
	c.Context.Expected.ClusterIdentity = "cluster"
	c.Context.Expected.TransportProfile = "direct_mtls"
	c.Context.Expected.Namespace = "ns"
	c.Context.Expected.DeploymentName = "app"
	c.Context.Intent.Template = []byte("frozen body")
	i := &c.Context.Intent
	i.ID = "intent"
	i.Revision = 1
	i.Stream = "stream"
	i.Principal = "release-bot"
	i.AuthorizationID = "authorization"
	i.GuardPolicyDigest = "policy"
	i.Name = c.Context.Expected.DeploymentName
	i.Transport = c.Context.Expected.TransportProfile
	e := Expected{Marker: app.DispatchMarkerRef{Gate: app.GateKey{Store: c.Key.Store, Cluster: "physical-cluster"}, MarkerID: "marker"}, InvocationID: "invoke", Command: c}
	l := &ledger{now: now, snapshot: Snapshot{Marker: e.Marker, Command: c, GateStage: app.GateOpen, GuardDecision: "allow", CurrentGeneration: c.Generation, CurrentRosterVersion: 1, CurrentClusterGeneration: 1, CurrentWorker: "worker", CurrentEpoch: 1, ProfileRef: "profile", QualificationRef: "operator-qualification", UseState: app.DispatchUnused, LeaseUntil: now.Add(time.Minute), GuardNotAfter: now.Add(time.Minute), SessionNotAfter: now.Add(time.Minute)}}
	ch, tr := &checks{}, &transport{}
	s, _ := New(l, ch, tr)
	return s, l, ch, tr, e
}

func TestFreshConsumeAndCopiedCapability(t *testing.T) {
	s, l, c, tr, e := fixture()
	got, err := s.Execute(context.Background(), e)
	if err != nil || !got.UseCommitted || got.Response.StatusCode != 201 || l.uses != 1 || tr.writes != 1 || c.calls != 3 {
		t.Fatalf("one-call protocol broken: %+v %v checks=%d", got, err, c.calls)
	}
	var wg sync.WaitGroup
	successes := make(chan struct{}, 32)
	for range 32 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			if _, _, err := tr.last.Claim(); err == nil {
				successes <- struct{}{}
			}
		}()
	}
	wg.Wait()
	close(successes)
	if len(successes) != 0 {
		t.Fatal("copied capability acquired a second physical call")
	}
	e.InvocationID = "different-invocation"
	if got, err := s.Execute(context.Background(), e); err == nil || got.UseCommitted || tr.writes != 1 {
		t.Fatal("replay acquired I/O")
	}
	var zero AuthorizedCommand
	if _, _, err := zero.Claim(); !errors.Is(err, ErrConsumed) {
		t.Fatal("zero capability valid")
	}
}

func TestForeignCommandBeforeConsume(t *testing.T) {
	for name, change := range map[string]func(*Command){"command": func(c *Command) { c.CommandRef = "foreign" }, "body": func(c *Command) { c.Context.Intent.Template = []byte("foreign") }, "session": func(c *Command) { c.Session.ID = "foreign" }, "guard": func(c *Command) { c.GuardRef = "foreign" }, "effect": func(c *Command) { c.Key.Identity.EffectID = "foreign" }} {
		t.Run(name, func(t *testing.T) {
			s, l, _, tr, e := fixture()
			change(&l.snapshot.Command)
			got, err := s.Execute(context.Background(), e)
			if err == nil || got.UseCommitted || l.uses != 0 || tr.calls != 0 {
				t.Fatal("foreign command reached consumption/I/O")
			}
		})
	}
}

func TestStaleAuthorityBeforeConsume(t *testing.T) {
	for _, fault := range []string{"closed", "incident", "qualification", "generation", "roster", "incarnation", "worker", "epoch", "lease", "guard", "session", "crypto", "commit"} {
		t.Run(fault, func(t *testing.T) {
			s, l, c, tr, e := fixture()
			switch fault {
			case "closed":
				l.snapshot.GateStage = app.GateClosed
			case "incident":
				l.snapshot.IncidentRef = "incident"
			case "qualification":
				l.snapshot.QualificationRef = ""
			case "generation":
				l.snapshot.CurrentGeneration.AdmissionEpoch++
			case "roster":
				l.snapshot.CurrentRosterVersion++
			case "incarnation":
				l.snapshot.CurrentClusterGeneration++
			case "worker":
				l.snapshot.CurrentWorker = "other"
			case "epoch":
				l.snapshot.CurrentEpoch++
			case "lease":
				l.snapshot.LeaseUntil = l.now
			case "guard":
				l.snapshot.GuardNotAfter = l.now
			case "session":
				l.snapshot.SessionNotAfter = l.now
			case "crypto":
				c.err = errors.New("bad signature")
			case "commit":
				l.commitErr = errors.New("COMMIT result lost")
			}
			got, err := s.Execute(context.Background(), e)
			if err == nil || got.UseCommitted || tr.calls != 0 {
				t.Fatalf("stale authority or lost commit reached transport: %+v %v", got, err)
			}
		})
	}
}

func TestPostConsumeRefusalNeverResends(t *testing.T) {
	for _, phase := range []string{"after-commit", "after-tls", "lost-response"} {
		t.Run(phase, func(t *testing.T) {
			s, l, c, tr, e := fixture()
			switch phase {
			case "after-commit":
				l.after = func() { c.err = errors.New("revoked") }
			case "after-tls":
				tr.before = func() { c.err = errors.New("revoked") }
			case "lost-response":
				tr.err = errors.New("connection lost")
			}
			got, err := s.Execute(context.Background(), e)
			if err == nil || !got.UseCommitted || l.uses != 1 {
				t.Fatalf("consumed history lost: %+v %v", got, err)
			}
			want := 0
			if phase == "lost-response" {
				want = 1
			}
			if tr.writes != want {
				t.Fatal("post-consume refusal sent a request")
			}
			if _, err = s.Execute(context.Background(), e); err == nil || tr.writes != want {
				t.Fatal("post-consume replay sent again")
			}
		})
	}
}

func TestUnsupportedMutationAndRouteFailBeforeLedger(t *testing.T) {
	for _, fault := range []string{"update", "adopt", "route", "observe"} {
		t.Run(fault, func(t *testing.T) {
			s, l, _, tr, e := fixture()
			switch fault {
			case "update":
				e.Command.Kind = "ssa_update"
			case "adopt":
				e.Command.Context.Expected.ExpectedDeploymentUID = "uid"
			case "route":
				e.Command.Session.Profile = "tor_exit_tls"
			case "observe":
				e.Command.Session.Capability = "observe"
			}
			if _, err := s.Execute(context.Background(), e); err == nil || l.uses != 0 || tr.calls != 0 {
				t.Fatal("unsupported mutation/route reached I/O")
			}
		})
	}
}

func TestContradictoryRetainedIntentNeverAuthorizes(t *testing.T) {
	s, l, _, tr, e := fixture()
	e.Command.Context.Intent.Name = "foreign"
	l.snapshot.Command.Context = e.Command.Context
	result, err := s.Execute(context.Background(), e)
	if err == nil || result.UseCommitted || l.uses != 0 || tr.calls != 0 {
		t.Fatal("contradictory retained intent authorized")
	}
}

// burnFunc implements the dispatch fence's Burn operation with a supplied test callback.
// Cases can precisely control whether the single use is confirmed or refused.
type burnFunc func(context.Context, Expected) error

func (f burnFunc) Burn(ctx context.Context, e Expected) error { return f(ctx, e) }

func TestProtectedDispatchConfirmsIndependentBurn(t *testing.T) {
	for _, phase := range []string{"confirmed", "local commit lost", "late refusal", "independent commit lost", "refusal during burn"} {
		t.Run(phase, func(t *testing.T) {
			_, l, checks, tr, expected := fixture()
			switch phase {
			case "local commit lost":
				l.commitErr = errors.New("local COMMIT result lost")
			case "late refusal":
				tr.before = func() { checks.err = errors.New("authority changed after TLS") }
			}
			calls := 0
			fence := burnFunc(func(_ context.Context, got Expected) error {
				calls++
				if got.Marker != expected.Marker || got.InvocationID != expected.InvocationID ||
					!SameCommand(got.Command, expected.Command) || l.uses != 1 || tr.writes != 0 {
					t.Fatal("external burn ran outside the confirmed exact send boundary")
				}
				if phase == "independent commit lost" {
					return errors.New("independent COMMIT result lost")
				}
				if phase == "refusal during burn" {
					checks.err = errors.New("authority changed during external COMMIT")
				}
				return nil
			})
			service, err := NewFenced(l, checks, tr, fence)
			if err != nil {
				t.Fatal(err)
			}
			result, err := service.Execute(context.Background(), expected)
			if phase == "confirmed" {
				if err != nil || !result.UseCommitted || calls != 1 || tr.writes != 1 {
					t.Fatalf("confirmed protected dispatch failed: %+v %v", result, err)
				}
				return
			}
			if err == nil || tr.writes != 0 {
				t.Fatal("refused or uncertain use reached the wire")
			}
			switch phase {
			case "independent commit lost":
				if !errors.Is(err, ErrDispatchFence) || !result.UseCommitted || calls != 1 {
					t.Fatal("independent uncertainty lost its local consume record")
				}
			case "refusal during burn":
				if err != checks.err || !result.UseCommitted || calls != 1 {
					t.Fatal("the confirmed external burn hid a subsequent authority refusal")
				}
			default:
				if calls != 0 {
					t.Fatal("unconfirmed local authority reached the independent burn")
				}
			}
		})
	}
}

// recoveryGateFunc provides the hold-and-release operation selected by a test. It lets
// the executor exercise continuity checks with a controlled fence lifetime.
type recoveryGateFunc func(context.Context) (DispatchFence, func(), error)

func (f recoveryGateFunc) Hold(ctx context.Context) (DispatchFence, func(), error) {
	return f(ctx)
}

func TestRecoveryGateCoversEntireTransport(t *testing.T) {
	for _, phase := range []string{"confirmed", "lost response", "frozen"} {
		t.Run(phase, func(t *testing.T) {
			_, ledger, checks, transport, expected := fixture()
			held, releases, burns := false, 0, 0
			if phase == "lost response" {
				transport.err = errors.New("connection lost")
			}
			transport.after = func() {
				if !held || burns != 1 {
					t.Fatal("gate must still hold after the exact request is written")
				}
			}
			gate := recoveryGateFunc(func(_ context.Context) (DispatchFence, func(), error) {
				if ledger.uses != 1 || transport.calls != 0 {
					t.Fatal("gate must follow the local commit and precede transport")
				}
				if phase == "frozen" {
					return nil, nil, ErrDispatchRecovery
				}
				held = true
				return burnFunc(func(_ context.Context, got Expected) error {
						burns++
						if !held || got.InvocationID != expected.InvocationID {
							t.Fatal("burn escaped the recovery hold")
						}
						return nil
					}), func() {
						if transport.writes != 1 {
							t.Fatal("recovery hold released before transport")
						}
						releases++
						held = false
					}, nil
			})
			service, err := NewRecoverable(ledger, checks, transport, gate)
			if err != nil {
				t.Fatal(err)
			}
			got, err := service.Execute(context.Background(), expected)
			if !got.UseCommitted || held {
				t.Fatalf("lost consume or recovery hold leaked: %+v %v", got, err)
			}
			if phase == "frozen" {
				if !errors.Is(err, ErrDispatchRecovery) || transport.calls != 0 || burns != 0 || releases != 0 {
					t.Fatalf("frozen gate reached transport: %+v %v", got, err)
				}
			} else if err != transport.err || transport.writes != 1 || releases != 1 {
				t.Fatalf("transport did not finish under one hold: %+v %v", got, err)
			}
		})
	}
}
