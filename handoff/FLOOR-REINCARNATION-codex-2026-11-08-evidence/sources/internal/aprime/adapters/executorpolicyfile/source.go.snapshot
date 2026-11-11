// Package executorpolicyfile authenticates short-lived, command-bound external
// policy capsules. It reloads every use, persists an independent rollback floor,
// and never reads authority keys from PostgreSQL or fetches over the network.
package executorpolicyfile

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/executorpolicy"
	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/application/executor"
	sig "pipeline-tool/internal/aprime/application/signature"
)

// PayloadType separates policy-root signatures from release/artifact/Witness DSSE.
const PayloadType = "application/vnd.aprime.executor-policy.v1+json"

// ErrSource returns no policy on unavailable, stale, foreign or ambiguous inputs.
var ErrSource = errors.New("executor policy capsule rejected or unavailable")

// Anchor is trusted bootstrap outside request/DB data. Its key is dedicated to
// executor_policy, pinned by the operator with an explicit validity window.
type Anchor struct {
	PolicyID, ControlDomainID, KeyID string
	PublicKey                        []byte
	NotBefore, NotAfter              time.Time
}

// KeyedPolicy includes actual public keys omitted from the application DTO's
// JSON representation. All fields are authenticated by the separate policy root;
// release/artifact signatures are still checked independently by Validator.
type KeyedPolicy struct {
	Value                               executorpolicy.Policy
	ReleasePublicKey, ArtifactPublicKey []byte
}

// Document is the closed one-command policy lease. Command omits template bytes
// by its DTO contract; BodyDigest binds those exact bytes separately. Active=false
// is an authenticated revocation that advances the floor before refusing use.
type Document struct {
	Version, PolicyID, ControlDomainID, AuthorityKeyID string
	Revision                                           int64
	IssuedAt, ExpiresAt                                time.Time
	Active                                             bool
	Command                                            executor.Command
	BodyDigest, CADigest, ServerName                   string
	Policy                                             KeyedPolicy
}

// Head is the operator-provisioned durable floor for one policy ID. Missing state
// never enrolls a source; equal revisions require the exact same payload digest.
type Head struct {
	PolicyID string
	Revision int64
	Digest   string
}

// Checkpoint serializes authenticated head acceptance across processes. Nil
// confirms persistence of this revision or an identical already accepted head.
// Failure grants nothing, including when a filesystem commit was uncertain.
type Checkpoint interface {
	Accept(context.Context, Head) error
}

// Source binds fixed bootstrap, clock, sealed session and rollback store. Its
// only output is detached current policy; it cannot construct AuthorizedCommand.
type Source struct {
	path       string
	anchor     Anchor
	session    *kubesession.Captured
	clock      executor.Clock
	checkpoint Checkpoint
}

var _ executorpolicy.Source = (*Source)(nil)

// New wires capabilities without file/network I/O. The path is fixed trusted
// composition; roots/rollback state/session never come from the incoming command.
func New(path string, anchor Anchor, session *kubesession.Captured, clock executor.Clock, checkpoint Checkpoint) (*Source, error) {
	if path == "" || anchor.PolicyID == "" || anchor.ControlDomainID == "" || anchor.KeyID == "" || len(anchor.PublicKey) != 32 || anchor.NotBefore.IsZero() || !anchor.NotAfter.After(anchor.NotBefore) || session.Describe().Session.ID == "" || clock == nil || checkpoint == nil {
		return nil, ErrSource
	}
	anchor.PublicKey = slices.Clone(anchor.PublicKey)
	return &Source{path, anchor, session, clock, checkpoint}, nil
}

