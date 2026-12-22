// Package podobservation composes separate Pod Witness/inspection processes.
// Credentials, retained work, roots, node and exact independent head come from
// trusted files outside the candidate database. No terminal/KMS port is wired.
package podobservation

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/adapters/executorpolicy"
	policy "pipeline-tool/internal/aprime/adapters/executorpolicyfile"
	"pipeline-tool/internal/aprime/adapters/kubeobserve"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/platformcrypto"
	"pipeline-tool/internal/aprime/adapters/policyheadstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	"pipeline-tool/internal/aprime/plan"
)

// Connection identifies one explicitly pinned management endpoint and LOGIN.
// OperationStore and independent policy-head authority use different credentials.
type Connection struct {
	Address    string
	Port       uint16
	Name, User string
	TLS        securetls.Options
}

// Config selects only the new protocol. Controller has no Kubernetes/signing
// key; Witness gets a separate scoped RO Kube identity and a separate DB LOGIN.
// Public keys/pins are never selected from an observation or SQL valid label.
type Config struct {
	Version, Purpose, NodeName                               string
	Scope                                                    obs.Scope
	TrustFile, TrustDigest, RootPublicKey, WitnessPrivateKey string
	Database, Authority                                      Connection
	HeadPin                                                  policy.HeadPin
	Head                                                     pod.Head
	Qualification                                            struct {
		Anchor    q.Anchor
		PublicKey []byte
		Expected  q.Expected
		Envelope  []byte
	}
	Kubernetes KubernetesConfig
}

// KubernetesConfig selects an explicit Witness transport. Tor and I2P
// require their own route configuration and a separately enrolled Observe pin.
type KubernetesConfig struct {
	Endpoint, Profile, SOCKSAddress string
	SAMAddress, Destination         string `json:",omitempty"`
	TLS                             securetls.Options
	ObserveSession                  pod.ObserveSession
}

func (k KubernetesConfig) validWitness() bool {
	hasSAM := k.SAMAddress != "" || k.Destination != ""
	switch plan.TransportProfile(k.Profile) {
	case "", plan.DirectMTLS:
		return k.SOCKSAddress == "" && !hasSAM && k.ObserveSession == (pod.ObserveSession{})
	case plan.TorExitTLS:
		return k.SOCKSAddress != "" && !hasSAM && k.ObserveSession.Valid()
	case plan.I2PDestinationTLS:
		return k.SOCKSAddress == "" && k.SAMAddress != "" && k.Destination != "" && k.ObserveSession.Valid()
	}
	return false
}

func (k KubernetesConfig) pinned() bool {
	return k.Profile == string(plan.TorExitTLS) || k.Profile == string(plan.I2PDestinationTLS)
}

func newWitnessReader(c Config, clock executor.Clock) (*kubeobserve.PodReader, error) {
	kube := c.Kubernetes
	target := c.Qualification.Expected.Spec.Target
	if kube.pinned() && (c.Scope.EndpointDigest != target.EndpointDigest || c.Scope.LeafSPKIDigest != target.LeafSPKIDigest) {
		return nil, pod.ErrProof
	}
	selector := observationprojection.PodCodec{}
	switch plan.TransportProfile(kube.Profile) {
	case plan.TorExitTLS:
		return kubeobserve.NewTorPodReader(kube.Endpoint, kube.SOCKSAddress, kube.TLS, c.Scope, kube.ObserveSession, target.CADigest, selector, clock)
	case plan.I2PDestinationTLS:
		return kubeobserve.NewI2PPodReader(kube.Endpoint, kube.SAMAddress, kube.Destination, kube.TLS, c.Scope, kube.ObserveSession, target.CADigest, selector, clock)
	case "", plan.DirectMTLS:
		ca, err := read(kube.TLS.CAFile, 16384)
		if err != nil || observationcrypto.Digest(ca) != target.CADigest {
			return nil, pod.ErrProof
		}
		return kubeobserve.NewPodReader(kube.Endpoint, kube.TLS, c.Scope, selector, clock)
	}
	return nil, pod.ErrProof
}

