package releaseadmission

import (
	"context"
	"errors"
	"reflect"
	"slices"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/application/releaseauth"
)

// The transaction/crypto fakes isolate application orchestration. Their dummy
// hashes are not evidence of a signature, PostgreSQL commit or authenticated DB time.
type transaction struct {
	policy  Policy
	saved   Stored
	now     time.Time
	writes  int
	failure error
	during  func()
	stage   string
}

func (t *transaction) Now(context.Context) (time.Time, error)            { return t.now, nil }
func (t *transaction) Policy(context.Context) (Policy, error)            { return t.policy, nil }
func (t *transaction) Read(context.Context, string) (Stored, error)      { return t.saved, nil }
func (t *transaction) ReadGuard(context.Context, string) (Stored, error) { return t.saved, nil }
func (t *transaction) Save(_ context.Context, c Context, v releaseauth.Verified, _ Policy) error {
	t.writes++
	t.stage = "authorize"
	t.saved = Stored{c, v.Material()}
	return t.failure
}
func (t *transaction) Admit(context.Context, string, int64, Policy) (string, error) {
	t.writes++
	t.stage = "admit"
	return "intent", t.failure
}
func (t *transaction) Allow(context.Context, GuardRequest, Policy) (string, error) {
	t.writes++
	t.stage = "guard"
	return "guard", t.failure
}

// store runs the release-admission callback on a controlled transaction, counts
// invocations and can simulate commit failure. Tests can distinguish an accepted
// application check from a confirmed outer transaction.
type store struct {
	tx          *transaction
	calls       int
	commitError error
}

func (s *store) Transact(ctx context.Context, fn func(Transaction) error) error {
	s.calls++
	if err := fn(s.tx); err != nil {
		return err
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	return s.commitError
}

// policies supplies a chosen current admission policy or an error and counts policy
// lookups during release admission.
type policies struct {
	policy Policy
	calls  int
	err    error
}

func (p *policies) Current(context.Context, string) (Policy, error) {
	p.calls++
	return p.policy, p.err
}

// crypto returns controlled verification material and tracks calls to the verification
// port. A hook can change another prerequisite while verification is in progress.
type crypto struct {
	decoded releaseauth.Decoded
	calls   int
	err     error
	during  func()
}

func (c *crypto) Verify(context.Context, releaseauth.Material, releaseauth.Authority) (releaseauth.Decoded, error) {
	c.calls++
	if c.during != nil {
		c.during()
	}
	return c.decoded, c.err
}

func fixture() (*Service, *store, *policies, *crypto, Context, releaseauth.Material) {
	now := time.Date(2026, 11, 6, 12, 0, 0, 0, time.UTC)
	hash := "sha256:" + strings.Repeat("a", 64)
	e := releaseauth.Expected{ControlDomainID: "domain", CanonicalizationVersion: "example-spec/v1", PredicateType: "https://example.invalid/release-authorization/v1", ArtifactDigest: hash, SpecDigest: hash, ClusterIdentity: hash, Namespace: "ns", ResourceName: "release", DeploymentName: "app", Container: "app", ClientRequestID: "request", SourceRevision: strings.Repeat("a", 40), AuthorizationLocator: "locator", TransportProfile: "direct_mtls", AllowedConfigRepositories: []string{"repository"}, TrustEpoch: 3}
	a := releaseauth.Authority{ControlDomainID: e.ControlDomainID, KeyID: "key", Principal: "release-bot", Purpose: "release_authority", Status: "active", TrustEpoch: 3, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), PublicKeyDigest: hash, PublicKey: make([]byte, 32)}
	p := Policy{Store: StoreIdentity{"store", 1, "store-v1"}, ScopeID: "scope", ClusterIdentity: e.ClusterIdentity, Namespace: e.Namespace, PredicateType: e.PredicateType, CanonicalizationVersion: e.CanonicalizationVersion, AllowedConfigRepositories: slices.Clone(e.AllowedConfigRepositories), BundleVersion: 1, BundleDigest: hash, Authority: a}
	i := Intent{ID: "intent", Revision: 1, Stream: "stream", RequestKey: e.ClientRequestID, Principal: a.Principal, Transport: e.TransportProfile, Name: e.DeploymentName, Container: e.Container, SpecDigest: e.SpecDigest, ArtifactDigest: e.ArtifactDigest, AuthorizationID: "authorization", GuardPolicyDigest: "guard-policy", Template: []byte("frozen template")}
	c := Context{e, i}
	m := releaseauth.Material{Envelope: []byte("frozen envelope"), Payload: []byte("frozen payload"), PayloadDigest: hash}
	claims := releaseauth.Claims{PredicateType: e.PredicateType, ArtifactDigest: e.ArtifactDigest, ControlDomainID: e.ControlDomainID, CanonicalizationVersion: e.CanonicalizationVersion, Principal: a.Principal, ReleaseAuthorityKeyID: a.KeyID, AuthorizationLocator: e.AuthorizationLocator, SourceRevision: e.SourceRevision, IntentRevision: strings.Repeat("b", 40), ConfigRepository: e.AllowedConfigRepositories[0], SpecDigest: e.SpecDigest, ClusterIdentity: e.ClusterIdentity, Namespace: e.Namespace, ResourceName: e.ResourceName, DeploymentName: e.DeploymentName, Container: e.Container, ClientRequestID: e.ClientRequestID, TransportProfile: e.TransportProfile, NotAfter: now.Add(11 * time.Minute), Action: "deploy"}
	cr := &crypto{decoded: releaseauth.Decoded{Claims: claims, Payload: m.Payload, PayloadDigest: hash, EnvelopeDigest: hash, PublicKeyDigest: hash}}
	tx := &transaction{policy: p, saved: Stored{cloneContext(c), m}, now: now}
	st := &store{tx: tx}
	source := &policies{policy: p}
	s, _ := New(st, source, cr, "scope")
	return s, st, source, cr, c, m
}
func guard() GuardRequest {
	return GuardRequest{"attempt", "observation", "guard", "policy:allow", 60000}
}

