// Command aprime-secureworkload-intake renders a public GitOps request, watches
// one enrolled SecureWorkload or runs a separate draft planner. It has no Deployment or status writer.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"os/signal"
	"syscall"
	"time"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/releasecrypto"
	"pipeline-tool/internal/aprime/adapters/releasestore"
	"pipeline-tool/internal/aprime/adapters/secureworkload"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/application/executor"
	app "pipeline-tool/internal/aprime/application/releaseadmission"
	"pipeline-tool/internal/aprime/bootstrap/secureprofile"
)

const version = "aprime-secureworkload-intake/v1"

var errProfile = errors.New("SecureWorkload intake profile rejected")

// release is the operator's retained context, separate from both the CR and
// the stored signed statement. The wire format of Intent omits Template.
type release struct {
	Version                   string
	Context                   app.Context
	Template                  []byte
	OwnerAnnotation, OwnerRef string
	ExpectedHead              int64
}

func read(path string, limit int, dst any) error {
	data, err := secureprofile.Read(path, int64(limit))
	if err != nil || strictjson.Decode(data, dst, limit) != nil {
		return errProfile
	}
	return nil
}

func loadRelease(path string) (release, error) {
	var r release
	if read(path, 2<<20, &r) != nil || r.Version != version || r.ExpectedHead < 0 {
		return release{}, errProfile
	}
	r.Context.Intent.Template = r.Template
	e := r.Context.Expected
	wire := executor.Wire{Namespace: e.Namespace, Name: e.DeploymentName, Container: e.Container,
		ArtifactDigest: e.ArtifactDigest, Body: r.Template, TemplateProfile: e.CanonicalizationVersion,
		OwnerAnnotation: r.OwnerAnnotation, OwnerRef: r.OwnerRef}
	if executorcodec.ValidateCreateProfile(e.CanonicalizationVersion, wire) != nil {
		return release{}, errProfile
	}
	if _, err := secureworkload.DesiredWorkload(r.Context); err != nil {
		return release{}, errProfile
	}
	return r, nil
}

// policyFile is a separately provisioned operator snapshot. Read it inside
// every transaction, including replays, so a watch never caches an approval.
type policyFile string

func (p policyFile) Current(ctx context.Context, scope string) (app.Policy, error) {
	var current struct {
		Policy    app.Policy
		PublicKey []byte
	}
	if ctx.Err() != nil || read(string(p), 128<<10, &current) != nil || current.Policy.ScopeID != scope ||
		len(current.PublicKey) != 32 {
		return app.Policy{}, errProfile
	}
	current.Policy.Authority.PublicKey = current.PublicKey
	return current.Policy, nil
}

// admissionStore opens one pinned connection per submission. The release
// service owns the transaction and the SQL gateway owns replay decisions.
type admissionStore struct{ options releasestore.Options }

func (s admissionStore) Transact(ctx context.Context, work func(app.Transaction) error) error {
	conn, err := releasestore.Connect(ctx, s.options)
	if err != nil {
		return err
	}
	defer func() {
		closeCtx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		_ = conn.Close(closeCtx)
	}()
	return conn.Transact(ctx, work)
}

func submitter(store app.Store, p profile, r release, out io.Writer) (secureworkload.SubmitWorkload, error) {
	policy := policyFile(p.PolicyFile)
	service, err := app.New(store, policy, releasecrypto.Verifier{}, p.ScopeID)
	if err != nil {
		return nil, err
	}
	encoder := json.NewEncoder(out)
	return func(ctx context.Context, o app.WorkloadOrigin) error {
		receipt, err := service.AdmitWorkload(ctx, r.Context, r.ExpectedHead, o)
		if err != nil {
			return err
		}
		if receipt.ID != r.Context.Intent.ID || receipt.CheckedAt.IsZero() {
			return errProfile
		}
		return encoder.Encode(struct {
			Origin    app.WorkloadOrigin
			Admission app.Receipt
		}{o, receipt})
	}, nil
}

func run(ctx context.Context, args []string, out, diagnostic io.Writer) int {
	if len(args) == 2 && args[0] == "plan" {
		if plan(ctx, args[1], out) != nil {
			fmt.Fprintln(diagnostic, "SecureWorkload plan unavailable")
			return 1
		}
		return 0
	}
	render := len(args) == 2 && args[0] == "render"
	if !render && !(len(args) == 3 && args[0] == "watch") {
		fmt.Fprintln(diagnostic, "usage: aprime-secureworkload-intake render RELEASE.json | watch PROFILE.json RELEASE.json | plan PLANNER.json")
		return 2
	}
	r, err := loadRelease(args[len(args)-1])
	if err != nil {
		fmt.Fprintln(diagnostic, err)
		return 2
	}
	if render {
		desired, err := secureworkload.DesiredWorkload(r.Context)
		if err != nil || json.NewEncoder(out).Encode(desired) != nil {
			return 1
		}
		return 0
	}
	if err := watch(ctx, args[1], r, out, diagnostic); err != nil {
		fmt.Fprintln(diagnostic, "SecureWorkload intake unavailable")
		return 1
	}
	return 0
}

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	code := run(ctx, os.Args[1:], os.Stdout, os.Stderr)
	stop()
	os.Exit(code)
}
