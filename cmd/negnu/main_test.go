package main

import (
	"bytes"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	app "pipeline-tool/internal/aprime/application/argoverify"
)

// Test files and short-lived test keys are local to each test's private directory.
func write(t *testing.T, path string, data []byte) string {
	t.Helper()
	if err := os.WriteFile(path, data, 0600); err != nil {
		t.Fatal(err)
	}
	return path
}
func config(t *testing.T, path string, v any) string {
	t.Helper()
	raw, err := json.Marshal(v)
	if err != nil {
		t.Fatal(err)
	}
	return write(t, path, raw)
}
func pair(t *testing.T, dir string) (string, string) {
	t.Helper()
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	a, err := x509.MarshalPKCS8PrivateKey(priv)
	if err != nil {
		t.Fatal(err)
	}
	b, err := x509.MarshalPKIXPublicKey(pub)
	if err != nil {
		t.Fatal(err)
	}
	return write(t, dir+".pem", pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: a})), write(t, dir+".pub", pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: b}))
}

// enrolled produces a real release approval. The observer only receives
// the witness signing key, public trust profile and approval.
func enrolled(t *testing.T) (trust, string) {
	dir := t.TempDir()
	issuer, issuerPub := pair(t, filepath.Join(dir, "release"))
	signer, signerPub := pair(t, filepath.Join(dir, "witness"))
	var target app.Target
	var out, diag bytes.Buffer
	if read("target.example.json", &target) != nil || run(t.Context(), []string{"approve", "target.example.json", issuer}, &out, &diag) != 0 {
		t.Fatal(diag.String())
	}
	return trust{target, issuerPub, signerPub, write(t, filepath.Join(dir, "release.dsse"), out.Bytes())}, signer
}

// TestConsumer checks independent trust, time and identity on real signed
// envelopes. No API access or observer credentials are used by verify.
func TestConsumer(t *testing.T) {
	tr, signer := enrolled(t)
	k, err := key(signer, true)
	if err != nil {
		t.Fatal(err)
	}
	now := time.Now().UTC()
	r := app.Report{Target: tr.Target, RequestUID: "cr", Generation: 1, DeploymentUID: "dep", ReplicaSetUID: "rs", DeploymentGeneration: 1, ObservedAt: now, ValidUntil: now.Add(90 * time.Second), Pods: []app.Pod{{UID: "pod", ContainerID: "container", ImageID: tr.Target.Image}}}
	a, err := authorize(t.Context(), tr, now)
	if err != nil {
		t.Fatal(err)
	}
	wire, err := sign(t.Context(), reportType, evidence{a.digest, r}, k)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = verify(t.Context(), tr, wire, "cr", 1, now); err != nil {
		t.Fatal(err)
	}
	for _, fault := range []string{"expired", "other-cr", "other-release", "same-key", "other-approval", "tampered", "wrong-signer", "wrong-type"} {
		t.Run(fault, func(t *testing.T) {
			p, at, uid, data := tr, now, "cr", bytes.Clone(wire)
			switch fault {
			case "expired":
				at = r.ValidUntil
			case "other-cr":
				uid = "other"
			case "other-release":
				p.Target.Release = "v2"
			case "same-key":
				p.WitnessPublicKey = p.ReleasePublicKey
			case "other-approval":
				data, _ = sign(t.Context(), reportType, evidence{"other", r}, k)
			case "tampered":
				data[20] ^= 1
			case "wrong-signer":
				_, p.WitnessPublicKey = pair(t, filepath.Join(t.TempDir(), "other"))
			case "wrong-type":
				data, _ = sign(t.Context(), approvalType, r, k)
			}
			if _, err := verify(t.Context(), p, data, uid, 1, at); err == nil {
				t.Fatal("accepted untrusted result")
			}
		})
	}
	var out, diag bytes.Buffer
	dir := t.TempDir()
	args := []string{"verify", config(t, filepath.Join(dir, "trust"), tr), write(t, filepath.Join(dir, "report"), wire), "cr", "1"}
	if run(t.Context(), args, &out, &diag) != 0 || !strings.Contains(out.String(), tr.Target.Image) {
		t.Fatal("offline CLI refused valid report")
	}
}