func TestWorkloadIntakeRequiresMatchingOriginAndCapableStore(t *testing.T) {
	s, db, _, verifier, wanted, material := fixture()
	expected := wanted.Expected
	origin := WorkloadOrigin{ClusterIdentity: expected.ClusterIdentity, Namespace: expected.Namespace, Name: expected.ResourceName,
		UID: "test-uid", Generation: 1, ClientRequestID: expected.ClientRequestID, SpecDigest: expected.SpecDigest}
	for _, change := range []func(*WorkloadOrigin){
		func(v *WorkloadOrigin) { v.UID = "" },
		func(v *WorkloadOrigin) { v.UID = "uid\x1b" },
		func(v *WorkloadOrigin) { v.UID = "u\u0086id" },
		func(v *WorkloadOrigin) { v.UID = string([]byte{0xff}) },
		func(v *WorkloadOrigin) { v.UID = strings.Repeat("a", 1025) },
		func(v *WorkloadOrigin) { v.Generation = 0 },
		func(v *WorkloadOrigin) { v.ClusterIdentity = "another-cluster" },
		func(v *WorkloadOrigin) { v.Namespace = "other-ns" },
		func(v *WorkloadOrigin) { v.Name = "different-cr" },
		func(v *WorkloadOrigin) { v.ClientRequestID = "other-request" },
		func(v *WorkloadOrigin) { v.SpecDigest = "another-spec" },
	} {
		candidate := origin
		change(&candidate)
		if got, err := s.AdmitWorkload(t.Context(), wanted, 0, candidate); got != (Receipt{}) ||
			!errors.Is(err, ErrContext) || db.calls != 0 || verifier.calls != 0 {
			t.Fatalf("unexpected intake for %+v: receipt=%+v error=%v", candidate, got, err)
		}
	}
	if _, err := s.Authorize(t.Context(), wanted, material); err != nil {
		t.Fatal(err)
	}
	if got, err := s.AdmitWorkload(t.Context(), wanted, 0, origin); got != (Receipt{}) || !errors.Is(err, ErrConfiguration) ||
		db.tx.writes != 1 || db.tx.stage != "authorize" {
		t.Fatalf("binding was lost on a legacy transaction: receipt=%+v error=%v", got, err)
	}
}

