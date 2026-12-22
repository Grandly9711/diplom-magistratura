package main

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/releasecrypto"
	app "pipeline-tool/internal/aprime/application/releaseadmission"
	auth "pipeline-tool/internal/aprime/application/releaseauth"
)

// TestRenderMatchesGit verifies that the example contains only the desired
// projection and round trips the byte-exact Deployment, including its newline.
func TestRenderMatchesGit(t *testing.T) {
	var out, errout bytes.Buffer
	if run(t.Context(), []string{"render", "testdata/release.json"}, &out, &errout) != 0 {
		t.Fatal(errout.String())
	}
	want, err := os.ReadFile("../../k8s/argocd/intake/example/workload/release.json")
	if err != nil {
		t.Fatal(err)
	}
	var compact bytes.Buffer
	if json.Compact(&compact, want) != nil || !bytes.Equal(compact.Bytes(), bytes.TrimSpace(out.Bytes())) {
		t.Fatal("Git example differs from rendered request")
	}
	r, err := loadRelease("testdata/release.json")
	if err != nil {
		t.Fatal(err)
	}
	for _, s := range []string{r.Context.Intent.Principal, r.Context.Intent.AuthorizationID, "status", "privateKey", "PublicKey", "PolicyFile"} {
		if strings.Contains(out.String(), s) {
			t.Fatalf("unexpected %s", s)
		}
	}
	for _, edit := range []func(*release){
		func(r *release) { r.OwnerRef = "other" },
		func(r *release) { r.Template = append(r.Template, ' ') },
		func(r *release) { r.ExpectedHead = -1 },
		func(r *release) { r.Context.Expected.CanonicalizationVersion = "jail/v1" },
	} {
		invalid := r
		edit(&invalid)
		p := filepath.Join(t.TempDir(), "release.json")
		writeJSON(t, p, invalid)
		out.Reset()
		if run(t.Context(), []string{"render", p}, &out, &errout) != 2 || out.Len() != 0 {
			t.Fatal("unexpected manifest for invalid release")
		}
	}
}

func writeJSON(t *testing.T, path string, v any) {
	t.Helper()
	b, err := json.Marshal(v)
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(path, b, 0600); err != nil {
		t.Fatal(err)
	}
}

// intakeTx only supplies policy, retained release, clock and the CR gateway.
// It never stands in for a real PostgreSQL transaction or first-writer lock.
type intakeTx struct {
	app.Transaction
	current   app.Policy
	stored    app.Stored
	at        time.Time
	calls     int
	origin    app.WorkloadOrigin
	commitErr error
}

func (tx *intakeTx) Transact(_ context.Context, f func(app.Transaction) error) error {
	if err := f(tx); err != nil {
		return err
	}
	return tx.commitErr
}
func (tx *intakeTx) Now(context.Context) (time.Time, error)     { return tx.at, nil }
func (tx *intakeTx) Policy(context.Context) (app.Policy, error) { return tx.current, nil }
func (tx *intakeTx) Read(_ context.Context, id string) (app.Stored, error) {
	if id != tx.stored.Context.Intent.AuthorizationID {
		return app.Stored{}, app.ErrContext
	}
	return tx.stored, nil
}
func (tx *intakeTx) AdmitWorkload(_ context.Context, id string, head int64, _ app.Policy, o app.WorkloadOrigin) (string, error) {
	if id != tx.stored.Context.Intent.AuthorizationID || head != 0 {
		return "", app.ErrContext
	}
	tx.calls++
	tx.origin = o
	return tx.stored.Context.Intent.ID, nil
}

