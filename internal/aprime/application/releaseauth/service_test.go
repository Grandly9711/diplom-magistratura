package releaseauth

import (
	"context"
	"errors"
	"slices"
	"strings"
	"testing"
	"time"
)

// clock supplies a chosen evaluation time or error to the release-authority service. It
// lets the suite test the signed validity interval without depending on the machine
// clock.
type clock struct {
	now time.Time
	err error
}

func (c *clock) Now(context.Context) (time.Time, error) { return c.now, c.err }

// verifier returns configured release material or an error and records invocations. Its
// hook allows tests to change conditions during cryptographic verification.
type verifier struct {
	decoded Decoded
	calls   int
	err     error
	during  func()
}

func (v *verifier) Verify(context.Context, Material, Authority) (Decoded, error) {
	v.calls++
	if v.during != nil {
		v.during()
	}
	return v.decoded, v.err
}

// fixture isolates application policy with a fake crypto port and clock. Its
// placeholder byte hashes are not evidence of a real signature check.
func fixture() (*Service, *verifier, *clock, Material, Expected, Authority) {
	now := time.Date(2026, 11, 6, 12, 0, 0, 0, time.UTC)
	hash := "sha256:" + strings.Repeat("a", 64)
	e := Expected{ControlDomainID: "domain-1", CanonicalizationVersion: "example-spec/v1", PredicateType: "https://example.invalid/release-authorization/v1", ArtifactDigest: hash, SpecDigest: hash, ClusterIdentity: hash, Namespace: "ns", ResourceName: "release", DeploymentName: "app", Container: "app", ClientRequestID: "request-1", SourceRevision: strings.Repeat("a", 40), AuthorizationLocator: "release-1", TransportProfile: "direct_mtls", AllowedConfigRepositories: []string{"https://git.example.test/config"}, TrustEpoch: 3}
	a := Authority{ControlDomainID: "domain-1", KeyID: "release-key", Principal: "release-bot", Purpose: "release_authority", Status: "active", TrustEpoch: 3, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), PublicKeyDigest: hash, PublicKey: make([]byte, 32)}
	c := Claims{ControlDomainID: "domain-1", CanonicalizationVersion: "example-spec/v1", PredicateType: e.PredicateType, ArtifactDigest: hash, Principal: a.Principal, ReleaseAuthorityKeyID: a.KeyID, AuthorizationLocator: e.AuthorizationLocator, SourceRevision: e.SourceRevision, IntentRevision: strings.Repeat("b", 40), ConfigRepository: e.AllowedConfigRepositories[0], SpecDigest: hash, ClusterIdentity: hash, Namespace: e.Namespace, ResourceName: e.ResourceName, DeploymentName: e.DeploymentName, Container: e.Container, ClientRequestID: e.ClientRequestID, TransportProfile: e.TransportProfile, NotAfter: now.Add(11 * time.Minute), Action: "deploy"}
	m := Material{[]byte("frozen envelope"), []byte("frozen payload"), hash}
	v := &verifier{decoded: Decoded{c, slices.Clone(m.Payload), hash, hash, hash}}
	cl := &clock{now: now}
	service, _ := New(v, cl)
	return service, v, cl, m, e, a
}

