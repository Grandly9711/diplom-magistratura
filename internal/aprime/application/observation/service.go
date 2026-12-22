// Package observation collects an independent, challenge-bound snapshot. It
// records facts and signature checks; desired-state matching/finalization require
// the separately approved FW-03/FW-04 policy and are absent from this profile.
package observation

import (
	"context"
	"errors"
	"regexp"
	"slices"
	"strings"
	"time"
)

// Version identifies the v1 witness observation vocabulary used by this service. A
// challenge and message must agree with the profile expected by the verifier.
const Version = "aprime-observation/v1"

// PayloadType is the DSSE media type included with the exact observation payload in
// the signed pre-authentication encoding.
const PayloadType = "application/vnd.aprime.observation.v1+json"

// MaxPayloadBytes bounds the v1 witness message before signing or decoding. An
// independently retained API response body has its own capture limit.
const MaxPayloadBytes = 65536

// MaxEnvelopeBytes limits the entire serialized v1 DSSE envelope, including the
// encoded payload and signature.
const MaxEnvelopeBytes = 131072

var (
	// ErrContext indicates a missing or inconsistent observation context. The caller
	// cannot proceed with the requested witness or verification operation using those
	// inputs.
	ErrContext = errors.New("observation: context rejected")
	// ErrInvalid identifies a rejected signed observation or a binding that failed
	// validation. It supplies no authenticated observation for the caller to consume.
	ErrInvalid = errors.New("observation: invalid signed observation")
	// ErrUnavailable indicates that verification could not be completed. A missing
	// verification result supplies no conclusion about the workload.
	ErrUnavailable = errors.New("observation: verification unavailable")
	uuid           = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
	digest         = regexp.MustCompile(`^sha256:[0-9a-f]{64}$`)
	name           = regexp.MustCompile(`^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$`)
)

// Scope is externally trusted configuration; a challenge never supplies an API
// URL, TLS trust anchor or new target authority. One process observes one target.
type Scope struct {
	StoreID, ClusterID, Namespace, Deployment, Container string
	EndpointDigest, LeafSPKIDigest                       string
}

// Challenge is the static identity returned by the authenticated store gateway.
// DatabaseNow and request state belong to Context, outside the signed identity.
type Challenge struct {
	Version     string `json:"version"`
	StoreID     string `json:"storeId"`
	RequestID   string `json:"requestId"`
	OperationID string `json:"operationId"`
	EffectID    string `json:"effectId"`
	AttemptID   string `json:"attemptId"`
	ResourceID  string `json:"resourceId"`
	ClusterID   string `json:"clusterId"`
	APIGroup    string `json:"apiGroup"`
	APIResource string `json:"apiResource"`
	Container   string `json:"container"`
	Namespace   string `json:"namespace"`
	Name        string `json:"name"`
	// Nonce binds the response to this issued challenge. A verifier compares the
	// signed challenge with the registered one before treating the observation as an
	// answer.
	Nonce          string `json:"nonce"`
	TargetDigest   string `json:"declaredTargetDigest"`
	EndpointDigest string `json:"endpointDigest"`
	// LeafSPKIDigest identifies the enrolled Kubernetes API server's leaf public
	// key. The witness signing key and its authority are configured separately.
	LeafSPKIDigest string    `json:"leafSPKIDigest"`
	ExpectedUID    string    `json:"expectedUid"`
	ExecutorEpoch  int64     `json:"executorEpoch"`
	TrustEpoch     int64     `json:"trustEpoch"`
	IssuedAt       time.Time `json:"issuedAt"`
	ExpiresAt      time.Time `json:"expiresAt"`
}

// Context carries current authoritative DB time/trust alongside a challenge.
// A valid database signature label never substitutes for a cryptographic port.
type Context struct {
	Challenge                                 Challenge
	DatabaseNow                               time.Time
	RequestState                              string
	BundleDigest, KeyID, KeyDigest, KeyStatus string
	CurrentTrustEpoch                         int64
	MaxAgeMilliseconds                        int64
}

// Snapshot is the factual result of one exact authenticated GET. A present
// object is not classified as matching a plan. Absence requires an exact 404.
type Snapshot struct {
	Presence        string    `json:"presence"`
	UID             string    `json:"uid"`
	ResourceVersion string    `json:"resourceVersion"`
	Generation      int64     `json:"generation"`
	CreatedAt       time.Time `json:"createdAt"`
	Managers        []string  `json:"managers"`
	ResponseDigest  string    `json:"responseDigest"`
	// ObservedAt is supplied by the witness. The verifier also has the database
	// receipt time for checks that depend on when the evidence was admitted.
	ObservedAt time.Time `json:"observedAt"`
	// ResponseBody is retained separately; the unchanged signed ResponseDigest
	// binds these exact bytes. The ordinary v1 store may omit body retention.
	ResponseBody []byte `json:"-"`
}

