// Package podoutcomeverify composes the public-only independent v2 consumer.
// It loads bounded explicit public files, no private key, DB/KMS/Kubernetes
// capability, ambient trust lookup or wall clock in the offline path.
package podoutcomeverify

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"slices"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/platformcrypto"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	q "pipeline-tool/internal/aprime/application/platformqualification"
	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"
	public "pipeline-tool/internal/aprime/bootstrap/outcomeverify"
)

// Version fixes explicit public v2 provisioning; it does not extend v1 parsing.
const Version = "aprime-pod-outcome-consumer/v2"

// Config is independent operator public bootstrap. Trust reuses only the
// existing root/status DTOs, not a v1 consumer. Qualification pins physical
// enrollment/root outside the candidate. Inline keys/credentials/aliases refuse.
type Config struct {
	Version       string
	Trust         public.Config
	Qualification struct {
		RootPublicKey string
		Anchor        q.Anchor
		Expected      q.Expected
	}
}

func file(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, verify.ErrVerification
	}
	defer f.Close()
	s, err := f.Stat()
	if err != nil || !s.Mode().IsRegular() || s.Size() > limit {
		return nil, verify.ErrVerification
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(b)) > limit {
		return nil, verify.ErrVerification
	}
	return b, nil
}

// ReadConfig strictly reads one public provisioning file. Missing/ambiguous
// versions return zero config; no candidate supplies these trust roots or paths.
func ReadConfig(path string) (Config, error) {
	var c Config
	b, err := file(path, 131072)
	if err != nil || strictjson.Decode(b, &c, 131072) != nil || c.Version != Version {
		return Config{}, verify.ErrVerification
	}
	return c, nil
}

// Wiring captures actual public-only verification adapters and exact files. It
// neither chooses time nor opens a network/checkpoint; offline/live composition
// must enforce its own independent assessment-time policy before verification.
func Wiring(cfg Config) (verify.Ports, verify.Config, error) {
	if cfg.Version != Version {
		return verify.Ports{}, verify.Config{}, verify.ErrVerification
	}
	or, err := observationcrypto.ReadPublicKey(cfg.Trust.Outcome.RootPublicKey)
	if err != nil {
		return verify.Ports{}, verify.Config{}, verify.ErrVerification
	}
	wr, err := observationcrypto.ReadPublicKey(cfg.Trust.Witness.RootPublicKey)
	if err != nil {
		return verify.Ports{}, verify.Config{}, verify.ErrVerification
	}
	qr, err := observationcrypto.ReadPublicKey(cfg.Qualification.RootPublicKey)
	if err != nil {
		return verify.Ports{}, verify.Config{}, verify.ErrVerification
	}
	cfg.Trust.Outcome.Authority.RootPublicKey = slices.Clone(or)
	cfg.Trust.Outcome.State.RootPublicKey = slices.Clone(or)
	cfg.Trust.Witness.State.RootPublicKey = slices.Clone(wr)
	cfg.Qualification.Anchor.PublicKey = slices.Clone(qr)
	t := verify.Config{QualificationAnchor: cfg.Qualification.Anchor, QualificationExpected: cfg.Qualification.Expected}
	t.Trust.Scope = cfg.Trust.Scope
	t.Trust.AsOf = cfg.Trust.AsOf
	t.Trust.MaxSnapshotAgeMilliseconds = cfg.Trust.MaxSnapshotAgeMilliseconds
	t.Trust.MaxEvidenceAgeMilliseconds = cfg.Trust.MaxEvidenceAgeMilliseconds
	t.Trust.Authority = cfg.Trust.Outcome.Authority
	t.Trust.OutcomeState = cfg.Trust.Outcome.State
	t.Trust.WitnessState = cfg.Trust.Witness.State
	t.Trust.WitnessBundleDigest = cfg.Trust.Witness.TrustDigest
	if t.Trust.AuthorityEnvelope, err = file(cfg.Trust.Outcome.AuthorityFile, 16384); err != nil {
		return verify.Ports{}, verify.Config{}, err
	}
	if t.Trust.OutcomeStateEnvelope, err = file(cfg.Trust.Outcome.StateFile, 16384); err != nil {
		return verify.Ports{}, verify.Config{}, err
	}
	if t.Trust.WitnessBundle, err = file(cfg.Trust.Witness.TrustFile, 16384); err != nil {
		return verify.Ports{}, verify.Config{}, err
	}
	if t.Trust.WitnessStateEnvelope, err = file(cfg.Trust.Witness.StateFile, 16384); err != nil {
		return verify.Ports{}, verify.Config{}, err
	}
	p := verify.Ports{Authority: outcomecrypto.PodVerifier{}, WitnessAuthority: observationcrypto.Verifier{}, States: outcomecrypto.Verifier{}, Envelope: outcomecrypto.PodVerifier{}, Document: outcomecodec.Codec{}, Witness: observationcrypto.PodVerifier{}, Digester: observationcrypto.PodVerifier{}, Projection: observationprojection.PodCodec{}, Qualification: platformcrypto.Verifier{}}
	return p, t, nil
}

// ReadExpected restores the JSON-omitted Intent template only from independently
// retained Pod.Work.Template. No expected field is taken from an envelope.
func ReadExpected(path string) (verify.Expected, error) {
	var e verify.Expected
	b, err := file(path, 3<<20)
	if err != nil || strictjson.Decode(b, &e, 3<<20) != nil {
		return verify.Expected{}, verify.ErrVerification
	}
	e.Context.Intent.Template = slices.Clone(e.Pod.Work.Template)
	return e, nil
}

// ReadEnvelope captures bounded candidate bytes without semantic interpretation.
func ReadEnvelope(path string) ([]byte, error) { return file(path, 2<<20) }

// Run emits only a fully verified v2 claim at explicit AsOf. Success is for that
// exact request/time, not current wall-clock trust; the live command is separate.
// Failure emits no JSON and opens no sockets or private credentials.
func Run(ctx context.Context, config, expected, envelope string, out io.Writer) (bool, error) {
	if out == nil {
		return false, verify.ErrVerification
	}
	c, err := ReadConfig(config)
	if err != nil {
		return false, err
	}
	p, cfg, err := Wiring(c)
	if err != nil {
		return false, err
	}
	s, err := verify.New(p, cfg)
	if err != nil {
		return false, err
	}
	e, err := ReadExpected(expected)
	if err != nil {
		return false, err
	}
	b, err := ReadEnvelope(envelope)
	if err != nil {
		return false, err
	}
	r, err := s.Verify(ctx, e, b)
	if err != nil {
		return false, err
	}
	if !r.CISuccess || r.CurrentTrust {
		return false, verify.ErrVerification
	}
	if err = json.NewEncoder(out).Encode(r); err != nil {
		return false, err
	}
	return true, nil
}
