package podobservation_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/sha256"
	"crypto/x509"
	"encoding/base32"
	"encoding/base64"
	"encoding/json"
	"encoding/pem"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	verify "pipeline-tool/internal/aprime/application/podoutcomeverify"
	consumer "pipeline-tool/internal/aprime/bootstrap/podoutcomeverify"
	"pipeline-tool/internal/aprime/plan"
)

// i2pFixtureRoute independently computes the documented pin of a synthetic
// SAM peer, full public Destination and server SPKI. It opens no route.
func i2pFixtureRoute(leafSPKI string, variant byte) string {
	raw := make([]byte, 391)
	raw[0] = variant
	copy(raw[384:], []byte{5, 0, 4, 0, 7, 0, 4})
	destination := strings.NewReplacer("+", "-", "/", "~").Replace(base64.StdEncoding.EncodeToString(raw))
	sum := sha256.Sum256(raw)
	name := strings.ToLower(strings.TrimRight(base32.StdEncoding.EncodeToString(sum[:]), "=")) + ".b32.i2p"
	return outcomecrypto.Digest([]byte(strings.Join([]string{"aprime/i2p-destination-route/v1", "3.1", "127.0.0.1:7656", destination, name, leafSPKI}, "\n")))
}

// publicConsumerConfig writes the enrolled public roots and envelopes through the fixture writer.
// The historical verifier and the delivery worker use the same public file format.
func publicConsumerConfig(t *testing.T, v *consumerFixture, write func(string, []byte) string) consumer.Config {
	t.Helper()
	publicKey := func(name string, key []byte) string {
		der, err := x509.MarshalPKIXPublicKey(ed25519.PublicKey(key))
		if err != nil {
			t.Fatal(err)
		}
		return write(name, pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: der}))
	}
	cfg := consumer.Config{Version: consumer.Version}
	trust := v.c.Trust
	cfg.Trust.Scope, cfg.Trust.AsOf = trust.Scope, trust.AsOf
	cfg.Trust.MaxSnapshotAgeMilliseconds, cfg.Trust.MaxEvidenceAgeMilliseconds = trust.MaxSnapshotAgeMilliseconds, trust.MaxEvidenceAgeMilliseconds
	cfg.Trust.Outcome.Authority, cfg.Trust.Outcome.State = trust.Authority, trust.OutcomeState
	cfg.Trust.Outcome.AuthorityFile = write("authority.json", trust.AuthorityEnvelope)
	cfg.Trust.Outcome.StateFile = write("outcome-state.json", trust.OutcomeStateEnvelope)
	cfg.Trust.Outcome.RootPublicKey = publicKey("outcome.pub", trust.Authority.RootPublicKey)
	cfg.Trust.Witness.State = trust.WitnessState
	cfg.Trust.Witness.TrustFile, cfg.Trust.Witness.TrustDigest = write("witness.json", trust.WitnessBundle), trust.WitnessBundleDigest
	cfg.Trust.Witness.StateFile = write("witness-state.json", trust.WitnessStateEnvelope)
	cfg.Trust.Witness.RootPublicKey = publicKey("witness.pub", trust.WitnessState.RootPublicKey)
	cfg.Qualification.Expected, cfg.Qualification.Anchor = v.c.QualificationExpected, v.c.QualificationAnchor
	cfg.Qualification.RootPublicKey = publicKey("qualification.pub", v.c.QualificationAnchor.PublicKey)
	return cfg
}