// Message is the complete v1 signed statement. KeyID is authenticated here;
// the envelope's unauthenticated keyid hint never selects a trusted key.
type Message struct {
	Challenge Challenge `json:"challenge"`
	KeyID     string    `json:"keyId"`
	Snapshot  Snapshot  `json:"snapshot"`
}

// Signed owns the frozen bytes submitted and later verified. Payload and
// Envelope must correspond; the cryptographic backend enforces that binding.
type Signed struct {
	Message                        Message
	Payload, Envelope              []byte
	PayloadDigest, SignatureDigest string
	ResponseBody                   []byte
}

// Receipt is an authenticated store acknowledgement, not a deployment verdict.
// ReceivedAt is DB time; the Witness's ObservedAt is informational only.
type Receipt struct {
	VerificationID string
	ReceivedAt     time.Time
}

// Stored is the saved byte pair and database-owned admission metadata. The
// verifier checks both against the same decoded, authenticated message.
type Stored struct {
	Context                                               Context
	Signed                                                Signed
	Receipt                                               Receipt
	Verdict, Presence, UID, ResourceVersion, ActualDigest string
}

// Trust is verified outside the application (signed bundle or pinned operator
// configuration). The caller supplies current purpose/epoch/validity and key.
// This profile supports one pinned Witness key; online distribution is separate.
type Trust struct {
	KeyID, Purpose, BundleDigest, KeyDigest string
	PublicKey                               []byte
	Epoch                                   int64
	NotBefore, NotAfter                     time.Time
}

// Reader uses the witness's scoped Kubernetes credentials to obtain the snapshot
// requested by a challenge. A read failure returns an error so the collector cannot sign
// a fabricated absence or turn connectivity loss into a deployment result.
type Reader interface {
	Read(context.Context, Challenge) (Snapshot, error)
}

// Signer signs the factual message assembled by the collector and returns its exact
// payload and envelope. Interpretation of the evidence and selection of a deployment
// verdict belong to later verification steps.
type Signer interface {
	Sign(context.Context, Message) (Signed, error)
}

// Verifier authenticates the saved observation against independently supplied witness
// trust. It returns the decoded message only when its original bytes satisfy the
// signature profile, allowing callers to check the challenge and target separately.
type Verifier interface {
	Verify(context.Context, Signed, Trust) (Message, error)
}

// CollectorStore loads a challenge and atomically admits the frozen reply.
// Its role is Witness only; no check/finalize capability is required.
type CollectorStore interface {
	Load(context.Context, string, string) (Context, error)
	Submit(context.Context, Signed) (Receipt, error)
}

// CheckStore is a separate Controller capability. The record method accepts
// only valid/invalid/unverifiable signature results, never a terminal verdict.
type CheckStore interface {
	Read(context.Context, string) (Stored, error)
	Record(context.Context, Stored, Trust, string, string) error
}

// Collector wires the one-shot Witness path. It performs no retry; a failed
// read/sign/submit returns no success acknowledgement and no deployment outcome.
type Collector struct {
	store  CollectorStore
	reader Reader
	signer Signer
	scope  Scope
	trust  Trust
}

// NewCollector validates the fixed target and externally verified Witness trust
// before accepting ports; construction does not open a network connection.
func NewCollector(store CollectorStore, reader Reader, signer Signer, scope Scope, trust Trust) (*Collector, error) {
	if store == nil || reader == nil || signer == nil || !scope.valid() || !trust.valid() {
		return nil, ErrContext
	}
	trust.PublicKey = slices.Clone(trust.PublicKey)
	return &Collector{store, reader, signer, scope, trust}, nil
}

// Collect handles one DB-issued challenge. DB admission independently checks
// nonce uniqueness, expiry and LOGIN before committing the exact signed reply.
func (c *Collector) Collect(ctx context.Context, requestID string) (Receipt, error) {
	if c == nil || !uuid.MatchString(requestID) {
		return Receipt{}, ErrContext
	}
	info, err := c.store.Load(ctx, requestID, c.trust.KeyID)
	if err != nil {
		return Receipt{}, err
	}
	if info.Challenge.RequestID != requestID || !info.valid(c.scope, c.trust) || info.RequestState != "issued" || !info.DatabaseNow.Before(info.Challenge.ExpiresAt) {
		return Receipt{}, ErrContext
	}
	snapshot, err := c.reader.Read(ctx, info.Challenge)
	if err != nil {
		return Receipt{}, err
	}
	if !snapshot.valid() {
		return Receipt{}, ErrContext
	}
	message := Message{info.Challenge, c.trust.KeyID, snapshot}
	sealed, err := c.signer.Sign(ctx, message)
	if err != nil {
		return Receipt{}, err
	}
	if sealed.Message.Challenge != message.Challenge || sealed.Message.KeyID != message.KeyID || !sameSnapshot(sealed.Message.Snapshot, message.Snapshot) || !slices.Equal(sealed.ResponseBody, snapshot.ResponseBody) || len(sealed.Payload) == 0 || len(sealed.Payload) > MaxPayloadBytes || len(sealed.Envelope) == 0 || len(sealed.Envelope) > MaxEnvelopeBytes {
		return Receipt{}, ErrInvalid
	}
	if err := ctx.Err(); err != nil {
		return Receipt{}, err
	}
	receipt, err := c.store.Submit(ctx, cloneSigned(sealed))
	if err != nil {
		return Receipt{}, err
	}
	if !uuid.MatchString(receipt.VerificationID) || receipt.ReceivedAt.Before(info.Challenge.IssuedAt) || !receipt.ReceivedAt.Before(info.Challenge.ExpiresAt) {
		return Receipt{}, ErrContext
	}
	return receipt, nil
}