// authority supplies the witness or inspector with the pinned policy head and platform
// qualification. It reads the independent head around verification of the captured
// qualification envelope and compares it with the configured head.
type authority struct {
	head          *policyheadstore.Store
	qualification *q.Service
	expected      q.Expected
	anchor        q.Anchor
	envelope      []byte
	pin           pod.Head
}

// Current requires the exact independently retained active head both before and
// after actual platform signature/time checks. Observation does not require the
// former send lease to remain live, nor does it acquire a new send permission.
func (a *authority) Current(ctx context.Context) (pod.Authority, error) {
	h, err := a.head.Current(ctx)
	if err != nil || !h.Active || (pod.Head{ServiceID: h.ServiceID, IncarnationID: h.IncarnationID, EnrollmentID: h.EnrollmentID, PolicyID: h.PolicyID, Revision: h.Revision, Digest: h.Digest}) != a.pin {
		return pod.Authority{}, pod.ErrProof
	}
	v, err := a.qualification.Verify(ctx, slices.Clone(a.envelope), a.expected, a.anchor)
	if err != nil {
		return pod.Authority{}, pod.ErrProof
	}
	after, err := a.head.Current(ctx)
	if err != nil || after != h {
		return pod.Authority{}, pod.ErrProof
	}
	return pod.Authority{Head: a.pin, Qualification: v, Reference: executorpolicy.QualificationRef(v.Binding())}, nil
}

func read(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, pod.ErrProof
	}
	defer f.Close()
	stat, err := f.Stat()
	if err != nil || !stat.Mode().IsRegular() || stat.Size() > limit {
		return nil, pod.ErrProof
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || len(b) > int(limit) {
		return nil, pod.ErrProof
	}
	return b, nil
}

// RunCollect executes one explicit request with one irreversible claim. Only a
// confirmed private-store receipt is printed; raw proof bytes are not CLI output.
func RunCollect(ctx context.Context, configPath, retainedPath, requestID string, out io.Writer) error {
	return run(ctx, configPath, retainedPath, requestID, out, true, nil)
}

// RunInspect emits small nonterminal factual metadata after latest-round/current
// signature/head checks. It never creates a binding, terminal proof or KMS grant.
func RunInspect(ctx context.Context, configPath, retainedPath string, out io.Writer) error {
	return run(ctx, configPath, retainedPath, "", out, false, nil)
}

// WithInspector keeps the strict Controller-only composition alive while a
// synchronous consumer uses actual assessment and retained work. The callback
// opens its own recording connection; the inspector's primary clock/head pools
// remain separate from those transaction locks. Returning closes both pools.
func WithInspector(ctx context.Context, configPath, retainedPath string, use func(*pod.Service, pod.Expected, Connection) error) error {
	if use == nil {
		return pod.ErrProof
	}
	return run(ctx, configPath, retainedPath, "", io.Discard, false, use)
}

