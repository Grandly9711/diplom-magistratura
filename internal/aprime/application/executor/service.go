// Package executor enforces a fresh single-use dispatch immediately around one
// trusted transport call. It handles Create only; owned Update requires an
// independently verified Witness binding and is deliberately refused here.
package executor

import (
	"context"
	"errors"
	"fmt"
	"slices"
	"strings"
	"time"

	app "pipeline-tool/internal/aprime/application"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
	"pipeline-tool/internal/aprime/application/releaseauth"
	"pipeline-tool/internal/aprime/plan"
)

// TemplateBytesV1 is the narrow lab projection of the exact full Deployment
// JSON bytes. It does not implement the proposed SecureWorkload/JCS projection;
// unsupported versions fail in the concrete PEP checks.
const TemplateBytesV1 = "aprime/deployment-template-bytes/v1"

// TemplateBytesV2 names the separate closed running-Pod Create contract. Its
// validation does not qualify a platform or permit dispatch through a v1 policy.
const TemplateBytesV2 = "aprime/deployment-template-bytes/v2"

// TemplateBytesV2SchemaDigest pins the closed body contract independently of
// request metadata. Qualification and the native body codec share this identity.
const TemplateBytesV2SchemaDigest = "sha256:b0d8adac5f4948949efaab7e7b0113496b9556eda3e6c878daf8fe03100884e7"

var (
	// ErrConfiguration refuses absent mandatory PEP capabilities.
	ErrConfiguration = errors.New("executor: invalid configuration")
	// ErrContext refuses a foreign command/target/session or unsupported mutation.
	ErrContext = errors.New("executor: command context mismatch")
	// ErrAuthority refuses closed, stale, expired or unqualified metadata.
	ErrAuthority = errors.New("executor: current dispatch authority rejected")
	// ErrConsumed refuses zero/copy/replayed command capabilities.
	ErrConsumed = errors.New("executor: command already used or absent")
	// ErrDispatchFence grants no I/O when external use is denied or unconfirmed.
	ErrDispatchFence = errors.New("executor: independent dispatch use refused or unconfirmed")
	// ErrDispatchJournal refuses an unavailable, halted or unconfirmed journal anchor.
	ErrDispatchJournal = fmt.Errorf("%w: dispatch journal continuity refused or unconfirmed", ErrDispatchFence)
	// ErrDispatchRollback reports a confirmed independent stop for divergent history.
	ErrDispatchRollback = fmt.Errorf("%w: dispatch journal rollback or divergence detected", ErrDispatchFence)
	// ErrDispatchRecovery refuses a frozen or unconfirmed independent incarnation.
	ErrDispatchRecovery = fmt.Errorf("%w: anchor recovery continuity refused or unconfirmed", ErrDispatchFence)
)

// Session is the independently captured MutateOwned capability, bound to its
// explicit endpoint, credentials and physical-cluster registration. Names and
// digests alone do not enroll a cluster or establish a session.
type Session struct {
	ID, Digest, CredentialDigest, Capability, ClusterIdentity string
	EndpointDigest, LeafSPKIDigest, Profile                   string
}

// Command names all immutable work/reference bindings retained by the caller.
// Context is independent authenticated intake, not reconstructed from a DB
// snapshot. GuardRef/ReservationRef are references requiring live validation.
type Command struct {
	Key                                             app.AttemptKey
	AttemptID, CommandRef, GuardRef, ReservationRef string
	Generation                                      app.GateGeneration
	RosterVersion, ClusterGeneration                int64
	PlanDigest, ActionDigest, PreconditionDigest    string
	Kind, OwnerRef, OwnerAnnotation                 string
	Session                                         Session
	Context                                         intake.Context
}

// Expected binds a marker to one caller-retained exact command. InvocationID
// distinguishes one call, not a key for replaying a grant after a lost reply.
type Expected struct {
	Marker app.DispatchMarkerRef
	// InvocationID distinguishes this execution of the retained command. Reusing its
	// identifier cannot recreate a consumed dispatch right.
	InvocationID string
	Command      Command
}