// The CLI composition receives only public provisioning and the exact envelope
// already returned by the signer. No fixture re-signs the positive evidence.
func TestI2POutcomeIssuedEnvelopeAtIndependentConsumer(t *testing.T) {
	v := consumerSetup(t, podFixtureInput{profile: plan.I2PDestinationTLS})
	route := i2pFixtureRoute(v.c.Trust.Scope.LeafSPKIDigest, 1)
	p := v.document.Predicate
	var witness pod.Message
	if err := json.Unmarshal(p.Witness.Payload, &witness); err != nil {
		t.Fatal(err)
	}
	if p.Request.Expected.TransportProfile != string(plan.I2PDestinationTLS) || p.Request.Intent.Transport != string(plan.I2PDestinationTLS) ||
		p.Terminal.Context.Expected.TransportProfile != string(plan.I2PDestinationTLS) || p.Terminal.Context.Intent.Transport != string(plan.I2PDestinationTLS) ||
		p.Target.EndpointDigest != route || witness.Challenge.Identity.EndpointDigest != route ||
		v.c.QualificationExpected.Spec.Target.EndpointDigest != route {
		t.Fatal("issued outcome lost the I2P profile or route binding")
	}

	dir := t.TempDir()
	write := func(name string, data []byte) string {
		path := filepath.Join(dir, name)
		if err := os.WriteFile(path, data, 0600); err != nil {
			t.Fatal(err)
		}
		return path
	}
	writeJSON := func(name string, value any) string {
		raw, err := json.Marshal(value)
		if err != nil {
			t.Fatal(err)
		}
		return write(name, raw)
	}
	cfg := publicConsumerConfig(t, v, write)
	config := writeJSON("consumer.json", cfg)
	envelope := write("envelope.json", v.envelope)
	var out bytes.Buffer
	ok, err := consumer.Run(context.Background(), config, writeJSON("expected.json", v.e), envelope, &out)
	var result verify.Result
	if err != nil || !ok || json.Unmarshal(out.Bytes(), &result) != nil || !result.CISuccess || result.CurrentTrust ||
		result.Identity.AttemptID != v.e.Pod.Work.AttemptID || result.EnvelopeDigest != outcomecrypto.Digest(v.envelope) {
		t.Fatalf("public-only consumer refused the issued I2P envelope: %+v %v", result, err)
	}
	foreign := v.e
	foreign.Context.Expected.TransportProfile, foreign.Context.Intent.Transport = string(plan.DirectMTLS), string(plan.DirectMTLS)
	out.Reset()
	ok, err = consumer.Run(context.Background(), config, writeJSON("foreign.json", foreign), envelope, &out)
	if err == nil || ok || out.Len() != 0 {
		t.Fatal("public consumer accepted I2P under a direct request")
	}
}

func TestI2POutcomeRejectsSignedTransportAndRouteSubstitution(t *testing.T) {
	for _, fault := range []string{"unknown profile", "terminal transport", "outcome route", "witness route", "independent route"} {
		t.Run(fault, func(t *testing.T) {
			v := consumerSetup(t, podFixtureInput{profile: plan.I2PDestinationTLS})
			p := &v.document.Predicate
			foreign := i2pFixtureRoute(v.c.Trust.Scope.LeafSPKIDigest, 2)
			switch fault {
			case "unknown profile":
				// Even a matching independent request cannot authorize an
				// unsupported profile in the closed v2 statement.
				v.e.Context.Expected.TransportProfile, v.e.Context.Intent.Transport = "unregistered_overlay", "unregistered_overlay"
				p.Request.Expected.TransportProfile, p.Request.Intent.Transport = "unregistered_overlay", "unregistered_overlay"
				p.Terminal.Context.Expected.TransportProfile, p.Terminal.Context.Intent.Transport = "unregistered_overlay", "unregistered_overlay"
			case "terminal transport":
				p.Terminal.Context.Expected.TransportProfile, p.Terminal.Context.Intent.Transport = string(plan.TorExitTLS), string(plan.TorExitTLS)
			case "outcome route":
				p.Target.EndpointDigest = foreign
			case "witness route":
				m := v.f.message(t)
				m.Challenge.Identity.EndpointDigest = foreign
				signer, err := observationcrypto.NewPodSigner(v.f.trust.KeyID, v.f.key)
				if err != nil {
					t.Fatal(err)
				}
				signed, err := signer.Sign(context.Background(), m)
				if err != nil {
					t.Fatal(err)
				}
				p.Witness.Payload, p.Witness.Envelope = signed.Payload, signed.Envelope
				p.Terminal.Binding.PayloadDigest = signed.PayloadDigest
				p.Terminal.Binding.EnvelopeDigest = outcomecrypto.Digest(signed.Envelope)
			case "independent route":
				v.c.Trust.Scope.EndpointDigest = foreign
				v.c.QualificationExpected.Spec.Target.EndpointDigest = foreign
			}
			envelope := v.envelope
			if fault != "independent route" {
				envelope = v.resign(t, v.document)
			}
			verifier, err := verify.New(v.p, v.c)
			if err != nil {
				t.Fatal(err)
			}
			if result, err := verifier.Verify(context.Background(), v.e, envelope); err == nil || result != (verify.Result{}) {
				t.Fatalf("accepted a signed %s substitution: %+v", fault, result)
			}
		})
	}
}

func TestI2POutcomeChangedWitnessRouteRefusesBeforeKMS(t *testing.T) {
	f, ledger, kms, signer, e := podSignFixture(t, podFixtureInput{profile: plan.I2PDestinationTLS})
	ledger.before = func() {
		m := f.message(t)
		m.Challenge.Identity.EndpointDigest = i2pFixtureRoute(f.scope.LeafSPKIDigest, 2)
		f.sign(t, m)
		f.store.info.Challenge = m.Challenge
	}
	result, err := signer.Sign(context.Background(), e)
	if err == nil || len(result.Envelope) != 0 || ledger.rounds != 1 || ledger.accepted != 0 || kms.contacts != 0 || kms.signs != 0 {
		t.Fatalf("locked Witness route substitution reached KMS: %+v %v", result, err)
	}
}