// Current authenticates exact bytes, checks primary-clock freshness, commits the
// rollback floor, then binds command/body/keys and actual captured TLS material.
// An unseen newer capsule can be withheld until old signed expiry (<=120s);
// this offline lease is not instant online revocation or a filesystem restore fence.
func (s *Source) Current(ctx context.Context, command executor.Command) (executorpolicy.Policy, error) {
	if s == nil || ctx.Err() != nil {
		return executorpolicy.Policy{}, ErrSource
	}
	data, err := readRegular(s.path, 131072)
	if err != nil {
		return executorpolicy.Policy{}, ErrSource
	}
	var frame struct {
		Payload     []byte `json:"payload"`
		PayloadType string `json:"payloadType"`
		Signatures  []struct {
			KeyID     string `json:"keyid"`
			Signature []byte `json:"sig"`
		} `json:"signatures"`
	}
	if strictjson.Decode(data, &frame, 131072) != nil || len(frame.Payload) > 65536 {
		return executorpolicy.Policy{}, ErrSource
	}
	verified, err := (dsse.Backend{}).Verify(ctx, data, sig.Expected{PayloadType: PayloadType, Digest: digest(frame.Payload), PublicKey: s.anchor.PublicKey})
	if err != nil {
		return executorpolicy.Policy{}, ErrSource
	}
	var doc Document
	if strictjson.Decode(verified.Payload, &doc, 65536) != nil || doc.Version != "aprime-executor-policy/v1" || doc.PolicyID != s.anchor.PolicyID || doc.ControlDomainID != s.anchor.ControlDomainID || doc.AuthorityKeyID != s.anchor.KeyID || doc.Revision < 1 || doc.Command.Key.Scope.ControlDomainID != s.anchor.ControlDomainID {
		return executorpolicy.Policy{}, ErrSource
	}
	now, err := s.clock.Now(ctx)
	if err != nil || !s.validTime(doc, now) {
		return executorpolicy.Policy{}, ErrSource
	}
	if err = s.checkpoint.Accept(ctx, Head{doc.PolicyID, doc.Revision, verified.Digest}); err != nil {
		return executorpolicy.Policy{}, ErrSource
	}
	// Authenticated higher revisions, including foreign-command/revoked policy,
	// stay remembered. A rejected current document must not re-enable an older one.
	captured := s.session.Describe()
	doc.Command.Context.Intent.Template = slices.Clone(command.Context.Intent.Template)
	if !doc.Active || !executor.SameCommand(doc.Command, command) || doc.BodyDigest != digest(command.Context.Intent.Template) || captured.Session != command.Session || doc.Policy.Value.Session != captured.Session || doc.CADigest != captured.CADigest || doc.ServerName != captured.ServerName || now.Before(captured.NotBefore) || !now.Before(captured.NotAfter) || doc.ExpiresAt.After(captured.NotAfter) {
		return executorpolicy.Policy{}, ErrSource
	}
	p := doc.Policy.Value
	p.Release.PublicKey = slices.Clone(doc.Policy.ReleasePublicKey)
	p.Artifact.Authority.PublicKey = slices.Clone(doc.Policy.ArtifactPublicKey)
	if len(p.Release.PublicKey) != 32 || len(p.Artifact.Authority.PublicKey) != 32 || digest(p.Release.PublicKey) != p.Release.PublicKeyDigest || digest(p.Artifact.Authority.PublicKey) != p.Artifact.Authority.PublicKeyDigest || digest(s.anchor.PublicKey) == p.Release.PublicKeyDigest || digest(s.anchor.PublicKey) == p.Artifact.Authority.PublicKeyDigest || p.Release.PublicKeyDigest == p.Artifact.Authority.PublicKeyDigest {
		return executorpolicy.Policy{}, ErrSource
	}
	// Time is sampled again after crypto/checkpoint I/O. Never return an expired
	// lease merely because verification began before its boundary.
	now, err = s.clock.Now(ctx)
	if err != nil || !s.validTime(doc, now) || now.Before(captured.NotBefore) || !now.Before(captured.NotAfter) || ctx.Err() != nil {
		return executorpolicy.Policy{}, ErrSource
	}
	return p, nil
}

func (s *Source) validTime(d Document, now time.Time) bool {
	return !now.IsZero() && !now.Before(s.anchor.NotBefore) && now.Before(s.anchor.NotAfter) && !d.IssuedAt.IsZero() && !now.Before(d.IssuedAt) && now.Before(d.ExpiresAt) && d.ExpiresAt.After(d.IssuedAt) && d.ExpiresAt.Sub(d.IssuedAt) <= 120*time.Second && !d.IssuedAt.Before(s.anchor.NotBefore) && !d.ExpiresAt.After(s.anchor.NotAfter)
}
func digest(data []byte) string {
	v := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(v[:])
}