// Snapshot is detached primary metadata and frozen evidence, never permission.
// Store must validate actual principal/scope, immutable history and reservations;
// Checks separately verifies release/artifact/policy/session authority.
type Snapshot struct {
	GuardDecision                                  string
	Marker                                         app.DispatchMarkerRef
	Command                                        Command
	GateStage                                      app.GateStage
	CurrentGeneration                              app.GateGeneration
	CurrentRosterVersion, CurrentClusterGeneration int64
	CurrentWorker                                  string
	CurrentEpoch                                   int64
	ProfileRef, QualificationRef, IncidentRef      string
	UseState                                       app.DispatchUseState
	// InvocationID attributes the recorded use to a particular invocation. A later
	// read can check which invocation consumed the marker when the original caller
	// is uncertain.
	InvocationID string
	// LeaseUntil, GuardNotAfter and SessionNotAfter are distinct bounds on the
	// worker lease, the guard decision and the enrolled session. The executor checks
	// all applicable windows before relying on the snapshot.
	LeaseUntil, GuardNotAfter, SessionNotAfter time.Time
	Release                                    releaseauth.Material
}

// Clock supplies a cancellable time sample to the executor's authorization checks. A
// failed sample prevents the service from relying on a lease or validity window whose
// status it cannot determine.
type Clock interface {
	Now(context.Context) (time.Time, error)
}

// Ledger consumes under a fresh primary transaction after calling check on its
// locked snapshot. Nil means ONLY a newly confirmed Unused->UseAuthorized commit
// in this invocation. Replay/lost COMMIT never return nil. Recheck is read-only:
// it returns current metadata for the same consumed invocation, never another grant.
// No method retries SQL, acquires a new claim or clears a hold.
type Ledger interface {
	Consume(context.Context, Expected, func(context.Context, Snapshot, Clock) error) error
	Recheck(context.Context, Expected) (Snapshot, error)
	Clock
}

// Checks owns independent current keys/policies and strict body/session checks.
// Check re-verifies saved exact release bytes and current artifact authorization,
// qualified profile and MutateOwned session for this command. It must not trust
// DB valid/allow labels, fetch over the network, or accept an owned Update here.
// Missing/unavailable authority fails; implementations return no replacement body.
type Checks interface {
	Check(context.Context, Command, Snapshot, Clock) error
}

// Wire is the detached exact Create request for the trusted transport. Its body
// has passed the bounded deployment codec. It cannot select another URL/method,
// transport profile, credential, target or UID on failure.
type Wire struct {
	Namespace, Name, Container, ArtifactDigest, OwnerRef, OwnerAnnotation string
	// TemplateProfile is copied from the frozen retained context when the PEP
	// mints this wire; transport rejects unsupported versions before TLS.
	TemplateProfile string
	Body            []byte
	Session         Session
}

// AuthorizedCommand is opaque and created only after a fresh consume COMMIT.
// Copies share one claim channel; zero, repeated and concurrent claims refuse.
// It is never returned by Execute. The trusted transport claims it once and
// calls Recheck after TLS handshake immediately before writing HTTP bytes.
type AuthorizedCommand struct {
	wire    Wire
	once    chan struct{}
	recheck func(context.Context) error
}

// Claim transfers the single physical-call right and owned request buffers.
// It does not authorize a second send if a connection/response is lost.
func (c AuthorizedCommand) Claim() (Wire, func(context.Context) error, error) {
	if c.once == nil || c.recheck == nil {
		return Wire{}, nil, ErrConsumed
	}
	select {
	case <-c.once:
		w := c.wire
		w.Body = slices.Clone(w.Body)
		return w, c.recheck, nil
	default:
		return Wire{}, nil, ErrConsumed
	}
}

// Response records transport metadata only. HTTP 201 does not establish a
// ResourceBinding, causality or a successful EffectAttempt.
type Response struct {
	StatusCode int
	BodyDigest string
}