func TestFrozenContextCannotBeSubstituted(t *testing.T) {
	_, _, _, _, base, _ := fixture()
	for _, part := range []string{"Intent", "Expected"} {
		value := reflect.ValueOf(base).FieldByName(part)
		for n := 0; n < value.NumField(); n++ {
			field := value.Type().Field(n).Name
			t.Run(part+"/"+field, func(t *testing.T) {
				s, st, _, cr, wanted, _ := fixture()
				v := reflect.ValueOf(&st.tx.saved.Context).Elem().FieldByName(part).FieldByName(field)
				switch v.Kind() {
				case reflect.String:
					v.SetString(v.String() + "-foreign")
				case reflect.Int64:
					v.SetInt(v.Int() + 1)
				case reflect.Slice:
					if field == "Template" {
						v.SetBytes([]byte("foreign template"))
					} else {
						v.Set(reflect.ValueOf([]string{"foreign repository"}))
					}
				default:
					t.Fatalf("untested field %s", field)
				}
				got, err := s.Allow(context.Background(), wanted, guard())
				if !errors.Is(err, ErrContext) || got.ID != "" || st.tx.writes != 0 || cr.calls != 0 {
					t.Fatalf("substituted frozen context granted: %+v %v writes=%d crypto=%d", got, err, st.tx.writes, cr.calls)
				}
			})
		}
	}
}

func TestEachUseVerifiesCurrentPolicyAndBytes(t *testing.T) {
	s, st, p, cr, c, m := fixture()
	if got, err := s.Authorize(context.Background(), c, m); err != nil || got.ID != "authorization" {
		t.Fatalf("authorize: %+v %v", got, err)
	}
	if got, err := s.Admit(context.Background(), c, 0); err != nil || got.ID != "intent" {
		t.Fatalf("admit: %+v %v", got, err)
	}
	if got, err := s.Allow(context.Background(), c, guard()); err != nil || got.ID != "guard" {
		t.Fatalf("guard: %+v %v", got, err)
	}
	if st.calls != 3 || st.tx.writes != 3 || p.calls != 3 || cr.calls != 3 {
		t.Fatal("cached result bypassed current verification")
	}
}

func TestIntentPrincipalCannotBeForged(t *testing.T) {
	s, st, _, _, c, m := fixture()
	c.Intent.Principal = "foreign-intake-principal"
	got, err := s.Authorize(context.Background(), c, m)
	if !errors.Is(err, ErrContext) || got.ID != "" || st.tx.writes != 0 {
		t.Fatalf("foreign intake principal authorized: %+v %v", got, err)
	}
}

func TestAdoptionCannotBecomeImplicitCreate(t *testing.T) {
	s, st, _, _, c, m := fixture()
	c.Expected.ExpectedDeploymentUID = "retained-uid"
	got, err := s.Authorize(context.Background(), c, m)
	if !errors.Is(err, ErrContext) || got.ID != "" || st.calls != 0 {
		t.Fatal("unsupported retained adoption reached admission")
	}
}

func TestPolicyAndCommitFailuresHaveNoReceipt(t *testing.T) {
	for _, fault := range []string{"store", "scope", "bundle", "mirror-key", "revoked", "provider", "signature", "expired-during-verify", "cancelled", "write", "commit"} {
		t.Run(fault, func(t *testing.T) {
			s, st, p, cr, c, _ := fixture()
			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			switch fault {
			case "store":
				st.tx.policy.Store.UUID = "foreign"
			case "scope":
				st.tx.policy.ScopeID = "foreign"
			case "bundle":
				st.tx.policy.BundleVersion++
			case "mirror-key":
				st.tx.policy.Authority.PublicKeyDigest = "foreign"
			case "revoked":
				p.policy.Authority.Status = "revoked"
				st.tx.policy.Authority.Status = "revoked"
			case "provider":
				p.err = errors.New("policy unavailable")
			case "signature":
				cr.err = errors.New("bad signature")
			case "expired-during-verify":
				cr.during = func() { st.tx.now = cr.decoded.Claims.NotAfter }
			case "cancelled":
				cr.during = cancel
			case "write":
				st.tx.failure = errors.New("write refused")
			case "commit":
				st.commitError = errors.New("COMMIT outcome unknown")
			}
			got, err := s.Allow(ctx, c, guard())
			if err == nil || got.ID != "" || !got.CheckedAt.IsZero() || st.calls != 1 {
				t.Fatalf("failed transaction yielded receipt: %+v %v", got, err)
			}
			if fault != "commit" && fault != "write" && st.tx.writes != 0 {
				t.Fatal("verification failure reached write")
			}
		})
	}
}
