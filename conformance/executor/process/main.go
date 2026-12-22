// executor/process is developer-only composition for an owned PG/TLS fixture.
// Its generated local policy file is an operator assertion, not a production
// signed trust-bundle/enrollment implementation or Controller intake.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/executorpolicy"
	"pipeline-tool/internal/aprime/adapters/executorstore"
	"pipeline-tool/internal/aprime/adapters/kubemutate"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/application/executor"
)

// trust is the process fixture's policy file shape. It keeps the release and artifact
// public keys as separate byte fields and restores them to the corresponding policy
// authorities when the executor reads the file.
type trust struct {
	Policy                              executorpolicy.Policy
	ReleasePublicKey, ArtifactPublicKey []byte
}

// config describes one fixture executor invocation. Expected work and template bytes, the
// policy path, Kubernetes TLS identity and the database login are supplied explicitly.
// Optional prewrite and marker settings select observations made by the harness.
type config struct {
	Expected             executor.Expected
	Template             []byte
	PolicyFile, Endpoint string
	PrewriteProbe        string
	KubernetesTLS        securetls.Options
	CommitMarkerVersion  *int64
	Database             struct {
		Address    string
		Port       uint16
		Name, User string
		TLS        securetls.Options
	}
}

// policies loads the fixture's current release and artifact policy from a bounded file.
// The experiment can change this input between checks without putting a policy choice in
// a dispatch command.
type policies struct{ path string }

// Current aborts on cancellation and reads the bounded JSON policy for this check. It
// restores the two public keys into their respective authority fields and returns
// ErrPolicy for an unreadable or malformed file.
func (p policies) Current(ctx context.Context, _ executor.Command) (executorpolicy.Policy, error) {
	if err := ctx.Err(); err != nil {
		return executorpolicy.Policy{}, err
	}
	data, err := os.ReadFile(p.path)
	if err != nil || len(data) > 1048576 {
		return executorpolicy.Policy{}, executorpolicy.ErrPolicy
	}
	var value trust
	if json.Unmarshal(data, &value) != nil {
		return executorpolicy.Policy{}, executorpolicy.ErrPolicy
	}
	value.Policy.Release.PublicKey = value.ReleasePublicKey
	value.Policy.Artifact.Authority.PublicKey = value.ArtifactPublicKey
	return value.Policy, nil
}
func main() { os.Exit(run()) }
func run() int {
	if len(os.Args) != 2 {
		return 2
	}
	data, err := os.ReadFile(os.Args[1])
	if err != nil || len(data) > 4194304 {
		return 2
	}
	var cfg config
	if json.Unmarshal(data, &cfg) != nil {
		return 2
	}
	cfg.Expected.Command.Context.Intent.Template = cfg.Template
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	dbTLS, err := securetls.New(cfg.Database.TLS)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	store, err := executorstore.Connect(ctx, executorstore.Options{Address: cfg.Database.Address, Port: cfg.Database.Port, Database: cfg.Database.Name, User: cfg.Database.User, TLS: dbTLS})
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	defer store.Close(context.Background())
	checks, err := executorpolicy.New(policies{cfg.PolicyFile})
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	transport, err := kubemutate.New(cfg.Endpoint, cfg.KubernetesTLS, cfg.Expected.Command.Session)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	var ledger executor.Ledger = store
	var sender executor.Transport = transport
	if cfg.PrewriteProbe != "" {
		ledger = &prewriteLedger{Ledger: store, dir: cfg.PrewriteProbe}
		sender = observedTransport{Transport: transport}
	}
	service, err := executor.New(ledger, checks, sender)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	if cfg.CommitMarkerVersion != nil {
		marker, err := store.CommitAdmittedMarker(ctx, cfg.Expected.Marker.Gate, cfg.Expected.Command.AttemptID, *cfg.CommitMarkerVersion)
		if err != nil || (cfg.Expected.Marker.MarkerID != "" && cfg.Expected.Marker.MarkerID != marker.MarkerID) {
			fmt.Fprintln(os.Stderr, executorstore.ErrStore)
			return 1
		}
		cfg.Expected.Marker = marker
	}
	result, err := service.Execute(ctx, cfg.Expected)
	if json.NewEncoder(os.Stdout).Encode(result) != nil {
		return 2
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	return 0
}