// Checker verifies exactly one explicitly requested evidence record. It records
// a check but never chooses a proof or finalizes an Attempt (FW-04 remains open).
type Checker struct {
	store    CheckStore
	verifier Verifier
	scope    Scope
	trust    Trust
}

// NewChecker binds one Controller capability to external scope/trust. It owns
// no Witness key and cannot choose a terminal proof.
func NewChecker(store CheckStore, verifier Verifier, scope Scope, trust Trust) (*Checker, error) {
	if store == nil || verifier == nil || !scope.valid() || !trust.valid() {
		return nil, ErrContext
	}
	trust.PublicKey = slices.Clone(trust.PublicKey)
	return &Checker{store, verifier, scope, trust}, nil
}

// Check authenticates stored bytes and context before recording a signature
// result. Invalid signatures remain invalid even when the receipt is stale.
func (c *Checker) Check(ctx context.Context, verificationID string) (string, error) {
	if c == nil || !uuid.MatchString(verificationID) {
		return "", ErrContext
	}
	stored, err := c.store.Read(ctx, verificationID)
	if err != nil {
		return "", err
	}
	if stored.Receipt.VerificationID != verificationID || !stored.Context.valid(c.scope, c.trust) {
		return "", ErrUnavailable
	}
	status, reason := "valid", ""
	message, err := c.verifier.Verify(ctx, cloneSigned(stored.Signed), c.trust)
	if err != nil {
		status, reason = "invalid", "signature or encoding rejected"
	}
	if ctx.Err() != nil {
		return "", ctx.Err()
	}
	if err == nil && (message.Challenge != stored.Context.Challenge || message.KeyID != c.trust.KeyID || !message.Snapshot.valid() || !stored.matches(message)) {
		status, reason = "invalid", "signed context differs from admitted record"
	}
	if status == "valid" && (stored.Receipt.ReceivedAt.Before(stored.Context.Challenge.IssuedAt) || !stored.Receipt.ReceivedAt.Before(stored.Context.Challenge.ExpiresAt) || stored.Context.DatabaseNow.Before(stored.Receipt.ReceivedAt) || stored.Context.DatabaseNow.Sub(stored.Receipt.ReceivedAt) > time.Duration(stored.Context.MaxAgeMilliseconds)*time.Millisecond) {
		status, reason = "unverifiable", "receipt outside DB freshness window"
	}
	if err := c.store.Record(ctx, stored, c.trust, status, reason); err != nil {
		return "", err
	}
	if status != "valid" {
		return status, ErrInvalid
	}
	return status, nil
}
func (s Stored) matches(m Message) bool {
	verdict := "unavailable"
	if m.Snapshot.Presence == "absent" {
		verdict = "currently_absent"
	}
	return s.Verdict == verdict && s.Presence == m.Snapshot.Presence && s.UID == m.Snapshot.UID && s.ResourceVersion == m.Snapshot.ResourceVersion && s.ActualDigest == m.Snapshot.ResponseDigest
}
func cloneSigned(s Signed) Signed {
	s.Payload = slices.Clone(s.Payload)
	s.Envelope = slices.Clone(s.Envelope)
	s.Message.Snapshot.Managers = slices.Clone(s.Message.Snapshot.Managers)
	s.ResponseBody = slices.Clone(s.ResponseBody)
	s.Message.Snapshot.ResponseBody = slices.Clone(s.Message.Snapshot.ResponseBody)
	return s
}