// Transport is trusted one-call code: Claim once, authenticate exact TLS/session,
// Recheck before HTTP write, no redirect/retry/fallback, return no verdict.
type Transport interface {
	Send(context.Context, AuthorizedCommand) (Response, error)
}

// DispatchFence burns one independently enrolled work item before physical I/O.
// Only a new durable COMMIT grants this invocation. Errors never grant replay.
type DispatchFence interface {
	Burn(context.Context, Expected) error
}

// DispatchRecoveryGate holds the independent incarnation gate across the exact
// one-shot transport call. A successful hold supplies the only usable burn port
// and a release function. A refusal grants no transport access.
type DispatchRecoveryGate interface {
	Hold(context.Context) (DispatchFence, func(), error)
}

// Result preserves consumption even when no response arrives. UseCommitted=true
// with any error requires normal unknown-outcome classification; it never proves
// NO_EFFECT or permits resending. False means commit was not confirmed, not that
// the marker is unused: a lost COMMIT reply can leave a consumed row and false.
type Result struct {
	UseCommitted bool
	Response     Response
}

// Service is the use-site PEP, not a Controller/PDP. Its mandatory ports own
// authenticated store/authority/I/O. It has no exported capability constructor.
type Service struct {
	ledger    Ledger
	checks    Checks
	transport Transport
	fence     DispatchFence
	recovery  DispatchRecoveryGate
	profile   plan.TransportProfile
}

// New wires mandatory capabilities without I/O. Typed nil ports are composition errors.
func New(ledger Ledger, checks Checks, transport Transport) (*Service, error) {
	if ledger == nil || checks == nil || transport == nil {
		return nil, ErrConfiguration
	}
	return &Service{ledger: ledger, checks: checks, transport: transport, profile: plan.DirectMTLS}, nil
}

// NewFenced composes a restore-enabled last-hop process. Its mandatory fence
// lives outside OperationStore. The transport must call the opaque final
// recheck after TLS and before writing the request.
func NewFenced(ledger Ledger, checks Checks, transport Transport, fence DispatchFence) (*Service, error) {
	if fence == nil {
		return nil, ErrConfiguration
	}
	service, err := New(ledger, checks, transport)
	if err != nil {
		return nil, err
	}
	service.fence = fence
	return service, nil
}

// NewRecoverable composes a proxy that must hold an external recovery gate
// until its one allowed transport call returns.
func NewRecoverable(ledger Ledger, checks Checks, transport Transport, recovery DispatchRecoveryGate) (*Service, error) {
	if recovery == nil {
		return nil, ErrConfiguration
	}
	service, err := New(ledger, checks, transport)
	if err != nil {
		return nil, err
	}
	service.recovery = recovery
	return service, nil
}

// NewTorExitTLS explicitly composes a v2 Tor exit PEP with an independent
// recovery gate. The caller supplies a ledger and current checks enrolled for
// this route. Direct entry points cannot select it from work input.
func NewTorExitTLS(ledger Ledger, checks Checks, transport Transport, recovery DispatchRecoveryGate) (*Service, error) {
	return newV2Overlay(ledger, checks, transport, recovery, plan.TorExitTLS)
}

// NewI2PDestinationTLS composes a qualified I2P Create PEP. The separate
// recovery gate is mandatory and must remain held through the transport call.
func NewI2PDestinationTLS(ledger Ledger, checks Checks, transport Transport, recovery DispatchRecoveryGate) (*Service, error) {
	return newV2Overlay(ledger, checks, transport, recovery, plan.I2PDestinationTLS)
}

func newV2Overlay(ledger Ledger, checks Checks, transport Transport, recovery DispatchRecoveryGate, profile plan.TransportProfile) (*Service, error) {
	service, err := NewRecoverable(ledger, checks, transport, recovery)
	if err != nil {
		return nil, err
	}
	service.profile = profile
	return service, nil
}