// TestIntakeUsesVerifiedRelease exercises the real admission and DSSE verifier
// with a temporary signing key. Neither a policy change nor an uncertain commit
// may produce an admission receipt on stdout.
func TestIntakeUsesVerifiedRelease(t *testing.T) {
	r, err := loadRelease("testdata/release.json")
	if err != nil {
		t.Fatal(err)
	}
	e, i := r.Context.Expected, r.Context.Intent
	pub, key, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	now := time.Date(2026, 12, 1, 11, 0, 0, 0, time.UTC)
	a := auth.Authority{ControlDomainID: e.ControlDomainID, KeyID: "sample-key", Principal: i.Principal,
		Purpose: "release_authority", Status: "active", TrustEpoch: e.TrustEpoch, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour), PublicKeyDigest: releasecrypto.Digest(pub)}
	claims := auth.Claims{ControlDomainID: e.ControlDomainID, CanonicalizationVersion: e.CanonicalizationVersion,
		Principal: a.Principal, ReleaseAuthorityKeyID: a.KeyID, AuthorizationLocator: e.AuthorizationLocator,
		SourceRevision: e.SourceRevision, IntentRevision: strings.Repeat("e", 40), ConfigRepository: e.AllowedConfigRepositories[0],
		SpecDigest: e.SpecDigest, ClusterIdentity: e.ClusterIdentity, Namespace: e.Namespace, ResourceName: e.ResourceName,
		DeploymentName: e.DeploymentName, Container: e.Container, ClientRequestID: e.ClientRequestID,
		TransportProfile: e.TransportProfile, NotAfter: now.Add(10 * time.Minute), Action: "deploy"}
	payload, err := json.Marshal(map[string]any{"_type": auth.StatementType, "predicateType": e.PredicateType, "predicate": claims,
		"subject": []any{map[string]any{"digest": map[string]string{"sha256": strings.TrimPrefix(e.ArtifactDigest, "sha256:")}}}})
	if err != nil {
		t.Fatal(err)
	}
	envelope, err := dsse.Sign(t.Context(), auth.PayloadType, payload, a.KeyID, key)
	if err != nil {
		t.Fatal(err)
	}
	p := profile{ScopeID: "scope", PolicyFile: filepath.Join(t.TempDir(), "policy.json")}
	policy := app.Policy{Store: app.StoreIdentity{UUID: "db", SchemaVersion: 1, CanonicalizationVersion: "canon-v1"}, ScopeID: p.ScopeID,
		ClusterIdentity: e.ClusterIdentity, Namespace: e.Namespace, PredicateType: e.PredicateType, CanonicalizationVersion: e.CanonicalizationVersion,
		AllowedConfigRepositories: e.AllowedConfigRepositories, BundleVersion: 1, BundleDigest: releasecrypto.Digest(pub), Authority: a}
	tx := &intakeTx{at: now, current: policy, stored: app.Stored{Context: r.Context,
		Material: auth.Material{Envelope: envelope, Payload: payload, PayloadDigest: releasecrypto.Digest(payload)}}}
	save := func() { writeJSON(t, p.PolicyFile, map[string]any{"Policy": policy, "PublicKey": []byte(pub)}) }
	save()
	var out bytes.Buffer
	submit, err := submitter(tx, p, r, &out)
	if err != nil {
		t.Fatal(err)
	}
	o := app.WorkloadOrigin{ClusterIdentity: e.ClusterIdentity, Namespace: e.Namespace, Name: e.ResourceName, UID: "api-uid", Generation: 1, ClientRequestID: e.ClientRequestID, SpecDigest: e.SpecDigest}
	if err = submit(t.Context(), o); err != nil {
		t.Fatal(err)
	}
	var got struct {
		Origin    app.WorkloadOrigin
		Admission app.Receipt
	}
	if json.Unmarshal(out.Bytes(), &got) != nil || got.Origin != o || tx.origin != o || got.Admission.ID != i.ID ||
		got.Admission.EnvelopeDigest != releasecrypto.Digest(envelope) || tx.calls != 1 {
		t.Fatal("incorrect receipt")
	}
	out.Reset()
	policy.BundleVersion++
	save()
	if err = submit(t.Context(), o); !errors.Is(err, app.ErrPolicy) || tx.calls != 1 || out.Len() != 0 {
		t.Fatalf("policy not reloaded: %v", err)
	}
	policy.BundleVersion--
	save()
	tx.commitErr = errors.New("commit unconfirmed")
	if err = submit(t.Context(), o); !errors.Is(err, tx.commitErr) || tx.calls != 2 || out.Len() != 0 {
		t.Fatalf("unconfirmed receipt emitted: %v", err)
	}
}