func run(ctx context.Context, configPath, retainedPath, requestID string, out io.Writer, collect bool, use func(*pod.Service, pod.Expected, Connection) error) error {
	var c Config
	var e pod.Expected
	b, err := read(configPath, 1<<20)
	if err != nil || strictjson.Decode(b, &c, 1<<20) != nil || c.Version != "aprime-pod-process/v1" || out == nil {
		return pod.ErrProof
	}
	b, err = read(retainedPath, 3<<20)
	if err != nil || strictjson.Decode(b, &e, 3<<20) != nil || e.Head != c.Head || e.Qualification != c.Qualification.Expected.Binding || e.NodeName != c.NodeName || c.HeadPin.ServiceID != c.Head.ServiceID || c.HeadPin.IncarnationID != c.Head.IncarnationID || c.HeadPin.EnrollmentID != c.Head.EnrollmentID || c.HeadPin.PolicyID != c.Head.PolicyID || c.HeadPin.MinimumRevision != c.Head.Revision || c.HeadPin.MinimumDigest != c.Head.Digest || c.Head.PolicyID != "policy:"+e.Work.AttemptID {
		return pod.ErrProof
	}
	if collect && (c.Purpose != "witness" || !c.Kubernetes.validWitness()) ||
		!collect && (c.Purpose != "controller" || c.WitnessPrivateKey != "" || c.Kubernetes != (KubernetesConfig{})) {
		return pod.ErrProof
	}
	if len(c.Qualification.PublicKey) != 32 || (observationprojection.PodCodec{}).Retained(e, c.Qualification.Expected.Spec) != nil {
		return pod.ErrProof
	}
	c.Qualification.Anchor.PublicKey = slices.Clone(c.Qualification.PublicKey)
	root, err := observationcrypto.ReadPublicKey(c.RootPublicKey)
	if err != nil {
		return pod.ErrProof
	}
	trust, err := observationcrypto.ReadTrust(ctx, c.TrustFile, c.TrustDigest, root)
	if err != nil || c.Qualification.Expected.SeparateKeys.Witness != trust.KeyDigest {
		return pod.ErrProof
	}
	dbTLS, err := securetls.New(c.Database.TLS)
	if err != nil {
		return pod.ErrProof
	}
	store, err := observationstore.ConnectPod(ctx, observationstore.Options{Address: c.Database.Address, Port: c.Database.Port, Database: c.Database.Name, User: c.Database.User, TLS: dbTLS}, c.Scope.StoreID)
	if err != nil {
		return fmt.Errorf("Pod bootstrap primary connection: %w", pod.ErrProof)
	}
	defer func() {
		close, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = store.Close(close)
	}()
	tls, err := securetls.New(c.Authority.TLS)
	if err != nil {
		return pod.ErrProof
	}
	head, err := policyheadstore.Connect(ctx, policyheadstore.Options{Address: c.Authority.Address, Port: c.Authority.Port, Database: c.Authority.Name, User: c.Authority.User, TLS: tls, Clock: store}, c.HeadPin)
	if err != nil {
		return fmt.Errorf("Pod bootstrap independent head connection: %w", pod.ErrProof)
	}
	defer func() {
		close, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = head.Close(close)
	}()
	qualifier, err := q.New(platformcrypto.Verifier{}, store)
	if err != nil {
		return pod.ErrProof
	}
	source := &authority{head: head, qualification: qualifier, expected: c.Qualification.Expected, anchor: c.Qualification.Anchor, envelope: slices.Clone(c.Qualification.Envelope), pin: c.Head}
	var reader pod.Reader
	var signer pod.Signer
	if collect {
		captured, err := newWitnessReader(c, store)
		if err != nil {
			return pod.ErrProof
		}
		reader = captured
		key, err := observationcrypto.ReadPrivateKey(c.WitnessPrivateKey)
		if err != nil || !bytes.Equal(key.Public().(ed25519.PublicKey), trust.PublicKey) {
			return pod.ErrProof
		}
		signer, err = observationcrypto.NewPodSigner(trust.KeyID, key)
		if err != nil {
			return pod.ErrProof
		}
	}
	var service *pod.Service
	if collect && c.Kubernetes.pinned() {
		service, err = pod.NewPinnedCollector(store, source, observationcrypto.PodVerifier{}, observationprojection.PodCodec{}, reader, signer, c.Scope, trust, c.Kubernetes.ObserveSession)
	} else {
		service, err = pod.New(store, source, observationcrypto.PodVerifier{}, observationprojection.PodCodec{}, reader, signer, c.Scope, trust)
	}
	if err != nil {
		return pod.ErrProof
	}
	if use != nil {
		return use(service, e, c.Database)
	}
	if collect {
		receipt, err := service.Collect(ctx, e, requestID)
		if err != nil {
			return err
		}
		return json.NewEncoder(out).Encode(receipt)
	}
	result, err := service.Inspect(ctx, e)
	if err != nil {
		return err
	}
	return json.NewEncoder(out).Encode(result)
}