// Execute checks, consumes and performs at most one physical Create. Every
// invocation checks again; neither marker replay nor cached Allow grants I/O.
// An uncertain commit stops before transport. Post-consume refusal preserves the
// consumed marker/hold even when HTTP was never written.
func (s *Service) Execute(ctx context.Context, expected Expected) (Result, error) {
	if s == nil || s.ledger == nil || s.checks == nil || s.transport == nil {
		return Result{}, ErrConfiguration
	}
	if err := ctx.Err(); err != nil {
		return Result{}, err
	}
	expected = copyExpected(expected)
	if !validExpected(expected, s.profile) {
		return Result{}, ErrContext
	}
	err := s.ledger.Consume(ctx, expected, func(ctx context.Context, snapshot Snapshot, clock Clock) error {
		if err := validate(ctx, expected, snapshot, clock, false); err != nil {
			return err
		}
		return s.checks.Check(ctx, expected.Command, snapshot, clock)
	})
	if err != nil {
		return Result{}, err
	}
	recheck := func(ctx context.Context) error {
		if err := ctx.Err(); err != nil {
			return err
		}
		snapshot, err := s.ledger.Recheck(ctx, expected)
		if err != nil {
			return err
		}
		if err = validate(ctx, expected, snapshot, s.ledger, true); err != nil {
			return err
		}
		return s.checks.Check(ctx, expected.Command, snapshot, s.ledger)
	}
	if err = recheck(ctx); err != nil {
		return Result{UseCommitted: true}, err
	}
	fence := s.fence
	if s.recovery != nil {
		held, release, err := s.recovery.Hold(ctx)
		if err != nil || held == nil || release == nil {
			return Result{UseCommitted: true}, ErrDispatchRecovery
		}
		defer release()
		fence = held
	}
	beforeWrite := recheck
	if fence != nil {
		beforeWrite = func(ctx context.Context) error {
			if err := recheck(ctx); err != nil {
				return err
			}
			if err := fence.Burn(ctx, expected); err != nil {
				switch {
				case errors.Is(err, ErrDispatchRecovery):
					return ErrDispatchRecovery
				case errors.Is(err, ErrDispatchRollback):
					return ErrDispatchRollback
				case errors.Is(err, ErrDispatchJournal):
					return ErrDispatchJournal
				default:
					return ErrDispatchFence
				}
			}
			if ctx.Err() != nil {
				return ErrDispatchFence
			}
			return recheck(ctx)
		}
	}
	c := expected.Command
	command := AuthorizedCommand{wire: Wire{Namespace: c.Context.Expected.Namespace, Name: c.Context.Expected.DeploymentName, Container: c.Context.Expected.Container, ArtifactDigest: c.Context.Expected.ArtifactDigest, OwnerRef: c.OwnerRef, OwnerAnnotation: c.OwnerAnnotation, TemplateProfile: c.Context.Expected.CanonicalizationVersion, Body: slices.Clone(c.Context.Intent.Template), Session: c.Session}, once: make(chan struct{}, 1), recheck: beforeWrite}
	command.once <- struct{}{}
	response, err := s.transport.Send(ctx, command)
	return Result{UseCommitted: true, Response: response}, err
}