// Authenticate re-verifies exact saved bytes, current externally pinned trust,
// complete challenge/summary and DB freshness without recording a check. Pure
// inspectors use it at use time; a stored valid label is never consulted.
func Authenticate(ctx context.Context, stored Stored, scope Scope, trust Trust, verifier Verifier) (Message, error) {
	if verifier == nil || ctx.Err() != nil || !uuid.MatchString(stored.Receipt.VerificationID) || !scope.valid() || !trust.valid() || !stored.Context.valid(scope, trust) || stored.Context.RequestState != "answered" {
		return Message{}, ErrUnavailable
	}
	m, err := verifier.Verify(ctx, cloneSigned(stored.Signed), trust)
	if err != nil || ctx.Err() != nil || m.Challenge != stored.Context.Challenge || m.KeyID != trust.KeyID || !m.Snapshot.valid() || !stored.matches(m) {
		return Message{}, ErrInvalid
	}
	if !stored.Context.DatabaseNow.Before(m.Challenge.ExpiresAt) || stored.Receipt.ReceivedAt.Before(m.Challenge.IssuedAt) || !stored.Receipt.ReceivedAt.Before(m.Challenge.ExpiresAt) || stored.Context.DatabaseNow.Before(stored.Receipt.ReceivedAt) || stored.Context.DatabaseNow.Sub(stored.Receipt.ReceivedAt) > time.Duration(stored.Context.MaxAgeMilliseconds)*time.Millisecond {
		return Message{}, ErrUnavailable
	}
	return m, nil
}
func (s Scope) valid() bool {
	return uuid.MatchString(s.StoreID) && uuid.MatchString(s.ClusterID) && name.MatchString(s.Namespace) && !strings.Contains(s.Namespace, ".") && len(s.Namespace) <= 63 && name.MatchString(s.Deployment) && len(s.Deployment) <= 253 && name.MatchString(s.Container) && !strings.Contains(s.Container, ".") && len(s.Container) <= 63 && digest.MatchString(s.EndpointDigest) && digest.MatchString(s.LeafSPKIDigest)
}
func (t Trust) valid() bool {
	return uuid.MatchString(t.KeyID) && t.Purpose == "observation_witness" && len(t.PublicKey) == 32 && digest.MatchString(t.BundleDigest) && digest.MatchString(t.KeyDigest) && t.Epoch > 0 && !t.NotBefore.IsZero() && t.NotAfter.After(t.NotBefore)
}
func (c Context) valid(scope Scope, trust Trust) bool {
	q := c.Challenge
	for _, v := range []string{q.StoreID, q.RequestID, q.OperationID, q.EffectID, q.AttemptID, q.ResourceID, q.ClusterID} {
		if !uuid.MatchString(v) {
			return false
		}
	}
	return q.Version == Version && q.APIGroup == "apps" && q.APIResource == "deployments" && q.Container == scope.Container && q.StoreID == scope.StoreID && q.ClusterID == scope.ClusterID && q.Namespace == scope.Namespace && q.Name == scope.Deployment && q.EndpointDigest == scope.EndpointDigest && q.LeafSPKIDigest == scope.LeafSPKIDigest && len(q.Nonce) >= 32 && len(q.Nonce) <= 256 && strings.TrimSpace(q.Nonce) == q.Nonce && q.TargetDigest != "" && len(q.TargetDigest) <= 1024 && q.ExecutorEpoch > 0 && q.TrustEpoch == trust.Epoch && !q.IssuedAt.IsZero() && q.ExpiresAt.After(q.IssuedAt) && !c.DatabaseNow.Before(q.IssuedAt) && c.BundleDigest == trust.BundleDigest && c.KeyID == trust.KeyID && c.KeyDigest == trust.KeyDigest && c.KeyStatus == "active" && c.CurrentTrustEpoch == trust.Epoch && c.MaxAgeMilliseconds > 0 && c.MaxAgeMilliseconds <= 600000 && !c.DatabaseNow.Before(trust.NotBefore) && c.DatabaseNow.Before(trust.NotAfter)
}
func (s Snapshot) valid() bool {
	if !digest.MatchString(s.ResponseDigest) || s.ObservedAt.IsZero() || len(s.Managers) > 64 {
		return false
	}
	if s.Presence == "absent" {
		return s.UID == "" && s.ResourceVersion == "" && s.Generation == 0 && s.CreatedAt.IsZero() && len(s.Managers) == 0
	}
	return s.Presence == "present" && s.UID != "" && len(s.UID) <= 1024 && s.ResourceVersion != "" && len(s.ResourceVersion) <= 1024 && s.Generation > 0 && !s.CreatedAt.IsZero()
}

func sameSnapshot(a, b Snapshot) bool {
	return a.Presence == b.Presence && a.UID == b.UID && a.ResourceVersion == b.ResourceVersion && a.Generation == b.Generation && a.CreatedAt.Equal(b.CreatedAt) && slices.Equal(a.Managers, b.Managers) && a.ResponseDigest == b.ResponseDigest && a.ObservedAt.Equal(b.ObservedAt)
}