func TestEveryReleaseBinding(t *testing.T) {
	mutations := map[string]func(*Claims){
		"domain":           func(c *Claims) { c.ControlDomainID = "other-domain" },
		"canonicalization": func(c *Claims) { c.CanonicalizationVersion = "other-version" },
		"principal":        func(c *Claims) { c.Principal = "other" }, "key": func(c *Claims) { c.ReleaseAuthorityKeyID = "other" },
		"type": func(c *Claims) { c.PredicateType = "other" }, "artifact": func(c *Claims) { c.ArtifactDigest = "sha256:" + strings.Repeat("b", 64) },
		"spec": func(c *Claims) { c.SpecDigest = "sha256:" + strings.Repeat("b", 64) }, "cluster": func(c *Claims) { c.ClusterIdentity = "sha256:" + strings.Repeat("b", 64) },
		"namespace": func(c *Claims) { c.Namespace = "other" }, "resource": func(c *Claims) { c.ResourceName = "other" },
		"deployment": func(c *Claims) { c.DeploymentName = "other" }, "container": func(c *Claims) { c.Container = "other" },
		"request": func(c *Claims) { c.ClientRequestID = "other" }, "source": func(c *Claims) { c.SourceRevision = strings.Repeat("b", 40) },
		"locator": func(c *Claims) { c.AuthorizationLocator = "other" }, "transport": func(c *Claims) { c.TransportProfile = "tor_exit_tls" },
		"repository": func(c *Claims) { c.ConfigRepository = "https://attacker.test/config" }, "config-branch": func(c *Claims) { c.IntentRevision = "main" },
		"delete": func(c *Claims) { c.Action = "decommission" }, "uid": func(c *Claims) { c.ExpectedDeploymentUID = "other" },
	}
	for name, mutate := range mutations {
		t.Run(name, func(t *testing.T) {
			s, v, _, m, e, a := fixture()
			mutate(&v.decoded.Claims)
			got, err := s.Verify(context.Background(), m, e, a)
			if !errors.Is(err, ErrClaims) || got.Valid() || len(got.Material().Payload) > 0 {
				t.Fatalf("foreign signed release accepted: valid=%v err=%v", got.Valid(), err)
			}
		})
	}
}
func TestSignedConfigRevisionIsNotSourceRevision(t *testing.T) {
	s, _, _, m, e, a := fixture()
	got, err := s.Verify(context.Background(), m, e, a)
	if err != nil || !got.Valid() || got.Claims().IntentRevision == e.SourceRevision {
		t.Fatalf("signed config revision lost: %+v %v", got.Claims(), err)
	}
	if got.Claims().NotAfter.Sub(got.CheckedAt()) != 11*time.Minute {
		t.Fatal("signed lifetime artificially shortened")
	}
	p := got.Material()
	p.Payload[0] ^= 1
	if slices.Equal(p.Payload, got.Material().Payload) {
		t.Fatal("result owns no detached bytes")
	}
}
func TestTrustAndClockFailClosed(t *testing.T) {
	for _, fault := range []string{"domain", "purpose", "revoked", "epoch", "key-pin", "before-key", "key-expired", "expired", "after-key", "during-verify", "cancelled", "clock", "signature"} {
		t.Run(fault, func(t *testing.T) {
			s, v, cl, m, e, a := fixture()
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			switch fault {
			case "domain":
				a.ControlDomainID = "other-domain"
			case "purpose":
				a.Purpose = "observation_witness"
			case "revoked":
				a.Status = "revoked"
			case "epoch":
				a.TrustEpoch++
			case "key-pin":
				v.decoded.PublicKeyDigest = "sha256:" + strings.Repeat("b", 64)
			case "before-key":
				cl.now = a.NotBefore.Add(-time.Nanosecond)
			case "key-expired":
				cl.now = a.NotAfter
			case "expired":
				cl.now = v.decoded.Claims.NotAfter
			case "after-key":
				v.decoded.Claims.NotAfter = a.NotAfter.Add(time.Second)
			case "during-verify":
				v.during = func() { cl.now = v.decoded.Claims.NotAfter }
			case "cancelled":
				v.during = cancel
			case "clock":
				cl.err = errors.New("clock unavailable")
			case "signature":
				v.err = errors.New("invalid signature")
			}
			got, err := s.Verify(ctx, m, e, a)
			if err == nil || got.Valid() || len(got.Material().Envelope) > 0 {
				t.Fatalf("trust/time refusal lost: %s %v", fault, err)
			}
		})
	}
}
func TestRecheckAndZeroValue(t *testing.T) {
	s, v, _, m, e, a := fixture()
	for range 2 {
		if _, err := s.Verify(context.Background(), m, e, a); err != nil {
			t.Fatal(err)
		}
	}
	if v.calls != 2 {
		t.Fatal("cached approval bypassed crypto")
	}
	var zero *Service
	if got, err := zero.Verify(context.Background(), m, e, a); err == nil || got.Valid() {
		t.Fatal("zero service accepted")
	}
}

// A signed I2P request enters the release path only for the qualified v2 body.
func TestI2PReleaseRequiresV2(t *testing.T) {
	for _, version := range []string{"aprime/deployment-template-bytes/v2", "aprime/deployment-template-bytes/v1"} {
		t.Run(version, func(t *testing.T) {
			s, v, _, m, e, a := fixture()
			e.TransportProfile, e.CanonicalizationVersion = "i2p_destination_tls", version
			v.decoded.Claims.TransportProfile, v.decoded.Claims.CanonicalizationVersion = e.TransportProfile, version
			got, err := s.Verify(context.Background(), m, e, a)
			if strings.HasSuffix(version, "/v2") {
				if err != nil || !got.Valid() {
					t.Fatalf("I2P v2 refused: %v", err)
				}
			} else if !errors.Is(err, ErrContext) || got.Valid() || v.calls != 0 {
				t.Fatalf("I2P v1 reached authorization: %v", err)
			}
		})
	}
}