func validExpected(e Expected, profile plan.TransportProfile) bool {
	c := e.Command
	return intake.ConsistentContext(c.Context) && reference(e.Marker.MarkerID) && reference(e.InvocationID) && e.Marker.Gate.Store == c.Key.Store && e.Marker.Gate.Cluster != "" &&
		reference(c.Key.Store.UUID) && c.Key.Store.SchemaVersion > 0 && c.Key.Store.CanonicalizationVersion > 0 && reference(c.Key.WorkerID) && reference(c.Key.Scope.ControlDomainID) && reference(c.Key.Scope.PlacementID) && reference(c.Key.Scope.CoordinationID) && reference(c.Key.Identity.OperationID) && reference(c.Key.Identity.EffectID) && reference(c.Key.Identity.PlanID) &&
		c.Generation.Version > 0 && c.Generation.AdmissionEpoch > 0 && c.RosterVersion > 0 && c.ClusterGeneration > 0 && c.Key.Epoch > 0 &&
		reference(c.AttemptID) && reference(c.CommandRef) && reference(c.GuardRef) && reference(c.ReservationRef) && reference(c.PlanDigest) && reference(c.ActionDigest) && reference(c.PreconditionDigest) &&
		c.Kind == "create" && c.Context.Expected.ExpectedDeploymentUID == "" && c.Context.Expected.TransportProfile == string(profile) && c.Session.Profile == string(profile) &&
		(profile == plan.DirectMTLS || (profile == plan.TorExitTLS || profile == plan.I2PDestinationTLS) && c.Context.Expected.CanonicalizationVersion == TemplateBytesV2) && c.Session.Capability == "mutate_owned" &&
		c.Context.Expected.ControlDomainID == c.Key.Scope.ControlDomainID && c.Context.Expected.ClusterIdentity == c.Session.ClusterIdentity &&
		reference(c.Session.ID) && reference(c.Session.Digest) && reference(c.Session.CredentialDigest) && reference(c.Session.EndpointDigest) && reference(c.Session.LeafSPKIDigest) && reference(c.OwnerRef) && reference(c.OwnerAnnotation) && len(c.Context.Intent.Template) > 0
}

func validate(ctx context.Context, e Expected, s Snapshot, clock Clock, consumed bool) error {
	if clock == nil || s.Marker != e.Marker || !sameCommand(s.Command, e.Command) {
		return ErrContext
	}
	if s.GateStage != app.GateOpen || s.IncidentRef != "" || !reference(s.ProfileRef) || !reference(s.QualificationRef) || s.GuardDecision != "allow" {
		return ErrAuthority
	}
	if s.CurrentGeneration != e.Command.Generation || s.CurrentRosterVersion != e.Command.RosterVersion || s.CurrentClusterGeneration != e.Command.ClusterGeneration || s.CurrentWorker != e.Command.Key.WorkerID || s.CurrentEpoch != e.Command.Key.Epoch {
		return ErrAuthority
	}
	if (!consumed && s.UseState != app.DispatchUnused) || (consumed && (s.UseState != app.DispatchUseAuthorized || s.InvocationID != e.InvocationID)) {
		return ErrConsumed
	}
	now, err := clock.Now(ctx)
	if err != nil {
		return err
	}
	if now.IsZero() || !now.Before(s.LeaseUntil) || !now.Before(s.GuardNotAfter) || !now.Before(s.SessionNotAfter) {
		return ErrAuthority
	}
	return nil
}

func sameCommand(a, b Command) bool {
	return a.Key == b.Key && a.AttemptID == b.AttemptID && a.CommandRef == b.CommandRef && a.GuardRef == b.GuardRef && a.ReservationRef == b.ReservationRef && a.Generation == b.Generation && a.RosterVersion == b.RosterVersion && a.ClusterGeneration == b.ClusterGeneration && a.PlanDigest == b.PlanDigest && a.ActionDigest == b.ActionDigest && a.PreconditionDigest == b.PreconditionDigest && a.Kind == b.Kind && a.OwnerRef == b.OwnerRef && a.OwnerAnnotation == b.OwnerAnnotation && a.Session == b.Session && intake.SameContext(a.Context, b.Context)
}

// SameCommand compares all retained command/context bindings, including owned
// template bytes. External policy adapters use this relationship check; equality
// verifies no authority and cannot construct a send capability.
func SameCommand(a, b Command) bool { return sameCommand(a, b) }
func copyExpected(e Expected) Expected {
	e.Command.Context = intake.CopyContext(e.Command.Context)
	return e
}
func reference(s string) bool {
	return s != "" && strings.TrimSpace(s) == s && !strings.ContainsAny(s, "\x00\r\n\t")
}
